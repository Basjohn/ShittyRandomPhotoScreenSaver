"""Thin per-display Quick presenter: family + geometry assembly (H).

This is the small destination-side assembly that binds one display generation's
ordinary families into the retained scene and places them under the accepted
content-driven geometry model (option A). It is deliberately thin: it owns no
provider/model/cadence lifetime (that stays with the display's single
``WidgetRuntimeManager`` and the family modules) and no window/scene lifecycle
(that stays with :class:`~rendering.quick.runtime.QuickDisplayRuntime`).

It connects the already-built pieces:

- the seven-family :class:`~rendering.quick.widgets.family_binder.OrdinaryFamilyPresentationBinder`
  builds the retained ``Retained*Presentation`` items into the runtime's host and
  owns their neutral services through the one manager;
- an :class:`~rendering.quick.widgets.geometry_resolver.OverlayGeometryBinding`
  per built family drives its outer rectangle from the family's declared
  preferred content size (QML reports size only; Python owns anchor/clamp/outer
  rect). Content anchoring is the **default placement only**: a CUSTOM committed
  rect or a family-owned per-variant committed rect, supplied through
  ``committed_rect_resolver``, overrides the binding completely and suppresses
  re-anchoring.

Image, transition and visualizer routing stay on the runtime's own narrow APIs
and are driven by the display orchestrator (DisplayManager), not duplicated here.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from time import perf_counter
from typing import Any

from core.logging.logger import get_logger
from core.settings.default_contract import require_canonical_default
from rendering.widget_descriptors import (
    is_global_custom_layout_mode_selected,
    get_widget_runtime_descriptor,
)
from rendering.quick.custom_layout_size import is_uniform_transform_resize_mode
from rendering.quick.lifecycle_errors import RetainedRuntimeIncoherenceError
from rendering.widget_stacking import (
    DisplayStackObstacle,
    DisplayStackParticipant,
    build_display_auto_scale_plan,
)

from .widgets.family_binder import (
    OrdinaryFamilyAdapter,
    OrdinaryFamilyPresentationBinder,
)
from .widgets.geometry_resolver import (
    OverlayGeometryBinding,
    connect_overlay_preferred_size,
    resolve_overlay_geometry_policy,
)
from rendering.custom_layout_contract import CONTENT_SIZED_PAYLOAD_KEY, CustomLayoutEntry
from .widgets.host import OverlayWidgetGeometry

logger = get_logger(__name__)

#: No committed geometry (before ``bind_families`` and after retirement, which drops the manager-reading resolvers).
_NO_COMMITTED_RESOLVERS = (lambda _widget_id: None, lambda _widget_id: None, lambda _widget_id, _variant: None)


class QuickDisplayPresenter:
    """Bind + place one display generation's ordinary families under option A."""

    def __init__(
        self,
        runtime: Any,
        *,
        adapters: Sequence[OrdinaryFamilyAdapter] | None = None,
    ) -> None:
        self._runtime = runtime
        self._adapters = adapters
        self._binder: OrdinaryFamilyPresentationBinder | None = None
        self._geometry_bindings: list[tuple[str, OverlayGeometryBinding]] = []
        self._display_bounds: OverlayWidgetGeometry | None = None
        self._widgets_config: Mapping[str, object] = {}
        self._stacking_enabled = False
        self._authored_layout_enabled = True
        self._stack_order: list[str] = []
        self._base_geometries: dict[str, OverlayWidgetGeometry] = {}
        self._geometry_sinks: dict[str, Callable[[OverlayWidgetGeometry], None]] = {}
        self._custom_widget_ids: set[str] = set()
        self._external_stack_obstacles: tuple[DisplayStackObstacle, ...] = ()
        self._fixed_stack_widget_ids: set[str] = set()
        # Cards whose family is retiring right now (R-276): their own geometry signals and the reflow skip them.
        self._retiring_widget_ids: set[str] = set()
        self._layout_observer: Callable[[str, OverlayWidgetGeometry], None] | None = None
        self._layout_suspended = 0
        self._layout_reflow_active = False
        self._last_stack_inputs = None
        self._last_stack_result = None
        self._bound_once = False
        self._retired = False
        self._committed_resolvers = _NO_COMMITTED_RESOLVERS

    @property
    def is_retired(self) -> bool:
        return self._retired

    @property
    def bound_widget_ids(self) -> tuple[str, ...]:
        return tuple(widget_id for widget_id, _binding in self._geometry_bindings)

    @property
    def custom_widget_ids(self) -> frozenset[str]:
        """The currently bound CUSTOM placements, for resetting payloads when stored entries disappear."""
        return frozenset(self._custom_widget_ids)

    @property
    def authored_layout_enabled(self) -> bool:
        """Whether ordinary authored stacking/adjacency may currently project."""

        return bool(self._authored_layout_enabled and not self._retired)

    def geometry_for(self, widget_id: str) -> OverlayWidgetGeometry | None:
        """Return the current Python-authored retained outer rectangle.

        Family-owned dynamic geometry (Clock mode variants) can legitimately
        advance after the initial preferred-size binding.  Read the retained
        presentation's explicit geometry when it exposes one, then fall back to
        the binding cache for ordinary static families.
        """

        presentation = self.presentation_for_widget_id(widget_id)
        geometry = getattr(presentation, "geometry", None)
        if isinstance(geometry, OverlayWidgetGeometry):
            return geometry
        item = getattr(presentation, "item", None)
        if item is not None:
            # Binding geometry is the authored baseline. Stacking/auto-scale
            # project through the retained sink, so Edit must capture that
            # actual outer footprint rather than restoring the binding cache.
            return OverlayWidgetGeometry(item.x(), item.y(), item.width(), item.height())
        for bound_id, binding in self._geometry_bindings:
            if bound_id == widget_id:
                return binding.current_geometry
        return None

    def authored_geometry_for(self, widget_id: str) -> OverlayWidgetGeometry | None:
        """Return the unstacked authored rectangle for one ordinary widget."""

        return self._base_geometries.get(str(widget_id))

    def _record_authored_geometry(
        self, widget_id: str, geometry: OverlayWidgetGeometry
    ) -> None:
        """Record canonical preferred geometry without absorbing CUSTOM extents.

        Family construction publishes its config-derived preferred size before
        committed CUSTOM size payloads are hydrated.  That first publication is
        therefore always admitted, including when the generation starts in
        persisted CUSTOM mode.  Once an authored rectangle exists, CUSTOM/edit
        mode freezes it: side-resize ``content_extent`` changes are working/user
        geometry and must never redefine the Restore Size target.

        In ordinary authored mode, later legitimate preferred-size changes remain
        live and continue to update the unstacked base used by stacking.
        """

        identity = str(widget_id)
        if self._retired or identity in self._retiring_widget_ids:
            return
        if identity in self._base_geometries and not self._authored_layout_enabled:
            return
        self._base_geometries[identity] = geometry

    def presentation_for_widget_id(self, widget_id: str) -> object | None:
        """Return one retained family presentation without exposing the host."""

        binder = self._binder
        if binder is None or self._retired:
            return None
        return binder.presentation_for_widget_id(widget_id)

    def apply_live_appearance(self, widgets_config, shadow_values, widget_ids=None, *, theme_changed=False) -> tuple[str, ...]:
        """Hand a new widgets snapshot's appearance to the bound families (``LiveApplyUnavailable`` when it cannot)."""

        binder = self._binder
        if binder is None or self._retired:
            from .widgets.family_binder import LiveApplyUnavailable
            raise LiveApplyUnavailable("the display presenter has no live family binder")
        return binder.apply_live_appearance(widgets_config, shadow_values, widget_ids, theme_changed=theme_changed)

    @property
    def startup_reveal_opacity(self) -> float:
        """Where this display's startup gate stands (0 once retired: nothing of it shows)."""

        return 0.0 if self._retired else self._runtime.scene_controller.ordinary_widget_host.startup_reveal_opacity

    def set_startup_reveal_opacity(self, opacity: float) -> tuple[str, ...]:
        """Project/store the independent startup gate at the retained host boundary.

        Family lifecycle fades continue to own ``fadeOpacity``. The host stores
        ``startupRevealOpacity`` so both existing roots and any root constructed
        later in this generation inherit the same gate before entering the scene.
        """

        if self._retired:
            return ()
        host = self._runtime.scene_controller.ordinary_widget_host
        try:
            return host.set_startup_reveal_opacity(float(opacity))
        except (RuntimeError, TypeError, ValueError):
            logger.warning(
                "[STARTUP_REVEAL] Failed to project ordinary startup gate",
                exc_info=True,
            )
            return ()

    def bind_families(
        self,
        *,
        widgets_config: Mapping[str, object] | None,
        display_bounds: OverlayWidgetGeometry,
        shadow_values: Mapping[str, object] | None = None,
        thread_manager: Any | None = None,
        committed_rect_resolver: Callable[[str], OverlayWidgetGeometry | None]
        | None = None,
        committed_entry_resolver: Callable[[str], CustomLayoutEntry | None]
        | None = None,
        committed_variant_state_resolver: Callable[
            [str, str], tuple[OverlayWidgetGeometry, Mapping[str, object]] | None
        ]
        | None = None,
    ) -> tuple[str, ...]:
        """Build and place every admitted family for this display generation."""

        if self._retired:
            raise RuntimeError("cannot bind a retired display presenter")
        if self._bound_once:
            raise RuntimeError("display presenter already bound this generation")
        self._bound_once = True
        self._display_bounds = display_bounds

        config: Mapping[str, object] = (
            widgets_config if isinstance(widgets_config, Mapping) else {}
        )
        self._widgets_config = config
        global_config = config.get("global", {})
        if not isinstance(global_config, Mapping):
            global_config = {}
        stacking_default = bool(
            require_canonical_default("widgets.global.stacking_enabled")
        )
        self._stacking_enabled = bool(
            global_config.get("stacking_enabled", stacking_default)
        )
        self._authored_layout_enabled = not is_global_custom_layout_mode_selected(
            config
        )
        # The committed resolvers are kept for the generation: an instance admitted live (L3-a) resolves through them.
        self._committed_resolvers = (
            committed_rect_resolver or (lambda _widget_id: None),
            committed_entry_resolver or (lambda _widget_id: None),
            committed_variant_state_resolver or (lambda _widget_id, _variant: None),
        )
        scene_controller = self._runtime.scene_controller
        host = scene_controller.ordinary_widget_host
        manager = self._runtime.widget_runtime_manager
        display_signature = str(self._runtime.display_identity.screen_key)

        # Cache each widget's resolved policy so the initial geometry passed to
        # the family constructor and the live binding share one policy (and one
        # committed-rect decision) per widget.
        policies = {}

        def initial_geometry(widget_id: str) -> OverlayWidgetGeometry:
            return self._initial_geometry(widget_id, config, policies)

        self._binder = OrdinaryFamilyPresentationBinder(
            host=host,
            runtime_manager=manager,
            geometry_resolver=initial_geometry,
            display_bounds=display_bounds,
            display_identity=display_signature,
            screen_index=self._runtime.screen_index,
            shadow_values=shadow_values,
            thread_manager=thread_manager,
            runtime_generation=self._runtime.runtime_generation,
            adapters=self._adapters,
        )
        built = self._binder.bind(config)

        for widget_id in built:
            self._bind_built_widget(widget_id, config, policies)

        if self._stacking_enabled and self._authored_layout_enabled:
            self._reflow_non_custom_layout()
        return built

    def _initial_geometry(
        self, widget_id: str, config: Mapping[str, object], policies: dict
    ) -> OverlayWidgetGeometry:
        resolve_committed, resolve_committed_entry, _variant = self._committed_resolvers
        committed_entry = resolve_committed_entry(widget_id)
        policy = resolve_overlay_geometry_policy(
            widget_id,
            config,
            committed_rect=(
                None if committed_entry is not None
                and committed_entry.size_payload.get(CONTENT_SIZED_PAYLOAD_KEY) is True
                else resolve_committed(widget_id)
            ),
            committed_entry=committed_entry,
        )
        policies[widget_id] = policy
        if policy.committed_rect is not None:
            return policy.committed_rect  # type: ignore[return-value]
        # Provisional; the content-size binding corrects it immediately from
        # the family's real declared preferred size on connection below.
        return policy.resolve((100.0, 100.0), self._display_bounds)

    def _bind_built_widget(
        self, widget_id: str, config: Mapping[str, object], policies: dict
    ) -> bool:
        """Wire one built family into this presenter's geometry binding (the bind's per-widget step, shared with the
        live admission). False when the host has no retained overlay for it (no geometry binding, as a bind)."""

        host = self._runtime.scene_controller.ordinary_widget_host
        display_bounds = self._display_bounds
        _committed, _entry, resolve_variant_state = self._committed_resolvers
        overlay = host.presentation_for_model_identity(widget_id)
        if overlay is None:
            logger.debug(
                "[DISPLAY_PRESENTER] No retained overlay for %s; no geometry binding",
                widget_id,
            )
            return False
        policy = policies.get(widget_id)
        if policy is None:
            self._initial_geometry(widget_id, config, policies)
            policy = policies[widget_id]
        presentation = self.presentation_for_widget_id(widget_id)
        family_geometry_sink = getattr(presentation, "set_geometry", None)
        geometry_sink = (
            family_geometry_sink
            if callable(family_geometry_sink)
            else overlay.set_geometry
        )
        self._geometry_sinks[widget_id] = geometry_sink
        self._stack_order.append(widget_id)

        values = config.get(widget_id, {})
        if not isinstance(values, Mapping):
            values = {}
        is_custom = str(values.get("position", "")).strip().lower() == "custom"
        if is_custom or policy.has_committed_rect:
            self._custom_widget_ids.add(widget_id)

        binding = OverlayGeometryBinding(
            policy=policy,
            display_bounds=display_bounds,
            geometry_sink=lambda geometry, wid=widget_id: self._apply_binding_geometry(
                wid, geometry
            ),
            authored_geometry_sink=lambda geometry, wid=widget_id: self._record_authored_geometry(
                wid, geometry
            ),
        )

        # Clock keeps independent committed analogue/digital rect + font-scale
        # states. Seed both before interaction so switching mode restores an
        # already-authored target variant instead of deriving over it.
        seed_variant = getattr(presentation, "seed_geometry_variant", None)
        if callable(seed_variant):
            for variant in ("digital", "analog"):
                state = resolve_variant_state(widget_id, variant)
                if state is None:
                    continue
                variant_geometry, size_payload = state
                seed_variant(variant, variant_geometry, size_payload)

        # An already committed Clock needs its variant switch to update the
        # retained binding. Authored clocks retain their anchor policy until
        # CUSTOM is explicitly promoted at Save.
        set_commit_handler = getattr(
            presentation, "set_geometry_commit_handler", None
        )
        if callable(set_commit_handler) and policy.has_committed_rect:
            set_commit_handler(binding.set_committed_rect)

        # Register the binding BEFORE connecting the preferred-size signal.
        # connect_overlay_preferred_size drives an initial content-size update
        # synchronously, and on a retained-runtime recreation the QML item
        # already has a size -- so the geometry sink runs immediately and, for a
        # stacking widget, triggers _reflow_non_custom_layout. If the binding
        # were appended afterwards, that reflow would see this stack participant
        # with a base geometry but no resolved binding and raise. The final
        # reflow below still runs once with the complete participant set.
        self._geometry_bindings.append((widget_id, binding))
        # The bind's build order (the binder's), also for an instance admitted live (L3-a): a no-op in a bind.
        order = {bound_id: position for position, bound_id in enumerate(self._binder.bound_widget_ids)}
        self._stack_order.sort(key=lambda bound_id: order.get(bound_id, len(order)))
        self._geometry_bindings.sort(key=lambda pair: order.get(pair[0], len(order)))

        # QML reports size only; Python resolves + assigns the outer rect. A
        # committed rect (CUSTOM / Clock per-variant) wins and suppresses this.
        connect_overlay_preferred_size(overlay.item, binding)
        return True

    def admit_live_family_widgets(
        self,
        widget_ids: Sequence[str],
        widgets_config: Mapping[str, object] | None,
        shadow_values: Mapping[str, object],
    ) -> bool:
        """Admit a per-display batch, constructing all new cards before activating any.

        The bind's own steps: the committed resolvers kept from ``bind_families`` (they read the
        manager's current snapshot), the initial geometry and policy, the binder's build and activation in the bind's
        build order, then the geometry binding, variant seeds, commit handler and preferred-size connection, in the
        bind's stack order, and one reflow. Raises ``LiveApplyUnavailable`` when it cannot (the caller rebuilds)."""

        from .widgets.family_binder import LiveApplyUnavailable

        if self._retired or self._binder is None or not self._bound_once or self._display_bounds is None:
            raise LiveApplyUnavailable("the display presenter has no live family binder")
        config: Mapping[str, object] = widgets_config if isinstance(widgets_config, Mapping) else {}
        policies: dict = {}
        geometries = tuple((str(widget_id), self._initial_geometry(str(widget_id), config, policies))
                           for widget_id in widget_ids)
        self._binder.admit_live_widgets(geometries, config, shadow_values)
        for identity, _geometry in geometries:
            if not self._bind_built_widget(identity, config, policies):
                raise LiveApplyUnavailable(f"{identity}: built with no retained overlay to bind")
        self._runtime.scene_controller.ordinary_widget_host.set_widget_stack_order(self._binder.bound_widget_ids)
        self._last_stack_inputs = None
        self._last_stack_result = None
        if self._stacking_enabled and self._authored_layout_enabled:
            self._reflow_non_custom_layout()
        return True

    def admitted_widget_ids(self, widgets_config: Mapping[str, object] | None) -> tuple[str, ...]:
        """The instances a fresh bind of ``widgets_config`` admits on this display (the binder's answer)."""

        from .widgets.family_binder import LiveApplyUnavailable

        if self._retired or self._binder is None or not self._bound_once:
            raise LiveApplyUnavailable("the display presenter has no live family binder")
        return self._binder.admitted_widget_ids(widgets_config)

    def retire_live_family_widget(self, widget_id: str) -> bool:
        """L3-a: retire one bound instance the store no longer admits here (the Edit-disable route,
        ``retire_live_custom_layout_item``), then reflow the remaining stack once as a bind of the new set would."""

        if not self.retire_live_custom_layout_item(widget_id):
            return False
        if self._stacking_enabled and self._authored_layout_enabled:
            self._reflow_non_custom_layout()
        return True

    def set_authored_layout_enabled(
        self,
        enabled: bool,
        *,
        restore_base: bool = True,
        reflow: bool = True,
    ) -> bool:
        """Enable/disable the whole authored-layout subsystem at an event edge.

        CUSTOM is global.  Entering the retained edit transaction disables both
        stacking and ordinary relationship callbacks for this presenter, and a
        persisted/effective CUSTOM route starts the generation disabled.  No
        timer or cadence owner is involved.

        When disabling from authored mode, optionally restore each retained
        ordinary family to its unstacked base rectangle before CUSTOM captures
        the working session.  Re-enabling after Cancel performs one bounded
        deterministic reflow.
        """

        if self._retired:
            return False
        target = bool(enabled)
        changed = target != self._authored_layout_enabled
        self._authored_layout_enabled = target

        if not target:
            if restore_base:
                self._layout_suspended += 1
                try:
                    for widget_id in self._stack_order:
                        geometry = self._base_geometries.get(widget_id)
                        sink = self._geometry_sinks.get(widget_id)
                        if geometry is not None and sink is not None:
                            sink(geometry)
                finally:
                    self._layout_suspended = max(0, self._layout_suspended - 1)
            return changed

        if reflow and self._stacking_enabled:
            self._reflow_non_custom_layout()
        return changed

    def set_stacking_enabled(self, enabled: bool) -> bool:
        """L7-a: the stored stacking switch at an event edge (the Settings exit), as a bind reads it. On: one
        deterministic reflow of the ordinary cards (authored layout only, as the bind's). Off: every ordinary card back
        on its unstacked base rectangle, the rectangle a bind without stacking gives it. CUSTOM and fixed cards are
        untouched either way. True when the switch changed."""

        if self._retired:
            return False
        target = bool(enabled)
        if target == self._stacking_enabled:
            return False
        self._stacking_enabled = target
        self._last_stack_inputs = None
        self._last_stack_result = None
        if not self._authored_layout_enabled:
            return True                       # CUSTOM: nothing stacks, and the bind reflows nothing either
        if target:
            self._reflow_non_custom_layout()
            return True
        self._layout_suspended += 1
        try:
            for widget_id in self._stack_order:
                if widget_id in self._custom_widget_ids or widget_id in self._fixed_stack_widget_ids:
                    continue
                geometry = self._base_geometries.get(widget_id)
                sink = self._geometry_sinks.get(widget_id)
                if geometry is not None and sink is not None:
                    sink(geometry)
        finally:
            self._layout_suspended = max(0, self._layout_suspended - 1)
        return True

    def transfer_live_custom_layout_item_to(self, widget_id: str, target: "QuickDisplayPresenter") -> None:
        """Complete an already-rendered ordinary transfer without rebuilding providers.

        The Edit coordinator moved the retained root/shadow during the gesture.
        Save moves the family/binding/service records before promoting target geometry.
        Cancel before Save never enters this path.
        """
        if self._retired or target._retired or self._binder is None or target._binder is None:
            raise RetainedRuntimeIncoherenceError("ordinary transfer requires two live presenters")
        family = self.presentation_for_widget_id(widget_id)
        target_host = target._runtime.scene_controller.ordinary_widget_host
        retained = target_host.presentation_for_model_identity(widget_id)
        binding = next((bound for key, bound in self._geometry_bindings if key == widget_id), None)
        if family is None or binding is None or widget_id not in self._geometry_sinks:
            raise RetainedRuntimeIncoherenceError(f"ordinary transfer source is incomplete: {widget_id}")
        if retained is None or retained.item is not family.item:
            raise RetainedRuntimeIncoherenceError(f"ordinary transfer lost exact retained item: {widget_id}")
        if target.presentation_for_widget_id(widget_id) is not None or widget_id in target._geometry_sinks:
            raise RetainedRuntimeIncoherenceError(f"ordinary transfer target already owns binding: {widget_id}")
        if target._display_bounds is None:
            raise RetainedRuntimeIncoherenceError("ordinary transfer target lacks bounds")
        self._binder.transfer_presentation_to(widget_id, target._binder)
        self._geometry_bindings.remove((widget_id, binding))
        target._geometry_bindings.append((widget_id, binding))
        target._geometry_sinks[widget_id] = self._geometry_sinks.pop(widget_id)
        self._stack_order.remove(widget_id)
        target._stack_order.append(widget_id)
        base = self._base_geometries.pop(widget_id, None)
        if base is not None:
            target._base_geometries[widget_id] = base
        self._custom_widget_ids.discard(widget_id)
        target._custom_widget_ids.add(widget_id)
        binding.retarget(
            target._display_bounds,
            lambda geometry: target._apply_binding_geometry(widget_id, geometry),
            authored_geometry_sink=lambda geometry: target._record_authored_geometry(
                widget_id, geometry
            ),
        )
        set_context = getattr(family, "set_display_context", None)
        if callable(set_context):
            set_context(str(target._runtime.display_identity.screen_key), target._display_bounds)
        self._last_stack_inputs = target._last_stack_inputs = None
        self._last_stack_result = target._last_stack_result = None

    def retire_live_custom_layout_item(self, widget_id: str) -> bool:
        """Retire one disabled ordinary CUSTOM item without replacing runtime.

        Persistence has already made the widget absent. Remove the retained
        presentation, neutral service ownership and presenter geometry records
        from this live generation atomically. Any ownership mismatch fails closed
        to the caller, which can request the existing full reconciliation path.
        """

        if self._retired or self._binder is None:
            raise RetainedRuntimeIncoherenceError("ordinary live retirement requires a live presenter")
        identity = str(widget_id or "").strip()
        if not identity:
            raise ValueError("widget_id must not be empty")
        if self.presentation_for_widget_id(identity) is None:
            return False
        binding = next(
            (bound for bound_id, bound in self._geometry_bindings if bound_id == identity),
            None,
        )
        if binding is None:
            raise RetainedRuntimeIncoherenceError(
                f"ordinary live retirement lost geometry binding: {identity}"
            )
        # Fence the card for the length of its family's retirement (R-276): the host detaches the card's QML item
        # (``setParentItem(None)``), which emits the card's own preferred-size signal synchronously while its binding
        # is still connected. That signal must reach neither the authored-layout observer nor the card's sink nor a
        # reflow; a reflow from a sibling skips the card too. A refusal leaves every record as it was.
        self._retiring_widget_ids.add(identity)
        try:
            if not self._binder.retire_widget(identity):
                return False
        finally:
            self._retiring_widget_ids.discard(identity)

        # Disconnect the preferred-size QML signal and sever the binding's Python
        # callback/sink closures before dropping presenter ownership.  Merely
        # removing this binding from _geometry_bindings leaves a self-cycle
        # (preferred-size callback -> binding) whose geometry sinks capture this
        # presenter; the lifecycle barrier intentionally does not invoke cyclic GC.
        binding.retire()
        self._geometry_bindings = [
            (bound_id, bound)
            for bound_id, bound in self._geometry_bindings
            if bound_id != identity
        ]
        self._geometry_sinks.pop(identity, None)
        self._base_geometries.pop(identity, None)
        self._custom_widget_ids.discard(identity)
        self._stack_order = [
            bound_id for bound_id in self._stack_order if bound_id != identity
        ]
        self._last_stack_inputs = None
        self._last_stack_result = None
        return True

    def commit_live_custom_layout_item(
        self,
        widget_id: str,
        geometry: OverlayWidgetGeometry,
        size_payload: Mapping[str, object],
        *,
        committed_entry: CustomLayoutEntry | None = None,
    ) -> None:
        """Promote one retained geometry-only CUSTOM edit into its binding.

        The edit overlay applies pixels directly while active.  Its existing
        preferred-size binding must receive the same committed rectangle before
        CUSTOM ends, otherwise a later QML size signal can replay the pre-edit
        policy rectangle over the retained item.
        """

        if self._retired:
            raise RetainedRuntimeIncoherenceError("cannot commit CUSTOM layout on a retired presenter")
        identity = str(widget_id or "").strip()
        binding = next(
            (
                candidate
                for candidate_id, candidate in self._geometry_bindings
                if candidate_id == identity
            ),
            None,
        )
        if binding is None:
            raise RetainedRuntimeIncoherenceError(f"CUSTOM layout has no retained binding: {identity!r}")
        retained = self._runtime.scene_controller.ordinary_widget_host.presentation_for_model_identity(
            identity
        )
        apply_payload = (
            None
            if retained is None
            else retained.apply_custom_layout_size_payload
        )
        if not callable(apply_payload):
            raise RuntimeError(f"CUSTOM layout has no retained payload owner: {identity!r}")
        family = self.presentation_for_widget_id(identity)
        set_commit_handler = getattr(family, "set_geometry_commit_handler", None)
        if callable(set_commit_handler):
            set_commit_handler(binding.set_committed_rect)
        apply_payload(dict(size_payload))
        self._custom_widget_ids.add(identity)
        binding.set_committed_rect(geometry, committed_entry=committed_entry)

    def refresh_live_geometry(self, widgets_config: Mapping[str, object]) -> None:
        """Re-resolve committed/authored placement without reconnecting or replacing retained families."""
        if self._retired or self._binder is None:
            raise RetainedRuntimeIncoherenceError("geometry refresh needs a live family binder")
        self._widgets_config = widgets_config
        self._layout_suspended += 1
        try:
            policies = {}
            for widget_id, binding in self._geometry_bindings:
                self._initial_geometry(widget_id, widgets_config, policies)
                policy = policies[widget_id]
                if policy.has_committed_rect:
                    self._custom_widget_ids.add(widget_id)
                else:
                    self._custom_widget_ids.discard(widget_id)
                family = self.presentation_for_widget_id(widget_id)
                set_commit = getattr(family, "set_geometry_commit_handler", None)
                if callable(set_commit):
                    set_commit(binding.set_committed_rect if policy.has_committed_rect else None)
                binding.replace_policy(policy)
        finally:
            self._layout_suspended = max(0, self._layout_suspended - 1)
        if self._stacking_enabled and self._authored_layout_enabled:
            self._reflow_non_custom_layout()

    def set_layout_observer(
        self, observer: Callable[[str, OverlayWidgetGeometry], None] | None
    ) -> None:
        """Install one generation-local event observer for authored geometry changes."""

        self._layout_observer = observer if callable(observer) else None

    def set_external_stack_obstacles(
        self,
        obstacles: Sequence[DisplayStackObstacle] | None,
        *,
        fixed_widget_ids: Sequence[str] | None = None,
        reflow: bool = True,
    ) -> None:
        """Replace fixed ordinary-layout obstacles and reflow once.

        This is a presentation-only seam for stronger ordinary relationships
        such as the non-CUSTOM Media+Visualizer block. CUSTOM items are never
        represented here. There is no timer/poller; callers update the snapshot
        only when the authored layout relationship itself changes.
        """

        if self._retired:
            return
        self._external_stack_obstacles = tuple(obstacles or ())
        self._fixed_stack_widget_ids = {str(value) for value in (fixed_widget_ids or ())}
        if not reflow or not self._authored_layout_enabled:
            return
        for widget_id in self._fixed_stack_widget_ids:
            if widget_id in self._custom_widget_ids:
                continue
            base = self._base_geometries.get(widget_id)
            sink = self._geometry_sinks.get(widget_id)
            if base is not None and sink is not None:
                sink(base)
        if self._stacking_enabled:
            self._reflow_non_custom_layout()

    def _apply_binding_geometry(
        self, widget_id: str, geometry: OverlayWidgetGeometry
    ) -> None:
        """Project one binding's effective rectangle through ordinary stacking."""

        if self._retired or widget_id in self._retiring_widget_ids:
            return
        observer = self._layout_observer if self._authored_layout_enabled else None
        if observer is not None:
            try:
                observer(widget_id, geometry)
            except Exception:
                logger.warning(
                    "[DISPLAY_PRESENTER] Authored-layout observer failed for %s",
                    widget_id,
                    exc_info=True,
                )
        sink = self._geometry_sinks.get(widget_id)
        if sink is None:
            return
        if (
            widget_id in self._custom_widget_ids
            or widget_id in self._fixed_stack_widget_ids
            or not self._stacking_enabled
            or not self._authored_layout_enabled
        ):
            sink(geometry)
            if (
                self._authored_layout_enabled
                and self._stacking_enabled
                and widget_id in self._fixed_stack_widget_ids
                and self._layout_suspended == 0
            ):
                self._reflow_non_custom_layout()
            return
        if self._layout_suspended > 0 or self._layout_reflow_active:
            return
        self._reflow_non_custom_layout()

    def _reflow_non_custom_layout(self) -> None:
        """Run one deterministic display-wide ordinary collision pass.

        CUSTOM widgets are deliberately absent from both participants and
        obstacles. The pass is event-driven by preferred-size/topology/layout
        relationship changes and owns no cadence.
        """

        if (
            self._retired
            or not self._stacking_enabled
            or not self._authored_layout_enabled
            or self._display_bounds is None
            or self._layout_reflow_active
        ):
            return
        participants: list[DisplayStackParticipant] = []
        for order, widget_id in enumerate(self._stack_order):
            if (
                widget_id in self._custom_widget_ids
                or widget_id in self._fixed_stack_widget_ids
                or widget_id in self._retiring_widget_ids
            ):
                continue
            geometry = self._base_geometries.get(widget_id)
            if geometry is None:
                continue
            binding = next(
                (bound for bound_id, bound in self._geometry_bindings if bound_id == widget_id),
                None,
            )
            if binding is None:
                raise RuntimeError(
                    f"stack participant lacks resolved geometry policy: {widget_id}"
                )
            margin = int(round(float(binding.policy.margin)))
            participants.append(
                DisplayStackParticipant(
                    key=widget_id,
                    position_key=binding.policy.anchor.value,
                    base_x=int(round(geometry.x - self._display_bounds.x)),
                    base_y=int(round(geometry.y - self._display_bounds.y)),
                    width=max(1, int(round(geometry.width))),
                    height=max(1, int(round(geometry.height))),
                    order=order,
                    margin=max(0, margin),
                )
            )

        if not participants:
            return
        eligible = []
        for participant in participants:
            descriptor = get_widget_runtime_descriptor(participant.key)
            if descriptor is not None and is_uniform_transform_resize_mode(
                descriptor.custom_layout_resize_mode
            ):
                eligible.append(participant.key)
        width = max(1, int(round(self._display_bounds.width)))
        height = max(1, int(round(self._display_bounds.height)))
        inputs = (tuple(participants), tuple(eligible), self._external_stack_obstacles, width, height)
        changed = inputs != self._last_stack_inputs
        if changed:
            started = perf_counter()
            result = build_display_auto_scale_plan(
                participants, eligible_keys=eligible, obstacles=self._external_stack_obstacles,
                container_width=width, container_height=height, spacing=10,
            )
            self._last_stack_inputs, self._last_stack_result = inputs, result
            logger.debug(
                "[WIDGET_STACKING] Solve bounds=%sx%s elapsed_ms=%.2f participants=%s obstacles=%s",
                width, height, (perf_counter() - started) * 1000.0,
                participants, self._external_stack_obstacles,
            )
        plan, scales = self._last_stack_result
        self._layout_reflow_active = True
        try:
            for participant in participants:
                base = self._base_geometries.get(participant.key)
                sink = self._geometry_sinks.get(participant.key)
                placement = plan.placements.get(participant.key)
                if base is None or sink is None or placement is None:
                    continue
                scale = scales[participant.key]
                width = base.width if scale == 1.0 else float(max(1, round(participant.width * scale)))
                height = base.height if scale == 1.0 else float(max(1, round(participant.height * scale)))
                geometry = OverlayWidgetGeometry(
                    self._display_bounds.x + float(placement.desired_x),
                    self._display_bounds.y + float(placement.desired_y), width, height,
                )
                if geometry != self.geometry_for(participant.key):
                    sink(geometry)
        finally:
            self._layout_reflow_active = False
        if changed and any(scale < 1.0 for scale in scales.values()):
            logger.debug("[WIDGET_STACKING] Auto-fit accepted scales=%s", scales)
        if changed and not plan.all_fit:
            logger.warning(
                "[WIDGET_STACKING] Display has no complete fit at or above the whole-card floor; unresolved=%s",
                ",".join(plan.unresolved),
            )

    def set_display_bounds(self, display_bounds: OverlayWidgetGeometry) -> None:
        """Re-anchor every content-anchored family for a new display rectangle.

        A committed-rect family is unaffected (its geometry is authoritative).
        """

        if self._retired:
            return
        self._display_bounds = display_bounds
        self._layout_suspended += 1
        try:
            for _widget_id, binding in self._geometry_bindings:
                binding.set_display_bounds(display_bounds)
        finally:
            self._layout_suspended = max(0, self._layout_suspended - 1)
        if self._stacking_enabled and self._authored_layout_enabled:
            self._reflow_non_custom_layout()

    def retire(self) -> None:
        """Retire every placed family exactly once (terminal for this generation)."""

        if self._retired:
            return
        self._retired = True
        for _widget_id, binding in self._geometry_bindings:
            binding.retire()
        self._geometry_bindings = []
        self._widgets_config = {}
        self._committed_resolvers = _NO_COMMITTED_RESOLVERS
        self._authored_layout_enabled = False
        self._stack_order = []
        self._base_geometries = {}
        self._last_stack_inputs = None
        self._last_stack_result = None
        self._geometry_sinks = {}
        self._custom_widget_ids = set()
        self._external_stack_obstacles = ()
        self._fixed_stack_widget_ids = set()
        self._layout_observer = None
        binder = self._binder
        self._binder = None
        if binder is not None:
            binder.retire_all()


__all__ = ["QuickDisplayPresenter"]
