"""Read-only checks for an empty, disposable HA configuration."""

import argparse
import asyncio
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from homeassistant import bootstrap, loader, runner
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.helpers import device_registry, entity_registry

DOMAIN = "plasma_bigscreen"


def write_config():
    path = Path("/config/configuration.yaml")
    with path.open("x") as stream:
        stream.write(
            "homeassistant:\n  name: Lab\n  time_zone: UTC\n  latitude: 0\n  longitude: 0\n  elevation: 0\n  unit_system: metric\n"
        )


async def main(offline: bool):
    hass = await bootstrap.async_setup_hass(
        runner.RuntimeConfig(config_dir="/config", skip_pip=True)
    )
    assert hass and not hass.config.safe_mode
    fixtures = ExitStack()
    try:
        await hass.async_start()
        integration = await loader.async_get_integration(hass, DOMAIN)
        assert integration.categories == ["media_entertainment.tv_streaming"]
        assert integration.connectivity == ["host"]
        flows = hass.config_entries.flow
        form = await flows.async_init(DOMAIN, context={"source": "user"})
        assert form["type"] == "form", form["type"]
        if offline:
            from custom_components.plasma_bigscreen import client, media_player

            # Never contact a desktop, even when a mount is present by mistake.
            call = fixtures.enter_context(patch.object(client, "_call"))
            fixtures.enter_context(
                patch.object(
                    media_player,
                    "desktop",
                    side_effect=lambda track_focus: (
                        "org.example.Player" if track_focus else None,
                        None,
                    ),
                )
            )
            for key in ("missing_mount", "cec_disconnected"):
                call.side_effect = (
                    client.ConnectionIssue(key) if key == "missing_mount" else None
                )
                call.return_value = "boolean false"
                failed = await flows.async_configure(form["flow_id"], {})
                assert failed["type"] == "form" and failed["errors"] == {"base": key}
                assert not hass.config_entries.async_entries(DOMAIN)
            replies = {
                "isCecControllerConnected": "boolean true",
                "queryDevicePowerStatus": "int32 0",
                "isActiveSource": "boolean true",
            }
            call.side_effect = lambda method, *args: replies[method]
        result = await flows.async_configure(form["flow_id"], {})
        assert result["type"] == "create_entry", result.get("errors")
        if offline:
            print("Offline setup failures recovered on the original form", flush=True)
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
        from custom_components.plasma_bigscreen.diagnostics import (
            async_get_config_entry_diagnostics,
        )

        for enabled in (True, False):
            options = hass.config_entries.options
            form = await options.async_init(entry.entry_id, context={"source": "user"})
            assert form["type"] == "form"
            settings = {"track_focus": enabled}
            if offline:
                assert "allow_volume" in form["data_schema"].schema
                settings.update(allow_source=enabled, allow_volume=enabled)
            result = await options.async_configure(form["flow_id"], settings)
            assert result["type"] == "create_entry"
            await hass.async_block_till_done()
            assert entry.options["track_focus"] is enabled
            current = hass.states.get(record.entity_id)
            assert current.state != "unavailable"
            if not enabled:
                assert "app_id" not in current.attributes
            elif offline:
                assert current.attributes["app_id"] == "org.example.Player"
            elif current.attributes.get("app_id"):
                print("Foreground ID received", flush=True)
            report = await async_get_config_entry_diagnostics(hass, entry)
            assert report["available"] and report["track_focus"] is enabled
            assert report["focus_present"] == bool(current.attributes.get("app_id"))
            for key in (
                "allow_source",
                "source_selector_present",
                "allow_volume",
                "volume_steps_present",
            ):
                assert report[key] is (offline and enabled), key
            if offline and enabled:
                replies.update(
                    sendActiveSource="boolean true",
                    sendVolumeDown="int32 127",
                    sendVolumeUp="int32 127",
                )
                for action, data in (
                    ("select_source", {"source": "Plasma Bigscreen"}),
                    ("volume_down", {}),
                    ("volume_up", {}),
                ):
                    await hass.services.async_call(
                        "media_player",
                        action,
                        {"entity_id": record.entity_id, **data},
                        blocking=True,
                    )
                assert [
                    c.args for c in call.call_args_list if c.args[0].startswith("send")
                ] == [("sendActiveSource",), ("sendVolumeDown",), ("sendVolumeUp",)]
                print("Offline source and both volume services passed", flush=True)
                from homeassistant.helpers.entity_component import async_update_entity

                for code, expected in ((1, "off"), (3, "unknown")):
                    replies["queryDevicePowerStatus"] = f"int32 {code}"
                    await async_update_entity(hass, record.entity_id)
                    transient = hass.states.get(record.entity_id)
                    assert transient.state == expected
                    assert "app_id" not in transient.attributes
                    assert "source_list" not in transient.attributes
                    flags = MediaPlayerEntityFeature(
                        transient.attributes["supported_features"]
                    )
                    assert MediaPlayerEntityFeature.VOLUME_STEP not in flags
                    assert MediaPlayerEntityFeature.TURN_ON in flags
                call.reset_mock()
                replies["sendImageViewOn"] = "boolean true"
                await hass.services.async_call(
                    "media_player",
                    "turn_on",
                    {"entity_id": record.entity_id},
                    blocking=True,
                )
                assert [
                    c.args for c in call.call_args_list if c.args[0].startswith("send")
                ] == [("sendImageViewOn", "int32:0")]
                assert hass.states.get(record.entity_id).state == "unknown"
                replies["queryDevicePowerStatus"] = "int32 0"
                await async_update_entity(hass, record.entity_id)
                assert hass.states.get(record.entity_id).state == "on"
                print(
                    "Offline off -> unknown -> explicit wake -> observed on passed",
                    flush=True,
                )
            assert all(isinstance(value, bool) for value in report.values())
        print("Focus opt-in, reload, opt-out and diagnostic flags passed", flush=True)
        duplicate = await flows.async_init(DOMAIN, context={"source": "user"})
        assert duplicate["type"] == "abort"
        assert duplicate["reason"] == "single_instance_allowed", duplicate["reason"]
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
        try:
            await hass.async_stop()
        finally:
            fixtures.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization: this test requires assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--offline", action="store_true", help="Use synthetic observations only"
    )
    args = parser.parse_args()
    write_config()
    # The disposable container has only loopback; avoid multicast on a missing NIC.
    with patch(
        "homeassistant.components.zeroconf._async_get_zc_args",
        return_value={"interfaces": []},
    ):
        asyncio.run(main(args.offline))
