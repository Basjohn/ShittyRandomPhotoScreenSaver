"""What is said between the music's process and the windows of our apps, all of it as data.

Every message is a dict with ``say``:

- ``hello``, the first from both sides: ``basic``, ``full``, ``version``, ``product``, ``process``, ``session``. From the process
  also ``run``, the name of this run of it, made up at random. Every number below counts only together with it. From a window
  also ``heard``: the last run it knew and the number of the last news it had of it, or nothing; and ``shows``, what it can
  bring to the screen (``SHOWS``).
- ``wish``, a window's: ``n``, its own rising number; ``do``, one of ``WISHES``; its values; and ``seen`` where it leans on
  the song that its sender sees.
- ``answer``: the same ``n``, ``done``, and where it is not done the ``reason`` in a sentence a user can read.
- ``ask``: the process hands a window the wish of another one (``come_forward``), with a number ``n`` of the process's own. The
  window gives an ``answer`` to it, and the one that wished gets that.
- ``state``: everything a window shows, whole and with a rising ``number``; the newest wins (``BASIC_STATE``).
- ``news``: what must not be lost, with a ``number`` of its own: ``what`` is ``ended``, ``failed`` or ``left_out``.
- ``end``: the process goes, and ``why`` (``ENDS``). Without this word it has died.

**The basic set** is understood by every version for ever: fields and words are added to it, and none changes its meaning or
goes. ``BASIC`` is its number. **The full language** has the number ``FULL``, which rises with every change of it: two sides
with unlike numbers have the basic set and no more. A field nobody knows is ignored.
"""
from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

BASIC = FULL = 1

#: Our own player, as the chosen one.
OURS = "smp"
#: What a window can bring to the screen: the player's window, small or full, and the displays. The Screensaver offers neither.
PLAYER_WINDOW, DISPLAYS = SHOWS = ("player", "displays")
#: What this process is called in the link between our apps (``core.running_apps``).
ROLE = "Music"
#: How the process is started, and by whom.
START_FLAG, STARTER_FLAG = "--music", "--started-by"


# the wishes -----------------------------------------------------------------------------------------------------------------
def _flag(value: object) -> bool:
    return isinstance(value, bool)


def _count(value: object) -> bool:
    return type(value) is int and value >= 0


def _number(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _share(value: object) -> bool:
    return _number(value) and value <= 1


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value)


def _texts(value: object) -> bool:
    return isinstance(value, list) and all(map(_text, value))


@dataclass(frozen=True)
class Wish:
    values: Mapping[str, Callable[[object], bool]] = field(default_factory=dict)
    #: In the basic set. The others are for a window that speaks the full language.
    basic: bool = False
    #: It leans on the song its sender sees: ``seen`` is that song's ``id``.
    seen: bool = False
    #: It means something where nothing runs yet, so it starts the process, if the app may.
    starts: bool = False


#: A wish says what shall be, never "the other way round", and the last one counts.
WISHES: dict[str, Wish] = {
    "play": Wish(basic=True, starts=True),
    "pause": Wish(basic=True),
    # A step: one song on or back from the one that is seen. The sender's own steps before it are counted in.
    "next": Wish(basic=True, seen=True),
    "previous": Wish(basic=True, seen=True),
    "seek": Wish({"place": _number}, basic=True, seen=True),         # seconds from the song's beginning
    "volume": Wish({"volume": _share}, basic=True),                  # the slider's place. What it does to the sound is the player's
    "mute": Wish({"on": _flag}, basic=True),
    "choose": Wish({"player": _text}, basic=True, starts=True),      # which player our apps show and steer: OURS, or another's name
    "make_room": Wish({"now": _flag}, basic=True),                   # for a newer process: at the next pause or song, or at once
    # Another window shall show this. Its own answer comes back, and ``process``, whose window it is. Before that the state's
    # ``windows`` say who can: Windows lets a program come to the front only if the one in front has allowed it.
    "come_forward": Wish({"show": lambda value: value in SHOWS}, basic=True),
    "player_window": Wish({"on": _flag}, basic=True),                # "I show the player's window now", or not any more
    "close": Wish(basic=True),                                       # "I close": the window goes because its user wants it
    "open": Wish({"paths": _texts, "play": _flag}, starts=True),     # files and folders in place of the queue
    "add": Wish({"paths": _texts}, starts=True),                     # and behind it
    "song": Wish({"song": _text}),                                   # play this one of the queue
    # Out of the queue, and to another place in it: before that one, or behind all others for "".
    "remove": Wish({"songs": _texts}),
    "move": Wish({"songs": _texts, "before": lambda value: isinstance(value, str)}),
    "repeat": Wish({"repeat": lambda value: value in ("off", "all", "one")}),
    "shuffle": Wish({"on": _flag}),
    "queue": Wish({"first": _count, "most": _count}),                # its answer has ``songs``, in the order of the queue
}
#: A page of the queue is never longer.
PAGE_MOST = 2000


def refusal(wish: Mapping[str, Any], *, basic: bool) -> str | None:
    """Why this wish cannot even be looked at; None: it can. ``basic``: for a window that has no more than the basic set."""
    kind = WISHES.get(wish.get("do")) if isinstance(wish.get("do"), str) else None
    if kind is None:
        return "The player does not know this wish. One of the apps needs an update."
    if basic and not kind.basic:
        return "This app can show and steer the music, and no more. If it is older than the player, it needs an update."
    for name, fits in kind.values.items():
        if not fits(wish.get(name)):
            return f"The wish '{wish['do']}' came without a usable '{name}'."
    if kind.seen and not isinstance(wish.get("seen"), str):
        return f"The wish '{wish['do']}' does not say which song it means."
    return None


# the state ------------------------------------------------------------------------------------------------------------------
#: What a window of any version gets of the state.
BASIC_STATE: dict[str, str] = {
    "say": "state",
    "number": "rises with every state of this run",
    "playing": "what the listener wants: True shows Pause, False shows Play",
    "phase": "what is: empty, opening, playing or paused",
    "song": "None, or id, title, artist, album, cover (a file, or '') and length in seconds (None: not known yet)",
    "place": "at (seconds) at the moment (nanoseconds of the system's steady clock, time.perf_counter_ns), and the speed. "
             "For a moment that is still to come the song stands at `at`",
    "volume": "0 to 1", "muted": "True or False", "player": "the chosen one, OURS or another's name",
    "ring": "name of the memory with the sound for the Visualizers, '' for none, and the number of its format",
    "waiting": "the song's drive gives nothing just now",
    "trouble": "why nothing plays although it should, or ''",
    "unkept": "why queue and place will not be there at the next start, or ''",
    "silent": "it plays into memory: nobody hears it",
    "windows": "everyone who is connected: product, process and what it can show",
    "shown": "who shows the player's window: product and process, or None",
}
#: And what comes with the full language: ``queue`` (name, count, repeat, shuffled, source, reading), and in ``song`` its path.


def basic_state(state: Mapping[str, Any]) -> dict[str, Any]:
    song = state["song"]
    return {**{name: state[name] for name in BASIC_STATE},
            "song": song and {name: song[name] for name in ("id", "title", "artist", "album", "cover", "length")}}


def place_now(state: Mapping[str, Any], now: int) -> float:
    """Where the song is at ``now`` (``time.perf_counter_ns()``), in seconds."""
    place, song = state["place"], state["song"]
    at = place["at"] + max(0, now - place["moment"]) * 1e-9 * place["speed"]
    return min(at, song["length"]) if song and song["length"] else at


# how it ends ----------------------------------------------------------------------------------------------------------------
#: Why the process goes. ``played``, beside it: whether the music goes on by itself in the next one.
ENDS: dict[str, str] = {
    "last_window": "the last window was closed",
    "left_alone": "the windows are gone without a word, and the song is over",
    "nobody_came": "nobody has come since it was started",
    "room": "it makes room for a newer one",
    "session": "Windows or the desktop ends the session, or an installer needs the program closed",
}

#: How a process ends that was never there for anybody, and what a user is told.
TAKEN, NO_CORE, NO_PIPE, SHUT = 20, 21, 22, 2
EXITS: dict[int, str] = {
    TAKEN: "The player runs already.",
    NO_CORE: "The player's audio core is missing or does not fit this version. Installing the app again mends it.",
    NO_PIPE: "The player could not open its connection for the apps.",
    SHUT: "The player is in development and closed in this program.",
}
BROKEN = "The player could not be started. Play tries it again, and its log says why."


def readable(text: str) -> str:
    """For a face, the system's media controls and a log: a name of a file need be no proper text on either system. What is none
    stands as a sign that says so. The path itself stays what it was."""
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


# who speaks -----------------------------------------------------------------------------------------------------------------
def hello(product: str, **more: Any) -> dict[str, Any]:
    from versioning import APP_VERSION

    return {"say": "hello", "basic": BASIC, "full": FULL, "version": APP_VERSION, "product": product, "process": os.getpid(),
            "session": this_session(), **more}


def is_hello(message: Mapping[str, Any]) -> bool:
    return (message["say"] == "hello" and _count(message.get("full")) and isinstance(message.get("product"), str)
            and isinstance(message.get("version"), str) and isinstance(message.get("shows", []), list) and _count(message.get("process")) and isinstance(message.get("session"), str))


def this_session() -> str:
    """The session of the system this process belongs to. Memory with a sound can only be reached from the same one."""
    if sys.platform != "win32":
        return os.environ.get("XDG_SESSION_ID", "")
    import ctypes
    from ctypes import wintypes

    session = wintypes.DWORD()
    known = ctypes.WinDLL("kernel32").ProcessIdToSessionId(os.getpid(), ctypes.byref(session))
    return str(session.value) if known else ""
