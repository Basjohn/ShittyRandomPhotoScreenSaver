"""The player's sound as the Visualizers see it: every channel at the stream's own rate, behind the equalizer and before the
speakers, the limiter and the volume, exactly as far as it is heard at this moment. The engine's ``state()["ring"]`` has the
name of the memory once the command ``ring`` has asked for it.

    reader = RingReader(name)
    look = reader.heard(2048)              # the 2048 frames that were heard last
    look = reader.heard(2048, ahead=0.1)   # and those that will have been a tenth of a second from now

Nobody is asked and nobody waits: the reader computes the place from the clock record in the memory, copies, and looks
whether the writer was there meanwhile. A player that stands, or whose process is gone, is silence, over the same moments in
which it fades for the ear. Section 5 of ``Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md``.
"""
from __future__ import annotations

import math
import mmap
import os
import sys
import time
from typing import NamedTuple

import numpy as np

from smp.audio import ring_layout as layout

#: How often it looks again, from the present, when the writer has overtaken it.
_TRIES = 4
#: And how often at a header that is just being written, which takes the writer less than a thousandth of a millisecond.
_LOOKS = 16


class RingGone(OSError):
    """There is no such memory, or it is not one this version can read."""


class Heard(NamedTuple):
    """What is heard up to one moment."""

    sound: np.ndarray  # frames x channels, 32 bit floats, this reader's own copy
    rate: int          # frames a second. 0: there was no stream yet
    layout: int        # the channels' speakers, as bits. 0: nobody knows
    place: int         # the frame that comes next, counted since the stream began
    epoch: int         # another one: another stream, whose frames count from 0 again
    revision: int      # another one: what was seen ahead of its time may not come
    plays: bool        # False: the player stands, or is gone, and all of it is silence
    open: bool         # False: nobody writes here any more. The engine's state has the new name, if there is one


class About(NamedTuple):
    """Whose sound is heard at one moment."""

    track: int
    frame: int        # of that track, at its own rate
    level: float      # what its numbers are multiplied by, without the equalizer
    loudness: float   # its own, in LUFS. nan: nobody knows


class RingReader:
    """One look into the memory of one engine. Not for several threads at once."""

    def __init__(self, name: str) -> None:
        self._map = _Map(name)
        view = self._map.view
        head = layout.HEAD.of(view)
        if (head.magic, head.abi) != (layout.MAGIC, layout.RING_ABI) or head.lanes < 1:
            abi = head.abi if head.magic == layout.MAGIC else None
            del view
            self._map.close()
            raise RingGone(f"{name} is not a ring of version {layout.RING_ABI}" + (f" but of {abi}" if abi else ""))
        self._words = np.frombuffer(view, dtype=np.uint64, count=layout.HEADER_BYTES // 8)
        self._epochs = np.frombuffer(view, dtype=np.uint32, count=2, offset=layout.NOW_AT)
        self._lane: tuple | None = None
        self._heads = self._sound = None
        self._last = layout.NOW.of(bytes(layout.NOW.size))._replace(open=1), layout.LANE.of(bytes(layout.LANE.size))

    def close(self) -> None:
        self._words = self._epochs = self._heads = self._sound = None
        self._map.close()

    def __enter__(self) -> RingReader:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def heard(self, frames: int, ahead: float = 0.0, now: int | None = None) -> Heard:
        """The last ``frames`` frames that have been heard ``ahead`` seconds from now. ``now`` is for an engine whose clock is
        not the computer's: nanoseconds as its ``state()["clock"]["heard"]`` counts them."""
        for _ in range(_TRIES):
            time_ = time.perf_counter_ns() if now is None else now
            clock, lane = self._header()
            sound = np.zeros((frames, lane.channels), dtype=np.float32)
            place, plays = _place(clock, time_ + round(ahead * 1e9)), _plays(clock, time_)
            first = place - frames
            begin, end = max(first, clock.since), min(place, clock.until, lane.written)
            if not plays or begin >= end:
                break
            if self._copy(lane, clock.epoch, begin, end, sound[begin - first:end - first]):
                _fade(clock, begin, sound[begin - first:end - first])
                break
            sound = np.zeros_like(sound)
        return Heard(sound, lane.rate, lane.layout, place, clock.epoch, clock.revision, plays, bool(clock.open))

    def about(self, ahead: float = 0.0, now: int | None = None) -> About | None:
        """The song that is heard ``ahead`` seconds from now, and where in it. None: nothing is."""
        for _ in range(_TRIES):
            time_ = time.perf_counter_ns() if now is None else now
            clock, lane = self._header()
            place = _place(clock, time_ + round(ahead * 1e9))
            if not _plays(clock, time_) or not clock.since <= place < min(clock.until, lane.written):
                return None
            number, within = divmod(place, lane.frames)
            block = self._block(lane, number)
            if block and within < block.from_:  # the song of the block before still sounds in this one
                number, within = number - 1, within + lane.frames
                block = self._block(lane, number)
            if block and self._epochs[1] == clock.epoch:
                gone = within - block.from_ if number * lane.frames + block.from_ <= place else 0
                return About(block.track, block.frame + gone * block.rate // lane.rate, block.level, block.loudness)
        return None

    def _header(self):
        """The clock and the lane. While they are being written, those of the look before: they hold for this moment, too. A
        writer that was killed in the middle of it never ends, and then that clock grows too old and is silence."""
        for _ in range(_LOOKS):
            turn = int(self._words[3])
            data = self._words[layout.NOW_AT // 8:(layout.LANES_AT + layout.LANE.size) // 8].tobytes()
            if turn % 2 == 0 and int(self._words[3]) == turn:
                break
        else:
            return self._last
        clock, lane = self._last = layout.NOW.of(data), layout.LANE.of(data, layout.LANES_AT - layout.NOW_AT)
        shape = (lane.heads, lane.sound, lane.blocks, lane.blockBytes, lane.channels, lane.frames)
        if shape != self._lane:
            self._lane, view = shape, self._map.view
            self._heads = np.frombuffer(view, dtype=np.uint64, count=lane.blocks * 8, offset=lane.heads).reshape(lane.blocks, 8)
            self._sound = np.ndarray((lane.blocks, lane.frames, lane.channels), dtype=np.float32, buffer=view, offset=lane.sound,
                                     strides=(lane.blockBytes, 4 * lane.channels, 4))
        return clock, lane

    def _block(self, lane, number: int):
        """What one block says. None: it is not there, or was written meanwhile."""
        head = self._heads[number % lane.blocks]
        after = int(head[7])  # first, and `before` last: the layout's own rule
        block = layout.BLOCK.of(head.tobytes())
        return block if (block.number, int(head[0])) == (number, after) else None

    def _copy(self, lane, epoch: int, begin: int, end: int, to: np.ndarray) -> bool:
        """The frames from ``begin`` to before ``end``. False: the writer was there first."""
        low, high = begin // lane.frames, (end - 1) // lane.frames + 1
        if high - low > lane.blocks:
            return False
        numbers = np.arange(low, high, dtype=np.uint64)
        slots = low % lane.blocks, (high - 1) % lane.blocks + 1
        parts = [slice(*slots)] if slots[0] < slots[1] else [slice(slots[0], None), slice(0, slots[1])]
        after = np.concatenate([self._heads[part, 7] for part in parts])  # first, and `before` last: the layout's own rule
        if not (np.concatenate([self._heads[part, 1] for part in parts]) == numbers).all():
            return False
        at, skip = 0, begin - low * lane.frames
        for part in parts:
            piece = self._sound[part].reshape(-1, lane.channels)[skip:]
            count = min(len(piece), len(to) - at)
            to[at:at + count] = piece[:count]
            at, skip = at + count, 0
        before = np.concatenate([self._heads[part, 0] for part in parts])
        return bool((before == after).all()) and int(self._epochs[1]) == epoch


def _place(clock, time_: int) -> int:
    """The frame that is heard at this time, or would be if the clock did not stand."""
    return clock.frame + math.floor((time_ - clock.heard) * clock.pace * 1e-9 + 0.5)


def _plays(clock, time_: int) -> bool:
    """A clock that stands is silence, and so is one that nobody has renewed for a while: its process is gone. The memory
    still holds what would have come, and without this rule every Visualizer would freeze on the last loud moment."""
    return bool(clock.open) and clock.pace > 0.0 and time_ - clock.renewed <= layout.DEAD_AFTER


def _fade(clock, begin: int, sound: np.ndarray) -> None:
    """The fade around a play or pause, the same straight line that the ear hears."""
    if begin >= clock.fadeBegins + clock.fadeFrames:
        if clock.fadeTo != 1.0:
            sound *= np.float32(clock.fadeTo)
        return
    behind = np.arange(begin - clock.fadeBegins, begin - clock.fadeBegins + len(sound), dtype=np.float64)
    part = np.clip(behind / clock.fadeFrames, 0.0, 1.0) if clock.fadeFrames else (behind >= 0).astype(np.float64)
    sound *= (clock.fadeFrom + (clock.fadeTo - clock.fadeFrom) * part).astype(np.float32)[:, None]


class _Map:
    """All of the memory with this name, for reading. ``view`` must not be held beyond ``close``."""

    if sys.platform == "win32":
        def __init__(self, name: str) -> None:
            import ctypes
            from ctypes import wintypes

            system = ctypes.WinDLL("kernel32", use_last_error=True)
            system.OpenFileMappingW.argtypes = wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR
            system.OpenFileMappingW.restype = wintypes.HANDLE
            system.MapViewOfFile.argtypes = wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t
            system.MapViewOfFile.restype = ctypes.c_void_p
            system.UnmapViewOfFile.argtypes = (ctypes.c_void_p,)
            system.CloseHandle.argtypes = (wintypes.HANDLE,)
            read = 4  # FILE_MAP_READ
            handle = system.OpenFileMappingW(read, False, "Local\\" + name)
            address = system.MapViewOfFile(handle, read, 0, 0, 0) if handle else None
            problem = ctypes.get_last_error()
            if handle:
                system.CloseHandle(handle)  # the view keeps the memory, and only the writer its name
            if not address:
                raise RingGone(problem, f"there is no ring {name}")
            self._address, self._free = address, system.UnmapViewOfFile
            size = layout.HEAD.of((ctypes.c_char * layout.HEAD.size).from_address(address)).bytes
            self.view = memoryview((ctypes.c_char * size).from_address(address)).cast("B").toreadonly()

        def close(self) -> None:
            address, self._address, self.view = self._address, None, None
            if address:
                self._free(address)
    else:
        def __init__(self, name: str) -> None:
            try:
                file = os.open(f"/dev/shm/{name}", os.O_RDONLY | os.O_CLOEXEC)
            except OSError as exc:
                raise RingGone(exc.errno, f"there is no ring {name}") from exc
            try:
                self._memory = mmap.mmap(file, 0, prot=mmap.PROT_READ)
            finally:
                os.close(file)
            self.view = memoryview(self._memory)

        def close(self) -> None:
            self.view = None
            self._memory.close()
