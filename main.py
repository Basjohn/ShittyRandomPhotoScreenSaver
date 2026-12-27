"""
ShittyRandomPhotoScreenSaver - Main Entry Point

Windows screensaver application that displays photos with transitions.
"""
# Annotations stay unevaluated: a worker process skips the application imports they name (below).
from __future__ import annotations

import sys
import ctypes
import math
from pathlib import Path
from enum import Enum

# One compile publishes SRPSS_Screensaver.scr and SRPSS_Screensaver_Diagnostic.scr; the published file's name selects the
# diagnostic flavour before anything else is imported (core/build_profile.py).
from core.build_profile import activate_flavour_for_artifact

activate_flavour_for_artifact(sys.argv[0] if sys.argv else "")

# Before anything imports numpy (the engine graph does), in this process and in
# every worker it spawns: see core/native_threads.py.
from core.native_threads import configure_native_thread_pools

configure_native_thread_pools()

# Everything below is the application's own: a worker process (an image worker, the Visualizer's engine worker)
# re-executes this module level before its target (``__mp_main__`` from source, ``__parents_main__`` in a Nuitka
# build) and needs none of it. Skipped there, each spawn no longer loads the Qt GUI, Quick and Widgets stack, the
# engine and Settings (checkpoint audit 10, A10-M1: ~1.3 s and ~80 MB per worker); its environment, the Quick
# bootstrap's variables included, is inherited from this process. In this process the order is unchanged.
from core.spawn_child import importing_parents_main

if not importing_parents_main(__name__):
    from rendering.quick.bootstrap import (
        configure_quick_environment,
        configure_quick_graphics,
        start_app_backend,
    )

    # The render loop and QML import root must be fixed before importing Qt.
    configure_quick_environment()

    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QEvent, Qt
    from core.logging.logger import (
        clear_logs_for_fresh_start,
        flush_and_close_logging,
        flush_logging,
        setup_logging,
        set_forced_log_dir,
        get_logger,
        get_log_dir,
        resolve_logging_bootstrap_profile,
    )
    from core.build_profile import (
        activate_diagnostic_build,
        get_build_flavour,
        is_compiled_runtime,
        is_diagnostic_build,
    )
    from core.source_head import log_source_head
    from core.windows.desktop_context import desktop_name
    from core.settings.settings_manager import SettingsManager
    from core.settings.persistence import (
        flush_and_close_settings_persistence,
        terminal_settings_durability_state,
    )
    from engine.application_kernel import ApplicationKernel
    from engine.screensaver_engine import ScreensaverEngine
    from versioning import APP_VERSION, APP_EXE_NAME

    logger = get_logger(__name__)


def _attach_shader_preparation(dialog) -> None:
    from ui.settings_preparation import attach

    attach(dialog)


def _settings_dialog_class():
    """Resolve QWidget Settings only on an explicit Settings path."""

    from ui.settings_dialog import SettingsDialog

    return SettingsDialog


def _message_box_class():
    """Resolve QMessageBox only on an explicit dialog/error path."""

    from PySide6.QtWidgets import QMessageBox

    return QMessageBox


# Windows timer resolution management for smoother animations.
# Default Windows timer resolution is ~15.6ms which causes timer coalescing
# and frame timing jitter. We request 1ms resolution for the duration of
# the screensaver to ensure smooth 60fps+ animations.
#
# Windows 11 may stop honouring that request while it deems the process invisible or inaudible (documented for
# timeBeginPeriod; observed 12 Dec: hidden runs went over to 15.6 ms ticks and stayed there, so Qt Quick's 5 ms
# update-request timer fired on those ticks: ~50 frames a second, a quarter of them 31 ms late). The process opts out
# of that power throttling, so the request is always honoured: ProcessPowerThrottling with
# PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION controlled and cleared. It keeps the app's own 1 ms request in force;
# it changes no cadence, pacing or presentation.
_winmm = None
_timer_resolution_set = False
_PROCESS_POWER_THROTTLING = 4                    # PROCESS_INFORMATION_CLASS.ProcessPowerThrottling
_POWER_THROTTLING_CURRENT_VERSION = 1
_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION = 0x4


class _PowerThrottlingState(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_uint32), ("ControlMask", ctypes.c_uint32), ("StateMask", ctypes.c_uint32)]


def _keep_timer_resolution_when_invisible() -> bool:
    """Opt this process out of Windows 11's timer-resolution throttling (see above). True when Windows accepted it;
    earlier Windows refuses the flag and keeps honouring the request anyway."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)   # its own prototypes, not windll's shared ones
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    set_information = kernel32.SetProcessInformation
    set_information.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    set_information.restype = ctypes.c_int
    state = _PowerThrottlingState(_POWER_THROTTLING_CURRENT_VERSION, _POWER_THROTTLING_IGNORE_TIMER_RESOLUTION, 0)
    return bool(set_information(kernel32.GetCurrentProcess(), _PROCESS_POWER_THROTTLING, ctypes.byref(state),
                                ctypes.sizeof(state)))

def _set_windows_timer_resolution(resolution_ms: int = 1) -> bool:
    """Request higher timer resolution on Windows for smoother animations.
    
    Args:
        resolution_ms: Desired timer resolution in milliseconds (1-15)
    
    Returns:
        True if resolution was set successfully
    """
    global _winmm, _timer_resolution_set
    if sys.platform != 'win32':
        return False
    if _timer_resolution_set:
        return True
    try:
        _winmm = ctypes.windll.winmm
        result = _winmm.timeBeginPeriod(resolution_ms)
        if result == 0:  # TIMERR_NOERROR
            _timer_resolution_set = True
            try:
                kept = _keep_timer_resolution_when_invisible()
            except Exception as e:
                kept = False
                logger.debug("[MAIN] Exception suppressed: %s", e)
            logger.info("[MAIN] Timer resolution kept while the saver is invisible: %s", kept)
            return True
    except Exception as e:
        logger.debug("[MAIN] Exception suppressed: %s", e)
    return False

def _restore_windows_timer_resolution(resolution_ms: int = 1) -> None:
    """Restore default Windows timer resolution."""
    global _winmm, _timer_resolution_set
    if not _timer_resolution_set or _winmm is None:
        return
    try:
        _winmm.timeEndPeriod(resolution_ms)
        _timer_resolution_set = False
    except Exception as e:
        logger.debug("[MAIN] Exception suppressed: %s", e)


_EXIT_AFTER_PREFIX = "--exit-after"
_QT_TIMER_MAX_MS = 2_147_483_647


def _parse_exit_after_seconds(argv: list[str] | tuple[str, ...]) -> float | None:
    """Return the RUN-only self-exit delay requested on the CLI.

    Accepted forms are ``--exit-after 15`` and ``--exit-after=15``. The
    countdown is armed only after the RUN runtime has started successfully.
    """
    value: float | None = None
    i = 1
    while i < len(argv):
        token = str(argv[i]).strip()
        raw: str | None = None
        if token == _EXIT_AFTER_PREFIX:
            if i + 1 >= len(argv):
                raise ValueError("--exit-after requires a duration in seconds")
            raw = str(argv[i + 1]).strip()
            i += 1
        elif token.startswith(_EXIT_AFTER_PREFIX + "="):
            raw = token.split("=", 1)[1].strip()

        if raw is not None:
            if value is not None:
                raise ValueError("--exit-after may be supplied only once")
            try:
                seconds = float(raw)
            except (TypeError, ValueError) as exc:
                raise ValueError("--exit-after requires a numeric duration in seconds") from exc
            if not math.isfinite(seconds) or seconds <= 0.0:
                raise ValueError("--exit-after must be a finite duration greater than zero")
            milliseconds = int(round(seconds * 1000.0))
            if milliseconds < 1 or milliseconds > _QT_TIMER_MAX_MS:
                raise ValueError(
                    f"--exit-after must resolve to 1..{_QT_TIMER_MAX_MS} milliseconds"
                )
            value = seconds
        i += 1
    return value


def _args_without_exit_after(argv: list[str] | tuple[str, ...]) -> list[str]:
    """Remove the value-taking self-exit switch before Windows mode parsing."""
    stripped: list[str] = []
    i = 0
    while i < len(argv):
        token = str(argv[i])
        if token == _EXIT_AFTER_PREFIX:
            i += 2
            continue
        if token.startswith(_EXIT_AFTER_PREFIX + "="):
            i += 1
            continue
        stripped.append(token)
        i += 1
    return stripped


def _resolve_only_display(argv: list[str] | tuple[str, ...], screen_count: int) -> int | None:
    """Check the RUN-only ``--only-display <index>`` against the screens present at startup.

    Returns the index, or ``None`` without the flag. Raises ``ValueError`` (RUN refuses to start, exit code 2) for a
    malformed value or an index no screen has: the saver never falls back to another display.
    """
    from core.diagnostics.experiment_flags import ONLY_DISPLAY_FLAG, parse_only_display

    index = parse_only_display(argv)
    if index is None:
        return None
    count = max(0, int(screen_count))
    if index >= count:
        present = f"screens 0..{count - 1}" if count else "no screens"
        raise ValueError(f"{ONLY_DISPLAY_FLAG} {index}: no such display ({count} present: {present})")
    return index


class ScreensaverMode(Enum):
    """Screensaver execution modes based on Windows arguments."""
    RUN = "run"          # /s - Run screensaver
    CONFIG = "config"    # /c - Configuration dialog
    PREVIEW = "preview"  # /p <hwnd> - Preview in settings window


def _is_frozen_build() -> bool:
    """Compatibility wrapper around the authoritative runtime check."""
    return is_compiled_runtime()


def parse_screensaver_args() -> tuple[ScreensaverMode, int | None]:
    """
    Parse Windows screensaver command-line arguments.
    
    Windows screensaver arguments:
    - /s - Run the screensaver
    - /c - Show configuration dialog
    - /p <hwnd> - Preview mode (show in window with handle <hwnd>)
    
    Debug flags (ignored here, handled earlier):
    - --debug, -d - Enable debug logging
    - --verbose, -v - Enable full verbose log stream
    - --perf - Enable performance logging
    - --usage - Enable low-cadence CPU/GPU/memory/thread logging
    - --handle-attribution - Add explicit Windows handle-type sidecar (implies --usage)
    - --frame-trace - Explicit low-observer binary publication->Quick->draw trace
    - --gui-stall-stacks - With --frame-trace, capture all Python stacks on steady-state GUI stalls
    - --exit-after <seconds> - RUN-only one-shot normal terminal shutdown for bounded tests
    - --only-display <index> - RUN-only: the saver's windows on that one screen (0-based, as the logs number them)
    - --viz -Enable visualizer logging and diagnostics
    - --geo - Enable geometry/z-order/edit-layout diagnostics
    - --set - Enable settings mutation/import/schema diagnostics
    - --life - Enable widget/worker/engine lifecycle diagnostics
    - --cache - Enable image-cache/prefetch/cache-authority diagnostics
    - --steam - Enable Steam widget family diagnostics
    - --feeds - Enable FEEDS source/artwork/runtime sidecar diagnostics
    - --studio - Enable the Visualizer Studio lifecycle sidecar (screensaver_studio.log)
    - --noupdates - Disable automatic Gmail/Reddit/Weather retrievals; manual refresh still works
    - --smp - Source runs only: open the gate of the music player in development (core.smp); nothing visible yet
    - --graphics-backend=<opengl|vulkan> - Run this start on that backend whatever the Graphics Backend setting says
      (core.diagnostics.experiment_flags)
    
    Returns:
        tuple: (ScreensaverMode, preview_window_handle)
    """
    # Filter out debug/viz/dev-gate flags
    _filtered = {
        "--debug", "-d", "--verbose", "-v", "--perf", "--usage", "--handle-attribution", "--viz", "--geo", "--set", "--life", "--cache", "--steam", "--feeds", "--studio",
        "--noupdates", "--frame-trace", "--gui-stall-stacks",
        "--fresh", "--smp",
        "--no-overscan",        # owned by the experiment flags below; named here so the Foundry's RUN page offers it
    }
    # Diagnostic experiment admissions (--abc-drive[=|space]<A|B|C>,
    # --viz-switch-telemetry) are owned by the diagnostics resolver, not by mode
    # detection. Strip their tokens (including the value consumed by the
    # space-separated --abc-drive form) so they never leak into RUN/CONFIG parsing.
    from core.diagnostics.experiment_flags import experiment_flag_tokens

    _experiment_tokens = set(experiment_flag_tokens(sys.argv))
    _mode_argv = _args_without_exit_after(sys.argv)
    args = [
        arg
        for arg in _mode_argv
        if arg not in _filtered and arg not in _experiment_tokens
    ]

    logger.debug(f"Command-line arguments: {sys.argv}")
    logger.debug(f"Filtered arguments: {args}")

    # Detect whether we are running as a frozen executable (.exe/.scr)
    # or as a plain Python script.
    is_frozen = _is_frozen_build()

    # Default mode depends on environment:
    #  - Script runs (python main.py) default to RUN for convenience.
    #  - Frozen builds (SRPSS.exe/SRPSS_Screensaver.scr) default to CONFIG to avoid
    #    surprising full-screen runs when selected in the Windows dialog
    #    or double-clicked.
    if len(args) == 1:
        if is_frozen:
            logger.info("No arguments provided in frozen build, defaulting to CONFIG mode")
            return ScreensaverMode.CONFIG, None
        logger.info("No arguments provided in script mode, defaulting to RUN mode")
        return ScreensaverMode.RUN, None
    
    # Get the first argument (after program name)
    raw_arg = args[1]
    arg = raw_arg.lower().strip()

    # Run screensaver (Windows /s only). For convenience, -s/--s open settings.
    if arg == '/s':
        logger.info("RUN mode selected")
        return ScreensaverMode.RUN, None
    
    # Configuration dialog. Windows may pass "/c" or "/c:####" (with a
    # parent window handle); treat any "/c*" pattern as CONFIG mode so the
    # Screen Saver Settings "Settings" button never accidentally runs the
    # saver full-screen.
    elif arg.startswith('/c') or arg in ('-c', '-s', '--s'):
        logger.info("CONFIG mode selected")
        return ScreensaverMode.CONFIG, None
    
    # Preview mode
    elif arg == '/p' or arg == '-p':
        if len(args) > 2:
            try:
                hwnd = int(args[2])
                logger.info(f"PREVIEW mode selected with window handle: {hwnd}")
                return ScreensaverMode.PREVIEW, hwnd
            except ValueError:
                logger.error(f"Invalid window handle: {args[2]}")
                return ScreensaverMode.PREVIEW, None
        else:
            logger.warning("PREVIEW mode selected but no window handle provided")
            return ScreensaverMode.PREVIEW, None
    
    # Unknown argument – default mode depends on environment so we never
    # "surprise run" a frozen build while keeping script usage simple.
    else:
        if is_frozen:
            logger.warning(f"Unknown argument: {arg}, defaulting to CONFIG mode (frozen)")
            return ScreensaverMode.CONFIG, None
        logger.warning(f"Unknown argument: {arg}, defaulting to RUN mode (script)")
        return ScreensaverMode.RUN, None


def is_script_mode() -> bool:
    """
    Check if running as a script (not compiled executable).
    
    Returns:
        True if running as .py script, False if compiled .exe/.scr
    """
    # PyInstaller and similar bundlers set sys.frozen on the runtime
    # executable; treat any such environment as non-script.
    if _is_frozen_build():
        return False

    # Check if running from a .py file or if __file__ exists
    return hasattr(sys, 'ps1') or (
        hasattr(sys.modules['__main__'], '__file__') and
        sys.modules['__main__'].__file__.endswith('.py')
    )


def _schedule_runtime_reddit_helper_session(engine) -> bool:
    """Keep a saver-session ticket fresh and request task-owned helper launch.

    The saver does not spawn the helper directly anymore. It only refreshes a
    benign ProgramData ticket and asks Windows Task Scheduler to start the
    already-registered interactive helper task when needed.
    """
    from core import platform_paths

    if not platform_paths.IS_WINDOWS:
        logger.info(
            "[PLATFORM] Reddit secure-desktop helper is Windows-only; session helper not scheduled"
        )
        return False
    if is_diagnostic_build():
        logger.info(
            "[REDDIT-HELPER] Session helper skipped for isolated diagnostic runtime"
        )
        return False
    try:
        from core.product import current_product
        from core.windows.reddit_helper_installer import _log_helper_event
        from core.windows import reddit_helper_runtime

        script_mode = bool(is_script_mode())
        needed = current_product().needs_link_helper
        if script_mode or not needed:
            _log_helper_event(
                "session helper skipped "
                f"script={int(script_mode)} needed={int(needed)} "
                f"argv0={Path(str(getattr(sys, 'argv', [''])[0] or '')).name} "
                f"exe={Path(str(getattr(sys, 'executable', '') or '')).name}"
            )
            return False
    except Exception:
        logger.debug("[REDDIT-HELPER] Failed to resolve session-helper environment", exc_info=True)
        return False

    timer = getattr(engine, "_reddit_helper_session_timer", None)
    if timer is not None:
        try:
            timer.stop()
            timer.deleteLater()
        except Exception:
            logger.debug("[REDDIT-HELPER] Failed to reset previous session timer", exc_info=True)

    thread_manager = getattr(engine, "thread_manager", None)
    if thread_manager is None:
        _log_helper_event("session helper skipped no-thread-manager")
        logger.info("[REDDIT-HELPER] Session helper skipped because ThreadManager is unavailable")
        return False

    if not reddit_helper_runtime.refresh_session_ticket(source="run_session_start"):
        _log_helper_event("session helper ticket-refresh-failed source=run_session_start")

    launched = reddit_helper_runtime.ensure_helper_runtime(
        source="run_session_start",
        allow_system=True,
    )
    _log_helper_event(
        "session helper start "
        f"launched={int(bool(launched))}"
    )

    interval_ms = int(max(1000, reddit_helper_runtime.SESSION_TICKET_REFRESH_SECONDS * 1000.0))

    def _session_tick() -> None:
        try:
            if not bool(getattr(engine, "_running", False)):
                reddit_helper_runtime.clear_session_ticket(source="run_session_stop")
                timer_ref = getattr(engine, "_reddit_helper_session_timer", None)
                if timer_ref is not None:
                    try:
                        timer_ref.stop()
                        timer_ref.deleteLater()
                    except Exception:
                        logger.debug("[REDDIT-HELPER] Failed to stop session timer", exc_info=True)
                    finally:
                        engine._reddit_helper_session_timer = None
                _log_helper_event("session helper stopped engine-not-running")
                return

            reddit_helper_runtime.refresh_session_ticket(source="run_session_keepalive")
            if not reddit_helper_runtime.is_helper_healthy():
                relaunched = reddit_helper_runtime.ensure_helper_runtime(
                    source="run_session_keepalive",
                                allow_system=True,
                )
                _log_helper_event(f"session helper keepalive launch={int(bool(relaunched))}")
        except Exception as exc:
            try:
                from core.windows.reddit_helper_installer import _log_helper_event as _fallback_log_helper_event
                _fallback_log_helper_event(f"session helper callback exception: {exc!r}")
            except Exception:
                pass
            logger.debug("[REDDIT-HELPER] Session helper keepalive failed", exc_info=True)

    timer = thread_manager.schedule_recurring(
        interval_ms,
        _session_tick,
        description="Reddit helper session keepalive",
    )
    engine._reddit_helper_session_timer = timer
    logger.info("[REDDIT-HELPER] Scheduled session ticket keepalive every %sms", interval_ms)
    return True


def _run_missing_sources_onboarding(app: QApplication, settings: SettingsManager) -> bool:
    """Run Settings as an interrupted RUN-session onboarding step.

    This is intentionally separate from :func:`run_config`: CONFIG mode owns a
    Settings-only process lifetime, while this helper temporarily enters a modal
    Settings loop and then returns control to the original RUN launch.  The
    caller decides whether runtime startup may continue after sources exist.
    """
    logger.info("Opening source onboarding Settings for interrupted RUN launch")

    previous_quit_on_last_window = app.quitOnLastWindowClosed()
    # Settings is the only top-level window during onboarding.  Do not let its
    # close schedule QApplication termination before RUN can create runtime
    # windows and enter the main event loop.
    app.setQuitOnLastWindowClosed(False)

    try:
        dialog = _settings_dialog_class()(settings)
        _attach_shader_preparation(dialog)
        dialog.exec()
    except Exception as exc:
        logger.exception("Failed to open source onboarding Settings: %s", exc)
        _message_box_class().critical(
            None,
            "Configuration Error",
            f"Failed to open settings:\n{exc}",
        )
        return False
    finally:
        app.setQuitOnLastWindowClosed(previous_quit_on_last_window)

    from core.sources.readiness import has_image_sources
    configured = has_image_sources(settings)
    logger.info(
        "Source onboarding finished configured=%s; %s RUN startup",
        configured,
        "resuming" if configured else "not resuming",
    )
    return configured


def run_screensaver(
    app: QApplication,
    *,
    usage_enabled: bool = False,
    handle_attribution_enabled: bool = False,
    exit_after_seconds: float | None = None,
) -> int:
    """
    Run the screensaver.
    
    Args:
        app: Qt application instance
        usage_enabled: Start opt-in low-cadence resource telemetry.
        handle_attribution_enabled: Admit the heavyweight Windows handle sidecar.
        exit_after_seconds: Optional RUN-only test deadline. When set, arm one
            Qt one-shot that requests the normal terminal engine stop path.
    
    Returns:
        Exit code
    """
    logger.info("Initializing screensaver engine")

    # Create settings manager
    settings = SettingsManager()

    # Check if sources are configured (using dot notation)
    from core.sources.readiness import has_image_sources
    if not has_image_sources(settings):
        logger.warning("No image sources configured - opening settings dialog")
        if not _run_missing_sources_onboarding(app, settings):
            logger.info("RUN launch ended after source onboarding without configured sources")
            return 0
        # Sources were configured from the interrupted RUN launch.  Continue in
        # this same process rather than returning through the CONFIG-only path.
        logger.info("Sources configured during onboarding; continuing RUN startup")

    # Resolve startup settings only after source onboarding has completed so a
    # RUN launch resumed from Settings uses the values the user just committed.
    interaction_mode_enabled = False
    try:
        from core.product import effective_interaction_mode

        interaction_mode_enabled = effective_interaction_mode(settings.get_bool('input.interaction_mode'))
    except Exception as e:
        logger.debug("[MAIN] Exception suppressed: %s", e)
        interaction_mode_enabled = False

    # The backend owner's second step, before any Qt Quick window (D6 point 1): on Vulkan the native core's instance
    # (or the OpenGL fallback with the reason logged); on OpenGL the core alone (N5.2h). Settings by itself has none.
    start_app_backend()

    # Create and start screensaver engine
    try:
        # One settings manager a run: a second would migrate and repair the same store.
        engine = ScreensaverEngine(ApplicationKernel(settings))
        if not engine.initialize():
            logger.error("Failed to initialize screensaver engine")
            engine.kernel.retire_running_apps()     # nothing shows: no Dashboard waits for this Settings to close
            logger.warning("Opening settings after engine initialization failed")
            title, text, target = ("Initialization Failed",
                                   "Failed to initialize screensaver.\n\n"
                                   "The application could not finish initializing.\n"
                                   "Settings will open so you can review the configuration.", None)
            if engine.no_pictures:
                from core.sources.readiness import no_pictures_text

                title, target = "No Pictures To Show", "picture_sources"
                text = f"{no_pictures_text(settings)}\n\nSettings will open so you can choose where pictures come from."
            MessageBox = _message_box_class()
            msg2 = MessageBox(
                MessageBox.Icon.Warning,
                title,
                f"{text}\n\nThis dialog will close automatically in 10 seconds.",
            )
            msg2.setWindowFlags(msg2.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            msg2.raise_()
            msg2.activateWindow()
            from PySide6.QtCore import QTimer
            QTimer.singleShot(10_000, msg2.accept)
            msg2.exec()
            return run_config(app, target)
        
        if not engine.start():
            logger.error("Failed to start screensaver engine")
            engine.kernel.retire_running_apps()
            logger.warning("Opening settings dialog")
            MessageBox = _message_box_class()
            msg3 = MessageBox(
                MessageBox.Icon.Warning,
                "Startup Failed",
                "Failed to start screensaver.\n\n"
                "Please check your configuration.\n\n"
                "This dialog will close automatically in 10 seconds.",
            )
            msg3.setWindowFlags(msg3.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            msg3.raise_()
            msg3.activateWindow()
            from PySide6.QtCore import QTimer
            QTimer.singleShot(10_000, msg3.accept)
            msg3.exec()
            return run_config(app)

        # RUN lifetime is owned by explicit engine/tray/error exit routes, not
        # by the current top-level-window count.  Settings/Edit recreation now
        # deliberately has a destruction-barrier interval after its last old
        # window closes and before replacement construction.  Qt's default
        # auto-quit would terminate that healthy interval before the barrier's
        # queued completion callback can run.
        app.setQuitOnLastWindowClosed(False)

        kernel = engine.kernel
        kernel.start_event_loop_recorder(app)

        # Opt-in visualizer-switch A/B/C experiment driver. Installed only when
        # --abc-drive=<A|B|C> was admitted by the diagnostics resolver (activated
        # once at startup); never active in production. It drives the experiment
        # through the real product direct-mode-request/recreation seams and emits
        # named phase-window markers for offline scoring.
        _abc_driver = None
        try:
            from core.diagnostics.experiment_flags import (
                abc_drive_condition,
                abc_layout_slot,
            )

            if abc_drive_condition() is not None:
                from core.performance.visualizer_switch_abc_driver import (
                    install_abc_driver_if_enabled,
                )
                from PySide6.QtCore import QTimer

                _abc_slot = abc_layout_slot() or "1"
                # Defer install briefly so RUN-mode display construction can start;
                # the driver's baseline readiness check waits for the live owner seam.
                QTimer.singleShot(
                    2000,
                    lambda: install_abc_driver_if_enabled(
                        engine,
                        app,
                        layout_slot=_abc_slot,
                        reset_event_loop_window=(
                            None
                            if kernel.event_loop_recorder is None
                            else kernel.event_loop_recorder.reset_scoring_window
                        ),
                    ),
                )
        except Exception:
            logger.exception("[ABC] Failed to schedule A/B/C experiment driver")

        if usage_enabled:
            from core.performance.resource_metrics import collect_resource_accounting

            kernel.start_usage_telemetry(
                lambda: collect_resource_accounting(engine, worker_safe=True).aggregate_fields(),
                handle_attribution=handle_attribution_enabled,
            )
        if interaction_mode_enabled:        # tray Settings is what S does; its Exit is the engine's terminal stop
            kernel.show_tray(app, open_settings=engine._on_settings_requested, stop=engine.stop,
                             restore=engine.restore_from_minimized)

        logger.info("Screensaver engine started - entering event loop")
        _schedule_runtime_reddit_helper_session(engine)

        from engine.engine_lifecycle import drop_pending_rebuild

        return kernel.run(
            app,
            stop=lambda: engine.stop(reason="cli_exit_after"),
            loop_left=lambda: drop_pending_rebuild(engine),
            exit_after_seconds=exit_after_seconds,
        )

    except Exception as e:
        logger.exception(f"Failed to start screensaver engine: {e}")
        _message_box_class().critical(
            None,
            "Screensaver Error",
            f"Failed to start screensaver:\n{e}"
        )
        return 1


def run_config(app: QApplication, target: str | None = None) -> int:
    """Run the configuration dialog, on the page ``target`` names, and return its exit code."""
    return run_config_session(app, target)[0]


def run_config_session(app: QApplication, target: str | None = None) -> tuple[int, bool]:
    """Run the Settings-only session; also report whether it asked to run.

    Guided Setup's Finish & Run saves and closes Settings with
    ``run_requested``. The caller then continues into RUN in this process, the
    same way a RUN launch resumes after source onboarding.
    """
    logger.info("Opening configuration dialog")
    settings = SettingsManager()
    try:
        dialog = _settings_dialog_class()(settings, initial_target=target)
        _attach_shader_preparation(dialog)
        dialog.show()
        logger.info("Configuration dialog opened - entering event loop")
        exit_code = app.exec()
    except Exception as e:
        logger.exception(f"Failed to open configuration dialog: {e}")
        _message_box_class().critical(
            None,
            "Configuration Error",
            f"Failed to open settings:\n{e}"
        )
        return 1, False
    run_requested = bool(getattr(dialog, "run_requested", False))
    if run_requested:
        # The runtime must not keep the closed Settings tree alive.
        dialog.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        logger.info("Settings requested Finish & Run; continuing in RUN mode")
    return exit_code, run_requested


def default_diagnostic_launch_to_run() -> None:
    """A direct diagnostic launch (double-click, or with only flags such as ``--debug``) runs the
    screensaver rather than opening Settings; an explicit mode is kept.

    ``parse_screensaver_args`` only consumes the first non-filtered argument, so ``/s`` goes right
    after argv[0], ahead of any unknown convenience token.
    """
    args = tuple(str(arg).strip().lower() for arg in sys.argv[1:])
    has_mode = any(
        arg == "/s"
        or arg.startswith("/c")
        or arg in ("/p", "-c", "-p", "-s", "--s")
        for arg in args
    )
    if not has_mode:
        sys.argv.insert(1, "/s")


STUDIO_CLIP_WORKER_FLAG = "--studio-clip-worker"      # ui.studio.waveform_recorded_inputs.WORKER_FLAG
THEME_PREVIEW_HOST_FLAG = "--theme-preview-host"      # ui.studio.appearance.preview_link.PREVIEW_HOST_FLAG
PREPARE_SHADERS_FLAG = "--prepare-shaders"            # core.shader_preparation.preparer.FLAG
APP_SOUND_PROBE_FLAG = "--app-sound-probe"            # tools.github_remote_build.CARRIED


def main(*, entrypoint: str = "main"):
    """Main entry point for the screensaver application."""
    if len(sys.argv) > 1 and sys.argv[1] == "--native-core-probe":
        from rendering.native.probe import main as native_probe_main

        return native_probe_main(["--out", *sys.argv[2:]])
    if len(sys.argv) > 1 and sys.argv[1] == APP_SOUND_PROBE_FLAG:
        from core.audio.probe import main as app_sound_probe_main

        return app_sound_probe_main(sys.argv[2:])
    # A frozen build is its own Visualizer Studio clip-analysis worker (no ``python -m`` there): the Studio
    # starts this executable with the worker flag, and nothing else in this function runs for it. Ordinary
    # launches never import the Studio here.
    if len(sys.argv) > 1 and sys.argv[1] == STUDIO_CLIP_WORKER_FLAG:
        from ui.studio.waveform_recorded_inputs import run_frozen_worker

        worker_exit = run_frozen_worker(sys.argv)
        return 2 if worker_exit is None else worker_exit
    # And its own Theme Studio preview process, the same way.
    if len(sys.argv) > 2 and sys.argv[1] == THEME_PREVIEW_HOST_FLAG:
        from ui.studio.appearance.preview_host import main as preview_host_main

        return preview_host_main(sys.argv[2:3])
    # And its own preparer of the shaders: the driver keeps them for a program of this file name.
    if len(sys.argv) > 1 and sys.argv[1] == PREPARE_SHADERS_FLAG:
        from rendering.native.prepare_shaders import main as prepare_shaders_main

        return prepare_shaders_main(sys.argv[2:])
    entrypoint_token = str(entrypoint).strip().lower()
    if entrypoint_token == "main_diagnostic":
        activate_diagnostic_build()
    diagnostic_build = is_diagnostic_build()
    if diagnostic_build:
        default_diagnostic_launch_to_run()
        from core.windows.debug_console import debug_console_requested, open_debug_console

        # The terminal is opt-in: only ``--debug`` opens one, before logging binds its console handler.
        if debug_console_requested(sys.argv):
            open_debug_console()

    # ``--log-dir=<path>`` redirects the log root (harness scratch folders). It must be bound
    # before ``--fresh`` clears the resolved directory, never after, so a harness can never wipe
    # the operator's own logs.
    from core.diagnostics.experiment_flags import parse_experiment_flags

    _log_dir_request = parse_experiment_flags(sys.argv).log_dir
    if _log_dir_request:
        set_forced_log_dir(_log_dir_request)

    fresh_mode = '--fresh' in sys.argv
    fresh_result: tuple[Path, int] | None = None
    if fresh_mode:
        fresh_result = clear_logs_for_fresh_start(
            diagnostic_build=diagnostic_build,
        )

    logging_profile = resolve_logging_bootstrap_profile(
        sys.argv[1:],
        diagnostic_build=diagnostic_build,
    )
    debug_mode = logging_profile.debug
    verbose_mode = logging_profile.verbose
    perf_mode = logging_profile.perf
    usage_mode = logging_profile.usage
    handle_attribution_mode = logging_profile.handle_attribution
    setup_logging(
        debug=debug_mode,
        verbose=verbose_mode,
        perf=perf_mode,
        usage=usage_mode,
        handle_attribution=handle_attribution_mode,
        viz=logging_profile.viz,
        geo=logging_profile.geo,
        settings_trace=logging_profile.settings_trace,
        lifecycle=logging_profile.lifecycle,
        cache_trace=logging_profile.cache_trace,
        steam_trace=logging_profile.steam_trace,
        feeds_trace=logging_profile.feeds_trace,
        studio_trace=logging_profile.studio_trace,
        diagnostic_build=diagnostic_build,
    )
    # Deep publication->Quick->draw timing is intentionally separate from the
    # normal logging bootstrap. Only the explicit CLI flag creates its binary
    # ring/writer; diagnostic-all must never admit it implicitly.
    from core.performance.frame_trace import (
        frame_trace_admission,
        start_frame_trace,
        windows_native_command_line_args,
    )

    # An OS-launched frozen SCR may have two observable argument surfaces.
    # Check both once at startup. Never turn tracing on automatically merely
    # because this is the Diagnostic build, and never log arbitrary arguments.
    _trace_native_argv = windows_native_command_line_args()
    _trace_admission = frame_trace_admission(sys.argv[1:], _trace_native_argv)
    frame_trace = start_frame_trace(
        get_log_dir(), sys.argv[1:], native_argv=_trace_native_argv,
    )
    if diagnostic_build or frame_trace is not None:
        logger.info(
            "[FRAME_TRACE] admission python_requested=%s native_requested=%s "
            "active=%s stack_requested=%s log_dir=%s",
            _trace_admission["python_requested"],
            _trace_admission["native_requested"],
            frame_trace is not None,
            _trace_admission["stack_requested"],
            get_log_dir(),
        )
    if frame_trace is not None:
        logger.info(
            "[FRAME_TRACE] binary path=%s writer_alive=%s",
            frame_trace.path, frame_trace.describe()["writer_alive"],
        )
    # Route Qt/QML engine messages (binding TypeErrors, missing properties,
    # shader/component errors) into a bounded, rotating screensaver_qml.log.
    # These emit through Qt's own stderr channel, invisible to the Python log
    # pipeline; capture them always so QML issues are diagnosable from files,
    # not just the console. Console output is preserved.
    try:
        from core.logging.qt_message_capture import install_qt_message_capture

        _qml_capture_path = install_qt_message_capture(get_log_dir())
        logger.info(
            "[QT_CAPTURE] QML/Qt message capture active at %s",
            _qml_capture_path or "unavailable",
        )
    except Exception:
        logger.debug("[QT_CAPTURE] Failed to install QML/Qt message capture", exc_info=True)
    # Parse the opt-in diagnostic experiment admissions once, here, and activate
    # them deliberately before any engine/visualizer construction so the P1
    # boundary telemetry is admitted (or, in ordinary launches, provably absent).
    # This is a diagnostics resolver, not a product feature gate.
    try:
        from core.diagnostics.experiment_flags import (
            activate_experiment_flags,
            parse_experiment_flags,
        )

        _experiment_flags = activate_experiment_flags(
            parse_experiment_flags(sys.argv)
        )
        if _experiment_flags.lifecycle_telemetry_admitted:
            logger.info(
                "[DIAG] Visualizer switch telemetry admitted (abc_drive=%s, "
                "viz_switch_telemetry=%s)",
                _experiment_flags.abc_drive,
                _experiment_flags.viz_switch_telemetry,
            )
    except Exception:
        logger.exception("[DIAG] Failed to activate diagnostic experiment flags")
    diagnostic_record = None
    diagnostic_close = None
    native_fault_capture_requested = bool(
        diagnostic_build
        or not is_compiled_runtime()
        or logging_profile.debug
        or logging_profile.verbose
    )
    if native_fault_capture_requested:
        from core.logging.crash_capture import (
            close_diagnostic_crash_capture,
            enable_diagnostic_crash_capture,
            record_diagnostic_stage,
        )

        diagnostic_close = close_diagnostic_crash_capture
        crash_path = enable_diagnostic_crash_capture(
            get_log_dir(),
            allow_runtime_capture=bool(
                not is_compiled_runtime()
                or logging_profile.debug
                or logging_profile.verbose
            ),
        )
        logger.info(
            "[NATIVE_FAULT_CAPTURE] active=%s path=%s",
            bool(crash_path),
            crash_path or "unavailable",
        )
        if diagnostic_build:
            diagnostic_record = record_diagnostic_stage
            diagnostic_record("main_logging_ready")
    if fresh_result is not None:
        fresh_log_dir, fresh_deleted = fresh_result
        logger.info(
            "[FRESH] Cleared %s log files from %s before startup",
            fresh_deleted,
            fresh_log_dir,
        )
    
    logger.info("=" * 60)
    logger.info("ShittyRandomPhotoScreenSaver Starting")
    logger.info("=" * 60)
    
    # Startup should not pay the recursive pycache-cleanup cost in script mode.
    # Exit cleanup is still retained for local developer hygiene.
    
    # Parse command-line arguments
    mode, preview_hwnd = parse_screensaver_args()
    if entrypoint_token == "main_dashboard":
        entrypoint_name = "main_dashboard"
    elif entrypoint_token == "main_diagnostic" or diagnostic_build:
        entrypoint_name = "main_diagnostic"
    else:
        entrypoint_name = "main"
    desktop = desktop_name()
    logger.info(
        "[STARTUP] entrypoint=%s mode=%s frozen=%s executable=%s build_flavour=%s desktop=%s",
        entrypoint_name,
        mode.value,
        _is_frozen_build(),
        Path(getattr(sys, "executable", "") or "").name or "<unknown>",
        get_build_flavour(),
        desktop,
    )
    # Every worker has returned above: this process is the app itself. The one place that lets it play its own sounds.
    from core.audio import admission

    admission.admit(desktop)
    if diagnostic_record is not None:
        diagnostic_record(
            "main_mode_parsed",
            entrypoint=entrypoint_name,
            mode=mode.value,
        )

    # Diagnostic-only: name the exact local Git commit for script/dev debug logs.
    # No-op in compiled builds and when debug logging is off; never derails startup.
    log_source_head()

    # Enable High DPI scaling BEFORE creating QApplication
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    # Configure Qt Quick/OpenGL globally BEFORE creating QApplication.
    try:
        # The Graphics Backend setting, read once here (the --graphics-backend= switch overrides it).
        # PREVIEW (/p, Windows' Screen Saver dialog) shows nothing: it is not a product start, so it neither reads
        # the setting nor reads or keeps the Vulkan start records (it would eat a real start's crash record), and it
        # starts the cheapest backend, OpenGL, never a Vulkan instance for nothing.
        preview = mode is ScreensaverMode.PREVIEW
        quick_bootstrap = configure_quick_graphics(reason="startup", from_setting=not preview,
                                                   backend="opengl" if preview else None)
        fmt = quick_bootstrap.surface_format
        logger.info(
            "Qt Quick bootstrap configured (loop=%s, api=%s, gl=%s.%s, "
            "profile=%s, swap=%s, interval=%s, depth=%s, stencil=%s, qml=%s)",
            quick_bootstrap.render_loop,
            quick_bootstrap.graphics_api,
            fmt.majorVersion(),
            fmt.minorVersion(),
            fmt.profile(),
            fmt.swapBehavior(),
            fmt.swapInterval(),
            fmt.depthBufferSize(),
            fmt.stencilBufferSize(),
            quick_bootstrap.qml_root,
        )
    except Exception as e:
        logger.exception("Failed to configure Qt Quick graphics bootstrap: %s", e)
        raise
    
    # Create Qt application
    app = QApplication(sys.argv)
    from core.screen_labels import follow_screens

    follow_screens(app)         # before anything else listens to the screens: they ask it whose monitor each one is
    app.setApplicationName(APP_EXE_NAME)                    # the two name the folder of the core's files
    app.setOrganizationName("ShittyRandomPhotoScreenSaver")
    try:
        app.setApplicationVersion(APP_VERSION)
    except Exception:
        logger.debug("[MAIN] Failed to set application version")

    # The application icon (ui/app_icon.py, its one owner) before any window exists, so the taskbar, the tray
    # and every window share it: Qt never reads the executable's embedded icon by itself.
    try:
        from ui.app_icon import application_icon, application_icon_source
        app_icon = application_icon()
        if app_icon.isNull():
            logger.warning("[ICON] No application icon found; windows show the default icon")
        else:
            app.setWindowIcon(app_icon)
            logger.info("[ICON] Application icon from %s", application_icon_source())
    except Exception:
        logger.warning("[ICON] Failed to set the application icon", exc_info=True)

    # One per-decode ceiling for every process (Docs/Reference/Image_Quality.md, Decoding). Wallpapers decode in the
    # image workers; this process decodes only icons, artwork and feed images.
    from rendering.image_decode import DECODE_CAP_MB, configure_qt_decode_cap

    configure_qt_decode_cap()
    logger.info("Qt image decode cap: %d MB per image", DECODE_CAP_MB)
    
    # Qt's private image pool must keep its threads: recreating them every
    # rotation leaks GL-driver per-thread state (R-97).
    from core.native_threads import retain_qt_gui_pool_threads
    if retain_qt_gui_pool_threads():
        logger.info("[THREADS] Qt image pool threads retained (no idle expiry)")
    else:
        logger.warning("[THREADS] Qt image pool not reachable; its threads keep the default 30 s expiry")

    logger.info("Qt Application created: %s", app.applicationName())
    if diagnostic_record is not None:
        diagnostic_record("qapplication_created")
    logger.debug("High DPI scaling enabled")

    # Register bundled custom fonts before any widgets are created
    from ui.font_registration import ensure_custom_fonts
    ensure_custom_fonts()
    logger.debug("Custom fonts registered")

    from core.diagnostics.experiment_flags import profile_cpu_admitted

    # Route to appropriate mode
    exit_code = 0
    
    # Set Windows timer resolution for smoother animations (RUN mode only)
    timer_res_set = False
    
    try:
        if mode == ScreensaverMode.CONFIG:
            run_requested = False
            logger.info("Starting configuration dialog")
            if profile_cpu_admitted():
                import cProfile

                profiler = cProfile.Profile()
                profiler.enable()
                exit_code, run_requested = run_config_session(app)
                profiler.disable()
                try:
                    profile_path = get_log_dir() / "screensaver_config.pstats"
                    profiler.dump_stats(str(profile_path))
                    logger.info("[PERF] [CPU] cProfile stats written to %s", profile_path)
                except Exception:
                    logger.debug("[PERF] [CPU] Failed to write cProfile stats", exc_info=True)
            else:
                exit_code, run_requested = run_config_session(app)
            if run_requested:
                # Guided Setup's Finish & Run: start the saver with the new settings.
                mode = ScreensaverMode.RUN

        if mode == ScreensaverMode.RUN:
            logger.info("Starting screensaver in RUN mode")
            try:
                exit_after_seconds = _parse_exit_after_seconds(sys.argv)
            except ValueError as exc:
                logger.error("[AUTO_EXIT] Invalid CLI: %s", exc)
                exit_code = 2
                exit_after_seconds = None
            if exit_code == 2:
                logger.error("RUN startup aborted because --exit-after is invalid")
            else:
                try:
                    only_display = _resolve_only_display(sys.argv, len(app.screens()))
                except ValueError as exc:
                    logger.error("[DISPLAY] Invalid CLI: %s; RUN startup aborted", exc)
                    print(f"SRPSS: {exc}; RUN startup aborted", file=sys.stderr, flush=True)
                    exit_code = 2
                else:
                    if only_display is not None:
                        logger.info("[DISPLAY] --only-display %d: the saver's windows use that screen only",
                                    only_display)
            # Request 1ms timer resolution for smooth animations only when RUN is admitted.
            if exit_code != 2:
                timer_res_set = _set_windows_timer_resolution(1)
                if timer_res_set:
                    logger.info("Windows timer resolution set to 1ms for smooth animations")
                else:
                    logger.debug("Could not set Windows timer resolution (non-Windows or failed)")
            if exit_code != 2 and profile_cpu_admitted():
                import cProfile

                profiler = cProfile.Profile()
                profiler.enable()
                exit_code = run_screensaver(
                    app,
                    usage_enabled=usage_mode,
                    handle_attribution_enabled=handle_attribution_mode,
                    exit_after_seconds=exit_after_seconds,
                )
                profiler.disable()
                try:
                    profile_path = get_log_dir() / "screensaver_run.pstats"
                    profiler.dump_stats(str(profile_path))
                    logger.info("[PERF] [CPU] cProfile stats written to %s", profile_path)
                except Exception:
                    logger.debug("[PERF] [CPU] Failed to write cProfile stats", exc_info=True)
            elif exit_code != 2:
                exit_code = run_screensaver(
                    app,
                    usage_enabled=usage_mode,
                    handle_attribution_enabled=handle_attribution_mode,
                    exit_after_seconds=exit_after_seconds,
                )
            
        elif mode == ScreensaverMode.PREVIEW:
            logger.info(f"Starting preview mode (hwnd={preview_hwnd})")
            # FEATURE BACKLOG: Preview mode shows thumbnail in Windows Screen Saver dialog.
            # Currently not implemented - would embed into host window via hwnd.
            # No window shown to avoid surprising users in dialog preview.
            logger.warning("PREVIEW mode not yet implemented (no window shown)")
        
    except Exception as e:
        logger.exception(f"Fatal error in main: {e}")
        exit_code = 1
    finally:
        # Restore Windows timer resolution if we changed it
        if timer_res_set:
            _restore_windows_timer_resolution(1)
            logger.debug("Windows timer resolution restored to default")
    
    # Process exit fence for every network family (the engine closes it earlier
    # on its own exit path; Settings-only runs reach it here). Lookups still in
    # progress return at once, so pool workers joined at interpreter exit are
    # never held by a stalled DNS server.
    from core.network.bounded_dns import close_network_admission

    close_network_admission()

    # Stop the independent binary frame tracer before ordinary logger teardown.
    # It owns no logger handler and therefore has its own explicit durability edge.
    if frame_trace is not None:
        from core.performance.frame_trace import close_frame_trace

        frame_trace_metrics = close_frame_trace() or {}
        logger.info("[FRAME_TRACE] closed metrics=%r", frame_trace_metrics)

    settings_persistence = flush_and_close_settings_persistence(timeout=5.0)
    logger.info(
        "[SETTINGS_PERSIST] enqueued=%d coalesced=%d writes=%d failed=%d "
        "high_water=%d lag_avg_ms=%.3f lag_max_ms=%.3f write_avg_ms=%.3f "
        "write_max_ms=%.3f flush_max_ms=%.3f close_ms=%.3f timed_out=%s",
        int(settings_persistence.get("enqueued", 0)),
        int(settings_persistence.get("coalesced", 0)),
        int(settings_persistence.get("writes_completed", 0)),
        int(settings_persistence.get("writes_failed", 0)),
        int(settings_persistence.get("queue_high_water", 0)),
        float(settings_persistence.get("writer_lag_avg_ms", 0.0)),
        float(settings_persistence.get("writer_lag_max_ms", 0.0)),
        float(settings_persistence.get("write_avg_ms", 0.0)),
        float(settings_persistence.get("write_max_ms", 0.0)),
        float(settings_persistence.get("flush_max_ms", 0.0)),
        float(settings_persistence.get("close_duration_ms", 0.0)),
        bool(settings_persistence.get("close_timed_out", False)),
    )
    durability_state = terminal_settings_durability_state(settings_persistence)
    if durability_state == "failed":
        logger.warning(
            "[SETTINGS_PERSIST] Terminal durability boundary was not clean: %r",
            settings_persistence,
        )
        if diagnostic_record is not None:
            diagnostic_record(
                "settings_persistence_close_failure",
                queue_depth=settings_persistence.get("queue_depth", 0),
                writes_failed=settings_persistence.get("writes_failed", 0),
                close_timed_out=settings_persistence.get("close_timed_out", False),
                last_submitted_revision=settings_persistence.get("last_submitted_revision", 0),
                last_durable_revision=settings_persistence.get("last_durable_revision", 0),
            )
    elif durability_state == "recovered":
        logger.warning(
            "[SETTINGS_PERSIST] Historical write failure recovered; final state is durable "
            "(failed=%d submitted_revision=%d durable_revision=%d)",
            int(settings_persistence.get("writes_failed", 0)),
            int(settings_persistence.get("last_submitted_revision", 0)),
            int(settings_persistence.get("last_durable_revision", 0)),
        )

    from rendering.quick.bootstrap import leave_compiles_behind

    leave_compiles_behind(exit_code)
    logger.info("=" * 60)
    logger.info(f"ShittyRandomPhotoScreenSaver Exiting (code={exit_code})")
    logger.info("=" * 60)
    if diagnostic_record is not None:
        diagnostic_record("main_return", exit_code=exit_code)

    # Qt/QML diagnostics are a separate direct sidecar. Snapshot + flush them
    # while ordinary logging is still alive so the main log records whether the
    # process observed any Qt/QML messages. The capture itself remains installed
    # until atexit so QApplication/Qt teardown can still emit into the sidecar.
    try:
        from core.logging.qt_message_capture import (
            flush_qt_message_capture,
            get_qt_message_capture_metrics,
        )

        qt_capture_metrics = get_qt_message_capture_metrics()
        qt_levels = qt_capture_metrics.get("counts_by_level", {})
        logger.info(
            "[QT_CAPTURE] pre-exit snapshot session=%s messages=%d "
            "warning=%d error=%d critical=%d write_errors=%d path=%s",
            qt_capture_metrics.get("session_id") or "-",
            int(qt_capture_metrics.get("message_count", 0)),
            int(qt_levels.get("WARNING", 0)),
            int(qt_levels.get("ERROR", 0)),
            int(qt_levels.get("CRITICAL", 0)),
            int(qt_capture_metrics.get("write_errors", 0)),
            qt_capture_metrics.get("path") or "unavailable",
        )
        if not flush_qt_message_capture():
            logger.warning("[QT_CAPTURE] Sidecar flush failed before ordinary log close")
    except Exception:
        logger.debug("[QT_CAPTURE] Pre-exit snapshot failed", exc_info=True)

    # Flush ordinary telemetry before final close so every out-of-process
    # diagnostic/parser sees a complete terminal record. Production teardown
    # must never import or execute tools: parsers consume logs after the app
    # exits and therefore cannot change runtime/exit semantics.
    logging_flushed_before_close = flush_logging()
    if not logging_flushed_before_close and diagnostic_record is not None:
        diagnostic_record(
            "ordinary_logging_pre_close_flush_timeout",
        )

    logging_metrics = flush_and_close_logging()
    if logging_metrics.get("flush_timed_out") and diagnostic_record is not None:
        diagnostic_record(
            "ordinary_logging_flush_timeout",
            queue_depth=logging_metrics.get("queue_depth", 0),
            writer_alive=logging_metrics.get("writer_alive", False),
        )
    
    if diagnostic_close is not None:
        diagnostic_close()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
