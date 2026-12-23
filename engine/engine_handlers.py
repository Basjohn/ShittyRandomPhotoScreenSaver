"""Engine Event Handlers - Extracted from screensaver_engine.py.

Contains hotkey/event handlers that coordinate between subsystems:
cycle transition, settings dialog, source reconfiguration.
All functions accept the engine instance as the first parameter.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any
import time

from PySide6.QtCore import QCoreApplication, QObject, Qt
from shiboken6 import isValid as _is_valid_qobject

from core.logging.logger import get_logger
from core.build_profile import is_diagnostic_build
from core.animation import AnimationManager
from core.performance.resource_metrics import log_lifecycle_resource_snapshot
from core.settings import SettingsManager
from core.threading.manager import ThreadManager
from rendering.transition_registry import get_transition_descriptor, is_transition_available_for_hw
from core.settings.capability_activation import (
    DEFAULT_RECOVERY_TRANSITION,
    ensure_recovery_transition_activated,
    get_default_activated_transition,
    get_effective_random_pool,
    is_transition_activated,
    normalize_transition_capability_state,
)
from rendering.runtime_input import suppress_runtime_pointer_input
from engine.runtime_destruction import request_application_quit
from core.settings.stored_values import thaw

if TYPE_CHECKING:
    from engine.screensaver_engine import ScreensaverEngine

logger = get_logger(__name__)


def _settings_dialog_class():
    """Resolve the QWidget Settings type only after the Quick runtime is gone."""

    from ui.settings_dialog import SettingsDialog

    return SettingsDialog


def _record_diagnostic_stage(stage: str, **fields: object) -> None:
    """Write a frozen-crash breadcrumb only in the dedicated diagnostic build."""

    if not is_diagnostic_build():
        return
    from core.logging.crash_capture import record_diagnostic_stage

    record_diagnostic_stage(stage, **fields)


@dataclass(frozen=True, slots=True)
class CustomLayoutReloadIntent:
    """Primitive-only handoff from an Edit frame to the engine GUI turn."""

    request_kind: str
    runtime_generation: int
    display_manager_identity: int


@dataclass(frozen=True, slots=True)
class SettingsRequestIntent:
    """Primitive-only handoff from a display input frame to the engine turn."""

    runtime_generation: int
    display_manager_identity: int
    target: str = ""


def _qobject_wrapper_is_valid(value: object) -> bool:
    """Return whether a Python QObject wrapper still owns a live C++ object."""

    if not isinstance(value, QObject):
        return False
    try:
        return bool(_is_valid_qobject(value))
    except (RuntimeError, TypeError):
        return False


# ------------------------------------------------------------------
# Cycle transition (C key)
# ------------------------------------------------------------------

def _resolve_cycle_fallback(engine: ScreensaverEngine, transitions_config: dict, hw: bool) -> str:
    """Return a deterministic activated, hw-available transition for C-key cycling.

    Never returns a deactivated Crossfade: prefer the canonical activated
    default, then any activated hw-available transition, and only as a last
    resort perform the explicit canonical recovery repair (persisting it) and
    return the now-activated recovery transition.
    """
    candidate = get_default_activated_transition(transitions_config)
    if is_transition_available_for_hw(candidate, hw) and is_transition_activated(transitions_config, candidate):
        return candidate
    for name in engine._transition_types:
        if is_transition_available_for_hw(name, hw) and is_transition_activated(transitions_config, name):
            return name
    repaired = ensure_recovery_transition_activated(transitions_config)
    if repaired is not None:
        engine.settings_manager.set('transitions', repaired)
        engine.settings_manager.save()
    return DEFAULT_RECOVERY_TRANSITION


def _sync_cycle_cursor(engine: ScreensaverEngine, transitions_config: dict) -> None:
    """Start the cycle from the stored transition, as a fresh start's cursor does (``initialize`` syncs it from the
    type): a Settings edit of the type keeps the running engine, whose cursor still names the type it started with."""
    stored = transitions_config.get("type")
    if stored in engine._transition_types:
        engine._current_transition_index = engine._transition_types.index(stored)


def on_cycle_transition(engine: ScreensaverEngine) -> None:
    """Handle cycle transition request (C key)."""
    logger.info("Cycle transition requested")

    if not engine._transition_types:
        logger.warning("No transitions configured; ignoring cycle request")
        return

    hw = engine.settings_manager.get_bool('display.hw_accel')
    transitions_config = engine.settings_manager.get('transitions')
    if not isinstance(transitions_config, Mapping):
        transitions_config = {}
    _sync_cycle_cursor(engine, transitions_config)
    # Canonical activation normalization before manual cycling (the one authority).
    repaired = normalize_transition_capability_state(transitions_config)
    if repaired is not None:
        transitions_config = repaired
        engine.settings_manager.set('transitions', transitions_config)
        engine.settings_manager.save()
    effective_pool = frozenset(get_effective_random_pool(transitions_config))

    def _in_pool(name: str) -> bool:
        descriptor = get_transition_descriptor(name)
        if descriptor is None:
            return False
        return descriptor.setting_name in effective_pool

    # Cycle to next transition honoring HW capabilities and per-type pool
    # membership. Types excluded from the pool will not be selected when
    # cycling, but remain available for explicit selection via settings.
    for _ in range(len(engine._transition_types)):
        engine._current_transition_index = (engine._current_transition_index + 1) % len(engine._transition_types)
        candidate = engine._transition_types[engine._current_transition_index]
        if not is_transition_available_for_hw(candidate, hw) or not _in_pool(candidate):
            continue
        # A deactivated transition is excluded from explicit runtime cycling.
        if not is_transition_activated(transitions_config, candidate):
            continue
        new_transition = candidate
        break
    else:
        # No activated, pooled, hw-available candidate found while cycling. Fall
        # back to a deterministic activated transition, never a deactivated
        # Crossfade (see _resolve_cycle_fallback).
        new_transition = _resolve_cycle_fallback(engine, transitions_config, hw)
        transitions_config = engine.settings_manager.get('transitions')     # the fallback may have repaired it
        if new_transition in engine._transition_types:
            engine._current_transition_index = engine._transition_types.index(new_transition)

    # Update settings with a permissible, activated transition.
    if not is_transition_available_for_hw(new_transition, hw) or not is_transition_activated(transitions_config, new_transition):
        new_transition = _resolve_cycle_fallback(engine, transitions_config, hw)
        if new_transition in engine._transition_types:
            engine._current_transition_index = engine._transition_types.index(new_transition)
    transitions_config = thaw(engine.settings_manager.get('transitions'))
    if not isinstance(transitions_config, dict):
        transitions_config = {}
    transitions_config['type'] = new_transition
    transitions_config['random_always'] = False
    # Clear cached random selections from the dict itself so the
    # subsequent set() doesn't re-introduce stale values.
    transitions_config.pop('random_choice', None)
    transitions_config.pop('last_random_choice', None)
    engine.settings_manager.set('transitions', transitions_config)
    engine.settings_manager.save()

    logger.info(f"Transition cycled to: {new_transition}")

    # FIX: Don't force same image on all displays - preserve multi-monitor independence
    # Each display should keep its current image and just use the new transition type
    # No need to reload - the transition type is stored in settings and will be used
    # on the next natural image change
    logger.debug("Transition type updated in settings - will apply on next image change")


# ------------------------------------------------------------------
# Settings dialog (S key)
# ------------------------------------------------------------------

def request_settings_requested(
    engine: ScreensaverEngine,
    *,
    target: str = "",
) -> None:
    """Queue Settings admission after the emitting display input frame returns.

    Destroying the display graph synchronously inside a destination window's
    key event / Qt signal stack is undefined native ownership. Script builds can
    appear to tolerate it while frozen PySide builds terminate in Qt. Carry
    only primitive runtime identity into a zero-delay engine-owned callback,
    then validate that identity before invoking the existing teardown owner.
    """
    if getattr(engine, "_settings_session", None) is not None:
        from engine import settings_session

        settings_session.refocus_session(engine, target=target)
        return
    if (
        bool(getattr(engine, "_settings_dialog_active", False))
        or getattr(engine, "_pending_runtime_destruction_barrier", None) is not None
    ):
        logger.info(
            "[LIFECYCLE] Duplicate Settings request ignored while recreation is active"
        )
        return

    manager = getattr(engine, "display_manager", None)
    if manager is None or not bool(getattr(engine, "_display_initialized", False)):
        logger.info(
            "[LIFECYCLE] Stale Settings request ignored without a current display runtime"
        )
        return

    intent = SettingsRequestIntent(
        runtime_generation=int(
            getattr(
                manager,
                "_runtime_generation",
                getattr(engine, "_runtime_generation", -1),
            )
        ),
        display_manager_identity=id(manager),
        target=str(target or "").strip(),
    )
    pending = getattr(engine, "_pending_settings_request_intent", None)
    if pending is not None:
        logger.info(
            "[LIFECYCLE] Duplicate Settings admission ignored pending=%s requested=%s",
            pending,
            intent,
        )
        return

    engine._pending_settings_request_intent = intent
    _record_diagnostic_stage(
        "settings_request_queued",
        generation=intent.runtime_generation,
        manager=intent.display_manager_identity,
        target=intent.target,
    )
    logger.info(
        "Settings request queued generation=%s manager=%s target=%s",
        intent.runtime_generation,
        intent.display_manager_identity,
        intent.target or "<generic>",
    )
    ThreadManager.single_shot(
        0,
        partial(_admit_settings_requested, engine, intent),
    )


def _admit_settings_requested(
    engine: ScreensaverEngine,
    intent: SettingsRequestIntent,
) -> None:
    """Validate and admit Settings after the originating input frame returns."""
    if getattr(engine, "_pending_settings_request_intent", None) != intent:
        logger.info("[LIFECYCLE] Superseded Settings admission rejected")
        return
    engine._pending_settings_request_intent = None

    manager = getattr(engine, "display_manager", None)
    if (
        bool(getattr(engine, "_terminal_shutdown_requested", False))
        or bool(getattr(engine, "_settings_dialog_active", False))
        or getattr(engine, "_pending_runtime_destruction_barrier", None) is not None
        or manager is None
        or not bool(getattr(engine, "_display_initialized", False))
        or int(getattr(manager, "_runtime_generation", -1))
        != intent.runtime_generation
        or id(manager) != intent.display_manager_identity
    ):
        logger.info(
            "[LIFECYCLE] Settings admission rejected after runtime ownership changed "
            "generation=%s manager=%s",
            intent.runtime_generation,
            intent.display_manager_identity,
        )
        return

    logger.info(
        "Settings request admitted generation=%s manager=%s target=%s",
        intent.runtime_generation,
        intent.display_manager_identity,
        intent.target or "<generic>",
    )
    _record_diagnostic_stage(
        "settings_request_admitted",
        generation=intent.runtime_generation,
        manager=intent.display_manager_identity,
        target=intent.target,
    )
    on_settings_requested(engine, target=intent.target)

def on_settings_requested(
    engine: ScreensaverEngine,
    *,
    target: str = "",
) -> None:
    """Handle a generic or semantic-target Settings request."""
    from engine import settings_session

    if getattr(engine, "_settings_session", None) is not None:
        settings_session.refocus_session(engine, target=target)
        return
    if getattr(engine, "_pending_custom_layout_reload_intent", None) is not None:
        settings_session.keep_settings_request(engine, target, "a layout load")
        return
    if (
        not bool(getattr(engine, "_settings_dialog_active", False))
        and getattr(engine, "_pending_runtime_destruction_barrier", None) is None
        and settings_session.use_session_route(engine)
    ):
        settings_session.open_session(engine, target=str(target or "").strip())
        return
    if bool(getattr(engine, "_settings_dialog_active", False)) or getattr(
        engine, "_pending_runtime_destruction_barrier", None
    ) is not None:
        logger.info(
            "[LIFECYCLE] Duplicate Settings request ignored while recreation is active"
        )
        return
    logger.info("Settings requested - pausing screensaver and opening config")
    from core.diagnostics import lifecycle_window

    lifecycle_window.open_window("settings")   # closed by the replacement's reveal
    request_start = time.perf_counter()
    engine._settings_dialog_active = True

    try:
        manager = engine.display_manager
        if manager is not None and manager.cancel_custom_layout_session():
            logger.info(
                "Settings requested during active CUSTOM edit session; "
                "cancelled session before teardown"
            )
    except Exception:
        logger.debug("Failed to cancel CUSTOM edit session before settings", exc_info=True)

    # Wake the presentation-neutral Media runtime from idle before teardown.
    # This ensures Spotify detection resumes if user opened Spotify while in settings
    try:
        if engine.display_manager:
            engine.display_manager.wake_media_runtime()
    except Exception as e:
        logger.debug("[ENGINE] Failed to wake Media runtime from idle: %s", e)

    # Runtime teardown below owns all generation-scoped auxiliary presentation,
    # including the retained Quick halo. The engine flag above is the sole
    # settings-admission truth during teardown/replacement.

    # Stop the engine but DON'T exit the app
    _record_diagnostic_stage(
        "settings_before_runtime_stop",
        generation=getattr(engine, "_runtime_generation", "unknown"),
    )
    log_lifecycle_resource_snapshot(
        engine,
        event="settings",
        stage="before_stop",
    )
    stop_start = time.perf_counter()
    try:
        # stop(exit_app=False) owns the complete display/GL teardown. A second
        # teardown call here would create a shadow lifecycle path.
        engine.stop(exit_app=False, reason="settings")
    except Exception:
        engine._settings_dialog_active = False
        logger.critical(
            "[LIFECYCLE] Settings admission aborted because runtime teardown failed",
            exc_info=True,
        )
        _exit_after_lifecycle_failure(engine, "settings_teardown_failed")
        return
    log_lifecycle_resource_snapshot(
        engine,
        event="settings",
        stage="after_stop",
    )
    log_lifecycle_resource_snapshot(
        engine,
        event="settings",
        stage="after_display_cleanup",
    )
    _record_diagnostic_stage(
        "settings_after_runtime_stop",
        generation=getattr(engine, "_runtime_generation", "unknown"),
    )
    stop_ms = (time.perf_counter() - stop_start) * 1000
    overall_ms = (time.perf_counter() - request_start) * 1000
    logger.info("Settings stop() completed in %.1f ms (%.1f ms since request)", stop_ms, overall_ms)

    from engine.runtime_destruction import continue_after_runtime_destruction

    continue_after_runtime_destruction(
        engine,
        partial(
            _open_settings_after_runtime_destroyed,
            engine,
            request_start,
            str(target or "").strip(),
        ),
    )


def _exit_after_lifecycle_failure(engine: ScreensaverEngine, reason: str) -> None:
    """A failed Settings teardown is fatal for the process (Spec.md → Lifecycle).

    No half-retired generation can be proven gone, so there is no safe host for a
    replacement. Live application services are retired first, exactly once and
    in reverse creation order, so devices and database handles close
    deterministically instead of at interpreter exit.
    """

    from engine.engine_lifecycle import retire_application_services
    from engine.runtime_destruction import exit_application_after_quick_release

    retire_application_services(engine, reason=reason)
    # The half-retired generation's windows go before the loop ends (on Vulkan a live one crashes the exit).
    exit_application_after_quick_release(1, reason, engine=engine)


def _retire_settings_service_leases(engine: ScreensaverEngine, dialog_generation: object) -> None:
    """The closed dialog's service leases retire with its callbacks (idempotent)."""

    retire_generation = getattr(
        getattr(engine, "application_services", None),
        "retire_generation",
        None,
    )
    if dialog_generation is not None and callable(retire_generation):
        retire_generation(dialog_generation)


def _open_settings_after_runtime_destroyed(
    engine: ScreensaverEngine,
    request_start: float,
    target: str = "",
) -> None:
    """Open Settings only after every retired display root is destroyed."""

    from engine.runtime_destruction import qt_replacement_may_run

    app = QCoreApplication.instance()
    if app is None or not qt_replacement_may_run(engine):
        engine._settings_dialog_active = False
        return

    _record_diagnostic_stage(
        "settings_retired_runtime_destroyed",
        generation=getattr(engine, "_runtime_generation", "unknown"),
    )

    dialog_barrier = None
    dialog_generation = None
    try:
        # Settings remains QWidget-based by design, but it is not part of the
        # steady-state screensaver runtime import graph. Resolve it only after the
        # retired Quick display generation has crossed its destruction barrier.
        SettingsDialog = _settings_dialog_class()

        dialog_generation = (
            f"settings-dialog:{getattr(engine, '_runtime_generation', 'unknown')}:"
            f"{time.monotonic_ns()}"
        )
        # The dialog generation may lease application services until its
        # callbacks are cancelled below.
        admit_generation = getattr(
            getattr(engine, "application_services", None),
            "admit_generation",
            None,
        )
        if callable(admit_generation):
            admit_generation(dialog_generation)
        try:
            animations = AnimationManager(
                resource_manager=engine.resource_manager,
                owner="settings:dialog",
                runtime_generation=dialog_generation,
            )
        except TypeError:
            # Lightweight test doubles and older embedder shims do not expose
            # lifecycle metadata; the QObject destruction barrier still owns
            # their ordering when applicable.
            animations = AnimationManager(
                resource_manager=engine.resource_manager,
                owner="settings:dialog",
            )

        dialog_init_start = time.perf_counter()
        _record_diagnostic_stage(
            "settings_dialog_constructor_begin",
            generation=dialog_generation,
        )
        dialog = SettingsDialog(
            engine.settings_manager,
            animations,
            runtime_generation=dialog_generation,
            initial_target=str(target or "").strip() or None,
        )
        engine._active_settings_dialog = dialog
        _record_diagnostic_stage(
            "settings_dialog_constructor_complete",
            generation=dialog_generation,
        )
        try:
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        except Exception:
            logger.debug("Settings dialog delete-on-close attribute unavailable", exc_info=True)

        from engine.runtime_destruction import RuntimeDestructionBarrier, qobject_descendants

        if isinstance(dialog, QObject) or isinstance(animations, QObject):
            dialog_barrier = RuntimeDestructionBarrier(
                engine,
                reason="settings_dialog_close",
                retiring_generation=dialog_generation,
            )
            if isinstance(dialog, QObject):
                if not _qobject_wrapper_is_valid(dialog):
                    raise RuntimeError(
                        "SettingsDialog wrapper became invalid before modal execution"
                    )
                dialog_barrier.watch_qobject(dialog, label="SettingsDialog")
                for child in qobject_descendants(dialog):   # never findChildren: it keeps pending-delete wrappers
                    dialog_barrier.watch_qobject(child)
            if isinstance(animations, QObject):
                if not _qobject_wrapper_is_valid(animations):
                    raise RuntimeError(
                        "Settings AnimationManager wrapper became invalid before modal execution"
                    )
                dialog_barrier.watch_qobject(
                    animations,
                    label="SettingsAnimationManager",
                )
                timer = getattr(animations, "_timer", None)
                if isinstance(timer, QObject) and _qobject_wrapper_is_valid(timer):
                    dialog_barrier.watch_qobject(
                        timer,
                        label="SettingsAnimationTimer",
                    )

        init_ms = (time.perf_counter() - dialog_init_start) * 1000
        since_request_ms = (time.perf_counter() - request_start) * 1000
        logger.info(
            "Settings dialog instantiated in %.1f ms (%.1f ms since request)",
            init_ms,
            since_request_ms,
        )
        # Studio is admitted only after Settings has been built and the old
        # QQuickWindow has crossed the native destruction barrier. A queued
        # GUI turn begins it after the modal Settings window becomes visible.
        if str(target).startswith("studio:") and callable(getattr(dialog, "open_initial_studio", None)):
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, dialog.open_initial_studio)
        exec_start = time.perf_counter()
        logger.info(
            "Entering settings dialog exec (%.1f ms since request)",
            (exec_start - request_start) * 1000,
        )
        _record_diagnostic_stage(
            "settings_dialog_exec_begin",
            generation=dialog_generation,
        )
        _ = dialog.exec()
        _record_diagnostic_stage(
            "settings_dialog_exec_returned",
            generation=dialog_generation,
        )
        exec_duration = (time.perf_counter() - exec_start) * 1000
        sources_changed = bool(
            getattr(engine, "_sources_changed_during_settings", False)
        )

        replacement_allowed = qt_replacement_may_run(engine)
        continuation = (
            partial(
                _restart_after_settings_dialog_destroyed,
                engine,
                request_start,
                exec_duration,
                sources_changed,
            )
            if replacement_allowed
            else None
        )

        animations_touchable = (
            not isinstance(animations, QObject)
            or _qobject_wrapper_is_valid(animations)
        )
        if animations_touchable:
            try:
                animations.cleanup()
            except Exception:
                logger.debug(
                    "Settings dialog AnimationManager cleanup failed",
                    exc_info=True,
                )
            if (
                not isinstance(animations, QObject)
                or _qobject_wrapper_is_valid(animations)
            ):
                delete_animations = getattr(animations, "deleteLater", None)
                if callable(delete_animations):
                    try:
                        delete_animations()
                    except Exception:
                        logger.debug(
                            "Settings AnimationManager deleteLater failed",
                            exc_info=True,
                        )

        if isinstance(dialog, QObject):
            if _qobject_wrapper_is_valid(dialog):
                dialog.close()
                if _qobject_wrapper_is_valid(dialog):
                    dialog.deleteLater()
        else:
            close_dialog = getattr(dialog, "close", None)
            if callable(close_dialog):
                close_dialog()
            delete_dialog = getattr(dialog, "deleteLater", None)
            if callable(delete_dialog):
                delete_dialog()

        _retire_settings_service_leases(engine, dialog_generation)
        try:
            ThreadManager.cancel_scheduled_single_shots(dialog_generation)
        except RuntimeError:
            logger.critical(
                "[LIFECYCLE] Settings callbacks could not be cancelled on the UI thread",
                exc_info=True,
            )
            if dialog_barrier is not None:
                dialog_barrier.cancel_for_terminal_shutdown()
            engine._active_settings_dialog = None
            engine._settings_dialog_active = False
            # Off the UI thread: services are not retired from here.
            from engine.runtime_destruction import exit_application_after_quick_release

            exit_application_after_quick_release(1, "settings_callbacks_not_cancelled", engine=engine)
            return

        engine._active_settings_dialog = None
        if continuation is None:
            if dialog_barrier is not None:
                dialog_barrier.cancel_for_terminal_shutdown()
            engine._settings_dialog_active = False
            return

        if dialog_barrier is None:
            continuation()
        else:
            engine._pending_runtime_destruction_barrier = dialog_barrier
            _record_diagnostic_stage(
                "settings_dialog_barrier_seal",
                generation=dialog_generation,
            )
            dialog_barrier.seal()
            dialog_barrier.then(continuation)
    except Exception as e:
        _retire_settings_service_leases(engine, dialog_generation)
        if dialog_barrier is not None:
            dialog_barrier.cancel_for_terminal_shutdown()
        engine._active_settings_dialog = None
        engine._settings_dialog_active = False
        logger.exception("Failed to open settings dialog: %s", e)
        request_application_quit("settings_dialog_failed")


def _restart_after_settings_dialog_destroyed(
    engine: ScreensaverEngine,
    request_start: float,
    exec_duration: float,
    sources_changed_during_settings: bool,
) -> None:
    """Build the replacement runtime after the Settings root barrier."""

    from engine.runtime_destruction import qt_replacement_may_run

    if not qt_replacement_may_run(engine):
        engine._settings_dialog_active = False
        return

    logger.info(
        "Settings dialog destroyed, performing full-style restart of screensaver"
    )
    _record_diagnostic_stage(
        "settings_replacement_begin",
        generation=getattr(engine, "_runtime_generation", "unknown"),
    )
    engine._settings_dialog_active = False
    engine._sources_changed_during_settings = bool(
        getattr(engine, "_sources_changed_during_settings", False) or sources_changed_during_settings
    )
    engine._image_sources_waiting_for_display = True
    pause_owner = getattr(engine, "pause_owner", None)
    if pause_owner is not None:
        pause_owner.manual_resume()         # Settings took an earlier pause over: its close is the resume (decision 11)

    suppress_runtime_pointer_input(
        700,
        reason="settings_display_recreation",
    )
    if not _construct_and_start_replacement_runtime(engine, event="settings"):
        return

    total_duration = (time.perf_counter() - request_start) * 1000
    logger.info(
        "Settings lifecycle complete in %.1f ms "
        "(dialog exec %.1f ms, sources_changed=%s)",
        total_duration,
        exec_duration,
        sources_changed_during_settings,
    )
    _record_diagnostic_stage(
        "settings_replacement_complete",
        generation=getattr(engine, "_runtime_generation", "unknown"),
    )


def replacement_watchdog_label(event: str, runtime_generation: int) -> str:
    """Name one replacement generation's construction-to-reveal hang window."""

    return "replacement_to_reveal:%s:generation=%d" % (event, int(runtime_generation))


def _construct_and_start_replacement_runtime(
    engine: ScreensaverEngine,
    *,
    event: str,
    show_first_image: bool = True,
) -> bool:
    """Construct one replacement after destruction; reveal remains owner-gated.

    Settings, CUSTOM and monitor-topology replacements all enter here, so one
    path owns construction, the first image and the hang window around them.
    """

    from engine.engine_lifecycle import end_engine_worker_reload_hold
    from engine.runtime_destruction import qt_replacement_may_run

    if not qt_replacement_may_run(engine):
        logger.info(
            "[LIFECYCLE] Replacement runtime construction discarded during terminal shutdown"
        )
        end_engine_worker_reload_hold(engine)
        return False
    engine._runtime_lifecycle_event = event

    # Every caller runs as the continuation of the retiring generation's completed destruction barrier (and, for
    # Settings, the dialog's): those owners were judged by reference counting alone. What they left in reference
    # cycles is reclaimed now, once, while no display generation exists (core/performance/gc_policy.py).
    collect_retired = getattr(getattr(engine, "_gc_policy", None), "collect_retired_generations", None)
    if callable(collect_retired):
        collect_retired(event=event)

    # H1 diagnostic: dual-display replacement generations have wedged the whole
    # process (every thread stops logging) both during construction and, on the
    # 2026-09-25 double wake, after construction while the first image and first
    # frames were still outstanding. A healthy replacement reaches its reveal in
    # a few seconds, so the all-thread stack dump stays armed from construction
    # to the generation's coordinated reveal (or its retirement); a fired dump
    # names the wedged frame the breadcrumbs cannot.
    from core.diagnostics.hang_watchdog import disarm as _disarm_hang

    label = replacement_watchdog_label(event, int(getattr(engine, "_runtime_generation", 0)))
    engine._arm_replacement_watchdog(label)
    constructed = False
    try:
        log_lifecycle_resource_snapshot(
            engine,
            event=event,
            stage="before_replacement_construction",
        )
        if not engine._initialize_display():
            logger.error("Failed to initialize replacement display runtime; quitting")
            request_application_quit("replacement_initialize_failed")
            return False
        log_lifecycle_resource_snapshot(
            engine,
            event=event,
            stage="after_replacement_before_first_frame",
        )
        engine._setup_rotation_timer()
        if not engine.start(show_first_image=show_first_image):
            logger.error("Failed to start replacement display runtime; quitting")
            request_application_quit("replacement_start_failed")
            return False
        log_lifecycle_resource_snapshot(
            engine,
            event=event,
            stage="after_restart",
        )
        constructed = True
        return True
    finally:
        # The replacement's Visualizer owner (if any, on the engine worker) has leased the held worker by now; the
        # reload's hold ends here, so a replacement without one retires the worker (slice 5.7).
        end_engine_worker_reload_hold(engine)
        if not constructed:
            engine._replacement_watchdog_label = None
            _disarm_hang(label)


def on_custom_layout_reload_requested(
    engine: ScreensaverEngine,
    request_kind: str = "custom_layout_commit",
    runtime_generation: int | None = None,
    display_manager_identity: int | None = None,
) -> None:
    """Queue a committed CUSTOM reload for a later engine-owned GUI turn."""
    if bool(getattr(engine, "_settings_dialog_active", False)):
        logger.info(
            "[LIFECYCLE] CUSTOM reload ignored while Settings owns runtime recreation"
        )
        return
    if getattr(engine, "_pending_runtime_destruction_barrier", None) is not None:
        logger.info(
            "[LIFECYCLE] Duplicate CUSTOM reload ignored while recreation is active"
        )
        return
    manager = getattr(engine, "display_manager", None)
    if manager is None or not bool(getattr(engine, "_display_initialized", False)):
        logger.info(
            "[LIFECYCLE] Stale CUSTOM reload ignored without a current display runtime"
        )
        return

    current_generation = int(
        getattr(manager, "_runtime_generation", getattr(engine, "_runtime_generation", -1))
    )
    current_manager_identity = id(manager)
    source_generation = (
        current_generation if runtime_generation is None else int(runtime_generation)
    )
    source_manager_identity = (
        current_manager_identity
        if display_manager_identity is None
        else int(display_manager_identity)
    )
    if (
        source_generation != current_generation
        or source_manager_identity != current_manager_identity
    ):
        logger.info(
            "[LIFECYCLE] Stale CUSTOM reload rejected source_generation=%s "
            "current_generation=%s source_manager=%s current_manager=%s",
            source_generation,
            current_generation,
            source_manager_identity,
            current_manager_identity,
        )
        return

    intent = CustomLayoutReloadIntent(
        request_kind=str(request_kind or "custom_layout_commit"),
        runtime_generation=source_generation,
        display_manager_identity=source_manager_identity,
    )
    from engine.layout_load import RENEWED_KINDS

    pending = getattr(engine, "_pending_custom_layout_reload_intent", None)
    if pending is not None and (intent.request_kind in RENEWED_KINDS or pending.request_kind not in RENEWED_KINDS):
        logger.info(
            "[LIFECYCLE] Duplicate CUSTOM reload admission ignored pending=%s requested=%s",
            pending,
            intent,
        )
        return
    if pending is not None:     # a layout load is fading out; this generation is at fault, so it is replaced instead
        manager.renewal_fades.cancel_fade_out(restore=False)
        logger.info("[LIFECYCLE] CUSTOM reload supersedes pending=%s requested=%s", pending, intent)

    engine._pending_custom_layout_reload_intent = intent
    logger.info(
        "CUSTOM layout reload queued kind=%s generation=%s manager=%s",
        intent.request_kind,
        intent.runtime_generation,
        intent.display_manager_identity,
    )
    ThreadManager.single_shot(
        0,
        partial(_admit_custom_layout_reload, engine, intent),
    )


def _admit_custom_layout_reload(
    engine: ScreensaverEngine,
    intent: CustomLayoutReloadIntent,
    *,
    faded: bool = False,
) -> None:
    """Validate and admit one immutable CUSTOM intent after Edit returns, and again once a layout load's old layer has
    faded out (``faded``). A layout load keeps the windows (``engine.layout_load``); what that refuses, and every other
    request, replaces the display generation."""

    if getattr(engine, "_pending_custom_layout_reload_intent", None) != intent:
        logger.info("[LIFECYCLE] Superseded CUSTOM reload admission rejected")
        return
    engine._pending_custom_layout_reload_intent = None

    manager = getattr(engine, "display_manager", None)
    if (
        bool(getattr(engine, "_terminal_shutdown_requested", False))
        or bool(getattr(engine, "_settings_dialog_active", False))
        or getattr(engine, "_pending_runtime_destruction_barrier", None) is not None
        or manager is None
        or not bool(getattr(engine, "_display_initialized", False))
        or int(getattr(manager, "_runtime_generation", -1)) != intent.runtime_generation
        or id(manager) != intent.display_manager_identity
    ):
        logger.info(
            "[LIFECYCLE] CUSTOM reload admission rejected after runtime ownership changed "
            "kind=%s generation=%s manager=%s",
            intent.request_kind,
            intent.runtime_generation,
            intent.display_manager_identity,
        )
        if faded and manager is not None:
            manager.renewal_fades.reopen()      # nothing renews behind the closed gates after all
        return

    logger.info(
        "CUSTOM layout reload admitted kind=%s generation=%s manager=%s faded=%s",
        intent.request_kind,
        intent.runtime_generation,
        intent.display_manager_identity,
        faded,
    )
    if _layout_load_keeps_the_windows(engine, manager, intent, faded):
        return
    from engine.settings_session import drop_deferred_settings_request

    drop_deferred_settings_request(engine, "the display generation is rebuilt")

    try:
        log_lifecycle_resource_snapshot(
            engine,
            event="custom_edit",
            stage="before_stop",
        )
        # stop(exit_app=False) is the single full teardown authority.
        engine.stop(exit_app=False, reason="custom_edit")
        log_lifecycle_resource_snapshot(
            engine,
            event="custom_edit",
            stage="after_stop",
        )
        log_lifecycle_resource_snapshot(
            engine,
            event="custom_edit",
            stage="after_display_cleanup",
        )

        from engine.runtime_destruction import continue_after_runtime_destruction

        continue_after_runtime_destruction(
            engine,
            partial(_restart_after_custom_runtime_destroyed, engine),
        )
    except Exception as e:
        logger.critical(
            "[LIFECYCLE] CUSTOM Edit reload aborted after teardown/rebuild failure: %s",
            e,
            exc_info=True,
        )
        from engine.runtime_destruction import exit_application_after_quick_release

        exit_application_after_quick_release(1, "custom_reload_failed", engine=engine)


def _layout_load_keeps_the_windows(
    engine: ScreensaverEngine, manager: Any, intent: CustomLayoutReloadIntent, faded: bool,
) -> bool:
    """Whether ``engine.layout_load`` answers the request on the kept windows. The intent stays pending while the old
    layer fades out, so a further load joins it and a source change or a Settings request waits for its end."""

    from engine import layout_load

    if intent.request_kind not in layout_load.RENEWED_KINDS:
        return False
    engine._pending_custom_layout_reload_intent = intent
    fading = kept = False
    try:
        kept = layout_load.show_stored_layout(
            engine, manager, intent.request_kind, faded=faded,
            again=partial(_admit_custom_layout_reload, engine, intent, faded=True))
        fading = kept and manager.renewal_fades.is_fading_out
    except Exception:
        logger.exception("[LAYOUT_LOAD] %s takes the full rebuild", intent.request_kind)
    finally:
        if not fading:
            engine._pending_custom_layout_reload_intent = None
    if kept and not fading:
        layout_load.after_the_load(engine, manager)
    return kept


def _restart_after_custom_runtime_destroyed(engine: ScreensaverEngine) -> None:
    from engine.runtime_destruction import qt_replacement_may_run

    if not qt_replacement_may_run(engine):
        return

    suppress_runtime_pointer_input(
        700,
        reason="custom_layout_runtime_reload",
    )
    try:
        if engine.settings_manager is not None:
            engine.settings_manager.load()
    except Exception:
        logger.debug(
            "Settings reload after custom layout commit failed",
            exc_info=True,
        )

    if _construct_and_start_replacement_runtime(engine, event="custom_edit"):
        logger.info("CUSTOM layout runtime reload complete")


# ------------------------------------------------------------------
# Source reconfiguration
# ------------------------------------------------------------------

def on_sources_changed(engine: ScreensaverEngine) -> None:
    """Handle source configuration changes.

    State transition: RUNNING -> REINITIALIZING -> RUNNING

    Reinitializes sources and rebuilds the image queue when the user
    adds/removes folders or RSS feeds in settings. This ensures new
    sources are available immediately without restarting the screensaver.

    CRITICAL: Uses REINITIALIZING state (not STOPPING) so that:
    - _shutting_down property returns False
    - Async RSS loading continues (does NOT abort)
    This was the root cause of the RSS reload bug.
    """
    from engine.screensaver_engine import EngineState

    if (getattr(engine, "_settings_dialog_active", False) or engine._is_state(EngineState.STOPPED)
            or getattr(engine, "_pending_runtime_destruction_barrier", None) is not None
            or getattr(engine, "_pending_custom_layout_reload_intent", None) is not None):
        engine._sources_changed_during_settings = True
        logger.info(
            "Sources changed while settings/runtime restart is active; deferring source rebuild until settings close"
        )
        return

    logger.info("Sources changed, reinitializing...")
    try:
        applied = reinitialize_sources_in_place(engine)
    except Exception:
        # The source method logged its exact failing stage. EventSystem catches subscriber exceptions, so simply
        # propagating here would leave a partial source generation running without recovery.
        applied = False
    if not applied:
        engine._sources_changed_during_settings = True
        logger.error("[SOURCES] Source change requires runtime reconstruction; requesting existing lifecycle recovery")
        on_custom_layout_reload_requested(engine, request_kind="sources_reconfiguration_failed")


def _rss_merge_lock(engine: ScreensaverEngine):
    lock = getattr(engine, "_rss_merge_lock", None)
    if lock is None:
        import contextlib
        return contextlib.nullcontext()
    return lock


def reinitialize_sources_in_place(engine: ScreensaverEngine) -> bool:
    """Rebuild the image sources, the queue, the prefetcher and the background RSS refresh from the store, on the
    running generation (no display rebuild). True only when every stage succeeds; False for invalid sources/queue.
    Owner failures raise with the failing stage logged so the Settings close takes its existing labelled rebuild.

    The same steps as a fresh start's source initialisation (``ScreensaverEngine._initialize_image_sources`` with a
    source change pending, then ``_start_rss_background_refresh_if_needed``), so what runs afterwards is what a fresh
    start from the same store configures. Every replaced owner is released on every path, before anything is rebuilt
    (reference counting only; nothing here relies on the garbage collector):

    * the prefetcher's in-flight work is invalidated (``clear_inflight``: its generation advances, its active batch is
      cancelled) and the cache is cleared; after the queue is built, the cache and the prefetcher are rebuilt by a fresh
      start's own construction (``_initialize_cache_prefetcher``: the stored budget and concurrency) and the old ones
      dropped. A cache that was never initialized (the sources still wait for a display) is left to that start;
    * the old RSS coordinator is stopped through its own stop route (``request_stop``: in-flight passes abort, late
      results are rejected by identity) and dropped;
    * the background refresh timer is stopped and deleted (``stop_qtimer_safe``, the teardown's own route) and re-armed
      from the new coordinator and the stored interval, or not at all when no RSS source remains. Before L3-c it was
      neither stopped nor re-armed here: a removed RSS source kept a dead timer, an added one had none, and a changed
      ``sources.rss_refresh_minutes`` never reached it.

    State transition: RUNNING -> REINITIALIZING -> RUNNING (not a shutdown: async RSS loading continues).
    """
    from engine.engine_lifecycle import stop_qtimer_safe
    from engine.screensaver_engine import EngineState

    was_running = engine._running
    if was_running:
        engine._transition_state(EngineState.REINITIALIZING)
    rebuilt = False
    stage = "prefetch invalidation"
    try:
        # Invalidate prefetch ownership before clearing the cache. A callback that
        # completes on either side of this boundary must be rejected or cleared,
        # never repopulate the new source generation after cache.clear().
        # ``is not None``, never truthiness: ``ImageCache`` has ``__len__``, so an empty cache is falsy (before L3-c the
        # cache this function had just cleared made the prefetcher's replacement below never run).
        if engine._prefetcher is not None:
            engine._prefetcher.clear_inflight()
            engine._prefetcher = None
        stage = "cache clear"
        if engine._image_cache is not None:
            engine._image_cache.clear()
            logger.info("Image cache cleared due to source change")
        stage = "source retirement"
        timer = getattr(engine, "_rss_refresh_timer", None)
        engine._rss_refresh_timer = None
        if timer is not None:
            stop_qtimer_safe(engine, timer, description="Background RSS refresh timer")
        engine.folder_sources.clear()
        # L3-c audit M1: the old coordinator is retired under the merge lock its jobs re-check their identity under, so
        # once this block ends no job of the old coordinator adds to or removes from any queue.
        with _rss_merge_lock(engine):
            old_coordinator = engine.rss_coordinator
            engine.rss_coordinator = None
            if old_coordinator is not None:
                old_coordinator.request_stop()
        old_queue = getattr(engine, "image_queue", None)

        stage = "source and queue build"
        if not engine._initialize_sources() or not engine._build_image_queue():
            # L3-c audit S3: the old queue is kept (``_build_image_queue`` installs its queue before it can fail), and
            # whatever the failed attempt started is retired the same way. What runs is named: a Settings close takes
            # the rebuild, whose fresh start decides as at startup; a direct source event requests the same existing
            # reconstruction authority on its next GUI turn.
            with _rss_merge_lock(engine):
                failed_coordinator = engine.rss_coordinator
                engine.rss_coordinator = None
                if failed_coordinator is not None:
                    failed_coordinator.request_stop()
                engine.image_queue = old_queue
            logger.error("[SOURCES] Source change not applied: no valid source or no queue from the stored sources; "
                         "the previous queue is kept with no folder source, no RSS coordinator and no background "
                         "refresh until the caller's runtime reconstruction")
            return False
        logger.info("Image queue rebuilt with updated sources")
        stage = "cache and prefetch replacement"
        if engine._image_cache is not None:
            # A fresh start's own construction: a new cache with the stored, clamped budget and a prefetcher over it
            # (whose pending-byte budget derives from the cache's). Before 7 Dec only the prefetcher was replaced, over
            # the old cache, so a cache budget changed with the sources kept the start's budget.
            engine._initialize_cache_prefetcher()
            logger.info("Image cache and prefetcher rebuilt with updated queue")
        else:
            logger.debug("Skipping cache and prefetcher rebuild — image cache not initialized yet")
        stage = "RSS refresh admission"
        engine._start_rss_background_refresh_if_needed()
        rebuilt = True
        return True
    except Exception as exc:
        logger.error("[SOURCES] Source reconfiguration failed at %s: %s: %s", stage, type(exc).__name__, exc)
        raise
    finally:
        if was_running:
            engine._transition_state(EngineState.RUNNING)
            logger.info("Sources reinitialization %s, engine back to RUNNING", "complete" if rebuilt else "failed")
