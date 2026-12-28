"""Prepare the desktop user's proxy files without changing running services."""

import os
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile

UNIT = "plasma-bigscreen-proxy.service"


def main() -> None:
    uid = os.geteuid()
    if not uid or not os.getegid():
        raise SystemExit("Run as the desktop user, not root.")
    folder = Path.home() / ".local/state/ha-bigscreen-proxy"
    target = Path.home() / ".config/systemd/user" / UNIT
    payload = Path(__file__).with_name(UNIT).read_bytes()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = folder.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != uid
        or not info.st_gid
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise SystemExit("Expected a private, desktop-owned proxy directory (0700).")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Never follow or overwrite an existing unit, even on a concurrent install.
    with NamedTemporaryFile(dir=target.parent) as tmp:
        tmp.write(payload)
        tmp.flush()
        try:
            os.link(tmp.name, target)
        except FileExistsError:
            existing = target.lstat()
            if (
                not stat.S_ISREG(existing.st_mode)
                or existing.st_uid != uid
                or target.read_bytes() != payload
            ):
                raise SystemExit(
                    "Existing unit differs. Review the upgrade instructions before replacing it."
                ) from None
    print("Proxy files ready. To activate after review:")
    print("systemctl --user daemon-reload")
    print(f"systemctl --user enable --now {UNIT}")


if __name__ == "__main__":
    try:
        main()
    except OSError as err:
        raise SystemExit(f"Could not prepare proxy files: {err.strerror}") from None
