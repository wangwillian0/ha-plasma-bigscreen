"""Report only capability and presence flags from the last HA observation."""

from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import DOMAIN


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, bool]:
    """Do not query the desktop or export identifiers, history or media."""
    result = {
        "track_focus": entry.options.get("track_focus") is True,
        "allow_source": entry.options.get("allow_source") is True,
        "allow_volume": entry.options.get("allow_volume") is True,
        "available": False,
    }
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    for entity in entities:
        if entity.unique_id != f"{DOMAIN}_tv":
            continue
        state = hass.states.get(entity.entity_id)
        if state is None or state.state == STATE_UNAVAILABLE:
            break
        attrs = state.attributes
        result.update(
            available=True,
            active_source=attrs.get("active_source") is True,
            focus_present=bool(attrs.get("app_id")),
            media_present=state.state in ("playing", "paused"),
            source_selector_present=bool(attrs.get("source_list")),
            volume_steps_present=bool(
                attrs.get("supported_features", 0)
                & MediaPlayerEntityFeature.VOLUME_STEP
            ),
        )
        break
    return result
