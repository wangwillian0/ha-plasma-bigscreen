# Contributor notes

This is a public, single-integration repository. Read README.md before editing.

- Keep the scope small. Use standard Home Assistant APIs. One polling entity needs no coordinator. Add abstractions only when a second concrete use justifies them.
- `client.py` runs fixed requests as the proxy owner. `mpris.py` handles typed media replies, one-shot KWin focus observations and transport commands. Keep focus opt-in and scoped to the selected output. Never grant KWin method calls through the proxy. Do not expose raw metadata, URLs, local artwork or D-Bus identifiers in HA attributes. Keep power independent of media failures. Keep automated tests non-disruptive: mock commands; verify live status only in the smoke test. `media_player.py` maps observations to HA state. Keep setup and teardown in the config-entry lifecycle. Bound I/O and keep blocking work off the event loop.
- Do not open the CEC adapter, expose the whole session bus, use a shell, run arbitrary commands, or broaden the proxy policy without explicit review. Never test power, volume, input switching or deployment without permission.
- Never commit local paths, account names, hardware identifiers, home automation exports, hostnames, addresses, logs, screenshots or observed app activity. This file is public too. Put local notes and captures **outside** the checkout. Use invented fixtures and review commit authorship and image metadata.
- Keep the component portable: no vendor assumptions, fixed host UIDs, display connector names, HDMI port numbers or container names. Address zero is the CEC TV logical address.
- Write a failing test for a changed behavior, then make the smallest fix. Run the offline tests in README.md. For lifecycle changes run the disposable smoke test with a consenting desktop user. Never mount a live configuration for tests.
- Review `git diff --cached` and `git diff --cached --check`. Stage exact paths, not an entire working directory. Do not force-add ignored files. Do not publish, tag, deploy or modify other projects without explicit approval.
