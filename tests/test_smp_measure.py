"""The audio core's one pass over a song as Python has it (``Measure``, ``album_loudness`` and ``command(measured=...)``): its
loudness against a second computation of the standard, by the spectrum instead of filters; the hash of its packets; that it
reads a file once, runs beside everything else and can be stopped. The arithmetic itself, every format, damage and parts are
``native/audio/tests/measure_test.cpp``'s, and FFmpeg judges it in ``native/audio/judge_loudness.py``. Nothing sounds."""
from __future__ import annotations

import hashlib
import math
import os
import struct
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from core import smp as gate
from smp.audio import loader

INSTALLED = Path(__file__).resolve().parents[1] / loader.FOLDERS[loader.MODULE_NAME]
pytestmark = pytest.mark.skipif(not INSTALLED.is_dir(), reason="this checkout has no audio core (release/audio_module)")
RATE = 48000


@pytest.fixture
def core(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py", gate.SMP_FLAG])
    return loader.load().module


def _wav(path: Path, sound: np.ndarray, behind: bytes = b"") -> Path:
    """Frames by channels, in 32 bit floats."""
    data = sound.astype("<f4").tobytes()
    form = struct.pack("<HHIIHH", 3, sound.shape[1], RATE, RATE * 4 * sound.shape[1], 4 * sound.shape[1], 32)
    inside = b"WAVEfmt " + struct.pack("<I", len(form)) + form + b"data" + struct.pack("<I", len(data)) + data + behind
    path.write_bytes(b"RIFF" + struct.pack("<I", len(inside)) + inside)
    return path


def _music(seconds: float, seed: int, level: float = 0.1) -> np.ndarray:
    """Noise in stereo whose loudness changes every second, now and then by more than the gate lets pass."""
    draw = np.random.default_rng(seed)
    steps = 10.0 ** (draw.uniform(-30, 0, math.ceil(seconds)) / 20)
    return level * draw.normal(size=(round(seconds * RATE), 2)) * np.repeat(steps, RATE)[:round(seconds * RATE), None]


def powers(sound: np.ndarray) -> np.ndarray:
    """Of every piece of 0.4 seconds, by ITU-R BS.1770 written down a second time: the two filters are factors of the spectrum
    here."""
    turn = np.exp(-2j * np.pi * np.fft.rfftfreq(2 * len(sound)))
    weight = np.ones(len(turn), dtype=complex)
    for b, a in (((1.53512485958697, -2.69169618940638, 1.19839281085285), (1, -1.69065929318241, 0.73248077421585)),
                 ((1, -2, 1), (1, -1.99004745483398, 0.99007225036621))):
        weight *= np.polyval(b[::-1], turn) / np.polyval(a[::-1], turn)
    heard = np.fft.irfft(np.fft.rfft(sound, 2 * len(sound), axis=0) * weight[:, None], axis=0)[:len(sound)]
    sums = np.concatenate([[0.0], np.cumsum((heard ** 2).sum(axis=1))])
    begins = np.arange(0, len(sound) - 19200 + 1, 4800)
    return (sums[begins + 19200] - sums[begins]) / 19200


def loudness(*songs: np.ndarray) -> float:
    """Of the pieces of all these songs together."""
    all_ = np.concatenate([powers(song) for song in songs])
    all_ = all_[all_ > 10 ** ((-70 + 0.691) / 10)]
    return 10 * math.log10(all_[all_ > all_.mean() / 10].mean()) - 0.691


def test_the_loudness_is_that_of_the_standard(core, tmp_path):
    songs = [_music(9.3, seed, 0.3 / 2 ** seed) for seed in range(4)]
    found = [core.Measure(str(_wav(tmp_path / f"{i}.wav", song))).run() for i, song in enumerate(songs)]
    for song, one in zip(songs, found):
        assert one["loudness"] == pytest.approx(loudness(song), abs=0.02)
        highest = np.abs(song).max()
        assert highest * 0.999 < one["peak"] < highest * 1.5 and one["mixture"] == one["peak"]
    album = core.album_loudness([one["blocks"] for one in found])
    assert album == pytest.approx(loudness(*songs), abs=0.05)
    assert abs(album - np.mean([one["loudness"] for one in found])) > 1                    # which no mean of theirs would give
    assert core.album_loudness([]) is None and core.album_loudness([found[0]["blocks"]]) == pytest.approx(found[0]["loudness"], abs=0.05)
    for bad in ([b"short"], ["text"], 5):
        with pytest.raises((TypeError, ValueError)):
            core.album_loudness(bad)


def test_the_waveform_has_the_lowest_and_the_highest_value_of_every_place(core, tmp_path):
    song = _music(7.0, 5)
    found = core.Measure(str(_wav(tmp_path / "song.wav", song)), places=70).run()
    waveform = np.frombuffer(found["waveform"], np.int8).reshape(70, 2) / 127 * found["peak"]
    step, place = found["peak"] / 127, len(song) // 70
    for i, (low, high) in enumerate(waveform):                          # the edge of a place is an eighth of it wide
        own, around = song[i * place:(i + 1) * place], song[max(i * place - place // 8, 0):(i + 1) * place + place // 8]
        assert around.min() - step < low < own.min() + step and own.max() - step < high < around.max() + step
    assert waveform.max() > 5 * waveform[:, 1].min()
    assert len(core.Measure(str(tmp_path / "song.wav")).run()["waveform"]) == 2000
    for places in (0, 10 ** 6):
        with pytest.raises(ValueError):
            core.Measure(str(tmp_path / "song.wav"), places=places)


def test_the_line_says_where_the_song_is_loud_and_night_mode_goes_by_it(core, tmp_path):
    song = np.random.default_rng(11).normal(size=(round(40.2 * RATE), 2)) * 0.05
    song[RATE * 10:RATE * 30] *= 0.1
    song[RATE * 30:RATE * 32] = 0
    file = str(_wav(tmp_path / "song.wav", song))
    found = core.Measure(file).run()
    line = np.frombuffer(found["line"], np.uint8).reshape(-1, 2)
    assert len(line) == 81                                              # one for the last fifth of a second, too
    loud, high = -70 + 0.3 * line.T
    assert loud[2:18].mean() - loud[22:58].mean() == pytest.approx(20, abs=0.5) and not line[62:63].any() and loud[66:].min() > -50
    for i, piece in enumerate(np.split(song, range(RATE // 2, len(song), RATE // 2))):
        if np.abs(piece).max() > 0:
            assert high[i] > 20 * math.log10(np.abs(piece).max()) - 0.01

    def play(**wish) -> np.ndarray:
        engine = core.Engine(rate=RATE)
        try:
            engine.command(1, "sound", **wish)
            engine.command(2, "track", track=1, path=file, measured={"line": found["line"]})
            engine.command(3, "play")
            return np.frombuffer(engine.advance(RATE * 40), np.float32).reshape(-1, 2)
        finally:
            engine.close()

    day, night = play(), play(night=True)
    gain = 20 * np.log10(np.abs(night[:, 0]) / np.maximum(np.abs(day[:, 0]), 1e-9) + 1e-9)
    heard = np.abs(day[:, 0]) > 1e-3
    place = np.arange(len(day)) / RATE
    first, soft = gain[heard & (place > 1) & (place < 9)], gain[heard & (place > 15) & (place < 26)]
    assert np.ptp(first) < 1e-3 and np.ptp(soft) < 1e-3 and soft.mean() - first.mean() == pytest.approx(10, abs=1.5)


def test_the_beats_are_where_they_were_put_and_measuring_does_not_hold_up_the_one_who_asks(core, tmp_path):
    step, place = RATE // 2, np.arange(RATE // 2) / RATE
    kick, snare = 0.5 * np.sin(math.tau * 60 * place) * np.exp(-place / 0.06), 0.3 * np.random.default_rng(1).normal(0, 0.5, step) * np.exp(-place / 0.03)
    chords = [sum(np.sin(math.tau * tone * np.arange(4 * step) / RATE) for tone in chord) * 0.03 for chord in ((262, 330, 392), (220, 262, 330), (175, 220, 262), (196, 247, 294))]
    song = np.concatenate([np.concatenate([kick, snare, kick, snare]) + chord for _ in range(4) for chord in chords])
    file = str(_wav(tmp_path / "song.wav", np.stack([song, song], 1)))
    beats = core.Measure(file).run()["beats"]
    times, places, clear = (np.frombuffer(beats[name], kind) for name, kind in (("times", np.uint32), ("places", np.uint8), ("clear", np.uint8)))
    assert len(times) == len(places) == len(clear) and 62 <= len(times) <= 65
    assert np.abs(times / 1e4 - np.round(times / 5e3) / 2).max() < 0.01 and beats["bar"] == 4
    assert np.array_equal(places, np.round(times / 5e3).astype(int) % 4)
    assert beats["sure"] and clear.min() >= 128 and 0 <= beats["speed"] <= 1 and beats["pulse"] == beats["times"]
    assert core.Measure(str(_wav(tmp_path / "silence.wav", np.zeros((RATE * 20, 2))))).run()["beats"] is None


def test_the_voices_line_says_how_high_it_is_and_voice_boost_raises_it(core, tmp_path):
    place = np.arange(6 * RATE) / RATE
    height = np.where(place < 3, 220.0, 330.0)
    turn = np.cumsum(height) / RATE
    voice = sum(np.sin(math.tau * k * turn) / k for k in range(1, 9)) * 0.05
    bass = 0.05 * np.sin(math.tau * 55 * place)                        # below every voice, on the left
    file = str(_wav(tmp_path / "song.wav", np.stack([voice + bass, voice], 1)))
    found = core.Measure(file).run()
    line = np.frombuffer(found["voice"], np.uint8).reshape(-1, 2)
    assert len(line) == 6 * 50 and found["measured_by"] == core.runtime_info()["measured_by"] >= 6
    said = 90 * 2 ** ((line[:, 0].astype(float) - 1) / 72)
    assert np.abs(np.log2(said[25:140] / 220)).max() < 0.03 and np.abs(np.log2(said[160:275] / 330)).max() < 0.03
    assert line[25:275, 1].min() > 90                                      # of 255: the surer note is the measure of the other

    def play(measured, **wish) -> np.ndarray:
        engine = core.Engine(rate=RATE)
        try:
            engine.command(1, "sound", **wish)
            engine.command(2, "track", track=1, path=file, measured=measured)
            engine.command(3, "play")
            sound = np.frombuffer(engine.advance(RATE * 5), np.float32).reshape(-1, 2)
            assert engine.state()["sound"]["voice"] == bool(wish)
            return sound[RATE:RATE * 2]
        finally:
            engine.close()

    plain, unknown, raised = play({"voice": found["voice"]}), play({}, voice=True), play({"voice": found["voice"]}, voice=True)
    assert np.array_equal(plain, unknown)
    strong = lambda sound, tone: np.abs((sound * np.exp(-1j * math.tau * tone * np.arange(RATE) / RATE)[:, None]).mean(0))
    softer = 3.8                                                       # so that the whole song is about as loud as it was
    assert 20 * math.log10(strong(raised, 55)[0] / strong(plain, 55)[0]) == pytest.approx(-softer, abs=0.1)
    sure = line[50:100, 1].mean() / 255                                 # nine dB as far as the line is sure, else two
    wanted = 20 * math.log10(sure * 10 ** (9 / 20) + (1 - sure) * 10 ** (2 / 20)) - softer
    assert wanted > 3 and np.allclose(20 * np.log10(strong(raised, 880) / strong(plain, 880)), wanted, atol=0.6)
    with pytest.raises(ValueError):
        play({"voice": b"odd"})


def test_the_hash_knows_a_song_by_its_sound_alone(core, tmp_path):
    song = _music(2.0, 6)
    wanted = hashlib.blake2b(song.astype("<f4").tobytes(), digest_size=16).hexdigest()
    first = core.Measure(str(_wav(tmp_path / "first.wav", song))).run()
    tagged = core.Measure(str(_wav(tmp_path / "ein anderer Name \u266b.wav", song, b"junk" + struct.pack("<I", 4000) + b"x" * 4000))).run()
    song[-1, 1] += 0.01
    other = core.Measure(str(_wav(tmp_path / "first.wav", song))).run()
    assert first["hash"] == tagged["hash"] == wanted != other["hash"]


def test_a_file_that_cannot_be_played_says_why(core, tmp_path):
    broken = tmp_path / "broken.flac"
    broken.write_bytes(b"no music")
    for file, fault in ((broken, "not_audio"), (tmp_path / "gone.wav", "cannot_read")):
        found = core.Measure(str(file), places=5).run()
        assert found["format"]["rate"] == 0 and found["reason"] and found["loudness"] is None and found["waveform"] == bytes(10)
        assert found["line"] == found["voice"] == b""
        assert found["fault"] == fault or found["fault"]
    stopped = core.Measure(str(tmp_path / "gone.wav"), places=5)
    stopped.stop()
    assert stopped.run() is None                                        # nobody wants to know why it cannot be read
    file = _wav(tmp_path / "cut.wav", _music(3.0, 7))
    file.write_bytes(file.read_bytes()[:RATE * 8])                      # a second is all that is left of it
    found = core.Measure(str(file), places=30).run()
    assert found["fault"] and found["loudness"] is not None and np.frombuffer(found["waveform"], np.int8)[:16].all()


def test_every_song_says_by_which_way_it_was_measured_and_the_core_by_which_it_measures_now(core, tmp_path):
    """So whoever keeps the numbers can tell the ones that are no longer true without measuring anything."""
    now = core.runtime_info()["measured_by"]
    assert type(now) is int and now > 1                                 # there was a way before this one
    (tmp_path / "broken.flac").write_bytes(b"no music")
    for file in (_wav(tmp_path / "song.wav", _music(1.0, 12)), tmp_path / "broken.flac", tmp_path / "gone.wav"):
        assert core.Measure(str(file), places=5).run()["measured_by"] == now


def test_it_runs_beside_everything_else_and_stops_at_once(core, tmp_path):
    """Other threads of Python run while it does, and one of them stops it."""
    file = _wav(tmp_path / "long.wav", np.tile(_music(20.0, 8), (12, 1)))
    began = time.perf_counter()
    assert core.Measure(str(file)).run()["loudness"] is not None
    whole = time.perf_counter() - began
    job, answers = core.Measure(str(file)), []
    thread = threading.Thread(target=lambda: answers.append((job.run(), time.perf_counter())))
    thread.start()
    longest, last, until = 0.0, time.perf_counter(), time.perf_counter() + whole / 4
    while time.perf_counter() < until:
        time.sleep(0.001)
        longest, last = max(longest, time.perf_counter() - last), time.perf_counter()
    assert thread.is_alive() and longest < whole / 8
    stopped = time.perf_counter()
    job.stop()
    thread.join(30)
    assert answers[0][0] is None and answers[0][1] - stopped < whole / 4
    assert job.run() is None                                            # it stays stopped


def test_a_file_is_read_once(core, tmp_path):
    psutil = pytest.importorskip("psutil")
    file = _wav(tmp_path / "song.wav", _music(60.0, 9))
    process = psutil.Process()
    before = process.io_counters().read_bytes
    core.Measure(str(file)).run()
    read = process.io_counters().read_bytes - before
    if sys.platform != "win32":                                         # there it counts what came from the disk itself
        assert read <= file.stat().st_size * 1.05
    else:
        assert file.stat().st_size <= read <= file.stat().st_size * 1.05


def test_what_was_measured_counts_where_a_tag_would(core, tmp_path):
    file = str(_wav(tmp_path / "song.wav", _music(3.0, 10)))
    numbers = core.Measure(file).run()
    measured = {key: numbers[key] for key in ("loudness", "peak", "mixture", "line")}
    engine = core.Engine(rate=RATE)

    def gain(**values) -> tuple:
        engine.advance(480)
        found = engine.state()["gain"]
        return found["source"], found["album"], round(found["asked"], 6)

    try:
        engine.command(1, "sound", gain="track")
        engine.command(2, "track", track=1, path=file, measured=measured)
        assert gain() == ("measured", False, round(-18 - numbers["loudness"], 6))
        engine.command(3, "sound", gain="album")
        engine.command(4, "track", track=2, path=file, measured={**measured, "album": -11.0, "album_peak": 1.0})
        assert gain() == ("measured", True, -7.0)
        engine.command(5, "track", track=3, path=file)
        assert gain()[0] == ""
        engine.command(6, "measured", track=3, measured={"loudness": -20.0})            # nothing of it was heard yet
        assert gain() == ("measured", False, 2.0)
        engine.command(7, "measured", track=9, measured=measured)
        engine.advance(480)
        answer = engine.state()["results"][-1]
        assert (answer["kind"], answer["of"]) == ("refused", 7)
        for bad in ({"loudness": math.nan}, {"loudness": "loud"}, {"peak": -1.0}, {"mixture": math.inf}, {"volume": 1.0},
                    {"line": b"odd"}, {"line": "text"}, 5):
            with pytest.raises((TypeError, ValueError)):
                engine.command(8, "track", track=4, path=file, measured=bad)
    finally:
        engine.close()


def test_with_the_gate_shut_there_is_nothing_to_measure_with(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py"])
    with pytest.raises(loader.AudioCoreUnavailable):
        loader.load()
    assert os.environ.get(gate.SMP_FLAG) is None
