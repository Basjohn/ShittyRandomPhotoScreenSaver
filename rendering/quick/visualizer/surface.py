"""One Visualizer's surface: the card's shell, the item that draws in it, and all that is the same wherever it stands.

A host gives it a place and nothing more: an item to stand in, the window that item is in, the QML engine, and five
listeners. That item outlives the surface: who ends a part of a window moves the Visualizer out of it first
(``hand_to``) or ends the surface. The surface places its own shell inside that item, by the records its Visualizer's
owner sends. It knows no display, no monitor, no Media card and no Edit; what needs one of those is the host's, which
lays it over the shell or answers it in a listener. A display is the one host today
(``rendering.quick.scene_controller``); the player's window is to be the next
(``Docs/Future_Work/ShittyMusicPlayer/Hosts.md``, 8.5: what it has to give).

Its life has three edges. ``attach`` makes the shell and the item, at once, at the first source or record: a host that
never shows a Visualizer pays nothing. ``quiesce`` ends admission: from then on it refuses to begin or to show, answers
"no" when asked, and lets every end pass. ``detach`` takes the shell out of the host's item while the window still
lives, and lets go of the host.

GUI thread only, but for ``native_route``, which the frame trace also reads on the render thread.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QRectF, QUrl
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from shiboken6 import isValid

from core.logging.logger import get_logger
from core.settings.surface_borders import borderless_corner_radius
from core.settings.visualizer_mode_registry import VisualizerShellPolicy
from rendering.quick.bootstrap import quick_qml_root
from rendering.quick.visualizer.item import VisualizerRenderItem
from widgets.spotify_visualizer.presentation_geometry import card_is_the_display, resolve_card_drawn_rect
from widgets.spotify_visualizer.render_state import ResolvedVisualizerPresentation

if TYPE_CHECKING:
    from widgets.spotify_visualizer.render_bridge import VisualizerRenderIdentity, VisualizerSnapshotBridge
    from widgets.spotify_visualizer.render_state import VisualizerRenderSnapshot

logger = get_logger(__name__)

_HOST_ITEM_GONE = ("the host's item ended before the Visualizer's surface that stands in it: move the Visualizer out "
                   "of it first (hand_to), or end the surface (detach)")


@dataclass(frozen=True, slots=True)
class VisualizerHandover:
    """What one surface gives and another takes: the running Visualizer, without its owner noticing."""

    bridge: VisualizerSnapshotBridge
    identity: VisualizerRenderIdentity
    presentation: ResolvedVisualizerPresentation
    active: bool
    double_click: Any | None
    middle_click: Any | None
    volume_wheel: Any | None
    # The activation's held history, moved out of the giving item's native route (Mirror Faces', Mirror Cubes'): a move
    # keeps it (7 Dec, the operator); None when there is none.
    held_history: Any | None = None


def make_visualizer_shell(engine: QQmlEngine, parent_item: QQuickItem) -> QQuickItem:
    """The card (``VisualizerPresentation.qml``) in ``parent_item``, bare: nothing draws in it and nobody has placed it.
    ``VisualizerSurface`` is its owner in the product; a picture of the card alone starts here."""

    # The engine's child while it is made: a component with no parent was ended by Python's collector on whatever thread
    # that ran (R-318). What it made needs it no longer.
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(quick_qml_root() / "VisualizerPresentation.qml")), engine)
    shell = component.create(engine.rootContext())
    errors = "; ".join(error.toString() for error in component.errors())
    component.deleteLater()
    if not isinstance(shell, QQuickItem):
        raise RuntimeError(f"VisualizerPresentation.qml did not create a QQuickItem: {errors}")
    QQmlEngine.setObjectOwnership(shell, QQmlEngine.ObjectOwnership.CppOwnership)
    shell.setParent(parent_item)
    shell.setParentItem(parent_item)
    return shell


class VisualizerSurface:
    """The shell, the item and the source of one Visualizer, in an item of its host's."""

    def __init__(
        self,
        *,
        window: QQuickWindow,
        parent_item: QQuickItem,
        engine: QQmlEngine,
        shell_changed: Callable[[QQuickItem | None], None],
        placed: Callable[[ResolvedVisualizerPresentation], None],
        presented: Callable[[], None],
        material_wanted: Callable[[], None],
        left: Callable[[], None],
    ) -> None:
        """``shell_changed`` hears the shell the moment it is made, before anything is placed or drawn (the host lays
        its own controls over it in the same turn), and None when it goes. ``placed`` hears each record of the owner's
        once the card stands by it. ``presented`` hears that a frame is asked for, just before it is: what the host
        wants to send along goes then. ``material_wanted`` hears that ``materials`` may have changed. ``left`` hears
        that the Visualizer went from here, moved or dropped, and the host lives on: what it kept of it goes."""

        self._window = window
        self._parent_item = parent_item
        self._engine = engine
        self._shell_changed = shell_changed
        self._placed = placed
        self._presented = presented
        self._material_wanted = material_wanted
        self._left = left
        self._closed = False
        self._shell: QQuickItem | None = None
        self._item: VisualizerRenderItem | None = None
        self._bridge: VisualizerSnapshotBridge | None = None
        # What the shell is told once it exists.
        self._startup_reveal_opacity = 1.0
        self._quiet = False
        self._wheel_enabled = True
        self._geometry_authority = False
        self._material = "normal"
        self._material_opacity_adjust = 0.0
        self._border_material = "inherit"
        self._border_opacity_adjust = 0.0
        # The drawn card's framed view (``core.framed_view``, N0.4) and Spectrum's motion span, resolved at each
        # geometry edge of the record the item draws, and who hears them. Plain floats only.
        self._framed_view_sink: Callable[[object], None] | None = None
        self._framed_view_key: tuple | None = None
        self._framed_view: object = None
        self._motion_span_sink: Callable[[float | None], None] | None = None
        self._motion_span_px: float | None = None
        self._double_click: Any | None = None
        self._middle_click: Any | None = None
        self._volume_wheel: Any | None = None

    # ------------------------------------------------------------------ its life

    def attach(self) -> VisualizerRenderItem:
        """Make the shell and the item, once. Everything happens in this call, so that nothing can be drawn of a shell
        that is not dressed yet."""

        self._require_open()
        if self._item is not None:
            return self._item
        if not isValid(self._parent_item):
            raise RuntimeError(_HOST_ITEM_GONE)
        shell = make_visualizer_shell(self._engine, self._parent_item)
        content_host = shell.findChild(QQuickItem, "visualizerContentHost")
        if content_host is None:
            raise RuntimeError("visualizer presentation has no content host")
        item = VisualizerRenderItem(content_host)
        item.set_custom_layout_presentation_authority(self._geometry_authority)
        # D10 point 4 (N2.5, NF): the native core's item draws the Visualizer's frames in this content host. A window
        # the core did not host (the degraded display) gets no route and draws no Visualizer.
        from rendering.quick.visualizer.native_route import attach_native_route

        attach_native_route(item, content_host)
        shell.setProperty("startupRevealOpacity", self._startup_reveal_opacity)
        shell.setProperty("volumeWheelEnabled", self._wheel_enabled)
        shell.setProperty("quiet", self._quiet)
        shell.appVolumeStepRequested.connect(self._on_volume_step)
        self._shell, self._item = shell, item
        try:
            self._project_scene_opacity()
            self._project_material()
            self._shell_changed(shell)
        except BaseException:
            self._drop_shell()                          # half dressed it would be taken for a whole one the next time
            raise
        self._material_wanted()
        return item

    def quiesce(self) -> None:
        """Nothing begins here any more: the source and the input go now, the items at ``detach``."""

        if self._closed:
            return
        self._closed = True
        self.clear_input()
        self.release_view()
        for gone in self.forget_dead():
            logger.error("[QUICK_LIFECYCLE] %s was already deleted before the Visualizer's surface retired", gone)
        if self._item is not None:
            self._item.clear_render_source()
        self._bridge = None
        if self._shell is not None:
            self._shell.setProperty("presentationActive", False)

    def detach(self) -> None:
        """The end, while the window lives: the native route's stream retires first, then the shell leaves the host's
        item whole, with the item inside it. Every wrapper is held until the shell stands by itself: dropping a child
        made in Python first can take others of its tree with it."""

        self.quiesce()
        self._drop_shell()
        self._window = self._parent_item = self._engine = None
        self._shell_changed = self._placed = self._presented = self._material_wanted = self._left = _nobody

    def _drop_shell(self) -> None:
        shell, item = self._shell, self._item
        if item is not None and isValid(item):
            item.close_native_route()
        if shell is not None:
            self._shell_changed(None)
            if isValid(shell):
                shell.setParentItem(None)
                shell.setParent(None)
                shell.deleteLater()
        self._shell = self._item = None

    def forget_dead(self) -> tuple[str, ...]:
        """The names of what died behind our back (the host's scene took it), no longer held from now on."""

        dead = []
        if self._shell is not None and not isValid(self._shell):
            dead.append("visualizer_root")
            self._shell = None
        if self._item is not None and not isValid(self._item):
            dead.append("visualizer_item")
            self._item = None
        return tuple(dead)

    # ------------------------------------------------------------------ what it is

    @property
    def shell(self) -> QQuickItem | None:
        """The card (``VisualizerPresentation.qml``), or None before there is one."""
        return self._shell if self._shell is not None and isValid(self._shell) else None

    @property
    def item(self) -> VisualizerRenderItem:
        """The item that draws. ``RuntimeError`` until the first source is bound or the first record applied."""
        if self._item is None:
            raise RuntimeError("visualizer presentation has not been activated")
        return self._item

    @property
    def presentation(self) -> ResolvedVisualizerPresentation | None:
        """The record the card stands by."""
        return None if self._item is None else self._item.presentation

    @property
    def render_identity(self) -> VisualizerRenderIdentity | None:
        """The activation it draws, or None."""
        return None if self._item is None else self._item.render_identity

    @property
    def active(self) -> bool:
        """Whether the record says that the card is shown."""
        shell = self.shell
        return bool(shell is not None and shell.property("presentationActive"))

    @property
    def native_route(self) -> Any | None:
        item = self._item
        return None if item is None else item.native_route

    @property
    def presentation_mismatches(self) -> int:
        """How many frames came with another record than the one drawn (the performance text says it)."""
        return 0 if self._bridge is None else self._bridge.presentation_mismatch_count

    # ------------------------------------------------------------------ the source and the records

    def bind_source(self, bridge: VisualizerSnapshotBridge, identity: VisualizerRenderIdentity) -> None:
        """Draw this one activation's frames from now on."""

        self._require_open()
        self.attach().bind_render_source(bridge, identity)
        self._bridge = bridge
        self._set_prepare_only(False)                 # a prepared move's target is admitted: input returns

    def apply_presentation(self, presentation: ResolvedVisualizerPresentation, *, active: bool = True) -> None:
        """One record of the owner's: the card stands by it, then the host hears of it."""

        self._require_open()
        if not isinstance(presentation, ResolvedVisualizerPresentation):
            raise TypeError("visualizer presentation must already be resolved")
        self.place(presentation, active=active)
        self._placed(presentation)

    def place(self, presentation: ResolvedVisualizerPresentation, *, active: bool) -> None:
        """Stand and dress the card by one record; the host is not told. Also how a host lends the card another size
        than its owner's for a while (Edit)."""

        item = self.attach()
        shell = self._shell
        if shell is None:
            raise RuntimeError("visualizer presentation ownership is incomplete")

        # The card is drawn on whole device pixels (1C.4): its frame then has no edge pixel that is part frame, part
        # content. The record stays exact; the content moves rigidly with the drawn card (at most half a pixel).
        x, y, width, height = resolve_card_drawn_rect(presentation)
        drawn_rect = QRectF(x, y, width, height)
        # Steady publications (~90 Hz) usually carry an equal record. The item's record and the live shell are the only
        # "already applied" truth (no parallel cache): a host's lent size moves the shell and a move to another host
        # clears presentationActive without changing the record, so both are read back, not assumed.
        if (
            item.presentation == presentation
            and bool(shell.property("presentationActive")) == bool(active)
            and shell.x() == x
            and shell.y() == y
            and shell.width() == width
            and shell.height() == height
            and shell.property("drawnCardRect") == drawn_rect
        ):
            return
        shell.setProperty("pixelRatio", float(presentation.dpr))
        shell.setX(x)
        shell.setY(y)
        shell.setWidth(width)
        shell.setHeight(height)
        # Edit's outline and handles sit on the drawn card, from this one resolution (1C.4).
        shell.setProperty("drawnCardRect", drawn_rect)
        # Before the item takes the record: a host that moves its cards about (pixel shift, 1D.13) holds still one that
        # fills its place, so it is never drawn off an edge.
        shell.setProperty("fillsItsPlace", card_is_the_display(presentation))
        # The scene fade reaches the item with the record, in one sync: the item's sync (the native route's, at once)
        # draws the record under the scene opacity it comes with, never the new opacity against the old record.
        shell.setProperty("authoredSceneOpacity", presentation.scene_fade)
        scene_opacity = shell.property("sceneOpacity")
        item.set_presentation(presentation, scene_opacity=1.0 if scene_opacity is None else float(scene_opacity))
        self.resolve_framed_view(presentation)

        style = presentation.shell_style
        shell.setProperty("cardShellEnabled", presentation.shell_policy is VisualizerShellPolicy.CARD)
        shell.setProperty("cardBackgroundColor", _color(style["background_color"]))
        self._project_normal_surface()
        shell.setProperty("cardBorderColor", _color(style["border_color"]))
        shell.setProperty("cardBorderWidth", presentation.border_width)
        # Visibility and width can change independently of the style override.
        self._material_wanted()
        shell.setProperty("cardCornerRadius", float(style["corner_radius"]))
        shell.setProperty("cardShadowEnabled", bool(style["shadow_enabled"]))
        shell.setProperty("cardShadowColor", _color(style["shadow_color"]))
        shell.setProperty("cardShadowBlur", float(style["shadow_blur"]))
        shadow_offset = style["shadow_offset"]
        shell.setProperty("cardShadowOffsetX", float(shadow_offset[0]))
        shell.setProperty("cardShadowOffsetY", float(shadow_offset[1]))
        shell.setProperty("cardShadowSpread", float(style["shadow_spread"]))
        for side, extension in zip(("Left", "Top", "Right", "Bottom"), style["shadow_extensions"], strict=True):
            shell.setProperty(f"cardShadowExtend{side}", float(extension))
        # What stands on the card in a card of its own (1D.2): the widget cards' chrome, which a display style may have
        # kept out of the frame (``overlay_chrome``); otherwise the frame's own.
        chrome = presentation.overlay_chrome
        overlay_border_width = float(chrome.get("border_width", presentation.border_width))
        shell.setProperty("overlayCardBorderWidth", overlay_border_width)
        # Such a card that draws no border (Widget Themes' Borderless) is rounder, as Settings is under Borderless
        # Settings: one source, ``borderless_corner_radius``. The card's own frame keeps its corner.
        # Whether it has a border is the widget theme's colour (carried as the record's chrome), never the frame's: a
        # frame under Hide Borders is not the card the overlays draw.
        overlay_border_color = _color(chrome.get("border_color", style["border_color"]))
        shell.setProperty("overlayCardBorderColor", overlay_border_color)   # drawn with the colour it is judged by
        overlay_borderless = overlay_border_width <= 0.0 or overlay_border_color.alpha() == 0
        shell.setProperty("overlayCardCornerRadius", borderless_corner_radius(
            float(chrome.get("corner_radius", style["corner_radius"])), overlay_borderless))
        shell.setProperty("overlayCardShadowEnabled", bool(chrome.get("shadow_enabled", style["shadow_enabled"])))
        shell.setProperty("overlayCardShadowBlur", float(chrome.get("shadow_blur", style["shadow_blur"])))
        overlay_offset = chrome.get("shadow_offset", shadow_offset)
        shell.setProperty("overlayCardShadowOffsetX", float(overlay_offset[0]))
        shell.setProperty("overlayCardShadowOffsetY", float(overlay_offset[1]))
        shell.setProperty("presentationActive", bool(active))

    def request_present(self) -> bool:
        """Show the newest published frame at the next sync; False with nothing to show it on.

        ``apply_presentation`` alone dirties the item only when the record changes, so successive frames at an unchanged
        record would never be drawn. This asks for exactly one sync when there is something newer; it owns no clock,
        cadence, timer or queue.
        """

        item = self._item
        if item is None or not isValid(item):
            return False
        self._presented()
        item.update()
        return True

    def drop_retained_frame(self) -> None:
        """Stop drawing the frame held now, keeping the source bound.

        An edge, from the owner of a hidden activation whose target identity is bound later (the engine worker's commit
        reply): the outgoing frame must not stay drawn meanwhile.
        """

        if self._item is not None:
            self._item.drop_retained_frame()

    def discard(self) -> VisualizerRenderIdentity | None:
        """Nobody owns what the item still draws: drop it, and say what it was.

        Not the normal end and not a move. Only who knows that no owner is left may call it; the shell stays for the
        next Visualizer that comes here.
        """

        identity = self.render_identity
        if identity is None:
            return None
        self._let_go()
        self.release_view()
        return identity

    # ------------------------------------------------------------------ what the view says

    def bind_view(self, *, framed_view_sink: Callable[[object], None],
                  motion_span_sink: Callable[[float | None], None]) -> None:
        """Tell each what stands now, once a card does, then every change: the drawn card's framed view (N0.4) and its
        motion span, at the geometry edges of the record the item draws."""

        self._require_open()
        self._framed_view_sink = framed_view_sink
        self._motion_span_sink = motion_span_sink
        self._publish_framed_view()

    def release_view(self) -> None:
        self._framed_view_sink = self._motion_span_sink = None

    def resolve_framed_view(self, presentation: ResolvedVisualizerPresentation) -> None:
        """At a record that is going to be drawn: a geometry edge (not a fade) resolves the framed view once and tells
        it."""

        from rendering.quick.visualizer.framed_view import (
            framed_view_geometry_key, resolve_framed_view, resolve_spectrum_motion_span_px)

        key = framed_view_geometry_key(presentation)
        if key == self._framed_view_key:
            return
        self._framed_view_key = key
        self._framed_view = resolve_framed_view(presentation)
        self._motion_span_px = resolve_spectrum_motion_span_px(presentation)
        self._publish_framed_view()

    def _publish_framed_view(self) -> None:
        if self._framed_view_sink is not None and self._framed_view is not None:
            self._framed_view_sink(self._framed_view)
        if self._motion_span_sink is not None:
            self._motion_span_sink(self._motion_span_px)

    # ------------------------------------------------------------------ a move to another surface

    def begin_prewarm(self, identity: VisualizerRenderIdentity, presentation: ResolvedVisualizerPresentation) -> bool:
        """A move's target, before the swap (1C.2): prepare ``identity``'s renderer here while the source keeps drawing.
        ``presentation`` is the record the view will arrive in, at a sub-visible ``scene_fade`` (below one 8-bit level;
        Qt Quick skips a subtree whose opacity is below 0.001, so the card must be rendered to prepare). Nothing is
        admitted: no source, no input. False (nothing done) when a Visualizer is here already or the surface is
        closed."""

        if self._closed or self.render_identity is not None:
            return False
        item = self.attach()
        # Transparent to input and drawn whatever its host shows here, from before its first frame (1C.2).
        self._set_prepare_only(True)
        self.place(presentation, active=True)
        item.begin_prewarm(identity)
        return True

    def feed_prewarm(self, snapshot: VisualizerRenderSnapshot | None) -> None:
        if self._item is not None:
            self._item.feed_prewarm(snapshot)

    def prewarm_prepared(self, identity: VisualizerRenderIdentity) -> bool:
        return self._item is not None and self._item.renderer_prepared(identity.mode_id, identity.activation_id)

    def end_prewarm(self) -> None:
        """The move did not land here: hide the sub-visible shell and release what was prepared (an edge)."""

        item = self._item
        if item is None or not item.prewarming:
            return
        item.end_prewarm()
        if self._shell is not None and item.render_identity is None:
            self._shell.setProperty("presentationActive", False)
        self._set_prepare_only(False)

    def _set_prepare_only(self, prepare_only: bool) -> None:
        """The one owner of the prepared card's input transparency (``prepareOnly`` disables the shell's handlers;
        ``contains_scene_position`` reads the shell's enabled state)."""

        shell = self._shell
        if shell is not None and bool(shell.property("prepareOnly")) != bool(prepare_only):
            shell.setProperty("prepareOnly", bool(prepare_only))

    def capture_history(self) -> bool:
        """N3.9, a move's source as its fade-out begins: the history its graphics card holds is captured at the native
        item's next record (``give`` takes it along). False when nothing was asked."""
        return self._item is not None and self._item.capture_held_history()

    def history_captured(self) -> bool:
        """N3.9: whether the capture asked for has landed (or has nothing to land)."""
        return self._item is None or self._item.held_history_captured()

    def hand_to(self, target: VisualizerSurface) -> VisualizerRenderIdentity:
        """Move the running Visualizer to ``target``; its owner does not notice. Where ``target`` refuses it, it is here
        again, as it was, and the refusal is raised."""

        given = self.give()
        try:
            target.take(given)
        except Exception:
            try:
                if target.render_identity == given.identity:    # it refused when it had it already: never in both places
                    target._let_go()
            finally:
                self.take(given)
            raise
        return given.identity

    def give(self) -> VisualizerHandover:
        """Hand the running Visualizer over. This surface keeps its empty shell, for when it comes back.

        The shell stays on purpose: ending this child made in Python in the middle of its host's life can invalidate
        unrelated wrappers of the host's tree. Clearing the source releases what drew it.
        """

        item, shell, bridge = self._item, self._shell, self._bridge
        if item is None or shell is None or bridge is None:
            raise RuntimeError("visualizer transfer source is incomplete")
        identity, presentation = item.render_identity, item.presentation
        if identity is None or presentation is None:
            raise RuntimeError("visualizer transfer source is not admitting")
        given = VisualizerHandover(
            bridge=bridge, identity=identity, presentation=presentation, active=self.active,
            double_click=self._double_click, middle_click=self._middle_click, volume_wheel=self._volume_wheel,
            held_history=item.take_held_history(),        # before the source goes, with which the item forgets it
        )
        self._let_go()
        return given

    def take(self, given: VisualizerHandover) -> None:
        """Show what another surface gave, in this window's own pixels."""

        if not isinstance(given, VisualizerHandover):
            raise TypeError("invalid visualizer handover")
        if self.render_identity is not None:
            raise RuntimeError("target surface already owns a visualizer admission")
        self._require_open()
        ratio = float(self._window.devicePixelRatio())
        presentation = replace(given.presentation, dpr=ratio if math.isfinite(ratio) and ratio > 0.0 else 1.0)
        # The held history first: the route draws on it when it binds this activation (a refused move's return to the
        # source carries it back the same way).
        self.attach().carry_held_history(given.held_history)
        self.bind_source(given.bridge, given.identity)
        self.apply_presentation(presentation, active=given.active)
        self.admit_input(double_click=given.double_click, middle_click=given.middle_click,
                         volume_wheel=given.volume_wheel)

    def _let_go(self) -> None:
        """The source, its input and the sight of it go; the shell stays."""

        if self._shell is not None:
            self._shell.setProperty("presentationActive", False)
            self._shell.setProperty("preparing", False)     # where it goes, its owner says it anew
        if self._item is not None:
            self._item.clear_render_source()
        self._bridge = None
        self.clear_input()
        self._left()

    # ------------------------------------------------------------------ input

    def admit_input(self, *, double_click: Any | None, middle_click: Any | None,
                    volume_wheel: Callable[[int], bool] | None) -> None:
        """The two clicks' admissions, each asked with a scene position, and the wheel's route to the app's volume."""

        if volume_wheel is not None and not callable(volume_wheel):
            raise TypeError("visualizer volume wheel handler must be callable or None")
        self._double_click, self._middle_click, self._volume_wheel = double_click, middle_click, volume_wheel

    def clear_input(self) -> None:
        self._double_click = self._middle_click = self._volume_wheel = None

    def takes_double_click_at(self, scene_position: Any) -> bool:
        admission = self._double_click
        return bool(admission is not None and admission.handles_semantic_double_click_at(scene_position))

    def takes_middle_click_at(self, scene_position: Any) -> bool:
        admission = self._middle_click
        return bool(admission is not None and admission.handles_semantic_middle_click_at(scene_position))

    def set_wheel_enabled(self, enabled: bool) -> None:
        """Whether the wheel over the card turns the app's volume; a host that needs it for itself (Edit) says no."""

        self._wheel_enabled = bool(enabled)
        self._tell("volumeWheelEnabled", self._wheel_enabled)

    def _on_volume_step(self, direction: int) -> bool:
        handler = self._volume_wheel
        if handler is None or not self._wheel_enabled:
            return False
        try:
            return bool(handler(int(direction)))
        except Exception:
            logger.exception("[VISUALIZER_INPUT] App-volume wheel route failed")
            return False

    def contains_scene_position(self, scene_position: Any) -> bool:
        """Whether the card, as it is shown now, owns this point of the window's scene."""

        shell = self.shell
        if shell is None:
            return False
        # A prepared move's target is transparent to input (``prepareOnly``: the shell is disabled).
        if not bool(shell.property("presentationActive")) or not shell.isVisible() or not shell.isEnabled():
            return False
        try:
            return bool(shell.contains(shell.mapFromScene(scene_position)))
        except (TypeError, RuntimeError):
            return False

    # ------------------------------------------------------------------ what the shell shows besides

    def show_preparation(self, name: str, share: float) -> None:
        """The card's line and bar while its Visualizer cannot be drawn yet; no name: they fade out as they stand."""

        if name:
            from rendering.quick.widgets.surface_material import surface_text_color

            self._tell("preparingTextColor", surface_text_color())
            self._tell("preparingName", name)
            self._tell("preparingShare", float(share))
        self._tell("preparing", bool(name))

    def set_quiet(self, quiet: bool, fade_s: float) -> None:
        """The quiet paused state (Pause_Controls_and_Hidden_Work.md decisions 14 and 22): the Visualizer alone dims, as
        strong as PAUSED does, over ``fade_s`` seconds, or comes back. The shell draws it (``quietShade``)."""

        quiet = bool(quiet)
        if quiet == self._quiet:
            return
        self._quiet = quiet
        self._tell("quietFadeMs", round(max(0.0, float(fade_s)) * 1000.0))
        self._tell("quiet", quiet)

    def set_startup_reveal_opacity(self, opacity: float) -> bool:
        """The host's own reveal, over the owner's fade and without touching it. False with no card to show it on."""

        self._startup_reveal_opacity = max(0.0, min(1.0, float(opacity)))
        if self._shell is None:
            return False
        self._tell("startupRevealOpacity", self._startup_reveal_opacity)
        self._project_scene_opacity()
        return True

    def _project_scene_opacity(self) -> None:
        """Hand the item the opacity the shell resolves (``sceneOpacity``: the owner's scene fade times the host's
        reveal). The shell's chrome fades with it in its own layers; the content host carries none of it, so this is how
        it reaches the content: the route folds it into the drawn content fade (``set_scene_opacity``)."""

        if self._shell is None or self._item is None:
            return
        value = self._shell.property("sceneOpacity")
        self._item.set_scene_opacity(1.0 if value is None else float(value))

    def set_working_visible(self, visible: bool) -> None:
        """A host may hide the card for a while, whatever its record says."""
        self._tell("customLayoutWorkingVisible", bool(visible))

    def set_geometry_authority(self, enabled: bool) -> None:
        """While a host lends the card another size than its owner's (``place``), the item draws the owner's frames at
        the lent one."""

        self._geometry_authority = bool(enabled)
        if self._item is not None:
            self._item.set_custom_layout_presentation_authority(self._geometry_authority)

    # ------------------------------------------------------------------ the card's material

    def set_material(self, material: str, opacity_adjust: float = 0.0, border_mode: str = "inherit",
                     border_opacity_adjust: float = 0.0) -> bool:
        """The card's face and its separately chosen frame (Docs/Architecture/Card_Surface_Materials.md). False once the
        surface is closed: no card will wear it."""

        if self._closed:
            return False
        from core.settings.surface_materials import normalize_surface_material

        value = (normalize_surface_material(material) or "normal", opacity_adjust,
                 normalize_surface_material(border_mode, allow_inherit=True) or "inherit", border_opacity_adjust)
        if value == (self._material, self._material_opacity_adjust, self._border_material, self._border_opacity_adjust):
            return True
        self._material, self._material_opacity_adjust, self._border_material, self._border_opacity_adjust = value
        self._project_material()
        self._material_wanted()
        return True

    @property
    def materials(self) -> frozenset[str]:
        """What the card needs a backdrop for. Nothing before there is a card, and nothing for a hidden or zero-width
        frame, whose own material is dormant then; a shown one can need it where the face is Normal."""

        shell = self._shell
        if shell is None:
            return frozenset()
        wanted = {self._material} - {"normal"}
        if (self._border_material not in {"normal", "inherit"} and bool(shell.property("cardShellEnabled"))
                and float(shell.property("cardBorderWidth") or 0.0) > 0.0):
            wanted.add(self._border_material)
        return frozenset(wanted)

    def set_backdrop(self, backdrop: QQuickItem | None) -> None:
        """The host's picture of what lies behind, which the materials show through them."""
        self._tell("cardSurfaceBackdrop", backdrop)

    def _project_material(self) -> None:
        from rendering.quick.widgets.surface_material import surface_text_color

        self._tell("cardSurfaceOpacityAdjust", self._material_opacity_adjust)
        self._tell("cardBorderSurfaceMode", self._border_material)
        self._tell("cardBorderSurfaceOpacityAdjust", self._border_opacity_adjust)
        self._project_normal_surface()
        if self._material != "normal":
            self._tell("cardSurfaceTextColor", surface_text_color())
        self._tell("cardSurfaceMaterial", self._material)

    def _project_normal_surface(self) -> None:
        from core.settings.surface_opacity import adjusted_surface_density

        shell = self.shell
        if shell is None:
            return
        color = QColor(shell.property("cardBackgroundColor"))
        color.setAlphaF(adjusted_surface_density(color.alphaF(), self._material_opacity_adjust))
        shell.setProperty("cardNormalSurfaceColor", color)

    # ------------------------------------------------------------------

    def _tell(self, name: str, value: object) -> None:
        shell = self.shell
        if shell is not None:
            shell.setProperty(name, value)

    def _require_open(self) -> None:
        if self._closed:
            raise RuntimeError("Visualizer surface is closed")
        if self._shell is not None and not isValid(self._shell):
            raise RuntimeError(_HOST_ITEM_GONE)


def _nobody(*_args: object) -> None:
    """Who listens after the end."""


def _color(value: object) -> QColor:
    try:
        red, green, blue, alpha = value
        color = QColor(int(red), int(green), int(blue), int(alpha))
    except (TypeError, ValueError):
        color = QColor(value)
    if not color.isValid():
        raise ValueError(f"invalid visualizer shell color: {value!r}")
    return color


__all__ = ["VisualizerHandover", "VisualizerSurface", "make_visualizer_shell"]
