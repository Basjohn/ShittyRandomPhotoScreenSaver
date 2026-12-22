"""The one selected Appearance Theme: how it is stored, resolved, chosen, edited and followed.

Stored in the ``appearance`` settings root: ``selected_id`` names a document, ``custom`` holds the working copy a colour
edit makes (one whole document as JSON text, so an SRPSS from before this root carries it untouched:
``Docs/Architecture/Settings_Architecture.md``), ``favourites`` holds IDs, and ``conversion`` says where the older themes
went (``ui/appearance_conversion.py``). A choice or a favourite made in an older SRPSS keeps its older ID until the file
it names is here; ``custom`` then holds how the choice looks without it. Every route ends in one ``activate_appearance``: the saver's start and a Settings
open (:func:`activate_persisted_appearance`), a click or Guided Setup's preview (:func:`select_appearance`), a Card
Surface, Card Border or Header Fill edit (:func:`edit_widget_color`), a theme just saved
(:func:`choose_kept_appearance`), and whatever rewrote the store: Reset, Import,
Revert, Undo (:func:`rederive_active_appearance`).

A theme that cannot be drawn never replaces the stored choice: the compiled Default Dark is drawn, the reason is told,
and a file that comes back is found again.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from os import PathLike
from typing import Any

from core.logging.logger import get_logger
from core.settings.older_theme_input_compat import is_older_theme_id
from core.settings.stored_values import thaw
from ui.appearance_active import activate_appearance, get_active_appearance
from ui.appearance_catalog import (
    BUILTIN_APPEARANCE, CUSTOM_APPEARANCE_ID, AppearanceCatalog, appearance_folders, get_current_appearance_catalog,
    open_appearance_catalog, plain_name,
)
from ui.appearance_projection import project_appearance
from ui.appearance_theme import AppearanceTheme, appearance_from_json, appearance_to_text
from ui.settings_theme_spec import Rgba
from ui.widget_visual_roles import materialize_theme_owned_optional_colors

logger = get_logger(__name__)

APPEARANCE_ROOT = "appearance"
SELECTED_ID_KEY = "appearance.selected_id"
FAVOURITES_KEY = "appearance.favourites"


@dataclass(frozen=True, slots=True)
class AppearanceState:
    """The stored root, normalised: a value of the wrong kind reads as its canonical default."""

    selected_id: str
    custom: str
    favourites: tuple[str, ...]
    conversion: str


@dataclass(frozen=True, slots=True)
class AppearanceResolution:
    """What a stored choice draws. ``error`` says why it is only the fallback ("" when it is the choice itself)."""

    selected_id: str
    theme: AppearanceTheme
    error: str = ""


def read_appearance_state(settings) -> AppearanceState:
    from core.settings.default_contract import require_canonical_default

    default = require_canonical_default(APPEARANCE_ROOT)
    stored = settings.get(APPEARANCE_ROOT)
    values = {**default, **stored} if isinstance(stored, Mapping) else default
    selected, custom, favourites, conversion = (values.get(name) for name in default_leaves())
    return AppearanceState(
        selected_id=selected.strip() if isinstance(selected, str) else default["selected_id"],
        custom=custom if isinstance(custom, str) else default["custom"],
        favourites=tuple(value for value in favourites if isinstance(value, str) and value)
        if isinstance(favourites, (list, tuple)) else (),
        conversion=conversion if isinstance(conversion, str) else default["conversion"])


def default_leaves() -> tuple[str, ...]:
    return ("selected_id", "custom", "favourites", "conversion")


def custom_appearance(state: AppearanceState) -> AppearanceTheme | None:
    """The working copy, or None when there is none that can be read."""
    if not state.custom:
        return None
    try:
        return appearance_from_json(state.custom)
    except (TypeError, ValueError):
        return None


def resolve_appearance(settings, state: AppearanceState, catalog: AppearanceCatalog) -> AppearanceResolution:
    """The document ``state`` draws, without changing anything."""
    wanted = state.selected_id
    if wanted == CUSTOM_APPEARANCE_ID:
        found = custom_appearance(state)
        error = "" if found is not None else "Your edited theme cannot be read; Default Dark is shown instead."
    elif is_older_theme_id(wanted):
        from ui.appearance_older_themes import older_id_name

        found = custom_appearance(state)
        error = (f"Your earlier theme ({older_id_name(wanted)}) could not be found; this is how it looks without it. It is "
                 "used again when its file is back, unless you choose another.")
    elif wanted:
        entry = catalog.entry_by_id(wanted)
        found = entry.theme if entry is not None else None
        error = "" if found is not None else (f"The selected theme ({wanted}) is missing or cannot be read; "
                                              "Default Dark is shown until it is back.")
    else:                                                  # the older themes still wait to be converted
        from ui.appearance_conversion import conversion_outcome

        held = conversion_outcome(settings)
        found = getattr(held, "document", None)
        error = f"Your earlier themes could not be converted yet: {held or 'they were not read'}."
    return AppearanceResolution(wanted, found or BUILTIN_APPEARANCE, error)


def resolve_stored_appearance(settings) -> AppearanceResolution:
    return resolve_appearance(settings, read_appearance_state(settings), get_current_appearance_catalog())


def activate_persisted_appearance(settings, themes_directory: str | PathLike[str] | None = None) -> AppearanceCatalog:
    """Open the catalogue and make the stored choice active, once, before anything that reads a theme is built. The
    caller that built a window from it releases it with that window (``release_appearance_catalog``)."""
    from core.settings.surface_borders import project_settings_border_choice, settings_border_choice
    from core.settings.surface_opacity import project_settings_opacity_adjust, resolve_opacity_adjust

    # The user's own density and borders go on top of the theme's; both must be known before it is drawn.
    changed = project_settings_opacity_adjust(resolve_opacity_adjust(settings.get("widgets"), "settings"))
    changed = project_settings_border_choice(settings_border_choice(settings.get("ui"))) or changed
    state = read_appearance_state(settings)
    catalog = open_appearance_catalog(appearance_folders(settings, themes_directory), state.selected_id)
    resolution = resolve_appearance(settings, state, catalog)
    if resolution.error:
        logger.warning("[APPEARANCE] %s", resolution.error)
    activate_appearance(resolution.theme, force_refresh=changed)
    return catalog


def rederive_active_appearance(settings) -> None:
    """Make the active theme follow what is stored now: the edge Reset, Import, Revert and Undo end on. No rescan, no
    write, and nothing is drawn again when the stored choice is the active one."""
    from core.settings.surface_borders import settings_border_choice
    from ui.settings_theme_runtime import apply_settings_border_choice

    apply_settings_border_choice(settings_border_choice(settings.get("ui")))
    activate_appearance(resolve_stored_appearance(settings).theme)


def _activate_and_store(settings, theme: AppearanceTheme, key: str, value: Any) -> None:
    """Draw ``theme``, then store the choice with one write. A failure of either leaves both as they were."""
    previous, stored = get_active_appearance(), settings.get(key)
    activate_appearance(theme)
    try:
        settings.set(key, value)
    except Exception:
        activate_appearance(previous)
        if settings.get(key) != stored:
            settings.set(key, thaw(stored))
        raise


def select_appearance(settings, theme_id: str) -> AppearanceResolution:
    """Choose one document (or the working copy). ``ValueError``: it is not there, and nothing changed."""
    resolution = resolve_appearance(settings, replace(read_appearance_state(settings), selected_id=str(theme_id)),
                                    get_current_appearance_catalog())
    if resolution.error or not theme_id:
        raise ValueError(resolution.error or "no theme was named")
    _activate_and_store(settings, resolution.theme, SELECTED_ID_KEY, resolution.selected_id)
    return resolution


def choose_kept_appearance(settings, theme: AppearanceTheme, *, replaces: str = "") -> None:
    """Choose a document that was just saved, in one write of the root. Where it is the new version of ``replaces`` it
    takes that one's star, and a working copy it was made from is no longer kept."""
    state = read_appearance_state(settings)
    stars = dict.fromkeys(theme.theme_id if star == replaces else star for star in state.favourites)
    _activate_and_store(settings, theme, APPEARANCE_ROOT, {
        "selected_id": theme.theme_id, "custom": "" if replaces == CUSTOM_APPEARANCE_ID else state.custom,
        "favourites": list(stars), "conversion": state.conversion})


def edited_appearance(theme: AppearanceTheme, token: str, color: Rgba) -> AppearanceTheme:
    """The working copy ``theme`` becomes when one shared widget colour is edited. Making it freezes the optional
    colours the theme itself supplies, so a later edit of their parent does not move them."""
    if not isinstance(color, Rgba):
        raise TypeError("color must be an Rgba value")
    colors = dict(theme.widgets.colors)
    name = theme.name
    if theme.theme_id != CUSTOM_APPEARANCE_ID:
        colors = {**materialize_theme_owned_optional_colors(project_appearance(theme)[1]), **colors}
        name = f"{plain_name(name)} (edited)"
    return replace(theme, theme_id=CUSTOM_APPEARANCE_ID, name=name,
                   widgets=replace(theme.widgets, colors={**colors, token: color}))


def edit_widget_color(settings, token: str, color: Rgba) -> AppearanceTheme:
    """Edit one shared widget colour: the selected theme becomes the working copy, in one write of the root."""
    theme = edited_appearance(resolve_stored_appearance(settings).theme, token, color)
    state = read_appearance_state(settings)
    _activate_and_store(settings, theme, APPEARANCE_ROOT, {
        "selected_id": CUSTOM_APPEARANCE_ID, "custom": appearance_to_text(theme),
        "favourites": list(state.favourites), "conversion": state.conversion})
    return theme


def toggle_favourite(settings, theme_id: str) -> set[str]:
    favourites = set(read_appearance_state(settings).favourites) ^ {theme_id}
    settings.set(FAVOURITES_KEY, sorted(favourites))
    return favourites


__all__ = [
    "APPEARANCE_ROOT", "FAVOURITES_KEY", "SELECTED_ID_KEY", "AppearanceResolution", "AppearanceState",
    "activate_persisted_appearance", "choose_kept_appearance", "custom_appearance", "edit_widget_color", "edited_appearance",
    "read_appearance_state", "rederive_active_appearance", "resolve_appearance", "resolve_stored_appearance",
    "select_appearance", "toggle_favourite",
]
