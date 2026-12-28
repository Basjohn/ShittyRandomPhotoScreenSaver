"""One manager's changes of the Visualizer's mode and preset: which it admits, what it hands the Visualizer, and what it
stores once the new picture stands.

A request resolves its target from the Settings authority and hands it to the admitted Visualizer; nothing is stored
before that says the target is fully presented (``mode_completed``, ``preset_completed``). A refused request changes
nothing and says why in the log."""
from __future__ import annotations

import weakref
from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any

from core.logging.logger import get_logger
from core.settings.stored_values import freeze
from engine.edit_state import takeover_coordinator

logger = get_logger(__name__)


class VisualizerChange:
    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)

    def _admitted(self) -> tuple[Any, Any, Any] | None:
        """The manager, its live Visualizer and the settings."""
        manager = self._manager_ref()
        if manager is None:
            return None
        owner, settings = manager.visualizer_admission.visualizer, manager.settings_manager
        return None if owner is None or owner.is_retired or settings is None else (manager, owner, settings)

    # The mode ---------------------------------------------------------------------------------------------------------
    def request_mode(self, mode_id: str, *, completion_observer: Callable[[str], None] | None = None,
                     through_takeover: bool = True) -> bool:
        """Resolve and request one canonical activation on the admitted Visualizer.

        ``completion_observer``: an experiment's hook (the A/B/C driver), called after the mode is stored, never for a
        rejected or timed-out request. ``through_takeover``: False where the expanded view admitted this request itself
        (a cycle it resolved)."""
        admitted = self._admitted()
        if admitted is None:
            return False
        manager, owner, settings = admitted
        from core.settings.visualizer_mode_registry import (
            coerce_visualizer_mode_id,
            get_visualizer_layout_profile,
            is_mode_active,
            mode_unmet_reason,
            resolve_effective_enabled_modes,
        )
        from widgets.spotify_visualizer.technical_config import build_technical_cache

        target = str(mode_id or "").strip().lower()
        if coerce_visualizer_mode_id(target) != target or not is_mode_active(target):
            return False
        # The deepest gate: no request routes to a mode the user switched off, or switches it on again. A start with a
        # stored mode that is off takes another at its own resolver, with a line in the log; here it is refused.
        enabled_modes = resolve_effective_enabled_modes(settings.get("widgets.spotify_visualizer.mode_activation"))
        if target not in enabled_modes:
            logger.info("[VISUALIZER] Rejected runtime request for disabled mode=%s (enabled=%s)", target,
                        ",".join(enabled_modes))
            return False
        if reason := mode_unmet_reason(target):
            logger.info("[VISUALIZER] Rejected runtime request for mode=%s: %s", target, reason)
            return False
        if (get_visualizer_layout_profile(target) != get_visualizer_layout_profile(owner.controller.mode_id)
                and manager._quick_custom_layout_owner.is_direct):
            # Edit exchanges its drafts at the hidden activation edge, and its Save and Cancel span all modes. Moving the
            # card without Edit's chrome has the same session: it ends by its one Save before the profile changes.
            manager.visualizer_view.finish()
            if manager._quick_custom_layout_owner.is_active:
                return False
        # Resolved once per set of inputs by the Settings authority; without a stored section it resolves none.
        resolved = settings.resolve_visualizer_mode_activation(target)
        if resolved is None:
            return False
        activation, model = resolved
        technical_cache = build_technical_cache(None, model)

        def completed(completed_mode_id: str) -> None:
            self.mode_completed(completed_mode_id)
            if completion_observer is not None:
                try:
                    completion_observer(completed_mode_id)
                except Exception:
                    # It never owns the settings or a completed activation.
                    logger.exception("[SPOTIFY_VIS] Optional mode-completion observer failed")

        def forward() -> bool:
            return bool(owner.request_mode_change(
                target, settings_model=model, resolved_activation=activation, technical_cache=technical_cache,
                logical_kwargs=model.kwargs(), presentation_kwargs=presentation_values(settings, model, target),
                on_complete=completed))

        coordinator = takeover_coordinator(manager) if through_takeover else None
        if through_takeover and coordinator is None and manager.expanded_view.is_capable(target):
            coordinator = manager.expanded_view.make_coordinator()
            if coordinator is not None:
                coordinator.generation_ready()
        # An expanded view that cannot show the target collapses first and only then requests it (§D3).
        return forward() if coordinator is None else coordinator.mode_requested(target, forward)

    def cycle_mode(self) -> None:
        """A double click, or the menu: the next of the modes that are switched on."""
        manager = self._manager_ref()
        owner = None if manager is None else manager.visualizer_admission.visualizer
        if owner is None or owner.is_retired:
            return
        from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id, visualizer_mode_cycle_order

        current = owner.controller.mode_id
        activation = getattr(getattr(owner.controller, "settings_model", None), "mode_activation", None)
        coordinator = takeover_coordinator(manager)
        if coordinator is None:
            accepted = self.request_mode(next_visualizer_mode_id(current, activation))
        else:                                       # expanded: modes that cannot be expanded are skipped (7 Nov)
            accepted = coordinator.mode_cycle_requested(
                visualizer_mode_cycle_order(current, activation),
                lambda target: self.request_mode(target, through_takeover=False))
        if not accepted:
            # The hit stays the Visualizer's: a refused cycle never becomes the display's next image.
            logger.info("[SPOTIFY_VIS] Visualizer mode cycle refused current=%s takeover=%s", current,
                        coordinator is not None)

    def mode_completed(self, mode_id: str) -> None:
        """The target stands: it is stored, and everything that shows the mode is told."""
        manager = self._manager_ref()
        settings = None if manager is None else manager.settings_manager
        if settings is None:
            raise RuntimeError("visualizer mode completion has no Settings authority")
        snapshot, mode_id, owner = manager._widgets_config_snapshot, str(mode_id), manager.visualizer_admission.visualizer
        _claim_older_geometry(owner, settings, snapshot)
        settings.set("widgets.spotify_visualizer.mode", mode_id)
        settings.save()
        if owner is not None:                                   # claimed for good, now that it is stored
            owner._legacy_layout_profile = owner._legacy_layout_source_variant = None
        section = snapshot.get("spotify_visualizer")
        if isinstance(section, dict):
            section["mode"] = mode_id
        manager.context_menus.refresh_all()
        manager.visualizer_view.publish_admission()
        manager.visualizer_edit_frame.refresh()
        manager.visualizer_next_steps.prepare()
        logger.info("[SPOTIFY_VIS] Persisted Quick visualizer mode=%s", mode_id)
        self._tell_takeover()

    # The preset -------------------------------------------------------------------------------------------------------
    def select_preset(self, payload: str) -> bool:
        """The context menu's Select Preset. Refused: a pick for another mode than the running one (it changed under the
        open menu), the preset already chosen, and one this run cannot draw (the rows' own check, asked again now)."""
        from core.settings.visualizer_drawable import preset_unmet_reason
        from core.settings.visualizer_presets import get_active_preset_index
        from rendering.quick.context_menu import parse_preset_menu_payload

        picked, admitted = parse_preset_menu_payload(payload), self._admitted()
        if picked is None or admitted is None:
            return False
        (mode, index), (_manager, owner, settings) = picked, admitted
        if str(owner.controller.mode_id) != mode:
            logger.info("[VIS_PRESETS] Select Preset refused: mode=%s is not the running %s", mode,
                        owner.controller.mode_id)
            return False
        if get_active_preset_index(settings, mode) == index:
            return False
        if reason := preset_unmet_reason(mode, index):
            logger.info("[VIS_PRESETS] Select Preset refused: mode=%s preset=%d: %s", mode, index, reason)
            return False
        return self.request_preset(index=index)

    def request_preset(self, direction: int = 1, *, index: int | None = None) -> bool:
        """The running mode's preset ``direction`` steps on, or preset ``index`` where one is named."""
        admitted = self._admitted()
        if admitted is None:
            return False
        _manager, owner, settings = admitted
        from widgets.spotify_visualizer.technical_config import build_technical_cache

        mode = owner.controller.mode_id
        try:
            resolved = _resolve_preset(settings, mode, direction, index)
            if resolved is None:
                logger.warning("[VIS_PRESETS] Quick preset cycle rejected malformed settings roots")
                return False
            target, activation, model = resolved
            technical_cache = build_technical_cache(None, model)
        except (TypeError, ValueError):
            logger.warning("[VIS_PRESETS] Quick preset cycle resolution failed mode=%s", mode, exc_info=True)
            return False
        return bool(owner.request_preset_change(
            target.mode, settings_model=model, resolved_activation=activation, technical_cache=technical_cache,
            logical_kwargs=model.kwargs(), presentation_kwargs=presentation_values(settings, model, target.mode),
            on_complete=lambda completed_mode: self.preset_completed(completed_mode, expected_owner=owner, target=target)))

    def preset_completed(self, mode_id: str, *, expected_owner: Any, target: Any) -> None:
        """Stored only for the Visualizer that was asked, still in that mode, once the preset is fully visible."""
        manager = self._manager_ref()
        owner = None if manager is None else manager.visualizer_admission.visualizer
        if (owner is None or owner is not expected_owner or owner.is_retired
                or not str(mode_id) == str(owner.controller.mode_id) == str(target.mode)):
            logger.warning("[VIS_PRESETS] Dropped stale Quick preset completion mode=%s target=%s", mode_id,
                           getattr(target, "mode", None))
            return
        settings = manager.settings_manager
        if settings is None:
            raise RuntimeError("visualizer preset completion has no Settings authority")
        settings.replace_visualizer_runtime_preset_state(target.visualizer_config, target.custom_presets)
        # The hidden activation rebased the motion before its first picture: it does not start again at the authored pose.
        manager.visualizer_view.drop_unsaved()
        # The manager's own top level (it writes ``mode`` and the expanded intent into it) over the section's frozen
        # values (proposal 3): no copy of the section.
        manager._widgets_config_snapshot["spotify_visualizer"] = {
            key: freeze(value) for key, value in target.visualizer_config.items()}
        self.settled()
        logger.info("[VIS_PRESETS] Persisted Quick preset mode=%s source=%s target=%s custom_cache_changed=%s",
                    target.mode, target.source_index, target.target_index, target.custom_presets_changed)
        self._tell_takeover()

    # Both -------------------------------------------------------------------------------------------------------------
    def settled(self) -> None:
        """What every completed activation in the same mode does once its state is stored."""
        manager = self._manager_ref()
        manager.context_menus.refresh_all()
        manager.visualizer_edit_frame.refresh()
        manager.visualizer_next_steps.prepare()

    def _tell_takeover(self) -> None:
        """The expanded view stays and hears of the new activation; its preset's name shows again (M3b)."""
        manager = self._manager_ref()
        coordinator = takeover_coordinator(manager)
        if coordinator is not None:
            manager.expanded_overlays.announce_preset()
            coordinator.mode_activated()


def presentation_values(settings: Any, model: Any, mode_id: str) -> dict[str, Any]:
    """What an activation draws with: the model's values, the 3D Detail tier and each 3D quality feature the 3D Settings
    resolve for ``mode_id``. Renderers never read Settings themselves."""
    from core.settings.scene3d_quality import read_scene3d_section, resolve_visualizer_tier
    from core.settings.scene3d_quality_features import resolved_quality_features
    from rendering.quick.bootstrap import last_validated_gpu

    section = None if settings is None else read_scene3d_section(settings.get)
    prepare_upscalers_for(section)
    return {**model.kwargs(),
            "scene3d_detail": resolve_visualizer_tier(section, str(mode_id), gpu=last_validated_gpu()),
            **resolved_quality_features(section, str(mode_id))}


def _resolve_preset(settings: Any, mode: str, direction: int, index: int | None) -> tuple[Any, Any, Any] | None:
    """The target preset, its activation and its model. None: the stored roots are no mappings."""
    from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
    from core.settings.visualizer_runtime_preset_cycle import (
        resolve_next_visualizer_runtime_preset,
        resolve_visualizer_runtime_preset,
    )

    # What a worker prepared after the last activation is taken while the settings it came from are the stored ones.
    prepared = settings.take_prepared_visualizer_preset_step(mode, direction) if index is None else None
    if prepared is not None:
        return prepared.target, prepared.activation, prepared.model
    section, custom = settings.get("widgets.spotify_visualizer"), settings.get(VISUALIZER_CUSTOM_STORAGE_KEY, {})
    if not isinstance(section, Mapping) or not isinstance(custom, Mapping):
        return None
    # Normalised through the store's own preparation, which remembers the slices: the completion's write costs identity
    # checks.
    prepare = settings.prepare_visualizer_section_for_write
    target = (resolve_next_visualizer_runtime_preset(section, custom, mode=mode, direction=direction,
                                                     normalize_section=prepare) if index is None else
              resolve_visualizer_runtime_preset(section, custom, mode=mode, index=index, normalize_section=prepare))
    return target, *resolve_visualizer_mode_activation(target.visualizer_config, target.mode)


def _claim_older_geometry(owner: Any, settings: Any, snapshot: dict[str, Any]) -> None:
    """A place stored before each layout profile had its own goes to the profile that used it, once a mode change
    completes."""
    profile = getattr(owner, "_legacy_layout_profile", None)
    source = getattr(owner, "_legacy_layout_source_variant", None)
    custom_map = snapshot.get("custom_layout", {})
    displays = custom_map.get("displays", {}) if isinstance(custom_map, Mapping) else {}
    older = {variant for layouts in (displays.values() if isinstance(displays, Mapping) else ())
             if isinstance(layouts, Mapping) and isinstance(layouts.get("spotify_visualizer"), Mapping)
             for variant in ("default", "freeform_3d") if variant in layouts["spotify_visualizer"]}
    if profile is None and source is None and not older:
        return
    from core.settings.visualizer_mode_registry import (
        coerce_visualizer_mode_id,
        get_visualizer_geometry_kind,
        get_visualizer_layout_profile,
    )
    from rendering.custom_layout_commit import migrate_visualizer_legacy_geometry

    widgets = settings.get_widgets_map()
    section = widgets.get("spotify_visualizer", {})
    authored = coerce_visualizer_mode_id(str(section.get("mode", "spectrum") if isinstance(section, Mapping) else "spectrum"))
    if source is None:
        if "freeform_3d" in older and get_visualizer_geometry_kind(authored) == "freeform_3d":
            source = "freeform_3d"
        elif "default" in older:
            source = "default"
    if source is not None:
        migrate_visualizer_legacy_geometry(widgets, target_profile=profile or get_visualizer_layout_profile(authored),
                                           source_variant=source)
        settings.set_widgets_map(widgets, emit_change=False)
        snapshot["custom_layout"] = deepcopy(widgets["custom_layout"])


def prepare_upscalers_for(section: Any) -> None:
    """Each upscaler any mode's Render Method draws with starts on the core's devices (the Upscalers guide's P3, P4):
    at the first activation, or the first after an edit picks it, so a later switch to that mode finds it ready."""
    from core.settings.scene3d_quality_features import RENDER_METHOD_UPSCALERS, resolve_method_feature
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
    from rendering.quick.bootstrap import prepare_upscalers, report_upscalers

    report_upscalers()      # first: a start that failed since the last activation makes this one draw Native
    for method in {RENDER_METHOD_UPSCALERS[choice] for mode in VISUALIZER_MODE_IDS
                   if (choice := resolve_method_feature(section, mode, "render_method")) in RENDER_METHOD_UPSCALERS}:
        prepare_upscalers(method)


__all__ = ["VisualizerChange", "prepare_upscalers_for", "presentation_values"]
