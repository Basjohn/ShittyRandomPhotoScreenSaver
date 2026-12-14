"""The Settings session's state machine (L1) with fakes: no Qt window, no display, no real store.

Every test names the line of ``engine/settings_session.py`` (or the neighbouring product file) whose deletion it fails
on; ``MUTATIONS`` in the audit-rulings round was run line by line (delete, see the test fail, restore).

Dialogs are never shown on a screen: ``_Dialog`` is a plain Python double and ``_QDialog`` a real ``QObject`` that is
never a window (so the destruction barrier is real and sealed, with nothing to show). ``tests/_invisible_windows`` is
the project's one way to show a window in a test, and no test here shows one.
"""
from __future__ import annotations

import types
from functools import partial
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, Signal

from core.settings import session_changes
from engine import engine_handlers as h
from engine import settings_session as s
from tests._display_manager_doubles import bound_pause_owner, paused_edges

_HOOKS = {"show": None, "close": None}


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

    def setAttribute(self, *_a):
        pass

    def setModal(self, *_a):
        pass

    def winId(self):
        return 1

    def show(self):
        if _HOOKS["show"]:
            _HOOKS["show"](self)

    def raise_(self):
        pass

    def activateWindow(self):
        pass

    def isMinimized(self):
        return False

    def close(self):
        self.closed += 1
        if _HOOKS["close"]:
            _HOOKS["close"](self)

    def deleteLater(self):
        self.deleted += 1


class _QDialog(QObject):
    """A real QObject dialog tree root (never a window): the destruction barrier watches it for real."""

    finished = Signal(int)

    def __init__(self, *_a, **_k):
        super().__init__()
        _Dialog.built += 1
        self.closed = 0

    def setAttribute(self, *_a):
        pass

    def setModal(self, *_a):
        pass

    def winId(self):
        return 1

    def show(self):
        if _HOOKS["show"]:
            _HOOKS["show"](self)

    def raise_(self):
        pass

    def activateWindow(self):
        pass

    def isMinimized(self):
        return False

    def close(self):
        self.closed += 1
        if _HOOKS["close"]:
            _HOOKS["close"](self)


class _Animations:
    instances: list = []

    def __init__(self, *_a, **_k):
        self.cleaned = 0
        self.deleted = 0
        _Animations.instances.append(self)

    def cleanup(self):
        self.cleaned += 1

    def deleteLater(self):
        self.deleted += 1


class _Rig:
    def __init__(self, monkeypatch, observes: bool = True):
        self.calls = []
        self.queue = []
        self.delays = []         # the delay (ms) of every single shot queued
        self.park = []
        self.stages = []          # the kept close's stages, in the order the manager and the policy saw them
        self.removed = 0
        self.stops = []
        self.freezes = 0
        self.collected = 0
        self.dialog_hook = None
        self.dialog_cls = _Dialog
        self.dialog = None
        rig = self
        _HOOKS["show"] = _HOOKS["close"] = None
        _Animations.instances = []
        _Dialog.built = 0

        def observe(cb):
            rig.observer = cb
            if not observes:
                return None

            def remove():
                rig.removed += 1
            return remove

        manager = SimpleNamespace(
            displays=[], _runtime_generation=4,
            cancel_custom_layout_session=lambda: False, wake_media_runtime=lambda: None,
            apply_pause_state=paused_edges(
                lambda on: rig.park.append(bool(on)) or rig.stages.append(("park", bool(on))) or True),
            # R-279: the display windows' band edge (out of the topmost band while the session's windows are held).
            set_settings_session_lowered=lambda on: rig.calls.append(("band", bool(on))) or 1,
            # The kept close is the gentle partial rebuild: a snapshot, the renewal, the unpark, then finish.
            replace_widgets_snapshots=lambda: rig.stages.append("snapshot"),
            renew_live_presentation=lambda: rig.stages.append("renew") or (),
            finish_live_presence=lambda admitted: rig.stages.append("finish"))
        policy = SimpleNamespace(
            thaw_for_runtime_retirement=lambda: rig.stages.append("thaw") or True,
            collect_closed_settings_session=lambda: rig.stages.append("collect") or setattr(
                rig, "collected", rig.collected + 1),
            freeze_stable_generation=lambda: rig.stages.append("freeze") or setattr(rig, "freezes", rig.freezes + 1) or True)
        self.engine = SimpleNamespace(
            settings_manager=SimpleNamespace(observe_store_changes=observe), display_manager=manager,
            resource_manager=None, application_services=None, _runtime_generation=1, _gc_policy=policy,
            _settings_session=None, _settings_dialog_active=False, _active_settings_dialog=None,
            _sources_changed_during_settings=False, _deferred_monitor_count=None,
            _pending_runtime_destruction_barrier=None, _get_state=lambda: SimpleNamespace(name="RUNNING"),
            # The real stop's teardown unbinds the retiring generation from the pause owner (engine_lifecycle).
            stop=lambda **kw: rig.stops.append(kw) or rig.engine.pause_owner.unbind(rig.engine.display_manager),
            _on_monitors_changed=lambda n: None, pause_owner=bound_pause_owner(manager))
        self.engine._freeze_revealed_generation = types.MethodType(
            _screensaver_engine()._freeze_revealed_generation, self.engine)

        def make_dialog(*a, **k):
            if rig.dialog_hook:
                rig.dialog_hook(rig)
            d = rig.dialog_cls(*a, **k)
            rig.dialog = d
            return d

        monkeypatch.setattr(s, "QCoreApplication", SimpleNamespace(instance=lambda: object()))
        monkeypatch.setattr(h, "_settings_dialog_class", lambda: make_dialog)
        monkeypatch.setattr(s, "_display_owner_window", lambda manager: "display-window")   # so "owner None" is a clear
        monkeypatch.setattr(h, "AnimationManager", _Animations)
        monkeypatch.setattr(h, "_record_diagnostic_stage", lambda *a, **k: None)
        monkeypatch.setattr(h, "_retire_settings_service_leases", lambda eng, gen: rig.calls.append(("leases", gen)))
        # The real signature (``single_shot(delay_ms, func, *args, **kwargs)``): a shot with arguments queues them bound.
        monkeypatch.setattr(s.ThreadManager, "single_shot", staticmethod(
            lambda delay, cb, *args, **kwargs: rig.delays.append(delay) or rig.queue.append(
                partial(cb, *args, **kwargs) if args or kwargs else cb)))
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

    def bands(self):
        return [c[1] for c in self.calls if isinstance(c, tuple) and c[0] == "band"]

    def band_restored(self):
        """The last band edge returned the displays to the topmost band (and each lowering was released)."""
        bands = self.bands()
        return bool(bands) and bands[-1] is False

    def continued(self):
        return [c[1] for c in self.calls if isinstance(c, tuple) and c[0] == "continue"]


def _screensaver_engine():
    from engine.screensaver_engine import ScreensaverEngine
    return ScreensaverEngine


@pytest.fixture
def rig(monkeypatch):
    return _Rig(monkeypatch)


def _assert_fully_ended(rig, park):
    """Everything a session owns is gone. ``park`` is the exact list of park edges the test expects ([] = never parked)."""
    eng = rig.engine
    assert eng._settings_session is None            # `engine._settings_session = None`
    assert eng._settings_dialog_active is False     # `engine._settings_dialog_active = False`
    assert eng._active_settings_dialog is None
    assert rig.removed == 1                         # `session.stop_observing()`
    assert rig.owner_cleared()                      # `settings_owner.set_owner_window(None)`
    assert rig.band_restored()                      # `_release_session_windows`: the displays topmost again
    assert any(c[0] == "leases" for c in rig.calls if isinstance(c, tuple))   # `_retire_settings_service_leases(...)`
    assert any(c[0] == "cancel" for c in rig.calls if isinstance(c, tuple))   # `cancel_scheduled_single_shots(...)`
    assert rig.park == park


def _pump(qtbot, condition):
    def ready():
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        return condition()
    qtbot.waitUntil(ready, timeout=8000)


# --- open that fails -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("dashboard", [False, True], ids=["saver", "dashboard"])
@pytest.mark.parametrize("failure", [False, True], ids=["unchanged-close", "show-failure"])
def test_interactive_request_uses_the_same_session_and_keeps_display_owners(
        rig, monkeypatch, caplog, dashboard, failure):
    """Queued admission reaches the existing open/close/abandon owners for both products."""
    import core.build_profile
    import core.dashboard
    from core.windows import desktop_context

    monkeypatch.setattr(core.build_profile, "_DIAGNOSTIC_BUILD", False)
    monkeypatch.setattr(core.dashboard, "is_dashboard_build", lambda: dashboard)
    native_check = desktop_context.is_interactive_user_desktop
    monkeypatch.setattr(desktop_context, "is_interactive_user_desktop", lambda: native_check(
        SimpleNamespace(current_thread_desktop_name=lambda: "Default")))
    monkeypatch.setattr(h, "log_lifecycle_resource_snapshot", lambda *a, **kw: None)
    rig.engine._display_initialized = True
    manager = rig.engine.display_manager
    generation = manager._runtime_generation
    engine_generation = rig.engine._runtime_generation
    if failure:
        def boom(_dialog):
            raise RuntimeError("show failed")
        _HOOKS["show"] = boom

    h.request_settings_requested(rig.engine)
    assert rig.engine._settings_session is None and rig.dialog is None and not rig.stops
    assert len(rig.queue) == 1
    rig.drain()
    assert _Dialog.built == 1
    assert rig.engine._pending_settings_request_intent is None
    if failure:
        assert rig.dialog.closed == 1 and rig.dialog.deleted == 1
        assert any("Settings could not open" in r.getMessage() and r.exc_info for r in caplog.records)
    else:
        assert rig.engine._settings_session.state == s.OPEN
        rig.dialog.finished.emit(0)
        assert rig.engine._settings_session.state == s.CLOSING
        rig.drain()
        assert rig.collected == 1

    _assert_fully_ended(rig, [True, False])
    assert rig.engine.display_manager is manager
    assert manager._runtime_generation == generation
    assert rig.engine._runtime_generation == engine_generation
    assert rig.stops == [] and rig.continued() == []


def test_a_dialog_constructor_that_raises_leaves_nothing_behind(rig):
    def boom(_rig):
        raise RuntimeError("constructor failed")
    rig.dialog_hook = boom
    rig.open()
    _assert_fully_ended(rig, [True, False])  # parked before the build (the PAUSED fade runs first), then the abandon unpark
    assert _Animations.instances[0].cleaned == 1   # H: `_retire_animations(session)` in _abandon_open


def test_a_failure_after_the_park_unparks_and_closes_the_dialog(rig):
    def boom(_d):
        raise RuntimeError("show failed")
    _HOOKS["show"] = boom
    rig.open()
    _assert_fully_ended(rig, [True, False])         # parked once, then the abandon unpark
    assert rig.dialog.closed >= 1 and rig.dialog.deleted >= 1
    assert _Animations.instances[0].cleaned == 1


def test_a_dialog_that_finishes_while_opening_ends_the_session(rig):
    _HOOKS["show"] = lambda d: d.finished.emit(0)
    rig.open()
    # `if session.finished_early: raise` in _build_and_show (+ the finished_early flag in _on_dialog_finished)
    _assert_fully_ended(rig, [True, False])


def test_an_exit_during_opening_closes_the_dialog_instead_of_reviving_the_session(rig):
    _HOOKS["show"] = lambda d: s.abort_session(rig.engine)
    rig.open()
    # I: the `if session.state == ABORTED:` block in _build_and_show closes the dialog and returns
    assert rig.dialog.closed == 1 and rig.dialog.deleted == 1
    assert rig.engine._settings_session is None
    assert rig.park == [True]                       # an exit never unparks
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.engine._settings_session is None


def test_a_second_request_while_opening_opens_nothing(rig):
    seen = {}

    def second(_d):
        s.open_session(rig.engine)                   # re-entered while the first is OPENING and its dialog exists
        seen["built"] = _Dialog.built
    _HOOKS["show"] = second
    rig.open()
    # the early return on `engine._settings_session is not None` in open_session: without it a second dialog is built
    assert seen["built"] == 1 and _Dialog.built == 1
    assert rig.engine._settings_session.state == s.OPEN


def _admit_interactive_requests(rig, monkeypatch):
    """What ``request_settings_requested`` admits on: an interactive desktop, a product build, a running display."""
    import core.build_profile
    import core.dashboard
    from core.windows import desktop_context

    monkeypatch.setattr(core.build_profile, "_DIAGNOSTIC_BUILD", False)
    monkeypatch.setattr(core.dashboard, "is_dashboard_build", lambda: True)
    native_check = desktop_context.is_interactive_user_desktop
    monkeypatch.setattr(desktop_context, "is_interactive_user_desktop", lambda: native_check(
        SimpleNamespace(current_thread_desktop_name=lambda: "Default")))
    monkeypatch.setattr(h, "log_lifecycle_resource_snapshot", lambda *a, **kw: None)
    rig.engine._display_initialized = True


def test_a_request_while_closing_opens_settings_once_the_kept_close_completes(rig, monkeypatch):
    """6 Dec: a press during the close (its fade-out, renewal and collection, about a second) was dropped. It is kept now,
    the latest wins, and goes through the ordinary request path once when the kept close completes."""
    _admit_interactive_requests(rig, monkeypatch)
    rig.open()
    rig.dialog.finished.emit(0)
    assert rig.engine._settings_session.state == s.CLOSING
    s.open_session(rig.engine)
    h.request_settings_requested(rig.engine)
    assert _Dialog.built == 1 and rig.engine._settings_request_after_close == ""
    rig.drain()
    assert _Dialog.built == 2 and rig.engine._settings_session.state == s.OPEN
    assert rig.engine._settings_request_after_close is None


def test_a_request_kept_during_a_rebuilding_close_is_dropped_not_replayed_later(rig, monkeypatch):
    _admit_interactive_requests(rig, monkeypatch)
    rig.open()
    rig.observer(["display.mode"])                   # a runtime key: the close takes the rebuild route
    rig.dialog.finished.emit(0)
    h.request_settings_requested(rig.engine)
    assert rig.engine._settings_request_after_close == ""
    rig.drain()
    assert rig.stops and rig.engine._settings_request_after_close is None and _Dialog.built == 1


# --- close ---------------------------------------------------------------------------------------------------------

def test_close_without_a_runtime_key_unparks_once_and_keeps_the_runtime(rig):
    rig.open()
    session = rig.engine._settings_session
    assert session.state == s.OPEN and rig.park == [True]
    rig.observer(["ui.settings.geometry"])          # a ui-only write: no runtime consumer
    rig.dialog.finished.emit(0)
    assert session.state == s.CLOSING
    rig.drain()
    _assert_fully_ended(rig, [True, False])         # the pause owner's unpause in _after_dialog_destroyed
    assert rig.collected == 1 and rig.stops == []
    assert rig.engine._sources_changed_during_settings is False     # the keep path leaves the flag as legacy does
    assert _Animations.instances[0].cleaned == 1    # once: _finish_close retires it, nothing retires it twice


def test_the_displays_leave_the_topmost_band_before_settings_is_owned_and_return_at_the_close(rig):
    # R-279: lowered before the owner is registered (so Settings is owned in the normal band), held while open, and
    # back at the close's release, before the close's continuation runs.
    rig.open()
    held = rig.calls.index(("owner", "display-window"))
    assert rig.bands() == [True] and rig.calls.index(("band", True)) < held
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.bands() == [True, False]
    assert rig.calls.index(("band", False)) > rig.calls.index(("owner", None))


def test_close_with_a_runtime_key_takes_the_rebuild_route_and_does_not_unpark(rig):
    rig.open()
    rig.observer(["display.mode"])
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]     # `engine.stop(exit_app=False, reason="settings")`
    assert rig.park == [True]                                           # the rebuild replaces the displays; no unpark
    assert rig.engine._settings_session is None                         # `engine._settings_session = None` before the stop
    assert rig.removed == 1 and rig.owner_cleared()
    assert len(rig.continued()) == 1


def test_a_store_that_keeps_no_change_record_rebuilds(monkeypatch):
    rig = _Rig(monkeypatch, observes=False)
    rig.open()
    assert rig.engine._settings_session.observed is False
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]     # `reasons.append("<store keeps no change record>")`


def test_a_sources_change_deferred_during_the_session_rebuilds_and_is_handed_on(rig):
    rig.open()
    rig.observer(["sources.folders"])                         # the write the engine's source route defers (L3-c: the
    rig.engine._sources_changed_during_settings = True       # net key decides; this store cannot be read, so no plan)
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]
    (restart,) = rig.continued()
    assert restart.args[-1] is True and rig.engine._sources_changed_during_settings is True


def test_state_changed_outside_the_store_makes_the_close_rebuild(rig):
    rig.open()
    session_changes.note_runtime_state_changed_outside_store("visualizer preset catalogue replaced")
    rig.dialog.finished.emit(0)
    rig.drain()
    # D: `reasons.extend(outside_store_changes_since(session.outside_mark))` in decide_close
    assert rig.stops == [{"exit_app": False, "reason": "settings"}] and rig.park == [True]


def test_a_note_made_before_the_session_opened_does_not_count(rig):
    session_changes.note_runtime_state_changed_outside_store("before the session")
    rig.open()
    rig.dialog.finished.emit(0)
    rig.drain()
    # D: `session.outside_mark = outside_store_change_mark()` in _build_and_show
    assert rig.stops == [] and rig.park == [True, False]


def test_a_store_reload_during_the_session_makes_the_close_rebuild(rig):
    rig.open()
    rig.observer([session_changes.STORE_RELOADED])
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


def test_the_keep_path_retries_the_reveal_freeze_once_when_the_session_skipped_it(rig):
    rig.open()
    rig.engine._freeze_revealed_generation()
    assert rig.freezes == 0                          # an open session never freezes (the existing guard)
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.freezes == 1                          # F: the one freeze (the thaw and the skipped flag share it)
    assert rig.engine._reveal_freeze_skipped_for_session is False   # and it ran once: the flag is consumed


def test_a_kept_close_thaws_collects_after_the_retirements_and_freezes_once(rig):
    """The kept close is the gentle partial rebuild: the frozen generation thaws first, the one collection runs after the
    renewal's retirements (inside the unpark), and the freeze takes in the renewed owners, once, after the session, at
    the end of the exit's reveal (here no reveal is pending, so one GUI turn later; the reveal's own order is proven in
    tests/test_settings_exit_renewal.py)."""
    rig.open()                                       # the reveal froze before the session (never skipped)
    rig.stages.clear()
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.stops == [] and rig.park == [True, False]
    assert rig.stages == ["thaw", "snapshot", "renew", "collect", ("park", False), "finish", "freeze"]
    assert rig.freezes == 1                          # F: the freeze guarded by `thawed or _reveal_freeze_skipped_for_session`


def test_the_rebuild_path_does_not_retry_the_freeze(rig):
    rig.open()
    rig.observer(["display.mode"])
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.freezes == 0                          # the replacement generation freezes at its own reveal


# --- a real QObject dialog: the sealed destruction barrier ---------------------------------------------------------

def test_a_keep_close_over_a_sealed_barrier_decides_after_destruction_and_replays_a_monitor_change(rig, qtbot):
    rig.dialog_cls = _QDialog
    eng = rig.engine
    rig.open()
    session = eng._settings_session
    assert session.barrier is not None
    rig.dialog.finished.emit(0)
    rig.drain()                                      # _finish_close: close(), deleteLater, the barrier sealed
    assert session.state == s.CLOSING and eng._pending_runtime_destruction_barrier is session.barrier
    assert rig.removed == 0                          # B: still observing until the tree is destroyed
    # A: a monitor change while the close barrier is sealed (the session check runs before the barrier check)
    eng._current_image = None
    _screensaver_engine()._on_monitors_changed(eng, 3)
    assert eng._deferred_monitor_count == 3 and rig.stops == []
    seen = []
    eng._on_monitors_changed = lambda n: seen.append(n)
    _pump(qtbot, lambda: eng._settings_session is None)
    assert rig.park == [True, False] and rig.stops == [] and rig.collected == 1 and rig.removed == 1
    assert eng._pending_runtime_destruction_barrier is None
    rig.drain()
    assert seen == [3]                               # replayed once on the kept generation


def test_a_write_made_by_the_dialogs_second_close_event_is_in_the_decision(rig, qtbot):
    """B: `dialog.close()` in _finish_close can flush tabs and write; that write must reach the close decision."""
    rig.dialog_cls = _QDialog
    _HOOKS["close"] = lambda d: rig.observer(["display.mode"])
    eng = rig.engine
    rig.open()
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.removed == 0                          # `session.stop_observing()` moved out of _finish_close
    _pump(qtbot, lambda: bool(rig.stops))
    assert rig.stops == [{"exit_app": False, "reason": "settings"}] and rig.park == [True]
    assert eng._settings_session is None and rig.removed == 1


def test_a_source_change_landing_during_the_destruction_wait_rebuilds(rig, qtbot):
    """B: the decision reads `_sources_changed_during_settings` after the barrier, not when the dialog finished."""
    rig.dialog_cls = _QDialog
    eng = rig.engine
    rig.open()
    rig.dialog.finished.emit(0)
    rig.drain()
    rig.observer(["sources.folders"])                # the session still records until the decision (L3-c: the net key)
    eng._sources_changed_during_settings = True      # deferred by the still-active `_settings_dialog_active` gate
    _pump(qtbot, lambda: bool(rig.stops))
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]
    (restart,) = rig.continued()
    assert restart.args[-1] is True


# --- abort ---------------------------------------------------------------------------------------------------------

def test_abort_removes_the_observer_clears_the_owner_cancels_the_callbacks_and_retires_the_animations(rig):
    rig.open()
    generation = rig.engine._settings_session.dialog_generation
    rig.engine._deferred_monitor_count = 4
    s.abort_session(rig.engine)
    assert rig.engine._settings_session is None
    assert rig.removed == 1                          # `session.stop_observing()`
    assert rig.owner_cleared()                       # `settings_owner.set_owner_window(None)`
    assert ("cancel", generation) in rig.calls       # `cancel_scheduled_single_shots(session.dialog_generation)`
    assert ("leases", generation) in rig.calls
    assert _Animations.instances[0].cleaned == 1     # H: `_retire_animations(session)` in abort_session
    assert rig.engine._deferred_monitor_count is None
    rig.dialog.finished.emit(0)                      # a late `finished` after the abort does nothing
    rig.drain()
    assert rig.park == [True]


def test_a_deferred_monitor_change_is_dropped_when_the_close_rebuilds(rig):
    rig.open()
    rig.engine._deferred_monitor_count = 2
    rig.observer(["display.mode"])
    rig.dialog.finished.emit(0)
    rig.drain()
    assert rig.engine._deferred_monitor_count is None      # the rebuild reads the topology itself


# --- monitor deferral (A) ------------------------------------------------------------------------------------------

def test_a_monitor_change_is_deferred_in_every_session_state_even_behind_a_barrier(rig):
    eng = rig.engine
    eng._current_image = None
    eng._pending_runtime_destruction_barrier = object()              # the close barrier is sealed
    eng._settings_session = SimpleNamespace(state=s.CLOSING)
    _screensaver_engine()._on_monitors_changed(eng, 3)
    assert eng._deferred_monitor_count == 3 and rig.stops == []      # the session check before the barrier check


def test_a_monitor_change_during_a_session_is_deferred_and_replayed_once_after_a_kept_close(rig):
    rig.open()
    eng = rig.engine
    seen = []
    eng._on_monitors_changed = lambda n: seen.append(n)
    eng._current_image = None
    _screensaver_engine()._on_monitors_changed(eng, 3)
    assert rig.stops == [] and eng._deferred_monitor_count == 3
    rig.dialog.finished.emit(0)
    rig.drain()
    assert seen == [3] and eng._deferred_monitor_count is None       # `replay_deferred_monitor_change`
    assert rig.park == [True, False]


def test_a_close_ends_the_pause_through_the_owner_never_on_a_manager_it_does_not_hold(rig):
    rig.open()
    rig.engine.display_manager = SimpleNamespace(
        displays=[], _runtime_generation=9,
        apply_pause_state=paused_edges(lambda on: rig.park.append(("other", on))))
    rig.dialog.finished.emit(0)
    rig.drain()
    # Not the session's generation (the identity comparison in _after_dialog_destroyed): no renewal; the session's reason
    # ends at the owner, whose bound sink is the only one that hears it.
    assert ("other", False) not in rig.park and rig.park == [True, False]
    assert rig.engine.pause_owner.paused is False
    assert rig.engine._settings_session is None and rig.engine._settings_dialog_active is False


# --- the terminal exit (C) -----------------------------------------------------------------------------------------

def test_the_session_gives_its_dialog_the_engines_terminal_exit(rig):
    rig.open()
    hook = rig.dialog._session_exit_hook             # C: `dialog._session_exit_hook = partial(...)` in _build_and_show
    assert callable(hook)
    hook()
    assert rig.stops == []                           # not inside the closeEvent frame: one GUI turn later
    rig.drain()
    assert rig.stops == [{"reason": "settings_exit_without_sources"}]   # engine.stop(): exit_app defaults to True


def test_exit_without_sources_uses_the_session_hook_and_legacy_still_exits_the_process():
    from ui.settings_dialog import SettingsDialog

    calls = []
    dialog = SimpleNamespace(_session_exit_hook=lambda: calls.append("hook"))
    SettingsDialog._on_exit_without_sources(dialog)       # C: the `if callable(session_exit)` branch in settings_dialog
    assert calls == ["hook"]
    with pytest.raises(SystemExit):
        SettingsDialog._on_exit_without_sources(SimpleNamespace())      # no session: today's behaviour, unchanged
