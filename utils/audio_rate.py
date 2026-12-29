"""Sound of any rate brought to the one rate that the Visualizers' analysis reads. One filter for both ways there: the
music player's ring, whose next frames are known (``smp/audio/visualizer_sound.py``), and a sound device, whose are not
(``LiveToAnalysis``, between the device and everything behind ``AudioCaptureBackend``). A device that already runs at
that rate never comes here.
"""
from __future__ import annotations

import math
import time
from typing import Any, Callable

import numpy as np

from utils.audio_capture import mixed_to_mono


class ToAnalysis:
    """From ``rate`` to the analysis' rate ``to``, times ``level``: a windowed sine, for every place between two frames
    that occurs one row of factors. It reads ``reach`` frames behind the place."""

    #: Frames on either side at the lower one of the two rates.
    HALF = 16
    BETA = 7.0

    def __init__(self, rate: int, to: int, level: float = 1.0) -> None:
        common = math.gcd(to, rate)
        self.rate, self._up, self._down, self._level = rate, to // common, rate // common, level
        if rate == to:
            self.reach = 0
            return
        cut = min(1.0, to / rate)
        self.reach = half = math.ceil(self.HALF / cut)
        away = np.arange(1 - half, half + 1) - np.arange(self._up)[:, None] / self._up
        window = np.i0(self.BETA * np.sqrt(np.maximum(0.0, 1.0 - (away / half) ** 2)))
        rows = np.sinc(away * cut) * window
        self._rows = (rows / rows.sum(axis=1, keepdims=True) * level).astype(np.float32)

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
            return mixed_to_mono(np, sound[begin:begin + count]) * np.float32(self._level)
        whole, part = np.divmod(np.arange(frame, frame + count) * self._down, self._up)
        whole -= whole[0]
        mono = mixed_to_mono(np, sound[begin:begin + int(whole[-1]) + 2 * self.reach])
        return np.einsum("ij,ij->i", np.lib.stride_tricks.sliding_window_view(mono, 2 * self.reach)[whole], self._rows[part])


#: Nothing came for this much longer than a packet itself lasts: there was a pause (a loopback delivers nothing while
#: nothing plays), and what comes now does not follow what came before. A packet that is only late is far below it.
GAP_S = 0.1


class LiveToAnalysis:
    """A device's packets, handed on as mono blocks at the analysis' rate the moment their last frame is there.

    ``size`` is the mode's block; 0 hands on what each packet gives, as a device on Auto does. A block does not depend on
    how the packets were cut. The sound is late by the filter's reach, 16 frames at the lower one of the two rates. All
    that is kept from packet to packet is what the next block is made of.
    """

    def __init__(self, rate: int, to: int, size: int, hand_on: Callable[[Any], None]) -> None:
        self._to, self._size, self._hand_on = ToAnalysis(rate, to), size, hand_on
        self._came = 0.0
        self.begin_anew()

    def begin_anew(self) -> None:
        """What comes next follows silence, and no sound from before."""
        self._held: np.ndarray | None = None

    def __call__(self, packet: np.ndarray) -> None:
        """A device that says it lost some frames is no reason to begin anew: what came before is a few milliseconds
        old, and at the analysis' own rate it goes on over the place too. One that says so of every packet would never
        fill a block."""
        to, now = self._to, time.monotonic()
        gap, self._came = now - self._came - len(packet) / to.rate, now
        if gap > GAP_S:
            self.begin_anew()
        if self._held is None:
            # So much silence that a packet gives as many frames as it lasts, from the first one on.
            self._held = np.zeros((2 * to.reach - 1, packet.shape[1]), np.float32)
            self._origin, self._next = 1 - to.reach, 0
        self._held = np.concatenate((self._held, packet))
        ready = to.frames(self._origin + len(self._held) - to.reach)
        count = self._size or ready - self._next
        # All that are due are made at once, unless each has to choose its two loudest channels for itself.
        made = count if packet.shape[1] > 2 or not count else (ready - self._next) // count * count
        while made and self._next + made <= ready:
            sound = to.block(self._held, self._origin, self._next, made)
            self._next += made
            for first in range(0, made, count):
                self._hand_on(sound[first:first + count])
        over = to.begin(self._next) - self._origin
        self._held, self._origin = self._held[over:], self._origin + over
