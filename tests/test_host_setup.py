"""Host preflight is read-only and does not require a desktop to test."""

import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from host import check_setup


class TestHostSetup(unittest.TestCase):
    def setUp(self):
        self.check = check_setup.check
        self.folder = Path("/example/proxy")
        self.stat = self.enterContext(patch.object(Path, "lstat"))
        self.enterContext(patch.object(check_setup.os, "geteuid", return_value=42))
        self.directory = SimpleNamespace(st_mode=0o040700, st_uid=42, st_gid=42)
        self.socket = SimpleNamespace(st_mode=0o140700, st_uid=42)
        self.run = self.enterContext(patch.object(subprocess, "run"))

    def test_missing_or_invalid_directory_and_socket(self):
        self.stat.side_effect = [FileNotFoundError()]
        self.assertIn("directory", self.check(self.folder))
        for bad in (
            FileNotFoundError(),
            SimpleNamespace(st_mode=0o100600, st_uid=42),
            SimpleNamespace(st_mode=0o140700, st_uid=43),
        ):
            self.stat.side_effect = [self.directory, bad]
            self.assertIn("socket", self.check(self.folder))
        self.stat.side_effect = [
            SimpleNamespace(st_mode=0o040755, st_uid=42, st_gid=42)
        ]
        self.assertIn("0700", self.check(self.folder))
        self.run.assert_not_called()

    def test_read_only_probe_uses_only_the_filtered_socket(self):
        self.stat.side_effect = [self.directory, self.socket]
        self.run.return_value = subprocess.CompletedProcess([], 0, "boolean true\n")
        self.assertIsNone(self.check(self.folder))
        self.run.assert_called_once()
        call = self.run.call_args
        self.assertIn("--bus=unix:path=/example/proxy/bus", call.args[0])
        self.assertEqual(
            call.args[0][-1],
            "org.kde.plasma.bigscreen.inputhandler.isCecControllerConnected",
        )
        self.assertNotIn("--session", call.args[0])
        self.assertLessEqual(call.kwargs["timeout"], 5)

    def test_specific_errors_do_not_print_raw_replies_or_retry(self):
        cases = [
            (FileNotFoundError("private"), "dbus-send"),
            (subprocess.TimeoutExpired("private", 5), "timed out"),
            (subprocess.CalledProcessError(1, "private", stderr="private"), "proxy"),
            (subprocess.CompletedProcess([], 0, "boolean false"), "disconnected"),
            (subprocess.CompletedProcess([], 0, "private"), "Unexpected"),
        ]
        for response, message in cases:
            with self.subTest(message=message):
                self.stat.side_effect = [self.directory, self.socket]
                self.run.reset_mock()
                self.run.side_effect = [response]
                error = self.check(self.folder)
                self.assertIn(message, error)
                self.assertNotIn("private", error)
                self.run.assert_called_once()
