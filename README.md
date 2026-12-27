# Plasma Bigscreen for Home Assistant

Read the power state of a TV connected to KDE Plasma Bigscreen. Bigscreen owns HDMI-CEC, so the TV remote can keep working while Home Assistant reads status. No MQTT, second CEC adapter or custom background daemon.

**Experimental, read-only.** One local TV, one `media_player` entity. It reports `on` or `off` plus `active_source` (whether Bigscreen considers itself the active source). Transitions and indeterminate replies are `unknown`; a lost connection is `unavailable`. It does not send commands or collect application activity.

## Requirements

- A Linux desktop running Plasma Bigscreen with CEC enabled, its input handler and a working TV connection. The required methods are present in the upstream Plasma Bigscreen 6.8 source. Check capabilities rather than assuming every distribution enables CEC.
- Home Assistant Container on **the same machine** with `/usr/bin/dbus-send`. No remote host or Home Assistant OS support is claimed.
- A desktop user session with systemd and `xdg-dbus-proxy`. The proxy, not the read-only mount, limits which methods can be called. Do not mount the unrestricted desktop bus.

## Local development setup

1. Review `host/plasma-bigscreen-status.service`. From the checkout, as the desktop user:

   ```sh
   install -Dm644 host/plasma-bigscreen-status.service "$HOME/.config/systemd/user/plasma-bigscreen-status.service"
   systemctl --user daemon-reload
   systemctl --user enable --now plasma-bigscreen-status.service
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
4. To remove it, remove the integration, component and mount, then disable the dedicated user service with `systemctl --user disable --now plasma-bigscreen-status.service` and remove its unit file.

## Development

Use a locally available Home Assistant image (`HA_IMAGE`). Run offline tests from the repository root; they require no TV or proxy:

```sh
docker run --rm --network none --cap-drop ALL --read-only \
  -v "$PWD/custom_components:/lab/custom_components:ro" -v "$PWD/tests:/lab/tests:ro" \
  -w /lab --entrypoint python "$HA_IMAGE" -B -m unittest discover -s tests -v
```

With a working read-only proxy, run the lifecycle test **only** in a disposable configuration. It creates and unloads a real config entry, checks the device and TV state, and reloads it. An isolated network may cause unrelated discovery warnings.

```sh
docker run --rm --network none --read-only --cap-drop ALL --cap-add SETUID --cap-add SETGID \
  --tmpfs /config --tmpfs /tmp -w /config \
  -v "$XDG_RUNTIME_DIR/plasma-bigscreen:/run/plasma-bigscreen:ro" \
  -v "$PWD/custom_components:/config/custom_components:ro" -v "$PWD/tests:/tests:ro" \
  --entrypoint python "$HA_IMAGE" -B /tests/smoke.py
```

## HACS and roadmap

This is not a published HACS release. HACS would distribute the integration only; desktop setup is separate. Before publication, choose a license and public owner, set `codeowners`, `documentation` and `issue_tracker` in the component manifest, add a GitHub description and topics, and validate installation from a fresh checkout. See the [HACS requirements](https://www.hacs.xyz/docs/publish/integration/).

See [design and trade-offs](docs/design.md) for why this version only reads status and how to add controls without sharing the adapter.
