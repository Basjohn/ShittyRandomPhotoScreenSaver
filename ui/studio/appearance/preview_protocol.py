"""What the Theme Studio and its preview process say to each other. Qt-free.

Messages are JSON objects behind a four-byte length, over a local socket only this user can open. A frame's pixels do
not travel in a message: they lie in a block of shared memory the Studio makes, and a message says that a frame is
there. The preview process writes the next one only after the Studio has said it took the last (``taken``), so one block
is enough and the preview never runs ahead of the window.

Studio to preview: ``memory`` (the block's name and size), ``view`` (a ``ViewRequest``), ``theme`` (a revision and a
theme document), ``search`` (a ``Search``), ``rest`` (no search any more), ``taken``, ``quit``. Preview to Studio:
``ready``, ``frame`` (a ``FrameNotice``), ``found`` (a ``Finding``), ``failed`` (a reason).
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass
import json
import struct
from typing import Any, Final

from ui.studio.appearance.preview_views import BACKDROPS, REST, preview_view

_LENGTH: Final = struct.Struct(">I")
#: A theme document is about 60 KB; anything far beyond is not one of these messages.
MOST_MESSAGE_BYTES: Final = 4 * 1024 * 1024
#: The largest stage, per side, in device pixels.
MOST_PIXELS: Final = 16384


class ProtocolError(ValueError):
    """The other side said something that is not in this module."""


def pack(message: Mapping[str, Any]) -> bytes:
    body = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(body) > MOST_MESSAGE_BYTES:
        raise ProtocolError(f"a message of {len(body)} bytes is too large")
    return _LENGTH.pack(len(body)) + body


class Unpacker:
    """Whole messages from the pieces a socket delivers."""

    def __init__(self) -> None:
        self._held = bytearray()

    def feed(self, data: bytes) -> Iterator[dict[str, Any]]:
        self._held += data
        while len(self._held) >= _LENGTH.size:
            size = _LENGTH.unpack_from(self._held)[0]
            if size > MOST_MESSAGE_BYTES:
                raise ProtocolError(f"a message of {size} bytes is too large")
            end = _LENGTH.size + size
            if len(self._held) < end:
                return
            body = bytes(self._held[_LENGTH.size:end])
            del self._held[:end]
            try:
                message = json.loads(body)
            except ValueError as error:
                raise ProtocolError(f"a message is not JSON: {error}") from None
            if not isinstance(message, dict) or not isinstance(message.get("op"), str):
                raise ProtocolError("a message has no operation")
            yield message


def _whole(value: Any, name: str, least: int, most: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not least <= value <= most:
        raise ProtocolError(f"{name} is {value!r}, not a whole number from {least} to {most}")
    return value


@dataclass(frozen=True, slots=True)
class ViewRequest:
    """What the stage shows: ``width`` x ``height`` device pixels of ``page`` of ``view`` with its controls in ``state``, on
    a screen of ``dpr`` device pixels to a logical one, over the ``backdrop`` photograph. ``serial`` counts the Studio's
    requests."""

    serial: int
    view: str
    page: str
    width: int
    height: int
    dpr: float
    backdrop: str
    state: str = REST

    def to_message(self) -> dict[str, Any]:
        return {"op": "view", **asdict(self)}

    @classmethod
    def from_message(cls, message: Mapping[str, Any]) -> "ViewRequest":
        try:
            view = preview_view(str(message["view"]))
            page = view.page(str(message["page"]))
            dpr = float(message["dpr"])
            backdrop, state = str(message["backdrop"]), str(message["state"])
            serial, width, height = message["serial"], message["width"], message["height"]
        except (KeyError, TypeError, ValueError) as error:
            raise ProtocolError(f"not a view request: {error}") from None
        if not 0.5 <= dpr <= 8.0 or backdrop not in BACKDROPS or state not in view.states:
            raise ProtocolError(f"not a view request: dpr {dpr!r}, backdrop {backdrop!r}, state {state!r}")
        return cls(_whole(serial, "serial", 0, 2**53), view.view_id, page.page_id,
                   _whole(width, "width", 1, MOST_PIXELS), _whole(height, "height", 1, MOST_PIXELS), dpr, backdrop, state)


@dataclass(frozen=True, slots=True)
class FrameNotice:
    """A frame lies in the block: tightly packed rows of premultiplied RGBA. ``serial`` is the request it answers,
    ``revision`` the theme it is drawn with; ``settled``: nothing in it moves any more."""

    serial: int
    revision: int
    width: int
    height: int
    settled: bool

    @property
    def size(self) -> int:
        return self.width * self.height * 4

    def to_message(self) -> dict[str, Any]:
        return {"op": "frame", **asdict(self)}

    @classmethod
    def from_message(cls, message: Mapping[str, Any]) -> "FrameNotice":
        return cls(_whole(message.get("serial"), "serial", 0, 2**53), _whole(message.get("revision"), "revision", 0, 2**53),
                   _whole(message.get("width"), "width", 1, MOST_PIXELS),
                   _whole(message.get("height"), "height", 1, MOST_PIXELS), bool(message.get("settled")))


def _words(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)) or not all(isinstance(word, str) for word in value):
        raise ProtocolError(f"{name} is not a list of words")
    return tuple(value)


@dataclass(frozen=True, slots=True)
class Search:
    """What the Studio wants to know about the picture on the stage: where ``parts`` of the theme are in it, or without
    any, whose every pixel is."""

    ticket: int
    parts: tuple[str, ...] = ()

    def to_message(self) -> dict[str, Any]:
        return {"op": "search", **asdict(self)}

    @classmethod
    def from_message(cls, message: Mapping[str, Any]) -> "Search":
        return cls(_whole(message.get("ticket"), "ticket", 0, 2**53), _words(message.get("parts"), "parts"))


@dataclass(frozen=True, slots=True)
class Finding:
    """The answer to a search lies in the block, a byte a pixel: 0, or n for ``parts[n - 1]`` (for a search of parts 1,
    whichever it is). ``view``, ``page`` and ``state``: the picture it is about, the stage's or, where that shows nothing of
    the parts, another; "" when none does, and then nothing lies there."""

    ticket: int
    serial: int
    revision: int
    view: str
    page: str
    width: int
    height: int
    parts: tuple[str, ...]
    state: str = REST

    @property
    def size(self) -> int:
        return self.width * self.height if self.page else 0

    def to_message(self) -> dict[str, Any]:
        return {"op": "found", **asdict(self)}

    @classmethod
    def from_message(cls, message: Mapping[str, Any]) -> "Finding":
        view, page, state = message.get("view"), message.get("page"), message.get("state")
        try:
            known = page == "" or (preview_view(str(view)).page(str(page)) and state in preview_view(str(view)).states)
        except ValueError:
            known = False
        if not known:
            raise ProtocolError(f"found something on {view!r}, {page!r}, {state!r}")
        return cls(_whole(message.get("ticket"), "ticket", 0, 2**53), _whole(message.get("serial"), "serial", 0, 2**53),
                   _whole(message.get("revision"), "revision", 0, 2**53), str(view), str(page),
                   _whole(message.get("width"), "width", 1, MOST_PIXELS),
                   _whole(message.get("height"), "height", 1, MOST_PIXELS), _words(message.get("parts"), "parts"), str(state))


__all__ = ["Finding", "FrameNotice", "MOST_PIXELS", "ProtocolError", "Search", "Unpacker", "ViewRequest", "pack"]
