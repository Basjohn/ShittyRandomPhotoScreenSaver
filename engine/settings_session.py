"""The Dashboard's live Settings session (plan L1): Settings opens over the running display generation.

Today's route (``engine_handlers.on_settings_requested``) stops the engine, destroys every display window, builds
Settings inside ``QDialog.exec()`` and rebuilds the whole runtime at close. A session keeps the display generation
alive instead:

* open  -> build the dialog (an asynchronous ``show()``, no ``exec()``), own it by a display window, PARK the Visualizer
  (reason ``settings_session``: no tick, no GPU render, no capture lease, its last frame stays), observe the store;
* close -> the dialog's ``finished`` defers one GUI turn (R-53/56/59: never retire inside the frame it ends), retires
  only the dialog's QObject tree behind a ``RuntimeDestructionBarrier``, and then either
    - nothing with a runtime consumer changed: collect the dialog's garbage once, resume the Visualizer; or
    - something changed (or the sources changed): today's full stop and rebuild (``_restart_after_settings_dialog_
      destroyed``), unchanged.

One session per engine (``engine._settings_session``), one dialog, one generation key (``dialog_generation``) for its
callbacks and service leases. Legacy stays for ``/s``, CONFIG and every build that is not the Dashboard.
"""
from __future__ import annotations

import time
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import QCoreApplication, QObject

from core.logging.logger import get_logger
from core.settings.session_changes import (
    keys_needing_runtime_rebuild,
    outside_store_change_mark,
    outside_store_changes_since,
)
from core.threading.manager import ThreadManager

if TYPE_CHECKING:
    from engine.screensaver_engine import ScreensaverEngine

logger = get_logger(__name__)

OPENING = "opening"
OPEN = "open"
CLOSING = "closing"
ABORTED = "aborted"

#: Store writes made while the dialog was being built and shown ("open") and afterwards ("session").
PHASE_OPEN = "open"
PHASE_SESSION = "session"


class SettingsSession:
    """State of one open Settings session; plain data plus the dialog tree it owns."""

    def __init__(self, serial: int, dialog_generation: str, target: str, request_start: float,
                 manager_identity: int, runtime_generation: int) -> None:
        self.serial = serial
        self.dialog_generation = dialog_generation
        self.target = target
        self.request_start = request_start
        self.opened_at = 0.0
        self.manager_identity = manager_identity
        self.runtime_generation = runtime_generation
        self.state = OPENING
        self.dialog = None
        self.animations = None
        self.barrier = None
        self.phase = PHASE_OPEN
        self.observed = False
        self.finished_early = False        # the dialog finished while OPENING: the open ends the session instead
        self.outside_mark = 0              # position in core.settings.session_changes' notes when the session opened
        self.writes: dict[str, set[str]] = {PHASE_OPEN: set(), PHASE_SESSION: set()}
        self._remove_observer = None

    def record(self, keys) -> None:
        """Store observer: runs under the store lock on the writing thread, so it only records."""
        self.writes[self.phase].update(str(k) for k in keys)

    def all_written_keys(self) -> set[str]:
        return set().union(*self.writes.values())

    def stop_observing(self) -> None:
        remove, self._remove_observer = self._remove_observer, None
        if remove is not None:
            remove()


_serial = 0


def use_session_route(engine: ScreensaverEngine) -> bool:
    """Whether a Settings request takes the live session: the Dashboard build with a live display generation."""
    try:
        from core.dashboard import is_dashboard_build
        if not is_dashboard_build():
            return False
    except Exception:
        return False
    manager = getattr(engine, "display_manager", None)
    return manager is not None and bool(getattr(engine, "_display_initialized", False))


def refocus_session(engine: ScreensaverEngine) -> bool:
    """A second request while a session is open re-focuses the one dialog; never a second Settings window."""
    session = getattr(engine, "_settings_session", None)
    dialog = getattr(session, "dialog", None)
    if session is None or session.state != OPEN or dialog is None:
        return False
    from engine.engine_handlers import _qobject_wrapper_is_valid
    if isinstance(dialog, QObject) and not _qobject_wrapper_is_valid(dialog):
        return False
    try:
        if dialog.isMinimized():
            dialog.showNormal()
        dialog.raise_()
        dialog.activateWindow()
    except Exception:
        logger.debug("[SETTINGS_SESSION] Re-focus failed", exc_info=True)
        return False
    logger.info("[SETTINGS_SESSION] Settings request re-focused the open dialog serial=%s", session.serial)
    return True


def _display_owner_window(manager):
    """The display window Settings opens on: the one on the primary screen, else the first."""
    windows = []
    for unit in list(getattr(manager, "displays", ()) or ()):
        try:
            windows.append(unit.runtime.window)
        except Exception:
            continue
    if not windows:
        return None
    try:
        from PySide6.QtGui import QGuiApplication
        primary = QGuiApplication.primaryScreen()
        for window in windows:
            if window.screen() == primary:
                return window
    except Exception:
        logger.debug("[SETTINGS_SESSION] Primary display window lookup failed", exc_info=True)
    return windows[0]


def open_session(engine: ScreensaverEngine, *, target: str = "") -> None:
    """Open Settings over the running display generation (the Dashboard route of ``on_settings_requested``)."""
    from engine import engine_handlers as h

    global _serial
    if getattr(engine, "_settings_session", None) is not None:
        refocus_session(engine)
        return
    app = QCoreApplication.instance()
    manager = engine.display_manager
    if app is None or manager is None:
        return
    _serial += 1
    request_start = time.perf_counter()
    dialog_generation = (
        f"settings-dialog:{getattr(engine, '_runtime_generation', 'unknown')}:{time.monotonic_ns()}"
    )
    session = SettingsSession(
        _serial, dialog_generation, str(target or "").strip(), request_start,
        id(manager), int(getattr(manager, "_runtime_generation", -1)),
    )
    engine._settings_session = session
    engine._settings_dialog_active = True       # the existing admission gate: duplicate requests, source deferral, CUSTOM reload
    logger.info("[SETTINGS_SESSION] open serial=%s generation=%s target=%s", session.serial, dialog_generation,
                session.target or "<generic>")
    h._record_diagnostic_stage("settings_session_open_begin", generation=dialog_generation)
    try:
        if manager.cancel_custom_layout_session():
            logger.info("Settings requested during active CUSTOM edit session; cancelled session before opening")
    except Exception:
        logger.debug("Failed to cancel CUSTOM edit session before settings", exc_info=True)
    try:
        manager.wake_media_runtime()
    except Exception as e:
        logger.debug("[ENGINE] Failed to wake Media runtime from idle: %s", e)

    try:
        removed = engine.settings_manager.observe_store_changes(session.record)
        session._remove_observer = removed
        session.observed = removed is not None
        _build_and_show(engine, session)
    except Exception:
        logger.exception("[SETTINGS_SESSION] Settings could not open; the display runtime keeps running")
        _abandon_open(engine, session)


def _build_and_show(engine: ScreensaverEngine, session: SettingsSession) -> None:
    from engine import engine_handlers as h
    from engine.runtime_destruction import RuntimeDestructionBarrier
    from ui import settings_owner

    SettingsDialog = h._settings_dialog_class()
    dialog_generation = session.dialog_generation
    admit_generation = getattr(getattr(engine, "application_services", None), "admit_generation", None)
    if callable(admit_generation):
        admit_generation(dialog_generation)
    try:
        animations = h.AnimationManager(
            resource_manager=engine.resource_manager, owner="settings:dialog", runtime_generation=dialog_generation)
    except TypeError:
        animations = h.AnimationManager(resource_manager=engine.resource_manager, owner="settings:dialog")
    session.animations = animations

    h._record_diagnostic_stage("settings_dialog_constructor_begin", generation=dialog_generation)
    init_start = time.perf_counter()
    dialog = SettingsDialog(
        engine.settings_manager, animations, runtime_generation=dialog_generation,
        initial_target=session.target or None,
    )
    session.dialog = dialog
    engine._active_settings_dialog = dialog      # the terminal exit closes it (engine_lifecycle.stop)
    h._record_diagnostic_stage("settings_dialog_constructor_complete", generation=dialog_generation)
    try:
        dialog.setAttribute(h.Qt.WidgetAttribute.WA_DeleteOnClose, True)
    except Exception:
        logger.debug("Settings dialog delete-on-close attribute unavailable", exc_info=True)

    if isinstance(dialog, QObject) or isinstance(animations, QObject):
        barrier = RuntimeDestructionBarrier(engine, reason="settings_dialog_close", retiring_generation=dialog_generation)
        session.barrier = barrier
        if isinstance(dialog, QObject):
            if not h._qobject_wrapper_is_valid(dialog):
                raise RuntimeError("SettingsDialog wrapper became invalid before it was shown")
            barrier.watch_qobject(dialog, label="SettingsDialog")
            for child in dialog.findChildren(QObject):
                barrier.watch_qobject(child)
        if isinstance(animations, QObject):
            if not h._qobject_wrapper_is_valid(animations):
                raise RuntimeError("Settings AnimationManager wrapper became invalid before it was shown")
            barrier.watch_qobject(animations, label="SettingsAnimationManager")
            timer = getattr(animations, "_timer", None)
            if isinstance(timer, QObject) and h._qobject_wrapper_is_valid(timer):
                barrier.watch_qobject(timer, label="SettingsAnimationTimer")
    logger.info("Settings dialog instantiated in %.1f ms (%.1f ms since request)",
                (time.perf_counter() - init_start) * 1000, (time.perf_counter() - session.request_start) * 1000)

    # Park the Visualizer before the dialog shows: nothing the Visualizer does competes with the dialog's first paint.
    engine.display_manager.set_settings_session_park(True)

    # Owned by the display window it opens on (Qt transient parent): above it, no change to the display's native state.
    settings_owner.set_owner_window(_display_owner_window(engine.display_manager))
    dialog.setModal(True)                        # application modal, as exec() was; no nested event loop
    try:
        dialog.winId()                           # the native window must exist before it can be owned
        settings_owner.own_window(dialog)
    except Exception:
        logger.debug("[SETTINGS_SESSION] The dialog could not be owned by a display window", exc_info=True)
    # "Exit" in the no-sources popup must leave through the engine's terminal exit (the tray's Exit), never sys.exit.
    dialog._session_exit_hook = partial(request_terminal_exit, engine)
    serial = session.serial
    dialog.finished.connect(lambda _result, _engine=engine, _serial=serial: _on_dialog_finished(_engine, _serial))
    h._record_diagnostic_stage("settings_session_show", generation=dialog_generation)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    if session.target.startswith("studio:") and callable(getattr(dialog, "open_initial_studio", None)):
        ThreadManager.single_shot(0, dialog.open_initial_studio)
    if session.state == ABORTED:
        # The process began exiting while the dialog was showing (abort_session ended this session): never revive it.
        for name in ("close", "deleteLater"):
            try:
                getattr(dialog, name)()
            except Exception:
                logger.debug("[SETTINGS_SESSION] Dialog %s after an abort failed", name, exc_info=True)
        return
    if session.finished_early:
        raise RuntimeError("the Settings dialog finished while it was opening")
    session.outside_mark = outside_store_change_mark()      # notes from here on are this session's
    session.state = OPEN
    session.phase = PHASE_SESSION
    session.opened_at = time.perf_counter()
    logger.info("[SETTINGS_SESSION] open complete serial=%s ms=%.1f open_writes=%d", session.serial,
                (session.opened_at - session.request_start) * 1000, len(session.writes[PHASE_OPEN]))


def request_terminal_exit(engine: ScreensaverEngine) -> None:
    """The dialog asked to exit the application (no sources, user chose Exit): the engine's terminal stop, the one the tray's
    Exit uses, one GUI turn later so the dialog's closeEvent frame has returned. Never ``sys.exit`` with live windows."""
    ThreadManager.single_shot(0, partial(engine.stop, reason="settings_exit_without_sources"))


def _retire_animations(session: SettingsSession) -> None:
    """The dialog's AnimationManager: its timer is registered under the dialog generation until this runs."""
    from engine import engine_handlers as h

    animations, session.animations = session.animations, None
    if animations is None:
        return
    if isinstance(animations, QObject) and not h._qobject_wrapper_is_valid(animations):
        return
    try:
        animations.cleanup()
    except Exception:
        logger.debug("Settings dialog AnimationManager cleanup failed", exc_info=True)
    if not isinstance(animations, QObject) or h._qobject_wrapper_is_valid(animations):
        delete_animations = getattr(animations, "deleteLater", None)
        if callable(delete_animations):
            try:
                delete_animations()
            except Exception:
                logger.debug("Settings AnimationManager deleteLater failed", exc_info=True)


def _abandon_open(engine: ScreensaverEngine, session: SettingsSession) -> None:
    """The dialog could not be built or shown: tear down what exists; the display runtime was never touched."""
    from engine import engine_handlers as h
    from ui import settings_owner

    session.state = ABORTED
    session.stop_observing()
    settings_owner.set_owner_window(None)
    dialog = session.dialog
    if dialog is not None:
        try:
            dialog.close()
            dialog.deleteLater()
        except Exception:
            logger.debug("[SETTINGS_SESSION] Abandoned dialog close failed", exc_info=True)
    _retire_animations(session)
    h._retire_settings_service_leases(engine, session.dialog_generation)
    try:
        ThreadManager.cancel_scheduled_single_shots(session.dialog_generation)
    except RuntimeError:
        logger.critical("[SETTINGS_SESSION] Callbacks of an abandoned dialog could not be cancelled", exc_info=True)
    if session.barrier is not None:
        session.barrier.cancel_for_terminal_shutdown()
    try:
        engine.display_manager.set_settings_session_park(False)
    except Exception:
        logger.debug("[SETTINGS_SESSION] Unpark after an abandoned open failed", exc_info=True)
    engine._active_settings_dialog = None
    engine._settings_session = None
    engine._settings_dialog_active = False
    replay_deferred_monitor_change(engine)


def replay_deferred_monitor_change(engine: ScreensaverEngine) -> None:
    """A monitor change that arrived during the session runs now, once, on the display generation the session kept."""
    count = getattr(engine, "_deferred_monitor_count", None)
    engine._deferred_monitor_count = None
    if count is None or getattr(engine, "_settings_session", None) is not None:
        return
    ThreadManager.single_shot(0, partial(engine._on_monitors_changed, count))


def abort_session(engine: ScreensaverEngine) -> None:
    """The process is exiting: the session ends without a close decision (``engine_lifecycle.stop(exit_app=True)``)."""
    session = getattr(engine, "_settings_session", None)
    if session is None:
        return
    from engine import engine_handlers as h
    from ui import settings_owner

    session.state = ABORTED
    session.stop_observing()
    settings_owner.set_owner_window(None)
    engine._settings_session = None
    engine._deferred_monitor_count = None       # the process is exiting: no rebuild follows
    _retire_animations(session)
    h._retire_settings_service_leases(engine, session.dialog_generation)
    try:
        ThreadManager.cancel_scheduled_single_shots(session.dialog_generation)
    except RuntimeError:
        logger.debug("[SETTINGS_SESSION] Callbacks could not be cancelled while exiting", exc_info=True)
    if session.barrier is not None:
        session.barrier.cancel_for_terminal_shutdown()
    logger.info("[SETTINGS_SESSION] aborted for exit serial=%s", session.serial)


def _on_dialog_finished(engine: ScreensaverEngine, serial: int) -> None:
    """``finished`` is emitted inside the dialog's own close frame: only primitive identity crosses to the next turn."""
    session = getattr(engine, "_settings_session", None)
    if session is not None and session.serial == serial and session.state == OPENING:
        session.finished_early = True      # _build_and_show sees it and ends the session through _abandon_open
        return
    if session is None or session.serial != serial or session.state != OPEN:
        return
    session.state = CLOSING
    callback = partial(_finish_close, engine, serial)
    callback._srpss_runtime_generation = session.dialog_generation     # cancelled with the dialog generation
    ThreadManager.single_shot(0, callback)


def _finish_close(engine: ScreensaverEngine, serial: int) -> None:
    """Retire the dialog's QObject tree, then decide between the full rebuild and the cheap resume."""
    from engine import engine_handlers as h
    from engine.runtime_destruction import qt_replacement_may_run
    from ui import settings_owner

    session = getattr(engine, "_settings_session", None)
    if session is None or session.serial != serial or session.state != CLOSING:
        return
    # The store is observed (and sources deferred) until the dialog tree is destroyed: the second closeEvent below can
    # still flush tabs and write. The close decision is taken in _after_dialog_destroyed, at the last moment.
    exec_ms = (time.perf_counter() - session.opened_at) * 1000
    h._record_diagnostic_stage("settings_session_close_begin", generation=session.dialog_generation)

    dialog, barrier = session.dialog, session.barrier
    replacement_allowed = qt_replacement_may_run(engine)
    continuation = partial(_after_dialog_destroyed, engine, serial, exec_ms) if replacement_allowed else None

    _retire_animations(session)

    if dialog is not None:
        if isinstance(dialog, QObject):
            if h._qobject_wrapper_is_valid(dialog):
                dialog.close()
                if h._qobject_wrapper_is_valid(dialog):
                    dialog.deleteLater()
        else:
            for name in ("close", "deleteLater"):
                fn = getattr(dialog, name, None)
                if callable(fn):
                    fn()

    h._retire_settings_service_leases(engine, session.dialog_generation)
    try:
        ThreadManager.cancel_scheduled_single_shots(session.dialog_generation)
    except RuntimeError:
        logger.critical("[LIFECYCLE] Settings callbacks could not be cancelled on the UI thread", exc_info=True)
        session.stop_observing()
        if barrier is not None:
            barrier.cancel_for_terminal_shutdown()
        settings_owner.set_owner_window(None)
        engine._active_settings_dialog = None
        engine._settings_session = None
        engine._settings_dialog_active = False
        from engine.runtime_destruction import exit_application_after_quick_release
        exit_application_after_quick_release(1, "settings_callbacks_not_cancelled", engine=engine)
        return

    settings_owner.set_owner_window(None)
    engine._active_settings_dialog = None
    # Nothing of the dialog may stay reachable from here: the close collection runs while this session object lives.
    session.dialog = None
    dialog = None
    if continuation is None:
        session.stop_observing()
        if barrier is not None:
            barrier.cancel_for_terminal_shutdown()
        engine._settings_session = None
        engine._settings_dialog_active = False
        return
    if barrier is None:
        continuation()
        return
    engine._pending_runtime_destruction_barrier = barrier
    h._record_diagnostic_stage("settings_dialog_barrier_seal", generation=session.dialog_generation)
    barrier.seal()
    barrier.then(continuation)


def decide_close(engine: ScreensaverEngine, session: SettingsSession) -> tuple[bool, bool, list[str]]:
    """The close decision, taken once the dialog tree is destroyed and nothing can write any more: stop observing, then
    ``(rebuild, sources_changed, reasons)`` from the exact store keys, a store that kept no record, state changed outside
    the store since the session opened, and the sources deferred while Settings was open."""
    session.stop_observing()
    reasons = keys_needing_runtime_rebuild(session.all_written_keys())
    if not session.observed:
        reasons.append("<store keeps no change record>")
    reasons.extend(outside_store_changes_since(session.outside_mark))
    sources_changed = bool(getattr(engine, "_sources_changed_during_settings", False))
    return bool(reasons) or sources_changed, sources_changed, reasons


def _after_dialog_destroyed(engine: ScreensaverEngine, serial: int, exec_ms: float) -> None:
    """The dialog's tree is gone. Rebuild (today's route) or collect its garbage once and resume the Visualizer."""
    from engine import engine_handlers as h
    from engine.runtime_destruction import continue_after_runtime_destruction, qt_replacement_may_run

    session = getattr(engine, "_settings_session", None)
    if session is None or session.serial != serial:
        return
    if not qt_replacement_may_run(engine):
        session.stop_observing()
        engine._settings_session = None
        engine._settings_dialog_active = False
        return
    rebuild, sources_changed, reasons = decide_close(engine, session)
    logger.info(
        "[SETTINGS_SESSION] close serial=%s open_s=%.2f written=%d (open phase %d) reasons=%s sources_changed=%s "
        "-> %s written_keys=%s",
        session.serial, exec_ms / 1000.0, len(session.all_written_keys()), len(session.writes[PHASE_OPEN]),
        reasons[:12], sources_changed, "rebuild" if rebuild else "keep",
        sorted(session.all_written_keys())[:12],
    )
    h._record_diagnostic_stage("settings_retired_runtime_destroyed", generation=session.dialog_generation)

    if rebuild:
        # Today's full-stop route, unchanged: the session ends first so the replacement generation freezes normally.
        engine._settings_session = None
        engine._deferred_monitor_count = None      # the rebuild reads the current topology itself
        from core.diagnostics import lifecycle_window
        lifecycle_window.open_window("settings")      # closed by the replacement's reveal
        try:
            engine.stop(exit_app=False, reason="settings")
        except Exception:
            engine._settings_dialog_active = False
            logger.critical("[LIFECYCLE] Settings close aborted because runtime teardown failed", exc_info=True)
            h._exit_after_lifecycle_failure(engine, "settings_teardown_failed")
            return
        continue_after_runtime_destruction(
            engine,
            partial(h._restart_after_settings_dialog_destroyed, engine, session.request_start, exec_ms, sources_changed),
        )
        return

    # Nothing with a runtime consumer changed: the display runtime was never touched. One collection of the dialog's
    # cycles while the park still holds, then the Visualizer resumes (a fade, no stale frame: the owner's wake).
    collect_ms = None
    policy = getattr(engine, "_gc_policy", None)
    collect = getattr(policy, "collect_closed_settings_session", None)
    if callable(collect):
        started = time.perf_counter()
        try:
            collect()
            collect_ms = (time.perf_counter() - started) * 1000
        except Exception:
            logger.debug("[SETTINGS_SESSION] Close collection failed", exc_info=True)
    manager = getattr(engine, "display_manager", None)
    resumed = False
    try:
        if manager is not None and (id(manager) != session.manager_identity
                                    or int(getattr(manager, "_runtime_generation", -1)) != session.runtime_generation):
            # Deferred rebuilds make this unreachable; if it ever happens the new generation was never parked by us.
            logger.critical("[SETTINGS_SESSION] The display generation changed during the session serial=%s; not unparking "
                            "a manager the session never parked", session.serial)
        elif manager is not None:
            resumed = manager.set_settings_session_park(False)
    finally:
        engine._settings_session = None
        engine._settings_dialog_active = False
    # Only when this session made the reveal's freeze return early (the engine records it at that early return): once,
    # now that the session is gone and the dialog's garbage is collected. Never a blanket call at every kept close.
    freeze_revealed = getattr(engine, "_freeze_revealed_generation", None)
    if callable(freeze_revealed) and getattr(engine, "_reveal_freeze_skipped_for_session", False):
        try:
            freeze_revealed()
        except Exception:
            logger.debug("[SETTINGS_SESSION] Freeze retry after a kept close failed", exc_info=True)
    replay_deferred_monitor_change(engine)
    from rendering.runtime_input import suppress_runtime_pointer_input
    suppress_runtime_pointer_input(700, reason="settings_session_close")
    logger.info("[SETTINGS_SESSION] closed serial=%s kept the display generation collect_ms=%s visualizer_resumed=%s",
                session.serial, "n/a" if collect_ms is None else f"{collect_ms:.1f}", resumed)
    h._record_diagnostic_stage("settings_session_closed", generation=session.dialog_generation)
