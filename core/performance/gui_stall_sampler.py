"""Opt-in GUI-thread stall stacks for traced steady-state investigation.

The binary ``--frame-trace`` is intentionally low-observer-effect. Full Python
stack snapshots are much heavier: a ``faulthandler`` dump of every thread plus
formatting that allocates and linecache-walks every live Python
thread. Those snapshots therefore require the separate
``--gui-stall-stacks`` admission in addition to ``--frame-trace``.

Startup, Settings replacement and teardown are binding lifecycle windows, not
stall points. While that window is open this sampler disarms completely: no
stack capture, no stall count and no carry-over silence interval. The next GUI
wake after the window closes starts a fresh steady-state observation period.

Once admitted and outside a lifecycle window, every Visualizer GUI wake notes
itself here. If none arrives within ``threshold_s`` the sampler writes every
thread's Python stack once for that stall, then the stall's total length when
wakes resume. ``late_ms`` is how late the sampler itself woke: a large value
means some thread held the GIL (a long C call), not that the GUI thread ran
Python. It still does nothing before the first wake and returns to indefinite
wait after ``idle_s`` without wakes.

A wake only signals the observer when it is not already watching (or a stall
is open): while watching it times its own wait from the last wake, so a wake
per frame never hands the GIL to the observer each frame. ``note_rest()`` is
for a caller whose wakes stop on purpose (a transition run's end): the
observer disarms instead of reading the quiet that follows as a stall.

A Settings session parks the Visualizer, so its wakes stop and this sampler
hears nothing there. ``start_gui_heartbeat`` (Current_Plan 13.2t) is the
attribution route for such a stretch: with the same admission, a GUI-thread
timer feeds a sampler of its own (its own log, no lifecycle suppression: the
lifecycle window is a display runtime's startup and teardown, which it never
spans), and an open stall is re-sampled on the GUI thread alone every
``resample_s``, so a long stall shows what it is made of, not only its first
moment. It never warns and never counts anywhere but its log.

A sample holds no frame object (plan 13.2t, R-286). Stacks are read by
``faulthandler`` from the interpreter's own frames, in C with the GIL held, into
a scratch file beside the log (``<log>.<pid>.dump``, removed at close); only then are
they formatted (``format_stack``'s layout, source lines from ``linecache``). A frame object taken from another
thread keeps that thread's locals alive after their scope while the observer
still holds it, and the GUI thread runs on as soon as the observer yields the
GIL: a PySide wrapper made for a widget still inside its C++ constructor (an
app-wide Python event filter receives its Create event) then outlived the
constructor, PySide filed the widget's later children under it, and its release
invalidated all of them (a Settings open failed with "Internal C++ object
(StyledFontComboBox) already deleted"). R-169's frame-map cycle was the same
retention, held longer.
"""
from __future__ import annotations

import faulthandler
import linecache
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable

from core.threading.affinity_lanes import AffinityLaneScheduler

_STACK_LIMIT = 24
_THREAD_HEADER = re.compile(r"^(?:Current thread|Thread) (0x[0-9a-fA-F]+)\b")
_FRAME_LINE = re.compile(r'^\s+File "(.*)", line (\d+) in (.*)$')


class _StackDump:
    """The observer's scratch file: ``faulthandler`` appends each dump through one descriptor, a second descriptor
    reads it back from where the last read ended. The dump is the first thing a sample does and one read follows it;
    every other system call (each one hands the GIL to a busy GUI thread) waits until after the read."""

    _READ_LIMIT = 4 << 20          # above faulthandler's own bound (100 threads of 100 frames)
    _RESET_AT = 8 << 20

    def __init__(self, path: Path) -> None:
        self._path = path
        flags = os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        self._write_fd = os.open(path, os.O_WRONLY | flags, 0o600)
        self._read_fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        self._written = 0

    def take(self) -> str:
        faulthandler.dump_traceback(self._write_fd, all_threads=True)
        data = os.read(self._read_fd, self._READ_LIMIT)
        self._written += len(data)
        if self._written >= self._RESET_AT:
            os.ftruncate(self._write_fd, 0)
            os.lseek(self._write_fd, 0, os.SEEK_SET)
            os.lseek(self._read_fd, 0, os.SEEK_SET)
            self._written = 0
        return data.decode("utf-8", "replace")

    def close(self) -> None:
        for fd in (self._write_fd, self._read_fd):
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            self._path.unlink(missing_ok=True)
        except OSError:
            pass


def _thread_stacks(dump: _StackDump, limit: int = _STACK_LIMIT) -> dict[int, list[str]]:
    """{thread ident: its stack as ``traceback.format_stack`` lines, oldest first, the ``limit`` most recent frames}.

    ``faulthandler`` writes every thread's stack from the interpreter's frames without making a frame object, so
    nothing here can keep a sampled thread's locals alive (module docstring). Formatting follows the dump.
    """
    frames: dict[int, list[tuple[str, str, str]]] = {}
    current: list[tuple[str, str, str]] | None = None
    for line in dump.take().splitlines():
        header = _THREAD_HEADER.match(line)
        if header is not None:
            current = frames.setdefault(int(header.group(1), 16), [])
            continue
        if current is not None and len(current) < limit:
            frame = _FRAME_LINE.match(line)
            if frame is not None:
                current.append((frame.group(1), frame.group(2), frame.group(3)))
    stacks: dict[int, list[str]] = {}
    for ident, recent_first in frames.items():
        lines: list[str] = []
        for filename, lineno, name in reversed(recent_first):
            lines.append(f'  File "{filename}", line {lineno}, in {name}\n')
            source = linecache.getline(filename, int(lineno)).strip()
            if source:
                lines.append(f"    {source}\n")
        stacks[ident] = lines
    return stacks


class GuiStallSampler:
    def __init__(
        self,
        path: Path,
        *,
        threshold_s: float = 0.040,
        idle_s: float = 2.0,
        gui_thread_ident: int | None = None,
        suppress_predicate: Callable[[], bool] | None = None,
        resample_s: float | None = None,
    ) -> None:
        self._path = Path(path)
        # Per process: two processes sharing a log folder never write into one scratch file.
        self._dump_path = self._path.with_name(f"{self._path.name}.{os.getpid()}.dump")
        self._dump: _StackDump | None = None        # the observer's scratch file, opened at its first sample
        self._threshold_s = float(threshold_s)
        self._idle_s = float(idle_s)
        self._resample_s = float(resample_s) if resample_s else None
        self._gui_ident = gui_thread_ident if gui_thread_ident is not None else threading.main_thread().ident
        if suppress_predicate is None:
            from core.diagnostics.lifecycle_window import is_open as lifecycle_window_is_open

            suppress_predicate = lifecycle_window_is_open
        self._suppress_predicate = suppress_predicate
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._closed = False
        self._last_wake = 0.0
        # Written only by the observer: a wake signals it only when it is not
        # watching yet or a reported stall is open. Racing a change costs at
        # most one late signal, never a missed stall end (the open-stall wait
        # is bounded by threshold_s).
        self._watching = False
        self._stall_open = False
        self._resting = False
        self._stalls = 0
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # The sampler needs its own independent observer thread so it can notice
        # GUI silence without sharing a potentially stalled product work queue.
        # Thread creation/lifecycle still belongs to the central threading
        # infrastructure rather than this diagnostic constructing raw threads.
        self._scheduler = AffinityLaneScheduler(thread_name="gui_stall_sampler")
        self._lane = self._scheduler.register_lane(
            lane_id=f"gui_stall_sampler_{id(self):x}",
            category="gui_stall_sampler",
            runtime_generation=None,
            owner_class=type(self).__name__,
            owner_id=id(self),
        )
        if not self._lane.submit(self._loop):
            self._scheduler.shutdown(wait=True, timeout=1.0)
            raise RuntimeError("could not start GUI stall sampler observer")

    @property
    def path(self) -> Path:
        return self._path

    @property
    def stalls(self) -> int:
        return self._stalls

    def note_wake(self) -> None:
        """One Visualizer GUI wake (called on the GUI thread, admitted diagnostics only)."""
        if self._suppressed():
            # Wake the sampler so an already-active steady-state observation can
            # disarm immediately. Do not seed a post-lifecycle silence interval.
            self._last_wake = 0.0
            self._wake.set()
            return
        self._last_wake = time.perf_counter()
        self._resting = False
        if not self._watching or self._stall_open:
            self._wake.set()

    def note_rest(self) -> None:
        """The caller's wakes stop on purpose now (its work ended): disarm until the next wake."""
        self._resting = True
        self._wake.set()

    def _suppressed(self) -> bool:
        try:
            return bool(self._suppress_predicate())
        except Exception:
            # Diagnostics must fail closed rather than perturb product runtime.
            return True

    def close(self, timeout: float = 2.0) -> None:
        with self._lock:
            self._closed = True
        self._wake.set()
        # Let the active observer packet return, then retire its dedicated
        # scheduler thread. No polling/cadence owner is introduced here.
        self._lane.stop(wait=True, timeout=timeout)
        self._scheduler.shutdown(wait=True, timeout=timeout)
        if self.worker_running:
            return                                  # the observer may still be sampling into the scratch file
        dump, self._dump = self._dump, None
        if dump is not None:
            dump.close()

    @property
    def worker_running(self) -> bool:
        """Diagnostic lifecycle proof for focused tests/teardown checks."""

        return bool(self._scheduler.diagnostic_snapshot().get("worker_threads", 0))

    def _loop(self) -> None:
        active = False
        reported_at = None
        while True:
            self._watching = active
            self._stall_open = reported_at is not None
            waited_from = time.perf_counter()
            if not active:
                timeout = None
            elif reported_at is not None:
                timeout = self._resample_s or self._threshold_s
            else:
                # Watching without per-wake signals: wake when the last wake
                # would become a stall, never sooner than 1 ms.
                timeout = max(0.001, self._last_wake + self._threshold_s - waited_from)
            woke = self._wake.wait(timeout)
            with self._lock:
                if self._closed:
                    return
            now = time.perf_counter()
            if self._suppressed():
                # Lifecycle work is intentionally noisy and already has its own
                # deadline/trace markers. Never format all-thread stacks here,
                # and never carry its silence into the next steady-state sample.
                self._wake.clear()
                self._last_wake = 0.0
                active = False
                reported_at = None
                continue
            if woke:
                self._wake.clear()
            if self._resting:
                # Wakes ended on purpose; the quiet after them is not a stall.
                active = False
                reported_at = None
                continue
            silence = now - self._last_wake
            # Any wake after the stall began ends it, signalled or not (the GUI
            # may resume while this thread is still formatting the stacks).
            resumed = reported_at is not None and self._last_wake > reported_at[0]
            if woke or resumed or (active and silence < self._threshold_s):
                if reported_at is not None:
                    self._write(f"stall_end total_ms={(self._last_wake - reported_at[0]) * 1000.0:.1f}\n\n")
                    reported_at = None
                active = True
                continue
            if silence >= self._idle_s:
                if reported_at is not None:
                    self._write(f"stall_end total_ms>={silence * 1000.0:.1f} (wakes stopped)\n\n")
                    reported_at = None
                active = False
                continue
            if silence >= self._threshold_s and reported_at is None:
                late_ms = max(0.0, (now - waited_from - self._threshold_s) * 1000.0)
                reported_at = (self._last_wake,)
                self._stall_open = True
                self._stalls += 1
                self._write(self._describe(silence, late_ms))
            elif reported_at is not None and self._resample_s:
                self._write(self._sample_gui(silence))

    def _describe(self, silence: float, late_ms: float) -> str:
        names = {thread.ident: thread.name for thread in threading.enumerate()}
        lines = [f"=== gui_stall wall={time.strftime('%Y-%m-%d %H:%M:%S')} perf={time.perf_counter():.6f} "
                 f"since_wake_ms={silence * 1000.0:.1f} sampler_late_ms={late_ms:.1f}\n"]
        stacks = self._stacks()
        stacks.pop(threading.get_ident(), None)
        ordered = sorted(stacks.items(), key=lambda item: item[0] != self._gui_ident)
        for ident, stack in ordered:
            label = "GUI" if ident == self._gui_ident else names.get(ident, str(ident))
            lines.append(f"--- thread {label}\n")
            lines.extend(stack)
        return "".join(lines)

    def _sample_gui(self, silence: float) -> str:
        """The GUI thread's stack alone, inside an open stall."""
        lines = [f"--- sample since_wake_ms={silence * 1000.0:.1f} GUI\n"]
        lines.extend(self._stacks().get(self._gui_ident, ()))
        return "".join(lines)

    def _stacks(self) -> dict[int, list[str]]:
        try:
            if self._dump is None:
                self._dump = _StackDump(self._dump_path)
            return _thread_stacks(self._dump)
        except (OSError, ValueError):
            return {}

    def _write(self, text: str) -> None:
        try:
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(text)
        except OSError:
            pass


class GuiHeartbeat:
    """A GUI-thread timer feeding its own ``GuiStallSampler`` while ``alive()`` holds (attribution runs only).

    It stops itself on the first beat that finds ``alive()`` false, at ``stop()``, or when the trace closes
    (``close_gui_heartbeats``), and closes its sampler then. Made and stopped on the GUI thread."""

    def __init__(self, name: str, path: Path, alive: Callable[[], bool], *, interval_ms: int,
                 threshold_s: float, resample_s: float) -> None:
        from PySide6.QtCore import QTimer, Qt

        self.name = name
        self._alive = alive
        self.sampler = GuiStallSampler(path, threshold_s=threshold_s, idle_s=3600.0,
                                       suppress_predicate=lambda: False, resample_s=resample_s)
        self.sampler._write(f"=== heartbeat {name} start wall={time.strftime('%Y-%m-%d %H:%M:%S')} "
                            f"interval_ms={int(interval_ms)} threshold_ms={threshold_s * 1000.0:.0f} "
                            f"resample_ms={resample_s * 1000.0:.0f}\n")
        self._timer = QTimer()
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(int(interval_ms))
        self._timer.timeout.connect(self._beat)
        self._timer.start()
        self.sampler.note_wake()

    @property
    def running(self) -> bool:
        return self._timer is not None

    def _beat(self) -> None:
        try:
            alive = bool(self._alive())
        except Exception:
            alive = False
        if alive:
            self.sampler.note_wake()
        else:
            self.stop()

    def stop(self) -> None:
        timer, self._timer = self._timer, None
        if timer is None:
            return
        _heartbeats.discard(self)
        timer.stop()
        try:
            timer.timeout.disconnect(self._beat)
        except (RuntimeError, TypeError):
            pass
        self.sampler.note_rest()
        self.sampler._write(f"=== heartbeat {self.name} end wall={time.strftime('%Y-%m-%d %H:%M:%S')} "
                            f"stalls={self.sampler.stalls}\n\n")
        self.sampler.close()


_heartbeats: "set[GuiHeartbeat]" = set()


def start_gui_heartbeat(name: str, alive: Callable[[], bool], *, interval_ms: int = 50,
                        threshold_s: float = 0.150, resample_s: float = 0.100) -> GuiHeartbeat | None:
    """A heartbeat for a stretch with no Visualizer wakes (a Settings session), admitted with the stall sampler
    (``--frame-trace --gui-stall-stacks``); ``None`` otherwise. Its log is ``gui_stall_stacks_<name>.log`` beside the
    sampler's."""
    from core.performance.frame_trace import current_gui_stall_sampler

    admitted = current_gui_stall_sampler()
    if admitted is None:
        return None
    beat = GuiHeartbeat(name, admitted.path.with_name(f"gui_stall_stacks_{name}.log"), alive,
                        interval_ms=interval_ms, threshold_s=threshold_s, resample_s=resample_s)
    _heartbeats.add(beat)
    return beat


def close_gui_heartbeats() -> None:
    """The trace closes: every heartbeat still running stops and closes its sampler."""
    for beat in list(_heartbeats):
        beat.stop()


__all__ = ["GuiHeartbeat", "GuiStallSampler", "close_gui_heartbeats", "start_gui_heartbeat"]
