# Design decisions

## Keep one owner of CEC

Linux can share some CEC operations. That does not let two libCEC clients take exclusive follower mode. In a disposable test a second libCEC instance detected the adapter but got `EBUSY` on `CEC_S_MODE`. Moving that instance behind TCP does not fix the contention. An MQTT bridge can work but adds a broker, discovery state and separately maintained software. A command-line switch works for basic power but is not itself a TV device.

Use Bigscreen's existing input handler. A stock, method-filtered user proxy exposes three CEC reads, two power methods, a fixed input claim, two volume keys and optional MPRIS methods over a private Unix socket. The integration invokes `dbus-send` without a shell. A direct client running under a different UID failed session authentication in testing. Short-lived clients with the directory owner's UID worked, including from a root container. A poll uses three short D-Bus commands plus one isolated Python client when the TV is active. That client uses the container’s `dbus-fast` for typed media metadata, exits after a single request and needs no persistent listener. Watch actual overhead before optimizing. The active-source flag is Bigscreen's report, not proof of which pixels are visible.

## Control and privacy boundaries

1. A manual isolated HA test confirmed standby and wake with `sendStandby` and `sendImageViewOn` addressed to the TV. The entity read back both states. This does not establish support for deep standby or every adapter. If a command times out, report the error instead of replaying it. If the adapter disappears, do not infer off. Keep source selection separate from wake.
2. Focus is opt-in. A short-lived client resolves the unique owner of `org.kde.KWin`, registers a handler and requests `org.homeassistant.PlasmaBigscreen.Focus` without queueing. A KWin QML service watcher sends one `Observe` call to `/Focus` on registration. Accept only the expected owner, method, interface, path, signature and bounded ID. No focus cache, new daemon or scripting access. This authenticates the sender, not the identity claimed by an application or the desktop client requesting the ID. Use only on a trusted desktop. KWin reports keyboard focus, not visibility or all overlays.

   Filter media by exact MPRIS `DesktopEntry` when supplied, otherwise by case-insensitive `Identity` against the ID or its final component. This is a conservative application-level heuristic, not per-window or per-tab matching. Recheck the application, player owner, track and capabilities for commands. Focus or playback can still change between the final observation and dispatch. Missing focus, non-TV output, special windows and tied players must not route a command to an unrelated player. Never capture titles of windows, URLs or lists of windows.
3. Playback controls recheck the CEC source and target the previously selected player owner and track. Reject malformed replies and require boolean capability flags. In focus mode, one disappearing player does not suppress a healthy match. Without focus, a failed query may hide a higher-priority player, so avoid guessing. Test transport changes with synthetic sessions by default. CEC audio commands can target a receiver rather than TV speakers. Verify each capability independently before advertising it.

A remote installation needs a different trust boundary. Do not expose the desktop bus over TCP. Avoid a generic backend interface until a second transport is justified.

## Why some controls are not offered

- Input selection is a claim by this device. The source list is not an HDMI port inventory. An explicit permission error disables only the affected optional feature until reload. Neither startup nor wake sends a source claim.
- A CEC audio status byte of `127` can accompany a successful key press. Do not display it as a level or turn a blind toggle into a set-mute action. Volume keys require fresh active-source and power feedback.
- Bigscreen exposes shortcut configuration rather than a dedicated Home command. A generic shortcut invocation would let a socket client supply other actions. Do not grant it or advertise a navigation remote without a narrow interface.
- Discard artwork URLs rather than fetch untrusted locations or pass desktop file paths to HA. Display labels are bounded and filtered, but not guaranteed anonymous. The component does not change Recorder settings.
- The integration keeps the full duration in microseconds internally to validate seeks. Only whole-second media attributes go to HA. A missing or out-of-range position is not evidence of a stopped player.
