"""
ShittyRandomPhotoScreenSaver - Main Entry Point

Windows screensaver application that displays photos with transitions.
"""
# Annotations stay unevaluated: a worker process skips the application imports they name (below).
from __future__ import annotations

import sys
import math
from pathlib import Path
from enum import Enum

# One compile publishes SRPSS_Screensaver.scr and SRPSS_Screensaver_Diagnostic.scr; the published file's name selects the
# diagnostic flavour before anything else is imported (core/build_profile.py).
from core.build_profile import activate_flavour_for_artifact

activate_flavour_for_artifact(sys.argv[0] if sys.argv else "")

# Everything below is the application's own: a worker process (an image worker, the Visualizer's engine worker)
# re-executes this module level before its target (``__mp_main__`` from source, ``__parents_main__`` in a Nuitka
# build) and needs none of it. Skipped there, each spawn no longer loads the Qt GUI, Quick and Widgets stack, the
# engine and Settings (checkpoint audit 10, A10-M1: ~1.3 s and ~80 MB per worker); its environment, the Quick
# bootstrap's variables included, is inherited from this process. In this process the order is unchanged.
from core.spawn_child import importing_parents_main

if importing_parents_main(__name__):
    # Before its target imports numpy: see core/native_threads.py.
    from core.native_threads import configure_native_thread_pools

    configure_native_thread_pools()
else:
    from engine.app_start import AppStart, before_qt

    # The thread pools before anything imports numpy (the engine graph does), the render loop and QML root before Qt.
    before_qt()

    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QEvent, Qt
    from core.logging.logger import get_logger, get_log_dir
    from core.build_profile import activate_diagnostic_build, is_compiled_runtime, is_diagnostic_build
    from core.settings.settings_manager import SettingsManager
    from engine.application_kernel import ApplicationKernel
    from engine.screensaver_engine import ScreensaverEngine
    from rendering.quick.bootstrap import start_app_backend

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

    start = AppStart(sys.argv, name="ShittyRandomPhotoScreenSaver", diagnostic_build=diagnostic_build)

    # Parse command-line arguments
    mode, preview_hwnd = parse_screensaver_args()
    if entrypoint_token == "main_dashboard":
        entrypoint_name = "main_dashboard"
    elif entrypoint_token == "main_diagnostic" or diagnostic_build:
        entrypoint_name = "main_diagnostic"
    else:
        entrypoint_name = "main"
    start.announce(entrypoint_name, mode.value)
    app = start.make_application(draws=mode is not ScreensaverMode.PREVIEW)

    from core.diagnostics.experiment_flags import profile_cpu_admitted

    # Route to appropriate mode
    exit_code = 0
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
            if exit_code != 2:
                start.smooth_timer()
            if exit_code != 2 and profile_cpu_admitted():
                import cProfile

                profiler = cProfile.Profile()
                profiler.enable()
                exit_code = run_screensaver(
                    app,
                    usage_enabled=start.logging_profile.usage,
                    handle_attribution_enabled=start.logging_profile.handle_attribution,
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
                    usage_enabled=start.logging_profile.usage,
                    handle_attribution_enabled=start.logging_profile.handle_attribution,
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
    return start.end(exit_code)


if __name__ == "__main__":
    sys.exit(main())
