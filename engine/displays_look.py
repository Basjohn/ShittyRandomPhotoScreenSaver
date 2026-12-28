"""What a ``DisplayManager``'s displays take from the stored settings beside their cards' own: at their start, and again
for each change that Settings, the menu or a layout load made (``engine.settings_live_apply`` says which and in what
order). Every setter compares before it does anything, so all of it can be asked again. GUI thread only."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import asdict
from typing import TYPE_CHECKING, Any
import weakref

from core.settings.default_contract import require_canonical_default

if TYPE_CHECKING:
    from rendering.quick.display_unit import QuickDisplayUnit


class DisplaysLook:
    """One manager's displays, as the settings want them."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)

    def take_snapshots(self) -> None:
        """The stored widgets and shadows as the cards read them, whole and new. Whoever reads them asks the manager each
        time: a change of the Visualizer or its view replaces its section in what is held, beside the store."""
        from core.settings.models import ShadowSettings

        manager = self._manager_ref()
        settings = manager.settings_manager
        if settings is None:
            raise RuntimeError("no Settings authority to project a new snapshot from")
        manager._widgets_config_snapshot = settings.get_widgets_map()
        manager._shadow_values_snapshot = asdict(ShadowSettings.from_settings(settings))

    def configure(self, unit: QuickDisplayUnit) -> None:
        """A display that is about to show for the first time."""
        if self._manager_ref().settings_manager is not None:
            self._apply_hud(unit)
            self._apply_chrome(unit)

    # Over the picture -------------------------------------------------------------------------------------------------
    def apply_hud(self) -> None:
        for unit in self._manager_ref()._live_quick_units():
            self._apply_hud(unit)

    def _apply_hud(self, unit: QuickDisplayUnit) -> None:
        """Dimming, pixel shift, the halo, the cards' glow, PAUSED, the glyphs over the picture and the line instead of one."""
        from rendering.quick.display_look import apply_halo_and_glow, apply_overlay_controls

        manager = self._manager_ref()
        settings = manager.settings_manager
        if settings is not None:
            self._apply_dimming(unit)
            unit.runtime.auxiliary_controller.configure_pixel_shift(
                settings.get_bool("accessibility.pixel_shift.enabled"), self._whole("accessibility.pixel_shift.rate"))
            apply_halo_and_glow(unit.runtime, settings)
        manager.paused_overlay.apply_look(unit)
        manager.picture_notice.apply(unit)
        scene = unit.runtime.scene_controller
        apply_overlay_controls(scene, manager._quick_window_policy().role)
        scene.set_overlay_controls_held(manager.pause.glyphs_refused)
        scene.set_hover_edit_held(manager.layout_edit.refused)

    def apply_dimming(self) -> None:
        for unit in self._manager_ref()._live_quick_units():
            self._apply_dimming(unit)

    def _apply_dimming(self, unit: QuickDisplayUnit) -> None:
        percent = max(10, min(90, self._whole("accessibility.dimming.opacity")))
        unit.runtime.auxiliary_controller.set_dimming(
            self._manager_ref().settings_manager.get_bool("accessibility.dimming.enabled"), percent / 100.0)

    def _whole(self, key: str) -> int:
        """A stored whole number, or the product's own for something else in its place."""
        settings = self._manager_ref().settings_manager
        try:
            return int(settings.get(key))
        except (TypeError, ValueError):
            return int(require_canonical_default(key, settings.get_application_name()))

    # Around the cards -------------------------------------------------------------------------------------------------
    def apply_chrome(self) -> None:
        """The menus' and the Visualizer's frame. Raises when a scene refuses."""
        from widgets.spotify_visualizer.visualizer_host_binding import resolve_visualizer_card_shadow_kwargs

        manager = self._manager_ref()
        for unit in manager._live_quick_units():
            if False in self._apply_chrome(unit):
                raise RuntimeError("a scene refused the card chrome (its admission is closed)")
        owner = manager.visualizer_admission.visualizer
        if owner is not None and not owner.is_retired:
            owner.apply_card_chrome(resolve_visualizer_card_shadow_kwargs(
                manager._widgets_config_snapshot, manager._shadow_values_snapshot))

    def _apply_chrome(self, unit: QuickDisplayUnit) -> list[bool]:
        from rendering.quick.display_look import apply_card_chrome

        manager = self._manager_ref()
        return apply_card_chrome(unit.runtime.scene_controller, manager._widgets_config_snapshot,
                                 manager._shadow_values_snapshot)

    def apply_typography(self) -> None:
        for unit in self._manager_ref()._live_quick_units():
            unit.runtime.scene_controller.apply_widget_theme_typography()

    def apply_stacking(self) -> None:
        manager = self._manager_ref()
        shared = manager._widgets_config_snapshot.get("global", {})
        stacks = bool(shared.get("stacking_enabled", require_canonical_default("widgets.global.stacking_enabled")))
        for unit in manager._live_quick_units():
            unit.presenter.set_stacking_enabled(stacks)

    def apply_to_cards(self, widget_ids: Collection[str] | None = None, *, theme_changed: bool = False) -> int:
        """The cards that are there take the snapshots, all of them or those named; how many did. Raises
        ``LiveApplyUnavailable`` (``family_binder``) for one that cannot without being built again."""
        manager = self._manager_ref()
        return sum(len(unit.presenter.apply_live_appearance(
            manager._widgets_config_snapshot, manager._shadow_values_snapshot, widget_ids, theme_changed=theme_changed))
            for unit in manager._live_quick_units())

    # Whether they can be used -----------------------------------------------------------------------------------------
    def is_interactive(self) -> bool:
        from core.product import effective_interaction_mode

        settings = self._manager_ref().settings_manager
        return effective_interaction_mode(settings is not None and settings.get_bool("input.interaction_mode"))

    def apply_interaction_mode(self) -> None:
        manager, interactive = self._manager_ref(), self.is_interactive()
        for unit in manager._live_quick_units():
            unit.runtime.input_controller.set_interaction_mode_enabled(interactive)
        manager.context_menus.refresh_all()


__all__ = ["DisplaysLook"]
