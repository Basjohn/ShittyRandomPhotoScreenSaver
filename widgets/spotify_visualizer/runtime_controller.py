"""Presentation-neutral visualizer runtime ownership.

Retained Qt Quick is the production presentation owner.  This controller owns
the mode/settings/playback identity, shared source handle, sole authored logical
runtime/latest-state mailbox, and immutable render bridge beneath that pixel
boundary.

This module deliberately imports no QWidget, QQuickItem, QPainter, OpenGL, or
retired compositor/presenter code.
"""

from __future__ import annotations

import copy
import math
import threading
from collections.abc import Callable, Mapping
from typing import Any

from core.framed_view import FramedView, admit_framed_view
from core.settings.visualizer_mode_registry import (
    VisualizerModePresentationPolicy,
    coerce_visualizer_mode_id,
    get_default_visualizer_mode_id,
    is_mode_active,
    load_mode_logical_tick_hook,
    get_visualizer_presentation_policy,
)
from core.shader_preparation.labels import visualizer_label
from widgets.spotify_visualizer.logical_runtime import (
    LatestStateMailbox,
    VisualizerLogicalRuntime,
    coerce_identity,
)
from widgets.spotify_visualizer.render_bridge import (
    VisualizerRenderIdentity,
    VisualizerSnapshotBridge,
)
from widgets.spotify_visualizer.render_state import (
    CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE,
    ResolvedVisualizerPresentation,
    VisualizerLogicalFrame,
    compose_visualizer_render_snapshot,
)


EngineFactory = Callable[[int], Any]
LogicalStep = Callable[[float], None]
ModeStateFactory = Callable[[], Any]


def _seed_mode_state(state: Any, seed: int) -> None:
    """Seed one mode state's own generator, if it has one (only Bubble's frame runtime draws at random)."""
    seed_generator = getattr(state, "seed_generator", None)
    if callable(seed_generator):
        seed_generator(seed)


class VisualizerRuntimeController:
    """Own non-pixel visualizer identity, source, and logical lifecycle.

    The controller is intentionally small. Mode-specific authored state stays
    in the existing logical modules while those modes move through Phase D;
    presentation geometry, fades, chrome, input, and GPU resources do not
    belong here.
    """

    # Display-power park request default; __init__ / set_logical_parked own the instance value.
    _logical_parked = False
    # The layout-metrics observer (``set_layout_metrics_observer``): None in process.
    _layout_metrics_observer: Callable[[], None] | None = None
    # The mode generators' seed (``seed_mode_generators``): None in production (OS entropy).
    _mode_generator_seed: int | None = None

    def __init__(
        self,
        *,
        runtime_generation: int | None,
        bar_count: int = 32,
        initial_mode: str | None = None,
        engine_factory: EngineFactory | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._runtime_generation = coerce_identity(runtime_generation)
        self._bar_count = max(1, int(bar_count))
        self._mode_id = coerce_visualizer_mode_id(initial_mode)
        if not is_mode_active(self._mode_id):
            # A stored closed-gate selection must never instantiate its
            # logical runtime; the canonical default mode is admitted instead.
            self._mode_id = get_default_visualizer_mode_id()
        self._presentation_policy = get_visualizer_presentation_policy(
            self._mode_id
        )
        # Descriptor-owned optional logical work is resolved once for the
        # active mode.  The sole common logical tick reads this pointer; it
        # never grows a mode-by-mode dispatch table as registry membership grows.
        self._active_logical_tick_hook = load_mode_logical_tick_hook(
            self._mode_id
        )

        self._enabled = False
        self._playing = False
        # Whose sound the Visualizer hears: the name of the player's ring, or None, the system's
        # (``logical_edges.apply_sound_source``).
        self.ring: str | None = None
        self._settings_model: Any = None
        self._technical_config_cache: dict[str, dict[str, Any]] = {}
        self._resolved_activation: Any = None
        self._committed_activation_identity: tuple | None = None
        self._mode_activation_committed_for: Any = None

        self._engine_factory = engine_factory
        self._engine: Any = None
        self._thread_manager: Any = None
        self._process_supervisor: Any = None

        self._pending_engine_generation = -1
        self._last_engine_generation_seen = -1
        self._pending_engine_activation_id = -1
        self._last_engine_activation_seen = -1

        self._logical_mailbox = LatestStateMailbox()
        self._logical_runtime: VisualizerLogicalRuntime | None = None
        self._logical_present_pending = False
        self._logical_parked = False
        self._logical_mode_states: dict[str, Any] = {}
        # Viewport extent has two distinct owners that must not fight over one
        # scalar: the ordinary committed presentation extent (set by the render
        # publication path) and an optional temporary CUSTOM working override
        # (set by the live edit seam). The effective extent consumed by the
        # authored logical step is the override while it is active, otherwise the
        # committed value. Retiring the override never manufactures canonical - it
        # simply falls back to whatever is actually committed.
        self._committed_viewport_extent = (
            CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE
        )
        # CUSTOM orientation is retained per canonical carded mode. The map is
        # sparse (zero-degree entries are omitted) and selected by ``_mode_id``
        # under the same existing controller lock as viewport extent.
        self._committed_content_rotations: dict[str, int] = {}
        self._custom_viewport_override: tuple[float, float] | None = None
        self._custom_content_rotation_override: dict[str, int] | None = None
        # The drawn card's framed view (``core.framed_view``, N0.4): the exact camera inputs the scene publishes at
        # its geometry edges (``set_framed_view``); None until a card is drawn.
        self._framed_view: FramedView | None = None
        # The display-wide card's physical world extent while the scene draws it (``set_drawn_world_extent``), else
        # None. The committed metrics above stay the ordinary card's; a mode whose simulation world is the drawn
        # card's world (Bubble) reads ``logical_world_extent``.
        self._drawn_world_extent: tuple[float, float] | None = None
        self._display_motion_span_px: float | None = None
        self._render_bridge = VisualizerSnapshotBridge()
        # The presentation-neutral destination owner for this generation's
        # authored per-tick logical state. The authored logical step advances
        # against this host so no retired presenter is required. One per
        # controller; the shared engine/source/logical runtime stay singular here.
        from widgets.spotify_visualizer.logical_tick_state import (
            VisualizerLogicalTickState,
        )

        self._logical_tick_state = VisualizerLogicalTickState(self)

        # Symmetric presentation-neutral owner for this generation's renderer /
        # presentation-only config (colours, glow, per-line styling, rainbow,
        # Bubble renderer colours). Authored logical inputs never live here.
        from widgets.spotify_visualizer.presentation_state import (
            VisualizerPresentationState,
        )

        self._presentation_state = VisualizerPresentationState(self)

    @property
    def logical_tick_state(self) -> Any:
        """Return the controller-owned authored per-tick logical state host."""

        return self._logical_tick_state

    @property
    def presentation_state(self) -> Any:
        """Return the controller-owned renderer/presentation-only config host."""

        return self._presentation_state

    @property
    def runtime_generation(self) -> int:
        return self._runtime_generation

    @runtime_generation.setter
    def runtime_generation(self, value: int | None) -> None:
        generation = coerce_identity(value)
        with self._lock:
            runtime = self._logical_runtime
            if runtime is not None and generation != self._runtime_generation:
                raise RuntimeError(
                    "cannot retarget a generation-scoped visualizer runtime"
                )
            if generation != self._runtime_generation:
                self._render_bridge.close_admission()
                self._logical_mode_states.clear()
            self._runtime_generation = generation

    @property
    def bar_count(self) -> int:
        return self._bar_count

    @bar_count.setter
    def bar_count(self, value: int) -> None:
        self._bar_count = max(1, int(value))

    @property
    def mode_id(self) -> str:
        return self._mode_id

    @property
    def presentation_policy(self) -> VisualizerModePresentationPolicy:
        return self._presentation_policy

    @property
    def active_logical_tick_hook(self) -> Callable[[Any, float], None] | None:
        """The one optional mode-owned hook admitted on the logical hot path."""

        return self._active_logical_tick_hook

    def set_mode(self, mode: Any) -> str:
        raw = getattr(mode, "name", mode)
        mode_id = coerce_visualizer_mode_id(str(raw or "").lower())
        if not is_mode_active(mode_id):
            mode_id = get_default_visualizer_mode_id()
        retired_states: tuple[Any, ...] = ()
        active_hook = None
        if mode_id != self._mode_id:
            # Resolve before changing visible identity.  Import work remains at
            # the activation boundary, and a malformed descriptor cannot leave
            # the controller half-switched.
            active_hook = load_mode_logical_tick_hook(mode_id)
        with self._lock:
            if mode_id != self._mode_id:
                # A render admission is generation + activation + mode scoped.
                # The target mode reopens it only when that activation commits.
                self._render_bridge.close_admission()
                retired_states = tuple(self._logical_mode_states.values())
                self._logical_mode_states.clear()
                self._active_logical_tick_hook = active_hook
            self._mode_id = mode_id
            self._presentation_policy = get_visualizer_presentation_policy(
                mode_id
            )
        for state in retired_states:
            retire = getattr(state, "retire", None)
            if callable(retire):
                retire()
                continue
            reset = getattr(state, "reset", None)
            if callable(reset):
                reset()
        return mode_id

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = bool(value)

    @property
    def playing(self) -> bool:
        return self._playing

    @playing.setter
    def playing(self, value: bool) -> None:
        self._playing = bool(value)

    @property
    def settings_model(self) -> Any:
        return self._settings_model

    @settings_model.setter
    def settings_model(self, model: Any) -> None:
        try:
            self._settings_model = copy.deepcopy(model)
        except Exception:
            self._settings_model = model

    @property
    def technical_config_cache(self) -> dict[str, dict[str, Any]]:
        return self._technical_config_cache

    @technical_config_cache.setter
    def technical_config_cache(self, value: dict[str, dict[str, Any]]) -> None:
        self._technical_config_cache = value

    @property
    def resolved_activation(self) -> Any:
        return self._resolved_activation

    def record_resolved_activation(self, payload: Any) -> None:
        try:
            self._resolved_activation = copy.deepcopy(payload)
        except Exception:
            self._resolved_activation = payload

    @property
    def committed_activation_identity(self) -> tuple | None:
        return self._committed_activation_identity

    @committed_activation_identity.setter
    def committed_activation_identity(self, value: tuple | None) -> None:
        self._committed_activation_identity = value
        if value is None:
            self._render_bridge.close_admission()
            return
        try:
            _payload_identity, engine_stamp = value
            engine_generation, activation_id = engine_stamp
            self.begin_render_activation(
                engine_generation=engine_generation,
                activation_id=activation_id,
            )
        except (TypeError, ValueError):
            self._render_bridge.close_admission()

    @property
    def mode_activation_committed_for(self) -> Any:
        return self._mode_activation_committed_for

    @mode_activation_committed_for.setter
    def mode_activation_committed_for(self, value: Any) -> None:
        self._mode_activation_committed_for = value

    @property
    def engine(self) -> Any:
        return self._engine

    @engine.setter
    def engine(self, value: Any) -> None:
        self._engine = value

    def ensure_engine(self) -> Any:
        """This controller's engine, made by its ``engine_factory`` on first use.

        The controller never resolves a process service itself: the production
        owner injects the shared registry engine as its factory, and Studio /
        offline controllers inject theirs. Neither an engine nor a factory is an
        error, never a silent bind to the live capture engine.
        """
        with self._lock:
            if self._engine is not None:
                return self._engine
            factory = self._engine_factory
            if factory is None:
                raise RuntimeError(
                    "visualizer controller has neither a beat engine nor an engine_factory"
                )
            engine = factory(self._bar_count)
            self._engine = engine
            return engine

    @property
    def thread_manager(self) -> Any:
        return self._thread_manager

    @thread_manager.setter
    def thread_manager(self, value: Any) -> None:
        self._thread_manager = value

    @property
    def process_supervisor(self) -> Any:
        return self._process_supervisor

    @process_supervisor.setter
    def process_supervisor(self, value: Any) -> None:
        self._process_supervisor = value

    @property
    def pending_engine_generation(self) -> int:
        return self._pending_engine_generation

    @pending_engine_generation.setter
    def pending_engine_generation(self, value: int) -> None:
        self._pending_engine_generation = int(value)

    @property
    def last_engine_generation_seen(self) -> int:
        return self._last_engine_generation_seen

    @last_engine_generation_seen.setter
    def last_engine_generation_seen(self, value: int) -> None:
        self._last_engine_generation_seen = int(value)

    @property
    def pending_engine_activation_id(self) -> int:
        return self._pending_engine_activation_id

    @pending_engine_activation_id.setter
    def pending_engine_activation_id(self, value: int) -> None:
        self._pending_engine_activation_id = int(value)

    @property
    def last_engine_activation_seen(self) -> int:
        return self._last_engine_activation_seen

    @last_engine_activation_seen.setter
    def last_engine_activation_seen(self, value: int) -> None:
        self._last_engine_activation_seen = int(value)

    @property
    def logical_mailbox(self) -> LatestStateMailbox:
        return self._logical_mailbox

    def replace_logical_mailbox(self, mailbox: LatestStateMailbox) -> None:
        """Install an empty mailbox for a diagnostic harness before runtime start."""

        with self._lock:
            runtime = self._logical_runtime
            if runtime is not None and runtime.is_running():
                raise RuntimeError("cannot replace a running visualizer mailbox")
            self._logical_mailbox = mailbox

    @property
    def render_bridge(self) -> VisualizerSnapshotBridge:
        return self._render_bridge

    @property
    def render_identity(self) -> VisualizerRenderIdentity | None:
        return self._render_bridge.identity

    @property
    def presentation_layout_metrics(self) -> tuple[tuple[float, float], int, bool]:
        """Return physical CUSTOM extent, orientation and override state atomically.

        Retained publication needs both values together.  Snapshotting them under
        one existing controller lock avoids a second steady-state lock acquisition
        while keeping temporary CUSTOM overrides coherent.
        """

        return self.presentation_layout_metrics_for_mode(self._mode_id)

    def presentation_layout_metrics_for_mode(self, mode_id: str) -> tuple[tuple[float, float], int, bool]:
        """The same layout owner for a prospective hidden activation, without changing active mode."""
        policy = self._presentation_policy
        if mode_id != self._mode_id:
            from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
            policy = get_visualizer_presentation_policy(mode_id)
        with self._lock:
            has_override = self._custom_viewport_override is not None
            extent = (
                self._custom_viewport_override
                if has_override
                else self._committed_viewport_extent
            )
            rotations = (
                self._custom_content_rotation_override
                if self._custom_content_rotation_override is not None
                else self._committed_content_rotations
            )
            quarters = (
                int(rotations.get(mode_id, 0))
                if policy.content_rotation_capable
                else 0
            )
            return extent, quarters, has_override

    def set_layout_metrics_observer(self, observer: Callable[[], None] | None) -> None:
        """Install ``observer()``, called after every write of the layout metrics the tick reads (committed extent and
        per-mode rotations, the live CUSTOM override). The engine-worker owner forwards them to the worker's
        controller, where its tick reads them (native core P2b slice 5.2); in process there is none (one attribute
        read per write)."""
        if observer is not None and not callable(observer):
            raise TypeError("layout metrics observer must be callable or None")
        self._layout_metrics_observer = observer

    @property
    def layout_metrics_snapshot(self) -> tuple:
        """(committed extent, committed rotations, override extent or None, override rotations or None, framed view or
        None, drawn world extent or None, display motion span pixels or None): the raw layout metrics, mode-independent (each controller resolves them for
        its own mode), the drawn card's framed view (``set_framed_view``) and the display-wide card's world while it is
        drawn (``set_drawn_world_extent``)."""
        with self._lock:
            return (
                tuple(self._committed_viewport_extent),
                dict(self._committed_content_rotations),
                None if self._custom_viewport_override is None else tuple(self._custom_viewport_override),
                None if self._custom_content_rotation_override is None
                else dict(self._custom_content_rotation_override),
                self._framed_view,
                self._drawn_world_extent,
                self._display_motion_span_px,
            )

    @property
    def display_motion_span_px(self) -> float | None:
        """Drawn Spectrum bar travel, edge-published by the scene, independent of world metrics."""
        return self._display_motion_span_px

    def set_display_motion_span_px(self, span: Any) -> None:
        value = None if span is None else float(span)
        if value is not None and (not math.isfinite(value) or value <= 0.0):
            raise ValueError('display motion span must be finite and positive')
        with self._lock:
            if value == self._display_motion_span_px:
                return
            self._display_motion_span_px = value
        self._layout_metrics_written()

    def set_drawn_world_extent(self, extent: Any) -> None:
        """The display-wide card's physical world extent while the scene draws it, or None while the ordinary card is
        drawn (the owner's two commit routes, at their edges only), or the engine worker's copy (``VIS_SET_VIEW``).

        The display-wide card grows the card's world on the display's long axis and the renderer lays a frame out on
        that world, so a simulation whose world is the extent itself must live in it (Bubble: operator, 21 Nov, its
        bubbles ran several times faster display-wide). The committed metrics stay the ordinary card's. A changed
        value is a layout-metrics write; an equal one does nothing."""
        if extent is None:
            resolved = None
        else:
            width, height = float(extent[0]), float(extent[1])
            if not (math.isfinite(width) and math.isfinite(height) and width > 0.0 and height > 0.0):
                raise ValueError("drawn world extent must be finite and positive")
            resolved = (width, height)
        with self._lock:
            if resolved == self._drawn_world_extent:
                return
            self._drawn_world_extent = resolved
        self._layout_metrics_written()

    @property
    def logical_world_extent(self) -> tuple[float, float]:
        """The world of the card the scene draws, oriented for the current mode: the display-wide card's while it is
        drawn, otherwise ``presentation_viewport_extent`` (the CUSTOM override or the committed extent)."""
        with self._lock:
            drawn = self._drawn_world_extent
        if drawn is None:
            return self.presentation_viewport_extent
        if self.presentation_content_rotation_quarters & 1:
            return (drawn[1], drawn[0])
        return drawn

    @property
    def logical_world_is_display_wide(self) -> bool:
        """Whether ``logical_world_extent`` is the display-wide card's drawn world (``set_drawn_world_extent``)."""
        with self._lock:
            return self._drawn_world_extent is not None

    @property
    def framed_view(self) -> FramedView | None:
        """The drawn card's framed view (``core.framed_view``): the exact camera inputs the logical side builds a
        framed camera from (``core.waveform_ribbon_view.card_span``); None until a card is drawn."""
        return self._framed_view

    def set_framed_view(self, view: Any) -> None:
        """The scene's framed view of the card it draws (published at its geometry edges, N0.4), or the engine
        worker's copy (``VIS_SET_VIEW``). A changed view is a layout-metrics write (the observer forwards it to the
        worker); an equal one does nothing."""
        admitted = admit_framed_view(view)
        with self._lock:
            if admitted == self._framed_view:
                return
            self._framed_view = admitted
        self._layout_metrics_written()

    def _layout_metrics_written(self) -> None:
        observer = self._layout_metrics_observer
        if observer is not None:
            observer()

    @property
    def presentation_physical_viewport_extent(self) -> tuple[float, float]:
        """Physical CUSTOM viewport extent before content orientation."""

        return self.presentation_layout_metrics[0]

    @property
    def presentation_content_rotation_quarters(self) -> int:
        """Effective quarter-turn token for the current mode presentation."""

        return self.presentation_layout_metrics[1]

    @property
    def presentation_viewport_extent(self) -> tuple[float, float]:
        """Effective logical viewport extent for the next authored step."""

        extent, quarters, _has_override = self.presentation_layout_metrics
        # Keep the overwhelmingly common 0°/180° path allocation-free, matching
        # the pre-feature steady-state cost as closely as possible.
        if quarters & 1:
            return (extent[1], extent[0])
        return extent

    @property
    def committed_viewport_extent(self) -> tuple[float, float]:
        """Ordinary committed physical extent, ignoring any CUSTOM override."""

        with self._lock:
            return self._committed_viewport_extent

    @property
    def committed_content_rotation_quarters(self) -> int:
        """Persisted CUSTOM orientation for the current canonical mode."""

        with self._lock:
            if not self._presentation_policy.content_rotation_capable:
                return 0
            return int(self._committed_content_rotations.get(self._mode_id, 0))

    @property
    def committed_content_rotations(self) -> dict[str, int]:
        """Copy of sparse persisted CUSTOM orientations for all capable modes."""

        with self._lock:
            return dict(self._committed_content_rotations)

    @property
    def has_custom_viewport_override(self) -> bool:
        with self._lock:
            return self._custom_viewport_override is not None

    def set_custom_viewport_override(
        self,
        extent: tuple[float, float] | None,
        content_rotation_quarters: object = 0,
    ) -> None:
        """Publish (or retire) the temporary CUSTOM viewport/orientation state.

        This is the presentation-neutral seam for the retained CUSTOM edge
        operation: while edit mode is active the GUI-owned session pushes its
        working physical viewport plus sparse per-mode orientation state here,
        and the next authored logical step consumes them in preference to the
        committed values. They are state, not authored temporal events, so the
        latest values coalesce freely - no queue, clock or acknowledgement.
        ``None`` retires the override and falls back to committed truth. The
        argument name is retained for compatibility with the former scalar
        carrier; mappings are the current representation. No QQuickItem,
        QScreen or render object crosses this boundary.
        """

        from widgets.spotify_visualizer.presentation_orientation import (
            content_rotation_map_from_legacy,
            normalize_content_rotation_by_mode,
        )

        if extent is None:
            resolved: tuple[float, float] | None = None
            rotations: dict[str, int] | None = None
        else:
            width = float(extent[0])
            height = float(extent[1])
            if not (width > 0.0 and height > 0.0):
                raise ValueError("viewport extent must be positive")
            resolved = (width, height)
            rotations = None
        with self._lock:
            if resolved is not None:
                rotations = (
                    normalize_content_rotation_by_mode(content_rotation_quarters)
                    if isinstance(content_rotation_quarters, Mapping)
                    else content_rotation_map_from_legacy(
                        content_rotation_quarters
                    )
                )
            self._custom_viewport_override = resolved
            self._custom_content_rotation_override = rotations
        self._layout_metrics_written()

    def hydrate_committed_layout_metrics(
        self,
        viewport_extent: tuple[float, float],
        content_rotation_quarters: object = 0,
    ) -> None:
        """Rehydrate persisted physical CUSTOM metrics before runtime start.

        ``content_rotation_quarters`` accepts the current sparse per-mode map
        and the former scalar token as read-only compatibility input.
        """

        from widgets.spotify_visualizer.presentation_orientation import (
            content_rotation_map_from_legacy,
            normalize_content_rotation_by_mode,
        )

        width = float(viewport_extent[0])
        height = float(viewport_extent[1])
        if not (width > 0.0 and height > 0.0):
            raise ValueError("viewport extent must be positive")
        rotations = (
            normalize_content_rotation_by_mode(content_rotation_quarters)
            if isinstance(content_rotation_quarters, Mapping)
            else content_rotation_map_from_legacy(
                content_rotation_quarters
            )
        )
        with self._lock:
            self._committed_viewport_extent = (width, height)
            self._committed_content_rotations = rotations
        self._layout_metrics_written()

    def commit_presentation_metrics(
        self,
        presentation: ResolvedVisualizerPresentation,
    ) -> None:
        """Commit the ordinary presentation extent for the next authored tick.

        This is the ordinary (non-CUSTOM) publication path. It updates only the
        committed extent and never touches a live CUSTOM working override, so an
        ordinary presentation republish while edit mode is active cannot erase
        the working value. After Save this is the seam that promotes the newly
        committed extent so retiring the override lands on the correct value.
        """

        if not isinstance(presentation, ResolvedVisualizerPresentation):
            raise TypeError("visualizer presentation must already be resolved")
        policy = self._presentation_policy
        if (
            presentation.shell_policy is not policy.shell_policy
            or presentation.clip_policy is not policy.clip_policy
            or presentation.viewport_resize_capable
            != policy.viewport_resize_capable
        ):
            raise ValueError("visualizer presentation policy does not match mode")
        with self._lock:
            self._committed_viewport_extent = presentation.viewport_extent
            if policy.content_rotation_capable:
                quarters = int(presentation.content_rotation_quarters)
                current = int(self._committed_content_rotations.get(self._mode_id, 0))
                if quarters != current:
                    if quarters:
                        self._committed_content_rotations[self._mode_id] = quarters
                    else:
                        self._committed_content_rotations.pop(self._mode_id, None)
        self._layout_metrics_written()

    def commit_content_rotation_map(self, value: object) -> None:
        """Promote one full sparse CUSTOM orientation map at Save boundary."""

        from widgets.spotify_visualizer.presentation_orientation import (
            normalize_content_rotation_by_mode,
        )

        rotations = normalize_content_rotation_by_mode(value)
        with self._lock:
            self._committed_content_rotations = rotations
        self._layout_metrics_written()

    def resolve_logical_mode_state(
        self,
        mode_id: object,
        factory: ModeStateFactory,
    ) -> Any:
        """Lazily own plain authored state for only the current mode."""

        canonical = coerce_visualizer_mode_id(mode_id)
        if not callable(factory):
            raise TypeError("visualizer logical mode state requires a factory")
        with self._lock:
            if canonical != self._mode_id:
                raise ValueError(
                    "visualizer logical mode state does not match current mode"
                )
            state = self._logical_mode_states.get(canonical)
            if state is None:
                state = factory()
                if self._mode_generator_seed is not None:
                    _seed_mode_state(state, self._mode_generator_seed)
                self._logical_mode_states[canonical] = state
            return state

    def seed_mode_generators(self, seed: int | None) -> None:
        """Seed the mode states' own random generators (Bubble's spawn), now and for every state built later.

        Gates and replays only (the identity gates' replay seed, the Studios' evaluator seed); production never calls
        it, so each generator seeds from OS entropy as the process RNG does. Per controller, never process-wide
        (native core P2b slice 5.6, checkpoint audit 2 A2-M2): a draw from the process RNG in the tick is not seeded,
        so a gate comparing two paths sees it diverge. ``None`` stops seeding states built later."""
        with self._lock:
            self._mode_generator_seed = None if seed is None else int(seed)
            states = tuple(self._logical_mode_states.values())
        if seed is not None:
            for state in states:
                _seed_mode_state(state, int(seed))

    def logical_mode_states_snapshot(self) -> tuple[Any, ...]:
        """The live plain mode states (display-power clock rebase walks these)."""

        with self._lock:
            return tuple(self._logical_mode_states.values())

    def peek_logical_mode_state(self, mode_id: object) -> Any:
        """Inspect an already-active plain mode state without constructing it."""

        canonical = coerce_visualizer_mode_id(mode_id)
        with self._lock:
            if canonical != self._mode_id:
                return None
            return self._logical_mode_states.get(canonical)

    def begin_render_activation(
        self,
        *,
        engine_generation: int,
        activation_id: int,
    ) -> VisualizerRenderIdentity:
        """Open immutable render admission after activation commit."""

        return self._render_bridge.begin_activation(
            runtime_generation=self._runtime_generation,
            engine_generation=engine_generation,
            activation_id=activation_id,
            mode_id=self._mode_id,
            label=visualizer_label(self._mode_id, getattr(self._resolved_activation, "preset_name", "")),
        )

    def close_render_admission(self) -> None:
        self._render_bridge.close_admission()

    def publish_render_snapshot(
        self,
        logical: VisualizerLogicalFrame,
        presentation: ResolvedVisualizerPresentation,
        *,
        logical_revision: int,
    ) -> bool:
        """Compose and admit one GUI-resolved immutable Quick snapshot."""

        if logical.mode_id != self._mode_id:
            return False
        policy = self._presentation_policy
        if (
            presentation.shell_policy is not policy.shell_policy
            or presentation.clip_policy is not policy.clip_policy
            or presentation.viewport_resize_capable
            != policy.viewport_resize_capable
        ):
            return False
        # A CUSTOM snapshot carries the temporary working world for the
        # retained scene only. Its ordinary baseline is promoted explicitly at
        # Save; committing every live edit frame here makes Cancel restore the
        # last drag instead of the pre-edit presentation.
        if not self.has_custom_viewport_override:
            self.commit_presentation_metrics(presentation)
        snapshot = compose_visualizer_render_snapshot(
            logical,
            presentation,
            logical_revision=logical_revision,
        )
        return self._render_bridge.publish(snapshot)

    def admit_render_snapshot(
        self,
        logical: VisualizerLogicalFrame,
        presentation: ResolvedVisualizerPresentation,
        *,
        logical_revision: int,
    ) -> bool:
        """Admit a newer logical frame under an already published presentation.

        The Quick synchronization edge (``QuickVisualizerPresentationSync.
        admit_latest_at_sync``): ``presentation`` is the one the GUI resolved,
        checked and committed for the snapshot this supersedes, so nothing is
        committed again here.
        """

        if logical.mode_id != self._mode_id:
            return False
        return self._render_bridge.publish(
            compose_visualizer_render_snapshot(
                logical,
                presentation,
                logical_revision=logical_revision,
            )
        )

    @property
    def logical_runtime(self) -> VisualizerLogicalRuntime | None:
        return self._logical_runtime

    def adopt_logical_runtime(
        self,
        runtime: VisualizerLogicalRuntime | None,
    ) -> None:
        """Adopt a preconstructed runtime used by diagnostic harnesses.

        Production starts through :meth:`start_logical_runtime`; this narrow
        seam keeps production-shaped diagnostics working without giving
        presentation code ownership of the runtime lifecycle.
        """

        with self._lock:
            current = self._logical_runtime
            if current is not None and current is not runtime and current.is_running():
                raise RuntimeError("cannot replace a running visualizer runtime")
            self._logical_runtime = runtime

    @property
    def logical_present_pending(self) -> bool:
        return self._logical_present_pending

    @logical_present_pending.setter
    def logical_present_pending(self, value: bool) -> None:
        self._logical_present_pending = bool(value)

    def reset_logical_handoff(self) -> None:
        """Reset the empty handoff before its owner starts.

        A running logical runtime is never replaced or orphaned merely to
        reset a mailbox.
        """

        with self._lock:
            runtime = self._logical_runtime
            if runtime is not None and runtime.is_running():
                raise RuntimeError("cannot reset a running visualizer runtime")
            self._logical_runtime = None
            self._logical_mailbox.clear()
            self._logical_present_pending = False
            self._logical_mode_states.clear()
            self._render_bridge.close_admission()

    def start_logical_runtime(
        self,
        *,
        step: LogicalStep,
        interval_s: float,
    ) -> VisualizerLogicalRuntime:
        """Start or return the sole authored logical runtime."""

        with self._lock:
            runtime = self._logical_runtime
            if runtime is not None:
                if runtime.is_running():
                    return runtime
                self._logical_runtime = None

            # A runtime started while the displays are off (a mode activation or
            # restart that lands then) starts parked instead of stepping all night.
            runtime = VisualizerLogicalRuntime(
                step=step,
                interval_s=interval_s,
                generation=self._runtime_generation,
                parked=self._logical_parked,
            )
            # Publish the owner before the thread starts. A fast first step can
            # then observe that it is the thread-owned path and request the one
            # bounded presentation callback.
            self._logical_runtime = runtime
            try:
                runtime.start()
            except Exception:
                self._logical_runtime = None
                raise
            return runtime

    @property
    def logical_parked(self) -> bool:
        return self._logical_parked

    def set_logical_parked(self, parked: bool) -> bool:
        """Park or resume the sole logical runtime for display power.

        The request is retained, so a runtime started later honours it. Parking
        returns only once the thread holds no step (False if it did not get
        there in time); resuming never waits.
        """

        parked = bool(parked)
        with self._lock:
            self._logical_parked = parked
            runtime = self._logical_runtime
        if runtime is None:
            return True
        if parked:
            return bool(runtime.park())
        runtime.unpark()
        return True

    def stop_logical_runtime(self) -> bool:
        """Close and join logical ownership without orphaning a live thread."""

        self._render_bridge.close_admission()
        with self._lock:
            runtime = self._logical_runtime
        if runtime is None:
            self._logical_mailbox.clear()
            self._logical_present_pending = False
            self._logical_mode_states.clear()
            return True

        try:
            joined = bool(runtime.stop())
        except Exception:
            # A failed stop is still a closed publication boundary. Retain the
            # runtime object as the unresolved destruction owner, but never
            # leave a stale frame or GUI admission request live behind it.
            with self._lock:
                self._logical_mailbox.clear()
                self._logical_present_pending = False
            raise
        with self._lock:
            if joined and self._logical_runtime is runtime:
                self._logical_runtime = None
                self._logical_mode_states.clear()
            self._logical_mailbox.clear()
            self._logical_present_pending = False
        return joined

    def describe(self) -> dict[str, Any]:
        runtime = self._logical_runtime
        return {
            "runtime_generation": self._runtime_generation,
            "mode": self._mode_id,
            "enabled": self._enabled,
            "playing": self._playing,
            "logical_running": bool(runtime and runtime.is_running()),
            "logical_parked": self._logical_parked,
            "logical_revision": self._logical_mailbox.revision,
            "render_admission_open": self._render_bridge.is_open,
        }


__all__ = ["VisualizerRuntimeController"]
