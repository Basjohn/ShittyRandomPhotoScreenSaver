"""What a run makes and what it ends, in which order, on every way out (``Docs/Architecture/Application_Kernel.md``).

The order is recorded from the running code: ``main.run_screensaver`` with the real engine, managers, services and Qt's
real loop. Each owner's own class tells the recorder, never the place that calls it, so the lists below hold whoever
makes and ends the owners. Doubles stand in only for what would show something, start a process or read a picture.
"""
from __future__ import annotations

import gc
import sys

import pytest
from PySide6.QtCore import SIGNAL, QCoreApplication, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

import main

SERVICE = "stub.player"

# What a run makes, up to its event loop.
CORE = ["settings", "pause owner", "auto-pause", "events", "resources", "threads", "theme", "settings bridge",
        "workers", "display power", "running apps", "services", "image bans", "pictures", "displays"]
MADE = [*CORE, "image worker", "image worker", "loop recorder", "telemetry", "tray icon", "link helper",
        "memory policy"]

# What outlives the displays, ended once. No new network request before a service gives its own up, no service after
# the threads it asks. AUTO-PAUSE, the settings bridge and the resources end with the process (``cleanup`` ends them).
END = ["-sound analysis", "-telemetry", "-display power", "-running apps", "-workers", "-network", "-services",
       "-a service", "-threads"]
AFTER = ["-memory policy", "-loop recorder"]
STOPPED = ["-displays", *END, "quit: engine_stop", "loop over", *AFTER]       # an exit the engine was asked for
BACKSTOP = ["loop over", *END, *AFTER]                                        # the loop ended by itself

_BRIDGE = SIGNAL("settings_changed(QString,PyObject)")


class _Order(list):
    """The words, in order. The settings bridge is a connection and has no call of its own to wrap: it is looked for at
    each word and stands before the first one that finds it."""

    def __init__(self) -> None:
        super().__init__()
        self.settings = None
        self._bridged = False

    def say(self, word: str) -> None:
        bridged = self.settings is not None and self.settings.receivers(_BRIDGE) > 0
        if bridged != self._bridged:
            self._bridged = bridged
            self.append("settings bridge" if bridged else "-settings bridge")
        self.append(word)


class _Service:
    def __init__(self, order: _Order) -> None:
        self._order = order

    def retire(self) -> None:
        self._order.say("-a service")


_DISPLAY_SIGNALS = {
    "exit_requested": (), "monitors_changed": (int,), "pointer_moved": (), "display_lost": (str,), "displays_kept": (),
    "wake_settled": (), "displays_ready": (int,), "no_display_shown": (int,), "authoritative_first_frames_ready": (int,),
    "startup_reveal_completed": (int,), "transition_completed": (int,), "transition_batch_idle": (),
    "previous_requested": (), "next_requested": (), "save_image_requested": (int,), "ban_image_requested": (int,),
    "clear_image_bans_requested": (), "cycle_transition_requested": (), "settings_requested": (),
    "minimize_requested": (), "settings_target_requested": (str,), "custom_layout_reload_requested": (str, int, object),
    "jedi_mode_requested": (str, str),
}


def _display_manager_class(order: _Order, engines: list, shown: list):
    """One display generation as the engine and its barrier see it; ``shown`` is how many displays it brings up."""

    class Displays(QObject):
        locals().update({name: Signal(*types) for name, types in _DISPLAY_SIGNALS.items()})

        def __init__(self, *, runtime_generation, **_kwargs) -> None:
            super().__init__()
            self._runtime_generation = runtime_generation
            order.say("displays")
            services = engines[0].application_services
            self._lease = services.lease(SERVICE, generation=runtime_generation)
            assert self._lease.service is not None

        def set_random_transition_selection(self, _selection) -> None: ...
        def set_control_hint_memory(self, _modes) -> None: ...
        def set_layout_slot_pictures(self, _pictures) -> None: ...
        def set_process_supervisor(self, _supervisor) -> None: ...

        def apply_pause_state(self, _state, _previous) -> bool:
            return False

        def initialize_displays(self) -> int:
            return shown[0]

        def get_display_count(self) -> int:
            return shown[0]

        def describe_display_states(self) -> list:
            return []

        def collect_runtime_retirement_roots(self):
            return [self], []

        def cleanup(self) -> None:
            order.say("-displays")

        def retire_runtime(self) -> None:
            self.deleteLater()

    return Displays


class _Tray(QObject):
    settings_requested = Signal()
    exit_requested = Signal()
    restore_requested = Signal()

    def __init__(self, app, _icon=None) -> None:
        super().__init__(app)
        _Tray.order.say("tray icon")
        _Tray.last = self


class _Run:
    """One whole run: ``way(run)`` is called by Qt's loop once it turns, and must end it."""

    def __init__(self, monkeypatch, tmp_path, qt_app) -> None:
        self.monkeypatch, self.tmp_path, self.app = monkeypatch, tmp_path, qt_app
        self.order = _Order()
        self.engines: list = []
        self.shown = [1]
        self.exit_after: float | None = None
        self.exit_codes: list[int] = []

    # what tells the recorder ------------------------------------------------------------------------------------------
    def _told(self, owner, method: str, word: str, *, instead=None) -> None:
        original, order = getattr(owner, method), self.order

        def told(*args, **kwargs):
            order.say(word)
            return original(*args, **kwargs) if instead is None else instead(*args, **kwargs)

        self.monkeypatch.setattr(owner, method, told)

    def _install(self) -> None:
        import core.network.bounded_dns as bounded_dns
        import core.sources.image_bans as image_bans
        import engine.application_kernel as application_kernel
        import engine.engine_handlers as engine_handlers
        import engine.runtime_destruction as destruction
        import engine.screensaver_engine as engine_module
        import ui.appearance_selection as appearance
        import ui.system_tray as system_tray
        import widgets.spotify_visualizer.beat_engine as beat_engine
        from core.application_services import ApplicationServiceDescriptor, ApplicationServices
        from core import application_services
        from core.display_power import DisplayPowerAuthority
        from core.events import EventSystem
        from core.logging import logger as logging_module
        from core.performance.event_loop_recorder import EventLoopStallRecorder
        from core.performance.gc_policy import RuntimeGCPolicy
        from core.performance.usage_sampler import UsageTelemetryService
        from core.process.supervisor import ProcessSupervisor
        from core.resources import ResourceManager
        from core.running_apps import RunningApps
        from core.settings.settings_manager import SettingsManager
        from core.threading import ThreadManager
        from core.windows import reddit_helper_runtime
        from engine.auto_pause import AutoPause
        from engine.pause_owner import PauseOwner

        told, patch, order = self._told, self.monkeypatch.setattr, self.order

        def settings_manager() -> SettingsManager:
            order.settings = SettingsManager(organization="Test", application="LifeOrder",
                                             storage_base_dir=self.tmp_path)
            order.settings.set("input.interaction_mode", True)      # with it the run has a tray icon
            order.say("settings")
            return order.settings

        patch(main, "SettingsManager", settings_manager)
        patch(application_kernel, "SettingsManager", _never("a second settings manager"))
        patch("core.sources.readiness.has_image_sources", lambda _settings: True)
        patch(logging_module, "_PERF_METRICS_ENABLED", True)
        patch(application_services, "APPLICATION_SERVICE_CATALOG", (
            ApplicationServiceDescriptor(name=SERVICE, available=lambda: True, factory=lambda: _Service(order)),))

        # made
        told(PauseOwner, "__init__", "pause owner")
        told(AutoPause, "__init__", "auto-pause")
        told(EventSystem, "__init__", "events")
        told(ResourceManager, "set_app_shared", "resources")
        told(ThreadManager, "set_app_shared", "threads")
        told(image_bans.ImageBanStore, "__init__", "image bans")
        told(appearance, "activate_persisted_appearance", "theme")
        told(ProcessSupervisor, "__init__", "workers")
        told(DisplayPowerAuthority, "start", "display power")
        told(RunningApps, "start", "running apps")
        told(ApplicationServices, "__init__", "services")
        told(ProcessSupervisor, "start", "image worker", instead=lambda *_a: True)
        told(EventLoopStallRecorder, "start", "loop recorder")
        told(UsageTelemetryService, "start", "telemetry", instead=lambda *_a: True)
        told(RuntimeGCPolicy, "start", "memory policy")
        patch(main, "_schedule_runtime_reddit_helper_session", lambda _engine: order.say("link helper"))
        _Tray.order = order
        patch(system_tray, "ScreensaverTrayIcon", _Tray)

        # ended
        told(AutoPause, "close", "-auto-pause")
        told(beat_engine.BeatEngineRegistry, "clear", "-sound analysis")
        told(UsageTelemetryService, "stop", "-telemetry", instead=lambda *_a: None)
        told(DisplayPowerAuthority, "retire", "-display power")
        told(RunningApps, "close", "-running apps")
        told(ProcessSupervisor, "shutdown", "-workers")
        told(bounded_dns, "close_network_admission", "-network", instead=lambda: None)
        told(ApplicationServices, "retire_all", "-services")
        told(ThreadManager, "shutdown", "-threads")
        told(ResourceManager, "cleanup_all", "-resources")
        told(RuntimeGCPolicy, "stop", "-memory policy")
        told(EventLoopStallRecorder, "stop", "-loop recorder")
        quit_loop = destruction.request_application_quit

        def asked_to_quit(reason: str) -> bool:
            order.say(f"quit: {reason}")
            return quit_loop(reason)

        patch(destruction, "request_application_quit", asked_to_quit)
        patch(engine_handlers, "request_application_quit", destruction.request_application_quit)
        patch(reddit_helper_runtime, "clear_session_ticket", lambda **_kwargs: False)

        def leave(code: int = 0) -> None:                  # the failing routes' QCoreApplication.exit(code)
            order.say(f"exit {code}")
            self.exit_codes.append(code)
            self.app.quit()

        patch(destruction.QCoreApplication, "exit", staticmethod(leave))

        # the engine, its pictures doubled
        def build(*args, **kwargs):
            engine = engine_class(*args, **kwargs)
            self.engines.append(engine)
            patch(engine, "_initialize_image_sources", lambda: order.say("pictures") or True)
            patch(engine, "_start_rss_background_refresh_if_needed", lambda: None)
            patch(engine, "_show_next_image", lambda **_kwargs: True)
            patch(engine, "_arm_replacement_watchdog", lambda label=None: None)
            patch("core.settings.display_selection.resolve_monitor_numbers", lambda _settings: frozenset({1}))
            return engine

        engine_class = engine_module.ScreensaverEngine
        patch(main, "ScreensaverEngine", build)
        patch(engine_module, "DisplayManager", _display_manager_class(order, self.engines, self.shown))
        patch(main, "_message_box_class", lambda: _Message)
        patch(main, "run_config", lambda _app: order.say("Settings alone") or 7)

    # the run ----------------------------------------------------------------------------------------------------------
    def __call__(self, way) -> int:
        self._install()
        late: list = []

        def loop() -> int:
            self.order.say("event loop")
            QTimer.singleShot(0, lambda: way(self))
            deadline = QTimer()
            deadline.setSingleShot(True)
            deadline.timeout.connect(lambda: (late.append(True), self.app.quit()))
            deadline.start(20_000)
            code = QApplication.exec()
            deadline.stop()
            self.order.say("loop over")
            return self.exit_codes[-1] if self.exit_codes else code

        self.monkeypatch.setattr(self.app, "exec", loop, raising=False)
        policy = self.app.quitOnLastWindowClosed()
        try:
            return main.run_screensaver(self.app, usage_enabled=True, exit_after_seconds=self.exit_after)
        finally:
            self.app.setQuitOnLastWindowClosed(policy)
            assert not late, f"the run did not end: {self.order}"

    @property
    def engine(self):
        return self.engines[0]

    @property
    def made(self) -> list[str]:
        """What was made before the loop began."""
        return self.order[:self.order.index("event loop")]

    @property
    def ended(self) -> list[str]:
        """What ended from the loop's begin on."""
        return self.order[self.order.index("event loop") + 1:]


def _never(what: str):
    def refuse(*_args, **_kwargs):
        raise AssertionError(what)
    return refuse


class _Message:
    class Icon:
        Warning = 0

    def __init__(self, *_args) -> None: ...
    def windowFlags(self) -> int:
        return 0

    def setWindowFlags(self, _flags) -> None: ...
    def raise_(self) -> None: ...
    def activateWindow(self) -> None: ...
    def accept(self) -> None: ...
    def exec(self) -> None: ...
    critical = staticmethod(_never("the run raised"))


@pytest.fixture
def run(monkeypatch, tmp_path, qt_app):
    enabled = gc.isenabled(), gc.get_threshold()
    made = _Run(monkeypatch, tmp_path, qt_app)
    yield made
    for engine in made.engines:                             # what a failed start leaves to the interpreter's end
        engine._terminal_shutdown_requested = True
        if engine.thread_manager is not None:
            engine.cleanup()
        barrier = engine._pending_runtime_destruction_barrier
        if barrier is not None:                             # its continuation would quit the next test's loop
            barrier.cancel_for_terminal_shutdown()
    QCoreApplication.processEvents()
    gc.enable() if enabled[0] else gc.disable()
    gc.set_threshold(*enabled[1])


def _settings_open(r, then) -> None:
    from engine import engine_handlers
    from ui.settings_dialog import SettingsDialog

    r.monkeypatch.setattr(SettingsDialog, "show", lambda _dialog: QTimer.singleShot(0, then))
    engine_handlers.on_settings_requested(r.engine)


def _displays_change(r) -> None:
    r.engine._on_monitors_changed(2)


def _exit_during_a_rebuild(r) -> None:
    _displays_change(r)
    assert "-displays" in r.order and not r.engine._running
    r.engine.stop()


def _exit_after_a_rebuild(r) -> None:
    if "-displays" not in r.order:
        _displays_change(r)
    if r.engine._running and r.order.count("displays") == 2:
        r.order.say("rebuilt")
        r.engine.stop()
    else:
        QTimer.singleShot(5, lambda: _exit_after_a_rebuild(r))


def _exit_paused(r) -> None:
    from engine.pause_owner import PAUSE_USER

    r.engine.pause_owner.set_reason(PAUSE_USER, True)
    assert r.engine.pause_owner.state.work_held
    r.engine.stop()


def _teardown_fails(r) -> None:
    r.monkeypatch.setattr(type(r.engine.display_manager), "cleanup", _never("no teardown"))
    _displays_change(r)


def _replacement_fails(r) -> None:
    r.shown[0] = 0
    _displays_change(r)


def _session_ends(r) -> None:
    """Windows tells every window; Qt then leaves the loop by itself. Elsewhere the same bare quit."""
    if sys.platform != "win32":
        r.app.quit()
        return
    import ctypes

    from PySide6.QtWidgets import QWidget

    window = QWidget()                                      # never shown
    send = ctypes.WinDLL("user32").SendMessageW
    send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    assert send(int(window.winId()), 0x0011, 0, 0)          # WM_QUERYENDSESSION
    send(int(window.winId()), 0x0016, 1, 0)                 # WM_ENDSESSION


WAYS_OUT = {
    "the engine is stopped": (lambda r: r.engine.stop(), STOPPED),
    "the tray's Exit": (lambda r: _Tray.last.exit_requested.emit(), STOPPED),
    "stopped twice": (lambda r: (r.engine.stop(), r.engine.stop()), STOPPED),
    "no display shows": (lambda r: r.engine._on_no_display_shown(0), STOPPED),
    "paused": (_exit_paused, STOPPED),
    # Settings leaves the theme alone; the word is its own look at the stored one.
    "Settings open": (lambda r: _settings_open(r, r.engine.stop), ["theme", *STOPPED]),
    "displays being rebuilt": (_exit_during_a_rebuild, STOPPED),
    "displays rebuilt": (_exit_after_a_rebuild, ["-displays", "displays", "pictures", "rebuilt", *STOPPED]),
    "the session ends": (_session_ends, BACKSTOP),
    "the rebuild fails": (_replacement_fails,
                          ["-displays", "displays", "quit: replacement_initialize_failed", *BACKSTOP]),
}


@pytest.mark.parametrize("way", WAYS_OUT)
def test_a_run_makes_and_ends_everything_in_one_order(run, way):
    leave, ended = WAYS_OUT[way]
    assert run(leave) == 0
    assert run.made == MADE
    assert run.ended == ended


def test_the_timed_exit_is_a_stop(run):
    run.exit_after = 0.05
    assert run(lambda _r: None) == 0
    assert (run.made, run.ended) == (MADE, STOPPED)


def test_the_timed_exit_outlives_a_rebuild(run):
    run.exit_after = 0.4
    assert run(_displays_change) == 0
    assert (run.made, run.ended) == (MADE, ["-displays", "displays", "pictures", *STOPPED])


def test_a_failed_teardown_leaves_with_an_error_and_ends_everything_after_the_loop(run):
    assert run(_teardown_fails) == 1
    assert run.ended == ["exit 1", *BACKSTOP]


def test_a_failed_settings_teardown_gives_the_services_up_before_the_loop_ends(run):
    """Nobody can vouch for the display that would not go: the services let go at once, the rest follows the loop."""
    from engine.engine_handlers import _exit_after_lifecycle_failure

    assert run(lambda r: _exit_after_lifecycle_failure(r.engine, "settings_teardown_failed")) == 1
    ended = [word for word in END if word != "-a service"]
    assert run.ended == ["-services", "-a service", "exit 1", "loop over", *ended, *AFTER]


def test_cleanup_ends_the_settings_bridge_and_auto_pause_too(run):
    """``engine.cleanup()``: the way out of a caller without a loop. The stop it began finds everything ended."""
    assert run(lambda r: r.engine.cleanup()) == 0
    assert run.ended[:9] == ["-settings bridge", "-auto-pause", "-displays", "-display power", "-running apps",
                             "-services", "-a service", "-threads", "-resources"]


@pytest.mark.parametrize("fails", ["initialize", "start"])
def test_a_failed_start_ends_only_the_running_sign_and_opens_settings(run, fails):
    """The Dashboard waits for that sign; the rest is left to the end of the process, which is Settings alone now."""
    if fails == "initialize":
        run.shown[0] = 0
        made = CORE
    else:
        from engine.screensaver_engine import ScreensaverEngine

        run.monkeypatch.setattr(ScreensaverEngine, "_rss_startup_image_pending", _never("no start"))
        made = [*CORE, "image worker", "image worker"]
    assert run(_never("no loop")) == 7
    assert run.order == [*made, "-running apps", "Settings alone"]
