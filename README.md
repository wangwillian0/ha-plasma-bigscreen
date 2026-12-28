# Plasma Bigscreen for Home Assistant

Monitor, wake and put a TV connected to KDE Plasma Bigscreen into standby. Bigscreen owns HDMI-CEC, so the TV remote can keep working while Home Assistant reads status. No MQTT, second CEC adapter or custom background daemon.

**1.0.0** · One local TV, one `media_player` entity. [Installation](#installation) · [Upgrading](docs/releases.md) · [Troubleshooting](#if-setup-fails)

| What you want | What to use |
| --- | --- |
| Monitor power, wake or enter standby | TV state, `media_player.turn_on` and `media_player.turn_off` |
| Check whether the PC is active | `active_source` on the same entity |
| Select the PC's HDMI connection | Enable input selection, then use `media_player.select_source` with `Plasma Bigscreen` |
| Raise or lower volume | Enable volume steps; use `media_player.volume_up` or `media_player.volume_down` |
| See the foreground application | Install the optional KWin script and enable focus tracking; read `app_id` and `app_name` |
| Control a desktop player | Use the available playback actions when the PC is active |

Home Assistant allows one configuration entry. The TV reports `on` or `off` plus `active_source` (whether Bigscreen considers itself the active source). Transitional and indeterminate replies from Bigscreen are `unknown`; a lost connection is `unavailable`. The integration reads power from Bigscreen rather than assuming a command succeeded. Bigscreen can report `off` before the TV finishes shutting down, then `unknown` while it is still transitioning. Do not use `off` as proof of completed physical standby. An explicit wake remains available during `unknown`. Allow one polling interval (five seconds) for changes to appear.

## Desktop playback (optional)

When the TV is on and Bigscreen is the active source, the same entity can report `playing` or `paused`, player name, title, artist, duration and position. It offers play, pause, seek, next and previous only when the player advertises them. By default these are desktop MPRIS sessions, not TV-native apps or a guarantee that a window is in front. A background player or a lingering paused session can appear. The integration prefers one playing session over paused sessions, excludes KDE Connect, and does not guess when multiple players tie. Missing session data does not disable TV power.

**Privacy:** the supplied proxy unit enables media access. Titles and artists may be stored in HA history. The component ignores artwork and media URL fields and does not collect window titles. It also filters common URL and path patterns in display labels. Treat remaining labels as potentially personal. For power only, keep `--filter` and just the first five CEC calls through `sendImageViewOn`, removing the focus, MPRIS, input and volume grants. End the last rule without a continuation. When upgrading, update and restart the host proxy too; an integration update cannot change a desktop service.

Use `media_player.turn_off` for standby or `media_player.turn_on` for wake. Power actions target the TV only. The integration never broadcasts standby or toggles power. It does not select an input on wake, startup or polling. Some TVs may switch inputs automatically when woken. A command acknowledgement is not confirmation that a picture is visible.

## Requirements

- A Linux desktop running Plasma Bigscreen with CEC enabled, its input handler and a working TV connection. The required methods are present in the upstream Plasma Bigscreen 6.8 source. Check capabilities rather than assuming every distribution enables CEC.
- Home Assistant Container on **the same machine** (tested baseline: 2026.12.2) with `/usr/bin/dbus-send`. No remote host or Home Assistant OS support is claimed.
- A desktop user session with systemd and `xdg-dbus-proxy`. The proxy, not the read-only mount, limits which methods can be called. Do not mount the unrestricted desktop bus.

## Installation

Home Assistant Marketplace, which replaces HACS, installs the component, not the host service or the container mount. Use a matching source checkout for the host files. Set up the desktop and container before adding the integration. For new installations, download the matching source archive and extract it before running the host commands. If upgrading from a runtime-directory mount, update the service **and** the bind source, then recreate the HA container. An existing config entry does not need to be removed.

1. Review `host/plasma-bigscreen-proxy.service`. Clients with access to this socket can read MPRIS properties and invoke the permitted transport actions on any matching player, including those ignored by the integration. They can claim the PC input, step volume and invoke both power methods with other CEC addresses: the filter restricts methods, not arguments. If migrating from the status-only prototype, disable and remove the old `plasma-bigscreen-status.service` unit first. Never run both against the same socket. HA options restrict the entity, not other clients on this socket. For least privilege, omit unused `sendActiveSource`, `sendVolumeUp` and `sendVolumeDown` rules before installation. From the checkout, as the desktop user, not root:

   ```sh
   export BIGSCREEN_PROXY_DIR="$HOME/.local/state/ha-bigscreen-proxy"
   python3 -IB host/install.py
   systemctl --user daemon-reload
   systemctl --user enable --now plasma-bigscreen-proxy.service
   test -S "$BIGSCREEN_PROXY_DIR/bus"
   ```

   The Python 3.10+ installer creates a private directory and copies only the reviewed unit. It does not start services, replace a different unit or edit container or KWin configuration. For an existing unit see [upgrades](docs/releases.md).

   **Optional desktop check:** run `python3 -IB host/check_setup.py` from the checkout as the desktop user (Python 3.10+ and `/usr/bin/dbus-send`). This checks the directory, the socket and a single read-only CEC controller query through the filtered proxy. It does not change settings, check TV power, test input selection or verify the container mount. If it fails just after a service restart, check the service status before trying again.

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

   Use a trusted directory owned by the desktop user (mode `0700`). The integration checks the mounted directory mode and the socket owner. Check the host path separately: a bind mount may already have resolved a symlink. The client must run with the matching UID. In a root container only the short-lived D-Bus client drops to the directory owner's non-root UID/GID, with no supplementary groups. The parent must be able to inspect the socket in the private directory and drop privileges (`SETUID` and `SETGID`). A container without DAC override can instead use the matching non-root user. Do not make the container privileged. If you remove or replace the directory itself, recreate the container. Check permission and user namespace mappings if setup fails.

3. In **Settings → Marketplace → Add from link**, connect GitHub if prompted, add the published repository as a custom integration and install **Plasma Bigscreen** from the intended version, or manually copy **only** `custom_components/plasma_bigscreen` into the configuration's `custom_components` directory. Recreate the HA container with the mount. With Bigscreen running, verify the connection from inside the container (replace `CONTAINER` with its name):

   ```sh
   docker exec -w /config CONTAINER python -B -c 'from custom_components.plasma_bigscreen.client import read; print(read())'
   ```

   Expect a `Snapshot` with a power code and an active-source flag. If it fails, check `systemctl --user status plasma-bigscreen-proxy.service`, the directory ownership and mount, and the Bigscreen CEC setting. Then select **Settings → Devices & services → Add integration → Plasma Bigscreen**.
4. To remove it, remove the integration, component and mount, then disable the dedicated user service with `systemctl --user disable --now plasma-bigscreen-proxy.service` and remove its unit file.

### If setup fails

Correct the problem and resubmit the same form. The integration does not create a device on a failed check. An existing entity that becomes unavailable will retry on its next poll; do not delete the entry to reconnect.

| Message | What to check |
| --- | --- |
| Proxy directory missing | Confirm the Compose bind source and target, then recreate the container with the new mount. |
| Missing or invalid socket | Start the proxy in the graphical session. Check the bind points at the dedicated directory, not a socket file or a symlink. |
| Permissions | Verify directory and socket ownership, directory mode `0700` and container user mappings. Do not grant broad permissions. |
| Client missing | Check `/usr/bin/dbus-send` inside the HA image; a successful desktop check does not verify it. |
| No CEC controller | Bigscreen answered. Check CEC access on the desktop, not in the HA container. |
| Timeout, unexpected response or read failure | Check the running Bigscreen session, proxy rules and input handler version. |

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

## Input and volume controls (off by default)

In **Settings → Devices & services → Plasma Bigscreen → Configure**, turn on only the controls you need. Both require the matching host rules. No control is sent to discover permissions.

- **Input selection** (`sendActiveSource`): `media_player.select_source` accepts only `Plasma Bigscreen` and only when fresh feedback says the TV is on. It claims this computer's HDMI connection, not another port or a desktop application. The next poll reports the observed `source`, not the command result.
- **Volume steps** (`sendVolumeUp`, `sendVolumeDown`): each request sends one key only when the TV is on and Bigscreen is active. Depending on CEC routing this can affect a receiver, the TV or neither. An unknown reply can accompany a real change. There is no reliable level or mute readback through this interface, so no slider, mute toggle or retries.

If a proxy explicitly denies one control, that control disappears on the next poll until reload. Other controls remain available. A timeout does not mean the command failed to arrive. Check the TV before trying again.

```yaml
action: media_player.select_source
target:
  entity_id: media_player.plasma_bigscreen
data:
  source: Plasma Bigscreen
```

Use your actual entity ID. For an automation that reacts when a desktop app gains focus, trigger on the `app_id` attribute rather than the power state. Recorder can retain attribute changes even when the History graph stays on the same state.

## Diagnostics

The integration's diagnostics section contains only yes/no flags based on the last entity update and options. It makes no new desktop requests. `focus_present` means an app ID was received; `media_present` means a player is playing or paused. Neither means a person is watching. `source_selector_present` and `volume_steps_present` describe advertised controls, not proof of host permission. Home Assistant adds its own system information to the download. Review the complete file before sharing it.

## Development

Use a locally available Home Assistant image (`HA_IMAGE`). Run offline tests from the repository root; they require no TV or proxy:

```sh
docker run --rm --network none --cap-drop ALL --read-only \
  --user "$(id -u):$(id -g)" --tmpfs /tmp:rw,noexec,nosuid,mode=1777 \
  -v "$PWD/custom_components:/lab/custom_components:ro" -v "$PWD/tests:/lab/tests:ro" -v "$PWD/host:/lab/host:ro" \
  -w /lab --entrypoint python "$HA_IMAGE" -B -m unittest discover -s tests -v
```

Run the offline lifecycle test in a disposable instance. It exercises the setup form through two simulated failures and a successful retry, then checks registration, focus options, simulated source and volume actions, diagnostics, duplicate prevention, unload and reload. No proxy mount, network or TV is needed.

```sh
docker run --rm --network none --read-only --cap-drop ALL \
  --tmpfs /config --tmpfs /tmp -w /config \
  -v "$PWD/custom_components:/config/custom_components:ro" -v "$PWD/tests:/tests:ro" \
  --entrypoint python "$HA_IMAGE" -B /tests/smoke.py --offline
```

The live read-only variant verifies the power feature flags without sending power commands. Both tests disable multicast discovery inside the isolated test container. With a working proxy, run it **only** in a disposable configuration. It creates and unloads a real config entry, checks the device and TV state, and reloads it. An isolated network may cause unrelated discovery warnings.

```sh
docker run --rm --network none --read-only --cap-drop ALL --user "$(id -u):$(id -g)" \
  --tmpfs /config:rw,mode=1777 --tmpfs /tmp:rw,mode=1777 -w /config \
  -v "${BIGSCREEN_PROXY_DIR:?set the dedicated proxy directory}:/run/plasma-bigscreen:ro" \
  -v "$PWD/custom_components:/config/custom_components:ro" -v "$PWD/tests:/tests:ro" \
  --entrypoint python "$HA_IMAGE" -B /tests/smoke.py
```

## Distribution

See [upgrades, compatibility and release checks](docs/releases.md) and [design decisions](docs/design.md). A local build or custom repository is not an official Marketplace listing.

## License

Plasma Bigscreen for Home Assistant and its desktop helpers are licensed under the [GNU General Public License](LICENSE), version 3 or, at your option, any later version (`GPL-3.0-or-later`). Marketplace installs [a copy of the license](custom_components/plasma_bigscreen/LICENSE) with the component.
