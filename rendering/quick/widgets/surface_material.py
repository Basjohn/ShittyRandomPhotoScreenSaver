"""Card surface material domain and resolution (Docs/Architecture/Card_Surface_Materials.md).

The baseline is the Widget Theme style value ``widgets.global.surface_material``; every
ordinary card and the Context Menu inherit it, and an explicit per-widget
``widgets.<id>.surface_material`` (anything but ``inherit``) beats it. The baseline's
default, ``theme``, follows the active Widget Theme's optional ``surface_material``
(Normal when the theme names none); an explicit material there overrides the theme.
Resolution happens once per style build, never per frame.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from PySide6.QtGui import QColor

NORMAL = "normal"
INHERIT = "inherit"
# The Style Overrides baseline's default: the active Widget Theme's material.
THEME = "theme"
# Canonical order: the Settings combo lists them so; Normal is the default.
SURFACE_MATERIALS: tuple[str, ...] = ("normal", "acrylic", "glass", "frosted", "mica", "smoked")
SURFACE_MATERIAL_LABELS: dict[str, str] = {
    "theme": "Theme",
    "normal": "Normal",
    "acrylic": "Acrylic",
    "glass": "Glass",
    "frosted": "Frosted",
    "mica": "Mica",
    "smoked": "Smoked",
}

# Continuous backdrop refresh spacing while a transition runs, per material (seconds of
# render-thread time between refreshes; frames in between reuse the last backdrop). Chosen
# by the measured worst-case staleness inside the cards (one full interval old, p99 of the
# 8-bit difference, six transitions incl. 3D, tools/surface_material_capture.py --cadence):
# at most ~12 levels. Glass (light blur) needs >=120 Hz, so it refreshes on every rendered
# frame (never stale); Acrylic/Frosted/Smoked hold <=12 at 60 Hz; Mica <=9 at 20 Hz.
# Docs/Architecture/Card_Surface_Materials.md section 6.
TRANSITION_REFRESH_INTERVAL_S: dict[str, float] = {
    "glass": 0.0,
    "acrylic": 1.0 / 60.0,
    "frosted": 1.0 / 60.0,
    "smoked": 1.0 / 60.0,
    "mica": 1.0 / 20.0,
}


def normalize_surface_material(value: object, *, allow_inherit: bool = False,
                               allow_theme: bool = False) -> str | None:
    """The canonical material id for ``value`` (case-insensitive), or None if unknown."""

    text = str(value or "").strip().lower()
    if allow_inherit and text == INHERIT:
        return INHERIT
    if allow_theme and text == THEME:
        return THEME
    return text if text in SURFACE_MATERIALS else None


def theme_surface_material(theme=None) -> str:
    """The material the (active) Widget Theme is designed for; Normal when it names none."""

    if theme is None:
        from ui.widget_theme_active import get_active_widget_theme

        theme = get_active_widget_theme()
    return normalize_surface_material(getattr(theme, "surface_material", None)) or NORMAL


def resolve_global_surface_material(widgets_config: Mapping[str, object] | None, theme=None) -> str:
    """The baseline material: an explicit choice, or (``theme``, the default, or absent) the
    active Widget Theme's material. An unknown stored value is Normal."""

    values = widgets_config.get("global", {}) if isinstance(widgets_config, Mapping) else {}
    if not isinstance(values, Mapping):
        return theme_surface_material(theme)
    stored = values.get("surface_material")
    if stored is None:
        return theme_surface_material(theme)
    choice = normalize_surface_material(stored, allow_theme=True)
    if choice == THEME:
        return theme_surface_material(theme)
    return choice or NORMAL


# Instances whose appearance (and so their Surface Material row) is their family's first card.
STYLE_SECTION: dict[str, str] = {"clock2": "clock", "clock3": "clock", "reddit2": "reddit"}


def resolve_surface_material(widgets_config: Mapping[str, object] | None, widget_id: str) -> str:
    """``widget_id``'s material: its section's explicit value, else the baseline."""

    if isinstance(widgets_config, Mapping):
        section = STYLE_SECTION.get(str(widget_id), str(widget_id))
        values = widgets_config.get(section, {})
        if isinstance(values, Mapping):
            own = normalize_surface_material(values.get("surface_material"), allow_inherit=True)
            if own is not None and own != INHERIT:
                return own
    return resolve_global_surface_material(widgets_config)


def resolve_border_surface_mode(widgets_config: Mapping[str, object] | None) -> str:
    """The single global border material. Inherit follows each card, not just the global baseline.

    Unknown values fail closed to the original flat/inherited appearance.
    """
    values = widgets_config.get("global", {}) if isinstance(widgets_config, Mapping) else {}
    if not isinstance(values, Mapping):
        return "inherit"
    value = str(values.get("border_surface_mode", "inherit") or "inherit").strip().lower()
    if value == "flat":  # compatibility with the older naming
        return "normal"
    return value if value in {"inherit", *SURFACE_MATERIALS} else "inherit"


def resolve_header_surface_mode(widgets_config: Mapping[str, object] | None) -> str:
    """Material for branded headers, independently of the card's flat/material fill."""
    values = widgets_config.get("global", {}) if isinstance(widgets_config, Mapping) else {}
    if not isinstance(values, Mapping):
        return "inherit"
    choice = str(values.get("header_surface_mode", "inherit")).strip().lower()
    if choice in {"normal", "glass", "acrylic", "frosted", "mica", "smoked"}:
        return choice
    return "inherit"


def resolve_media_controls_surface_mode(widgets_config: Mapping[str, object] | None) -> str:
    """Global transport-bar choice, with precedence over the legacy Media key."""
    values = widgets_config if isinstance(widgets_config, Mapping) else {}
    global_values = values.get("global", {})
    media_values = values.get("media", {})
    if isinstance(global_values, Mapping) and "media_controls_surface_mode" in global_values:
        raw = global_values["media_controls_surface_mode"]
    elif isinstance(media_values, Mapping):
        raw = media_values.get("controls_surface_material", "inherit")
    else:
        raw = "inherit"
    choice = str(raw or "inherit").strip().lower()
    if choice == "flat":
        return "normal"
    if choice in {"normal", "glass", "acrylic", "frosted", "mica", "smoked"}:
        return choice
    return "inherit"


def normalize_pulse_child_surface_mode(value: object) -> str:
    """One Achievement Pulse child surface choice: a material id, or ``inherit`` (follow the card)."""

    choice = str(value or INHERIT).strip().lower()
    if choice == "flat":
        return NORMAL
    return choice if choice in SURFACE_MATERIALS else INHERIT


def resolve_achievement_pulse_child_surface_modes(
    widgets_config: Mapping[str, object] | None,
) -> tuple[str, str]:
    """(ring, inner circle) surface modes of Achievement Pulse's progress circle.

    The ring and the circle's inside are their own surfaces, each with its own persisted choice
    (``progress_ring_surface_material`` / ``progress_circle_surface_material``); neither is a card
    setting. ``inherit`` follows the card's material, as before these keys existed.
    """

    values = widgets_config.get("achievement_pulse", {}) if isinstance(widgets_config, Mapping) else {}
    if not isinstance(values, Mapping):
        return INHERIT, INHERIT
    return (normalize_pulse_child_surface_mode(values.get("progress_ring_surface_material")),
            normalize_pulse_child_surface_mode(values.get("progress_circle_surface_material")))


def achievement_pulse_child_backdrop_demand(
    widgets_config: Mapping[str, object] | None,
) -> tuple[str, ...]:
    """Explicit child materials that need the shared backdrop even when the card is Normal."""

    values = widgets_config.get("achievement_pulse", {}) if isinstance(widgets_config, Mapping) else {}
    if not isinstance(values, Mapping) or values.get("progress_pulse") is False:
        return ()
    ring, circle = resolve_achievement_pulse_child_surface_modes(widgets_config)
    modes = [ring]
    if values.get("progress_circle_material") is not False:
        modes.append(circle)
    return tuple(mode for mode in modes if mode not in {INHERIT, NORMAL})


def transition_refresh_interval_s(materials) -> float:
    """The backdrop refresh spacing a set of present materials needs (the smallest)."""

    intervals = [TRANSITION_REFRESH_INTERVAL_S[m] for m in materials if m in TRANSITION_REFRESH_INTERVAL_S]
    return min(intervals) if intervals else TRANSITION_REFRESH_INTERVAL_S["acrylic"]


def surface_text_color() -> QColor:
    """The active Widget Theme's card text colour: the legibility layer's reference."""

    from ui.settings_theme_spec import Rgba
    from ui.widget_theme_active import get_active_widget_theme
    from ui.widget_visual_roles import resolve_widget_visual_color

    rgba = resolve_widget_visual_color(get_active_widget_theme(), "card.text",
                                       fallback=Rgba(255, 255, 255, 230)).color.as_tuple()
    return QColor(*rgba)


def with_surface_material(style, widgets_config: Mapping[str, object] | None, widget_id: str):
    """``style`` (a family presentation style with ``card_style``) carrying ``widget_id``'s material."""

    card_style = getattr(style, "card_style", None)
    if card_style is None:
        return style
    material = resolve_surface_material(widgets_config, widget_id)
    from core.settings.surface_opacity import adjusted_surface_density
    from ui.appearance_roles import card_role
    from ui.widget_theme_active import get_active_widget_theme

    from .theme_projection import drawn_opacity_adjust, theme_surface_mode

    adjustment = drawn_opacity_adjust(widgets_config, "widget")
    header_adjustment = drawn_opacity_adjust(widgets_config, "header_surface")
    controls_adjustment = drawn_opacity_adjust(widgets_config, "media_controls")
    border_adjustment = drawn_opacity_adjust(widgets_config, "border_surface")
    border_mode = resolve_border_surface_mode(widgets_config)
    header_mode = resolve_header_surface_mode(widgets_config)
    bar_mode = resolve_media_controls_surface_mode(widgets_config) if widget_id == "media" else "inherit"
    border_mode = theme_surface_mode(border_mode, "card.border.material")
    header_mode = theme_surface_mode(header_mode, "header.material")
    if widget_id == "media":
        bar_mode = theme_surface_mode(bar_mode, "media.transport.material")
    theme = get_active_widget_theme()
    guards = (theme.value(card_role(widget_id, "guard")), theme.value("header.guard"),
              theme.value("media.transport.guard"), theme.value("media.volume.guard"))
    child_demand = (achievement_pulse_child_backdrop_demand(widgets_config)
                    if widget_id == "achievement_pulse" else ())
    if (material == NORMAL and card_style.surface_material == NORMAL and adjustment == 0.0
            and child_demand == card_style.child_surface_modes
            and border_mode == card_style.border_surface_mode
            and border_adjustment == card_style.border_surface_opacity_adjust
            and header_mode == card_style.header_surface_mode
            and bar_mode == card_style.media_controls_surface_mode
            and header_adjustment == card_style.header_surface_opacity_adjust
            and controls_adjustment == card_style.media_controls_opacity_adjust
            and guards == (card_style.guard, card_style.header_guard, card_style.media_controls_guard,
                           card_style.media_volume_guard)):
        return style
    background = QColor(card_style.background_color)
    if material == NORMAL:
        background.setAlphaF(adjusted_surface_density(background.alphaF(), adjustment))
    updated = replace(card_style, surface_material=material,
                      border_surface_mode=border_mode,
                      border_surface_opacity_adjust=border_adjustment,
                      header_surface_mode=header_mode,
                      media_controls_surface_mode=bar_mode,
                      child_surface_modes=child_demand,
                      header_surface_opacity_adjust=header_adjustment,
                      media_controls_opacity_adjust=controls_adjustment,
                      guard=guards[0], header_guard=guards[1], media_controls_guard=guards[2],
                      media_volume_guard=guards[3],
                      surface_opacity_adjust=adjustment, background_color=background,
                      surface_text_color=surface_text_color() if material != NORMAL
                      else card_style.surface_text_color)
    return replace(style, card_style=updated)


__all__ = [
    "INHERIT", "NORMAL", "SURFACE_MATERIALS", "SURFACE_MATERIAL_LABELS", "THEME",
    "TRANSITION_REFRESH_INTERVAL_S", "normalize_surface_material",
    "achievement_pulse_child_backdrop_demand", "normalize_pulse_child_surface_mode",
    "resolve_achievement_pulse_child_surface_modes", "resolve_global_surface_material",
    "resolve_surface_material", "resolve_border_surface_mode", "resolve_header_surface_mode", "resolve_media_controls_surface_mode",
    "surface_text_color", "theme_surface_material",
    "transition_refresh_interval_s",
    "with_surface_material",
]
