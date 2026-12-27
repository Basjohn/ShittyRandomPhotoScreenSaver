"""Per-display QML and scene-item ownership for the Qt Quick presenter."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from types import SimpleNamespace
from typing import Any
import math
import time
import weakref
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRectF, QUrl, Signal, Qt, SIGNAL
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlComponent, QQmlContext, QQmlEngine
from PySide6.QtQuick import QQuickItem

from core.performance.frame_trace import FrameTraceEvent, current_frame_trace
from core.logging.logger import get_logger, is_perf_metrics_enabled
from core.settings.surface_borders import borderless_corner_radius
from core.settings.visualizer_mode_registry import VisualizerShellPolicy
from core.threading.manager import ThreadManager
from rendering.custom_layout_session import (
    CustomLayoutSession,
    CustomLayoutSessionItem,
)
from widgets.spotify_visualizer.render_bridge import (
    VisualizerRenderIdentity,
    VisualizerSnapshotBridge,
)
from widgets.spotify_visualizer.render_state import ResolvedVisualizerPresentation, VisualizerRenderSnapshot
from widgets.spotify_visualizer.presentation_geometry import (
    card_is_the_display,
    resize_visualizer_presentation,
    resolve_card_drawn_rect,
    snap_to_device_pixels,
)

from .bootstrap import quick_qml_root
from .auxiliary import QuickAuxiliaryState
from .context_menu import (
    QuickContextMenuModel,
    QuickContextMenuPaletteStyle,
    QuickContextMenuShadowStyle,
)
from .custom_layout_overlay import (
    ChildContentExtentClearHandler,
    CloseItemHandler,
    ChildContentExtentHandler,
    ChildGestureCancelHandler,
    ChildMoveBeginHandler,
    ChildMoveUpdateHandler,
    ChildAlignmentFlipHandler,
    ChildSemanticAnchorHandler,
    ChildResizeBeginHandler,
    ChildResizePreviewHandler,
    ChildResizeUpdateHandler,
    ContentRotationHandler,
    CustomLayoutOverlayModel,
    DisplayTransferCapability,
    DisplayTransferHandler,
    GeometryResolver,
    MoveFinishedHandler,
    ResizeBeginHandler,
    ResizeUpdateHandler,
    ResizeWheelHandler,
    SizeResetHandler,
    RetainedCustomLayoutOverlay,
    guide_property_matches,
)
from .fullscreen_overlay_edit import CARD_EDIT_ID as FULLSCREEN_CARD_EDIT_ID
from .image_state import PresentationImage
from .media_artwork import MediaArtworkImageProvider
from .render import BackgroundRenderItem
from .state import QuickInputState, QuickSceneReadiness
from .surface_backdrop_owner import SurfaceBackdropOwner, backdrop_available
from .transitions.state import TransitionRun
from .visualizer.item import VisualizerRenderItem
from .widgets.host import OrdinaryWidgetPresentationHost, OverlayWidgetGeometry, _qobject_is_alive
from .widgets.registry import (
    ORDINARY_WIDGET_FAMILY_COMPONENTS,
    ordinary_widget_family_component,
)
from .window import QuickDisplayWindow
from core.authored_clock import authored_now


logger = get_logger(__name__)

def _scene_device_pixel_ratio(window: object) -> float:
    """Device pixels per logical pixel of the scene as rendered (the render target's, when it has one)."""

    getter = getattr(window, "effectiveDevicePixelRatio", None) or getattr(window, "devicePixelRatio", None)
    try:
        ratio = float(getter()) if callable(getter) else 1.0
    except (TypeError, ValueError, RuntimeError):
        ratio = 1.0
    return ratio if math.isfinite(ratio) and ratio > 0.0 else 1.0


def _projected_pixel_shift(state: QuickAuxiliaryState | None, window: Any, suspended: bool) -> tuple[float, float]:
    """The shift the cards are drawn at: the admitted auxiliary state's on whole device pixels (1C.4: a card drawn on
    the device-pixel grid stays on it), or none while Edit's chrome suspends it."""

    if state is None or suspended:
        return 0.0, 0.0
    shift_dpr = _scene_device_pixel_ratio(window)
    return (snap_to_device_pixels(float(state.pixel_shift_x), shift_dpr),
            snap_to_device_pixels(float(state.pixel_shift_y), shift_dpr))



def _custom_visualizer_relative_scale(
    *,
    baseline: ResolvedVisualizerPresentation,
    viewport_extent: tuple[float, float],
    working_width: float,
    working_height: float,
    freeform_3d: bool = False,
) -> float:
    """Resolve one CUSTOM working rectangle against its logical extent.

    The edit-session rectangle is the temporary geometry authority.  A normal
    visualizer publication may refresh ``baseline`` from committed geometry
    during that session, so using its scale directly would restore the old
    dimensions while retaining the newly dragged origin.  The two axes must
    still encode one uniform scale: an inconsistency is a geometry-owner bug,
    never a reason to silently choose one axis or distort the visualizer.
    """

    extent_width, extent_height = (float(value) for value in viewport_extent)
    width, height = float(working_width), float(working_height)
    if min(extent_width, extent_height, width, height) <= 0.0:
        raise ValueError("CUSTOM visualizer geometry must be positive")
    if freeform_3d:
        # Frameless 3D intentionally permits an outer stage aspect independent
        # of the authored render world (e.g. a shallow Shockwave viewport). One
        # uniform mesh scale survives, while the stage's two extents are direct
        # session authority. Never reject a legitimate independent aspect.
        return (width / extent_width) / float(baseline.uniform_visual_scale)
    horizontal_interval = (
        max(0.0, (width - 0.5) / extent_width),
        (width + 0.5) / extent_width,
    )
    vertical_interval = (
        max(0.0, (height - 0.5) / extent_height),
        (height + 0.5) / extent_height,
    )
    lower = max(horizontal_interval[0], vertical_interval[0])
    upper = min(horizontal_interval[1], vertical_interval[1])
    # Width and height are independently rounded into the session QRect.  A
    # tall/narrow extent can therefore legitimately differ by more than one
    # physical pixel when projected from the other axis.  The two closed scale
    # intervals encode the exact allowable rounding envelope; only disjoint
    # intervals prove a second geometry authority or anisotropic distortion.
    if lower > upper:
        logger.error(
            "[CUSTOM_LAYOUT] Incoherent visualizer working geometry "
            "rect=%sx%s extent=%sx%s horizontal_interval=%s vertical_interval=%s",
            width,
            height,
            extent_width,
            extent_height,
            horizontal_interval,
            vertical_interval,
        )
        raise RuntimeError("CUSTOM visualizer working geometry is not uniformly scaled")
    return ((lower + upper) * 0.5) / float(baseline.uniform_visual_scale)


@dataclass(frozen=True, slots=True)
class VisualizerSceneTransfer:
    """Detached logical/render admission used for one-window-at-a-time handoff."""

    bridge: VisualizerSnapshotBridge
    identity: VisualizerRenderIdentity
    presentation: ResolvedVisualizerPresentation
    active: bool
    double_click_admission: Any | None
    middle_click_admission: Any | None
    volume_wheel_handler: Any | None
    # The activation's held history, moved out of the source's native route (Mirror Faces', Mirror Cubes'): a move
    # keeps it (7 Dec, the operator); None when there is none.
    held_history: Any | None = None


class QuickSceneFactory(QObject):
    """One display generation's QML engine and compiled-component cache, with no display-runtime refs.

    ``DisplayManager`` builds one per display generation (a Settings round trip or a topology change builds the next),
    not one per process. Its ``QQmlComponent``s are the engine's children and end with it, on the GUI thread: a component
    made with ``QQmlComponent(engine, url)`` alone has no QObject parent, and Python's collector destroyed it on whichever
    thread it ran (R-318)."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._qml_root = quick_qml_root()
        self._qml_url = QUrl.fromLocalFile(
            str(self._qml_root / "DisplayScene.qml")
        )
        self._engine = QQmlEngine(self)
        from ui.theme_semantics import widget_theme_is_light
        from ui.theme_typography import WidgetThemeTypography
        from ui.widget_theme_active import get_active_widget_theme
        self._theme_typography = WidgetThemeTypography(widget_theme_is_light(get_active_widget_theme()), self)
        self._engine.rootContext().setContextProperty("widgetThemeTypography", self._theme_typography)
        self._engine.addImportPath(str(self._qml_root))
        self._media_artwork_provider = MediaArtworkImageProvider()
        self._engine.addImageProvider(
            self._media_artwork_provider.provider_id,
            self._media_artwork_provider,
        )
        self._component = QQmlComponent(self._engine, self._qml_url, self._engine)
        if self._component.status() != QQmlComponent.Status.Ready:
            raise RuntimeError(self._component_error("DisplayScene.qml failed to load"))
        # Shared retained ordinary-widget presentation primitive. Compiled once
        # as this generation's QML compile state; instances are created per display
        # context and are never retained on the factory.
        self._overlay_widget_url = QUrl.fromLocalFile(
            str(self._qml_root / "OverlayWidget.qml")
        )
        self._overlay_widget_component = QQmlComponent(
            self._engine, self._overlay_widget_url, self._engine
        )
        if self._overlay_widget_component.status() != QQmlComponent.Status.Ready:
            raise RuntimeError(
                self._component_error(
                    "OverlayWidget.qml failed to load",
                    self._overlay_widget_component,
                )
            )
        self._overlay_card_shadow_url = QUrl.fromLocalFile(
            str(self._qml_root / "OverlayCardShadow.qml")
        )
        self._overlay_card_shadow_component = QQmlComponent(
            self._engine, self._overlay_card_shadow_url, self._engine
        )
        if self._overlay_card_shadow_component.status() != QQmlComponent.Status.Ready:
            raise RuntimeError(
                self._component_error(
                    "OverlayCardShadow.qml failed to load",
                    self._overlay_card_shadow_component,
                )
            )
        self._ordinary_widget_family_components: dict[str, QQmlComponent] = {}
        for descriptor in ORDINARY_WIDGET_FAMILY_COMPONENTS:
            component = QQmlComponent(
                self._engine,
                QUrl.fromLocalFile(
                    str(self._qml_root / descriptor.qml_filename)
                ),
                self._engine,
            )
            if component.status() != QQmlComponent.Status.Ready:
                raise RuntimeError(
                    self._component_error(
                        f"{descriptor.qml_filename} failed to load",
                        component,
                    )
                )
            self._ordinary_widget_family_components[descriptor.family_id] = component

    @property
    def qml_root(self) -> Path:
        return self._qml_root

    @property
    def qml_url(self) -> QUrl:
        return QUrl(self._qml_url)

    def apply_widget_theme_typography(self) -> None:
        """Update the shared text input once at the display owner's theme commit edge."""
        from ui.theme_semantics import widget_theme_is_light
        from ui.widget_theme_active import get_active_widget_theme

        self._theme_typography.set_light(widget_theme_is_light(get_active_widget_theme()))

    @property
    def is_ready(self) -> bool:
        return self._component.status() == QQmlComponent.Status.Ready

    @property
    def media_artwork_provider(self) -> MediaArtworkImageProvider:
        return self._media_artwork_provider

    def build_over_frames_with(self, window: QuickDisplayWindow) -> None:
        """Let QML that asks for it (``Loader.asynchronous``) be built a few milliseconds a frame: without a window's
        incubation controller Qt builds it all at once, on the GUI thread. The first live window's serves every
        display; Qt clears it when that window goes, so nothing is retained here."""
        if self._engine.incubationController() is None:
            self._engine.setIncubationController(window.incubationController())

    def create_display_root(
        self,
        *,
        owner: QObject,
        screen_index: int,
        runtime_generation: int | None,
    ) -> tuple[QQmlContext, QQuickItem]:
        """Create one context/root without retaining either on the factory."""

        if not self.is_ready:
            raise RuntimeError(self._component_error("DisplayScene.qml is not ready"))
        context = QQmlContext(self._engine.rootContext(), owner)
        root = self._component.createWithInitialProperties(
            {
                "screenIndex": int(screen_index),
                "runtimeGeneration": runtime_generation,
            },
            context,
        )
        if not isinstance(root, QQuickItem):
            context.deleteLater()
            raise RuntimeError(
                self._component_error("DisplayScene.qml did not create a QQuickItem")
            )
        QQmlEngine.setObjectOwnership(
            root,
            QQmlEngine.ObjectOwnership.CppOwnership,
        )
        return context, root

    def create_overlay_widget(
        self,
        initial_properties: dict[str, object],
        context: QQmlContext,
    ) -> QQuickItem:
        """Create one retained overlay-widget root without retaining it here."""

        component = self._overlay_widget_component
        if component.status() != QQmlComponent.Status.Ready:
            raise RuntimeError(
                self._component_error("OverlayWidget.qml is not ready", component)
            )
        item = component.createWithInitialProperties(
            dict(initial_properties), context
        )
        if not isinstance(item, QQuickItem):
            raise RuntimeError(
                self._component_error(
                    "OverlayWidget.qml did not create a QQuickItem", component
                )
            )
        QQmlEngine.setObjectOwnership(
            item,
            QQmlEngine.ObjectOwnership.CppOwnership,
        )
        return item

    def create_overlay_card_shadow(
        self,
        initial_properties: dict[str, object],
        context: QQmlContext,
    ) -> QQuickItem:
        """Create one retained display-level ordinary-card shadow underlay."""

        component = self._overlay_card_shadow_component
        if component.status() != QQmlComponent.Status.Ready:
            raise RuntimeError(
                self._component_error(
                    "OverlayCardShadow.qml is not ready", component
                )
            )
        item = component.createWithInitialProperties(
            dict(initial_properties), context
        )
        if not isinstance(item, QQuickItem):
            raise RuntimeError(
                self._component_error(
                    "OverlayCardShadow.qml did not create a QQuickItem", component
                )
            )
        QQmlEngine.setObjectOwnership(
            item,
            QQmlEngine.ObjectOwnership.CppOwnership,
        )
        return item

    @staticmethod
    def ordinary_widget_glyph_capabilities(identity: str) -> tuple[bool, bool, bool] | None:
        """Resolve registry capabilities before handing presentation facts to the host."""
        from rendering.widget_descriptors import get_widget_runtime_descriptor
        descriptor = get_widget_runtime_descriptor(identity)
        if descriptor is None:
            return None
        return (bool(descriptor.supports_layout_edit_mode),
                bool(descriptor.requires_size_reset_affordance), False)

    def create_ordinary_widget_family(
        self,
        family_id: str,
        initial_properties: Mapping[str, object],
        context: QQmlContext,
    ) -> QQuickItem:
        """Create one statically registered retained family component."""

        descriptor = ordinary_widget_family_component(family_id)
        component = self._ordinary_widget_family_components.get(
            descriptor.family_id
        )
        if component is None or component.status() != QQmlComponent.Status.Ready:
            raise RuntimeError(
                f"ordinary-widget family component is unavailable: {family_id!r}"
            )
        item = component.createWithInitialProperties(
            dict(initial_properties), context
        )
        if not isinstance(item, QQuickItem):
            raise RuntimeError(
                self._component_error(
                    f"{descriptor.qml_filename} did not create a QQuickItem",
                    component,
                )
            )
        QQmlEngine.setObjectOwnership(
            item,
            QQmlEngine.ObjectOwnership.CppOwnership,
        )
        return item

    def _component_error(
        self, prefix: str, component: QQmlComponent | None = None
    ) -> str:
        target = component if component is not None else self._component
        details = "; ".join(error.toString() for error in target.errors())
        return f"{prefix}: {details or 'unknown QML component error'}"


#: ``--perf`` only: the process's one GPU reader, its last reading, and whether a worker reads. It goes with the process.
_PERF_GPU = SimpleNamespace(reader=None, reading=None, busy=False)


def _read_perf_gpu() -> None:
    from core.gpu_load import GpuLoadReader

    try:
        if _PERF_GPU.reader is None:
            _PERF_GPU.reader = GpuLoadReader()
        _PERF_GPU.reading = _PERF_GPU.reader.read()
    finally:
        _PERF_GPU.busy = False


def _perf_gpu_text(mode_ms: float | None, reading: Any) -> str:
    """The performance text's GPU line: the ms are the mode's alone, the rest is the whole card's and says so. What is
    not known is left out."""
    parts = [] if mode_ms is None else [f"gpu {mode_ms:.2f}ms/frame"]
    if reading is not None:
        watts = "" if reading.power_w is None else f" {reading.power_w:.0f}W"
        parts.append(f"all programs {reading.load_pct:.0f}% {reading.clock_mhz}MHz{watts}")
    return " | ".join(parts)


class QuickSceneController(QObject):
    """The sole creator/retirement owner for one display's runtime Quick items."""

    readiness_changed = Signal(object)
    #: A waiting transition run's first frame was drawn: (the run, the clock's nanoseconds that frame was given at).
    transition_first_frame = Signal(object, object)
    paused_resume_clicked = Signal()      # the PAUSED box was clicked while a click resumes
    overlay_control_clicked = Signal(str)  # an overlay control glyph was clicked (its id, rendering.quick.overlay_controls)
    jedi_mode_requested = Signal(str, str)
    hover_edit_glyph_requested = Signal(str, str)
    #: The pointer entered (True) or left (False) a hover transfer arrow ("transfer_left" / "transfer_right", 1C.2).
    visualizer_transfer_hover_changed = Signal(str, bool)
    visualizer_camera_reset_requested = Signal()
    # Expanded Visualizer glyph (plan 01 M2): True = expand to the display, False = collapse.
    visualizer_expand_requested = Signal(bool)
    #: A side glyph (plan 1B.12, relative form): full display on the display to the left (-1) or right (+1) of this
    #: one. The display manager resolves the side to a display at the press (``core.display_neighbours``).
    visualizer_expand_to_side_requested = Signal(int)
    visualizer_preset_step_requested = Signal(int)
    # Expanded Visualizer overlays (plan 01 §G, M3b): a Media Controls press ("previous", "play" or "next").
    visualizer_overlay_transport_requested = Signal(str)
    # The full-display Now Playing's seek bar (plan 1B.7g): a fraction of the track, for the Media card's seek owner.
    visualizer_overlay_seek_requested = Signal(float)
    custom_layout_save_requested = Signal()
    # Semantic Edit-only routes.  The native input block remains intact while
    # the retained overlay forwards these to DisplayManager's existing orbit
    # resolver and persistence boundary.
    custom_layout_visualizer_orbit_requested = Signal(float, float)
    custom_layout_visualizer_orbit_finished = Signal()
    custom_layout_selection_changed = Signal()
    custom_layout_visualizer_geometry_changed = Signal()

    def __init__(
        self,
        *,
        window: QuickDisplayWindow,
        factory: QuickSceneFactory,
    ) -> None:
        super().__init__(window)
        self._window = window
        self._factory = factory
        self._context: QQmlContext | None = None
        self._scene_root: QQuickItem | None = None
        self._background_item: BackgroundRenderItem | None = None
        self._ordinary_widget_host: OrdinaryWidgetPresentationHost | None = None
        # The pause owner's paused state on this display's widget work (``set_ordinary_widgets_held``); kept here so a
        # host created after the edge starts paused.
        self._ordinary_widgets_held = False
        # Edit refused (paused, or the displays off): the hover Edit glyphs fade out (``set_hover_edit_held``).
        self._hover_edit_held = False
        self._custom_layout_overlay: RetainedCustomLayoutOverlay | None = None
        self._custom_layout_guide_underlay: QQuickItem | None = None
        self._custom_layout_session: CustomLayoutSession | None = None
        self._custom_layout_display_identity = ""
        self._custom_layout_display_origin = QPoint()
        self._custom_layout_visualizer_baseline: ResolvedVisualizerPresentation | None = None
        self._custom_layout_edit_geometry_key: tuple[object, ...] | None = None
        # Fullscreen Edit (Expanded Visualizer M3c): the bound session edits this display's full-display overlays,
        # never the expanded Visualizer card (no CUSTOM authority over it; it is never hidden), and the overlays
        # report their geometry to the listener while it is bound.
        self._custom_layout_fullscreen = False
        self._overlay_edit_geometry_listener: Callable[[], None] | None = None
        # Edit's chrome suspends pixel shift on this display (1C.4): its overlay lies outside ``pixelShiftLayer``, so
        # the cards sit unshifted where Edit frames, snaps and saves them; the last admitted auxiliary state returns
        # the shift when Edit ends.
        self._pixel_shift_suspended = False
        # The display's auxiliary owner holds its walk at the origin while Edit suspends the shift, so Edit's end
        # leaves the cards where Edit showed them (bound by the runtime; ``set_pixel_shift_hold_target``). Held weakly:
        # the link keeps no owner alive and needs no teardown step.
        self._pixel_shift_hold_target: weakref.ReferenceType | None = None
        self._auxiliary_state: QuickAuxiliaryState | None = None
        # Set only when the C++ DisplayScene root dies while this generation is
        # still admitting work. Normal terminal retirement closes admission first.
        self._unexpected_scene_root_loss = False
        # Optional presentation-neutral sink for the retained CUSTOM viewport
        # extent. The destination orchestration binds the visualizer logical
        # runtime's viewport-config setter here so a live edge drag reaches the
        # next authored logical step. Plain typed floats only; no scene/render
        # object crosses it.
        self._visualizer_viewport_config_sink: (
            Callable[[tuple[float, float] | None, object], None] | None
        ) = None
        # The drawn card's framed view (``core.framed_view``, N0.4), resolved at each geometry edge of the record the
        # Visualizer item draws, and its sink (bound with the viewport config sink: the runtime controller's
        # ``set_framed_view``). Plain floats only cross it.
        self._visualizer_framed_view_sink: Callable[[object], None] | None = None
        self._visualizer_framed_view_key: tuple | None = None
        self._visualizer_framed_view: object = None
        self._visualizer_motion_span_sink: Callable[[float | None], None] | None = None
        self._visualizer_motion_span_px: float | None = None
        self._visualizer_loader: QQuickItem | None = None
        self._visualizer_root: QQuickItem | None = None
        self._visualizer_startup_reveal_opacity = 1.0
        self._visualizer_camera_reset_available = False
        self._visualizer_studio_glyph_available = False
        self._visualizer_content_rotate_glyph_available = False
        self._visualizer_display_transfer_available = (False, False)
        self._visualizer_expand_glyph = (False, False)
        self._visualizer_expand_sides = (False, False)
        # The full-display overlays (M3b), retained for a lazily created root: whether the display-wide card is drawn
        # (the owner's edge), their resolved options, the active preset's name and announcement serial, and the
        # Media card's model for Now Playing (never a second Media query).
        self._visualizer_overlays_drawn = False
        self._visualizer_overlay_config: dict[str, object] = {}
        self._visualizer_overlay_preset: tuple[str, int] = ("", 0)
        self._visualizer_overlay_media_model: QObject | None = None
        # System Stats' rows: the card's own model, and the model that was told its rows are on screen.
        self._visualizer_overlay_stats_model: QObject | None = None
        self._visualizer_overlay_stats_reading: QObject | None = None
        self._visualizer_overlay_editing = False
        self._visualizer_quiet = False
        self._visualizer_control_hints_available = False
        # Plan 1D.12 C: the modes whose control hint has played this saver session (DisplayManager hands every
        # display the session's one set) and this display's current mode.
        self._visualizer_control_hint_mode = ""
        self._visualizer_control_hint_shown_modes: set[str] = set()
        self._visualizer_content_host: QQuickItem | None = None
        self._visualizer_item: VisualizerRenderItem | None = None
        self._presentation_image_listener: Callable[[], None] | None = None
        # While this display's transition frame driver runs, each Visualizer frame request is
        # counted into DisplayScene.qml so the transition rides those frames (see its gate).
        self._transition_frames_active = False
        self._transition_visualizer_frames = 0
        # The photograph a running transition is bringing in, and its duration (seconds), from the
        # transition's start until the scene adopts it.
        self._incoming_image: tuple[PresentationImage, float] | None = None
        self._visualizer_bridge: VisualizerSnapshotBridge | None = None
        self._visualizer_double_click_admission: Any | None = None
        self._visualizer_middle_click_admission: Any | None = None
        self._visualizer_volume_wheel_handler: Any | None = None
        # Last admitted immutable input snapshot. Ordinary families cache the same
        # value in their host; retaining it here lets a lazily created/transferred
        # Visualizer inherit current event-driven glow policy without polling.
        self._input_state: QuickInputState | None = None
        self._last_transition_run_id = 0
        # --perf HUD is deliberately passive: frameSwapped is already emitted
        # by Qt and the display pacer already owns cadence.  We only aggregate
        # counters here and update two tiny text labels twice per second.
        self._perf_hud_enabled = bool(is_perf_metrics_enabled())
        # The HUD's texts held while the visualizer presents (written at its next present request), and whether a
        # present request came since the last swap (Layer T: the HUD never begins a frame of its own).
        self._perf_hud_pending: tuple[str, str] | None = None
        self._perf_hud_visualizer_presenting = False
        self._frame_trace = current_frame_trace()
        # Explicit --frame-trace-only Qt render-cycle sequence. QQuickWindow's
        # direct scenegraph signals all execute on the render thread; keeping the
        # sequence here lets the offline reporter reconstruct native frame phases
        # without making them pretend to be visualizer logical revisions.
        self._frame_trace_render_cycle_sequence = 0
        self._frame_trace_native_baseline: tuple[Any, int] | None = None
        self._frame_trace_native_draw_cycle = 0
        self._frame_trace_native_draw_identity = None
        self._perf_pacer_state_provider: Callable[[], Mapping[str, object]] | None = None
        perf_now_ns = time.perf_counter_ns()
        self._perf_window_started_ns = perf_now_ns
        self._perf_last_swap_ns = 0
        self._perf_window_swaps = 0
        self._perf_window_dt_max_ms = 0.0
        self._perf_last_pacer_requested = 0
        self._perf_last_pacer_issued = 0
        self._perf_last_pacer_skipped = 0
        self._perf_last_native_visualizer = None     # --perf HUD only: the native route's last reading
        self._perf_last_transition_duration_ms = 0.0
        # Bounded whole-surface diagnostics for black/test-frame/focus flashes.
        # These are event-driven only: no recurring timer and no per-frame log
        # outside the few frames immediately following a meaningful surface event.
        self._surface_event_sequence = 0
        self._surface_probe_frames_remaining = 0
        self._context_menu_trace_model: QuickContextMenuModel | None = None
        # Card surface materials (Docs/Architecture/Card_Surface_Materials.md): the one
        # backdrop owner exists only while a card or the Context Menu is not Normal.
        self._surface_backdrop_owner: SurfaceBackdropOwner | None = None
        self._context_menu_surface_material = "normal"
        # The Visualizer card follows the Widget Theme baseline too (3.4); it adds demand
        # only while its presentation root exists on this display.
        self._visualizer_surface_material = "normal"
        self._visualizer_surface_opacity_adjust = 0.0
        self._visualizer_border_surface_mode = "inherit"
        self._visualizer_border_surface_opacity_adjust = 0.0
        self._readiness = QuickSceneReadiness(
            screen_index=window.screen_index,
            runtime_generation=window.runtime_generation,
        )
        context, root = factory.create_display_root(
            owner=self,
            screen_index=window.screen_index,
            runtime_generation=window.runtime_generation,
        )
        self._factory.build_over_frames_with(window)
        content = window.contentItem()
        root.setParent(content)
        root.setParentItem(content)
        self._context = context
        self._scene_root = root
        root.destroyed.connect(self._on_scene_root_destroyed)
        resume_clicked = getattr(root, "pausedResumeClicked", None)
        if resume_clicked is not None and hasattr(resume_clicked, "connect"):
            resume_clicked.connect(self.paused_resume_clicked.emit)
        control_clicked = getattr(root, "overlayControlClicked", None)
        if control_clicked is not None and hasattr(control_clicked, "connect"):
            control_clicked.connect(self.overlay_control_clicked.emit)
        if self._input_state is not None:              # an input state admitted before the root was bound
            self._apply_paused_input_state(self._input_state)
        self._visualizer_loader = root.findChild(
            QQuickItem,
            "visualizerPresentationLoader",
        )
        if self._visualizer_loader is None:
            raise RuntimeError("DisplayScene.qml has no visualizer presentation loader")
        ordinary_widget_host_item = root.findChild(
            QQuickItem,
            "ordinaryWidgetHost",
        )
        if ordinary_widget_host_item is None:
            raise RuntimeError("DisplayScene.qml has no ordinary widget host")
        # The ordinary card shadows go in their lane inside the shadow host (after the Visualizer card's shadow),
        # which the Expanded Visualizer cover fades with the cards (``set_ordinary_widgets_covered``).
        ordinary_widget_shadow_host_item = root.findChild(
            QQuickItem,
            "ordinaryWidgetShadowLane",
        )
        if ordinary_widget_shadow_host_item is None:
            raise RuntimeError("DisplayScene.qml has no ordinary widget shadow lane")
        osd_foreground_host_item = root.findChild(
            QQuickItem, "systemAudioOSDForegroundHost",
        )
        osd_shadow_host_item = root.findChild(
            QQuickItem, "systemAudioOSDShadowHost",
        )
        if osd_foreground_host_item is None or osd_shadow_host_item is None:
            raise RuntimeError("DisplayScene.qml has no foreground OSD paint hosts")
        self._ordinary_widget_host = OrdinaryWidgetPresentationHost(
            host_item=ordinary_widget_host_item,
            shadow_host_item=ordinary_widget_shadow_host_item,
            foreground_host_item=osd_foreground_host_item,
            foreground_shadow_host_item=osd_shadow_host_item,
            context=context,
            create_overlay_item=factory.create_overlay_widget,
            create_shadow_item=factory.create_overlay_card_shadow,
            create_family_item=factory.create_ordinary_widget_family,
            jedi_event_handler=self._publish_jedi_mode_event,
            hover_edit_glyph_handler=self._publish_hover_edit_glyph,
            glyph_capabilities=factory.ordinary_widget_glyph_capabilities,
        )
        self._ordinary_widget_host.set_surface_demand_listener(self._on_surface_demand_changed)
        if self._ordinary_widgets_held:
            self._ordinary_widget_host.set_ordinary_widgets_held(True)
        if self._hover_edit_held:
            self._ordinary_widget_host.set_hover_edit_held(True)
        window.bind_semantic_double_click_hit_test(
            self._semantic_double_click_hit_test
        )
        window.bind_semantic_middle_click_hit_test(
            self._semantic_middle_click_hit_test
        )
        window.bind_taken_input_shield(self._drop_input_at_hand)
        window.bind_plain_orbit_target(self._plain_orbit_target_at,
                                       grabber_blocks=self._plain_orbit_grabber_blocks)
        custom_layout_overlay_item = root.findChild(
            QQuickItem,
            "customLayoutOverlay",
        )
        if custom_layout_overlay_item is None:
            raise RuntimeError("DisplayScene.qml has no CUSTOM layout overlay")
        self._custom_layout_overlay = RetainedCustomLayoutOverlay(
            custom_layout_overlay_item
        )
        custom_layout_guide_underlay = root.findChild(
            QQuickItem,
            "customLayoutGuideUnderlay",
        )
        if custom_layout_guide_underlay is None:
            raise RuntimeError("DisplayScene.qml has no CUSTOM layout guide underlay")
        self._custom_layout_guide_underlay = custom_layout_guide_underlay
        self._background_item = BackgroundRenderItem(
            root,
            screen_index=self._window.screen_index,
        )
        self._background_item.transition_first_frame.connect(self.transition_first_frame)
        self._background_item.setObjectName("backgroundRenderItem")
        self._background_item.setZ(0.0)
        if not root.setProperty("transitionRenderItem", self._background_item):
            raise RuntimeError("DisplayScene.qml rejected transition render-item binding")

        content.widthChanged.connect(self._sync_root_width)
        content.heightChanged.connect(self._sync_root_height)
        scene_rect_changed = getattr(window, "scene_rect_changed", None)
        if scene_rect_changed is not None:
            scene_rect_changed.connect(self._sync_root_geometry)
        root.widthChanged.connect(self._sync_background_width)
        root.heightChanged.connect(self._sync_background_height)
        window.activeChanged.connect(self._on_window_active_changed)
        window.visibleChanged.connect(self._on_window_visible_changed)
        window.sceneGraphInitialized.connect(
            self._on_scene_graph_initialized,
            Qt.ConnectionType.QueuedConnection,
        )
        # --frame-trace needs the actual scene-graph swap boundary, not a GUI
        # queue timestamp that may arrive after later draws. The direct hook is
        # diagnostics-only and records fixed integers; product-side readiness and
        # PERF work remain on the ordinary queued GUI handler below.
        if self._frame_trace is not None:
            window.beforeFrameBegin.connect(
                self._trace_before_frame_begin,
                Qt.ConnectionType.DirectConnection,
            )
            window.beforeSynchronizing.connect(
                self._trace_before_synchronizing,
                Qt.ConnectionType.DirectConnection,
            )
            window.afterSynchronizing.connect(
                self._trace_after_synchronizing,
                Qt.ConnectionType.DirectConnection,
            )
            window.beforeRendering.connect(
                self._trace_before_rendering,
                Qt.ConnectionType.DirectConnection,
            )
            window.beforeRenderPassRecording.connect(
                self._trace_before_render_pass_recording,
                Qt.ConnectionType.DirectConnection,
            )
            window.afterRenderPassRecording.connect(
                self._trace_after_render_pass_recording,
                Qt.ConnectionType.DirectConnection,
            )
            window.afterRendering.connect(
                self._trace_after_rendering,
                Qt.ConnectionType.DirectConnection,
            )
            window.frameSwapped.connect(
                self._trace_frame_swapped,
                Qt.ConnectionType.DirectConnection,
            )
        window.frameSwapped.connect(
            self._on_frame_swapped,
            Qt.ConnectionType.QueuedConnection,
        )
        window.sceneGraphInvalidated.connect(
            self._on_scene_graph_invalidated,
            Qt.ConnectionType.QueuedConnection,
        )

        self._sync_root_width()
        self._sync_root_height()
        root.setProperty("perfHudEnabled", self._perf_hud_enabled)
        self._publish_readiness(qml_root_created=True)

    def _on_scene_root_destroyed(self, *_args: object) -> None:
        """Record unexpected DisplayScene destruction without owning recovery cadence."""

        if self._readiness.admission_open and not self._readiness.qml_objects_retired:
            self._unexpected_scene_root_loss = True
            logger.critical(
                "[QUICK_LIFECYCLE] DisplayScene root died while admission remained open "
                "screen=%s generation=%s",
                self._window.screen_index,
                self._readiness.runtime_generation,
            )
        # Never retain an invalid Shiboken wrapper merely for diagnostics. Child
        # references are independently guarded/pruned by their lifecycle owners.
        self._scene_root = None

    @property
    def scene_root(self) -> QQuickItem:
        root = self._scene_root
        if root is None:
            raise RuntimeError("display QML root has retired")
        return root

    @property
    def background_item(self) -> BackgroundRenderItem:
        item = self._background_item
        if item is None:
            raise RuntimeError("display background item has retired")
        return item

    @property
    def ordinary_widget_host(self) -> OrdinaryWidgetPresentationHost:
        host = self._ordinary_widget_host
        if host is None:
            raise RuntimeError("ordinary widget host has retired")
        return host

    @property
    def custom_layout_overlay(self) -> RetainedCustomLayoutOverlay:
        overlay = self._custom_layout_overlay
        if overlay is None:
            raise RuntimeError("CUSTOM layout overlay has retired")
        return overlay

    def apply_input_state(self, input_state: QuickInputState) -> bool:
        """Admit one matching generation's primitive interaction facts."""

        if not isinstance(input_state, QuickInputState):
            raise TypeError("Quick scene input requires QuickInputState")
        if (
            not self._readiness.admission_open
            or input_state.runtime_generation != self._readiness.runtime_generation
            or input_state.screen_index != self._window.screen_index
        ):
            return False
        self._input_state = input_state
        ordinary_changed = self.ordinary_widget_host.apply_input_state(input_state)
        paused_changed = self._apply_paused_input_state(input_state)
        return self._apply_visualizer_input_state(input_state) or ordinary_changed or paused_changed

    def _apply_paused_input_state(self, input_state: QuickInputState) -> bool:
        """Whether clicks reach the scene at all, for PAUSED's click to resume: the widgets' own gate."""

        root = self._scene_root
        if root is None or not _qobject_is_alive(root):
            return False
        admitted = bool(
            input_state.admission_open
            and not input_state.exiting
            and not input_state.context_menu_active
            and (input_state.interaction_mode_enabled or input_state.ctrl_held)
        )
        if root.property("pausedInputAdmitted") == admitted:
            return False
        root.setProperty("pausedInputAdmitted", admitted)
        return True

    def _apply_visualizer_input_state(self, input_state: QuickInputState) -> bool:
        """Project one cached input snapshot onto the optional retained Visualizer."""

        root = self._visualizer_root
        if root is None:
            return False
        admitted = bool(
            input_state.admission_open
            and not input_state.exiting
            and not input_state.context_menu_active
            and (input_state.interaction_mode_enabled or input_state.ctrl_held)
        )
        values = {
            "widgetGlowOnHover": bool(input_state.widget_glow_on_hover),
            "alwaysShowGlyphs": bool(input_state.always_show_glyphs),
            "show3DControlHints": bool(input_state.show_3d_control_hints),
            "widgetGlowOnClick": bool(input_state.widget_glow_on_click),
            "widgetGlowIntensity": float(input_state.widget_glow_intensity),
            "widgetGlowDistance": float(input_state.widget_glow_distance),
            "widgetGlowColor": QColor(*input_state.widget_glow_color),
            "widgetGlowJediMode": bool(input_state.widget_glow_jedi_mode),
            "widgetGlowAdmitted": admitted,
        }
        changed = False
        for name, value in values.items():
            if root.property(name) == value:
                continue
            root.setProperty(name, value)
            changed = True
        if (
            not admitted
            or not input_state.widget_glow_on_click
            or not bool(root.property("cardShellEnabled"))
        ) and bool(root.property("widgetGlowClicked")):
            root.setProperty("widgetGlowClicked", False)
            changed = True
        return changed

    def apply_auxiliary_state(self, state: QuickAuxiliaryState) -> bool:
        """Project matching display-local auxiliary facts into the scene root."""

        if not isinstance(state, QuickAuxiliaryState):
            raise TypeError("Quick scene auxiliary state requires QuickAuxiliaryState")
        root = self._scene_root
        if (
            root is None
            or not self._readiness.admission_open
            or state.runtime_generation != self._readiness.runtime_generation
            or state.screen_index != self._window.screen_index
        ):
            return False
        # Do not notify the retained scene about unrelated auxiliary state
        # edges (including the native cursor). Read actual root properties,
        # not a parallel cache that could survive a scene reconstruction.
        # Pixel shift moves the cards by whole device pixels (1C.4): a card drawn on the device-pixel grid stays on it,
        # so its frame never gains a blended edge pixel. The shift is a few logical pixels; at 125 % and 150 % each
        # step lands within half a device pixel of the logical one.
        self._auxiliary_state = state
        shift_x, shift_y = _projected_pixel_shift(state, self._window, getattr(self, "_pixel_shift_suspended", False))
        backdrop_changed = False
        for name, value in (
            ("dimmingEnabled", state.dimming_enabled),
            ("dimmingOpacity", state.dimming_opacity),
            ("pixelShiftX", shift_x),
            ("pixelShiftY", shift_y),
        ):
            if root.property(name) != value:
                root.setProperty(name, value)
                # Dimming lies beneath the backdrop; pixel shift moves only the cards,
                # which sample the backdrop in screen space and need no refresh.
                backdrop_changed = backdrop_changed or name.startswith("dimming")
        owner = getattr(self, "_surface_backdrop_owner", None)
        if backdrop_changed and owner is not None:
            owner.note_background_changed()
        return True

    def set_pixel_shift_hold_target(self, target: QObject | None) -> None:
        """The display's auxiliary owner, told when Edit suspends and releases the shift (``hold_pixel_shift``). Held by
        weak reference, never a closure: a callback closing over the runtime made a cycle through this controller (the
        runtime's own Qt child) that kept retired runtimes past their destruction barrier (6 Dec)."""
        self._pixel_shift_hold_target = None if target is None else weakref.ref(target)

    def _suspend_pixel_shift(self, suspended: bool) -> None:
        """Edit's chrome opens or closes on this display (1C.4): the cards move to their unshifted place for Edit and
        to the latest admitted shift after it. The bound auxiliary owner restarts its walk from the origin and holds it
        while Edit is open, so the latest shift at Edit's end is the unshifted place itself: Save or Cancel never jumps
        the whole layout (operator, 6 Dec). Settings' Arrange never shifts; Edit edits the same unshifted layout."""

        suspended = bool(suspended)
        if suspended == self._pixel_shift_suspended:
            return
        self._pixel_shift_suspended = suspended
        root = self._scene_root
        if root is not None and _qobject_is_alive(root):
            shift = _projected_pixel_shift(self._auxiliary_state, self._window, suspended)
            for name, value in zip(("pixelShiftX", "pixelShiftY"), shift):
                if root.property(name) != value:
                    root.setProperty(name, value)
        target = self._pixel_shift_hold_target() if self._pixel_shift_hold_target is not None else None
        if target is not None and _qobject_is_alive(target):
            target.hold_pixel_shift(suspended)

    def _publish_jedi_mode_event(
        self, trigger: str, model_identity: str = "ordinary_widget"
    ) -> None:
        """Emit one finite admitted interaction edge; never a recurring owner."""

        state = self._input_state
        normalized = str(trigger or "").strip().lower()
        if (
            state is None
            or not state.admission_open
            or state.exiting
            or state.context_menu_active
            or not state.widget_glow_jedi_mode
            or normalized not in {"hover", "click"}
        ):
            return
        if normalized == "hover" and not state.widget_glow_on_hover:
            return
        if normalized == "click" and not state.widget_glow_on_click:
            return
        self.jedi_mode_requested.emit(normalized, str(model_identity or "widget"))

    def _publish_hover_edit_glyph(self, action: str, model_identity: str) -> None:
        """Admit semantic click edges only under current interaction ownership."""
        state = self._input_state
        if (
            self._custom_layout_session is not None
            or state is None
            or not state.admission_open
            or state.exiting
            or state.context_menu_active
            or not (state.interaction_mode_enabled or state.ctrl_held)
            or not state.always_show_glyphs
        ):
            return
        if action not in {"close", "restore", "rotate", "lock", "studio", "transfer_left", "transfer_right"}:
            return
        self.hover_edit_glyph_requested.emit(action, model_identity)

    def _publish_visualizer_transfer_hover(self, action: object, hovered: object) -> None:
        """A QML signal's handler (a plain method): the hover arrow's edges. A leave always passes (it releases what
        an entry prepared); an entry only under the glyph click's own admission."""
        action, hovered = str(action), bool(hovered)
        if action not in {"transfer_left", "transfer_right"}:
            return
        if hovered:
            state = self._input_state
            if (self._custom_layout_session is not None or state is None or not state.admission_open
                    or state.exiting or state.context_menu_active
                    or not (state.interaction_mode_enabled or state.ctrl_held) or not state.always_show_glyphs):
                return
        self.visualizer_transfer_hover_changed.emit(action, hovered)

    def apply_widget_glow_press(self, state: QuickInputState, scene_position: Any) -> bool:
        """Observe an admitted discrete press without participating in actions."""

        if self._custom_layout_session is not None:
            return False
        if (
            not isinstance(state, QuickInputState)
            or not self._readiness.admission_open
            or state.runtime_generation != self._readiness.runtime_generation
            or state.screen_index != self._window.screen_index
        ):
            return False
        root = self._visualizer_root
        visualizer_target = bool(
            root is not None
            and bool(root.property("cardShellEnabled"))
            and bool(root.property("widgetGlowAdmitted"))
            and bool(root.property("widgetGlowOnClick"))
            and self.visualizer_contains_scene_position(scene_position)
        )
        ordinary_target = None
        if visualizer_target:
            changed = self.ordinary_widget_host.clear_widget_glow_click_target(state)
        else:
            ordinary_target = self.ordinary_widget_host.widget_glow_click_target_at(
                state, scene_position
            )
            changed = self.ordinary_widget_host.set_widget_glow_click_target_at(
                state, scene_position
            )
        if root is not None:
            current = bool(root.property("widgetGlowClicked"))
            if current != visualizer_target:
                root.setProperty("widgetGlowClicked", visualizer_target)
                changed = True
        if state.widget_glow_jedi_mode:
            if visualizer_target:
                self._publish_jedi_mode_event("click", "visualizer")
            elif ordinary_target is not None:
                self._publish_jedi_mode_event(
                    "click", ordinary_target.model_identity or "ordinary_widget"
                )
        return changed

    def apply_admitted_pointer_press(
        self, state: QuickInputState, scene_position: Any
    ) -> bool:
        """Dismiss any widget action popup on an admitted press outside its widget.

        Runs on every admitted scene press (independent of Click-Glow), so a press
        anywhere outside an open Gmail three-dot menu closes it. No timer/poll.
        """

        if self._custom_layout_session is not None:
            return False
        if (
            not isinstance(state, QuickInputState)
            or not self._readiness.admission_open
            or state.runtime_generation != self._readiness.runtime_generation
            or state.screen_index != self._window.screen_index
        ):
            return False
        return self.ordinary_widget_host.dismiss_outside_action_popups(scene_position)

    def apply_widget_theme_typography(self) -> None:
        """Commit the active theme to existing text; preferred-size signals own geometry."""
        if self._scene_root is None or not self._readiness.admission_open:
            raise RuntimeError("the scene cannot admit Widget theme typography")
        self._factory.apply_widget_theme_typography()

    def apply_context_menu_shadow_style(
        self, style: QuickContextMenuShadowStyle
    ) -> bool:
        """Project generation-scoped global Card-shadow values into menu QML."""

        if not isinstance(style, QuickContextMenuShadowStyle):
            raise TypeError("Quick context-menu shadow requires QuickContextMenuShadowStyle")
        root = self._scene_root
        if root is None or not self._readiness.admission_open:
            return False
        # Theme re-projection is an owner edge, not permission to invalidate
        # every retained menu property. Read the actual QML destination instead
        # of storing a second style snapshot across display generations.
        for name, value in (
            ("contextMenuShadowEnabled", bool(style.enabled)),
            ("contextMenuShadowColor", QColor(*style.color)),
            ("contextMenuShadowBlur", float(style.blur)),
            ("contextMenuShadowOffsetX", float(style.offset_x)),
            ("contextMenuShadowOffsetY", float(style.offset_y)),
            ("contextMenuShadowExtendLeft", float(style.extend_left)),
            ("contextMenuShadowExtendTop", float(style.extend_top)),
            ("contextMenuShadowExtendRight", float(style.extend_right)),
            ("contextMenuShadowExtendBottom", float(style.extend_bottom)),
        ):
            if root.property(name) != value and not root.setProperty(name, value):
                raise RuntimeError(f"DisplayScene.qml rejected context-menu property {name}")
        return True

    def apply_context_menu_palette_style(
        self, style: QuickContextMenuPaletteStyle
    ) -> bool:
        """Project one generation-scoped Widget Theme menu palette into QML."""

        if not isinstance(style, QuickContextMenuPaletteStyle):
            raise TypeError(
                "Quick context-menu palette requires QuickContextMenuPaletteStyle"
            )
        root = self._scene_root
        if root is None or not self._readiness.admission_open:
            return False
        properties = {
            "contextMenuSurfaceColor": style.menu_surface,
            "contextMenuBorderColor": style.menu_border,
            "contextMenuTextColor": style.menu_text,
            "contextMenuSelectedSurfaceColor": style.menu_selected_surface,
            "contextMenuSeparatorColor": style.menu_separator,
            "contextMenuIndicatorBorderColor": style.menu_indicator_border,
            "contextMenuIndicatorFillColor": style.menu_indicator_fill,
            "contextSubmenuSurfaceColor": style.submenu_surface,
            "contextSubmenuBorderColor": style.submenu_border,
            "contextSubmenuTextColor": style.submenu_text,
            "contextSubmenuSelectedSurfaceColor": style.submenu_selected_surface,
            "contextSubmenuCheckedTextColor": style.submenu_checked_text,
            "contextSubmenuIndicatorBorderColor": style.submenu_indicator_border,
            "contextSubmenuIndicatorFillColor": style.submenu_indicator_fill,
        }
        for name, rgba in properties.items():
            color = QColor(*rgba)
            if root.property(name) != color and not root.setProperty(name, color):
                raise RuntimeError(f"DisplayScene.qml rejected context-menu property {name}")
        for name, opacity in (("contextMenuDisabledOpacity", style.menu_disabled_opacity),
                              ("contextSubmenuDisabledOpacity", style.submenu_disabled_opacity)):
            if root.property(name) != opacity and not root.setProperty(name, opacity):
                raise RuntimeError(f"DisplayScene.qml rejected context-menu property {name}")
        return True

    def apply_context_menu_surface_material(self, material: str, opacity_adjust: float = 0.0,
                                            guard: bool = True) -> bool:
        """Project the Context Menu's surface material (the Widget Theme baseline) and its legibility guard."""

        from .widgets.surface_material import normalize_surface_material

        root = self._scene_root
        if root is None or not self._readiness.admission_open:
            return False
        root.setProperty("contextMenuSurfaceOpacityAdjust", opacity_adjust)
        root.setProperty("contextMenuGuard", bool(guard))
        from core.settings.surface_opacity import adjusted_surface_density
        for authored, projected in (("contextMenuSurfaceColor", "contextMenuNormalSurfaceColor"),
                                    ("contextSubmenuSurfaceColor", "contextSubmenuNormalSurfaceColor")):
            color = QColor(root.property(authored))
            color.setAlphaF(adjusted_surface_density(color.alphaF(), opacity_adjust))
            root.setProperty(projected, color)
        resolved = normalize_surface_material(material) or "normal"
        if root.property("contextMenuSurfaceMaterial") != resolved:
            if not root.setProperty("contextMenuSurfaceMaterial", resolved):
                raise RuntimeError("DisplayScene.qml rejected context-menu surface material")
        if resolved != self._context_menu_surface_material:
            self._context_menu_surface_material = resolved
            self._on_surface_demand_changed()
        return True

    def apply_visualizer_surface_material(
        self, material: str, opacity_adjust: float = 0.0,
        border_mode: str = "inherit", border_opacity_adjust: float = 0.0,
    ) -> bool:
        """Project the Visualizer face and independently chosen frame material."""

        from .widgets.surface_material import normalize_surface_material

        if self._scene_root is None or not self._readiness.admission_open:
            return False
        resolved = normalize_surface_material(material) or "normal"
        border = normalize_surface_material(border_mode, allow_inherit=True) or "inherit"
        if (resolved == self._visualizer_surface_material
                and opacity_adjust == self._visualizer_surface_opacity_adjust
                and border == self._visualizer_border_surface_mode
                and border_opacity_adjust == self._visualizer_border_surface_opacity_adjust):
            return True
        self._visualizer_surface_material = resolved
        self._visualizer_surface_opacity_adjust = opacity_adjust
        self._visualizer_border_surface_mode = border
        self._visualizer_border_surface_opacity_adjust = border_opacity_adjust
        self._project_visualizer_surface_material()
        self._on_surface_demand_changed()
        return True

    def _project_visualizer_surface_material(self) -> None:
        from .widgets.surface_material import surface_text_color

        root = self._visualizer_root
        if root is None or not _qobject_is_alive(root):
            return
        material = self._visualizer_surface_material
        root.setProperty("cardSurfaceOpacityAdjust", self._visualizer_surface_opacity_adjust)
        root.setProperty("cardBorderSurfaceMode", self._visualizer_border_surface_mode)
        root.setProperty("cardBorderSurfaceOpacityAdjust", self._visualizer_border_surface_opacity_adjust)
        self._project_visualizer_normal_surface()
        if material != "normal":
            root.setProperty("cardSurfaceTextColor", surface_text_color())
        if root.property("cardSurfaceMaterial") != material:
            if not root.setProperty("cardSurfaceMaterial", material):
                raise RuntimeError("VisualizerPresentation.qml rejected its surface material")

    def _project_visualizer_normal_surface(self) -> None:
        from core.settings.surface_opacity import adjusted_surface_density

        root = self._visualizer_root
        if root is None or not _qobject_is_alive(root):
            return
        color = QColor(root.property("cardBackgroundColor"))
        color.setAlphaF(adjusted_surface_density(color.alphaF(), self._visualizer_surface_opacity_adjust))
        root.setProperty("cardNormalSurfaceColor", color)

    @property
    def surface_backdrop_owner(self) -> SurfaceBackdropOwner | None:
        return self._surface_backdrop_owner

    def _surface_materials_in_use(self) -> frozenset[str]:
        host = self._ordinary_widget_host
        materials = set(host.surface_materials) if host is not None and not host.is_retired else set()
        if self._context_menu_surface_material != "normal":
            materials.add(self._context_menu_surface_material)
        if self._visualizer_root is not None:
            if self._visualizer_surface_material != "normal":
                materials.add(self._visualizer_surface_material)
            # Unlike the face, the explicit border may demand the backdrop when
            # the Visualizer's own card face is Normal. No demand for a hidden or
            # zero-width border; it remains dormant in those states.
            border_mode = getattr(self, "_visualizer_border_surface_mode", "inherit")
            visualizer = self._visualizer_root
            if (border_mode not in {"normal", "inherit"}
                    and bool(visualizer.property("cardShellEnabled"))
                    and float(visualizer.property("cardBorderWidth") or 0.0) > 0.0):
                materials.add(border_mode)
        return frozenset(materials)

    def _on_surface_demand_changed(self) -> None:
        """Create the backdrop owner on the first non-Normal surface; retire it on the last."""

        materials = self._surface_materials_in_use()
        owner = self._surface_backdrop_owner
        root = self._scene_root
        if materials and (owner is None or owner.parked):
            if root is None or not _qobject_is_alive(root) or not self._readiness.admission_open:
                return
            created = owner is None
            if created and not backdrop_available(self._window):
                return                     # N5.2h: the degraded display keeps the Normal fill (fail closed)
            if created:
                owner = SurfaceBackdropOwner(root, screen_index=self._window.screen_index)
                self._surface_backdrop_owner = owner
            else:
                owner.wake()
            owner.set_materials(materials)
            background = self._background_item
            if background is not None and background.transition_run is not None:
                owner.set_transition_active(True)
            self._bind_surface_backdrop(owner.item)
            logger.info("[QUICK] Surface backdrop %s screen=%s materials=%s",
                        "created" if created else "woken", self._window.screen_index,
                        ",".join(sorted(materials)))
        elif not materials and owner is not None and not owner.parked:
            # Unbind every consumer first: their shader nodes are cleaned up at the start
            # of the sync in which the backdrop frees its GL.
            self._bind_surface_backdrop(None)
            owner.park()
            logger.info("[QUICK] Surface backdrop parked screen=%s", self._window.screen_index)
        elif owner is not None:
            owner.set_materials(materials)

    def _bind_surface_backdrop(self, item: QQuickItem | None) -> None:
        host = self._ordinary_widget_host
        if host is not None and not host.is_retired:
            host.set_surface_backdrop(item)
        root = self._scene_root
        if root is not None and _qobject_is_alive(root):
            root.setProperty("contextMenuSurfaceBackdrop", item)
        visualizer = self._visualizer_root
        if visualizer is not None and _qobject_is_alive(visualizer):
            visualizer.setProperty("cardSurfaceBackdrop", item)

    def _retire_surface_backdrop(self) -> None:
        """Scene retirement: GL went with the scene graph; the item goes with the root."""

        owner, self._surface_backdrop_owner = self._surface_backdrop_owner, None
        if owner is None:
            return
        self._bind_surface_backdrop(None)
        owner.retire()

    def bind_layout_slot_preview_model(self, model: QObject) -> bool:
        """The display's layout slot preview (``layout_slot_preview.LayoutSlotPreviewModel``), hidden until it shows."""
        root = self._scene_root
        if root is None or not self._readiness.admission_open:
            return False
        if not root.setProperty("layoutSlotPreviewModel", model):
            raise RuntimeError("DisplayScene.qml rejected the layout slot preview model")
        return True

    def apply_layout_slot_look(self, look: Mapping[str, object]) -> bool:
        """The preview's card as the widget cards are drawn (``layout_slot_preview.resolve_layout_slot_look``)."""
        root = self._scene_root
        if root is None or not self._readiness.admission_open:
            return False
        model = root.property("layoutSlotPreviewModel")
        if model is not None:
            model.set_look(look)
        return True

    def bind_context_menu_model(self, model: QuickContextMenuModel) -> bool:
        if not isinstance(model, QuickContextMenuModel):
            raise TypeError("Quick scene context menu requires QuickContextMenuModel")
        root = self._scene_root
        if (
            root is None
            or not self._readiness.admission_open
            or model.screen_index != self._window.screen_index
            or model.runtime_generation != self._readiness.runtime_generation
        ):
            return False
        # Rebinding the same generation's retained QObject must not emit a
        # redundant model-property change or provoke QML to re-evaluate its
        # entry delegates.  Observe the destination, not a shadow owner cache.
        if root.property("contextMenuModel") != model:
            if not root.setProperty("contextMenuModel", model):
                raise RuntimeError("DisplayScene.qml rejected context-menu model")
        if self._context_menu_trace_model is not model:
            previous = self._context_menu_trace_model
            if previous is not None:
                try:
                    previous.visibilityChanged.disconnect(
                        self._on_context_menu_visibility_changed
                    )
                except (RuntimeError, TypeError):
                    pass
            self._context_menu_trace_model = model
            model.visibilityChanged.connect(self._on_context_menu_visibility_changed)
        return True

    def bind_direct_custom_layout_session(
        self,
        session: CustomLayoutSession,
        *,
        display_identity: str,
        display_origin: QPoint | None = None,
    ) -> None:
        """Bind a direct Visualizer gesture's session (Alt + drag / wheel outside Edit).

        The working rectangle reaches the retained pixels exactly as in Edit (the
        same presentation authority and viewport config sink), but nothing of Edit
        shows or blocks: no overlay model, no guides, native and ordinary-widget input
        stay with their owners, so the gesture's own pointer events keep arriving.
        ``clear_custom_layout_session`` ends it like any session.
        """

        identity = str(display_identity or "").strip()
        if not identity:
            raise ValueError("display_identity must not be empty")
        self._custom_layout_display_identity = identity
        self._custom_layout_display_origin = QPoint(display_origin or QPoint())
        self._custom_layout_session = session
        if self._visualizer_root is not None:
            self._visualizer_root.setProperty("volumeWheelEnabled", False)
        self._custom_layout_visualizer_baseline = (
            None if self._visualizer_item is None else self._visualizer_item.presentation
        )
        if self._visualizer_item is not None:
            self._visualizer_item.set_custom_layout_presentation_authority(True)
        session.subscribe_changes(self._apply_custom_layout_item)
        for item in session.items():
            self._apply_custom_layout_item(item)

    def bind_custom_layout_session(
        self,
        session: CustomLayoutSession,
        *,
        display_identity: str,
        display_origin: QPoint | None = None,
        geometry_resolver: GeometryResolver | None = None,
        resize_begin_handler: ResizeBeginHandler | None = None,
        resize_update_handler: ResizeUpdateHandler | None = None,
        resize_wheel_handler: ResizeWheelHandler | None = None,
        move_finished_handler: MoveFinishedHandler | None = None,
        display_transfer_capability: DisplayTransferCapability | None = None,
        display_transfer_handler: DisplayTransferHandler | None = None,
        display_transfer_hover_handler: Callable[[CustomLayoutSessionItem, str, bool], bool] | None = None,
        size_reset_handler: SizeResetHandler | None = None,
        content_rotation_handler: ContentRotationHandler | None = None,
        child_resize_begin_handler: ChildResizeBeginHandler | None = None,
        child_resize_preview_handler: ChildResizePreviewHandler | None = None,
        child_resize_update_handler: ChildResizeUpdateHandler | None = None,
        child_move_begin_handler: ChildMoveBeginHandler | None = None,
        child_move_update_handler: ChildMoveUpdateHandler | None = None,
        child_alignment_flip_handler: ChildAlignmentFlipHandler | None = None,
        column_rail_swap_handler: Callable[[CustomLayoutSessionItem, str, str], bool] | None = None,
        child_semantic_anchor_handler: ChildSemanticAnchorHandler | None = None,
        child_gesture_cancel_handler: ChildGestureCancelHandler | None = None,
        child_content_extent_handler: ChildContentExtentHandler | None = None,
        child_content_extent_clear_handler: ChildContentExtentClearHandler | None = None,
        close_item_handler: CloseItemHandler | None = None,
    ) -> CustomLayoutOverlayModel:
        """Bind this display's retained pixels to shared CUSTOM working state."""

        identity = str(display_identity or "").strip()
        if not identity:
            raise ValueError("display_identity must not be empty")
        self._custom_layout_display_identity = identity
        self._custom_layout_display_origin = QPoint(display_origin or QPoint())
        self._custom_layout_session = session
        # The cards sit where Edit's frames are: unshifted while its chrome is open (1C.4).
        self._suspend_pixel_shift(True)
        # Keep native runtime pointer semantics out of CUSTOM before enabling the
        # edit overlay. QML still receives the pointer through QQuickWindow.
        self._window.set_custom_layout_input_blocked(True)
        # CUSTOM Edit owns the pointer. Suppress every ordinary widget's normal
        # semantic input at the retained host boundary so clicking artwork,
        # headers, buttons, rows, etc. can never activate product behavior under
        # the edit chrome. The host carries this state to late-created/transferred
        # roots and restores the cached live input snapshot on exit.
        self.ordinary_widget_host.set_custom_layout_input_blocked(True)
        media_overlay = self.ordinary_widget_host.presentation_for_model_identity("media")
        if media_overlay is not None:
            media_overlay.item.setProperty("volumeWheelEnabled", False)
        if self._visualizer_root is not None:
            self._visualizer_root.setProperty("volumeWheelEnabled", False)
        current_visualizer = (
            None if self._visualizer_item is None else self._visualizer_item.presentation
        )
        self._custom_layout_visualizer_baseline = current_visualizer
        if self._visualizer_item is not None:
            self._visualizer_item.set_custom_layout_presentation_authority(True)
        model = self.custom_layout_overlay.bind_session(
            session,
            display_identity=identity,
            display_origin=self._custom_layout_display_origin,
            geometry_resolver=geometry_resolver,
            item_change_publisher=self._apply_custom_layout_item,
            resize_begin_handler=resize_begin_handler,
            resize_update_handler=resize_update_handler,
            resize_wheel_handler=resize_wheel_handler,
            move_finished_handler=move_finished_handler,
            display_transfer_capability=display_transfer_capability,
            display_transfer_handler=display_transfer_handler,
            display_transfer_hover_handler=display_transfer_hover_handler,
            size_reset_handler=size_reset_handler,
            content_rotation_handler=content_rotation_handler,
            presentation_item_resolver=self._custom_layout_presentation_item,
            content_envelope_item_resolver=self._custom_layout_content_envelope_item,
            child_resize_begin_handler=child_resize_begin_handler,
            child_resize_preview_handler=child_resize_preview_handler,
            child_resize_update_handler=child_resize_update_handler,
            child_move_begin_handler=child_move_begin_handler,
            child_move_update_handler=child_move_update_handler,
            child_alignment_flip_handler=child_alignment_flip_handler,
            column_rail_swap_handler=column_rail_swap_handler,
            child_semantic_anchor_handler=child_semantic_anchor_handler,
            child_gesture_cancel_handler=child_gesture_cancel_handler,
            child_content_extent_handler=child_content_extent_handler,
            child_content_extent_clear_handler=child_content_extent_clear_handler,
            close_item_handler=close_item_handler,
        )
        model.save_requested.connect(self.custom_layout_save_requested.emit)
        model.visualizer_edit_orbit_requested.connect(
            self.custom_layout_visualizer_orbit_requested.emit
        )
        model.visualizer_edit_orbit_finished.connect(
            self.custom_layout_visualizer_orbit_finished.emit
        )
        model.selection_changed.connect(self.custom_layout_selection_changed.emit)
        underlay = self._custom_layout_guide_underlay
        if underlay is not None:
            underlay.setProperty("verticalCenterGuides", [])
            underlay.setProperty("horizontalCenterGuides", [])
            underlay.setProperty("editActive", True)
        return model

    def _custom_layout_presentation_item(
        self, item: CustomLayoutSessionItem
    ) -> QQuickItem | None:
        """Return one live ordinary root for transient child edit chrome.

        The session never stores this QObject.  The overlay asks the retained
        scene on demand while Edit is active, so child-handle presentation cannot
        become a second lifetime/geometry owner. Visualizer intentionally has no
        editable-child target.
        """

        if item.model_identity == "spotify_visualizer":
            return None
        host = self._ordinary_widget_host
        if host is None:
            return None
        presentation = host.presentation_for_model_identity(item.model_identity)
        if presentation is None or not presentation.is_qt_alive:
            return None
        return presentation.item

    def _custom_layout_content_envelope_item(
        self, item: CustomLayoutSessionItem
    ) -> QQuickItem | None:
        """Return the retained Visualizer root for derived Edit-only framing.

        It is deliberately separate from editable child presentation: the root
        supplies a read-only renderer-derived envelope and its bottom-right glyph
        row's geometry only (Edit's preset steps and Rotate Widget Content
        continue that row, on the ordinary frame and Fullscreen Edit's expanded
        card alike) and never joins the child editor, snapping or session
        persistence contracts.
        """

        if item.model_identity not in ("spotify_visualizer", FULLSCREEN_CARD_EDIT_ID):
            return None
        root = self._visualizer_root
        return root if _qobject_is_alive(root) else None

    def bind_fullscreen_overlay_edit_session(
        self,
        session: CustomLayoutSession,
        *,
        display_identity: str,
        display_origin: QPoint | None = None,
        geometry_resolver: GeometryResolver | None = None,
        resize_begin_handler: ResizeBeginHandler | None = None,
        resize_update_handler: ResizeUpdateHandler | None = None,
        resize_wheel_handler: ResizeWheelHandler | None = None,
        move_finished_handler: MoveFinishedHandler | None = None,
        size_reset_handler: SizeResetHandler | None = None,
        close_item_handler: CloseItemHandler | None = None,
        content_rotation_handler: ContentRotationHandler | None = None,
        item_change_publisher: Callable[[CustomLayoutSessionItem], None] | None = None,
        geometry_listener: Callable[[], None] | None = None,
        child_resize_begin_handler: ChildResizeBeginHandler | None = None,
        child_resize_preview_handler: ChildResizePreviewHandler | None = None,
        child_resize_update_handler: ChildResizeUpdateHandler | None = None,
        child_move_begin_handler: ChildMoveBeginHandler | None = None,
        child_move_update_handler: ChildMoveUpdateHandler | None = None,
        child_gesture_cancel_handler: ChildGestureCancelHandler | None = None,
        child_content_extent_handler: ChildContentExtentHandler | None = None,
        child_content_extent_clear_handler: ChildContentExtentClearHandler | None = None,
        child_alignment_flip_handler: ChildAlignmentFlipHandler | None = None,
        child_semantic_anchor_handler: ChildSemanticAnchorHandler | None = None,
    ) -> CustomLayoutOverlayModel:
        """Bind Fullscreen Edit (Expanded Visualizer M3c): the one Edit overlay over this display's full-display
        overlays.

        The same retained Edit layer, model, gestures and Save signal as ``bind_custom_layout_session``; what differs
        is what the items are. They are the overlays' parts (the preset toast, Now Playing's block), so
        ``item_change_publisher`` projects their draft placement onto the overlays (never onto an ordinary root), and
        the expanded Visualizer card keeps its own presentation: no CUSTOM authority over it, never hidden. Native
        runtime input pauses as in every Edit; the overlays show to be grabbed and report their geometry to
        ``geometry_listener`` (from the QML, at their geometry edges only) until ``clear_custom_layout_session``.

        Now Playing's parts are its block's children: the block item's presentation is the Now Playing slot (it
        declares ``customEditableChildRoles``, as every child-capable widget root does), and the child handlers are
        ordinary Edit's own (the owner's), so the one child editor moves and sizes them.
        """

        identity = str(display_identity or "").strip()
        if not identity:
            raise ValueError("display_identity must not be empty")
        self._custom_layout_display_identity = identity
        self._custom_layout_display_origin = QPoint(display_origin or QPoint())
        self._custom_layout_session = session
        self._custom_layout_fullscreen = True
        self._suspend_pixel_shift(True)               # the overlays' frames sit on the unshifted card (1C.4)
        self._window.set_custom_layout_input_blocked(True)
        self.ordinary_widget_host.set_custom_layout_input_blocked(True)
        if self._visualizer_root is not None:
            # Edit's wheel resizes the frame under it; the card's app-volume wheel (and its controls) wait.
            self._visualizer_root.setProperty("volumeWheelEnabled", False)
        self._overlay_edit_geometry_listener = geometry_listener
        self._set_visualizer_overlay_editing(True)
        model = self.custom_layout_overlay.bind_session(
            session,
            display_identity=identity,
            display_origin=self._custom_layout_display_origin,
            geometry_resolver=geometry_resolver,
            item_change_publisher=item_change_publisher,
            resize_begin_handler=resize_begin_handler,
            resize_update_handler=resize_update_handler,
            resize_wheel_handler=resize_wheel_handler,
            move_finished_handler=move_finished_handler,
            size_reset_handler=size_reset_handler,
            close_item_handler=close_item_handler,
            content_rotation_handler=content_rotation_handler,
            # The expanded card's frame reads the card's bottom-right glyph row (its Rotate Widget Content sits in it).
            content_envelope_item_resolver=self._custom_layout_content_envelope_item,
            presentation_item_resolver=self._fullscreen_overlay_presentation_item,
            child_resize_begin_handler=child_resize_begin_handler,
            child_resize_preview_handler=child_resize_preview_handler,
            child_resize_update_handler=child_resize_update_handler,
            child_move_begin_handler=child_move_begin_handler,
            child_move_update_handler=child_move_update_handler,
            child_gesture_cancel_handler=child_gesture_cancel_handler,
            child_content_extent_handler=child_content_extent_handler,
            child_content_extent_clear_handler=child_content_extent_clear_handler,
            child_alignment_flip_handler=child_alignment_flip_handler,
            child_semantic_anchor_handler=child_semantic_anchor_handler,
        )
        model.save_requested.connect(self.custom_layout_save_requested.emit)
        model.selection_changed.connect(self.custom_layout_selection_changed.emit)
        return model

    def _fullscreen_overlay_presentation_item(self, item: CustomLayoutSessionItem) -> QQuickItem | None:
        """Fullscreen Edit: the live presentation of an item with editable children (Now Playing's block: its slot).

        Resolved on demand, never stored (as ``_custom_layout_presentation_item`` for ordinary roots); every other part
        has no child presentation.
        """

        if not item.child_geometry_capable:
            return None
        root = self._visualizer_root
        if root is None or not _qobject_is_alive(root):
            return None
        # Found from the retained root (whose wrapper the controller holds): a wrapper reached through a temporary
        # one (the Loader's ``item`` property) is invalidated with it when this returns.
        slot = root.findChild(QQuickItem, "expandedOverlayNowPlaying")
        return slot if slot is not None and _qobject_is_alive(slot) else None

    @property
    def custom_layout_fullscreen(self) -> bool:
        """The bound Edit session is Fullscreen Edit (the full-display overlays)."""

        return self._custom_layout_fullscreen

    def expanded_overlay_edit_geometry(self) -> dict[str, Any] | None:
        """Fullscreen Edit: the full-display overlays' live geometry, in the Edit layer's local coordinates.

        Read on demand at Edit edges (never cached, never per frame): the stage (the overlays' item over the expanded
        card) and its safe area, each overlay's rectangle, its stage position, its corner anchor (``anchoredX`` /
        ``anchoredY``: where it sits at a zero offset, its stacking included), its font size, card padding and text box,
        and the Edit parts' rectangles: the preset toast, Now Playing's block (its whole overlay) and System Stats' rows
        while they are shown. None while the
        overlays are not drawn.
        """

        root = self._visualizer_root
        overlay = self._custom_layout_overlay
        if root is None or overlay is None or not _qobject_is_alive(root):
            return None
        stage = self._expanded_overlay_stage()
        if stage is None:
            return None
        try:
            target = overlay.item
        except RuntimeError:
            return None         # the Edit layer retired with the scene (a late geometry report reads nothing)

        def rect(item: QQuickItem) -> tuple[float, float, float, float]:
            mapped = item.mapRectToItem(target, QRectF(0.0, 0.0, item.width(), item.height()))
            return (mapped.x(), mapped.y(), mapped.width(), mapped.height())

        slots: dict[str, dict[str, tuple[float, ...]]] = {}
        for name, object_name in (("preset", "expandedOverlayPreset"), ("now_playing", "expandedOverlayNowPlaying"),
                                  ("system_stats", "expandedOverlaySystemStats")):
            slot = stage.findChild(QQuickItem, object_name)
            if slot is None:
                return None
            if name == "system_stats" and not bool(slot.property("shown")):
                continue        # switched off, or without its widget: no part of this Edit
            slots[name] = {
                "rect": rect(slot),
                "pos": (float(slot.x()), float(slot.y())),
                "anchored": (float(slot.property("anchoredX")), float(slot.property("anchoredY"))),
                # The em of the overlay's text-box extents and its card padding (Fullscreen Edit's side handles).
                "font_size": float(slot.property("fontSize")),
                "padding": float(slot.property("padding")),
            }
        text = stage.findChild(QQuickItem, "expandedOverlayNowPlayingText")
        if text is None:
            return None
        # The side handles' box per overlay (``text``: what its ``text_width`` / ``text_height`` measure) and what its
        # frame holds beside that box horizontally (``beside``). The toast's box is its text. Now Playing's is its
        # content box (plan 1C.3): its height, and its width beyond the natural artwork column (the artwork's natural
        # side and the gap), inside which the Media artwork rule reflows the artwork and the text group.
        for name, slot in slots.items():
            x, y, width, height = slot["rect"]
            pad = slot["padding"]
            slot["text"] = (x + pad, y + pad, max(0.0, width - 2.0 * pad), max(0.0, height - 2.0 * pad))
            slot["beside"] = 0.0
        now_playing = stage.findChild(QQuickItem, "expandedOverlayNowPlaying")
        column = float(now_playing.property("artBase")) + float(now_playing.property("gap"))
        x, y, width, height = slots["now_playing"]["text"]
        slots["now_playing"]["text"] = (x + column, y, max(0.0, width - column), height)
        slots["now_playing"]["beside"] = column
        slots["now_playing"]["artwork_size"] = (float(now_playing.property("artWidth")),
                                                   float(now_playing.property("artHeight")))
        # The Edit parts: the preset toast and Now Playing's block (its whole overlay; its parts are the block's
        # children, edited by ordinary Edit's child editor through the slot as the block's presentation).
        parts = {name: slot["rect"] for name, slot in slots.items()}
        if "system_stats" in slots:
            # Its rows stop growing where they would reach the other half or the card's controls, and stop shrinking
            # where they could not be read: the scales between which a change shows.
            stats = stage.findChild(QQuickItem, "expandedOverlaySystemStats")
            slots["system_stats"]["scale_range"] = (float(stats.property("scaleFloor")),
                                                    float(stats.property("scaleCeiling")))
        # The Volume OSD (when this display has one): drawn at its expanded placement; its anchor is where a zero
        # offset puts it (its ordinary rectangle scaled about its centre), in the coordinates its position is in.
        osd = self._volume_osd_widget()
        authored = osd.authored_geometry if osd is not None else None
        if osd is not None and authored is not None:
            from core.settings.fullscreen_overlays import volume_osd_anchor

            options = self._visualizer_overlay_config.get("volumeOsd")
            scale = float(options.get("scale", 1.0)) if isinstance(options, Mapping) else 1.0
            item = osd.item
            slots["volume_osd"] = {
                "rect": rect(item),
                "pos": (float(item.x()), float(item.y())),
                "anchored": volume_osd_anchor((authored.x, authored.y, authored.width, authored.height), scale),
                "font_size": 0.0,
                "padding": 0.0,
            }
            parts["volume_osd"] = slots["volume_osd"]["rect"]
        return {
            "stage": rect(stage),
            "safe_inset": float(stage.property("safeInset")),
            "safe_width": float(stage.property("safeWidth")),
            "safe_height": float(stage.property("safeHeight")),
            "slots": slots,
            "parts": parts,
        }

    def _set_visualizer_overlay_editing(self, editing: bool) -> None:
        editing = bool(editing)
        if editing == self._visualizer_overlay_editing:
            return
        self._visualizer_overlay_editing = editing
        self._project_visualizer_root_property("expandedOverlayEditing", editing)

    @property
    def visualizer_overlay_editing(self) -> bool:
        return self._visualizer_overlay_editing

    def _on_expanded_overlay_edit_geometry_changed(self) -> None:
        # A QML signal's handler: a plain method (never a result Slot), forwarding to the bound Edit only.
        listener = self._overlay_edit_geometry_listener
        if listener is not None:
            listener()

    def refresh_custom_layout_session(self) -> None:
        """Reproject current session state onto the same retained items."""

        self.custom_layout_overlay.model.refresh()

    def toggle_selected_child_edit_lock(self) -> None:
        """Route edit-only L into the existing display-local lock glyph."""
        if self._custom_layout_session is not None and self._custom_layout_overlay is not None:
            self._custom_layout_overlay.model.requestToggleSelectedChildEditLock()

    def set_custom_layout_guides(
        self,
        *,
        vertical: Sequence[tuple[int, str]] = (),
        horizontal: Sequence[tuple[int, str]] = (),
    ) -> None:
        """Project one move sample's edge/centre guides onto the edit layers."""

        center_kinds = {"display_center", "peer_center"}
        if self._custom_layout_fullscreen:
            # Fullscreen Edit: the guide underlay lies under the expanded card, so every guide (the safe area's
            # edges and centre, the other overlay's edges and centre) is drawn on the Edit layer.
            center_kinds = set()
        vertical_edges = tuple(
            (int(position), str(kind))
            for position, kind in vertical
            if str(kind) not in center_kinds
        )
        horizontal_edges = tuple(
            (int(position), str(kind))
            for position, kind in horizontal
            if str(kind) not in center_kinds
        )
        vertical_centers = [
            {"position": int(position), "kind": str(kind)}
            for position, kind in vertical
            if str(kind) in center_kinds
        ]
        horizontal_centers = [
            {"position": int(position), "kind": str(kind)}
            for position, kind in horizontal
            if str(kind) in center_kinds
        ]
        self.custom_layout_overlay.set_guides(
            vertical=vertical_edges,
            horizontal=horizontal_edges,
        )
        underlay = self._custom_layout_guide_underlay
        if underlay is not None:
            if not guide_property_matches(underlay, "verticalCenterGuides", vertical_centers):
                underlay.setProperty("verticalCenterGuides", vertical_centers)
            if not guide_property_matches(underlay, "horizontalCenterGuides", horizontal_centers):
                underlay.setProperty("horizontalCenterGuides", horizontal_centers)

    def transfer_ordinary_widget_to(
        self,
        target: "QuickSceneController",
        model_identity: str,
    ) -> bool:
        """Move one retained ordinary presentation to another existing scene."""

        source_host = self.ordinary_widget_host
        presentation = source_host.presentation_for_model_identity(model_identity)
        if presentation is None:
            raise RuntimeError(
                f"source scene has no retained ordinary presentation: {model_identity!r}"
            )
        return source_host.transfer_widget_to(
            presentation,
            target.ordinary_widget_host,
        )

    def clear_custom_layout_session(self) -> tuple[str, ...]:
        """Remove transient edit state and report any already-dead Quick roots.

        Normal CUSTOM closure is entirely retained and returns ``()``.  A dead QML
        root is an invariant violation, but cleanup must still retire the shared
        session on this display so one bad presentation cannot strand another
        display in Edit.  The owner may then request one explicit reconstruction.
        """

        corrupt: list[str] = []
        if self._unexpected_scene_root_loss:
            corrupt.append("scene_root")
            self._unexpected_scene_root_loss = False
        # Fullscreen Edit: the overlays stop reporting geometry first, then return to their authored visibility.
        self._overlay_edit_geometry_listener = None
        self._custom_layout_fullscreen = False
        self._suspend_pixel_shift(False)              # the latest pixel shift returns with Edit's end (1C.4)
        self._set_visualizer_overlay_editing(False)
        host = self.ordinary_widget_host
        invalid = host.prune_invalid_presentations()
        deaths = host.consume_unexpected_qt_deaths()
        if invalid or deaths:
            identities = tuple(dict.fromkeys((*invalid, *deaths)))
            corrupt.extend(f"ordinary:{identity}" for identity in identities)
            logger.error(
                "[CUSTOM_LAYOUT] Retained ordinary Qt roots died unexpectedly "
                "screen=%s identities=%s",
                self._window.screen_index,
                identities,
            )
        for model_identity in host.model_identities():
            presentation = host.presentation_for_model_identity(model_identity)
            if presentation is None:
                continue
            try:
                presentation.set_working_visible(True)
            except (RuntimeError, TypeError):
                corrupt.append(f"ordinary:{model_identity}")
                host.retire_widget(presentation)
        media_overlay = host.presentation_for_model_identity("media")
        if media_overlay is not None:
            try:
                media_overlay.item.setProperty("volumeWheelEnabled", True)
            except (RuntimeError, TypeError):
                corrupt.append("ordinary:media")
                host.retire_widget(media_overlay)
        root = self._visualizer_root
        if root is not None:
            if _qobject_is_alive(root):
                root.setProperty("customLayoutWorkingVisible", True)
                root.setProperty("volumeWheelEnabled", True)
            else:
                corrupt.append("visualizer_root")
                self._visualizer_root = None
                self._visualizer_content_host = None
        underlay = self._custom_layout_guide_underlay
        if underlay is not None and _qobject_is_alive(underlay):
            underlay.setProperty("verticalCenterGuides", [])
            underlay.setProperty("horizontalCenterGuides", [])
            underlay.setProperty("editActive", False)
        elif underlay is not None:
            corrupt.append("custom_layout_guide_underlay")
        overlay = self._custom_layout_overlay
        if overlay is not None and not overlay.clear_session():
            corrupt.append("custom_layout_overlay")
        # Restore ordinary semantic input only after the edit overlay/session has
        # been cleared, preventing the terminating pointer event from leaking
        # through and triggering the widget underneath.
        try:
            host.set_custom_layout_input_blocked(False)
        except (RuntimeError, TypeError):
            corrupt.append("ordinary:input_gate")
        # Restore native runtime pointer semantics only after both the retained
        # edit overlay and ordinary-family blocker have been retired.
        self._window.set_custom_layout_input_blocked(False)
        item = self._visualizer_item
        if item is not None:
            if _qobject_is_alive(item):
                item.set_custom_layout_presentation_authority(False)
            else:
                corrupt.append("visualizer_item")
                self._visualizer_item = None
        session = self._custom_layout_session
        if session is not None:
            # A direct gesture's binding listens itself (Edit's listens through its overlay).
            session.unsubscribe_changes(self._apply_custom_layout_item)
        self._custom_layout_session = None
        self._custom_layout_display_identity = ""
        self._custom_layout_display_origin = QPoint()
        self._custom_layout_visualizer_baseline = None
        self._custom_layout_edit_geometry_key = None
        self.set_visualizer_edit_content_envelope(None)
        # Ending CUSTOM restores the baseline logical world for the next step.
        try:
            self._publish_visualizer_viewport_config()
        except (RuntimeError, TypeError):
            corrupt.append("visualizer_viewport_sink")
        return tuple(dict.fromkeys(corrupt))

    def _apply_custom_layout_item(self, item: CustomLayoutSessionItem) -> None:
        if item.model_identity == "spotify_visualizer":
            self._sync_custom_layout_visualizer()
            return
        host = self._ordinary_widget_host
        if host is None:
            return
        presentation = host.presentation_for_model_identity(item.model_identity)
        if presentation is None:
            return
        if not presentation.is_qt_alive:
            host.prune_invalid_presentations()
            logger.error(
                "[CUSTOM_LAYOUT] Working projection found dead retained ordinary root "
                "screen=%s identity=%s",
                self._window.screen_index,
                item.model_identity,
            )
            return
        active_item = self._active_custom_layout_item(item.model_identity)
        presentation.set_working_visible(active_item is not None)
        if active_item is None:
            return
        presentation.apply_custom_layout_size_payload(
            active_item.current_size_payload
        )
        rect = active_item.current_global_rect
        origin = self._custom_layout_display_origin
        presentation.set_geometry(
            OverlayWidgetGeometry(
                float(rect.x() - origin.x()),
                float(rect.y() - origin.y()),
                float(rect.width()),
                float(rect.height()),
            )
        )

    def _active_custom_layout_item(
        self,
        model_identity: str,
    ) -> CustomLayoutSessionItem | None:
        session = self._custom_layout_session
        if session is None:
            return None
        return next(
            (
                item
                for item in session.items()
                if item.model_identity == model_identity
                and item.current_display_identity
                == self._custom_layout_display_identity
                and item.current_enabled
                and not item.removed
                and not item.profile_parked
            ),
            None,
        )

    def set_visualizer_viewport_config_sink(
        self,
        sink: Callable[[tuple[float, float] | None, object], None] | None,
        *,
        framed_view_sink: Callable[[object], None] | None = None,
        motion_span_sink: Callable[[float | None], None] | None = None,
    ) -> None:
        """Bind the CUSTOM viewport/orientation config seam.

        The destination orchestration passes the visualizer runtime controller's
        ``set_custom_viewport_override`` here so retained edge drags and discrete
        quarter-turn edits publish one temporary physical extent + orientation
        pair to the next authored logical step. Pushing ``None`` (no active
        CUSTOM visualizer item) retires that override and the runtime falls back
        to committed layout truth. Binding immediately republishes the current
        pair so the sink starts from truth.

        ``framed_view_sink`` (the runtime controller's ``set_framed_view``, N0.4)
        receives the drawn card's framed view at every geometry edge of the
        record the Visualizer item draws, and the current one at binding (when a
        card is drawn). Unbinding (``sink`` None) unbinds it too.
        """

        self._visualizer_viewport_config_sink = sink
        self._visualizer_framed_view_sink = framed_view_sink if sink is not None else None
        self._visualizer_motion_span_sink = motion_span_sink if sink is not None else None
        if sink is not None:
            self._publish_visualizer_viewport_config()
            self._publish_visualizer_framed_view()

    def _publish_visualizer_framed_view(self) -> None:
        """Push the drawn card's framed view to its sink (nothing before a card is drawn)."""

        sink = self._visualizer_framed_view_sink
        view = self._visualizer_framed_view
        if sink is not None and view is not None:
            sink(view)
        if self._visualizer_motion_span_sink is not None:
            self._visualizer_motion_span_sink(self._visualizer_motion_span_px)

    def resolve_visualizer_framed_view(self, presentation: ResolvedVisualizerPresentation) -> None:
        """At a record the item draws: a geometry edge (not a fade) resolves the framed view once and publishes it."""

        from rendering.quick.visualizer.framed_view import (
            framed_view_geometry_key, resolve_framed_view, resolve_spectrum_motion_span_px)

        key = framed_view_geometry_key(presentation)
        if key == self._visualizer_framed_view_key:
            return
        self._visualizer_framed_view_key = key
        self._visualizer_framed_view = resolve_framed_view(presentation)
        self._visualizer_motion_span_px = resolve_spectrum_motion_span_px(presentation)
        self._publish_visualizer_framed_view()

    def _publish_visualizer_viewport_config(self) -> None:
        """Push the current CUSTOM physical extent + orientation to the sink."""

        sink = self._visualizer_viewport_config_sink
        if sink is None:
            return
        extent: tuple[float, float] | None = None
        rotation_state: object = {}
        if self._custom_layout_session is not None:
            # Fullscreen Edit's expanded card part carries the Visualizer's committed extent and the draft
            # orientation (its Rotate Widget Content); the ordinary Visualizer item is never in that session. Until
            # the card is turned nothing is published: the Visualizer keeps its committed truth untouched.
            active_item = self._active_custom_layout_item(
                FULLSCREEN_CARD_EDIT_ID if self._custom_layout_fullscreen else "spotify_visualizer")
            if (active_item is not None and self._custom_layout_fullscreen
                    and active_item.current_size_payload == active_item.baseline_size_payload):
                active_item = None
            if active_item is not None:
                extent = active_item.current_viewport_extent
                from widgets.spotify_visualizer.presentation_orientation import (
                    CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY,
                    CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY,
                )

                rotation_state = active_item.current_size_payload.get(
                    CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY,
                    active_item.current_size_payload.get(
                        CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY, 0
                    ),
                )
        sink(extent, rotation_state)

    def refresh_visualizer_viewport_config(self) -> None:
        """Fullscreen Edit: republish the expanded card part's extent and draft orientation (a rotate, an undo)."""

        self._publish_visualizer_viewport_config()

    def _sync_custom_layout_visualizer(self) -> None:
        # Publish the latest logical viewport extent even when there is no Quick
        # visualizer item yet: the extent is spatial config for the logical step,
        # independent of render-item existence.
        self._publish_visualizer_viewport_config()
        root = self._visualizer_root
        loader = self._visualizer_loader
        if root is None or loader is None:
            return
        if self._custom_layout_session is None or self._custom_layout_fullscreen:
            # No Edit, or Fullscreen Edit: the Visualizer is not a session item (the expanded card stays as drawn).
            root.setProperty("customLayoutWorkingVisible", True)
            return
        active_item = self._active_custom_layout_item("spotify_visualizer")
        root.setProperty("customLayoutWorkingVisible", active_item is not None)
        if active_item is None:
            return
        rect = active_item.current_global_rect
        origin = self._custom_layout_display_origin
        local_origin = (
            float(rect.x() - origin.x()),
            float(rect.y() - origin.y()),
        )
        baseline = self._custom_layout_visualizer_baseline
        if baseline is None:
            loader.setX(local_origin[0])
            loader.setY(local_origin[1])
            # No record places the card: Edit's frame keeps the session geometry.
            root.setProperty("drawnCardRect", QRectF())
            return
        # A hidden mode activation parks the outgoing profile before its new
        # render identity/presentation has been committed. The outgoing shell
        # is not a valid projection authority for the incoming stage (CARD vs
        # FRAMELESS especially). Wait for the target's coherent publication;
        # neither coerce a 3D stage through a card nor invent a parallel shell.
        from core.settings.visualizer_mode_registry import (
            get_visualizer_layout_profile, get_visualizer_presentation_policy,
        )
        retained = self._visualizer_item
        retained_identity = None if retained is None else retained.render_identity
        if retained_identity is not None:
            active_profile = active_item.source_key.geometry_variant
            retained_mode = retained_identity.mode_id
            target_profile = get_visualizer_layout_profile(retained_mode)
            if (target_profile != active_profile and not (
                    target_profile == "planar" and active_profile == "default"
                    and active_item.geometry_kind == "planar")):
                return
            # A new identity can arrive before its first target presentation.
            # Do not let the outgoing shell's policy project the incoming mode.
            if (get_visualizer_presentation_policy(retained_mode).shell_policy
                    is not baseline.shell_policy):
                return
        screen = self._window.bound_screen
        screen_geometry = None if screen is None else screen.geometry()
        if screen_geometry is not None and screen_geometry.width() > 0 and screen_geometry.height() > 0:
            display_size = (
                float(screen_geometry.width()),
                float(screen_geometry.height()),
            )
        else:
            display_size = (
                max(1.0, float(self._window.width())),
                max(1.0, float(self._window.height())),
            )
        # CUSTOM carries independent operations: wheel changes uniform visual
        # scale, Visualizer side/corner handles change one/two physical viewport
        # axes, and the optional quarter-turn maps that physical world into the
        # effective logical domain. The QRect is the retained edit authority, including
        # after a normal publication refreshed baseline from committed state.
        effective_extent = active_item.current_viewport_extent or baseline.viewport_extent
        # During a hidden Edit hot-swap the new session profile is installed
        # before the retained renderer changes modes.  Geometry mechanics come
        # from the selected session item, never the outgoing render identity.
        freeform_3d = active_item.geometry_kind == "freeform_3d"
        relative_scale = _custom_visualizer_relative_scale(
            baseline=baseline,
            viewport_extent=effective_extent,
            working_width=float(rect.width()),
            working_height=float(rect.height()),
            freeform_3d=freeform_3d,
        )
        target_width = effective_extent[0] * baseline.uniform_visual_scale * relative_scale
        target_height = effective_extent[1] * baseline.uniform_visual_scale * relative_scale
        # The Python session owner has already bounded/clamped this rectangle.
        # Keep the pure presentation resolver from independently moving it.
        display_size = (
            max(display_size[0], local_origin[0] + target_width),
            max(display_size[1], local_origin[1] + target_height),
        )
        from widgets.spotify_visualizer.presentation_orientation import (
            CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY,
            CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY,
            resolve_content_rotation_for_mode,
        )
        mode_id = ""
        render_item = self._visualizer_item
        if render_item is not None and render_item.render_identity is not None:
            mode_id = str(render_item.render_identity.mode_id)
        rotations = active_item.current_size_payload.get(
            CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY, {}
        )
        rotation_quarters = resolve_content_rotation_for_mode(
            rotations,
            mode_id,
            legacy_value=active_item.current_size_payload.get(
                CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY, 0
            ),
        )

        resized = resize_visualizer_presentation(
            baseline,
            display_size=display_size,
            outer_origin=local_origin,
            relative_scale=relative_scale,
            viewport_extent=effective_extent,
            committed_outer_size=(float(rect.width()), float(rect.height())) if freeform_3d else None,
            content_rotation_quarters=rotation_quarters,
        )
        self._apply_visualizer_presentation_items(
            resized,
            active=bool(root.property("presentationActive")),
        )
        # The record stays presentation-only: this is an edge notification for
        # derived Edit framing after the one geometry authority changed.  Fades
        # and ordinary logical/audio publications are deliberately excluded.
        geometry_key = (
            mode_id,
            tuple(float(value) for value in resized.outer_rect),
            tuple(float(value) for value in resized.content_rect),
            tuple(float(value) for value in resized.viewport_extent),
            int(resized.content_rotation_quarters),
        )
        if geometry_key != self._custom_layout_edit_geometry_key:
            self._custom_layout_edit_geometry_key = geometry_key
            self.custom_layout_visualizer_geometry_changed.emit()

    def set_visualizer_edit_content_envelope(
        self,
        envelope: Mapping[str, object] | None,
    ) -> bool:
        """Project one read-only active-3D envelope into retained Edit chrome.

        The value is intentionally a QML-only diagnostic/presentation record;
        it has no route back into ``CustomLayoutSession`` geometry, snapping,
        collision or persistence.
        """

        root = self._visualizer_root
        if not _qobject_is_alive(root):
            return False
        projected = dict(envelope) if isinstance(envelope, Mapping) else {"admitted": False}
        # PySide's dynamic QML property conversion does not consistently expose
        # Python tuples as JavaScript arrays (and an opaque tuple has no .length).
        # Publish plain QVariantList/QVariantMap-compatible values for this
        # read-only projected cage, without adding a second framing authority.
        cage = projected.get("cage_points")
        if isinstance(cage, (tuple, list)):
            projected["cage_points"] = [
                {"x": float(point["x"]), "y": float(point["y"])}
                for point in cage if isinstance(point, Mapping)
                and "x" in point and "y" in point
            ]
        if root.property("editContentEnvelope") == projected:
            return False
        if not root.setProperty("editContentEnvelope", projected):
            raise RuntimeError("VisualizerPresentation.qml rejected edit content envelope")
        return True

    @property
    def visualizer_item(self) -> VisualizerRenderItem:
        item = self._visualizer_item
        if item is None:
            raise RuntimeError("visualizer presentation has not been activated")
        return item

    @property
    def visualizer_render_identity(self) -> VisualizerRenderIdentity | None:
        item = self._visualizer_item
        return None if item is None else item.render_identity

    @property
    def readiness(self) -> QuickSceneReadiness:
        return self._readiness

    def set_presentation_image(self, image: PresentationImage | None) -> None:
        """Admit detached image state while this scene generation is live."""

        if not self._readiness.admission_open:
            raise RuntimeError("Quick scene admission is closed")
        prior = self.background_item.presentation_image
        prior_identity = None if prior is None else prior.identity
        next_identity = None if image is None else image.identity
        self.background_item.set_presentation_image(image)
        self._incoming_image = None                 # adopted (or replaced): nothing is incoming
        if prior_identity != next_identity:
            owner = self._surface_backdrop_owner
            if owner is not None:
                owner.note_background_changed()
            listener = self._presentation_image_listener
            if listener is not None:
                listener()
            self._trace_surface_event(
                "presentation_image_published",
                probe_frames=3,
                detail=f"prior={prior_identity!r} next={next_identity!r}",
            )

    @property
    def presentation_image(self) -> PresentationImage | None:
        return self.background_item.presentation_image

    @property
    def incoming_image(self) -> tuple[PresentationImage, float] | None:
        """(photograph, duration in seconds) of the transition bringing it in, from its start until
        the scene adopts it; ``None`` otherwise."""
        return self._incoming_image

    def announce_incoming_image(self, image: PresentationImage, duration_s: float) -> None:
        """A transition toward ``image`` has started: tell the listener now, so what follows the
        photograph (a reflecting Visualizer's wallpaper) can change with the transition rather
        than after it. A listener failure never fails the transition."""
        if not self._readiness.admission_open:
            return
        self._incoming_image = (image, max(0.0, float(duration_s)))
        listener = self._presentation_image_listener
        if listener is None:
            return
        try:
            listener()
        except Exception:
            logger.exception("[QUICK_SCENE] incoming-image listener failed")

    def set_presentation_image_listener(self, listener: Callable[[], None] | None) -> None:
        """One listener told when the displayed photograph changes, and when a transition starts
        bringing in the next one (``incoming_image``): the Visualizer owner, whose reflecting
        modes keep a small copy of it; ``None`` detaches it."""
        self._presentation_image_listener = listener

    def bind_perf_pacer_state_provider(
        self,
        provider: Callable[[], Mapping[str, object]] | None,
    ) -> None:
        """Bind read-only --perf pacing counters without adding a clock."""

        if provider is not None and not callable(provider):
            raise TypeError("perf pacer state provider must be callable")
        self._perf_pacer_state_provider = provider

    def set_transition_frame_driver_state(
        self,
        active: bool,
        target_hz: float,
    ) -> None:
        """Publish transition frame demand into the QML animation driver.

        This is a lifecycle/control edge only. FrameAnimation and the inherited
        C++ QQuickItem.update() slot own every per-frame operation.
        """

        root = self._scene_root
        if root is None or not _qobject_is_alive(root):
            if active:
                raise RuntimeError("Quick scene root is unavailable for transition pacing")
            # Retirement may observe the QML root disappearing before the final
            # idempotent inactive publication. There is nothing left to stop.
            return
        rate = float(target_hz)
        if not math.isfinite(rate) or rate <= 0.0:
            raise ValueError("transition frame target_hz must be finite and positive")
        if not root.setProperty("transitionFrameTargetHz", rate):
            raise RuntimeError("DisplayScene.qml rejected transition target Hz")
        if not root.setProperty("transitionFrameDriverActive", bool(active)):
            raise RuntimeError("DisplayScene.qml rejected transition frame demand")
        self._transition_frames_active = bool(active)

    def describe_transition_frame_driver(self) -> dict[str, object]:
        """Sample native QML driver counters for low-rate PERF diagnostics."""

        root = self._scene_root
        if root is None or not _qobject_is_alive(root):
            return {
                "animation_running": False,
                "target_hz": 0.0,
                "animation_ticks": 0,
                "update_requests": 0,
            }
        return {
            "animation_running": bool(root.property("transitionFrameDriverActive")),
            "target_hz": float(root.property("transitionFrameTargetHz") or 0.0),
            "animation_ticks": int(root.property("transitionFrameAnimationTicks") or 0),
            "update_requests": int(root.property("transitionFrameUpdateRequests") or 0),
            "ridden_ticks": int(root.property("transitionFrameRiddenTicks") or 0),
        }

    def schedule_transition_warm_step(self, spec, reporter, ticket: int) -> bool:
        """One idle unit of the run ``spec`` (``ResolvedQuickTransitionSpec``) asks for; never a repaint for it."""
        if not self._readiness.admission_open:
            return False
        return self.background_item.schedule_warm_step(spec, reporter, ticket)

    def cancel_transition_warm_up(self) -> None:
        self.background_item.cancel_warm_up()

    @property
    def tells_transition_first_frame(self) -> bool:
        """Whether a run started now would have its first drawn frame told (``transition_first_frame``)."""
        item = self._background_item
        return self._readiness.admission_open and item is not None and item.tells_first_frame

    def set_transition_run(self, run: TransitionRun | None) -> bool:
        """Publish the current generation-fenced run into the Quick sync path."""

        if not self._readiness.admission_open:
            raise RuntimeError("Quick scene admission is closed")
        if (
            run is not None
            and run.request.runtime_generation != self._readiness.runtime_generation
        ):
            raise ValueError("transition run generation does not match Quick scene")
        current = self.background_item.transition_run
        if run is not None:
            if run.run_id < self._last_transition_run_id:
                return False
            if (run.run_id == self._last_transition_run_id and current != run
                    and not run.begun_from(current)):
                return False
            self._last_transition_run_id = run.run_id
        elif current is not None:
            self._perf_last_transition_duration_ms = max(
                0.0,
                (time.monotonic_ns() - current.start_ns) / 1_000_000.0,
            )
        self.background_item.set_transition_run(run)
        owner = self._surface_backdrop_owner
        if owner is not None:
            owner.set_transition_active(run is not None)
        return True

    def set_visualizer_render_source(
        self,
        bridge: VisualizerSnapshotBridge,
        identity: VisualizerRenderIdentity,
    ) -> None:
        """Bind one exact controller-owned activation to the Quick sync item."""

        if not self._readiness.admission_open:
            raise RuntimeError("Quick scene admission is closed")
        self._ensure_visualizer_items().bind_render_source(bridge, identity)
        self._visualizer_bridge = bridge
        self._set_visualizer_prepare_only(False)      # a prepared display move's target is admitted: input returns

    def _semantic_double_click_hit_test(self, scene_position: Any) -> bool:
        """Retained double-click admission: ordinary families, then visualizer.

        Families keep first refusal; the visualizer joins before the neutral
        runtime input owner's global next-image fallback. A hit on the visualizer
        region cycles the visualizer mode and consumes the event.
        """

        if self._custom_layout_session is not None:
            return True
        if self._ordinary_widget_host.handles_semantic_double_click_at(scene_position):
            return True
        admission = self._visualizer_double_click_admission
        if admission is not None and admission.handles_semantic_double_click_at(
            scene_position
        ):
            return True
        return False

    def set_visualizer_double_click_admission(self, admission: Any | None) -> None:
        """Register (or clear) the retained visualizer double-click mode-cycle.

        The admission owns its own region/active/cycle authority; the composed
        hit test above consults it after ordinary families and before fallback.
        """

        self._visualizer_double_click_admission = admission

    def _semantic_middle_click_hit_test(self, scene_position: Any) -> bool:
        """Admit the Visualizer-only middle-click preset gesture."""

        if self._custom_layout_session is not None:
            return True
        admission = self._visualizer_middle_click_admission
        if admission is None:
            return False
        return bool(
            admission.handles_semantic_middle_click_at(scene_position)
        )

    def set_visualizer_middle_click_admission(self, admission: Any | None) -> None:
        """Register or clear the retained Visualizer preset-cycle admission."""

        self._visualizer_middle_click_admission = admission

    def set_visualizer_volume_wheel_handler(self, handler: Any | None) -> None:
        """Register one event-bound app-volume route for the retained Visualizer."""

        if handler is not None and not callable(handler):
            raise TypeError("visualizer volume wheel handler must be callable or None")
        self._visualizer_volume_wheel_handler = handler

    def _handle_visualizer_app_volume_step(self, direction: int) -> bool:
        handler = self._visualizer_volume_wheel_handler
        if handler is None or self._custom_layout_session is not None:
            return False
        try:
            return bool(handler(int(direction)))
        except Exception:
            logger.exception("[VISUALIZER_INPUT] App-volume wheel route failed")
            return False

    def diagnostic_capture_target_at(
        self, scene_position: Any
    ) -> tuple[str, tuple[float, float, float, float]] | None:
        """Read retained hit geometry once for an explicit diagnostic key edge.

        Rectangles are global desktop *logical* coordinates. Neither the
        screenshot tool nor this method owns widget geometry or pointer state.
        """
        from PySide6.QtCore import QPointF

        def screen_rect(item):
            points = [item.mapToScene(QPointF(x, y)) for x, y in (
                (0., 0.), (item.width(), 0.),
                (0., item.height()), (item.width(), item.height()),
            )]
            window = self._window
            desktop = [window.mapToGlobal(point.toPoint()) for point in points]
            left, right = min(p.x() for p in desktop), max(p.x() for p in desktop)
            top, bottom = min(p.y() for p in desktop), max(p.y() for p in desktop)
            return (float(left), float(top), float(right - left), float(bottom - top))

        host = self._ordinary_widget_host
        if host is not None:
            found = host.diagnostic_widget_at(scene_position)
            if found is not None:
                return (found.model_identity, screen_rect(found.item))
        if self.visualizer_contains_scene_position(scene_position):
            return ("visualizer", screen_rect(self._visualizer_root))
        return None

    def card_at(self, scene_position: Any) -> str:
        """The widget id of the card painted on top at a scene point, or "". All that is drawn inside the fullscreen
        Visualizer is the Visualizer."""
        host = self._ordinary_widget_host
        found = host.diagnostic_widget_at(scene_position) if host is not None else None
        if self.visualizer_contains_scene_position(scene_position) and (
                found is None or not self._plain_orbit_item_blocks(found.item, self._visualizer_root)):
            return "spotify_visualizer"
        return found.model_identity or "" if found is not None else ""

    def visualizer_contains_scene_position(self, scene_position: Any) -> bool:
        """Return whether the live retained visualizer owns this scene point."""

        root = self._visualizer_root
        if root is None:
            return False
        # A prepared display move's target is transparent to input (``prepareOnly``: the shell is disabled).
        if not bool(root.property("presentationActive")) or not root.isVisible() or not root.isEnabled():
            return False
        try:
            local = root.mapFromScene(scene_position)
            return bool(root.contains(local))
        except (TypeError, RuntimeError):
            return False

    def _plain_orbit_target_at(self, scene_position):
        """Discrete press ownership from live retained items, never saved rectangles."""
        root = self._visualizer_root
        # A freeform (frameless) 3D stage orbits too: the stage rectangle, not a card shell, owns the press.
        if (self._custom_layout_session is not None or root is None or not root.isEnabled()
                or not self.visualizer_contains_scene_position(scene_position)):
            return None
        host = self._ordinary_widget_host
        found = host.diagnostic_widget_at(scene_position) if host is not None else None
        if found is not None and QuickSceneController._plain_orbit_item_blocks(found.item, root):
            return None
        return root

    @staticmethod
    def _plain_orbit_item_blocks(item, root):
        if item is not None:
            # Compare actual sibling branches at their common retained parent,
            # including later-child precedence on equal Z. Do not invent a
            # second overlay-rectangle map or assume all widgets sit above it.
            branches = []
            for item in (item, root):
                path = []
                while item is not None:
                    path.append(item)
                    item = item.parentItem()
                branches.append(path[::-1])
            if root in branches[0]:
                return True  # Glyph/control within the visualizer itself.
            for ordinary, visualizer in zip(*branches):
                if ordinary is not visualizer:
                    if ordinary.parentItem() is visualizer.parentItem():
                        siblings = ordinary.parentItem().childItems()
                        if (ordinary.z(), siblings.index(ordinary)) > (visualizer.z(), siblings.index(visualizer)):
                            return True
                    break
        return False

    def _plain_orbit_grabber_blocks(self, grabber, root):
        # PointerHandlers are QObjects parented to their retained target item;
        # MouseAreas are already items. Use actual retained paint ancestry.
        while grabber is not None and not isinstance(grabber, QQuickItem):
            grabber = grabber.parent()
        return grabber is None or QuickSceneController._plain_orbit_item_blocks(grabber, root)

    def discard_unowned_visualizer_admission(self) -> VisualizerRenderIdentity | None:
        """Clear one manager-proven orphaned retained Visualizer admission.

        This is *not* a normal retirement or display-transfer path. The CUSTOM
        owner may call it only after product-level ``DisplayManager`` authority
        proves this scene's display unit owns no Visualizer lifecycle owner while
        another unit owns the single live controller. In that state any retained
        render identity here is an orphaned presentation shell from an earlier
        activation/transfer edge. Clear only scene-local routes so the upcoming
        live transfer can reuse the retained QML shell without recreating the
        logical runtime, BeatEngine, cadence, or owner.
        """

        item = self._visualizer_item
        identity = None if item is None else item.render_identity
        if identity is None:
            return None
        root = self._visualizer_root
        if root is not None:
            root.setProperty("customLayoutWorkingVisible", False)
            root.setProperty("presentationActive", False)
            root.setProperty("preparing", False)
        item.clear_render_source()
        self._visualizer_bridge = None
        self._visualizer_double_click_admission = None
        self._visualizer_middle_click_admission = None
        self._visualizer_volume_wheel_handler = None
        self._visualizer_viewport_config_sink = None
        self._visualizer_framed_view_sink = None
        self._visualizer_motion_span_sink = None
        self._custom_layout_visualizer_baseline = None
        return identity

    def begin_visualizer_prewarm(
        self,
        identity: VisualizerRenderIdentity,
        presentation: ResolvedVisualizerPresentation,
    ) -> bool:
        """A display move's target, before the swap (1C.2): prepare ``identity``'s renderer here while the source
        keeps drawing. ``presentation`` is the record the view will arrive in, at a sub-visible ``scene_fade``
        (below one 8-bit level; Qt Quick skips a subtree whose opacity is below 0.001, so the card must be rendered
        to prepare). Its content draws at zero opacity, so only the render host's preparation units run, on this
        window's own render thread and context. Nothing is admitted: no render source, no input. False (nothing
        done) when this display already owns an admission or its scene is closed."""

        if not self._readiness.admission_open:
            return False
        current = self._visualizer_item
        if current is not None and current.render_identity is not None:
            return False
        item = self._ensure_visualizer_items()
        # Transparent to input and drawn whatever Edit shows here, from before its first frame (1C.2).
        self._set_visualizer_prepare_only(True)
        self._apply_visualizer_presentation_items(presentation, active=True)
        item.begin_prewarm(identity)
        return True

    def _set_visualizer_prepare_only(self, prepare_only: bool) -> None:
        """The one owner of the prepared card's input transparency (``prepareOnly`` disables the shell's handlers;
        ``visualizer_contains_scene_position`` reads the root's enabled state)."""

        root = self._visualizer_root
        if root is not None and bool(root.property("prepareOnly")) != bool(prepare_only):
            root.setProperty("prepareOnly", bool(prepare_only))

    def feed_visualizer_prewarm(self, snapshot: VisualizerRenderSnapshot | None) -> None:
        item = self._visualizer_item
        if item is not None:
            item.feed_prewarm(snapshot)

    def visualizer_prewarm_prepared(self, identity: VisualizerRenderIdentity) -> bool:
        item = self._visualizer_item
        return item is not None and item.renderer_prepared(identity.mode_id, identity.activation_id)

    def end_visualizer_prewarm(self) -> None:
        """The move did not land here: hide the sub-visible shell and release what was prepared (an edge)."""

        item = self._visualizer_item
        if item is None or not item.prewarming:
            return
        item.end_prewarm()
        root = self._visualizer_root
        if root is not None and item.render_identity is None:
            root.setProperty("presentationActive", False)
        self._set_visualizer_prepare_only(False)

    def capture_visualizer_history(self) -> bool:
        """N3.9, a display move's source as its fade-out begins: the Visualizer's GPU-held history captured at its
        native item's next record (the transfer carries it). False when nothing was asked."""

        item = self._visualizer_item
        return item is not None and item.capture_held_history()

    def visualizer_history_captured(self) -> bool:
        """N3.9: whether the capture asked for has landed (or has nothing to land)."""

        item = self._visualizer_item
        return item is None or item.held_history_captured()

    def transfer_visualizer_to(
        self,
        target: "QuickSceneController",
    ) -> VisualizerRenderIdentity:
        """Move Visualizer presentation admission without moving logical ownership."""

        if target is self:
            item = self.visualizer_item
            identity = item.render_identity
            if identity is None:
                raise RuntimeError("visualizer has no active render identity")
            return identity
        transfer = self._release_visualizer_for_transfer()
        try:
            target._adopt_visualizer_transfer(transfer)
        except Exception:
            self._adopt_visualizer_transfer(transfer)
            raise
        return transfer.identity

    def _release_visualizer_for_transfer(self) -> VisualizerSceneTransfer:
        item = self._visualizer_item
        root = self._visualizer_root
        loader = self._visualizer_loader
        bridge = self._visualizer_bridge
        if item is None or root is None or loader is None or bridge is None:
            raise RuntimeError("visualizer transfer source is incomplete")
        identity = item.render_identity
        presentation = item.presentation
        if identity is None or presentation is None:
            raise RuntimeError("visualizer transfer source is not admitting")
        transfer = VisualizerSceneTransfer(
            bridge=bridge,
            identity=identity,
            presentation=presentation,
            active=bool(root.property("presentationActive")),
            double_click_admission=self._visualizer_double_click_admission,
            middle_click_admission=self._visualizer_middle_click_admission,
            volume_wheel_handler=self._visualizer_volume_wheel_handler,
            held_history=item.take_held_history(),        # before the clear, which forgets what the item holds
        )
        root.setProperty("customLayoutWorkingVisible", False)
        root.setProperty("presentationActive", False)
        root.setProperty("preparing", False)         # the source's; where it goes, its owner says it anew
        item.clear_render_source()
        # Admission moves; the display-local shell/render item lives until its
        # scene retires. Deleting this Python-created child mid-generation can
        # invalidate unrelated Shiboken wrappers in the attached display tree
        # (including its Edit overlay and QScreen) on a return hop. Clearing the
        # source above releases render resources through its existing event path;
        # a later hop reuses this one inactive shell, never another logical owner.
        self._visualizer_bridge = None
        self._visualizer_double_click_admission = None
        self._visualizer_middle_click_admission = None
        self._visualizer_volume_wheel_handler = None
        self._custom_layout_visualizer_baseline = None
        return transfer

    def _adopt_visualizer_transfer(
        self,
        transfer: VisualizerSceneTransfer,
    ) -> None:
        if not isinstance(transfer, VisualizerSceneTransfer):
            raise TypeError("invalid visualizer scene transfer")
        current = self._visualizer_item
        if current is not None and current.render_identity is not None:
            raise RuntimeError("target display already owns a visualizer admission")
        presentation = replace(
            transfer.presentation,
            dpr=self._display_device_pixel_ratio(),
        )
        # The held history first: the route draws on it when it binds this activation (a refused hop's return to the
        # source carries it back the same way).
        self._ensure_visualizer_items().carry_held_history(transfer.held_history)
        self.set_visualizer_render_source(transfer.bridge, transfer.identity)
        self.apply_visualizer_presentation(
            presentation,
            active=transfer.active,
        )
        self.set_visualizer_double_click_admission(
            transfer.double_click_admission
        )
        self.set_visualizer_middle_click_admission(
            transfer.middle_click_admission
        )
        self.set_visualizer_volume_wheel_handler(transfer.volume_wheel_handler)

    def _display_device_pixel_ratio(self) -> float:
        ratio = float(self._window.devicePixelRatio())
        return ratio if math.isfinite(ratio) and ratio > 0.0 else 1.0

    def apply_visualizer_presentation(
        self,
        presentation: ResolvedVisualizerPresentation,
        *,
        active: bool = True,
    ) -> None:
        """Apply one immutable geometry/style record to shell, clip, and GL."""

        if not self._readiness.admission_open:
            raise RuntimeError("Quick scene admission is closed")
        if not isinstance(presentation, ResolvedVisualizerPresentation):
            raise TypeError("visualizer presentation must already be resolved")
        if self._custom_layout_session is not None and not self._custom_layout_fullscreen:
            # Runtime publications remain truth for style/fade/content metrics;
            # CUSTOM contributes only its relative working size and position.
            self._custom_layout_visualizer_baseline = presentation
        self._apply_visualizer_presentation_items(presentation, active=active)
        self._sync_custom_layout_visualizer()

    def _apply_visualizer_presentation_items(
        self,
        presentation: ResolvedVisualizerPresentation,
        *,
        active: bool,
    ) -> None:
        """Project one resolved record without recursively resyncing CUSTOM state."""

        item = self._ensure_visualizer_items()
        loader = self._visualizer_loader
        root = self._visualizer_root
        if loader is None or root is None:
            raise RuntimeError("visualizer presentation ownership is incomplete")

        # The card is drawn on whole device pixels (1C.4): its frame then has no edge pixel that is part frame, part
        # content. The record stays exact; the content moves rigidly with the drawn card (at most half a pixel).
        outer_x, outer_y, outer_width, outer_height = resolve_card_drawn_rect(presentation)
        drawn_rect = QRectF(outer_x, outer_y, outer_width, outer_height)
        # Steady publications (~90 Hz) usually carry an equal record. The
        # retained item's record plus the live shell geometry/visibility are the
        # only "already applied" truth (no parallel cache): CUSTOM sync can move
        # the loader and retire/transfer paths can clear presentationActive
        # without changing the record, so both are read back, not assumed.
        if (
            item.presentation == presentation
            and bool(root.property("presentationActive")) == bool(active)
            and loader.x() == outer_x
            and loader.y() == outer_y
            and loader.width() == outer_width
            and loader.height() == outer_height
            and root.x() == 0.0
            and root.y() == 0.0
            and root.width() == outer_width
            and root.height() == outer_height
            and root.property("drawnCardRect") == drawn_rect
        ):
            return
        root.setProperty("pixelRatio", float(presentation.dpr))
        loader.setX(outer_x)
        loader.setY(outer_y)
        loader.setWidth(outer_width)
        loader.setHeight(outer_height)
        root.setX(0.0)
        root.setY(0.0)
        root.setWidth(outer_width)
        root.setHeight(outer_height)
        # Edit's outline and handles sit on the drawn card, from this one resolution (1C.4).
        root.setProperty("drawnCardRect", drawn_rect)
        # A card that is the display holds its place under pixel shift (1D.13): set with the record, before the
        # item takes it, so the card is never drawn shifted off the display's edges.
        scene_root = self._scene_root
        held = card_is_the_display(presentation)
        if scene_root is not None and bool(scene_root.property("visualizerCardIsTheDisplay")) != held:
            scene_root.setProperty("visualizerCardIsTheDisplay", held)
        # The scene fade reaches the item with the record, in one sync: the item's sync (the native route's, at once)
        # draws the record under the scene opacity it comes with, never the new opacity against the old record.
        root.setProperty("authoredSceneOpacity", presentation.scene_fade)
        scene_opacity = root.property("sceneOpacity")
        item.set_presentation(presentation, scene_opacity=1.0 if scene_opacity is None else float(scene_opacity))
        self.resolve_visualizer_framed_view(presentation)

        style = presentation.shell_style
        root.setProperty(
            "cardShellEnabled",
            presentation.shell_policy is VisualizerShellPolicy.CARD,
        )
        root.setProperty(
            "cardBackgroundColor",
            self._color_from_style(style["background_color"]),
        )
        self._project_visualizer_normal_surface()
        root.setProperty(
            "cardBorderColor",
            self._color_from_style(style["border_color"]),
        )
        root.setProperty("cardBorderWidth", presentation.border_width)
        # Visibility/width can change independently of the style override.
        self._on_surface_demand_changed()
        root.setProperty(
            "cardCornerRadius",
            float(style["corner_radius"]),
        )
        root.setProperty(
            "cardShadowEnabled",
            bool(style["shadow_enabled"]),
        )
        root.setProperty(
            "cardShadowColor",
            self._color_from_style(style["shadow_color"]),
        )
        root.setProperty(
            "cardShadowBlur",
            float(style["shadow_blur"]),
        )
        shadow_offset = style["shadow_offset"]
        root.setProperty("cardShadowOffsetX", float(shadow_offset[0]))
        root.setProperty("cardShadowOffsetY", float(shadow_offset[1]))
        root.setProperty(
            "cardShadowSpread",
            float(style["shadow_spread"]),
        )
        shadow_extensions = style["shadow_extensions"]
        root.setProperty("cardShadowExtendLeft", float(shadow_extensions[0]))
        root.setProperty("cardShadowExtendTop", float(shadow_extensions[1]))
        root.setProperty("cardShadowExtendRight", float(shadow_extensions[2]))
        root.setProperty("cardShadowExtendBottom", float(shadow_extensions[3]))
        # The full-display overlays' own cards (1D.2): the widget cards' chrome, which a display style may have kept
        # out of the frame (``overlay_chrome``); otherwise the frame's own, exactly as before.
        chrome = presentation.overlay_chrome
        overlay_border_width = float(chrome.get("border_width", presentation.border_width))
        root.setProperty("overlayCardBorderWidth", overlay_border_width)
        # An overlay card that draws no border (Widget Themes' Borderless) is rounder, as Settings is under Borderless
        # Settings: one source, ``borderless_corner_radius``. The card's own frame keeps its corner.
        # Whether the card has a border is the widget theme's colour (carried as the record's chrome), never the
        # frame's: a frame under Hide Borders is not the card the overlays draw.
        overlay_border_color = self._color_from_style(chrome.get("border_color", style["border_color"]))
        root.setProperty("overlayCardBorderColor", overlay_border_color)   # drawn with the colour it is judged by
        overlay_borderless = overlay_border_width <= 0.0 or overlay_border_color.alpha() == 0
        root.setProperty("overlayCardCornerRadius", borderless_corner_radius(
            float(chrome.get("corner_radius", style["corner_radius"])), overlay_borderless))
        root.setProperty("overlayCardShadowEnabled", bool(chrome.get("shadow_enabled", style["shadow_enabled"])))
        root.setProperty("overlayCardShadowBlur", float(chrome.get("shadow_blur", style["shadow_blur"])))
        overlay_offset = chrome.get("shadow_offset", shadow_offset)
        root.setProperty("overlayCardShadowOffsetX", float(overlay_offset[0]))
        root.setProperty("overlayCardShadowOffsetY", float(overlay_offset[1]))
        root.setProperty("presentationActive", bool(active))

    def set_visualizer_camera_reset_available(self, available: bool) -> None:
        """Mode-admission edge, retained even before lazy Visualizer creation."""
        self._visualizer_camera_reset_available = bool(available)
        if self._visualizer_root is not None:
            self._visualizer_root.setProperty("cameraResetAvailable", bool(available))

    def set_visualizer_studio_rotate_glyphs(self, studio: bool, rotate: bool) -> None:
        """Mode-edge capabilities for the ordinary and expanded card's single control row."""
        next_values = bool(studio), bool(rotate)
        if (self._visualizer_studio_glyph_available,
                self._visualizer_content_rotate_glyph_available) == next_values:
            return
        self._visualizer_studio_glyph_available, self._visualizer_content_rotate_glyph_available = next_values
        root = self._visualizer_root
        if root is not None:
            root.setProperty("studioGlyphAvailable", next_values[0])
            root.setProperty("contentRotateGlyphAvailable", next_values[1])

    def set_visualizer_display_transfer_available(self, left: bool, right: bool) -> None:
        value = bool(left), bool(right)
        if value == self._visualizer_display_transfer_available:
            return
        self._visualizer_display_transfer_available = value
        if self._visualizer_root is not None:
            self._visualizer_root.setProperty("displayTransferLeftAvailable", value[0])
            self._visualizer_root.setProperty("displayTransferRightAvailable", value[1])

    def set_visualizer_expand_glyph(self, available: bool, expanded: bool, *,
                                    sides: tuple[bool, bool] = (False, False)) -> None:
        """Project the Expanded Visualizer glyphs (offered, and which direction), including for lazy roots.

        The card's own display's glyph is the Up arrow (the Down arrow, its collapse, while expanded). ``sides``
        (plan 1B.12, relative form): whether a display lies to the left and to the right of this display, so the row
        also offers the up-left and the up-right glyph ("full display on the display to the left / right"; while
        expanded they move the view there). Published by the takeover coordinator at its event edges only; the QML
        glyphs draw and report presses.
        """
        value = bool(available), bool(expanded)
        offered = bool(sides[0]), bool(sides[1])
        if value == self._visualizer_expand_glyph and offered == self._visualizer_expand_sides:
            return
        self._visualizer_expand_glyph = value
        self._visualizer_expand_sides = offered
        if self._visualizer_root is not None:
            self._visualizer_root.setProperty("expandGlyphAvailable", value[0])
            self._visualizer_root.setProperty("expandedDisplay", value[1])
            self._visualizer_root.setProperty("expandLeftAvailable", offered[0])
            self._visualizer_root.setProperty("expandRightAvailable", offered[1])

    @property
    def visualizer_expand_glyph(self) -> tuple[bool, bool]:
        return self._visualizer_expand_glyph

    @property
    def visualizer_expand_sides(self) -> tuple[bool, bool]:
        """(up-left offered, up-right offered): a display to the left / right of this one (plan 1B.12)."""
        return self._visualizer_expand_sides

    def set_ordinary_widgets_covered(self, covered: bool, *, fade_s: float = 0.0) -> bool:
        """Cover (fade out, then hide) or uncover this display's ordinary widget lanes (Expanded Visualizer, M3).

        A display-local transient visual policy, never a lifetime signal: every retained root, model, provider,
        lease and binding stays exactly as it is (no family is retired or rebuilt, ``widgets.<id>.enabled`` and
        layout slots are untouched), so collapsing returns every widget exactly as it was. The OSD foreground lane,
        the Visualizer card and its shadow are outside it. ``fade_s`` 0 snaps; otherwise QML fades over it. Called by
        the takeover coordinator at its event edges only. Work under the lanes suspends with the cover through the
        ordinary host (``OrdinaryWidgetPresentationHost.set_ordinary_widgets_covered``): draw-only cadence, and a
        provider's cadence through its reusable stop and start (the lease and binding stay). Returns
        whether anything changed; a retired or closing scene changes nothing.
        """

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        covered = bool(covered)
        fade = float(fade_s)
        fade_ms = int(round(fade * 1000.0)) if math.isfinite(fade) and fade > 0.0 else 0
        if bool(root.property("ordinaryWidgetsCovered")) == covered:
            return False
        # The fade length first, so the Behavior that sees the new cover uses it (0 bypasses it and stops a fade
        # already running).
        root.setProperty("ordinaryWidgetsCoverFadeMs", fade_ms)
        root.setProperty("ordinaryWidgetsCovered", covered)
        # The same edge pauses (resumes) the presentation-only work beneath the lanes (plan 01 M3, Suspension):
        # a covered Clock stops ticking and refresh glyphs stop animating; providers and models run on.
        host = self._ordinary_widget_host
        if host is not None:
            host.set_ordinary_widgets_covered(covered)
        return True

    def set_ordinary_widgets_held(self, held: bool) -> bool:
        """The pause owner's hidden-work rule on this display's widget work: paused for any reason, or the displays
        off (``PauseState.work_held``, ``DisplayManager._project_widget_work_held``).

        No visual change: the widgets stay drawn under the PAUSED dim, retained and live. The ordinary host's
        suspension edge, the one the Expanded Visualizer cover drives, stops their draw-only cadences and provider
        cadences while either holds (``OrdinaryWidgetPresentationHost.set_ordinary_widgets_held``). A host created
        later inherits it. Returns whether anything changed."""

        held = bool(held)
        if held == self._ordinary_widgets_held:
            return False
        self._ordinary_widgets_held = held
        host = self._ordinary_widget_host
        if host is not None:
            host.set_ordinary_widgets_held(held)
        self._sync_overlay_stats_reading()
        return True

    def set_hover_edit_held(self, held: bool) -> bool:
        """Edit is refused (paused, or the displays off; ``DisplayManager._layout_edit_refused``): the cards' and the
        Visualizer's hover Edit glyphs and the Visualizer's Rotate fade out, so none offers a click that does nothing.
        A host or Visualizer bound later inherits it. Returns whether anything changed."""

        held = bool(held)
        if held == self._hover_edit_held:
            return False
        self._hover_edit_held = held
        host = self._ordinary_widget_host
        if host is not None:
            host.set_hover_edit_held(held)
        root = self._visualizer_root
        if root is not None and _qobject_is_alive(root):
            root.setProperty("hoverEditHeld", held)
        return True

    @property
    def ordinary_widgets_held(self) -> bool:
        return self._ordinary_widgets_held

    def set_settings_paused_opacity(self, opacity: float) -> bool:
        """The open Settings session's PAUSED overlay on this display at ``opacity`` (operator, 6 Dec: a full dim behind
        a bold centred PAUSED). Purely visual and input-transparent, with no fade of its own: the display manager's
        coordinated fades write it frame by frame (``DisplayManager._fade_settings_paused`` and the exit's reveal).
        Returns whether anything changed; a retired or closing scene changes nothing."""

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        clamped = max(0.0, min(1.0, float(opacity)))
        prior = float(root.property("settingsPausedOpacity") or 0.0)
        if prior == clamped:
            return False
        root.setProperty("settingsPausedOpacity", clamped)
        return True

    def set_paused_glow_factor(self, factor: float) -> bool:
        """The PAUSED glow's pulse on this display at ``factor`` 0-1 (design decision 13): the display manager's pulse
        writes it frame by frame, after the dim's fade in when pausing and before its fade out when resuming. Returns
        whether anything changed; a retired or closing scene changes nothing."""

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        clamped = max(0.0, min(1.0, float(factor)))
        if float(root.property("pausedGlowFactor") or 0.0) == clamped:
            return False
        root.setProperty("pausedGlowFactor", clamped)
        return True

    def set_paused_look(self, look: object) -> bool:
        """The PAUSED indicator's look (``rendering.quick.paused_look.PausedLook``) on this display. Re-callable: only a
        changed property is written. Returns True when the look is applied (whether or not a property changed), False for
        a closed admission (a retired or closing scene): the HUD presentation's answer convention."""

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        from PySide6.QtGui import QColor

        def color(rgba) -> QColor:
            return QColor(int(rgba[0]), int(rgba[1]), int(rgba[2]), int(rgba[3]))

        values = {
            "pausedTextColor": color(look.text_color), "pausedTextOpacity": float(look.text_opacity),
            "pausedFontFamily": str(look.font_family), "pausedFontSize": int(look.font_size),
            "pausedBorderEnabled": bool(look.border_enabled),
            "pausedBorderScale": bool(look.border_scale_with_resolution),
            "pausedBorderFixedPx": int(look.border_thickness), "pausedBorderColor": color(look.border_color),
            "pausedBorderOpacity": float(look.border_opacity),
            "pausedBorderRadiusPercent": float(look.border_radius), "pausedDimOpacity": float(look.dim_opacity),
            "pausedGlowStrength": float(look.resume_glow),
            "pausedFloatEnabled": bool(look.float_enabled), "pausedFloatSpeed": int(look.float_speed),
            "pausedFloatTrail": int(look.float_trail),
        }
        for name, value in values.items():
            if root.property(name) != value:
                root.setProperty(name, value)
        return True

    def set_overlay_controls(self, controls: tuple[str, ...], tips: Mapping[str, str], look: Any) -> bool:
        """The overlay control glyphs this display draws (the product's set, ``rendering.quick.overlay_controls``),
        their tooltips and their look (``OverlayControlsLook``); written by the display manager with the PAUSED look.
        Returns whether anything changed."""

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        values = {
            "overlayControlIds": [str(control) for control in controls],
            "overlayControlTips": {str(key): str(value) for key, value in tips.items()},
            "overlayControlColor": QColor(*look.color),
            "overlayControlOpacity": float(look.opacity),
        }
        changed = False
        for name, value in values.items():
            if root.property(name) != value:
                root.setProperty(name, value)
                changed = True
        return changed

    def set_overlay_controls_held(self, held: bool) -> bool:
        """Hold the overlay glyphs back (the Settings session's pause); written by the display manager on that reason's
        edges. Returns whether it changed."""

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        value = bool(held)
        if root.property("overlayControlsHeld") == value:
            return False
        root.setProperty("overlayControlsHeld", value)
        return True

    def set_paused_resumable(self, resumable: bool) -> bool:
        """Whether clicking PAUSED would resume (a user or AUTO-PAUSE reason holds and Settings' does not); written by
        the display manager on every pause edge and reason change. Returns whether it changed."""

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        value = bool(resumable)
        if root.property("pausedResumable") == value:
            return False
        root.setProperty("pausedResumable", value)
        return True

    def set_paused_shield(self, up: bool) -> bool:
        """The saver is paused, for any reason: no click, double click or wheel passes through PAUSED to what lies
        beneath (decision 17; the scene's ``pausedShield`` and the window's own gestures, one answer for both). Written
        by the display manager at the pause edge. Returns whether it changed."""

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        value = bool(up)
        if root.property("pausedShielded") == value:
            return False
        root.setProperty("pausedShielded", value)
        self._window.set_paused_shield(value)
        return True

    def _drop_input_at_hand(self) -> None:
        """The window took a press or wheel Qt is about to deliver here (decisions 17 and 20): the scene's topmost
        ``takenInputShield`` takes it and stands down again by itself."""
        root = self._scene_root
        if root is not None and _qobject_is_alive(root):
            root.setProperty("inputTaken", True)

    def set_paused_spot(self, spot: int, opacity: float) -> bool:
        """PAUSED's burn-in spot on this display (0 the centre, 1-4 the quadrant centres; decision 16 of
        ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``) and its own opacity 0-1 during a move's dip; the dim
        keeps the overlay's. Only a changed property is written. Returns whether anything changed; a retired or closing
        scene changes nothing."""

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        changed = False
        for name, value in (("pausedSpot", max(0, min(4, int(spot)))),
                            ("pausedIndicatorOpacity", max(0.0, min(1.0, float(opacity))))):
            if root.property(name) != value:
                root.setProperty(name, value)
                changed = True
        return changed

    def set_paused_float_power(self, on: bool) -> bool:
        """The console displays' power for PAUSED Float (decision 15): off pauses its native tick (no frames while
        dark), on lets it run again. Returns whether anything changed; a retired or closing scene changes nothing."""

        root = self._scene_root
        if root is None or not self._readiness.admission_open or not _qobject_is_alive(root):
            return False
        if bool(root.property("pausedFloatPowerOn")) is bool(on):
            return False
        root.setProperty("pausedFloatPowerOn", bool(on))
        return True

    # ------------------------------------------------- Expanded Visualizer overlays (plan 01 §G, M3b)

    def _project_visualizer_root_property(self, name: str, value: object) -> None:
        root = self._visualizer_root
        if root is not None and _qobject_is_alive(root):
            root.setProperty(name, value)

    def set_visualizer_expanded_overlays_drawn(self, drawn: bool) -> None:
        """Admit (or retire) the full-display overlays: True exactly while the display-wide card is drawn.

        The Visualizer owner calls it at its route's edges only (a committed swap, the fade-through's midpoint, display
        power, retirement). Nothing exists for the overlays while it is False: their QML Loader is inactive, so no
        item, binding, animation or Media subscription.
        """

        drawn = bool(drawn)
        if drawn == self._visualizer_overlays_drawn:
            return
        self._visualizer_overlays_drawn = drawn
        self._project_visualizer_root_property("expandedOverlaysDrawn", drawn)
        self._sync_overlay_stats_reading()

    def set_visualizer_quiet(self, quiet: bool, fade_s: float) -> None:
        """The quiet paused state (Pause_Controls_and_Hidden_Work.md decisions 14 and 22): the Visualizer alone dims, as
        strong as PAUSED does, over ``fade_s`` seconds, or comes back. The card draws it (``quietShade``)."""

        quiet = bool(quiet)
        if quiet == self._visualizer_quiet:
            return
        self._visualizer_quiet = quiet
        self._project_visualizer_root_property("quietFadeMs", round(max(0.0, float(fade_s)) * 1000.0))
        self._project_visualizer_root_property("quiet", quiet)

    @property
    def visualizer_expanded_overlays_drawn(self) -> bool:
        return self._visualizer_overlays_drawn

    def set_visualizer_expanded_overlay_config(self, config: Mapping[str, object]) -> None:
        """Project the overlays' resolved options (once per generation and after a transfer; a QML map)."""

        value = dict(config)
        if value == self._visualizer_overlay_config:
            return
        self._visualizer_overlay_config = value
        self._project_visualizer_root_property("expandedOverlayConfig", value)
        self._project_expanded_osd_placement()

    # The Volume OSD over the expanded card (``fullscreen_overlays.volume_osd``; Fullscreen Edit moves and sizes it).
    VOLUME_OSD_IDENTITY = "system_audio_osd"

    def _expanded_overlay_stage(self) -> QQuickItem | None:
        root = self._visualizer_root
        if root is None or not _qobject_is_alive(root):
            return None
        # Found from the retained root, never through the Loader's ``item`` property: a wrapper reached through that
        # temporary one is invalidated with it, and with it every other holder's wrapper of the stage's children (the
        # Edit layer's Now Playing presentation included; plan 1B.7 d1).
        # A renewal retires the old stage and makes the new one in one call: until the event loop turns, both are
        # children of the root, and the retired one has no parent item any more.
        for stage in root.findChildren(QQuickItem, "expandedVisualizerOverlays"):
            if _qobject_is_alive(stage) and stage.parentItem() is not None:
                return stage
        return None

    def _volume_osd_widget(self):
        host = self._ordinary_widget_host
        if host is None:
            return None
        widget = host.presentation_for_model_identity(self.VOLUME_OSD_IDENTITY)
        return widget if widget is not None and not widget.is_retired and widget.is_qt_alive else None

    def _volume_osd_safe_rect(self, stage: QQuickItem, widget) -> tuple[float, float, float, float] | None:
        """The expanded card's safe area in the OSD's parent coordinates (where its geometry is assigned)."""

        parent = widget.item.parentItem()
        if parent is None:
            return None
        inset = float(stage.property("safeInset") or 0.0)
        safe = stage.mapRectToItem(parent, QRectF(inset, inset, float(stage.property("safeWidth") or 0.0),
                                                   float(stage.property("safeHeight") or 0.0)))
        return (safe.x(), safe.y(), safe.width(), safe.height())

    def _project_expanded_osd_placement(self) -> None:
        """Place the Volume OSD by ``volume_osd`` while the display-wide card is drawn; otherwise as authored.

        Event edges only: the overlays' config (a Save, a Fullscreen Edit draft sample), the overlays' stage
        appearing or going, and the stage reporting its safe area or the OSD lane changing (``volumeOsdPlacement
        Changed``). The OSD's layout keeps assigning its ordinary rectangle; this maps it (``set_display_placement``).
        """

        widget = self._volume_osd_widget()
        if widget is None:
            return
        stage = self._expanded_overlay_stage() if self._visualizer_overlays_drawn else None
        options = self._visualizer_overlay_config.get("volumeOsd") if stage is not None else None
        safe = self._volume_osd_safe_rect(stage, widget) if isinstance(options, Mapping) else None
        if safe is None or safe[2] <= 0.0 or safe[3] <= 0.0:
            widget.set_display_placement(None)
            return
        from core.settings.fullscreen_overlays import volume_osd_rect

        offset_x, offset_y = float(options.get("offsetX", 0.0)), float(options.get("offsetY", 0.0))
        scale = float(options.get("scale", 1.0))

        def placement(authored: OverlayWidgetGeometry) -> OverlayWidgetGeometry:
            return OverlayWidgetGeometry(*volume_osd_rect(
                (authored.x, authored.y, authored.width, authored.height), safe, offset_x, offset_y, scale))

        widget.set_display_placement(placement)

    def _on_expanded_overlays_item_changed(self) -> None:
        # A QML signal's handler: a plain method (never a result Slot). The overlays' stage appeared or went.
        stage = self._expanded_overlay_stage()
        if stage is not None:
            signal = getattr(stage, "volumeOsdPlacementChanged", None)
            if signal is not None and hasattr(signal, "connect"):
                signal.connect(self._on_expanded_osd_placement_changed)
            stats = getattr(stage, "systemStatsShownChanged", None)
            if stats is not None and hasattr(stats, "connect"):
                stats.connect(self._on_overlay_stats_shown_changed)
        self._project_expanded_osd_placement()
        self._sync_overlay_stats_reading()

    def _on_expanded_osd_placement_changed(self) -> None:
        # A QML signal's handler: a plain method.
        self._project_expanded_osd_placement()

    def announce_visualizer_preset(self, name: str, *, reveal: bool = True) -> None:
        """Publish the active preset's display name; ``reveal`` makes it an event the preset toast shows."""

        serial = self._visualizer_overlay_preset[1]
        value = (str(name), serial + 1 if reveal else serial)
        if value == self._visualizer_overlay_preset:
            return
        self._visualizer_overlay_preset = value
        root = self._visualizer_root
        if root is not None and _qobject_is_alive(root):
            root.setProperty("expandedOverlayPresetName", value[0])
            root.setProperty("expandedOverlayPresetSerial", value[1])

    @property
    def visualizer_overlay_preset(self) -> tuple[str, int]:
        return self._visualizer_overlay_preset

    def set_visualizer_overlay_media_model(self, model: QObject | None) -> None:
        """The Media card's model the full-display Now Playing shows, or None."""

        if model is self._visualizer_overlay_media_model:
            return
        self._visualizer_overlay_media_model = model
        self._project_visualizer_root_property("expandedOverlayMediaModel", model)

    @property
    def visualizer_overlay_media_model(self) -> QObject | None:
        return self._visualizer_overlay_media_model

    def set_visualizer_overlay_stats_model(self, model: QObject | None) -> None:
        """The System Stats card's model whose rows stand over the full display, or None (they fade out)."""

        if model is self._visualizer_overlay_stats_model:
            return
        self._visualizer_overlay_stats_model = model
        self._project_visualizer_root_property("expandedOverlayStatsModel", model)
        self._sync_overlay_stats_reading()

    def _on_overlay_stats_shown_changed(self) -> None:
        # A QML signal's handler: a plain method.
        self._sync_overlay_stats_reading()

    def _sync_overlay_stats_reading(self) -> None:
        """The card's model reads on under the cover exactly while its rows are on screen (``set_overlay_shown``): not
        while they are faded out, nor while the saver is paused or the displays are off. Edges only."""

        model = self._visualizer_overlay_stats_model
        if model is not None and (self._ordinary_widgets_held or not self._visualizer_overlays_drawn):
            model = None
        if model is not None:
            stage = self._expanded_overlay_stage()
            if stage is None or not bool(stage.property("systemStatsShown")):
                model = None
        told = self._visualizer_overlay_stats_reading
        if model is told:
            return
        self._visualizer_overlay_stats_reading = model
        for target, shown in ((told, False), (model, True)):
            if target is not None and _qobject_is_alive(target):
                target.set_overlay_shown(shown)

    @property
    def ordinary_widgets_covered(self) -> bool:
        root = self._scene_root
        return bool(root is not None and _qobject_is_alive(root) and root.property("ordinaryWidgetsCovered"))

    def set_visualizer_control_hints_available(self, available: bool) -> None:
        """Project framed-camera capability at mode admission, including lazy roots."""
        self._visualizer_control_hints_available = bool(available)
        if self._visualizer_root is not None:
            self._visualizer_root.setProperty("controlHintsAvailable", bool(available))

    def set_visualizer_control_hint_memory(self, mode_id: str, shown_modes: set[str]) -> None:
        """Project whether ``mode_id``'s control hint has played this session (plan 1D.12 C).

        ``shown_modes`` is the session's one set (shared by every display and runtime generation); the lazy root,
        which is rebuilt, only ever reads a bool from it at mode and admission edges.
        """
        self._visualizer_control_hint_mode = str(mode_id or "")
        self._visualizer_control_hint_shown_modes = shown_modes
        self._project_visualizer_control_hint_shown()

    def _project_visualizer_control_hint_shown(self) -> None:
        root = self._visualizer_root
        if root is None:
            return
        mode = self._visualizer_control_hint_mode
        root.setProperty("controlHintShown", bool(mode) and mode in self._visualizer_control_hint_shown_modes)

    def _on_visualizer_control_hint_revealed(self) -> None:
        """The hint began to play in this display's mode: later visits in that mode stay quiet (plain method)."""
        mode = self._visualizer_control_hint_mode
        if not mode:
            return
        self._visualizer_control_hint_shown_modes.add(mode)
        self._project_visualizer_control_hint_shown()

    def show_visualizer_preparation(self, name: str, share: float) -> None:
        """The card's line and bar while its Visualizer cannot be drawn yet; no name: they fade out as they stand."""
        if name:
            from .widgets.surface_material import surface_text_color

            self._project_visualizer_root_property("preparingTextColor", surface_text_color())
            self._project_visualizer_root_property("preparingName", name)
            self._project_visualizer_root_property("preparingShare", float(share))
        self._project_visualizer_root_property("preparing", bool(name))

    def set_visualizer_presentation_active(self, active: bool) -> None:
        """Change retained presentation visibility without rebuilding it."""

        if not self._readiness.admission_open:
            raise RuntimeError("Quick scene admission is closed")
        if self._visualizer_root is not None:
            self._visualizer_root.setProperty("presentationActive", bool(active))
            self._sync_custom_layout_visualizer()

    def request_visualizer_present(self) -> bool:
        """Mark the retained visualizer item dirty for one retained sync.

        The GUI-side presentation request from ``QuickVisualizerPresentationSync``
        after a NEW logical revision is published to the bridge. ``set_presentation``
        alone only dirties the item when geometry/style change, so successive
        logical revisions at unchanged presentation would never re-run
        ``updatePaintNode`` and the retained node would sync once and then freeze.
        This requests exactly one retained sync opportunity when there is genuinely
        newer state to consume; it owns no clock, cadence, timer or queue. While a
        transition runs on this display the frame is counted into the QML gate, so
        the transition rides it instead of adding unaligned frames of its own.
        """

        item = self._visualizer_item
        if item is None:
            return False
        if self._perf_hud_enabled:
            # The PERF HUD's held texts ride this request (one Qt update timer for both, never a frame of their own).
            self._perf_hud_visualizer_presenting = True
            self._write_perf_hud_text()
        item.update()
        if self._transition_frames_active:
            root = self._scene_root
            if root is not None and _qobject_is_alive(root):
                self._transition_visualizer_frames += 1
                root.setProperty("transitionVisualizerFrames", float(self._transition_visualizer_frames))
        return True

    def drop_visualizer_retained_frame(self) -> bool:
        """Stop drawing the retained visualizer frame at the next sync, keeping its source bound.

        An edge, from the owner of a hidden activation whose target identity is bound later (the engine worker's
        commit reply): the outgoing frame must not stay drawn meanwhile. No clock, cadence, timer or queue.
        """

        item = self._visualizer_item
        if item is None:
            return False
        item.drop_retained_frame()
        return True

    def quiesce_for_retirement(self) -> None:
        """Close state admission; item deletion waits for legal invalidation."""

        if not self._readiness.admission_open:
            return
        self._window.bind_semantic_double_click_hit_test(None)
        self._window.bind_semantic_middle_click_hit_test(None)
        self._window.bind_taken_input_shield(None)
        self._window.bind_plain_orbit_target(None)
        self._visualizer_double_click_admission = None
        self._visualizer_middle_click_admission = None
        self._publish_readiness(admission_open=False)
        item = self._visualizer_item
        if item is not None:
            if _qobject_is_alive(item):
                item.clear_render_source()
            else:
                logger.error(
                    "[QUICK_LIFECYCLE] Visualizer item was already deleted "
                    "before retirement screen=%s",
                    self._window.screen_index,
                )
                self._visualizer_item = None
        self._visualizer_bridge = None
        root = self._visualizer_root
        if root is not None:
            if _qobject_is_alive(root):
                root.setProperty("presentationActive", False)
            else:
                logger.error(
                    "[QUICK_LIFECYCLE] Visualizer root was already deleted "
                    "before retirement screen=%s",
                    self._window.screen_index,
                )
                self._visualizer_root = None
                self._visualizer_content_host = None
        if (
            not self._window.isVisible()
            and not self._window.isSceneGraphInitialized()
        ):
            self._retire_qml_objects()

    def finalize_retirement(self) -> None:
        """Retire QML objects after the window has no live scene graph."""

        if self._readiness.admission_open:
            raise RuntimeError("cannot retire an admitting Quick scene")
        if self._window.isSceneGraphInitialized():
            raise RuntimeError("cannot retire QML objects before scene invalidation")
        self._retire_qml_objects()

    def _native_layer_state(self) -> dict | None:
        background = self._background_item
        if not _qobject_is_alive(background) or background.native_layer is None:
            return None
        return {key: value for key, value in background.native_layer.state().items()
                if key not in ("composite", "mode")}

    def describe_scene_state(self) -> dict[str, object]:
        return {
            "readiness": self._readiness.as_dict(),
            "qml_url": self._factory.qml_url.toLocalFile(),
            "qml_object_name": (
                self._scene_root.objectName() if _qobject_is_alive(self._scene_root) else None
            ),
            "qml_root_alive": _qobject_is_alive(self._scene_root),
            "unexpected_qml_root_loss": bool(self._unexpected_scene_root_loss),
            # N5.2h: the background is the native core's layer; its own state (None: not made, or closed).
            "native_layer": self._native_layer_state(),
            # Diagnostics are observational only. A poisoned retained Qt wrapper
            # must never abort terminal teardown merely because a pre-destruction
            # snapshot tried to inspect it.
            "presentation_image": (
                None
                if not _qobject_is_alive(self._background_item)
                or self._background_item.presentation_image is None
                else self._background_item.presentation_image.describe()
            ),
            "transition_run": (
                None
                if not _qobject_is_alive(self._background_item)
                or self._background_item.transition_run is None
                else {
                    "run_id": self._background_item.transition_run.run_id,
                    "runtime_generation": (
                        self._background_item.transition_run.request.runtime_generation
                    ),
                    "transition_id": (
                        self._background_item.transition_run.request.transition_id
                    ),
                }
            ),
            "last_transition_run_id": self._last_transition_run_id,
            "visualizer": {
                "instantiated": _qobject_is_alive(self._visualizer_item),
                "render_identity": (
                    None
                    if not _qobject_is_alive(self._visualizer_item)
                    or self._visualizer_item.render_identity is None
                    else {
                        "runtime_generation": (
                            self._visualizer_item.render_identity.runtime_generation
                        ),
                        "engine_generation": (
                            self._visualizer_item.render_identity.engine_generation
                        ),
                        "activation_id": (
                            self._visualizer_item.render_identity.activation_id
                        ),
                        "mode_id": self._visualizer_item.render_identity.mode_id,
                    }
                ),
            },
        }

    def set_visualizer_startup_reveal_opacity(self, opacity: float) -> bool:
        """Project the generation startup gate without touching authored fade."""

        clamped = max(0.0, min(1.0, float(opacity)))
        self._visualizer_startup_reveal_opacity = clamped
        root = self._visualizer_root
        if root is None:
            return False
        root.setProperty("startupRevealOpacity", clamped)
        self._project_visualizer_scene_opacity()
        return True

    def _project_visualizer_scene_opacity(self) -> None:
        """Hand the Visualizer item the scene opacity its presentation root resolves (``sceneOpacity``: the authored
        scene fade times the startup reveal gate). The root's chrome fades with it in its own layers; the content host
        carries none of it, so this is how it reaches the content: both drawing paths fold it into the drawn content
        fade (``VisualizerRenderItem.set_scene_opacity``)."""
        root = self._visualizer_root
        item = self._visualizer_item
        if root is None or item is None:
            return
        value = root.property("sceneOpacity")
        item.set_scene_opacity(1.0 if value is None else float(value))

    def _ensure_visualizer_items(self) -> VisualizerRenderItem:
        if self._visualizer_item is not None:
            return self._visualizer_item
        loader = self._visualizer_loader
        if loader is None:
            raise RuntimeError("visualizer loader has retired")
        loader.setProperty("active", True)
        root = loader.property("item")
        if not isinstance(root, QQuickItem):
            raise RuntimeError("VisualizerPresentation.qml did not create a QQuickItem")
        QQmlEngine.setObjectOwnership(
            root,
            QQmlEngine.ObjectOwnership.CppOwnership,
        )
        content_host = root.findChild(QQuickItem, "visualizerContentHost")
        if content_host is None:
            raise RuntimeError("visualizer presentation has no content host")
        item = VisualizerRenderItem(content_host)
        item.set_custom_layout_presentation_authority(
            self._custom_layout_session is not None
        )
        # D10 point 4 (N2.5, NF): the native core's item draws the Visualizer's frames in this content host, on either
        # API. A window the core did not host (the degraded display) gets no route and draws no Visualizer.
        from rendering.quick.visualizer.native_route import attach_native_route

        attach_native_route(item, content_host)
        self._visualizer_root = root
        self._window.watch_plain_orbit_card(root)
        root.setProperty(
            "startupRevealOpacity",
            self._visualizer_startup_reveal_opacity,
        )
        root.setProperty("volumeWheelEnabled", self._custom_layout_session is None)
        root.setProperty("cameraResetAvailable", self._visualizer_camera_reset_available)
        root.setProperty("studioGlyphAvailable", self._visualizer_studio_glyph_available)
        root.setProperty("contentRotateGlyphAvailable", self._visualizer_content_rotate_glyph_available)
        root.setProperty("hoverEditHeld", self._hover_edit_held)
        root.setProperty("displayTransferLeftAvailable", self._visualizer_display_transfer_available[0])
        root.setProperty("displayTransferRightAvailable", self._visualizer_display_transfer_available[1])
        root.setProperty("expandGlyphAvailable", self._visualizer_expand_glyph[0])
        root.setProperty("expandedDisplay", self._visualizer_expand_glyph[1])
        root.setProperty("expandLeftAvailable", self._visualizer_expand_sides[0])
        root.setProperty("expandRightAvailable", self._visualizer_expand_sides[1])
        root.setProperty("controlHintsAvailable", self._visualizer_control_hints_available)
        self._project_visualizer_control_hint_shown()
        hint_revealed = getattr(root, "controlHintRevealed", None)
        if hint_revealed is not None and hasattr(hint_revealed, "connect"):
            hint_revealed.connect(self._on_visualizer_control_hint_revealed)
        root.setProperty("expandedOverlayConfig", self._visualizer_overlay_config)
        root.setProperty("expandedOverlayPresetName", self._visualizer_overlay_preset[0])
        root.setProperty("expandedOverlayPresetSerial", self._visualizer_overlay_preset[1])
        root.setProperty("expandedOverlayMediaModel", self._visualizer_overlay_media_model)
        root.setProperty("expandedOverlayStatsModel", self._visualizer_overlay_stats_model)
        root.setProperty("expandedOverlaysDrawn", self._visualizer_overlays_drawn)
        root.setProperty("expandedOverlayEditing", self._visualizer_overlay_editing)
        root.setProperty("quiet", self._visualizer_quiet)
        if self._input_state is not None:
            self._apply_visualizer_input_state(self._input_state)
        hover_glyph = getattr(root, "hoverEditGlyphRequested", None)
        if hover_glyph is not None and hasattr(hover_glyph, "connect"):
            hover_glyph.connect(
                lambda action: self._publish_hover_edit_glyph(
                    str(action), "spotify_visualizer"
                )
            )
        transfer_hover = getattr(root, "displayTransferHoverChanged", None)
        if transfer_hover is not None and hasattr(transfer_hover, "connect"):
            transfer_hover.connect(self._publish_visualizer_transfer_hover)
        root.presetStepRequested.connect(self.visualizer_preset_step_requested.emit)
        camera_reset = getattr(root, "cameraResetRequested", None)
        if camera_reset is not None and hasattr(camera_reset, "connect"):
            camera_reset.connect(self.visualizer_camera_reset_requested.emit)
        expand_glyph = getattr(root, "expandGlyphRequested", None)
        if expand_glyph is not None and hasattr(expand_glyph, "connect"):
            expand_glyph.connect(self.visualizer_expand_requested.emit)
        expand_to_side = getattr(root, "expandToSideRequested", None)
        if expand_to_side is not None and hasattr(expand_to_side, "connect"):
            expand_to_side.connect(self.visualizer_expand_to_side_requested.emit)
        overlay_transport = getattr(root, "expandedOverlayTransportRequested", None)
        if overlay_transport is not None and hasattr(overlay_transport, "connect"):
            overlay_transport.connect(self.visualizer_overlay_transport_requested.emit)
        overlay_seek = getattr(root, "expandedOverlaySeekRequested", None)
        if overlay_seek is not None and hasattr(overlay_seek, "connect"):
            overlay_seek.connect(self.visualizer_overlay_seek_requested.emit)
        overlay_geometry = getattr(root, "expandedOverlayEditGeometryChanged", None)
        if overlay_geometry is not None and hasattr(overlay_geometry, "connect"):
            overlay_geometry.connect(self._on_expanded_overlay_edit_geometry_changed)
        overlays_loader = root.findChild(QQuickItem, "visualizerExpandedOverlays")
        if overlays_loader is not None:
            # The overlays' stage appearing or going places the Volume OSD over the expanded card (or returns it).
            QObject.connect(overlays_loader, SIGNAL("itemChanged()"), self._on_expanded_overlays_item_changed)
        volume_step_signal = getattr(root, "appVolumeStepRequested", None)
        if volume_step_signal is not None and hasattr(volume_step_signal, "connect"):
            volume_step_signal.connect(self._handle_visualizer_app_volume_step)
        jedi_signal = getattr(root, "jediModeRequested", None)
        if jedi_signal is not None and hasattr(jedi_signal, "connect"):
            jedi_signal.connect(
                lambda trigger: (
                    self._publish_jedi_mode_event(trigger, "visualizer")
                    if self._visualizer_root is not None
                    and bool(self._visualizer_root.property("cardShellEnabled"))
                    else None
                )
            )
        self._visualizer_content_host = content_host
        self._visualizer_item = item
        self._project_visualizer_scene_opacity()
        root.setProperty("perfHudEnabled", self._perf_hud_enabled)
        # Its card material: projected here, then demand (a woken or created backdrop binds
        # it; an existing one is bound directly).
        self._project_visualizer_surface_material()
        owner = self._surface_backdrop_owner
        if owner is not None and not owner.parked:
            root.setProperty("cardSurfaceBackdrop", owner.item)
        self._on_surface_demand_changed()
        self._sync_custom_layout_visualizer()
        # An Edit bound before this root existed reads its envelope from it: the overlay re-reads it at this edge (1C.4).
        overlay = self._custom_layout_overlay
        if overlay is not None and self._custom_layout_session is not None:
            overlay.refresh_content_envelope()
        return item

    @staticmethod
    def _color_from_style(value: object) -> QColor:
        try:
            red, green, blue, alpha = value
            color = QColor(int(red), int(green), int(blue), int(alpha))
        except (TypeError, ValueError):
            color = QColor(value)
        if not color.isValid():
            raise ValueError(f"invalid visualizer shell color: {value!r}")
        return color

    def visible_display_size(self) -> tuple[float, float] | None:
        """The display's exact logical size as the scene is laid out on it: the window's on-desktop rect (R-63 /
        R-192: the monitor, every edge on a whole device pixel), or None before the native window publishes it.

        Qt's screen geometry is a whole number of logical pixels (2560 px at 150 % reads 1707); this is the monitor
        itself (1706.67), which a card on the display's edges must use (1D.2)."""

        rect = self._published_scene_rect()
        return None if rect is None else (float(rect.width()), float(rect.height()))

    def _published_scene_rect(self) -> Any:
        rect = getattr(self._window, "scene_rect", None)
        if rect is None or rect.width() <= 0.0 or rect.height() <= 0.0:
            return None
        return rect

    # The scene lives on the monitor's exact rectangle inside the R-63
    # overscanned window (published by the window once its native rect is
    # known), so wallpaper, startup capture and widgets map 1:1 to monitor
    # pixels. Until then it fills the content item, as before.
    def _sync_root_width(self) -> None:
        if self._scene_root is None:
            return
        rect = self._published_scene_rect()
        if rect is None:
            self._scene_root.setX(0.0)
            self._scene_root.setWidth(self._window.contentItem().width())
        else:
            self._scene_root.setX(rect.x())
            self._scene_root.setWidth(rect.width())

    def _sync_root_height(self) -> None:
        if self._scene_root is None:
            return
        rect = self._published_scene_rect()
        if rect is None:
            self._scene_root.setY(0.0)
            self._scene_root.setHeight(self._window.contentItem().height())
        else:
            self._scene_root.setY(rect.y())
            self._scene_root.setHeight(rect.height())

    def _sync_root_geometry(self, *_args: object) -> None:
        self._sync_root_width()
        self._sync_root_height()

    def _sync_background_width(self) -> None:
        if self._scene_root is not None and self._background_item is not None:
            self._background_item.setWidth(self._scene_root.width())

    def _sync_background_height(self) -> None:
        if self._scene_root is not None and self._background_item is not None:
            self._background_item.setHeight(self._scene_root.height())

    def _trace_surface_event(
        self,
        event: str,
        *,
        probe_frames: int = 0,
        detail: str = "",
    ) -> None:
        """Emit bounded state around events that can plausibly expose a flash."""

        self._surface_event_sequence += 1
        self._surface_probe_frames_remaining = max(
            self._surface_probe_frames_remaining,
            max(0, int(probe_frames)),
        )
        window = self._window
        background = self._background_item
        transition = None if background is None else background.transition_run
        image = None if background is None else background.presentation_image
        layer = None if background is None else background.native_layer
        logger.info(
            "[QUICK_SURFACE] seq=%d event=%s screen=%s generation=%s "
            "visible=%s active=%s exposed=%s sg_initialized=%s "
            "native_layer=%s active_image=%s transition=%s %s",
            self._surface_event_sequence,
            str(event),
            window.screen_index,
            self._readiness.runtime_generation,
            bool(window.isVisible()),
            bool(window.isActive()),
            bool(window.isExposed()),
            bool(self._readiness.scene_graph_initialized),
            "none" if layer is None else ("drawing" if layer.drawing else "not-drawing"),
            None if image is None else image.identity,
            getattr(transition, "run_id", None),
            str(detail or ""),
        )

    def _on_window_active_changed(self) -> None:
        # Passive telemetry only. The former event-driven background redraw on
        # activation was a black-flash experiment that did not improve the
        # focus/menu flash and is removed; the flash lives below the retained
        # scene (native/presentation), not in this item's redraw cadence.
        self._trace_surface_event("window_active_changed", probe_frames=3)

    def _on_window_visible_changed(self) -> None:
        self._trace_surface_event("window_visible_changed", probe_frames=3)

    def _on_context_menu_visibility_changed(self, visible: bool) -> None:
        event = "context_menu_visible" if visible else "context_menu_hidden"
        self._trace_surface_event(event, probe_frames=3)

    def _on_scene_graph_initialized(self) -> None:
        self._publish_readiness(
            scene_graph_initialized=True,
            scene_graph_invalidated=False,
        )
        self._trace_surface_event("scene_graph_initialized", probe_frames=3)

    def _write_perf_hud_text(self) -> None:
        """Write the held PERF HUD texts (GUI thread). Each write is an update request of the scene: Qt starts its
        update-request timer on the first one of a frame, so a write of its own between two visualizer frames begins a
        frame early and the next one waits for the next publication (Layer T, N5.1 Bubble)."""
        pending, self._perf_hud_pending = self._perf_hud_pending, None
        if pending is None:
            return
        scene_text, visualizer_text = pending
        if self._frame_trace is not None:
            self._frame_trace.record(FrameTraceEvent.GUI_PERF_HUD_UPDATE,
                                     screen_index=int(self._window.screen_index))
        root = self._scene_root
        if root is not None:
            root.setProperty("perfHudText", scene_text)
        visualizer_root = self._visualizer_root
        if visualizer_root is not None:
            visualizer_root.setProperty("perfHudText", visualizer_text)

    def _update_perf_hud_on_swap(self) -> None:
        if not self._perf_hud_enabled:
            return
        # While the visualizer presents (a present request since the last swap), the HUD's texts ride its next request
        # (``request_visualizer_present``), never an update request of their own; otherwise they are written here.
        presenting, self._perf_hud_visualizer_presenting = self._perf_hud_visualizer_presenting, False
        if not presenting:
            self._write_perf_hud_text()
        now_ns = time.perf_counter_ns()
        if self._perf_last_swap_ns > 0:
            dt_ms = (now_ns - self._perf_last_swap_ns) / 1_000_000.0
            self._perf_window_dt_max_ms = max(self._perf_window_dt_max_ms, dt_ms)
        self._perf_last_swap_ns = now_ns
        self._perf_window_swaps += 1
        elapsed_ns = now_ns - self._perf_window_started_ns
        if elapsed_ns < 1_000_000_000:
            return
        elapsed_s = max(1.0e-6, elapsed_ns / 1_000_000_000.0)
        scene_fps = self._perf_window_swaps / elapsed_s

        pacer = {}
        provider = self._perf_pacer_state_provider
        if provider is not None:
            try:
                pacer = dict(provider())
            except Exception:
                logger.debug("[PERF_HUD] pacer state unavailable", exc_info=True)
        requested = int(pacer.get("requested_opportunities", 0) or 0)
        issued = int(pacer.get("issued_update_requests", 0) or 0)
        requested_delta = max(0, requested - self._perf_last_pacer_requested)
        issued_delta = max(0, issued - self._perf_last_pacer_issued)
        self._perf_last_pacer_requested = requested
        self._perf_last_pacer_issued = issued
        # Legacy schema only. CHK10 removed the Python deadline pacer, so there
        # is no meaningful deadline-skip percentage to report. Emit -1 rather
        # than a permanently reassuring 0.0% and expose the native Qt animation
        # opportunity/update-request rates explicitly below.
        skip_pct = -1.0
        self._perf_last_pacer_skipped = 0
        native_tick_hz = requested_delta / elapsed_s
        native_update_request_hz = issued_delta / elapsed_s
        target_hz = float(pacer.get("target_hz", 0.0) or 0.0)

        transition = None if self._background_item is None else self._background_item.transition_run
        if transition is None:
            transition_text = (
                f"T idle last={self._perf_last_transition_duration_ms:.0f}ms"
                if self._perf_last_transition_duration_ms > 0.0
                else "T idle"
            )
        else:
            elapsed_transition_ms = max(
                0.0,
                (time.monotonic_ns() - transition.start_ns) / 1_000_000.0,
            )
            target_transition_ms = max(
                0.0,
                (transition.end_ns - transition.start_ns) / 1_000_000.0,
            )
            transition_text = (
                f"T {transition.request.transition_id} "
                f"{elapsed_transition_ms:.0f}/{target_transition_ms:.0f}ms"
            )

        scene_text = (
            f"D{self._window.screen_index} scene {scene_fps:5.1f} fps "
            f"dtmax {self._perf_window_dt_max_ms:5.1f}ms\n"
            f"pacer {target_hz:5.1f}Hz native "
            f"{native_update_request_hz:5.1f}/{native_tick_hz:5.1f}Hz | "
            f"{transition_text}"
        )

        drawn_mode_id, draw_fps, revision_rate, logical_timestamp = self._perf_visualizer_window(elapsed_s)
        age_ms = -1.0
        if logical_timestamp > 0.0:
            age_ms = max(0.0, (authored_now() - logical_timestamp) * 1000.0)
        mismatch_count = (
            0
            if self._visualizer_bridge is None
            else self._visualizer_bridge.presentation_mismatch_count
        )
        age_text = "n/a" if age_ms < 0.0 else f"{age_ms:.0f}ms"
        gpu_ms, gpu_reading = self._perf_gpu_window() if draw_fps > 0.0 else (None, None)
        gpu_text = _perf_gpu_text(gpu_ms, gpu_reading)
        self._perf_hud_pending = (
            scene_text,
            f"{drawn_mode_id or '-'} draw {draw_fps:5.1f} fps\n"
            f"rev {revision_rate:5.1f}/s age {age_text} geom! {mismatch_count}" + (f"\n{gpu_text}" if gpu_text else ""),
        )
        if not presenting:
            self._write_perf_hud_text()

        logger.info(
            "[PERF] [PERF_HUD] screen=%d scene_fps=%.2f dt_max_ms=%.2f "
            "pacer_target_hz=%.3f pacer_skip_pct=%.2f "
            "pacer_native_tick_hz=%.2f pacer_update_request_hz=%.2f "
            "transition=%s viz_mode=%s viz_draw_fps=%.2f viz_revision_hz=%.2f "
            "viz_age_ms=%.2f viz_geometry_mismatches=%d viz_gpu_ms=%s gpu_load_pct=%s gpu_clock_mhz=%s gpu_power_w=%s",
            self._window.screen_index,
            scene_fps,
            self._perf_window_dt_max_ms,
            target_hz,
            skip_pct,
            native_tick_hz,
            native_update_request_hz,
            transition_text.replace(" ", "_"),
            drawn_mode_id or "none",
            draw_fps,
            revision_rate,
            age_ms,
            mismatch_count,
            "na" if gpu_ms is None else f"{gpu_ms:.3f}",
            "na" if gpu_reading is None else f"{gpu_reading.load_pct:.1f}",
            "na" if gpu_reading is None else gpu_reading.clock_mhz,
            "na" if gpu_reading is None or gpu_reading.power_w is None else f"{gpu_reading.power_w:.1f}",
        )

        self._perf_window_started_ns = now_ns
        self._perf_window_swaps = 0
        self._perf_window_dt_max_ms = 0.0

    def _perf_gpu_window(self) -> tuple[float | None, Any]:
        """The HUD second's GPU figures, asked only while a mode is drawn: its GPU ms a frame from the core's own timer,
        and the whole card's reading of the second before (the driver is read on a worker, never here)."""
        from core.gpu_load import text_seconds
        from rendering.native.gpu_timing import mode_ms
        from rendering.quick.bootstrap import window_gpu_samples

        ms, reading = mode_ms(window_gpu_samples(self._window)), _PERF_GPU.reading
        text_seconds.append((ms, reading))
        if not _PERF_GPU.busy:
            _PERF_GPU.busy = True
            try:
                ThreadManager.require_app_shared().submit_io_task(_read_perf_gpu, category="perf_hud.gpu")
            except RuntimeError:                    # the workers are gone: the run ends
                _PERF_GPU.busy = False
        return ms, reading

    def _perf_visualizer_window(self, elapsed_s: float) -> tuple[str | None, float, float, float]:
        """The HUD second's Visualizer reading: the drawn mode, draws/s, revisions/s and the drawn frame's logical
        timestamp. Read once a HUD second (``--perf`` only), never per frame: the native route's own counters, the
        core's draw count of the bound composite and the route's last published revision. The baseline moves every
        second, so a new composite never reads a stale delta."""
        native = None
        item = self._visualizer_item
        route = None if item is None else item.native_route
        if route is not None:
            try:
                native = route.hud_reading()
            except Exception:
                logger.debug("[PERF_HUD] native route reading unavailable", exc_info=True)
        baseline, self._perf_last_native_visualizer = self._perf_last_native_visualizer, native
        if native is None:
            return (None, 0.0, 0.0, 0.0)
        draws = revisions = 0
        if baseline is not None and baseline.composite is native.composite:
            draws = native.draws - baseline.draws
            revisions = native.revision - baseline.revision
        return (native.mode_id, max(0, draws) / elapsed_s, max(0, revisions) / elapsed_s,
                native.logical_timestamp)

    def _trace_render_cycle_boundary(
        self,
        event: FrameTraceEvent,
        *,
        advance_cycle: bool = False,
        timestamp_ns: int | None = None,
    ) -> None:
        """Record one Qt-native scenegraph phase for explicit frame tracing.

        These callbacks are connected with ``Qt.DirectConnection`` and execute on
        Qt Quick's render thread. They are observers only: no logging, no locks,
        no scheduling requests and no product state mutation beyond the local
        diagnostic cycle counter.
        """

        trace = self._frame_trace
        if trace is None:
            return
        if advance_cycle:
            self._frame_trace_render_cycle_sequence += 1
        cycle = self._frame_trace_render_cycle_sequence
        if cycle <= 0:
            # Defensive only: Qt documents beforeFrameBegin as the earliest frame
            # signal, but never merge an unexpected early phase into cycle zero.
            self._frame_trace_render_cycle_sequence = 1
            cycle = 1
        trace.record(
            event,
            screen_index=int(self._window.screen_index),
            revision=int(cycle),
            logical_timestamp_ns=0,
            auxiliary=int(self._window.runtime_generation),
            timestamp_ns=timestamp_ns,
        )

    def _trace_before_frame_begin(self) -> None:
        self._trace_render_cycle_boundary(
            FrameTraceEvent.QUICK_BEFORE_FRAME_BEGIN,
            advance_cycle=True,
        )
        self._frame_trace_native_baseline = None
        self._frame_trace_native_draw_identity = None
        self._trace_capture_native_baseline()

    def _trace_before_synchronizing(self) -> None:
        self._trace_render_cycle_boundary(FrameTraceEvent.QUICK_BEFORE_SYNCHRONIZING)

    def _trace_after_synchronizing(self) -> None:
        self._trace_render_cycle_boundary(FrameTraceEvent.QUICK_AFTER_SYNCHRONIZING)
        # Pick up a source bound between beforeFrameBegin and sync. The native driver draws at beforeRendering.
        self._trace_capture_native_baseline()

    def _trace_before_rendering(self) -> None:
        self._trace_render_cycle_boundary(FrameTraceEvent.QUICK_BEFORE_RENDERING)

    def _trace_before_render_pass_recording(self) -> None:
        self._trace_render_cycle_boundary(
            FrameTraceEvent.QUICK_BEFORE_RENDER_PASS_RECORDING
        )

    def _trace_after_render_pass_recording(self) -> None:
        self._trace_render_cycle_boundary(
            FrameTraceEvent.QUICK_AFTER_RENDER_PASS_RECORDING
        )

    def _trace_native_composite(self) -> Any:
        item = self._visualizer_item
        route = item.native_route if item is not None else None
        return route.trace_composite if route is not None else None

    def _trace_capture_native_baseline(self) -> None:
        composite = self._trace_native_composite()
        baseline = self._frame_trace_native_baseline
        if baseline is not None and baseline[0] is composite:
            return
        status = composite.content_status() if composite is not None else None
        self._frame_trace_native_baseline = (composite, status.draws) if status is not None else None

    def _trace_after_rendering(self) -> None:
        self._trace_render_cycle_boundary(FrameTraceEvent.QUICK_AFTER_RENDERING)
        baseline, self._frame_trace_native_baseline = self._frame_trace_native_baseline, None
        if baseline is None or baseline[0] is not self._trace_native_composite():
            return
        composite, before = baseline
        status = composite.content_status()
        if status is not None and status.draws > before:
            self._frame_trace_native_draw_cycle = self._frame_trace_render_cycle_sequence
            stamp = time.perf_counter_ns()
            self._trace_render_cycle_boundary(FrameTraceEvent.NATIVE_VISUALIZER_DRAW, timestamp_ns=stamp)
            item = self._visualizer_item
            route = item.native_route if item is not None else None
            drawn = composite.trace_identity() if route is not None and status.draws == before + 1 else None
            identity = (route.trace_draw_identity(composite, drawn)
                        if drawn is not None and drawn.draws == status.draws else None)
            if identity is not None and identity.runtime_generation == (int(self._window.runtime_generation) & 0xffffffff):
                self._frame_trace_native_draw_identity = identity
                self._frame_trace.record(FrameTraceEvent.NATIVE_VISUALIZER_LOGICAL_DRAW,
                                         screen_index=int(self._window.screen_index), revision=identity.revision,
                                         logical_timestamp_ns=identity.logical_timestamp_ns,
                                         auxiliary=identity.runtime_generation, timestamp_ns=stamp)

    def _trace_native_visualizer_swap(self) -> None:
        cycle = self._frame_trace_native_draw_cycle
        self._frame_trace_native_draw_cycle = 0
        identity = self._frame_trace_native_draw_identity
        self._frame_trace_native_draw_identity = None
        if cycle > 0 and cycle == self._frame_trace_render_cycle_sequence:
            stamp = time.perf_counter_ns()
            self._trace_render_cycle_boundary(FrameTraceEvent.NATIVE_VISUALIZER_SWAP, timestamp_ns=stamp)
            if identity is not None:
                self._frame_trace.record(FrameTraceEvent.NATIVE_VISUALIZER_LOGICAL_SWAP,
                                         screen_index=int(self._window.screen_index), revision=identity.revision,
                                         logical_timestamp_ns=identity.logical_timestamp_ns,
                                         auxiliary=identity.runtime_generation, timestamp_ns=stamp)

    def _trace_frame_swapped(self) -> None:
        """Record a swap only for a native Visualizer draw completed in this frame (``frameSwapped`` is a
        whole-window boundary: wallpaper transitions and other Quick content swap frames without a Visualizer draw)."""

        if self._frame_trace is None:
            return
        self._trace_native_visualizer_swap()

    def _on_frame_swapped(self) -> None:
        self._update_perf_hud_on_swap()
        # D10, N5.2h: the presented frame and, once the background drew its photo (the native layer's content, or the
        # degraded node), that fact: both reveal inputs, each published once (audit item 1: a frame alone may be black).
        changes: dict[str, bool] = {}
        if not self._readiness.frame_presented:
            changes["frame_presented"] = True
        if not self._readiness.background_drawn:
            background = self._background_item
            if background is not None and _qobject_is_alive(background) and background.background_drawn:
                changes["background_drawn"] = True
        if changes:
            self._publish_readiness(**changes)
        if self._surface_probe_frames_remaining > 0:
            self._surface_probe_frames_remaining -= 1
            self._trace_surface_event(
                "frame_swapped_probe",
                detail=f"remaining={self._surface_probe_frames_remaining}",
            )

    def _on_scene_graph_invalidated(self) -> None:
        self._publish_readiness(
            scene_graph_initialized=False,
            scene_graph_invalidated=True,
        )
        self._trace_surface_event("scene_graph_invalidated", probe_frames=3)
        if not self._readiness.admission_open:
            self._retire_qml_objects()

    def _retire_qml_objects(self) -> None:
        if self._readiness.qml_objects_retired:
            return
        # Retire retained overlay widgets first: each is detached from the host
        # and queued for deletion, so no C++-owned item outlives the display
        # generation or depends on the scene root still being attached.
        self._retire_surface_backdrop()
        if self._ordinary_widget_host is not None:
            self._ordinary_widget_host.retire_all()
        if self._custom_layout_overlay is not None:
            self._custom_layout_overlay.retire()
        if self._context_menu_trace_model is not None:
            try:
                self._context_menu_trace_model.visibilityChanged.disconnect(
                    self._on_context_menu_visibility_changed
                )
            except (RuntimeError, TypeError):
                pass
            self._context_menu_trace_model = None
        self._custom_layout_display_identity = ""
        self._custom_layout_display_origin = QPoint()
        self._custom_layout_session = None
        self._custom_layout_visualizer_baseline = None
        visualizer_item = self._visualizer_item
        if visualizer_item is not None and _qobject_is_alive(visualizer_item):
            # The native route's stream retires and its item goes while the content host and window still live.
            visualizer_item.close_native_route()
        background_item = self._background_item
        if background_item is not None and _qobject_is_alive(background_item):
            # N5.7a: the native background layer's item goes while its window still lives (a no-op where no layer was made: the degraded display).
            background_item.close_native_layer()
        root = self._scene_root
        context = self._context
        # Detach and queue the C++-owned root while every Python child wrapper
        # is still retained. Dropping a Python-created child first can trigger
        # a PySide ownership cascade before the outer QML wrapper is detached.
        if _qobject_is_alive(root):
            root.setParentItem(None)
            root.setParent(None)
            root.deleteLater()
        elif root is not None:
            logger.error(
                "[QUICK_LIFECYCLE] Scene root already deleted during QML retirement screen=%s",
                self._window.screen_index,
            )
        if _qobject_is_alive(context):
            context.deleteLater()
        elif context is not None:
            logger.error(
                "[QUICK_LIFECYCLE] QML context already deleted during retirement screen=%s",
                self._window.screen_index,
            )
        self._scene_root = None
        self._background_item = None
        self._ordinary_widget_host = None
        self._custom_layout_overlay = None
        self._custom_layout_guide_underlay = None
        self._visualizer_item = None
        self._visualizer_bridge = None
        self._visualizer_content_host = None
        self._visualizer_root = None
        self._visualizer_loader = None
        # The full-display overlays' retained inputs die with the scene (never pin another generation's Media model).
        self._visualizer_overlays_drawn = False
        self._visualizer_quiet = False
        self._visualizer_overlay_media_model = None
        self._visualizer_overlay_stats_model = None
        self._sync_overlay_stats_reading()
        self._visualizer_overlay_config = {}
        self._context = None
        self._publish_readiness(
            qml_root_created=False,
            qml_objects_retired=True,
        )

    def _publish_readiness(self, **changes: object) -> None:
        next_state = replace(self._readiness, **changes)
        if next_state == self._readiness:
            return
        self._readiness = next_state
        self.readiness_changed.emit(next_state)
