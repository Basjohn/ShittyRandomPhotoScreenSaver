"""The visualizer's authoritative logical cadence owner.

Current_Plan section 7. The logical simulation used to be driven by a recurring
GUI-thread `QTimer`, so every ordinary Qt event-loop stall became a hole in the
authored simulation itself: the installed runs show logical cadence falling to
~60-66 Hz against a ~90-100 Hz target with recurring 40-85 ms gaps, while
visualizer paint and GPU stayed in the sub-millisecond class and state->paint
stayed healthy. The renderer could not explain the holes; the owner could.

This module is deliberately Qt-free. It imports no QObject, QTimer, QWidget,
QPixmap or OpenGL, holds no reference to any of them, and must keep it that way -
a test pins it.

Two pieces:

`LatestStateMailbox`
    One slot holding the freshest current-generation render state plus a
    monotonically increasing revision. Publishing replaces whatever was there;
    superseded state is dropped rather than queued. There is no FIFO and no
    catch-up replay, so a slow consumer costs freshness, never a backlog.
    Bounded protected results are merged into the newest unread state.

`VisualizerLogicalRuntime`
    One standard Python thread owning one monotonic deadline sequence. Missed
    deadlines are skipped, never replayed. It is runtime-generation owned, is not
    a daemon, and quiesces and joins before its generation is destroyed.
"""

from __future__ import annotations

import threading
import time

from core.performance.frame_trace import (
    FrameTraceEvent,
    current_frame_trace,
    logical_timestamp_ns,
)
from dataclasses import dataclass, replace
from typing import Any, Callable, Optional

from core.logging.logger import get_logger

logger = get_logger(__name__)


# A logical step that overruns this is reported once per run, bounded.
_SLOW_STEP_MS = 25.0

# How long `stop()` waits for the thread to leave its step before reporting.
_DEFAULT_JOIN_TIMEOUT_S = 2.0

# The deadline clock. `time.monotonic()` is `GetTickCount64()` on this Windows
# build - measured resolution 15.625 ms - so a deadline sequence built on it can
# only ever observe time advancing in ~16 ms steps. That is precisely why the
# first wiring attempt locked at ~63.9-64.0 Hz against an 11.11 ms request with
# ~29% of deadlines reported missed while every callback was fast and no step
# failed. `perf_counter()` is `QueryPerformanceCounter()`, measured resolution
# 0.0001 ms, and is monotonic on every platform SRPSS targets.
_clock = time.perf_counter

# The Visualizer's one authored clock (Architecture Checklist AC-12; ``core.authored_clock``): monotonic, read by every
# logical step and by everything the step compares timestamps with. The deadline clock above stays separate on purpose:
# it paces the thread and is never published.
from core.authored_clock import authored_now, pinned_authored_clock  # noqa: E402  (re-exported)

# Longest single sleep inside a wait. Bounded so `stop()` stays prompt without
# busy-spinning: the thread really sleeps, it just re-checks the stop flag
# between slices.
_MAX_SLEEP_SLICE_S = 0.004


# The sentinel for an unassigned generation/activation identity.
UNASSIGNED_IDENTITY = -1


def coerce_identity(value: Any, *, missing: int = UNASSIGNED_IDENTITY) -> int:
    """Coerce a generation/activation identity, preserving a valid integer 0.

    Runtime and engine identity counters both start at `0` (see
    `ScreensaverEngine._runtime_generation` and `_SpotifyBeatEngine._generation_id`
    / `_activation_id`), so `0` is a real, fenceable identity - not "unassigned."
    The old `int(value or -1)` coercion collapsed that valid zero into the
    invalid sentinel through truthiness: the first installed run started its
    logical runtime as `generation=-1`, which disabled the presentation fence
    (`generation >= 0`) for the entire first generation. Only `None`, a missing
    attribute, or a non-integer maps to the sentinel here; `0` stays `0`.
    """

    if value is None:
        return missing
    try:
        return int(value)
    except (TypeError, ValueError):
        return missing


@dataclass(frozen=True)
class LogicalPublication:
    """An immutable published logical frame plus its identity."""

    state: Any
    revision: int
    generation: int
    activation_id: int
    produced_ts: float


_MAX_PROTECTED_EDGE_KINDS = 8


def _coalesce_protected_state(previous: Any, incoming: Any) -> Any:
    """Carry bounded short-lived results into the newest unread state."""

    previous_edges = getattr(previous, "protected_edges", ())
    incoming_edges = getattr(incoming, "protected_edges", ())
    if not isinstance(previous_edges, tuple) or not previous_edges:
        return incoming
    if not isinstance(incoming_edges, tuple):
        return incoming
    if getattr(previous, "mode_id", None) != getattr(incoming, "mode_id", None):
        return incoming
    if getattr(previous, "engine_generation", None) != getattr(
        incoming,
        "engine_generation",
        None,
    ):
        return incoming

    merged: dict[str, Any] = {}
    for edge in previous_edges + incoming_edges:
        kind = getattr(edge, "kind", None)
        token = getattr(edge, "token", None)
        if not isinstance(kind, str) or not isinstance(token, int):
            return incoming
        current = merged.get(kind)
        if current is None or token >= current.token:
            merged[kind] = edge
    if len(merged) > _MAX_PROTECTED_EDGE_KINDS:
        raise RuntimeError(
            "visualizer protected-edge kinds exceeded the bounded mailbox contract"
        )
    protected_edges = tuple(merged[kind] for kind in sorted(merged))
    if protected_edges == incoming_edges:
        return incoming
    try:
        return replace(incoming, protected_edges=protected_edges)
    except TypeError:
        return incoming


class LatestStateMailbox:
    """A single-slot latest-wins handoff from the logical runtime to the GUI.

    Deliberately not a queue. A 165-Hz display sampling a ~100-Hz producer sees
    each state at most once and never redraws an unchanged scene; a 60-Hz display
    sampling the same producer simply misses intermediate snapshots, which is
    correct because every authored event has already been integrated into the
    state before it could be replaced. Short-lived protected results coalesce
    into that newest unread state rather than creating a second slot.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._publication: Optional[LogicalPublication] = None
        self._revision = 0
        self._dropped = 0
        # Presentation wakeup is event-driven and latest-wins. The callback is
        # installed only while a retained Quick presentation owner is live. It
        # is invoked outside the mailbox lock exactly when the slot transitions
        # empty -> populated, so producer bursts coalesce into one queued GUI
        # wake while the freshest state continues replacing the unread slot.
        self._wake_callback: Optional[Callable[[], None]] = None
        # Explicit --frame-trace only. Cache once so ordinary runtime pays no
        # global lookup/file/logging work on the producer boundary. The display
        # owner supplies the current presentation screen as neutral integer
        # metadata; it is updated on cross-display transfer so two per-display
        # revision counters can never collide in trace correlation.
        self._frame_trace = current_frame_trace()
        self._trace_screen_index = -1
        # N5.6 (D3): Extruded Bubble's in-process geometry arena (``extruded_bubble_native_schema.
        # InProcessStreamArena``), made at the first publication with drift families and closed with this mailbox;
        # ``_consumed`` is the newest revision the GUI took (a bank is reused only after it).
        self._geometry: Any = None
        self._consumed = 0
        # The newest publication a take handed out, as the engine worker's reader keeps it (``last_taken``).
        self._last_taken: Optional[LogicalPublication] = None

    def _geometry_for(self, state: Any) -> Any:
        """The in-process arena, made once a frame carries drift families (no work for any other mode)."""
        geometry = self._geometry
        if geometry is None and getattr(getattr(state, "mode_state", None), "drift_families", None):
            import weakref

            from core.visualizer_engine.extruded_bubble_native_schema import InProcessStreamArena

            geometry = self._geometry = InProcessStreamArena()
            weakref.finalize(self, geometry.close)
        return geometry

    def detach_frame_trace(self) -> None:
        """Record nothing into the process-wide ``--frame-trace`` sink. For an offline controller (a Studio
        preview's replay): its publications are not presentation events, and replaying thousands of steps would
        flood the live trace with records that never reached a display."""

        self._frame_trace = None

    def publish(
        self,
        state: Any,
        *,
        generation: int,
        activation_id: int = -1,
        now_ts: Optional[float] = None,
    ) -> int:
        """Replace the current slot. Returns the new revision."""

        wake: Optional[Callable[[], None]] = None
        with self._lock:
            previous = self._publication
            if previous is not None:
                # Superseded before anyone sampled it. Counted, never queued.
                self._dropped += 1
                if (
                    previous.generation == int(generation)
                    and previous.activation_id == int(activation_id)
                ):
                    state = _coalesce_protected_state(previous.state, state)
            geometry = self._geometry_for(state)
            if geometry is not None:
                # As ``PacketMailbox.publish``: the frame's new geometry keys whole in their banks before it is named.
                geometry.before_publish(state, self._consumed)
            self._revision += 1
            if geometry is not None:
                geometry.published(self._revision)
            self._publication = LogicalPublication(
                state=state,
                revision=self._revision,
                generation=int(generation),
                activation_id=int(activation_id),
                produced_ts=float(now_ts if now_ts is not None else authored_now()),
            )
            # Only empty -> populated needs a GUI wake. If the GUI has not yet
            # drained the slot, newer states replace it and reuse the already
            # queued wake instead of creating a callback backlog.
            if previous is None:
                wake = self._wake_callback
            revision = self._revision
            trace_screen_index = self._trace_screen_index
        trace = self._frame_trace
        if trace is not None:
            trace.record(
                FrameTraceEvent.LOGICAL_PUBLISH,
                screen_index=trace_screen_index,
                revision=revision,
                logical_timestamp_ns=logical_timestamp_ns(
                    getattr(state, "logical_timestamp", 0.0)
                ),
                auxiliary=int(generation),
            )
        if wake is not None:
            wake()
        return revision

    def set_trace_screen_index(self, screen_index: int) -> None:
        """Bind frame-trace publication identity to the current presentation screen.

        This is diagnostics metadata only: it owns no Qt object or presentation
        behavior. The mailbox lock makes a publication observe either the old or
        new display identity atomically during CUSTOM transfer.
        """

        with self._lock:
            self._trace_screen_index = int(screen_index)

    def set_wake_callback(self, callback: Optional[Callable[[], None]]) -> None:
        """Bind/clear the coalesced retained-Quick publication wake edge.

        The logical runtime stays Qt-free: this is an ordinary callable. The
        Quick owner supplies a thread-safe signal emitter whose receiver lives
        on the GUI thread. Installing a callback while a publication is already
        pending wakes once so startup/transfer cannot strand an unread state.
        """

        wake_now = False
        with self._lock:
            if callback is not None and not callable(callback):
                raise TypeError("logical mailbox wake callback must be callable or None")
            self._wake_callback = callback
            wake_now = callback is not None and self._publication is not None
        if wake_now and callback is not None:
            callback()

    def peek(self) -> Optional[LogicalPublication]:
        """Read the freshest publication without consuming it."""

        with self._lock:
            return self._publication

    def take(self) -> Optional[LogicalPublication]:
        """Read and clear the freshest publication."""

        with self._lock:
            publication = self._publication
            self._publication = None
            if publication is not None:
                self._consumed = publication.revision
                self._last_taken = publication
            return publication

    def take_for_generation(self, generation: int) -> Optional[LogicalPublication]:
        """Take the freshest publication only if it belongs to `generation`.

        A retired generation's frame must never reach a replacement runtime.
        """

        with self._lock:
            publication = self._publication
            if publication is None:
                return None
            self._consumed = publication.revision       # taken or dropped, it is never projected later
            if int(publication.generation) != int(generation):
                self._publication = None
                return None
            self._publication = None
            self._last_taken = publication
            return publication

    @property
    def last_taken(self) -> Optional[LogicalPublication]:
        """The newest publication a take handed out, or None: the owner holds it while a parked session is renewed
        (Pause_Controls_and_Hidden_Work.md decision 2, 6B-1), as the engine worker's reader's."""
        with self._lock:
            return self._last_taken

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    @property
    def superseded_count(self) -> int:
        """How many states were replaced before being sampled."""

        with self._lock:
            return self._dropped

    def clear(self) -> None:
        with self._lock:
            self._publication = None


class VisualizerLogicalRuntime:
    """One non-Qt thread owning the visualizer's logical cadence.

    The step callable is invoked with the monotonic timestamp of the deadline it
    is servicing. It must not touch QWidget, QPixmap or GL state; that ownership
    stays on the GUI thread.
    """

    def __init__(
        self,
        *,
        step: Callable[[float], None],
        interval_s: float,
        generation: int,
        name: str = "srpss-visualizer-logical",
        parked: bool = False,
    ) -> None:
        self._step = step
        self._interval_s = max(0.001, float(interval_s))
        self._generation = int(generation)
        self._name = str(name)

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._state_lock = threading.RLock()
        # Display-power parking (core.display_power): set = run, clear = park.
        # A parked loop blocks on this event with no timeout - no wake cadence -
        # and `_parked_ack` tells the parking thread no step is in flight.
        self._park_requested = bool(parked)
        self._run_event = threading.Event()
        if not self._park_requested:
            self._run_event.set()
        self._parked_ack = threading.Event()
        self._parks = 0
        self._parked_seconds = 0.0

        self._started_ts = 0.0
        self._steps = 0
        self._skipped_deadlines = 0
        self._slow_steps = 0
        self._step_failures = 0
        self._reported_step_failure = False
        self._last_step_ts = 0.0

    # -- identity ------------------------------------------------------
    @property
    def generation(self) -> int:
        return self._generation

    @property
    def interval_s(self) -> float:
        with self._state_lock:
            return self._interval_s

    def set_interval(self, seconds: float) -> None:
        """Change the authored cadence. Never used to hide jitter."""

        with self._state_lock:
            self._interval_s = max(0.001, float(seconds))
        self.wake()

    @property
    def started_ts(self) -> float:
        """When its thread was started (the monotonic clock); 0 before."""
        return self._started_ts

    def is_running(self) -> bool:
        thread = self._thread
        return bool(thread is not None and thread.is_alive())

    # -- lifecycle -----------------------------------------------------
    def start(self) -> bool:
        if self.is_running():
            return False
        self._stop_event.clear()
        self._wake_event.clear()
        with self._state_lock:
            self._parked_ack.clear()
            if self._park_requested:
                self._run_event.clear()
            else:
                self._run_event.set()
        self._started_ts = _clock()
        # Explicitly not a daemon: this runtime must be joined by its owning
        # generation rather than silently outliving it at interpreter exit.
        thread = threading.Thread(target=self._run, name=self._name, daemon=False)
        self._thread = thread
        thread.start()
        logger.info(
            "[SPOTIFY_VIS][LOGICAL] Runtime started (generation=%s interval_ms=%.2f)",
            self._generation,
            self._interval_s * 1000.0,
        )
        return True

    def stop(self, *, timeout_s: float = _DEFAULT_JOIN_TIMEOUT_S) -> bool:
        """Quiesce and join. Returns True when the thread actually finished."""

        thread = self._thread
        self._stop_event.set()
        self._wake_event.set()
        # Release a parked loop so it can observe stop. `_park_requested` is
        # kept: a later start() of this runtime starts parked again.
        self._run_event.set()
        if thread is None:
            return True
        thread.join(timeout=max(0.0, float(timeout_s)))
        finished = not thread.is_alive()
        if finished:
            self._thread = None
        else:
            logger.error(
                "[SPOTIFY_VIS][LOGICAL] Runtime did not quiesce within %.2fs "
                "(generation=%s steps=%d)",
                timeout_s,
                self._generation,
                self._steps,
            )
        logger.info(
            "[SPOTIFY_VIS][LOGICAL] Runtime stopped (generation=%s steps=%d "
            "skipped_deadlines=%d slow_steps=%d failures=%d joined=%s)",
            self._generation,
            self._steps,
            self._skipped_deadlines,
            self._slow_steps,
            self._step_failures,
            finished,
        )
        return finished

    def wake(self) -> None:
        """Nudge the loop out of its wait without moving the deadline sequence.

        `_wait_until` observes `_wake_event`, so this truthfully interrupts the
        current bounded sleep rather than waiting out the remaining slice: a
        `set_interval()` or `wake()` takes effect within one loop turn, and the
        loop re-reads the interval before waiting again. It does not restore the
        old `Event.wait(timeout)` deadline wait - the deadline is still a
        high-resolution `time.sleep()`, so the Windows ~15.6 ms quantisation
        cannot come back.
        """

        self._wake_event.set()

    # -- display-power parking -------------------------------------------
    @property
    def park_requested(self) -> bool:
        return self._park_requested

    def is_parked(self) -> bool:
        """True once the loop is blocked in its park wait (no step in flight)."""

        return bool(self._park_requested and self._parked_ack.is_set() and self.is_running())

    def park(self, *, timeout_s: float = _DEFAULT_JOIN_TIMEOUT_S) -> bool:
        """Stop stepping until `unpark()`, keeping the thread and all state warm.

        Returns once the loop is blocked in its park wait (so the caller may
        safely rebase logical clocks), or False if it did not get there within
        `timeout_s`. A not-yet-started runtime records the request and starts
        parked.
        """

        self.request_park()
        thread = self._thread
        if thread is None or not thread.is_alive():
            return True
        if thread is threading.current_thread():
            raise RuntimeError("the logical runtime cannot park itself from its own step")
        parked = self._parked_ack.wait(max(0.0, float(timeout_s)))
        if not parked:
            logger.error(
                "[SPOTIFY_VIS][LOGICAL] Runtime did not park within %.2fs (generation=%s)",
                timeout_s,
                self._generation,
            )
        return parked

    def request_park(self) -> None:
        """Ask the loop to park at its next turn, without waiting for it: callable from the runtime's own step (an
        engine-worker session that fails itself closed parks its cadence this way, native core P2b slice 5.7).
        `park()` is this request followed by the wait for the parked acknowledgement."""

        with self._state_lock:
            if not self._park_requested:
                self._park_requested = True
                self._parked_ack.clear()
                self._run_event.clear()
        self._wake_event.set()

    def unpark(self) -> bool:
        """Resume stepping on a fresh deadline sequence. Returns whether it was parked."""

        with self._state_lock:
            if not self._park_requested:
                return False
            self._park_requested = False
            self._run_event.set()
        return True

    # -- loop ----------------------------------------------------------
    def _wait_until(self, deadline: float) -> None:
        """Sleep until `deadline`, interruptibly, without a coarse wait.

        `threading.Event.wait(timeout)` is independently quantised to the same
        ~15.6 ms Windows tick as `time.monotonic()`; measured against a
        high-resolution clock it still delivers ~64 Hz with ~29% of an 11.11 ms
        deadline sequence missed. `time.sleep()` uses a high-resolution waitable
        timer on this platform and delivers the requested cadence, so the wait
        is a bounded sleep with a stop check between slices. That is a real
        sleep, not a spin.

        A `stop()` or `wake()` returns promptly: both are checked between
        slices, so the maximum a wake waits is one `_MAX_SLEEP_SLICE_S`. The
        wake flag is checked but not cleared here - the run loop clears it after
        this returns so it can re-read the interval before waiting again.
        """

        while not self._stop_event.is_set():
            if self._wake_event.is_set():
                return
            remaining = deadline - _clock()
            if remaining <= 0.0:
                return
            time.sleep(min(remaining, _MAX_SLEEP_SLICE_S))

    def _park_wait(self) -> float:
        """Block until unparked or stopped; returns the fresh deadline to resume on."""

        parked_at = _clock()
        self._parked_ack.set()
        logger.info(
            "[SPOTIFY_VIS][LOGICAL] Runtime parked (generation=%s steps=%d)",
            self._generation,
            self._steps,
        )
        # Deliberately no timeout: a parked runtime has no cadence at all.
        self._run_event.wait()
        self._parked_ack.clear()
        resumed_at = _clock()
        self._parks += 1
        self._parked_seconds += resumed_at - parked_at
        self._wake_event.clear()
        if not self._stop_event.is_set():
            logger.info(
                "[SPOTIFY_VIS][LOGICAL] Runtime unparked (generation=%s parked_s=%.1f)",
                self._generation,
                resumed_at - parked_at,
            )
        # The parked interval is not a run of missed deadlines: start a new
        # sequence now instead of counting hours of skipped ticks.
        return resumed_at

    def _run(self) -> None:
        next_deadline = _clock()
        while not self._stop_event.is_set():
            if not self._run_event.is_set():
                next_deadline = self._park_wait()
                continue
            interval = self.interval_s
            now = _clock()

            if now < next_deadline:
                self._wait_until(next_deadline)
                self._wake_event.clear()
                continue

            behind = now - next_deadline
            if behind >= interval:
                # The loop was held off. Advance the sequence past the deadlines
                # that can no longer be serviced instead of replaying them: this
                # is a latest-state simulation, not a backlog.
                missed = int(behind // interval)
                self._skipped_deadlines += missed
                next_deadline += interval * missed
            next_deadline += interval

            started = _clock()
            try:
                self._step(now)
            except Exception:
                self._step_failures += 1
                if not self._reported_step_failure:
                    self._reported_step_failure = True
                    logger.error(
                        "[SPOTIFY_VIS][LOGICAL] Logical step raised; cadence continues",
                        exc_info=True,
                    )
            else:
                self._reported_step_failure = False
            elapsed_ms = (_clock() - started) * 1000.0
            if elapsed_ms >= _SLOW_STEP_MS:
                self._slow_steps += 1
            self._steps += 1
            self._last_step_ts = now

    # -- accounting ----------------------------------------------------
    @property
    def steps(self) -> int:
        """Steps finished so far (one plain read, no lock): what a liveness watch on another thread compares."""

        return self._steps

    def describe(self) -> dict:
        return {
            "generation": self._generation,
            "running": self.is_running(),
            "interval_ms": round(self.interval_s * 1000.0, 3),
            "steps": self._steps,
            "skipped_deadlines": self._skipped_deadlines,
            "slow_steps": self._slow_steps,
            "step_failures": self._step_failures,
            "parked": self.is_parked(),
            "parks": self._parks,
            "parked_seconds": round(self._parked_seconds, 3),
        }
