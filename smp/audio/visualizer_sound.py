"""The player's own sound for the Visualizers, out of the ring (``smp/audio/ring.py``), through the seam at which they
otherwise hear what the system plays (``SpotifyVisualizerAudioWorker.set_sound_source``). The products reach it through
``core.smp.player_sound`` alone.

It has no thread and no timer: the engine asks in its own step, and only while music plays. What it hands over is what a
sound device would have: mono blocks of the mode's own size at 48 kHz, one behind the other without a gap, at the level
to which every mode is tuned. So the analysis, and with it the reaction, is the one that it is with the system's sound.
Section 5 of ``Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md`` has the figures.
"""
from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from smp.audio.ring import RingGone, RingReader
from utils.audio_capture import AudioCaptureBackend, AudioCaptureConfig, SoundSource, mixed_to_mono
from widgets.spotify_visualizer.raw_audio_scale import ANALYSIS_SAMPLE_RATE as RATE

#: What the ring's numbers are multiplied by. The modes are tuned to the recordings of the system's sound, which are
#: -19.8 LUFS loud (the middle one of ten, played on both sides). In the ring every song has -18, if anybody knows how loud
#: it is: the core sees to it, with one number for the whole song. So this is one number for ever, and nothing here follows
#: the music.
LEVEL = 0.8

#: The newest sound that is analysed is the one that will be heard this many seconds later. A block ends up to one block
#: length before that, 10.7 ms at 512 frames, so with half of it the analysis is never more than 6 ms away from the ear, on
#: either side. More would show a hit before it is heard.
LEAD_S = 0.005

#: The most that is handed over at once after a break: about what a sound device keeps, and all that a mode draws.
BACKLOG_S = 0.1


def player_sound(ring: str) -> SoundSource:
    """The sound in the ring with this name (``state()["ring"]`` of the player's engine)."""
    return SoundSource("the player's own sound", _Ring(ring), delivers=False)


@dataclass(frozen=True)
class _Ring:
    """Two with the same name are the same source."""

    name: str

    def __call__(self, config: AudioCaptureConfig) -> PlayerSound:
        return PlayerSound(self.name, config)


class PlayerSound(AudioCaptureBackend):
    """What is heard, block by block, for one callback. ``pull`` belongs to the engine's step, the rest to the capture
    lane."""

    def __init__(self, ring: str, config: AudioCaptureConfig) -> None:
        self._ring, self._config = ring, config
        self._lock = threading.Lock()  # the memory must not go while the step reads it
        self._reader: RingReader | None = None
        self._callback: Callable[[Any], None] | None = None

    def start(self, callback: Callable[[Any], None]) -> bool:
        self._negotiated_block_size = int(self._config.block_size) or RATE // 100  # Auto is a device's usual 10 ms
        try:
            reader = RingReader(self._ring)
        except RingGone:
            return False
        with self._lock:
            self._reader, self._callback = reader, callback
            self._at_rate(RATE)
            self._next: int | None = None  # the block that comes next. Block n begins n blocks after the stream did
            self._epoch = 0
            self._last = time.perf_counter_ns()
            self._owed = 0.0
        return True

    def stop(self) -> None:
        with self._lock:
            reader, self._reader, self._callback = self._reader, None, None
            if reader is not None:
                reader.close()

    def restart(self) -> bool:
        callback = self._callback
        self.stop()
        return callback is not None and self.start(callback)

    def is_running(self) -> bool:
        return self._reader is not None

    @property
    def sample_rate(self) -> int:
        return RATE

    @property
    def channels(self) -> int:
        return 1

    def pull(self) -> None:
        with self._lock:
            if self._reader is None:
                return
            try:
                blocks = self._due(time.perf_counter_ns())
            except Exception:
                self._report_native_callback_failure()
                return
            self._note_native_callback_recovered()
            for block in blocks:
                self._callback(block)

    def _due(self, now: int) -> list[np.ndarray]:
        """All whole blocks that have been heard, or will have been ``LEAD_S`` from now, and were not handed over yet."""
        size = self._negotiated_block_size
        most = max(1, int(BACKLOG_S * RATE) // size)
        gone, self._last = (now - self._last) * 1e-9, now
        look = self._look(now, gone)
        if look.rate not in (0, self._to_rate.rate):
            self._at_rate(look.rate)
            look = self._look(now, gone)
        to = self._to_rate
        ready = to.frames(look.place - to.reach) // size
        if self._next is None or look.epoch != self._epoch or self._next > ready + most:
            self._next, self._epoch = 0, look.epoch
        first, self._next = max(self._next, ready - most), max(self._next, ready)
        if not look.plays:
            # Silence takes its time like any other sound. Without it the modes would stand still on the last loud moment.
            self._owed = min(self._owed + gone * RATE, float(most * size))
            count, self._owed = divmod(self._owed, size)
            return [np.zeros(size, np.float32)] * int(count)
        self._owed = 0.0
        origin = look.place - len(look.sound)
        return [to.block(look.sound, origin, number * size, size) for number in range(first, ready)
                if to.begin(number * size) >= origin]

    def _look(self, now: int, gone: float):
        """The newest frames, as many as can be due."""
        to = self._to_rate
        long = BACKLOG_S if self._next is None else min(gone + 0.005, BACKLOG_S)
        frames = math.ceil((long + self._negotiated_block_size / RATE) * to.rate) + 2 * to.reach + 2
        return self._reader.heard(frames, ahead=LEAD_S + to.reach / to.rate, now=now)

    def _at_rate(self, rate: int) -> None:
        self._to_rate, self._next = _ToAnalysis(rate), None


class _ToAnalysis:
    """From the stream's rate to the one of the analysis: a windowed sine, for every place between two frames that occurs
    one row of factors. The ring lies far ahead, so the frames behind the place are there and nothing is late by it."""

    #: Frames on either side at the lower one of the two rates.
    HALF = 16
    BETA = 7.0

    def __init__(self, rate: int) -> None:
        common = math.gcd(RATE, rate)
        self.rate, self._up, self._down = rate, RATE // common, rate // common
        if rate == RATE:
            self.reach = 0
            return
        cut = min(1.0, RATE / rate)
        self.reach = half = math.ceil(self.HALF / cut)
        away = np.arange(1 - half, half + 1) - np.arange(self._up)[:, None] / self._up
        window = np.i0(self.BETA * np.sqrt(np.maximum(0.0, 1.0 - (away / half) ** 2)))
        rows = np.sinc(away * cut) * window
        self._rows = (rows / rows.sum(axis=1, keepdims=True) * LEVEL).astype(np.float32)

    def frames(self, place: int) -> int:
        """How many frames of the analysis lie before this frame of the stream."""
        return place * self._up // self._down

    def begin(self, frame: int) -> int:
        """The first frame of the stream that this frame of the analysis is made of."""
        return frame * self._down // self._up + (1 - self.reach if self.reach else 0)

    def block(self, sound: np.ndarray, origin: int, frame: int, count: int) -> np.ndarray:
        """``count`` frames of the analysis from ``frame`` on. ``sound`` begins with the stream's frame ``origin``."""
        begin = self.begin(frame) - origin
        if not self.reach:
            return mixed_to_mono(np, sound[begin:begin + count]) * np.float32(LEVEL)
        whole, part = np.divmod(np.arange(frame, frame + count) * self._down, self._up)
        whole -= whole[0]
        mono = mixed_to_mono(np, sound[begin:begin + int(whole[-1]) + 2 * self.reach])
        return np.einsum("ij,ij->i", np.lib.stride_tricks.sliding_window_view(mono, 2 * self.reach)[whole], self._rows[part])
