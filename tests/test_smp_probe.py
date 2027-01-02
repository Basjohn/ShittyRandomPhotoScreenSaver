"""What a music file says of itself, as Python has it (``Probe``): its title and the like in every coding a tag knows, its cover,
how long and of what kind its sound is; that it says nothing where nothing is written, reads no picture that nobody asked for,
reads little of a file, runs beside everything else and can be stopped. Every format, kind of tag and damage are ``native/audio/tests/probe_test.cpp``'s.
Nothing sounds."""
from __future__ import annotations

import os
import random
import struct
import sys
import threading
import time
from pathlib import Path

import pytest

from core import smp as gate
from smp.audio import loader
from tests._audio_core import skip_where_it_is_older
from tests._music_files import FORMATS, png

INSTALLED = Path(__file__).resolve().parents[1] / loader.FOLDERS[loader.MODULE_NAME]
pytestmark = pytest.mark.skipif(not INSTALLED.is_dir(), reason="this checkout has no audio core (release/audio_module)")
RATE = 48000
TEXTS, LISTS = ("title", "album", "date", "comment"), ("artists", "album_artists", "genres", "composers")
NUMBERS = ("track", "tracks", "disc", "discs", "year")


@pytest.fixture
def core(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py", gate.SMP_FLAG])
    return loader.load().module


def _frame(name: str, body: bytes) -> bytes:
    return name.encode() + struct.pack(">I2x", len(body)) + body


def _text(name: str, value: str | bytes, coding: int = 1) -> bytes:
    if isinstance(value, str):
        value = "\ufeff".encode("utf-16-le") + value.encode("utf-16-le")
    return _frame(name, bytes([coding]) + value)


def _png(width: int, height: int, size: int = 4000) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", width, height) + bytes(size)


def _picture(shows: int, picture: bytes) -> bytes:
    return _frame("APIC", b"\0image/png\0" + bytes([shows]) + b"a word\0" + picture)


def _wav(path: Path, *frames: bytes, seconds: float = 0.5, chunks: bytes = b"") -> Path:
    """A second of it has as many bits as 48 kHz, stereo and 16 bit make, with the frames of an ID3 tag behind the sound."""
    data = bytes(4 * round(seconds * RATE))
    inside = b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 2, RATE, RATE * 4, 4, 16) + b"data" + struct.pack("<I", len(data)) + data + chunks
    if frames:
        tag = b"".join(frames)
        tag = b"ID3\3\0\0" + bytes(len(tag) >> shift & 127 for shift in (21, 14, 7, 0)) + tag
        inside += b"id3 " + struct.pack("<I", len(tag)) + tag + bytes(len(tag) % 2)
    path.write_bytes(b"RIFF" + struct.pack("<I", len(inside)) + inside)
    return path


def test_a_song_says_what_it_is_called(core, tmp_path):
    file = _wav(tmp_path / "ein Name \u266b.wav", _text("TIT2", "\u00dcber \u6771\u4eac \U0001d11e"), _text("TPE1", "One\0Two"), _text("TPE2", "AC/DC"),
                _text("TALB", "Whole"), _text("TRCK", "3/12"), _text("TPOS", "1"), _text("TYER", "1999"), _text("TCON", "(17)"),
                _text("TCOM", "She"), _frame("COMM", b"\0eng\0So it is."), seconds=1.5)
    found = core.Probe(str(file)).run()
    assert {key: found[key] for key in (*TEXTS, *LISTS, *NUMBERS)} == dict(
        title="\u00dcber \u6771\u4eac \U0001d11e", album="Whole", date="1999", comment="So it is.", artists=["One", "Two"], album_artists=["AC/DC"],
        genres=["Rock"], composers=["She"], track=3, tracks=12, disc=1, discs=None, year=1999)
    assert found["cover"] is None


def test_the_credit_the_single_names_and_what_a_song_is_sorted_by_are_told(core, tmp_path):
    file = _wav(tmp_path / "credit.wav", _text("TPE1", "One feat. Two"), _frame("TXXX", b"\0ARTISTS\0One/Two"), _text("TPE2", "AC/DC; Others"),
                _text("TSOP", "One, The"), _text("TORY", "1968"), _text("TCMP", "1"))
    found = core.Probe(str(file)).run()
    names = ("artist", "artists", "album_artist", "album_artists", "artist_sort", "title_sort", "original_date", "compilation")
    assert {name: found[name] for name in names} == dict(artist="One feat. Two", artists=["One", "Two"], album_artist="AC/DC; Others",
        album_artists=["AC/DC", "Others"], artist_sort="One, The", title_sort="", original_date="1968", compilation=True)


def test_what_nobody_has_written_is_empty_and_what_the_sound_tells_is_there(core, tmp_path):
    file = _wav(tmp_path / "bare.wav", seconds=1.5)
    found = core.Probe(str(file)).run()
    assert [found[key] for key in TEXTS] == [""] * len(TEXTS) and [found[key] for key in LISTS] == [[]] * len(LISTS)
    assert [found[key] for key in (*NUMBERS, "cover")] == [None] * (len(NUMBERS) + 1)
    assert found["bit_rate"] == 32 * RATE
    measured = core.Measure(str(file), places=5).run()                  # the same words for the same song
    shared = ("frames", "format", "codec", "not_played", "fault", "reason")
    assert {key: found[key] for key in shared} == {key: measured[key] for key in shared} and found["frames"] == 3 * RATE // 2


def test_a_text_is_read_in_the_coding_its_tag_names(core, tmp_path):
    def title(value: bytes, coding: int) -> str:
        return core.Probe(str(_wav(tmp_path / "song.wav", _text("TIT2", value, coding)))).run()["title"]

    name = "Caf\u00e9 \u20ac"
    assert title(name.encode("cp1252"), 0) == title(name.encode(), 0) == title(name.encode(), 3) == title(name.encode("utf-16-be"), 2) == name
    broken = title(name.encode("cp1252"), 3)                            # it calls itself UTF-8 and is none
    assert broken.startswith("Caf\ufffd") and "\u00e9" not in broken


def test_the_front_cover_comes_only_when_it_is_asked_for(core, tmp_path):
    psutil = pytest.importorskip("psutil")
    front = _png(640, 480, 8_000_000)
    file = _wav(tmp_path / "song.wav", _text("TIT2", "x"), _picture(4, _png(9, 9)), _picture(3, front))
    process, read = psutil.Process(), []
    for wanted in (False, True):
        before = process.io_counters().read_bytes
        found = core.Probe(str(file), cover=wanted).run()
        read.append(process.io_counters().read_bytes - before)
        assert found["title"] == "x"
        assert found["cover"] == dict(kind="png", width=640, height=480, size=len(front), front=True, data=front if wanted else None)
    if sys.platform == "win32":                                         # elsewhere it counts what came from the disk itself
        assert read[0] < len(front) / 4 and read[1] >= len(front)
    back = core.Probe(str(_wav(tmp_path / "back.wav", _picture(4, _png(9, 9)))), cover=True).run()["cover"]
    assert back["width"] == 9 and not back["front"] and back["data"] == _png(9, 9)
    assert core.Probe(str(_wav(tmp_path / "none.wav", _picture(3, b"no picture" * 50)))).run()["cover"] is None


def test_what_cannot_be_played_says_why_and_still_what_it_is_called(core, tmp_path):
    tag = _text("TIT2", "Name")
    broken = tmp_path / "broken.mp3"
    broken.write_bytes(b"ID3\3\0\0" + bytes((0, 0, 0, len(tag))) + tag + b"no music" * 1000)
    gone = core.Probe(str(tmp_path / "gone.wav")).run()
    assert gone["fault"] == "cannot_read" and gone["reason"] and gone["title"] == "" and gone["cover"] is None
    found = core.Probe(str(broken)).run()
    assert found["fault"] and found["reason"] and found["title"] == "Name"
    for one in (gone, found):
        assert (one["format"]["rate"], one["codec"], one["bit_rate"], one["frames"]) == (0, "", None, None)
    file = _wav(tmp_path / "cut.wav", _text("TIT2", "behind the sound"), seconds=2)
    file.write_bytes(file.read_bytes()[:RATE * 4])                      # its second half and its tag are lost
    found = core.Probe(str(file)).run()
    assert 0.9 * RATE < found["frames"] <= RATE and (found["title"], found["codec"]) == ("", "pcm")


def test_a_damaged_tag_harms_nobody(core, tmp_path):
    whole = _wav(tmp_path / "whole.wav", _text("TIT2", "Name"), _text("TPE1", b"One", 3), _picture(3, _png(5, 5, 300)), seconds=0.01).read_bytes()
    draw, file, titles = random.Random(5), tmp_path / "harmed.wav", 0
    for _ in range(300):
        harmed = bytearray(whole)
        for _ in range(draw.randint(1, 6)):
            harmed[draw.randrange(1900, len(harmed))] = draw.choice((0, 255, draw.randrange(256)))
        file.write_bytes(harmed)
        found = core.Probe(str(file), cover=True).run()
        assert all(type(found[key]) is str for key in TEXTS) and all(type(one) is str for key in LISTS for one in found[key])
        assert found["cover"] is None or len(found["cover"]["data"]) == found["cover"]["size"]
        assert found["frames"] == 480
        titles += found["title"] == "Name"
    assert titles > 100


UNIT = 64 * 1024  # what the core asks a disk for at the least


def test_a_look_at_200_files_of_every_format_reads_little_of_them(tmp_path, request):
    """A library is read once from end to end, and here is what that costs: at most a third of a megabyte for each file on the average,
    however long it is. The core before this one (ABI 20) read twice as much. Each file is gone before the next one is made."""
    psutil = pytest.importorskip("psutil")
    skip_where_it_is_older()
    core = request.getfixturevalue("core")
    draw, process, read, by_the_system, whole = random.Random(3), psutil.Process(), 0, 0, 0
    lengths = {name: len(make("x", b"", 12)[0]) / 12 for name, (_end, _codec, _told, make) in FORMATS.items()}     # of a second
    for number in range(200):
        name = list(FORMATS)[number % len(FORMATS)]
        end, codec, is_told, make = FORMATS[name]
        cover = png(draw.randrange(30_000, 400_000)) if number // len(FORMATS) % 2 else b""
        title = f"\u0e40\u0e1e\u0e25\u0e07 \U0001f600 {number}"
        data, frames = make(title, cover, draw.randrange(600_000, 1_400_000) / lengths[name])
        file = tmp_path / f"{number}.{end}"
        with open(os.open(file, os.O_CREAT | os.O_WRONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_SHORT_LIVED", 0)), "wb") as out:
            out.write(data)                                             # short-lived: Windows keeps it in memory as long as it can
        before = process.io_counters().read_bytes
        found = core.Probe(str(file)).run()
        by_the_system += process.io_counters().read_bytes - before
        file.unlink()
        case = (name, number, len(data), len(cover), found["read"])
        assert (found["title"], found["codec"], found["fault"]) == (title, codec, ""), case
        assert (found["cover"] or {}).get("size", 0) == len(cover), case
        assert found["estimated"] is not is_told, case
        assert found["frames"] == frames if is_told else abs(found["frames"] - frames) < 0.02 * frames, case
        # A guess looks at five more places. Ogg's pages are read whole, for their checksums.
        units = 15 if not is_told else 13 if codec in ("opus", "vorbis") else 10
        assert 0 < found["read"] <= min(len(data), units * UNIT), case
        read, whole = read + found["read"], whole + len(data)
    assert read <= 200 * 5 * UNIT < whole / 3, read
    if sys.platform == "win32":                                         # elsewhere it counts what came from the disk itself
        assert read <= by_the_system < 1.05 * read


def _endless(path: Path, megabytes: int) -> Path:
    """Frames of an AAC stream that say nowhere how many they are. Something else lies among the first of them, so nobody can go by these
    and all have to be counted."""
    frame = bytes((0xFF, 0xF1, 0x4C, 0x40, 0x01, 0x7F, 0xFC, 0, 0, 0, 7))    # eleven bytes, mono, with silence in them
    path.write_bytes(frame * 50 + b"\x11" * 99 + frame * (megabytes * 2 ** 20 // len(frame)))
    return path


def test_it_runs_beside_everything_else_and_stops_at_once(core, tmp_path):
    """Other threads of Python run while it does, and one of them stops it."""
    file = _endless(tmp_path / "long.aac", 48)
    began = time.perf_counter()
    assert core.Probe(str(file)).run() is not None
    whole = time.perf_counter() - began
    job, answers = core.Probe(str(file)), []
    thread = threading.Thread(target=lambda: answers.append((job.run(), time.perf_counter())))
    thread.start()
    time.sleep(whole / 4)                                               # it returns while the other one still counts
    assert thread.is_alive()
    stopped = time.perf_counter()
    job.stop()
    thread.join(30)
    assert answers[0][0] is None and answers[0][1] - stopped < whole / 4
    assert job.run() is None                                            # it stays stopped


def test_only_a_path_is_asked_for(core, tmp_path):
    for bad in ((), (5,), ("a\0b",)):
        with pytest.raises((TypeError, ValueError)):
            core.Probe(*bad)


def test_with_the_gate_shut_there_is_nothing_to_ask(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py"])
    with pytest.raises(loader.AudioCoreUnavailable):
        loader.load()
