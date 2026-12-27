"""Test the state exposed to HA, not a real desktop."""

import subprocess
import unittest
from unittest.mock import patch

from custom_components.plasma_bigscreen import media_player as mp
from custom_components.plasma_bigscreen.reader import Snapshot


class TestTV(unittest.TestCase):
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
