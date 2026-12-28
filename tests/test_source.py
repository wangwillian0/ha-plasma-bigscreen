"""Only explicit requests may select the local Bigscreen input."""

import subprocess
import unittest
from unittest.mock import patch

from homeassistant.components.media_player import MediaPlayerEntityFeature as Feature
from homeassistant.exceptions import HomeAssistantError

from custom_components.plasma_bigscreen import client
from custom_components.plasma_bigscreen import media_player as mp


class TestSource(unittest.TestCase):
    def test_explicit_request_uses_one_fixed_method_and_requires_ack(self):
        for result in (
            "boolean true",
            "boolean false",
            "string true",
            OSError(),
            subprocess.TimeoutExpired("call", 5),
        ):
            with (
                self.subTest(result=result),
                patch.object(client, "_call", side_effect=[result]) as call,
            ):
                if result == "boolean true":
                    client.select_bigscreen()
                else:
                    with self.assertRaises((OSError, subprocess.SubprocessError)):
                        client.select_bigscreen()
                call.assert_called_once_with("sendActiveSource")

    def test_source_tracks_observation_not_acknowledgement(self):
        tv = mp.BigscreenTV(allow_source=True)
        with (
            patch.object(mp, "read", return_value=client.Snapshot(0, False)) as read,
            patch.object(mp, "select_bigscreen") as select,
            patch.object(mp, "desktop", return_value=(None, None)),
            patch.object(mp, "set_power") as power,
        ):
            tv.update()
            self.assertIsNone(tv.source)
            self.assertIn(Feature.SELECT_SOURCE, tv.supported_features)
            self.assertEqual(
                tv.capability_attributes["source_list"], ["Plasma Bigscreen"]
            )
            select.assert_not_called()
            tv.select_source("Plasma Bigscreen")
            select.assert_called_once_with()
            power.assert_not_called()
            self.assertIsNone(tv.source)
            read.return_value = client.Snapshot(0, True)
            tv.update()
            self.assertEqual(tv.state_attributes["source"], "Plasma Bigscreen")
            self.assertIn(Feature.SELECT_SOURCE, tv.supported_features)
            read.side_effect = OSError()
            tv.update()
            self.assertIsNone(tv.source)
            self.assertNotIn(Feature.SELECT_SOURCE, tv.supported_features)
            self.assertFalse(tv.available)

    def test_source_gates_and_error_handling(self):
        with (
            patch.object(mp, "read", return_value=client.Snapshot(0, False)) as read,
            patch.object(mp, "select_bigscreen") as select,
        ):
            default = mp.BigscreenTV()
            default.update()
            self.assertNotIn(Feature.SELECT_SOURCE, default.supported_features)
            with self.assertRaises(HomeAssistantError):
                default.select_source("Plasma Bigscreen")
            tv = mp.BigscreenTV(allow_source=True)
            with self.assertRaises(HomeAssistantError):
                tv.select_source("Another input")
            for code in (1, 2, 3, 153):
                read.return_value = client.Snapshot(code, True)
                tv.update()
                self.assertIsNone(tv.source)
                self.assertNotIn(Feature.SELECT_SOURCE, tv.supported_features)
                with self.assertRaises(HomeAssistantError):
                    tv.select_source("Plasma Bigscreen")
            select.assert_not_called()
            read.return_value = client.Snapshot(0, False)
            tv.update()
            read.return_value = client.Snapshot(1, False)
            with self.assertRaises(HomeAssistantError):
                tv.select_source("Plasma Bigscreen")
            select.assert_not_called()
            read.return_value = client.Snapshot(0, False)
            select.side_effect = subprocess.TimeoutExpired("command", 5)
            with self.assertRaises(HomeAssistantError):
                tv.select_source("Plasma Bigscreen")
            select.assert_called_once_with()

    def test_denied_source_is_hidden_until_reload_without_losing_tv_controls(self):
        tv = mp.BigscreenTV(allow_source=True)
        denied = subprocess.CalledProcessError(
            1, "call", stderr="Error org.freedesktop.DBus.Error.AccessDenied: denied"
        )
        with (
            patch.object(mp, "read", return_value=client.Snapshot(0, False)),
            patch.object(client, "_run", side_effect=denied) as call,
        ):
            tv.update()
            with self.assertRaisesRegex(HomeAssistantError, "denied"):
                tv.select_source("Plasma Bigscreen")
            tv.update()
            self.assertNotIn(Feature.SELECT_SOURCE, tv.supported_features)
            self.assertNotIn("source_list", tv.capability_attributes)
            self.assertTrue(tv.available)
            self.assertEqual(tv.supported_features, mp.POWER)
            with self.assertRaises(HomeAssistantError):
                tv.select_source("Plasma Bigscreen")
            call.assert_called_once()
            self.assertTrue(call.call_args.args[0][-1].endswith(".sendActiveSource"))

    def test_temporary_status_permission_error_does_not_disable_selection(self):
        tv = mp.BigscreenTV(allow_source=True)
        with (
            patch.object(
                mp, "read", side_effect=[PermissionError(), client.Snapshot(0, False)]
            ),
            patch.object(mp, "select_bigscreen") as select,
        ):
            with self.assertRaises(HomeAssistantError):
                tv.select_source("Plasma Bigscreen")
            select.assert_not_called()
            tv.update()
            self.assertIn(Feature.SELECT_SOURCE, tv.supported_features)

    def test_playback_and_source_selection_coexist(self):
        tv = mp.BigscreenTV(track_focus=True, allow_source=True)
        session = {"status": "paused", "name": "Example", "controls": ["Play"]}
        with (
            patch.object(mp, "read", return_value=client.Snapshot(0, True)),
            patch.object(mp, "desktop", return_value=("org.example.Player", session)),
            patch.object(mp, "select_bigscreen") as select,
            patch.object(mp, "set_power") as power,
        ):
            tv.update()
            self.assertEqual(tv.state, "paused")
            self.assertEqual(tv.app_id, "org.example.Player")
            self.assertEqual(tv.source, "Plasma Bigscreen")
            self.assertIn(Feature.PLAY, tv.supported_features)
            self.assertIn(Feature.SELECT_SOURCE, tv.supported_features)
            tv.turn_on()
            power.assert_called_once_with(on=True)
            select.assert_not_called()
