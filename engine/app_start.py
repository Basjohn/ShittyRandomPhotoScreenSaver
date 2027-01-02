"""The start and the end of every program of ours that draws: the Screensaver, the Dashboard and the music player.

What each of them sets up before it shows anything, and puts away again, is the same and stands here once. The program's
own file says what it is, decides what it runs, and calls in this order (``tests/test_app_start.py`` records it):

    before_qt()                             before anything of Qt or numpy is imported
    start = AppStart(sys.argv, name=...)    logs, traces and the capture of crashes
    start.announce(entrypoint, mode)        what runs, and that it may play its own sounds
    app = start.make_application()          scale, graphics, the application and what all its windows share
    start.smooth_timer()                    only for a run that draws
    code = start.end(code)                  the other way round, and the last line of the log

This module loads no engine, no picture source and nothing of a screensaver: the player has none of it. Nor does
importing it load Qt, so that ``before_qt`` can still come first, or our logs. They bring the process's last act with
them, and that has to be registered after Qt's own exit handler (``_open_logs``).
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from core.build_profile import get_build_flavour, is_compiled_runtime

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication

logger = logging.getLogger(__name__)


def before_qt() -> None:
    """What numpy and Qt read once, as they are loaded: the size of the thread pools, the render loop, the QML root."""
    from core.native_threads import configure_native_thread_pools

    configure_native_thread_pools()
    from rendering.quick.bootstrap import configure_quick_environment

    configure_quick_environment()


class AppStart:
    """One run of one program, from its logs to its last line."""

    def __init__(self, argv: list[str], *, name: str, diagnostic_build: bool = False,
                 log_folder: str | None = None) -> None:
        """``log_folder``: a folder of its own below the usual one, for a program that runs beside the others."""
        self.argv = argv
        self.name = name
        self.app: QApplication | None = None
        self._record: Callable[..., None] | None = None             # the diagnostic companion's stages
        self._close_crash_capture: Callable[[], None] | None = None
        fresh = self._open_logs(diagnostic_build, log_folder)
        self._start_frame_trace(diagnostic_build)
        self._capture_qt_messages()
        self._activate_experiments()
        self._capture_crashes(diagnostic_build)
        if fresh is not None:
            logger.info("[FRESH] Cleared %s log files from %s before startup", fresh[1], fresh[0])
        logger.info("=" * 60)
        logger.info("%s Starting", name)
        logger.info("=" * 60)

    # ------------------------------------------------------------------------------------------------- the logs

    def _open_logs(self, diagnostic_build: bool, log_folder: str | None) -> tuple[Path, int] | None:
        # ``--log-dir=<path>`` redirects the log root (harness scratch folders). It must be bound
        # before ``--fresh`` clears the resolved directory, never after, so a harness can never wipe
        # the operator's own logs.
        from core.diagnostics.experiment_flags import parse_experiment_flags

        # Qt before our logs, in every program. Exit handlers run last registered first: ours, then the last act of
        # ``core/process_end.py``, which comes with the logs, then Qt's, which destroys the application. A process that
        # must not unload its libraries (compiles still in the driver, R-314) ends at the last act, before Qt's.
        import PySide6.QtCore  # noqa: F401

        from core.logging import logger as logs

        folder = parse_experiment_flags(self.argv).log_dir or (logs.get_log_dir() / log_folder if log_folder else None)
        if folder:
            logs.set_forced_log_dir(folder)
        fresh = logs.clear_logs_for_fresh_start(diagnostic_build=diagnostic_build) if "--fresh" in self.argv else None
        asked = logs.resolve_logging_bootstrap_profile(self.argv[1:], diagnostic_build=diagnostic_build)
        self.logging_profile = asked
        logs.setup_logging(
            debug=asked.debug,
            verbose=asked.verbose,
            perf=asked.perf,
            usage=asked.usage,
            handle_attribution=asked.handle_attribution,
            viz=asked.viz,
            geo=asked.geo,
            settings_trace=asked.settings_trace,
            lifecycle=asked.lifecycle,
            cache_trace=asked.cache_trace,
            steam_trace=asked.steam_trace,
            feeds_trace=asked.feeds_trace,
            studio_trace=asked.studio_trace,
            diagnostic_build=diagnostic_build,
        )
        self._log_dir = logs.get_log_dir()
        return fresh

    def _start_frame_trace(self, diagnostic_build: bool) -> None:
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
        native_argv = windows_native_command_line_args()
        admission = frame_trace_admission(self.argv[1:], native_argv)
        self._frame_trace = trace = start_frame_trace(self._log_dir, self.argv[1:], native_argv=native_argv)
        if diagnostic_build or trace is not None:
            logger.info(
                "[FRAME_TRACE] admission python_requested=%s native_requested=%s "
                "active=%s stack_requested=%s log_dir=%s",
                admission["python_requested"],
                admission["native_requested"],
                trace is not None,
                admission["stack_requested"],
                self._log_dir,
            )
        if trace is not None:
            logger.info("[FRAME_TRACE] binary path=%s writer_alive=%s", trace.path, trace.describe()["writer_alive"])

    def _capture_qt_messages(self) -> None:
        # Route Qt/QML engine messages (binding TypeErrors, missing properties,
        # shader/component errors) into a bounded, rotating screensaver_qml.log.
        # These emit through Qt's own stderr channel, invisible to the Python log
        # pipeline; capture them always so QML issues are diagnosable from files,
        # not just the console. Console output is preserved.
        try:
            from core.logging.qt_message_capture import install_qt_message_capture

            path = install_qt_message_capture(self._log_dir)
            logger.info("[QT_CAPTURE] QML/Qt message capture active at %s", path or "unavailable")
        except Exception:
            logger.debug("[QT_CAPTURE] Failed to install QML/Qt message capture", exc_info=True)

    def _activate_experiments(self) -> None:
        # Parse the opt-in diagnostic experiment admissions once, here, and activate
        # them deliberately before any engine/visualizer construction so the P1
        # boundary telemetry is admitted (or, in ordinary launches, provably absent).
        # This is a diagnostics resolver, not a product feature gate.
        try:
            from core.diagnostics.experiment_flags import activate_experiment_flags, parse_experiment_flags

            flags = activate_experiment_flags(parse_experiment_flags(self.argv))
            if flags.lifecycle_telemetry_admitted:
                logger.info("[DIAG] Visualizer switch telemetry admitted (abc_drive=%s, viz_switch_telemetry=%s)",
                            flags.abc_drive, flags.viz_switch_telemetry)
        except Exception:
            logger.exception("[DIAG] Failed to activate diagnostic experiment flags")

    def _capture_crashes(self, diagnostic_build: bool) -> None:
        asked_for = bool(not is_compiled_runtime() or self.logging_profile.debug or self.logging_profile.verbose)
        if not (diagnostic_build or asked_for):                 # a release that nobody debugs keeps no such file
            return
        from core.logging.crash_capture import (
            close_diagnostic_crash_capture,
            enable_diagnostic_crash_capture,
            record_diagnostic_stage,
        )

        self._close_crash_capture = close_diagnostic_crash_capture
        path = enable_diagnostic_crash_capture(self._log_dir, allow_runtime_capture=asked_for)
        logger.info("[NATIVE_FAULT_CAPTURE] active=%s path=%s", bool(path), path or "unavailable")
        if diagnostic_build:
            self._record = record_diagnostic_stage
            self.record("main_logging_ready")

    def record(self, stage: str, **facts: Any) -> None:
        """A stage for the Diagnostic build's companion file; nothing in any other."""
        if self._record is not None:
            self._record(stage, **facts)

    # ------------------------------------------------------------------------------------------ the application

    def announce(self, entrypoint: str, mode: str) -> None:
        """Say what runs, and admit it to its own sounds. Only an app itself gets here: a program that is started as a
        worker answers that and returns before it has an ``AppStart``."""
        from core.windows.desktop_context import desktop_name

        desktop = desktop_name()
        logger.info(
            "[STARTUP] entrypoint=%s mode=%s frozen=%s executable=%s build_flavour=%s desktop=%s",
            entrypoint,
            mode,
            is_compiled_runtime(),
            Path(getattr(sys, "executable", "") or "").name or "<unknown>",
            get_build_flavour(),
            desktop,
        )
        # The one place that lets a process play the app's own sounds.
        from core.audio import admission

        admission.admit(desktop)
        self.record("main_mode_parsed", entrypoint=entrypoint, mode=mode)

        # Diagnostic-only: name the exact local Git commit for script/dev debug logs.
        # No-op in compiled builds and when debug logging is off; never derails startup.
        from core.source_head import log_source_head

        log_source_head()

    def make_application(self, *, draws: bool = True) -> QApplication:
        """The application, with everything that has to be true before its first window.

        ``draws=False`` is for a start that shows nothing (Windows' preview, ``/p``). It is no product start, so it
        neither reads the Graphics Backend setting nor reads or keeps the Vulkan start records (it would eat a real
        start's crash record), and it takes the cheapest backend, OpenGL, never a Vulkan instance for nothing."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication

        # Both of these are read by Qt as the application is made.
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        self._configure_graphics(draws)
        self.app = app = QApplication(self.argv)
        from core.screen_labels import follow_screens

        follow_screens(app)     # before anything else listens to the screens: they ask it whose monitor each one is
        self._name_the_application(app)
        self._share_the_icon(app)
        self._limit_picture_decoding()
        logger.info("Qt Application created: %s", app.applicationName())
        self.record("qapplication_created")
        logger.debug("High DPI scaling enabled")

        # Register bundled custom fonts before any widgets are created
        from ui.font_registration import ensure_custom_fonts

        ensure_custom_fonts()
        logger.debug("Custom fonts registered")
        return app

    def _configure_graphics(self, draws: bool) -> None:
        from rendering.quick.bootstrap import configure_quick_graphics

        try:
            # The Graphics Backend setting, read once here (the --graphics-backend= switch overrides it).
            quick = configure_quick_graphics(reason="startup", from_setting=draws, backend=None if draws else "opengl")
        except Exception as exc:
            logger.exception("Failed to configure Qt Quick graphics bootstrap: %s", exc)
            raise
        fmt = quick.surface_format
        logger.info(
            "Qt Quick bootstrap configured (loop=%s, api=%s, gl=%s.%s, "
            "profile=%s, swap=%s, interval=%s, depth=%s, stencil=%s, qml=%s)",
            quick.render_loop,
            quick.graphics_api,
            fmt.majorVersion(),
            fmt.minorVersion(),
            fmt.profile(),
            fmt.swapBehavior(),
            fmt.swapInterval(),
            fmt.depthBufferSize(),
            fmt.stencilBufferSize(),
            quick.qml_root,
        )

    @staticmethod
    def _name_the_application(app: QApplication) -> None:
        """The same names in every program of ours: the two name the folder of the core's compiled pipelines, and under
        others a program would compile all of them again."""
        from versioning import APP_EXE_NAME, APP_VERSION

        app.setApplicationName(APP_EXE_NAME)
        app.setOrganizationName("ShittyRandomPhotoScreenSaver")
        app.setApplicationVersion(APP_VERSION)

    @staticmethod
    def _share_the_icon(app: QApplication) -> None:
        # The application icon (ui/app_icon.py, its one owner) before any window exists, so the taskbar, the tray
        # and every window share it: Qt never reads the executable's embedded icon by itself.
        try:
            from ui.app_icon import application_icon, application_icon_source

            icon = application_icon()
            if icon.isNull():
                logger.warning("[ICON] No application icon found; windows show the default icon")
            else:
                app.setWindowIcon(icon)
                logger.info("[ICON] Application icon from %s", application_icon_source())
        except Exception:
            logger.warning("[ICON] Failed to set the application icon", exc_info=True)

    @staticmethod
    def _limit_picture_decoding() -> None:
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

    def smooth_timer(self) -> None:
        """Windows' timer at 1 ms until the end, for a run that draws (``core/windows/timer_resolution.py``). A run that
        never reaches ``end`` (``sys.exit``, Ctrl+C) needs no cure: Windows takes it back as the process goes."""
        from core.windows import timer_resolution

        if timer_resolution.hold():
            logger.info("Windows timer resolution set to 1ms for smooth animations")
        else:
            logger.debug("Could not set Windows timer resolution (non-Windows or failed)")

    # -------------------------------------------------------------------------------------------------- the end

    def end(self, code: int, *, unsaved_code: int | None = None) -> int:
        """Put everything away and return the exit code: ``code``, or ``unsaved_code``, if one is given, when what was
        changed last is not on the disk. Nothing may be logged after it."""
        from core.windows import timer_resolution

        if timer_resolution.release():
            logger.debug("Windows timer resolution restored to default")
        # Process exit fence for every network family (the kernel closes it earlier
        # on its own exit path; Settings-only runs reach it here). Lookups still in
        # progress return at once, so pool workers joined at interpreter exit are
        # never held by a stalled DNS server.
        from core.network.bounded_dns import close_network_admission

        close_network_admission()

        # Stop the independent binary frame tracer before ordinary logger teardown.
        # It owns no logger handler and therefore has its own explicit durability edge.
        if self._frame_trace is not None:
            from core.performance.frame_trace import close_frame_trace

            logger.info("[FRAME_TRACE] closed metrics=%r", close_frame_trace() or {})

        if not self._save_settings() and unsaved_code is not None:
            code = unsaved_code
        from rendering.quick.bootstrap import leave_compiles_behind

        leave_compiles_behind(code)             # it ends the process with this code, so nothing may change it any more
        logger.info("=" * 60)
        logger.info("%s Exiting (code=%s)", self.name, code)
        logger.info("=" * 60)
        self.record("main_return", exit_code=code)
        self._flush_qt_messages()
        self._close_logs()
        return code

    def _save_settings(self) -> bool:
        """Close the settings' writer. False: what was changed last is not on the disk."""
        from core.settings.persistence import flush_and_close_settings_persistence, terminal_settings_durability_state

        closed = flush_and_close_settings_persistence(timeout=5.0)
        logger.info(
            "[SETTINGS_PERSIST] enqueued=%d coalesced=%d writes=%d failed=%d "
            "high_water=%d lag_avg_ms=%.3f lag_max_ms=%.3f write_avg_ms=%.3f "
            "write_max_ms=%.3f flush_max_ms=%.3f close_ms=%.3f timed_out=%s",
            int(closed.get("enqueued", 0)),
            int(closed.get("coalesced", 0)),
            int(closed.get("writes_completed", 0)),
            int(closed.get("writes_failed", 0)),
            int(closed.get("queue_high_water", 0)),
            float(closed.get("writer_lag_avg_ms", 0.0)),
            float(closed.get("writer_lag_max_ms", 0.0)),
            float(closed.get("write_avg_ms", 0.0)),
            float(closed.get("write_max_ms", 0.0)),
            float(closed.get("flush_max_ms", 0.0)),
            float(closed.get("close_duration_ms", 0.0)),
            bool(closed.get("close_timed_out", False)),
        )
        state = terminal_settings_durability_state(closed)
        if state == "failed":
            logger.warning("[SETTINGS_PERSIST] Terminal durability boundary was not clean: %r", closed)
            self.record(
                "settings_persistence_close_failure",
                queue_depth=closed.get("queue_depth", 0),
                writes_failed=closed.get("writes_failed", 0),
                close_timed_out=closed.get("close_timed_out", False),
                last_submitted_revision=closed.get("last_submitted_revision", 0),
                last_durable_revision=closed.get("last_durable_revision", 0),
            )
        elif state == "recovered":
            logger.warning(
                "[SETTINGS_PERSIST] Historical write failure recovered; final state is durable "
                "(failed=%d submitted_revision=%d durable_revision=%d)",
                int(closed.get("writes_failed", 0)),
                int(closed.get("last_submitted_revision", 0)),
                int(closed.get("last_durable_revision", 0)),
            )
        return state != "failed"

    @staticmethod
    def _flush_qt_messages() -> None:
        # Qt/QML diagnostics are a separate direct sidecar. Snapshot + flush them
        # while ordinary logging is still alive so the main log records whether the
        # process observed any Qt/QML messages. The capture itself remains installed
        # until atexit so QApplication/Qt teardown can still emit into the sidecar.
        try:
            from core.logging.qt_message_capture import flush_qt_message_capture, get_qt_message_capture_metrics

            seen = get_qt_message_capture_metrics()
            levels = seen.get("counts_by_level", {})
            logger.info(
                "[QT_CAPTURE] pre-exit snapshot session=%s messages=%d "
                "warning=%d error=%d critical=%d write_errors=%d path=%s",
                seen.get("session_id") or "-",
                int(seen.get("message_count", 0)),
                int(levels.get("WARNING", 0)),
                int(levels.get("ERROR", 0)),
                int(levels.get("CRITICAL", 0)),
                int(seen.get("write_errors", 0)),
                seen.get("path") or "unavailable",
            )
            if not flush_qt_message_capture():
                logger.warning("[QT_CAPTURE] Sidecar flush failed before ordinary log close")
        except Exception:
            logger.debug("[QT_CAPTURE] Pre-exit snapshot failed", exc_info=True)

    def _close_logs(self) -> None:
        # Flush ordinary telemetry before final close so every out-of-process
        # diagnostic/parser sees a complete terminal record. Production teardown
        # must never import or execute tools: parsers consume logs after the app
        # exits and therefore cannot change runtime/exit semantics.
        from core.logging.logger import flush_and_close_logging, flush_logging

        if not flush_logging():
            self.record("ordinary_logging_pre_close_flush_timeout")
        closed = flush_and_close_logging()
        if closed.get("flush_timed_out"):
            self.record("ordinary_logging_flush_timeout", queue_depth=closed.get("queue_depth", 0),
                        writer_alive=closed.get("writer_alive", False))
        if self._close_crash_capture is not None:
            self._close_crash_capture()
