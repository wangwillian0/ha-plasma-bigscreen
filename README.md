# Plasma Bigscreen for Home Assistant

Monitor, wake and put a TV connected to KDE Plasma Bigscreen into standby. Bigscreen owns HDMI-CEC, so the TV remote can keep working while Home Assistant reads status. No MQTT, second CEC adapter or custom background daemon.

**Experimental.** One local TV, one `media_player` entity. It reports `on` or `off` plus `active_source` (whether Bigscreen considers itself the active source). Transitions and indeterminate replies are `unknown`; a lost connection is `unavailable`. Power state comes from the TV, not from the last command. During wake it can take a polling interval (15 seconds) to settle. No application activity is collected.

Use `media_player.turn_off` for standby or `media_player.turn_on` for wake. The integration targets the TV only and never broadcasts standby, toggles power or explicitly selects an input. Some TVs may switch inputs automatically when woken. A command acknowledgement is not confirmation that a picture is visible.

## Requirements

- A Linux desktop running Plasma Bigscreen with CEC enabled, its input handler and a working TV connection. The required methods are present in the upstream Plasma Bigscreen 6.8 source. Check capabilities rather than assuming every distribution enables CEC.
- Home Assistant Container on **the same machine** with `/usr/bin/dbus-send`. No remote host or Home Assistant OS support is claimed.
- A desktop user session with systemd and `xdg-dbus-proxy`. The proxy, not the read-only mount, limits which methods can be called. Do not mount the unrestricted desktop bus.

## Local development setup

1. Review `host/plasma-bigscreen-proxy.service`. Anyone with access to the proxy can issue both power methods, including with other CEC addresses: the filter restricts methods, not arguments. If migrating from the status-only prototype, disable and remove the old `plasma-bigscreen-status.service` unit first. Never run both against the same socket. From the checkout, as the desktop user:

   ```sh
   install -Dm644 host/plasma-bigscreen-proxy.service "$HOME/.config/systemd/user/plasma-bigscreen-proxy.service"
   systemctl --user daemon-reload
   systemctl --user enable --now plasma-bigscreen-proxy.service
   test -S "$XDG_RUNTIME_DIR/plasma-bigscreen/bus"
   ```

2. Bind the dedicated directory into the container. Set `BIGSCREEN_RUNTIME` to the desktop user's runtime directory in your local Compose environment. Start the proxy first. Do not mount a single socket; the proxy may replace it.

   ```yaml
   volumes:
     - type: bind
       source: ${BIGSCREEN_RUNTIME:?set the desktop runtime directory}/plasma-bigscreen
       target: /run/plasma-bigscreen
       read_only: true
       bind:
         create_host_path: false
   ```

   Use a trusted directory owned by the desktop user (mode `0700`). The integration rejects group- or world-writable proxy directories. The client must run with the matching UID. In a root container only the short-lived D-Bus client drops to the directory owner's non-root UID/GID, with no supplementary groups. This requires SETUID and SETGID. Do not make the container privileged. If the session recreates the directory, recreate the container mount. Check permission and user namespace mappings if setup fails.

3. Copy **only** `custom_components/plasma_bigscreen` into the configuration's `custom_components` directory, recreate the container with the mount and select **Settings → Devices & services → Add integration → Plasma Bigscreen**. Confirm the local connection.
4. To remove it, remove the integration, component and mount, then disable the dedicated user service with `systemctl --user disable --now plasma-bigscreen-proxy.service` and remove its unit file.

## Development

Use a locally available Home Assistant image (`HA_IMAGE`). Run offline tests from the repository root; they require no TV or proxy:

```sh
docker run --rm --network none --cap-drop ALL --read-only \
  -v "$PWD/custom_components:/lab/custom_components:ro" -v "$PWD/tests:/lab/tests:ro" \
  -w /lab --entrypoint python "$HA_IMAGE" -B -m unittest discover -s tests -v
```

The lifecycle test verifies the power feature flags without sending power commands. With a working proxy, run it **only** in a disposable configuration. It creates and unloads a real config entry, checks the device and TV state, and reloads it. An isolated network may cause unrelated discovery warnings.

```sh
docker run --rm --network none --read-only --cap-drop ALL --cap-add SETUID --cap-add SETGID \
  --tmpfs /config --tmpfs /tmp -w /config \
  -v "$XDG_RUNTIME_DIR/plasma-bigscreen:/run/plasma-bigscreen:ro" \
  -v "$PWD/custom_components:/config/custom_components:ro" -v "$PWD/tests:/tests:ro" \
  --entrypoint python "$HA_IMAGE" -B /tests/smoke.py
```

## HACS and roadmap

This is not a published HACS release. HACS would distribute the integration only; desktop setup is separate. Before publication, choose a license and public owner, set `codeowners`, `documentation` and `issue_tracker` in the component manifest, add a GitHub description and topics, and validate installation from a fresh checkout. See the [HACS requirements](https://www.hacs.xyz/docs/publish/integration/).

See [design and trade-offs](docs/design.md) for the adapter sharing constraints and the limits of power control.
