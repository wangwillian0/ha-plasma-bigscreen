"""One desktop request as the proxy owner. Never pass media URLs to HA."""

import asyncio
import json
import re
import sys

from dbus_fast import Message, MessageType, unpack_variants
from dbus_fast.aio import MessageBus
from dbus_fast.constants import MessageFlag, NameFlag, RequestNameReply
from dbus_fast.validators import is_object_path_valid

ROOT = "org.mpris.MediaPlayer2"
PLAYER = ROOT + ".Player"
OBJECT = "/org/mpris/MediaPlayer2"
DAEMON = "org.freedesktop.DBus"
FOCUS = "org.homeassistant.PlasmaBigscreen.Focus"
CAPABILITIES = {
    "Play": "CanPlay",
    "Pause": "CanPause",
    "Next": "CanGoNext",
    "Previous": "CanGoPrevious",
    "SetPosition": "CanSeek",
}


def _display(value, limit: int = 512) -> str | None:
    """Do not send a player-supplied URL or local path to Recorder as a label."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.startswith(("/", "~/")) or re.search(
        r"\b[a-z][a-z0-9+.-]*://|\bfile:/|\bdata:[^\s,]*,|(?:^|\s)(?:[a-z]:[\\/]|~?/[^/\s]+/|\\\\)",
        text,
        re.IGNORECASE,
    ):
        return None
    return text[:limit] or None


def describe(owner: str, name: str | None, props: dict) -> dict | None:
    """Select only display fields, capability flags and internal routing data."""
    status = props.get("PlaybackStatus")
    label = _display(name, 120)
    if not label or status not in ("Playing", "Paused"):
        return None
    meta = props.get("Metadata")
    if not isinstance(meta, dict):
        meta = {}
    artists = meta.get("xesam:artist")
    if not isinstance(artists, list):
        artists = []
    track = meta.get("mpris:trackid")
    if (
        not isinstance(track, str)
        or not is_object_path_valid(track)
        or track == OBJECT + "/TrackList/NoTrack"
    ):
        track = None
    duration = meta.get("mpris:length", 0)
    if type(duration) is not int or duration <= 0:
        duration = None
    position = props.get("Position")
    if type(position) is not int or position < 0 or (duration and position > duration):
        position = None
    controls = [
        cmd
        for cmd, flag in CAPABILITIES.items()
        if props.get("CanControl") is True and props.get(flag) is True
    ]
    if not track:
        controls = [c for c in controls if c != "SetPosition"]
    return {
        "owner": owner,
        "track": track,
        "name": label,
        "status": status.lower(),
        "title": _display(meta.get("xesam:title")),
        "artist": ", ".join(filter(None, map(_display, artists)))[:512] or None,
        "duration": round(duration / 1_000_000) if duration else None,
        "duration_us": duration,
        "position": position // 1_000_000 if position is not None else None,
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


def app_id(value: str | None) -> str | None:
    """Treat the desktop-provided identifier as untrusted display data."""
    if isinstance(value, str) and re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value
    ):
        return value
    return None


async def foreground(bus) -> str | None:
    """Request one snapshot. The short-lived connection releases the name on exit."""
    result = asyncio.get_running_loop().create_future()
    owner = await call(bus, DAEMON, DAEMON, "GetNameOwner", "s", ["org.kde.KWin"])

    def receive(msg):
        if (
            msg.message_type == MessageType.METHOD_CALL
            and msg.sender == owner
            and msg.path == "/Focus"
            and msg.interface == FOCUS
            and msg.member == "Observe"
            and msg.signature == "s"
        ):
            if not result.done():
                result.set_result(app_id(msg.body[0]))
            return Message.new_method_return(msg)
        return None

    bus.add_message_handler(receive)
    try:
        async with asyncio.timeout(0.5):
            if (
                await bus.request_name(FOCUS, NameFlag.DO_NOT_QUEUE)
                != RequestNameReply.PRIMARY_OWNER
            ):
                return None
            return await result
    except TimeoutError:
        return None
    finally:
        bus.remove_message_handler(receive)


async def inspect_player(bus, name):
    # Keep all calls tied to the original process even if its name changes hands.
    owner = await call(bus, DAEMON, DAEMON, "GetNameOwner", "s", [name])
    props = await call(bus, owner, DAEMON + ".Properties", "GetAll", "s", [PLAYER])
    if not isinstance(props, dict) or props.get("PlaybackStatus") not in (
        "Playing",
        "Paused",
    ):
        return None
    root = await call(bus, owner, DAEMON + ".Properties", "GetAll", "s", [ROOT])
    if not isinstance(root, dict):
        return None
    desktop_id = app_id(root.get("DesktopEntry"))
    if root.get("DesktopEntry") and not desktop_id:
        return None
    session = describe(owner, root.get("Identity"), props)
    if session:
        session["desktop"] = desktop_id
    return session


async def _inspect_candidate(bus, name, track_focus):
    """Bound each player separately; an unrelated player can exit mid-poll."""
    try:
        async with asyncio.timeout(1.5):
            return await inspect_player(bus, name)
    except OSError:
        # Without focus a missing player could outrank the remaining sessions.
        if not track_focus:
            raise
        return None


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
        if type(target) not in (int, float) or not 0 <= target < 2**63 / 1_000_000:
            raise ValueError("Invalid seek target")
        micros = round(target * 1_000_000)
        if micros >= 2**63 or (
            session["duration_us"] and micros > session["duration_us"]
        ):
            raise ValueError("Seek beyond track")
        signature, body = "ox", [session["track"], micros]
    await call(bus, session["owner"], PLAYER, cmd, signature, body)


def matches(focus: str, session: dict | None) -> bool:
    """Prefer an explicit desktop ID. Some players only publish an Identity."""
    if not session:
        return False
    if desktop_id := session.get("desktop"):
        return desktop_id == focus
    return session["name"].casefold() in {
        focus.casefold(),
        focus.rsplit(".", 1)[-1].casefold(),
    }


async def desktop(bus, track_focus: bool, command: dict | None):
    """Select a fresh session for the current app, never a stale background player."""
    focus = await foreground(bus) if track_focus else None
    if command and track_focus and (not focus or command.get("app_id") != focus):
        raise ValueError("Foreground changed")
    if track_focus and not focus:
        return None, None
    try:
        async with asyncio.timeout(2):
            names = await call(bus, DAEMON, DAEMON, "ListNames")
            sessions = await asyncio.gather(
                *(
                    _inspect_candidate(bus, n, track_focus)
                    for n in names
                    if local_player(n)
                )
            )
    except OSError:
        if command:
            raise
        return focus, None
    if track_focus:
        sessions = [s for s in sessions if matches(focus, s)]
    session = choose(sessions)
    if command:
        await send(bus, session, command)
    return focus, session


async def main():
    request = json.load(sys.stdin)
    bus = await MessageBus(bus_address="unix:path=/run/plasma-bigscreen/bus").connect()
    try:
        result = await desktop(bus, request["track_focus"], request["command"])
        print(json.dumps(result))
    finally:
        bus.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
