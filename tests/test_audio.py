"""Fixed, optional, single-step CEC audio. No hardware required."""

import subprocess
import unittest
from unittest.mock import patch

from homeassistant.components.media_player import MediaPlayerEntityFeature as Feature
from homeassistant.exceptions import HomeAssistantError

from custom_components.plasma_bigscreen import client
from custom_components.plasma_bigscreen import media_player as mp


class TestAudio(unittest.TestCase):
    def test_volume_step_dispatch_is_not_a_level_measurement(self):
        for up, method in ((True, "sendVolumeUp"), (False, "sendVolumeDown")):
            for reply in ("int32 127", "int32 22", "int32 138"):
                with patch.object(client, "_call", return_value=reply) as call:
                    self.assertIsNone(client.step_volume(up=up))
                    call.assert_called_once_with(method)
        for failure in (
            "boolean true",
            "int32 257",
            "int32 -1",
            "int32 22 extra",
            subprocess.TimeoutExpired("step", 5),
        ):
            with patch.object(client, "_call", side_effect=[failure]) as call:
                with self.assertRaises((OSError, subprocess.SubprocessError)):
                    client.step_volume(up=False)
                call.assert_called_once_with("sendVolumeDown")

    def test_opt_in_only_and_active_input_required(self):
        with (
            patch.object(mp, "read", return_value=client.Snapshot(0, True)) as read,
            patch.object(mp, "desktop", return_value=(None, None)),
            patch.object(client, "_call", return_value="int32 127") as send,
        ):
            tv = mp.BigscreenTV()
            tv.update()
            self.assertNotIn(Feature.VOLUME_STEP, tv.supported_features)
            with self.assertRaises(HomeAssistantError):
                tv.volume_up()
            tv = mp.BigscreenTV(allow_volume=True, allow_source=True)
            tv.update()
            self.assertIn(Feature.VOLUME_STEP, tv.supported_features)
            self.assertNotIn(Feature.VOLUME_SET, tv.supported_features)
            self.assertNotIn(Feature.VOLUME_MUTE, tv.supported_features)
            self.assertIsNone(tv.volume_level)
            self.assertIsNone(tv.is_volume_muted)
            send.assert_not_called()
            tv.volume_down()
            tv.volume_up()
            self.assertEqual(
                [c.args[0] for c in send.call_args_list],
                ["sendVolumeDown", "sendVolumeUp"],
            )
            for outcome in (
                client.Snapshot(0, False),
                client.Snapshot(1, True),
                client.Snapshot(153, True),
                OSError(),
            ):
                read.side_effect = [outcome, outcome]
                with self.assertRaises(HomeAssistantError):
                    tv.volume_down()
                tv.update()
                self.assertNotIn(Feature.VOLUME_STEP, tv.supported_features)
            self.assertEqual(send.call_count, 2)

    def test_denied_volume_does_not_disable_source_or_media(self):
        tv = mp.BigscreenTV(allow_volume=True, allow_source=True)
        with (
            patch.object(mp, "read", return_value=client.Snapshot(0, True)),
            patch.object(
                mp,
                "desktop",
                return_value=(None, {"controls": ["Pause"], "status": "playing"}),
            ),
            patch.object(
                client, "_call", side_effect=client.ControlDeniedError()
            ) as send,
        ):
            tv.update()
            with self.assertRaises(HomeAssistantError):
                tv.volume_down()
            tv.update()
            self.assertNotIn(Feature.VOLUME_STEP, tv.supported_features)
            self.assertIn(Feature.SELECT_SOURCE, tv.supported_features)
            self.assertIn(Feature.PAUSE, tv.supported_features)
            send.assert_called_once_with("sendVolumeDown")
