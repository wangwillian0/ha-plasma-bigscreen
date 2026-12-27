"""Access the Bigscreen input handler through a local, filtered D-Bus socket."""

import os
import stat
import subprocess
from pathlib import Path
from typing import NamedTuple

SOCKET = Path("/run/plasma-bigscreen/bus")
SERVICE = "org.kde.plasma.bigscreen.inputhandler"


# CEC on, standby, transitioning to on/standby, and libCEC unknown.
POWER_REPLIES = {f"int32 {code}": code for code in (0, 1, 2, 3, 153)}


class Snapshot(NamedTuple):
    power: int
    active: bool


def _call(method: str, *args: str) -> str:
    """Run only the fixed client as the desktop user, never change HA's UID."""
    info = SOCKET.parent.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        or not info.st_uid
        or not info.st_gid
    ):
        raise OSError("Expected a private, desktop-owned proxy directory")
    identity = {}
    if os.geteuid() == 0:
        identity = {"user": info.st_uid, "group": info.st_gid, "extra_groups": []}
    result = subprocess.run(
        [
            "/usr/bin/dbus-send",
            f"--bus=unix:path={SOCKET}",
            "--print-reply=literal",
            "--reply-timeout=4000",
            f"--dest={SERVICE}",
            "/InputHandler",
            f"{SERVICE}.{method}",
            *args,
        ],
        env={"LC_ALL": "C"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=5,
        check=True,
        text=True,
        **identity,
    )
    return result.stdout.strip()


def read() -> Snapshot:
    """Read one snapshot. CEC address zero is the TV, not an HDMI port."""
    if _call("isCecControllerConnected") != "boolean true":
        raise OSError("No CEC controller")
    power = _call("queryDevicePowerStatus", "int32:0")
    active = _call("isActiveSource")
    if power not in POWER_REPLIES or active not in {"boolean true", "boolean false"}:
        raise OSError("Unexpected CEC response")
    return Snapshot(POWER_REPLIES[power], active == "boolean true")


def set_power(*, on: bool) -> None:
    """Address only the TV. Acknowledgement is not a state observation."""
    method = "sendImageViewOn" if on else "sendStandby"
    if _call(method, "int32:0") != "boolean true":
        raise OSError("Bigscreen did not acknowledge the TV power command")
