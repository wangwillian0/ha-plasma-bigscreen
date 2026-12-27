"""Synthetic players only. No real media, titles or commands."""

import unittest
from unittest.mock import AsyncMock, patch

from homeassistant.components.media_player import MediaPlayerEntityFeature as Feature
from homeassistant.exceptions import HomeAssistantError

from custom_components.plasma_bigscreen import client, mpris
from custom_components.plasma_bigscreen import media_player as mp


def properties():
    return {
        "PlaybackStatus": "Playing",
        "CanControl": True,
        "CanPlay": True,
        "CanPause": True,
        "CanSeek": True,
        "Position": 3_000_000,
        "Metadata": {
            "mpris:length": 42_000_000,
            "mpris:trackid": "/test/one",
            "xesam:title": "Sample",
            "xesam:artist": ["Example"],
            "xesam:url": "file:///private",
            "mpris:artUrl": "file:///private",
        },
    }


class TestSession(unittest.TestCase):
    def test_metadata(self):
        session = mpris.describe(":1.2", "Player", properties())
        self.assertEqual(session["name"], "Player")
        self.assertEqual(session["title"], "Sample")
        self.assertEqual(session["artist"], "Example")
        self.assertEqual(session["duration"], 42)
        self.assertEqual(session["position"], 3)
        self.assertEqual(session["status"], "playing")
        self.assertEqual(set(session["controls"]), {"Play", "Pause", "SetPosition"})
        self.assertNotIn("file:", str(session))
        self.assertIsNone(
            mpris.describe(":1.2", "Player", {"PlaybackStatus": "Stopped"})
        )

    def test_selection_and_routing(self):
        playing = mpris.describe(":1.1", "Player", properties())
        paused = dict(playing, owner=":1.2", status="paused")
        self.assertEqual(mpris.choose([paused, playing]), playing)
        self.assertEqual(mpris.choose([None, paused]), paused)
        self.assertIsNone(mpris.choose([playing, dict(playing, owner=":1.3")]))
        self.assertIsNone(mpris.choose([]))
        self.assertFalse(
            mpris.local_player("org.mpris.MediaPlayer2.kdeconnect.mpris_test")
        )
        self.assertTrue(mpris.local_player("org.mpris.MediaPlayer2.chromium.instance1"))
        self.assertFalse(mpris.local_player("org.example.Other"))


class TestTransport(unittest.IsolatedAsyncioTestCase):
    async def test_commands(self):
        session = mpris.describe(":1.2", "Player", properties())
        request = {
            "owner": ":1.2",
            "track": "/test/one",
            "command": "SetPosition",
            "position": 3.5,
        }
        with patch.object(mpris, "call", new_callable=AsyncMock) as send:
            await mpris.send(None, session, request)
            send.assert_awaited_once_with(
                None, ":1.2", mpris.PLAYER, "SetPosition", "ox", ["/test/one", 3500000]
            )
            send.reset_mock()
            for invalid in (
                {"track": "/other"},
                {"owner": ":1.9"},
                {"command": "Next"},
                {"command": "Stop"},
                {"position": -1},
                {"position": 900},
            ):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    await mpris.send(None, session, request | invalid)
            send.assert_not_awaited()
            await mpris.send(None, session, request | {"command": "Pause"})
            send.assert_awaited_once_with(None, ":1.2", mpris.PLAYER, "Pause", "", [])
            for action in ("Next", "Previous", "Play"):
                send.reset_mock()
                await mpris.send(
                    None,
                    session | {"controls": [action]},
                    request | {"command": action},
                )
                send.assert_awaited_once_with(
                    None, ":1.2", mpris.PLAYER, action, "", []
                )


class TestTVMedia(unittest.TestCase):
    def test_active_source_and_clearing(self):
        session = mpris.describe(":1.2", "Example", properties())
        tv = mp.BigscreenTV()
        with (
            patch.object(
                mp,
                "read",
                side_effect=[
                    client.Snapshot(0, True),
                    client.Snapshot(0, False),
                    client.Snapshot(1, False),
                    client.Snapshot(0, True),
                    client.Snapshot(0, True),
                    OSError(),
                ],
            ),
            patch.object(
                mp,
                "desktop",
                side_effect=[
                    (None, session),
                    (None, dict(session, status="paused")),
                    OSError(),
                ],
            ) as media,
        ):
            tv.update()
            self.assertEqual(tv.state, "playing")
            self.assertEqual(tv.state_attributes["app_name"], "Example")
            self.assertEqual(tv.media_title, "Sample")
            self.assertIsNotNone(tv.media_position_updated_at)
            self.assertIn(Feature.SEEK, tv.supported_features)
            self.assertNotIn(Feature.NEXT_TRACK, tv.supported_features)
            tv.update()
            self.assertEqual(tv.state, "on")
            self.assertIsNone(tv.app_name)
            self.assertIsNone(tv.media_title)
            self.assertNotIn(Feature.SEEK, tv.supported_features)
            tv.update()
            self.assertEqual(tv.state, "off")
            self.assertEqual(media.call_count, 1)
            tv.update()
            self.assertEqual(tv.state, "paused")
            tv.update()
            self.assertTrue(tv.available)
            self.assertEqual(tv.state, "on")
            self.assertIsNone(tv.media_position)
            tv.update()
            self.assertFalse(tv.available)
            self.assertIsNone(tv.media_title)

    def test_commands_target_selected_session(self):
        tv = mp.BigscreenTV()
        session = mpris.describe(":1.2", "Example", properties())
        with (
            patch.object(mp, "read", return_value=client.Snapshot(0, True)) as read,
            patch.object(mp, "desktop", return_value=(None, session)) as media,
        ):
            tv.update()
            tv.media_seek(2)
            media.assert_called_with(
                track_focus=False,
                command={
                    "app_id": None,
                    "owner": ":1.2",
                    "track": "/test/one",
                    "command": "SetPosition",
                    "position": 2,
                },
            )
            read.return_value = client.Snapshot(0, False)
            with self.assertRaises(HomeAssistantError):
                tv.media_pause()
            self.assertEqual(media.call_count, 2)
