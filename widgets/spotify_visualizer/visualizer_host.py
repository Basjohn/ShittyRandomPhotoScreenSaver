"""``VisualizerHost``: the place a Visualizer is shown in, as its owner sees it.

The host owns the place: the rectangle, the window, the surface item with its life, the picture behind it and the
input. The owner (``QuickDisplayVisualizerOwner``) owns the Visualizer: engine, mode, fades, every record and the moment
it is shown. A host asks the owner for nothing; it calls only what it was given. A display is one
(``rendering.quick.runtime.QuickDisplayRuntime``). Who owns what, the order of beginning, frame, move and end, and what
a second kind of host needs: ``Docs/Audits/Code_Audit_Python_2026-12-24.md``, "The Visualizer host".

One host is live at a time; a second is only ever warmed for a move. A host that has gone refuses to begin or to show
(``RuntimeError``), answers "no" when asked, and has nothing left to end.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from PySide6.QtGui import QScreen

    from rendering.quick.image_state import PresentationImage
    from rendering.quick.visualizer.item import VisualizerRenderItem
    from widgets.spotify_visualizer.render_bridge import VisualizerRenderIdentity
    from widgets.spotify_visualizer.render_state import ResolvedVisualizerPresentation, VisualizerRenderSnapshot


class VisualizerHost(Protocol):
    """What the owner and its binding may ask of the place; nothing else."""

    # ------------------------------------------------------------------ the place, read anew for every record

    @property
    def runtime_generation(self) -> int:
        """The generation whose end cancels the owner's delayed work."""

    @property
    def screen_index(self) -> int:
        """Names the place in logs and traces."""

    @property
    def visualizer_screen(self) -> QScreen | None:
        """The monitor it stands on: a committed layout is kept for one."""

    @property
    def visualizer_area(self) -> tuple[float, float]:
        """Width and height the view may fill, in logical pixels as Qt reports them (whole numbers on a display)."""

    @property
    def visualizer_exact_area(self) -> tuple[float, float]:
        """The same as laid out, to the device pixel; ``visualizer_area`` until the window has said it."""

    @property
    def visualizer_pixel_ratio(self) -> float:
        """Device pixels per logical one, above zero."""

    # ------------------------------------------------------------------ the surface and what it draws

    @property
    def visualizer_item(self) -> VisualizerRenderItem:
        """The item that draws. It answers for its renderer itself: prepared, how far, still at it, shown when.
        ``RuntimeError`` until the first source is bound or the first record applied."""

    def bind_visualizer_render_source(self, controller: Any, *, engine_generation: int,
                                      activation_id: int) -> VisualizerRenderIdentity:
        """Draw this one activation's frames from now on."""

    def apply_visualizer_presentation(self, presentation: ResolvedVisualizerPresentation) -> None:
        """Place and dress the view as the record says."""

    def request_visualizer_present(self) -> bool:
        """Show the newest published frame at the next sync; False with nothing to show it on."""

    def drop_visualizer_retained_frame(self) -> None:
        """Stop drawing the frame held now; the source stays bound."""

    # ------------------------------------------------------------------ what it tells the owner

    def bind_visualizer_view(
        self,
        override_sink: Callable[[tuple[float, float] | None, object], None],
        *,
        framed_view_sink: Callable[[object], None],
        motion_span_sink: Callable[[float | None], None],
        environment_listener: Callable[[], None],
        place_listener: Callable[[], None],
    ) -> None:
        """Begin: tell each its present state now, then every change. Edit's temporary extent and turn; the drawn
        card's framed view; its motion span; "the picture behind changed" and "the place has another size or pixel
        ratio" (both from the next change on; the place may be told more than once for one change)."""

    def release_visualizer_view(self) -> None:
        """End: hold none of them any more."""

    def resolve_visualizer_framed_view(self, presentation: ResolvedVisualizerPresentation) -> None:
        """Tell the framed view of a record that is going to be drawn, before it is."""

    @property
    def visualizer_environment(self) -> tuple[PresentationImage | None, float | None]:
        """The picture behind, and over how many seconds it is coming in (None: it is there)."""

    # ------------------------------------------------------------------ a move to another host

    def begin_visualizer_prewarm(self, identity: VisualizerRenderIdentity,
                                 presentation: ResolvedVisualizerPresentation) -> bool:
        """On the target: prepare this activation's renderer, unseen and deaf to input. False when it cannot."""

    def feed_visualizer_prewarm(self, snapshot: VisualizerRenderSnapshot | None) -> None:
        """A published frame to prepare from."""

    def visualizer_prewarm_prepared(self, identity: VisualizerRenderIdentity) -> bool: ...

    def end_visualizer_prewarm(self) -> None:
        """The view does not come after all."""

    def capture_visualizer_history(self) -> bool:
        """On the source: take a copy of the history its graphics card holds. False when there is none."""

    def visualizer_history_captured(self) -> bool:
        """Whether that copy is there (or none will come)."""

    # ------------------------------------------------------------------ input, overlays, the end

    def admit_visualizer_input(self, *, double_click: Any, middle_click: Any,
                               volume_wheel: Callable[[int], bool]) -> None: ...

    def clear_visualizer_input(self) -> None: ...

    def visualizer_contains_scene_position(self, scene_position: Any) -> bool: ...

    def set_visualizer_expanded_overlays_drawn(self, drawn: bool) -> None:
        """The view fills the place and may carry its overlays, or no longer."""

    def show_visualizer_preparation(self, name: str, share: float) -> None:
        """Nothing of ``name`` can be drawn yet, ``share`` of it is ready: say so where it will stand, fading in; an
        empty name when it is over, fading out."""

    def set_visualizer_quiet(self, quiet: bool, fade_s: float) -> None:
        """The view stands still by itself, not under a pause: dim it, and nothing around it, over ``fade_s`` seconds,
        or undim it. No word on it; under a pause's own dim it adds none."""

    def discard_unowned_visualizer_admission(self) -> VisualizerRenderIdentity | None:
        """Nobody owns what the item still draws: drop it, tell nobody of it any more, and say what it was (None: there
        was nothing)."""


__all__ = ["VisualizerHost"]
