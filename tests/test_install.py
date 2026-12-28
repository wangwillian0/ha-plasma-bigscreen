"""Install into a temporary desktop home only; never start a real service."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "host"
UNIT = "plasma-bigscreen-proxy.service"


class TestInstall(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.unit = self.home / ".config/systemd/user" / UNIT
        self.folder = self.home / ".local/state/ha-bigscreen-proxy"

    def install(self, *args):
        return subprocess.run(
            [sys.executable, "-IB", str(HOST / "install.py"), *args],
            env={"HOME": str(self.home)},
            timeout=5,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_install_and_repeat(self):
        self.assertTrue((HOST / "install.py").is_file())
        if os.geteuid() == 0:
            self.assertNotEqual(self.install().returncode, 0)
            self.assertFalse(self.unit.exists())
            return
        for _ in range(2):
            result = self.install()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("systemctl --user", result.stdout)
            self.assertEqual(self.unit.read_bytes(), (HOST / UNIT).read_bytes())
            self.assertEqual(self.folder.stat().st_mode & 0o777, 0o700)
            self.assertEqual(list(self.folder.iterdir()), [])

    def test_never_replace_changed_unit_or_follow_links(self):
        self.assertTrue((HOST / "install.py").is_file())
        self.unit.parent.mkdir(parents=True)
        self.unit.write_text("local policy")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(self.unit.read_text(), "local policy")
        self.unit.unlink()
        self.unit.symlink_to(self.home / "absent")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertFalse((self.home / "absent").exists())
        self.unit.unlink()
        self.folder.parent.mkdir(parents=True, exist_ok=True)
        if self.folder.exists():
            self.folder.rmdir()
        self.folder.symlink_to(self.home)
        self.assertNotEqual(self.install().returncode, 0)
        self.assertFalse(self.unit.exists())
