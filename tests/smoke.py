"""Read-only checks for an empty, disposable HA configuration."""

import asyncio
from pathlib import Path

from homeassistant import bootstrap, runner
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.helpers import device_registry, entity_registry

DOMAIN = "plasma_bigscreen"


def write_config():
    path = Path("/config/configuration.yaml")
    with path.open("x") as stream:
        stream.write(
            "homeassistant:\n  name: Lab\n  time_zone: UTC\n  latitude: 0\n  longitude: 0\n  elevation: 0\n  unit_system: metric\n"
        )


async def main():
    hass = await bootstrap.async_setup_hass(
        runner.RuntimeConfig(config_dir="/config", skip_pip=True)
    )
    assert hass and not hass.config.safe_mode
    try:
        await hass.async_start()
        flows = hass.config_entries.flow
        form = await flows.async_init(DOMAIN, context={"source": "user"})
        assert form["type"] == "form", form["type"]
        result = await flows.async_configure(form["flow_id"], {})
        assert result["type"] == "create_entry", result.get("errors")
        entry = result["result"]
        await hass.async_block_till_done()
        registry = entity_registry.async_get(hass)
        records = entity_registry.async_entries_for_config_entry(
            registry, entry.entry_id
        )
        assert len(records) == 1, entry.state
        record = records[0]
        assert device_registry.async_get(hass).async_get(record.device_id)
        state = hass.states.get(record.entity_id)
        assert state and state.state in ("on", "off", "unknown", "playing", "paused")
        assert state.attributes["device_class"] == "tv"
        assert isinstance(state.attributes["active_source"], bool)
        features = MediaPlayerEntityFeature(state.attributes["supported_features"])
        assert MediaPlayerEntityFeature.TURN_ON in features
        assert MediaPlayerEntityFeature.TURN_OFF in features
        if state.state in ("playing", "paused"):
            assert state.attributes["active_source"] and state.attributes.get(
                "app_name"
            )
            print("Media session visible", flush=True)
        print("TV registration and status checks passed", flush=True)
        assert not entry.options.get("track_focus", False)
        assert "app_id" not in state.attributes
        assert entry.supports_options, "Missing focus options"
        for enabled in (True, False):
            options = hass.config_entries.options
            form = await options.async_init(entry.entry_id, context={"source": "user"})
            assert form["type"] == "form"
            result = await options.async_configure(
                form["flow_id"], {"track_focus": enabled}
            )
            assert result["type"] == "create_entry"
            await hass.async_block_till_done()
            assert entry.options["track_focus"] is enabled
            current = hass.states.get(record.entity_id)
            assert current.state != "unavailable"
            if not enabled:
                assert "app_id" not in current.attributes
            elif current.attributes.get("app_id"):
                print("Foreground ID received", flush=True)
        print("Focus opt-in, reload and opt-out passed", flush=True)
        duplicate = await flows.async_init(DOMAIN, context={"source": "user"})
        assert duplicate["type"] == "abort"
        unloaded = await hass.config_entries.async_unload(entry.entry_id)
        assert unloaded
        # Unloading preserves the registry entry as an unavailable placeholder.
        inactive = hass.states.get(record.entity_id)
        assert inactive.state == "unavailable" and inactive.attributes["restored"]
        loaded = await hass.config_entries.async_setup(entry.entry_id)
        assert loaded
        await hass.async_block_till_done()
        assert hass.states.get(record.entity_id).state != "unavailable"
        print("Duplicate blocked; unload and reload passed", flush=True)
    finally:
        await hass.async_stop()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization: this test requires assertions")
    write_config()
    asyncio.run(main())
