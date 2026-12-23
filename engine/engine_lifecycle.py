"""Engine Lifecycle - Extracted from screensaver_engine.py.

Contains stop, cleanup, and QTimer safety helpers for the engine
shutdown sequence. All functions accept the engine instance as the
first parameter to preserve the original interface.
"""

from __future__ import annotations

from typing import Optional, TYPE_CHECKING

from PySide6.QtCore import QCoreApplication, QTimer, QMetaObject, Qt, QThread

from core.logging.logger import (
    get_logger,
    is_cache_logging_enabled,
    is_perf_metrics_enabled,
)

if TYPE_CHECKING:
    from engine.screensaver_engine import ScreensaverEngine

logger = get_logger(__name__)


# ------------------------------------------------------------------
# QTimer safety helper
# ------------------------------------------------------------------

def stop_qtimer_safe(
    engine: ScreensaverEngine,
    timer: Optional[QTimer],
    *,
    description: str,
) -> None:
    """Stop/delete a QTimer on its owning thread."""
    if timer is None:
        return
    try:
        if QThread.currentThread() is timer.thread():
            if timer.isActive():
                timer.stop()
            try:
                timer.deleteLater()
            except Exception as _e:
                logger.debug("[ENGINE] Exception suppressed: %s", _e)
        else:
            QMetaObject.invokeMethod(
                timer,
                "stop",
                Qt.ConnectionType.QueuedConnection,
            )
            QMetaObject.invokeMethod(
                timer,
                "deleteLater",
                Qt.ConnectionType.QueuedConnection,
            )
        logger.debug("%s stopped", description)
    except Exception as exc:
        logger.debug("%s stop failed: %s", description, exc, exc_info=True)


# ------------------------------------------------------------------
# The engine worker across a display reload (native core P2b slice 5.7)
# ------------------------------------------------------------------

def hold_engine_worker_for_reload(engine: ScreensaverEngine, reason: str) -> None:
    """A display reload (a CUSTOM layout commit, a monitor topology change) keeps the Visualizer's engine worker running
    from the old generation's teardown until its replacement is constructed, so the rebuilt owner adopts it instead of
    spawning a fresh one (``widgets.spotify_visualizer.engine_worker_lifetime``). Only on the engine-worker path (the
    default): in process, nothing is imported or held. A hold left by an earlier reload is ended first."""
    end_engine_worker_reload_hold(engine)
    from core.diagnostics.experiment_flags import visualizer_engine_worker_admitted

    if not visualizer_engine_worker_admitted():
        return
    from widgets.spotify_visualizer import engine_worker_lifetime

    if reason in engine_worker_lifetime.RELOAD_REASONS:
        engine._engine_worker_reload_hold = engine_worker_lifetime.hold_for_reload(reason)


def end_engine_worker_reload_hold(engine: ScreensaverEngine) -> None:
    """The reload's replacement was constructed (or will not be): the worker lives on only if its owner leased it."""
    token = getattr(engine, "_engine_worker_reload_hold", None)
    if not isinstance(token, int):
        return
    engine._engine_worker_reload_hold = None
    from widgets.spotify_visualizer import engine_worker_lifetime

    engine_worker_lifetime.end_hold(token)


# ------------------------------------------------------------------
# Display runtime teardown
# ------------------------------------------------------------------

def teardown_display_runtime(
    engine: ScreensaverEngine,
    *,
    reason: str,
    terminal: bool = False,
) -> object | None:
    """Clean one display runtime and queue its Qt roots for destruction.

    Producer shutdown and strict GL deletion complete synchronously.  The
    returned barrier represents only Qt/Python root destruction, which must be
    observed on a later event-loop turn before constructing a replacement.
    ``terminal`` (an exiting stop, whatever its reason) arms the terminal
    barrier, whose drain the quit waits for.
    """
    # Invalidate delayed admission before any retained widget owner can retire.
    # Otherwise finishing a canceled feed lease could replay a rotation while
    # the display generation is being destroyed.
    gate = getattr(engine, "_refresh_transition_gate", None)
    if gate is not None:
        gate.close()
        from core.threading.refresh_transition_gate import install_gate
        install_gate(None)
    # RSS jobs are generation-owned producers too. Retire them before the
    # barrier, including topology/CUSTOM paths that do not enter stop().
    coordinator = getattr(engine, "rss_coordinator", None)
    if coordinator is not None:
        coordinator.request_stop()
    rss_timer = getattr(engine, "_rss_refresh_timer", None)
    if rss_timer is not None:
        stop_qtimer_safe(engine, rss_timer, description="Background RSS refresh timer")
        engine._rss_refresh_timer = None
    engine._image_sources_waiting_for_display = True
    manager = getattr(engine, "display_manager", None)
    if manager is None:
        engine._display_initialized = False
        return None
    # The retiring generation leaves the pause owner first: no pause or power edge reaches it from here (the owner's
    # state is kept for the next generation, which binds at its construction).
    pause_owner = getattr(engine, "pause_owner", None)
    if pause_owner is not None:
        pause_owner.unbind(manager)
    from core.diagnostics import lifecycle_window

    lifecycle_window.open_window(f"teardown:{reason}")   # closed by the next reveal, if any
    # The generation was frozen at its reveal: thaw it before its destruction barrier, on every teardown path
    # (stop() thaws too; this covers the topology/CUSTOM replacements that do not enter it). Idempotent.
    thaw = getattr(getattr(engine, "_gc_policy", None), "thaw_for_runtime_retirement", None)
    if callable(thaw):
        thaw()

    retiring_generation = getattr(manager, "_runtime_generation", None)
    barrier = None
    try:
        from PySide6.QtCore import QObject
        from engine.runtime_destruction import create_runtime_destruction_barrier

        app = QCoreApplication.instance()
        qt_event_loop_available = (
            app is not None and not QCoreApplication.closingDown()
        )
        if (
            isinstance(manager, QObject)
            and qt_event_loop_available
            and reason != "engine_cleanup"
        ):
            # Terminal exit arms a terminal-purpose barrier so the same Quick/
            # QObject/Python/resource drain that replacement already proves is
            # observed before QCoreApplication.quit(); it never admits a replacement
            # continuation. engine_cleanup runs on the final teardown path where
            # the loop may already be gone, so it stays barrier-free. Every
            # exiting stop is terminal, whatever its reason: keyed on the reason
            # "application_exit" alone, ``--exit-after`` ("cli_exit_after") and
            # "no_display_shown" armed a replacement barrier, which cancels itself
            # under terminal shutdown, so the loop ended with the Quick windows
            # still alive (a Vulkan window alive at process end crashes it).
            purpose = "terminal" if terminal else "replacement"
            barrier = create_runtime_destruction_barrier(
                engine,
                manager,
                reason=reason,
                retiring_generation=retiring_generation,
                purpose=purpose,
            )
    except Exception:
        logger.critical(
            "[LIFECYCLE] Failed to arm retired-runtime destruction tracking",
            exc_info=True,
        )
        raise

    display_count = manager.get_display_count()
    logger.info(
        "[LIFECYCLE] Full display teardown started reason=%s count=%d",
        reason,
        display_count,
    )

    if is_perf_metrics_enabled():
        states = manager.describe_display_states()
        logger.info(
            "[PERF][ENGINE] pre_teardown_display_states reason=%s count=%d states=%s",
            reason,
            display_count,
            states,
        )

    disconnect_monitor_detection = getattr(
        manager, "disconnect_monitor_detection", None
    )
    if callable(disconnect_monitor_detection):
        disconnect_monitor_detection()

    quiesce = getattr(manager, "quiesce_all", None)
    if callable(quiesce):
        quiesce()
    # Full runtime teardown must never route through ``clear_all``. Clearing is
    # a live-runtime operation: an active transition is cancelled to its
    # destination and completion callbacks are dispatched. During replacement
    # or terminal destruction the retiring generation must instead be fenced,
    # then let each Quick runtime silently terminalize its retained transition.

    thread_manager = getattr(engine, "thread_manager", None)
    cancel_generation_callbacks = getattr(
        thread_manager,
        "cancel_scheduled_single_shots",
        None,
    )
    if retiring_generation is not None and callable(cancel_generation_callbacks):
        cancelled_callbacks = cancel_generation_callbacks(retiring_generation)
        if cancelled_callbacks:
            logger.info(
                "[LIFECYCLE] Cancelled %d delayed callbacks for retiring generation=%s",
                cancelled_callbacks,
                retiring_generation,
            )
    reject_generation_ui = getattr(
        thread_manager,
        "cancel_queued_ui_callbacks",
        None,
    )
    if retiring_generation is not None and callable(reject_generation_ui):
        queued_callbacks = reject_generation_ui(retiring_generation)
        if queued_callbacks:
            logger.info(
                "[LIFECYCLE] Rejected %d queued UI callbacks for retiring generation=%s",
                queued_callbacks,
                retiring_generation,
            )
    # The retiring generation's application-service leases go with its
    # callbacks; the services themselves stay (core.application_services).
    retire_service_leases = getattr(
        getattr(engine, "application_services", None),
        "retire_generation",
        None,
    )
    if retiring_generation is not None and callable(retire_service_leases):
        retire_service_leases(retiring_generation)

    try:
        from core.performance.resource_metrics import log_lifecycle_resource_snapshot

        log_lifecycle_resource_snapshot(
            engine,
            event=reason,
            stage="after_producers_stopped",
        )
    except Exception:
        logger.debug("Lifecycle producer-stop snapshot failed", exc_info=True)

    cleanup_manager = getattr(manager, "cleanup", None)
    if not callable(cleanup_manager):
        raise RuntimeError("DisplayManager has no cleanup() contract")
    cleanup_manager()

    try:
        from core.performance.resource_metrics import log_lifecycle_resource_snapshot

        log_lifecycle_resource_snapshot(
            engine,
            event=reason,
            stage="after_gl_display_cleanup",
        )
    except Exception:
        logger.debug("Lifecycle GL/display snapshot failed", exc_info=True)

    flush_urls = getattr(manager, "flush_deferred_reddit_urls", None)
    if callable(flush_urls):
        flush_urls(ensure_widgets_dismissed=True)

    retire_manager = getattr(manager, "retire_runtime", None)
    if callable(retire_manager):
        retire_manager()
    else:
        delete_later = getattr(manager, "deleteLater", None)
        if callable(delete_later):
            delete_later()

    if getattr(engine, "display_manager", None) is manager:
        engine.display_manager = None
    engine._display_initialized = False
    engine._display_initializing = False
    engine._pending_displays_ready_generation = None
    engine._loading_in_progress = False
    if barrier is not None:
        engine._pending_runtime_destruction_barrier = barrier
        barrier.seal()
    try:
        from core.performance.resource_metrics import log_lifecycle_resource_snapshot

        log_lifecycle_resource_snapshot(
            engine,
            event=reason,
            stage="after_roots_queued",
        )
    except Exception:
        logger.debug("Lifecycle root-queue snapshot failed", exc_info=True)
    logger.info(
        "[LIFECYCLE] Full display teardown complete reason=%s generation=%s",
        reason,
        getattr(engine, "_runtime_generation", "unknown"),
    )
    return barrier

# ------------------------------------------------------------------
# Engine stop
# ------------------------------------------------------------------

def retire_display_power(engine: ScreensaverEngine) -> None:
    """Retire the engine's process-scoped display-power authority (idempotent)."""
    display_power = getattr(engine, "_display_power", None)
    if display_power is None:
        return
    try:
        display_power.retire()
    except Exception as e:
        logger.warning("Display power authority retirement failed: %s", e, exc_info=True)


def retire_running_apps(engine: ScreensaverEngine) -> None:
    """This app is gone for our others (``core.running_apps``; idempotent)."""
    apps = getattr(engine, "_running_apps", None)
    if apps is None:
        return
    engine._running_apps = None
    try:
        apps.close()
    except Exception:
        logger.warning("Retiring the running-apps sign failed", exc_info=True)


def retire_application_services(engine: ScreensaverEngine, *, reason: str) -> None:
    """Terminal only: retire the engine's application-service tier (idempotent).

    Never called by a non-terminal stop: Settings, CUSTOM and monitor-topology
    teardowns revoke only the retiring generation's leases.
    """
    retire_all = getattr(getattr(engine, "application_services", None), "retire_all", None)
    if not callable(retire_all):
        return
    try:
        retire_all(reason=reason)
    except Exception as e:
        logger.warning("Application service retirement failed: %s", e, exc_info=True)


def retire_terminal_resources(engine: ScreensaverEngine, *, reason: str) -> bool:
    """Terminal only, exactly once per engine: the process-scoped resources a terminal exit retires.

    The beat engine's audio worker, the usage sampler, the display-power source, the sign that this app runs, the
    ProcessSupervisor and its workers, the network admission fence, the application-service tier and the ThreadManager, in that order.
    Reached from the terminal stop's finalization (after its barrier) and, as the backstop, from
    ``finalize_after_event_loop`` when the loop ended through a bare ``QCoreApplication.exit`` that skipped it.
    Returns whether this call retired them (False: already retired).
    """
    if getattr(engine, "_terminal_resources_retired", False):
        return False
    engine._terminal_resources_retired = True
    logger.info("[LIFECYCLE] Retiring terminal resources reason=%s", reason)
    # Force-stop shared beat engine audio worker to release audio threads
    try:
        from widgets.spotify_visualizer.beat_engine import BeatEngineRegistry
        BeatEngineRegistry.get_instance().clear()     # the one authority: force-stops its engine
        logger.info("Shared beat engine audio worker force-stopped")
    except Exception as e:
        logger.debug("Beat engine force-stop failed: %s", e)

    # The opt-in sampler shares the app ThreadManager and must quiesce
    # before that pool. Keep it alive across settings pauses so a profiling
    # run remains continuous through the stop/restart cycle.
    usage_telemetry = getattr(engine, "_usage_telemetry", None)
    if usage_telemetry is not None:
        try:
            usage_telemetry.stop()
        except Exception as e:
            logger.debug("[USAGE] Failed to stop usage telemetry: %s", e)
        engine._usage_telemetry = None

    # Unregister the process-scoped display-power source before the
    # ThreadManager (its Linux listener lane) shuts down.
    retire_display_power(engine)
    # The displays are gone and nothing listens any more: a Dashboard this Screensaver paused goes on now, not after the
    # seconds the workers and the pool may take to end.
    retire_running_apps(engine)

    # Shutdown ProcessSupervisor and all workers
    if engine._process_supervisor:
        logger.info("Shutting down ProcessSupervisor...")
        try:
            engine._process_supervisor.shutdown()
            logger.info("ProcessSupervisor shutdown complete")
        except Exception as e:
            logger.warning("ProcessSupervisor shutdown failed: %s", e, exc_info=True)

    # Shutdown ThreadManager to stop all IO/compute threads
    if engine.thread_manager:
        logger.info("Shutting down ThreadManager...")
        # Process exit fence: network lookups still in progress return at once
        # and new ones are refused, so no IO worker is left waiting on a
        # stalled DNS server (core/network/bounded_dns.py).
        from core.network.bounded_dns import close_network_admission

        close_network_admission()
        # Application services retire after the network fence (their in-flight
        # lookups return at once) and before the pool their work runs on.
        retire_application_services(engine, reason=reason)
        try:
            # wait=True so pool threads are joined here, within the timeout.
            # A worker still running afterwards is NOT killed by the OS at
            # process exit: ThreadPoolExecutor workers are non-daemon and the
            # interpreter joins them, so a stuck one keeps the process alive
            # after the saver has visibly closed. Network work therefore has
            # to be bounded at its own transport (bounded DNS, socket timeouts,
            # retirement fences); this barrier must not be weakened instead.
            shutdown_complete = engine.thread_manager.shutdown(
                wait=True,
                timeout=5.0,
            )
            if shutdown_complete is False:
                raise RuntimeError(
                    "ThreadManager still has executing compute-lane work"
                )
            logger.info("ThreadManager shutdown complete")
        except Exception as e:
            logger.warning("ThreadManager shutdown failed: %s", e, exc_info=True)
    else:
        retire_application_services(engine, reason=reason)
    return True


def _run_stop_finalization(engine: ScreensaverEngine, exit_app: bool) -> None:
    """Stop-sequence finalization (worker/process shutdown, housekeeping, quit).

    For a non-terminal stop this runs synchronously. For terminal exit it is the
    barrier continuation, executed only after the terminal-purpose destruction
    barrier proves the asynchronous Quick retirement drained — so the event loop
    is never ended while Quick roots are still live. Semantics are unchanged from
    the previous inline tail; only the timing of the terminal case moved.
    """
    from engine.screensaver_engine import EngineState

    # Terminal resources retire once, here or in the post-loop backstop (finalize_after_event_loop).
    if exit_app:
        retire_terminal_resources(engine, reason="application_exit")

    # Emit a concise image cache summary for profiling.
    # Dual-tagged for the PERF and cache sidecars so cache investigations
    # retain their bounded stop summary without adding it to the main log.
    if is_perf_metrics_enabled() or is_cache_logging_enabled():
        try:
            if engine._image_cache is not None:
                stats = engine._image_cache.get_stats()
                logger.info(
                    "[PERF] [CACHE] ImageCache: items=%d/%d, mem=%.1f/%.0fMB, hits=%d, "
                    "misses=%d, hit_rate=%.1f%%%%, evictions=%d",
                    stats.get('item_count', 0),
                    stats.get('max_items', 0),
                    stats.get('memory_usage_mb', 0.0),
                    stats.get('max_memory_mb', 0.0),
                    stats.get('hits', 0),
                    stats.get('misses', 0),
                    stats.get('hit_rate_percent', 0.0),
                    stats.get('evictions', 0),
                )
                logger.info(
                    "[PERF] [CACHE] ImageCacheRepresentations: raw_items=%d raw_mb=%.1f "
                    "scaled_items=%d scaled_mb=%.1f raw_evictions=%d scaled_evictions=%d "
                    "raw_evicted_mb=%.1f scaled_evicted_mb=%.1f replacements=%d "
                    "idempotent_puts_avoided=%d",
                    int(stats.get("raw_items", 0)),
                    int(stats.get("raw_bytes", 0)) / (1024 * 1024),
                    int(stats.get("scaled_items", 0)),
                    int(stats.get("scaled_bytes", 0)) / (1024 * 1024),
                    int(stats.get("raw_evictions", 0)),
                    int(stats.get("scaled_evictions", 0)),
                    int(stats.get("raw_evicted_bytes", 0)) / (1024 * 1024),
                    int(stats.get("scaled_evicted_bytes", 0)) / (1024 * 1024),
                    int(stats.get("replacements", 0)),
                    int(stats.get("idempotent_puts_avoided", 0)),
                )
            cache_flow = getattr(engine, "_cache_runtime_stats", None)
            if isinstance(cache_flow, dict):
                logger.info(
                    "[PERF] [CACHE] ImageCacheFlow: scaled_hits=%d "
                    "scaled_misses=%d worker_requests=%d worker_authority_failures=%d "
                    "scaled_prefetch_requests=%d "
                    "scaled_prefetch_completed=%d prefetch_source_paths=%d "
                    "prefetch_skipped_display_ready=%d "
                    "scaled_consumed_released=%d "
                    "prefetch_resume_scheduled=%d prefetch_resume_runs=%d",
                    int(cache_flow.get("scaled_hits", 0)),
                    int(cache_flow.get("scaled_misses", 0)),
                    int(cache_flow.get("worker_requests", 0)),
                    int(cache_flow.get("worker_authority_failures", 0)),
                    int(cache_flow.get("scaled_prefetch_requests", 0)),
                    int(cache_flow.get("scaled_prefetch_completed", 0)),
                    int(cache_flow.get("prefetch_source_paths", 0)),
                    int(
                        cache_flow.get(
                            "prefetch_skipped_display_ready",
                            0,
                        )
                    ),
                    int(cache_flow.get("scaled_consumed_released", 0)),
                    int(cache_flow.get("prefetch_resume_scheduled", 0)),
                    int(cache_flow.get("prefetch_resume_runs", 0)),
                )
        except Exception as e:
            logger.debug("[PERF] ImageCache summary logging failed: %s", e, exc_info=True)

    # Clear class-level flag for widget perf logging
    with engine._instance_lock:
        engine.__class__._instance_running = False

    # Transition to final state
    if not exit_app:
        # If not exiting, transition to STOPPED (can restart)
        engine._transition_state(EngineState.STOPPED)
    # If exit_app=True, stay in SHUTTING_DOWN (terminal state)

    engine.stopped.emit()
    logger.info("Screensaver engine stopped")

    # Only exit the Qt event loop if requested
    if exit_app:
        from engine.runtime_destruction import request_application_quit

        request_application_quit("engine_stop")


def finalize_after_event_loop(engine: ScreensaverEngine | None) -> bool:
    """The RUN loop has returned: retire what terminal finalization has not, exactly once (UI thread).

    The terminal stop retires the process-scoped resources in its finalization, after its barrier. A bare
    ``QCoreApplication.exit(1)`` ends the loop without it: the replacement barrier's timeout
    (``RuntimeDestructionBarrier._on_timeout``), the Settings single-shot cancellation failure, a terminal barrier
    whose continuation never ran. ``main.run_screensaver`` calls this once ``app.exec()`` returns, so application
    services, the ProcessSupervisor and the ThreadManager are retired on every exit; after a normal terminal stop it
    does nothing. A still-pending barrier is disarmed first so its continuation can never run afterwards.
    Returns whether the backstop had to retire anything.
    """
    if engine is None or getattr(engine, "_terminal_resources_retired", False):
        return False
    engine._terminal_shutdown_requested = True
    cancel_barrier = getattr(
        getattr(engine, "_pending_runtime_destruction_barrier", None), "cancel_for_terminal_shutdown", None
    )
    if callable(cancel_barrier):
        try:
            cancel_barrier()
        except Exception:
            logger.debug("Pending barrier disarm failed after the event loop", exc_info=True)
    logger.warning("[LIFECYCLE] Event loop ended without terminal finalization; retiring terminal resources")
    return retire_terminal_resources(engine, reason="event_loop_exit_backstop")


def stop(
    engine: ScreensaverEngine,
    exit_app: bool = True,
    *,
    reason: str | None = None,
) -> None:
    """
    Stop the screensaver engine.

    State transition:
        RUNNING -> STOPPING -> STOPPED (if exit_app=False)
        RUNNING -> SHUTTING_DOWN (if exit_app=True, terminal)

    Args:
        engine: ScreensaverEngine instance
        exit_app: If True, quit the application. If False, just stop the engine.
    """
    from engine.screensaver_engine import EngineState

    # Any queued CUSTOM admission belongs to the runtime that is about to be
    # invalidated.  The admitted CUSTOM path clears its own intent before it
    # calls stop(); all other stop owners reject that queued request here.
    engine._pending_custom_layout_reload_intent = None
    # So does a Settings request kept for the end of a layout load's fade: this generation never gets there.
    from engine.settings_session import drop_deferred_settings_request

    drop_deferred_settings_request(engine, "the display generation ends")

    if exit_app:
        pending_barrier = getattr(
            engine, "_pending_runtime_destruction_barrier", None
        )
        if bool(getattr(pending_barrier, "is_terminal", False)) and not bool(
            getattr(pending_barrier, "is_complete", True)
        ):
            # An earlier exiting stop's drain is in progress and its continuation is the quit. Cancelling it here
            # (as a pending replacement barrier is cancelled) quit before the Quick windows retired.
            logger.info(
                "[LIFECYCLE] Exiting stop ignored: the terminal drain is in progress reason=%s",
                reason,
            )
            return
        engine._terminal_shutdown_requested = True
        if getattr(engine, "_settings_session", None) is not None:
            from engine.settings_session import abort_session

            abort_session(engine)       # a live Settings session ends with the process, without a close decision
        cancel_barrier = getattr(
            pending_barrier, "cancel_for_terminal_shutdown", None
        )
        if callable(cancel_barrier):
            cancel_barrier()
        active_dialog = getattr(engine, "_active_settings_dialog", None)
        close_dialog = getattr(active_dialog, "close", None)
        if callable(close_dialog):
            try:
                close_dialog()
            except (RuntimeError, TypeError):
                logger.debug(
                    "[LIFECYCLE] Active Settings dialog already destroyed"
                )
        engine._active_settings_dialog = None
        # Only now, after the dialog's closeEvent could flush a pending sources save (still deferred by the gate).
        engine._settings_dialog_active = False

    current_state = engine._get_state()
    if (
        not exit_app
        and not bool(getattr(engine, "_running", False))
        and current_state not in {
        EngineState.RUNNING,
        EngineState.STARTING,
        EngineState.REINITIALIZING,
        }
    ):
        logger.debug("Engine stop ignored in state=%s", current_state.name)
        return

    lifecycle_reason = str(
        reason
        or ("application_exit" if exit_app else "runtime_reconfiguration")
    )

    # Determine target state based on exit_app
    target_state = EngineState.SHUTTING_DOWN if exit_app else EngineState.STOPPING

    # The revealed generation is frozen (ScreensaverEngine._freeze_revealed_generation): thaw it before the strict
    # Settings/exit destruction barrier judges its owners (teardown_display_runtime thaws again, idempotently, for
    # the paths that do not come through here). Never weaken the barrier, and never collect.
    gc_policy = getattr(engine, "_gc_policy", None)
    thaw = getattr(gc_policy, "thaw_for_runtime_retirement", None)
    if callable(thaw):
        thaw()

    # Transition to stopping/shutting_down state
    # This makes _shutting_down property return True, signaling async tasks to abort
    if not engine._transition_state(
        target_state,
        expected_from=[EngineState.RUNNING, EngineState.STARTING, EngineState.REINITIALIZING]
    ):
        logger.warning(f"Stop called in unexpected state: {engine._get_state().name}")
        # Force transition anyway for safety
        with engine._state_lock:
            engine._state = target_state

    advance_generation = getattr(engine, "_advance_runtime_generation", None)
    if callable(advance_generation):
        advance_generation(lifecycle_reason)
    else:
        engine._runtime_generation = int(getattr(engine, "_runtime_generation", 0)) + 1
    try:
        from core.performance.resource_metrics import log_lifecycle_resource_snapshot

        log_lifecycle_resource_snapshot(
            engine,
            event=lifecycle_reason,
            stage="after_generation_invalidation",
        )
    except Exception:
        logger.debug("Lifecycle generation snapshot failed", exc_info=True)
    engine._pending_displays_ready_generation = None
    engine._pending_monitor_replay_image = None
    engine._prefetch_resume_claim = None

    try:
        logger.info("Stopping screensaver engine...")
        # exit_app parameter intentionally unused in debug log
        logger.debug("Engine stop requested (exit_app=%s)", exit_app)

        # Stop rotation timer (do not delete here to avoid double-delete on repeated stops)
        if engine._rotation_timer:
            stop_qtimer_safe(engine, engine._rotation_timer, description="Engine rotation timer")
            engine._rotation_timer = None

        # The Visualizer's engine worker survives a display reload (held until the replacement is constructed), never
        # Settings or the exit (slice 5.7; a no-op off the engine-worker path).
        if exit_app:
            end_engine_worker_reload_hold(engine)
        else:
            hold_engine_worker_for_reload(engine, lifecycle_reason)

        # A pause is a full runtime boundary: no display, widget, timer, or GL
        # object survives into Settings/CUSTOM reconfiguration.
        teardown_display_runtime(
            engine,
            reason=lifecycle_reason,
            terminal=exit_app,
        )
        # Stop any pending image loads
        engine._loading_in_progress = False

        from core import platform_paths

        # The session ticket belongs to the Windows-only secure-desktop helper.
        if platform_paths.IS_WINDOWS:
            try:
                from core.windows import reddit_helper_runtime
                reddit_helper_runtime.clear_session_ticket(source="engine_stop")
            except Exception as e:
                logger.debug("Helper session ticket cleanup skipped: %s", e)

        if exit_app:
            from engine.runtime_destruction import RuntimeDestructionBarrier

            barrier = getattr(engine, "_pending_runtime_destruction_barrier", None)
            if isinstance(barrier, RuntimeDestructionBarrier) and not barrier.is_complete:
                # Terminal exit must observe the asynchronous Quick retirement to
                # completion before worker/process shutdown and QCoreApplication.quit();
                # ending the event loop earlier destroyed still-live Quick roots at
                # GC (BackgroundRenderItem slot error / access violation, Clock
                # null-model storm). The terminal-purpose barrier runs the
                # finalization exactly once on drain (or on a loud timeout); it
                # never admits a replacement continuation.
                logger.info(
                    "[LIFECYCLE] Terminal shutdown deferred until Quick retirement "
                    "drains generation=%s",
                    getattr(barrier, "retiring_generation", None),
                )
                barrier.then(lambda eng=engine: _run_stop_finalization(eng, True))
                return
        # No barrier armed (no display, or the loop is unavailable), or a
        # non-terminal stop: finalize synchronously with existing semantics.
        _run_stop_finalization(engine, exit_app)

    except Exception as e:
        logger.exception("Engine stop failed: %s", e)
        if exit_app:
            try:
                from engine.runtime_destruction import request_application_quit

                request_application_quit("engine_stop_failed")
            except Exception as quit_error:
                logger.error("Failed to quit application: %s", quit_error)
        raise


# ------------------------------------------------------------------
# Engine cleanup
# ------------------------------------------------------------------

def cleanup(engine: ScreensaverEngine) -> None:
    """Clean up all resources."""
    logger.info("Cleaning up screensaver engine...")
    disconnect_bridge = getattr(engine, "_disconnect_settings_bridge", None)
    if callable(disconnect_bridge):
        disconnect_bridge()
    stop_auto_pause = getattr(engine, "_stop_auto_pause", None)
    if callable(stop_auto_pause):
        stop_auto_pause()

    try:
        pending_barrier = getattr(
            engine, "_pending_runtime_destruction_barrier", None
        )
        cancel_barrier = getattr(
            pending_barrier, "cancel_for_terminal_shutdown", None
        )
        if callable(cancel_barrier):
            cancel_barrier()
        # Stop if running
        if engine._running:
            engine.stop()

        # Emit a concise summary tying together queue stats and transition skips
        # for prefetch vs transition-skip pacing diagnostics.
        # Tagged with "[PERF] Engine summary" so production builds can grep
        # and gate/strip this debug telemetry if desired.
        if is_perf_metrics_enabled():
            try:
                if engine.image_queue:
                    qstats = engine.image_queue.get_stats()
                else:
                    qstats = None
                dstats = None
                if engine.display_manager:
                    try:
                        dstats = engine.display_manager.get_display_info()
                    except Exception as e:
                        logger.debug("[PERF] Engine summary display info failed: %s", e, exc_info=True)
                        dstats = None
                logger.info(
                    "[PERF] Engine summary: queue=%s, displays=%s",
                    qstats,
                    dstats,
                )
            except Exception as e:
                logger.debug("[PERF] Engine summary logging failed: %s", e, exc_info=True)

        # Clean up a residual display stack even if the engine was already stopped.
        teardown_display_runtime(engine, reason="engine_cleanup")
        # Unregister the process-scoped display-power source before its
        # ThreadManager (the Linux listener lane) shuts down.
        retire_display_power(engine)
        retire_running_apps(engine)
        # The application-service tier retires after the display teardown and
        # before the ThreadManager its services' work runs on.
        retire_application_services(engine, reason="engine_cleanup")
        # Cleanup thread manager
        if engine.thread_manager:
            try:
                engine.thread_manager.shutdown()
                logger.debug("Thread manager shut down")
            except Exception as e:
                logger.warning("ThreadManager.shutdown() failed during engine cleanup: %s", e, exc_info=True)

        # Cleanup resource manager
        if engine.resource_manager:
            try:
                engine.resource_manager.cleanup_all()
                logger.debug("Resources cleaned up")
            except Exception as e:
                logger.warning("ResourceManager.cleanup_all() failed during engine cleanup: %s", e, exc_info=True)

        # Clear sources
        engine.folder_sources.clear()
        engine.rss_coordinator = None


        logger.info("Engine cleanup complete")

    except Exception as e:
        logger.exception(f"Cleanup failed: {e}")
