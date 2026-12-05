"""The Settings session's state machine (L1) with fakes: no Qt window, no display, no real store.

Each test names the cleanup line whose deletion it fails on (``engine/settings_session.py``).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from engine import engine_handlers as h
from engine import settings_session as s


class _Signal:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def emit(self, result=0):
        for fn in list(self.slots):
            fn(result)


class _Dialog:
    built = 0

    def __init__(self, *_a, **_k):
        _Dialog.built += 1
        self.finished = _Signal()
        self.closed = 0
        self.deleted = 0
        self.on_show = None

    def setAttribute(self, *_a):
        pass

    def setModal(self, *_a):
        pass

    def winId(self):
        return 1

    def show(self):
        if self.on_show:
            self.on_show(self)

    def raise_(self):
        pass

    def activateWindow(self):
        pass

    def isMinimized(self):
        return False

    def close(self):
        self.closed += 1

    def deleteLater(self):
        self.deleted += 1


class _Animations:
    def __init__(self, *_a, **_k):
        pass

    def cleanup(self):
        pass

    def deleteLater(self):
        pass


class _Rig:
    def __init__(self, monkeypatch):
        self.calls = []
        self.queue = []
        self.park = []
        self.removed = 0
        self.writes_hook = None
        self.dialog_hook = None
        self.stops = []
        rig = self

        def observe(cb):
            rig.observer = cb

            def remove():
                rig.removed += 1
            return remove

        manager = SimpleNamespace(
            displays=[], _runtime_generation=4,
            cancel_custom_layout_session=lambda: False, wake_media_runtime=lambda: None,
            set_settings_session_park=lambda on: rig.park.append(bool(on)) or True)
        self.manager = manager
        self.collected = 0
        gc = SimpleNamespace(collect_closed_settings_session=lambda: setattr(rig, "collected", rig.collected + 1))
        self.engine = SimpleNamespace(
            settings_manager=SimpleNamespace(observe_store_changes=observe), display_manager=manager,
            resource_manager=None, application_services=None, _runtime_generation=1, _gc_policy=gc,
            _settings_session=None, _settings_dialog_active=False, _active_settings_dialog=None,
            _sources_changed_during_settings=False, _deferred_monitor_count=None,
            _pending_runtime_destruction_barrier=None,
            stop=lambda **kw: rig.stops.append(kw), _on_monitors_changed=lambda n: None)

        _Dialog.built = 0

        def make_dialog(*a, **k):
            if rig.dialog_hook:
                rig.dialog_hook(rig)
            d = _Dialog(*a, **k)
            rig.dialog = d
            return d

        monkeypatch.setattr(s, "QCoreApplication", SimpleNamespace(instance=lambda: object()))
        monkeypatch.setattr(h, "_settings_dialog_class", lambda: make_dialog)
        monkeypatch.setattr(h, "AnimationManager", _Animations)
        monkeypatch.setattr(h, "_record_diagnostic_stage", lambda *a, **k: None)
        monkeypatch.setattr(h, "_retire_settings_service_leases", lambda eng, gen: rig.calls.append(("leases", gen)))
        monkeypatch.setattr(s.ThreadManager, "single_shot", staticmethod(lambda delay, cb: rig.queue.append(cb)))
        monkeypatch.setattr(s.ThreadManager, "cancel_scheduled_single_shots",
                            staticmethod(lambda gen: rig.calls.append(("cancel", gen))))
        from ui import settings_owner
        monkeypatch.setattr(settings_owner, "set_owner_window", lambda w: rig.calls.append(("owner", w)))
        monkeypatch.setattr(settings_owner, "own_window", lambda d: None)
        import engine.runtime_destruction as rd
        monkeypatch.setattr(rd, "qt_replacement_may_run", lambda eng: True)
        monkeypatch.setattr(rd, "continue_after_runtime_destruction", lambda eng, fn: rig.calls.append(("continue", fn)))
        import core.diagnostics.lifecycle_window as lw
        monkeypatch.setattr(lw, "open_window", lambda *a, **k: None)
        import rendering.runtime_input as ri
        monkeypatch.setattr(ri, "suppress_runtime_pointer_input", lambda *a, **k: None)

    def drain(self):
        while self.queue:
            self.queue.pop(0)()

    def open(self, target=""):
        s.open_session(self.engine, target=target)

    def owner_cleared(self):
        return ("owner", None) in self.calls


@pytest.fixture
def rig(monkeypatch):
    return _Rig(monkeypatch)


def _assert_fully_ended(rig):
    eng = rig.engine
    assert eng._settings_session is None            # `engine._settings_session = None`
    assert eng._settings_dialog_active is False     # `engine._settings_dialog_active = False`
    assert eng._active_settings_dialog is None
    assert rig.removed == 1                         # `session.stop_observing()`
    assert rig.owner_cleared()                      # `settings_owner.set_owner_window(None)`
    assert any(c[0] == "leases" for c in rig.calls if isinstance(c, tuple))   # `_retire_settings_service_leases(...)`
    assert any(c[0] == "cancel" for c in rig.calls if isinstance(c, tuple))   # `cancel_scheduled_single_shots(...)`
    assert not rig.park or rig.park[-1] is False    # `set_settings_session_park(False)` when it had been parked


def test_a_dialog_constructor_that_raises_leaves_nothing_behind(rig):
    def boom(_rig):
        raise RuntimeError("constructor failed")
    rig.dialog_hook = boom
    rig.open()
    _assert_fully_ended(rig)
    assert rig.park == [False]      # the abandon path always unparks, harmless when nothing was parked
    assert rig.engine._settings_dialog_active is False


def test_a_failure_after_the_park_unparks_and_closes_the_dialog(rig, monkeypatch):
    def boom(_d):
        raise RuntimeError("show failed")
    orig = _Dialog.show
    monkeypatch.setattr(_Dialog, "show", lambda self: boom(self))
    rig.open()
    _assert_fully_ended(rig)
    assert rig.park == [True, False]                  # parked once, then the abandon unpark
    assert rig.dialog.closed >= 1 and rig.dialog.deleted >= 1
    monkeypatch.setattr(_Dialog, "show", orig)


def test_a_dialog_that_finishes_while_opening_ends_the_session(rig):
    rig.dialog_hook = None

    def finish_in_show(d):
        d.finished.emit(0)
    orig_show = _Dialog.show
    _Dialog.show = lambda self: finish_in_show(self)
    try:
        rig.open()
    finally:
        _Dialog.show = orig_show
    # `if session.finished_early: raise` in _build_and_show (+ the finished_early flag in _on_dialog_finished)
    _assert_fully_ended(rig)
    assert rig.park == [True, False]
    assert rig.engine._settings_session is None


def test_close_without_a_runtime_key_unparks_once_and_keeps_the_runtime(rig):
    rig.open()
    session = rig.engine._settings_session
    assert session.state == s.OPEN and rig.park == [True]
    rig.observer(["ui.settings.geometry"])          # a ui-only write: no runtime consumer
    rig.dialog.finished.emit(0)
    assert session.state == s.CLOSING
    rig.drain()
    _assert_fully_ended(rig)
    assert rig.park == [True, False]                # unparked exactly once      (`set_settings_session_park(False)`)
    assert rig.collected == 1 and rig.stops == []   # no rebuild
    assert rig.engine._active_settings_dialog is None


def test_close_with_a_runtime_key_takes_the_rebuild_route_and_does_not_unpark(rig):
    rig.open()
    rig.observer(["display.mode"])
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]     # `engine.stop(exit_app=False, reason="settings")`
    assert rig.park == [True]                                           # the rebuild replaces the displays; no unpark
    assert rig.engine._settings_session is None                         # `engine._settings_session = None` before the stop
    assert rig.removed == 1 and rig.owner_cleared()
    assert any(c[0] == "continue" for c in rig.calls if isinstance(c, tuple))


def test_abort_removes_the_observer_clears_the_owner_and_cancels_the_callbacks(rig):
    rig.open()
    generation = rig.engine._settings_session.dialog_generation
    s.abort_session(rig.engine)
    assert rig.engine._settings_session is None
    assert rig.removed == 1                          # `session.stop_observing()`
    assert rig.owner_cleared()                       # `settings_owner.set_owner_window(None)`
    assert ("cancel", generation) in rig.calls       # `cancel_scheduled_single_shots(session.dialog_generation)`
    assert ("leases", generation) in rig.calls
    # a late `finished` after the abort does nothing
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.park == [True]


def test_a_second_request_while_opening_opens_nothing(rig):
    seen = {}

    def second(_rig):
        s.open_session(rig.engine)                   # re-entered while the first is OPENING (no dialog built yet)
        seen["built"] = _Dialog.built
    rig.dialog_hook = second
    rig.open()
    assert seen["built"] == 0                        # the early return on `engine._settings_session is not None`
    assert _Dialog.built == 1


def test_a_second_request_while_closing_opens_nothing(rig):
    rig.open()
    rig.dialog.finished.emit(0)
    assert rig.engine._settings_session.state == s.CLOSING
    s.open_session(rig.engine)
    assert _Dialog.built == 1
    rig.drain()
    assert _Dialog.built == 1


def test_a_monitor_change_during_a_session_is_deferred_and_replayed_once_after_a_kept_close(rig):
    from engine.screensaver_engine import ScreensaverEngine

    rig.open()
    eng = rig.engine
    seen = []
    eng._on_monitors_changed = lambda n: seen.append(n)
    eng._current_image = None
    ScreensaverEngine._on_monitors_changed(eng, 3)
    assert rig.stops == [] and eng._deferred_monitor_count == 3        # deferred by the `_settings_session` check
    rig.dialog.finished.emit(0)
    rig.drain()
    assert seen == [3] and eng._deferred_monitor_count is None         # replayed once, by `replay_deferred_monitor_change`
    assert rig.park == [True, False]


def test_a_deferred_monitor_change_is_dropped_when_the_close_rebuilds_or_the_process_exits(rig):
    rig.open()
    eng = rig.engine
    eng._deferred_monitor_count = 2
    rig.observer(["display.mode"])
    rig.dialog.finished.emit(0)
    rig.drain()
    assert eng._deferred_monitor_count is None                          # the rebuild reads the topology itself
    rig2_engine = rig.engine
    rig2_engine._deferred_monitor_count = 5
    rig.open()
    rig2_engine._deferred_monitor_count = 5
    s.abort_session(rig2_engine)
    assert rig2_engine._deferred_monitor_count is None


def test_a_close_never_unparks_a_manager_the_session_did_not_park(rig):
    rig.open()
    rig.engine.display_manager = SimpleNamespace(
        displays=[], _runtime_generation=9, set_settings_session_park=lambda on: rig.park.append(("other", on)))
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.park == [True]                                           # the identity comparison in _after_dialog_destroyed
    assert rig.engine._settings_session is None and rig.engine._settings_dialog_active is False
