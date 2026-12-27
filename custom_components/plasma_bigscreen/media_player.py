"""Represent a single local CEC television."""

from datetime import UTC, datetime, timedelta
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
from .client import desktop, read, set_power

SCAN_INTERVAL = timedelta(seconds=5)
POWER = MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
ACTIONS = {
    "Play": MediaPlayerEntityFeature.PLAY,
    "Pause": MediaPlayerEntityFeature.PAUSE,
    "Next": MediaPlayerEntityFeature.NEXT_TRACK,
    "Previous": MediaPlayerEntityFeature.PREVIOUS_TRACK,
    "SetPosition": MediaPlayerEntityFeature.SEEK,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [BigscreenTV(track_focus=entry.options.get("track_focus", False))],
        update_before_add=True,
    )


class BigscreenTV(MediaPlayerEntity):
    """HA runs synchronous update() in its executor, not the event loop."""

    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_supported_features = POWER
    _session: dict | None = None
    _attr_has_entity_name = True
    _attr_name = None
    _attr_unique_id = f"{DOMAIN}_tv"
    _attr_device_info = DeviceInfo(
        identifiers={(DOMAIN, DOMAIN)}, name="Plasma Bigscreen"
    )

    def __init__(self, *, track_focus: bool = False) -> None:
        self._track_focus = track_focus

    def turn_on(self) -> None:
        self._set_power(on=True)

    def turn_off(self) -> None:
        self._set_power(on=False)

    def _set_power(self, *, on: bool) -> None:
        try:
            set_power(on=on)
        except (OSError, SubprocessError) as err:
            raise HomeAssistantError("Could not confirm the TV power command") from err

    def media_play(self) -> None:
        self._command("Play")

    def media_pause(self) -> None:
        self._command("Pause")

    def media_next_track(self) -> None:
        self._command("Next")

    def media_previous_track(self) -> None:
        self._command("Previous")

    def media_seek(self, position: float) -> None:
        self._command("SetPosition", position)

    def _command(self, action: str, position: float | None = None) -> None:
        session = self._session
        if not session or action not in session["controls"]:
            raise HomeAssistantError("No matching player for this action")
        try:
            status = read()
            if status.power != 0 or not status.active:
                raise HomeAssistantError("Bigscreen is not active")
            desktop(
                track_focus=self._track_focus,
                command={
                    "app_id": self.app_id,
                    "command": action,
                    "position": position,
                    "owner": session["owner"],
                    "track": session["track"],
                },
            )
        except (OSError, SubprocessError, ValueError) as err:
            raise HomeAssistantError(
                "Player changed or did not accept the action"
            ) from err

    def _set_session(self, session: dict | None, focus: str | None = None) -> None:
        values = session or {}
        if session != self._session:
            self._attr_media_position_updated_at = (
                datetime.now(UTC) if values.get("position") is not None else None
            )
        self._session = session
        self._attr_app_id = focus
        self._attr_app_name = values.get("name") or (
            "Plasma Bigscreen" if focus == "plasmashell" else focus
        )
        self._attr_media_title = values.get("title")
        self._attr_media_artist = values.get("artist")
        self._attr_media_duration = values.get("duration")
        self._attr_media_position = values.get("position")
        features = POWER
        for action in values.get("controls", []):
            features |= ACTIONS[action]
        self._attr_supported_features = features
        if session:
            self._attr_state = MediaPlayerState(session["status"])

    def update(self) -> None:
        try:
            status = read()
        except (OSError, SubprocessError):
            self._set_session(None)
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
        focus = session = None
        if status.power == 0 and status.active:
            try:
                focus, session = desktop(track_focus=self._track_focus)
            except (OSError, SubprocessError, ValueError):
                # The TV and power controls must work even without MPRIS.
                pass
        self._set_session(session, focus)
