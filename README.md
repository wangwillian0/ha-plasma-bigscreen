# Plasma Bigscreen for Home Assistant

Monitor, wake and put a TV connected to KDE Plasma Bigscreen into standby. Bigscreen owns HDMI-CEC, so the TV remote can keep working while Home Assistant reads status. No MQTT, second CEC adapter or custom background daemon.

**Experimental.** One local TV, one `media_player` entity. It reports `on` or `off` plus `active_source` (whether Bigscreen considers itself the active source). Transitional and indeterminate replies from Bigscreen are `unknown`; a lost connection is `unavailable`. The integration reads power from Bigscreen rather than assuming a command succeeded. Bigscreen can report standby before the TV finishes shutting down. Allow one polling interval (five seconds) for changes to appear.

## Desktop playback (optional)

When the TV is on and Bigscreen is the active source, the same entity can report `playing` or `paused`, player name, title, artist, duration and position. It offers play, pause, seek, next and previous only when the player advertises them. By default these are desktop MPRIS sessions, not TV-native apps or a guarantee that a window is in front. A background player or a lingering paused session can appear. The integration prefers one playing session over paused sessions, excludes KDE Connect, and does not guess when multiple players tie. Missing session data does not disable TV power.

**Privacy:** the supplied proxy unit enables media access. Titles and artists may be stored in HA history. The component does not forward artwork paths, media URLs or window titles. For power only, keep the previous power-only proxy policy or omit the `--see`, `--own` and `org.mpris.MediaPlayer2.*` rules (end the final rule without a continuation). When upgrading, update and restart the host proxy too; HACS cannot change a desktop service.

Use `media_player.turn_off` for standby or `media_player.turn_on` for wake. Power actions target the TV only. The integration never broadcasts standby, toggles power or explicitly selects an input. Some TVs may switch inputs automatically when woken. A command acknowledgement is not confirmation that a picture is visible.

## Requirements

- A Linux desktop running Plasma Bigscreen with CEC enabled, its input handler and a working TV connection. The required methods are present in the upstream Plasma Bigscreen 6.8 source. Check capabilities rather than assuming every distribution enables CEC.
- Home Assistant Container on **the same machine** with `/usr/bin/dbus-send`. No remote host or Home Assistant OS support is claimed.
- A desktop user session with systemd and `xdg-dbus-proxy`. The proxy, not the read-only mount, limits which methods can be called. Do not mount the unrestricted desktop bus.

## Installation

HACS installs the component, not the host service or the container mount. Complete both steps below before adding the integration. If upgrading from a runtime-directory mount, update the service **and** the bind source, then recreate the HA container. An existing config entry does not need to be removed.

1. Review `host/plasma-bigscreen-proxy.service`. Clients with access to this socket can read MPRIS properties and invoke the permitted transport actions on any matching player, including those ignored by the integration. They can also invoke both power methods with other CEC addresses: the filter restricts methods, not arguments. If migrating from the status-only prototype, disable and remove the old `plasma-bigscreen-status.service` unit first. Never run both against the same socket. From the checkout, as the desktop user:

   ```sh
   export BIGSCREEN_PROXY_DIR="$HOME/.local/state/ha-bigscreen-proxy"
   install -d -m 0700 "$BIGSCREEN_PROXY_DIR"
   install -Dm644 host/plasma-bigscreen-proxy.service "$HOME/.config/systemd/user/plasma-bigscreen-proxy.service"
   systemctl --user daemon-reload
   systemctl --user enable plasma-bigscreen-proxy.service
   systemctl --user restart plasma-bigscreen-proxy.service
   test -S "$BIGSCREEN_PROXY_DIR/bus"
   ```

2. Bind the dedicated directory into the HA container. In the Compose project's local `.env`, set `BIGSCREEN_PROXY_DIR` to the **absolute path** printed by `printf '%s\n' "$BIGSCREEN_PROXY_DIR"` in the desktop shell. Use the same directory as the unit, not a generic state or configuration directory. The directory persists across logouts, so Docker can mount it before the desktop starts. Mount the directory, not `bus`: the proxy replaces the socket when it restarts.

   ```yaml
   volumes:
     - type: bind
       source: ${BIGSCREEN_PROXY_DIR:?set the dedicated proxy directory}
       target: /run/plasma-bigscreen
       read_only: true
       bind:
         create_host_path: false
   ```

   Use a trusted directory owned by the desktop user (mode `0700`). The integration rejects group- or world-writable proxy directories. The client must run with the matching UID. In a root container only the short-lived D-Bus client drops to the directory owner's non-root UID/GID, with no supplementary groups. This requires SETUID and SETGID. Do not make the container privileged. If you remove or replace the directory itself, recreate the container. Check permission and user namespace mappings if setup fails.

3. Install the component via HACS or manually copy **only** `custom_components/plasma_bigscreen` into the configuration's `custom_components` directory. Recreate the HA container with the mount. With Bigscreen running, verify the connection from inside the container (replace `CONTAINER` with its name):

   ```sh
   docker exec -w /config CONTAINER python -B -c 'from custom_components.plasma_bigscreen.client import read; print(read())'
   ```

   Expect a `Snapshot` with a power code and an active-source flag. If it fails, check `systemctl --user status plasma-bigscreen-proxy.service`, the directory ownership and mount, and the Bigscreen CEC setting. Then select **Settings → Devices & services → Add integration → Plasma Bigscreen**.
4. To remove it, remove the integration, component and mount, then disable the dedicated user service with `systemctl --user disable --now plasma-bigscreen-proxy.service` and remove its unit file.

## Foreground application (optional, disabled by default)

With focus tracking enabled, `app_id` is the focused desktop application ID on the TV output. Use it in automations, not a translated display name. `app_name` uses a matching player's identity when available, otherwise the ID (or Plasma Bigscreen for `plasmashell`). The shell can include overlays. This cannot see TV-native apps, other HDMI inputs or the contents of a window.

While the TV is on and Bigscreen reports itself as the active source, the component requests one snapshot per poll. A paused background player no longer supplies the title or controls when another app has focus. A missing, ambiguous or unmatched player leaves the TV `on`. If focus is unavailable the component clears the app and playback details, not the TV power controls. Turn the option off for the original media-only behavior. After a reboot, check `active_source` if apps do not appear: the TV may be on without reporting the PC as active. Select the PC input on the TV if necessary.

**Privacy:** application IDs can appear in Home Assistant history. The KWin script reads the active window's ID or resource class, not its title, other windows or URLs. It reports to the owner of a dedicated desktop bus name. Other clients on the same user bus or with proxy access could also request this ID. Install only in a trusted session. The component checks that replies come from KWin. The two optional proxy rules allow seeing the KWin name and owning the receiver name, not calling KWin methods. You may omit both rules if you skip this feature.

1. Use the updated proxy unit above. This option also requires KWin 6 with the `org.kde.kwin` and `org.kde.plasma.workspace.dbus` QML modules. From the checkout, in the desktop session, run:

   ```sh
   kpackagetool6 -t KWin/Script --install "$PWD/host/ha-bigscreen-focus"
   ```

2. With one output, no output setting is necessary. For multiple outputs, set `TV_OUTPUT` to the TV connector name reported by `kscreen-doctor -o`, then run `kwriteconfig6 --file kwinrc --group Script-ha-bigscreen-focus --key Output "${TV_OUTPUT:?set the TV connector}"`. Without a selection, multiple outputs return no ID. Enable the script:

   ```sh
   kwriteconfig6 --file kwinrc --group Plugins --key ha-bigscreen-focusEnabled --type bool true
   busctl --user --expect-reply=no call org.kde.KWin /KWin org.kde.KWin reconfigure
   busctl --user call org.kde.KWin /Scripting org.kde.kwin.Scripting isScriptLoaded s ha-bigscreen-focus
   ```

3. In Home Assistant open **Settings → Devices & services → Plasma Bigscreen → Configure** and enable **Track the foreground application**. Switch between two applications and check `app_id` after each polling interval. If KWin reports the package is not loaded, check the script setting and sign out and back in.
4. To uninstall, turn off the HA option first. Disable the script by repeating step 2 with `false`, reconfigure KWin, then run `kpackagetool6 -t KWin/Script --remove ha-bigscreen-focus`. Use `--upgrade` instead of `--install` when updating an installed package; disable it and re-enable it to reload changed code.

## Development

Use a locally available Home Assistant image (`HA_IMAGE`). Run offline tests from the repository root; they require no TV or proxy:

```sh
docker run --rm --network none --cap-drop ALL --read-only \
  -v "$PWD/custom_components:/lab/custom_components:ro" -v "$PWD/tests:/lab/tests:ro" -v "$PWD/host:/lab/host:ro" \
  -w /lab --entrypoint python "$HA_IMAGE" -B -m unittest discover -s tests -v
```

The lifecycle test verifies the power feature flags without sending power commands. With a working proxy, run it **only** in a disposable configuration. It creates and unloads a real config entry, checks the device and TV state, and reloads it. An isolated network may cause unrelated discovery warnings.

```sh
docker run --rm --network none --read-only --cap-drop ALL --cap-add SETUID --cap-add SETGID \
  --tmpfs /config --tmpfs /tmp -w /config \
  -v "${BIGSCREEN_PROXY_DIR:?set the dedicated proxy directory}:/run/plasma-bigscreen:ro" \
  -v "$PWD/custom_components:/config/custom_components:ro" -v "$PWD/tests:/tests:ro" \
  --entrypoint python "$HA_IMAGE" -B /tests/smoke.py
```

## Distribution

For a default HACS listing, choose a license and public owner, set `codeowners`, `documentation` and `issue_tracker` in the component manifest, add a GitHub description and topics, and validate installation from a fresh checkout. See the [HACS requirements](https://www.hacs.xyz/docs/publish/integration/).

See [design and trade-offs](docs/design.md) for the adapter sharing constraints and the limits of power control.
