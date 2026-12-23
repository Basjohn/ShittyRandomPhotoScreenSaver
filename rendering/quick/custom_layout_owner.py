"""Single destination owner for retained Quick CUSTOM layout editing.

The owner is generation-scoped at ``DisplayManager``.  It assembles one global
presentation-neutral :class:`CustomLayoutSession` from the already-admitted
retained Quick presentations, binds each display's existing overlay, and owns
the exact Save/Cancel/reset persistence boundary.  It does not construct a
second presentation, service, visualizer, input router, or cadence owner.

Fullscreen Edit (Expanded Visualizer M3c): Edit entered while the Visualizer is
expanded opens the same session on the expanded display's full-display overlays
only (``start_fullscreen``); ``rendering.quick.fullscreen_overlay_edit`` supplies
their geometry, and Save writes only their canonical value
(``widgets.spotify_visualizer.fullscreen_overlays``), never CUSTOM.
"""

from __future__ import annotations

import math
from copy import deepcopy
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any

from PySide6.QtCore import QPoint, QRect, QSize

from core.logging.logger import get_logger, is_geometry_logging_enabled
from core.settings.default_contract import require_canonical_default
from rendering.quick.column_rails import (
    COLUMN_RAILS_PAYLOAD_KEY, COLUMN_RAIL_IDS, normalize_column_rails, swap_column_rails,
)
from rendering.custom_child_geometry import (
    CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY,
    CustomChildSize,
    clamp_child_geometry,
    flip_child_alignment,
    normalize_child_geometry,
    resolve_child_move_geometry,
    resolve_child_resize_geometry,
    set_child_semantic_anchor,
    update_child_geometry_payload,
)
# The experimental repeated-feed editor was operator-rejected. Retire only
# these known transient role ids at normal CUSTOM admission; never strip
# unknown/future roles and never write Settings during hydration.
_RETIRED_CHILD_ROLE_IDS: dict[str, frozenset[str]] = {
    "reddit": frozenset(("post_rows", "post_time", "post_titles", "post_separators")),
    "reddit2": frozenset(("post_rows", "post_time", "post_titles", "post_separators")),
    "gmail": frozenset(("message_rows", "envelopes", "timestamps", "senders",
                         "subjects", "message_actions", "message_separators",
                         "boundary_separators")),
    # The independent numeral editor was operator-rejected. Face/markers/
    # numerals/hands now use a single center-owned analogue size contract.
    "clock": frozenset(("numerals",)),
    "clock2": frozenset(("numerals",)),
    "clock3": frozenset(("numerals",)),
}


from rendering.custom_layout_contract import (
    CustomLayoutEntry,
    canonicalize_screen_layout_bucket,
    choose_best_screen_for_global_rect,
    clamp_local_rect_to_bounds,
    get_screen_signature,
    get_screen_signature_aliases,
    load_custom_layout_map,
    normalize_local_rect,
    remove_screen_layout_entry,
    resolve_resize_edge_snap,
    resolve_snap_local_rect_for_edit,
    resolve_uniform_scale_snap,
    set_screen_layout_entry,
    should_transfer_rect_to_screen,
    write_custom_layout_map,
    SnapResolution,
)
from rendering.custom_layout_commit import commit_custom_session
from rendering.quick.fullscreen_overlay_edit import FullscreenOverlayEdit, is_card_item
from rendering.custom_layout_session import (
    CustomLayoutKey,
    CustomLayoutSession,
    CustomLayoutSessionItem,
    normalize_viewport_extent,
)
from rendering.quick.lifecycle_errors import RetainedRuntimeIncoherenceError
from rendering.quick.custom_layout_hydration import (
    geometry_variant_for_presentation,
    resolve_quick_custom_entry,
)
from rendering.quick.custom_layout_scene import QuickCustomLayoutSceneCoordinator
from rendering.quick.widgets.host import OverlayWidgetGeometry
from rendering.quick.custom_layout_size import (
    CUSTOM_LAYOUT_RESIZE_SCALE_PAYLOAD_KEY,
    capture_quick_size_payload,
    content_extent_resize_payload,
    edge_resize_rect,
    is_uniform_transform_resize_mode,
    quick_custom_content_extent_minimum_size,
    quick_custom_minimum_size,
    pixels_per_world_from_geometry,
    scale_quick_size_payload,
    uniform_corner_drag_scale,
    uniform_scale_geometry,
    uniform_wheel_scale,
    viewport_extent_resize_payload,
)
from rendering.widget_descriptors import (
    WidgetRuntimeDescriptor,
    get_custom_persistence_monitor_settings_key_for_widget,
    get_custom_persistence_position_settings_key_for_widget,
    get_effective_monitor_value_for_widget,
    get_widget_runtime_descriptor,
    restore_widget_family_to_authored_layout,
    sync_custom_layout_restore_routes,
    widget_writes_custom_monitor_key,
    widget_writes_custom_position_key,
)
from widgets.spotify_visualizer.presentation_orientation import (
    CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY,
    CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY,
    normalize_content_rotation_by_mode,
    resolve_content_rotation_for_mode,
    rotate_quarters_clockwise,
    set_content_rotation_for_mode,
)
from widgets.spotify_visualizer.render_state import (
    CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE,
)


logger = get_logger(__name__)

# A Visualizer drag prepares the neighbouring display once the card's near edge is within this many card widths of the
# seam, and releases it past the second (hysteresis, so a drag along the threshold does not prepare and release on
# alternate samples). Extruded Bubble prepares in a few dozen frames: one card width is ample at a drag's speed.
_SEAM_PREPARE_FRACTION = 1.0
_SEAM_RELEASE_FRACTION = 1.5


@dataclass(frozen=True, slots=True)
class _DisplayBinding:
    identity: str
    monitor_route: str
    unit: Any
    screen: Any
    geometry: QRect


def _parse_content_extent(raw: Any) -> tuple[float, float] | None:
    """Parse a persisted ``[width, height]`` content-extent box, or ``None``."""

    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    try:
        width = float(raw[0])
        height = float(raw[1])
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(width) and math.isfinite(height)):
        return None
    if width <= 0.0 or height <= 0.0:
        return None
    return (width, height)


@dataclass(frozen=True, slots=True)
class _ResizeOrigin:
    rect: QRect
    cursor: QPoint
    scale: float
    viewport_extent: tuple[float, float] | None
    visualizer_uniform_scale: float | None


_MIRRORED_HANDLES = {"left": "right", "right": "left", "top_left": "top_right", "top_right": "top_left",
                     "bottom_left": "bottom_right", "bottom_right": "bottom_left"}


def _mirrored_handle(handle: str, mirrored: bool) -> str:
    """The handle a mirrored role's pointer handle is in its stored (unmirrored) frame."""
    return _MIRRORED_HANDLES.get(handle, handle) if mirrored else handle


def _mirrored_dx(dx: float, mirrored: bool) -> float:
    return -dx if mirrored else dx


def _mirrored_anchor(anchor: str) -> str:
    """A semantic corner anchor on the other horizontal side (``top_left`` <-> ``top_right``)."""
    if anchor.endswith("left"):
        return anchor[: -len("left")] + "right"
    if anchor.endswith("right"):
        return anchor[: -len("right")] + "left"
    return anchor


@dataclass(frozen=True, slots=True)
class _ChildResizeOrigin:
    role_id: str
    handle: str
    cursor: QPoint
    visible_width: float
    visible_height: float
    normalization_width: float
    normalization_height: float
    size: CustomChildSize
    # The family's rendered/requested size ratio at the press (1.0 unless the
    # family bounds the drawn size); folded into the saved scale on the first real
    # sample by resolve_child_resize_geometry.
    size_compensation_width: float = 1.0
    size_compensation_height: float = 1.0
    # The role's drawn X is the mirror image of its stored record (item.child_mirror_x at the press).
    mirror_x: bool = False


@dataclass(frozen=True, slots=True)
class _ChildMoveOrigin:
    role_id: str
    cursor: QPoint
    normalization_width: float
    normalization_height: float
    placement_compensation_x: float
    placement_compensation_y: float
    geometry: CustomChildSize
    mirror_x: bool = False


@dataclass(frozen=True, slots=True)
class _EditUndoSnapshot:
    """One pre-action value of the EXISTING shared session item, not another owner.

    Captured at editor action boundaries, never from QML/render/pointer samples.
    The edit session remains the only mutable geometry/payload authority.
    """

    item: CustomLayoutSessionItem
    display_identity: str
    monitor_route: str
    rect: QRect
    size_payload: dict[str, Any]
    resize_scale: float
    uniform_stage_reference: tuple[float, float] | None
    viewport_extent: tuple[float, float] | None
    content_extent: tuple[float, float] | None
    child_sizes: dict[str, CustomChildSize]
    child_requirement: tuple[float, float] | None
    enabled: bool
    removed: bool
    visualizer_pixels_per_world: float | None


class QuickCustomLayoutOwner:
    """Own one global retained CUSTOM edit transaction for a Quick generation."""

    def __init__(
        self,
        *,
        settings_manager: Any,
        participants_provider: Callable[[], Sequence[Any]],
        visualizer_provider: Callable[[], tuple[Any | None, Any | None]],
        reload_request: Callable[[str], None],
        visualizer_unit_transfer: Callable[[Any], bool] | None = None,
        live_config_commit: Callable[[Mapping[str, object]], None] | None = None,
        visualizer_presence_commit: Callable[[bool], bool] | None = None,
        fullscreen_draft_listener: Callable[[bool], None] | None = None,
    ) -> None:
        self._settings_manager = settings_manager
        self._participants_provider = participants_provider
        self._visualizer_provider = visualizer_provider
        self._reload_sink = reload_request
        #: The runtime reload the latest Save (or Cancel) asked for, if any: a move that ends in one is not a move.
        self._requested_reload: str | None = None
        self._stored_before_write: Any = None   # the stored widgets before a Save's or Reset's write (frozen)
        self._visualizer_unit_transfer = visualizer_unit_transfer
        self._live_config_commit = live_config_commit
        self._visualizer_presence_commit = visualizer_presence_commit
        self._session: CustomLayoutSession | None = None
        self._coordinator: QuickCustomLayoutSceneCoordinator | None = None
        self._bindings: dict[str, _DisplayBinding] = {}
        # An Edit beside an expanded Visualizer (plan 1B.1): per widget id, the
        # displays outside the session that hold a copy of it (Save counts them).
        self._held: dict[str, tuple[_DisplayBinding, ...]] = {}
        self._descriptors: dict[CustomLayoutKey, WidgetRuntimeDescriptor] = {}
        self._resize_origins: dict[CustomLayoutKey, _ResizeOrigin] = {}
        self._child_resize_origins: dict[CustomLayoutKey, _ChildResizeOrigin] = {}
        self._child_move_origins: dict[CustomLayoutKey, _ChildMoveOrigin] = {}
        # Stable object identity of the globally selected child-edit parent.
        # Selection changes are the authoritative retirement boundary for
        # transient child gestures/containment; QML destruction remains a
        # defensive fallback rather than the sole cleanup owner.
        self._selected_child_edit_item: CustomLayoutSessionItem | None = None
        # One Edit session owns one stable pixels-per-world authority for the
        # Visualizer viewport. Retained presentation publications may refresh
        # style/content while editing, but may not silently replace this geometry
        # scalar between side/corner gestures. Wheel scaling and a successful
        # fit-to-target display transfer are the only operations allowed to move
        # it, and both update it transactionally.
        self._visualizer_pixels_per_world: dict[CustomLayoutKey, float] = {}
        # One visualizer may cross one display seam per pointer move gesture.
        # Without this latch a cursor hovering around the seam can ping-pong the
        # retained GL admission between scenes while QML is still processing the
        # same drag, producing duplicate/dead target admissions. Release clears it.
        self._visualizer_move_transfer_latch: set[CustomLayoutKey] = set()
        self._deferred_topology_reconciliation_reason: str | None = None
        # Bounded three-action Edit-only undo. Snapshot only at action edges;
        # pointer samples, retained QML updates and Settings remain untouched.
        self._undo_history: list[_EditUndoSnapshot] = []
        self._undo_pending: tuple[str, _EditUndoSnapshot] | None = None
        self._active = False
        # A direct Visualizer gesture (outside Edit): the session holds only the Visualizer, its
        # display is bound without edit chrome, and the rectangle it started from.
        self._direct = False
        self._direct_origin: QRect | None = None
        self._direct_offset = QPoint()
        # Fullscreen Edit (M3c): the overlays' part of the session while it is open (None otherwise), and who hears
        # its unsaved-draft state flip (the display manager's menus).
        self._fullscreen: FullscreenOverlayEdit | None = None
        # (item, its recorded undo step) of the child move just released; read once by its semantic corner pin.
        self._child_move_release: tuple[CustomLayoutSessionItem, Any] | None = None
        self._fullscreen_draft_listener = fullscreen_draft_listener
        self._fullscreen_pending = False
        self._retired = False
        self._settings_change_signal = getattr(settings_manager, "settings_changed", None)
        if self._settings_change_signal is not None and hasattr(
            self._settings_change_signal, "connect"
        ):
            self._settings_change_signal.connect(self._on_settings_changed)

    def _reload_request(self, kind: str) -> None:
        """Ask the caller for one runtime reload, and remember that this transaction ended in one."""
        self._requested_reload = str(kind)
        self._reload_sink(kind)

    def _note_stored_before_write(self) -> None:
        peek = getattr(self._settings_manager, "peek_store_key", None)
        self._stored_before_write = peek("widgets") if callable(peek) else None

    def take_stored_before_write(self) -> Any:
        """What the displays showed before the Save or Reset that asks for a reload: the stored widgets before its write
        (frozen, read only), once; None when nothing says."""
        stored, self._stored_before_write = self._stored_before_write, None
        return stored

    @property
    def is_editing(self) -> bool:
        """Edit (CUSTOM with its chrome) is open; a direct Visualizer gesture is not Edit."""
        return self._active and not self._direct

    @property
    def is_direct(self) -> bool:
        """A direct Visualizer gesture (Alt + right drag / Alt + wheel) holds the session."""
        return self._active and self._direct

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def visualizer_activation_idle(self) -> bool:
        """No Visualizer mode activation is under way: Save and Cancel are admitted (both refuse during one)."""
        owner, _unit = self._visualizer_provider()
        return (getattr(owner, "_mode_transition_phase", "idle") if owner is not None else "idle") == "idle"

    @property
    def is_fullscreen(self) -> bool:
        """Fullscreen Edit is open: Edit edits the expanded display's full-display overlays, nothing else."""
        return self._active and self._fullscreen is not None

    def edits_display(self, unit: Any) -> bool:
        """The open session edits ``unit``'s display (its scene is bound). Every display in a global Edit; only the
        expanded one in Fullscreen Edit; every other one in an Edit beside an expanded Visualizer (plan 1B.1)."""
        return self._active and any(binding.unit is unit for binding in self._bindings.values())

    @property
    def unsaved_changes(self) -> bool:
        """The open session holds something its Cancel would discard (Fullscreen Edit's draft, or any item moved,
        sized, closed or transferred since it started)."""
        if not self._active or self._session is None:
            return False
        if self._fullscreen is not None:
            return self.fullscreen_draft_pending
        return self._session.has_changes()

    @property
    def fullscreen_draft_pending(self) -> bool:
        """Fullscreen Edit holds an unsaved draft (Save or Cancel resolves it; nothing else may end it)."""
        editor = self._fullscreen
        return bool(self._active and editor is not None and editor.pending())

    def _publish_fullscreen_change(self, editor: FullscreenOverlayEdit,
                                   item: CustomLayoutSessionItem | None = None) -> None:
        """Fullscreen Edit's session change publisher: the item's edited geometry becomes the overlays' draft
        (``FullscreenOverlayEdit.project``), then the draft's pending state is announced."""

        editor.project(item)
        if self._fullscreen is editor:
            self._note_fullscreen_draft()

    def _note_fullscreen_draft(self) -> None:
        pending = self.fullscreen_draft_pending
        if pending == self._fullscreen_pending:
            return
        self._fullscreen_pending = pending
        listener = self._fullscreen_draft_listener
        if listener is not None:
            try:
                listener(pending)
            except Exception:
                logger.debug("[CUSTOM_LAYOUT] Fullscreen Edit draft listener failed", exc_info=True)

    @property
    def is_retired(self) -> bool:
        return self._retired

    @property
    def session(self) -> CustomLayoutSession | None:
        return self._session

    def _capture_undo(self, item: CustomLayoutSessionItem) -> _EditUndoSnapshot:
        return _EditUndoSnapshot(
            item=item,
            display_identity=item.current_display_identity,
            monitor_route=item.current_monitor_route,
            rect=QRect(item.current_global_rect),
            size_payload=deepcopy(item.current_size_payload),
            resize_scale=float(item.resize_scale),
            uniform_stage_reference=item.uniform_stage_reference,
            viewport_extent=item.current_viewport_extent,
            content_extent=item.current_content_extent,
            child_sizes=dict(item.current_child_sizes),
            child_requirement=item.child_content_requirement,
            enabled=item.current_enabled,
            removed=item.removed,
            visualizer_pixels_per_world=self._visualizer_pixels_per_world.get(item.source_key),
        )

    def _undo_state_changed(self, before: _EditUndoSnapshot) -> bool:
        return self._capture_undo(before.item) != before

    def _begin_undo_gesture(self, item: CustomLayoutSessionItem, kind: str) -> None:
        pending = self._undo_pending
        if pending is not None and pending[0] == kind and pending[1].item is item:
            return
        self._child_move_release = None
        self._finish_undo_gesture()
        self._undo_pending = (kind, self._capture_undo(item))

    def _record_undo(self, before: _EditUndoSnapshot) -> None:
        """Retain at most three completed, state-changing Edit actions."""
        if not self._undo_state_changed(before):
            return
        if len(self._undo_history) == 3:
            del self._undo_history[0]
        self._undo_history.append(before)

    def _finish_undo_gesture(self, kind: str | None = None) -> None:
        pending = self._undo_pending
        if pending is None or (kind is not None and pending[0] != kind):
            return
        self._undo_pending = None
        before = pending[1]
        self._record_undo(before)

    def _commit_discrete_undo(self, before: _EditUndoSnapshot) -> None:
        self._child_move_release = None
        self._finish_undo_gesture()
        self._record_undo(before)

    def undo_last_change(self) -> bool:
        """Consume one of the last three completed Edit actions; never write Settings.

        No undo during an active pointer gesture: a later release must not be
        permitted to replay the held cursor against restored geometry.
        """
        session = self._session
        if not self._active or session is None:
            return False
        if (self._undo_pending is not None or self._resize_origins
                or self._child_resize_origins or self._child_move_origins):
            return False
        self._finish_undo_gesture()
        if not self._undo_history:
            return False
        before = self._undo_history[-1]
        if not any(entry is before.item for entry in session.items()):
            # A stale item cannot be restored; do not replay older snapshots
            # through a broken session ownership boundary.
            self._undo_history.clear()
            return False
        item = before.item
        self._undo_history.pop()
        self._visualizer_move_transfer_latch.clear()
        self._clear_all_guides()
        item.set_current_display(before.display_identity, monitor_route=before.monitor_route)
        item.set_geometry(before.rect)
        item.current_size_payload = deepcopy(before.size_payload)
        item.resize_scale = before.resize_scale
        item.uniform_stage_reference = before.uniform_stage_reference
        item.current_viewport_extent = before.viewport_extent
        item.current_content_extent = before.content_extent
        item.current_child_sizes = dict(before.child_sizes)
        item.child_content_requirement = before.child_requirement
        item.current_enabled = before.enabled
        item.removed = before.removed
        if before.visualizer_pixels_per_world is not None:
            self._visualizer_pixels_per_world[item.source_key] = before.visualizer_pixels_per_world
        session.refresh_duplicate_state()
        session.notify_all_items_changed()
        self._note_fullscreen_draft()
        logger.info("[CUSTOM_LAYOUT] Undo Edit action widget=%s remaining=%d",
                    item.model_identity, len(self._undo_history))
        return True

    def close_item(self, item: CustomLayoutSessionItem) -> None:
        """Keep edit-mode close inside the existing session mutation seam."""
        if self._fullscreen is not None:
            return      # the full-display overlays have no enabled state to close (their frames offer no X)
        before = self._capture_undo(item)
        item.apply_remove_action()
        self._commit_discrete_undo(before)

    @staticmethod
    def _resolve_child_collision_enabled(
        widgets: Mapping[str, Any],
        descriptor: WidgetRuntimeDescriptor,
    ) -> bool:
        """Resolve the one global child/child collision preference.

        Families with only one editable child have no peer collision to resolve,
        so they stay trivially enabled. Multi-role families all consume the same
        ``widgets.global.child_collision_enabled`` preference. Keeping the switch
        global prevents rollout slices from growing family-local shadow settings.
        """

        return QuickCustomLayoutOwner._child_collision_for_roles(widgets, len(descriptor.custom_child_roles))

    @staticmethod
    def _child_collision_for_roles(widgets: Mapping[str, Any], role_count: int) -> bool:
        """The global child/child collision preference for an item with ``role_count`` editable children."""

        if int(role_count) <= 1:
            return True
        default = bool(
            require_canonical_default("widgets.global.child_collision_enabled")
        )
        global_config = widgets.get("global", {})
        if not isinstance(global_config, Mapping):
            return default
        return bool(global_config.get("child_collision_enabled", default))

    def _on_settings_changed(self, key: str, value: object) -> None:
        """Live-refresh the global Edit-only peer collision preference.

        WidgetsTab writes the structured ``widgets`` root. Updating an active
        CUSTOM session here is event-driven and mutates only the session flag;
        no geometry or CUSTOM payload is rewritten, and nothing runs on render
        cadence or outside a Settings change event.
        """

        if key != "widgets" or not self._active or self._session is None:
            return
        widgets = value if isinstance(value, Mapping) else self._settings_manager.get_widgets_map()
        for item in self._session.items():
            descriptor = self._descriptors.get(item.source_key)
            if descriptor is None or len(descriptor.custom_child_roles) <= 1:
                continue
            enabled = self._resolve_child_collision_enabled(
                widgets,
                descriptor,
            )
            if item.child_collision_enabled == enabled:
                continue
            item.child_collision_enabled = enabled
            self._session.notify_item_changed(item)

    def can_start(self) -> bool:
        if self._retired or self._settings_manager is None:
            return False
        return any(
            not getattr(unit, "is_retired", False)
            and bool(getattr(unit.presenter, "bound_widget_ids", ()))
            for unit in self._participants_provider()
        ) or self._visualizer_provider()[0] is not None

    def start(self, *, excluded_units: Sequence[Any] = ()) -> bool:
        """Open the one Edit session on every live display, less ``excluded_units``.

        An excluded display (the expanded Visualizer's, while Edit is entered on another display; plan 1B.1) is not
        bound and has no item in the session: no Edit chrome, nothing captured or moved there, and no transfer can
        reach it. Its copies of a shared widget are still counted (``hold_copies``, and Save's ``held``), so the X on
        a session copy and Save resolve exactly as in a global Edit.
        """
        if self._retired:
            return False
        if self._direct:
            self.finish_direct_visualizer_gesture()
        if self._active:
            return True
        widgets = self._settings_manager.get_widgets_map()
        live = self._live_display_bindings()
        bindings = {identity: binding for identity, binding in live.items()
                    if not any(binding.unit is unit for unit in excluded_units)}
        if not bindings:
            return False
        held: dict[str, list[_DisplayBinding]] = {}
        for binding in live.values():
            if binding.identity not in bindings:
                for widget_id in self._editable_widget_ids(binding):
                    held.setdefault(widget_id, []).append(binding)
        session = CustomLayoutSession()
        session.hold_copies({widget_id: len(entries) for widget_id, entries in held.items()})
        descriptors: dict[CustomLayoutKey, WidgetRuntimeDescriptor] = {}
        self._visualizer_pixels_per_world.clear()
        for binding in bindings.values():
            self._admit_ordinary_items(
                session,
                descriptors,
                binding,
                widgets,
            )
        self._admit_visualizer_item(session, descriptors, bindings, widgets)
        if not session.items():
            return False

        coordinator = QuickCustomLayoutSceneCoordinator(
            session,
            visualizer_transfer_handler=self._transfer_visualizer_display_transaction,
        )
        try:
            for binding in bindings.values():
                scene = binding.unit.runtime.scene_controller
                coordinator.register_scene(binding.identity, scene)
                scene.bind_custom_layout_session(
                    session,
                    display_identity=binding.identity,
                    display_origin=binding.geometry.topLeft(),
                    geometry_resolver=self.resolve_move,
                    resize_begin_handler=self.begin_resize,
                    resize_update_handler=self.update_resize,
                    resize_wheel_handler=self.resize_wheel,
                    move_finished_handler=self.clear_move_guides,
                    display_transfer_capability=(
                        lambda item, direction, available=bindings:
                        self._adjacent_display_binding(item, direction, available) is not None
                    ),
                    display_transfer_handler=self.transfer_display,
                    display_transfer_hover_handler=self._on_visualizer_transfer_hover,
                    size_reset_handler=self.restore_item_size,
                    content_rotation_handler=self.rotate_visualizer_content,
                    child_resize_begin_handler=self.begin_child_resize,
                    child_resize_preview_handler=self.preview_child_resize,
                    child_resize_update_handler=self.update_child_resize,
                    child_move_begin_handler=self.begin_child_move,
                    child_move_update_handler=self.update_child_move,
                    child_alignment_flip_handler=self.flip_child_alignment,
                    column_rail_swap_handler=self.swap_column_rail_roles,
                    close_item_handler=self.close_item,
                    child_semantic_anchor_handler=self.set_child_semantic_anchor,
                    child_gesture_cancel_handler=self.cancel_child_gesture,
                    child_content_extent_handler=self.ensure_child_content_extent,
                    child_content_extent_clear_handler=self.clear_child_content_extent,
                )
        except Exception:
            for binding in bindings.values():
                try:
                    binding.unit.runtime.scene_controller.clear_custom_layout_session()
                except Exception:
                    logger.debug("[CUSTOM_LAYOUT] Partial Quick bind cleanup failed", exc_info=True)
            coordinator.retire()
            raise

        self._bindings = bindings
        self._held = {widget_id: tuple(entries) for widget_id, entries in held.items()}
        self._descriptors = descriptors
        self._session = session
        self._coordinator = coordinator
        self._selected_child_edit_item = None
        session.subscribe_selection(self._on_child_edit_selection_changed)
        self._active = True
        logger.info(
            "[CUSTOM_LAYOUT] Started one Quick session displays=%d excluded=%d items=%d",
            len(bindings),
            len(live) - len(bindings),
            len(session.items()),
        )
        return True

    @staticmethod
    def _editable_widget_ids(binding: _DisplayBinding) -> tuple[str, ...]:
        """The ordinary widgets ``_admit_ordinary_items`` would admit from ``binding``'s display."""
        presenter = binding.unit.presenter
        return tuple(
            widget_id for widget_id in presenter.bound_widget_ids
            if (descriptor := get_widget_runtime_descriptor(widget_id)) is not None
            and descriptor.supports_layout_edit_mode
            and presenter.geometry_for(widget_id) is not None
            and presenter.presentation_for_widget_id(widget_id) is not None
        )


    def start_fullscreen(self, unit: Any, committed: Mapping[str, object]) -> bool:
        """Open Fullscreen Edit (M3c) on ``unit``'s full-display overlays (the expanded Visualizer's display).

        The same session, Edit layer and gestures as ``start``; its items are only the overlays' parts (the preset
        toast, Now Playing's text and artwork) from ``committed`` (the overlays' normalised value at entry). No
        ordinary widget, no Visualizer item and no other display joins, so Save and Cancel cannot reach the ordinary
        layout or CUSTOM. Returns False (nothing bound) when the overlays are not drawn.
        """

        if self._retired or self._settings_manager is None:
            return False
        if self._direct:
            self.finish_direct_visualizer_gesture()
        if self._active:
            return self.is_fullscreen
        binding = next((entry for entry in self._live_display_bindings().values() if entry.unit is unit), None)
        if binding is None:
            return False
        scene = unit.runtime.scene_controller
        from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config
        from rendering.quick.widgets.surface_material import surface_text_color

        # The theme's card text colour is resolved once per session, not per drag sample.
        card_text = surface_text_color()

        def project(value: Mapping[str, object]) -> None:
            scene.set_visualizer_expanded_overlay_config(resolve_expanded_overlay_config(
                {"fullscreen_overlays": value}, card_text_color=card_text))

        editor = FullscreenOverlayEdit(
            display_identity=binding.identity,
            display_origin=binding.geometry.topLeft(),
            monitor_route=binding.monitor_route,
            committed=committed,
            geometry=scene.expanded_overlay_edit_geometry,
            project=project,
            guides=lambda vertical, horizontal: scene.set_custom_layout_guides(
                vertical=vertical, horizontal=horizontal),
            orientation=scene.refresh_visualizer_viewport_config,
        )
        # The expanded card's Rotate Widget Content (ordinary Edit's Visualizer frame offers it for a mode that can
        # turn its content): the Visualizer owner's committed world and per-mode orientation map.
        card = None
        visualizer, visualizer_unit = self._visualizer_provider()
        if (visualizer is not None and visualizer_unit is unit
                and visualizer.controller.presentation_policy.content_rotation_capable):
            card = (tuple(visualizer.controller.committed_viewport_extent),
                    visualizer.controller.committed_content_rotations)
        session = CustomLayoutSession()
        # Now Playing's parts follow ordinary Edit's one global child/child collision preference.
        child_collision = self._child_collision_for_roles(self._settings_manager.get_widgets_map(), 2)
        if not editor.admit(session, card=card, child_collision=child_collision):
            logger.info("[CUSTOM_LAYOUT] Fullscreen Edit refused: the overlays are not drawn")
            return False
        try:
            scene.bind_fullscreen_overlay_edit_session(
                session,
                display_identity=binding.identity,
                display_origin=binding.geometry.topLeft(),
                geometry_resolver=self.resolve_move,
                resize_begin_handler=self.begin_resize,
                resize_update_handler=self.update_resize,
                resize_wheel_handler=self.resize_wheel,
                move_finished_handler=self.clear_move_guides,
                size_reset_handler=self.restore_item_size,
                close_item_handler=self.close_item,
                content_rotation_handler=self.rotate_visualizer_content,
                item_change_publisher=lambda changed=None: self._publish_fullscreen_change(editor, changed),
                geometry_listener=editor.geometry_changed,
                # Now Playing's parts: ordinary Edit's child editor, the same owner methods as every widget's children.
                child_resize_begin_handler=self.begin_child_resize,
                child_resize_preview_handler=self.preview_child_resize,
                child_resize_update_handler=self.update_child_resize,
                child_move_begin_handler=self.begin_child_move,
                child_move_update_handler=self.update_child_move,
                child_gesture_cancel_handler=self.cancel_child_gesture,
                child_content_extent_handler=self.ensure_child_content_extent,
                child_content_extent_clear_handler=self.clear_child_content_extent,
                # Alignment as declared roles (plan 1B.7c): the same flip glyph and semantic corner anchor.
                child_alignment_flip_handler=self.flip_child_alignment,
                child_semantic_anchor_handler=self.set_child_semantic_anchor,
            )
        except Exception:
            try:
                scene.clear_custom_layout_session()
            except Exception:
                logger.debug("[CUSTOM_LAYOUT] Partial Fullscreen Edit bind cleanup failed", exc_info=True)
            editor.retire()
            raise
        self._bindings = {binding.identity: binding}
        self._descriptors = {}
        self._session = session
        self._coordinator = None
        self._fullscreen = editor
        self._fullscreen_pending = False
        self._selected_child_edit_item = None
        session.subscribe_selection(self._on_child_edit_selection_changed)
        self._active = True
        logger.info("[CUSTOM_LAYOUT] Started Fullscreen Edit display=%s items=%d",
                    binding.identity, len(session.items()))
        return True

    def _on_child_edit_selection_changed(
        self,
        selected: CustomLayoutSessionItem | None,
    ) -> None:
        """Retire transient child-edit state at the stable selection boundary.

        QML loaders/delegates are presentation details and may be destroyed after
        model rows have already been rebuilt.  Relying on an old row index during
        ``Component.onDestruction`` can therefore target the wrong session item.
        The session's selected object identity is stable, so make it the primary
        cleanup authority: the previous parent loses pointer origins and its
        selected-Edit-only containment floor immediately when focus moves away.

        This callback is event-owned and exists only for an active CUSTOM edit
        session.  It adds no runtime cadence outside Edit.
        """

        previous = self._selected_child_edit_item
        if previous is selected:
            return
        if previous is not None:
            self._resize_origins.pop(previous.source_key, None)
            self.cancel_child_gesture(previous)
            self.clear_child_content_extent(previous)
        self._selected_child_edit_item = selected

    def cancel(self, *, closing: bool = False) -> bool:
        """Restore the saved baseline and close the session (Edit's, or a direct gesture's): nothing is saved.

        ``closing``: a pause or the displays going off closes the session whatever the Visualizer is doing
        (Pause_Controls_and_Hidden_Work.md decision 2), as the terminal ``retire`` does. The Visualizer's session ends
        at that park (6B-1), so no hidden target is left to project through, and its renewal re-places it at the
        restored layout."""
        if not self._active or self._session is None:
            return False
        # Cancel cannot project the saved baseline through a renderer whose
        # hidden target activation is not yet coherent either. Keep the Edit
        # session in place until the existing activation completion edge.
        owner, _unit = self._visualizer_provider()
        phase = getattr(owner, "_mode_transition_phase", "idle") if owner is not None else "idle"
        if phase != "idle" and not closing:
            logger.warning(
                "[CUSTOM_LAYOUT] Refused Cancel during Visualizer activation "
                "phase=%s; session remains active", phase,
            )
            return False
        restore_error: Exception | None = None
        try:
            self._session.restore_baseline()
        except Exception as exc:
            # Baseline state lives in settings/session primitives; a dead retained
            # Quick object must not strand one display in Edit. Close the shared
            # session below and explicitly reconstruct from committed truth.
            restore_error = exc
            logger.exception(
                "[CUSTOM_LAYOUT] Baseline projection failed during Cancel; "
                "closing session and reconciling retained runtime"
            )
        cleanup_corruption = self._finish()
        if restore_error is not None or cleanup_corruption:
            logger.error(
                "[CUSTOM_LAYOUT] Cancel requires retained-runtime reconciliation "
                "restore_error=%s corruption=%s",
                None if restore_error is None else type(restore_error).__name__,
                cleanup_corruption,
            )
            self._reload_request("cancel_corrupt_retained_runtime")
        logger.info("[CUSTOM_LAYOUT] Cancelled Quick session")
        return True

    def _log_selected_child_geometry_boundary(
        self, phase: str, item: CustomLayoutSessionItem | None,
    ) -> None:
        """Event-only --geo snapshot; never a layout/readback authority.

        Sample the selected retained targets only at Save/Restore boundaries,
        not at pointer/render/parent-geometry cadence. This exposes a target
        whose mapped rectangle differs before/after retained Save while keeping
        all provider text, artwork URLs and user data out of the sidecar.
        Geometry observation must not alter persistence or Edit failure policy.
        """
        if not is_geometry_logging_enabled() or item is None:
            return
        carrier = item.current_size_payload.get(CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY)
        logger.info(
            "[CUSTOM_LAYOUT] [GEO_CHILD] %s widget=%s parent=%s scale=%.5f "
            "extent=%s roles=%s carrier_roles=%s",
            phase, item.source_key.widget_id,
            item.current_global_rect.getRect(), item.resize_scale,
            item.current_content_extent, tuple(sorted(item.current_child_sizes)),
            tuple(sorted(carrier)) if isinstance(carrier, dict) else (),
        )
        binding = self._bindings.get(item.current_display_identity)
        if binding is None or item.model_identity == "spotify_visualizer":
            return
        presenter = getattr(binding.unit, "presenter", None)
        family_lookup = getattr(presenter, "presentation_for_widget_id", None)
        if not callable(family_lookup):
            return
        presentation = family_lookup(item.model_identity)
        root = getattr(presentation, "item", None)
        if root is None:
            return
        # These are existing family-declared target references; never walk a
        # scene subtree or construct a new list of role identities at runtime.
        try:
            role_models = root.property("customEditableChildRoles")
            if hasattr(role_models, "toVariant"):
                role_models = role_models.toVariant()
        except (AttributeError, RuntimeError, TypeError):
            return
        if not isinstance(role_models, (list, tuple)):
            return
        for entry in role_models:
            if not isinstance(entry, dict):
                continue
            role_id = str(entry.get("roleId", ""))
            if not role_id:
                continue
            target = entry.get("target")
            if target is None:
                continue
            try:
                mapped = target.mapRectToItem(root, target.boundingRect())
                logger.info(
                    "[CUSTOM_LAYOUT] [GEO_CHILD] %s_target widget=%s role=%s "
                    "root_rect=(%.2f,%.2f,%.2f,%.2f) visible=%s",
                    phase, item.source_key.widget_id, role_id,
                    mapped.x(), mapped.y(), mapped.width(), mapped.height(),
                    bool(target.isVisible()),
                )
            except (AttributeError, RuntimeError, TypeError):
                # A target may retire at a Save/Restore boundary. Diagnostic
                # observation must never turn a healthy Save into a fault.
                logger.info(
                    "[CUSTOM_LAYOUT] [GEO_CHILD] %s_target_retired widget=%s role=%s",
                    phase, item.source_key.widget_id, role_id,
                )

    def save(self, *, defer_topology_reconciliation: bool = False) -> bool:
        if not self._active or self._session is None:
            return False
        # A mode switch is a hidden, multi-stage activation. Until the target
        # has finished its first coherent reveal, its selected CUSTOM draft
        # must not be persisted or promoted against the old retained renderer.
        # This gate comes BEFORE commit_custom_session/settings.save; the strict
        # retained-runtime coherence check below remains unchanged.
        owner, _visualizer_unit = self._visualizer_provider()
        phase = getattr(owner, "_mode_transition_phase", "idle") if owner is not None else "idle"
        if phase != "idle":
            logger.warning(
                "[CUSTOM_LAYOUT] Refused Save during Visualizer activation "
                "phase=%s; Edit session and Settings remain intact", phase,
            )
            return False
        live_visualizer = next(
            (entry for entry in self._session.active_items()
             if entry.model_identity == "spotify_visualizer" and not entry.removed),
            None,
        )
        if live_visualizer is not None:
            if live_visualizer.current_viewport_extent is None:
                logger.error(
                    "[CUSTOM_LAYOUT] Refused Save of unhydrated Visualizer "
                    "profile=%s; Edit session and Settings remain intact",
                    live_visualizer.source_key.geometry_variant,
                )
                return False
            if owner is not None:
                from core.settings.visualizer_mode_registry import get_visualizer_layout_profile
                controller = getattr(owner, "controller", None)
                mode = getattr(controller, "mode_id", None)
                if mode is not None:
                    expected = get_visualizer_layout_profile(mode)
                    actual = live_visualizer.source_key.geometry_variant
                    if actual != expected and not (
                        actual == "default" and expected == "planar"
                        and live_visualizer.geometry_kind == "planar"
                    ):
                        logger.error(
                            "[CUSTOM_LAYOUT] Refused Save while target profile="
                            "%s disagrees with retained mode=%s profile=%s; "
                            "Edit session and Settings remain intact",
                            actual, mode, expected,
                        )
                        return False
        if self._direct and not self._direct_changed():
            self._finish()
            return True
        if self._fullscreen is not None:
            return self._save_fullscreen()
        # Observe the SAME session item and retained QML target on either side
        # of the existing Save promotion; do not initiate a layout publication.
        selected_geo_item = self._session.selected_item() if is_geometry_logging_enabled() else None
        self._log_selected_child_geometry_boundary("save_before", selected_geo_item)
        # The commit assigns section entries and rebuilds the layout maps, never changing a stored value in place,
        # so it reads the root without copying it (a display move's Save, 1C.2).
        widgets = self._widgets_without_copy()
        commit_custom_session(
            widgets, self._session, self._descriptors, self._bindings, held=self._held,
        )
        self._note_stored_before_write()
        self._settings_manager.set_widgets_map(widgets, emit_change=False)
        self._settings_manager.save()
        topology_reason = self._live_commit_topology_reason()
        # A cross-display gesture has already moved the retained pixels.
        # Visualizer ownership moves atomically during the gesture; ordinary
        # family/binding/service records are promoted below before Edit closes.
        # Slot transactions retain their explicit deferred replacement contract.
        live_committing = topology_reason is None
        if (
            not live_committing
            and topology_reason == "display_transfer"
            and not defer_topology_reconciliation
            and self._cross_display_transfer_is_coherent()
        ):
            live_committing = True
            logger.info(
                "[CUSTOM_LAYOUT] Save live-committed cross-display "
                "transfer without generation reconciliation"
            )
        promotion_error: RetainedRuntimeIncoherenceError | None = None
        if live_committing:
            try:
                self._promote_live_geometry_commit(widgets)
            except RetainedRuntimeIncoherenceError as exc:
                # Persistence has already committed. A deliberately classified
                # retained-owner/liveness failure may rebuild from that persisted
                # state after the shared edit session is terminalized.
                promotion_error = exc
                logger.error(
                    "[CUSTOM_LAYOUT] Live geometry promotion found retained-runtime "
                    "incoherence; closing session and reconciling runtime: %s",
                    exc,
                )
            except Exception:
                # Do not turn programming defects (TypeError, AttributeError, bad
                # call contracts, etc.) into a seemingly legitimate generation
                # replacement. That exact anti-pattern previously hid the broken
                # _promote_live_geometry_commit call signature and caused every
                # healthy Edit Save to tear down. Terminalize the edit overlay,
                # then surface the defect loudly to its caller.
                cleanup_corruption = self._finish()
                if cleanup_corruption:
                    logger.error(
                        "[CUSTOM_LAYOUT] Unexpected live-promotion defect also "
                        "encountered cleanup corruption=%s",
                        cleanup_corruption,
                    )
                logger.exception(
                    "[CUSTOM_LAYOUT] Unexpected live geometry promotion defect; "
                    "NOT converting programming error into runtime reconstruction"
                )
                raise
        else:
            logger.info(
                "[CUSTOM_LAYOUT] Save retains generation reconciliation reason=%s",
                topology_reason,
            )
        self._log_selected_child_geometry_boundary("save_after_commit_attempt", selected_geo_item)
        cleanup_corruption = self._finish()
        # Geometry-only / coherent live commits remain in this retained
        # generation. A layout-slot transaction can explicitly defer topology
        # replacement until its slot attempt completes; no caller gets an ignored
        # compatibility flag. Proven retained-object corruption is different: the
        # saved primitives are authoritative, so request one explicit reconstruction
        # rather than continuing with dead wrappers.
        if promotion_error is not None or cleanup_corruption:
            logger.error(
                "[CUSTOM_LAYOUT] Save requires retained-runtime reconciliation "
                "promotion_error=%s corruption=%s",
                None if promotion_error is None else type(promotion_error).__name__,
                cleanup_corruption,
            )
            self._reload_request("save_corrupt_retained_runtime")
        elif not live_committing:
            if defer_topology_reconciliation:
                self._deferred_topology_reconciliation_reason = topology_reason
                logger.info(
                    "[CUSTOM_LAYOUT] Deferred topology reconciliation reason=%s",
                    topology_reason,
                )
            else:
                self._reload_request("save_continue")
        logger.info("[CUSTOM_LAYOUT] Saved one Quick session")
        return True

    def _save_fullscreen(self) -> bool:
        """Fullscreen Edit's Save: exactly the overlays' placement, written into their one canonical value."""

        from core.settings.fullscreen_overlays import FULLSCREEN_OVERLAYS_KEY

        editor = self._fullscreen
        value = editor.draft_value()
        # A turned expanded card: the Visualizer's orientation is CUSTOM layout state, so it is written where every
        # Edit writes it (the Visualizer's CUSTOM entry, at its unchanged ordinary rect), in the same save.
        rotations = editor.orientation_draft() if editor.orientation_pending() else None
        promotion = self._persist_fullscreen_orientation(rotations) if rotations is not None else None
        self._settings_manager.set(FULLSCREEN_OVERLAYS_KEY, value)
        self._settings_manager.save()
        promotion_error: RetainedRuntimeIncoherenceError | None = None
        if promotion is not None:
            owner, local_rect, extent = promotion
            try:
                # The display-wide route draws the turn only at its next publication: draw it now (a Save in the
                # turn's own GUI turn, as Rotate outside Edit's, plan 1D.7), so the promotion validates what is drawn.
                owner.present_custom_layout_draft()
                # The ordinary live promotion (as an ordinary Edit Save's), before Edit retires the preview override.
                owner.commit_live_custom_layout(
                    local_rect=local_rect, viewport_extent=extent, content_rotation_by_mode=rotations)
            except RetainedRuntimeIncoherenceError as exc:
                promotion_error = exc
                logger.error("[CUSTOM_LAYOUT] Fullscreen Edit orientation promotion found retained-runtime "
                             "incoherence; reconciling from the saved layout: %s", exc)
        cleanup_corruption = self._finish()
        if cleanup_corruption or promotion_error is not None:
            logger.error("[CUSTOM_LAYOUT] Fullscreen Edit Save closed over corrupt retained objects: %s",
                         cleanup_corruption)
            self._reload_request("save_corrupt_retained_runtime")
        logger.info("[CUSTOM_LAYOUT] Saved Fullscreen Edit")
        return True

    def _persist_fullscreen_orientation(self, rotations: Mapping[str, int]) -> tuple[Any, tuple, tuple] | None:
        """Write the expanded card's draft orientation into the Visualizer's CUSTOM entry (not yet saved to disk).

        The entry is the one ordinary Edit and the direct Visualizer gesture write, through the same commit: the
        Visualizer item admitted from the ordinary card's record (``ordinary_presentation``; the scene draws the
        display-wide one), so its rect and world are exactly the card's, with the draft orientation map. Returns
        (Visualizer owner, local rect, world) for the live promotion, or None when nothing could be admitted.
        """

        owner, _unit = self._visualizer_provider()
        presentation = getattr(owner, "ordinary_presentation", None) if owner is not None else None
        if presentation is None:
            logger.error("[CUSTOM_LAYOUT] Fullscreen Edit orientation has no ordinary Visualizer record; not saved")
            return None
        widgets = self._settings_manager.get_widgets_map()
        scratch = CustomLayoutSession()
        descriptors: dict[CustomLayoutKey, WidgetRuntimeDescriptor] = {}
        self._admit_visualizer_item(scratch, descriptors, self._bindings, widgets, presentation=presentation)
        item = next(iter(scratch.items()), None)
        if item is None or item.current_viewport_extent is None:
            logger.error("[CUSTOM_LAYOUT] Fullscreen Edit orientation could not admit the Visualizer; not saved")
            return None
        payload = dict(item.current_size_payload)
        normalized = normalize_content_rotation_by_mode(rotations)
        if normalized:
            payload[CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY] = normalized
        else:
            payload.pop(CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY, None)
        item.current_size_payload = payload
        commit_custom_session(widgets, scratch, descriptors, self._bindings)
        self._settings_manager.set_widgets_map(widgets, emit_change=False)
        display = self._bindings[item.current_display_identity].geometry
        rect = item.current_global_rect
        local = (float(rect.x() - display.x()), float(rect.y() - display.y()),
                 float(rect.width()), float(rect.height()))
        return owner, local, tuple(item.current_viewport_extent)

    # ---- Direct Visualizer gestures (outside Edit) ------------------------------------
    #
    # Alt + right drag moves and Alt + wheel resizes a shown 3D Visualizer without Edit's chrome.
    # It is the same session machinery as Edit, holding only the Visualizer: moves resolve through
    # ``resolve_move`` (clamped to its display, never transferred, no peer guides), the wheel
    # through ``resize_wheel``, and the gesture's end commits through ``save`` (one persistence,
    # the same live promotion; nothing is written when nothing changed). Nothing is held between
    # gestures.

    def begin_direct_visualizer_gesture(self) -> bool:
        if self._retired or self._settings_manager is None:
            return False
        if self._active:
            return self._direct
        bindings = self._live_display_bindings()
        if not bindings:
            return False
        session = CustomLayoutSession()
        descriptors: dict[CustomLayoutKey, WidgetRuntimeDescriptor] = {}
        self._visualizer_pixels_per_world.clear()
        self._admit_visualizer_item(session, descriptors, bindings, self._settings_manager.get_widgets_map())
        item = next(iter(session.items()), None)
        if item is None:
            self._visualizer_pixels_per_world.clear()
            return False
        binding = bindings[item.current_display_identity]
        binding.unit.runtime.scene_controller.bind_direct_custom_layout_session(
            session,
            display_identity=binding.identity,
            display_origin=binding.geometry.topLeft(),
        )
        self._bindings = {binding.identity: binding}
        self._descriptors = descriptors
        self._session = session
        self._coordinator = None
        self._direct = True
        self._direct_origin = QRect(item.current_global_rect)
        self._direct_offset = QPoint()
        self._active = True
        logger.info("[CUSTOM_LAYOUT] Direct Visualizer gesture began display=%s", binding.identity)
        return True

    def _direct_item(self) -> CustomLayoutSessionItem | None:
        session = self._session
        if not self._direct or session is None:
            return None
        return next(iter(session.items()), None)

    def _direct_changed(self) -> bool:
        item = self._direct_item()
        return item is not None and (
            item.current_global_rect != item.baseline_global_rect
            or item.current_size_payload != item.baseline_size_payload
            or item.current_viewport_extent != item.baseline_viewport_extent
        )

    def rebase_direct_visualizer_drag(self) -> None:
        """Rebase at each native pointer press, never at a sampled move.

        Alt+wheel keeps its existing direct Edit transaction open. Another
        Alt+right drag has a new offset origin: applying it to the old rectangle
        teleported the stage, even when the new offset was only one pixel.
        """
        item = self._direct_item()
        if item is None:
            return
        self._direct_origin = QRect(item.current_global_rect)
        self._direct_offset = QPoint()

    def move_direct_visualizer(self, offset: QPoint, cursor: QPoint) -> bool:
        """Move the Visualizer by the pointer's global ``offset`` since the gesture began."""
        item, origin = self._direct_item(), self._direct_origin
        if item is None or origin is None:
            return False
        self._direct_offset = QPoint(offset)
        del cursor   # the move stays on its display (no transfer), so only the offset matters
        # Follow the pointer exactly within the display: Edit's magnetic snapping without its
        # guides would move the Visualizer for no visible reason.
        display = self._bindings[item.current_display_identity].geometry
        proposed = origin.translated(QPoint(offset))
        local = clamp_local_rect_to_bounds(
            QRect(proposed.x() - display.x(), proposed.y() - display.y(), proposed.width(), proposed.height()),
            display.size(),
            min_size=quick_custom_minimum_size(item),
        )
        resolved = local.translated(display.topLeft())
        if resolved == item.current_global_rect:
            return False
        item.set_geometry(resolved)
        self._session.notify_item_changed(item)
        return True

    def scale_direct_visualizer(self, angle_delta_y: int) -> bool:
        """One wheel step of uniform resize, as Edit's wheel over the Visualizer."""
        item = self._direct_item()
        if item is None or not angle_delta_y:
            return False
        changed = self.resize_wheel(item, int(angle_delta_y))
        if changed:
            self._session.notify_item_changed(item)   # as Edit's overlay does after its wheel
            # A drag in the same gesture carries on from the resized rectangle, without a jump.
            self._direct_origin = QRect(item.current_global_rect).translated(-self._direct_offset)
        return changed

    def finish_direct_visualizer_gesture(self) -> bool:
        """Commit the gesture (when it changed anything) and release the session."""
        if not self._direct:
            return False
        self.clear_move_guides()
        return self.save()

    def take_deferred_topology_reconciliation(self) -> str | None:
        """Consume one layout-slot topology replacement reason after persistence."""

        reason = self._deferred_topology_reconciliation_reason
        self._deferred_topology_reconciliation_reason = None
        return reason

    def reset_to_authored(self) -> bool:
        if not self._active or self._session is None:
            return False
        if self._fullscreen is not None:
            # The overlays have no authored layout: Restore Size per frame, Cancel for the whole draft.
            return False
        widgets = self._settings_manager.get_widgets_map()
        changed = False
        for widget_id in {item.model_identity for item in self._session.items()}:
            changed = restore_widget_family_to_authored_layout(widgets, widget_id) or changed
        if not changed:
            return False
        self._note_stored_before_write()
        self._settings_manager.set_widgets_map(widgets, emit_change=False)
        self._settings_manager.save()
        cleanup_corruption = self._finish()
        if cleanup_corruption:
            logger.error(
                "[CUSTOM_LAYOUT] Reset closed over corrupt retained objects: %s",
                cleanup_corruption,
            )
        self._reload_request("reset_authored")
        logger.info("[CUSTOM_LAYOUT] Restored authored Quick layout")
        return True

    def retire(self) -> bool:
        if self._retired:
            return False
        if self._active:
            try:
                if self._session is not None:
                    self._session.restore_baseline()
            except Exception:
                logger.exception(
                    "[CUSTOM_LAYOUT] Terminal retire could not project CUSTOM baseline"
                )
            self._finish()
        self._retired = True
        signal = self._settings_change_signal
        self._settings_change_signal = None
        if signal is not None and hasattr(signal, "disconnect"):
            try:
                signal.disconnect(self._on_settings_changed)
            except (RuntimeError, TypeError):
                pass
        self._participants_provider = lambda: ()
        self._visualizer_provider = lambda: (None, None)
        return True

    def resolve_move(
        self,
        item: CustomLayoutSessionItem,
        proposed: QRect,
        cursor: QPoint,
    ) -> QRect:
        self._begin_undo_gesture(item, "parent_move")
        binding = self._bindings[item.current_display_identity]
        target = binding
        transfer_latched = (
            item.model_identity == "spotify_visualizer"
            and item.source_key in self._visualizer_move_transfer_latch
        )
        if not transfer_latched:
            candidate = choose_best_screen_for_global_rect(
                proposed,
                cursor_global=cursor,
                screens=[entry.screen for entry in self._bindings.values()],
            )
            if candidate is not None and candidate is not binding.screen:
                if should_transfer_rect_to_screen(
                    proposed,
                    current_screen=binding.screen,
                    candidate_screen=candidate,
                    cursor_global=cursor,
                ):
                    target = next(
                        entry
                        for entry in self._bindings.values()
                        if entry.screen is candidate
                    )
        if (not transfer_latched and target is binding and item.model_identity == "spotify_visualizer"
                and not self._direct):
            self._prepare_visualizer_near_seam(item, binding, proposed)
        frame = self._edit_frame(item, target)
        local = QRect(
            proposed.x() - frame.x(),
            proposed.y() - frame.y(),
            proposed.width(),
            proposed.height(),
        )
        peers = self._peer_local_rects(item, target)
        resolution = resolve_snap_local_rect_for_edit(
            local,
            frame.size(),
            peer_rects=peers,
            min_size=quick_custom_minimum_size(item),
        )
        self._publish_move_guides(target.identity, resolution, frame.topLeft() - target.geometry.topLeft())
        resolved = resolution.rect
        if target.identity != item.current_display_identity:
            if item.model_identity == "spotify_visualizer":
                # Latch before the session notification can transfer the retained
                # scene. A failed transfer is likewise not hammered hundreds of
                # times in the same native drag; releasing starts a clean attempt.
                self._visualizer_move_transfer_latch.add(item.source_key)
            item.set_current_display(
                target.identity,
                monitor_route=target.monitor_route,
            )
        return QRect(
            frame.x() + resolved.x(),
            frame.y() + resolved.y(),
            resolved.width(),
            resolved.height(),
        )

    def clear_move_guides(self) -> None:
        """Clear transient alignment guides and end the current move gesture."""

        self._finish_undo_gesture("parent_move")
        self._visualizer_move_transfer_latch.clear()
        self.release_visualizer_display_preparation()     # a drag that neared the seam and ended without a hop
        self._clear_all_guides()

    def _clear_all_guides(self) -> None:
        """Clear transient alignment guides on every bound display."""

        for binding in tuple(self._bindings.values()):
            try:
                binding.unit.runtime.scene_controller.set_custom_layout_guides()
            except (RuntimeError, AttributeError):
                logger.debug(
                    "[CUSTOM_LAYOUT] Failed clearing transient guides display=%s",
                    binding.identity,
                    exc_info=True,
                )

    def _snap_resize_edges(
        self,
        item: CustomLayoutSessionItem,
        binding: _DisplayBinding,
        rect: QRect,
        *,
        horizontal_edge: str | None,
        vertical_edge: str | None,
        min_size: Any,
    ) -> QRect:
        """Snap the moving edge(s) of a resize rect to peers and publish guides.

        The opposite edges stay anchored (the incoming rect already anchors them),
        so this only nudges the dragged edge onto an alignment line when close.
        Guides are the same peer/centre lines the move gesture renders.
        """

        frame = self._edit_frame(item, binding)
        local = QRect(
            rect.x() - frame.x(),
            rect.y() - frame.y(),
            rect.width(),
            rect.height(),
        )
        resolution = resolve_resize_edge_snap(
            local,
            frame.size(),
            horizontal_edge=horizontal_edge,
            vertical_edge=vertical_edge,
            peer_rects=self._peer_local_rects(item, binding),
            min_size=min_size,
        )
        self._publish_move_guides(item.current_display_identity, resolution,
                                  frame.topLeft() - binding.geometry.topLeft())
        snapped = resolution.rect
        return QRect(
            frame.x() + snapped.x(),
            frame.y() + snapped.y(),
            snapped.width(),
            snapped.height(),
        )

    def _adjacent_display_binding(
        self,
        item: CustomLayoutSessionItem,
        direction: str,
        bindings: Mapping[str, _DisplayBinding] | None = None,
    ) -> _DisplayBinding | None:
        """Return the nearest horizontal display for a discrete Visualizer hop."""

        if item.model_identity != "spotify_visualizer":
            return None
        return self._adjacent_binding_for_identity(item.current_display_identity, direction,
                                                   self._bindings if bindings is None else bindings)

    def visualizer_display_transfer_options(self, source_unit) -> tuple[bool, bool]:
        """Event-edge hover projection of the same live selector used by Edit."""
        available = self._live_display_bindings()
        source = next((entry for entry in available.values() if entry.unit is source_unit), None)
        if source is None:
            return False, False
        return tuple(self._adjacent_binding_for_identity(source.identity, direction, available) is not None
                     for direction in ("left", "right"))

    @staticmethod
    def _adjacent_binding_for_identity(display_identity, direction, available):
        """One identity/topology selector; neither hover nor QML derives neighbours.

        Left and right are the fullscreen glyphs' rule (``core.display_neighbours``): a display that overlaps the
        source horizontally (a vertical stack, of any widths) is on neither side."""
        from core.display_neighbours import neighbour_on_side

        direction = str(direction or "").strip().lower()
        if direction not in {"left", "right"}:
            return None
        source = available.get(display_identity)
        if source is None:
            return None

        def rect(binding: _DisplayBinding) -> tuple[float, float, float, float]:
            geometry = binding.geometry
            return float(geometry.x()), float(geometry.y()), float(geometry.width()), float(geometry.height())

        others = {candidate.identity: rect(candidate) for candidate in available.values()
                  if candidate.identity != source.identity}
        key = neighbour_on_side(rect(source), others, -1 if direction == "left" else 1)
        return None if key is None else available.get(key)

    def prepare_visualizer_display_transfer(self, source_unit: Any, direction: str) -> bool:
        """The pointer entered a transfer arrow (Edit's or the hover glyph's): prepare the display a click would move
        the Visualizer to, through the one live neighbour selector (1C.2). An edge, never polled; a hop after it
        adopts the prepared renderer, ``release_visualizer_display_preparation`` ends it."""

        available = self._live_display_bindings()
        source = next((entry for entry in available.values() if entry.unit is source_unit), None)
        if source is None:
            return False
        target = self._adjacent_binding_for_identity(source.identity, direction, available)
        return target is not None and self._prepare_visualizer_binding(target)

    def release_visualizer_display_preparation(self) -> bool:
        """The pointer left the arrow, or the drag turned back or ended: the prepared neighbour is released once."""

        owner, _unit = self._visualizer_provider()
        release = getattr(owner, "release_prepared_display", None)
        return bool(release()) if callable(release) else False

    def _prepare_visualizer_binding(self, target: _DisplayBinding) -> bool:
        owner, unit = self._visualizer_provider()
        prepare = getattr(owner, "prepare_display", None)
        if not callable(prepare) or unit is None or target.unit is unit:
            return False
        return bool(prepare(target.unit.runtime))

    def _on_visualizer_transfer_hover(self, item: CustomLayoutSessionItem, direction: str, hovered: bool) -> bool:
        """Edit's own transfer arrows: hovering one prepares its display; leaving it releases that."""

        if not hovered:
            return self.release_visualizer_display_preparation()
        target = self._adjacent_display_binding(item, direction)
        return target is not None and self._prepare_visualizer_binding(target)

    def _prepare_visualizer_near_seam(self, item: CustomLayoutSessionItem, binding: _DisplayBinding,
                                      proposed: QRect) -> None:
        """A Visualizer drag nearing the seam to a neighbouring display prepares that display (1C.2); turning back
        past the release distance ends it. Evaluated on the drag's own move samples (an edge per sample, no poll)."""

        geometry = binding.geometry
        width = max(1, proposed.width())
        gaps = {"left": proposed.left() - geometry.left(), "right": geometry.right() - proposed.right()}
        side = min(gaps, key=gaps.get)
        owner, _unit = self._visualizer_provider()
        prepared = getattr(owner, "prepared_display", None)
        target = self._adjacent_display_binding(item, side)
        if target is not None and gaps[side] <= width * _SEAM_PREPARE_FRACTION:
            if prepared is not target.unit.runtime:
                self._prepare_visualizer_binding(target)
        elif prepared is not None and not any(
                (neighbour := self._adjacent_display_binding(item, name)) is not None
                and neighbour.unit.runtime is prepared and gaps[name] <= width * _SEAM_RELEASE_FRACTION
                for name in gaps):
            self.release_visualizer_display_preparation()

    def transfer_display(
        self,
        item: CustomLayoutSessionItem,
        direction: str,
    ) -> bool:
        """Project one Visualizer working rect onto an adjacent retained display.

        This is the button-driven companion to pointer transfer (Edit's arrows and the hover transfer arrows, both
        through the overlay's ``transferItem``). It preserves shape/size when the target can contain them, keeps
        approximately the same relative screen position, and lets the session notification own the actual
        retained-scene admission transfer. A running Visualizer moves as one fade-through (the owner's
        ``move_display``, as a fullscreen swap: out where it is while the mode's GPU-held history is captured, the hop
        at zero opacity carrying it, in on the target; the operator, 7 Dec: the small card's swap kept no drift at full
        opacity): True when that move began, the hop following at its zero-opacity edge (``_run_arrow_hop``). A
        Visualizer that is not running hops at once, as before.
        """

        target = self._adjacent_display_binding(item, direction)
        source = self._bindings.get(item.current_display_identity)
        if target is None or source is None:
            return False
        owner, unit = self._visualizer_provider()
        move = getattr(owner, "move_display", None)
        session = self._session
        if (item.model_identity == "spotify_visualizer" and callable(move) and session is not None
                and unit is source.unit):
            hop = partial(self._run_arrow_hop, session, item, source.identity, target.identity, direction)
            if move(target.unit.runtime, end_expanded=False, hop=hop):
                logger.info("[CUSTOM_LAYOUT] Visualizer display hop begins (fade-through) direction=%s source=%s "
                            "target=%s", direction, source.identity, target.identity)
                return True
        return self._hop_display(item, source, target, direction)

    def _run_arrow_hop(self, session: CustomLayoutSession, item: CustomLayoutSessionItem, source_identity: Any,
                       target_identity: Any, direction: str) -> bool:
        """``transfer_display``'s fade-through at zero opacity: Edit's hop, if the arrow's move still stands (the same
        session, the card still on the display it left, that display's neighbour on the arrow's side the same), with the
        session notification that moves the retained scene (and the history it carries). False (nothing changed: the
        view fades back in where it is) otherwise, or when the transfer was refused."""

        if not self._active or self._session is not session or item.removed or item not in session.items():
            return False
        if item.current_display_identity != source_identity:
            return False                               # a drag moved it meanwhile
        source = self._bindings.get(source_identity)
        target = self._adjacent_display_binding(item, direction)
        if source is None or target is None or target.identity != target_identity:
            return False
        if not self._hop_display(item, source, target, direction):
            return False
        session.notify_item_changed(item)
        _owner, unit = self._visualizer_provider()
        return unit is target.unit

    def _hop_display(self, item: CustomLayoutSessionItem, source: _DisplayBinding, target: _DisplayBinding,
                     direction: str) -> bool:
        """Edit's display hop: the working rect projected onto ``target`` (the caller's session notification moves the
        retained scene)."""

        before_undo = self._capture_undo(item)
        projected = self._project_onto_display(item, source, target)
        self._visualizer_move_transfer_latch.clear()
        item.set_current_display(target.identity, monitor_route=target.monitor_route)
        item.set_geometry(projected)
        self._commit_discrete_undo(before_undo)
        logger.info(
            "[CUSTOM_LAYOUT] Visualizer display hop direction=%s source=%s target=%s rect=%s",
            direction,
            source.identity,
            target.identity,
            projected.getRect(),
        )
        return True

    def transfer_visualizer_presentation_to(self, target: Any) -> bool:
        """Retarget the retained fullscreen presentation without opening an ordinary layout session."""
        owner, source = self._visualizer_provider()
        if self._retired or self._active or owner is None or source is None or source is target:
            return False
        if target.is_retired or target not in self._participants_provider():
            return False
        home_runtime = owner.ordinary_presentation_runtime
        self._transfer_visualizer_between_units(source, target)
        owner.set_ordinary_presentation_runtime(home_runtime)
        return True

    def move_visualizer_to_display(self, target_unit: Any) -> bool:
        """Move the Visualizer onto ``target_unit``'s display and commit it, with no Edit chrome (plan 1B.12).

        The same transaction as Edit's display hop followed by Save (one session holding only the Visualizer,
        its working rect projected onto the target as the
        hop projects it, the cross-display scene coordinator's retained transfer, then the ordinary Save: commit, live
        promotion, release). Nothing of Edit shows: the source and target scenes are bound as a direct gesture binds
        its display (``bind_direct_custom_layout_session``: no chrome, no input taken), so the projected rect reaches
        the target's retained card and the working viewport reaches the controller exactly as in Edit, and Save
        promotes live (1C.2: unbound, Save refused its own promotion and rebuilt the whole runtime on every move).
        Refused (False, nothing changed) while any session is open, or when the Visualizer is not admitted or already
        on that display; a failed transfer leaves the source exactly as it was (the coordinator's own rollback) and
        the session is cancelled. False too when Save ended in a runtime reload: that is a rebuild, not a move.
        """
        if self._retired or self._settings_manager is None or self._active:
            return False
        bindings = self._live_display_bindings()
        target = next((binding for binding in bindings.values() if binding.unit is target_unit), None)
        if target is None:
            return False
        session = CustomLayoutSession()
        descriptors: dict[CustomLayoutKey, WidgetRuntimeDescriptor] = {}
        self._visualizer_pixels_per_world.clear()
        # Admission only reads the root: no copy of it on the move's GUI-thread path (1C.2).
        self._admit_visualizer_item(session, descriptors, bindings, self._widgets_without_copy())
        item = next(iter(session.items()), None)
        source = None if item is None else bindings.get(item.current_display_identity)
        if item is None or source is None or source.identity == target.identity:
            self._visualizer_pixels_per_world.clear()
            return False
        coordinator = QuickCustomLayoutSceneCoordinator(
            session, visualizer_transfer_handler=self._transfer_visualizer_display_transaction)
        for binding in bindings.values():
            coordinator.register_scene(binding.identity, binding.unit.runtime.scene_controller)
        self._bindings = bindings
        self._descriptors = descriptors
        self._session = session
        self._coordinator = coordinator
        # A chrome-less session, as a direct gesture's: no Edit, no Edit keys, no close-time pointer guard.
        self._direct = True
        self._direct_origin = QRect(item.current_global_rect)
        self._direct_offset = QPoint()
        self._active = True
        try:
            for binding in (source, target):
                binding.unit.runtime.scene_controller.bind_direct_custom_layout_session(
                    session, display_identity=binding.identity, display_origin=binding.geometry.topLeft())
            projected = self._project_onto_display(item, source, target)
            item.set_current_display(target.identity, monitor_route=target.monitor_route)
            item.set_geometry(projected)
            session.notify_item_changed(item)
        except Exception:
            logger.exception("[CUSTOM_LAYOUT] Visualizer display move failed; the source stays")
            self.cancel()
            return False
        logger.info("[CUSTOM_LAYOUT] Visualizer display move source=%s target=%s rect=%s",
                    source.identity, target.identity, projected.getRect())
        self._requested_reload = None
        saved = self.save()
        if self._requested_reload is not None:
            logger.error("[CUSTOM_LAYOUT] Visualizer display move ended in a runtime reload (%s); not a move",
                         self._requested_reload)
            return False
        return saved

    @staticmethod
    def _project_onto_display(
        item: CustomLayoutSessionItem, source: _DisplayBinding, target: _DisplayBinding,
    ) -> QRect:
        """The item's rect on ``target``: the same shape (scaled down only to fit) at the same relative position."""
        rect = QRect(item.current_global_rect)
        source_width = max(1.0, float(source.geometry.width()))
        source_height = max(1.0, float(source.geometry.height()))
        # QRect.center() is integer-valued and biases even-sized rectangles by
        # one pixel toward top/left.  A discrete hop then subtracts width/2 and
        # manufactures a deterministic 1px drift on every round-trip.  Project
        # the true geometric centre instead; pointer transfer has always used
        # continuous geometry and does not share this seam.
        rel_center_x = (
            float(rect.x()) + float(rect.width()) * 0.5 - float(source.geometry.x())
        ) / source_width
        rel_center_y = (
            float(rect.y()) + float(rect.height()) * 0.5 - float(source.geometry.y())
        ) / source_height

        scale = min(
            1.0,
            float(target.geometry.width()) / max(1.0, float(rect.width())),
            float(target.geometry.height()) / max(1.0, float(rect.height())),
        )
        width = max(1, int(round(float(rect.width()) * scale)))
        height = max(1, int(round(float(rect.height()) * scale)))
        target_center_x = float(target.geometry.x()) + rel_center_x * float(target.geometry.width())
        target_center_y = float(target.geometry.y()) + rel_center_y * float(target.geometry.height())
        local = QRect(
            int(round(target_center_x - width / 2.0)) - target.geometry.x(),
            int(round(target_center_y - height / 2.0)) - target.geometry.y(),
            width,
            height,
        )
        local = clamp_local_rect_to_bounds(
            local,
            target.geometry.size(),
            min_size=quick_custom_minimum_size(item),
        )
        return QRect(
            target.geometry.x() + local.x(),
            target.geometry.y() + local.y(),
            local.width(),
            local.height(),
        )

    def _publish_move_guides(
        self,
        display_identity: str,
        resolution: Any,
        frame_offset: QPoint | None = None,
    ) -> None:
        """Publish only peer-edge/centering assists for the active move sample.

        ``frame_offset`` is the item's edit frame's origin on its display (``_edit_frame``): the resolution is local
        to that frame, the Edit layer to the display.
        """

        if self._direct:
            return

        allowed_kinds = {"peer", "peer_center", "display_center"}
        shift_x = int(frame_offset.x()) if frame_offset is not None else 0
        shift_y = int(frame_offset.y()) if frame_offset is not None else 0

        def _collect(primary: object, assists: object, shift: int) -> tuple[tuple[int, str], ...]:
            result: list[tuple[int, str]] = []
            seen: set[tuple[int, str]] = set()
            for guide in tuple(primary or ()) + tuple(assists or ()):
                kind = str(getattr(guide, "kind", "") or "")
                if kind not in allowed_kinds:
                    continue
                entry = (int(getattr(guide, "position", 0)) + shift, kind)
                if entry in seen:
                    continue
                seen.add(entry)
                result.append(entry)
            return tuple(result)

        vertical = _collect(
            getattr(resolution, "vertical_guides", ()),
            getattr(resolution, "vertical_assists", ()),
            shift_x,
        )
        horizontal = _collect(
            getattr(resolution, "horizontal_guides", ()),
            getattr(resolution, "horizontal_assists", ()),
            shift_y,
        )
        target_identity = str(display_identity or "")
        for identity, binding in tuple(self._bindings.items()):
            try:
                scene = binding.unit.runtime.scene_controller
                if identity == target_identity:
                    scene.set_custom_layout_guides(
                        vertical=vertical,
                        horizontal=horizontal,
                    )
                else:
                    scene.set_custom_layout_guides()
            except (RuntimeError, AttributeError):
                # Guide projection is a transient edit-only side effect; a display
                # whose scene is not (or no longer) wired must never fail the
                # geometry gesture that triggered it.
                logger.debug(
                    "[CUSTOM_LAYOUT] Failed publishing transient guides display=%s",
                    identity,
                    exc_info=True,
                )

    def begin_resize(
        self,
        item: CustomLayoutSessionItem,
        handle: str,
        cursor: QPoint,
    ) -> bool:
        handle_id = str(handle or "")
        viewport_handles = {
            "left", "right", "top", "bottom",
            "top_left", "top_right", "bottom_left", "bottom_right",
        }
        content_corner_handles = {
            "content_top_left",
            "content_top_right",
            "content_bottom_left",
            "content_bottom_right",
        }
        is_viewport_handle = (
            item.viewport_resize_capable and handle_id in viewport_handles
        )
        if handle_id in {"left", "right", "top", "bottom"}:
            axis = "horizontal" if handle_id in {"left", "right"} else "vertical"
            if not (
                item.viewport_resize_capable
                or axis in item.content_extent_axes
            ):
                return False
        elif handle_id in content_corner_handles:
            if (
                not item.resize_capable
                or item.viewport_resize_capable
                or not {"horizontal", "vertical"}.issubset(item.content_extent_axes)
            ):
                return False
        elif not item.resize_capable:
            return False

        # A family may explicitly expose real painted leading clearance for a
        # reversed CUSTOM content card. Sample it ONCE at the gesture boundary,
        # never on pointer motion or normal rendering. The authored dimensions
        # remain the independent Restore Size reference; this lowers only the
        # selected session's *horizontal* content minimum, not its Y floor or
        # collision policy. No opt-in property means the existing safe minimum.
        if handle_id == "left" and not item.viewport_resize_capable:
            descriptor = self._descriptors.get(item.source_key)
            if descriptor is not None and descriptor.content_extent_floor_at_authored_size:
                binding = self._bindings.get(item.current_display_identity)
                presenter = getattr(getattr(binding, "unit", None), "presenter", None)
                lookup = getattr(presenter, "presentation_for_widget_id", None)
                presentation = lookup(item.model_identity) if callable(lookup) else None
                root = getattr(presentation, "item", None)
                # A retired QQuickItem is never a licence to shrink the card.
                # Use the ordinary authored floor if the retained family cannot
                # provide its measured Edit-only paint clearance at this boundary.
                try:
                    raw_allowance = (
                        root.property("customLeadingTrimAllowance") if root is not None else None
                    )
                    allowance = float(raw_allowance)
                except (TypeError, ValueError, OverflowError, RuntimeError):
                    allowance = 0.0
                configured_width, configured_height = descriptor.content_extent_minimum_size or (1, 1)
                authored_width, authored_height = item.authored_reference_size or (1, 1)
                if not math.isfinite(allowance) or allowance <= 0.0:
                    allowance = 0.0
                # Never invent more clearance than the retained family reported;
                # keep the card usable even if a stale QML item returns nonsense.
                allowance = min(allowance, max(0.0, float(authored_width) - 48.0))
                item.content_extent_minimum_size = (
                    max(int(configured_width) if allowance == 0 else 1,
                        int(math.ceil(float(authored_width) - allowance))),
                    max(int(configured_height), int(authored_height)),
                )

        # One item has one active geometry gesture owner. If a child pointer
        # stream was interrupted and a parent handle takes over, retire only the
        # transient child origin before capturing the parent resize origin.
        self.cancel_child_gesture(item)

        uniform_scale = None
        if is_viewport_handle:
            uniform_scale = self._visualizer_pixels_per_world.get(item.source_key)
            if item.framed_visualizer:
                extent=item.current_viewport_extent
                if extent is None:
                    raise RuntimeError('Framed viewport resize requires its admitted extent')
                # Framed scenes calibrate their lens against the reference
                # height. This also admits historical independent stage aspects
                # without changing the view on the first side gesture.
                uniform_scale=pixels_per_world_from_geometry(item.current_global_rect,extent,
                    geometry_kind=item.geometry_kind,framed_visualizer=True)
            if (
                uniform_scale is None
                or not math.isfinite(float(uniform_scale))
                or float(uniform_scale) <= 0.0
            ):
                raise RuntimeError(
                    "CUSTOM visualizer resize has no stable pixels-per-world authority"
                )
            uniform_scale = float(uniform_scale)
        self._resize_origins[item.source_key] = _ResizeOrigin(
            rect=QRect(item.current_global_rect),
            cursor=QPoint(cursor),
            scale=float(item.resize_scale),
            viewport_extent=item.current_viewport_extent,
            visualizer_uniform_scale=uniform_scale,
        )
        self._begin_undo_gesture(item, "parent_resize")
        return True

    def update_resize(
        self,
        item: CustomLayoutSessionItem,
        handle: str,
        cursor: QPoint,
        finalize: bool,
    ) -> bool:
        origin = self._resize_origins.get(item.source_key)
        if origin is None:
            return False
        handle_id = str(handle or "")
        if handle_id in {"left", "right", "top", "bottom"}:
            if item.viewport_resize_capable:
                changed = self._resize_viewport_edge(item, origin, handle_id, cursor)
            else:
                changed = self._resize_content_edge(item, origin, handle_id, cursor)
        elif handle_id.startswith("content_"):
            changed = self._resize_content_corner(item, origin, handle_id, cursor)
        elif (
            item.viewport_resize_capable
            and handle_id in {
                "top_left", "top_right", "bottom_left", "bottom_right"
            }
        ):
            changed = self._resize_viewport_corner(item, origin, handle_id, cursor)
        else:
            changed = self._resize_uniform_drag(item, origin, handle_id, cursor)
        if finalize:
            self._resize_origins.pop(item.source_key, None)
            self._finish_undo_gesture("parent_resize")
            # Release ends the gesture: retire the transient alignment guides the
            # live resize samples published (same boundary as move's finishMove).
            self._clear_all_guides()
        return changed

    def begin_child_resize(
        self,
        item: CustomLayoutSessionItem,
        role_id: str,
        handle: str,
        cursor: QPoint,
        visible_width: float,
        visible_height: float,
        normalization_width: float,
        normalization_height: float,
        size_compensation_width: float = 1.0,
        size_compensation_height: float = 1.0,
    ) -> bool:
        """Begin one descriptor-gated child-size gesture.

        QML reports only the currently rendered child dimensions so pointer
        deltas remain correct through outer uniform transforms. Python owns the
        normalized factor math and persistence. ``size_compensation_*`` is the
        family's rendered/requested ratio for a role whose drawn size it bounds
        (Media's volume track by its lane): the gesture resizes from what is
        drawn, not from a saved scale the bound hides.
        """

        role = item.child_role(role_id)
        handle_id = str(handle or "")
        if role is None or not role.admits_resize_handle(handle_id):
            return False
        try:
            width = float(visible_width)
            height = float(visible_height)
            norm_width = float(normalization_width)
            norm_height = float(normalization_height)
        except (TypeError, ValueError):
            return False
        try:
            compensation_w = float(size_compensation_width)
            compensation_h = float(size_compensation_height)
        except (TypeError, ValueError):
            compensation_w = compensation_h = 1.0
        if not (
            math.isfinite(width)
            and math.isfinite(height)
            and math.isfinite(norm_width)
            and math.isfinite(norm_height)
            and width > 1.0
            and height > 1.0
            and norm_width > 1.0e-6
            and norm_height > 1.0e-6
        ):
            return False
        # A new child gesture owns this item exclusively. Retire any stale
        # parent/move origin left by an interrupted pointer stream rather than
        # allowing one prior gesture to leak into a repeat adjustment.
        self._resize_origins.pop(item.source_key, None)
        self._child_move_origins.pop(item.source_key, None)
        self._child_resize_origins[item.source_key] = _ChildResizeOrigin(
            role_id=role.role_id,
            handle=handle_id,
            cursor=QPoint(cursor),
            visible_width=width,
            visible_height=height,
            normalization_width=norm_width,
            normalization_height=norm_height,
            size=item.child_size(role.role_id),
            size_compensation_width=compensation_w,
            size_compensation_height=compensation_h,
            mirror_x=bool(item.child_mirror_x.get(role.role_id, False)),
        )
        self._begin_undo_gesture(item, "child_resize")
        return True

    def update_child_resize(
        self,
        item: CustomLayoutSessionItem,
        role_id: str,
        handle: str,
        cursor: QPoint,
        finalize: bool,
    ) -> bool:
        origin = self._child_resize_origins.get(item.source_key)
        role = item.child_role(role_id)
        handle_id = str(handle or "")
        if (
            origin is None
            or role is None
            or origin.role_id != role.role_id
            or origin.handle != handle_id
            or not role.admits_resize_handle(handle_id)
        ):
            if finalize:
                self._child_resize_origins.pop(item.source_key, None)
            return False

        resolved = resolve_child_resize_geometry(
            role,
            origin.size,
            handle=_mirrored_handle(handle_id, origin.mirror_x),
            raw_dx=_mirrored_dx(float(cursor.x() - origin.cursor.x()), origin.mirror_x),
            raw_dy=float(cursor.y() - origin.cursor.y()),
            visible_width=origin.visible_width,
            visible_height=origin.visible_height,
            normalization_width=origin.normalization_width,
            normalization_height=origin.normalization_height,
            outer_scale=float(item.resize_scale),
            size_compensation_width=origin.size_compensation_width,
            size_compensation_height=origin.size_compensation_height,
        )
        next_size = resolved.geometry
        changed = item.set_child_size(role.role_id, next_size)
        if changed:
            item.current_size_payload = update_child_geometry_payload(
                item.current_size_payload,
                item.custom_child_roles,
                item.current_child_sizes,
            )
        if finalize:
            self._child_resize_origins.pop(item.source_key, None)
            self._finish_undo_gesture("child_resize")
        self._note_fullscreen_draft()       # Fullscreen Edit: Now Playing's parts are its draft too
        return changed

    def preview_child_resize(
        self,
        item: CustomLayoutSessionItem,
        role_id: str,
        handle: str,
        cursor: QPoint,
    ) -> QPoint | None:
        """Return the descriptor-bounded pointer equivalent without mutation.

        QML collision/containment needs a live rectangle before committing a
        resize sample.  Feeding it the raw pointer used to let an extreme drag
        grow the parent beyond a child's descriptor maximum and leave permanent
        empty space.  Preview and commit now share the exact same resolver.
        """

        origin = self._child_resize_origins.get(item.source_key)
        role = item.child_role(role_id)
        handle_id = str(handle or "")
        if (
            origin is None
            or role is None
            or origin.role_id != role.role_id
            or origin.handle != handle_id
            or not role.admits_resize_handle(handle_id)
        ):
            return None
        resolved = resolve_child_resize_geometry(
            role,
            origin.size,
            handle=_mirrored_handle(handle_id, origin.mirror_x),
            raw_dx=_mirrored_dx(float(cursor.x() - origin.cursor.x()), origin.mirror_x),
            raw_dy=float(cursor.y() - origin.cursor.y()),
            visible_width=origin.visible_width,
            visible_height=origin.visible_height,
            normalization_width=origin.normalization_width,
            normalization_height=origin.normalization_height,
            outer_scale=float(item.resize_scale),
            size_compensation_width=origin.size_compensation_width,
            size_compensation_height=origin.size_compensation_height,
        )
        width_delta = resolved.visible_width - origin.visible_width
        height_delta = resolved.visible_height - origin.visible_height
        if role.centered_resize:
            width_delta *= 0.5
            height_delta *= 0.5
        logical_dx = -width_delta if _mirrored_handle(handle_id, origin.mirror_x).endswith("left") else width_delta
        return QPoint(
            origin.cursor.x() + int(round(_mirrored_dx(logical_dx, origin.mirror_x))),
            origin.cursor.y()
            + int(round(-height_delta if (handle_id == "top" or handle_id.startswith("top_")) else height_delta)),
        )

    def begin_child_move(
        self,
        item: CustomLayoutSessionItem,
        role_id: str,
        cursor: QPoint,
        normalization_width: float,
        normalization_height: float,
        placement_compensation_x: float = 0.0,
        placement_compensation_y: float = 0.0,
    ) -> bool:
        """Begin one authored-relative child placement gesture.

        The retained overlay reports pointer coordinates and the role's stable
        authored normalization box. Python owns the persisted normalized offset;
        QML remains only the live presentation/collision admission surface.
        """

        role = item.child_role(role_id)
        if role is None or not role.movable:
            return False
        try:
            norm_width = float(normalization_width)
            norm_height = float(normalization_height)
            compensation_x = float(placement_compensation_x)
            compensation_y = float(placement_compensation_y)
        except (TypeError, ValueError):
            return False
        if not (
            math.isfinite(norm_width)
            and math.isfinite(norm_height)
            and math.isfinite(compensation_x)
            and math.isfinite(compensation_y)
            and norm_width > 1.0e-6
            and norm_height > 1.0e-6
        ):
            return False
        self._resize_origins.pop(item.source_key, None)
        self._child_resize_origins.pop(item.source_key, None)
        self._child_move_origins[item.source_key] = _ChildMoveOrigin(
            role_id=role.role_id,
            cursor=QPoint(cursor),
            normalization_width=norm_width,
            normalization_height=norm_height,
            placement_compensation_x=compensation_x,
            placement_compensation_y=compensation_y,
            geometry=item.child_size(role.role_id),
            mirror_x=bool(item.child_mirror_x.get(role.role_id, False)),
        )
        self._begin_undo_gesture(item, "child_move")
        # --geo is an opt-in, event-boundary diagnostic. Do not log pointer
        # samples, render frames, provider content or mutable user data.
        if is_geometry_logging_enabled():
            starting = item.child_size(role.role_id)
            logger.info(
                "[CUSTOM_LAYOUT] [GEO_CHILD] begin widget=%s role=%s "
                "parent=%s cursor=(%s,%s) offset=(%.6f,%.6f) "
                "compensation=(%.2f,%.2f) norm=(%.1f,%.1f) scale=%.4f",
                item.source_key.widget_id, role.role_id,
                item.current_global_rect.getRect(), cursor.x(), cursor.y(),
                starting.x_offset, starting.y_offset, compensation_x,
                compensation_y, norm_width, norm_height, item.resize_scale,
            )
        return True

    def update_child_move(
        self,
        item: CustomLayoutSessionItem,
        role_id: str,
        cursor: QPoint,
        finalize: bool,
    ) -> bool:
        origin = self._child_move_origins.get(item.source_key)
        role = item.child_role(role_id)
        if (
            origin is None
            or role is None
            or not role.movable
            or origin.role_id != role.role_id
        ):
            if finalize:
                self._child_move_origins.pop(item.source_key, None)
            return False

        next_geometry = resolve_child_move_geometry(
            role,
            origin.geometry,
            raw_dx=_mirrored_dx(float(cursor.x() - origin.cursor.x()), origin.mirror_x),
            raw_dy=float(cursor.y() - origin.cursor.y()),
            normalization_width=origin.normalization_width,
            normalization_height=origin.normalization_height,
            outer_scale=float(item.resize_scale),
            placement_compensation_x=origin.placement_compensation_x,
            placement_compensation_y=origin.placement_compensation_y,
        )
        changed = item.set_child_size(role.role_id, next_geometry)
        if changed:
            item.current_size_payload = update_child_geometry_payload(
                item.current_size_payload,
                item.custom_child_roles,
                item.current_child_sizes,
            )
        self._note_fullscreen_draft()       # Fullscreen Edit: Now Playing's parts are its draft too
        if finalize:
            self._child_move_origins.pop(item.source_key, None)
            last = self._undo_history[-1] if self._undo_history else None
            self._finish_undo_gesture("child_move")
            recorded = self._undo_history[-1] if self._undo_history else None
            # The release's semantic corner pin (``set_child_semantic_anchor``, sent by the child layer right after
            # this) belongs to the same gesture: one undo step restores both.
            self._child_move_release = (item, recorded) if recorded is not None and recorded is not last else None
            if is_geometry_logging_enabled():
                logger.info(
                    "[CUSTOM_LAYOUT] [GEO_CHILD] end widget=%s role=%s "
                    "parent=%s cursor_delta=(%s,%s) offset=(%.6f,%.6f) "
                    "compensation=(%.2f,%.2f) changed=%s",
                    item.source_key.widget_id, role.role_id,
                    item.current_global_rect.getRect(),
                    cursor.x() - origin.cursor.x(),
                    cursor.y() - origin.cursor.y(),
                    next_geometry.x_offset, next_geometry.y_offset,
                    origin.placement_compensation_x,
                    origin.placement_compensation_y, changed,
                )
        return changed

    def swap_column_rail_roles(
        self, item: CustomLayoutSessionItem, source: str, target: str
    ) -> bool:
        """Reorder a whole list column once on release; no per-row edits or I/O."""
        family = item.source_key.widget_id
        authored = COLUMN_RAIL_IDS.get(family)
        if authored is None or not self._active or self._session is None:
            return False
        current = normalize_column_rails(
            family, item.current_size_payload.get(COLUMN_RAILS_PAYLOAD_KEY)
        )
        if current is None:
            flipped = item.child_size("header").alignment == "right"
            if family in ("reddit", "reddit2"):
                current = ("title", "age", "ago") if flipped else authored
            else:
                current = ("sender", "subject", "timestamp") if flipped else authored
        updated = swap_column_rails(family, current, source, target)
        if updated is None:
            return False
        before = self._capture_undo(item)
        payload = dict(item.current_size_payload)
        payload[COLUMN_RAILS_PAYLOAD_KEY] = list(updated)
        item.current_size_payload = payload
        self._commit_discrete_undo(before)
        return True

    def flip_child_alignment(
        self, item: CustomLayoutSessionItem, role_id: str
    ) -> bool:
        """Toggle one descriptor-admitted role alignment in the shared payload.

        This is an explicit Edit-mode click transaction, not pointer cadence. The
        role stays inside the existing ``child_geometry`` carrier so Save/Cancel/
        Restore/slots keep one authority and family rendering only projects it.
        """

        role = item.child_role(role_id)
        if role is None or not role.alignment_flip:
            return False
        before_undo = self._capture_undo(item)
        next_geometry = flip_child_alignment(role, item.child_size(role.role_id))
        changed = item.set_child_size(role.role_id, next_geometry)
        if changed:
            self._commit_discrete_undo(before_undo)
            item.current_size_payload = update_child_geometry_payload(
                item.current_size_payload,
                item.custom_child_roles,
                item.current_child_sizes,
            )
            if is_geometry_logging_enabled():
                logger.info(
                    "[CUSTOM_LAYOUT] [GEO_CHILD] flip widget=%s role=%s "
                    "alignment=%s parent=%s",
                    item.source_key.widget_id, role.role_id,
                    next_geometry.alignment, item.current_global_rect.getRect(),
                )
        return changed

    def set_child_semantic_anchor(
        self,
        item: CustomLayoutSessionItem,
        role_id: str,
        anchor: str | None,
    ) -> bool:
        """Commit one descriptor-admitted semantic corner anchor."""

        role = item.child_role(role_id)
        release = self._child_move_release
        self._child_move_release = None
        if role is None or not role.semantic_corner_anchor:
            return False
        # The pin a child move's release sets is part of that move: its recorded step (still the latest) already
        # holds the state before the move, so undo restores both at once (one gesture, one step).
        folded = (release is not None and release[0] is item and bool(self._undo_history)
                  and self._undo_history[-1] is release[1] and self._undo_pending is None)
        before_undo = self._capture_undo(item)
        if anchor and item.child_mirror_x.get(role.role_id, False):
            anchor = _mirrored_anchor(str(anchor))
        next_geometry = set_child_semantic_anchor(
            role, item.child_size(role.role_id), anchor
        )
        changed = item.set_child_size(role.role_id, next_geometry)
        if changed:
            item.current_size_payload = update_child_geometry_payload(
                item.current_size_payload,
                item.custom_child_roles,
                item.current_child_sizes,
            )
            if not folded:
                self._commit_discrete_undo(before_undo)
        return changed

    def cancel_child_gesture(self, item: CustomLayoutSessionItem) -> None:
        """Retire transient child pointer origins without mutating committed state."""

        self._child_resize_origins.pop(item.source_key, None)
        self._child_move_origins.pop(item.source_key, None)
        if self._undo_pending is not None and self._undo_pending[1].item is item:
            self._finish_undo_gesture()

    def clear_child_content_extent(self, item: CustomLayoutSessionItem) -> bool:
        """Retire selected-Edit-only containment without changing outer geometry."""

        if item.child_content_requirement is None:
            return False
        item.child_content_requirement = None
        return True

    def ensure_child_content_extent(
        self,
        item: CustomLayoutSessionItem,
        required_width: float,
        required_height: float,
    ) -> bool:
        """Never enlarge an outer widget in response to a child edit.

        This defensive boundary also rejects stale QML or external callers
        trying to publish an obsolete growth demand. The selected child editor
        clamps painted occupancy to its containing surface, while outer handles
        remain the only source of parent size changes.
        """
        return False

    def resize_wheel(
        self,
        item: CustomLayoutSessionItem,
        angle_delta_y: int,
    ) -> bool:
        if not item.resize_capable:
            return False
        before_undo = self._capture_undo(item)
        changed = self._apply_uniform_scale(
            item,
            uniform_wheel_scale(item.resize_scale, angle_delta_y),
            QRect(item.current_global_rect),
        )
        self._commit_discrete_undo(before_undo)
        # Wheel resize is intentionally free of magnetic snapping, but nearby peer
        # alignment is still useful visual feedback.  Resolve the same peer-line
        # metadata against the already-applied free geometry and publish only its
        # guides; never feed the resolver's suggested scale back into geometry.
        self._publish_uniform_wheel_guides(item)
        return changed

    def _publish_uniform_wheel_guides(
        self, item: CustomLayoutSessionItem
    ) -> None:
        binding = self._bindings.get(item.current_display_identity)
        if binding is None:
            self._clear_all_guides()
            return
        rect = QRect(item.current_global_rect)
        frame = self._edit_frame(item, binding)
        snap = resolve_uniform_scale_snap(
            float(item.resize_scale),
            center_x=(
                float(rect.x()) + float(rect.width()) / 2.0
                - float(frame.x())
            ),
            top=float(rect.y()) - float(frame.y()),
            free_width=float(rect.width()),
            free_height=float(rect.height()),
            display_size=frame.size(),
            peer_rects=self._peer_local_rects(item, binding),
        )
        self._publish_move_guides(
            item.current_display_identity,
            SnapResolution(
                rect=QRect(rect),
                vertical_guides=snap.vertical_guides,
                horizontal_guides=snap.horizontal_guides,
            ),
            frame.topLeft() - binding.geometry.topLeft(),
        )

    def _live_display_bindings(self) -> dict[str, _DisplayBinding]:
        result: dict[str, _DisplayBinding] = {}
        for unit in self._participants_provider():
            if getattr(unit, "is_retired", False):
                continue
            screen = unit.runtime.window.bound_screen
            if screen is None:
                continue
            identity = get_screen_signature(screen)
            result[identity] = _DisplayBinding(
                identity=identity,
                monitor_route=str(int(unit.screen_index) + 1),
                unit=unit,
                screen=screen,
                geometry=QRect(screen.geometry()),
            )
        return result

    def _admit_ordinary_items(
        self,
        session: CustomLayoutSession,
        descriptors: dict[CustomLayoutKey, WidgetRuntimeDescriptor],
        binding: _DisplayBinding,
        widgets: Mapping[str, Any],
    ) -> None:
        for widget_id in binding.unit.presenter.bound_widget_ids:
            descriptor = get_widget_runtime_descriptor(widget_id)
            if descriptor is None or not descriptor.supports_layout_edit_mode:
                continue
            geometry = binding.unit.presenter.geometry_for(widget_id)
            presentation = binding.unit.presenter.presentation_for_widget_id(widget_id)
            if geometry is None or presentation is None:
                continue
            global_rect = QRect(
                binding.geometry.x() + int(round(geometry.x)),
                binding.geometry.y() + int(round(geometry.y)),
                max(1, int(round(geometry.width))),
                max(1, int(round(geometry.height))),
            )
            payload = capture_quick_size_payload(descriptor, presentation, global_rect)
            section = widgets.get(widget_id, {})
            enabled_default = bool(
                require_canonical_default(f"widgets.{widget_id}.enabled")
            )
            enabled = (
                bool(section.get("enabled", enabled_default))
                if isinstance(section, Mapping)
                else enabled_default
            )
            geometry_variant = geometry_variant_for_presentation(
                widget_id, presentation, widgets
            )
            key = CustomLayoutKey(
                widget_id,
                binding.identity,
                geometry_variant,
            )

            # CUSTOM resize scale is absolute against the authored/reference
            # presentation, not relative to whichever shrunken rectangle was
            # saved last time.  Persisting the scalar prevents 40% -> 16% ->
            # 6.4% compounding across Save/recreation cycles.
            baseline_resize_scale = 1.0
            committed_entry = resolve_quick_custom_entry(
                widgets,
                binding.screen,
                widget_id,
                geometry_variant=geometry_variant,
            )
            if committed_entry is not None:
                raw_scale = committed_entry.size_payload.get(
                    CUSTOM_LAYOUT_RESIZE_SCALE_PAYLOAD_KEY
                )
                try:
                    parsed_scale = float(raw_scale)
                except (TypeError, ValueError):
                    parsed_scale = 0.0
                if math.isfinite(parsed_scale) and parsed_scale > 0.0:
                    baseline_resize_scale = parsed_scale

            # A previously-saved content-extent box (a side-drag reflow) is the
            # authoritative reference for this family's edit envelope. Using the
            # committed box rather than the live preferred size keeps the H9
            # canonicalization below a no-op instead of collapsing the reflowed
            # axis back to the authored aspect.
            content_axes = frozenset(descriptor.content_extent_axes)
            committed_content_extent: tuple[float, float] | None = None
            if content_axes and committed_entry is not None:
                committed_content_extent = _parse_content_extent(
                    committed_entry.size_payload.get("content_extent")
                )

            committed_child_sizes: dict[str, CustomChildSize] = {}
            if descriptor.custom_child_roles and committed_entry is not None:
                raw_child_geometry = committed_entry.size_payload.get(
                    CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY
                )
                committed_child_sizes = normalize_child_geometry(
                    raw_child_geometry, descriptor.custom_child_roles
                )
                if isinstance(raw_child_geometry, Mapping):
                    # Preserve future/unknown role records exactly, but drop the
                    # explicitly rejected feed experiment in the in-memory edit
                    # transaction. Only a normal Save/slot commit persists it.
                    retired = _RETIRED_CHILD_ROLE_IDS.get(widget_id, frozenset())
                    admitted = {
                        role_id: value for role_id, value in raw_child_geometry.items()
                        if str(role_id) not in retired
                    }
                    if widget_id in {"clock", "clock2", "clock3"}:
                        # The face is now center-fixed. Retire only its old
                        # experimental placement keys on normal CUSTOM admission;
                        # preserve its authored-relative scale and every unknown
                        # future field until the existing Save/slot transaction.
                        face = admitted.get("clock_face")
                        if isinstance(face, Mapping):
                            centered_face = dict(face)
                            centered_face.pop("x_offset", None)
                            centered_face.pop("y_offset", None)
                            admitted["clock_face"] = centered_face
                    payload = dict(payload)
                    if admitted:
                        payload[CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY] = admitted
                    else:
                        payload.pop(CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY, None)

            # For retained uniform-transform families, the QML preferred size
            # is the exact authored reference on every admission. Derive the
            # current absolute scale from committed geometry even when metadata
            # exists so a display/layout change cannot leave stale scalar truth.
            # This also migrates H9 geometry-only entries and Gmail cleanly.
            if is_uniform_transform_resize_mode(
                descriptor.custom_layout_resize_mode
            ):
                qml_item = getattr(presentation, "item", None)
                if qml_item is not None:
                    if committed_content_extent is not None:
                        preferred_width = float(committed_content_extent[0])
                        preferred_height = float(committed_content_extent[1])
                    else:
                        try:
                            preferred_width = float(
                                qml_item.property("preferredContentWidth") or 0.0
                            )
                            preferred_height = float(
                                qml_item.property("preferredContentHeight") or 0.0
                            )
                        except (TypeError, ValueError, RuntimeError):
                            preferred_width = 0.0
                            preferred_height = 0.0
                    if preferred_width > 0.0 and preferred_height > 0.0:
                        inferred_scale = min(
                            float(global_rect.width()) / preferred_width,
                            float(global_rect.height()) / preferred_height,
                        )
                        if math.isfinite(inferred_scale) and inferred_scale > 0.0:
                            baseline_resize_scale = inferred_scale

                            # H9 whole-card scaling letterboxes whenever a stale
                            # committed rectangle has a different aspect ratio
                            # from the authored preferred card. The card pixels are
                            # centred inside that dead outer area, while CUSTOM's
                            # frame historically outlined the dead rectangle. That
                            # is the source of the bizarre over-tall Reddit edit
                            # bars after older vertical-content geometry commits.
                            # Canonicalize only the edit/session envelope to the
                            # *actual visible retained card bounds*. Pixel output
                            # is unchanged; Save merely retires the invisible dead
                            # axis from persisted geometry, and Cancel keeps the
                            # same visible card centre/scale.
                            visible_width = max(
                                1, int(round(preferred_width * inferred_scale))
                            )
                            visible_height = max(
                                1, int(round(preferred_height * inferred_scale))
                            )
                            if (
                                visible_width != global_rect.width()
                                or visible_height != global_rect.height()
                            ):
                                original = QRect(global_rect)
                                global_rect = QRect(
                                    int(
                                        round(
                                            float(original.x())
                                            + (original.width() - visible_width) / 2.0
                                        )
                                    ),
                                    int(
                                        round(
                                            float(original.y())
                                            + (original.height() - visible_height) / 2.0
                                        )
                                    ),
                                    visible_width,
                                    visible_height,
                                )
                                logger.info(
                                    "[CUSTOM_LAYOUT] Canonicalized uniform edit "
                                    "envelope widget=%s assigned=%s visible=%s "
                                    "scale=%.4f",
                                    widget_id,
                                    original.getRect(),
                                    global_rect.getRect(),
                                    inferred_scale,
                                )

            # Carry a committed content-extent box into the session payload so
            # entering edit mode keeps the reflow (the edit overlay republishes
            # current_size_payload through apply_custom_layout_size_payload). No
            # committed box means the family stays uniform until its first side
            # drag establishes one.
            if content_axes and committed_content_extent is not None:
                payload = dict(payload)
                payload["content_extent"] = [
                    committed_content_extent[0],
                    committed_content_extent[1],
                ]

            # One widget-wide list order is part of the committed CUSTOM carrier.
            # It must survive a new Edit session and a different display generation,
            # but never leak into authored mode or unrelated widget families.
            if committed_entry is not None and widget_id in COLUMN_RAIL_IDS:
                committed_order = normalize_column_rails(
                    widget_id,
                    committed_entry.size_payload.get(COLUMN_RAILS_PAYLOAD_KEY),
                )
                if committed_order is not None:
                    payload[COLUMN_RAILS_PAYLOAD_KEY] = list(committed_order)

            # Per-widget Restore Size has a different authority from the edit
            # admission baseline.  The display presenter retains the current
            # *unstacked authored* rectangle even when the live retained item is
            # replaying a committed CUSTOM shape.  Capture only its dimensions:
            # Restore Size must never own authored X/Y or display routing.
            authored_geometry = binding.unit.presenter.authored_geometry_for(widget_id)
            if authored_geometry is not None:
                authored_width = max(1, int(round(authored_geometry.width)))
                authored_height = max(1, int(round(authored_geometry.height)))
            else:
                # Defensive fallback for a family without a base-geometry
                # record.  Undo the admitted absolute CUSTOM scale so this is
                # still a size reference rather than a second position source.
                authored_width = max(
                    1,
                    int(round(float(global_rect.width()) / max(1.0e-6, baseline_resize_scale))),
                )
                authored_height = max(
                    1,
                    int(round(float(global_rect.height()) / max(1.0e-6, baseline_resize_scale))),
                )
            authored_rect = QRect(0, 0, authored_width, authored_height)
            authored_payload = capture_quick_size_payload(
                descriptor,
                presentation,
                authored_rect,
            )
            authored_payload.pop("content_extent", None)

            content_extent_minimum_size = descriptor.content_extent_minimum_size
            if descriptor.content_extent_floor_at_authored_size:
                configured_min_width, configured_min_height = (
                    content_extent_minimum_size or (1, 1)
                )
                content_extent_minimum_size = (
                    max(int(configured_min_width), authored_width),
                    max(int(configured_min_height), authored_height),
                )

            item = CustomLayoutSessionItem(
                source_key=key,
                model_identity=widget_id,
                baseline_global_rect=global_rect,
                current_global_rect=global_rect,
                baseline_size_payload=payload,
                current_size_payload=payload,
                baseline_enabled=enabled,
                current_enabled=enabled,
                resize_capable=descriptor.supports_layout_resize_edit,
                baseline_resize_scale=baseline_resize_scale,
                resize_scale=baseline_resize_scale,
                source_monitor_route=get_effective_monitor_value_for_widget(
                    widget_id, widgets
                ),
                content_extent_axes=content_axes,
                content_extent_minimum_size=content_extent_minimum_size,
                baseline_content_extent=committed_content_extent,
                custom_child_roles=descriptor.custom_child_roles,
                child_collision_enabled=self._resolve_child_collision_enabled(
                    widgets,
                    descriptor,
                ),
                baseline_child_sizes=committed_child_sizes,
                current_child_sizes=committed_child_sizes,
                size_reset_capable=descriptor.requires_size_reset_affordance,
                authored_reference_size=(authored_width, authored_height),
                authored_size_payload=authored_payload,
                # A never-placed card follows its content like a content-sized
                # entry (as Settings Arrange saves it): Save must not freeze a
                # still-loading card (Weather before data) as a fixed box.
                content_sized=bool(
                    committed_entry is None
                    or committed_entry.size_payload.get("_size_from_content") is True
                ),
                baseline_content_sized=bool(
                    committed_entry is None
                    or committed_entry.size_payload.get("_size_from_content") is True
                ),
                placement_anchor=(
                    str(committed_entry.size_payload.get("_placement_anchor") or "").strip()
                    if committed_entry is not None else None
                ),
                baseline_placement_anchor=(
                    str(committed_entry.size_payload.get("_placement_anchor") or "").strip()
                    if committed_entry is not None else None
                ),
            )
            session.add_item(item)
            descriptors[key] = descriptor

    def _widgets_without_copy(self) -> dict[str, Any]:
        """The widgets root for reading, or for a commit that assigns section entries and never changes a stored
        value in place (``SettingsManager.get_widgets_map_to_write``). A settings owner without that read (a draft)
        hands out its copying one."""
        read = getattr(self._settings_manager, "get_widgets_map_to_write", None)
        return read() if callable(read) else self._settings_manager.get_widgets_map()

    def _admit_visualizer_item(
        self,
        session: CustomLayoutSession,
        descriptors: dict[CustomLayoutKey, WidgetRuntimeDescriptor],
        bindings: Mapping[str, _DisplayBinding],
        widgets: Mapping[str, Any],
        presentation: Any = None,
    ) -> None:
        """Admit the Visualizer item from its drawn presentation, or from ``presentation`` when given (Fullscreen
        Edit's Save: the ordinary card's record, since the scene draws the display-wide one)."""
        owner, unit = self._visualizer_provider()
        descriptor = get_widget_runtime_descriptor("spotify_visualizer")
        if owner is None or unit is None or descriptor is None:
            return
        binding = next(
            (entry for entry in bindings.values() if entry.unit is unit),
            None,
        )
        if binding is None:
            return
        if presentation is None:
            render_item = unit.runtime.scene_controller.visualizer_item
            presentation = None if render_item is None else render_item.presentation
        if presentation is None:
            return
        x, y, width, height = presentation.outer_rect
        global_rect = QRect(
            binding.geometry.x() + int(round(x)),
            binding.geometry.y() + int(round(y)),
            max(1, int(round(width))),
            max(1, int(round(height))),
        )
        extent = normalize_viewport_extent(presentation.viewport_extent)
        payload: dict[str, Any] = {
            "width": global_rect.width(),
            "height": global_rect.height(),
        }
        if extent is not None:
            payload["viewport_extent"] = [extent[0], extent[1]]
        # Preserve all capable-mode orientations even when the currently selected
        # freeform 3D mode (for example Sphere) does not consume or expose them. Sphere
        # therefore renders at 0° without erasing dormant per-mode layout state.
        rotations = normalize_content_rotation_by_mode(
            owner.controller.committed_content_rotations
        )
        if rotations:
            payload[CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY] = rotations
        geometry_variant = geometry_variant_for_presentation(
            "spotify_visualizer", owner, widgets
        )
        key = CustomLayoutKey(
            "spotify_visualizer", binding.identity, geometry_variant
        )
        from core.settings.visualizer_mode_registry import get_visualizer_geometry_kind
        item = CustomLayoutSessionItem(
            source_key=key,
            model_identity="spotify_visualizer",
            baseline_global_rect=global_rect,
            current_global_rect=global_rect,
            baseline_size_payload=payload,
            current_size_payload=payload,
            baseline_enabled=True,
            current_enabled=True,
            geometry_kind=get_visualizer_geometry_kind(owner.controller.mode_id),
            legacy_layout_profile=getattr(owner, "_legacy_layout_profile", None),
            legacy_source_variant=getattr(owner, "_legacy_layout_source_variant", None),
            resize_capable=True,
            source_monitor_route=get_effective_monitor_value_for_widget(
                "spotify_visualizer", widgets
            ),
            viewport_resize_capable=True,
            baseline_viewport_extent=extent,
            content_rotation_capable=bool(
                owner.controller.presentation_policy.content_rotation_capable
            ),
            size_reset_capable=descriptor.requires_size_reset_affordance,
            authored_reference_size=(
                float(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE[0])
                * float(presentation.uniform_visual_scale),
                float(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE[1])
                * float(presentation.uniform_visual_scale),
            ),
            authored_size_payload={},
            authored_viewport_extent=(
                float(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE[0]),
                float(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE[1]),
            ),
        )
        session.add_item(item)
        descriptors[key] = descriptor
        self._visualizer_pixels_per_world[key] = (
            self._pixels_per_world_from_geometry(global_rect, extent, geometry_kind=item.geometry_kind)
        )

    def activate_edit_visualizer_profile(self, target_mode: str) -> bool:
        """Switch active CUSTOM view without committing or losing sibling drafts.

        Invoked once while the outgoing Visualizer is fully hidden. Multiple
        profile poses live in the existing CustomLayoutSession and Save/Cancel
        still owns the ONE persistence boundary. Parked profiles remain normal
        session items for canonical commit, but never own a second live item.
        """
        if not self.is_editing or self._session is None:
            return False
        from core.settings.visualizer_mode_registry import (
            get_visualizer_layout_profile, get_visualizer_geometry_kind,
            get_visualizer_presentation_policy,
        )
        from rendering.quick.custom_layout_hydration import (
            resolve_visualizer_custom_entry, resolve_committed_visualizer_rect,
        )
        from widgets.spotify_visualizer.render_state import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE
        session = self._session
        profile = get_visualizer_layout_profile(target_mode)
        visible = next((entry for entry in session.items()
                        if entry.model_identity == "spotify_visualizer"
                        and not entry.profile_parked and not entry.removed), None)
        if visible is None:
            return False
        if visible.source_key.geometry_variant == profile:
            # Framed 3D modes deliberately share the exact planar CUSTOM slot
            # with framed 2D modes. A same-profile hot-swap therefore keeps the
            # current rectangle/viewport untouched, but the edit affordances are
            # still mode-owned (for example, a 3D card has no 2D quarter-turn).
            policy = get_visualizer_presentation_policy(target_mode)
            visible.geometry_kind = get_visualizer_geometry_kind(target_mode)
            visible.content_rotation_capable = bool(policy.content_rotation_capable)
            return True
        self._finish_undo_gesture()
        binding = self._bindings.get(visible.current_display_identity)
        if binding is None:
            return False
        key = CustomLayoutKey("spotify_visualizer", binding.identity, profile)
        target = next((entry for entry in session.items() if entry.source_key == key), None)
        created_here = target is None
        if target is None:
            widgets = self._settings_manager.get_widgets_map()
            saved = resolve_visualizer_custom_entry(
                widgets, binding.screen, target_mode,
            )
            if saved is not None:
                local = resolve_committed_visualizer_rect(saved, binding.geometry.size())
                rect = local.translated(binding.geometry.topLeft())
                extent = normalize_viewport_extent(saved.size_payload.get("viewport_extent"))
                if extent is None:
                    # Historic saved rectangles may lack a logical 3D world.
                    # This is a transient hydration fallback, not a second
                    # persisted size or the outgoing mode's render extent.
                    extent = tuple(float(value) for value in CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE)
                    logger.info(
                        "[CUSTOM_LAYOUT] Hydrated missing target viewport "
                        "mode=%s profile=%s from canonical baseline", target_mode, profile,
                    )
                payload = deepcopy(saved.size_payload)
            else:
                # A brand-new profile starts at its authored baseline, never
                # inherits the outgoing 3D mode's potentially absurd pose.
                world_w, world_h = CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE
                width = min(int(world_w), binding.geometry.width())
                height = min(int(world_h), binding.geometry.height())
                rect = QRect(
                    binding.geometry.x() + (binding.geometry.width() - width) // 2,
                    binding.geometry.y() + (binding.geometry.height() - height) // 2,
                    width, height,
                )
                extent = (float(world_w), float(world_h))
                payload = {"viewport_extent": list(extent)}
            payload.update(width=rect.width(), height=rect.height())
            policy = get_visualizer_presentation_policy(target_mode)
            target = CustomLayoutSessionItem(
                source_key=key, model_identity="spotify_visualizer",
                baseline_global_rect=rect, current_global_rect=rect,
                baseline_size_payload=payload, current_size_payload=payload,
                baseline_enabled=True, current_enabled=True,
                geometry_kind=get_visualizer_geometry_kind(target_mode),
                resize_capable=True, viewport_resize_capable=True,
                baseline_viewport_extent=extent, current_viewport_extent=extent,
                source_monitor_route=visible.source_monitor_route,
                content_rotation_capable=bool(policy.content_rotation_capable),
                size_reset_capable=visible.size_reset_capable,
                authored_reference_size=visible.authored_reference_size,
                authored_size_payload=deepcopy(visible.authored_size_payload),
                authored_viewport_extent=visible.authored_viewport_extent,
            )
            session.add_item(target)
            self._descriptors[key] = self._descriptors[visible.source_key]
            self._visualizer_pixels_per_world[key] = self._pixels_per_world_from_geometry(rect, extent, geometry_kind=target.geometry_kind)
        if target.current_viewport_extent is None:
            # A parked draft can originate from pre-N-profile Edit data. Repair
            # its transient world only, never copy another mode's geometry.
            extent = tuple(float(value) for value in CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE)
            target.current_viewport_extent = extent
            target.current_size_payload = {
                **target.current_size_payload, "viewport_extent": list(extent),
            }
            # Cancel restores the same repaired transient baseline; an old
            # malformed parked record must not reappear at session retirement.
            if target.baseline_viewport_extent is None:
                target.baseline_viewport_extent = extent
                target.baseline_size_payload = {
                    **target.baseline_size_payload, "viewport_extent": list(extent),
                }
            logger.info(
                "[CUSTOM_LAYOUT] Repaired parked target viewport profile=%s", profile,
            )
        previous_selection = session.selected_item()
        visible.profile_parked = True
        target.profile_parked = False
        try:
            session.select_item(target)
            for entry in self._bindings.values():
                entry.unit.runtime.scene_controller.refresh_custom_layout_session()
        except Exception:
            # The Edit target is a session draft. Restore a single live source
            # before propagating to the owner transaction, never leave a
            # half-parked profile behind on a failed hidden activation.
            target.profile_parked = True
            visible.profile_parked = False
            try:
                session.select_item(previous_selection)
            finally:
                if created_here:
                    session.discard_provisional_item(target)
                    self._descriptors.pop(key, None)
                    self._visualizer_pixels_per_world.pop(key, None)
                # The first projection may have updated other display overlays.
                # Restore the old live presentation on every participant before
                # surfacing the failure. Keep these writes event-bound.
                for entry in self._bindings.values():
                    try:
                        entry.unit.runtime.scene_controller.refresh_custom_layout_session()
                    except Exception:
                        logger.exception("[CUSTOM_LAYOUT] Failed restoring peer Edit projection after rollback")
            logger.exception(
                "[CUSTOM_LAYOUT] Edit profile projection failed; rolled back "
                "draft switch %s -> %s", visible.source_key.geometry_variant, profile,
            )
            raise
        logger.info("[CUSTOM_LAYOUT] Edit draft profile %s -> %s; no Settings write",
                    visible.source_key.geometry_variant, profile)
        return True

    def rotate_visualizer_content(self, item: CustomLayoutSessionItem) -> bool:
        """Advance one eligible Visualizer CUSTOM content orientation by 90°.

        Fullscreen Edit's expanded card item carries the same per-mode map (its Save writes it into the Visualizer's
        CUSTOM entry): the same turn, undo step and preview publication.
        """

        visualizer_item = item.model_identity == "spotify_visualizer" or (
            self._fullscreen is not None and is_card_item(item))
        if (
            not self._active
            or self._session is None
            or not visualizer_item
            or not item.content_rotation_capable
        ):
            return False
        owner, _unit = self._visualizer_provider()
        if owner is None:
            return False
        # The session role is an admission snapshot. Re-check the live mode
        # capability at the action boundary so an unusual mode switch while
        # Edit is open can never route a stale rotate click into Sphere.
        if not owner.controller.presentation_policy.content_rotation_capable:
            return False
        before_undo = self._capture_undo(item)
        mode_id = owner.controller.mode_id
        rotations = normalize_content_rotation_by_mode(
            item.current_size_payload.get(CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY, {})
        )
        current = resolve_content_rotation_for_mode(
            rotations,
            mode_id,
            legacy_value=item.current_size_payload.get(
                CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY, 0
            ),
        )
        next_rotation = rotate_quarters_clockwise(current)
        rotations = set_content_rotation_for_mode(rotations, mode_id, next_rotation)
        payload = dict(item.current_size_payload)
        payload.pop(CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY, None)
        if rotations:
            payload[CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY] = rotations
        else:
            payload.pop(CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY, None)
        item.current_size_payload = payload
        self._commit_discrete_undo(before_undo)
        self._session.notify_item_changed(item)
        self._note_fullscreen_draft()
        return True

    def restore_item_size(self, item: CustomLayoutSessionItem) -> bool:
        """Restore one item to authored size/shape while remaining in CUSTOM.

        This is intentionally not ``restore_baseline`` and intentionally never
        enters authored stacking/fit.  Current display ownership and exact X/Y
        are preserved.  Only when the authored rectangle itself exceeds the
        owning display is a uniform emergency reduction admitted.
        """

        if (
            not self._active
            or self._session is None
            or not item.size_reset_capable
            or item.authored_reference_size is None
            or item.current_display_identity not in self._bindings
        ):
            return False
        # Reset is a transaction boundary. Kill any partially-owned child or
        # parent pointer origin before replacing geometry so a later release cannot
        # replay deltas against the newly-authored state.
        self.cancel_child_gesture(item)
        self._resize_origins.pop(item.source_key, None)
        binding = self._bindings[item.current_display_identity]
        frame = self._edit_frame(item, binding)
        authored_width = max(1.0, float(item.authored_reference_size[0]))
        authored_height = max(1.0, float(item.authored_reference_size[1]))
        display_width = max(1.0, float(frame.width()))
        display_height = max(1.0, float(frame.height()))
        fit_scale = min(
            1.0,
            display_width / authored_width,
            display_height / authored_height,
        )
        width = max(1, int(round(authored_width * fit_scale)))
        height = max(1, int(round(authored_height * fit_scale)))
        current = item.current_global_rect
        rect = QRect(current.x(), current.y(), width, height)
        descriptor = self._descriptors.get(item.source_key)
        if descriptor is None and not item.authored_size_payload:
            return False
        before_undo = self._capture_undo(item)

        if descriptor is None:
            # A descriptor-less item (a Fullscreen Edit overlay part) declares its authored payload itself: its
            # canonical size members; the shared reset drops the extent and its children's records the same way.
            payload = dict(item.authored_size_payload)
            payload.pop("content_extent", None)
            if item.child_geometry_capable:
                payload = item.restore_authored_child_geometry(payload)
            item.restore_authored_size(rect, size_payload=payload, resize_scale=fit_scale)
        elif descriptor.custom_layout_resize_mode == "visualizer_rect":
            viewport = (
                item.authored_viewport_extent
                or CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE
            )
            payload: dict[str, Any] = {
                "width": width,
                "height": height,
            }
            rotations = normalize_content_rotation_by_mode(
                item.current_size_payload.get(
                    CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY, {}
                )
            )
            if rotations:
                payload[CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY] = rotations
            item.restore_authored_size(
                rect,
                size_payload=payload,
                resize_scale=fit_scale,
                viewport_extent=viewport,
            )
            self._visualizer_pixels_per_world[item.source_key] = min(
                float(width) / max(1.0, float(viewport[0])),
                float(height) / max(1.0, float(viewport[1])),
            )
        else:
            payload = scale_quick_size_payload(
                descriptor,
                item.authored_size_payload,
                fit_scale,
            )
            payload.pop("content_extent", None)
            if item.child_geometry_capable:
                # One session method owns the authored child reset transaction:
                # working cache + persisted carrier + transient containment floor
                # are cleared together. Position/display remain untouched by the
                # outer Restore Size contract.
                payload = item.restore_authored_child_geometry(payload)
            item.restore_authored_size(
                rect,
                size_payload=payload,
                resize_scale=fit_scale,
            )

        self._session.notify_item_changed(item)
        self._commit_discrete_undo(before_undo)
        self._log_selected_child_geometry_boundary("restore_projected", item)
        if is_geometry_logging_enabled():
            logger.info(
                "[CUSTOM_LAYOUT] [GEO_CHILD] restore widget=%s parent=%s "
                "child_roles=%s extent=%s fit=%.4f",
                item.source_key.widget_id, rect.getRect(),
                tuple(sorted(item.current_child_sizes)), item.current_content_extent,
                fit_scale,
            )
        logger.info(
            "[CUSTOM_LAYOUT] Restored widget authored size widget=%s display=%s "
            "size=%sx%s emergency_fit=%.4f position_preserved=(%s,%s)",
            item.model_identity,
            item.current_display_identity,
            width,
            height,
            fit_scale,
            current.x(),
            current.y(),
        )
        return True

    def _apply_uniform_scale(
        self,
        item: CustomLayoutSessionItem,
        requested_scale: float,
        anchor_rect: QRect,
    ) -> bool:
        binding = self._bindings[item.current_display_identity]
        if (
            item.content_extent_capable
            and not item.viewport_resize_capable
            and item.current_content_extent is not None
        ):
            # Corners/wheel stay uniform enlarge/shrink for content-extent widgets,
            # but scale the user's current logical content box (which a side drag
            # may have given a non-authored aspect) rather than the authored
            # reference, so a taller/wider box keeps its reflowed content.
            return self._apply_content_extent_uniform_scale(
                item, requested_scale, anchor_rect, binding
            )
        descriptor = self._descriptors.get(item.source_key)
        admitted_scale = max(1.0e-6, float(item.baseline_resize_scale))
        viewport_extent = item.current_viewport_extent
        visualizer_world = item.viewport_resize_capable and viewport_extent is not None
        # Size, limits and clamp are the one rule Settings
        # Arrange uses too (``uniform_scale_geometry``); the payload stays here.
        resolved = uniform_scale_geometry(
            item,
            descriptor,
            requested_scale,
            anchor_rect,
            self._edit_frame(item, binding),
            pixels_per_world=(
                self._visualizer_pixels_per_world.get(item.source_key)
                if visualizer_world
                else None
            ),
        )
        if resolved is None:
            return False
        scale = resolved.scale
        geometry = QRect(resolved.rect)
        if descriptor is None:
            # A descriptor-less item (a Fullscreen Edit overlay part) carries no scaled size payload: its scale is the
            # session's ``resize_scale`` itself, which its change publisher projects into its own value.
            payload = dict(item.current_size_payload)
            if item.child_geometry_capable:
                payload = update_child_geometry_payload(
                    payload, item.custom_child_roles, item.current_child_sizes
                )
            item.set_geometry(geometry, size_payload=payload, resize_scale=scale)
            return True
        # Legacy payload-based families scale from their admitted payload by
        # the *delta* from the persisted absolute scale. Uniform-transform
        # families carry no authored size payload, but use the same arithmetic.
        payload_scale = scale / admitted_scale
        payload = scale_quick_size_payload(
            descriptor,
            item.baseline_size_payload,
            payload_scale,
        )
        # The uniform-size baseline is not a source for *discrete* edit state.
        # In particular Restore Size removes a rail override; a subsequent
        # wheel gesture must not resurrect it from a previously saved baseline.
        payload.pop(COLUMN_RAILS_PAYLOAD_KEY, None)
        if item.source_key.widget_id in COLUMN_RAIL_IDS:
            order = normalize_column_rails(
                item.source_key.widget_id,
                item.current_size_payload.get(COLUMN_RAILS_PAYLOAD_KEY),
            )
            if order is not None:
                payload[COLUMN_RAILS_PAYLOAD_KEY] = list(order)
        if item.child_geometry_capable:
            # Baseline payloads are an absolute *size* reference, never a
            # snapshot of the currently edited children. A wheel/corner gesture
            # must project the live child records into the very same payload
            # transaction, including an unsaved Header orientation flip. Do not
            # mutate those records or add a second orientation owner here.
            payload = update_child_geometry_payload(
                payload, item.custom_child_roles, item.current_child_sizes
            )
        if visualizer_world:
            payload.update(
                width=geometry.width(),
                height=geometry.height(),
                viewport_extent=[viewport_extent[0], viewport_extent[1]],
            )
        if visualizer_world:
            item.set_geometry(
                geometry,
                size_payload=payload,
                resize_scale=scale,
                viewport_extent=viewport_extent,
            )
            self._visualizer_pixels_per_world[item.source_key] = (
                self._pixels_per_world_from_geometry(geometry, viewport_extent, geometry_kind=item.geometry_kind)
            )
        else:
            item.set_geometry(
                geometry,
                size_payload=payload,
                resize_scale=scale,
            )
        return True

    def _resize_uniform_drag(
        self,
        item: CustomLayoutSessionItem,
        origin: _ResizeOrigin,
        handle: str,
        cursor: QPoint,
    ) -> bool:
        changed = self._apply_uniform_scale(
            item,
            uniform_corner_drag_scale(
                origin.rect,
                origin.scale,
                handle,
                cursor.x() - origin.cursor.x(),
                cursor.y() - origin.cursor.y(),
            ),
            origin.rect,
        )
        # Aspect-locked corners/drag stay "enlarge/shrink"; snapping only chooses
        # a scale that lands one edge on a nearby peer line, then shows that line.
        return self._apply_uniform_resize_snap(item, origin) or changed

    def _apply_uniform_resize_snap(
        self,
        item: CustomLayoutSessionItem,
        origin: _ResizeOrigin,
    ) -> bool:
        """Snap the just-applied uniform scale to a peer alignment line.

        The uniform apply anchors ``center_x`` at the gesture-start centre and the
        top at the gesture-start top, so a single scale lands one edge on a peer
        line while preserving aspect. Guides are published (or cleared) every
        sample; ``update_resize`` clears them again at release.
        """

        binding = self._bindings[item.current_display_identity]
        frame = self._edit_frame(item, binding)
        free_rect = item.current_global_rect
        center_x_local = (
            float(origin.rect.x())
            + float(origin.rect.width()) / 2.0
            - float(frame.x())
        )
        top_local = float(origin.rect.y()) - float(frame.y())
        snap = resolve_uniform_scale_snap(
            float(item.resize_scale),
            center_x=center_x_local,
            top=top_local,
            free_width=float(free_rect.width()),
            free_height=float(free_rect.height()),
            display_size=frame.size(),
            peer_rects=self._peer_local_rects(item, binding),
        )
        changed = False
        if abs(float(snap.scale) - float(item.resize_scale)) > 1e-6:
            changed = self._apply_uniform_scale(item, float(snap.scale), origin.rect)
        self._publish_move_guides(
            item.current_display_identity,
            SnapResolution(
                rect=QRect(item.current_global_rect),
                vertical_guides=snap.vertical_guides,
                horizontal_guides=snap.horizontal_guides,
            ),
            frame.topLeft() - binding.geometry.topLeft(),
        )
        return changed

    _pixels_per_world_from_geometry = staticmethod(pixels_per_world_from_geometry)

    @staticmethod
    def _viewport_resize_rect(
        origin: _ResizeOrigin,
        bounds: QRect,
        minimum: Any,
        cursor: QPoint,
        *,
        horizontal_edge: str | None = None,
        vertical_edge: str | None = None,
    ) -> QRect:
        """Resize selected viewport edges while anchoring the opposite edges.

        The cursor delta is measured from gesture start so grabbing anywhere in
        the visible handle never produces a jump. Bounds (the item's edit frame)
        are applied to the edge being moved rather than by a later generic clamp,
        which preserves the opposite-corner anchor for the new two-axis
        Visualizer corner gesture.
        """

        return edge_resize_rect(
            origin.rect,
            bounds,
            minimum,
            int(cursor.x() - origin.cursor.x()),
            int(cursor.y() - origin.cursor.y()),
            horizontal_edge=horizontal_edge,
            vertical_edge=vertical_edge,
        )

    def _commit_viewport_resize_geometry(
        self,
        item: CustomLayoutSessionItem,
        origin: _ResizeOrigin,
        rect: QRect,
        *,
        change_width: bool,
        change_height: bool,
    ) -> bool:
        if origin.visualizer_uniform_scale is None:
            raise RuntimeError("CUSTOM visualizer viewport resize has no retained scale")
        pixels_per_world = max(1.0e-6, float(origin.visualizer_uniform_scale))
        # Side handles are semantically one-axis operations: the shared payload
        # keeps the untouched logical extent exactly. Corners opt into both axes.
        payload, next_extent = viewport_extent_resize_payload(
            item,
            pixels_per_world,
            rect,
            change_width=change_width,
            change_height=change_height,
        )
        # A saturated edge can generate indefinitely many pointer samples with
        # exactly the same admitted rect and viewport. Compare the complete
        # projected state, NOT cursor positions or rounded world extents alone:
        # any genuine geometry/payload change must reach the retained scene.
        # The cached gesture scalar is still maintained on a no-op sample.
        self._visualizer_pixels_per_world[item.source_key] = pixels_per_world
        if (
            rect == item.current_global_rect
            and item.current_viewport_extent == next_extent
            and item.current_size_payload == payload
        ):
            return False
        item.set_geometry(
            rect,
            size_payload=payload,
            viewport_extent=next_extent,
        )
        return True

    def _resize_viewport_edge(
        self,
        item: CustomLayoutSessionItem,
        origin: _ResizeOrigin,
        edge: str,
        cursor: QPoint,
    ) -> bool:
        binding = self._bindings[item.current_display_identity]
        minimum = quick_custom_minimum_size(item)
        rect = self._viewport_resize_rect(
            origin,
            self._edit_frame(item, binding),
            minimum,
            cursor,
            horizontal_edge=edge if edge in {"left", "right"} else None,
            vertical_edge=edge if edge in {"top", "bottom"} else None,
        )
        rect = self._snap_resize_edges(
            item,
            binding,
            rect,
            horizontal_edge=edge if edge in {"left", "right"} else None,
            vertical_edge=edge if edge in {"top", "bottom"} else None,
            min_size=minimum,
        )
        return self._commit_viewport_resize_geometry(
            item,
            origin,
            rect,
            change_width=edge in {"left", "right"},
            change_height=edge in {"top", "bottom"},
        )

    def _resize_viewport_corner(
        self,
        item: CustomLayoutSessionItem,
        origin: _ResizeOrigin,
        corner: str,
        cursor: QPoint,
    ) -> bool:
        binding = self._bindings[item.current_display_identity]
        minimum = quick_custom_minimum_size(item)
        horizontal_edge = "left" if str(corner).endswith("left") else "right"
        vertical_edge = "top" if str(corner).startswith("top_") else "bottom"
        rect = self._viewport_resize_rect(
            origin,
            self._edit_frame(item, binding),
            minimum,
            cursor,
            horizontal_edge=horizontal_edge,
            vertical_edge=vertical_edge,
        )
        rect = self._snap_resize_edges(
            item,
            binding,
            rect,
            horizontal_edge=horizontal_edge,
            vertical_edge=vertical_edge,
            min_size=minimum,
        )
        return self._commit_viewport_resize_geometry(
            item,
            origin,
            rect,
            change_width=True,
            change_height=True,
        )

    def _commit_content_extent_resize_geometry(
        self,
        item: CustomLayoutSessionItem,
        origin: _ResizeOrigin,
        rect: QRect,
        *,
        change_width: bool,
        change_height: bool,
    ) -> bool:
        """Commit an ordinary logical content-box resize at constant scale."""

        payload, next_box = content_extent_resize_payload(
            item,
            origin.scale,
            rect,
            change_width=change_width,
            change_height=change_height,
        )
        # Once the moving edge reaches its physical bound, repeated cursor
        # samples must not republish the same outer rect and content payload.
        # Retain the existing gesture origin and let release clear its guides;
        # neither the child minimum nor a display-limited drag adds a cadence.
        if (
            rect == item.current_global_rect
            and item.current_content_extent == next_box
            and item.current_size_payload == payload
        ):
            return False
        item.set_geometry(rect, size_payload=payload, content_extent=next_box)
        return True

    def _resize_content_edge(
        self,
        item: CustomLayoutSessionItem,
        origin: _ResizeOrigin,
        edge: str,
        cursor: QPoint,
    ) -> bool:
        """Resize one axis of an ordinary widget's logical content box.

        A side handle changes the outer rect on its axis at constant uniform
        scale; the new logical box dimension is ``outer_axis / scale`` and the
        untouched axis is preserved exactly. The widget consumes the box to
        reflow (more rows / grid columns / less truncation) rather than
        letterboxing. Python owns all geometry; QML only emitted the edge id.
        """

        binding = self._bindings[item.current_display_identity]
        minimum = quick_custom_content_extent_minimum_size(item)
        rect = self._viewport_resize_rect(
            origin,
            self._edit_frame(item, binding),
            minimum,
            cursor,
            horizontal_edge=edge if edge in {"left", "right"} else None,
            vertical_edge=edge if edge in {"top", "bottom"} else None,
        )
        rect = self._snap_resize_edges(
            item,
            binding,
            rect,
            horizontal_edge=edge if edge in {"left", "right"} else None,
            vertical_edge=edge if edge in {"top", "bottom"} else None,
            min_size=minimum,
        )
        return self._commit_content_extent_resize_geometry(
            item,
            origin,
            rect,
            change_width=edge in {"left", "right"},
            change_height=edge in {"top", "bottom"},
        )

    def _resize_content_corner(
        self,
        item: CustomLayoutSessionItem,
        origin: _ResizeOrigin,
        handle: str,
        cursor: QPoint,
    ) -> bool:
        """Reflow both ordinary content axes through a distinct diagonal handle.

        Existing square corner handles intentionally retain uniform whole-widget
        scale.  ``content_*`` handles move the corresponding two outer edges at
        constant scale and therefore adjust the logical content width + height
        together without creating a second sizing authority.
        """

        corner = str(handle).removeprefix("content_")
        horizontal_edge = "left" if corner.endswith("left") else "right"
        vertical_edge = "top" if corner.startswith("top_") else "bottom"
        binding = self._bindings[item.current_display_identity]
        minimum = quick_custom_content_extent_minimum_size(item)
        rect = self._viewport_resize_rect(
            origin,
            self._edit_frame(item, binding),
            minimum,
            cursor,
            horizontal_edge=horizontal_edge,
            vertical_edge=vertical_edge,
        )
        rect = self._snap_resize_edges(
            item,
            binding,
            rect,
            horizontal_edge=horizontal_edge,
            vertical_edge=vertical_edge,
            min_size=minimum,
        )
        return self._commit_content_extent_resize_geometry(
            item,
            origin,
            rect,
            change_width=True,
            change_height=True,
        )

    def _apply_content_extent_uniform_scale(
        self,
        item: CustomLayoutSessionItem,
        requested_scale: float,
        anchor_rect: QRect,
        binding: _DisplayBinding,
    ) -> bool:
        """Uniform corner/wheel scale for a content-extent widget.

        Scale is absolute against the current logical content box, so the box's
        reflowed aspect is preserved and only overall size changes. The box value
        itself is carried through unchanged in geometry + payload.
        """

        box = item.current_content_extent
        assert box is not None
        # The shared rule scales this box as a whole against the generic floor:
        # a uniform scale never changes the box itself.
        resolved = uniform_scale_geometry(
            item,
            self._descriptors.get(item.source_key),
            requested_scale,
            anchor_rect,
            self._edit_frame(item, binding),
        )
        if resolved is None:
            return False
        geometry = QRect(resolved.rect)
        payload = dict(item.current_size_payload)
        payload.update(
            width=geometry.width(),
            height=geometry.height(),
            content_extent=[box[0], box[1]],
        )
        item.set_geometry(
            geometry,
            size_payload=payload,
            resize_scale=resolved.scale,
            content_extent=box,
        )
        return True

    def _edit_frame(
        self,
        item: CustomLayoutSessionItem,
        binding: _DisplayBinding,
    ) -> QRect:
        """The global rectangle an item's parent geometry is edited inside: its display, or for a Fullscreen Edit
        overlay part the expanded card's safe area (the overlays' own bounds). Every parent gesture (move, corner,
        wheel, side and diagonal handles, Restore Size) bounds, snaps and publishes its guides against this one frame,
        so the overlays use the ordinary handlers rather than a parallel solver."""

        editor = self._fullscreen
        if editor is not None:
            frame = editor.edit_frame(item)
            if frame is not None:
                return QRect(frame)
        return QRect(binding.geometry)

    def _peer_local_rects(
        self,
        item: CustomLayoutSessionItem,
        binding: _DisplayBinding,
    ) -> list[QRect]:
        """The other items' frames, local to ``item``'s edit frame. A peer enclosing the whole frame (the expanded
        card's own item in Fullscreen Edit) offers no alignment line inside it and is left out."""

        if self._session is None:
            return []
        frame = self._edit_frame(item, binding)
        return [
            QRect(
                peer.current_global_rect.x() - frame.x(),
                peer.current_global_rect.y() - frame.y(),
                peer.current_global_rect.width(),
                peer.current_global_rect.height(),
            )
            for peer in self._session.active_items()
            if peer is not item
            and peer.current_display_identity == binding.identity
            and peer.current_enabled
            and not peer.current_global_rect.contains(frame)
        ]

    def _live_commit_topology_reason(self) -> str | None:
        """Return the explicit reason a Save must retain replacement semantics.

        Disabling an already-retained *ordinary* widget is not generation
        topology: the retained presenter and neutral service owner can retire that
        exact family in place. New admissions, Visualizer presence changes, or a
        disable combined with routing changes still use the fenced replacement
        path because those require construction/owner transfer rather than simple
        retirement.
        """

        session = self._session
        if session is None:
            raise RuntimeError("CUSTOM live-commit admission requires a session")
        items = session.items()
        presence_changed = any(
            item.removed or not item.current_enabled or not item.baseline_enabled
            for item in items
        )
        if presence_changed and not self._presence_change_live_commit_is_coherent():
            return "family_presence_changed"
        for item in items:
            if self._retires_a_moved_ordinary_item(item):
                # L3-g: an ordinary item moved and then closed in the same Edit is a retirement, not topology: the
                # store says it is off, and the promotion retires it (the moved card with it).
                continue
            if item.current_display_identity != item.source_key.display_identity:
                return "display_transfer"
            if item.current_monitor_route != item.source_monitor_route:
                return "monitor_route_changed"
        return None

    def _presence_change_live_commit_is_coherent(self) -> bool:
        """Return whether this Save can reconcile removals in-generation.

        Edit-mode removal is a retirement edge, not generation topology. Ordinary
        retained families retire through their binder/service owner; the single
        Visualizer retires through the existing manager-owned Visualizer lifecycle
        seam. New admissions remain outside this narrow path and may still require
        an explicit construction/reconciliation owner.
        """

        session = self._session
        if session is None:
            return False
        changed = False
        for item in session.items():
            presence_changed = (
                item.removed
                or not item.current_enabled
                or not item.baseline_enabled
            )
            if not presence_changed:
                # An unrelated retained item may have completed its own coherent
                # display/route transfer in the same Edit transaction.  Presence
                # retirement coherence is scoped to the family being retired; the
                # transfer is validated independently by the normal topology pass.
                continue
            if self._retires_a_moved_ordinary_item(item):
                changed = True
                continue
            if item.current_display_identity != item.source_key.display_identity:
                return False
            if item.current_monitor_route != item.source_monitor_route:
                return False
            changed = True
            # This retained-edit seam owns retirements only. A previously absent
            # family needs its normal construction/admission authority instead.
            if not item.baseline_enabled:
                return False
            if item.current_enabled and not item.removed:
                return False
            if item.model_identity == "spotify_visualizer":
                if self._visualizer_presence_commit is None:
                    return False
        return changed

    def _retires_a_moved_ordinary_item(self, item: Any) -> bool:
        """L3-g: True for an ordinary item closed in this Edit after its gesture moved it to another display, when that
        move is exact (the source presenter still owns the family and the target host holds its very retained item).
        The Save retires it through its source presenter, which retires that very item where it now is
        (``_promote_live_geometry_commit``); its new display and route are only stored values of a widget the store
        turns off. Anything else (no bindings, a Visualizer, an
        inexact move) is not this case and keeps its existing classification."""

        if item.model_identity == "spotify_visualizer" or not item.baseline_enabled:
            return False
        if not (item.removed or not item.current_enabled):
            return False
        if item.current_display_identity == item.source_key.display_identity:
            return False
        bindings = getattr(self, "_bindings", None) or {}
        source = bindings.get(item.source_key.display_identity)
        target = bindings.get(item.current_display_identity)
        if source is None or target is None:
            return False
        family = source.unit.presenter.presentation_for_widget_id(item.model_identity)
        host = target.unit.runtime.scene_controller.ordinary_widget_host
        retained = host.presentation_for_model_identity(item.model_identity)
        return family is not None and retained is not None and family.item is retained.item

    def _ordinary_disable_only_live_commit_is_coherent(self) -> bool:
        """Return whether presence changes are retire-only ordinary families.

        The runtime already owns exact mid-generation retirement for ordinary
        retained families. Keep this deliberately narrower than generic topology
        reconciliation: no new admissions, no Visualizer presence mutation, and
        no simultaneous display/monitor-route changes.
        """

        session = self._session
        if session is None:
            return False
        changed = False
        for item in session.items():
            if item.current_display_identity != item.source_key.display_identity:
                return False
            if item.current_monitor_route != item.source_monitor_route:
                return False
            presence_changed = (
                item.removed
                or not item.current_enabled
                or not item.baseline_enabled
            )
            if not presence_changed:
                continue
            changed = True
            if not item.baseline_enabled:
                return False
            if item.model_identity == "spotify_visualizer":
                return False
            if item.current_enabled and not item.removed:
                return False
        return changed

    def _cross_display_transfer_is_coherent(self) -> bool:
        """Validate exact moved item identity before committing its target owners.

        The Visualizer requires its runtime/unit transfer already complete.
        Ordinary items require the source family and target retained root to be
        the same object; promotion moves their existing binding/service records.
        """

        session = self._session
        if session is None:
            return False
        owner, unit = self._visualizer_provider()
        for item in session.items():
            if item.current_display_identity == item.source_key.display_identity:
                continue
            if item.model_identity != "spotify_visualizer":
                source = self._bindings.get(item.source_key.display_identity)
                target = self._bindings.get(item.current_display_identity)
                if source is None or target is None:
                    return False
                family = source.unit.presenter.presentation_for_widget_id(item.model_identity)
                retained = target.unit.runtime.scene_controller.ordinary_widget_host.presentation_for_model_identity(item.model_identity)
                if family is None or retained is None or family.item is not retained.item:
                    return False
                continue
            if owner is None or unit is None:
                return False
            target_binding = self._bindings.get(item.current_display_identity)
            if target_binding is None or target_binding.unit is not unit:
                return False
        return True

    def _promote_live_geometry_commit(
        self,
        widgets: Mapping[str, object] | None = None,
    ) -> None:
        """Promote retained CUSTOM state before the edit overlay is cleared.

        ``widgets`` is the just-persisted widget map.  When supplied, the
        manager-owned retained configuration snapshot is advanced only after
        every live geometry/presence mutation succeeded.  This keeps the
        retained generation coherent without requiring a replacement.
        """

        session = self._session
        if session is None:
            raise RetainedRuntimeIncoherenceError("CUSTOM live geometry promotion requires a session")
        owner, visualizer_unit = self._visualizer_provider()
        for item in session.items():
            # Parked Visualizer profiles are authored drafts in the SAME Edit
            # transaction. Commit them through the canonical CUSTOM writer but
            # never project them onto the single retained Visualizer runtime.
            if item.model_identity == "spotify_visualizer" and getattr(item, "profile_parked", False):
                continue
            if item.removed or not item.current_enabled:
                if item.model_identity == "spotify_visualizer":
                    reconcile = self._visualizer_presence_commit
                    if reconcile is None or not bool(reconcile(False)):
                        raise RetainedRuntimeIncoherenceError(
                            "CUSTOM live Visualizer retirement was not confirmed"
                        )
                    logger.info(
                        "[CUSTOM_LAYOUT] Save live-retired Visualizer owner "
                        "without generation reconciliation"
                    )
                    continue
                source = self._bindings.get(item.source_key.display_identity)
                if source is None:
                    raise RetainedRuntimeIncoherenceError(
                        "CUSTOM live retirement has no source display binding: "
                        f"{item.source_key.display_identity!r}"
                    )
                # L3-g: an item moved and then closed is retired here too: its family, binding and services are still
                # the source presenter's, and retiring the family retires the very retained item the gesture moved
                # (``_retires_a_moved_ordinary_item`` admitted only that exact case).
                if not source.unit.presenter.retire_live_custom_layout_item(
                    item.model_identity
                ):
                    raise RetainedRuntimeIncoherenceError(
                        "CUSTOM live retirement lost retained family: "
                        f"{item.model_identity!r}"
                    )
                logger.info(
                    "[CUSTOM_LAYOUT] Save live-retired disabled ordinary family "
                    "widget=%s display=%s without generation reconciliation",
                    item.model_identity,
                    item.source_key.display_identity,
                )
                continue

            binding = self._bindings.get(item.current_display_identity)
            if binding is None:
                raise RetainedRuntimeIncoherenceError(
                    f"CUSTOM live geometry has no display binding: {item.current_display_identity!r}"
                )
            rect = item.current_global_rect
            local = OverlayWidgetGeometry(
                float(rect.x() - binding.geometry.x()),
                float(rect.y() - binding.geometry.y()),
                float(rect.width()),
                float(rect.height()),
            )
            if item.model_identity == "spotify_visualizer":
                if owner is None or visualizer_unit is None:
                    raise RetainedRuntimeIncoherenceError("CUSTOM live geometry has no visualizer owner")
                extent = item.current_viewport_extent
                if extent is None:
                    raise RetainedRuntimeIncoherenceError("CUSTOM live visualizer geometry has no viewport extent")
                owner.commit_live_custom_layout(
                    local_rect=(local.x, local.y, local.width, local.height),
                    viewport_extent=extent,
                    content_rotation_by_mode=item.current_size_payload.get(
                        CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY, {}
                    ),
                )
                continue
            if item.current_display_identity != item.source_key.display_identity:
                source = self._bindings[item.source_key.display_identity]
                source.unit.presenter.transfer_live_custom_layout_item_to(
                    item.model_identity, binding.unit.presenter,
                )
            committed_entry = None
            if widgets is not None:
                committed_entry = resolve_quick_custom_entry(
                    widgets,
                    binding.unit.runtime.window.bound_screen,
                    item.model_identity,
                    geometry_variant=item.source_key.geometry_variant,
                )
            binding.unit.presenter.commit_live_custom_layout_item(
                item.model_identity,
                local,
                item.current_size_payload,
                committed_entry=committed_entry,
            )

        if widgets is not None:
            commit = self._live_config_commit
            if commit is None:
                raise RetainedRuntimeIncoherenceError(
                    "CUSTOM live commit has no retained config snapshot owner"
                )
            commit(widgets)

    def _finish(self) -> tuple[str, ...]:
        """Close one shared CUSTOM session on every display, even if one is corrupt."""

        # Closing the retained edit overlay can leave the release/click that
        # activated Save/Cancel in the same native input burst as the underlying
        # screensaver. Arm the existing replacement guard *before* removing the
        # overlay so no retained family action can inherit that gesture. This is
        # event-bound only; it adds no pointer-motion/render cadence.
        if not self._direct:
            from rendering.runtime_input import suppress_runtime_pointer_input

            suppress_runtime_pointer_input(
                700,
                reason="custom_layout_overlay_close",
            )
        corruption: list[str] = []
        try:
            # A display prepared by Edit's arrows or a drag near the seam ends with the session (1C.2).
            self.release_visualizer_display_preparation()
        except Exception:
            logger.exception("[CUSTOM_LAYOUT] A prepared neighbouring display could not be released")
        bindings = tuple(self._bindings.values())
        coordinator = self._coordinator
        # Retire the cross-display listener before clearing per-scene edit state.
        # Cleanup must never generate another transfer while displays are closing.
        self._coordinator = None
        if coordinator is not None:
            try:
                coordinator.retire()
            except Exception as exc:
                corruption.append(f"coordinator:{type(exc).__name__}")
                logger.exception("[CUSTOM_LAYOUT] Coordinator retirement failed")
        try:
            for binding in bindings:
                try:
                    damaged = binding.unit.runtime.scene_controller.clear_custom_layout_session()
                    corruption.extend(
                        f"{binding.identity}:{entry}" for entry in tuple(damaged or ())
                    )
                except Exception as exc:
                    corruption.append(f"{binding.identity}:scene_cleanup:{type(exc).__name__}")
                    logger.exception(
                        "[CUSTOM_LAYOUT] Display cleanup failed identity=%s; "
                        "continuing shared session retirement",
                        binding.identity,
                    )
        finally:
            # Selection owns transient child-edit retirement by stable object
            # identity. Close that state before dropping the session/listener so
            # no stale floor or interrupted pointer origin can survive teardown.
            session = self._session
            if session is not None:
                self._on_child_edit_selection_changed(None)
                session.unsubscribe_selection(self._on_child_edit_selection_changed)
            # Shared Python ownership must close exactly once even when one display's
            # retained C++ graph is already damaged. This prevents the half-Edit
            # state observed when display 0 threw before display 1 was cleared.
            self._session = None
            self._bindings = {}
            self._held = {}
            self._descriptors = {}
            self._resize_origins = {}
            self._child_resize_origins = {}
            self._child_move_origins = {}
            self._undo_history.clear()
            self._undo_pending = None
            self._selected_child_edit_item = None
            self._visualizer_pixels_per_world.clear()
            self._visualizer_move_transfer_latch.clear()
            self._active = False
            self._direct = False
            self._direct_origin = None
            self._direct_offset = QPoint()
            fullscreen = self._fullscreen
            self._fullscreen = None
            if fullscreen is not None:
                fullscreen.retire()
            self._note_fullscreen_draft()
        return tuple(dict.fromkeys(corruption))

    def _transfer_visualizer_display_transaction(
        self,
        source_scene: Any,
        target_scene: Any,
    ) -> None:
        """Move retained pixels and display-retirement authority as one transaction.

        ``CustomLayoutSession`` has synchronous listeners.  Splitting the retained
        scene move and the manager/unit lifecycle move across two listeners allowed
        the first listener to succeed and the second to fail, leaving pixels on one
        display while the old unit still owned teardown.  Keep both sides inside one
        coordinator callback so a lifecycle failure moves the retained scene back
        before the session item itself is restored.
        """

        source_binding = next(
            (
                binding
                for binding in self._bindings.values()
                if binding.unit.runtime.scene_controller is source_scene
            ),
            None,
        )
        target_binding = next(
            (
                binding
                for binding in self._bindings.values()
                if binding.unit.runtime.scene_controller is target_scene
            ),
            None,
        )
        if source_binding is None or target_binding is None:
            raise RuntimeError(
                "CUSTOM visualizer transfer has no exact display binding"
            )

        visualizer_item = None
        if self._active:
            session = self._session
            if session is None:
                raise RuntimeError("CUSTOM visualizer transfer lost its edit session")
            visualizer_item = next(
                (item for item in session.items() if item.model_identity == "spotify_visualizer"),
                None,
            )
            if visualizer_item is None:
                raise RuntimeError("CUSTOM visualizer transfer lost its session item")
            pixels_per_world = self._pixels_per_world_from_geometry(
                visualizer_item.current_global_rect,
                visualizer_item.current_viewport_extent,
                geometry_kind=visualizer_item.geometry_kind,
            )
        self._transfer_visualizer_between_units(source_binding.unit, target_binding.unit)
        if visualizer_item is not None:
            self._visualizer_pixels_per_world[visualizer_item.source_key] = pixels_per_world

    def _transfer_visualizer_between_units(self, source: Any, target: Any) -> None:
        """Move the retained scene admission and the unit lifecycle edge as one transaction."""
        source_scene = source.runtime.scene_controller
        target_scene = target.runtime.scene_controller
        owner, current_unit = self._visualizer_provider()
        if owner is None or current_unit is None:
            raise RuntimeError("CUSTOM visualizer transfer has no admitted owner")
        if current_unit is not source:
            raise RuntimeError(
                "CUSTOM visualizer lifecycle owner disagrees with retained scene source"
            )
        if getattr(source, "visualizer_owner", None) is not owner:
            raise RuntimeError(
                "CUSTOM visualizer source unit lost lifecycle retirement ownership"
            )
        transfer_unit = self._visualizer_unit_transfer
        if transfer_unit is None:
            raise RuntimeError(
                "CUSTOM visualizer display transfer has no manager ownership seam"
            )

        target_owner = getattr(target, "visualizer_owner", None)
        if target_owner is not None:
            if target_owner is owner:
                raise RuntimeError(
                    "CUSTOM visualizer target already owns lifecycle authority"
                )
            raise RuntimeError(
                "CUSTOM visualizer target owns another visualizer lifecycle"
            )

        stale_target_identity = getattr(
            target_scene, "visualizer_render_identity", None
        )
        if stale_target_identity is not None:
            # Product-level manager authority proves this target unit owns no
            # Visualizer. Its retained identity is therefore an orphaned shell,
            # not a second legitimate runtime. Retire only the scene-local
            # admission before moving the one live source; do not recreate or
            # tear down the logical owner.
            discard_stale = getattr(
                target_scene, "discard_unowned_visualizer_admission", None
            )
            if not callable(discard_stale):
                raise RuntimeError(
                    "CUSTOM visualizer target cannot retire an orphaned admission"
                )
            discarded = discard_stale()
            if discarded is None:
                raise RuntimeError(
                    "CUSTOM visualizer stale target admission could not be discarded"
                )
            logger.warning(
                "[CUSTOM_LAYOUT] Discarded orphaned Visualizer target admission "
                "target=%s identity=%s",
                target.screen_index,
                discarded,
            )

        source_scene.transfer_visualizer_to(target_scene)
        try:
            if not transfer_unit(target):
                raise RuntimeError(
                    "CUSTOM visualizer display ownership transfer rejected"
                )
        except Exception as lifecycle_error:
            try:
                target_scene.transfer_visualizer_to(source_scene)
            except Exception as rollback_error:
                raise RuntimeError(
                    "CUSTOM visualizer transfer failed and retained-scene rollback failed"
                ) from rollback_error
            raise lifecycle_error

    @staticmethod
    def _is_all(value: object) -> bool:
        return str(value or "ALL").strip().upper() == "ALL"


__all__ = [
    "QuickCustomLayoutOwner",
]
