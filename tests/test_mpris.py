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

    def test_malformed_metadata_is_not_displayed_or_used_for_control(self):
        props = properties()
        props.update(
            CanPlay="false",
            Position="3",
            Metadata={
                "mpris:trackid": "not a path",
                "mpris:length": "42",
                "xesam:title": ["wrong"],
                "xesam:artist": "not an array",
            },
        )
        session = mpris.describe(":1.2", "Player", props)
        for field in ("track", "title", "artist", "duration", "position"):
            self.assertIsNone(session[field])
        self.assertEqual(session["controls"], ["Pause"])
        props.update(Metadata=None, CanControl="yes")
        self.assertEqual(mpris.describe(":1.2", "Player", props)["controls"], [])

    def test_url_display_fields_are_not_published(self):
        props = properties()
        props["Metadata"].update(
            {
                "xesam:title": "file:///private/sample",
                "xesam:artist": ["https://example.invalid/private"],
            }
        )
        session = mpris.describe(":1.2", "Player", props)
        self.assertIsNone(session["title"])
        self.assertIsNone(session["artist"])

    def test_private_labels_and_out_of_range_times(self):
        for label in (
            r"C:\Media\song.flac",
            "data:image/png;base64,AAAA",
            "file:/sample",
            "Now playing /home/example/song.mp3",
            "data:audio/ogg;base64,AAA",
            "smb://example.invalid/music",
        ):
            with self.subTest(label=label):
                props = properties()
                props["Metadata"]["xesam:title"] = label
                self.assertIsNone(mpris.describe(":1.2", "Player", props)["title"])
        props = properties()
        props["Position"] = 50_000_000
        self.assertIsNone(mpris.describe(":1.2", "Player", props)["position"])
        props["Metadata"]["mpris:length"] = 720_000
        props["Position"] = 100_000
        self.assertEqual(
            mpris.describe(":1.2", "Player", props)["duration_us"], 720_000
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
    async def test_seek_bounds_use_exact_microseconds(self):
        props = properties()
        props["Metadata"]["mpris:length"] = 1_610_000
        session = mpris.describe(":1.2", "Player", props)
        request = {"owner": ":1.2", "track": "/test/one", "command": "SetPosition"}
        with patch.object(mpris, "call", new_callable=AsyncMock) as send:
            for target in (True, None, float("inf"), float("nan"), 1.610001):
                with self.subTest(target=target), self.assertRaises(ValueError):
                    await mpris.send(None, session, request | {"position": target})
            with self.assertRaises(ValueError):
                await mpris.send(
                    None, session | {"duration_us": None}, request | {"position": 1e20}
                )
            send.assert_not_awaited()
            await mpris.send(None, session, request | {"position": 1.61})
            send.assert_awaited_once_with(
                None,
                ":1.2",
                mpris.PLAYER,
                "SetPosition",
                "ox",
                ["/test/one", 1_610_000],
            )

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
