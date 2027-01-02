"""The Visualizer over its whole display, and its way there, back, and to another display (Expanded Visualizer, plan 01).

The display-wide card is a variant of the ordinary one (``resolve_expanded_visualizer_presentation``), drawn in its
place. It never reaches the controller's committed metrics, Edit, the presets or Settings, so the way back restores the
ordinary rect exactly. Every change on the way is one fade-through: the whole presentation fades out where it is, what
is drawn changes at zero opacity, and it fades in again. A fade is sampled where the Visualizer publishes, against its
owner's clock, and has no timer.

``QuickDisplayVisualizerOwner.full_display`` holds one. What is drawn display-wide and what fades is recorded here
alone; the owner is asked for the ordinary record and for where it is shown. GUI thread only."""

from __future__ import annotations

import weakref
from dataclasses import replace
from typing import Any, Callable

from core.logging.logger import get_logger
from widgets.spotify_visualizer.visualizer_host import VisualizerHost
from widgets.spotify_visualizer.visualizer_park import PARK_REASON_DISPLAY_POWER

logger = get_logger(__name__)

# The prewarmed target's card while its renderer prepares (1C.2): below one 8-bit level, so nothing shows, yet above
# Qt Quick's opacity cut (a subtree under 0.001 is not rendered, and an unrendered node prepares nothing).
_PREWARM_SCENE_FADE = 0.002
#: So long a move waits for the target's renderer before it goes ahead without it.
_PREWARM_DEADLINE_S = 1.5
# N3.9: how long a display move's source is held at the end of its fade-out, still drawn (``_PREWARM_SCENE_FADE``), for
# its GPU-held history's capture to land before the hop. Asked as the fade-out begins, it lands within a few frames
# (Vulkan completes it at a later frame), so this bounds a stalled source only: past it the move goes on and the
# target's history starts afresh. With the fade-out it stays well inside the drift's step window (``STEP_HISTORY``,
# ~1.4 s), so the target applies the steps after the captured one.
_HISTORY_CAPTURE_DEADLINE_S = 0.5


def _smooth(linear: float) -> float:
    return linear * linear * (3.0 - 2.0 * linear)


class _Fade:
    """One fade-through: what is drawn before its midpoint and after it."""

    __slots__ = ("source", "target", "source_style", "target_style", "started_at", "on_complete", "drawn_target",
                 "done", "move", "renewal")

    def __init__(self, *, source: bool, target: bool, source_style: str, target_style: str, started_at: float,
                 on_complete: Callable[[], None] | None = None) -> None:
        #: Whether each side is display-wide, and the display style (1D.2) it is drawn in then.
        self.source, self.target = source, target
        self.source_style, self.target_style = source_style, target_style
        self.started_at = started_at
        self.on_complete = on_complete
        self.drawn_target = False                     # which side is drawn now
        self.done = False
        #: Across two displays (1C.2): its midpoint is the move.
        self.move: _Move | None = None
        #: Asked of a Visualizer that stood still because nothing plays (``VisualizerPark.stir``): "waits" for the
        #: renewed session's first publication, then "runs" beside the renewal's own fades, one fade out and one in for
        #: both, and completes once that has finished too. None: its own clock alone.
        self.renewal: str | None = None

    @property
    def drawn_wide(self) -> bool:
        return self.target if self.drawn_target else self.source

    @property
    def drawn_style(self) -> str:
        return self.target_style if self.drawn_target else self.source_style


class _Move:
    """One display move as one fade-through (1C.2): warm the target while the source draws, fade out while the source's
    GPU-held history is captured (N3.9), move the admission at zero opacity (``hop``, which carries the history), fade
    in on the target."""

    __slots__ = ("hop", "on_fade_out", "on_fade_in", "on_complete", "stage", "stage_at", "moved", "identity",
                 "prewarm_host", "fade_out_due", "fade_in_due", "capture_host", "capture_wait_from")

    def __init__(self, hop: Callable[[], bool], on_fade_out: Callable[[], None] | None,
                 on_fade_in: Callable[[bool], None] | None, on_complete: Callable[[bool], None] | None,
                 started_at: float) -> None:
        self.hop = hop
        self.on_fade_out = on_fade_out
        self.on_fade_in = on_fade_in
        self.on_complete = on_complete
        self.stage = "warm"                           # warm -> out -> hop -> hold -> in
        self.stage_at = started_at
        self.moved = False
        self.identity: Any = None
        self.prewarm_host: VisualizerHost | None = None
        self.fade_out_due = False
        self.fade_in_due = False
        self.capture_host: VisualizerHost | None = None     # N3.9: the source asked for its history's capture
        self.capture_wait_from: float | None = None


def _end_prewarm_on(host: VisualizerHost) -> None:
    try:
        host.end_visualizer_prewarm()
    except RuntimeError:
        pass                                          # a scene already retiring with its display


class VisualizerFullDisplay:
    """One Visualizer's."""

    def __init__(self, owner: Any) -> None:
        self._owner_ref = weakref.ref(owner)          # a retired owner is judged by its references (R-178)
        self._wide = False                            # what is drawn once no fade is under way
        self._fade: _Fade | None = None
        #: How the display-wide card fills its display (Settings' ``fullscreen_overlays.display_style``).
        self._style = "default"
        #: The ordinary record that the newest display-wide one was made from.
        self._ordinary: Any = None
        # A neighbouring display prepared ahead of Edit's hop or a hover transfer arrow (1C.2): its host, and the render
        # identity whose renderer it reported prepared (None until then).
        self._prepared: tuple[VisualizerHost, Any] | None = None

    # What is drawn ----------------------------------------------------------------------------------------------------
    @property
    def expanded_display(self) -> bool:
        """The Visualizer is display-wide (also while the fade back from it still runs)."""
        return self._wide

    @property
    def fading(self) -> bool:
        """A fade-through is under way: to the full display, back, to another style or another display."""
        return self._fade is not None

    @property
    def drawn(self) -> bool:
        """The card drawn now is the display-wide one (a fade-through draws its source first)."""
        return self._wide if self._fade is None else self._fade.drawn_wide

    @property
    def ordinary_record(self) -> Any:
        """The ordinary card's record behind the display-wide one; None before that was first resolved."""
        return self._ordinary

    def _drawn_style(self) -> str:
        return self._style if self._fade is None else self._fade.drawn_style

    # The way there and back -------------------------------------------------------------------------------------------
    def set_expanded_display(self, expanded: bool, *, animate: bool = False,
                             on_complete: Callable[[], None] | None = None) -> bool:
        """Show the card near the display's extents (inset by what its own chrome needs, ``expanded_card_inset``), or
        back at its ordinary rect.

        ``animate`` fades it through, then calls ``on_complete`` once; without it what is drawn changes now (the restore
        before the reveal, Edit's collapse) and ``on_complete`` runs before this returns. A new call supersedes one in
        flight, whose ``on_complete`` is dropped. False, and nothing changed, when the owner is retired or not bound."""
        owner = self._owner_ref()
        if owner.is_retired or not owner.is_bound:
            return False
        expanded = bool(expanded)
        owner.stir()
        drawn_style = self._drawn_style()
        self._abandon_move()
        self._fade = None
        if not animate:
            self._settle(expanded, on_complete, reapply=True)
            return True
        fade = _Fade(source=self._wide, target=expanded, source_style=drawn_style, target_style=self._style,
                     started_at=owner.now(), on_complete=on_complete)
        if owner.returning:
            fade.renewal = "waits" if owner.renewal_waits() else "runs"
        self._begin(fade)
        return True

    def set_expanded_display_style(self, style: object) -> bool:
        """Take the display-wide card's display style (1D.2); True when it changed.

        Nothing is created or torn down. A card drawn display-wide fades through from the old style to the new one. A
        fade-through in flight takes it for its target side when that is not drawn yet, or is followed by one of its
        own. Otherwise the style applies at the next expansion. The ordinary record never depends on it."""
        from core.settings.fullscreen_overlays import normalize_display_style

        style = normalize_display_style(style)
        owner = self._owner_ref()
        if owner.is_retired or style == self._style:
            return False
        previous, self._style = self._drawn_style(), style
        if self._fade is not None:
            if self._fade.target and not self._fade.drawn_target:
                self._fade.target_style = style
        elif self._wide and owner.is_bound:
            self._begin_style_fade(previous)
            logger.info("[EXPANDED_VIS] Display style %s -> %s (retargeted in place)", previous, style)
        return True

    def _begin_style_fade(self, source_style: str) -> None:
        self._begin(_Fade(source=True, target=True, source_style=source_style, target_style=self._style,
                          started_at=self._owner_ref().now()))

    def _begin(self, fade: _Fade) -> None:
        owner = self._owner_ref()
        self._fade = fade
        owner.set_presentation_route(self._resolve_fade, self._commit_fade)
        if owner.is_started:
            # The first faded frame now; later ones ride the logical publications.
            self.reapply(request_present=True)

    def _settle(self, expanded: bool, on_complete: Callable[[], None] | None, *, reapply: bool,
                drawn_style: str | None = None) -> None:
        """What is drawn from now on. ``drawn_style``: the style a completed fade-through ended in; when it changed
        meanwhile (1D.2) its own fade-through follows at once, so a style never changes without a fade."""
        owner = self._owner_ref()
        self._fade = None
        self._wide = expanded
        if not expanded:
            self._ordinary = None
        if expanded and drawn_style is not None and drawn_style != self._style:
            self._begin_style_fade(drawn_style)
        else:
            owner.set_presentation_route(*self.route())
            if reapply and owner.is_started:
                self.reapply(request_present=True)
        self.project_overlays()
        if on_complete is not None:
            on_complete()

    def renewal_paced(self, now: float) -> None:
        """The renewed session publishes: a fade-through that waited for it begins."""
        if self._fade is not None and self._fade.renewal == "waits":
            self._fade.renewal, self._fade.started_at = "runs", now

    def project_overlays(self) -> None:
        """Admit the full-display overlays exactly while the display-wide card is drawn and the displays are on.

        Called at edges only: a committed swap, the fade-through's midpoint (where the card is at zero opacity, so the
        overlays appear and leave with it, never popping) and display power. Dark displays hold no overlay (no fade
        animation runs there), waking brings them back; a Settings park holds them as drawn."""
        owner = self._owner_ref()
        owner.host.set_visualizer_expanded_overlays_drawn(
            PARK_REASON_DISPLAY_POWER not in owner.park_reasons and self.drawn)

    # A move between displays ------------------------------------------------------------------------------------------
    def move_display(self, target_host: VisualizerHost | None, *, end_expanded: bool, hop: Callable[[], bool],
                     on_fade_out: Callable[[], None] | None = None, on_fade_in: Callable[[bool], None] | None = None,
                     on_complete: Callable[[bool], None] | None = None) -> bool:
        """Move the live view to ``target_host``'s display as one fade-through.

        Nothing is torn down: the owner, its controller, logical runtime and engine (worker session) stay; only the
        presentation edge moves. In order, each step at a publication edge: the target's renderer is prepared on the
        target's own render thread from the latest snapshot while the source keeps drawing (bounded,
        ``_PREWARM_DEADLINE_S``); the view fades out where it is (``on_fade_out``) while the mode's GPU-held history is
        captured (N3.9; at the fade's end the source is held, still drawn, until it lands, bounded by
        ``_HISTORY_CAPTURE_DEADLINE_S``); at zero opacity it is put on its ordinary card and ``hop`` moves the retained
        admission, the scene transfer carrying the activation's held history (the route's, and the GPU-held one inside
        the core, put over the target's storage before its first dispatch); it fades in on the target, display-wide
        when ``end_expanded`` (``on_fade_in(moved)``), and ``on_complete(moved)`` follows the fully visible frame. A hop
        that fails fades the view back in where it was. False (nothing done) when retired, not running, or already on
        that display. A later ``set_expanded_display`` or retirement abandons the move (its callbacks are dropped)."""
        owner = self._owner_ref()
        if owner.is_retired or not owner.is_bound or not owner.is_started:
            return False
        if target_host is None or target_host is owner.host:
            return False

        def not_moved() -> None:
            if on_complete is not None:
                on_complete(False)

        def once_awake() -> None:
            if not self.move_display(target_host, end_expanded=end_expanded, hop=hop, on_fade_out=on_fade_out,
                                     on_fade_in=on_fade_in, on_complete=on_complete):
                not_moved()

        if owner.when_awake(once_awake, given_up=not_moved, who="move"):
            return True                               # it stood still because nothing plays: it moves once it runs
        if self._prepared is not None:
            if self._prepared[0] is target_host:
                self._prepared = None                 # the move's warm below continues what is prepared there
            else:
                self.release_prepared_display()
        drawn_style = self._drawn_style()
        self._abandon_move()
        now, end_expanded = owner.now(), bool(end_expanded)
        fade = self._fade = _Fade(source=self._wide, target=end_expanded, source_style=drawn_style,
                                  target_style=self._style, started_at=now)
        move = fade.move = _Move(hop, on_fade_out, on_fade_in, on_complete, now)
        identity = owner.render_identity
        if identity is not None and self._prewarm(target_host, identity, end_expanded):
            move.identity, move.prewarm_host = identity, target_host
        self._begin(fade)
        logger.info("[SPOTIFY_VIS] Display move began screen=%s -> %s end_expanded=%s prewarm=%s",
                    owner.host.screen_index, target_host.screen_index, end_expanded, move.prewarm_host is not None)
        return True

    @property
    def display_move_active(self) -> bool:
        return self._fade is not None and self._fade.move is not None

    def _prewarm(self, host: VisualizerHost, identity: Any, wide: bool) -> bool:
        """Begin preparing the view on ``host``'s display, in the record it arrives in, at a sub-visible opacity. A
        display that cannot prepare is moved to all the same, without it."""
        owner = self._owner_ref()
        record = owner.place.resolve_ordinary_presentation()
        if record is None:
            return False
        record = (self._wide_record(record, host, self._style) if wide
                  else replace(record, dpr=host.visualizer_pixel_ratio))
        try:
            begun = host.begin_visualizer_prewarm(
                identity, replace(record, scene_fade=_PREWARM_SCENE_FADE, content_fade=0.0))
        except Exception:
            logger.exception("[SPOTIFY_VIS] Screen %s could not begin to prepare the view", host.screen_index)
            begun = False
        if begun:
            self._feed(host)
        return begun

    def _feed(self, host: VisualizerHost) -> None:
        """The target prepares from the snapshot just published (the source consumes its own copy)."""
        host.feed_visualizer_prewarm(self._owner_ref().controller.render_bridge.peek())

    def _abandon_move(self) -> None:
        self._owner_ref().give_up_waking("move")      # one still waiting for the Visualizer to wake
        if self.display_move_active:
            move, self._fade.move = self._fade.move, None
            self._end_move_prewarm(move)

    def _end_move_prewarm(self, move: _Move) -> None:
        """The move's warmed target is not needed any more: ended, unless the view now lives there."""
        host, move.prewarm_host = move.prewarm_host, None
        if host is not None and host is not self._owner_ref().host:
            _end_prewarm_on(host)

    def _begin_history_capture(self, move: _Move) -> None:
        """N3.9, as the fade-out begins: the source's GPU-held history (Extruded Bubble's drift) captured at its native
        item's next record, while it still draws; the hop's scene transfer carries it to the target's item."""
        host = self._owner_ref().host
        try:
            if host.capture_visualizer_history():
                move.capture_host = host
        except Exception:
            logger.exception("[SPOTIFY_VIS] Display move's history capture failed; the target starts it afresh")

    def _history_capture_waits(self, move: _Move, now: float) -> bool:
        """Whether the faded-out source is held (still drawn) for its capture; never once it landed or none was
        asked."""
        if move.capture_host is None or move.capture_host.visualizer_history_captured():
            return False
        if move.capture_wait_from is None:
            move.capture_wait_from = now
        if now - move.capture_wait_from < _HISTORY_CAPTURE_DEADLINE_S:
            return True
        logger.info("[SPOTIFY_VIS] Display move goes ahead before the source's history capture landed (%.2f s); the "
                    "target starts it afresh", _HISTORY_CAPTURE_DEADLINE_S)
        move.capture_host = None
        return False

    def _run_hop(self, fade: _Fade, move: _Move) -> None:
        """The move's midpoint, at a commit edge with the view at zero opacity on the source."""
        owner = self._owner_ref()
        move.stage, move.stage_at = "hold", owner.now()
        # Withdraw the source's overlays at zero opacity before moving the admission.
        source_wide, fade.source = fade.source, False
        self._wide = False
        self._ordinary = None
        self.project_overlays()
        try:
            move.moved = bool(move.hop())
        except Exception:
            logger.exception("[SPOTIFY_VIS] Display move failed; the view returns where it was")
        self._end_move_prewarm(move)                  # nothing where the move landed there
        if not move.moved:
            fade.target = source_wide
        if move.on_complete is not None:
            fade.on_complete = lambda: move.on_complete(move.moved)
        logger.info("[SPOTIFY_VIS] Display move %s screen=%s", "landed" if move.moved else "refused",
                    owner.host.screen_index)
        owner.host.request_visualizer_present()

    # A neighbouring display kept ready (1C.2) -------------------------------------------------------------------------
    def prepare_display(self, target_host: VisualizerHost | None) -> bool:
        """Prepare ``target_host``'s display for a hop that may follow: Edit's display hop and the hover transfer arrows
        move the live view at full opacity, so the target's renderer is built ahead on the target's own render thread,
        until ``release_prepared_display`` or the hop, which adopts it. Called at an edge only: the pointer entering a
        transfer arrow, a drag's card nearing the seam. One neighbour at a time; a second replaces the first. False
        (nothing done) when not running, during a display move (it warms its own target), or for this display."""
        owner = self._owner_ref()
        if owner.is_retired or not owner.is_bound or not owner.is_started:
            return False
        if target_host is None or target_host is owner.host or self.display_move_active:
            return False
        if self._prepared is not None:
            if self._prepared[0] is target_host:
                return True
            self.release_prepared_display()
        identity = owner.render_identity
        if identity is None or not self._prewarm(target_host, identity, False):
            return False
        self._prepared = (target_host, None)
        logger.info("[SPOTIFY_VIS] Neighbouring display prepared screen=%s -> %s", owner.host.screen_index,
                    target_host.screen_index)
        return True

    def release_prepared_display(self) -> bool:
        """End the neighbour's preparation (the pointer left the arrow, the drag turned back or ended): its renderer is
        released once, unless the hop put the view there. False when nothing was prepared."""
        if self._prepared is None:
            return False
        (host, _identity), self._prepared = self._prepared, None
        if host is not self._owner_ref().host:
            _end_prewarm_on(host)
        return True

    @property
    def prepared_display(self) -> VisualizerHost | None:
        """The host whose display is prepared ahead of a hop, or None."""
        return None if self._prepared is None else self._prepared[0]

    def feed_prepared(self) -> None:
        """A snapshot was published: a neighbour that still prepares draws it too, until its renderer reports prepared.
        From then on it is fed nothing and redraws nothing (the renderer is kept) until the hop or the release. A new
        render identity (the mode changed while the arrow is held) is prepared again the same way."""
        if self._prepared is None:
            return
        host, prepared = self._prepared
        identity = self._owner_ref().render_identity
        if identity is not None and prepared == identity:
            return
        if identity is not None and host.visualizer_prewarm_prepared(identity):
            self._prepared = (host, identity)
            logger.info("[SPOTIFY_VIS] Neighbouring display prepared; it rests until the hop screen=%s",
                        host.screen_index)
        else:
            self._feed(host)

    # What the Visualizer publishes with -------------------------------------------------------------------------------
    def route(self) -> tuple[Callable[[], Any], Callable[[Any], None]]:
        """How the record drawn now is resolved, and how it is shown."""
        if self._fade is not None:
            return self._resolve_fade, self._commit_fade
        if self._wide:
            return self._resolve_wide, self._commit_wide
        owner = self._owner_ref()
        return owner.place.resolve_ordinary_presentation, owner.place.apply_presentation

    def reapply(self, *, request_present: bool = False) -> None:
        """Resolve and show the record drawn now once, at an event edge (not a cadence)."""
        resolve, commit = self.route()
        presentation = resolve()
        if presentation is None:
            return
        commit(presentation)
        if request_present:
            self._owner_ref().host.request_visualizer_present()

    def redraw_still(self) -> None:
        """The picture that stands still, at its host's size of now: the side and the fades it is drawn at stay. The
        clock runs on while it is parked, so ``reapply`` would end a fade that is frozen with it."""
        owner = self._owner_ref()
        shown = owner.host.visualizer_item.presentation
        record = None if shown is None else (
            self._resolve_wide() if self.drawn else owner.place.resolve_ordinary_presentation())
        if record is None:
            return
        record = replace(record, scene_fade=shown.scene_fade, content_fade=shown.content_fade)
        if record == shown:
            return
        owner.publish_shown_frame(record)
        if self.drawn:
            self._commit_wide(record)
        else:
            owner.place.apply_presentation(record)

    def resolve_motion(self, mode_id: str) -> Any:
        """The record ``mode_id`` would be drawn in now; nothing is shown and nothing recorded."""
        ordinary = self._owner_ref().place.resolve_ordinary_presentation(mode_id=mode_id)
        if ordinary is None or not self.drawn:
            return ordinary
        return self._wide_record(ordinary, self._owner_ref().host, self._drawn_style())

    @staticmethod
    def _wide_record(ordinary: Any, host: VisualizerHost, style: str) -> Any:
        """``ordinary`` as the display-wide card on ``host``'s display.

        Default is resolved on the host's area (Qt's whole-logical screen size). A style whose card meets the display's
        edges uses the exact laid-out size: on 2560 px at 150 % Qt's 1707 would put the card's right edge half a device
        pixel past the monitor, and the snapped frame one pixel off it (1D.2)."""
        from widgets.spotify_visualizer.presentation_geometry import resolve_expanded_visualizer_presentation

        size = host.visualizer_area if style == "default" else host.visualizer_exact_area
        return resolve_expanded_visualizer_presentation(ordinary, display_size=size, dpr=host.visualizer_pixel_ratio,
                                                        display_style=style)

    def _resolve_wide(self) -> Any:
        owner = self._owner_ref()
        ordinary = owner.place.resolve_ordinary_presentation()
        if ordinary is None:
            return None
        self._ordinary = ordinary
        return self._wide_record(ordinary, owner.host, self._drawn_style())

    def _commit_wide(self, presentation: Any) -> None:
        self._owner_ref().place.apply_presentation(self._ordinary, wide=presentation)

    def _resolve_fade(self) -> Any:
        fade = self._fade
        opacity = self._sample(fade)
        record = self._resolve_wide() if fade.drawn_wide else self._owner_ref().place.resolve_ordinary_presentation()
        return None if record is None else replace(record, scene_fade=float(record.scene_fade) * opacity)

    def _sample(self, fade: _Fade) -> float:
        """The opacity now, and the side drawn now (smoothstep each half)."""
        if fade.move is not None:
            return self._sample_move(fade, fade.move)
        if fade.renewal == "waits":
            return 1.0                                # its source side, as it stands
        owner = self._owner_ref()
        half, elapsed = owner.fade_half_s, max(0.0, owner.now() - fade.started_at)
        if half <= 0.0 or elapsed >= 2.0 * half:
            fade.drawn_target = fade.done = True
            return 1.0
        fade.drawn_target = elapsed >= half
        return _smooth((elapsed - half) / half if fade.drawn_target else 1.0 - elapsed / half)

    def _sample_move(self, fade: _Fade, move: _Move) -> float:
        """The same for a display move: each stage by its own start."""
        owner = self._owner_ref()
        half, now = owner.fade_half_s, owner.now()
        if move.stage == "warm":
            if move.prewarm_host is not None:
                if now - move.stage_at >= _PREWARM_DEADLINE_S:
                    logger.info("[SPOTIFY_VIS] Display move goes ahead before the target's renderer prepared (%.1f s)",
                                _PREWARM_DEADLINE_S)
                elif not move.prewarm_host.visualizer_prewarm_prepared(move.identity):
                    return 1.0
            move.stage, move.stage_at, move.fade_out_due = "out", now, True
            self._begin_history_capture(move)
        if move.stage == "out":
            elapsed = now - move.stage_at
            if half > 0.0 and elapsed < half:
                return _smooth(1.0 - elapsed / half)
            if self._history_capture_waits(move, now):
                return _PREWARM_SCENE_FADE            # nothing shows, yet the source draws on, so its capture lands
            move.stage = "hop"                        # the commit edge moves the admission at zero opacity
        if move.stage == "hop":
            return 0.0
        if move.stage == "hold":
            move.stage, move.stage_at, move.fade_in_due = "in", now, True
        fade.drawn_target = True
        elapsed = now - move.stage_at
        if half <= 0.0 or elapsed >= half:
            fade.done = True
            return 1.0
        return _smooth(elapsed / half)

    def _commit_fade(self, presentation: Any) -> None:
        owner, fade = self._owner_ref(), self._fade
        if fade.drawn_wide:
            self._commit_wide(presentation)
        else:
            owner.place.apply_presentation(presentation)
        self.project_overlays()                       # they change at the midpoint
        move = fade.move
        if move is not None and self._fade is fade:
            if move.stage == "warm" and move.prewarm_host is not None:
                self._feed(move.prewarm_host)
            if move.fade_out_due:
                move.fade_out_due = False
                if move.on_fade_out is not None:
                    move.on_fade_out()
            if move.stage == "hop":
                self._run_hop(fade, move)
                return
            if move.fade_in_due:
                move.fade_in_due = False
                if move.on_fade_in is not None:
                    move.on_fade_in(move.moved)
        if fade.done and self._fade is fade and (fade.renewal is None or owner.is_settled):
            # The target is on screen at full opacity: from now on that is what is drawn, then report completion.
            self._settle(fade.target, fade.on_complete, reapply=False, drawn_style=fade.target_style)

    def retire(self) -> None:
        """A fade dies with its owner; its completion is never told to a retired generation."""
        try:
            self._abandon_move()
        except Exception:
            logger.exception("[SPOTIFY_VIS] A display move's prewarm could not be ended at retirement")
        self._fade = self._ordinary = None
        self._wide = False


__all__ = ["VisualizerFullDisplay"]
