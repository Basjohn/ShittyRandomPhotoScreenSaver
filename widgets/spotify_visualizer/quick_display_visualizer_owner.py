"""Thin Quick per-display visualizer ownership edge (H).

This is the small destination-side assembly that owns one
``VisualizerRuntimeController`` per display/generation and binds it into a
``VisualizerHost`` (a display's ``QuickDisplayRuntime``). It invents no
visualizer subsystem: the controller already owns mode/settings, the shared BeatEngine/source, the authored
``VisualizerLogicalRuntime`` and controller-owned logical tick state, viewport
configuration and render-bridge publication.

Native core P2b (work order 5): by default (``experiment_flags.visualizer_engine_worker_admitted``, read once per
construction; ``--viz-in-process`` keeps the in-process path; on Linux the default is source-level only, never run:
``Linux_Plan.md``), the owner runs its Visualizer on the
engine worker (``engine_worker_link``): the controller keeps no beat engine and runs no tick; each control edge below
is sent to the ``WorkerType.VISUALIZER`` session, and the worker's frames reach the same presentation path through the
controller's logical mailbox (the session's frame mapping, read side). A worker that cannot run (no process
supervisor) or fails to configure or start leaves that activation in process; a session that ends later is replaced
once (the held frame fades out, the new session fades in), and a second failure before that replacement is revealed,
or a failure once the run's recoveries are spent (``engine_worker_link.MAX_RECOVERIES_PER_RUN``), keeps the owner in
process for the run. In process, every edge runs here: the controller's beat engine, capture, DSP and the tick.
"""

from __future__ import annotations

import sys
import time
import weakref
from typing import Any, Callable, Mapping

from core.logging.logger import get_logger, is_viz_diagnostics_enabled
from core.authored_clock import authored_now
from widgets.spotify_visualizer.logical_edges import (
    DEFAULT_LOGICAL_HZ,
    admit_engine_start,
    apply_playback_edge,
    apply_sound_source,
    configure_logical_controller,
    park_logical_side,
    prepare_engine_start,
    release_engine_started_parked,
    start_logical_cadence,
)
from widgets.spotify_visualizer import visualizer_mode_change
from widgets.spotify_visualizer.visualizer_full_display import VisualizerFullDisplay
from widgets.spotify_visualizer.visualizer_host import VisualizerHost
from widgets.spotify_visualizer.visualizer_park import (
    PARK_REASON_DISPLAY_POWER, PARK_REASON_NOTHING_PLAYS, OwedFrame, VisualizerPark)
from widgets.spotify_visualizer.visualizer_place import PlannedOrigin, StoredPlace, VisualizerPlace

logger = get_logger(__name__)

_MODE_TRANSITION_HALF_DURATION_S = 0.25
# Authored first-appearance reveal for the visualizer scene fade. The whole
# visualizer (card + GL content) eases up from zero once per activation so it
# never snaps in when its heavy first frame lands outside the coordinated
# startup-reveal window. This is the visualizer's own single scene-fade
# authority; the generation startup-reveal gate is a separate root multiplicand.
# The native route (``rendering.quick.visualizer.native_route``) fades its item in and out over it too.
ACTIVATION_SCENE_FADE_DURATION_S = 1.3
# So long a Visualizer may take to its first drawn frame before its card says that it is being prepared.
_SAY_PREPARING_AFTER_S = 1.0


def _shared_beat_engine(bar_count: int) -> Any:
    """The production engine factory: the registry's one shared beat engine (imported on first use, so building
    an owner imports no capture code)."""
    from widgets.spotify_visualizer.beat_engine import get_shared_spotify_beat_engine
    return get_shared_spotify_beat_engine(bar_count)


_in_process_path_noted = False


def _note_in_process_path() -> None:
    """Say once per process why the Visualizer runs in process when the engine worker is the product's default:
    the diagnostic ``--viz-in-process`` choice, or a platform whose default is in process (``[PLATFORM]``; none
    today: ``experiment_flags.visualizer_engine_worker_platform_default``). The worker's own fallbacks log at their
    failure."""
    global _in_process_path_noted
    if _in_process_path_noted:
        return
    _in_process_path_noted = True
    from core.diagnostics.experiment_flags import (
        active_experiment_flags,
        visualizer_engine_worker_platform_default,
    )

    if active_experiment_flags().visualizer_engine_worker is False:
        logger.info("[SPOTIFY_VIS][ENGINE_WORKER] --viz-in-process: the Visualizer runs in process for this run")
    elif not visualizer_engine_worker_platform_default():
        logger.info("[PLATFORM] Visualizer engine worker: this platform's default is the in-process path")


class QuickDisplayVisualizerOwner(VisualizerPark):
    """Own + bind one visualizer controller for one Quick display generation."""

    def __init__(
        self,
        host: VisualizerHost,
        *,
        bar_count: int,
        initial_mode: str,
        engine_factory: Callable[[int], Any] | None = None,
        committed_layout_profile_resolver: StoredPlace | None = None,
        planned_origin_resolver: PlannedOrigin | None = None,
        edit_layout_profile_activator: Callable[[str], bool] | None = None,
        card_shadow_kwargs: Mapping[str, object],
        transition_failure_callback: Callable[[str], None] | None = None,
        transition_clock: Callable[[], float] | None = None,
        transition_half_duration_s: float = _MODE_TRANSITION_HALF_DURATION_S,
    ) -> None:
        from widgets.spotify_visualizer.runtime_controller import (
            VisualizerRuntimeController,
        )

        #: Where the Visualizer is shown (``set_host`` moves it; None once retired).
        self._host: VisualizerHost | None = host
        self._controller = VisualizerRuntimeController(
            runtime_generation=host.runtime_generation,
            bar_count=int(bar_count),
            initial_mode=str(initial_mode),
            # The production owner is where the process's one beat engine enters a controller.
            engine_factory=engine_factory if engine_factory is not None else _shared_beat_engine,
        )
        self._controller.logical_mailbox.set_trace_screen_index(
            int(host.screen_index)
        )
        self._place = VisualizerPlace(self, card_shadow_kwargs, committed_layout_profile_resolver, planned_origin_resolver)
        self._mode_change = visualizer_mode_change.VisualizerModeChange(
            self, switch_edit_profile=edit_layout_profile_activator, report_failure=transition_failure_callback)
        self._transition_clock = transition_clock or time.perf_counter
        self._place_followed = False                  # ``_redraw_at_place`` is on its way
        self._transition_half_duration_s = max(
            0.0, float(transition_half_duration_s)
        )
        # ``None`` until the owner first starts: any presentation resolved before
        # then is fully opaque (never hidden). Once armed, the authored scene
        # fade eases 0 -> 1 over ``ACTIVATION_SCENE_FADE_DURATION_S`` sampled
        # against the same clock the mode-transition fade already uses.
        self._activation_fade_started_at: float | None = None
        self._sync: Any = None
        self._publication_wake: Any = None
        self._configured = False
        self._started = False
        self._view_bound = False               # the host may hold this owner's sinks and its listener
        self._engine_acquired = False
        self._retired = False
        self._retiring = False                 # set first by retire(), joined or not (A9-L1)
        self._render_identity: Any = None
        # What ``_say_what_is_prepared`` knows: the activation whose renderer has drawn, the one that has not with the
        # moment that was first seen, and whether the card says so.
        self._drawn_identity: Any = None
        self._undrawn: tuple[Any, float] | None = None
        self._says_preparing = False
        self._first_shown: weakref.WeakMethod | None = None    # ``when_first_shown``: called once, then dropped
        self._full_display = VisualizerFullDisplay(self)
        # Native core P2b: the process path, read once per construction (never an environment flag): the engine worker
        # by default, in process when ``--viz-in-process`` chose it. ``_worker`` is the live
        # ``engine_worker_link.EngineWorkerLink`` while this owner runs on the worker (None: in process);
        # ``_worker_identity`` its engine's (generation, activation id); ``_activation_inputs`` the current
        # activation's resolved inputs (a reconfigure or the in-process fallback re-applies them).
        from core.diagnostics.experiment_flags import visualizer_engine_worker_admitted

        self._engine_worker_admitted = bool(visualizer_engine_worker_admitted())
        if not self._engine_worker_admitted:
            _note_in_process_path()
        self._worker: Any = None
        self._worker_identity: tuple[int, int] | None = None
        self._worker_failures = 0
        self._worker_recovery: dict[str, Any] | None = None
        self._recovery_held: tuple[Any, float] | None = None
        self._activation_inputs: dict[str, Any] | None = None
        self._in_sync_present = False
        self._worker_playback_edges = 0                 # counted for the reactivity diagnostics alone
        self._playback_lease: Any = None                # who says whether music plays (``follow_playback``)
        self._first_preparation_held = False            # plan 13.2t: the first mode's, released at retire if never taken
        # The recovery's deadline: its stage (0 none, 1 the replacement, 2 after the fallback), and which one counts.
        self._recovery_stage = 0
        self._recovery_serial = 0
        # The reader's frame completion (the reflected wallpaper, per session, released with it: audit 8, A8-L1).
        self._frame_completion: Any = None

    @property
    def controller(self) -> Any:
        return self._controller

    def _paused_frame_drawn(self, owed: OwedFrame, now: float) -> bool:
        """Whether the renderer has drawn the current activation (the native route: the core's first drawn frame, not
        the records that only make its pipelines), or will not (``OwedFrame.given_up``)."""
        identity = self._render_identity
        if identity is None:
            return False
        if self._host.visualizer_item.renderer_prepared(identity.mode_id, identity.activation_id):
            return True
        return owed.given_up(now, *self._mode_change.target_preparation(),
                             visualizer_mode_change.PREPARED_REVEAL_DEADLINE_S)

    @property
    def render_identity(self) -> Any:
        return self._render_identity

    @property
    def host(self) -> VisualizerHost | None:
        """Where the Visualizer is shown; None once retired."""
        return self._host

    def when_first_shown(self, call: Callable[[], None]) -> None:
        """``call`` (a method, kept weakly) runs once, when this owner's first frame has gone to its scene."""
        self._first_shown = weakref.WeakMethod(call)

    @property
    def place(self) -> VisualizerPlace:
        """Where the ordinary card stands, and its look."""
        return self._place

    @property
    def full_display(self) -> VisualizerFullDisplay:
        """The card over its whole display, a move to another one, and the neighbour kept ready for it."""
        return self._full_display

    @property
    def mode_change(self) -> visualizer_mode_change.VisualizerModeChange:
        """Another mode or preset: the request, its fades, its deadline."""
        return self._mode_change

    def now(self) -> float:
        """The clock of every fade of this Visualizer."""
        return float(self._transition_clock())

    @property
    def fade_half_s(self) -> float:
        """One half of a fade-through (seconds): the ordinary widgets on this display fade over the same span, out while
        the card fades out at its ordinary rect, back in while the display-wide card fades out (plan 01 M3)."""
        return self._transition_half_duration_s

    @property
    def is_settled(self) -> bool:
        """No change of mode or preset and no recovery is under way."""
        return self._mode_change.phase == "idle"

    @property
    def is_configured(self) -> bool:
        return self._configured

    @property
    def is_bound(self) -> bool:
        return self._sync is not None

    def set_presentation_route(self, resolve: Callable[[], Any], commit: Callable[[Any], None]) -> None:
        """How publications are resolved and shown from now on (``full_display.route``)."""
        self._sync.set_presentation_route(resolve, commit)

    @property
    def is_started(self) -> bool:
        return self._started

    @property
    def link(self) -> Any:
        """The session of the engine's process that runs this Visualizer (``EngineWorkerLink``). None: it runs here."""
        return self._worker

    @property
    def is_retired(self) -> bool:
        return self._retired

    def configure(
        self,
        *,
        logical_kwargs: Mapping[str, Any] | None = None,
        presentation_kwargs: Mapping[str, Any] | None = None,
        technical_config: Mapping[str, Any] | None = None,
        thread_manager: Any | None = None,
        process_supervisor: Any | None = None,
        playing: bool = False,
        activation: Mapping[str, Any] | None = None,
        open_session: bool = True,
    ) -> None:
        """The first activation's configuration (``logical_edges.configure_logical_controller``, shared with the
        engine worker's session): ``activation`` is what the host binding resolved (settings model, resolved
        activation, technical cache; None keeps what the controller holds). ``open_session`` False (the displays are
        off; the host parks the owner before it starts): on the engine worker no session is opened, so no helper is
        started; the displays' return opens it (``_renew_session``)."""
        if self._retired:
            raise RuntimeError("cannot configure a retired visualizer owner")
        controller = self._controller
        if thread_manager is not None:
            controller.thread_manager = thread_manager
        if process_supervisor is not None:
            controller.process_supervisor = process_supervisor
        if (self._engine_worker_admitted and not self._configured and activation is not None
                and logical_kwargs is not None and presentation_kwargs is not None):
            inputs = {**dict(activation), "logical_kwargs": dict(logical_kwargs),
                      "presentation_kwargs": dict(presentation_kwargs)}
            if not open_session:
                self._configure_without_session(inputs, playing=playing)
                self._configured = True
                return
            if self._configure_on_engine_worker(inputs, playing=playing):
                self._configured = True
                self._prepare_first_mode()
                return
        configure_logical_controller(
            self._controller,
            activation=activation,
            logical_kwargs=logical_kwargs,
            presentation_kwargs=presentation_kwargs,
            technical_config=technical_config,
            thread_manager=thread_manager,
            process_supervisor=process_supervisor,
            playing=playing,
            refresh_presentation=self.refresh_backdrop,
        )

        self._configured = True
        self._prepare_first_mode()

    def _prepare_first_mode(self) -> None:
        """Plan 13.2t: a first mode is prepared now, on the pool (its modules, its shader packs, Waveform's floor maps),
        whichever side runs its engine (the draw is on this GUI thread either way: the engine worker only publishes
        frames), not by its program on this thread at its first draw, which falls into the start's own transition. Not
        held: the program takes what it needs."""
        try:
            from rendering.quick.visualizer.native_route import prepare_mode
            from widgets.spotify_visualizer.config_applier import drawn_parameters

            controller = self._controller
            mode_id = str(controller.mode_id)
            self._first_preparation_held = prepare_mode(
                mode_id, controller.thread_manager, drawn_parameters(controller.presentation_state, mode_id))
        except Exception:
            logger.exception("[SPOTIFY_VIS] Could not start the first mode's preparation")

    def refresh_backdrop(self) -> None:
        """Keep the reflected wallpaper (``backdrop.py``) while the active mode reflects it (its
        descriptor's ``backdrop_setting`` above zero, on a tier with reflections), nothing
        otherwise: made once per displayed photograph, here on the GUI thread (~1.4 ms at 4K)."""
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
        from rendering.gl_programs.scene3d import scene3d_detail

        state = self._controller.presentation_state
        setting = get_visualizer_mode_descriptor(self._controller.mode_id).backdrop_setting
        reflects = (bool(setting) and float(getattr(state, f"_{setting}")) > 0.0
                    and scene3d_detail(state._scene3d_detail).reflections)
        # A running transition's incoming photograph wins: the reflection crossfades to it from the
        # transition's start, over its duration (the "seed" a transition already carries), so it
        # has finished changing when the scene adopts the photograph (``visualizer_environment``).
        # Nothing is read unless the mode reflects.
        image, blend_s = self._host.visualizer_environment if reflects else (None, None)
        current = getattr(state, "_backdrop", None)       # nothing is configured before ``configure``
        if image is None:
            if current is not None:
                state._backdrop = None
            return
        if current is not None and current.identity == image.identity:
            return
        from widgets.spotify_visualizer.backdrop import make_visualizer_backdrop

        state._backdrop = make_visualizer_backdrop(image)
        state._backdrop_blend_s = blend_s

    def engine_identity(self) -> tuple[int, int]:
        """The (engine generation, activation id) the host binding binds render admission for: the controller's
        engine's in process, the configured session's on the engine worker (which keeps no engine here; (-1, -1) until
        the configure's reply, which binds it: ``bind`` defers the render binding until then)."""
        if self._worker is not None:
            return self._worker_identity if self._worker_identity is not None else (-1, -1)
        if self._renew_on_worker:
            return -1, -1                             # no session yet: the renewal's reveal binds its identity
        engine = self._controller.engine
        return int(engine.get_generation_id()), int(engine.get_activation_id())

    def bind(self, *, engine_generation: int, activation_id: int) -> Any:
        if self._retired:
            raise RuntimeError("cannot bind a retired visualizer owner")
        if self._renew_on_worker or self._worker is not None and self._worker_identity is None:
            # The engine worker's configure is unanswered (never awaited, slice 5.5) or not sent (the displays are
            # off): its reply binds render admission for the session's identity (``_on_worker_configured``); everything
            # else binds now.
            self._render_identity = None
        else:
            self.bind_identity(engine_generation, activation_id)
        self._bind_view()
        self.refresh_backdrop()
        from widgets.spotify_visualizer.quick_presentation_sync import (
            QuickVisualizerPresentationSync,
            QuickVisualizerPublicationWake,
        )

        self._sync = QuickVisualizerPresentationSync(
            self._controller,
            resolve_presentation=self._place.resolve_ordinary_presentation,
            commit_presentation=self._place.apply_presentation,
            request_present=self.request_present,
            resolve_screen_index=lambda: int(self._host.screen_index),
        )
        self._publication_wake = QuickVisualizerPublicationWake(self.sync_present)
        self._controller.logical_mailbox.set_wake_callback(
            self._publication_wake.request
        )
        self._controller.render_bridge.set_sync_admission(self._admit_latest_at_sync)
        return self._render_identity

    def _bind_view(self) -> None:
        """The view begins on the host: what it tells the controller and this owner. Known before the call, so a
        beginning that fails half way is released like any other (``_release_view``)."""

        controller = self._controller
        self._view_bound = True
        self._host.bind_visualizer_view(
            controller.set_custom_viewport_override, framed_view_sink=controller.set_framed_view,
            motion_span_sink=controller.set_display_motion_span_px, environment_listener=self.refresh_backdrop,
            place_listener=self._follow_place)
        # Resolve the exact prospective drawn record before producer start.
        # Waiting for the first logical publication would race worker ticks.
        if controller.mode_id == 'spectrum':
            resolve, _commit = self._full_display.route()
            self._host.resolve_visualizer_framed_view(resolve())

    def _release_view(self) -> None:
        """The host holds nothing of this owner any more; asked only while it may. A host that keeps a sink or the
        listener keeps the retired owner, and the destruction barrier waits for it."""

        if self._view_bound:
            self._host.release_visualizer_view()
            self._view_bound = False

    def _follow_place(self) -> None:
        """The host's place changed (a display's resolution, turn or scaling). What runs reads it with its next record; a
        picture that stands still is drawn once more, after all that one change says."""
        if self._place_followed or not self._stands_still():
            return
        from core.threading.manager import ThreadManager

        self._place_followed = True
        ThreadManager.single_shot(0, self._redraw_at_place)

    def _redraw_at_place(self) -> None:
        self._place_followed = False
        if self._stands_still():
            self._full_display.redraw_still()

    def publish_shown_frame(self, record: Any) -> None:
        """The frame that is drawn now, published once more for ``record``: what is drawn has its frame's own size, not
        the card's. Nothing where none was drawn yet."""
        controller = self._controller
        shown = self._host.visualizer_item.retained_snapshot(controller.render_identity)
        if shown is None:
            return
        revision = controller.render_bridge.last_revision + 1
        controller.publish_render_snapshot(shown.logical, record, logical_revision=revision)
        if self._worker_recovery is not None:             # its held frame fades out on the revisions after this one
            self._worker_recovery["revision"] = max(self._worker_recovery["revision"], revision)

    def _stands_still(self) -> bool:
        return (self._started and self._view_bound and not self._retired
                and (not self._unparked or self.renewal_waits()))

    def _admit_latest_at_sync(self) -> bool:
        """Render thread, at Quick synchronization: the steady-state freshest-revision admission.

        Mode transitions keep their GUI-side, one-publication-per-wake fade
        sequencing, so they are left entirely to ``sync_present``.
        """

        sync = self._sync
        if self._retired or sync is None or not self.is_settled:
            return False
        if self._worker is not None and self._worker_identity is None:
            return False                              # the engine worker's identity is not bound yet
        return sync.admit_latest_at_sync()

    def request_present(self) -> None:
        """Request one retained visualizer sync after a new revision is published.

        Wired into QuickVisualizerPresentationSync so each successful publication
        of a fresh logical revision marks the retained item dirty even when
        presentation geometry is unchanged; without it the retained render node
        synced once and then froze while logical cadence stayed healthy (observed
        in the 08_30_RuntimeSwap_03_37 run: sync_count=1, render/draw in the
        thousands). This targets the current host, so it follows a CUSTOM
        presentation transfer.
        """

        if self._retired:
            return
        if not self._host.request_visualizer_present():
            raise RuntimeError(
                "fresh visualizer publication has no retained presentation item"
            )
        self._full_display.feed_prepared()

    def hear(self, ring: str | None) -> None:
        """Whose sound the Visualizer hears from now on: the music player's own, by the name of its ring
        (``core.smp.player_sound``), or None, the system's. It holds for every later session of this owner."""
        controller = self._controller
        if self._retired or ring == controller.ring:
            return
        if self._worker is None and not self._renew_on_worker:
            apply_sound_source(controller, ring)
            return
        controller.ring = ring              # the session hears of it with the play edge, or with its start
        if self._worker is not None and self._started:
            self._worker_set_playing(bool(controller.playing), None)

    def follow_playback(self, lease: Any) -> None:
        """Hear from *lease* whether music plays, from now until retirement: the state that holds already at once, then
        every change (``set_playing``). The Media runtime's is ``widgets.media_runtime.MediaPlaybackLease``."""
        self._playback_lease = lease
        lease.set_thread_manager(self._controller.thread_manager)
        lease.attach_consumer(self)
        if not lease.start():
            logger.error("[SPOTIFY_VIS] Nothing tells the Visualizer yet whether music plays; it stands still until "
                         "what knows it has started")
        self._judge_silence()                         # also when it says nothing yet: nothing plays

    def is_media_consumer_alive(self) -> bool:
        return not (self._retired or self._retiring)

    def _leave_playback(self) -> None:
        lease, self._playback_lease = self._playback_lease, None
        if lease is None:
            return
        try:
            lease.retire()
        except Exception:
            logger.exception("[SPOTIFY_VIS] The playback lease could not be ended at retirement")

    def set_playing(
        self,
        playing: bool,
        *,
        observed_ts: float | None = None,
    ) -> None:
        """Apply canonical Media playback truth to logical + source owners, then judge the silence (decision 22)."""

        if self._retired:
            return
        self._apply_playing(playing, observed_ts=observed_ts)
        self._judge_silence()

    def _apply_playing(self, playing: bool, *, observed_ts: float | None = None) -> None:
        active = bool(playing)
        controller = self._controller
        previous = bool(controller.playing)
        if self._worker is not None or self._session_ended:
            # Media stays the one owner of "playing": its edge goes to the session (a not yet started session
            # takes Media's state with its start, as the host binding's play edge before ``start``; so does the
            # session renewed after a park that ended one, 6B-1: on the worker the new session's start, in process
            # the reacquired engine; nothing wakes capture while the session is ended).
            controller.playing = active
            if self._worker is not None and self._started and active != previous:
                self._worker_set_playing(active, observed_ts)
            return
        edge_ts = float(observed_ts if observed_ts is not None else authored_now())
        edge_seq = 0
        if active != previous and is_viz_diagnostics_enabled():
            from widgets.spotify_visualizer.reactivity_diagnostics import (
                begin_playback_edge,
            )

            edge_seq = begin_playback_edge(
                controller.logical_tick_state,
                now_ts=edge_ts,
                playing=active,
            )
            logger.debug(
                "[VIS_PLAYBACK_EDGE] stage=T1 edge=%d mode=%s playing=%s ts=%.6f",
                edge_seq,
                controller.mode_id,
                active,
                edge_ts,
            )

        engine = apply_playback_edge(controller, active, started=self._started)
        if edge_seq > 0:
            committed_ts = authored_now()
            warm_resume = bool(
                active
                and float(getattr(engine, "_play_ramp_start_ts", 0.0) or 0.0) <= 0.0
            )
            logger.debug(
                "[VIS_PLAYBACK_EDGE] stage=T2 edge=%d mode=%s playing=%s dt_ms=%.1f "
                "engine=%s/%s warm_resume=%s",
                edge_seq,
                controller.mode_id,
                active,
                max(0.0, (committed_ts - edge_ts) * 1000.0),
                getattr(engine, "get_generation_id", lambda: -1)(),
                getattr(engine, "get_activation_id", lambda: -1)(),
                warm_resume,
            )

    def set_host(self, host: VisualizerHost) -> bool:
        """Move the retained display edge while preserving one logical owner.

        CUSTOM cross-display transfer moves the actual VisualizerRenderItem. The
        bind/retirement edge must move with it; an owner left on the source
        display lets a later preset/mode activation create a second dead
        admission there and lets retirement clean the wrong scene. No audio,
        logical runtime, controller, activation identity, or authored cadence is
        recreated here.
        """

        if self._retired or host is self._host:
            return False

        previous = self._host
        self._release_view()
        try:
            self._host = host
            self._drawn_identity = None       # drawn there, not here yet
            self._bind_view()
            if self._worker is not None:
                self._worker.send_view(force=True)
            self.refresh_backdrop()      # the new display's own photograph
            self._controller.logical_mailbox.set_trace_screen_index(int(host.screen_index))
            # Visualizer presentation is publication-driven, not display-pacer
            # driven. The one logical mailbox wake stays bound to this owner and
            # therefore follows whichever host it names, without moving a
            # timer/cadence owner.
            if self._started and self._controller.logical_mailbox.peek() is not None:
                wake = self._publication_wake
                if wake is not None:
                    wake.request()
        except Exception:
            # Transfer is one event-bound transaction. Restore the old display
            # edge rather than leave the logical owner attached to half a scene.
            try:
                self._release_view()
            except Exception:
                logger.exception(
                    "[SPOTIFY_VIS] Failed clearing partial target viewport route"
                )
            self._host = previous
            self._controller.logical_mailbox.set_trace_screen_index(int(previous.screen_index))
            self._bind_view()
            if self._worker is not None:
                self._worker.send_view(force=True)
            raise
        self._full_display.release_prepared_display()      # the hop adopted it, or it was prepared elsewhere
        if self._quiet_drawn:
            previous.set_visualizer_quiet(False, 0.0)
            host.set_visualizer_quiet(True, 0.0)
        return True

    def _activation_scene_fade(self) -> float:
        """Return the authored 0 -> 1 first-appearance scene fade progress.

        Before the owner starts (``started_at is None``) this is fully opaque so
        no pre-start metrics commit can hide the scene. Once armed it eases with
        a smoothstep against the shared transition clock and lands exactly on
        1.0, after which it stays there for the generation's lifetime.
        """

        started = self._activation_fade_started_at
        if started is None:
            return 1.0
        linear = (self.now() - started) / ACTIVATION_SCENE_FADE_DURATION_S
        if linear <= 0.0:
            return 0.0
        if linear >= 1.0:
            return 1.0
        return linear * linear * (3.0 - 2.0 * linear)

    def presentation_fades(self) -> dict[str, float]:
        """The opacities of a record made now, by their names in it."""
        # Blend complete, premultiplied pictures. Attenuating the mode as well would reintroduce the dip.
        fade, mix = self._mode_change.fade, 1.0
        if self._resume_blend:
            fade, mix = 1.0, fade * fade * (3.0 - 2.0 * fade)
        return {"scene_fade": self._activation_scene_fade(), "content_fade": fade, "resume_mix": mix}

    @property
    def _runtime_generation(self) -> Any:
        """The display generation that owns this owner's delayed work.

        ``ThreadManager.single_shot`` reads it from a bound method's owner, so the
        generation's ``cancel_scheduled_single_shots`` edge cancels it with the rest
        of its callbacks.
        """
        return None if self._host is None else self._host.runtime_generation

    def sync_present(self) -> bool:
        published = self._sync_present_owed()
        self._say_what_is_prepared()
        if self._on_renewed is not None and not self.renewal_waits():
            callback, self._on_renewed = self._on_renewed, None
            try:
                callback()
            except Exception:
                logger.exception("[SPOTIFY_VIS][PAUSE] The renewal's observer failed")
        if self._quiet_drawn:
            self._project_quiet()
        self._tell_awake()
        return published

    def _say_what_is_prepared(self) -> None:
        """At a presentation, until this activation's first frame is drawn: a Visualizer that takes longer than a second
        because the driver still makes its pipelines says so on its card, how far it is, and stops with its first frame.
        Whatever kind of beginning it is (the first of the session, another mode or preset, a renewal), and nothing
        waits for it."""
        identity = self._render_identity
        if identity is None or identity == self._drawn_identity:
            return
        if not self._unparked:
            return                                    # this presentation parked it: none follows that would end the line
        host = self._host
        if host is None or self._controller.render_identity is None:
            return                                    # retired, or admission is closed: the place may be gone already
        item = host.visualizer_item
        activation = identity.mode_id, identity.activation_id
        if item.renderer_prepared(*activation):
            if self._says_preparing and self._undrawn is not None:
                logger.info("[SPOTIFY_VIS] %s is drawn, after %.1f s", identity.mode_id,
                            self.now() - self._undrawn[1])
            self._drawn_identity, self._undrawn = identity, None
            self._stop_saying_preparing()
            return
        now = self.now()
        if self._undrawn is None or self._undrawn[0] != identity:
            self._undrawn = identity, now
            self._stop_saying_preparing()             # the one before never came
        left, units = item.renderer_units_left(*activation)
        if left and now - self._undrawn[1] >= _SAY_PREPARING_AFTER_S:
            from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

            if not self._says_preparing:
                self._says_preparing = True
                logger.info("[SPOTIFY_VIS] %s is not ready to be drawn; its card says so: %d of %d pipelines to be made",
                            identity.mode_id, left, units)
            host.show_visualizer_preparation(get_visualizer_mode_descriptor(identity.mode_id).display_name,
                                             (units - left) / units)

    def _stop_saying_preparing(self) -> None:
        if self._says_preparing:
            self._says_preparing = False
            self._host.show_visualizer_preparation("", 0.0)

    def _sync_present_owed(self) -> bool:
        owed = self._park_frame_owed
        if owed is None:
            return self._sync_present_guarded()
        appeared = self._activation_scene_fade() >= 1.0
        published = self._sync_present_guarded()
        taken = getattr(self._controller.logical_mailbox, "last_taken", None)
        now = self.now()
        if (published and taken is not None and self._park_frame_owed is owed
                and owed.settled(taken.state, now, shown=(
                    appeared and self.is_settled and not self._full_display.fading
                    and not self._awaits_waking and self._paused_frame_drawn(owed, now)))):
            self._park_on_shown_frame()
        return published

    def _sync_present_guarded(self) -> bool:
        on_worker = self._worker is not None
        if on_worker:
            self._in_sync_present = True
        try:
            return self._sync_present_transaction()
        except Exception:
            if self.is_settled:
                raise
            logger.exception("[SPOTIFY_VIS] Retained visualizer mode activation failed")
            self._mode_change.fail("activation_exception")
            return False
        finally:
            if on_worker:
                # The layout metrics this presentation committed reach the worker's tick before its next step.
                self._in_sync_present = False
                self.forward_presentation_inputs()

    def _sync_present_transaction(self) -> bool:
        if self._retired or self._sync is None:
            return False
        change = self._mode_change
        phase = change.phase
        if phase == "idle":
            change.release_prepared()
            if self._first_preparation_held and self._first_preparation_settled():
                self._release_first_preparation()
            if self._worker is not None and self._worker_identity is None:
                return False                          # the engine worker's identity is not bound yet (its reply is)
            published = self.present_latest()
            if published and self._first_shown is not None:
                call, self._first_shown = self._first_shown(), None
                if call is not None:
                    call()
            return published
        if phase == "failed":
            # One fenced reconstruction request already owns recovery. Never
            # turn subsequent logical mailbox wakes into an exception storm.
            return False
        if phase == "recovering":
            return self._sync_recovery(self.now())
        return change.present(self.now())

    # What the change of mode asks for (``visualizer_mode_change.py``) ----------------------------------------------

    def present_latest(self) -> bool:
        """The newest frame to the scene, at the fades as they are now. Whether there was one."""
        return self._sync.sync_latest()

    def wake_presentation(self) -> None:
        """What has arrived is presented now, also where no frame follows that would say so."""
        if self._publication_wake is not None:
            self._publication_wake.request()

    def bind_identity(self, generation: int, activation_id: int) -> None:
        """What the scene draws from now on: this activation of the controller's mode and no other."""
        self._render_identity = self._host.bind_visualizer_render_source(
            self._controller, engine_generation=int(generation), activation_id=int(activation_id))

    def take_activation(self, inputs: Mapping[str, Any], identity: tuple[int, int]) -> None:
        """The session runs ``inputs`` under ``identity`` from now on: what a replacement of it is given."""
        self._activation_inputs = dict(inputs)
        self._worker_identity = identity

    def content_revealed(self) -> None:
        """A hidden picture has come in full, whoever hid it. An engine-worker recovery's replacement session proved
        itself by that, so the two-strike rule starts again (checkpoint audit 10, A10-L4). A second strike is now a
        failure before a recovery completes; an isolated failure hours later (a fail-closed run of failed steps during
        a device change, a crash) recovers again instead of leaving the worker for the run, up to the run's recovery
        limit (A11-M1: each recovery takes one of ``engine_worker_link.MAX_RECOVERIES_PER_RUN``, so a failure that
        recurs after every reveal ends in process). A recovery revealed after the fallback (stage 2) runs in process."""
        self._resume_blend = False
        if self._recovery_stage and self._worker is not None and self._worker_failures:
            logger.info("[SPOTIFY_VIS][ENGINE_WORKER] Recovery completed; the failure count starts again "
                        "mode=%s", self._controller.mode_id)
            self._worker_failures = 0
        self._recovery_stage = 0

    def fail_session(self, link: Any, reason: str) -> None:
        """What ``link``'s session was sent failed: a broken contract holds the picture, anything else replaces it."""
        if link is self._worker and not self._fail_closed_on_worker_contract(link):
            self._on_engine_worker_failed(reason)

    def set_edit_orbit_publication_callback(
        self, callback: Callable[[Any, Any], None] | None,
    ) -> None:
        """Bind held-orbit/one-shot first-source Edit framing to the GUI owner."""
        if self._sync is not None and not self._retired:
            self._sync.set_authored_view_publication_callback(callback)

    def start_logical_runtime(self, *, interval_s: float | None = None) -> None:
        # The cadence owner (``logical_edges.start_logical_cadence``; the engine worker's session paces itself with
        # the same one).
        if self._controller.mode_id == 'spectrum':
            from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
            self._controller.set_display_motion_span_px(resolve_spectrum_motion_span_px(
                self._full_display.resolve_motion('spectrum')))
        start_logical_cadence(self._controller, interval_s=interval_s)

    def start(self, *, interval_s: float | None = None) -> None:
        if self._retired:
            raise RuntimeError("cannot start a retired visualizer owner")
        controller = self._controller
        if not self._configured or self._sync is None:
            raise RuntimeError("visualizer owner must be configured and bound before start")
        if self._worker is not None or self._session_ended and self._renew_on_worker:
            self._activation_fade_started_at = self.now()
            self._started = True
            self._say_whether_it_runs()
            link = self._worker
            if link is None:
                return              # the session ended for a park before the start (6B-1): the renewal starts its own
            try:
                # Sent, never awaited; a failed start leaves this activation in process (logged once, an event).
                link.start(bool(controller.playing), ring=controller.ring,
                           on_failed=lambda failure, _link=link: self._on_worker_start_failed(_link, failure))
            except Exception as exc:
                self._on_worker_start_failed(link, exc)
            return
        engine = prepare_engine_start(controller)

        try:
            admit_engine_start(controller, engine, on_acquired=self._on_engine_acquired, commit_playback=self.set_playing)
            # Arm the authored scene fade before the logical producer can publish
            # the first frame. Mailbox empty->populated publication wakes Qt's GUI
            # thread directly; there is no display-refresh polling pacer here.
            self._activation_fade_started_at = self.now()
            self._started = True
            self._say_whether_it_runs()
            self.start_logical_runtime(interval_s=interval_s)
            if release_engine_started_parked(engine, display_on=self._unparked,
                                             engine_acquired=self._engine_acquired):
                # Started while the displays are off: the runtime started parked;
                # hold no capture reference until they come back.
                self._engine_acquired = False
        except Exception:
            self._started = False
            self._say_whether_it_runs()
            controller.stop_logical_runtime()
            if self._engine_acquired:
                engine.release()
                self._engine_acquired = False
            raise

    # ------------------------------------------- the engine worker (native core P2b, work order 5 slices 5.2 and 5.5)
    # Every control edge below is sent and never awaited (``engine_worker_link``: replies and failures arrive as queued
    # events on this GUI thread). The configure's reply brings the engine identity that binds render admission
    # (``_on_worker_configured``); another mode's or preset's is the change's (``visualizer_mode_change.py``).
    # Failures always arrive as events (never inside the edge that caused them), so
    # the failure path never re-enters an edge in flight (A7-L2).

    def _configure_on_engine_worker(self, inputs: dict[str, Any], *, playing: bool) -> bool:
        """Configure the first activation on the engine worker (sent, never awaited: the worker's spawn included);
        False (logged once) leaves it in process."""
        from widgets.spotify_visualizer import engine_worker_link as link_module

        controller = self._controller
        if link_module.worker_disabled_for_run():
            logger.warning("[SPOTIFY_VIS][ENGINE_WORKER] Engine worker disabled for this run after earlier failures; "
                           "mode=%s runs in process", controller.mode_id)
            return False
        try:
            link = self._open_engine_worker_session(inputs)
        except Exception as exc:
            # The message, not the exception: a log record that keeps ``exc`` keeps its traceback's frames, which hold
            # this owner (``on_lost``), for as long as any handler retains the record (L3-b audit S5).
            logger.warning("[SPOTIFY_VIS][ENGINE_WORKER] Configure failed (%s); this activation runs in process "
                           "mode=%s", str(exc), controller.mode_id)
            return False
        link_module.configure_presentation_side(
            controller, activation=inputs, playing=playing, refresh_presentation=self.refresh_backdrop,
            thread_manager=None, process_supervisor=None,         # the controller has them
        )
        self._adopt_engine_worker_session(link, inputs)
        self._arm_first_configure_deadline(link)
        logger.info("[SPOTIFY_VIS][ENGINE_WORKER] Visualizer configuring on the engine worker mode=%s namespace=%d",
                    controller.mode_id, link.label_namespace)
        return True

    def _configure_without_session(self, inputs: dict[str, Any], *, playing: bool) -> None:
        """The first activation on the engine worker while the displays are off: what presentation reads is configured,
        its session is the renewal's to open (or to leave in process, once the worker is off for the run)."""
        from widgets.spotify_visualizer.engine_worker_link import configure_presentation_side

        configure_presentation_side(self._controller, activation=inputs, playing=playing,
                                    refresh_presentation=self.refresh_backdrop,
                                    thread_manager=None, process_supervisor=None)
        self._activation_inputs = dict(inputs)
        self._renew_on_worker = True
        logger.info("[SPOTIFY_VIS][ENGINE_WORKER] Visualizer configured without a session (displays off) mode=%s",
                    self._controller.mode_id)

    def _arm_first_configure_deadline(self, link: Any) -> None:
        """The first configure is bounded on its own (A8-L5): the recovery deadline's one-shot (the transaction
        deadline's machinery, generation-fenced, never a poll), fenced by the session's label namespace (unique per
        configure). A configure stuck in the worker (a device open, a build) or a spawn queued behind a busy IO pool
        no longer waits for the heartbeat (twice, with the resend) or for ever."""
        from core.threading.manager import ThreadManager

        ThreadManager.single_shot(visualizer_mode_change.ACTIVATION_DEADLINE_MS, self._on_first_configure_deadline,
                                  int(link.label_namespace))

    def _on_first_configure_deadline(self, namespace: int) -> None:
        """One cold configure timeout leaves the worker disabled for this run. The existing six-second bound
        includes startup; normal/stale/retired replies remain fenced and cannot disable a healthy successor."""
        link = self._worker
        # ``_retiring`` (A9-L1): a retire whose logical join failed returns before ``_retired`` with its routes already
        # detached; its first configure's deadline must not fall back and start a runtime on that half-retired owner.
        if (self._retired or self._retiring or link is None or link.configured
                or int(link.label_namespace) != int(namespace)):
            return
        logger.error("[SPOTIFY_VIS][ENGINE_WORKER] The first configure was not answered in %d ms; disabling the worker "
                     "for this run and running in process mode=%s",
                     visualizer_mode_change.ACTIVATION_DEADLINE_MS, self._controller.mode_id)
        self._fall_back_in_process(f"configure unanswered in {visualizer_mode_change.ACTIVATION_DEADLINE_MS} ms",
                                   count_for_run=True)

    def _open_engine_worker_session(self, inputs: dict[str, Any]) -> Any:
        """A session for the controller's current mode and ``inputs``: its configure sent (closed again if sending
        fails); the reply binds its identity (``_on_worker_configured``)."""
        from widgets.spotify_visualizer.engine_worker_link import EngineWorkerLink

        controller = self._controller
        link = EngineWorkerLink(controller.process_supervisor, on_lost=self._on_engine_worker_lost,
                                thread_manager=controller.thread_manager)
        link.configure(runtime_generation=controller.runtime_generation, mode=controller.mode_id,
                       bar_count=controller.bar_count, activation=inputs,
                       on_configured=lambda identity, _link=link: self._on_worker_configured(_link, identity))
        return link

    def _replace_engine_worker_session(self) -> None:
        """A new session for the same activation, as far along as this owner is: a failed one's replacement, or a
        renewed one after a park. It raises when the session cannot be opened."""
        link = self._open_engine_worker_session(self._activation_inputs)
        self._adopt_engine_worker_session(link, self._activation_inputs)
        if not self._unparked:
            link.set_display_power(False)
        if self._started:
            link.start(bool(self._controller.playing), ring=self._controller.ring)

    def _adopt_engine_worker_session(self, link: Any, inputs: dict[str, Any]) -> None:
        """The session's reader becomes the controller's logical mailbox (with the owner's wake, once bound); its
        identity is unknown until the configure's reply."""
        controller = self._controller
        link.mailbox.set_trace_screen_index(int(self._host.screen_index))
        controller.replace_logical_mailbox(link.mailbox)
        wake = self._publication_wake
        if wake is not None:
            link.mailbox.set_wake_callback(wake.request)
        self._worker = link
        self._worker_identity = None
        self._activation_inputs = dict(inputs)
        # The framed view the tick reads follows the main controller's layout metrics and the presentation inputs the
        # capture reads (the view records, the mode's presentation-only controls: slice 5.4), latest wins, never
        # awaited; the reflected wallpaper stays here and completes each frame taken (A7-M1).
        from widgets.spotify_visualizer.backdrop import FrameBackdropCompletion
        from widgets.spotify_visualizer.logical_edges import presentation_inputs_snapshot

        presentation = controller.presentation_state
        link.set_view_source(lambda: (controller.layout_metrics_snapshot,
                                      presentation_inputs_snapshot(presentation, controller.mode_id)))
        self._release_frame_completion()
        self._frame_completion = FrameBackdropCompletion(presentation)
        link.mailbox.set_frame_completion(self._frame_completion)
        controller.set_layout_metrics_observer(self._on_layout_metrics_written)
        link.send_view()

    def _release_frame_completion(self) -> None:
        """The frame completion's wallpaper goes with the session it completed (A8-L1): called once the session's
        reader is closed (no completion in flight: the reader's lock) or replaced."""
        completion, self._frame_completion = self._frame_completion, None
        if completion is not None:
            completion.release()

    def _on_worker_configured(self, link: Any, identity: tuple[int, int]) -> None:
        """GUI thread, the configure's reply: the session's engine identity. A recovery takes it for its reveal;
        otherwise the session is bound as it is (a first bind that waited for it, a failed phase)."""
        if link is not self._worker or self._retired:
            return
        identity = (int(identity[0]), int(identity[1]))
        self._worker_identity = identity
        if link.bar_count is not None:
            self._controller.bar_count = link.bar_count   # presentation readers (Edit's envelope) see the session's
        logger.info("[SPOTIFY_VIS][ENGINE_WORKER] Visualizer configured on the engine worker mode=%s namespace=%d "
                    "engine=%s/%s", self._controller.mode_id, link.label_namespace, identity[0], identity[1])
        now = self.now()
        recovery = self._worker_recovery
        if recovery is not None:
            recovery["identity"] = identity
            if recovery["done"]:
                self._finish_worker_recovery(now)
        elif self._sync is not None:
            self._bind_replacement(identity, now, reveal=False)       # also a first bind that waited for this reply
        self.wake_presentation()                      # a frame that arrived before the identity

    def _on_layout_metrics_written(self) -> None:
        """The controller's layout-metrics observer (engine worker only): one queued send per GUI turn, or, inside a
        presentation (which commits them on every publication), once at its end."""
        if self._in_sync_present:
            return
        link = self._worker
        if link is not None:
            link.view_changed()

    def forward_presentation_inputs(self) -> bool:
        """Send the session the framed view and presentation inputs (Edit's orbit, the camera keys, Auto Rotate, Home...)
        changed since the last send (engine worker only; latest wins, at most one in flight). Runs at the end of every
        presentation; a host that changes them outside one (a rig's scripted orbit) calls it at once. Whether a send
        went out."""
        link = self._worker
        return bool(link is not None and link.send_view())

    def _worker_set_playing(self, active: bool, observed_ts: float | None) -> None:
        """Media's play edge to the session (sent, never awaited). With the reactivity diagnostics on, the edge's T1
        is the send and its T2 the worker's reply (A7-L5; the tick-side records are the worker's)."""
        link = self._worker
        edge_seq = 0
        sent_ts = float(observed_ts if observed_ts is not None else authored_now())
        if is_viz_diagnostics_enabled():
            self._worker_playback_edges += 1
            edge_seq = self._worker_playback_edges
            logger.debug("[VIS_PLAYBACK_EDGE] stage=T1 edge=%d mode=%s playing=%s ts=%.6f (engine worker)",
                         edge_seq, self._controller.mode_id, active, sent_ts)

        def applied(_reply: dict) -> None:
            if edge_seq > 0:
                logger.debug("[VIS_PLAYBACK_EDGE] stage=T2 edge=%d mode=%s playing=%s dt_ms=%.1f (engine worker)",
                             edge_seq, self._controller.mode_id, active,
                             max(0.0, (authored_now() - sent_ts) * 1000.0))

        try:
            link.set_playing(active, ring=self._controller.ring, on_reply=applied)
        except Exception as exc:
            self._on_engine_worker_failed(f"play edge: {exc}")

    def _on_engine_worker_lost(self, link: Any, reason: str) -> None:
        """GUI thread (an event): a reply failed, a correlation was cancelled, or the session's wake pipe ended. A
        first session whose configure never succeeded leaves the activation in process (not counted for the run);
        anything later is the session's failure path."""
        if link is not self._worker or self._retired:
            return
        if self._fail_closed_on_worker_contract(link):
            return
        if not link.configured and self._worker_failures == 0:
            logger.warning("[SPOTIFY_VIS][ENGINE_WORKER] Configure failed (%s); this activation runs in process "
                           "mode=%s", reason, self._controller.mode_id)
            self._fall_back_in_process(f"configure failed: {reason}", count_for_run=False)
            return
        self._on_engine_worker_failed(reason)

    def _fail_closed_on_worker_contract(self, link: Any) -> bool:
        """A broken frame contract cannot be cured by retry or a different execution path: a violated admission
        envelope (capacity), or a payload the reader refused at its slot head (N2.3: the writer and the reader disagree
        on the stream's schema). Either retires the session and holds the activation failed; no reconfigure, no fall
        back in process."""
        mailbox = getattr(link, 'mailbox', None)
        failure = (getattr(link, 'capacity_failure_report', None)
                   or getattr(mailbox, 'capacity_failure', None))
        refused = (getattr(link, 'payload_failure_report', None)
                   or getattr(mailbox, 'payload_failure', None))
        if failure is not None:
            logger.error('[SPOTIFY_VIS][ENGINE_WORKER] Frame capacity contract FAILED mode=%s actual_bytes=%d '
                         'capacity_bytes=%d; session retired, activation held failed', self._controller.mode_id,
                         failure['actual_bytes'], failure['capacity_bytes'])
        elif refused is not None:
            logger.error('[SPOTIFY_VIS][ENGINE_WORKER] Frame payload REFUSED mode=%s cause=%s sequence=%s: %s; '
                         'session retired, activation held failed', self._controller.mode_id, refused['cause'],
                         refused['sequence'], refused['reason'])
        else:
            return False
        # Held, but not for ever: a change under way keeps its deadline, which reloads the display and brings the old mode
        # back.
        self._mode_change.undo_sent()
        self._mode_change.hold_failed()
        self._worker_identity = None
        link.retire()
        return True

    def _on_worker_start_failed(self, link: Any, failure: Exception) -> None:
        """GUI thread: the first session's ``VIS_START`` failed; this activation runs in process (logged once, not
        counted for the run)."""
        if link is self._worker and not self._retired:
            if self._fail_closed_on_worker_contract(link):
                return
            self._fall_back_in_process(f"start failed: {failure}", count_for_run=False)

    def _on_engine_worker_failed(self, reason: str) -> None:
        """A session failed (a failed reply, ``session_closed``, the session's end or worker death, a cancelled
        correlation: the supervisor's heartbeat restarted a hung worker). The last presented frame is held and fades
        out (never vanishes) while the replacement comes up: the first failure reconfigures the worker once, a second
        before that recovery's reveal completed keeps this owner in process for the run (a completed reveal starts the
        count again: A10-L4), and so does a failure once the run's recoveries are spent
        (``engine_worker_link.MAX_RECOVERIES_PER_RUN``, A11-M1). Never waits on the worker (the old session's stop and
        the replacement's configure are sent); bounded by the recovery deadline (``_on_recovery_deadline``)."""
        if self._retired or self._worker is None:
            return
        from widgets.spotify_visualizer import engine_worker_link as link_module

        link, self._worker = self._worker, None
        change = self._mode_change
        change.drop_uncommitted()
        self._hold_for_recovery(link.mailbox)
        link.retire()
        self._worker_failures += 1
        if change.phase == "failed":
            return                                   # one fenced reconstruction request already owns recovery
        if self._worker_failures == 1 and not link_module.worker_disabled_for_run():
            if not link_module.claim_recovery_for_run():
                # The run's recoveries are spent (A11-M1): a failure that recurs after every completed reveal would
                # otherwise fade out, rebuild and fade in for the whole run.
                self._fall_back_in_process(
                    f"recovery limit ({link_module.MAX_RECOVERIES_PER_RUN} recoveries this run): {reason}")
                return
            logger.warning("[SPOTIFY_VIS][ENGINE_WORKER] Session failed (%s); reconfiguring once mode=%s",
                           reason, self._controller.mode_id)
            try:
                self._begin_worker_recovery()
                self._replace_engine_worker_session()
            except Exception as exc:
                self._fall_back_in_process(f"reconfigure failed: {exc}")
            return
        self._fall_back_in_process(f"second failure: {reason}")

    def _hold_for_recovery(self, mailbox: Any, *, on_screen: bool | None = None) -> None:
        """Keep the frame on screen (the newest one ``mailbox`` handed out: the failed or ended session's, and the
        fade it is drawn at) for the recovery's fade-out; a recovery already running keeps the frame it holds. Nothing
        is held while parked (A7-L3: a held pre-park frame would be re-presented at the unpark), unless the caller
        knows it is still shown (``on_screen``: a session ending under a warm park, whose frame stays, frozen)."""
        visible = self._unparked if on_screen is None else on_screen
        if self._worker_recovery is not None or self._recovery_held is not None or not visible:
            return
        held = getattr(mailbox, "last_taken", None) if mailbox is not None else None
        if held is not None:
            self._recovery_held = (held, float(self._mode_change.fade))

    def _present_held(self, held: Any, revision: int) -> bool:
        """Present ``held`` (a frame already shown) once more at the content fade set now."""
        resolve, commit = self._full_display.route()
        presentation = resolve()
        if presentation is None or not self._controller.publish_render_snapshot(
                held.state, presentation, logical_revision=revision):
            return False
        commit(presentation)
        self.request_present()
        return True

    def _stand_empty_in_the_dark(self) -> None:
        """Built while the displays are off (a display lost and back rebuilds there): its card stands empty from the
        first lit frame, as one the dark parked does (``_hide_in_the_dark``), and the renewed session fades in on it.
        Left out, the wake showed no card for about a second and then, at that session's first frame, all of it at
        once (16 Dec, a real loss)."""
        try:
            self._full_display.reapply()
        except Exception:
            logger.exception("[SPOTIFY_VIS][DISPLAY_POWER] Could not place the empty card")

    def _drop_recovery_hold(self) -> None:
        """The displays went off during a recovery: its held frame is dropped (A7-L3), and the replacement reveals
        from hidden after the unpark."""
        self._recovery_held = None
        recovery = self._worker_recovery
        if recovery is not None and recovery["held"] is not None:
            recovery["held"] = None
            recovery["done"] = True
            recovery["reveal"] = True
            self._mode_change.fade = 0.0

    def _fall_back_in_process(self, reason: str, *, count_for_run: bool = True) -> None:
        """Leave the engine worker (contained: a fallback that raises never escapes into the edge's caller, Media's or
        display power's handlers: A7-M3; it escalates once to the generation-fenced reconstruction instead)."""
        try:
            self._fall_back_in_process_unguarded(reason, count_for_run=count_for_run)
        except Exception:
            logger.exception("[SPOTIFY_VIS][ENGINE_WORKER] The in-process fallback failed (%s)", reason)
            self._worker_recovery = None
            self._mode_change.fail("engine_worker_fallback_failed")

    def _fall_back_in_process_unguarded(self, reason: str, *, count_for_run: bool = True) -> None:
        """The current activation configured, bound and (if started) started in process, exactly as the host binding
        builds it. ``count_for_run``: a second failure turns the worker off for the run (a failed first configure or
        start only leaves this activation in process)."""
        from widgets.spotify_visualizer import engine_worker_link as link_module
        from widgets.spotify_visualizer.logical_runtime import LatestStateMailbox
        from widgets.spotify_visualizer.technical_config import resolve_technical_config

        link, self._worker = self._worker, None
        self._mode_change.undo_sent()        # one still fading out goes on, here
        if link is not None:
            self._hold_for_recovery(link.mailbox)
            link.retire()
        self._release_frame_completion()
        if count_for_run and link_module.disable_worker_for_run(reason):
            logger.error("[SPOTIFY_VIS][ENGINE_WORKER] Off for the rest of the run: %s", reason)
        logger.warning("[SPOTIFY_VIS][ENGINE_WORKER] Running in process (%s) mode=%s", reason,
                       self._controller.mode_id)
        controller = self._controller
        inputs = self._activation_inputs
        playing = bool(controller.playing)
        controller.set_layout_metrics_observer(None)            # in process the tick reads them directly
        mailbox = LatestStateMailbox()
        mailbox.set_trace_screen_index(int(self._host.screen_index))
        controller.replace_logical_mailbox(mailbox)
        if self._publication_wake is not None:
            mailbox.set_wake_callback(self._publication_wake.request)
        self._worker_identity = None
        configure_logical_controller(
            controller,
            activation={key: inputs[key] for key in ("settings_model", "resolved_activation", "technical_cache")},
            logical_kwargs=inputs["logical_kwargs"],
            presentation_kwargs=inputs["presentation_kwargs"],
            technical_config=resolve_technical_config(inputs["technical_cache"], controller.mode_id),
            playing=False,
            refresh_presentation=self.refresh_backdrop,
            thread_manager=None,                      # the controller has them
            process_supervisor=None,
        )
        # Whose sound it is and Media's state, as the host binding commits them before ``start`` (the engine is new and not
        # started yet).
        ring, controller.ring = controller.ring, None
        apply_sound_source(controller, ring)
        apply_playback_edge(controller, playing, started=False)
        if not self._unparked:
            park_logical_side(controller, engine_acquired=False, clear_reader=controller.logical_mailbox.clear)
        if self._started:
            engine = prepare_engine_start(controller)

            admit_engine_start(controller, engine, on_acquired=self._on_engine_acquired, commit_playback=self.set_playing)
            self.start_logical_runtime()
            if release_engine_started_parked(engine, display_on=self._unparked,
                                             engine_acquired=self._engine_acquired):
                self._engine_acquired = False
        identity = self.engine_identity()
        now = self.now()
        if self._worker_recovery is None and self._mode_change.phase == "fading_out" and self._mode_change.is_requested:
            self._recovery_held = None                # a change asked before the worker's first answer goes on in process
            self._bind_replacement(identity, now, reveal=False)
            return
        if self._worker_recovery is None:
            self._begin_worker_recovery()
        recovery = self._worker_recovery
        if recovery is not None:                      # it goes on, revealing the in-process activation
            recovery["identity"] = identity
            if recovery["done"]:
                self._finish_worker_recovery(now)

    def _begin_worker_recovery(self, *, on_screen: bool | None = None) -> None:
        """Hold the frame and fade it out on the replacement's own publications (they pace the fade and are not shown),
        from the fade it was drawn at, then reveal the replacement as an activation does (hidden until it publishes a
        presentable frame, then faded in) once its identity is known (``_on_worker_configured`` or the fallback). With
        nothing held (or the displays off) there is no fade: the replacement is bound, hidden when anything was shown
        or an activation was in flight. Never vanishes. Bounded by the recovery's own deadline
        (``_on_recovery_deadline``); a change's is taken back, so it cannot fire into it (A7-M3)."""
        change = self._mode_change
        self._resume_blend = False
        held, self._recovery_held = self._recovery_held, None
        if self._sync is None or change.phase == "failed":
            return
        recovery = self._worker_recovery
        if recovery is not None:
            recovery["identity"] = None              # a second replacement goes on with the same fade
            return
        visible = self._unparked if on_screen is None else on_screen
        if not visible:
            held = None
        reveal = held is not None or change.phase != "idle" or change.fade < 1.0 or not visible
        publication, fade_from = held if held is not None else (None, 0.0)
        self._worker_recovery = {"held": publication, "revision": int(publication.revision) if publication else 0,
                                 "started_at": None, "fade_from": fade_from, "identity": None, "reveal": reveal,
                                 "done": publication is None}
        change.begin_recovery()
        self._recovery_serial += 1
        self._recovery_stage = 1
        self._renewing = False                        # a failure's recovery; a renewal says so itself
        self._arm_recovery_deadline()

    def _finish_worker_recovery(self, now: float) -> None:
        recovery, self._worker_recovery = self._worker_recovery, None
        if recovery is None:
            return
        if recovery["reveal"]:
            self._bind_replacement(recovery["identity"], now, reveal=True)
            self._full_display.renewal_paced(now)
            if self._mode_change.is_kept:
                self._recovery_stage = 0              # the change's own deadline bounds the rest
                if not self._mode_change.begin_kept(now):
                    self._recovery_stage = 1          # refused: the mode there was is what comes back
                    self._rearm_recovery_deadline()
                return
            # The reveal has its own deadline (A8-M1): the serial moves on, so the failure's shot is inert and a slow
            # but healthy replacement gets the whole window from here, not what is left of the failure's.
            self._recovery_serial += 1
            self._arm_recovery_deadline()
        else:
            self._bind_replacement(recovery["identity"], now, reveal=False)
            self._mode_change.end_recovery()
            self._recovery_stage = 0

    def _bind_replacement(self, identity: tuple[int, int], now: float, *, reveal: bool) -> None:
        self._controller.close_render_admission()       # a replacement may reuse the old identity; its revisions restart
        # A cold renderer can spend the first records preparing. Where the picture comes back over a dimmed or frozen
        # one it gets the same bounded wait as another mode's, so the fade cannot run over an empty card and leave the
        # first drawn frame fully bright.
        self._mode_change.bind_target(*identity, now, waits_for_renderer=reveal and self.reveal_is_paced)
        if reveal:
            self._mode_change.await_target(now)

    def _sync_recovery(self, now: float) -> bool:
        """``recovering``: a same-view Vulkan resume goes straight to the fresh stream under the frozen
        composite. Otherwise each replacement publication paces one step of the held frame's fade-out (the replacement's
        frame is taken, never shown); once faded out (or with nothing held), the replacement is bound and revealed as
        soon as its identity is known."""
        recovery, change = self._worker_recovery, self._mode_change
        if recovery is None:
            change.end_recovery()
            self._recovery_serial += 1               # nor is its deadline anybody's
            return False
        if recovery["done"]:
            if recovery["identity"] is not None:
                self._finish_worker_recovery(now)
                return self.present_latest()
            return False
        if ((recovery.get("blend") or self._quiet_drawn and self._controller.playing)
                and self._renewing and recovery["started_at"] is None
                and not change.is_requested and not self._full_display.fading
                and recovery["fade_from"] == 1.0):
            from rendering.quick.bootstrap import quick_backend_api

            if quick_backend_api() == "vulkan":
                # Bind on a real publication. The surface still holds its parked pixels until the first fresh
                # draw. The core takes one copy before that write, so no old logical frame enters the new stream.
                if recovery["identity"] is None or self._controller.logical_mailbox.peek() is None:
                    return False
                self._resume_blend = True
                self._finish_worker_recovery(now)
                return self.present_latest()
        publication = self._controller.logical_mailbox.take()
        if publication is None:
            return False
        if recovery["started_at"] is None:
            recovery["started_at"] = now
            self._full_display.renewal_paced(now)
        duration = self._transition_half_duration_s
        elapsed = max(0.0, now - recovery["started_at"])
        progress = 1.0 if duration <= 0.0 else min(1.0, elapsed / duration)
        previous = change.fade
        if self._quiet_drawn and duration > 0.0 and recovery["fade_from"] > 0.0:
            limit = 1.0 - previous / recovery["fade_from"] + visualizer_mode_change.RESUME_FADE_STEP
            if progress > limit:
                progress = limit
                recovery["started_at"] = now - progress * duration
        if progress < 1.0:
            change.fade = float(recovery["fade_from"]) * (1.0 - progress)
            recovery["revision"] += 1
            published = self._present_held(recovery["held"], recovery["revision"])
            if not published and self._quiet_drawn:
                change.fade = previous
            return published
        recovery["done"] = True
        change.fade = 0.0
        if recovery["identity"] is not None:
            self._finish_worker_recovery(now)
        return True

    # The recovery's bound (A7-M3) -------------------------------------------------------------------------------

    def _arm_recovery_deadline(self) -> None:
        """One generation-fenced single-shot per recovery stage (the transaction deadline's machinery, never a poll),
        fenced by its own serial; never armed while the displays are off or the session is ended for a park (a
        parked replacement publishes nothing: the unpark, or the renewal, arms it)."""
        if self._retired or not self._unparked or self._session_ended:
            return
        from core.threading.manager import ThreadManager

        ThreadManager.single_shot(visualizer_mode_change.ACTIVATION_DEADLINE_MS, self._on_recovery_deadline,
                                  self._recovery_serial)

    def _rearm_recovery_deadline(self) -> None:
        if self._recovery_stage and self._mode_change.phase in ("recovering", "waiting_target"):
            self._recovery_serial += 1
            self._arm_recovery_deadline()

    def _on_recovery_deadline(self, serial: int) -> None:
        """The recovery did not complete in time. First: the replacement never published (or never revealed), so the
        owner falls back in process once (counted for the run); the in-process runtime's publications pace the held
        frame's fade and the reveal, under a second deadline. Second (now in process): a reveal that never came, or a
        held frame nothing paced any more, escalates to the generation-fenced reconstruction, exactly as an in-process
        activation's deadline does (A8-M2): the display's reload retires this owner (its
        hidden runtime with it) and the rebuilt one fades in, as in process. As in process, the reconstruction is
        neither capped nor guaranteed: a reload the engine refuses (Settings owns runtime recreation, a recreation is
        pending, a stale request) leaves this owner in ``failed`` at fade 0 with its runtime running, and an
        activation that never reveals reloads about every deadline (checkpoint audit 9, A9-L3)."""
        if self._retired or self._recovery_serial != serial or not self._unparked:
            return
        phase = self._mode_change.phase
        if not self._recovery_stage or phase not in ("recovering", "waiting_target"):
            return
        if self._recovery_stage == 1 and self._worker is not None:
            self._recovery_stage = 2
            logger.error("[SPOTIFY_VIS][ENGINE_WORKER] The replacement session did not come back in %d ms (phase=%s); "
                         "falling back in process", visualizer_mode_change.ACTIVATION_DEADLINE_MS, phase)
            self._fall_back_in_process(f"recovery deadline ({phase})", count_for_run=not self._renewing)
            if self._mode_change.phase in ("recovering", "waiting_target"):
                self._recovery_serial += 1
                self._arm_recovery_deadline()
            return
        self._recovery_stage = 0
        self._worker_recovery = None
        if phase == "waiting_target":
            logger.error("[SPOTIFY_VIS][ENGINE_WORKER] The recovered Visualizer never revealed (no presentable frame "
                         "in %d ms) mode=%s", visualizer_mode_change.ACTIVATION_DEADLINE_MS, self._controller.mode_id)
        self._mode_change.fail("deadline:" + phase)

    def _first_preparation_settled(self) -> bool:
        """The first mode's early preparation is no longer waiting for its item: the first mode is not the one prepared
        after all, or an item drawing it holds the maps now (its send took the reservation over)."""
        if str(self._controller.mode_id) != "waveform_ribbon":
            return True
        from rendering.quick.scene3d import waveform_prefetch

        return waveform_prefetch.consumers() > 0

    def _release_first_preparation(self) -> None:
        """Drop the first mode's untaken reservation (``waveform_prefetch.discard``). Note ``discard()`` is global:
        it drops whichever reservation is pending, not only this owner's, as ``release_preparations`` does. A parked
        display, a settled first mode and the owner's retire call it."""
        self._first_preparation_held = False
        prefetch = sys.modules.get("rendering.quick.scene3d.waveform_prefetch")
        if prefetch is not None:
            prefetch.discard()

    def retire(self) -> bool:
        if self._retired:
            return False
        self._on_renewed = None
        if self._first_preparation_held:
            self._release_first_preparation()
        self._retiring = True       # the first configure's deadline is inert from here, joined or not (A9-L1)
        self._drop_silence_deadline()
        self.give_up_waking()
        self._leave_playback()
        # Before anything of Qt or the engine goes: even a failed logical join must not let a deadline re-enter this
        # partially detached generation.
        self._mode_change.retire()
        self._recovery_serial += 1
        self.set_edit_orbit_publication_callback(None)
        # The mailbox wake is installed during bind(), before start(). A failed
        # start must not leave a logical-thread callback targeting a retired Qt
        # object, so detach this edge regardless of whether logical cadence ran.
        self._controller.logical_mailbox.set_wake_callback(None)
        self._controller.render_bridge.set_sync_admission(None)
        # On the engine-worker path the controller holds this owner's layout-metrics observer (a bound method), so
        # owner -> controller -> observer -> owner is a cycle: the destruction barrier, which judges the retiring
        # generation's owners by reference counting, never saw this owner released and timed out (R-178). In process
        # no observer is installed (a no-op).
        self._controller.set_layout_metrics_observer(None)
        wake = self._publication_wake
        if wake is not None:
            wake.close()
        if self._started:
            self._host.clear_visualizer_input()
        # The full-display overlays leave with the owner (a reload or Visualizer off; a retiring scene ignores it).
        self._host.set_visualizer_expanded_overlays_drawn(False)
        if self._quiet_drawn:
            self._quiet_drawn = False
            self._host.set_visualizer_quiet(False, 0.0)
        if self._view_bound:
            self._release_view()
            self._controller.presentation_state._backdrop = None
        if self._worker is not None:
            link, self._worker = self._worker, None
            # The session's stop is sent, never awaited (it ends in the worker in order: capture and its mapping view
            # released), then the reader closes and the main process unlinks the mapping. Before the logical join
            # (checkpoint audit 10, A10-L1): a join that fails or raises returns before the rest of the retirement, and
            # the link's retire never waits, so the session's VIS_STOP and its lease's release never depend on it (an
            # owner on the worker normally has no logical runtime to join; one in process has no link).
            link.retire()
        self._release_frame_completion()          # its reader is closed (or there was none): nothing in flight
        try:
            self._full_display.release_prepared_display()    # a neighbour prepared ahead of a hop (1C.2)
        except Exception:
            logger.exception("[SPOTIFY_VIS] A prepared neighbour could not be released at retirement")
        joined = bool(self._controller.stop_logical_runtime())
        if not joined:
            return False
        if self._engine_acquired:
            self._controller.engine.release()
            self._engine_acquired = False
        self._retired = True
        self._say_whether_it_runs()
        self._controller.close_render_admission()
        # All product/runtime routes have detached, the sole authored logical
        # runtime has joined, and the engine release fence has been applied
        # above. Explicitly sever the remaining
        # owner -> host link before the display starts window
        # retirement.  That link otherwise completes a signal/closure cycle
        # through the live scene that a startup-frozen generation cannot
        # collect until process stop.  Keep the controller for post-retirement
        # diagnostics (and its stopped-runtime contract), but never leave it
        # reachable through a retired Quick scene.
        self._host = None
        self._sync = None
        self._publication_wake = None
        self._worker_recovery = None
        self._recovery_held = None
        self._recovery_stage = 0
        self._full_display.retire()
        self._place.retire()
        self._render_identity = None
        self._started = False
        return True


__all__ = ["QuickDisplayVisualizerOwner"]
