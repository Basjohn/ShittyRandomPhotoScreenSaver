"""Where the Visualizer's ordinary card stands, how big it is and what its card looks like: the ordinary record.

A card stands at its stored rectangle (Custom), or where the authored layout puts it. While Edit is open its live picture,
the record the scene draws, is the place, and the controller holds the view's working extent; Save makes that the stored
one. A display-wide card (``visualizer_full_display.py``) is made from the same record and never changes it.

``QuickDisplayVisualizerOwner.place`` holds one. The stored rectangle, the authored origin, the card's look and the home
display are recorded here alone; the owner is asked for its controller, its host and its fades. GUI thread only."""

from __future__ import annotations

import math
import weakref
from dataclasses import replace
from typing import Any, Callable, Mapping

from core.logging.logger import get_logger
from rendering.quick.lifecycle_errors import RetainedRuntimeIncoherenceError
from widgets.spotify_visualizer.render_state import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE
from widgets.spotify_visualizer.visualizer_host import VisualizerHost

logger = get_logger(__name__)

Rect = tuple[float, float, float, float]
Extent = tuple[float, float]
#: What is stored for a mode's layout profile on the home display: the rectangle there, the view's extent (None: an entry
#: from before it was stored) and the turned content. None: nothing is stored.
StoredPlace = Callable[[str], "tuple[Rect, Extent | None, object] | None"]


class VisualizerPlace:
    """One Visualizer's ordinary place. It holds its owner weakly: a retired owner is freed by its references alone."""

    def __init__(self, owner: Any, card_shadow_kwargs: Mapping[str, object], stored_place: StoredPlace | None) -> None:
        self._owner_ref = weakref.ref(owner)
        #: Asked only where a hidden activation changes the layout profile, and where the stored layout was written anew.
        self._stored_place = stored_place
        self._card = dict(card_shadow_kwargs)
        self._rect: Rect | None = None
        # A one-shot fence until the first retained presentation is committed: a publication between a stored place and
        # that one may put other metrics into the controller, and the card would keep them until a cold start.
        self._extent: Extent | None = None
        #: A place stored before each layout profile had its own: (the profile it is claimed for, the variant it is stored
        #: as), until a Save or a completed change of mode writes it anew. None: there is none.
        self.older_entry: tuple[str, str] | None = None
        self._origin: tuple[float, float] = (0.0, 0.0)
        self._home: VisualizerHost | None = None              # while the view is shown on another display

    def retire(self) -> None:
        self._home = self._stored_place = None

    # Its display ------------------------------------------------------------------------------------------------------
    @property
    def ordinary_host(self) -> VisualizerHost | None:
        """The host whose bounds constrain the committed ordinary placement."""
        return self._home or self._owner_ref().host

    def set_ordinary_host(self, host: VisualizerHost | None) -> None:
        """Preserve the ordinary geometry context across a presentation-only hop."""
        self._home = None if host is self._owner_ref().host else host

    # The authored place and the card's look ---------------------------------------------------------------------------
    def set_authored_outer_origin(self, x: float, y: float) -> bool:
        """Set ordinary/non-CUSTOM presentation origin without adding a cadence.

        A committed CUSTOM rect is authoritative and rejects this path entirely.
        When the owner is already active, the new origin is projected once at
        this event boundary; subsequent normal visualizer publications reuse it.
        """
        owner = self._owner_ref()
        if owner.is_retired or self._rect is not None:
            return False
        origin = (float(x), float(y))
        if origin == self._origin:
            return False
        self._origin = origin
        if owner.is_configured:
            if owner.is_started:
                # Through the current route: an expanded view stays display-wide while its ordinary rect moves.
                owner.full_display.reapply()
            else:
                owner.controller.commit_presentation_metrics(self.resolve_ordinary_presentation())
        return True

    def apply_card_chrome(self, card_shadow_kwargs: Mapping[str, object]) -> bool:
        """Refresh the retained card through its current route without activating a Visualizer."""
        owner = self._owner_ref()
        if owner.is_retired:
            raise RuntimeError("a retired Visualizer cannot accept card chrome")
        values = dict(card_shadow_kwargs)
        if values.keys() != self._card.keys():
            raise ValueError("Visualizer card chrome must contain the complete construction projection")
        if values == self._card:
            return False
        self._card = values
        if owner.is_configured:
            owner.full_display.reapply(request_present=True)
        return True

    def resolved_outer_size(self) -> tuple[float, float]:
        """Return current outer size for ordinary layout planning (the ordinary rect, also while expanded)."""
        presentation = self.resolve_ordinary_presentation()
        return (float(presentation.outer_rect[2]), float(presentation.outer_rect[3]))

    # What is stored ---------------------------------------------------------------------------------------------------
    def configure_committed_layout(
        self,
        *,
        local_rect: Rect,
        viewport_extent: Extent | None = None,
        content_rotation_by_mode: object = None,
        older_entry: tuple[str, str] | None = None,
    ) -> None:
        """Hydrate one saved CUSTOM outer rect before logical runtime start.

        The rect, optional physical viewport extent and sparse per-mode content
        orientation are ordinary committed truth. The retained CUSTOM session
        may later install temporary overrides, but no edit-session owner is
        duplicated here.
        """
        owner = self._owner_ref()
        if owner.is_retired or owner.is_started:
            raise RuntimeError("visualizer committed layout must bind before start")
        self._take(local_rect, viewport_extent, content_rotation_by_mode)
        self.older_entry = older_entry

    def activate_committed_layout_profile(self, target_mode: str) -> None:
        """Select a cross-family CUSTOM pose while the target remains hidden."""
        resolved = None if self._stored_place is None else self._stored_place(str(target_mode))
        if resolved is not None:
            self._take(*resolved)
            return
        logger.info(
            "[CUSTOM_LAYOUT] Visualizer target has no saved profile pose "
            "mode=%s; selecting authored baseline", target_mode,
        )
        # A profile that has never been authored deliberately starts from
        # its normal fitted baseline.  Do not copy the outgoing family
        # rectangle: it is exactly the malformed 2D/3D coupling this seam
        # removes.  The next normal CUSTOM Save writes the named profile.
        self._rect = self._extent = None
        self._owner_ref().controller.hydrate_committed_layout_metrics(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE, {})

    def _take(self, local_rect: Rect, viewport_extent: Extent | None, rotations: object) -> None:
        """A stored rectangle, its view's extent and its turned content are this Visualizer's from here on, before
        anything of it is drawn. An entry without an extent has the canonical one."""
        x, y, width, height = (float(value) for value in local_rect)
        if width <= 0.0 or height <= 0.0:
            raise ValueError("visualizer stored rect must be positive")
        if viewport_extent is None:
            extent = CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE
        else:
            extent = (float(viewport_extent[0]), float(viewport_extent[1]))
            if extent[0] <= 0.0 or extent[1] <= 0.0:
                raise ValueError("visualizer stored viewport extent must be positive")
        self._rect = (x, y, width, height)
        self._extent = extent
        self._owner_ref().controller.hydrate_committed_layout_metrics(extent, rotations)

    def refresh_stored_layout(self) -> None:
        """Project Arrange's committed profile through the ordinary route while retaining the parked engine.

        Arrange already committed via custom_layout_commit. Unlike Edit it has no temporary viewport override
        to promote; use the existing profile resolver and route once, discarding an unread old-geometry snapshot.
        Only a renewal asks, of its new owner before that draws: a frame that stands already would keep its old size.
        """
        owner = self._owner_ref()
        if owner.is_retired or not owner.is_started or not owner.is_bound:
            raise RetainedRuntimeIncoherenceError("stored layout refresh requires a bound running visualizer")
        if owner.controller.has_custom_viewport_override or owner.is_change_requested:
            raise RetainedRuntimeIncoherenceError("stored layout refresh conflicts with a live Edit or activation")
        owner.controller.render_bridge.discard_pending()
        self.activate_committed_layout_profile(owner.controller.mode_id)
        owner.full_display.reapply(request_present=True)

    # Edit's live one --------------------------------------------------------------------------------------------------
    def drop_drafted_place(self) -> None:
        """Edit was cancelled after a change of layout profile inside it, which took its draft for the stored place: what
        is stored counts again, on the display the card came back to."""
        owner = self._owner_ref()
        if owner.is_retired:
            return
        owner.controller.render_bridge.discard_pending()
        self.activate_committed_layout_profile(owner.arriving_mode_id)
        if owner.is_started and owner.is_bound and owner.is_settled:
            owner.full_display.reapply(request_present=True)

    def present_custom_layout_draft(self) -> None:
        """Resolve and commit the current route once at a CUSTOM Save edge, so the drawn record carries the working
        override before ``commit_live_custom_layout`` validates against it.

        While the card is display-wide (Fullscreen Edit's turn) the route consumes the override only at its next
        publication, so a Save in the same GUI turn as the turn found the drawn record stale and rebuilt the runtime
        (Rotate outside Edit commits at once, plan 1D.7). One event edge, never a cadence.
        """
        owner = self._owner_ref()
        if owner.is_started and not owner.is_retired:
            owner.full_display.reapply(request_present=True)

    def commit_live_custom_layout(
        self,
        *,
        local_rect: Rect,
        viewport_extent: Extent,
        content_rotation_by_mode: object = None,
    ) -> None:
        """Promote active CUSTOM geometry/orientation without recreating its generation."""
        owner = self._owner_ref()
        if owner.is_retired or not owner.is_started or not owner.is_bound:
            raise RetainedRuntimeIncoherenceError("live CUSTOM layout requires a bound running visualizer")
        controller = owner.controller
        x, y, width, height = (float(value) for value in local_rect)
        extent_width, extent_height = (float(value) for value in viewport_extent)
        if not all(
            math.isfinite(value)
            for value in (x, y, width, height, extent_width, extent_height)
        ) or width <= 0.0 or height <= 0.0 or extent_width <= 0.0 or extent_height <= 0.0:
            raise ValueError("live CUSTOM visualizer geometry must be finite and positive")
        if not controller.has_custom_viewport_override:
            raise RetainedRuntimeIncoherenceError("live CUSTOM visualizer commit requires an active override")
        drawn = owner.host.visualizer_item.presentation
        # Display-wide (Fullscreen Edit's Rotate Widget Content): the scene draws the expanded variant; the ordinary
        # card's record it derives from is the CUSTOM truth promoted here (never the display-wide one).
        presentation = self.ordinary_presentation
        if presentation is None or drawn is None:
            raise RetainedRuntimeIncoherenceError("live CUSTOM visualizer has no retained presentation")
        if presentation.viewport_extent != (extent_width, extent_height):
            raise RetainedRuntimeIncoherenceError("live CUSTOM visualizer extent differs from retained presentation")
        from widgets.spotify_visualizer.presentation_orientation import (
            resolve_content_rotation_for_mode,
        )
        expected_rotation = resolve_content_rotation_for_mode(
            content_rotation_by_mode,
            controller.mode_id,
        )
        if presentation.content_rotation_quarters != expected_rotation:
            raise RetainedRuntimeIncoherenceError(
                "live CUSTOM visualizer orientation differs from retained presentation"
            )
        expected = (x, y, width, height)
        # CUSTOM owns an integer QRect while the retained visualizer owns a
        # uniform floating projection.  Each edge of that QRect is rounded
        # independently, so require the exact half-pixel envelope rather than
        # falsely rejecting valid tall/narrow worlds.  The presentation is the
        # authoritative visible value promoted below.
        if any(
            abs(value - target) > 0.500001
            for value, target in zip(presentation.outer_rect, expected, strict=True)
        ):
            raise RetainedRuntimeIncoherenceError("live CUSTOM visualizer rectangle differs from retained presentation")
        # The retained scene already displays this exact projection. Promote
        # it before CUSTOM removes its temporary extent override, so the next
        # ordinary publication resolves the same rect/world pair.
        # Validate the controller policy before changing either field here.
        # This preserves the prior committed pair if a malformed presentation
        # is ever routed here.
        controller.commit_presentation_metrics(presentation)
        # The editor displayed this presentation, but an unread logical snapshot
        # may have been composed against the *previous* CUSTOM authority. It is
        # never legal to relabel its immutable geometry as current. Discard only
        # that unconsumed snapshot; the next ordinary logical publication carries
        # the freshly committed, coherent stage/viewport pair.
        controller.render_bridge.discard_if_presentation_differs(drawn)
        # Save promotes the complete sparse map, not only the currently visible
        # mode, so modes rotated earlier in the same edit session survive an
        # in-process mode switch without requiring recreation.
        controller.commit_content_rotation_map(content_rotation_by_mode)
        self._rect = tuple(float(value) for value in presentation.outer_rect)
        self._extent = (extent_width, extent_height)
        self.older_entry = None

    # The ordinary record ----------------------------------------------------------------------------------------------
    @property
    def ordinary_presentation(self) -> Any:
        """The ordinary card's resolved record: the drawn one, or, while the card is display-wide, the record the
        display-wide one derives from (its latest resolve). None before the first presentation."""
        owner = self._owner_ref()
        full_display = owner.full_display
        return full_display.ordinary_record if full_display.drawn else owner.host.visualizer_item.presentation

    def resolve_ordinary_presentation(self, *, mode_id: str | None = None) -> Any:
        """The ordinary card's record now, or the one ``mode_id`` would have."""
        from core.settings.visualizer_mode_registry import get_visualizer_geometry_kind, get_visualizer_presentation_policy
        from widgets.spotify_visualizer.presentation_geometry import (
            resolve_visualizer_presentation,
        )

        owner = self._owner_ref()
        controller = owner.controller
        mode_id = controller.mode_id if mode_id is None else mode_id
        fades = owner.presentation_fades()
        ordinary_host = self.ordinary_host
        # A live CUSTOM working override remains the strongest temporary
        # authority.  Otherwise, a freshly rehydrated persisted extent wins
        # only until the first retained presentation consumes it; after that
        # the controller's committed extent is authoritative as before.
        viewport_extent, content_rotation_quarters, has_custom_override = (
            controller.presentation_layout_metrics_for_mode(mode_id)
        )
        policy = (controller.presentation_policy if mode_id == controller.mode_id
                  else get_visualizer_presentation_policy(mode_id))
        if has_custom_override:
            # A display-wide card is never the ordinary working stage (Fullscreen Edit's orientation preview sets an
            # override while the scene draws the expanded variant): resolve the ordinary record from committed truth.
            working = (None if owner.full_display.drawn
                       else owner.host.visualizer_item.presentation)
            # The working stage is reused only while it is this mode's shell: after Edit's hidden profile switch
            # (planar to a framed 3D mode) it is still the outgoing card's, and a new profile can share its extent
            # (a display with no saved pose starts at the canonical baseline), so every snapshot of the target was
            # refused for its shell until the activation deadline rebuilt the runtime (7 Dec, the operator's log).
            if (mode_id == controller.mode_id and working is not None and
                    tuple(working.viewport_extent) == tuple(viewport_extent) and
                    working.content_rotation_quarters == content_rotation_quarters and
                    working.shell_policy is policy.shell_policy and working.clip_policy is policy.clip_policy and
                    working.viewport_resize_capable == policy.viewport_resize_capable):
                # GUI-side sync: retained CUSTOM's live stage is already the
                # presentation authority. Reuse that exact stage for logical
                # composition, never republish the previous committed size into
                # the edit scene. No shadow rectangle or queue is introduced.
                # The fades are derived from the owner's current transition,
                # never multiplied by the *previous* retained record.
                # Reusing old fade recursively could trap a mode at zero
                # opacity after an Edit/profile hot-swap.
                return replace(working, **fades)
        elif self._extent is not None:
            viewport_extent = self._extent
        rect = self._rect
        if rect is None:
            outer_origin = self._origin
            uniform_scale = 1.0
        else:
            outer_origin = (rect[0], rect[1])
            uniform_scale = rect[2] / max(1e-6, viewport_extent[0])
        is_freeform = get_visualizer_geometry_kind(mode_id) == "freeform_3d"
        return resolve_visualizer_presentation(
            policy=policy,
            display_size=ordinary_host.visualizer_area,
            outer_origin=outer_origin,
            committed_outer_size=(rect[2], rect[3]) if (
                is_freeform and rect is not None and not has_custom_override
            ) else None,
            dpr=ordinary_host.visualizer_pixel_ratio,
            uniform_visual_scale=uniform_scale,
            viewport_extent=viewport_extent,
            content_rotation_quarters=content_rotation_quarters,
            **fades,
            **self._card,
        )

    def apply_presentation(self, ordinary: Any, *, wide: Any = None) -> None:
        """Show the record a published snapshot carries: the ordinary card's, or ``wide``, the display-wide one made from
        it. The controller keeps the ordinary metrics either way, and learns the world of a display-wide card
        (``set_drawn_world_extent``: it grows on the display's long axis, and a simulation whose world is the extent must
        live in the world the renderer lays its frame onto).

        On the GUI-side synchronization edge, so a snapshot is never published while the ``VisualizerRenderItem`` has no
        record or another one.
        """
        owner = self._owner_ref()
        controller = owner.controller
        owner.host.apply_visualizer_presentation(ordinary if wide is None else wide)
        # CUSTOM's live projection is temporary working truth. Committing it
        # here would overwrite the normal baseline on every logical frame, so
        # Cancel could only restore the last edit rectangle. Save promotes it
        # explicitly through commit_live_custom_layout instead.
        if not controller.has_custom_viewport_override:
            controller.commit_presentation_metrics(ordinary)
        # None: the ordinary card's world is the controller's own metrics; an equal one does nothing.
        controller.set_drawn_world_extent(None if wide is None else wide.viewport_extent)
        # The retained scene has now consumed one coherent presentation.  Drop
        # the one-shot persisted-layout hydration fence so later live CUSTOM
        # edits / transfers continue to follow the controller normally.
        self._extent = None


__all__ = ["VisualizerPlace"]
