"""Diagnostics use a fixed allowlist, never raw state or config data."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from homeassistant.helpers import entity_registry as er

from custom_components.plasma_bigscreen import diagnostics


class TestDiagnostics(unittest.IsolatedAsyncioTestCase):
    async def test_only_presence_flags_from_the_registered_tv(self):
        hass = Mock()
        entry = SimpleNamespace(
            entry_id="test",
            data={"private": "value"},
            options={"track_focus": True, "unrelated": "private"},
        )
        entity = SimpleNamespace(
            entity_id="media_player.renamed", unique_id="plasma_bigscreen_tv"
        )
        attrs = {
            "active_source": True,
            "app_id": "org.example.Private",
            "app_name": "Private",
            "media_title": "Private",
            "media_artist": "Private",
            "media_position": 14,
        }
        hass.states.get.return_value = SimpleNamespace(
            state="playing", attributes=attrs
        )
        with (
            patch.object(er, "async_get", return_value=Mock()),
            patch.object(
                er, "async_entries_for_config_entry", return_value=[entity]
            ) as entries,
        ):
            result = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
            hass.states.get.assert_called_once_with(entity.entity_id)
            self.assertEqual(entries.call_args.args[1], entry.entry_id)
            self.assertEqual(
                result,
                {
                    "track_focus": True,
                    "allow_source": False,
                    "allow_volume": False,
                    "available": True,
                    "active_source": True,
                    "focus_present": True,
                    "media_present": True,
                    "source_selector_present": False,
                    "volume_steps_present": False,
                },
            )
            for absent in (
                None,
                SimpleNamespace(state="unavailable", attributes=attrs),
            ):
                hass.states.get.return_value = absent
                self.assertEqual(
                    await diagnostics.async_get_config_entry_diagnostics(hass, entry),
                    {
                        "track_focus": True,
                        "allow_source": False,
                        "allow_volume": False,
                        "available": False,
                    },
                )
            entries.return_value = []
            hass.states.get.reset_mock()
            self.assertFalse(
                (await diagnostics.async_get_config_entry_diagnostics(hass, entry))[
                    "available"
                ]
            )
            hass.states.get.assert_not_called()
            hass.async_add_executor_job.assert_not_called()
