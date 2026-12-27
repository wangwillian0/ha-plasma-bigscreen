# Design decisions

## Keep one owner of CEC

Linux can share some CEC operations. That does not let two libCEC clients take exclusive follower mode. In a disposable test a second libCEC instance detected the adapter but got `EBUSY` on `CEC_S_MODE`. Moving that instance behind TCP does not fix the contention. An MQTT bridge can work but adds a broker, discovery state and separately maintained software. A command-line switch works for basic power but is not itself a TV device.

Use Bigscreen's existing input handler. A stock, method-filtered user proxy exposes three CEC reads, two power methods and optional MPRIS methods over a private Unix socket. The integration invokes `dbus-send` without a shell. A direct client running under a different UID failed session authentication in testing. Short-lived clients with the directory owner's UID worked, including from a root container. A poll uses three short D-Bus commands plus one isolated Python client when the TV is active. That client uses the container’s `dbus-fast` for typed media metadata, exits after a single request and needs no persistent listener. Watch actual overhead before optimizing. The active-source flag is Bigscreen's report, not proof of which pixels are visible.

## Next small steps

1. A manual isolated HA test confirmed standby and wake with `sendStandby` and `sendImageViewOn` addressed to the TV. The entity read back both states. This does not establish support for deep standby or every adapter. If a command times out, report the error instead of replaying it. If the adapter disappears, do not infer off. Keep source selection separate from wake.
2. Explore a separate opt-in focus feature. A transient KWin experiment delivered an application ID to a test receiver. It is **not** part of this integration. Focus is not playback. Scope to a selected output, authenticate the sender, clear stale IDs after reconnect or source changes and handle overlays. Never grant HA KWin scripting access. App names can end up in recorder history. Never capture titles, URLs or window lists.
3. Playback controls recheck the CEC source and target the previously selected player owner and track. Only use advertised capabilities. Test transport changes with synthetic sessions by default. CEC audio commands can target a receiver rather than TV speakers. Verify each capability independently before advertising it.

A remote installation needs a different trust boundary. Do not expose the desktop bus over TCP. Avoid a generic backend interface until a second transport is justified.
