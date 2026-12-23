"""What one display's scene draws from the active Widget Theme and the store beside its cards: the context menu, the
Visualizer card's frame, PAUSED, the overlay control glyphs, the halo and the widget glow.

One projection for every owner of a display unit: the running displays (``engine/display_manager.py``) and Theme
Studio's preview (``ui/studio/appearance/preview_display.py``), which draws the same scene from a draft. Each function
is re-callable: the scene and controller entries compare before they set.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _active_widget_theme() -> Any:
    from ui.widget_theme_active import get_active_widget_theme

    try:
        return get_active_widget_theme()
    except Exception:
        return None                              # each resolver then draws its defaults


def apply_card_chrome(scene: Any, widgets: Mapping[str, Any], shadow_values: Mapping[str, Any]) -> list[bool]:
    """The context menu's shadow, palette and surface material, the Visualizer's frame material and the layout slot
    preview's card. Returns each scene entry's answer (False: its admission is closed)."""
    # The retained context menu is a runtime-scene overlay, so its shadow follows the canonical widget Card shadow
    # contract for this generation. This is one owner-time projection, not a menu-open poll/settings read.
    from rendering.quick.context_menu import project_quick_context_menu_palette, project_quick_context_menu_shadow
    from rendering.quick.widgets.surface_material import resolve_border_surface_mode, resolve_global_surface_material
    from rendering.quick.widgets.theme_projection import drawn_opacity_adjust, theme_surface_mode
    from ui.widget_theme_active import get_active_widget_theme

    answers = [scene.apply_context_menu_shadow_style(project_quick_context_menu_shadow(shadow_values))]
    # Context Menu has no family swatches; consume the active Widget Theme directly once per display generation,
    # alongside the shadow snapshot.
    answers.append(scene.apply_context_menu_palette_style(project_quick_context_menu_palette()))
    # The Context Menu's surface material is the Widget Theme baseline (it has no per-family layer); Normal creates
    # nothing (Card_Surface_Materials.md).
    baseline_material = resolve_global_surface_material(widgets)
    opacity_adjust = drawn_opacity_adjust(widgets, "widget")
    answers.append(scene.apply_context_menu_surface_material(
        baseline_material, opacity_adjust, get_active_widget_theme().value("context.menu.guard")))
    # The Visualizer has independent frame chrome: share the ordinary widget border choice while leaving its foreground
    # pixels above the card face.
    answers.append(scene.apply_visualizer_surface_material(
        baseline_material, opacity_adjust,
        theme_surface_mode(resolve_border_surface_mode(widgets), "card.border.material"),
        drawn_opacity_adjust(widgets, "border_surface"),
    ))
    from rendering.quick.layout_slot_preview import resolve_layout_slot_look

    answers.append(scene.apply_layout_slot_look(resolve_layout_slot_look(widgets, shadow_values)))
    return [bool(answer) if isinstance(answer, bool) else True for answer in answers]


def apply_paused_look(scene: Any, settings: Any) -> bool:
    """The PAUSED indicator's look (Accessibility, PAUSE; the active Widget Theme's ``overlay.paused.*`` roles)."""
    from rendering.quick.paused_look import resolve_paused_look

    return bool(scene.set_paused_look(resolve_paused_look(settings.get, theme=_active_widget_theme())))


def apply_overlay_controls(scene: Any, window_role: Any) -> bool:
    """The overlay control glyphs (Pause_Controls_and_Hidden_Work decisions 6 and 7): the product's set (the display
    window policy's role), their tooltips and the active Widget Theme's ``overlay.control.glyph`` colour."""
    from rendering.quick.overlay_controls import CONTROL_TIPS, controls_for_role, resolve_overlay_controls_look

    return bool(scene.set_overlay_controls(controls_for_role(window_role), CONTROL_TIPS,
                                           resolve_overlay_controls_look(theme=_active_widget_theme())))


def apply_halo_and_glow(runtime: Any, settings: Any) -> list[bool]:
    """The interaction halo's shape and the widget glow of one display runtime, from the store."""
    from core.settings.models import InputSettings
    from ui.widget_glow_style import resolve_widget_glow_color

    options = InputSettings.from_settings(settings)
    answers = [runtime.auxiliary_controller.set_halo_shape(settings.get("input.halo_shape"))]
    answers.append(runtime.input_controller.configure_widget_glow(
        on_hover=options.widget_glow_on_hover,
        on_click=options.widget_glow_on_click,
        intensity=options.widget_glow_intensity / 100.0,
        distance=float(options.widget_glow_distance),
        color=resolve_widget_glow_color(options.widget_glow_color),
        jedi_mode=options.widget_glow_jedi_mode,
        always_show_glyphs=options.always_show_glyphs,
        show_3d_control_hints=options.show_3d_control_hints,
    ))
    return [bool(answer) if isinstance(answer, bool) else True for answer in answers]


__all__ = ["apply_card_chrome", "apply_halo_and_glow", "apply_overlay_controls", "apply_paused_look"]
