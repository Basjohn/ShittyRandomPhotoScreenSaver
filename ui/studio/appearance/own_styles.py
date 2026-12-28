"""Where the user's own Style Overrides stand over a theme's parts. Read once when the Studio opens; never written.

A theme says what everybody sees; an override says what one user sees instead, and is never part of a theme. The Studio's
preview therefore draws the theme alone, and the editor says where this user would not see it. The rules are the
product's (``rendering/quick/widgets/theme_projection.py``): an untouched setting (its default, or ``inherit``) leaves the
theme's value, a changed one replaces it, and a density offset adds. Qt-free.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Final

from core.settings.default_contract import CARD_BORDER_WIDTH_KEY, frozen_canonical_default
from core.settings.surface_borders import (
    BORDERLESS, THEME_BORDERS, is_decorative_border_role, settings_border_choice, widgets_border_choice,
)
from core.settings.surface_opacity import resolve_opacity_adjust
from core.settings.widget_family_catalog import get_widget_member_label
from core.settings.widget_settings import MEDIA, WIDGET_SETTINGS
from ui.studio.appearance.part_fields import summary, swatches
from ui.studio.appearance.parts import FOLLOWERS, PARENTS, PARTS

_COLOURS, _ROLES = "widgets.colors.", "widgets.roles."

#: A widget's own colours beside its card and its header: section → setting → the theme's role.
_WIDGET_COLOURS: Final[Mapping[str, Mapping[str, str]]] = {
    "media": {
        "spotify_volume_track_color": "media.volume.track", "spotify_volume_fill_color": "media.volume.fill",
        "spotify_volume_border_color": "media.volume.outline", "playback_progress_track_color": "media.progress.track",
        "playback_progress_fill_color": "media.progress.fill", "playback_progress_glow_color": "media.progress.glow",
        "playback_progress_shadow_color": "media.progress.shadow"},
    "gmail": {"separator_color": "gmail.separator", "boundary_separator_color": "gmail.boundary_separator"},
    "achievement_pulse": {"capsule_fill_color": "steam.metric.surface", "capsule_border_color": "steam.metric.border"},
    "abandonment_issues": {"accent_color": "abandonment_issues.accent"},
    "system_audio_osd": {"accent_color": "system_audio_osd.accent", "track_color": "system_audio_osd.track"},
}
#: The shared card's parts, which a widget overrides for its own card: role → (colour setting, opacity setting).
_CARD_COLOURS: Final = {"card.background": ("bg_color", "bg_opacity"), "card.border": ("border_color", "border_opacity"),
                        "card.text": ("color", "")}
_OPACITIES: Final = {"widget": "card.opacity", "border_surface": "card.border.opacity", "header_surface": "header.opacity",
                     "media_controls": "media.transport.opacity"}


@dataclass(frozen=True, slots=True)
class OwnStyle:
    """One override over one part."""

    text: str
    colours: tuple[str, ...] = ()
    widgets: tuple[str, ...] = ()           # the widgets it is for; none: wherever the part is drawn


def _rgba(value: Any) -> tuple[int, int, int, int] | None:
    if not isinstance(value, (list, tuple)) or len(value) not in (3, 4):
        return None
    return tuple(int(channel) for channel in (*value, 255)[:4])


def _sections(widgets: Mapping[str, Any]) -> Iterator[tuple[str, Mapping[str, Any], Mapping[str, Any]]]:
    """Each widget that has a style of its own: its values and its defaults. As their renderers do, Clocks 2 and 3 look
    like the first Clock whatever they store, and Reddit 2 takes what it does not say from Reddit 1."""
    for section, stored in widgets.items():
        defaults = frozen_canonical_default(f"widgets.{section}")
        if not isinstance(stored, Mapping) or not isinstance(defaults, Mapping) or "color" not in defaults \
                or section in ("shadows", "clock2", "clock3"):
            continue
        if section == "reddit2":
            base = frozen_canonical_default("widgets.reddit")
            stored, defaults = {**(widgets.get("reddit") or {}), **stored}, {**base, **defaults}
        elif spec := WIDGET_SETTINGS.get(section):
            stored = spec.read(widgets)
        yield section, stored, defaults


def _widget_styles(section: str, stored: Mapping[str, Any], defaults: Mapping[str, Any]) -> Iterator[tuple[str, Any]]:
    """(part, value) for every colour ``section`` says itself."""
    def differs(key: str) -> bool:
        return bool(key) and key in stored and key in defaults and stored[key] != defaults[key]

    for role, (colour, opacity) in _CARD_COLOURS.items():
        if differs(colour) or differs(opacity):
            rgba = _rgba(stored.get(colour, defaults.get(colour)))
            if rgba is not None:
                share = float(stored.get(opacity, defaults.get(opacity, 1.0))) if opacity else 1.0
                yield _COLOURS + role, [*rgba[:3], round(rgba[3] * share)]
    own = {f"header_{part}_color": f"{section}.header.{part}" for part in ("fill", "border", "text")}
    for key, role in (own | dict(_WIDGET_COLOURS.get(section, {}))).items():
        if differs(key) and (rgba := _rgba(stored[key])) is not None:
            yield _COLOURS + role, list(rgba)


def _general_styles(widgets: Mapping[str, Any]) -> Iterator[tuple[str, Any]]:
    """(part, value) for what Style Overrides says about every card."""
    from core.settings.surface_materials import INHERIT, THEME
    from rendering.quick.widgets.surface_material import (
        resolve_border_surface_mode, resolve_global_surface_material, resolve_header_surface_mode,
        resolve_media_controls_surface_mode,
    )

    general = widgets.get("global")
    general = general if isinstance(general, Mapping) else {}
    if str(general.get("surface_material") or THEME) != THEME:
        yield _ROLES + "card.material", resolve_global_surface_material(widgets)
    for role, mode in (("card.border.material", resolve_border_surface_mode), ("header.material", resolve_header_surface_mode),
                       ("media.transport.material", resolve_media_controls_surface_mode)):
        if (chosen := mode(widgets)) != INHERIT:
            yield _ROLES + role, chosen
    from core.settings.default_contract import resolve_card_border_width_px

    if (width := resolve_card_border_width_px(widgets)) != float(frozen_canonical_default(CARD_BORDER_WIDTH_KEY)):
        yield _ROLES + "card.border.width", width
    outline = MEDIA.value(widgets, "spotify_volume_border_width_px")
    if outline != frozen_canonical_default("widgets.media.spotify_volume_border_width_px"):
        yield _ROLES + "media.volume.outline.width", outline


def own_styles(widgets: Mapping[str, Any] | None, ui: Mapping[str, Any] | None) -> dict[str, tuple[OwnStyle, ...]]:
    """Every theme part something of the user's stands over, from the stored ``widgets`` and ``ui`` sections."""
    from core.settings.surface_materials import INHERIT, normalize_surface_material

    widgets = widgets if isinstance(widgets, Mapping) else {}
    found: dict[str, dict[tuple[str, tuple[str, ...]], list[str] | None]] = {}

    def say(key: str, text: str, colours: list[str], where: str | None) -> None:
        if key in PARTS:
            names = found.setdefault(key, {}).setdefault((text, tuple(colours)), [])
            if where is None:
                found[key][(text, tuple(colours))] = None
            elif names is not None and where not in names:
                names.append(where)

    def value(key: str, stored: Any, where: str | None = None) -> None:
        if key in PARTS:
            say(key, summary(PARTS[key], stored), swatches(PARTS[key], stored), where)

    def family(key: str, tell: Callable[[str], None]) -> None:
        tell(key)
        for follower in FOLLOWERS.get(key, ()):
            family(follower, tell)

    for key, stored in _general_styles(widgets):
        family(key, lambda part, stored=stored: value(part, stored))
    for section, stored, defaults in _sections(widgets):
        name = get_widget_member_label(section)
        for key, colour in _widget_styles(section, stored, defaults):
            shared = key.removeprefix(_COLOURS) in _CARD_COLOURS
            value(key, colour, name if shared else None)
            above = PARENTS.get(key)
            while above is not None:                    # what it would have inherited does not reach this widget either
                value(above, colour, name)
                above = PARENTS.get(above)
        material = normalize_surface_material(stored.get("surface_material"), allow_inherit=True)
        if material not in (None, INHERIT):
            value(_ROLES + "card.material", material, name)

    for target, role in _OPACITIES.items():
        if offset := resolve_opacity_adjust(widgets, target):
            say(_ROLES + role, f"{offset:+.0%} on Top", [], None)
    if offset := resolve_opacity_adjust(widgets, "settings"):
        say("settings.roles.window.opacity", f"{offset:+.0%} on Top", [], None)
    for choice, shown, hidden in (
            (settings_border_choice(ui), "settings.roles.border.shown",
             lambda key: key.startswith("settings.colors.") and is_decorative_border_role(key.removeprefix("settings.colors."))),
            (widgets_border_choice(widgets), "widgets.roles.border.shown",
             lambda key: key.startswith("widgets.") and ("border" in key or "outline" in key))):
        if choice == THEME_BORDERS:
            continue
        value(shown, choice != BORDERLESS)
        for key in PARTS if choice == BORDERLESS else ():
            if hidden(key) and key != shown:
                found.pop(key, None)
                say(key, "No Borders", [], None)
    return {key: tuple(OwnStyle(text, colours, tuple(names or ())) for (text, colours), names in said.items())
            for key, said in found.items()}


__all__ = ["OwnStyle", "own_styles"]
