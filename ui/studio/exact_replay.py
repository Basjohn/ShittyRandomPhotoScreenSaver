"""Exact replay without a stall: the shared history mechanism of the Studio evaluators (mode-neutral).

An evaluator that replays a mode's production step over a fixture's ticks (the engine-answer modes, Waveform) mixes
in ``ExactReplay`` and supplies the step and its state; the mixin owns everything about *when* it steps:

* **Checkpoints.** Every ``CHECKPOINT_TICKS`` ticks of an exact history it keeps the step state (``_capture``), per
  values signature, for the current values and the last two, so undo/redo and a seek back resume from the latest
  checkpoint at or before the instant instead of the fixture start.
* **Frame budget.** ``set_frame_budget`` (the Studio's ``EVALUATION_BUDGET_S``) bounds the GUI-thread time one
  evaluation spends stepping. A replay that does not fit continues on the next evaluations (``converging``; the
  controller requests the frames) while the last frame shown stays on screen; the replay it lands is the same exact
  replay (equal fixture, values and time give equal frames).
* **Live gestures.** ``exact=False`` applies a changed signature to the running history at the current instant
  (approximate); the gesture end replays exactly. A change nothing has shown yet (a click, a typed value) is shown
  live-applied on its first frame, and the exact replay starts on the next.

The evaluator provides: ``_ticks`` (the fixture's ticks), ``_tick_time(tick)`` (fixture seconds), ``_step(tick)``
(one production step; sets ``_last`` and ``_last_tick``), ``_capture()`` (a state object with ``restore()``; only
where ``CHECKPOINTS`` is True: the engine-answer modes and Waveform. Bubble, Sphere and Extruded Bubble set it False:
their runtimes hold no capturable state, so every exact replay starts at the fixture start),
``_rewind_to_start(values, signature)`` (the history at the fixture start configured for ``signature``),
``_restyle(values, signature)`` (apply ``signature`` to the running history; ``_approximate`` is already True when it
serves a live, approximate frame and False on an exact replay), and optionally ``_restep()`` (re-run
the current instant under new values), ``_present(values)`` (the frame to show from ``_last``) and ``_can_pause()``.

**Seamless loops** (``ui/studio/clip_loop.py``). When the input is a loop (``_inputs.period`` > 0) ``_ticks`` is the
endless ``Cycles`` of it and the evaluator asks ``_history_time(time)`` for the history time of the transport's
unrolled time: the history plays on through each wrap, its state carried, instead of restarting at zero. A rewind to the
start (a new values signature, a seek, new answers) re-anchors to the pass the instant is in (``Anchor.rebase``), so
it replays what it always replayed; checkpoints older than two passes are dropped, so a long run holds no more than a
short one.

**While playing, a change plays on** (``PassRestart``, shared with the one-shot evaluators). An exact replay of a change
starts at the start of the pass or at a checkpoint while a playing transport moves on. Chasing the moving instant froze
the preview for seconds (7 Nov); restarting the pass instead still froze it for the clip's lead-in and threw the
music back to the start (Pulse Speed, 12 Dec: 2 s). So an edit while playing is applied to the running history and the
history runs on from that instant, which is what the live product does with a changed setting (``_plays_on``). Such a
history is ``_carried``: it ran under other values before the edit, so it records no checkpoints, and it is replaced by
the exact one as soon as nothing needs to keep moving: an edit while paused, a seek or a step of more than
``RESTART_BACKLOG_S`` (playing or paused), or any step back (a plain loop's wrap included). Pausing itself changes
nothing on screen.

**New inputs while playing restart the pass.** A new history (new answers or inputs, a new extent) has nothing to run on
from: while the transport plays, a replay of more than ``RESTART_BACKLOG_S`` of it goes to the start of the pass and
says so (``take_restart``); the Studio restarts its transport there.
"""
from __future__ import annotations

import math
import time as clock
from typing import Any, Mapping

from ui.studio.clip_loop import Anchor


class PassRestart:
    """While the transport plays, an edit plays on in the running history and a new history restarts the pass, so no
    replay chases the moving instant (see the module docstring). The Studio says whether it plays (``set_playing``)
    and, after each evaluation, takes the restart (``take_restart``) to put its transport at the start of the pass."""

    RESTART_BACKLOG_S = 0.25               # history a replay may chase while playing (Waveform: about 45 ms of steps)

    _playing: bool = False
    _restarted: bool = False
    _carried: bool = False                 # the running history played on through an edit: not the exact one

    def _plays_on(self, time: float, since: float, *, stale: bool) -> bool:
        """Whether an exact evaluation at ``time`` keeps the history stepped to ``since``, which is not the exact one of
        the values asked for. ``stale``: it has not been run under those values yet (an edit, a gesture's release)."""
        if not math.isfinite(since) or time < since:
            return False
        if stale:
            return self._playing
        # Carried already: it goes on frame by frame. A jump (a seek) has an instant to replay to, so it is exact again,
        # unless the history is only behind because a busy machine is still catching up.
        return time - since <= self.RESTART_BACKLOG_S or (self._playing and bool(getattr(self, "converging", False)))

    def set_playing(self, playing: bool) -> None:
        """The transport plays and no live gesture is running."""
        self._playing = bool(playing)

    def take_restart(self) -> bool:
        """True once after an evaluation that restarted the pass (the Studio restarts its transport there)."""
        restarted, self._restarted = self._restarted, False
        return restarted

    def _restart_point(self, time: float) -> float:
        """The history time to replay a new history to: ``time``, or the start of the pass when playing and the replay
        would step more than ``RESTART_BACKLOG_S`` of it."""
        if self._playing and time > self.RESTART_BACKLOG_S:
            self._restarted = True
            return 0.0
        return time


class ExactReplay(PassRestart):
    CHECKPOINTS = True                     # False: the runtime holds no capturable state; every replay starts at the start
    RESTEPS = True                         # False: a change shows from the next tick, never by re-running the instant
    CHECKPOINT_TICKS = 90                  # one checkpoint per second of fixture time at the 90 Hz logical cadence
    KEPT_SIGNATURES = 3                    # the current values and the last two (undo / redo stay instant)

    _budget: float | None = None
    _shown: Any = None                     # the frame the last evaluation returned (shown while converging)
    _anchor: Anchor | None = None          # a loop's transport time -> history time (None: not a loop)
    _anchored: Any = None                  # the input ``_anchor`` belongs to
    _unrolled: float = 0.0                 # the transport time of the evaluation in progress

    # hooks -------------------------------------------------------------------
    def _tick_time(self, tick) -> float:
        raise NotImplementedError

    def _step(self, tick) -> None:
        raise NotImplementedError

    def _capture(self):
        raise NotImplementedError

    def _rewind_to_start(self, values: Mapping[str, Any], signature) -> None:
        raise NotImplementedError

    def _restyle(self, values: Mapping[str, Any], signature=None) -> None:
        raise NotImplementedError

    def _restep(self) -> None:
        """Show a change on the current instant without moving time (approximate)."""
        if self.RESTEPS:
            self._step(self._last_tick)

    def _present(self, values: Mapping[str, Any]):
        if self._last is None:
            raise RuntimeError("Fixture produced no logical frame")
        return self._last

    def _can_pause(self) -> bool:
        """Whether a budgeted replay may stop here (something presentable is on screen or in hand)."""
        return True

    def _loop_anchor(self) -> Anchor:
        """The anchor of the input being replayed (a loop has a period; anything else is one plain pass)."""
        inputs = getattr(self, "_inputs", None)
        period = float(getattr(inputs, "period", 0.0) or 0.0)
        if self._anchor is None or self._anchor.period != period or self._anchored is not inputs:
            self._anchor, self._anchored = Anchor(period), inputs
        return self._anchor

    def _history_time(self, time: float) -> float:
        """The history time of the transport's ``time``: the clip's own time, clamped to it, or, for a loop, the
        unrolled time less the passes before the history's anchor."""
        anchor = self._loop_anchor()
        self._unrolled = float(time)
        if anchor.looped:
            if anchor.virtual(float(time)) < 0.0:      # the transport went back past the anchor (a seek)
                anchor.reset()
            if self._index == 0 and self._last is None:    # a history not yet started begins at this pass
                anchor.rebase(float(time))
            return max(0.0, anchor.virtual(float(time)))
        return max(0.0, min(float(time), self.fixture.duration))

    # state -------------------------------------------------------------------
    def _reset_history(self) -> None:
        self._ticks: tuple = ()
        self._index = 0                    # the next tick to step
        self._time = -math.inf             # the fixture time the history has been stepped to
        self._last = None
        self._last_tick = None
        self._signature = None
        self._approximate = False          # stepped with values other than the current ones
        self._carried = False              # an edit while playing was applied to the running history
        self._checkpoints: dict = {}       # signature -> {tick index: checkpoint}
        self._converging = False
        self._fresh = True                 # a new history (inputs, answers, fixture or extent) not yet evaluated

    def set_frame_budget(self, seconds: float | None) -> None:
        """The GUI-thread time one evaluation may spend replaying (the Studio sets it; None: replay at once).
        With a budget an exact replay that does not fit continues on the next frames (``converging``) while the
        frame shown stays on screen; the replay it converges to is the same exact replay."""
        self._budget = None if seconds is None else max(0.0, float(seconds))

    @property
    def converging(self) -> bool:
        """An exact replay is still catching up with the requested instant (the Studio asks for another frame)."""
        return self._converging

    # history -------------------------------------------------------------------
    def _best_checkpoint(self, signature, time: float):
        if not self.CHECKPOINTS:
            return None
        best = None
        for checkpoint in self._checkpoints.get(signature, {}).values():
            if checkpoint[1] <= time + 1e-9 and (best is None or checkpoint[0] > best[0]):
                best = checkpoint
        return best

    def _rewind(self, values: Mapping[str, Any], signature, time: float) -> float:
        """Put the exact history of ``signature`` at the latest checkpoint at or before ``time`` (else at the
        start, configured for it): the replay from there is the replay from the start. Returns the history time to
        replay to (a loop re-anchors to the pass the instant is in when it has to start over)."""
        best = self._best_checkpoint(signature, time)
        anchor = self._loop_anchor()
        if best is not None and anchor.looped and best[1] < time - 2.0 * anchor.period:
            # An undo long after the edit: a carried history records no checkpoints, so the latest of these values may
            # be many passes old. The pass the instant is in is the shorter replay.
            best = None
        if best is None and anchor.looped:
            time = anchor.rebase(self._unrolled)
            best = self._best_checkpoint(signature, time)
        if best is not None:
            index, at, state, last, last_tick = best
            state.restore()
            self._index, self._time, self._last, self._last_tick = index, at, last, last_tick
            self._signature = signature
        else:
            self._approximate = False
            self._rewind_to_start(values, signature)
            self._index, self._time, self._last, self._last_tick = 0, -math.inf, None, None
        self._approximate = self._carried = False
        self.rewinds = getattr(self, "rewinds", 0) + 1
        return time

    def _checkpoint(self) -> None:
        if not self.CHECKPOINTS:
            return
        checkpoints = self._checkpoints
        if self._signature not in checkpoints:
            checkpoints[self._signature] = {}
            while len(checkpoints) > self.KEPT_SIGNATURES:
                checkpoints.pop(next(iter(checkpoints)))
        at = self._tick_time(self._ticks[self._index - 1])
        kept = checkpoints[self._signature]
        kept[self._index] = (self._index, at, self._capture(), self._last, self._last_tick)
        per_pass = getattr(self._ticks, "per_pass", 0)
        if per_pass:                       # a loop: nothing older than two passes can be a checkpoint to resume from
            for index in [i for i in kept if i < self._index - 2 * per_pass]:
                del kept[index]

    def _advance(self, time: float, deadline: float | None) -> tuple[bool, int]:
        """Step the ticks up to ``time`` (the first tick always), or until ``deadline``. Returns (reached, ticks
        stepped)."""
        ticks = self._ticks
        stepped = 0
        while self._index < len(ticks):
            tick = ticks[self._index]
            if self._tick_time(tick) > time + 1e-9 and self._last is not None:
                break
            if deadline is not None and stepped and clock.perf_counter() > deadline and self._can_pause():
                self._time = self._tick_time(ticks[self._index - 1])
                return False, stepped
            self._step(tick)
            self._index += 1
            stepped += 1
            if not self._approximate and not self._carried and self._index % self.CHECKPOINT_TICKS == 0:
                self._checkpoint()
        self._time = time
        return True, stepped

    def _replay(self, time: float, values: Mapping[str, Any], signature, *, exact: bool, deadline: float | None):
        """The frame at ``time`` under ``values`` (``signature`` names them) on the configured history."""
        if self._fresh:
            # A history that starts here (new inputs or answers landing, a new fixture or extent) begins at the pass
            # the instant is in, and while playing a long replay of it restarts the pass instead.
            self._fresh = False
            anchor = self._loop_anchor()
            if anchor.looped:
                time = anchor.rebase(self._unrolled)
            if exact:
                time = self._restart_point(time)
        if not exact:
            if time < self._time:
                time = self._rewind(values, signature, time)
            restyled = signature != self._signature
            if restyled:
                self._approximate = True
                self._restyle(values, signature)
            reached, stepped = self._advance(time, deadline)      # a gesture stays within the frame budget too
            if restyled and not stepped and self._last_tick is not None:
                self._restep()                         # show the change on this instant (approximate)
            self._converging = not reached
            if reached or self._shown is None:
                self._shown = self._present(values)
            return self._shown
        stale = signature != self._signature or self._approximate
        if ((stale or self._carried) and self._last_tick is not None
                and self._plays_on(time, self._time, stale=stale)):
            # Also when the history is a few ticks behind (``_converging``): on a busy machine it often is.
            if stale:
                self._approximate = False              # the values' full configuration, not a drag's shortcut
                self._restyle(values, signature)
                self._carried = True
            reached, stepped = self._advance(time, deadline)
            if stale and not stepped:
                self._restep()                         # show the change on this instant
            self._converging = not reached
            if reached or self._shown is None:
                self._shown = self._present(values)
            return self._shown
        if stale or self._carried or time < self._time:
            if (deadline is not None and signature != self._signature and self._last_tick is not None
                    and time == self._time and not (self._converging and self._shown is not None)):
                # A change nothing has shown yet (a click, a typed value): this frame shows it live-applied on
                # the running history; the exact replay starts on the next frame. Not while a replay is converging
                # (its history is half replayed: the frame shown stays and the new replay starts at once), nor on an
                # instant the history is not at.
                self._approximate = True
                self._restyle(values, signature)
                self._restep()
                self._converging = True
                self._shown = self._present(values)
                return self._shown
            time = self._rewind(values, signature, time)
            if deadline is not None and self._shown is not None and clock.perf_counter() > deadline:
                # The rewind (a configuration build, a state restore) used this frame's budget: stepping starts on
                # the next frame, the frame shown staying meanwhile.
                self._converging = True
                return self._shown
        reached, _stepped = self._advance(time, deadline)
        self._converging = not reached
        if reached or self._shown is None:
            self._shown = self._present(values)
        return self._shown

    def _deadline(self) -> float | None:
        return None if self._budget is None else clock.perf_counter() + self._budget


__all__ = ["ExactReplay", "PassRestart"]
