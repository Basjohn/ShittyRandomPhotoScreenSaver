"""Thin per-display ordinary-family presentation binder (H keystone).

Presentation-neutral wiring that resolves the admitted ordinary-widget family
instances routed to one display generation and constructs their existing
``Retained*Presentation`` items into that display's
``OrdinaryWidgetPresentationHost``.

It invents no capability, cadence, settings, geometry or provider authority:

- capability effectiveness (activation + dependency satisfaction) and neutral
  runtime service lifetimes stay with the single injected
  :class:`~rendering.widget_runtime_manager.WidgetRuntimeManager`;
- per-family config/style/model/item construction stays in the existing family
  modules, reached through one small explicit per-family adapter each;
- geometry and global shadow values are resolved by the display/runtime-level
  caller and injected as plain seams.

The binder only *orders* admission, *builds* through the adapters, and *holds*
the resulting retained presentations so it can retire them exactly once with the
display generation. It is not a second family map, provider owner, lifecycle
owner or clock. Per-instance ``enabled`` state and effective monitor route stay
distinct from family capability effectiveness, exactly as the neutral manager
and descriptor contracts require.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any, Optional, Protocol, runtime_checkable

from core.logging.logger import get_logger
from core.settings.default_contract import require_canonical_default
from rendering.widget_descriptors import widget_route_admits_screen

from .host import OrdinaryWidgetPresentationHost, OverlayWidgetGeometry

logger = get_logger(__name__)


def _enabled_flag(value: object, default: bool) -> bool:
    """Coerce a canonical ``enabled`` value without importing family privates."""

    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "on"}:
            return True
        if normalized in {"false", "0", "no", "off"}:
            return False
    if value is None:
        return default
    return bool(value)


def _enabled_from_candidates(
    widgets_config: Mapping[str, object],
    candidate_ids: Sequence[str],
) -> tuple[str, ...]:
    """Filter explicit candidate instance ids by canonical per-instance enabled.

    Missing instance state resolves only through the canonical Widget default
    for that id; adapter ordering is never allowed to imply product behavior.
    """

    enabled: list[str] = []
    for widget_id in candidate_ids:
        values = widgets_config.get(widget_id, {})
        if not isinstance(values, Mapping):
            values = {}
        default_enabled = bool(
            require_canonical_default(f"widgets.{widget_id}.enabled")
        )
        if _enabled_flag(values.get("enabled", default_enabled), default_enabled):
            enabled.append(widget_id)
    return tuple(enabled)




from .surface_material import with_surface_material  # noqa: E402  (style projection seam)
from .theme_projection import drawn_card_border_width_px, with_borderless  # noqa: E402  (theme and user borders)


def _attach_runtime_service(
    runtime_manager: Any,
    widget_id: str,
    model: Any,
    widgets_config: Mapping[str, object],
) -> bool:
    """Own and inject the neutral runtime service for a model, or fail closed.

    A widget id with no registered service spec needs no service and passes. A
    widget id that requires a service must receive one: a ``None`` result is a
    hard build/injection failure and the instance must not present on a
    retired presenter-owned or serviceless fallback.
    """

    if not runtime_manager.has_runtime_service(widget_id):
        return True
    service = runtime_manager.ensure_widget_service(widget_id, model, widgets_config)
    return service is not None


#: Component ids whose model has the live entries ``apply_config`` (and ``apply_style`` when the family has a style
#: record) and whose retained card takes ``set_card_style``. The five original families, plus the families every global
#: chrome, frame or shadow change reaches on a default profile (System Audio OSD, Feeds, System Stats, the two Pulses).
#: Steam news and Abandonment Issues currently admit only the coordinated theme commit below.
LIVE_APPLY_COMPONENTS = frozenset({
    "clocks", "media", "gmail", "reddit", "weather",
    "feeds", "system_stats", "achievement_pulse", "friend_pulse", "system_audio_osd",
})
THEME_APPLY_COMPONENTS = LIVE_APPLY_COMPONENTS | {"abandonment_issues", "steam_progress"}


#: The ONLY config fields a live apply may move for these components (the fields a global chrome, frame or shadow change
#: moves in their projection; every QML property reading one notifies). A change that would move any other field (a
#: source, capacity or refresh setting a runtime service consumed at bind) is refused before an owner is touched. A
#: component with no entry has no such limit (its family leaves are classified field by field).
LIVE_MOVABLE_FIELDS: dict[str, frozenset[str]] = {
    "feeds": frozenset({"border_color", "header_border_color"}),
    "system_stats": frozenset({"border_color", "header_border_color", "metric_border_color"}),
    "achievement_pulse": frozenset({"border_color", "header_border_color", "capsule_border_color", "semantic_palette"}),
    "friend_pulse": frozenset({"border_color", "header_border_color", "semantic_palette"}),
    "system_audio_osd": frozenset({"card_style"}),
}


#: Config fields a committed CUSTOM size payload writes into the model (the Clock's font size, ``clock_config_with_size_payload``).
#: A live apply keeps them as they are. The other four families keep their payload (content extent, child geometry) in
#: the model's own state, outside ``config``.
PAYLOAD_OWNED_FIELDS: dict[str, frozenset[str]] = {"clocks": frozenset({"font_size"})}


#: Config fields another owner moves (the Clock's display mode belongs to its mode switch): a live apply that would move
#: one is refused, whatever the classifier said.
OTHER_OWNERS_FIELDS: dict[str, frozenset[str]] = {"clocks": frozenset({"display_mode"})}


class LiveApplyUnavailable(RuntimeError):
    """A live appearance apply cannot present a family faithfully; the caller falls back to the full rebuild."""


@runtime_checkable
class BoundFamilyPresentation(Protocol):
    """Minimal structural contract the binder needs to hold and retire an item."""

    def retire(self) -> bool: ...


@runtime_checkable
class OrdinaryFamilyAdapter(Protocol):
    """One explicit presentation-neutral adapter per ordinary widget family.

    An adapter owns only the knowledge of how to enumerate a family's enabled
    instances and how to construct that family's existing ``Retained*Presentation``
    from already-resolved settings. It holds no runtime lifetime itself.

    ``presentation_model`` is the single model construction ``build`` uses. It
    is also the seam Settings Arrange measures preferred sizes through
    (``preferred_size_measurement``), so both read one size authority.
    """

    @property
    def family_id(self) -> str: ...

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]: ...

    def presentation_component(self, widget_id: str) -> str | None:
        """Registered QML component id presenting ``widget_id``, or None if foreign."""
        ...

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        """Build the family's detached presentation model (no service, no item)."""
        ...

    def presentation_card_style(self, model: Any) -> Any:
        """The ``OverlayCardStyle`` the family's retained card presents ``model`` with."""
        ...

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None,
    ) -> BoundFamilyPresentation | None: ...


class OrdinaryFamilyPresentationBinder:
    """Resolve + build + hold the admitted family presentations for one display."""

    def __init__(
        self,
        *,
        host: OrdinaryWidgetPresentationHost,
        runtime_manager: Any,
        geometry_resolver: Callable[[str], Optional[OverlayWidgetGeometry]],
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        screen_index: int,
        shadow_values: Mapping[str, object] | None = None,
        thread_manager: Any | None = None,
        runtime_generation: int | None = None,
        adapters: Sequence[OrdinaryFamilyAdapter] | None = None,
    ) -> None:
        self._host = host
        self._runtime_manager = runtime_manager
        self._geometry_resolver = geometry_resolver
        self._display_bounds = display_bounds
        self._display_identity = str(display_identity)
        self._screen_index = int(screen_index)
        self._shadow_values: dict[str, object] = dict(shadow_values or {})
        self._thread_manager = thread_manager
        self._runtime_generation = runtime_generation
        self._adapters: tuple[OrdinaryFamilyAdapter, ...] = (
            tuple(adapters)
            if adapters is not None
            else default_ordinary_family_adapters()
        )
        self._bound: list[BoundFamilyPresentation] = []
        self._bound_widget_ids: list[str] = []
        self._bound_once = False
        self._bound_config: Mapping[str, object] | None = None
        self._bound_shadow_values: dict[str, object] = dict(self._shadow_values)
        # What a targeted live apply presented to ITS instances (widgets snapshot, shadow values); every other bound
        # instance still shows ``_bound_config`` / ``_bound_shadow_values``, so its baseline must not advance with it.
        self._presented_inputs: dict[str, tuple[Mapping[str, object], dict[str, object]]] = {}
        # Immutable projected configs, captured before CUSTOM payload hydration. Re-projecting an old settings
        # snapshot after the active theme moved would already use the NEW theme and lose the presented baseline.
        self._presented_configs: dict[str, Any] = {}
        self._retired = False

    @property
    def is_retired(self) -> bool:
        return self._retired

    @property
    def bound_widget_ids(self) -> tuple[str, ...]:
        return tuple(self._bound_widget_ids)

    @property
    def live_count(self) -> int:
        return len(self._bound)

    def presentation_for_widget_id(
        self,
        widget_id: str,
    ) -> BoundFamilyPresentation | None:
        """Return the retained presentation already owned for ``widget_id``."""

        normalized = str(widget_id)
        for bound_id, presentation in zip(self._bound_widget_ids, self._bound):
            if bound_id == normalized:
                return presentation
        return None

    def transfer_presentation_to(self, widget_id: str, target: "OrdinaryFamilyPresentationBinder") -> None:
        """Move the same family and service retirement records after pixel transfer."""
        if self._retired or target._retired:
            raise RuntimeError("cannot transfer a retired family binder")
        if target.presentation_for_widget_id(widget_id) is not None:
            raise RuntimeError(f"target already owns family: {widget_id}")
        index = self._bound_widget_ids.index(widget_id)
        self._runtime_manager.transfer_widget_service_to(widget_id, target._runtime_manager)
        presentation = self._bound.pop(index)
        self._bound_widget_ids.pop(index)
        target._bound.append(presentation)
        target._bound_widget_ids.append(widget_id)
        target._presented_inputs[widget_id] = self._presented_inputs.pop(
            widget_id, (self._bound_config, self._bound_shadow_values))
        target._presented_configs[widget_id] = self._presented_configs.pop(widget_id)

    def retire_widget(self, widget_id: str) -> bool:
        """Retire one owned ordinary presentation and its neutral services.

        This is the mid-generation counterpart to ``retire_all``. It exists for
        retained CUSTOM disable commits: removing one ordinary card must not
        require destroying the display/runtime generation. Family-specific
        multi-service ownership stays in ``widget_runtime_services``.
        """

        if self._retired:
            raise RuntimeError("cannot retire a widget from a retired family binder")
        identity = str(widget_id or "").strip()
        if identity not in self._bound_widget_ids:
            return False
        index = self._bound_widget_ids.index(identity)
        presentation = self._bound.pop(index)
        self._bound_widget_ids.pop(index)
        # L3-a: what a live apply presented to this instance goes with it (a later admission records its own).
        self._presented_inputs.pop(identity, None)
        self._presented_configs.pop(identity, None)

        retired = False
        try:
            retired = bool(presentation.retire())
        finally:
            from rendering.widget_runtime_services import (
                get_runtime_service_ids_for_presentation,
            )

            for service_id in get_runtime_service_ids_for_presentation(identity):
                self._runtime_manager.retire_widget_service(service_id)
        if not retired:
            raise RuntimeError(
                f"retained family refused mid-generation retirement: {identity}"
            )
        return True

    def _adapter_for(self, widget_id: str) -> Any:
        return next((candidate for candidate in self._adapters
                     if candidate.presentation_component(widget_id) is not None), None)

    def admitted_widget_ids(self, widgets_config: Mapping[str, object] | None) -> tuple[str, ...]:
        """The instances a fresh ``bind`` of ``widgets_config`` admits here, in its build order (family effective,
        instance enabled, monitor route admits this display); the per-instance geometry and build outcome are not
        judged here."""

        config: Mapping[str, object] = widgets_config if isinstance(widgets_config, Mapping) else {}
        admitted: list[str] = []
        for adapter in self._adapters:
            if not self._runtime_manager.is_family_effective(config, adapter.family_id):
                continue
            admitted.extend(
                widget_id for widget_id in adapter.enabled_instance_ids(config)
                if widget_route_admits_screen(widget_id, config, self._screen_index,
                                              display_identity=self._display_identity))
        return tuple(admitted)

    def admit_live_widgets(
        self,
        widget_geometries: Sequence[tuple[str, OverlayWidgetGeometry]],
        widgets_config: Mapping[str, object] | None,
        shadow_values: Mapping[str, object],
    ) -> tuple[BoundFamilyPresentation, ...]:
        """Build and own all newly admitted cards before any activation, as a fresh bind does.

        A failed build or activation leaves every built presentation owned for
        the caller's runtime reconstruction; nothing is silently kept inactive.
        """
        retained = tuple(self._build_live_widget(widget_id, widgets_config, shadow_values, geometry)
                         for widget_id, geometry in widget_geometries)
        if self._thread_manager is not None:
            for (widget_id, _geometry), presentation in zip(widget_geometries, retained):
                activate = getattr(presentation, "activate", None)
                if callable(activate):
                    try:
                        activate(self._thread_manager)
                    except Exception as exc:
                        raise LiveApplyUnavailable(
                            f"{widget_id}: activation failed: {type(exc).__name__}: {exc}") from None
        return retained

    def _build_live_widget(
        self,
        widget_id: str,
        widgets_config: Mapping[str, object] | None,
        shadow_values: Mapping[str, object],
        geometry: OverlayWidgetGeometry,
    ) -> BoundFamilyPresentation:
        """Build and own one batch member without starting its provider or cadence.

        The same adapter ``build`` a bind runs (same snapshot, display context, shadow values, runtime manager and
        generation), held in the bind's build order. What it was built from is
        recorded as this instance's presented inputs, so a later live appearance apply compares with it. Raises
        ``LiveApplyUnavailable`` when a fresh bind would not admit it here, it is already bound, or the build refuses
        (the caller rebuilds; anything built is owned first, so the rebuild's ``retire_all`` covers it).
        """

        identity = str(widget_id or "").strip()
        if self._retired or not self._bound_once:
            raise LiveApplyUnavailable("the family binder is retired or has not bound this generation")
        if identity in self._bound_widget_ids:
            raise LiveApplyUnavailable(f"{identity}: already bound on this display")
        config: Mapping[str, object] = widgets_config if isinstance(widgets_config, Mapping) else {}
        adapter = self._adapter_for(identity)
        order = self.admitted_widget_ids(config)
        if adapter is None or identity not in order:
            raise LiveApplyUnavailable(f"{identity}: a fresh bind would not admit it on this display")
        shadows = dict(shadow_values)
        retained = adapter.build(
            widget_id=identity,
            widgets_config=config,
            host=self._host,
            geometry=geometry,
            display_bounds=self._display_bounds,
            display_identity=self._display_identity,
            shadow_values=shadows,
            runtime_manager=self._runtime_manager,
            runtime_generation=self._runtime_generation,
        )
        if retained is None:
            raise LiveApplyUnavailable(f"{identity}: its family refused the build")
        # The bind's build order over the same snapshot: before the first bound instance a fresh bind builds later.
        rank = {bound_id: position for position, bound_id in enumerate(order)}
        index = next((position for position, bound_id in enumerate(self._bound_widget_ids)
                      if rank.get(bound_id, len(order)) > rank[identity]), len(self._bound_widget_ids))
        self._bound.insert(index, retained)
        self._bound_widget_ids.insert(index, identity)
        self._presented_inputs[identity] = (config, shadows)
        self._presented_configs[identity] = retained.model.config
        return retained

    def apply_live_appearance(
        self,
        widgets_config: Mapping[str, object] | None,
        shadow_values: Mapping[str, object],
        widget_ids: Sequence[str] | None = None,
        *,
        theme_changed: bool = False,
    ) -> tuple[str, ...]:
        """Present the already-bound families with a NEW snapshot's appearance, through their owners' own entries.

        Not a second ``bind``: nothing is built, retired or re-admitted; a provider service is touched only through the
        model's own ``apply_config`` (L3-c: Media's provider), and a model that says its owner did not follow
        (``live_apply_divergence``) fails the apply. For each
        target (``widget_ids`` that are bound here, or every bound id when None) the binder compares its captured immutable
        presented config (``old``) with one a fresh bind of ``widgets_config`` would build (``new``). This baseline cannot
        re-read a changed global theme. The fields where ``old`` and ``new`` differ are the accepted appearance change; the target config
        is the LIVE config with exactly those fields replaced, so what a committed CUSTOM size payload wrote into the live
        model (``PAYLOAD_OWNED_FIELDS``) stays. A live field that differs from ``old`` for any other reason, or on a field
        the change also moves, is not accounted for and the apply is refused. The target is handed to the owners' existing
        entries in the order the presentation's own ``apply_config`` uses: the model's ``apply_config`` and ``apply_style``
        (none for the OSD, whose card style is part of its config), then the retained card's ``set_card_style``. Where
        ``LIVE_MOVABLE_FIELDS`` names a component, any other moved field is refused; a theme commit also admits exactly
        the fields that move when the same baseline settings are projected under the current theme. The presentation-level ``apply_config`` is NOT used: it projects the
        style itself and does not carry the surface material or the effective opacity base, so its result differs from a
        fresh bind's.

        Every target is projected and checked BEFORE the first owner is touched (``LiveApplyUnavailable``: a retired
        binder, a family with no such entry, a live config that cannot be accounted for, a missing retained card). One
        refusal comes AFTER owners were applied: a model whose ``live_apply_divergence`` names an owner that did not
        follow (L3-c audit: a retired Media owner that kept its provider). Targets before it, and that model's config, are
        then already moved, so the caller must not keep this generation: it takes the full rebuild. The only caller,
        ``settings_live_apply.apply_live_appearance``, turns the raise into a reason, and both of its callers rebuild on it
        (the close directly; the per-edit apply marks the session failed, so its close rebuilds).
        Returns the ids applied.
        """

        from dataclasses import fields, is_dataclass, replace

        if self._retired:
            raise LiveApplyUnavailable("the family binder is retired")
        config: Mapping[str, object] = widgets_config if isinstance(widgets_config, Mapping) else {}
        wanted = None if widget_ids is None else {str(item) for item in widget_ids}
        targets = [(identity, presentation) for identity, presentation
                   in zip(self._bound_widget_ids, self._bound) if wanted is None or identity in wanted]
        if targets and self._bound_config is None:
            raise LiveApplyUnavailable("the family binder has not bound a snapshot to compare with")

        def project(adapter: Any, identity: str, snapshot: Mapping[str, object], shadows: Mapping[str, object]):
            fresh = adapter.presentation_model(
                widget_id=identity, widgets_config=snapshot, shadow_values=shadows,
                display_identity=self._display_identity, runtime_generation=self._runtime_generation,
            )
            try:
                # The System Audio OSD has no style record: its card style is part of its config.
                return (fresh.config, getattr(fresh, "style", None), adapter.presentation_card_style(fresh),
                        getattr(fresh, "theme_projection", None))
            finally:
                self._dispose_projection(fresh)

        projected: list[tuple] = []
        for identity, presentation in targets:
            adapter = next((candidate for candidate in self._adapters
                            if candidate.presentation_component(identity) is not None), None)
            component = None if adapter is None else adapter.presentation_component(identity)
            model = getattr(presentation, "model", None)
            retained = self._host.presentation_for_model_identity(identity)
            admitted_components = THEME_APPLY_COMPONENTS if theme_changed else LIVE_APPLY_COMPONENTS
            if (component not in admitted_components or not callable(getattr(model, "apply_config", None))
                    or not callable(getattr(retained, "set_card_style", None))):
                raise LiveApplyUnavailable(f"{identity}: its family has no live apply entries")
            baseline_config, baseline_shadows = self._presented_inputs.get(
                identity, (self._bound_config, self._bound_shadow_values))
            old_config = self._presented_configs.get(identity)
            if old_config is None:
                raise LiveApplyUnavailable(f"{identity}: no immutable presented config baseline")
            new_config, new_style, card_style, theme_projection = project(adapter, identity, config, shadow_values)
            if new_style is not None and not callable(getattr(model, "apply_style", None)):
                raise LiveApplyUnavailable(f"{identity}: its family has no live style entry")
            live_config = model.config
            if not (is_dataclass(live_config) and type(live_config) is type(old_config) is type(new_config)):
                raise LiveApplyUnavailable(f"{identity}: its config cannot be compared field by field")
            owned = PAYLOAD_OWNED_FIELDS.get(component, frozenset())
            other_owners = OTHER_OWNERS_FIELDS.get(component, frozenset())
            movable = LIVE_MOVABLE_FIELDS.get(component)
            if theme_changed and movable is not None:
                # Only the fields the THEME moved with the exact SAME settings become additionally movable. A stored
                # content/geometry edit cannot gain admission merely by arriving beside a theme commit.
                themed_baseline = project(adapter, identity, baseline_config, baseline_shadows)[0]
                movable = movable | {field.name for field in fields(themed_baseline)
                                     if getattr(old_config, field.name) != getattr(themed_baseline, field.name)}
            moved: dict[str, object] = {}
            for field in fields(new_config):
                name = field.name
                old_value, new_value, live_value = (getattr(old_config, name), getattr(new_config, name),
                                                    getattr(live_config, name))
                if name in other_owners:
                    # Another owner (a mode toggle) moves this field in the live model AND writes it to the store, so the
                    # bound snapshot is stale by design. Accept while the live value already is the new snapshot's; the
                    # target keeps the live value either way. Refuse only when the store and the live model disagree.
                    if old_value != new_value and live_value != new_value:
                        raise LiveApplyUnavailable(f"{identity}: {name} is another owner's and the live model "
                                                   "does not hold the store's value")
                    continue
                if old_value != new_value:
                    if live_value != old_value:
                        raise LiveApplyUnavailable(f"{identity}: {name} moved in the live model and in the store")
                    if movable is not None and name not in movable:
                        raise LiveApplyUnavailable(f"{identity}: {name} cannot be moved live (only a bind takes it)")
                    moved[name] = new_value
                elif live_value != old_value and name not in owned:
                    raise LiveApplyUnavailable(f"{identity}: {name} differs from the bound snapshot for a reason the "
                                               "apply cannot account for")
            target_config = replace(live_config, **moved) if moved else live_config
            if theme_projection is not None and not callable(getattr(model, "apply_theme_projection", None)):
                raise LiveApplyUnavailable(f"{identity}: no theme projection notification entry")
            projected.append((identity, model, retained, target_config, new_style, card_style, new_config, theme_projection))
        for identity, model, retained, target_config, style, card_style, new_config, theme_projection in projected:
            model.apply_config(target_config)
            # L3-c audit S4: a model whose config moves a runtime owner (Media's provider) says when the owner did not
            # follow; the apply then fails, so the close takes the rebuild instead of keeping a model the owner disowns.
            divergence = getattr(model, "live_apply_divergence", None)
            why = divergence() if callable(divergence) else None
            if why:
                raise LiveApplyUnavailable(f"{identity}: {why}")
            if style is not None:
                model.apply_style(style)
            if theme_projection is not None:
                model.apply_theme_projection(theme_projection)
            retained.set_card_style(card_style)
            self._presented_configs[identity] = new_config
        # The baseline advances only for the instances this call presented: a targeted apply (``widget_ids``) leaves
        # every other bound instance compared with the snapshot it still shows. When every bound instance was presented,
        # the per-instance records collapse into the binder's own baseline.
        shadows_now = dict(shadow_values)
        self._shadow_values = shadows_now      # what a later build in this generation is given
        applied = {item[0] for item in projected}
        if applied >= set(self._bound_widget_ids):
            self._bound_config, self._bound_shadow_values = config, shadows_now
            self._presented_inputs.clear()
        else:
            for identity in applied:
                self._presented_inputs[identity] = (config, shadows_now)
        return tuple(item[0] for item in projected)

    @staticmethod
    def _dispose_projection(model: Any) -> None:
        """A detached projection model (never activated) is released at once."""

        for name in ("retire", "deleteLater"):
            fn = getattr(model, name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    logger.debug("[FAMILY_BINDER] A projection model refused %s", name, exc_info=True)

    def bind(self, widgets_config: Mapping[str, object] | None) -> tuple[str, ...]:
        """Build every admitted family instance once for this display generation.

        A family is admitted only while its capability is *effective* (activated
        and every required family activated); within an admitted family, only the
        per-instance ``enabled`` instances whose effective monitor route admits
        this destination are built. Returns the built widget ids in build order.
        """

        if self._retired:
            raise RuntimeError("cannot bind a retired family presentation binder")
        if self._bound_once:
            raise RuntimeError("family presentation binder already bound this generation")
        self._bound_once = True

        config: Mapping[str, object] = (
            widgets_config if isinstance(widgets_config, Mapping) else {}
        )
        self._bound_config = config
        self._bound_shadow_values = dict(self._shadow_values)
        # Two-phase display-family assembly. Phase 1 resolves/builds/owns every
        # admitted retained presentation in the stable adapter order WITHOUT
        # activating any of them. Phase 2 then activates each successfully built
        # presentation exactly once, in the same order.
        #
        # The previous single loop interleaved build with activation, so a built
        # family's provider/native/artwork work (submitted to I/O workers) could
        # begin while a *later* admitted family's QML component was still being
        # constructed on the GUI thread. That concurrency intermittently wedged
        # screen-1 replacement construction (H1: MainThread stuck deep in
        # QQmlComponent.createWithInitialProperties for a later family while an
        # I/O worker ran a decode for an already-activated earlier family).
        # Deferring all activation until construction has fully returned removes
        # that overlap without changing admission, ownership or retirement.
        for adapter in self._adapters:
            family_id = adapter.family_id
            if not self._runtime_manager.is_family_effective(config, family_id):
                continue
            for widget_id in adapter.enabled_instance_ids(config):
                if not widget_route_admits_screen(
                    widget_id,
                    config,
                    self._screen_index,
                    display_identity=self._display_identity,
                ):
                    logger.debug(
                        "[FAMILY_BINDER] Monitor route excludes %s from screen %d",
                        widget_id,
                        self._screen_index,
                    )
                    continue
                geometry = self._geometry_resolver(widget_id)
                if geometry is None:
                    logger.debug(
                        "[FAMILY_BINDER] No geometry for %s; skipping admission",
                        widget_id,
                    )
                    continue
                try:
                    retained = adapter.build(
                        widget_id=widget_id,
                        widgets_config=config,
                        host=self._host,
                        geometry=geometry,
                        display_bounds=self._display_bounds,
                        display_identity=self._display_identity,
                        shadow_values=self._shadow_values,
                        runtime_manager=self._runtime_manager,
                        runtime_generation=self._runtime_generation,
                    )
                except Exception:
                    logger.debug(
                        "[FAMILY_BINDER] Failed to build %s for family %s",
                        widget_id,
                        family_id,
                        exc_info=True,
                    )
                    continue
                if retained is None:
                    continue
                # Own the built presentation now so retire_all() covers it even if
                # its later activation fails; activation itself is deferred.
                self._bound.append(retained)
                self._bound_widget_ids.append(widget_id)
                self._presented_configs[widget_id] = retained.model.config

        # Phase 2 — activate every successfully built presentation exactly once,
        # in build order, only after all admitted construction has returned. A
        # failed activation is contained and never unbinds the presentation.
        if self._thread_manager is not None:
            for widget_id, retained in zip(self._bound_widget_ids, self._bound):
                activate = getattr(retained, "activate", None)
                if not callable(activate):
                    continue
                try:
                    activate(self._thread_manager)
                except Exception:
                    # A built retained family whose activation failed otherwise
                    # appears present but stays in loading/inactive state. Report
                    # this once at the activation edge, never on frame/render or
                    # provider cadence; teardown still owns the built family.
                    logger.warning(
                        "[FAMILY_BINDER] Failed to activate %s in generation %s",
                        widget_id, self._runtime_generation,
                        exc_info=True,
                    )
        return tuple(self._bound_widget_ids)

    def retire_all(self) -> None:
        """Retire every held presentation exactly once (terminal for this owner)."""

        if self._retired:
            return
        self._retired = True
        bound = self._bound
        self._bound = []
        self._bound_widget_ids = []
        self._presented_configs.clear()
        for retained in reversed(bound):
            try:
                retained.retire()
            except Exception:
                logger.debug(
                    "[FAMILY_BINDER] Failed to retire a bound family presentation",
                    exc_info=True,
                )


class ClockFamilyAdapter:
    """Adapter for the Clock family (clock/clock2/clock3)."""

    def __init__(
        self,
        *,
        on_mode_toggle: Callable[
            [str, str, str, OverlayWidgetGeometry, Mapping[str, object]], None
        ] | None = None,
        now_provider: Callable[..., Any] | None = None,
    ) -> None:
        # Product persistence stays outside the retained presentation. The
        # adapter only binds one already-existing semantic callback into the
        # presentation for this display/widget identity.
        self._on_mode_toggle = on_mode_toggle
        # None: the clock's own (the real time). Theme Studio's preview holds one time.
        self._now_provider = now_provider

    @property
    def family_id(self) -> str:
        return "clocks"

    INSTANCE_IDS = ("clock", "clock2", "clock3")

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "clocks" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .clock import (
            ClockPresentationConfig,
            ClockPresentationModel,
            ClockPresentationStyle,
        )

        config = ClockPresentationConfig.from_widgets_mapping(
            widget_id,
            widgets_config,
            display_signature=display_identity,
        )
        config = with_borderless(config, widgets_config)
        style = ClockPresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return ClockPresentationModel(config, style, now_provider=self._now_provider)

    def apply_committed_size_payload(self, model: Any, payload: Mapping[str, object]) -> None:
        """Present ``model`` as a committed CUSTOM payload does (its font size)."""

        from .clock import clock_config_with_size_payload

        model.apply_config(clock_config_with_size_payload(model.config, payload))

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .clock import RetainedClockPresentation

        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
            display_identity=display_identity,
        )
        mode_callback = None
        if self._on_mode_toggle is not None:
            mode_callback = (
                lambda target_mode, geometry, size_payload, wid=widget_id: (
                    self._on_mode_toggle(
                        wid,
                        presentation_ref().display_identity,
                        str(target_mode),
                        geometry,
                        size_payload,
                    )
                )
            )
        presentation = RetainedClockPresentation(
            host=host,
            model=model,
            geometry=geometry,
            display_bounds=display_bounds,
            display_identity=display_identity,
            on_mode_toggle=mode_callback,
        )
        from weakref import ref
        presentation_ref = ref(presentation)
        return presentation


class WeatherFamilyAdapter:
    """Adapter for the single-instance Weather family."""

    def __init__(
        self,
        *,
        on_settings_requested: Callable[[str], bool] | None = None,
    ) -> None:
        self._on_settings_requested = on_settings_requested

    @property
    def family_id(self) -> str:
        return "weather"

    INSTANCE_IDS = ("weather",)

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "weather" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .weather import (
            WeatherPresentationConfig,
            WeatherPresentationModel,
            WeatherPresentationStyle,
        )

        config = WeatherPresentationConfig.from_widgets_mapping(widgets_config)
        config = with_borderless(config, widgets_config)
        style = WeatherPresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return WeatherPresentationModel(config, style)

    def prepare_measurement(self, model: Any) -> None:
        """Weather's height follows its data: measure the state data brings."""

        model.present_measurement_sample()

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .weather import RetainedWeatherPresentation

        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
        )
        if not _attach_runtime_service(
            runtime_manager, widget_id, model, widgets_config
        ):
            return None
        return RetainedWeatherPresentation(
            host=host,
            model=model,
            geometry=geometry,
            on_settings_requested=self._on_settings_requested,
        )


class RedditFamilyAdapter:
    """Adapter for the Reddit family (reddit/reddit2)."""

    def __init__(
        self,
        *,
        on_open_requested: Callable[[str, str], bool] | None = None,
    ) -> None:
        self._on_open_requested = on_open_requested

    @property
    def family_id(self) -> str:
        return "reddit"

    INSTANCE_IDS = ("reddit", "reddit2")

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "reddit" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .reddit import (
            RedditPresentationConfig,
            RedditPresentationModel,
            RedditPresentationStyle,
        )

        config = RedditPresentationConfig.from_widgets_mapping(
            widgets_config, widget_id=widget_id
        )
        config = with_borderless(config, widgets_config)
        style = RedditPresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return RedditPresentationModel(config, style)

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .reddit import RetainedRedditPresentation

        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
        )
        if not _attach_runtime_service(
            runtime_manager, widget_id, model, widgets_config
        ):
            return None
        open_callback = None
        if self._on_open_requested is not None:
            open_callback = (
                lambda url, wid=widget_id: bool(
                    self._on_open_requested(wid, str(url))
                )
            )
        return RetainedRedditPresentation(
            host=host,
            model=model,
            geometry=geometry,
            on_open_requested=open_callback,
        )


class FeedFamilyAdapter:
    """Adapter for the bounded general Feeds family.

    Every CUSTOM slot and NEWS category runs through this one adapter and the
    same retained presentation; the shared Feed runtime owner deduplicates
    identical endpoints.
    """

    def __init__(
        self,
        *,
        on_open_requested: Callable[[str, str], bool] | None = None,
    ) -> None:
        self._on_open_requested = on_open_requested

    @property
    def family_id(self) -> str:
        return "feeds"

    def presentation_component(self, widget_id: str) -> str | None:
        from core.feeds.config import FEED_WIDGET_IDS

        return "feeds" if widget_id in FEED_WIDGET_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .feeds import (
            FeedPresentationConfig,
            FeedPresentationModel,
            FeedPresentationStyle,
        )

        config = FeedPresentationConfig.from_widgets_mapping(
            widgets_config, widget_id=widget_id
        )
        config = with_borderless(config, widgets_config)
        style = FeedPresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return FeedPresentationModel(
            config, style, runtime_generation=runtime_generation
        )

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        from core.feeds.config import FEED_WIDGET_IDS, feed_widget_config

        admitted: list[str] = []
        for widget_id in FEED_WIDGET_IDS:
            values = widgets_config.get(widget_id, {})
            if not isinstance(values, Mapping):
                values = {}
            config = feed_widget_config(widget_id, values)
            # An enabled but unconfigured card (no URL, no provider) does not
            # present a dead card and does not instantiate any Feed runtime owner.
            if config.enabled and config.configured:
                admitted.append(widget_id)
        return tuple(admitted)

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .feeds import RetainedFeedPresentation

        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
            runtime_generation=runtime_generation,
        )
        if not _attach_runtime_service(
            runtime_manager, widget_id, model, widgets_config
        ):
            return None
        open_callback = None
        if self._on_open_requested is not None:
            open_callback = (
                lambda url, wid=widget_id: bool(
                    self._on_open_requested(wid, str(url))
                )
            )
        return RetainedFeedPresentation(
            host=host,
            model=model,
            geometry=geometry,
            on_open_requested=open_callback,
        )


class GmailFamilyAdapter:
    """Adapter for the single-instance Gmail family."""

    def __init__(
        self,
        *,
        on_open_inbox_requested: Callable[[], bool] | None = None,
        on_browser_opened: Callable[[], object] | None = None,
        on_auth_requested: Callable[[], bool] | None = None,
    ) -> None:
        self._on_open_inbox_requested = on_open_inbox_requested
        self._on_browser_opened = on_browser_opened
        self._on_auth_requested = on_auth_requested

    @property
    def family_id(self) -> str:
        return "gmail"

    INSTANCE_IDS = ("gmail",)

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "gmail" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .gmail import (
            GmailPresentationConfig,
            GmailPresentationModel,
            GmailPresentationStyle,
        )

        config = GmailPresentationConfig.from_widgets_mapping(widgets_config)
        config = with_borderless(config, widgets_config)
        style = GmailPresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return GmailPresentationModel(
            config, style, runtime_generation=runtime_generation
        )

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .gmail import RetainedGmailPresentation

        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
            runtime_generation=runtime_generation,
        )
        if not _attach_runtime_service(
            runtime_manager, widget_id, model, widgets_config
        ):
            return None
        return RetainedGmailPresentation(
            host=host,
            model=model,
            geometry=geometry,
            on_open_inbox_requested=self._on_open_inbox_requested,
            on_browser_opened=self._on_browser_opened,
            on_auth_requested=self._on_auth_requested,
        )


class AchievementPulseFamilyAdapter:
    """Adapter for the Achievement Pulse card (Steam capability family)."""

    def __init__(
        self,
        *,
        on_steam_action_requested: Callable[[str, str, str], bool] | None = None,
    ) -> None:
        self._on_steam_action_requested = on_steam_action_requested

    @property
    def family_id(self) -> str:
        return "steam"

    INSTANCE_IDS = ("achievement_pulse",)

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "achievement_pulse" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .achievement_pulse import (
            AchievementPulsePresentationConfig,
            AchievementPulsePresentationModel,
            AchievementPulsePresentationStyle,
        )

        config = AchievementPulsePresentationConfig.from_widgets_mapping(
            widgets_config
        )
        config = with_borderless(config, widgets_config)
        style = AchievementPulsePresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return AchievementPulsePresentationModel(config, style)

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .achievement_pulse import RetainedAchievementPulsePresentation

        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
        )
        if not _attach_runtime_service(
            runtime_manager, widget_id, model, widgets_config
        ):
            return None
        action_callback = None
        if self._on_steam_action_requested is not None:
            action_callback = lambda kind, target, wid=widget_id: bool(
                self._on_steam_action_requested(wid, str(kind), str(target))
            )
        return RetainedAchievementPulsePresentation(
            host=host,
            model=model,
            geometry=geometry,
            on_steam_action_requested=action_callback,
        )


class GamesYouFollowFamilyAdapter:
    """One enabled Steam news card; its generation-shared source stays neutral."""

    def __init__(self, *, on_steam_action_requested: Callable[[str, str, str], bool] | None = None) -> None:
        self._on_steam_action_requested = on_steam_action_requested

    @property
    def family_id(self) -> str:
        return "steam"

    INSTANCE_IDS = ("steam_progress",)

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "steam_progress" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .games_you_follow import (
            FollowedPresentationConfig,
            GamesYouFollowPresentationModel,
            followed_visual_style,
        )

        return GamesYouFollowPresentationModel(
            FollowedPresentationConfig.from_widgets_mapping(widgets_config),
            runtime_generation=runtime_generation,
            visual_style=with_surface_material(
                followed_visual_style(widgets_config, shadow_values), widgets_config, widget_id),
            widgets=widgets_config,
        )

    def build(
        self, *, widget_id: str, widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost, geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry, display_identity: str,
        shadow_values: Mapping[str, object], runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .games_you_follow import RetainedGamesYouFollowPresentation

        model = self.presentation_model(
            widget_id=widget_id, widgets_config=widgets_config,
            shadow_values=shadow_values, runtime_generation=runtime_generation,
        )
        if not _attach_runtime_service(runtime_manager, widget_id, model, widgets_config):
            model.retire()
            return None
        try:
            return RetainedGamesYouFollowPresentation(
                host=host, model=model, geometry=geometry,
                card_style=self.presentation_card_style(model),
                on_steam_action_requested=(
                    (lambda kind, target, wid=widget_id: bool(
                        self._on_steam_action_requested(wid, kind, target)
                    )) if self._on_steam_action_requested is not None else None
                ),
            )
        except Exception:
            runtime_manager.retire_widget_service(widget_id)
            model.retire()
            raise


class AbandonmentIssuesFamilyAdapter:
    """Adapter for the Abandonment Issues card (Steam capability family)."""

    def __init__(
        self,
        *,
        on_steam_action_requested: Callable[[str, str, str], bool] | None = None,
    ) -> None:
        self._on_steam_action_requested = on_steam_action_requested

    @property
    def family_id(self) -> str:
        return "steam"

    INSTANCE_IDS = ("abandonment_issues",)

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "abandonment_issues" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .abandonment_issues import (
            AbandonmentIssuesPresentationConfig,
            AbandonmentIssuesPresentationModel,
            AbandonmentIssuesPresentationStyle,
        )

        config = AbandonmentIssuesPresentationConfig.from_widgets_mapping(
            widgets_config
        )
        config = with_borderless(config, widgets_config)
        style = AbandonmentIssuesPresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return AbandonmentIssuesPresentationModel(config, style)

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .abandonment_issues import RetainedAbandonmentIssuesPresentation

        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
        )
        if not _attach_runtime_service(
            runtime_manager, widget_id, model, widgets_config
        ):
            return None
        action_callback = None
        if self._on_steam_action_requested is not None:
            action_callback = lambda kind, target, wid=widget_id: bool(
                self._on_steam_action_requested(wid, str(kind), str(target))
            )
        return RetainedAbandonmentIssuesPresentation(
            host=host,
            model=model,
            geometry=geometry,
            on_steam_action_requested=action_callback,
        )


class FriendPulseFamilyAdapter:
    """Adapter for the normally available, shared-source Steam Friend Pulse card."""

    def __init__(
        self,
        *,
        on_steam_action_requested: Callable[[str, str, str], bool] | None = None,
    ) -> None:
        self._on_steam_action_requested = on_steam_action_requested

    @property
    def family_id(self) -> str:
        return "steam"

    INSTANCE_IDS = ("friend_pulse",)

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        shared = widgets_config.get("steam", {})
        if not isinstance(shared, Mapping):
            shared = {}
        default_enabled = bool(require_canonical_default("widgets.steam.enabled"))
        if not _enabled_flag(shared.get("enabled", default_enabled), default_enabled):
            return ()
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "friend_pulse" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .friend_pulse import (
            FriendPulsePresentationConfig,
            FriendPulsePresentationModel,
            FriendPulsePresentationStyle,
        )

        config = FriendPulsePresentationConfig.from_widgets_mapping(widgets_config)
        config = with_borderless(config, widgets_config)
        style = FriendPulsePresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return FriendPulsePresentationModel(
            config,
            style,
            runtime_generation=runtime_generation,
        )

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .friend_pulse import RetainedFriendPulsePresentation

        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
            runtime_generation=runtime_generation,
        )
        if not _attach_runtime_service(
            runtime_manager, widget_id, model, widgets_config
        ):
            return None
        action_callback = None
        if self._on_steam_action_requested is not None:
            action_callback = lambda kind, target, wid=widget_id: bool(
                self._on_steam_action_requested(wid, str(kind), str(target))
            )
        try:
            return RetainedFriendPulsePresentation(
                host=host,
                model=model,
                geometry=geometry,
                on_steam_action_requested=action_callback,
            )
        except Exception:
            runtime_manager.retire_widget_service(widget_id)
            raise


class SystemStatsFamilyAdapter:
    """Adapter for the normally available whole-system System Stats card."""

    @property
    def family_id(self) -> str:
        return "system_stats"

    INSTANCE_IDS = ("system_stats",)

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "system_stats" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .system_stats import (
            SystemStatsPresentationConfig,
            SystemStatsPresentationModel,
            SystemStatsPresentationStyle,
        )

        config = SystemStatsPresentationConfig.from_widgets_mapping(widgets_config)
        config = with_borderless(config, widgets_config)
        style = SystemStatsPresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return SystemStatsPresentationModel(
            config,
            style,
            runtime_generation=runtime_generation,
        )

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from .system_stats import RetainedSystemStatsPresentation

        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
            runtime_generation=runtime_generation,
        )
        if not _attach_runtime_service(
            runtime_manager, widget_id, model, widgets_config
        ):
            return None
        try:
            return RetainedSystemStatsPresentation(
                host=host,
                model=model,
                geometry=geometry,
            )
        except Exception:
            runtime_manager.retire_widget_service(widget_id)
            raise


class SystemAudioOSDFamilyAdapter:
    """Opt-in retained OSD consuming only the shared system-audio service."""

    @property
    def family_id(self) -> str:
        return "system_audio_osd"

    INSTANCE_IDS = ("system_audio_osd",)

    def enabled_instance_ids(self, widgets_config: Mapping[str, object]) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "system_audio_osd" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.config.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
    ) -> Any:
        from .system_audio_osd import SystemAudioOSDConfig, SystemAudioOSDPresentationModel

        return SystemAudioOSDPresentationModel(
            SystemAudioOSDConfig.from_widgets_mapping(widgets_config),
            runtime_generation=runtime_generation,
        )

    def build(self, *, widget_id: str, widgets_config: Mapping[str, object],
              host: OrdinaryWidgetPresentationHost, geometry: OverlayWidgetGeometry,
              display_bounds: OverlayWidgetGeometry, display_identity: str,
              shadow_values: Mapping[str, object], runtime_manager: Any,
              runtime_generation: int | None = None) -> BoundFamilyPresentation | None:
        from .system_audio_osd import RetainedSystemAudioOSDPresentation
        model = self.presentation_model(
            widget_id=widget_id, widgets_config=widgets_config,
            shadow_values=shadow_values, runtime_generation=runtime_generation,
        )
        if not _attach_runtime_service(runtime_manager, widget_id, model, widgets_config):
            model.retire()
            return None
        try:
            return RetainedSystemAudioOSDPresentation(
                host=host, model=model, geometry=geometry)
        except Exception:
            runtime_manager.retire_widget_service(widget_id)
            model.retire()
            raise


class MediaFamilyAdapter:
    """Adapter for the single-card Media family (media + volume + mute leases).

    The Media family presents one card (``media``) that consumes three neutral
    runtime services owned by the single manager: the transport/artwork lease
    (``media``), the volume lease (``spotify_volume``) and the system-mute lease
    (``mute_button``). The card fails closed if any required lease cannot build.
    """

    @property
    def family_id(self) -> str:
        return "media"

    INSTANCE_IDS = ("media",)

    def enabled_instance_ids(
        self, widgets_config: Mapping[str, object]
    ) -> tuple[str, ...]:
        return _enabled_from_candidates(widgets_config, self.INSTANCE_IDS)

    def presentation_component(self, widget_id: str) -> str | None:
        return "media" if widget_id in self.INSTANCE_IDS else None

    def presentation_card_style(self, model: Any) -> Any:
        return model.style.card_style

    def presentation_model(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        shadow_values: Mapping[str, object],
        display_identity: str | None = None,
        runtime_generation: int | None = None,
        artwork_provider: Any = None,
    ) -> Any:
        """Artwork only resolves pixels; a detached model may measure without one."""

        from .media import (
            MediaPresentationConfig,
            MediaPresentationModel,
            MediaPresentationStyle,
        )

        config = MediaPresentationConfig.from_widgets_mapping(widgets_config)
        config = with_borderless(config, widgets_config)
        style = MediaPresentationStyle.project(config, shadow_values, border_width=drawn_card_border_width_px(widgets_config, widget_id))
        style = with_surface_material(style, widgets_config, widget_id)
        return MediaPresentationModel(
            config,
            style,
            artwork_provider,
            runtime_generation=runtime_generation,
        )

    def build(
        self,
        *,
        widget_id: str,
        widgets_config: Mapping[str, object],
        host: OrdinaryWidgetPresentationHost,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        shadow_values: Mapping[str, object],
        runtime_manager: Any,
        runtime_generation: int | None = None,
    ) -> BoundFamilyPresentation | None:
        from core.media.media_native_trace import trace_media_native_stage
        from rendering.quick.media_artwork import MediaArtworkImageProvider

        from .media import RetainedMediaPresentation

        # H1 diagnostic: bracket the screen's Media-family construction so the
        # replacement-generation native termination has a precise last-stage
        # timeline (generation + thread) at every native boundary below.
        trace_media_native_stage(
            component="media_family",
            stage="model_construct_begin",
            generation=runtime_generation,
            screen=display_identity,
        )
        # Publish decoded artwork into the SAME provider the scene factory
        # registered on this host's QML engine, so an emitted
        # image://mediaartwork/<id> URL resolves against the instance that owns
        # the image. A private per-card provider (the prior bug) decoded real
        # artwork the engine's registered provider never saw, so the artwork box
        # stayed empty. Fail the card closed if the engine provider is absent
        # rather than silently building an unresolvable card.
        artwork_provider = host.registered_image_provider(
            MediaArtworkImageProvider.provider_id
        )
        if not isinstance(artwork_provider, MediaArtworkImageProvider):
            logger.debug(
                "[FAMILY_BINDER] Engine-registered Media artwork provider "
                "unavailable; failing Media card closed",
            )
            return None
        model = self.presentation_model(
            widget_id=widget_id,
            widgets_config=widgets_config,
            shadow_values=shadow_values,
            runtime_generation=runtime_generation,
            artwork_provider=artwork_provider,
        )
        trace_media_native_stage(
            component="media_family",
            stage="model_construct_complete",
            generation=runtime_generation,
            screen=display_identity,
        )
        # The one media card consumes three neutral leases, each injected into
        # the same model by its own service spec. All are required: a missing
        # lease fails the card closed rather than presenting a half-wired card.
        for lease_widget_id in ("media", "spotify_volume", "mute_button"):
            trace_media_native_stage(
                component=lease_widget_id,
                stage="lease_attach_begin",
                generation=runtime_generation,
                screen=display_identity,
            )
            attached = _attach_runtime_service(
                runtime_manager, lease_widget_id, model, widgets_config
            )
            trace_media_native_stage(
                component=lease_widget_id,
                stage="lease_attach_complete",
                generation=runtime_generation,
                screen=display_identity,
                detail="ok=%s" % attached,
            )
            if not attached:
                # Retire any leases already owned for this card before failing
                # closed, so a partial build never leaves an orphaned lease.
                for owned in ("media", "spotify_volume", "mute_button"):
                    runtime_manager.retire_widget_service(owned)
                return None
        trace_media_native_stage(
            component="media_family",
            stage="retained_item_construct_begin",
            generation=runtime_generation,
            screen=display_identity,
        )
        retained = RetainedMediaPresentation(
            host=host, model=model, geometry=geometry
        )
        trace_media_native_stage(
            component="media_family",
            stage="retained_item_construct_complete",
            generation=runtime_generation,
            screen=display_identity,
        )
        return retained


def default_ordinary_family_adapters(
    *,
    clock_mode_toggle: Callable[
        [str, str, str, OverlayWidgetGeometry, Mapping[str, object]], None
    ] | None = None,
    reddit_open_requested: Callable[[str, str], bool] | None = None,
    feed_open_requested: Callable[[str, str], bool] | None = None,
    steam_open_requested: Callable[[str, str, str], bool] | None = None,
    gmail_open_inbox_requested: Callable[[], bool] | None = None,
    gmail_browser_opened: Callable[[], object] | None = None,
    settings_target_requested: Callable[[str], bool] | None = None,
    clock_now: Callable[..., Any] | None = None,
) -> tuple[OrdinaryFamilyAdapter, ...]:
    """Return the explicit ordered ordinary-family adapters currently wired.

    Product semantic actions are injected only into the two families that need
    them. The adapters remain lifetime-neutral and hold no DisplayManager owner;
    production supplies weak callbacks. Order is deterministic build order and
    does not imply Z-order, which the host owns. ``clock_now``: the clocks' time
    source, None for the real time.
    """

    return (
        ClockFamilyAdapter(on_mode_toggle=clock_mode_toggle, now_provider=clock_now),
        WeatherFamilyAdapter(on_settings_requested=settings_target_requested),
        MediaFamilyAdapter(),
        RedditFamilyAdapter(on_open_requested=reddit_open_requested),
        FeedFamilyAdapter(on_open_requested=feed_open_requested),
        GmailFamilyAdapter(
            on_open_inbox_requested=gmail_open_inbox_requested,
            on_browser_opened=gmail_browser_opened,
            on_auth_requested=(
                (lambda: bool(settings_target_requested("gmail_authorization")))
                if settings_target_requested is not None else None
            ),
        ),
        GamesYouFollowFamilyAdapter(on_steam_action_requested=steam_open_requested),
        AchievementPulseFamilyAdapter(
            on_steam_action_requested=steam_open_requested
        ),
        AbandonmentIssuesFamilyAdapter(
            on_steam_action_requested=steam_open_requested
        ),
        FriendPulseFamilyAdapter(on_steam_action_requested=steam_open_requested),
        SystemStatsFamilyAdapter(),
        SystemAudioOSDFamilyAdapter(),
    )


__all__ = [
    "AbandonmentIssuesFamilyAdapter",
    "AchievementPulseFamilyAdapter",
    "BoundFamilyPresentation",
    "ClockFamilyAdapter",
    "FeedFamilyAdapter",
    "FriendPulseFamilyAdapter",
    "GamesYouFollowFamilyAdapter",
    "GmailFamilyAdapter",
    "MediaFamilyAdapter",
    "OrdinaryFamilyAdapter",
    "OrdinaryFamilyPresentationBinder",
    "RedditFamilyAdapter",
    "SystemStatsFamilyAdapter",
    "SystemAudioOSDFamilyAdapter",
    "WeatherFamilyAdapter",
    "default_ordinary_family_adapters",
]
