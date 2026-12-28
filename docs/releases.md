# 1.0.0 · Compatibility and upgrades

One local TV, one Home Assistant device and one media player. No broker, extra sensor or general-purpose remote is required. The filtered desktop proxy runs as a separate user service.

Compared with 0.4.0, this version adds opt-in input selection and volume steps, a non-overwriting host installer, a read-only setup check and diagnostic flags. It also handles disappearing players, filters more private labels and validates seeks against the original track length.

| Layer | Tested configuration | Boundary |
| --- | --- | --- |
| Home Assistant | Container 2026.12.2 and 2026.12.3, Python 3.14, `dbus-fast` 5.2.0 | Same Linux host as the graphical session. No remote D-Bus, HA OS or arbitrary command service. |
| Desktop | Plasma Bigscreen 6.8.4 with CEC, KWin 6.8.4 on Wayland | Working input handler required. Existing 0.4.0 KWin package remains compatible and optional. |
| Host setup | Python 3.10+ syntax, systemd user services, `xdg-dbus-proxy`, `dbus-send` | The installer prepares files, not a session or a Docker configuration. |
| TV controls | Power feedback and commands, local source claim, relative volume keys | CEC routing and audio equipment vary. No port enumeration, absolute volume or mute. |
| Playback | MPRIS, optional output-scoped focus | No artwork fetches, desktop file reads, navigation keys or window captions. |

## Upgrading from 0.4.0

1. Back up the component directory and the current desktop unit **outside the checkout**. Keep the existing config entry, entity ID, output selection and dedicated socket directory. Check the real directory is owned by the desktop user with mode `0700` and that the container binds it read-only. Recreate the container only if its mount changed.
2. Review the difference between the installed unit and `host/plasma-bigscreen-proxy.service`. The three new calls are `sendActiveSource`, `sendVolumeDown` and `sendVolumeUp`, all on `/InputHandler`. Leave out grants you do not want. Clients with socket access can use granted methods even if the corresponding HA options are off. The old policy still works when both controls are off.
3. For a reviewed change, replace only the dedicated unit under `~/.config/systemd/user/`, then run `systemctl --user daemon-reload` and `systemctl --user restart plasma-bigscreen-proxy.service`. Run `python3 -IB host/check_setup.py` before continuing. The installer refuses to overwrite customized policy.
4. Update the component, then restart Home Assistant. Do not delete and recreate the integration. The same device and renamed entity should remain registered, with the previous focus preference. Both new controls default to off. Enable them individually in **Configure** after reviewing the host grants.
5. Check the TV state first. For an approved physical test use a single volume step, confirm the change independently and restore the original level. To verify an input *switch*, start on another input with the TV on. A successful claim while already active is not that test.

**Rollback:** disable the new options, restore the prior unit and component as a pair, reload the user service manager, restart the proxy and then restart Home Assistant. Check the same device, entity and focus option. Do not restore unrelated Home Assistant storage.

## Release checklist

- Verify the version in `custom_components/plasma_bigscreen/manifest.json` and the supported baseline in `hacs.json`. Keep `custom_components` limited to the one integration. Use the repository archive layout rather than a component ZIP release.
- Before publishing, supply approved project `documentation` and `issue_tracker` URLs in the manifest and confirm the `codeowners` list, license, artwork attribution, repository description and topics. An owner-neutral development tree without these URLs is not the distribution manifest. Do not use dummy links or claim a catalog listing.
- Run the README tests from a clean export and check the host unit with `systemd-analyze --user verify host/plasma-bigscreen-proxy.service`. Inspect the staged paths, metadata and binary assets. Never include a desktop config, sample activity, credentials or environment files.
- Check the distribution manifest with hassfest and the repository with the HACS action. A local schema check cannot inspect remote settings. Confirm the [Marketplace installation](https://www.home-assistant.io/integrations/marketplace/#custom-repositories) and [HACS requirements](https://www.hacs.xyz/docs/publish/integration/) before distribution. Test both fresh setup and a restart with a previous config entry in disposable configurations.
- Once the repository owner approves publication and all checks pass, tag the reviewed commit with the matching version and attach release notes describing any host policy changes. Verify the downloadable archive against that commit, then check installation and update from the published repository.
