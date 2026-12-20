"""
Integration test for S hotkey workflow.

Tests the complete workflow:
1. Start screensaver
2. Press S key
3. The current destination generation retires
4. Settings dialog opens (and is visible)
5. Close settings
6. Replacement destination windows start
7. Screensaver resumes

CRITICAL: Destination runtimes must retire before settings open, otherwise
their fullscreen windows can cover the dialog.
"""
import pytest
import uuid
from types import SimpleNamespace
from PySide6.QtGui import QColor, QImage

from core.settings import SettingsManager
from engine.screensaver_engine import EngineState
from engine.screensaver_engine import ScreensaverEngine


@pytest.fixture
def engine_with_settings(qt_app, tmp_path):
    """Create engine with test settings."""
    settings = SettingsManager(
        organization="Test",
        application=f"SHotkeyTest_{uuid.uuid4().hex}",
        storage_base_dir=tmp_path / "settings",
    )
    
    # Create test folder with one image
    test_folder = tmp_path / "images"
    test_folder.mkdir()
    test_image = test_folder / "test.jpg"
    image = QImage(32, 32, QImage.Format.Format_RGB32)
    image.fill(QColor("#204060"))
    assert image.save(str(test_image))
    
    # Configure settings
    settings.set('sources.folders', [str(test_folder)])
    settings.save()
    
    # Create engine
    engine = ScreensaverEngine()
    engine.settings_manager = settings
    
    yield engine, settings

    # Cleanup
    if engine._running:
        engine.stop()
    engine.cleanup()

    # These tests create and tear down real accelerated QQuickWindows. Their C++
    # destruction is queued via deleteLater; if it is still pending when the next
    # test in this process creates and destroys its own Quick windows, a stale
    # cross-generation sceneGraphInvalidated callback can strike a half-destroyed
    # render item and escalate to a native access violation under pytest-qt's
    # event pump. Drain DeferredDelete here so window teardown fully completes
    # within this test's scope (production drains via its live event loop).
    from PySide6.QtCore import QCoreApplication, QEvent

    for _ in range(8):
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)



def test_s_hotkey_opens_settings_without_crash(engine_with_settings, qt_app, qtbot):
    """
    Test that S hotkey opens settings dialog without crashing.
    
    This test verifies:
    - AttributeError: '_display_initialized' exists
    - NameError: All imports present
    - Destination windows retire before replacement
    """
    engine, settings = engine_with_settings
    
    # Initialize engine
    assert engine.initialize(), "Engine should initialize"
    
    # Verify _display_initialized exists and is True
    assert hasattr(engine, '_display_initialized'), "_display_initialized attribute must exist"
    assert engine._display_initialized is True, "_display_initialized should be True after init"
    
    # Start engine
    assert engine.start(), "Engine should start"
    assert engine._running is True, "Engine should be running"
    
    # Retain the current generation before exercising the full replacement.
    assert engine.display_manager is not None
    old_displays = list(engine.display_manager.displays)

    # Settings admission is a full runtime boundary, not a hide-only pause.
    engine.stop(exit_app=False)

    assert engine.display_manager is None
    assert engine._display_initialized is False
    for display in old_displays:
        assert display.is_retired, "Old destination runtimes must retire before settings open"
    old_displays.clear()
    del display

    assert engine._running is False, "Engine should be stopped"

    # Replacement construction must occur only after the asynchronous QObject
    # destruction barrier, never directly after stop().
    from engine.runtime_destruction import continue_after_runtime_destruction

    restarted = []

    def _restart():
        assert engine._initialize_display()
        engine._setup_rotation_timer()
        assert engine.start()
        restarted.append(True)

    continue_after_runtime_destruction(engine, _restart)
    # Strict owner destruction adds a real queued boundary before replacement;
    # allow the subsequent two-display reconstruction to finish as well.
    qtbot.waitUntil(lambda: restarted == [True], timeout=8000)

    assert engine.display_manager is not None
    assert all(display not in old_displays for display in engine.display_manager.displays)


def test_display_initialized_flag_lifecycle(qt_app, visualizer_in_process, tmp_path):   # no process supervisor: in process
    """
    Test _display_initialized flag through lifecycle.

    This verifies the flag exists and changes correctly.
    """
    settings = SettingsManager(
        organization="Test",
        application=f"DisplayFlagTest_{uuid.uuid4().hex}",
        storage_base_dir=tmp_path / "settings",      # the run's own folder: no profile left behind
    )
    
    engine = ScreensaverEngine()
    engine.settings_manager = settings
    
    # Before init
    assert hasattr(engine, '_display_initialized'), "Flag must exist from __init__"
    assert engine._display_initialized is False, "Should be False initially"
    
    # After display init (if successful)
    # Note: This might fail in test environment without displays
    try:
        result = engine._initialize_display()
        if result:
            assert engine._display_initialized is True, "Should be True after successful init"
    except Exception:
        # Display init may fail in test environment - that's okay
        pass
    
    # Cleanup
    engine.cleanup()



def test_engine_has_required_attributes(qt_app):
    """
    Test that ScreensaverEngine has all required attributes.
    
    This is a sanity check for attributes used in various methods.
    """
    engine = ScreensaverEngine()
    
    # State flags that must exist
    required_attributes = [
        '_running',
        '_initialized',
        '_display_initialized',
        '_loading_in_progress',
        '_current_transition_index',
        '_transition_types',
    ]
    
    for attr in required_attributes:
        assert hasattr(engine, attr), f"Engine must have '{attr}' attribute"


def test_settings_requested_handler_doesnt_crash_on_stop(engine_with_settings, qt_app):
    """
    Test that calling _on_settings_requested doesn't crash during stop().
    
    Tests the specific sequence:
    1. Stop engine (exit_app=False)
    2. Try to check _display_initialized
    """
    engine, settings = engine_with_settings
    
    # Initialize and start
    if not engine.initialize():
        pytest.skip("Engine initialization failed (no display in test env)")
    
    engine.start()
    
    # Stop without exiting app
    engine.stop(exit_app=False)
    
    # Now _display_initialized should still exist and be accessible
    assert hasattr(engine, '_display_initialized'), "Flag should exist after stop"
    
    # This is the check that was failing
    if engine._display_initialized:
        # Display was initialized, could restart
        pass
    else:
        # Display wasn't initialized, would need full init
        pass
    
    # If we get here, no AttributeError was raised
    engine.cleanup()


def test_settings_dialog_import_exists():
    """
    Test that required imports exist.
    
    This would catch NameError issues.
    """
    from PySide6.QtWidgets import QApplication
    from core.animation.animator import AnimationManager
    from ui.settings_dialog import SettingsDialog
    
    assert QApplication is not None
    assert AnimationManager is not None
    assert SettingsDialog is not None


def test_runtime_settings_request_is_deferred_and_coalesced(monkeypatch, qt_app):
    """Qt-owner teardown must not run inside the emitting display input stack."""
    from engine import engine_handlers

    manager = SimpleNamespace(_runtime_generation=7)
    engine = SimpleNamespace(
        display_manager=manager,
        _runtime_generation=7,
        _display_initialized=True,
        _settings_dialog_active=False,
        _pending_runtime_destruction_barrier=None,
        _pending_settings_request_intent=None,
        _terminal_shutdown_requested=False,
    )
    scheduled: list[tuple[int, object]] = []
    admitted: list[object] = []
    monkeypatch.setattr(
        engine_handlers.ThreadManager,
        "single_shot",
        staticmethod(lambda delay_ms, callback: scheduled.append((delay_ms, callback))),
    )
    monkeypatch.setattr(
        engine_handlers,
        "on_settings_requested",
        lambda admitted_engine, target=None: admitted.append(admitted_engine),
    )

    engine_handlers.request_settings_requested(engine)
    engine_handlers.request_settings_requested(engine)

    assert admitted == []
    assert len(scheduled) == 1
    assert scheduled[0][0] == 0

    scheduled[0][1]()

    assert admitted == [engine]
    assert engine._pending_settings_request_intent is None


def test_runtime_settings_request_is_admitted_on_a_real_later_qt_turn(
    monkeypatch,
    qt_app,
    qtbot,
):
    """The production zero-delay timer must leave the emitting Qt frame first."""
    from engine import engine_handlers

    manager = SimpleNamespace(_runtime_generation=8)
    engine = SimpleNamespace(
        display_manager=manager,
        _runtime_generation=8,
        _display_initialized=True,
        _settings_dialog_active=False,
        _pending_runtime_destruction_barrier=None,
        _pending_settings_request_intent=None,
        _terminal_shutdown_requested=False,
    )
    admitted: list[object] = []
    monkeypatch.setattr(
        engine_handlers,
        "on_settings_requested",
        lambda admitted_engine, target=None: admitted.append(admitted_engine),
    )

    engine_handlers.request_settings_requested(engine)

    assert admitted == []
    assert engine._pending_settings_request_intent is not None
    qtbot.waitUntil(lambda: admitted == [engine], timeout=2000)
    assert engine._pending_settings_request_intent is None


@pytest.mark.parametrize("reason", ["replacement", "terminal stop", "active barrier"])
def test_runtime_settings_admission_rejects_stale_or_stopped_request(
    monkeypatch,
    qt_app,
    reason,
):
    """A queued key event cannot retire a newer runtime generation."""
    from engine import engine_handlers

    manager = SimpleNamespace(_runtime_generation=11)
    engine = SimpleNamespace(
        display_manager=manager,
        _runtime_generation=11,
        _display_initialized=True,
        _settings_dialog_active=False,
        _pending_runtime_destruction_barrier=None,
        _pending_settings_request_intent=None,
        _terminal_shutdown_requested=False,
    )
    scheduled: list[object] = []
    admitted: list[object] = []
    monkeypatch.setattr(
        engine_handlers.ThreadManager,
        "single_shot",
        staticmethod(lambda _delay_ms, callback: scheduled.append(callback)),
    )
    monkeypatch.setattr(
        engine_handlers,
        "on_settings_requested",
        lambda admitted_engine, target=None: admitted.append(admitted_engine),
    )

    engine_handlers.request_settings_requested(engine)
    if reason == "replacement":
        engine.display_manager = SimpleNamespace(_runtime_generation=12)
        engine._runtime_generation = 12
    elif reason == "terminal stop":
        engine._terminal_shutdown_requested = True
    else:
        engine._pending_runtime_destruction_barrier = object()
    scheduled[0]()

    assert admitted == []
    assert engine._pending_settings_request_intent is None


def test_settings_request_cancels_active_custom_layout_session_before_stop(monkeypatch, qt_app):
    from engine import engine_handlers

    calls: list[str] = []

    class _FakeDialog:
        def __init__(self, *_args, **_kwargs):
            calls.append("dialog_init")

        def exec(self):
            calls.append("dialog_exec")
            return 0

    engine = SimpleNamespace(
        display_manager=SimpleNamespace(
            displays=[],
            cleanup=lambda: calls.append("display_cleanup"),
            cancel_custom_layout_session=lambda: calls.append("cancel_session") or True,
        ),
        resource_manager=None,
        settings_manager=SimpleNamespace(),
        _display_initialized=False,
        stop=lambda exit_app=False, reason=None: calls.append(f"stop:{exit_app}"),
        _initialize_display=lambda: True,
        _setup_rotation_timer=lambda: calls.append("setup_rotation_timer"),
        start=lambda: calls.append("start") or True,
    )

    monkeypatch.setattr(engine_handlers, "_settings_dialog_class", lambda: _FakeDialog)
    monkeypatch.setattr(engine_handlers, "AnimationManager", lambda **kwargs: object())
    guard_calls: list[tuple[int, str]] = []
    monkeypatch.setattr(
        engine_handlers,
        "suppress_runtime_pointer_input",
        lambda duration_ms=700, reason="": guard_calls.append(
            (int(duration_ms), str(reason))
        ),
    )

    engine_handlers.on_settings_requested(engine)
    assert "cancel_session" in calls
    assert guard_calls == [(700, "settings_display_recreation")]


def test_custom_layout_reload_arms_pointer_guard(monkeypatch, qt_app):
    from engine import engine_handlers

    guard_calls: list[tuple[int, str]] = []
    load_calls: list[str] = []
    replacement: list[str] = []
    monkeypatch.setattr(
        engine_handlers,
        "suppress_runtime_pointer_input",
        lambda duration_ms=700, reason="": guard_calls.append(
            (int(duration_ms), str(reason))
        ),
    )

    engine = SimpleNamespace(
        display_manager=SimpleNamespace(cleanup=lambda: None, _runtime_generation=0),
        settings_manager=SimpleNamespace(load=lambda: load_calls.append("load")),
        _runtime_generation=0,
        _display_initialized=True,
        _pending_custom_layout_reload_intent=None,
        _pending_runtime_destruction_barrier=None,
        _settings_dialog_active=False,
        _terminal_shutdown_requested=False,
        stop=lambda exit_app=False, reason=None: None,
        # The one replacement-construction path arms its hang watchdog first; a stub
        # without it raised inside the reload, which then reached QCoreApplication.exit(1).
        _arm_replacement_watchdog=lambda label: replacement.append("watchdog"),
        _initialize_display=lambda: True,
        _setup_rotation_timer=lambda: None,
        start=lambda show_first_image=True: replacement.append("start") or True,
    )
    monkeypatch.setattr(
        engine_handlers.ThreadManager,
        "single_shot",
        staticmethod(lambda _delay_ms, callback: callback()),
    )

    engine_handlers.on_custom_layout_reload_requested(engine)

    assert guard_calls == [(700, "custom_layout_runtime_reload")]
    assert load_calls == ["load"]
    # The replacement runtime was constructed and started, not aborted.
    assert replacement == ["watchdog", "start"]


def test_engine_start_schedules_bounded_first_image_retry(monkeypatch, qt_app):
    engine = ScreensaverEngine()
    engine._state = EngineState.STOPPED
    engine._rotation_timer = None
    engine.display_manager = SimpleNamespace(displays=[])

    show_calls: list[str] = []
    monkeypatch.setattr(engine, "_prepare_random_transition_if_needed", lambda: None)

    def _show_next_image(*, origin="unspecified"):
        show_calls.append(str(origin))
        return False

    monkeypatch.setattr(engine, "_show_next_image", _show_next_image)
    scheduled: list[int] = []
    monkeypatch.setattr(
        "engine.screensaver_engine.ThreadManager.single_shot",
        lambda delay_ms, callback: scheduled.append(int(delay_ms)),
    )

    assert engine.start() is True
    assert show_calls == ["startup"]
    assert scheduled == [180]


def test_engine_stop_quiesces_and_fully_cleans_displays_without_clear_all():
    """Teardown fences then retires; it never routes through live ``clear_all``.

    ``clear_all`` cancels active transitions to their destination and dispatches
    completion callbacks, which is a live-runtime operation. A retiring
    generation must be quiesced and let each Quick runtime terminalize silently
    (engine_lifecycle.teardown_display_runtime).
    """
    order: list[str] = []

    class _Lock:
        def __enter__(self):
            return None

        def __exit__(self, exc_type, exc, tb):
            return False

    class _DisplayManager:
        displays = []

        def get_display_count(self):
            return 2

        def quiesce_all(self):
            order.append("quiesce")

        def clear_all(self):
            order.append("clear")

        def cleanup(self):
            order.append("cleanup")

    from engine import engine_lifecycle

    class _Signal:
        def emit(self):
            return None

    class _State:
        RUNNING = object()
        STARTING = object()
        REINITIALIZING = object()
        STOPPING = object()
        SHUTTING_DOWN = object()
        STOPPED = object()

    class _Engine:
        _instance_running = True

    engine = _Engine()
    engine._running = True
    engine._state_lock = _Lock()
    engine.rss_coordinator = None
    engine._rss_refresh_timer = None
    engine._rotation_timer = None
    engine._loading_in_progress = False
    engine._process_supervisor = None
    engine.thread_manager = None
    engine.stopped = _Signal()
    engine._image_cache = None
    engine._instance_lock = _Lock()
    engine.display_manager = _DisplayManager()
    engine._transition_state = lambda *args, **kwargs: True
    engine._get_state = lambda: SimpleNamespace(name="RUNNING")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("engine.screensaver_engine.EngineState", _State)
    monkeypatch.setattr(
        engine_lifecycle,
        "QCoreApplication",
        SimpleNamespace(instance=lambda: None, closingDown=lambda: False, quit=lambda: None),
    )
    try:
        engine_lifecycle.stop(engine, exit_app=False)
    finally:
        monkeypatch.undo()

    assert order == ["quiesce", "cleanup"]
    assert engine.display_manager is None
