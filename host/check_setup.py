"""Read-only preflight for the desktop side of the Bigscreen installation."""

import os
import stat
import subprocess
from pathlib import Path
from urllib.parse import quote


def check(folder: Path) -> str | None:
    """Return a corrective message on failure, without printing local details."""
    try:
        directory = folder.lstat()
    except OSError:
        return "Create the dedicated proxy directory as your desktop user."
    if (
        not stat.S_ISDIR(directory.st_mode)
        or stat.S_IMODE(directory.st_mode) != 0o700
        or not directory.st_uid
        or not directory.st_gid
        or directory.st_uid != os.geteuid()
    ):
        return "Use a real directory owned by your desktop user with mode 0700."
    try:
        socket = (folder / "bus").lstat()
    except OSError:
        return "Missing proxy socket. Check plasma-bigscreen-proxy.service in your desktop session."
    if not stat.S_ISSOCK(socket.st_mode) or socket.st_uid != directory.st_uid:
        return (
            "Invalid proxy socket. Check the desktop service and directory ownership."
        )
    service = "org.kde.plasma.bigscreen.inputhandler"
    try:
        result = subprocess.run(
            [
                "/usr/bin/dbus-send",
                f"--bus=unix:path={quote(str(folder / 'bus'))}",
                "--print-reply=literal",
                "--reply-timeout=4000",
                f"--dest={service}",
                "/InputHandler",
                f"{service}.isCecControllerConnected",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except FileNotFoundError:
        return "Install /usr/bin/dbus-send on the desktop to run this check."
    except subprocess.TimeoutExpired:
        return "The status check timed out. Check the desktop session and proxy."
    except (OSError, subprocess.CalledProcessError):
        return "Check the proxy service, its read permissions and the running Bigscreen session."
    if result.stdout.strip() == "boolean false":
        return "CEC controller disconnected. Check Bigscreen CEC settings and adapter access."
    if result.stdout.strip() != "boolean true":
        return "Unexpected CEC response. Check your Bigscreen version."
    return None


if __name__ == "__main__":
    problem = check(Path.home() / ".local/state/ha-bigscreen-proxy")
    if problem:
        raise SystemExit(problem)
    print("Desktop proxy reachable; Bigscreen reports a connected CEC controller.")
