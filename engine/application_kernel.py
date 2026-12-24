"""The application kernel: what a run makes once and ends once, whatever shows meanwhile.

Displays come and go during a run, and the music player's window will too; the settings, events, threads, worker
processes, services, pause reasons, display power and the sign that this app runs stay. One plain object holds them.
Who shows something (the screensaver engine today) is given the kernel. Order: ``Docs/Architecture/Application_Kernel.md``.

This module stays light: no display, picture, source or transition is imported here or by what the kernel makes
(``tests/test_application_kernel.py``). GUI thread only.
"""
from __future__ import annotations

import os
import sys
from typing import Callable, Mapping

from core import application_services
from core.dashboard import is_dashboard_build
from core.display_power import DisplayPowerAuthority
from core.events import EventSystem
from core.logging.logger import get_log_dir, get_logger, is_perf_metrics_enabled
from core.process.supervisor import ProcessSupervisor
from core.resources import ResourceManager
from core.running_apps import SCREENSAVER, RunningApps
from core.settings import SettingsManager
from core.settings.storage_paths import detect_current_profile
from core.threading import ThreadManager
from core.user_activity import system_idle_seconds, watch_user_activity
from engine.auto_pause import AutoPause
from engine.pause_owner import PAUSE_MINIMIZED, PAUSE_SAVER, PauseOwner
from rendering.runtime_input import note_auto_resume, note_display_power

logger = get_logger(__name__)


def screen_key_present(key: str) -> bool:
    """Whether a screen with this presence key (``screen_presence_key``) is in the screen list now."""
    from PySide6.QtGui import QGuiApplication

    from rendering.custom_layout_contract import get_screen_signature, screen_presence_key

    return any(screen_presence_key(get_screen_signature(screen)) == key for screen in QGuiApplication.screens())


class ApplicationKernel:
    def __init__(self, settings_manager: SettingsManager | None = None) -> None:
        self.settings_manager = settings_manager
        self.event_system: EventSystem | None = None
        self.resource_manager: ResourceManager | None = None
        self.thread_manager: ThreadManager | None = None
        self.process_supervisor: ProcessSupervisor | None = None
        self.display_power: DisplayPowerAuthority | None = None
        self.running_apps: RunningApps | None = None
        self.application_services: application_services.ApplicationServices | None = None
        self._settings_bridge = None            # (signal, slot) of the store's change connection, to disconnect it
        self.ended = False
        self.usage_telemetry = None
        self.event_loop_recorder = None
        self.gc_policy = None
        self.tray_icon = None
        # Every pause reason and the display power compose in the one owner; what is live on the screens is its sink.
        self.pause_owner = PauseOwner()
        # AUTO-PAUSE and Auto-Resume: the triggers enter through the owner, the counters end them as a click on Pause
        # would; the settings are read when evaluated.
        self.auto_pause = AutoPause(
            self.pause_owner, lambda key: self.settings_manager.get(key),
            schedule=self._schedule_auto_pause_deadline,
            activity=system_idle_seconds,       # the PC's own idle time, asked at the idle deadline (decision 18)
            present=screen_key_present,         # a lost display's return (decision 19)
            watch=watch_user_activity,          # the next input on the PC while an automatic pause holds (decision 20)
            input_taken=note_auto_resume,       # and that input does nothing else
            settle=self._begin_wake_settle,     # what ends a pause at a wake waits for the displays (decision 20)
        )

    # made -------------------------------------------------------------------------------------------------------------
    def start(self, *, on_display_power: Callable[[bool, int], None] | None = None) -> None:
        """Make it all, once. ``on_display_power(on, generation)`` hears the displays' power in the kernel's place and
        hands it on (``apply_display_power``): the engine's rotation goes by the same edge."""
        self.event_system = EventSystem()
        self.resource_manager = ResourceManager()
        ResourceManager.set_app_shared(self.resource_manager)
        self.thread_manager = ThreadManager(resource_manager=self.resource_manager, terminal_owner=True)
        ThreadManager.set_app_shared(self.thread_manager)
        if self.settings_manager is None:
            self.settings_manager = SettingsManager()
        self._activate_theme()
        self._bridge_settings()
        self.process_supervisor = ProcessSupervisor(resource_manager=self.resource_manager,
                                                    settings_manager=self.settings_manager,
                                                    event_system=self.event_system)
        self._start_display_power(on_display_power or self.apply_display_power)
        self._start_running_apps()
        self._start_application_services()
        logger.info("[LIFECYCLE] Application kernel started")

    def _activate_theme(self) -> None:
        """Before any window: retained Quick families read theme colours only when they are built or configured."""
        try:
            from ui.appearance_selection import activate_persisted_appearance

            activate_persisted_appearance(self.settings_manager)
        except Exception:       # the compiled Default Dark stays
            logger.warning("Failed to activate the stored Appearance Theme", exc_info=True)

    def _bridge_settings(self) -> None:
        """A changed setting is an event from here on."""
        def on_changed(key: str, value: object) -> None:
            self.auto_pause.on_setting_changed(key, value)
            if self.event_system:
                self.event_system.publish("settings.changed", {"key": key, "value": value})

        self.settings_manager.settings_changed.connect(on_changed)
        self._settings_bridge = (self.settings_manager.settings_changed, on_changed)

    def _start_display_power(self, hear: Callable[[bool, int], None]) -> None:
        authority = DisplayPowerAuthority()
        authority.power_changed.connect(hear)
        authority.start(thread_manager=self.thread_manager)
        self.display_power = authority
        # The pause owner starts from the authority's truth (displays built while the power is off start paused).
        self.pause_owner.set_display_power(bool(authority.is_on), generation=int(authority.generation))

    def _start_running_apps(self) -> None:
        """Say to our other apps that this one runs, and hear of theirs. The Dashboard pauses while a Screensaver runs:
        one Visualizer and one listener at a time (operator, 23 Dec)."""
        self.running_apps = RunningApps(detect_current_profile())
        self.running_apps.changed.connect(self._on_running_apps_changed)
        self.running_apps.start()

    def _start_application_services(self) -> None:
        """Only the declared services whose product gate is open; the first lease creates one."""
        registry = application_services.ApplicationServices()
        registry.register_catalog(application_services.APPLICATION_SERVICE_CATALOG)
        self.application_services = registry

    # heard ------------------------------------------------------------------------------------------------------------
    def _on_running_apps_changed(self, _role: str) -> None:
        """Heard whatever the engine is doing, a rebuild included: the pause owner keeps the reason for the displays that
        come, and a saver's end missed here would leave them paused for good."""
        apps = self.running_apps
        if apps is not None and is_dashboard_build():
            self.pause_owner.set_reason(PAUSE_SAVER, apps.is_running(SCREENSAVER))

    def apply_display_power(self, on: bool, generation: int) -> None:
        """The console displays went off or on: what is live is paused or resumed through the pause owner, and the shared
        clock ticker with it. A stale edge (a newer one was heard) changes nothing."""
        authority = self.display_power
        if authority is None or int(generation) != authority.generation:
            return
        note_display_power(bool(on))                    # the key or click that wakes the displays only wakes them
        if on:
            self.auto_pause.settle_before_wake()        # a trigger due in the dark is decided before the wake is applied
        self.pause_owner.set_display_power(bool(on), generation=int(generation))
        from widgets.clock_ticker import get_global_clock_ticker

        get_global_clock_ticker().set_display_power_suspended(not on)

    def _begin_wake_settle(self) -> bool:
        """On what is live now; a replaced display generation's settle went with it."""
        begin: Callable[[], bool] | None = getattr(self.pause_owner.sink, "begin_wake_settle", None)
        return begin is not None and begin()

    def _schedule_auto_pause_deadline(self, seconds: float, callback):
        """AUTO-PAUSE's one single-shot deadline (a ``QTimer`` through the ThreadManager); +1 ms so a coarse timer that
        fires a hair early still finds the deadline passed (or re-arms for the sliver)."""
        manager = self.thread_manager
        return None if manager is None else manager.single_shot(int(seconds * 1000) + 1, callback)

    # a run ------------------------------------------------------------------------------------------------------------
    def start_event_loop_recorder(self, app) -> None:
        """``--perf``: how late the event loop turns, from here to its end."""
        if not is_perf_metrics_enabled():
            return
        try:
            from core.performance.event_loop_recorder import EventLoopStallRecorder

            recorder = EventLoopStallRecorder(parent=app)
            recorder.start()
            self.event_loop_recorder = recorder
        except Exception:
            logger.exception("[PERF] Failed to start event-loop lateness recorder")

    def start_usage_telemetry(self, resource_fields: Callable[[], Mapping[str, object]], *,
                              handle_attribution: bool = False) -> None:
        """``--usage``: the process's load, sampled seldom. ``resource_fields()``, asked on a worker thread, adds what the
        one who shows something holds."""
        def snapshot() -> dict[str, object]:
            fields = dict(resource_fields())
            supervisor = self.process_supervisor
            if supervisor is not None:
                fields.update(supervisor.get_image_worker_usage_snapshot())
                # The engine worker's PID (no OS query): the sampler labels its CPU, memory and threads.
                fields.update(supervisor.get_visualizer_worker_usage_snapshot())
            return fields

        try:
            from core.build_profile import is_diagnostic_build
            from core.performance.usage_sampler import UsageTelemetryService

            handles = None
            if handle_attribution and os.name == "nt":
                from core.performance.windows_handle_attribution import WindowsHandleAttributionSidecar

                # Diagnostic runs need enough type samples to explain a ~one-handle-per-image leak in minutes, not another
                # soak.
                handles = WindowsHandleAttributionSidecar(get_log_dir(),
                                                          interval_s=30.0 if is_diagnostic_build() else 60.0)
            if self.thread_manager is None:
                raise RuntimeError("ThreadManager unavailable")
            self.usage_telemetry = UsageTelemetryService(self.thread_manager, resource_snapshot_provider=snapshot,
                                                         handle_attribution_sidecar=handles)
            if not self.usage_telemetry.start():
                raise RuntimeError("usage telemetry declined startup")
        except Exception:
            logger.exception("[USAGE] Failed to start whole-process telemetry")

    def show_tray(self, app, *, open_settings: Callable[[], None], stop: Callable[[], None],
                  restore: Callable[[], None]) -> None:
        """The app's one tray icon. Its Exit is the run's own ``stop``, which leaves the loop once everything has retired;
        Restore shows only while the ``minimized`` reason holds."""
        def guarded(route: Callable[[], None], what: str) -> Callable[[], None]:
            def call() -> None:
                try:
                    route()
                except Exception:
                    logger.exception("[TRAY] %s failed", what)
            return call

        def on_exit() -> None:
            self._stop_or_quit(stop, "tray_exit_stop_failed")

        def on_reason(reason: str, active: bool) -> None:
            if reason == PAUSE_MINIMIZED:
                tray.set_restorable(active)

        try:
            from ui.system_tray import ScreensaverTrayIcon

            tray = ScreensaverTrayIcon(app, app.windowIcon())
        except Exception:
            logger.debug("Failed to create system tray icon", exc_info=True)
            return
        tray.settings_requested.connect(guarded(open_settings, "Settings"))
        tray.exit_requested.connect(on_exit)
        tray.restore_requested.connect(guarded(restore, "Restore"))
        self.pause_owner.observe(on_reason)
        self.tray_icon = tray

    @staticmethod
    def _stop_or_quit(stop: Callable[[], None], reason: str) -> None:
        """A run's stop quits once its windows have retired; only a stop that fails is followed by a bare quit."""
        try:
            stop()
        except Exception:
            logger.exception("[LIFECYCLE] Stop failed; quitting reason=%s", reason)
            from engine.runtime_destruction import request_application_quit

            request_application_quit(reason)

    def _arm_exit_after(self, seconds: float, stop: Callable[[], None]) -> None:
        """``--exit-after``: ask for the run's normal stop once, ``seconds`` from now."""
        def due() -> None:
            logger.info("[AUTO_EXIT] Deadline reached after %.3f s; requesting normal terminal shutdown", float(seconds))
            self._stop_or_quit(stop, "cli_exit_after_stop_failed")

        ThreadManager.single_shot(int(round(float(seconds) * 1000.0)), due)     # no display generation's: a rebuild keeps it
        logger.info("[AUTO_EXIT] Armed normal terminal shutdown after %.3f s", float(seconds))

    def run(self, app, *, stop: Callable[[], None], loop_left: Callable[[], object],
            exit_after_seconds: float | None = None) -> int:
        """The event loop; its exit code. ``stop()`` is the run's normal end, asked for after ``exit_after_seconds``.

        However the loop is left, the kernel has ended when this returns. If no stop has ended it (a bare
        ``QCoreApplication.exit``, Windows' end of the session), ``loop_left()`` first lets go of what still waited for
        the loop."""
        # Thresholds and watching only: Qt Quick owns the drawing, so nothing collects by the frame. The engine has the
        # policy freeze each display generation at its reveal and thaw it before it goes.
        from core.performance.gc_policy import RuntimeGCPolicy

        self.gc_policy = RuntimeGCPolicy()
        self.gc_policy.start()
        if exit_after_seconds is not None:
            self._arm_exit_after(exit_after_seconds, stop)
        try:
            return app.exec()
        finally:
            for what, step in (("end of the kernel", lambda: self._end_after_the_loop(loop_left)),
                               ("memory policy", self.gc_policy.stop),
                               ("event-loop recorder", self._stop_event_loop_recorder)):
                try:
                    step()
                except Exception:
                    logger.exception("[LIFECYCLE] After the event loop: %s failed", what)

    def _end_after_the_loop(self, loop_left: Callable[[], object]) -> None:
        if not self.ended:
            logger.warning("[LIFECYCLE] Event loop ended without terminal finalization; ending the kernel")
            try:
                loop_left()
            finally:
                self.end(reason="event_loop_exit_backstop")

    def _stop_event_loop_recorder(self) -> None:
        recorder, self.event_loop_recorder = self.event_loop_recorder, None
        if recorder is not None:
            recorder.stop()

    # ended ------------------------------------------------------------------------------------------------------------
    def stop_listening(self) -> None:
        """A changed setting and AUTO-PAUSE's timers reach nothing any more (once; both began with ``start``)."""
        bridge, self._settings_bridge = self._settings_bridge, None
        if bridge is None:
            return
        try:
            bridge[0].disconnect(bridge[1])
        except (RuntimeError, TypeError):
            pass
        self.auto_pause.close()

    def end(self, *, reason: str) -> bool:
        """The run is over: end what outlived the displays, in one fixed order and once. Whether this call did it.

        After the displays are gone, before the event loop is left; or after it, when it ended by itself (the backstop).
        The settings bridge, AUTO-PAUSE and the resources stay for the process to take with it."""
        if self.ended:
            return False
        self.ended = True
        logger.info("[LIFECYCLE] Ending the application kernel reason=%s", reason)
        # A run that never listened never loaded the beat engine, and ending does not load it.
        beat_engine = sys.modules.get("widgets.spotify_visualizer.beat_engine")
        if beat_engine is not None:
            try:
                beat_engine.BeatEngineRegistry.get_instance().clear()       # force-stops its audio worker
            except Exception:
                logger.debug("Beat engine force-stop failed", exc_info=True)
        # The sampler works on the kernel's threads and goes before them. It runs through a Settings visit, so that a
        # profiling run has no gap.
        telemetry, self.usage_telemetry = self.usage_telemetry, None
        if telemetry is not None:
            try:
                telemetry.stop()
            except Exception:
                logger.debug("[USAGE] Failed to stop usage telemetry", exc_info=True)
        self._retire_display_power()
        # Nothing shows and nothing listens any more: a Dashboard this Screensaver paused goes on now, not after the
        # seconds the workers and the threads may take to end.
        self.retire_running_apps()
        if self.process_supervisor is not None:
            try:
                self.process_supervisor.shutdown()
            except Exception:
                logger.warning("ProcessSupervisor shutdown failed", exc_info=True)
        if self.thread_manager is not None:
            # Network lookups in progress return at once and new ones are refused, so no IO worker waits for a stalled
            # DNS server, and no service either.
            from core.network.bounded_dns import close_network_admission

            close_network_admission()
        self.retire_application_services(reason=reason)
        if self.thread_manager is not None:
            # wait=True joins the threads here, within the timeout. One that runs on is NOT killed at the process's end:
            # the pool's threads are no daemons, the interpreter joins them, and a stuck one keeps the process alive after
            # the app has visibly closed. So network work is bounded at its own transport (bounded DNS, socket timeouts);
            # never weaken this wait instead.
            try:
                if self.thread_manager.shutdown(wait=True, timeout=5.0) is False:
                    raise RuntimeError("ThreadManager still has executing compute-lane work")
            except Exception:
                logger.warning("ThreadManager shutdown failed", exc_info=True)
        logger.info("[LIFECYCLE] Application kernel ended")
        return True

    def cleanup(self) -> None:
        """The other way out: for a caller without an event loop, that goes on living without the kernel."""
        self.stop_listening()
        self._retire_display_power()
        self.retire_running_apps()
        self.retire_application_services(reason="cleanup")
        if self.thread_manager is not None:
            try:
                self.thread_manager.shutdown()
            except Exception:
                logger.warning("ThreadManager.shutdown() failed during cleanup", exc_info=True)
        if self.resource_manager is not None:
            try:
                self.resource_manager.cleanup_all()
            except Exception:
                logger.warning("ResourceManager.cleanup_all() failed during cleanup", exc_info=True)

    def _retire_display_power(self) -> None:
        """Before the threads: its Linux listener is one of them."""
        if self.display_power is not None:
            try:
                self.display_power.retire()
            except Exception:
                logger.warning("Display power authority retirement failed", exc_info=True)

    def retire_running_apps(self) -> None:
        """This app is gone for our others (idempotent). Also for a start that failed: nothing shows, so nobody waits."""
        apps, self.running_apps = self.running_apps, None
        if apps is not None:
            try:
                apps.close()
            except Exception:
                logger.warning("Retiring the running-apps sign failed", exc_info=True)

    def retire_application_services(self, *, reason: str) -> None:
        """Every service, once, newest first. A display's or a Settings visit's end only revokes its own leases."""
        if self.application_services is not None:
            try:
                self.application_services.retire_all(reason=reason)
            except Exception:
                logger.warning("Application service retirement failed", exc_info=True)
