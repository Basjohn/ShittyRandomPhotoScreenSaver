"""How two processes of ours talk over a pipe or a local socket: the apps with the music's process (``core.music_link``), the
Theme Studio with its preview. Standard library only.

A message is a JSON object that says what it is (``say``), behind four bytes of length, the lowest first; at most 1 MB. What is
longer goes in parts, one behind the other under one number, and comes out whole on the other side.

Names of files are written so that every name either system can have comes back as it was, also one that is no proper text.
"""
from __future__ import annotations

import json
import struct
from itertools import count
from typing import Any

#: One frame at most, and one message in all its parts.
MOST, WHOLE_MOST = 1 << 20, 64 << 20
#: So much text goes into one part. Packed once more, no letter of it takes more than two bytes.
_PART = MOST // 2 - 256
_LENGTH = struct.Struct("<I")
_numbers = count(1)


class Nonsense(ValueError):
    """What came is none of our messages. Whoever sent it is not listened to any longer."""


def packed(message: dict[str, Any]) -> bytes:
    """The bytes for one message."""
    text = _text(message)
    if len(text) <= MOST:
        return _LENGTH.pack(len(text)) + text.encode("ascii")
    number, pieces = next(_numbers), [text[at:at + _PART] for at in range(0, len(text), _PART)]
    return b"".join(packed({"say": "part", "of": number, "rest": rest, "text": piece})
                    for rest, piece in zip(range(len(pieces) - 1, -1, -1), pieces))


def _text(message: dict[str, Any]) -> str:
    return json.dumps(message, separators=(",", ":"), allow_nan=False)


class Reader:
    """Makes messages of what comes, however the pipe has cut it."""

    def __init__(self) -> None:
        self._bytes = bytearray()
        self._pieces: list[str] = []
        self._part: tuple[int, int] | None = None            # its number, and how many are still to come
        self._length = 0

    def feed(self, data: bytes) -> list[dict[str, Any]]:
        self._bytes += data
        found, at = [], 0
        while len(self._bytes) - at >= _LENGTH.size:
            length, = _LENGTH.unpack_from(self._bytes, at)
            if not 0 < length <= MOST:
                raise Nonsense(f"a message of {length} bytes")
            if len(self._bytes) - at < _LENGTH.size + length:
                break
            at += _LENGTH.size
            message = self._joined(_message(bytes(self._bytes[at:at + length])))
            at += length
            if message is not None:
                found.append(message)
        del self._bytes[:at]
        return found

    def _joined(self, message: dict[str, Any]) -> dict[str, Any] | None:
        if message["say"] != "part":
            if self._part:
                raise Nonsense("another message between two parts of one")
            return message
        part, text = (message.get("of"), message.get("rest")), message.get("text")
        if type(part[0]) is not int or type(part[1]) is not int or part[1] < 0 or not isinstance(text, str):
            raise Nonsense("a part without its number")
        if self._part and part != (self._part[0], self._part[1] - 1):
            raise Nonsense("a part that does not follow")
        self._length += len(text)
        if self._length > WHOLE_MOST:
            raise Nonsense("a message without an end")
        self._part = part
        self._pieces.append(text)
        if part[1]:
            return None
        whole = "".join(self._pieces)
        self._pieces, self._part, self._length = [], None, 0
        message = _message(whole)
        if message["say"] == "part":
            raise Nonsense("a part within a part")
        return message


def _message(text: str | bytes) -> dict[str, Any]:
    try:
        message = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise Nonsense(f"no JSON: {exc}") from exc
    if not isinstance(message, dict) or not isinstance(message.get("say"), str):
        raise Nonsense("it does not say what it is")
    return message


__all__ = ["MOST", "WHOLE_MOST", "Nonsense", "Reader", "packed"]
