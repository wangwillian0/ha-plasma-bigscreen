"""One MPRIS operation as the socket owner. Never pass media URLs to HA."""

import asyncio
import json
import math
import sys

from dbus_fast import Message, MessageType, unpack_variants
from dbus_fast.aio import MessageBus
from dbus_fast.constants import MessageFlag

ROOT = "org.mpris.MediaPlayer2"
PLAYER = ROOT + ".Player"
OBJECT = "/org/mpris/MediaPlayer2"
DAEMON = "org.freedesktop.DBus"
CAPABILITIES = {
    "Play": "CanPlay",
    "Pause": "CanPause",
    "Next": "CanGoNext",
    "Previous": "CanGoPrevious",
    "SetPosition": "CanSeek",
}


def describe(owner: str, name: str, props: dict) -> dict | None:
    """Select only display fields, capability flags and internal routing data."""
    status = props.get("PlaybackStatus")
    if status not in ("Playing", "Paused"):
        return None
    meta = props.get("Metadata", {})
    track = meta.get("mpris:trackid")
    duration = meta.get("mpris:length", 0)
    position = props.get("Position")
    controls = [
        cmd
        for cmd, flag in CAPABILITIES.items()
        if props.get("CanControl") and props.get(flag)
    ]
    if not track or track == OBJECT + "/TrackList/NoTrack":
        controls = [c for c in controls if c != "SetPosition"]
    return {
        "owner": owner,
        "track": track,
        "name": name[:120],
        "status": status.lower(),
        "title": meta.get("xesam:title", "")[:512] or None,
        "artist": ", ".join(meta.get("xesam:artist", []))[:512] or None,
        "duration": round(duration / 1_000_000) if duration > 0 else None,
        "position": position // 1_000_000
        if position is not None and position >= 0
        else None,
        "controls": controls,
    }


def local_player(name: str) -> bool:
    return name.startswith(ROOT + ".") and not name.startswith(ROOT + ".kdeconnect")


def choose(sessions: list) -> dict | None:
    """Don't guess which player to control when two have the same priority."""
    for state in ("playing", "paused"):
        matches = [s for s in sessions if s and s["status"] == state]
        if matches:
            return matches[0] if len(matches) == 1 else None
    return None


async def call(bus, destination, interface, member, signature="", body=None):
    msg = Message(
        destination=destination,
        path="/org/freedesktop/DBus" if destination == DAEMON else OBJECT,
        interface=interface,
        member=member,
        signature=signature,
        body=body or [],
        flags=MessageFlag.NO_AUTOSTART,
    )
    reply = await asyncio.wait_for(bus.call(msg), 1.5)
    if reply.message_type != MessageType.METHOD_RETURN:
        raise OSError("D-Bus call failed")
    return unpack_variants(reply.body[0]) if reply.body else None


async def inspect_player(bus, name):
    # Keep all calls tied to the original process even if its name changes hands.
    owner = await call(bus, DAEMON, DAEMON, "GetNameOwner", "s", [name])
    props = await call(bus, owner, DAEMON + ".Properties", "GetAll", "s", [PLAYER])
    if props.get("PlaybackStatus") not in ("Playing", "Paused"):
        return None
    root = await call(bus, owner, DAEMON + ".Properties", "GetAll", "s", [ROOT])
    return describe(owner, root.get("Identity") or name.split(".")[3], props)


async def send(bus, session, request):
    cmd = request["command"]
    if (
        not session
        or request["owner"] != session["owner"]
        or request["track"] != session["track"]
        or cmd not in session["controls"]
    ):
        raise ValueError("Player changed or action unsupported")
    signature, body = "", []
    if cmd == "SetPosition":
        target = request["position"]
        if (
            not math.isfinite(target)
            or target < 0
            or (session["duration"] and target > session["duration"])
        ):
            raise ValueError("Invalid seek target")
        signature, body = "ox", [session["track"], round(target * 1_000_000)]
    await call(bus, session["owner"], PLAYER, cmd, signature, body)


async def main():
    request = json.load(sys.stdin)
    bus = await MessageBus(bus_address="unix:path=/run/plasma-bigscreen/bus").connect()
    try:
        names = await call(bus, DAEMON, DAEMON, "ListNames")
        sessions = await asyncio.gather(
            *(inspect_player(bus, n) for n in names if local_player(n))
        )
        session = choose(sessions)
        if request:
            await send(bus, session, request)
        print(json.dumps(session))
    finally:
        bus.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
