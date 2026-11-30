"""Small immutable render contract of the Visualizer's content: admission, the scene fade, and the card's frame."""

from __future__ import annotations

from dataclasses import dataclass, replace

from widgets.spotify_visualizer import mode_capabilities
from widgets.spotify_visualizer.presentation_orientation import logical_rect_from_physical_rect
from widgets.spotify_visualizer.render_state import VisualizerRenderSnapshot


def snapshot_has_current_reactive_source(
    snapshot: VisualizerRenderSnapshot,
) -> bool:
    logical = snapshot.logical
    return bool(
        logical.source_generation >= 0
        and logical.source_activation_id >= 0
        and logical.source_generation == logical.engine_generation
        and logical.source_activation_id == logical.activation_id
    )


def snapshot_is_render_admissible(snapshot: VisualizerRenderSnapshot) -> bool:
    """Apply generic presentation/source admission without mode dispatch."""

    logical = snapshot.logical
    if not logical.present_frame:
        return False
    if (
        logical.playing
        and mode_capabilities.requires_authoritative_first_source(
            logical.mode_id
        )
    ):
        return snapshot_has_current_reactive_source(snapshot)
    return True


def scene_faded_snapshot(snapshot: VisualizerRenderSnapshot, scene_opacity: float) -> VisualizerRenderSnapshot:
    """The one place the Visualizer's scene fade reaches its content: ``snapshot`` with ``scene_opacity`` (the authored
    scene fade times the startup reveal gate) folded into its content fade, which every mode's shader reads as
    ``u_fade``.

    The native item's surface could be faded by Qt's composite, but that rounds twice (the shader's output into the
    RGBA8 surface, then the faded composite) and, for a shader that uses ``u_fade`` inside its colour mix (Bubble,
    Spectrum), is another formula. So the card's content host carries no scene opacity (``VisualizerPresentation.qml``:
    the chrome fades in its own layers) and the route folds it here (``NativeVisualizerRoute``). Allocates only while
    the scene is mid-fade.
    """
    if scene_opacity >= 1.0:
        return snapshot
    presentation = snapshot.presentation
    return replace(snapshot, presentation=replace(
        presentation, content_fade=max(0.0, presentation.content_fade * scene_opacity)))


@dataclass(frozen=True, slots=True)
class QuickVisualizerRenderFrame:
    snapshot: VisualizerRenderSnapshot
    viewport: tuple[int, int, int, int]
    logical_size: tuple[float, float]
    matrix_values: tuple[float, ...]
    quad_vao: int
    # Scene3D's logical render frame only: its existing final composite restores the physical viewport.
    scene_output_rotation: int = 0
    scene_output_viewport: tuple[int, int, int, int] | None = None

    def __post_init__(self) -> None:
        if len(self.viewport) != 4 or min(self.viewport[2:]) <= 0:
            raise ValueError("visualizer render viewport must have positive dimensions")
        if len(self.matrix_values) != 16:
            raise ValueError("visualizer render matrix must contain 16 values")
        if min(self.logical_size) <= 0.0:
            raise ValueError("visualizer render item must have positive dimensions")
        if self.quad_vao <= 0:
            raise ValueError("visualizer render frame requires a live quad")

    @property
    def content_rotation_quarters(self) -> int:
        return int(self.snapshot.presentation.content_rotation_quarters)

    @property
    def oriented_logical_size(self) -> tuple[float, float]:
        if self.content_rotation_quarters & 1:
            return (self.logical_size[1], self.logical_size[0])
        return self.logical_size

    @property
    def logical_content_rect(self) -> tuple[float, float, float, float]:
        presentation = self.snapshot.presentation
        outer_x, outer_y, _outer_width, _outer_height = presentation.outer_rect
        content_x, content_y, content_width, content_height = presentation.content_rect
        physical_rect = (
            content_x - outer_x,
            content_y - outer_y,
            content_width,
            content_height,
        )
        if self.content_rotation_quarters == 0:
            return physical_rect
        return logical_rect_from_physical_rect(
            physical_rect,
            physical_size=self.logical_size,
            content_rotation_quarters=self.content_rotation_quarters,
        )


__all__ = [
    "QuickVisualizerRenderFrame",
    "scene_faded_snapshot",
    "snapshot_has_current_reactive_source",
    "snapshot_is_render_admissible",
]
