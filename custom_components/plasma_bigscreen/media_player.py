"""Represent a single local CEC television."""

from datetime import timedelta
from subprocess import SubprocessError

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DOMAIN
from .client import read, set_power

SCAN_INTERVAL = timedelta(seconds=15)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([BigscreenTV()], update_before_add=True)


class BigscreenTV(MediaPlayerEntity):
    """HA runs synchronous update() in its executor, not the event loop."""

    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
    )
    _attr_has_entity_name = True
    _attr_name = None
    _attr_unique_id = f"{DOMAIN}_tv"
    _attr_device_info = DeviceInfo(
        identifiers={(DOMAIN, DOMAIN)}, name="Plasma Bigscreen"
    )

    def turn_on(self) -> None:
        self._set_power(on=True)

    def turn_off(self) -> None:
        self._set_power(on=False)

    def _set_power(self, *, on: bool) -> None:
        try:
            set_power(on=on)
        except (OSError, SubprocessError) as err:
            raise HomeAssistantError("Could not confirm the TV power command") from err

    def update(self) -> None:
        try:
            status = read()
        except (OSError, SubprocessError):
            self._attr_available = False
            self._attr_state = None
            self._attr_extra_state_attributes = {}
            return
        self._attr_available = True
        # Transitional and unknown replies are not evidence of standby.
        self._attr_state = {0: MediaPlayerState.ON, 1: MediaPlayerState.OFF}.get(
            status.power
        )
        self._attr_extra_state_attributes = {"active_source": status.active}
