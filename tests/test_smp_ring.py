"""The ring through which the Visualizers see the player's sound: the layout is the same on both sides, and the reader
(``smp/audio/ring.py``) gives what is heard, whatever the writer does meanwhile. The writer here is Python and writes by
the layout alone; the real one is ``native/audio/tests/ring_test.cpp``'s and ``native/audio/check.py``'s."""
from __future__ import annotations

import ctypes
import mmap
import os
import re
import sys
import time
import uuid
from pathlib import Path

import numpy as np
import pytest

from smp.audio import ring, ring_layout as layout

HEADER = Path(__file__).resolve().parents[1] / "native" / "audio" / "src" / "ring_layout.h"
RATE = 48000
SECOND = 1_000_000_000


def _written_down(text: str) -> tuple[dict[str, int | bytes], dict[str, list[tuple[str, str]]]]:
    """The header's constants and its records' fields, with their types as ``struct`` calls them."""
    constants = {name: int(value) for name, value in re.findall(r"constexpr \w+ k(\w+) = (\d+);", text)}
    constants["Abi"] = int(re.search(r"#define SRPSS_AUDIO_RING_ABI (\d+)", text)[1])
    constants["Magic"] = "".join(re.findall(r"'(.)'", re.search(r"kMagic\[8\] = \{(.+?)\}", text)[1])).encode()
    kinds = {"uint32_t": "I", "uint64_t": "Q", "int64_t": "q", "double": "d", "float": "f"}
    records = {}
    for name, body in re.findall(r"^struct (\w+) \{\n(.+?)^\};", text, re.MULTILINE | re.DOTALL):
        records[name] = [(field, f"{count}s" if count else kinds[kind])
                         for kind, field, count in re.findall(r"^    (\w+) (\w+)(?:\[(\d+)\])?;", body, re.MULTILINE)]
    return constants, records


def _computers_clock() -> int:
    """The system's own counter in nanoseconds, as ``View::clock`` in the core's ``ring_view.h`` asks for it."""
    if sys.platform != "win32":
        return time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    ticks, second = ctypes.c_int64(), ctypes.c_int64()
    ctypes.windll.kernel32.QueryPerformanceFrequency(ctypes.byref(second))
    ctypes.windll.kernel32.QueryPerformanceCounter(ctypes.byref(ticks))
    return ticks.value * SECOND // second.value


def test_the_readers_now_is_the_computers_own_clock():
    """The core says when a frame is heard by the same one (``the_clock_of_the_ring_is_the_computers_own``). With another zero
    every Visualizer would see silence, or another moment."""
    for _ in range(1000):
        before, now, after = _computers_clock(), time.perf_counter_ns(), _computers_clock()
        assert before - 1000 <= now <= after + 1000


def test_both_sides_have_the_same_layout():
    text = HEADER.read_text(encoding="utf-8")
    constants, records = _written_down(text)
    assert constants == {"Abi": layout.RING_ABI, "Magic": layout.MAGIC, "NowAt": layout.NOW_AT, "LanesAt": layout.LANES_AT,
                         "HeaderBytes": layout.HEADER_BYTES, "Blocks": layout.BLOCKS, "BlockBytes": layout.BLOCK_BYTES,
                         "DeadAfter": layout.DEAD_AFTER, "NewTrack": layout.NEW_TRACK, "Jump": layout.JUMP, "Gap": layout.GAP}
    mine = {name: [(field.rstrip("_"), kind) for field, kind in fields] for name, fields in layout.FIELDS.items()}
    assert records == mine
    sizes = {name: int(size) for name, size in re.findall(r"sizeof\((\w+)\) == (\d+)", text)}   # so nothing lies between them
    assert sizes == {name: layout.Record(name).size for name in layout.FIELDS} and len(sizes) == 4
    # Control: another order, type or number is seen.
    for old, new in (("int64_t since; ", "int64_t until; "), ("float level; ", "double level; "), ("kBlocks = 2048", "kBlocks = 1024")):
        assert text.count(old) == 1 and _written_down(text.replace(old, new)) != (constants, records)


class Host:
    """The writer's side, by the layout alone. Channel c of frame f holds the number ``value(f, c)``."""

    def __init__(self, channels: int = 2, rate: int = RATE) -> None:
        self.name = f"srpss_audio_{uuid.uuid4().hex}"
        size = layout.HEADER_BYTES + layout.BLOCKS * (layout.BLOCK.size + layout.BLOCK_BYTES)
        if sys.platform == "win32":
            self.memory = mmap.mmap(-1, size, tagname="Local\\" + self.name)
        else:
            file = os.open(f"/dev/shm/{self.name}", os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o400)
            os.ftruncate(file, size)
            self.memory = mmap.mmap(file, size)
            os.close(file)
        self.channels, self.frames = channels, layout.BLOCK_BYTES // (4 * channels)
        self.turn, self.head_turn = 0, 0
        self.memory[:layout.HEAD.size] = layout.HEAD.bytes(magic=layout.MAGIC, abi=layout.RING_ABI, lanes=1, bytes=size, turn=0)
        heads = layout.HEADER_BYTES
        self.lane = dict(heads=heads, sound=heads + layout.BLOCKS * layout.BLOCK.size, blocks=layout.BLOCKS,
                         blockBytes=layout.BLOCK_BYTES, rate=rate, channels=channels, layout=0, frames=self.frames, written=0)
        self.now = dict(open=1, epoch=1, revision=0, spare=0, renewed=0, pace=float(rate), frame=0, heard=0, since=0, until=2 ** 63 - 1,
                        fadeFrom=1.0, fadeTo=1.0, fadeBegins=0, fadeFrames=0)
        for number in range(layout.BLOCKS):
            self.head(number, number=-1)
        self.tell()

    def close(self) -> None:
        self.memory.close()
        if sys.platform != "win32":
            os.unlink(f"/dev/shm/{self.name}")

    def tell(self, **now) -> None:
        """Says what is heard when. The clock counts as renewed at the time at which a frame is heard."""
        self.now.update(now)
        if "heard" in now and "renewed" not in now:
            self.now["renewed"] = now["heard"]
        self.head_turn += 2
        self.memory[layout.NOW_AT:layout.NOW_AT + layout.NOW.size] = layout.NOW.bytes(**self.now)
        self.memory[layout.LANES_AT:layout.LANES_AT + layout.LANE.size] = layout.LANE.bytes(**self.lane)
        self.memory[24:32] = self.head_turn.to_bytes(8, "little")

    def head(self, slot: int, **values) -> None:
        self.turn += 1
        block = {"before": self.turn, "number": 0, "track": 1, "frame": 0, "rate": self.lane["rate"], "from_": 0, "begins": 0, "heard": 3,
                 "level": 1.0, "loudness": float("nan"), "after": self.turn, **values}
        at = self.lane["heads"] + slot % layout.BLOCKS * layout.BLOCK.size
        self.memory[at:at + layout.BLOCK.size] = layout.BLOCK.bytes(**block)

    def value(self, first: int, count: int) -> np.ndarray:
        places = np.arange(first, first + count, dtype=np.int64)[:, None] * self.channels + np.arange(self.channels)
        return (places % 8_000_000 + 1).astype(np.float32)

    def write(self, first_block: int, blocks: int, **head) -> None:
        for number in range(first_block, first_block + blocks):
            at = self.lane["sound"] + number % layout.BLOCKS * layout.BLOCK_BYTES
            sound = self.value(number * self.frames, self.frames).tobytes()
            self.memory[at:at + len(sound)] = sound
            self.head(number, **{"number": number, "frame": number * self.frames, **head})
        self.lane["written"] = (first_block + blocks) * self.frames


@pytest.fixture
def hosted():
    """Makes writers with their readers."""
    made = []

    def make(**kwargs) -> tuple[Host, ring.RingReader]:
        host = Host(**kwargs)
        made.append(host)
        reader = ring.RingReader(host.name)
        made.append(reader)
        return host, reader

    yield make
    for one in reversed(made):
        one.close()


@pytest.mark.parametrize("channels", (1, 2, 6, 8))
def test_the_reader_gives_the_frames_that_are_heard_now_or_later(hosted, channels):
    host, reader = hosted(channels=channels)
    # Past the end of the memory: it begins again at its front, somewhere inside what is asked for.
    first = layout.BLOCKS - 40
    host.write(first, 120)
    middle = (first + 41) * host.frames + 7
    host.tell(frame=middle, heard=5 * SECOND)
    for later in (0, 1, 333, 480):                                      # frames that have been heard since the clock was written
        now = 5 * SECOND + later * SECOND // RATE
        look = reader.heard(2048, now=now)
        assert (look.rate, look.place, look.plays, look.open, look.epoch) == (RATE, middle + later, True, True, 1)
        assert np.array_equal(look.sound, host.value(middle + later - 2048, 2048)) and look.sound.dtype == np.float32
    look = reader.heard(100, ahead=0.01, now=5 * SECOND)
    assert np.array_equal(look.sound, host.value(middle + 480 - 100, 100))
    look.sound[:] = 0                                                   # it is the caller's own
    assert reader.heard(100, ahead=0.01, now=5 * SECOND).sound.all()
    with pytest.raises((ValueError, TypeError)):
        reader._sound[0] = 0                                            # and what lies there is nobody's to change
    end = host.lane["written"]
    look = reader.heard(200, ahead=(end + 50 - middle) / RATE, now=5 * SECOND)   # not all of it is there yet
    assert np.array_equal(look.sound[:150], host.value(end - 150, 150)) and not look.sound[150:].any()


def test_the_sound_begins_and_ends_with_the_ear(hosted):
    host, reader = hosted()
    host.write(0, 40)
    # It went on at frame 1000 with a fade of 100 frames, and will have faded away before frame 3000.
    host.tell(frame=1500, heard=0, since=1000, until=3000, fadeFrom=0.0, fadeTo=1.0, fadeBegins=1000, fadeFrames=100)
    sound = reader.heard(1200, now=0).sound
    own = host.value(300, 1200)
    assert not sound[:701].any() and np.array_equal(sound[800:], own[800:])
    assert np.allclose(sound[700:800], own[700:800] * (np.arange(100) / 100)[:, None], rtol=1e-6)
    host.tell(fadeFrom=1.0, fadeTo=0.0, fadeBegins=2900)
    sound, own = reader.heard(400, ahead=1700 / RATE, now=0).sound, host.value(2800, 400)
    assert np.array_equal(sound[:101], own[:101]) and not sound[200:].any()
    assert np.allclose(sound[100:200], own[100:200] * (1 - np.arange(100) / 100)[:, None], rtol=1e-6)


@pytest.mark.parametrize("what", ("stands", "nobody renews it", "nobody writes any more"))
def test_a_player_that_stands_or_is_gone_is_silence(hosted, monkeypatch, what):
    host, reader = hosted()
    host.write(0, 100)
    host.tell(frame=10000, heard=SECOND)
    now = SECOND
    if what == "nobody renews it":                                      # its process was killed in the middle of the sound
        assert reader.heard(512, now=SECOND + layout.DEAD_AFTER).sound.all()
        now = SECOND + layout.DEAD_AFTER + 1
    else:
        host.tell(**({"pace": 0.0} if what == "stands" else {"open": 0}))
    look = reader.heard(512, now=now)
    assert not look.sound.any() and not look.plays and reader.about(now=now) is None
    assert look.open is (what != "nobody writes any more")
    # Control: without this rule every Visualizer stays on the last loud moment, for ever.
    monkeypatch.setattr(ring, "_plays", lambda clock, time_: True)
    assert reader.heard(512, now=now).sound.all()


def test_a_writer_that_dies_in_the_middle_of_its_header_holds_nobody_up(hosted):
    host, reader = hosted()
    host.write(0, 100)
    host.tell(frame=10000, heard=SECOND)
    assert reader.heard(512, now=SECOND).sound.all()
    host.memory[24:32] = (host.head_turn + 1).to_bytes(8, "little")     # its last turn never ends
    look = reader.heard(512, now=SECOND + SECOND // 10)                 # the clock that was read before still holds
    assert look.place == 10000 + RATE // 10 and np.array_equal(look.sound, host.value(look.place - 512, 512))
    late = SECOND + layout.DEAD_AFTER + 1
    assert not reader.heard(512, now=late).sound.any() and reader.about(now=late) is None
    with ring.RingReader(host.name) as another:                         # one that never saw a whole header
        look = another.heard(512, now=SECOND)
        assert look.sound.shape == (512, 0) and not look.plays and another.about(now=SECOND) is None


class Meddler:
    """The sound, with somebody who writes at the moment in which the reader copies it."""

    def __init__(self, sound: np.ndarray, act) -> None:
        self._sound, self._act = sound, act

    def __getitem__(self, part):
        self._act()
        return self._sound[part]


def test_a_reader_that_is_overtaken_goes_on_from_the_present(hosted):
    host, reader = hosted()
    host.write(0, 100)
    host.tell(frame=20000, heard=0)
    assert reader.heard(1024, now=0).sound.all()
    clean, calls = reader._sound, []

    def overwritten() -> None:                                          # by the sound of one lap later, and once only
        if not calls:
            calls.append(1)
            host.write(layout.BLOCKS, 100)
            host.tell(frame=layout.BLOCKS * host.frames + 20000)

    reader._sound = Meddler(clean, overwritten)
    look = reader.heard(1024, now=0)
    assert look.place == layout.BLOCKS * host.frames + 20000
    assert np.array_equal(look.sound, host.value(look.place - 1024, 1024))
    host.tell(frame=20000)                                              # what is asked for is gone, and it stays gone
    assert not reader.heard(1024, now=0).sound.any()

    # A writer that has begun and not ended: the number is still the old one, and the sound is not.
    host.write(0, 100)
    host.tell(frame=20000)
    number = 20000 // host.frames
    at = host.lane["heads"] + number * layout.BLOCK.size
    reader._sound = Meddler(clean, lambda: host.memory.__setitem__(slice(at, at + 8), (10 ** 9).to_bytes(8, "little")))
    assert not reader.heard(1024, now=0).sound.any()
    reader._sound = clean
    host.write(0, 100)
    # Another stream has begun: its frames have the same numbers and are other ones.
    reader._sound = Meddler(clean, lambda: host.tell(epoch=host.now["epoch"] + 1))
    assert not reader.heard(1024, now=0).sound.any()


def test_the_reader_knows_whose_sound_it_is(hosted):
    host, reader = hosted()
    host.write(0, 10, track=7, frame=0)
    for number in range(10):
        host.head(number, number=number, track=7, frame=100000 + number * host.frames // 2, rate=RATE // 2, level=0.5, loudness=-9.0)
    host.head(10, number=10, track=8, frame=0, from_=200, begins=layout.NEW_TRACK)
    host.lane["written"] = 11 * host.frames
    host.tell(frame=0, heard=0)
    for place, wanted in ((1000, (7, 100500, 0.5, -9.0)), (10 * host.frames + 199, (7, 100000 + (10 * host.frames + 199) // 2, 0.5, -9.0)),
                          (10 * host.frames + 203, (8, 3, 1.0, None))):
        about = reader.about(now=place * SECOND // RATE)
        assert (about.track, about.level) == (wanted[0], wanted[2]) and abs(about.frame - wanted[1]) <= 1
        assert about.loudness == wanted[3] if wanted[3] is not None else np.isnan(about.loudness)
    assert reader.about(now=12 * host.frames * SECOND // RATE) is None


def test_another_stream_in_the_same_memory(hosted):
    host, reader = hosted()
    host.write(0, 20)
    host.tell(frame=5000, heard=0)
    assert reader.heard(512, now=0).sound.shape == (512, 2)
    host.channels, host.frames = 8, layout.BLOCK_BYTES // 32
    host.lane.update(channels=8, frames=host.frames, rate=96000, written=0)
    host.write(0, 60)
    host.tell(frame=5000, pace=96000.0, epoch=2)
    look = reader.heard(512, now=0)
    assert (look.rate, look.epoch) == (96000, 2) and np.array_equal(look.sound, host.value(5000 - 512, 512))
    host.lane.update(channels=0, frames=0, rate=0, written=0)           # there was no stream yet
    host.tell(epoch=3, pace=0.0)
    look = reader.heard(512, now=0)
    assert look.sound.shape == (512, 0) and look.rate == 0 and reader.about(now=0) is None


def test_only_a_ring_of_this_version_is_read(hosted):
    with pytest.raises(ring.RingGone):
        ring.RingReader("srpss_audio_" + "0" * 32)
    host, _ = hosted()
    for at, data in ((8, (layout.RING_ABI + 1).to_bytes(4, "little")), (0, b"SOMEBODY")):
        kept = host.memory[at:at + len(data)]
        host.memory[at:at + len(data)] = data
        with pytest.raises(ring.RingGone, match=f"version {layout.RING_ABI}"):
            ring.RingReader(host.name)
        host.memory[at:at + len(data)] = kept
    ring.RingReader(host.name).close()
