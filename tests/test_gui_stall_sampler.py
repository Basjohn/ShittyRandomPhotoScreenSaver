"""Opt-in GUI stall stacks: separately admitted and silent in lifecycle windows."""
from __future__ import annotations

import gc
import threading
import time
import weakref

import pytest

from core.performance import frame_trace
from core.performance.gui_stall_sampler import GuiStallSampler


def _stalling_gui_work(seconds: float, until=None) -> None:
    """Busy for ``seconds``; with ``until``, on past that (to a 20 s guard) until it holds: a sampler thread that wakes
    late under load must still find the stack in this work, so the stall lasts until the sampler has reported it."""
    started = time.perf_counter()
    deadline = started + seconds
    while True:
        now = time.perf_counter()
        if now >= deadline and (until is None or until() or now - started > 20.0):
            return
        sum(range(200))


def test_a_stall_records_the_gui_threads_stack_once_and_its_length(tmp_path):
    sampler = GuiStallSampler(
        tmp_path / "stalls.log",
        threshold_s=0.08,
        suppress_predicate=lambda: False,
    )
    try:
        for _ in range(5):
            sampler.note_wake()
            time.sleep(0.005)
        sampler.note_wake()
        log = tmp_path / "stalls.log"
        _stalling_gui_work(0.3, until=lambda: log.exists() and "--- thread GUI" in log.read_text(encoding="utf-8"))
        sampler.note_wake()
        time.sleep(0.05)
    finally:
        sampler.close()
    text = (tmp_path / "stalls.log").read_text(encoding="utf-8")
    assert sampler.stalls == 1
    assert text.count("=== gui_stall") == 1
    assert "--- thread GUI" in text and "_stalling_gui_work" in text
    assert "stall_end total_ms=" in text



class _Owner:
    pass


def _stall_holding(owner: _Owner, seconds: float) -> None:
    _stalling_gui_work(seconds)


def test_a_sampled_stall_never_pins_the_gui_threads_locals(tmp_path):
    """The stack map holds the sampler's own frame, whose locals hold the map: if kept, that cycle pinned every
    sampled frame, so a retiring display unit in a sampled orbit save outlived its runtime (barrier timeout,
    2026-10-25). The GUI thread's locals must be freed by reference counting alone."""
    sampler = GuiStallSampler(tmp_path / "stalls.log", threshold_s=0.05, suppress_predicate=lambda: False)
    gc.collect()
    gc.disable()
    try:
        owner = _Owner()
        released = weakref.ref(owner)
        sampler.note_wake()
        _stall_holding(owner, 0.25)
        sampler.note_wake()
        time.sleep(0.05)
        assert sampler.stalls == 1
        del owner
        assert released() is None
    finally:
        gc.enable()
        sampler.close()


def _stall_until(owner: _Owner, sampled: threading.Event) -> None:
    deadline = time.perf_counter() + 5.0
    while not sampled.is_set() and time.perf_counter() < deadline:
        sum(range(200))


def test_a_sample_holds_none_of_the_gui_threads_locals_while_it_formats(tmp_path, monkeypatch):
    """The observer yields the GIL while it formats a sample, and the GUI thread runs on. A frame object held through
    that let a PySide wrapper made inside a widget's C++ constructor outlive it; its release invalidated the
    widget's later children, and a Settings open failed ("StyledFontComboBox already deleted", R-286). The GUI
    thread's locals must be freed at their scope's end even while a sample of them is being formatted."""
    import linecache

    gui = threading.get_ident()
    formatting = threading.Event()
    gui_moved_on = threading.Event()
    getline = linecache.getline

    def getline_held_once(filename, lineno, module_globals=None):
        if threading.get_ident() != gui and not formatting.is_set():
            formatting.set()
            gui_moved_on.wait(5.0)          # the observer mid-format, as when another thread takes the GIL
        return getline(filename, lineno, module_globals)

    monkeypatch.setattr(linecache, "getline", getline_held_once)
    sampler = GuiStallSampler(tmp_path / "stalls.log", threshold_s=0.05, suppress_predicate=lambda: False)
    gc.collect()
    gc.disable()
    try:
        owner = _Owner()
        released = weakref.ref(owner)
        sampler.note_wake()
        _stall_until(owner, formatting)
        del owner
        freed_at_scope_end = released() is None
        gui_moved_on.set()
        sampler.note_wake()
        time.sleep(0.05)
    finally:
        gui_moved_on.set()
        gc.enable()
        sampler.close()
    assert formatting.is_set(), "the observer never sampled the stall"
    assert freed_at_scope_end, "a sample kept the GUI thread's locals alive past their scope"
    text = (tmp_path / "stalls.log").read_text(encoding="utf-8")
    assert "--- thread GUI" in text and "_stall_until" in text
    assert not list(tmp_path.glob("stalls.log*.dump"))


def test_a_watching_sampler_is_not_signalled_by_every_wake(tmp_path):
    """A wake per frame that signalled the observer each time handed it the GIL every frame (the admitted hook
    showed 64 against 164 fps). While watching, the observer times its own wait from the last wake; stalls are
    still caught and ended."""
    sampler = GuiStallSampler(tmp_path / "stalls.log", threshold_s=0.04, suppress_predicate=lambda: False)
    signals = []
    original_set = sampler._wake.set
    sampler._wake.set = lambda: (signals.append(True), original_set())
    try:
        sampler.note_wake()
        time.sleep(0.01)                                                # the observer is watching now
        for _ in range(60):
            sampler.note_wake()
            time.sleep(0.003)
        assert len(signals) <= 3
        assert sampler.stalls == 0
        _stalling_gui_work(0.15)
        sampler.note_wake()
        time.sleep(0.02)                                                # under the threshold: no second stall
    finally:
        sampler.close()
    assert sampler.stalls == 1
    assert "stall_end total_ms=" in (tmp_path / "stalls.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("rested", [True, False])
def test_wakes_that_end_on_purpose_are_not_a_stall(tmp_path, rested):
    """A transition run's ticks stop when the run ends and the GUI idles: every run end read as a ~45 ms stall.
    Control: without the rest, the same quiet is reported."""
    sampler = GuiStallSampler(tmp_path / "stalls.log", threshold_s=0.03, idle_s=1.0, suppress_predicate=lambda: False)
    try:
        for _ in range(5):
            sampler.note_wake()
            time.sleep(0.005)
        if rested:
            sampler.note_rest()
        time.sleep(0.15)
        assert sampler.stalls == (0 if rested else 1)
        sampler.note_wake()                                             # the next run re-arms it
        time.sleep(0.01)
        _stalling_gui_work(0.1)
        time.sleep(0.02)
        assert sampler.stalls == (1 if rested else 2)
    finally:
        sampler.close()


def test_nothing_happens_before_the_first_wake_or_after_wakes_stop(tmp_path):
    sampler = GuiStallSampler(
        tmp_path / "stalls.log",
        threshold_s=0.02,
        idle_s=0.1,
        suppress_predicate=lambda: False,
    )
    try:
        time.sleep(0.1)
        assert sampler.stalls == 0
        sampler.note_wake()
        time.sleep(0.3)
        stalls_after_idle = sampler.stalls
        time.sleep(0.2)
        assert sampler.stalls == stalls_after_idle == 1
    finally:
        sampler.close()
    assert "wakes stopped" in (tmp_path / "stalls.log").read_text(encoding="utf-8")


def test_lifecycle_suppression_disarms_without_stack_capture_and_rearms(tmp_path):
    suppressed = True

    def _suppressed() -> bool:
        return suppressed

    sampler = GuiStallSampler(
        tmp_path / "stalls.log",
        threshold_s=0.03,
        idle_s=0.2,
        suppress_predicate=_suppressed,
    )
    try:
        sampler.note_wake()
        time.sleep(0.12)
        assert sampler.stalls == 0
        assert not (tmp_path / "stalls.log").exists()

        suppressed = False
        sampler.note_wake()
        time.sleep(0.08)
        sampler.note_wake()
        time.sleep(0.02)
    finally:
        sampler.close()

    text = (tmp_path / "stalls.log").read_text(encoding="utf-8")
    assert sampler.stalls == 1
    assert text.count("=== gui_stall") == 1



def test_default_suppression_tracks_binding_lifecycle_window(tmp_path):
    from core.diagnostics import lifecycle_window

    lifecycle_window.close_window()
    sampler = GuiStallSampler(tmp_path / "stalls.log", threshold_s=0.03, idle_s=0.2)
    try:
        lifecycle_window.open_window("test_startup")
        sampler.note_wake()
        time.sleep(0.10)
        assert sampler.stalls == 0
        assert not (tmp_path / "stalls.log").exists()

        lifecycle_window.close_window()
        sampler.note_wake()
        time.sleep(0.08)
        sampler.note_wake()
        time.sleep(0.02)
    finally:
        lifecycle_window.close_window()
        sampler.close()

    assert sampler.stalls == 1
    assert "=== gui_stall" in (tmp_path / "stalls.log").read_text(encoding="utf-8")

def test_binary_frame_trace_does_not_implicitly_admit_heavy_stack_sampler(tmp_path):
    assert frame_trace.start_frame_trace(tmp_path, ["app"]) is None
    assert frame_trace.current_gui_stall_sampler() is None

    sink = frame_trace.start_frame_trace(tmp_path, ["app", "--frame-trace"])
    try:
        assert sink is not None
        assert frame_trace.current_gui_stall_sampler() is None
    finally:
        frame_trace.close_frame_trace()

    assert frame_trace.current_gui_stall_sampler() is None


def test_stack_sampler_requires_its_own_explicit_admission(tmp_path):
    assert frame_trace.gui_stall_stacks_requested(["--frame-trace"]) is False
    assert frame_trace.gui_stall_stacks_requested(["--frame-trace", "--gui-stall-stacks"]) is True

    sink = frame_trace.start_frame_trace(
        tmp_path,
        ["app", "--frame-trace", "--gui-stall-stacks"],
    )
    try:
        assert sink is not None
        sampler = frame_trace.current_gui_stall_sampler()
        assert sampler is not None and sampler.path.parent == tmp_path
    finally:
        frame_trace.close_frame_trace()

    assert frame_trace.current_gui_stall_sampler() is None
    assert sampler.worker_running is False


def test_main_filters_stack_sampler_flag_from_screensaver_mode_parsing(monkeypatch):
    import main as app_main

    monkeypatch.setattr(app_main, "_is_frozen_build", lambda: False)
    monkeypatch.setattr(
        app_main.sys,
        "argv",
        ["main.py", "--frame-trace", "--gui-stall-stacks", "/s"],
    )

    mode, preview_hwnd = app_main.parse_screensaver_args()

    assert mode is app_main.ScreensaverMode.RUN
    assert preview_hwnd is None


@pytest.mark.parametrize("resample_s", [None, 0.05])
def test_an_open_stall_is_resampled_on_the_gui_thread_alone_only_when_asked(tmp_path, resample_s):
    """13.2t: a long stall shows what it is made of (the GUI thread's stack every ``resample_s``), not only its
    first moment; without ``resample_s`` the log is as before."""
    sampler = GuiStallSampler(tmp_path / "stalls.log", threshold_s=0.08, suppress_predicate=lambda: False,
                              resample_s=resample_s)
    try:
        sampler.note_wake()
        # The busy GUI thread holds the GIL, so the observer's first all-thread report itself takes a few hundred ms
        # here: the stall is long enough for samples after it.
        _stalling_gui_work(1.2)
        sampler.note_wake()
        time.sleep(0.05)
    finally:
        sampler.close()
    text = (tmp_path / "stalls.log").read_text(encoding="utf-8")
    assert sampler.stalls == 1 and text.count("=== gui_stall") == 1
    samples = text.split("--- sample since_wake_ms=")[1:]
    if resample_s is None:
        assert samples == []
    else:
        assert len(samples) >= 2, text
        assert all(sample.split("\n", 1)[0].endswith(" GUI") and "_stalling_gui_work" in sample
                   and "--- thread" not in sample for sample in samples)


def _pump(seconds: float) -> None:
    from PySide6.QtCore import QCoreApplication

    deadline = time.perf_counter() + seconds
    while time.perf_counter() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.002)


def test_a_heartbeat_needs_the_samplers_admission_and_ends_with_its_stretch(qt_app, tmp_path):
    """A stretch without Visualizer wakes (a Settings session) is sampled through its own GUI-thread heartbeat,
    only when the stall sampler is admitted; it writes its own log and ends at the first beat after ``alive()``
    turns false, closing its sampler."""
    from core.performance.gui_stall_sampler import start_gui_heartbeat

    assert start_gui_heartbeat("unadmitted", lambda: True) is None
    sink = frame_trace.start_frame_trace(tmp_path, ["app", "--frame-trace", "--gui-stall-stacks"])
    held = [True]
    try:
        assert sink is not None
        beat = start_gui_heartbeat("stretch", lambda: held[0])
        assert beat is not None and beat.running
        _pump(0.25)
        _stalling_gui_work(0.4)
        _pump(0.25)
        held[0] = False
        _pump(0.2)
        assert not beat.running and beat.sampler.worker_running is False
    finally:
        frame_trace.close_frame_trace()
    text = (tmp_path / "gui_stall_stacks_stretch.log").read_text(encoding="utf-8")
    assert text.startswith("=== heartbeat stretch start")
    assert beat.sampler.stalls == 1 and text.count("=== gui_stall") == 1
    assert "--- sample since_wake_ms=" in text and "stall_end total_ms=" in text
    assert "=== heartbeat stretch end" in text and "stalls=1" in text
    main_log = tmp_path / "gui_stall_stacks.log"
    assert not main_log.exists() or "=== gui_stall" not in main_log.read_text(encoding="utf-8")


def test_the_trace_closing_stops_a_running_heartbeat(qt_app, tmp_path):
    from core.performance.gui_stall_sampler import start_gui_heartbeat

    frame_trace.start_frame_trace(tmp_path, ["app", "--frame-trace", "--gui-stall-stacks"])
    try:
        beat = start_gui_heartbeat("session", lambda: True)
        _pump(0.1)
        assert beat.running
    finally:
        frame_trace.close_frame_trace()
    assert not beat.running and beat.sampler.worker_running is False


def test_a_settings_sessions_heartbeat_is_admitted_only_with_the_sampler_and_holds_no_owner(qt_app, tmp_path):
    from engine.settings_session import _stall_heartbeat

    class _Engine:
        _settings_session = None

    class _Session:
        stall_heartbeat = None

    engine, session = _Engine(), _Session()
    engine._settings_session = session
    assert _stall_heartbeat(engine, session) is None
    frame_trace.start_frame_trace(tmp_path, ["app", "--frame-trace", "--gui-stall-stacks"])
    try:
        beat = _stall_heartbeat(engine, session)
        assert beat is not None and beat.running
        engine_ref, session_ref = weakref.ref(engine), weakref.ref(session)
        engine._settings_session = None                  # any close path: the session is no longer the engine's
        _pump(0.15)
        assert not beat.running
        del engine, session
        gc.collect()
        assert engine_ref() is None and session_ref() is None
    finally:
        frame_trace.close_frame_trace()
