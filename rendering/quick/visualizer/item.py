"""Sub-rect Quick item synchronizing immutable visualizer state."""

from __future__ import annotations

import threading
import time
from dataclasses import replace

from PySide6.QtCore import Slot, Qt
from PySide6.QtQuick import QQuickItem, QQuickWindow, QSGNode

from core.logging.logger import get_logger, is_viz_diagnostics_enabled
from core.performance.frame_trace import (
    FrameTraceEvent,
    current_frame_trace,
    logical_timestamp_ns,
)
from widgets.spotify_visualizer.render_bridge import (
    VisualizerRenderIdentity,
    VisualizerSnapshotBridge,
)
from widgets.spotify_visualizer.render_state import (
    BubbleFrame,
    ResolvedVisualizerPresentation,
    VisualizerRenderSnapshot,
)

from .node import VisualizerRenderNode
from .telemetry import (
    VisualizerRenderHostLifecycleSnapshot,
    VisualizerRenderNodeTelemetry,
)
from core.authored_clock import authored_now

logger = get_logger(__name__)


class _RetirementEvent:
    """One legal render-context event, disconnected before executing its work.

    QQuickWindow documents beforeRendering as the signal equivalent of a
    one-shot render job. Using its event directly avoids native QRunnable
    ownership transfer across the pinned PySide binding.
    """

    def __init__(self, window, callback) -> None:
        self._lock = threading.RLock()
        self._window = window
        self._callback = callback
        with self._lock:
            window.beforeRendering.connect(self.run, Qt.ConnectionType.DirectConnection)
            window.sceneGraphInvalidated.connect(self.run, Qt.ConnectionType.DirectConnection)

    def cancel(self) -> None:
        with self._lock:
            window, self._window = self._window, None
            if window is None:
                return
            for signal in (window.beforeRendering, window.sceneGraphInvalidated):
                try:
                    signal.disconnect(self.run)
                except (RuntimeError, TypeError):
                    pass  # The native window may already be disconnecting at destruction.

    def run(self) -> None:
        with self._lock:
            if self._window is None:
                return
            self.cancel()
        self._callback(self)


class _RenderNodeRetirement:
    """Event-only inactive and invalidation cleanup on the owning Quick context."""

    def __init__(self, telemetry: VisualizerRenderNodeTelemetry) -> None:
        self._telemetry = telemetry
        self._lock = threading.Lock()
        self._node: VisualizerRenderNode | None = None
        self._window: QQuickWindow | None = None
        self._latest_mode_id: str | None = None
        self._pending_event: _RetirementEvent | None = None
        self._carryover = None

    def set_window(self, window: QQuickWindow | None) -> None:
        with self._lock:
            if window is self._window:
                return
            old_window, old_node = self._window, self._node
            pending, self._pending_event = self._pending_event, None
            self._node = None
            self._window = window
        if pending is not None:
            pending.cancel()
        if old_window is not None and old_node is not None:
            # Capture the detached node, never consult the new window's node.
            # Both completion events belong exclusively to the old GL context.
            def retire_detached(_event):
                try:
                    old_node.releaseResources()
                except Exception as exc:
                    self._telemetry.note_error(f"visualizer detached retirement failed: {exc}")
                    logger.exception("[QUICK] Detached visualizer retirement failed")
            _RetirementEvent(old_window, retire_detached)
            old_window.update()

    def set_node(self, node: VisualizerRenderNode, *, active_mode_id: str | None) -> None:
        with self._lock:
            self._node = node
            self._latest_mode_id = active_mode_id
        # Sync never schedules work. A newly constructed node has no inactive
        # resources; subsequent admission changes request their own event.

    def render_host_lifecycle_snapshot(
        self,
    ) -> VisualizerRenderHostLifecycleSnapshot | None:
        """Boundary-only render-host ownership facts, or ``None``.

        Reading is non-mutating: it takes the node reference under the retirement
        lock, then returns the host's thread-safe lifecycle snapshot. Returns
        ``None`` when there is no node yet (pre-first-render) or when the opt-in
        switch/resource telemetry was never admitted (the host holds none).
        """
        with self._lock:
            node = self._node
        if node is None:
            return None
        return node.render_host.lifecycle_snapshot()

    def renderer_prepared(self, mode_id: str, activation_id: int) -> bool:
        """Whether the current node's renderer for this activation is ready to draw."""
        with self._lock:
            node = self._node
        return node is not None and node.render_host.prepared_activation == (mode_id, int(activation_id))

    def renderer_preparation_progress(self, mode_id: str, activation_id: int) -> int:
        """Preparation units the current node's render thread has completed for this activation."""
        with self._lock:
            node = self._node
        return 0 if node is None else node.render_host.preparation_progress(mode_id, activation_id)

    def retained_snapshot(self, identity: VisualizerRenderIdentity) -> VisualizerRenderSnapshot | None:
        """Read only immutable pixels' input, never expose a render resource."""
        with self._lock:
            node = self._node
            snapshot = None if node is None else node.snapshot
        if snapshot is None:
            return None
        logical = snapshot.logical
        if (logical.runtime_generation, logical.engine_generation, logical.activation_id, logical.mode_id) != (
            identity.runtime_generation, identity.engine_generation, identity.activation_id, identity.mode_id
        ):
            return None
        return snapshot

    def update_latest_mode(self, mode_id: str | None) -> None:
        with self._lock:
            self._latest_mode_id = mode_id

    def request_inactive_release(self, *, window: QQuickWindow | None,
                                 active_mode_id: str | None, carryover=None) -> None:
        """``carryover`` (a display move's source, 1C.2): the release hands a moved mode's history to it, whichever
        pending release runs; with no node to release it closes empty at once."""
        with self._lock:
            self._latest_mode_id = active_mode_id
            if carryover is not None:
                if self._node is None or window is None:
                    carryover.close()
                else:
                    self._carryover = carryover
            if window is None or self._node is None or self._pending_event is not None:
                return
            if window is not self._window:
                raise RuntimeError("visualizer retirement window does not own the node")
            self._pending_event = _RetirementEvent(window, self._release_inactive)
        window.update()

    def _release_inactive(self, event: _RetirementEvent) -> None:
        with self._lock:
            if event is not self._pending_event:
                return
            self._pending_event = None
            node, mode_id = self._node, self._latest_mode_id
            carryover, self._carryover = self._carryover, None
        if node is not None:
            try:
                if carryover is None:
                    node.release_inactive_implementations(mode_id)
                else:
                    node.release_inactive_implementations(mode_id, carryover)
            except Exception as exc:
                self._telemetry.note_error(f"visualizer inactive retirement failed: {exc}")
                logger.exception("[QUICK] Visualizer inactive retirement failed")
        elif carryover is not None:
            carryover.close()

    def invalidate(self) -> None:
        self._telemetry.note_invalidation()
        with self._lock:
            node, self._node = self._node, None
            pending, self._pending_event = self._pending_event, None
            self._latest_mode_id = None
            carryover, self._carryover = self._carryover, None
        if pending is not None:
            pending.cancel()
        if carryover is not None:
            carryover.close()        # the context is going: whatever history it held goes with it
        if node is not None:
            node.releaseResources()


class VisualizerRenderItem(QQuickItem):
    """Consume one latest immutable snapshot at the Quick sync boundary.

    Clipping is owned by the render node's single local SDF/stencil host. The
    pinned PySide scene-graph clip-node path failed its D3 runtime bar, so no
    second selectable clip implementation remains.
    """

    def __init__(
        self,
        parent: QQuickItem | None = None,
        *,
        telemetry: VisualizerRenderNodeTelemetry | None = None,
    ) -> None:
        self._telemetry = telemetry or VisualizerRenderNodeTelemetry()
        self._retirement = _RenderNodeRetirement(self._telemetry)
        self._bridge: VisualizerSnapshotBridge | None = None
        self._identity: VisualizerRenderIdentity | None = None
        self._presentation: ResolvedVisualizerPresentation | None = None
        self._custom_layout_presentation_authority = False
        # The Visualizer scene's opacity (the authored scene fade times the startup reveal gate): its content host
        # carries none of it, so both drawing paths fold it into the drawn content fade (``set_scene_opacity``).
        self._scene_opacity = 1.0
        self._drop_retained = False
        # A display move's target before its swap (1C.2): the identity it will be given and the latest snapshot the
        # owner handed over, drawn only at zero content opacity so the render host prepares; never a render source.
        self._prewarm_identity: VisualizerRenderIdentity | None = None
        self._prewarm_snapshot: VisualizerRenderSnapshot | None = None
        # A display move's history box, handed to the node's render host at the next sync.
        self._expected_carryover = None
        self._bound_window: QQuickWindow | None = None
        self._diag_last_render_playing: bool | None = None
        self._diag_spectrum_handoff_remaining = 0
        self._diag_bubble_geometry_last_ts = 0.0
        self._diag_bubble_geometry_burst_remaining = 0
        self._frame_trace = current_frame_trace()
        # The native route (N2.5, D10 point 4: Vulkan): set, this item never makes a render node and each update
        # request is the route's GUI-thread take (``rendering.quick.visualizer.native_route``).
        self._native_route = None
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self.windowChanged.connect(self._bind_window_invalidation)
        self._bind_window_invalidation(self.window())

    @property
    def telemetry(self) -> VisualizerRenderNodeTelemetry:
        return self._telemetry

    # ------------------------------------------------------------------------------------- the native route

    def attach_native_route(self, route) -> None:
        """GUI thread, once, before any render source: this item's frames are drawn by ``route`` (N2.5)."""
        if self._native_route is not None or self._identity is not None:
            raise RuntimeError("a native route is attached once, before the item has a render source")
        self._native_route = route
        self.setFlag(QQuickItem.Flag.ItemHasContents, False)     # never a Python render node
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

    def _native_drawn(self) -> bool:
        """Whether the native route draws now: attached, and the bound (or prewarming) activation is a native mode's
        (another mode's draws through this item's own node: D10 point 4's mixed window, OpenGL only)."""
        route = self._native_route
        if route is None:
            return False
        from rendering.quick.visualizer.native_route import NATIVE_MODE_IDS

        identity = self._identity if self._identity is not None else self._prewarm_identity
        return identity is None or str(identity.mode_id) in NATIVE_MODE_IDS

    def update(self) -> None:
        """A sync request. On the native route it is the route's take, at once (GUI thread); otherwise Qt's."""
        route = self._native_route
        native = self._native_drawn()
        if route is not None and bool(self.flags() & QQuickItem.Flag.ItemHasContents) == native:
            self.setFlag(QQuickItem.Flag.ItemHasContents, not native)
        if not native:
            if route is not None:
                route.unbind()                    # a native stream of an earlier activation retires
            super().update()
            return
        if self._drop_retained:
            self._drop_retained = False
            route.drop()
        expected, self._expected_carryover = self._expected_carryover, None
        if expected is not None:
            expected.close()                      # a native mode keeps no renderer history to carry over
        route.sync(bridge=self._bridge, identity=self._identity, presentation=self._presentation,
                   authority=self._custom_layout_presentation_authority, scene_opacity=self._scene_opacity)

    def render_host_lifecycle_snapshot(
        self,
    ) -> VisualizerRenderHostLifecycleSnapshot | None:
        """Boundary-only render-host lifecycle facts, or ``None`` when disabled."""
        return self._retirement.render_host_lifecycle_snapshot()

    def renderer_prepared(self, mode_id: str, activation_id: int) -> bool:
        """GUI thread: whether the render thread has prepared this activation's renderer. On the native route it is the
        core's drawn edge for the bound activation (step 6: a frame drawn with every pipeline of its build made); an
        activation the route has not bound (a prewarm: nothing native is made ahead) reports prepared, as before."""
        if self._native_route is not None and self._native_drawn():
            identity = self._native_activation(mode_id, activation_id)
            return True if identity is None else self._native_route.renderer_prepared(identity)
        return self._retirement.renderer_prepared(mode_id, activation_id)

    def renderer_preparation_progress(self, mode_id: str, activation_id: int) -> int:
        """GUI thread: how many preparation units the render thread has completed for this activation (the native
        core's warm units for the bound one)."""
        if self._native_route is not None and self._native_drawn():
            identity = self._native_activation(mode_id, activation_id)
            return 0 if identity is None else self._native_route.renderer_preparation_progress(identity)
        return self._retirement.renderer_preparation_progress(mode_id, activation_id)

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
        """GUI Edit edge: inspect the existing node's current immutable input.

        No snapshot is copied or retained here. Cleared/transferred sources and
        stale activations cannot expose an earlier generation's content.
        """
        if identity is None or self._identity != identity or self._presentation is None:
            return None
        if self._native_route is not None and self._native_drawn():
            return self._native_route.retained_snapshot(identity)
        return self._retirement.retained_snapshot(identity)

    @property
    def presentation(self) -> ResolvedVisualizerPresentation | None:
        return self._presentation

    @property
    def scene_opacity(self) -> float:
        return self._scene_opacity

    def set_scene_opacity(self, opacity: float) -> None:
        """GUI thread: the Visualizer scene's opacity (the presentation root's ``sceneOpacity``: the authored scene
        fade times the startup reveal gate), set by the scene at the edges that change it. The card's content host
        carries none of it, so it reaches the content only here: the Python node and the native route both fold it into
        the drawn content fade (``render_contract.scene_faded_snapshot``), one rounding on either path. A change asks
        for a sync; nothing at rest."""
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
        # A prewarmed target (1C.2) keeps what it prepared: the same identity reaches the node unchanged.
        self._prewarm_identity = None
        self._prewarm_snapshot = None
        self._retirement.request_inactive_release(
            window=self._bound_window,
            active_mode_id=identity.mode_id,
        )
        self.update()

    def clear_render_source(self, carryover=None) -> None:
        """``carryover``: the source moved to another display (1C.2); its release hands a mode's history there."""
        if self._bridge is None and self._identity is None:
            if carryover is not None:
                carryover.close()
            return
        self._bridge = None
        self._identity = None
        self._retirement.request_inactive_release(
            window=self._bound_window,
            active_mode_id=None,
            carryover=carryover,
        )
        self.update()

    def expect_carryover(self, carryover) -> None:
        """GUI thread: this item is a display move's target; its render host takes the source's history when it lands."""
        self._expected_carryover = carryover
        self.update()

    def begin_prewarm(self, identity: VisualizerRenderIdentity) -> None:
        """GUI thread: prepare ``identity``'s renderer here, on this window's render thread, before the swap (1C.2).

        Nothing is admitted: the item draws handed-over snapshots at zero content opacity only, so the render host's
        preparation units run (``prepared_reveal``'s path); ``bind_render_source`` with the same identity keeps them.
        """
        if self._identity is not None:
            raise RuntimeError("a visualizer item with a render source cannot be prewarmed")
        if not isinstance(identity, VisualizerRenderIdentity):
            raise TypeError("visualizer prewarm requires a VisualizerRenderIdentity")
        self._prewarm_identity = identity
        self._prewarm_snapshot = None
        self.update()

    def feed_prewarm(self, snapshot: VisualizerRenderSnapshot | None) -> None:
        """GUI thread: the newest published snapshot, while prewarming (one is enough; later ones keep it fresh)."""
        identity = self._prewarm_identity
        if identity is None or snapshot is None:
            return
        logical = snapshot.logical
        if (logical.runtime_generation, logical.engine_generation, logical.activation_id, logical.mode_id) != (
                identity.runtime_generation, identity.engine_generation, identity.activation_id, identity.mode_id):
            return
        self._prewarm_snapshot = snapshot
        self.update()

    def end_prewarm(self) -> None:
        """GUI thread: the move did not reach this display; what was prepared is released (an edge)."""
        if self._prewarm_identity is None:
            return
        self._prewarm_identity = None
        self._prewarm_snapshot = None
        if self._identity is None:
            self._retirement.request_inactive_release(window=self._bound_window, active_mode_id=None)
        self.update()

    @property
    def prewarming(self) -> bool:
        return self._prewarm_identity is not None

    def drop_retained_frame(self) -> None:
        """GUI thread: the node stops drawing the snapshot it retains, at the next sync; the source stays bound.

        For a hidden activation whose target identity is bound later than its outgoing frame is retired (the engine
        worker's commit reply): a new identity drops the retained snapshot by itself, an unchanged one does not, and
        the outgoing frame would stay drawn at its last consumed opacity until the reply. A snapshot taken at that
        same sync is kept (it is newer than the edge).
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
            if self._identity is not None:
                self._retirement.update_latest_mode(self._identity.mode_id)
        else:
            self._retirement.request_inactive_release(
                window=self._bound_window,
                active_mode_id=None,
            )
        self.update()

    @Slot(QQuickWindow)
    def _bind_window_invalidation(self, window: QQuickWindow | None) -> None:
        bound_window = getattr(self, "_bound_window", None)
        retirement = getattr(self, "_retirement", None)
        if window is bound_window or retirement is None:
            return
        if bound_window is not None:
            try:
                bound_window.sceneGraphInvalidated.disconnect(retirement.invalidate)
            except (RuntimeError, TypeError):
                pass
        self._bound_window = window
        retirement.set_window(window)
        if window is not None:
            window.sceneGraphInvalidated.connect(
                retirement.invalidate,
                Qt.ConnectionType.DirectConnection,
            )

    def _create_render_node(self) -> VisualizerRenderNode:
        return VisualizerRenderNode(self._telemetry)

    def updatePaintNode(
        self,
        old_node: QSGNode | None,
        _update_data: QQuickItem.UpdatePaintNodeData,
    ) -> QSGNode:
        if self._native_drawn():
            return None                           # the native item draws (no render node; ItemHasContents off)
        trace = self._frame_trace
        sync_item_entry_ns = time.perf_counter_ns() if trace is not None else None
        node = (
            old_node
            if isinstance(old_node, VisualizerRenderNode)
            else self._create_render_node()
        )
        presentation = self._presentation
        bridge = self._bridge
        identity = self._identity
        snapshot = None
        expected_carryover = self._expected_carryover
        if expected_carryover is not None:
            self._expected_carryover = None
            node.render_host.expect_carryover(expected_carryover)
        if identity is None and self._prewarm_identity is not None:
            # A display move's target before its swap (1C.2): draw only at zero content opacity, so the render host
            # prepares this activation's renderer on this window's own render thread and context.
            identity = self._prewarm_identity
            pending, self._prewarm_snapshot = self._prewarm_snapshot, None
            if pending is not None and presentation is not None:
                snapshot = replace(pending, presentation=replace(presentation, content_fade=0.0))
        clear_snapshot = presentation is None or identity is None
        if bridge is not None and identity is not None and presentation is not None:
            if not self._custom_layout_presentation_authority:
                # The freshest logical revision, not the one the GUI published
                # before Qt held it for this sync (CUSTOM rebases its own).
                bridge.admit_at_sync()
            snapshot = bridge.take_for_render(
                runtime_generation=identity.runtime_generation,
                engine_generation=identity.engine_generation,
                activation_id=identity.activation_id,
                mode_id=identity.mode_id,
                required_presentation=presentation,
                allow_presentation_rebase=self._custom_layout_presentation_authority,
            )

        if snapshot is not None and trace is not None:
            screen_index = int(getattr(self._bound_window, "screen_index", -1))
            common_trace_fields = {
                "screen_index": screen_index,
                "revision": snapshot.logical_revision,
                "logical_timestamp_ns": logical_timestamp_ns(
                    snapshot.logical.logical_timestamp
                ),
                "auxiliary": int(snapshot.logical.runtime_generation),
            }
            if sync_item_entry_ns is not None:
                trace.record(
                    FrameTraceEvent.QUICK_SYNC_ITEM_ENTRY,
                    timestamp_ns=sync_item_entry_ns,
                    **common_trace_fields,
                )
            trace.record(
                FrameTraceEvent.QUICK_SYNC_SNAPSHOT_ACQUIRED,
                **common_trace_fields,
            )

        if snapshot is not None and is_viz_diagnostics_enabled():
            logical = snapshot.logical
            common = logical.common
            playing = bool(logical.playing)
            previous = self._diag_last_render_playing
            bars_level = max((float(value) for value in common.bars), default=0.0)
            energy = common.energy
            energy_level = max(
                float(energy.overall),
                float(energy.bass),
                float(energy.mid),
                float(energy.high),
            )
            waveform_level = max(
                (abs(float(value)) for value in common.waveform),
                default=0.0,
            )
            if previous is not None and previous != playing:
                source_age_ms = -1.0
                if logical.source_timestamp is not None:
                    source_age_ms = max(
                        0.0,
                        (authored_now() - logical.source_timestamp) * 1000.0,
                    )
                logger.debug(
                    "[VIS_PLAYBACK_EDGE] stage=T7 mode=%s playing=%s revision=%d "
                    "source=%d/%d source_age_ms=%.1f energy_level=%.3f "
                    "bars_level=%.3f waveform_level=%.3f",
                    logical.mode_id,
                    playing,
                    snapshot.logical_revision,
                    logical.source_generation,
                    logical.source_activation_id,
                    source_age_ms,
                    energy_level,
                    bars_level,
                    waveform_level,
                )
                if logical.mode_id == "spectrum" and not playing:
                    # Capture only the first few retained states after pause so
                    # a physical zero->idle-floor handoff is attributable to
                    # authored/bridge state without adding a diagnostic timer.
                    self._diag_spectrum_handoff_remaining = 4
            if (
                logical.mode_id == "spectrum"
                and not playing
                and self._diag_spectrum_handoff_remaining > 0
            ):
                logger.debug(
                    "[VIS_SPECTRUM_HANDOFF] revision=%d bars_level=%.3f "
                    "energy_level=%.3f source=%d/%d",
                    snapshot.logical_revision,
                    bars_level,
                    energy_level,
                    logical.source_generation,
                    logical.source_activation_id,
                )
                self._diag_spectrum_handoff_remaining -= 1
            if logical.mode_id == "bubble" and isinstance(
                logical.mode_state,
                BubbleFrame,
            ):
                if previous is None or previous != playing:
                    self._diag_bubble_geometry_burst_remaining = 8
                now_mono = time.monotonic()
                interval_s = (
                    0.12
                    if self._diag_bubble_geometry_burst_remaining > 0
                    else 0.8
                )
                motion_event_strength = float(
                    logical.mode_state.geometry_diagnostics.get(
                        "motion_event_strength",
                        0.0,
                    )
                )
                motion_event_sample_due = (
                    motion_event_strength > 0.0
                    and now_mono - self._diag_bubble_geometry_last_ts >= 0.25
                )
                if (
                    self._diag_bubble_geometry_last_ts <= 0.0
                    or now_mono - self._diag_bubble_geometry_last_ts >= interval_s
                    or motion_event_sample_due
                    or (
                        previous is not None
                        and previous != playing
                    )
                ):
                    mode_state = logical.mode_state
                    geometry = dict(mode_state.geometry_diagnostics)
                    frozen_big_max_radius = geometry.get(
                        "frozen_big_max_radius",
                        max(mode_state.positions[2::4], default=0.0),
                    )
                    frozen_max_alpha = geometry.get(
                        "frozen_max_alpha",
                        max(mode_state.positions[3::4], default=0.0),
                    )
                    content_height = float(presentation.content_rect[3])
                    logical_radius_px = frozen_big_max_radius * content_height
                    device_radius_px = logical_radius_px * float(presentation.dpr)
                    logger.debug(
                        "[VIS_BUBBLE_GEOMETRY] stage=B8 revision=%d "
                        "sim_ts=%.6f playing=%s final_big_max_r=%.5f "
                        "frozen_big_max_r=%.5f radius_logical_px=%.2f "
                        "radius_device_px=%.2f dpr=%.3f alpha=%.3f "
                        "domain_h=%.3f "
                        "motion(event=%.3f envelope=%.3f burst=%.3f "
                        "drift=%.3f stream_step=%.6f drift_step=%.6f) "
                        "track(token=%.0f index=%.0f target=%.5f "
                        "display=%.5f delta=%.5f step=%.5f "
                        "rate_hz=%.3f mix=%.3f)",
                        snapshot.logical_revision,
                        mode_state.simulation_timestamp,
                        playing,
                        geometry.get("final_big_max_radius", 0.0),
                        frozen_big_max_radius,
                        logical_radius_px,
                        device_radius_px,
                        presentation.dpr,
                        frozen_max_alpha,
                        geometry.get("domain_h", 1.0),
                        motion_event_strength,
                        geometry.get("motion_transient_envelope", 0.0),
                        geometry.get("stream_burst_speed", 0.0),
                        geometry.get("transient_drift_drive", 0.0),
                        geometry.get("stream_step_mean", 0.0),
                        geometry.get("drift_step_mean", 0.0),
                        geometry.get("tracked_big_token", 0.0),
                        geometry.get("tracked_big_index", -1.0),
                        geometry.get("tracked_big_target_radius", 0.0),
                        geometry.get("tracked_big_display_radius", 0.0),
                        geometry.get("tracked_big_target_delta", 0.0),
                        geometry.get("tracked_big_smoothing_step", 0.0),
                        geometry.get("tracked_big_smoothing_rate_hz", 0.0),
                        geometry.get("tracked_big_smoothing_mix", 0.0),
                    )
                    self._diag_bubble_geometry_last_ts = now_mono
                    if self._diag_bubble_geometry_burst_remaining > 0:
                        self._diag_bubble_geometry_burst_remaining -= 1
            self._diag_last_render_playing = playing

        screen_index = int(getattr(self._bound_window, "screen_index", -1))
        if snapshot is not None and self._frame_trace is not None:
            self._frame_trace.record(
                FrameTraceEvent.QUICK_SYNC_CONSUME,
                screen_index=screen_index,
                revision=snapshot.logical_revision,
                logical_timestamp_ns=logical_timestamp_ns(
                    snapshot.logical.logical_timestamp
                ),
                auxiliary=int(snapshot.logical.runtime_generation),
            )
        drop_retained = self._drop_retained
        if drop_retained:
            self._drop_retained = False
        node.synchronize(
            identity=identity,
            snapshot=snapshot,
            presentation=presentation,
            clear_snapshot=clear_snapshot or drop_retained,
            screen_index=screen_index,
            scene_opacity=self._scene_opacity,
        )
        if snapshot is not None and self._frame_trace is not None:
            self._frame_trace.record(
                FrameTraceEvent.QUICK_SYNC_READY,
                screen_index=screen_index,
                revision=snapshot.logical_revision,
                logical_timestamp_ns=logical_timestamp_ns(
                    snapshot.logical.logical_timestamp
                ),
                auxiliary=int(snapshot.logical.runtime_generation),
            )
        self._retirement.set_node(
            node,
            active_mode_id=(None if clear_snapshot or identity is None else identity.mode_id),
        )
        return node


__all__ = ["VisualizerRenderItem"]
