"""The Visualizer's Quick item: the scene's handle on one card's drawing.

The item draws nothing itself (no render node, ``ItemHasContents`` off) on either API: its frames are drawn by the
native core's item in the same content host, through the native route (``rendering.quick.visualizer.native_route``,
N2.5 and NF). The item keeps what the scene and its owner read from it (the bound identity, the committed presentation
record, the scene opacity, the prewarm and drop edges) and turns each of its update requests into the route's
GUI-thread take. A window the core did not host (the degraded display) gets no route: nothing is drawn there.
"""

from __future__ import annotations

from PySide6.QtQuick import QQuickItem

from widgets.spotify_visualizer.render_bridge import (
    VisualizerRenderIdentity,
    VisualizerSnapshotBridge,
)
from widgets.spotify_visualizer.render_state import (
    ResolvedVisualizerPresentation,
    VisualizerRenderSnapshot,
)


class VisualizerRenderItem(QQuickItem):
    """Hand the latest immutable snapshot of the bound activation to the native route at each update request."""

    def __init__(self, parent: QQuickItem | None = None) -> None:
        self._bridge: VisualizerSnapshotBridge | None = None
        self._identity: VisualizerRenderIdentity | None = None
        self._presentation: ResolvedVisualizerPresentation | None = None
        self._custom_layout_presentation_authority = False
        # The Visualizer scene's opacity (the authored scene fade times the startup reveal gate): its content host
        # carries none of it, so the route folds it into the drawn content fade (``set_scene_opacity``).
        self._scene_opacity = 1.0
        self._drop_retained = False
        # A display move's target before its swap (1C.2): the identity it will be given. The native core builds a
        # mode's renderer at its first draw, so nothing is prepared ahead; the edge only marks the item as a target.
        self._prewarm_identity: VisualizerRenderIdentity | None = None
        # The native route (N2.5): each update request is the route's GUI-thread take.
        self._native_route = None
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, False)

    # ------------------------------------------------------------------------------------- the native route

    def attach_native_route(self, route) -> None:
        """GUI thread, once, before any render source: this item's frames are drawn by ``route`` (N2.5)."""
        if self._native_route is not None or self._identity is not None:
            raise RuntimeError("a native route is attached once, before the item has a render source")
        self._native_route = route
        request = getattr(route, "set_update_request", None)
        if request is not None:
            request(self.update)                  # what the window's edges re-run (N29 round 2, M3 and M4)

    @property
    def native_route(self):
        return self._native_route

    def close_native_route(self) -> None:
        """GUI thread, before the content host retires: the route's stream retires and its native item goes."""
        route = self._native_route
        if route is not None:
            route.close()

    def release_native_route(self) -> bool:
        """GUI thread, with no render source bound (a released Visualizer: Pause_Controls_and_Hidden_Work.md decision
        2): the route closes, so its native items go with their programs, meshes, textures and targets, and it is
        detached whatever the close said, so the display's next admission attaches a fresh one
        (``QuickSceneController._ensure_visualizer_items``). Whether a route was attached."""
        if self._identity is not None:
            raise RuntimeError("a visualizer item releases its native route only with no render source bound")
        route = self._native_route
        if route is None:
            return False
        try:
            route.close()
        finally:
            self._native_route = None
        return True

    def update(self) -> None:
        """A sync request: the route's take, at once (GUI thread). Without a route (a window the core did not host)
        nothing is drawn."""
        route = self._native_route
        if route is None:
            return
        if self._drop_retained:
            self._drop_retained = False
            route.drop()
        route.sync(bridge=self._bridge, identity=self._identity, presentation=self._presentation,
                   authority=self._custom_layout_presentation_authority, scene_opacity=self._scene_opacity)

    def renderer_prepared(self, mode_id: str, activation_id: int) -> bool:
        """GUI thread: whether this activation's renderer is prepared. On the native route it is the core's drawn edge
        for the bound activation (step 6: a frame drawn with every pipeline of its build made); an activation the route
        has not bound (a prewarm: nothing native is made ahead), or an item without a route (it draws nothing), reports
        prepared."""
        if self._native_route is None:
            return True
        identity = self._native_activation(mode_id, activation_id)
        return True if identity is None else self._native_route.renderer_prepared(identity)

    def renderer_preparation_progress(self, mode_id: str, activation_id: int) -> int:
        """GUI thread: how many preparation units have completed for this activation (the native core's warm units for
        the bound one; 0 otherwise)."""
        if self._native_route is None:
            return 0
        identity = self._native_activation(mode_id, activation_id)
        return 0 if identity is None else self._native_route.renderer_preparation_progress(identity)

    def renderer_preparation_running(self, mode_id: str, activation_id: int) -> bool:
        """GUI thread: whether a preparation unit of this activation is running off the render thread now (ABI 59: a
        warm unit priming on the native core's job thread; False otherwise)."""
        if self._native_route is None:
            return False
        identity = self._native_activation(mode_id, activation_id)
        return False if identity is None else self._native_route.renderer_preparation_running(identity)

    def renderer_reveals_on_drawn_frame(self, mode_id: str) -> bool:
        """GUI thread (audit M1): whether ``mode_id`` draws through the native route here, so its reveal's fade waits
        for the core's first drawn frame (``renderer_prepared``) whatever its descriptor says: the core's first records
        after a build make its pipelines and draw nothing, and a fade started at the first published frame faded in an
        empty card that the content then popped into (Bubble, Devcurve: no ``prepared_reveal``)."""
        if self._native_route is None:
            return False
        from rendering.quick.visualizer.native_route import NATIVE_MODE_IDS

        return str(mode_id) in NATIVE_MODE_IDS

    def _native_activation(self, mode_id: str, activation_id: int) -> VisualizerRenderIdentity | None:
        """The item's render identity when it is (mode_id, activation_id): what the native route binds and draws."""
        identity = self._identity
        if identity is None or str(identity.mode_id) != str(mode_id) or int(identity.activation_id) != int(activation_id):
            return None
        return identity

    @property
    def render_identity(self) -> VisualizerRenderIdentity | None:
        return self._identity

    def retained_snapshot(self, identity: VisualizerRenderIdentity | None) -> VisualizerRenderSnapshot | None:
        """GUI Edit edge: the route's current immutable input for ``identity``, never a copy. Cleared or transferred
        sources and stale activations expose nothing."""
        if identity is None or self._identity != identity or self._presentation is None:
            return None
        if self._native_route is None:
            return None
        return self._native_route.retained_snapshot(identity)

    @property
    def presentation(self) -> ResolvedVisualizerPresentation | None:
        return self._presentation

    @property
    def scene_opacity(self) -> float:
        return self._scene_opacity

    def set_scene_opacity(self, opacity: float) -> None:
        """GUI thread: the Visualizer scene's opacity (the presentation root's ``sceneOpacity``: the authored scene
        fade times the startup reveal gate), set by the scene at the edges that change it. The card's content host
        carries none of it, so it reaches the content only here: the route folds it into the drawn content fade
        (``render_contract.scene_faded_snapshot``). A change asks for a sync; nothing at rest."""
        value = max(0.0, min(1.0, float(opacity)))
        if value == self._scene_opacity:
            return
        self._scene_opacity = value
        self.update()

    def bind_render_source(
        self,
        bridge: VisualizerSnapshotBridge,
        identity: VisualizerRenderIdentity,
    ) -> None:
        if not isinstance(bridge, VisualizerSnapshotBridge):
            raise TypeError("visualizer item requires a VisualizerSnapshotBridge")
        if not isinstance(identity, VisualizerRenderIdentity):
            raise TypeError("visualizer item requires a VisualizerRenderIdentity")
        if bridge.identity != identity:
            raise ValueError("visualizer bridge is not open for the requested identity")
        if bridge is self._bridge and identity == self._identity:
            return
        self._bridge = bridge
        self._identity = identity
        self._prewarm_identity = None
        self.update()

    def take_held_history(self):
        """A display move's source, before ``clear_render_source``: the bound activation's held history, moved out of
        this item's native route (None without a route or a history)."""
        route = self._native_route
        take = getattr(route, "take_history", None)
        return take() if take is not None else None

    def capture_held_history(self) -> bool:
        """N3.9, a display move's source as its fade-out begins: the GPU-held history (a mode's storage buffers) captured
        at the native item's next record, for ``take_held_history`` at the hop. False when nothing was asked."""
        route = self._native_route
        capture = getattr(route, "capture_history", None)
        return bool(capture()) if capture is not None else False

    def held_history_captured(self) -> bool:
        """N3.9: whether the capture asked for is no longer pending (True when none was asked)."""
        route = self._native_route
        captured = getattr(route, "history_captured", None)
        return True if captured is None else bool(captured())

    def carry_held_history(self, carried) -> None:
        """A display move's target, before ``bind_render_source``: the source's held history, drawn on when this item's
        route binds the same activation."""
        route = self._native_route
        carry = getattr(route, "carry_history", None)
        if carry is not None:
            carry(carried)

    def clear_render_source(self) -> None:
        if self._bridge is None and self._identity is None:
            return
        self._bridge = None
        self._identity = None
        self.update()

    def begin_prewarm(self, identity: VisualizerRenderIdentity) -> None:
        """GUI thread: this item is a display move's target for ``identity`` (1C.2). Nothing is admitted and nothing
        is prepared ahead (the core builds the renderer at its first draw); ``bind_render_source`` ends it."""
        if self._identity is not None:
            raise RuntimeError("a visualizer item with a render source cannot be prewarmed")
        if not isinstance(identity, VisualizerRenderIdentity):
            raise TypeError("visualizer prewarm requires a VisualizerRenderIdentity")
        self._prewarm_identity = identity

    def feed_prewarm(self, snapshot: VisualizerRenderSnapshot | None) -> None:
        """GUI thread: the newest published snapshot while prewarming. The native route prepares nothing from it."""

    def end_prewarm(self) -> None:
        """GUI thread: the move did not reach this display (an edge)."""
        self._prewarm_identity = None

    @property
    def prewarming(self) -> bool:
        return self._prewarm_identity is not None

    def drop_retained_frame(self) -> None:
        """GUI thread: the route stops drawing the snapshot it retains, at the next sync; the source stays bound.

        For a hidden activation whose target identity is bound later than its outgoing frame is retired (the engine
        worker's commit reply): a new identity drops the retained snapshot by itself, an unchanged one does not, and
        the outgoing frame would stay drawn at its last consumed opacity until the reply.
        """
        if self._identity is None:
            return
        self._drop_retained = True
        self.update()

    def set_custom_layout_presentation_authority(self, enabled: bool) -> None:
        """Allow CUSTOM working geometry to rebase fresh logical snapshots."""

        enabled = bool(enabled)
        if enabled == self._custom_layout_presentation_authority:
            return
        self._custom_layout_presentation_authority = enabled
        self.update()

    def set_presentation(
        self,
        presentation: ResolvedVisualizerPresentation | None,
        *,
        scene_opacity: float | None = None,
    ) -> None:
        """Take one record, and with it the scene opacity it is drawn under (``set_scene_opacity``), in one sync.

        Handing the two over apart synced the native route once between them, at once on the GUI thread: the new
        opacity against the old record, while the bridge held the snapshot published for the new one, so every
        scene-fade publication (a fade-through) counted one false ``presentation_mismatch_count``.
        """
        if presentation is not None and not isinstance(
            presentation,
            ResolvedVisualizerPresentation,
        ):
            raise TypeError("visualizer presentation must already be resolved")
        opacity_changed = False
        if scene_opacity is not None:
            value = max(0.0, min(1.0, float(scene_opacity)))
            opacity_changed = value != self._scene_opacity
            self._scene_opacity = value
        if presentation == self._presentation:
            if opacity_changed:
                self.update()
            return
        self._presentation = presentation
        if presentation is not None:
            _x, _y, width, height = presentation.outer_rect
            self.setX(0.0)
            self.setY(0.0)
            self.setWidth(width)
            self.setHeight(height)
        self.update()


__all__ = ["VisualizerRenderItem"]
