"""Exercise the setup form without a bus or a real desktop."""

import json
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from custom_components.plasma_bigscreen import client, config_flow


class TestSetup(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.flow = config_flow.BigscreenFlow()
        self.flow.async_set_unique_id = AsyncMock()
        self.flow._abort_if_unique_id_configured = Mock()

        async def execute(fn):
            return fn()

        self.flow.hass = SimpleNamespace(async_add_executor_job=execute)
        self.flow.async_show_form = Mock(side_effect=lambda **fields: fields)
        self.messages = json.loads(
            (Path(client.__file__).parent / "translations/en.json").read_text()
        )["config"]["error"]

    async def check_issue(self, expected):
        result = await self.flow.async_step_user({})
        self.assertEqual(result["errors"], {"base": expected})
        self.assertEqual(result["step_id"], "user")
        self.assertIn(expected, self.messages)

    async def test_missing_mount(self):
        with (
            patch.object(
                client.Path, "lstat", side_effect=FileNotFoundError("sensitive")
            ),
            patch.object(client.subprocess, "run") as launch,
        ):
            await self.check_issue("missing_mount")
            launch.assert_not_called()

    async def test_offline_or_invalid_proxy_socket_never_launches_a_client(self):
        directory = SimpleNamespace(st_mode=0o040700, st_uid=42, st_gid=42)
        for socket in (
            FileNotFoundError(),
            SimpleNamespace(st_mode=0o100600, st_uid=42),
            SimpleNamespace(st_mode=0o120777, st_uid=42),
            SimpleNamespace(st_mode=0o140700, st_uid=43),
        ):
            with (
                self.subTest(socket=socket),
                patch.object(client.os, "geteuid", return_value=42),
                patch.object(client.Path, "lstat", side_effect=[directory, socket]),
                patch.object(
                    client.subprocess,
                    "run",
                    return_value=SimpleNamespace(stdout="boolean false"),
                ) as launch,
            ):
                await self.check_issue("proxy_socket")
                launch.assert_not_called()

    async def test_directory_and_client_permissions(self):
        private = SimpleNamespace(st_mode=0o040700, st_uid=42, st_gid=42)
        socket = SimpleNamespace(st_mode=0o140700, st_uid=42)
        for items in (
            [SimpleNamespace(st_mode=0o040777, st_uid=42, st_gid=42)],
            [PermissionError()],
            [private, socket],
        ):
            with (
                self.subTest(items=items),
                patch.object(client.os, "geteuid", return_value=43),
                patch.object(client.Path, "lstat", side_effect=items),
                patch.object(
                    client.subprocess,
                    "run",
                    return_value=SimpleNamespace(stdout="boolean false"),
                ) as launch,
            ):
                await self.check_issue("proxy_permissions")
                launch.assert_not_called()

    async def test_controller_disconnected_is_distinct_from_bad_reply(self):
        for reply, expected in (
            ("boolean false", "cec_disconnected"),
            ("string false", "unexpected_reply"),
        ):
            with (
                self.subTest(reply=reply),
                patch.object(client, "_call", return_value=reply) as call,
            ):
                await self.check_issue(expected)
                call.assert_called_once_with("isCecControllerConnected")
        with patch.object(
            client, "_call", side_effect=["boolean true", "int32 -1", "boolean false"]
        ):
            await self.check_issue("unexpected_reply")

    async def test_client_failures_do_not_expose_command_details(self):
        for error, expected in (
            (FileNotFoundError("private"), "missing_client"),
            (subprocess.TimeoutExpired("private", 5), "timeout"),
            (
                subprocess.CalledProcessError(1, "private", stderr="private"),
                "cannot_connect",
            ),
        ):
            with (
                self.subTest(expected=expected),
                patch.object(client, "_run", side_effect=error),
            ):
                await self.check_issue(expected)
