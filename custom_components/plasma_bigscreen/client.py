"""Access the Bigscreen input handler through a local, filtered D-Bus socket."""

import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

SOCKET = Path("/run/plasma-bigscreen/bus")
SERVICE = "org.kde.plasma.bigscreen.inputhandler"


# CEC on, standby, transitioning to on/standby, and libCEC unknown.
POWER_REPLIES = {f"int32 {code}": code for code in (0, 1, 2, 3, 153)}


class ConnectionIssue(OSError):
    """A known connection failure with a public translation key."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


class ControlDeniedError(PermissionError):
    """The proxy explicitly denied a control, not a status read."""


class Snapshot(NamedTuple):
    power: int
    active: bool


def _run(argv: list[str], data: str = "") -> str:
    """Run a fixed client as the desktop user, never change HA's UID."""
    try:
        info = SOCKET.parent.lstat()
    except FileNotFoundError as err:
        raise ConnectionIssue("missing_mount") from err
    if (
        not stat.S_ISDIR(info.st_mode)
        or stat.S_IMODE(info.st_mode) != 0o700
        or not info.st_uid
        or not info.st_gid
        or os.geteuid() not in (0, info.st_uid)
    ):
        raise ConnectionIssue("proxy_permissions")
    try:
        socket = SOCKET.lstat()
    except FileNotFoundError as err:
        raise ConnectionIssue("proxy_socket") from err
    if not stat.S_ISSOCK(socket.st_mode) or socket.st_uid != info.st_uid:
        raise ConnectionIssue("proxy_socket")
    identity = {}
    if os.geteuid() == 0:
        identity = {"user": info.st_uid, "group": info.st_gid, "extra_groups": []}
    result = subprocess.run(
        argv,
        env={"LC_ALL": "C"},
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
        if argv[0] == "/usr/bin/dbus-send"
        else subprocess.DEVNULL,
        timeout=5,
        check=True,
        text=True,
        **identity,
    )
    return result.stdout.strip()


def desktop(
    *, track_focus: bool, command: dict | None = None
) -> tuple[str | None, dict | None]:
    """Read focus and media in a single unprivileged, short-lived process."""
    response = _run(
        [sys.executable, "-IB", str(Path(__file__).with_name("mpris.py"))],
        json.dumps({"command": command, "track_focus": track_focus}),
    )
    focus, session = json.loads(response)
    return focus, session


def _call(method: str, *args: str) -> str:
    return _run(
        [
            "/usr/bin/dbus-send",
            f"--bus=unix:path={SOCKET}",
            "--print-reply=literal",
            "--reply-timeout=4000",
            f"--dest={SERVICE}",
            "/InputHandler",
            f"{SERVICE}.{method}",
            *args,
        ]
    )


def read() -> Snapshot:
    """Read one snapshot. CEC address zero is the TV, not an HDMI port."""
    connected = _call("isCecControllerConnected")
    if connected == "boolean false":
        raise ConnectionIssue("cec_disconnected")
    if connected != "boolean true":
        raise ConnectionIssue("unexpected_reply")
    power = _call("queryDevicePowerStatus", "int32:0")
    active = _call("isActiveSource")
    if power not in POWER_REPLIES or active not in {"boolean true", "boolean false"}:
        raise ConnectionIssue("unexpected_reply")
    return Snapshot(POWER_REPLIES[power], active == "boolean true")


def set_power(*, on: bool) -> None:
    """Address only the TV. Acknowledgement is not a state observation."""
    method = "sendImageViewOn" if on else "sendStandby"
    if _call(method, "int32:0") != "boolean true":
        raise OSError("Bigscreen did not acknowledge the TV power command")


def _control(method: str) -> str:
    try:
        return _call(method)
    except subprocess.CalledProcessError as err:
        if (err.stderr or "").startswith(
            "Error org.freedesktop.DBus.Error.AccessDenied:"
        ):
            raise ControlDeniedError("Control denied by proxy") from None
        raise


def step_volume(*, up: bool) -> None:
    """Send one key. A returned audio status byte may mean unknown, not failure."""
    reply = _control("sendVolumeUp" if up else "sendVolumeDown")
    match = re.fullmatch(r"int32 ([0-9]{1,3})", reply)
    if not match or int(match[1]) > 255:
        raise OSError("Unexpected CEC audio reply")


def select_bigscreen() -> None:
    """Claim only Bigscreen's own HDMI input."""
    if _control("sendActiveSource") != "boolean true":
        raise OSError("Bigscreen did not acknowledge input selection")
