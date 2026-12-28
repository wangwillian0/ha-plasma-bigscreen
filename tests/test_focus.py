"""Synthetic D-Bus messages, never actual desktop data."""

import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

from dbus_fast import Message, MessageType
from dbus_fast.constants import RequestNameReply
from homeassistant.exceptions import HomeAssistantError

from custom_components.plasma_bigscreen import client, mpris
from custom_components.plasma_bigscreen import media_player as mp


class TestFocus(unittest.IsolatedAsyncioTestCase):
    async def test_only_the_verified_kwin_owner_can_respond(self):
        bus = Mock()

        def register(name, flags):
            handler = bus.add_message_handler.call_args.args[0]

            def event(sender=":1.4", value="org.example.Player", **overrides):
                fields = {
                    "path": "/Focus",
                    "interface": name,
                    "member": "Observe",
                    "sender": sender,
                    "destination": name,
                    "serial": 1,
                    "signature": "s",
                    "body": [value],
                }
                return handler(Message(**(fields | overrides)))

            event(":1.9", "WrongOwner")
            event(path="/Wrong", value="WrongPath")
            event(member="Wrong", value="WrongMethod")
            event(interface="org.example.Other", value="WrongInterface")
            event(signature="i", body=[42])
            event(message_type=MessageType.SIGNAL, value="WrongType")
            response = event()
            self.assertEqual(response.message_type, MessageType.METHOD_RETURN)
            return RequestNameReply.PRIMARY_OWNER

        bus.request_name = AsyncMock(side_effect=register)
        with patch.object(
            mpris, "call", new_callable=AsyncMock, return_value=":1.4"
        ) as resolve:
            self.assertEqual(await mpris.foreground(bus), "org.example.Player")
            self.assertEqual(resolve.await_args.args[-1], ["org.kde.KWin"])
        bus.remove_message_handler.assert_called_once()

    async def test_busy_missing_or_stale_receiver(self):
        for result in (RequestNameReply.EXISTS, RequestNameReply.PRIMARY_OWNER):
            bus = Mock()
            bus.request_name = AsyncMock(return_value=result)
            with patch.object(
                mpris, "call", new_callable=AsyncMock, return_value=":1.4"
            ):
                self.assertIsNone(await mpris.foreground(bus))
            bus.remove_message_handler.assert_called_once()

    def test_never_publish_untrusted_app_strings(self):
        for value in (
            "",
            "../local",
            "app\n",
            "file:///private",
            "my app",
            "x" * 129,
            "-",
            None,
        ):
            self.assertIsNone(mpris.app_id(value))
        self.assertEqual(
            mpris.app_id("org.example.Test-App_1"), "org.example.Test-App_1"
        )


class TestRouting(unittest.IsolatedAsyncioTestCase):
    async def test_match_foreground_only_and_recheck_before_commands(self):
        player = {
            "owner": ":1.4",
            "name": "Example",
            "desktop": "org.example.Media",
            "track": "/test",
            "status": "paused",
            "controls": ["Play"],
        }
        command = {
            "owner": ":1.4",
            "track": "/test",
            "command": "Play",
            "app_id": "org.example.Media",
        }
        with (
            patch.object(
                mpris,
                "foreground",
                new_callable=AsyncMock,
                return_value="org.example.Media",
            ) as focus,
            patch.object(
                mpris,
                "call",
                new_callable=AsyncMock,
                return_value=[mpris.ROOT + ".test"],
            ),
            patch.object(
                mpris, "inspect_player", new_callable=AsyncMock, return_value=player
            ),
            patch.object(mpris, "send", new_callable=AsyncMock) as send,
        ):
            self.assertEqual(await mpris.desktop(None, False, None), (None, player))
            focus.assert_not_awaited()
            self.assertEqual(
                await mpris.desktop(None, True, None), ("org.example.Media", player)
            )
            await mpris.desktop(None, True, command)
            send.assert_awaited_once_with(None, player, command)
            send.reset_mock()
            focus.return_value = "org.example.Game"
            self.assertEqual(
                await mpris.desktop(None, True, None), ("org.example.Game", None)
            )
            with self.assertRaises(ValueError):
                await mpris.desktop(None, True, command)
            focus.return_value = None
            self.assertEqual(await mpris.desktop(None, True, None), (None, None))
            send.assert_not_awaited()

    def test_matching_is_conservative(self):
        player = {"name": "Example", "desktop": None}
        self.assertTrue(mpris.matches("org.example.Example", player))
        self.assertTrue(mpris.matches("example", player))
        self.assertFalse(mpris.matches("ExamplePro", player))
        self.assertFalse(
            mpris.matches(
                "org.example.Example", dict(player, desktop="org.example.Other")
            )
        )
        self.assertFalse(mpris.matches("org.example.Example", None))

    async def test_one_unavailable_player_does_not_hide_the_focused_player(self):
        focus = "org.example.Media"
        selected = {
            "desktop": focus,
            "status": "playing",
            "name": "Media",
            "owner": ":1.4",
            "track": "/track/one",
            "controls": ["Pause"],
        }
        for failure in (OSError(), TimeoutError()):
            with (
                self.subTest(failure=type(failure)),
                patch.object(mpris, "foreground", return_value=focus),
                patch.object(
                    mpris,
                    "inspect_player",
                    side_effect=[failure, selected, failure, selected],
                ),
                patch.object(
                    mpris,
                    "call",
                    return_value=[mpris.ROOT + ".gone", mpris.ROOT + ".active"],
                ) as calls,
            ):
                self.assertEqual(
                    await mpris.desktop(None, True, None), (focus, selected)
                )
                stale = {
                    "app_id": focus,
                    "command": "Pause",
                    "owner": ":1.5",
                    "track": "/track/one",
                }
                with self.assertRaises(ValueError):
                    await mpris.desktop(None, True, stale)
                self.assertEqual(
                    [c.args[3] for c in calls.await_args_list],
                    ["ListNames", "ListNames"],
                )

    async def test_invalid_player_identity_and_desktop_entry_never_match_by_accident(
        self,
    ):
        props = {"PlaybackStatus": "Playing"}
        with patch.object(
            mpris,
            "call",
            side_effect=[
                ":1.3",
                props,
                {"Identity": "Media", "DesktopEntry": "../wrong"},
            ],
        ):
            result = await mpris.inspect_player(None, mpris.ROOT + ".player")
            self.assertFalse(mpris.matches("org.example.Media", result))
        with patch.object(
            mpris,
            "call",
            side_effect=[":1.3", props, {"Identity": "file:///private/player"}],
        ):
            result = await mpris.inspect_player(None, mpris.ROOT + ".player")
            self.assertFalse(mpris.matches("org.example.player", result))

    async def test_malformed_player_reply_preserves_focus(self):
        focus = "org.example.Media"
        with (
            patch.object(mpris, "foreground", return_value=focus),
            patch.object(
                mpris,
                "call",
                side_effect=[[mpris.ROOT + ".player"], ":1.4", ["invalid"]],
            ),
        ):
            self.assertEqual(await mpris.desktop(None, True, None), (focus, None))

    async def test_media_failure_does_not_hide_the_foreground(self):
        with (
            patch.object(
                mpris,
                "foreground",
                new_callable=AsyncMock,
                return_value="org.example.Game",
            ),
            patch.object(mpris, "call", new_callable=AsyncMock, side_effect=OSError),
        ):
            self.assertEqual(
                await mpris.desktop(None, True, None), ("org.example.Game", None)
            )


class TestFocusedTV(unittest.TestCase):
    def test_foreground_and_clearing(self):
        tv = mp.BigscreenTV(track_focus=True)
        paused = mpris.describe(
            ":1.5",
            "Player",
            {
                "PlaybackStatus": "Paused",
                "CanControl": True,
                "CanPlay": True,
                "Metadata": {"xesam:title": "Sample"},
            },
        )
        with (
            patch.object(mp, "read", return_value=client.Snapshot(0, True)) as read,
            patch.object(
                mp,
                "desktop",
                side_effect=[
                    ("org.example.Player", paused),
                    (None, None),
                    ("org.example.Game", None),
                    ("plasmashell", None),
                    OSError(),
                ],
            ) as query,
        ):
            tv.update()
            self.assertEqual(tv.app_id, "org.example.Player")
            self.assertEqual(tv.app_name, "Player")
            self.assertEqual(tv.state, "paused")
            self.assertEqual(tv.media_title, "Sample")
            tv.media_play()
            self.assertEqual(
                query.call_args.kwargs["command"]["app_id"], "org.example.Player"
            )
            tv.update()
            self.assertEqual(tv.state, "on")
            self.assertEqual(tv.state_attributes["app_id"], "org.example.Game")
            self.assertIsNone(tv.media_title)
            self.assertEqual(tv.supported_features, mp.POWER)
            with self.assertRaises(HomeAssistantError):
                tv.media_play()
            tv.update()
            self.assertEqual(tv.app_id, "plasmashell")
            self.assertEqual(tv.app_name, "Plasma Bigscreen")
            self.assertEqual(tv.state, "on")
            tv.update()
            self.assertIsNone(tv.app_id)
            self.assertIsNone(tv.app_name)
            self.assertTrue(tv.available)
            query.side_effect = None
            query.return_value = ("org.example.Game", None)
            for lost in (
                client.Snapshot(0, False),
                client.Snapshot(1, True),
                client.Snapshot(153, True),
                OSError(),
            ):
                read.side_effect = [client.Snapshot(0, True), lost]
                tv.update()
                self.assertEqual(tv.app_id, "org.example.Game")
                calls = query.call_count
                tv.update()
                self.assertIsNone(tv.app_id)
                self.assertIsNone(tv.app_name)
                self.assertEqual(calls, query.call_count)

    def test_focus_disabled_by_default(self):
        with (
            patch.object(mp, "read", return_value=client.Snapshot(0, True)),
            patch.object(mp, "desktop", return_value=(None, None)) as query,
        ):
            mp.BigscreenTV().update()
            query.assert_called_once_with(track_focus=False)

    def test_child_request(self):
        with patch.object(
            client, "_run", return_value='["org.example.App",null]'
        ) as run:
            self.assertEqual(
                client.desktop(track_focus=True), ("org.example.App", None)
            )
            self.assertEqual(
                json.loads(run.call_args.args[1]),
                {"command": None, "track_focus": True},
            )
