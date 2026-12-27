# Plasma Bigscreen for Home Assistant

Monitor, wake and put a TV connected to KDE Plasma Bigscreen into standby. Bigscreen owns HDMI-CEC, so the TV remote can keep working while Home Assistant reads status. No MQTT, second CEC adapter or custom background daemon.

**Experimental.** One local TV, one `media_player` entity. It reports `on` or `off` plus `active_source` (whether Bigscreen considers itself the active source). Transitions and indeterminate replies are `unknown`; a lost connection is `unavailable`. Power state comes from the TV, not from the last command. Allow one polling interval (five seconds) for changes to appear.

## Desktop playback (optional)

When the TV is on and Bigscreen is the active source, the same entity can report `playing` or `paused`, player name, title, artist, duration and position. It offers play, pause, seek, next and previous only when the player advertises them. These are desktop MPRIS sessions, not TV-native apps or a guarantee that a window is in front. A background player or a lingering paused session can appear. The integration prefers one playing session over paused sessions, excludes KDE Connect, and does not guess when multiple players tie. Missing session data does not disable TV power.

**Privacy:** the supplied proxy unit enables media access. Titles and artists may be stored in HA history. The component does not forward artwork paths, media URLs or window titles. For power only, keep the previous proxy policy or omit the `org.mpris.MediaPlayer2.*` rules (end the previous line without a continuation). When upgrading, update and restart the host proxy too; HACS cannot change a desktop service.

Use `media_player.turn_off` for standby or `media_player.turn_on` for wake. Power actions target the TV only. The integration never broadcasts standby, toggles power or explicitly selects an input. Some TVs may switch inputs automatically when woken. A command acknowledgement is not confirmation that a picture is visible.

## Requirements

- A Linux desktop running Plasma Bigscreen with CEC enabled, its input handler and a working TV connection. The required methods are present in the upstream Plasma Bigscreen 6.8 source. Check capabilities rather than assuming every distribution enables CEC.
- Home Assistant Container on **the same machine** with `/usr/bin/dbus-send`. No remote host or Home Assistant OS support is claimed.
- A desktop user session with systemd and `xdg-dbus-proxy`. The proxy, not the read-only mount, limits which methods can be called. Do not mount the unrestricted desktop bus.

## Local development setup

1. Review `host/plasma-bigscreen-proxy.service`. Clients with access to this socket can read MPRIS properties and invoke the permitted transport actions on any matching player, including those ignored by the integration. They can also invoke both power methods with other CEC addresses: the filter restricts methods, not arguments. If migrating from the status-only prototype, disable and remove the old `plasma-bigscreen-status.service` unit first. Never run both against the same socket. From the checkout, as the desktop user:

   ```sh
   install -Dm644 host/plasma-bigscreen-proxy.service "$HOME/.config/systemd/user/plasma-bigscreen-proxy.service"
   systemctl --user daemon-reload
   systemctl --user enable plasma-bigscreen-proxy.service
   systemctl --user restart plasma-bigscreen-proxy.service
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
