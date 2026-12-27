"""Offline checks: no desktop or CEC adapter required."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.plasma_bigscreen import client


class TestClient(unittest.TestCase):
    def test_read_only_snapshot(self):
        with patch.object(
            client, "_call", side_effect=["boolean true", "int32 0", "boolean false"]
        ) as call:
            snapshot = client.read()
            self.assertEqual(snapshot.power, 0)
            self.assertFalse(snapshot.active)
            self.assertEqual(
                [args.args[0] for args in call.call_args_list],
                [
                    "isCecControllerConnected",
                    "queryDevicePowerStatus",
                    "isActiveSource",
                ],
            )

    def test_missing_controller_or_bad_reply(self):
        for replies in (
            ["boolean false"],
            ["boolean true", "string 0", "boolean true"],
            ["boolean true", "int32 0", "unknown"],
            ["boolean true", "", "boolean false"],
        ):
            with (
                self.subTest(replies=replies),
                patch.object(client, "_call", side_effect=replies),
                self.assertRaises(OSError),
            ):
                client.read()

    def test_rejects_shared_proxy_directory(self):
        with (
            patch.object(client.Path, "lstat") as lookup,
            patch.object(client.subprocess, "run") as launch,
        ):
            lookup.return_value = SimpleNamespace(
                st_mode=0o040777, st_uid=42, st_gid=42
            )
            with self.assertRaises(OSError):
                client.read()
            launch.assert_not_called()
