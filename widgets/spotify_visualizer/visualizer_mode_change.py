"""One change of the Visualizer's mode or preset, from the click to the last frame of its fade.

The old picture fades out, the new one is made while nothing is seen of it, and it fades in once it has a frame and its
renderer can draw that. Only then is the change told as done, and only then does anybody store it. One picture is there
at any time, so one ``phase`` says where it is, and what comes back after a pause or a lost session uses the same one:

* ``idle``: the picture stands.
* ``fading_out``: the old one goes. Nothing is changed yet, so the change can still be called off without a trace.
* ``waiting_target``: the new one is on its way and hidden: sent to the engine's process and not answered, or bound and
  not ready to be drawn.
* ``fading_in``: it comes.
* ``recovering``: the owner's. The frame of a session that is gone fades out, or nothing is there, until the next one is.
* ``failed``: the displays are about to be built again, or will be when the deadline is over.

``QuickDisplayVisualizerOwner.mode_change`` holds one. What is asked for, how far it is and its deadline are recorded
here alone; the owner is asked for its controller, its host, its engine's process and its clock. GUI thread only, but
for ``phase``, which the render thread reads as well."""

from __future__ import annotations

import weakref
from typing import Any, Callable, Mapping

from core.logging.logger import get_logger
from widgets.spotify_visualizer.logical_edges import (
    VIEW_RECORD_ATTRS,
    ActivationProgress,
    LogicalRuntimeNotJoined,
    apply_logical_configuration,
    commit_logical_activation,
)

logger = get_logger(__name__)

#: How long a hidden target's renderer may make nothing before it is shown all the same. It prepares on the hidden
#: frames, one spaced unit each (``QuickVisualizerRenderHost``), so what its first use compiles and allocates lands
#: behind the fade; past this it does the rest on its first visible frame, and a window that draws nothing strands nothing.
#: Asked by the owner too (a paused card's one frame), so it is read through this module, never by value.
PREPARED_REVEAL_DEADLINE_S = 1.5
#: How long one change may take before something is wrong, and how long a lost session's replacement may (the owner's): one
#: single shot each, no ticker, which also covers an engine that publishes nothing at all. Read through this module.
ACTIVATION_DEADLINE_MS = 6000
#: A target is slow but alive when it got on since the deadline was armed or last put off: the render thread finished a
#: unit for it (one can be a driver's link of many seconds, and the GUI thread waits in Qt's sync for it, so the overdue
#: shot fires the moment the link returns, R-180), or the engine published a newer frame of it (its process also before
#: its answer arrives: it makes the change at once and draws, and a busy GUI or a loaded machine only delays the answer).
#: Such a deadline is put off, so many times at most; a target that did nothing in a whole window fails.
SLOW_TARGET_EXTENSIONS = 4
#: A slow publication on waking from silence may stretch a fade, never spend the whole half in one frame.
RESUME_FADE_STEP = 1.0 / 8.0


class _Request:
    """What was asked for, from the click until it is told as done or is gone."""

    __slots__ = ("kind", "target", "inputs", "on_complete", "kept", "fade_from", "progress", "extensions", "link",
                 "outgoing", "outgoing_span", "profile_changed", "edit_switched", "view_records")

    def __init__(self, kind: str, target: str, inputs: Mapping[str, Any],
                 on_complete: Callable[[str], None] | None = None, *, kept: bool = False) -> None:
        self.kind = kind                              # "mode": another one; "preset": the one that is shown, made anew
        self.target = target
        self.inputs = inputs                          # the five of ``commit_logical_activation``
        self.on_complete = on_complete
        self.kept = kept                              # asked while it stood still: made when its session is back
        self.fade_from = 1.0                          # the fade drawn at the click, where the fade out begins
        #: What the target had done at the last deadline (its renderer's units, its newest frame), and how often that
        #: deadline was put off for it.
        self.progress = (0, 0)
        self.extensions = 0
        #: The engine's process it was sent to, until that answers. Beside it, what goes back if it never does
        #: (``undo_sent``), and the view as it was sent.
        self.link: Any = None
        self.outgoing = ""
        self.outgoing_span: Any = None
        self.profile_changed = self.edit_switched = False
        self.view_records: dict[str, Any] = {}


class VisualizerModeChange:
    """One Visualizer's change of mode or preset. It holds its owner weakly: a retired owner is freed by its references
    alone, so nothing that outlives a request (its deadline, above all) may hold the request, whose ``on_complete`` knows
    the owner."""

    def __init__(self, owner: Any, *, switch_edit_profile: Callable[[str], bool] | None = None,
                 report_failure: Callable[[str], None] | None = None) -> None:
        self._owner_ref = weakref.ref(owner)
        self._switch_edit_profile = switch_edit_profile       # an open Edit takes up another mode's place
        self._report_failure = report_failure                 # the displays are built again from what is stored
        self._reported = False
        self.phase = "idle"
        #: How much of the picture is seen: 1 all of it. The owner writes it while the frame of a session that is gone
        #: fades out.
        self.fade = 1.0
        self._request: _Request | None = None
        self._since = 0.0                                     # when this phase began, as far as it is counted
        self._paced = False                                   # its fade in goes at most ``RESUME_FADE_STEP`` a frame
        #: The renderer's units last seen, and since when there are so many. None: the reveal does not wait for it.
        self._unprepared: tuple[int, float] | None = None
        self._prepared = False                                # something of ``native_route.prepare_mode`` is held
        #: The change's one single shot. It stands beside the request because it outlives it in one case: where a broken
        #: contract holds the picture failed, it is what builds the displays again.
        self._deadline: Any = None

    def retire(self) -> None:
        """Before anything of the owner goes: nothing of a change is told, and nothing fires, from here on."""
        self._drop_deadline()
        self.release_prepared()
        self._request = self._switch_edit_profile = self._report_failure = None

    @property
    def _runtime_generation(self) -> Any:
        """The display generation its deadline belongs to: ``ThreadManager.single_shot`` reads it from a bound method's
        object, so ``cancel_scheduled_single_shots`` takes the deadline back with that generation's other shots."""
        owner = self._owner_ref()
        return None if owner is None or owner.host is None else owner.host.runtime_generation

    # What others ask --------------------------------------------------------------------------------------------------
    @property
    def is_requested(self) -> bool:
        """A change waits for its turn or is under way."""
        return self._request is not None

    @property
    def is_kept(self) -> bool:
        """One was asked for while the Visualizer stood still and waits for its session (``begin_kept``)."""
        return self._request is not None and self._request.kept

    @property
    def arriving_mode_id(self) -> str:
        """The mode whose card is the next one: what the engine's process was sent, else the mode there is."""
        return self._request.target if self._is_sent else self._owner_ref().controller.mode_id

    @property
    def _is_sent(self) -> bool:
        """The engine's process has the change and has not answered: what is bound and what it publishes are still the
        old mode's."""
        return self._request is not None and self._request.link is not None

    def target_preparation(self) -> tuple[int, bool]:
        """What the renderer has made of the picture that is bound: the units it finished, and whether one is being made
        off the render thread now (ABI 59: a cold compile on the core's job thread, seconds with no unit finished)."""
        owner = self._owner_ref()
        identity = owner.render_identity
        if identity is None or self._is_sent:
            return 0, False
        item, activation = owner.host.visualizer_item, (identity.mode_id, identity.activation_id)
        return (int(item.renderer_preparation_progress(*activation)),
                bool(item.renderer_preparation_running(*activation)))

    # The request ------------------------------------------------------------------------------------------------------
    def request_mode(self, target_mode: str, **activation: Any) -> bool:
        """Begin one crossfade into another mode (``activation``: ``_begin``'s). Whether it is taken."""
        return self._begin("mode", target_mode, **activation)

    def request_preset(self, target_mode: str, **activation: Any) -> bool:
        """Begin one in the mode that is shown, made anew with another preset or settings."""
        return self._begin("preset", target_mode, **activation)

    def _begin(self, kind: str, target_mode: str, *, settings_model: Any, resolved_activation: Any,
               technical_cache: Mapping[str, Mapping[str, Any]], logical_kwargs: Mapping[str, Any],
               presentation_kwargs: Mapping[str, Any], on_complete: Callable[[str], None] | None = None) -> bool:
        owner = self._owner_ref()
        if owner.is_retired or not owner.is_started:
            return False
        from core.settings.visualizer_mode_registry import (
            coerce_visualizer_mode_id,
            is_mode_active,
            is_mode_available_on_backend,
        )

        requested = str(target_mode or "").strip().lower()
        target = coerce_visualizer_mode_id(requested)
        # A mode without a renderer on this backend is never made (D10 point 2; every mode has one on OpenGL).
        if target != requested or not is_mode_active(target) or not is_mode_available_on_backend(target):
            return False
        current = owner.controller.mode_id
        kept = self.phase == "recovering" and self._request is None and owner.keeps_a_request
        if (target != current) != (kind == "mode") or self.phase != "idle" and not kept:
            return False
        request = self._request = _Request(kind, target, {
            "settings_model": settings_model, "resolved_activation": resolved_activation,
            "technical_cache": dict(technical_cache), "logical_kwargs": dict(logical_kwargs),
            "presentation_kwargs": dict(presentation_kwargs)}, on_complete, kept=kept)
        if kept:
            self._prepare(target, current)
            logger.info("[SPOTIFY_VIS] Quick %s activation requested %s -> %s while it stands still", kind, current,
                        target)
            owner.stir()
            return True
        request.fade_from = float(self.fade)
        self.phase, self._since = "fading_out", owner.now()
        self._reported = False
        try:
            self._arm_deadline()
        except Exception:
            # Without a deadline that works it could stay hidden for ever: the picture there is stays untouched.
            self._stand(request.fade_from)
            logger.exception("[SPOTIFY_VIS] Rejected transition without a bounded recovery guard")
            return False
        logger.info("[SPOTIFY_VIS] Quick %s activation requested %s -> %s", kind, current, target)
        self._prepare(target, current)
        return True

    def _prepare(self, target: str, current: str) -> None:
        """What the incoming mode needs once (imports, its files) is read on a worker thread from now on, under the
        outgoing fade, instead of on this thread when its program is built."""
        if target == current:
            return
        owner = self._owner_ref()
        try:
            from rendering.quick.visualizer.native_route import prepare_mode

            self._prepared = prepare_mode(target, owner.controller.thread_manager) or self._prepared
            if owner.link is not None and not owner.link.closed:
                owner.link.prepare_mode(target)               # and in the engine's process, which steps it
        except Exception:
            logger.exception("[SPOTIFY_VIS] Could not start %s's preparation", target)

    def release_prepared(self) -> None:
        """What was prepared for a change that is over is not kept: one that was made took what it needed while it faded
        in (audit 8 Dec, M1)."""
        if not self._prepared:
            return
        self._prepared = False
        try:
            from rendering.quick.visualizer.native_route import release_preparations

            release_preparations()
        except Exception:
            logger.exception("[SPOTIFY_VIS] Could not release a mode preparation")

    def begin_kept(self, now: float) -> bool:
        """The held frame has faded out and the new session stands hidden: what was asked for while the Visualizer stood
        still is made now, as after a fade out of its own, and shown with the one fade in of the waking. False: it was
        refused, and the mode there was is to be shown instead."""
        self._request.kept = False
        self._reported = False
        try:
            self._arm_deadline()
            self._make(now)
        except Exception:
            logger.exception("[SPOTIFY_VIS] The activation requested while nothing played failed")
            self.fail("activation_exception")
            return True
        if self.phase != "idle":
            return True
        self.await_target(now)
        return False

    # A frame of it ----------------------------------------------------------------------------------------------------
    def present(self, now: float) -> bool:
        """One frame of a change: its fade as it is now, and the change's next step once that frame has gone to the
        scene, never because time has passed. Whether one went."""
        owner = self._owner_ref()
        duration = owner.reveal_duration_s()
        progress = 1.0 if duration <= 0.0 else min(1.0, max(0.0, now - self._since) / duration)
        if self.phase == "fading_out":
            self.fade = self._request.fade_from * (1.0 - progress)
            published = owner.present_latest()
            # The source is replaced once the scene has the old picture at zero, so the two never mix.
            if progress >= 1.0 and published:
                self._make(now)
            return published
        if self.phase == "waiting_target":
            waits = self._waits_for_a_frame()
            published = owner.present_latest()
            if published and not waits and not self._waits_for_its_renderer(now):
                self.phase, self._since, self.fade = "fading_in", now, 0.0
                self._paced = owner.reveal_is_paced
            return published
        shown = self.fade
        if self._paced and duration > 0.0 and progress > shown + RESUME_FADE_STEP:
            progress = shown + RESUME_FADE_STEP
            self._since = now - progress * duration
        self.fade = progress
        published = owner.present_latest()
        if not published and self._paced:
            self.fade = shown
        if progress >= 1.0 and published:
            self._complete()
        return published

    def _complete(self) -> None:
        """The new picture stands in full: that is told, and whoever is told stores it."""
        owner, request = self._owner_ref(), self._request
        self._stand()
        owner.content_revealed()
        if request is None or not callable(request.on_complete):
            return                                            # a recovery's reveal, or nobody asked to be told
        try:
            request.on_complete(owner.controller.mode_id)
        except Exception:
            # A mode that is stored in part must not pass for a healthy new one: once more from Settings.
            logger.exception("[SPOTIFY_VIS] Activation completion persistence failed")
            self.fail("completion_failed")

    def _stand(self, fade: float = 1.0) -> None:
        """No change is under way any more: the picture that is there stands."""
        self._request = None
        self._drop_deadline()
        self.phase, self.fade = "idle", fade

    def _waits_for_a_frame(self) -> bool:
        """The target has published nothing that can be shown."""
        owner = self._owner_ref()
        controller = owner.controller
        waits = (controller.logical_tick_state._waiting_for_fresh_engine_frame if owner.link is None
                 else self._waits_for_the_session())
        return waits and not self._rests_without_the_engine()

    def _waits_for_the_session(self) -> bool:
        """The tick's state is the engine's process's, so the target's newest frame says it: one of the bound picture,
        which the tick marked as fit to be shown. Before the answer there is none."""
        controller = self._owner_ref().controller
        publication = None if self._is_sent else controller.logical_mailbox.peek()
        if publication is None:
            return True
        logical, identity = publication.state, controller.render_identity
        return not (identity is not None and logical is not None and bool(logical.present_frame)
                    and int(logical.engine_generation) == identity.engine_generation
                    and int(logical.activation_id) == identity.activation_id
                    and str(logical.mode_id) == identity.mode_id)

    def _rests_without_the_engine(self) -> bool:
        """Nothing plays, and this mode (Spectrum) makes its resting picture in the presentation: an engine's frame would
        come with the music only, so the reveal does not wait for one. The tick's fence stays as it is, for the music.

        Not before the engine's process has answered: the mode here is still the old one, and so are the frames that
        arrive, so none of them is the target's resting picture."""
        controller = self._owner_ref().controller
        if controller.playing or self._is_sent:
            return False
        from widgets.spotify_visualizer.mode_capabilities import has_presentation_owned_idle_scene

        return has_presentation_owned_idle_scene(controller.mode_id)

    def _waits_for_its_renderer(self, now: float) -> bool:
        """The renderer of the bound picture is still at it. Bounded from the last unit it finished, not only from the
        commit: a long unit (a cold driver link holds this GUI thread in Qt's sync for its whole length, R-180) must not
        show the target into the rest of its compiles. One made off the render thread is progress for as long as it
        runs."""
        if self._unprepared is None:
            return False
        owner = self._owner_ref()
        identity = owner.render_identity
        units, running = self.target_preparation()
        seen, since = self._unprepared
        if units != seen or running:
            since = now if units or running else self._since
            self._unprepared = units, since
        if now - since < PREPARED_REVEAL_DEADLINE_S:
            if not owner.host.visualizer_item.renderer_prepared(identity.mode_id, identity.activation_id):
                return True
        else:
            logger.info("[SPOTIFY_VIS] Revealing %s before its renderer prepared (%.1f s)", identity.mode_id,
                        PREPARED_REVEAL_DEADLINE_S)
        self._unprepared = None
        return False

    # The target -------------------------------------------------------------------------------------------------------
    def await_target(self, now: float) -> None:
        """What comes next stands hidden until its first frame can be shown."""
        self.phase, self._since, self.fade = "waiting_target", now, 0.0

    def bind_target(self, generation: int, activation_id: int, now: float, *, waits_for_renderer: bool = True) -> None:
        """What is drawn from now on is this activation of the controller's mode. ``waits_for_renderer``: its reveal
        waits until its renderer can draw it, where its mode has one that says so."""
        owner = self._owner_ref()
        owner.bind_identity(generation, activation_id)
        waits = waits_for_renderer and self._reveal_waits_for_renderer(owner.controller.mode_id)
        self._unprepared = (0, now) if waits else None

    def _reveal_waits_for_renderer(self, mode_id: str) -> bool:
        """A ``prepared_reveal`` mode, or one the native route draws (audit M1): the core's first records after a build
        make its pipelines and draw nothing, so its fade starts on the core's first drawn frame, never over an empty card
        (Bubble and Devcurve popped in after a fade over nothing)."""
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

        if get_visualizer_mode_descriptor(mode_id).prepared_reveal:
            return True
        return bool(self._owner_ref().host.visualizer_item.renderer_reveals_on_drawn_frame(mode_id))

    def _make(self, now: float) -> None:
        """Nothing is seen now: the change itself. Here it is made at once; the engine's process is sent it.

        An open Edit takes up the target's place first, while the old mode still runs: that can fail (its QML, what is
        stored, a display that went), and a failure must not leave a stopped mode with another one's place. Refused, the
        old mode is simply there again."""
        from core.settings.visualizer_mode_registry import get_visualizer_layout_profile

        owner, request = self._owner_ref(), self._request
        outgoing = request.outgoing = str(owner.controller.mode_id)
        request.profile_changed = (request.kind == "mode" and get_visualizer_layout_profile(request.target)
                                   != get_visualizer_layout_profile(outgoing))
        if request.profile_changed and self._switch_edit_profile is not None:
            try:
                if not self._switch_edit_profile(request.target):
                    raise RuntimeError("active CUSTOM edit profile switch was refused")
                request.edit_switched = True
            except Exception:
                logger.exception("[SPOTIFY_VIS] Edit profile preflight FAILED source=%s target=%s; "
                                 "outgoing logical runtime still active", outgoing, request.target)
                self._stand()
                return
        request.outgoing_span = owner.controller.display_motion_span_px
        if owner.link is not None:
            self._send(now, request)
        else:
            self._make_here(now, request)

    def _make_here(self, now: float, request: _Request) -> None:
        """One engine transaction and one logical runtime (``commit_logical_activation``, which the engine's process
        uses too): the old runtime's stop, the target's configuration, its reset, its identity. It raises where the
        change cannot be finished, in phase ``failed``."""
        owner = self._owner_ref()
        controller, kind, target, outgoing = owner.controller, request.kind, request.target, request.outgoing
        progress = ActivationProgress()

        def configure(**values: Any) -> None:
            apply_logical_configuration(controller, refresh_presentation=owner.refresh_backdrop, **values)

        def change_layout_profile(mode_id: str) -> None:
            # An unread frame of the old mode would be refused later, as one with another mode's size. Edit's own place
            # was taken up before anything stopped (``_make``): what can fail there is never done in here.
            controller.render_bridge.discard_pending()
            progress.step = "activate_committed_profile"
            owner.place.activate_committed_layout_profile(mode_id)

        def recover(step: str) -> bool:
            # Inside the transaction, so that the traceback is written before Qt's callback boundary can lose it.
            controller.set_display_motion_span_px(request.outgoing_span)
            self._say_failed(request, step)
            if kind == "mode" and str(controller.mode_id) == outgoing:
                try:
                    if request.edit_switched:
                        self._switch_edit_profile(outgoing)
                        owner.place.activate_committed_layout_profile(outgoing)
                    owner.start_logical_runtime()
                except Exception:
                    logger.exception("[SPOTIFY_VIS] Could not restore outgoing logical mode=%s", outgoing)
                else:
                    self._stand()
                    logger.warning("[SPOTIFY_VIS] Restored outgoing mode after failed hidden "
                                   "activation source=%s target=%s", outgoing, target)
                    return True
            self.hold_failed()
            return False

        try:
            committed = commit_logical_activation(
                controller, kind=kind, target=target, progress=progress,
                on_layout_profile_change=change_layout_profile, configure=configure, recover=recover, **request.inputs)
        except LogicalRuntimeNotJoined:
            if request.edit_switched:
                self._switch_edit_profile(outgoing)
            self.hold_failed()
            raise
        except Exception:
            # ``prepare``: the stop itself raised and nothing has changed. ``transaction``: ``recover`` has run.
            if progress.stage == "bind":
                self._say_failed(request, progress.step)
            if progress.stage in ("begin", "bind"):
                self.hold_failed()
            raise
        if committed is None:
            return                                            # the old mode is there again
        generation, activation_id = committed
        try:
            self.bind_target(generation, activation_id, now)
            owner.start_logical_runtime()
        except Exception:
            self._say_failed(request, "bind_fresh_target")
            self.hold_failed()
            raise
        self.await_target(now)
        logger.info("[SPOTIFY_VIS] Quick %s activation committed mode=%s generation=%s activation=%s", kind, target,
                    generation, activation_id)

    @staticmethod
    def _say_failed(request: _Request, step: str) -> None:
        logger.exception("[SPOTIFY_VIS] Hidden %s activation FAILED step=%s source=%s target=%s; retained Edit Save must "
                         "refuse", request.kind, step, request.outgoing, request.target)

    # In the engine's process ------------------------------------------------------------------------------------------
    def _send(self, now: float, request: _Request) -> None:
        """``VIS_SET_MODE``: the session makes the change at once (``commit_logical_activation`` there), and its answer
        brings the identity the target is bound to (``_on_committed``). Nothing waits for it here. A preset or settings
        in the same mode are a whole new activation too (P2 5.4): it resets the engine's smoothing and floor, so one that
        kept them would react differently; only what is presentation alone travels by itself."""
        owner = self._owner_ref()
        controller, link, target = owner.controller, owner.link, request.target
        state = controller.presentation_state
        request.link = link
        # One that is replaced here before the answer (a camera key) is newer than the session's and is kept (A8-L2).
        request.view_records = {attr: getattr(state, attr, None) for attr in VIEW_RECORD_ATTRS}
        self.await_target(now)
        try:
            if request.profile_changed:
                # Before the session makes the change: its configuration and its first tick read the target's stored
                # extent, as they do here.
                controller.render_bridge.discard_pending()
                # The snapshot just discarded was the fade out's last, at zero, published in this same turn: the scene
                # never had it and still holds the one before. Here the target's identity is bound in this turn, which
                # drops that one; there it waits for the answer, so it is dropped by name (R-184).
                owner.host.drop_visualizer_retained_frame()
                owner.place.activate_committed_layout_profile(target)
            if target == "spectrum":
                # Its first ticks come before the answer: they need the span of the card as it will really stand.
                from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px

                controller.set_display_motion_span_px(
                    resolve_spectrum_motion_span_px(owner.full_display.resolve_motion(target)))
            if request.profile_changed or target == "spectrum":
                link.send_view(force=True)
            link.set_mode(target, request.inputs,
                          on_committed=lambda identity, records: self._on_committed(request, identity, records),
                          on_failed=lambda failure: self._on_refused(request, failure))
        except Exception as exc:
            self._on_refused(request, exc)

    def _on_committed(self, request: _Request, identity: tuple[int, int],
                      view_records: Mapping[str, Any] | None = None) -> None:
        """The session has made the change: this side takes up the target and binds it. It stays hidden until its first
        frame (``waiting_target``, counted from here)."""
        owner, link = self._owner_ref(), request.link
        if owner is None or owner.is_retired or request is not self._request or link is None or link is not owner.link:
            return
        from widgets.spotify_visualizer.engine_worker_link import configure_presentation_side

        request.link = None
        controller, now = owner.controller, owner.now()
        generation, activation_id = int(identity[0]), int(identity[1])
        if request.kind == "mode":
            controller.set_mode(request.target)
        if link.bar_count is not None:
            controller.bar_count = link.bar_count             # the target's technical configuration (A7-M2)
        configure_presentation_side(controller, activation=request.inputs, playing=controller.playing,
                                    refresh_presentation=owner.refresh_backdrop,
                                    thread_manager=None, process_supervisor=None)         # the controller has them
        if request.kind == "preset":
            self._adopt_view(request, link, view_records or {}, now)
        owner.take_activation(request.inputs, (generation, activation_id))
        self.bind_target(generation, activation_id, now)
        self._since = now
        logger.info("[SPOTIFY_VIS] Quick %s activation committed mode=%s generation=%s activation=%s (engine worker)",
                    request.kind, request.target, generation, activation_id)
        owner.wake_presentation()

    def _adopt_view(self, request: _Request, link: Any, view_records: Mapping[str, Any], now: float) -> None:
        """The session's activation has rebased the view's motion and armed Auto Rotate, once and at its own time; this
        side takes its records over (A8-L2). Arming again at the answer stepped the turn back by as long as the answer
        took. The rebase here only drops a drag's tail. A record that was replaced since the change was sent is newer
        and stays; it is sent on as any edit is."""
        from widgets.spotify_visualizer.view_orbit import local_view_record, rebase_view_orbit_motion

        state, before = self._owner_ref().controller.presentation_state, request.view_records
        current = {attr: getattr(state, attr, None) for attr in before}
        rebase_view_orbit_motion(state, now)
        adopted = {attr: value for attr, value in view_records.items()
                   if attr in before and current[attr] is before[attr]}
        for attr, value in adopted.items():
            setattr(state, attr, local_view_record(state, value))
        link.adopt_presentation_inputs(adopted)

    def _on_refused(self, request: _Request, failure: Exception) -> None:
        """The session could not make the change, or it ended (A6-M2): both places are the old mode's again, and its
        owner replaces it. The fade stays where it was drawn, at zero, so nothing flashes back (A7-L1)."""
        owner, link = self._owner_ref(), request.link
        if owner is None or request is not self._request or link is None:
            return
        # Its text alone: a logged exception keeps its traceback, whose frames hold the owner, in the record.
        logger.error("[SPOTIFY_VIS][ENGINE_WORKER] Hidden %s activation FAILED source=%s target=%s: %s: %s",
                     request.kind, request.outgoing, request.target, type(failure).__name__, str(failure))
        self.undo_sent()
        owner.fail_session(link, f"activation failed: {failure}")

    def undo_sent(self) -> None:
        """What the engine's process was sent and has not answered is gone: Edit's place, the stored one and the span are
        the old mode's again, whose session is the one to be replaced. A request that was not sent stays, and so does the
        deadline: both have their own ends."""
        if not self._is_sent:
            return
        owner, request, outgoing = self._owner_ref(), self._request, self._request.outgoing
        self._request = None
        if request.edit_switched:
            try:
                self._switch_edit_profile(outgoing)
            except Exception:
                logger.exception("[SPOTIFY_VIS] Could not restore the outgoing Edit profile mode=%s", outgoing)
        if request.profile_changed:
            try:
                owner.place.activate_committed_layout_profile(outgoing)
            except Exception:
                logger.exception("[SPOTIFY_VIS] Could not restore the outgoing layout profile mode=%s", outgoing)
        owner.controller.set_display_motion_span_px(request.outgoing_span)

    # A lost or ended session ------------------------------------------------------------------------------------------
    def drop_uncommitted(self) -> None:
        """The session is gone: with it goes what it had not made, and what was prepared for that. What it had made is
        shown by the next one. The phase stays as it is: by it the owner judges how the next one is to be shown."""
        self.undo_sent()
        if self.phase == "fading_out":
            self._request = None
        if self._request is None:
            self.release_prepared()

    def begin_recovery(self) -> None:
        """The owner brings the picture back from here on, under a deadline of its own."""
        self.phase = "recovering"
        self._drop_deadline()

    def end_recovery(self) -> None:
        """What came back needs no reveal: nobody saw the other one go."""
        self.phase = "idle"

    # When it cannot be finished ---------------------------------------------------------------------------------------
    def hold_failed(self) -> None:
        """Nothing more is shown of it. Not for ever: whoever called reports it, or the deadline does."""
        self.phase = "failed"

    def fail(self, reason: str) -> None:
        """It cannot be finished: the displays are built again, once, from what is stored, never from a change or an Edit
        that is half made. No other renderer is tried, nothing is written and nothing is tried again here."""
        owner = self._owner_ref()
        if owner.is_retired or self._reported:
            return
        self._reported = True
        before, request = self.phase, self._request
        self.hold_failed()
        logger.error("[SPOTIFY_VIS] [MODE_ACTIVATION_FAIL] reason=%s phase=%s controller_mode=%s target=%s "
                     "render_identity=%s; requesting committed-runtime reconstruction", reason, before,
                     owner.controller.mode_id, None if request is None else request.target, owner.render_identity)
        if self._report_failure is not None:
            try:
                self._report_failure(str(reason))
            except Exception:
                logger.exception("[SPOTIFY_VIS] Activation reconstruction request failed")

    def _arm_deadline(self) -> None:
        """Without it a target that never publishes stays hidden for good, and Edit refuses Save and Cancel for good: no
        frame comes that could notice. A bound method, so it is held weakly and belongs to the display's generation,
        whose end takes it back (Spec, AC-10); ``_drop_deadline`` does where its change ends."""
        self._drop_deadline()
        if self._report_failure is None:
            return
        from core.threading.manager import ThreadManager

        self._deadline = ThreadManager.single_shot(ACTIVATION_DEADLINE_MS, self._on_deadline)

    def _drop_deadline(self) -> None:
        deadline, self._deadline = self._deadline, None
        if deadline is not None:
            deadline.cancel()

    def _on_deadline(self) -> None:
        owner = self._owner_ref()
        if owner is None or owner.is_retired or self.phase == "idle":
            return
        phase, request = self.phase, self._request
        if phase == "fading_out":
            # The old mode was never stopped: it is called off, and nothing is built again.
            self._stand(request.fade_from)
            try:
                owner.full_display.reapply()
                owner.request_present()
            except Exception:
                logger.exception("[SPOTIFY_VIS] Could not restore stalled outgoing scene")
                self.fail("fade_out_restore_failed")
            else:
                logger.error("[SPOTIFY_VIS] Cancelled stalled fade-out while outgoing mode remained live")
        elif phase in ("waiting_target", "fading_in") and self._is_slow_but_alive(request):
            units, revision = request.progress
            logger.warning(
                "[SPOTIFY_VIS] Activation slow but alive phase=%s mode=%s: %d preparation unit(s) completed, newest "
                "target frame revision %d; deadline extended (%d/%d)", phase, owner.controller.mode_id, units, revision,
                request.extensions, SLOW_TARGET_EXTENSIONS)
            self._arm_deadline()
        else:
            self.fail("deadline:" + phase)

    def _is_slow_but_alive(self, request: _Request) -> bool:
        """The target got on since the last deadline, which is written down: ``SLOW_TARGET_EXTENSIONS``."""
        try:
            units, running = self.target_preparation()
            progress = units, self._newest_target_frame()
        except Exception:
            logger.exception("[SPOTIFY_VIS] Could not read the target's progress")
            return False
        if not (running or any(now > before for now, before in zip(progress, request.progress))):
            return False
        if request.extensions >= SLOW_TARGET_EXTENSIONS:
            return False
        request.progress, request.extensions = progress, request.extensions + 1
        return True

    def _newest_target_frame(self) -> int:
        """The newest revision the engine published for the target; 0 while there is none. Once it is bound the bridge
        admits nothing else. Before the answer it is the session's newest frame, where that is the target's mode and not
        the activation that is left."""
        owner = self._owner_ref()
        controller = owner.controller
        if self._is_sent:
            publication = controller.logical_mailbox.peek()
            state = None if publication is None else publication.state
            if (state is None or str(state.mode_id) != self._request.target
                    or (int(state.engine_generation), int(state.activation_id)) == owner.engine_identity()):
                return 0
            return int(publication.revision)
        identity, bridge = owner.render_identity, controller.render_bridge
        return 0 if identity is None or bridge.identity != identity else int(bridge.last_revision)


__all__ = ["VisualizerModeChange"]
