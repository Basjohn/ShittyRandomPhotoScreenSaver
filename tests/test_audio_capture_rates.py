"""A sound device of any rate gives the analysis the same sound (``utils/audio_rate.py``, ``AudioCaptureBackend``'s one
seam). The real backends run behind a stand-in for PortAudio; no device is opened and nothing sounds."""
from __future__ import annotations

import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tools.visualizer_replay import device_rate_gate as gate
from utils import audio_capture, audio_rate
from utils.audio_capture import AudioCaptureConfig, PyAudioWPatchBackend, SounddeviceBackend, mixed_to_mono

RATE = 48000
RATES = (16000, 32000, 44100, 88200, 96000, 176400, 192000)


class _Rig:
    """One real backend at a stand-in device whose rate can change, and all that it handed on."""

    def __init__(self, monkeypatch, kind, rate: int, size: int = 512, channels: int = 2, hand_on=None) -> None:
        self.rate, self.channels, self.now, self.opened, self.blocks, self.kind = rate, channels, 1000.0, [], [], kind
        monkeypatch.setattr(audio_rate, "time", SimpleNamespace(monotonic=lambda: self.now))
        stream = SimpleNamespace(**dict.fromkeys(("start_stream", "stop_stream", "start", "stop", "close"), lambda: None))

        def opens(**how):
            self.opened.append(how)
            return stream

        self.backend = kind(AudioCaptureConfig(block_size=size))
        if kind is PyAudioWPatchBackend:
            monkeypatch.setitem(sys.modules, "pyaudiowpatch", SimpleNamespace(
                PyAudio=lambda: SimpleNamespace(open=opens, terminate=lambda: None), paFloat32=1, paContinue=0, paInputOverflow=2))
            monkeypatch.setattr(audio_capture.platform, "system", lambda: "Windows")
            self.backend._find_loopback_device = lambda _pa: {
                "maxInputChannels": self.channels, "defaultSampleRate": float(self.rate), "index": 1}
        else:
            monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=opens))
            self.backend._find_wasapi_loopback_device = lambda: {
                "max_input_channels": self.channels, "default_samplerate": float(self.rate), "index": 1}
        assert self.backend.start(hand_on or self.blocks.append)

    def give(self, packet: np.ndarray, *, overflow: bool = False, late: float = 0.0, took: float | None = None) -> list:
        """The device's callback with this packet, ``late`` seconds after its last frame was played."""
        self.now += (len(packet) / self.rate if took is None else took) + late
        had = len(self.blocks)
        if self.kind is PyAudioWPatchBackend:
            assert self.opened[-1]["stream_callback"](packet.tobytes(), len(packet), None, 2 if overflow else 0) == (None, 0)
        else:
            self.opened[-1]["callback"](packet, len(packet), None, SimpleNamespace(input_overflow=overflow))
        return self.blocks[had:]


@pytest.fixture(params=(PyAudioWPatchBackend, SounddeviceBackend))
def rig(request, monkeypatch):
    return lambda *args, **kwargs: _Rig(monkeypatch, request.param, *args, **kwargs)


def _noise(frames: int, channels: int = 2, seed: int = 1) -> np.ndarray:
    return np.random.default_rng(seed).normal(0, 0.2, (frames, channels)).astype(np.float32)


def _packets(rate: int, seconds: float, channels: int = 2, seed: int = 1) -> list[np.ndarray]:
    long = rate // 100
    sound = _noise(round(seconds * 100) * long, channels, seed)
    return [sound[at:at + long] for at in range(0, len(sound), long)]


def _same(one: list, other: list) -> bool:
    return len(one) == len(other) > 0 and all(np.array_equal(a, b) for a, b in zip(one, other))


# ----------------------------------------------------------------------------------------------------------- 48 kHz


@pytest.mark.parametrize("size", (0, 128, 256, 512, 1024))
@pytest.mark.parametrize("channels", (1, 2, 6))
def test_a_device_at_48_khz_is_handed_on_untouched(rig, monkeypatch, size, channels):
    """Each packet at once, as the very memory that the device gave, and the converter is not even loaded."""
    monkeypatch.setitem(sys.modules, "utils.audio_rate", None)
    here = rig(RATE, size, channels)
    opened = here.opened[0]
    assert opened.get("frames_per_buffer", opened.get("blocksize")) == size and here.backend._negotiated_block_size == size
    for number, frames in enumerate((size or 480, size or 480, 1, 4096, size or 480)):
        packet = _noise(frames, channels, number)
        # Neither an overflow nor a pause is anything here: it stays as it was.
        got = here.give(packet, overflow=number == 2, late=60.0 if number == 3 else 0.0)
        assert len(got) == 1 and got[0].dtype == np.float32 and got[0].shape == packet.shape
        assert np.array_equal(got[0], packet)
        assert here.kind is PyAudioWPatchBackend or got[0] is packet
    assert here.backend.sample_rate == RATE


# ----------------------------------------------------------------------------------------------------- other rates


TONES = ((0.2, 97.0), (0.15, 997.0), (0.1, 5003.0))


def _tones(at: np.ndarray) -> np.ndarray:
    return sum(level * np.sin(2 * np.pi * pitch * at) for level, pitch in TONES)


@pytest.mark.parametrize("rate", RATES)
def test_the_same_sound_whatever_the_rate_and_nothing_folds_back(rig, rate):
    here = rig(rate, 512)
    at = np.arange(rate // 2) / rate
    beyond = 0.2 * np.sin(2 * np.pi * 31013.0 * at) if rate > 70000 else 0.0      # no 48 kHz stream could carry it
    sound = np.repeat((_tones(at) + beyond)[:, None], 2, axis=1).astype(np.float32)
    for first in range(0, len(sound), rate // 100):
        here.give(sound[first:first + rate // 100])
    got = np.concatenate(here.blocks)
    late = gate.delay(rate) / RATE
    assert here.backend.sample_rate == RATE and late <= 0.0011 and (rate < RATE or late < 0.00035)
    begun = round(0.01 * RATE)
    assert np.abs(got - _tones(np.arange(len(got)) / RATE - late))[begun:].max() < 3e-4
    assert {len(block) for block in here.blocks} == {512}


@pytest.mark.parametrize("rate", RATES)
def test_a_tone_stands_in_the_same_bar_at_every_rate(qt_app, monkeypatch, rate):
    """Through the real analysis. Control: the same tone at the device's rate as it is does not."""
    def bars(block) -> np.ndarray:
        series, _onsets, _size = gate.judge._analysis("spectrum", [(step, block) for step in range(1, 40)])
        return np.array(series[-1]["spectrum"])

    for pitch in (440.0, 1500.0, 5003.0):
        here = _Rig(monkeypatch, PyAudioWPatchBackend, rate, 512)
        at = np.arange(rate // 10) / rate
        for packet in np.split(np.repeat(0.2 * np.sin(2 * np.pi * pitch * at)[:, None], 2, 1).astype(np.float32), 10):
            here.give(packet)
        first = (len(here.blocks) - 1) * 512
        at_48 = 0.2 * np.sin(2 * np.pi * pitch * (np.arange(first, first + 512) / RATE - gate.delay(rate) / RATE))
        wanted, found = bars(at_48.astype(np.float32)), bars(here.blocks[-1])
        assert np.argmax(found) == np.argmax(wanted) and np.abs(found - wanted).max() < 0.01 * wanted.max()
        if pitch == 5003.0:
            raw = 0.2 * np.sin(2 * np.pi * pitch * np.arange(512) / rate)
            assert np.abs(bars(raw.astype(np.float32)) - wanted).max() > 0.2 * wanted.max()


@pytest.mark.parametrize("rate", RATES)
@pytest.mark.parametrize("size, channels", ((0, 1), (0, 2), (128, 1), (128, 2), (128, 6), (512, 1), (512, 2), (512, 6)))
def test_it_does_not_matter_how_the_packets_are_cut(rig, rate, channels, size):
    """(On Auto a packet is the block, so there more than two channels are chosen from packet by packet, as at 48 kHz.)"""
    sound = _noise(60000, channels)
    whole = rig(rate, size, channels)
    whole.give(sound)
    cut, at, random = rig(rate, size, channels), 0, np.random.default_rng(7)
    while at < len(sound):
        long = int(random.choice((1, 2, 7, 160, 441, 470, 471, 1024, 4096, int(random.integers(1, 4097)))))
        cut.give(sound[at:at + long])
        at += long
    if size:
        assert _same(cut.blocks, whole.blocks)
    else:
        assert np.array_equal(np.concatenate(cut.blocks), np.concatenate(whole.blocks))
    assert sum(map(len, cut.blocks)) + size >= 60000 * RATE // rate          # and none of it is held back


@pytest.mark.parametrize("rate", RATES)
@pytest.mark.parametrize("size", (0, 128, 256, 512, 1024))
def test_blocks_come_as_regularly_as_from_a_48_khz_device(rig, rate, size):
    """After every packet of the driver's 10 ms as many as PortAudio itself would have filled at 48 kHz: none waits longer."""
    here, handed = rig(rate, size), 0
    opened = here.opened[0]
    assert opened.get("frames_per_buffer", opened.get("blocksize")) == 0 and here.backend._negotiated_block_size == size
    for number, packet in enumerate(_packets(rate, 1.0), 1):
        blocks = here.give(packet)
        handed += len(blocks)
        assert {len(block) for block in blocks} <= {size or 480}
        assert handed == number * 480 // (size or 480)


# ------------------------------------------------------------------------------------------------ nothing old in new


def _fresh(rig, rate: int, size: int, packets) -> list:
    here = rig(rate, size)
    return [block for packet in packets for block in here.give(packet)]


@pytest.mark.parametrize("rate", (16000, 44100, 192000))
@pytest.mark.parametrize("size", (0, 512))
@pytest.mark.parametrize("what", ("a pause", "a short pause", "a bad packet", "a failure behind it"))
def test_no_old_sound_comes_into_new(rig, rate, size, what):
    """After each of them it is as if the device had just been opened, bit for bit."""
    before, after = _packets(rate, 0.075, seed=1), _packets(rate, 0.2, seed=2)
    here = rig(rate, size)
    for packet in before:
        here.give(packet)
    if what == "a bad packet":
        here.give(np.zeros(3, np.float32) if here.kind is PyAudioWPatchBackend else np.zeros((3, 5), np.float32))
        assert here.backend._native_callback_failures == 1
    elif what == "a failure behind it":
        convert, kept = _converter(here), None
        kept, convert._hand_on = convert._hand_on, lambda _block: 1 / 0
        while not here.backend._native_callback_failures:
            here.give(before[0])
        convert._hand_on = kept
    how = {"a pause": {"late": 60.0}, "a short pause": {"late": 0.15}}.get(what, {})
    had = len(here.blocks)
    for number, packet in enumerate(after):
        here.give(packet, **(how if number == 0 else {}))
    assert _same(here.blocks[had:], _fresh(rig, rate, size, after))
    assert here.backend._native_callback_failures == 0                       # it went on, and says so


def _converter(here: _Rig) -> audio_rate.LiveToAnalysis:
    callback = here.opened[-1].get("stream_callback", here.opened[-1].get("callback"))
    return next(cell.cell_contents for cell in callback.__closure__ if isinstance(cell.cell_contents, audio_rate.LiveToAnalysis))


@pytest.mark.parametrize("rate", (44100, 96000))
def test_a_driver_that_reports_lost_frames_with_every_packet_keeps_its_blocks(rig, rate):
    """As at 48 kHz, where nobody asks: begun anew each time, 10 ms packets would never fill a block of 512."""
    packets, here = _packets(rate, 0.3), rig(rate, 512)
    for packet in packets:
        here.give(packet, overflow=True)
    assert _same(here.blocks, _fresh(rig, rate, 512, packets))


@pytest.mark.parametrize("rate", (44100, 96000))
def test_a_packet_that_is_only_late_is_no_pause(rig, rate):
    """The computer was busy for 60 ms: the device kept the sound, and gives it all at once."""
    packets = _packets(rate, 0.5)
    here = rig(rate, 512)
    for number, packet in enumerate(packets):
        here.give(packet, **({"late": 0.06} if number == 20 else {"took": 0.0} if 20 < number <= 26 else {}))
    assert _same(here.blocks, _fresh(rig, rate, 512, packets))


def test_a_restart_at_another_rate_and_block_begins_clean(rig):
    ways = ((44100, 512), (96000, 256), (RATE, 256), (16000, 0))
    after = [_packets(rate, 0.1, seed=3) for rate, _size in ways]
    fresh = [_fresh(rig, rate, size, packets) for (rate, size), packets in zip(ways, after)]
    here = rig(44100, 512)
    for packet in _packets(44100, 0.075):
        here.give(packet)
    for number, (rate, size) in enumerate(ways):
        here.rate, here.backend._config.block_size, had = rate, size, len(here.blocks)
        assert here.backend.restart() and len(here.opened) == number + 2
        for packet in after[number]:
            here.give(packet)
        assert _same(here.blocks[had:], fresh[number]) and here.backend.sample_rate == RATE


def test_the_drawn_history_has_no_gap_when_one_packet_gives_two_blocks_or_none(monkeypatch):
    from core.threading.manager import ThreadManager
    from widgets.spotify_visualizer.audio_worker import SpotifyVisualizerAudioWorker

    here = _Rig(monkeypatch, PyAudioWPatchBackend, 44100, 512)
    here.backend.stop()
    monkeypatch.setattr("widgets.spotify_visualizer.audio_worker.create_audio_capture", lambda _config: here.backend)
    manager = ThreadManager()
    lane = manager.create_affinity_lane(lane_id="test.capture.rates", category="visualizer.audio_capture", worker="audio_capture_test")
    worker = SpotifyVisualizerAudioWorker(4)
    worker.set_capture_lane(lane)
    worker.set_audio_block_size(512)
    worker._history_demanded = True
    try:
        worker.start()
        lane.call(lambda: None, timeout=5.0)
        sound, at = _noise(12000), 0
        clean = _fresh(lambda *args: _Rig(monkeypatch, PyAudioWPatchBackend, *args), 44100, 512, [sound])
        monkeypatch.setattr(audio_rate, "time", SimpleNamespace(monotonic=lambda: here.now))
        whole, counts, seen = np.concatenate(clean), set(), 0
        for long in (441, 200, 1300, 441, 90, 2000, 441, 441):
            here.give(sound[at:at + long])
            at += long
            blocks = at * 160 // 147 // 512
            counts.add(blocks - seen)
            seen = blocks
            frame = worker._buffer.consume_latest()
            if frame is not None:
                assert np.array_equal(frame.samples, clean[blocks - 1]) and frame.history_rate == RATE
                assert np.array_equal(frame.history, whole[:blocks * 512][-len(frame.history):]) and len(frame.history) >= 512
        assert {0, 1} < counts and max(counts) >= 2
    finally:
        worker.stop()
        assert lane.stop(wait=True, timeout=5.0) and manager.shutdown(wait=True, timeout=5.0)


def test_more_than_two_channels_are_mixed_as_at_48_khz(rig):
    """The two loudest of each block."""
    here = rig(96000, 512, 6)
    sound = _noise(9600, 6) * np.array((0.1, 1.0, 0.1, 0.1, 1.0, 0.1), np.float32)
    here.give(sound)
    two = rig(96000, 512, 2)
    two.give(sound[:, (1, 4)].copy())
    assert np.allclose(np.concatenate(here.blocks), np.concatenate(two.blocks), atol=1e-7)
    assert not np.allclose(here.blocks[0], mixed_to_mono(np, two.blocks[0][:, None]) * 0.5, atol=1e-3)


# ------------------------------------------------------------------------------------------------------------- music


@pytest.mark.parametrize("rate", gate.RATES)
def test_every_mode_reads_the_same_from_a_device_of_another_rate(qt_app, monkeypatch, rate):
    """The shipped clip through the live way, judged as the player's ring is. Control: the device's sound as it is."""
    from tools.visualizer_replay import live_engine_gate

    pcm, _rate = live_engine_gate.paced_pcm(6.0)
    pcm, modes = np.asarray(pcm, dtype=np.float32), ("spectrum", "extruded_bubble", "waveform_ribbon")
    found = gate.both_ways(pcm, rate, modes)
    assert gate.judge.problems(found) == [] and all(row["ring"]["onsets"]["all"] > 5 for row in found["modes"].values())
    if rate == 96000:
        def as_it_is(self, sound, origin, frame, count):
            begin = self.begin(frame) - origin
            return mixed_to_mono(np, sound[begin:begin + count])

        monkeypatch.setattr(audio_rate.ToAnalysis, "block", as_it_is)
        assert gate.judge.problems(gate.both_ways(pcm, rate, modes[:1]))
