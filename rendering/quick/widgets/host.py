"""Per-display retained ordinary-widget presentation host.

The host owns creation and retirement of retained Quick presentation items for
one display generation. It is deliberately presentation-only: it imports no
model, service, settings, or QWidget code, and it retains no reference to the
runtime generation beyond the QQuickItems it currently presents. E1 closed the
provider/model/runtime ownership boundary; E3 presentation must not route that
lifetime back through the display scene.

The scene itself stays free of per-widget ``if/elif`` dispatch: the host creates
generic ``OverlayWidget`` roots (an assigned display rectangle, a whole-widget
fade, and a shared card shell) and later family ports compose shell primitives
into each item's content area.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QObject, QPointF, Property, Signal, Slot,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QVector4D
from PySide6.QtQml import QQmlContext
from PySide6.QtQuick import QQuickItem
from shiboken6 import isValid as _is_valid_qobject


def _qobject_is_alive(value: object) -> bool:
    """Return whether a Qt wrapper still owns a live C++ object."""

    if not isinstance(value, QObject):
        return False
    try:
        return bool(_is_valid_qobject(value))
    except (RuntimeError, TypeError):
        return False


# Deliberate destination policy established by F1 Clock and reused by ordinary
# families unless a family owns a real visual distinction.
ORDINARY_CARD_SHADOW_BASE = (4.0, 4.0)
ORDINARY_TEXT_SHADOW_BASE = (2.0, 2.0)


class RefreshTransitionClock(QObject):
    """One bounded refresh-edge presentation clock per retained display.

    Refresh providers remain completely independent.  Their existing BUSY facts
    merely join this one short presentation epoch; no network lifetime, widget
    count, or feed-instance count can lengthen the animation.  Multiple edges
    that arrive while the clock is already running coalesce into that same epoch.
    Idle state owns no timer, poller, animation, or scene invalidation.

    While the display's ordinary widgets are covered (Expanded Visualizer) nobody
    can see a glyph cross-fade, so an edge then starts no epoch: it completes at
    once (phase 1.0) and the glyph simply shows its current state. An epoch
    already running when the cover begins finishes inside the cover's fade-out.
    """

    phaseChanged = Signal()
    epochChanged = Signal()
    activeChanged = Signal()
    DURATION_MS = 240

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._phase = 1.0
        self._epoch = 0
        self._covered = False
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(self.DURATION_MS)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve(QEasingCurve.Type.InOutSine))
        self._animation.valueChanged.connect(self._on_value_changed)
        self._animation.stateChanged.connect(self._on_state_changed)
        self._animation.finished.connect(self._on_finished)

    @Property(float, notify=phaseChanged)
    def phase(self) -> float:
        return self._phase

    @Property(int, notify=epochChanged)
    def epoch(self) -> int:
        return self._epoch

    @Property(bool, notify=activeChanged)
    def active(self) -> bool:
        return self._animation.state() == QAbstractAnimation.State.Running

    def _set_phase(self, value: float) -> None:
        normalized = max(0.0, min(1.0, float(value)))
        if abs(normalized - self._phase) <= 1e-9:
            return
        self._phase = normalized
        self.phaseChanged.emit()

    def _on_value_changed(self, value: object) -> None:
        try:
            self._set_phase(float(value))
        except (TypeError, ValueError):
            self._set_phase(1.0)

    def _on_state_changed(self, current: object, previous: object) -> None:
        if current != previous:
            self.activeChanged.emit()

    def _on_finished(self) -> None:
        self._set_phase(1.0)

    @Slot(result="QVariantMap")
    def begin(self) -> dict[str, object]:
        """Begin one edge epoch, or join the currently active epoch."""

        if self.active:
            return {"epoch": self._epoch, "phase": self._phase}
        if self._covered:
            # Settled at once: no animation (and no per-frame Python) for glyphs nobody can see.
            return {"epoch": self._epoch, "phase": 1.0}
        self._epoch += 1
        self.epochChanged.emit()
        self._set_phase(0.0)
        self._animation.start()
        return {"epoch": self._epoch, "phase": self._phase}

    def set_covered(self, covered: bool) -> None:
        """The display's ordinary widgets are covered (True) or shown again: edges stop (resume) animating."""

        self._covered = bool(covered)

    def stop(self) -> None:
        if self._animation.state() != QAbstractAnimation.State.Stopped:
            self._animation.stop()
        self._set_phase(1.0)


@dataclass(frozen=True)
class OverlayWidgetGeometry:
    """One resolved display-space rectangle for a retained overlay widget."""

    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class OverlayCardStyle:
    """Explicit presentation-only card style for the shared shell.

    Content/background alpha, border alpha and shadow alpha are independent of
    one another and of the whole-widget fade opacity, so each ``QColor`` carries
    its own alpha channel. Shadow offsets are signed so E4 can later orient them
    without changing magnitude.
    """

    shell_enabled: bool = True
    background_color: QColor = field(
        default_factory=lambda: QColor(16, 16, 16, 179)
    )
    border_color: QColor = field(
        default_factory=lambda: QColor(255, 255, 255, 230)
    )
    # Presentation-only fallback mirrors the canonical global card width.
    # Runtime family adapters still project the live Settings-owned value.
    border_width: float = 4.0
    corner_radius: float = 8.0
    # Four radii (top left, top right, bottom right, bottom left) when they may differ; None: ``corner_radius`` on all.
    corner_radii: tuple[float, float, float, float] | None = None
    padding: float = 8.0
    shadow_enabled: bool = True
    shadow_color: QColor = field(default_factory=lambda: QColor(0, 0, 0, 150))
    shadow_blur: float = 18.0
    shadow_offset_x: float = 0.0
    shadow_offset_y: float = 4.0
    shadow_spread: float = 0.0
    shadow_extend_left: float = 0.0
    shadow_extend_top: float = 0.0
    shadow_extend_right: float = 0.0
    shadow_extend_bottom: float = 0.0
    # Surface material (Docs/Architecture/Card_Surface_Materials.md): "normal" is
    # today's fill; anything else samples the display's shared backdrop. The text
    # colour is the legibility layer's reference.
    surface_material: str = "normal"
    # One global branded-header material switch; no family-specific setting.
    border_surface_mode: str = "inherit"
    border_surface_opacity_adjust: float = 0.0
    header_surface_mode: str = "inherit"
    # Only the Media card uses this demand hint; the QML bar receives its mode
    # separately through the existing Media model.
    media_controls_surface_mode: str = "inherit"
    # Explicit child materials (Achievement Pulse's ring and circle) that need the
    # shared backdrop although the card itself may be Normal. Demand only.
    child_surface_modes: tuple[str, ...] = ()
    header_surface_opacity_adjust: float = 0.0
    media_controls_opacity_adjust: float = 0.0
    surface_opacity_adjust: float = 0.0
    surface_text_color: QColor = field(
        default_factory=lambda: QColor(255, 255, 255, 230)
    )
    # Legibility guards: whether a material face holds a contrast floor under its text. The Media bar and the volume
    # track have their own, never the card's (``ui.appearance_roles``).
    guard: bool = True
    header_guard: bool = True
    media_controls_guard: bool = False
    media_volume_guard: bool = False

    @property
    def drawn_corner_radii(self) -> QVector4D:
        return QVector4D(*(self.corner_radii or (self.corner_radius,) * 4))


_CARD_STYLE_BINDINGS: tuple[tuple[str, str], ...] = (
    ("cardShellEnabled", "shell_enabled"),
    ("cardBackgroundColor", "background_color"),
    ("cardBorderColor", "border_color"),
    ("cardBorderWidth", "border_width"),
    ("cardCornerRadius", "corner_radius"),
    ("cardCornerRadii", "drawn_corner_radii"),
    ("cardPadding", "padding"),
    ("cardShadowEnabled", "shadow_enabled"),
    ("cardShadowColor", "shadow_color"),
    ("cardShadowBlur", "shadow_blur"),
    ("cardShadowOffsetX", "shadow_offset_x"),
    ("cardShadowOffsetY", "shadow_offset_y"),
    ("cardShadowSpread", "shadow_spread"),
    ("cardShadowExtendLeft", "shadow_extend_left"),
    ("cardShadowExtendTop", "shadow_extend_top"),
    ("cardShadowExtendRight", "shadow_extend_right"),
    ("cardShadowExtendBottom", "shadow_extend_bottom"),
    ("cardSurfaceMaterial", "surface_material"),
    ("cardBorderSurfaceMode", "border_surface_mode"),
    ("cardBorderSurfaceOpacityAdjust", "border_surface_opacity_adjust"),
    ("cardHeaderSurfaceMode", "header_surface_mode"),
    ("cardHeaderSurfaceOpacityAdjust", "header_surface_opacity_adjust"),
    ("cardSurfaceOpacityAdjust", "surface_opacity_adjust"),
    ("cardSurfaceTextColor", "surface_text_color"),
    ("cardGuard", "guard"),
    ("cardHeaderGuard", "header_guard"),
)


def apply_overlay_card_style(item: QQuickItem, style: OverlayCardStyle) -> None:
    """Project one card style record onto an ``OverlayWidget`` root.

    The one style-to-QML mapping: retained widgets use it, and so does Settings'
    preferred-size measurement, because card padding is part of every card's
    preferred size.
    """

    for property_name, attribute in _CARD_STYLE_BINDINGS:
        value = getattr(style, attribute)
        # Do not cache an old style record: a QML-owned reset or display
        # transfer must reconcile against the actual retained destination.
        if item.property(property_name) == value:
            continue
        if not item.setProperty(property_name, value):
            raise RuntimeError(
                f"OverlayWidget.qml rejected card style property {property_name}"
            )


class RetainedOverlayWidget:
    """One retained ``OverlayWidget`` root with explicit presentation setters."""

    def __init__(
        self,
        item: QQuickItem,
        *,
        shadow_item: QQuickItem | None = None,
        model_identity: str | None = None,
    ) -> None:
        self._item: QQuickItem | None = item
        self._shadow_item: QQuickItem | None = shadow_item
        self._model_identity = str(model_identity or "").strip()
        self._host: OrdinaryWidgetPresentationHost | None = None
        self._retirement_callbacks: list[Callable[[], None]] = []
        self._custom_layout_size_payload_handler: Callable[
            [Mapping[str, object]], None
        ] | None = None
        self._input_state_handler: Callable[[object], bool] | None = None
        # The family's presentation-only pause while its display's ordinary lanes are covered (see
        # ``OrdinaryWidgetPresentationHost.set_ordinary_widgets_covered``); None: nothing to pause.
        self._cover_handler: Callable[[bool], object] | None = None
        self._surface_material = "normal"
        self._surface_materials: frozenset[str] = frozenset()
        self._authored_geometry: OverlayWidgetGeometry | None = None
        self._display_placement: Callable[[OverlayWidgetGeometry], OverlayWidgetGeometry] | None = None
        # A Python presentation wrapper must never outlive its QML-owned C++ root.
        # This event-driven edge has no polling/render cost and follows the widget
        # across display-host transfers because it consults ``self._host`` at the
        # moment destruction occurs.
        item.destroyed.connect(self._on_item_destroyed)
        jedi_signal = getattr(item, "jediModeRequested", None)
        if jedi_signal is not None and hasattr(jedi_signal, "connect"):
            jedi_signal.connect(self._on_jedi_mode_requested)
        edit_signal = getattr(item, "hoverEditGlyphRequested", None)
        if edit_signal is not None and hasattr(edit_signal, "connect"):
            edit_signal.connect(self._on_hover_edit_glyph_requested)

    @property
    def item(self) -> QQuickItem:
        item = self._item
        if item is None:
            raise RuntimeError("retained overlay widget has retired")
        return item

    @property
    def is_retired(self) -> bool:
        return self._item is None

    @property
    def is_qt_alive(self) -> bool:
        """Return whether this retained presentation still owns a live item."""

        return _qobject_is_alive(self._item)

    @property
    def shadow_item(self) -> QQuickItem | None:
        """Return the display-level shadow underlay, when production owns one."""

        return self._shadow_item

    @property
    def model_identity(self) -> str:
        return self._model_identity

    def set_geometry(self, geometry: OverlayWidgetGeometry) -> None:
        """Assign this widget's display-space rectangle (its authored one; a display placement, when set, maps it)."""

        self._authored_geometry = geometry
        placement = self._display_placement
        self._apply_geometry(placement(geometry) if placement is not None else geometry)

    @property
    def authored_geometry(self) -> OverlayWidgetGeometry | None:
        """The rectangle the layout last assigned (before any display placement)."""

        return self._authored_geometry

    def set_display_placement(
        self, placement: Callable[[OverlayWidgetGeometry], OverlayWidgetGeometry] | None
    ) -> None:
        """Map the authored rectangle through ``placement`` (None: draw it as authored).

        The expanded Visualizer's Volume OSD placement (``fullscreen_overlays.volume_osd``) uses it while the
        display-wide card is drawn: the layout keeps assigning the ordinary rectangle, which stays the authored one
        (ordinary Edit and CUSTOM never see the placement), and the item draws where the placement puts it.
        """

        self._display_placement = placement
        authored = self._authored_geometry
        if authored is None:
            item = self.item
            authored = OverlayWidgetGeometry(item.x(), item.y(), item.width(), item.height())
            self._authored_geometry = authored
        self._apply_geometry(placement(authored) if placement is not None else authored)

    def _apply_geometry(self, geometry: OverlayWidgetGeometry) -> None:
        item = self.item
        # The retained QQuickItem is the geometry authority.  A refreshed
        # family snapshot must not reassign four unchanged coordinates, while
        # a real axis change (including live CUSTOM resizing) still projects.
        for current, setter, value in (
            (item.x(), item.setX, float(geometry.x)),
            (item.y(), item.setY, float(geometry.y)),
            (item.width(), item.setWidth, float(geometry.width)),
            (item.height(), item.setHeight, float(geometry.height)),
        ):
            if current != value:
                setter(value)

    def set_fade_opacity(self, opacity: float) -> None:
        """Set the whole-widget authored fade (root opacity), clamped to [0, 1]."""

        # Always written: a card may animate it (the Volume OSD), and what it reads then is where the animation is, not
        # where it goes. The card itself ignores a value it already has.
        self.item.setProperty("fadeOpacity", max(0.0, min(1.0, float(opacity))))

    def set_startup_reveal_opacity(self, opacity: float) -> None:
        """Set the independent generation-scoped startup visibility gate."""

        clamped = max(0.0, min(1.0, float(opacity)))
        item = self.item
        if item.property("startupRevealOpacity") != clamped:
            item.setProperty("startupRevealOpacity", clamped)

    def set_working_visible(self, visible: bool) -> None:
        """Apply transient CUSTOM visibility without rewriting authored fade."""

        item = self.item
        normalized = bool(visible)
        if item.property("workingVisible") != normalized:
            item.setProperty("workingVisible", normalized)

    def set_card_style(self, style: OverlayCardStyle) -> None:
        """Apply one immutable card style record to the shared shell."""

        apply_overlay_card_style(self.item, style)
        self._surface_material = str(style.surface_material)
        # A separately selected header or Media bar material also needs the
        # existing shared backdrop when its parent card happens to be Normal.
        demanded = [self._surface_material, style.header_surface_mode, style.media_controls_surface_mode,
                    *style.child_surface_modes]
        # A material border cannot need the backdrop if its shell or stroke is
        # absent. In particular, Normal + a 0 px explicit Glass border stays dormant.
        if style.shell_enabled and style.border_width > 0.0:
            demanded.append(style.border_surface_mode)
        self._surface_materials = frozenset(
            material for material in demanded if material not in {"normal", "inherit", "theme"}
        )
        host = getattr(self, "_host", None)
        if host is not None:
            host._note_surface_demand()

    @property
    def surface_material(self) -> str:
        return self._surface_material

    @property
    def surface_materials(self) -> frozenset[str]:
        """Shared backdrop demand, including independently styled child surfaces."""
        return self._surface_materials

    def set_custom_layout_size_payload_handler(
        self,
        handler: Callable[[Mapping[str, object]], None] | None,
    ) -> None:
        """Register a presentation-only family payload projector for CUSTOM preview."""

        self._custom_layout_size_payload_handler = handler

    def apply_custom_layout_size_payload(
        self,
        payload: Mapping[str, object],
    ) -> None:
        """Project Python-owned working size values onto the retained family model."""

        handler = self._custom_layout_size_payload_handler
        if handler is not None:
            handler(dict(payload))

    def add_retirement_callback(self, callback: Callable[[], None]) -> None:
        """Run ``callback`` exactly once before the retained item is detached."""

        if self._item is None:
            callback()
            return
        if callback not in self._retirement_callbacks:
            self._retirement_callbacks.append(callback)

    def set_cover_handler(self, handler: Callable[[bool], object] | None) -> None:
        """Bind the family's work suspension for its display: the Expanded Visualizer's cover, or the saver paused.

        ``handler(True)`` runs at the suspension edge and ``handler(False)`` when it lifts (events, never a timer
        or a poll), and at once when the widget is bound, or transferred, onto a display already suspended. The
        handler stops its family's draw-only cadence (the Clock's tick) or its provider's cadence
        (``rendering.quick.widgets.work_suspension``: a provider shared with an unsuspended display keeps its cadence,
        and one refresh runs at resume if one fell due). Nothing is retired and no model or lease is released
        (operator, 7 Nov: the widgets underneath stay); live edits still apply and render.
        """

        self._cover_handler = handler
        host = self._host
        if handler is not None and host is not None and host._covers(self):
            handler(True)

    def _apply_cover(self, covered: bool) -> None:
        handler = self._cover_handler
        if handler is not None:
            handler(bool(covered))

    def _set_input_state_handler(
        self,
        handler: Callable[[object], bool] | None,
    ) -> None:
        self._input_state_handler = handler

    def _apply_input_state(self, input_state: object) -> bool:
        from rendering.quick.state import QuickInputState

        # Shared visual feedback is independent of family semantic actions.
        # Only the canonical immutable input snapshot can admit it.
        if isinstance(input_state, QuickInputState) and self._item is not None:
            admitted = bool(
                input_state.admission_open
                and not input_state.exiting
                and not input_state.context_menu_active
                and (input_state.interaction_mode_enabled or input_state.ctrl_held)
            )
            item = self._item
            # Input snapshots also carry semantic mouse/key events. They may
            # change without altering ANY glow facts; project only actual
            # differences instead of writing seven QML properties per event.
            for name, value in (
                ("widgetGlowOnHover", input_state.widget_glow_on_hover),
                ("alwaysShowGlyphs", input_state.always_show_glyphs),
                ("widgetGlowOnClick", input_state.widget_glow_on_click),
                ("widgetGlowIntensity", input_state.widget_glow_intensity),
                ("widgetGlowDistance", input_state.widget_glow_distance),
                ("widgetGlowColor", QColor(*input_state.widget_glow_color)),
                ("widgetGlowJediMode", input_state.widget_glow_jedi_mode),
                ("widgetGlowAdmitted", admitted),
            ):
                if item.property(name) != value:
                    item.setProperty(name, value)
            if (
                (not admitted
                 or not input_state.widget_glow_on_click
                 or not bool(item.property("cardShellEnabled")))
                and bool(item.property("widgetGlowClicked"))
            ):
                item.setProperty("widgetGlowClicked", False)
        handler = self._input_state_handler
        return bool(handler is not None and handler(input_state))

    def retire(self) -> bool:
        """Retire through the host that currently owns this retained item."""

        host = self._host
        return bool(host is not None and host.retire_widget(self))

    def _on_item_destroyed(self, *_args: object) -> None:
        """Drop this wrapper immediately when Qt destroys its retained root."""

        host = self._host
        if host is not None:
            host._drop_unexpected_destroyed_widget(self)

    def _on_jedi_mode_requested(self, trigger: object = "hover") -> None:
        """Forward one QML interaction edge through the widget's current host."""

        host = self._host
        item = self._item
        if (
            host is not None
            and item is not None
            and bool(item.property("cardShellEnabled"))
        ):
            host._emit_jedi_mode_event(str(trigger or "hover"), self._model_identity)

    def _on_hover_edit_glyph_requested(self, action: object) -> None:
        host = self._host
        if host is not None and self._item is not None:
            host._emit_hover_edit_glyph(str(action), self._model_identity)

    def _retire(self) -> None:
        item = self._item
        shadow_item = self._shadow_item
        self._item = None
        self._shadow_item = None
        self._host = None
        callbacks = self._retirement_callbacks
        self._retirement_callbacks = []
        self._custom_layout_size_payload_handler = None
        self._input_state_handler = None
        self._cover_handler = None
        for callback in callbacks:
            callback()
        if _qobject_is_alive(shadow_item):
            # The underlay references the widget for geometry/style bindings;
            # detach and retire it first so no binding can outlive its source.
            shadow_item.setProperty("sourceWidget", None)
            shadow_item.setParentItem(None)
            shadow_item.setParent(None)
            shadow_item.deleteLater()
        if _qobject_is_alive(item):
            item.setProperty("widgetGlowAdmitted", False)
            # Detach from the scene graph before queuing deletion so retiring one
            # widget never depends on the display generation still being live.
            item.setParentItem(None)
            item.setParent(None)
            item.deleteLater()


class OrdinaryWidgetPresentationHost:
    """Creates/retires retained overlay widgets under one display's scene host."""

    def __init__(
        self,
        *,
        host_item: QQuickItem,
        context: QQmlContext,
        create_overlay_item: Callable[
            [Mapping[str, object], QQmlContext], QQuickItem
        ],
        shadow_host_item: QQuickItem | None = None,
        foreground_host_item: QQuickItem | None = None,
        foreground_shadow_host_item: QQuickItem | None = None,
        create_shadow_item: Callable[
            [Mapping[str, object], QQmlContext], QQuickItem
        ]
        | None = None,
        create_family_item: Callable[
            [str, Mapping[str, object], QQmlContext], QQuickItem
        ]
        | None = None,
        jedi_event_handler: Callable[[str, str], None] | None = None,
        hover_edit_glyph_handler: Callable[[str, str], None] | None = None,
        glyph_capabilities: Callable[[str], tuple[bool, bool, bool] | None] | None = None,
    ) -> None:
        self._host_item: QQuickItem | None = host_item
        self._shadow_host_item: QQuickItem | None = shadow_host_item
        # Foreground OSD uses the same retained owner and lifecycle, but its
        # paint/shadow lanes must exist before the first family is admitted.
        self._foreground_host_item: QQuickItem | None = foreground_host_item
        self._foreground_shadow_host_item: QQuickItem | None = foreground_shadow_host_item
        self._context: QQmlContext | None = context
        self._create_overlay_item = create_overlay_item
        self._create_shadow_item = create_shadow_item
        self._create_family_item = create_family_item
        self._jedi_event_handler = jedi_event_handler
        self._hover_edit_glyph_handler = hover_edit_glyph_handler
        self._glyph_capabilities = glyph_capabilities
        if (shadow_host_item is None) != (create_shadow_item is None):
            raise RuntimeError(
                "ordinary-widget shadow underlay requires both host and factory"
            )
        self._live: list[RetainedOverlayWidget] = []
        self._by_model_identity: dict[str, RetainedOverlayWidget] = {}
        self._input_state: object | None = None
        # CUSTOM Edit is a presentation/input mode, not permission for the
        # underlying widget to keep firing its normal semantic actions. This
        # host-level gate is inherited by current, newly-created and transferred
        # ordinary roots so families do not each reinvent edit suppression.
        self._custom_layout_input_blocked = False
        # Event-bound corruption ledger. An unexpectedly destroyed C++ root is
        # removed immediately from the live maps; CUSTOM close consumes this list
        # and requests one reconstruction from committed truth.
        self._unexpected_qt_deaths: list[str] = []
        # Generation-scoped presentation state.  Remembering this at the host
        # boundary guarantees a family root created after startup priming joins
        # the scene already closed/current, rather than flashing at QML's 1.0
        # default until the coordinator's next animation value arrives.
        self._startup_reveal_opacity = 1.0
        # Card surface materials: the display's shared backdrop item (None while every
        # card is Normal) and the scene owner told when material demand changes.
        self._surface_backdrop: QQuickItem | None = None
        self._surface_demand_listener: Callable[[], None] | None = None
        # Exactly one bounded refresh-edge clock belongs to this display host.
        # Any number of Gmail/Reddit/NEWS/CUSTOM Feed/Games You Follow
        # accessories join it; providers never gain a presentation cadence.
        self._refresh_transition_clock = RefreshTransitionClock(
            host_item if isinstance(host_item, QObject) else None
        )
        # Expanded Visualizer cover (plan 01 M3): the scene controller's one edge. QML fades the lanes; this host
        # pauses the presentation-only cadence beneath them (bound cover handlers, the refresh-edge clock).
        self._ordinary_widgets_covered = False
        # The pause owner's paused state (step 13.3): the same suspension, with the lanes left drawn.
        self._ordinary_widgets_held = False
        # Paused or the displays off: Edit is refused, so the cards' hover Edit glyphs fade out (``set_hover_edit_held``).
        self._hover_edit_held = False
        self._retired = False

    @property
    def is_retired(self) -> bool:
        return self._retired

    @property
    def live_count(self) -> int:
        return len(self._live)

    @property
    def surface_materials(self) -> frozenset[str]:
        """Non-Normal materials of the live cards (edge-maintained, no scene scan)."""

        return frozenset(
            material for widget in self._live if widget.is_qt_alive
            for material in widget.surface_materials
        )

    def set_surface_demand_listener(self, listener: Callable[[], None] | None) -> None:
        """One owner (the scene controller) told when the material set may have changed."""

        self._surface_demand_listener = listener

    def _note_surface_demand(self) -> None:
        listener = self._surface_demand_listener
        if listener is not None and not self._retired:
            listener()

    def set_surface_backdrop(self, backdrop: QQuickItem | None) -> None:
        """Bind (or unbind) the shared backdrop on every live card; edge-level only."""

        self._surface_backdrop = backdrop
        for widget in self._live:
            if widget.is_qt_alive:
                widget.item.setProperty("cardSurfaceBackdrop", backdrop)

    @property
    def ordinary_widgets_covered(self) -> bool:
        return self._ordinary_widgets_covered

    @property
    def ordinary_widgets_held(self) -> bool:
        return self._ordinary_widgets_held

    @property
    def work_suspended(self) -> bool:
        """The display's ordinary widget work is suspended: its lanes are covered, or the work is held (the saver is
        paused, or the displays are off)."""
        return self._ordinary_widgets_covered or self._ordinary_widgets_held

    def set_ordinary_widgets_covered(self, covered: bool) -> bool:
        """Pause (or resume) presentation-only work under the display's covered ordinary lanes.

        Called by ``QuickSceneController.set_ordinary_widgets_covered`` at the takeover's cover edges only. With
        ``set_ordinary_widgets_held`` it drives the one suspension edge (``_set_work_suspended``). Nothing is
        retired, rebuilt or re-admitted: on uncover every widget resumes from its live state (a Clock publishes the
        current time before the lanes start fading back in). Returns whether anything changed.
        """

        covered = bool(covered)
        if self._retired or covered == self._ordinary_widgets_covered:
            return False
        suspended = self.work_suspended
        self._ordinary_widgets_covered = covered
        self._set_work_suspended(suspended)
        return True

    def set_ordinary_widgets_held(self, held: bool) -> bool:
        """Paused, or the displays off (``QuickSceneController.set_ordinary_widgets_held``): the same suspension
        edge as the cover, with the lanes left drawn (the widgets stay visible under the PAUSED dim, and a live
        Settings edit still applies and renders its frame). Returns whether anything changed."""

        held = bool(held)
        if self._retired or held == self._ordinary_widgets_held:
            return False
        suspended = self.work_suspended
        self._ordinary_widgets_held = held
        self._set_work_suspended(suspended)
        return True

    def _set_work_suspended(self, was_suspended: bool) -> None:
        """The one suspension edge (step 13.4): each ordinary widget's bound cover handler runs (the OSD's foreground
        lane is outside it) and refresh edges stop animating (``set_cover_handler`` says what a handler stops)."""

        suspended = self.work_suspended
        if suspended == was_suspended:
            return
        clock = self._refresh_transition_clock
        if clock is not None:
            clock.set_covered(suspended)
        for widget in tuple(self._live):
            if self._in_cover_lane(widget):
                widget._apply_cover(suspended)

    def _in_cover_lane(self, widget: RetainedOverlayWidget) -> bool:
        """Whether a widget paints in the ordinary lane the cover fades (everything but the foreground OSD)."""

        if widget.is_retired:
            return False
        foreground = self._foreground_host_item
        return foreground is None or widget.item.parentItem() is not foreground

    def _covers(self, widget: RetainedOverlayWidget) -> bool:
        return self.work_suspended and self._in_cover_lane(widget)

    @property
    def refresh_transition_clock(self) -> RefreshTransitionClock:
        clock = self._refresh_transition_clock
        if self._retired or clock is None:
            raise RuntimeError("ordinary-widget refresh transition clock has retired")
        return clock

    def create_widget(
        self,
        *,
        object_name: str | None = None,
        model_identity: str | None = None,
        geometry: OverlayWidgetGeometry | None = None,
        fade_opacity: float | None = None,
        card_style: OverlayCardStyle | None = None,
    ) -> RetainedOverlayWidget:
        """Create one retained overlay widget under this display's host item."""

        if self._retired:
            raise RuntimeError("ordinary-widget presentation host has retired")
        host_item = self._host_item
        context = self._context
        if host_item is None or context is None:
            raise RuntimeError("ordinary-widget presentation host is incomplete")

        initial: dict[str, object] = {}
        if object_name is not None:
            initial["objectName"] = str(object_name)
        item = self._create_overlay_item(initial, context)
        return self._adopt_item(
            item,
            host_item=host_item,
            model_identity=model_identity,
            geometry=geometry,
            fade_opacity=fade_opacity,
            card_style=card_style,
        )

    def create_family_widget(
        self,
        family_id: str,
        *,
        initial_properties: Mapping[str, object] | None = None,
        object_name: str | None = None,
        model_identity: str | None = None,
        geometry: OverlayWidgetGeometry | None = None,
        fade_opacity: float | None = None,
        card_style: OverlayCardStyle | None = None,
    ) -> RetainedOverlayWidget:
        """Create one registered family component under this display host."""

        if self._retired:
            raise RuntimeError("ordinary-widget presentation host has retired")
        host_item = self._host_item
        context = self._context
        creator = self._create_family_item
        if host_item is None or context is None:
            raise RuntimeError("ordinary-widget presentation host is incomplete")
        if creator is None:
            raise RuntimeError("ordinary-widget family factory is unavailable")

        initial = dict(initial_properties or {})
        if object_name is not None:
            initial["objectName"] = str(object_name)
        item = creator(str(family_id), initial, context)
        # Bind any *parentless* QObject model passed as an initial property
        # (e.g. clockModel) to the item's lifetime. The item is retired with
        # deleteLater() — its real destruction is deferred to a later event-loop
        # turn — while a Python-owned parentless model is deleted synchronously
        # the moment its Python owner drops. That left the still-live item's
        # bindings to re-evaluate against a now-null model during retirement (the
        # Clock `Cannot read property '...' of null` storm). Parenting the model
        # to the item makes it outlive the item's binding teardown and die with
        # the item, after those bindings are gone. Models that already have a
        # parent (e.g. a generation-scoped window that also carries the runtime
        # generation their neutral service reads) are left untouched.
        if isinstance(item, QQuickItem):
            for value in initial.values():
                if (
                    isinstance(value, QObject)
                    and value is not item
                    and value.parent() is None
                ):
                    try:
                        value.setParent(item)
                    except (RuntimeError, TypeError):
                        pass
        return self._adopt_item(
            item,
            host_item=self._paint_host_for_identity(model_identity),
            model_identity=model_identity,
            geometry=geometry,
            fade_opacity=fade_opacity,
            card_style=card_style,
        )

    def _paint_host_for_identity(self, identity: str | None) -> QQuickItem:
        """Select only the OSD's foreground lane, with one common lifecycle owner."""
        if str(identity or "") == "system_audio_osd" and self._foreground_host_item is not None:
            return self._foreground_host_item
        if self._host_item is None:
            raise RuntimeError("ordinary presentation host is incomplete")
        return self._host_item

    def _shadow_host_for_identity(self, identity: str | None) -> QQuickItem | None:
        if str(identity or "") == "system_audio_osd" and self._foreground_shadow_host_item is not None:
            return self._foreground_shadow_host_item
        return self._shadow_host_item

    def _adopt_item(
        self,
        item: QQuickItem,
        *,
        host_item: QQuickItem,
        model_identity: str | None,
        geometry: OverlayWidgetGeometry | None,
        fade_opacity: float | None,
        card_style: OverlayCardStyle | None,
    ) -> RetainedOverlayWidget:
        """Adopt one factory-created item into this display generation."""

        if not isinstance(item, QQuickItem):
            raise RuntimeError("overlay widget factory did not create a QQuickItem")
        # Stamp both visibility authorities before the item joins the scene.
        # The generation startup gate closes cold/replacement admission, while
        # an explicit family-authored initial fade (Steam starts at 0) must also
        # be installed before parenting so no retained root can spend even one
        # synchronized frame at OverlayWidget.qml's default opacity of 1.0.
        if not item.setProperty(
            "startupRevealOpacity", float(self._startup_reveal_opacity)
        ):
            item.deleteLater()
            raise RuntimeError(
                "OverlayWidget.qml rejected startupRevealOpacity projection"
            )
        if fade_opacity is not None:
            initial_fade = max(0.0, min(1.0, float(fade_opacity)))
            if not item.setProperty("fadeOpacity", initial_fade):
                item.deleteLater()
                raise RuntimeError("OverlayWidget.qml rejected fadeOpacity projection")
        capabilities = self._glyph_capabilities(str(model_identity or "")) if self._glyph_capabilities else None
        if capabilities is not None:
            for name, flag in zip(("hoverEditEligible", "hoverRestoreEligible", "hoverRotateEligible"), capabilities):
                if item.property(name) is not None and not item.setProperty(name, bool(flag)):
                    item.deleteLater()
                    raise RuntimeError(f"ordinary glyph capability projection failed: {name}")
        if item.property("hoverEditHeld") is not None and not item.setProperty(
                "hoverEditHeld", bool(self._hover_edit_held)):
            item.deleteLater()
            raise RuntimeError("OverlayWidget.qml rejected hoverEditHeld projection")
        if not item.setProperty(
            "customLayoutInputBlocked", bool(self._custom_layout_input_blocked)
        ):
            item.deleteLater()
            raise RuntimeError(
                "OverlayWidget.qml rejected customLayoutInputBlocked projection"
            )
        if not item.setProperty(
            "refreshTransitionClock", self.refresh_transition_clock
        ):
            item.deleteLater()
            raise RuntimeError(
                "OverlayWidget.qml rejected refreshTransitionClock projection"
            )
        item.setParentItem(host_item)
        item.setParent(host_item)

        normalized_identity = str(model_identity or "").strip()
        if normalized_identity and normalized_identity in self._by_model_identity:
            item.setParentItem(None)
            item.setParent(None)
            item.deleteLater()
            raise ValueError(
                f"duplicate retained model identity: {normalized_identity!r}"
            )
        shadow_item: QQuickItem | None = None
        shadow_host_item = self._shadow_host_for_identity(model_identity)
        shadow_creator = self._create_shadow_item
        if shadow_host_item is not None and shadow_creator is not None:
            try:
                shadow_item = shadow_creator(
                    {"sourceWidget": item},
                    self._context,
                )
                if not isinstance(shadow_item, QQuickItem):
                    raise RuntimeError(
                        "ordinary-widget shadow factory did not create a QQuickItem"
                    )
                shadow_item.setParentItem(shadow_host_item)
                shadow_item.setParent(shadow_host_item)
                if not item.setProperty("externalCardShadow", True):
                    raise RuntimeError(
                        "OverlayWidget.qml rejected externalCardShadow projection"
                    )
            except Exception:
                if shadow_item is not None:
                    shadow_item.setParentItem(None)
                    shadow_item.setParent(None)
                    shadow_item.deleteLater()
                item.setParentItem(None)
                item.setParent(None)
                item.deleteLater()
                raise

        widget = RetainedOverlayWidget(
            item,
            shadow_item=shadow_item,
            model_identity=normalized_identity or None,
        )
        if self._surface_backdrop is not None:
            item.setProperty("cardSurfaceBackdrop", self._surface_backdrop)
        if geometry is not None:
            widget.set_geometry(geometry)
        if card_style is not None:
            widget.set_card_style(card_style)
        widget._host = self
        if self._input_state is not None:
            widget._apply_input_state(self._effective_input_state(self._input_state))
        self._live.append(widget)
        if normalized_identity:
            self._by_model_identity[normalized_identity] = widget
        if widget.surface_materials:
            self._note_surface_demand()
        # ``fade_opacity`` was deliberately projected before scene admission
        # above. Later lifecycle changes continue through RetainedOverlayWidget.
        return widget

    def registered_image_provider(self, provider_id: str):
        """Return the image provider registered on this host's QML engine.

        Retained families that publish images by URL (e.g. Media artwork ->
        ``image://mediaartwork/<id>``) must publish into the *same* provider
        instance the engine resolves those URLs against — the one the scene
        factory registered — not a private duplicate. Returns ``None`` when the
        engine or provider is unavailable so callers can fail closed.
        """

        context = self._context
        if context is None:
            return None
        try:
            engine = context.engine()
        except (RuntimeError, AttributeError):
            return None
        if engine is None:
            return None
        try:
            return engine.imageProvider(str(provider_id))
        except (RuntimeError, TypeError):
            return None

    def presentation_for_model_identity(
        self,
        model_identity: str,
    ) -> RetainedOverlayWidget | None:
        return self._by_model_identity.get(str(model_identity or "").strip())

    def _drop_unexpected_destroyed_widget(
        self, widget: RetainedOverlayWidget
    ) -> None:
        """Remove one Qt-destroyed wrapper and remember the invariant break."""

        if self._retired or widget not in self._live:
            return
        identity = widget.model_identity or "<anonymous>"
        self._live.remove(widget)
        if widget.model_identity and self._by_model_identity.get(widget.model_identity) is widget:
            self._by_model_identity.pop(widget.model_identity, None)
        self._unexpected_qt_deaths.append(identity)
        material = widget.surface_materials
        widget._retire()
        if material:
            self._note_surface_demand()

    def prune_invalid_presentations(self) -> tuple[str, ...]:
        """Drop wrappers whose QML-owned C++ roots have already died.

        The ``destroyed`` signal normally performs this synchronously. This scan is
        a lifecycle-bound backstop for wrappers that became invalid before signal
        delivery/connection. It adds no render/input cadence.
        """

        if self._retired:
            return ()
        invalid: list[str] = []
        for widget in tuple(self._live):
            if widget.is_qt_alive:
                continue
            identity = widget.model_identity or "<anonymous>"
            self._live.remove(widget)
            if (
                widget.model_identity
                and self._by_model_identity.get(widget.model_identity) is widget
            ):
                self._by_model_identity.pop(widget.model_identity, None)
            self._unexpected_qt_deaths.append(identity)
            widget._retire()
            invalid.append(identity)
        return tuple(invalid)

    def consume_unexpected_qt_deaths(self) -> tuple[str, ...]:
        """Consume identities whose retained C++ roots died unexpectedly."""

        deaths = tuple(dict.fromkeys(self._unexpected_qt_deaths))
        self._unexpected_qt_deaths = []
        return deaths

    @property
    def startup_reveal_opacity(self) -> float:
        """The generation startup gate as last stored."""

        return self._startup_reveal_opacity

    def set_startup_reveal_opacity(self, opacity: float) -> tuple[str, ...]:
        """Store/project the generation startup gate for current and future roots."""

        if self._retired:
            return ()
        clamped = max(0.0, min(1.0, float(opacity)))
        self._startup_reveal_opacity = clamped
        changed: list[str] = []
        for widget in tuple(self._live):
            try:
                widget.set_startup_reveal_opacity(clamped)
            except (RuntimeError, TypeError, ValueError):
                continue
            if widget.model_identity:
                changed.append(widget.model_identity)
        return tuple(changed)

    def model_identities(self) -> tuple[str, ...]:
        return tuple(self._by_model_identity)

    def set_widget_stack_order(self, widget_ids: Sequence[str]) -> None:
        """Project the binder's order onto retained cards, shadows and semantic input after a live admission.

        No z values or paint layers change: only siblings under the same existing parent are reordered. The host
        keeps no separate ordering model; ``_live`` remains its creation/retirement and input traversal list.
        """
        if self._retired:
            raise RuntimeError("cannot reorder a retired widget host")
        rank = {identity: index for index, identity in enumerate(widget_ids)}
        self._live.sort(key=lambda widget: rank.get(widget.model_identity, len(rank)))
        # Work backwards so each item is placed before an already ordered suffix. Card and shadow parents, and the
        # foreground OSD layer, remain independent; stackBefore requires the two items to share a parent.
        following: dict[QQuickItem, QQuickItem] = {}
        for widget in reversed(self._live):
            for item in (widget.item, widget.shadow_item):
                if item is None:
                    continue
                parent = item.parentItem()
                if parent is None:
                    continue
                next_item = following.get(parent)
                if next_item is not None:
                    item.stackBefore(next_item)
                following[parent] = item

    def handles_semantic_double_click_at(self, scene_position: QPointF) -> bool:
        """Return whether the topmost retained item owns this double click."""

        if self._custom_layout_input_blocked:
            return False
        point = QPointF(scene_position)
        for widget in reversed(self._live):
            item = widget.item
            if (
                not item.isVisible()
                or not item.isEnabled()
                or not bool(item.property("semanticDoubleClickEnabled"))
            ):
                continue
            if item.contains(item.mapFromScene(point)):
                return True
        return False

    def set_widget_input_state_handler(
        self,
        widget: RetainedOverlayWidget,
        handler: Callable[[object], bool] | None,
    ) -> None:
        """Register one family admission projector and seed current state."""

        if widget not in self._live:
            raise ValueError("input-state target is not owned by this host")
        widget._set_input_state_handler(handler)
        if handler is not None and self._input_state is not None:
            handler(self._effective_input_state(self._input_state))

    def _emit_jedi_mode_event(self, trigger: str, model_identity: str) -> None:
        """Forward one finite hover/click edge; no polling or queued repeat owner."""

        handler = self._jedi_event_handler
        if handler is not None:
            handler(str(trigger), str(model_identity or "ordinary_widget"))

    def _emit_hover_edit_glyph(self, action: str, model_identity: str) -> None:
        if self._retired or self._custom_layout_input_blocked:
            return
        handler = self._hover_edit_glyph_handler
        if handler is not None:
            handler(action, model_identity)

    def _effective_input_state(self, input_state: object) -> object:
        """Return the family-facing input state after host-level Edit suppression."""

        if not self._custom_layout_input_blocked:
            return input_state
        from rendering.quick.state import QuickInputState

        if isinstance(input_state, QuickInputState):
            return replace(
                input_state,
                interaction_mode_enabled=False,
                ctrl_held=False,
            )
        if isinstance(input_state, Mapping):
            blocked = dict(input_state)
            blocked["interaction_mode_enabled"] = False
            blocked["ctrl_held"] = False
            return blocked
        # Production crosses this seam with QuickInputState. Unknown test/tool
        # objects are left untouched rather than inventing a second state type.
        return input_state

    def set_hover_edit_held(self, held: bool) -> bool:
        """Fade the cards' hover Edit glyphs out while Edit is refused (paused, or the displays off), so none shows a
        click that does nothing; a card adopted later inherits it. Returns whether anything changed."""

        held = bool(held)
        if self._retired or held == self._hover_edit_held:
            return False
        self._hover_edit_held = held
        for widget in tuple(self._live):
            if widget.is_qt_alive and widget.item.property("hoverEditHeld") is not None:
                widget.item.setProperty("hoverEditHeld", held)
        return True

    def set_custom_layout_input_blocked(self, blocked: bool) -> bool:
        """Suppress ordinary semantic input while CUSTOM Edit owns the pointer.

        The raw display input snapshot remains cached unchanged so leaving Edit
        can restore the exact current interaction admission in one event-driven
        projection. No family-local flag, timer or polling path is introduced.
        """

        if self._retired:
            return False
        normalized = bool(blocked)
        changed = normalized != self._custom_layout_input_blocked
        self._custom_layout_input_blocked = normalized
        effective = (
            None
            if self._input_state is None
            else self._effective_input_state(self._input_state)
        )
        for widget in tuple(self._live):
            if not widget.is_qt_alive:
                continue
            item = widget.item
            if bool(item.property("customLayoutInputBlocked")) != normalized:
                if not item.setProperty("customLayoutInputBlocked", normalized):
                    raise RuntimeError(
                        "OverlayWidget.qml rejected customLayoutInputBlocked projection"
                    )
                changed = True
            if effective is not None:
                changed = widget._apply_input_state(effective) or changed
        return changed

    def apply_input_state(self, input_state: object) -> bool:
        """Project one display-local input state onto all interactive families."""

        if self._retired:
            return False
        self._input_state = input_state
        effective = self._effective_input_state(input_state)
        changed = False
        for widget in tuple(self._live):
            changed = widget._apply_input_state(effective) or changed
        return changed

    def retire_widget(self, widget: RetainedOverlayWidget) -> bool:
        """Retire one live widget mid-generation without retiring the host."""

        for index, live in enumerate(self._live):
            if live is widget:
                del self._live[index]
                if live.model_identity:
                    self._by_model_identity.pop(live.model_identity, None)
                material = live.surface_materials
                live._retire()
                if material:
                    self._note_surface_demand()
                return True
        return False

    def _top_first(self, widgets: Iterable[RetainedOverlayWidget]) -> list[RetainedOverlayWidget]:
        """As they are painted, the top one first: the volume display's lane above the cards', then higher z, then the
        later child."""
        return sorted(reversed(list(widgets)), key=lambda w: (not self._in_cover_lane(w), w.item.z()), reverse=True)

    def diagnostic_widget_at(self, scene_position: QPointF) -> RetainedOverlayWidget | None:
        """One-shot top visible ordinary card hit; no hover polling or new owner."""
        if self._retired:
            return None
        for widget in self._top_first(w for w in self._live if w.is_qt_alive):
            item = widget.item
            if item.isVisible() and item.contains(item.mapFromScene(scene_position)):
                return widget
        return None

    def widget_glow_click_target_at(
        self, input_state: object, scene_position: QPointF
    ) -> RetainedOverlayWidget | None:
        """Return the top admitted ordinary Click-Glow target for one press."""

        if self._retired or input_state != self._input_state:
            return None
        for widget in self._top_first(self._live):
            item = widget.item
            if not item.isVisible() or not item.isEnabled():
                continue
            if not item.contains(item.mapFromScene(scene_position)):
                continue
            if (
                bool(item.property("cardShellEnabled"))
                and item.property("widgetGlowAdmitted")
                and item.property("widgetGlowOnClick")
            ):
                return widget
            break
        return None

    def set_widget_glow_click_target_at(
        self, input_state: object, scene_position: QPointF
    ) -> bool:
        """Select the last-clicked ordinary card from one discrete input edge.

        Click glow is state, not a self-decaying pulse. The top visible hit card
        becomes the sole selected target until another admitted press selects a
        different card or empty space clears the target. No timer/poller is
        introduced; QML only animates when this boolean state changes.
        """

        if self._retired or input_state != self._input_state:
            return False
        target = self.widget_glow_click_target_at(input_state, scene_position)

        changed = False
        for widget in tuple(self._live):
            item = widget.item
            selected = widget is target
            if bool(item.property("widgetGlowClicked")) == selected:
                continue
            item.setProperty("widgetGlowClicked", selected)
            changed = True
        return changed

    def clear_widget_glow_click_target(self, input_state: object) -> bool:
        """Clear ordinary click selection from the same admitted press state."""

        if self._retired or input_state != self._input_state:
            return False
        changed = False
        for widget in tuple(self._live):
            item = widget.item
            if not bool(item.property("widgetGlowClicked")):
                continue
            item.setProperty("widgetGlowClicked", False)
            changed = True
        return changed

    def dismiss_outside_action_popups(self, scene_position: QPointF) -> bool:
        """Dismiss any widget's transient action popup when a press lands outside it.

        Event-driven, no timer/poll: called once per admitted scene press. A press
        that lands inside the owning widget is left to that widget's own in-bounds
        dismiss scrim (which also selects popup rows), so only presses outside the
        widget's item close its popup. Generic over any widget exposing the QML
        ``activeActionIdentity`` string property (currently Gmail's three-dot menu).
        """

        if self._retired:
            return False
        changed = False
        for widget in tuple(self._live):
            item = widget.item
            identity = item.property("activeActionIdentity")
            if not identity:
                # None -> widget has no action-popup concept; "" -> already closed.
                continue
            if item.contains(item.mapFromScene(scene_position)):
                continue
            item.setProperty("activeActionIdentity", "")
            item.setProperty("activeActionMessageId", "")
            changed = True
        return changed

    def transfer_widget_to(
        self,
        widget: RetainedOverlayWidget,
        target: "OrdinaryWidgetPresentationHost",
    ) -> bool:
        """Move one retained presentation to another live host without cloning it.

        The target becomes the presentation's scene/lifecycle host. The family
        model and neutral service instances remain unchanged. CUSTOM Save moves
        their presenter/binding/service retirement records to this host's display.
        """

        if target is self:
            return widget in self._live
        if self._retired or target._retired:
            raise RuntimeError("cannot transfer through a retired presentation host")
        if widget not in self._live or widget._host is not self:
            raise ValueError("ordinary presentation is not owned by the source host")
        identity = widget.model_identity
        source_item = self._paint_host_for_identity(identity)
        target_item = target._paint_host_for_identity(identity)
        if source_item is None:
            raise RuntimeError("source ordinary presentation host is incomplete")
        if target_item is None:
            raise RuntimeError("target ordinary presentation host is incomplete")
        identity = widget.model_identity
        if identity and identity in target._by_model_identity:
            raise ValueError(f"target already owns model identity: {identity!r}")

        item = widget.item
        shadow_item = widget.shadow_item
        source_shadow_host = self._shadow_host_for_identity(identity)
        target_shadow_host = target._shadow_host_for_identity(identity)
        if (source_shadow_host is None) != (target_shadow_host is None):
            raise RuntimeError(
                "cannot transfer between incompatible ordinary shadow topologies"
            )
        if shadow_item is not None and (
            source_shadow_host is None or target_shadow_host is None
        ):
            raise RuntimeError("retained ordinary shadow has no transfer host")
        item.setProperty("widgetGlowAdmitted", False)
        if not item.setProperty(
            "customLayoutInputBlocked", bool(target._custom_layout_input_blocked)
        ):
            raise RuntimeError(
                "OverlayWidget.qml rejected customLayoutInputBlocked transfer projection"
            )
        source_refresh_clock = self.refresh_transition_clock
        target_refresh_clock = target.refresh_transition_clock
        was_covered = self._covers(widget)
        try:
            item.setParentItem(target_item)
            item.setParent(target_item)
            if shadow_item is not None and target_shadow_host is not None:
                shadow_item.setParentItem(target_shadow_host)
                shadow_item.setParent(target_shadow_host)
            if not item.setProperty(
                "refreshTransitionClock", target_refresh_clock
            ):
                raise RuntimeError(
                    "OverlayWidget.qml rejected refreshTransitionClock transfer projection"
                )
            if target._input_state is not None:
                widget._apply_input_state(
                    target._effective_input_state(target._input_state)
                )
        except Exception:
            item.setProperty("refreshTransitionClock", source_refresh_clock)
            item.setParentItem(source_item)
            item.setParent(source_item)
            if shadow_item is not None and source_shadow_host is not None:
                shadow_item.setParentItem(source_shadow_host)
                shadow_item.setParent(source_shadow_host)
            raise
        self._live.remove(widget)
        if identity:
            self._by_model_identity.pop(identity, None)
        target._live.append(widget)
        if identity:
            target._by_model_identity[identity] = widget
        widget._host = target
        if target._covers(widget) != was_covered:
            widget._apply_cover(not was_covered)
        item.setProperty("cardSurfaceBackdrop", target._surface_backdrop)
        if widget.surface_materials:
            self._note_surface_demand()
            target._note_surface_demand()
        return True

    def retire_all(self) -> None:
        """Terminally retire every live widget for this display generation."""

        live = self._live
        self._live = []
        self._by_model_identity = {}
        self._input_state = None
        self._custom_layout_input_blocked = False
        self._unexpected_qt_deaths = []
        self._retired = True
        self._ordinary_widgets_covered = False
        self._ordinary_widgets_held = False
        self._surface_demand_listener = None
        self._surface_backdrop = None
        clock, self._refresh_transition_clock = self._refresh_transition_clock, None
        if clock is not None:
            clock.stop()
        for widget in live:
            widget._retire()
        self._host_item = None
        self._shadow_host_item = None
        self._foreground_host_item = None
        self._foreground_shadow_host_item = None
        self._context = None
        self._create_overlay_item = None
        self._create_shadow_item = None
        self._create_family_item = None
        self._glyph_capabilities = None
        self._jedi_event_handler = None
