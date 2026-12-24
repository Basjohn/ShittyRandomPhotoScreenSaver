"""The shared memory with the sound for the Visualizers, byte for byte. ``native/audio/src/ring_layout.h`` is the original
and says what every number means; ``tests/test_smp_ring.py`` holds the two equal."""
from __future__ import annotations

import struct
from collections import namedtuple

RING_ABI = 2
MAGIC = b"SRPSSRNG"
NOW_AT = 64
LANES_AT = 192
HEADER_BYTES = 4096
BLOCKS = 2048
BLOCK_BYTES = 4096
DEAD_AFTER = 250000000
NEW_TRACK, JUMP, GAP = 1, 2, 4

#: Every record's fields in their order, as ``struct`` calls their types. Nothing lies between them.
FIELDS = {
    "Head": (("magic", "8s"), ("abi", "I"), ("lanes", "I"), ("bytes", "Q"), ("turn", "Q")),
    "Now": (("open", "I"), ("epoch", "I"), ("revision", "I"), ("spare", "I"), ("renewed", "q"), ("pace", "d"), ("frame", "q"),
            ("heard", "q"), ("since", "q"), ("until", "q"), ("fadeFrom", "d"), ("fadeTo", "d"), ("fadeBegins", "q"),
            ("fadeFrames", "q")),
    "Lane": (("heads", "Q"), ("sound", "Q"), ("blocks", "I"), ("blockBytes", "I"), ("rate", "I"), ("channels", "I"),
             ("layout", "I"), ("frames", "I"), ("written", "q")),
    "Block": (("before", "Q"), ("number", "q"), ("track", "Q"), ("frame", "q"), ("rate", "I"), ("from_", "I"), ("begins", "I"),
              ("heard", "I"), ("level", "f"), ("loudness", "f"), ("after", "Q")),
}


class Record:
    """One of them: its size, and its values out of bytes and into bytes."""

    def __init__(self, name: str) -> None:
        self._values = namedtuple(name, [field for field, _ in FIELDS[name]])
        self._struct = struct.Struct("<" + "".join(kind for _, kind in FIELDS[name]))
        self.size = self._struct.size

    def of(self, data, at: int = 0):
        return self._values._make(self._struct.unpack_from(data, at))

    def bytes(self, **values) -> bytes:
        return self._struct.pack(*self._values(**values))


HEAD, NOW, LANE, BLOCK = (Record(name) for name in FIELDS)
