"""Preview transport: time, play/pause, scrub and loop on the Studio's own frames.

No timer: the Studio surface reports each Quick frame start (``afterAnimating``)
to :meth:`StudioTransport.on_frame`, which advances playback by the measured wall
time between frames and asks for one more frame only while playing. Paused, the
transport does nothing and requests nothing. ``stop`` makes it permanently inert.
"""
from __future__ import annotations

import time


class StudioTransport:
    def __init__(self, duration: float = 0.0, *, clock=time.perf_counter, on_playing=lambda _who, _playing: None) -> None:
        self._clock = clock
        self._on_playing = on_playing      # (this, whether it plays) whenever that changes, its end included
        self._playing = False
        self.duration = max(0.0, float(duration))
        self.time = 0.0
        self.loop = True
        self.stopped = False
        self.cycles = 0                    # passes completed since the last seek / restart (a looping run)
        self._last_wall: float | None = None
        self.frames_advanced = 0

    @property
    def playing(self) -> bool:
        return self._playing

    @playing.setter
    def playing(self, playing: bool) -> None:
        if playing != self._playing:
            self._playing = playing
            self._on_playing(self, playing)

    def set_duration(self, duration: float) -> None:
        self.duration = max(0.0, float(duration))
        self.time = min(self.time, self.duration)
        self.cycles = 0

    @property
    def unrolled(self) -> float:
        """Time on the unbroken timeline: the passes played since the last seek plus the time into this one. An
        evaluator of a seamless loop carries its state across the wrap by playing on in this time instead of
        restarting at zero (``ui/studio/clip_loop.py``)."""
        return self.cycles * self.duration + self.time

    def evaluation_time(self, loop: bool) -> float:
        """The time an evaluator is asked for: the time into the clip, or, for a seamless loop (``loop``), the unrolled
        time so the evaluator plays on through the wrap (``ui/studio/clip_loop.py``)."""
        return self.unrolled if loop else self.time

    def play(self) -> None:
        if self.stopped:
            return
        if self.duration > 0.0 and self.time >= self.duration:
            self.time = 0.0
            self.cycles = 0
        self.playing = True
        self._last_wall = None

    def pause(self) -> None:
        self.playing = False
        self._last_wall = None

    def seek(self, seconds: float) -> None:
        self.time = min(self.duration, max(0.0, float(seconds)))
        self.cycles = 0
        self._last_wall = None

    def hold(self) -> None:
        """This frame time does not move (the frame shown waits for an exact replay converging on its instant).
        Playback goes on from this frame's wall time: the held time is never skipped, and a hold costs the frames it
        held and not one more."""
        self._last_wall = self._clock()

    def restart_pass(self) -> None:
        """Back to the start of the pass playing (the passes played are kept, so a seamless loop's unrolled time is
        the start of this pass): an evaluator restarted it to apply a change without chasing a moving instant
        (``ui/studio/exact_replay.PassRestart``). Playback continues from there."""
        self.time = 0.0

    def stop(self) -> None:
        """Retire: no further advancement or frame requests, ever."""
        self.playing = False
        self.stopped = True
        self._last_wall = None

    def on_frame(self) -> bool:
        """Advance by wall time since the previous frame. Returns True if time moved."""
        if not self.playing or self.stopped:
            return False
        now = self._clock()
        last, self._last_wall = self._last_wall, now
        if last is None:
            return False          # first frame after play: establish the wall reference
        step = min(0.1, max(0.0, now - last))  # a stalled frame never jumps the timeline
        if step <= 0.0:
            return False
        moved = self.time + step
        if self.duration > 0.0 and moved >= self.duration:
            if self.loop:
                self.cycles += int(moved // self.duration)
                moved = moved % self.duration
            else:
                moved = self.duration
                self.playing = False
        self.time = moved
        self.frames_advanced += 1
        return True

    @property
    def wants_frames(self) -> bool:
        return self.playing and not self.stopped


__all__ = ["StudioTransport"]
