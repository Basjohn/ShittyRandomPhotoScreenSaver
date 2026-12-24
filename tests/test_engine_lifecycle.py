"""
Test engine lifecycle state transitions.

This test module verifies the EngineState enum and state transitions
that were introduced to fix the RSS reload bug where async RSS loading
would abort after settings changes.

Key scenarios tested:
1. State transitions follow valid paths
2. _shutting_down property returns correct values for each state
3. Settings changes use REINITIALIZING (not STOPPING)
4. Async RSS loading continues during REINITIALIZING
5. Actual shutdown properly aborts async tasks
"""
import logging
import time
import warnings
import weakref

import pytest
import threading
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication, QDialog
from shiboken6 import Shiboken

# Import the engine and state enum
from engine.screensaver_engine import ScreensaverEngine, EngineState


def test_settings_handler_cleans_dialog_animation_manager_before_runtime_restart(monkeypatch):
    from engine import engine_handlers

    app = QApplication.instance() or QApplication([])
    events = []

    class _Animations:
        def __init__(self, resource_manager=None, owner="<unknown>"):
            events.append(("animations_init", resource_manager, owner))

        def cleanup(self):
            events.append(("animations_cleanup", None))

    class _Dialog:
        def __init__(self, _settings, _animations, **_kwargs):
            events.append(("dialog_init", None))

        def exec(self):
            events.append(("dialog_exec", None))
            return 0

        def deleteLater(self):
            events.append(("dialog_delete", None))

    class _DisplayManager:
        displays = []

        def cleanup(self):
            events.append(("display_cleanup", None))

    class _Engine:
        def __init__(self):
            self.display_manager = _DisplayManager()
            self.settings_manager = object()
            self.resource_manager = object()
            self._display_initialized = True

        def stop(self, exit_app=False, *, reason=None):
            events.append(("engine_stop", exit_app))
            self.display_manager.cleanup()
            self.display_manager = None

        def _arm_replacement_watchdog(self, label):
            events.append(("watchdog_arm", label))

        def _initialize_display(self):
            events.append(("initialize_display", None))
            return True

        def _setup_rotation_timer(self):
            events.append(("setup_rotation_timer", None))

        def start(self, *, show_first_image=True):
            events.append(("engine_start", None))
            return True

    from engine import settings_session

    # The stop-and-restart route (a display not yet initialized); the session route every running saver takes has its
    # own tests (tests/test_settings_session_l1.py).
    monkeypatch.setattr(settings_session, "use_session_route", lambda _engine: False)
    monkeypatch.setattr(engine_handlers, "AnimationManager", _Animations)
    monkeypatch.setattr(engine_handlers, "_settings_dialog_class", lambda: _Dialog)
    monkeypatch.setattr(
        engine_handlers,
        "log_lifecycle_resource_snapshot",
        lambda _engine, *, event, stage: events.append(("snapshot", event, stage)),
    )
    monkeypatch.setattr(
        engine_handlers,
        "suppress_runtime_pointer_input",
        lambda *_args, **_kwargs: events.append(("suppress_pointer", None)),
    )

    from engine.pause_owner import PauseOwner

    engine = _Engine()
    engine.pause_owner = PauseOwner()
    engine.pause_owner.set_reason("user", True)
    engine.pause_owner.set_display_power(False, generation=3)
    start = engine.start
    engine.start = lambda **kwargs: events.append(("paused_at_start", engine.pause_owner.paused)) or start(**kwargs)
    engine_handlers.on_settings_requested(engine)

    # O1: Settings takes an earlier pause over on this route too; the rebuild is not born paused, and stays dark.
    assert ("paused_at_start", False) in events and engine.pause_owner.state.display_power_on is False
    assert ("animations_cleanup", None) in events
    assert events.index(("animations_cleanup", None)) < events.index(("initialize_display", None))
    assert ("dialog_delete", None) in events
    assert events.index(("snapshot", "settings", "before_stop")) < events.index(("engine_stop", False))
    assert events.index(("engine_stop", False)) < events.index(("snapshot", "settings", "after_stop"))
    assert events.index(("display_cleanup", None)) < events.index(("dialog_init", None))
    assert events.index(("display_cleanup", None)) < events.index(("snapshot", "settings", "after_display_cleanup"))
    assert events.index(("engine_start", None)) < events.index(("snapshot", "settings", "after_restart"))
    assert app is not None


@pytest.mark.qt
def test_settings_handler_observes_delete_on_close_before_exec_and_never_retouches_wrapper(
    monkeypatch,
    qt_app,
    qtbot,
    caplog,
):
    from engine import engine_handlers, runtime_destruction

    events = []
    replacements = []
    object_refs = {}
    barriers = []

    class _TrackingBarrier(runtime_destruction.RuntimeDestructionBarrier):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            barriers.append(self)

        def watch_qobject(self, obj, *, label=None):
            events.append(("watch", label or type(obj).__name__))
            super().watch_qobject(obj, label=label)

        def _on_qobject_destroyed(self, token, *_args):
            events.append(("destroyed", self._qobject_labels.get(token, "unknown")))
            super()._on_qobject_destroyed(token, *_args)

    class _Animations(QObject):
        def __init__(self, resource_manager=None, owner="<unknown>", runtime_generation=None):
            super().__init__()
            self._timer = QTimer(self)
            object_refs["animations"] = weakref.ref(self)

        def cleanup(self):
            events.append(("animations_cleanup", None))
            self._timer.stop()
            self.deleteLater()

    class _Dialog(QDialog):
        def __init__(self, _settings, _animations, **_kwargs):
            super().__init__()
            object_refs["dialog"] = weakref.ref(self)

        def exec(self):
            events.append(("dialog_exec", None))
            QTimer.singleShot(0, self.accept)
            result = super().exec()
            events.append(("dialog_exec_return", Shiboken.isValid(self)))
            return result

    class _Engine:
        _runtime_generation = 7
        _terminal_shutdown_requested = False
        _pending_runtime_destruction_barrier = None
        _settings_dialog_active = True
        _sources_changed_during_settings = False
        _active_settings_dialog = None
        settings_manager = object()
        resource_manager = SimpleNamespace(
            get_resources_by_runtime_generation=lambda _generation: (),
        )
        thread_manager = SimpleNamespace(
            get_lifecycle_ownership_snapshot=lambda: {},
        )

    engine = _Engine()
    monkeypatch.setattr(engine_handlers, "AnimationManager", _Animations)
    monkeypatch.setattr(engine_handlers, "_settings_dialog_class", lambda: _Dialog)
    monkeypatch.setattr(
        runtime_destruction,
        "RuntimeDestructionBarrier",
        _TrackingBarrier,
    )
    monkeypatch.setattr(
        engine_handlers,
        "_restart_after_settings_dialog_destroyed",
        lambda *_args, **_kwargs: replacements.append("replacement"),
    )
    monkeypatch.setattr(
        engine_handlers.ThreadManager,
        "cancel_scheduled_single_shots",
        staticmethod(lambda _generation: None),
    )
    caplog.set_level(logging.DEBUG)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        engine_handlers._open_settings_after_runtime_destroyed(
            engine,
            time.perf_counter(),
        )
        qtbot.waitUntil(lambda: replacements == ["replacement"], timeout=2000)
        qtbot.waitUntil(
            lambda: object_refs["dialog"]() is None
            and object_refs["animations"]() is None,
            timeout=2000,
        )

    assert events.index(("watch", "SettingsDialog")) < events.index(("dialog_exec", None))
    assert events.index(("destroyed", "SettingsDialog")) < events.index(
        ("dialog_exec_return", False)
    )
    assert ("dialog_exec_return", False) in events
    assert ("watch", "SettingsAnimationManager") in events
    assert ("watch", "SettingsAnimationTimer") in events
    assert len(barriers) == 1
    assert barriers[0].is_complete is True
    assert engine._active_settings_dialog is None
    assert engine._pending_runtime_destruction_barrier is None
    assert not any("Internal C++ object" in str(item.message) for item in caught)
    assert not any(
        "Internal C++ object" in record.getMessage()
        or (
            record.exc_info
            and "Internal C++ object" in str(record.exc_info[1])
        )
        for record in caplog.records
    )


@pytest.mark.qt
def test_settings_handler_terminal_close_cancels_barrier_without_replacement(
    monkeypatch,
    qt_app,
    qtbot,
):
    from engine import engine_handlers

    replacements = []
    object_refs = {}

    class _Animations(QObject):
        def __init__(self, resource_manager=None, owner="<unknown>", runtime_generation=None):
            super().__init__()
            self._timer = QTimer(self)
            object_refs["animations"] = weakref.ref(self)

        def cleanup(self):
            self.deleteLater()

    class _Dialog(QDialog):
        def __init__(self, _settings, _animations, **_kwargs):
            super().__init__()
            object_refs["dialog"] = weakref.ref(self)

        def exec(self):
            engine._terminal_shutdown_requested = True
            QTimer.singleShot(0, self.accept)
            return super().exec()

    engine = SimpleNamespace(
        _runtime_generation=8,
        _terminal_shutdown_requested=False,
        _pending_runtime_destruction_barrier=None,
        _settings_dialog_active=True,
        _sources_changed_during_settings=False,
        _active_settings_dialog=None,
        settings_manager=object(),
        resource_manager=SimpleNamespace(
            get_resources_by_runtime_generation=lambda _generation: (),
        ),
        thread_manager=SimpleNamespace(
            get_lifecycle_ownership_snapshot=lambda: {},
        ),
    )
    monkeypatch.setattr(engine_handlers, "AnimationManager", _Animations)
    monkeypatch.setattr(engine_handlers, "_settings_dialog_class", lambda: _Dialog)
    monkeypatch.setattr(
        engine_handlers,
        "_restart_after_settings_dialog_destroyed",
        lambda *_args, **_kwargs: replacements.append("replacement"),
    )
    monkeypatch.setattr(
        engine_handlers.ThreadManager,
        "cancel_scheduled_single_shots",
        staticmethod(lambda _generation: None),
    )

    engine_handlers._open_settings_after_runtime_destroyed(
        engine,
        time.perf_counter(),
    )
    qtbot.waitUntil(
        lambda: object_refs["dialog"]() is None
        and object_refs["animations"]() is None,
        timeout=2000,
    )

    assert replacements == []
    assert engine._active_settings_dialog is None
    assert engine._settings_dialog_active is False
    assert engine._pending_runtime_destruction_barrier is None


def test_custom_edit_reload_returns_then_admits_exactly_one_replacement(
    monkeypatch,
    qt_app,
):
    from engine import engine_handlers

    events = []
    scheduled = []

    class _DisplayManager:
        _runtime_generation = 7

        def cleanup(self):
            events.append(("display_cleanup", None))

    class _Settings:
        def load(self):
            events.append(("settings_load", None))

    class _Engine:
        def __init__(self):
            self.display_manager = _DisplayManager()
            self.settings_manager = _Settings()
            self._display_initialized = True
            self._runtime_generation = 7
            self._pending_custom_layout_reload_intent = None
            self._pending_runtime_destruction_barrier = None
            self._settings_dialog_active = False
            self._terminal_shutdown_requested = False

        def stop(self, exit_app=False, *, reason=None):
            events.append(("engine_stop", exit_app))
            self.display_manager.cleanup()
            self.display_manager = None

        def _arm_replacement_watchdog(self, label):
            events.append(("watchdog_arm", label))

        def _initialize_display(self):
            events.append(("initialize_display", None))
            return True

        def _setup_rotation_timer(self):
            events.append(("setup_rotation_timer", None))

        def start(self, *, show_first_image=True):
            events.append(("engine_start", None))
            return True

    monkeypatch.setattr(
        engine_handlers,
        "log_lifecycle_resource_snapshot",
        lambda _engine, *, event, stage: events.append(("snapshot", event, stage)),
    )
    monkeypatch.setattr(
        engine_handlers,
        "suppress_runtime_pointer_input",
        lambda *_args, **_kwargs: events.append(("suppress_pointer", None)),
    )
    monkeypatch.setattr(
        engine_handlers.ThreadManager,
        "single_shot",
        staticmethod(lambda delay_ms, callback: scheduled.append((delay_ms, callback))),
    )

    engine = _Engine()
    manager = engine.display_manager
    engine_handlers.on_custom_layout_reload_requested(
        engine,
        "save_continue",
        7,
        id(manager),
    )

    assert events == []
    assert len(scheduled) == 1
    delay_ms, callback = scheduled[0]
    assert delay_ms == 0
    assert callback.func is engine_handlers._admit_custom_layout_reload
    assert callback.args[0] is engine
    assert isinstance(callback.args[1], engine_handlers.CustomLayoutReloadIntent)
    assert manager not in callback.args

    callback()
    callback()

    assert events.index(("snapshot", "custom_edit", "before_stop")) < events.index(("engine_stop", False))
    assert events.index(("engine_stop", False)) < events.index(("snapshot", "custom_edit", "after_stop"))
    assert events.index(("display_cleanup", None)) < events.index(("snapshot", "custom_edit", "after_display_cleanup"))
    assert events.index(("engine_start", None)) < events.index(("snapshot", "custom_edit", "after_restart"))
    assert events.count(("initialize_display", None)) == 1
    assert events.count(("engine_start", None)) == 1
    assert engine._pending_custom_layout_reload_intent is None


def test_custom_layout_reload_coalesces_duplicates_and_rejects_stale_owner(monkeypatch):
    from engine import engine_handlers

    scheduled = []
    stop_calls = []
    manager = SimpleNamespace(_runtime_generation=11)
    engine = SimpleNamespace(
        display_manager=manager,
        _runtime_generation=11,
        _display_initialized=True,
        _pending_custom_layout_reload_intent=None,
        _pending_runtime_destruction_barrier=None,
        _settings_dialog_active=False,
        _terminal_shutdown_requested=False,
        stop=lambda *args, **kwargs: stop_calls.append((args, kwargs)),
    )
    monkeypatch.setattr(
        engine_handlers.ThreadManager,
        "single_shot",
        staticmethod(lambda delay_ms, callback: scheduled.append((delay_ms, callback))),
    )

    engine_handlers.on_custom_layout_reload_requested(
        engine,
        "save_continue",
        10,
        id(manager),
    )
    assert scheduled == []

    engine_handlers.on_custom_layout_reload_requested(
        engine,
        "save_continue",
        11,
        id(manager),
    )
    engine_handlers.on_custom_layout_reload_requested(
        engine,
        "save_continue",
        11,
        id(manager),
    )
    assert len(scheduled) == 1

    engine.display_manager = SimpleNamespace(_runtime_generation=11)
    scheduled[0][1]()
    assert stop_calls == []
    assert engine._pending_custom_layout_reload_intent is None


def test_custom_layout_reload_is_rejected_while_settings_owns_recreation():
    from engine import engine_handlers

    stop_calls = []
    engine = SimpleNamespace(
        _settings_dialog_active=True,
        _pending_runtime_destruction_barrier=None,
        _display_initialized=False,
        display_manager=None,
        stop=lambda *args, **kwargs: stop_calls.append((args, kwargs)),
    )

    engine_handlers.on_custom_layout_reload_requested(engine)

    assert stop_calls == []


def test_settings_teardown_failure_exits_cleanly_without_opening_dialog(monkeypatch):
    from engine import engine_handlers
    from engine import runtime_destruction
    from engine.application_kernel import ApplicationKernel

    events = []
    # The exit waits for live Quick display windows (exit_application_after_quick_release): this engine has none, so
    # the process's own (another test's) must not defer it past this test, where the real exit(1) would fire later.
    monkeypatch.setattr(runtime_destruction, "_live_quick_display_windows", lambda: [])

    engine = SimpleNamespace(
        kernel=ApplicationKernel(),
        display_manager=SimpleNamespace(displays=[]),
        _settings_dialog_active=False,
        _sources_changed_during_settings=False,
        stop=lambda exit_app=False, reason=None: (_ for _ in ()).throw(RuntimeError("GL deletion failed")),
    )
    monkeypatch.setattr(
        engine_handlers.QCoreApplication,
        "exit",
        staticmethod(lambda code: events.append(("exit", int(code)))),
    )
    monkeypatch.setattr(
        engine_handlers,
        "_settings_dialog_class",
        lambda: (_ for _ in ()).throw(AssertionError("settings dialog must not resolve")),
    )

    engine_handlers.on_settings_requested(engine)

    # The retired multi_monitor_coordinator's set_settings_dialog_active toggling
    # was rehomed onto engine._settings_dialog_active. The live contract is that a
    # teardown failure exits cleanly (code 1) without ever opening the dialog and
    # leaves the flag cleared.
    assert engine._settings_dialog_active is False
    assert events == [("exit", 1)]


def test_terminal_stop_from_stopped_state_is_not_ignored(monkeypatch):
    from engine.screensaver_engine import EngineState
    from engine import engine_lifecycle

    engine = ScreensaverEngine()
    engine._state = EngineState.STOPPED
    exits = []
    import engine.runtime_destruction as runtime_destruction

    monkeypatch.setattr(
        runtime_destruction,
        "request_application_quit",
        lambda reason: exits.append("quit"),
    )

    engine.stop(exit_app=True)

    assert engine._get_state() is EngineState.SHUTTING_DOWN
    assert engine._terminal_shutdown_requested is True
    assert exits == ["quit"]


def test_display_initialization_rejects_pending_destruction_barrier():
    engine = ScreensaverEngine()
    engine._pending_runtime_destruction_barrier = SimpleNamespace(
        is_complete=False
    )

    assert engine._initialize_display() is False

def test_sources_changed_during_settings_is_deferred(monkeypatch):
    from engine import engine_handlers

    events = []

    class _Engine:
        def __init__(self):
            self._settings_dialog_active = True
            self._sources_changed_during_settings = False
            self._image_cache = object()
            self._prefetcher = object()
            self.folder_sources = ["old"]
            self.rss_coordinator = SimpleNamespace(request_stop=lambda: None, is_stopped=False)

        def _is_state(self, *states):
            return False

        @property
        def _running(self):
            return False

        def _transition_state(self, _state):
            events.append(("transition", _state))

        def _initialize_sources(self):
            events.append(("initialize_sources", None))
            return True

        def _build_image_queue(self):
            events.append(("build_queue", None))
            return True

    engine = _Engine()

    engine_handlers.on_sources_changed(engine)

    assert engine._sources_changed_during_settings is True
    assert engine.folder_sources == ["old"]
    assert events == []


def test_sources_changed_invalidates_prefetch_before_clearing_cache():
    from engine import engine_handlers

    events = []

    class _Engine:
        _settings_dialog_active = False
        _sources_changed_during_settings = False
        _running = False
        folder_sources = ["old"]
        rss_coordinator = SimpleNamespace(request_stop=lambda: None, is_stopped=False)
        _prefetcher = SimpleNamespace(
            clear_inflight=lambda: events.append("prefetch_invalidated")
        )
        _image_cache = SimpleNamespace(
            clear=lambda: events.append("cache_cleared")
        )

        @staticmethod
        def _is_state(*_states):
            return False

        @staticmethod
        def _initialize_sources():
            return False

    engine = _Engine()

    engine_handlers.on_sources_changed(engine)

    assert events == ["prefetch_invalidated", "cache_cleared"]


class TestEngineState:
    """Test EngineState enum and state properties."""
    
    def test_engine_state_enum_values(self):
        """Verify all expected states exist."""
        expected_states = [
            'UNINITIALIZED',
            'INITIALIZING', 
            'STOPPED',
            'STARTING',
            'RUNNING',
            'STOPPING',
            'REINITIALIZING',
            'SHUTTING_DOWN',
        ]
        actual_states = [s.name for s in EngineState]
        for expected in expected_states:
            assert expected in actual_states, f"Missing state: {expected}"
    
    def test_initial_state_is_uninitialized(self):
        """Engine should start in UNINITIALIZED state."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            assert engine._get_state() == EngineState.UNINITIALIZED
    
    def test_running_property_false_when_not_running(self):
        """_running property should be False when not in RUNNING state."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            # Initial state
            assert engine._running == False
            
            # Manually set various non-running states
            engine._state = EngineState.STOPPED
            assert engine._running == False
            
            engine._state = EngineState.STOPPING
            assert engine._running == False
            
            engine._state = EngineState.SHUTTING_DOWN
            assert engine._running == False
    
    def test_running_property_true_when_running(self):
        """_running property should be True only in RUNNING state."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            assert engine._running == True
    
    def test_initialized_property(self):
        """_initialized property should reflect initialization state."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            
            # Not initialized in UNINITIALIZED
            engine._state = EngineState.UNINITIALIZED
            assert engine._initialized == False
            
            # Not initialized during INITIALIZING
            engine._state = EngineState.INITIALIZING
            assert engine._initialized == False
            
            # Initialized after STOPPED
            engine._state = EngineState.STOPPED
            assert engine._initialized == True
            
            # Initialized in RUNNING
            engine._state = EngineState.RUNNING
            assert engine._initialized == True

    def test_initialize_defers_scaled_prefetch_until_authoritative_first_frames(self, monkeypatch):
        """Do not compete with first-image decode/presentation at startup."""
        engine = ScreensaverEngine()
        calls = []

        monkeypatch.setattr(engine, "_initialize_core_systems", lambda: True)
        monkeypatch.setattr(engine, "_load_settings", lambda: True)
        # This focused test bypasses SettingsManager construction. Admit one
        # test-owned display selection at the newly separated resolution seam;
        # otherwise the mock leaves a None settings manager and can never test
        # the intended startup prefetch ordering.
        monkeypatch.setattr("core.settings.display_selection.resolve_monitor_numbers",
                            lambda manager: frozenset({1}))
        monkeypatch.setattr(engine, "_initialize_sources", lambda: True)
        monkeypatch.setattr(engine, "_build_image_queue", lambda: True)
        monkeypatch.setattr(engine, "_initialize_cache_prefetcher", lambda: calls.append("cache") or None)
        monkeypatch.setattr(engine, "_initialize_display", lambda: calls.append("display") or True)
        monkeypatch.setattr(engine, "_schedule_prefetch", lambda: calls.append("prefetch"))
        monkeypatch.setattr(engine, "_setup_rotation_timer", lambda: None)
        monkeypatch.setattr(engine, "_subscribe_to_events", lambda: None)
        monkeypatch.setattr(engine, "_start_rss_background_refresh_if_needed", lambda: None)
        monkeypatch.setattr(engine, "_start_workers", lambda: None)

        assert engine.initialize() is True
        assert calls == ["cache", "display"]


class TestShuttingDownProperty:
    """Test the critical _shutting_down property that controls async task abortion."""
    
    def test_shutting_down_false_in_running(self):
        """_shutting_down should be False when RUNNING."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            assert engine._shutting_down == False
    
    def test_shutting_down_false_in_reinitializing(self):
        """CRITICAL: _shutting_down should be False when REINITIALIZING.
        
        This is the key fix for the RSS reload bug. When settings change,
        the engine enters REINITIALIZING state, and async RSS loading
        should continue (not abort).
        """
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.REINITIALIZING
            assert engine._shutting_down == False, \
                "REINITIALIZING should NOT trigger _shutting_down - this was the RSS bug!"
    
    def test_shutting_down_true_in_stopping(self):
        """_shutting_down should be True when STOPPING."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.STOPPING
            assert engine._shutting_down == True
    
    def test_shutting_down_true_in_shutting_down(self):
        """_shutting_down should be True when SHUTTING_DOWN."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.SHUTTING_DOWN
            assert engine._shutting_down == True
    
    def test_shutting_down_false_in_other_states(self):
        """_shutting_down should be False in non-shutdown states."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            
            non_shutdown_states = [
                EngineState.UNINITIALIZED,
                EngineState.INITIALIZING,
                EngineState.STOPPED,
                EngineState.STARTING,
                EngineState.RUNNING,
                EngineState.REINITIALIZING,
            ]
            
            for state in non_shutdown_states:
                engine._state = state
                assert engine._shutting_down == False, \
                    f"_shutting_down should be False in {state.name}"


class TestStateTransitions:
    """Test state transition validation and logging."""
    
    def test_transition_state_success(self):
        """Valid state transitions should succeed."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            
            # UNINITIALIZED -> INITIALIZING
            result = engine._transition_state(
                EngineState.INITIALIZING,
                expected_from=[EngineState.UNINITIALIZED]
            )
            assert result == True
            assert engine._get_state() == EngineState.INITIALIZING
    
    def test_transition_state_invalid_source(self):
        """Invalid source state should fail transition."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            
            # Try to transition from RUNNING to INITIALIZING (invalid)
            result = engine._transition_state(
                EngineState.INITIALIZING,
                expected_from=[EngineState.UNINITIALIZED]
            )
            assert result == False
            assert engine._get_state() == EngineState.RUNNING  # State unchanged
    
    def test_transition_from_shutting_down_blocked(self):
        """Cannot transition out of SHUTTING_DOWN (terminal state)."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.SHUTTING_DOWN
            
            # Try to transition to STOPPED
            result = engine._transition_state(EngineState.STOPPED)
            assert result == False
            assert engine._get_state() == EngineState.SHUTTING_DOWN
    
    def test_transition_without_expected_from(self):
        """Transition without expected_from should always succeed (except from terminal)."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            
            result = engine._transition_state(EngineState.STOPPING)
            assert result == True
            assert engine._get_state() == EngineState.STOPPING
    
    def test_is_state_check(self):
        """_is_state should correctly check multiple states."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            
            assert engine._is_state(EngineState.RUNNING) == True
            assert engine._is_state(EngineState.STOPPED) == False
            assert engine._is_state(EngineState.RUNNING, EngineState.STOPPED) == True
            assert engine._is_state(EngineState.STOPPED, EngineState.STARTING) == False


class TestStateTransitionThreadSafety:
    """Test thread safety of state transitions."""
    
    def test_concurrent_state_reads(self):
        """Multiple threads should safely read state."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            
            results = []
            errors = []
            
            def read_state():
                try:
                    for _ in range(100):
                        state = engine._get_state()
                        results.append(state)
                except Exception as e:
                    errors.append(e)
            
            threads = [threading.Thread(target=read_state) for _ in range(5)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            
            assert len(errors) == 0, f"Errors during concurrent reads: {errors}"
            assert len(results) == 500
    
    def test_concurrent_state_transitions(self):
        """State transitions should be atomic."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            
            transition_count = [0]
            errors = []
            
            def toggle_state():
                try:
                    for _ in range(50):
                        # Try to transition - may fail if another thread changed state
                        if engine._is_state(EngineState.RUNNING):
                            engine._transition_state(EngineState.REINITIALIZING)
                        elif engine._is_state(EngineState.REINITIALIZING):
                            engine._transition_state(EngineState.RUNNING)
                        transition_count[0] += 1
                except Exception as e:
                    errors.append(e)
            
            threads = [threading.Thread(target=toggle_state) for _ in range(3)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            
            assert len(errors) == 0, f"Errors during concurrent transitions: {errors}"
            # State should be one of the valid states
            assert engine._get_state() in (EngineState.RUNNING, EngineState.REINITIALIZING)


class TestRSSReloadBugScenario:
    """Test the specific scenario that caused the RSS reload bug."""
    
    def test_settings_change_does_not_abort_rss(self):
        """Simulates the bug scenario: settings change should not abort RSS loading.
        
        Bug scenario:
        1. Engine is RUNNING
        2. User opens settings, changes sources
        3. _on_sources_changed() is called
        4. Async RSS loading checks _shutting_down
        5. BUG: _shutting_down was True, aborting RSS loading
        6. FIX: _shutting_down should be False during REINITIALIZING
        """
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            
            # Simulate what _on_sources_changed does
            was_running = engine._running
            assert was_running == True
            
            # Transition to REINITIALIZING
            engine._transition_state(EngineState.REINITIALIZING)
            
            # CRITICAL CHECK: _shutting_down should be False
            assert engine._shutting_down == False, \
                "RSS loading would abort here in the buggy version!"
            
            # Simulate async RSS task checking shutdown
            def should_continue():
                return not engine._shutting_down
            
            assert should_continue() == True, \
                "Async RSS task should continue during REINITIALIZING"
            
            # Restore to RUNNING
            engine._transition_state(EngineState.RUNNING)
            assert engine._running == True
    
    def test_actual_shutdown_aborts_rss(self):
        """Actual shutdown should abort RSS loading."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            
            # Transition to SHUTTING_DOWN (actual exit)
            engine._transition_state(EngineState.SHUTTING_DOWN)
            
            # _shutting_down should be True
            assert engine._shutting_down == True
            
            # Async RSS task should abort
            def should_continue():
                return not engine._shutting_down
            
            assert should_continue() == False, \
                "Async RSS task should abort during SHUTTING_DOWN"


class TestGetStats:
    """Test engine statistics include state information."""
    
    def test_get_stats_includes_state(self):
        """get_stats should include current state."""
        with patch('engine.screensaver_engine.logger'):
            engine = ScreensaverEngine()
            engine._state = EngineState.RUNNING
            
            stats = engine.get_stats()
            
            assert 'state' in stats
            assert stats['state'] == 'RUNNING'
            assert 'running' in stats
            assert stats['running'] == True
            assert 'shutting_down' in stats
            assert stats['shutting_down'] == False


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
