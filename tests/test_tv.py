"""Test the state exposed to HA, not a real desktop."""

import subprocess
import unittest
from unittest.mock import patch

from homeassistant.components.media_player import MediaPlayerEntityFeature as Feature
from homeassistant.exceptions import HomeAssistantError

from custom_components.plasma_bigscreen import media_player as mp
from custom_components.plasma_bigscreen.client import Snapshot


class TestTV(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(mp, "desktop", return_value=(None, None)))

    def test_explicit_power_uses_tv_only_and_waits_for_readback(self):
        tv = mp.BigscreenTV()
        self.assertIn(Feature.TURN_OFF, tv.supported_features)
        self.assertIn(Feature.TURN_ON, tv.supported_features)
        with patch.object(mp, "read", return_value=Snapshot(0, True)):
            tv.update()
        with patch(
            "custom_components.plasma_bigscreen.client._call",
            return_value="boolean true",
        ) as call:
            tv.turn_off()
            call.assert_called_once_with("sendStandby", "int32:0")
            self.assertEqual(tv.state, "on")
            call.reset_mock()
            tv.turn_on()
            call.assert_called_once_with("sendImageViewOn", "int32:0")

    def test_failed_command_does_not_retry_or_claim_success(self):
        tv = mp.BigscreenTV()
        for reply in (
            "boolean false",
            "invalid",
            OSError(),
            subprocess.TimeoutExpired("call", 5),
        ):
            with (
                self.subTest(reply=reply),
                patch(
                    "custom_components.plasma_bigscreen.client._call",
                    side_effect=[reply],
                ) as call,
            ):
                with self.assertRaises(HomeAssistantError):
                    tv.turn_off()
                call.assert_called_once_with("sendStandby", "int32:0")

    def test_power_and_recovery(self):
        tv = mp.BigscreenTV()
        self.assertEqual(tv.device_class, "tv")
        self.assertTrue(tv.should_poll)
        observations = [
            Snapshot(0, True),
            OSError(),
            subprocess.TimeoutExpired("read", 5),
            Snapshot(1, False),
            Snapshot(153, False),
            Snapshot(2, True),
            Snapshot(3, False),
            Snapshot(0, False),
        ]
        with patch.object(mp, "read", side_effect=observations):
            tv.update()
            self.assertTrue(tv.available)
            self.assertEqual(tv.state, "on")
            self.assertTrue(tv.extra_state_attributes["active_source"])
            for _ in range(2):
                tv.update()
                self.assertFalse(tv.available)
                self.assertIsNone(tv.state)
                self.assertFalse(tv.extra_state_attributes)
            tv.update()
            self.assertTrue(tv.available)
            self.assertEqual(tv.state, "off")
            for _ in range(3):
                tv.update()
                self.assertIsNone(tv.state)
            tv.update()
            self.assertEqual(tv.state, "on")
            self.assertFalse(tv.extra_state_attributes["active_source"])
