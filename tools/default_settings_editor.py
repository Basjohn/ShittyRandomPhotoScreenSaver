"""Standalone GUI for editing canonical Normal and Dashboard default settings.

The tree is generated recursively from the canonical base literal, so new
settings appear automatically. Normal saves become the authoritative base;
only Dashboard differences remain in the compact profile overlay. After a save the
defaults authority check runs in a fresh Python process, so it validates the
sources just written; a failure restores them. Nothing else is generated.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from pprint import pformat
import subprocess
import sys
import time
from typing import Any, Callable, Iterable, Mapping

from PySide6.QtCore import QAbstractItemModel, QEvent, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFontComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStyledItemDelegate,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.product import PRODUCTS  # noqa: E402
from core.settings.defaults import (  # noqa: E402
    DASHBOARD_PROFILE,
    NORMAL_PROFILE,
    PRESERVE_ON_RESET,
    merge_default_overrides,
)
from core.settings.visualizer_settings_snapshot import (  # noqa: E402
    ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS,
    normalize_visualizer_section_mapping,
)
from tools.defaults_foundry_core import (  # noqa: E402
    NON_EDITABLE_PREFIXES,
    NON_IMPORTABLE_PREFIXES,
    atomic_write_many,
    filter_import_to_existing_schema,
    load_literal_assignment as _load_literal_assignment,
    path_is_under,
    validate_model_schema_unchanged,
    validate_no_absolute_machine_paths,
    validate_no_private_fields,
)
from rendering.transition_registry import iter_transition_descriptors  # noqa: E402
from ui.styled_popup import ColorSwatchButton  # noqa: E402
from tools.foundry_chrome import (  # noqa: E402
    FoundryAppearanceDialog,
    FoundryTitleBar,
    apply_native_backdrop,
    configure_frameless_window,
    resolve_tool_theme,
    save_tool_theme_id,
)
from tools.godzip_foundry_theme import render_foundry_stylesheet  # noqa: E402

DEFAULT_SETTINGS_PATH = REPO_ROOT / "core" / "settings" / "default_settings.py"
PROFILE_OVERRIDES_PATH = REPO_ROOT / "core" / "settings" / "default_profile_overrides.py"
DEFAULTS_CHECK_SCRIPT = REPO_ROOT / "tools" / "check_defaults_authority.py"
PROFILE_LABELS = {
    NORMAL_PROFILE: "Normal / Screensaver",
    DASHBOARD_PROFILE: "Dashboard",
}

PATH_ROLE = int(Qt.ItemDataRole.UserRole) + 1
VALUE_ROLE = int(Qt.ItemDataRole.UserRole) + 2
TYPE_ROLE = int(Qt.ItemDataRole.UserRole) + 3
TRANSITION_ROLE = int(Qt.ItemDataRole.UserRole) + 4
MODE_ROLE = int(Qt.ItemDataRole.UserRole) + 5
VIEW_ALL = "all"
VIEW_TRANSITIONS = "transitions"
VIEW_VISUALIZERS = "visualizers"
_VISUALIZER_PATH = ("widgets", "spotify_visualizer")
# Per-transition maps under ``transitions`` keyed by the transition's Settings name, with the
# label each gets in the By Transition view.
_TRANSITION_NAME_MAPS = (("activation", "Activated"), ("pool", "In Random Pool"), ("durations", "Duration (ms)"))
_MISSING = object()
_NO_DEFAULT = object()
_PROFILE_MODULE_HEADER = '''"""Profile-specific canonical default overrides.

This small data module is written by ``tools/default_settings_editor.py``.
Normal defaults live directly in ``default_settings.py``. Only Dashboard differences
apply on top for the ``Dashboard`` profile. Stable profile names keep
exports and runtime reset behavior on the same source.
"""
from __future__ import annotations


'''
_DEFAULT_SETTINGS_MODULE_HEADER = '''"""Canonical Normal-profile defaults.

This literal is the authoritative fresh-install and Reset to Defaults source.
It may be edited directly or through ``tools/default_settings_editor.py``.
Nothing is generated from it; every reader uses it directly.

A Visualizer mode's default preset is its first one, whichever stands there: swapping presets needs no edit here. A mode
with an entry in ``preset_references`` starts on the preset named there instead, wherever that one is moved.
"""
from __future__ import annotations


'''
_HIDDEN_BASE_KEYS = frozenset({"preset", "custom_preset_backup"})
_TRANSPORT_KEYS = frozenset({
    "application",
    "metadata",
    "profile",
    "settings_version",
    "snapshot_version",
    "version",
})
_PROFILE_LOCAL_IMPORT_PATHS = (
    "widgets.custom_layout",
    "widgets.layout_slots",
)

_TEXT_OPTIONS_BY_PATH: dict[tuple[str, ...], tuple[str, ...]] = {
    ("display", "mode"): ("fill", "fit", "shrink", "stretch", "center"),
    ("display", "render_backend_mode"): ("vulkan", "opengl"),
    ("display", "resample_filter"): ("smooth", "hamming", "lanczos"),
    ("input", "halo_shape"): (
        "circle",
        "ring",
        "crosshair",
        "diamond",
        "dot",
        "cursor_light",
        "cursor_dark",
    ),
    ("sources", "mode"): ("folders",),
    ("widgets", "achievement_pulse", "artwork_shape"): ("wide", "square", "portrait"),
    ("widgets", "achievement_pulse", "selection_mode"): (
        "most_recent",
        "recent_2",
        "recent_3",
        "recent_4",
        "recent_5",
        "custom",
    ),
    ("widgets", "gmail", "date_display_mode"): ("relative", "numeric", "words"),
    ("widgets", "steam", "privacy_mode"): ("Strict", "Balanced", "Rich"),
    ("widgets", "weather", "icon_alignment"): ("LEFT", "RIGHT"),
}
_TEXT_OPTIONS_BY_KEY: dict[str, tuple[str, ...]] = {
    "display_mode": ("digital", "analog"),
    "format": ("12h", "24h"),
}

def _declared_choices(path: tuple[str, ...]) -> tuple[str, ...]:
    """What the app itself declares a text setting may hold, read from the declaration Settings draws its control from,
    so a choice added there is offered here without an edit. Empty when that place declares none."""
    if path == ("widgets", "media", "provider"):
        from core.media.provider_registry import iter_media_providers

        return tuple(provider.provider_id for provider in iter_media_providers())
    if path == ("widgets", "reddit", "provider"):
        from core.reddit_post_provider import REDDIT_PROVIDER_IDS

        return REDDIT_PROVIDER_IDS
    if len(path) == 2 and path[0] == "scene3d":
        from core.settings import scene3d_quality as quality
        from core.settings.scene3d_quality_features import FEATURE_CHOICES, QUALITY_FEATURES

        key = path[1]
        if key == "detail":
            return quality.SCENE3D_GENERAL_CHOICES
        if key in ("transitions_detail", "visualizers_detail"):
            return quality.SCENE3D_FAMILY_CHOICES
        if key.endswith("_detail"):
            return quality.SCENE3D_ENTRY_CHOICES
        for feature in QUALITY_FEATURES.values():
            if key.endswith(f"_{feature.feature_id}"):
                return feature.choices or FEATURE_CHOICES
    if len(path) == 3 and path[0] == "transitions":
        from rendering.transition_settings import Choice, transition_settings

        spec = transition_settings(path[1])
        if spec is not None and path[2] == "direction" and spec.directions is not None:
            return spec.directions.choices
        for control in spec.all_controls if spec is not None else ():
            if isinstance(control, Choice) and control.field == path[2]:
                return control.choices
    if len(path) == 3 and path[:2] == ("widgets", "spotify_visualizer"):
        from core.settings.visualizer_mode_settings import Choice as ModeChoice, spec_control

        control = spec_control(path[2])
        if isinstance(control, ModeChoice) and all(isinstance(choice, str) for choice in control.choices):
            return tuple(control.choices)
    return ()


def text_options(path: tuple[str, ...]) -> tuple[str, ...]:
    """The values a text setting is chosen from; empty for free text."""
    return _TEXT_OPTIONS_BY_PATH.get(path) or _declared_choices(path) or _TEXT_OPTIONS_BY_KEY.get(path[-1], ())


def _preset_mode(path: Any) -> str | None:
    """The Visualizer mode whose default preset ``path`` holds."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_preset_key

    if not isinstance(path, tuple) or path[:-1] != _VISUALIZER_PATH:
        return None
    return next((mode for mode in VISUALIZER_MODE_IDS if get_preset_key(mode) == path[-1]), None)


def value_choices(path: Any) -> tuple[tuple[str, Any], ...]:
    """``(what is shown, what is stored)`` for a setting chosen from a list; empty when it is typed.

    A mode's Custom preset is not offered: a new profile has none."""
    if not isinstance(path, tuple):
        return ()
    mode = _preset_mode(path)
    if mode is not None:
        from core.settings.visualizer_preset_indices import get_custom_preset_index
        from core.settings.visualizer_presets import get_preset_names

        custom = get_custom_preset_index(mode)
        return tuple((name, slot) for slot, name in enumerate(get_preset_names(mode)) if slot != custom)
    if path == (*_VISUALIZER_PATH, "mode"):
        from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

        return tuple((one.display_name, one.mode_id) for one in iter_all_visualizer_mode_descriptors())
    return _theme_choices_for_path(path) or tuple((option, option) for option in text_options(path))


def shown_value(path: tuple[str, ...], value: Any) -> str:
    """A value as the list shows it: a preset or a mode by its name, everything else as it is stored."""
    if _preset_mode(path) is not None or path == (*_VISUALIZER_PATH, "mode"):
        return next((name for name, stored in value_choices(path) if stored == value), format_value(value))
    return format_value(value)


def visualizer_defaults_fault(model: Mapping[str, Any]) -> str:
    """Why a new profile could not start as these defaults say, or ""."""
    section = get_path(model, _VISUALIZER_PATH, {})
    states, first = section.get("mode_activation", {}), section.get("mode")
    if not any(states.values()):
        return "Every Visualizer mode is off. At least one has to be on."
    if not states.get(first):
        return (f"A new profile opens on {shown_value((*_VISUALIZER_PATH, 'mode'), first)}, which is off. "
                "Turn it on, or let another mode open first.")
    return ""


# Theme-selection defaults whose value is a portable theme id. The Foundry edits
# these through a discovered-theme dropdown (name shown, id stored) so the shipped
# default theme is chosen from the live catalogue instead of a hand-typed id.
_THEME_DEFAULT_PATH: tuple[str, ...] = ("appearance", "selected_id")
_THEME_CHOICES_CACHE: dict[tuple[str, ...], tuple[tuple[str, str], ...]] = {}


def _theme_choices_for_path(path: Any) -> tuple[tuple[str, str], ...] | None:
    """Return ``((display_name, theme_id), ...)`` for a theme-selection default.

    Every shipped Appearance Theme and the built-in Default Dark, from the catalogue the
    Settings window uses. Returns ``None`` for any other path. Cached for the session
    because the theme files do not change while the Foundry is open.
    """

    if not isinstance(path, tuple):
        return None
    cached = _THEME_CHOICES_CACHE.get(path)
    if cached is not None:
        return cached
    choices: tuple[tuple[str, str], ...] | None = None
    try:
        if path == _THEME_DEFAULT_PATH:
            from ui.appearance_catalog import AppearanceFolders, build_appearance_catalog
            from ui.settings_theme_paths import resolve_settings_themes_directory

            catalog = build_appearance_catalog(AppearanceFolders(resolve_settings_themes_directory()))
            choices = tuple((entry.name, entry.theme_id) for entry in catalog.entries)
    except Exception:
        choices = None
    if choices:
        _THEME_CHOICES_CACHE[path] = choices
    return choices

_SECTION_DESCRIPTIONS = {
    "accessibility": "accessibility and display-protection behavior",
    "appearance": "the theme of the Settings window and the widgets",
    "display": "image presentation and rendering behavior",
    "input": "interaction and pointer behavior",
    "dashboard": "Dashboard window behavior",
    "queue": "image queue behavior",
    "scene3d": "3D detail tiers for 3D transitions and Visualizers",
    "sources": "local and feed source selection",
    "timing": "screensaver timing and cadence",
    "transitions": "transition selection and rendering",
    "ui": "settings and application interface behavior",
    "widgets": "overlay widget presentation and placement",
    "workers": "background worker availability and capacity",
}


def _profile_payload(overrides: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """One entry for each product, so that a save never drops one."""
    return {product.name: deepcopy(dict(overrides.get(product.name, {}))) for product in PRODUCTS}


def load_default_settings_source(path: Path = DEFAULT_SETTINGS_PATH) -> dict[str, Any]:
    """Read canonical defaults without executing arbitrary source expressions."""
    return deepcopy(dict(_load_literal_assignment(path, "DEFAULT_SETTINGS")))


def editable_base_settings(source_settings: Mapping[str, Any]) -> dict[str, Any]:
    """Return the current-schema editable defaults view.

    Compatibility-only global payloads stay off-screen.  The visualizer is
    normalized through the same schema-v5 boundary used by runtime/default
    snapshots so Foundry cannot preserve retired visualizer leaves merely
    because they still exist in an old literal.
    """
    editable = deepcopy(dict(source_settings))
    for key in _HIDDEN_BASE_KEYS:
        editable.pop(key, None)
    widgets = editable.get("widgets")
    if isinstance(widgets, dict):
        visualizer = widgets.get("spotify_visualizer")
        if isinstance(visualizer, Mapping):
            widgets["spotify_visualizer"] = normalize_visualizer_section_mapping(
                visualizer,
                prefix="widgets.spotify_visualizer",
                apply_preset_overlay=False,
                resolve_preset_indices=False,
            )
            _place_named_presets(widgets["spotify_visualizer"])
    return editable


def _place_named_presets(section: dict[str, Any]) -> None:
    """Point each mode's number at the preset its stored name means today, wherever that one stands by now."""
    from core.settings.visualizer_mode_registry import get_preset_key
    from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY, resolve_preset_index_from_mapping

    for mode in section.get(PRESET_REFERENCES_KEY, {}):
        section[get_preset_key(mode)] = resolve_preset_index_from_mapping(mode, section)


def build_canonical_default_source(
    source_settings: Mapping[str, Any],
    normal_model: Mapping[str, Any],
) -> dict[str, Any]:
    """Replace editable base sections while retaining hidden compatibility payloads."""
    result = {
        key: deepcopy(value)
        for key, value in source_settings.items()
        if key in _HIDDEN_BASE_KEYS
    }
    result.update(deepcopy(dict(normal_model)))
    return result


def name_edited_default_presets(model: dict[str, Any]) -> None:
    """Name the preset of every default whose ``preset_<mode>`` number was changed here: the number says which preset is
    meant in today's catalogue, the stored name keeps it that one (``visualizer_preset_indices.preset_choice``). Number 0
    names none: it means the mode's first preset, whichever stands there."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_preset_key
    from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY, preset_choice

    section = model["widgets"]["spotify_visualizer"]
    for mode in VISUALIZER_MODE_IDS:
        slot = section[get_preset_key(mode)]
        named = section[PRESET_REFERENCES_KEY]
        if slot == named.get(mode, {}).get("slot", 0):
            continue
        section.update(preset_choice(section, mode, slot) if slot else
                       {PRESET_REFERENCES_KEY: {other: entry for other, entry in named.items() if other != mode}})


def render_default_settings_module(settings: Mapping[str, Any]) -> str:
    """Render deterministic importable Python for the authoritative base literal."""
    return (
        _DEFAULT_SETTINGS_MODULE_HEADER
        + "DEFAULT_SETTINGS = "
        + pformat(dict(settings), width=100, sort_dicts=True)
        + "\n"
    )


def render_profile_overrides_module(overrides: Mapping[str, Any]) -> str:
    """Render deterministic importable Python for the small profile overlay."""

    payload = _profile_payload(overrides)
    return (
        _PROFILE_MODULE_HEADER
        + "PROFILE_DEFAULT_OVERRIDES = "
        + pformat(payload, width=100, sort_dicts=True)
        + "\n"
    )


def load_profile_overrides(path: Path = PROFILE_OVERRIDES_PATH) -> dict[str, dict[str, Any]]:
    """Read only the literal override assignment without executing the module."""
    return _profile_payload(_load_literal_assignment(path, "PROFILE_DEFAULT_OVERRIDES"))


def deep_difference(base: Mapping[str, Any], target: Mapping[str, Any]) -> dict[str, Any]:
    """Return only target leaves that differ from the inherited mapping."""

    difference: dict[str, Any] = {}
    for key, value in target.items():
        inherited = base.get(key, _MISSING)
        if isinstance(inherited, Mapping) and isinstance(value, Mapping):
            nested = deep_difference(inherited, value)
            if nested:
                difference[key] = nested
        elif inherited is _MISSING or inherited != value:
            difference[key] = deepcopy(value)
    return difference


def build_profile_models(
    base: Mapping[str, Any],
    overrides: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    normal = merge_default_overrides(base, overrides.get(NORMAL_PROFILE, {}))
    dashboard = merge_default_overrides(normal, overrides.get(DASHBOARD_PROFILE, {}))
    return {NORMAL_PROFILE: normal, DASHBOARD_PROFILE: dashboard}


def build_profile_overrides(
    base: Mapping[str, Any],
    models: Mapping[str, Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    normal = dict(models[NORMAL_PROFILE])
    dashboard = dict(models[DASHBOARD_PROFILE])
    return {
        NORMAL_PROFILE: {},
        DASHBOARD_PROFILE: deep_difference(normal, dashboard),
    }


@dataclass(frozen=True)
class ImportedDefaults:
    settings: dict[str, Any]
    removed_secret_fields: int = 0
    skipped_paths: tuple[str, ...] = ()


def _looks_private_import_key(key: str) -> bool:
    lowered = str(key).strip().lower()
    return (
        lowered in {
            "api_key",
            "client_secret",
            "credential",
            "credentials",
            "password",
            "refresh_token",
            "access_token",
            "token",
        }
        or lowered.endswith(("_api_key", "_password", "_secret", "_token"))
        or "credential" in lowered
    )


def _strip_private_import_fields(
    mapping: Mapping[str, Any],
    prefix: tuple[str, ...] = (),
) -> tuple[dict[str, Any], int, list[str]]:
    cleaned: dict[str, Any] = {}
    removed = 0
    skipped: list[str] = []
    for raw_key, value in mapping.items():
        key = str(raw_key)
        path = (*prefix, key)
        dotted = ".".join(path)
        if _looks_private_import_key(key):
            removed += 1
            skipped.append(dotted)
            continue
        if isinstance(value, Mapping):
            child, child_removed, child_skipped = _strip_private_import_fields(value, path)
            cleaned[key] = child
            removed += child_removed
            skipped.extend(child_skipped)
            continue
        if (
            isinstance(value, str)
            and any(token in key.lower() for token in ("path", "file", "folder"))
            and Path(value).is_absolute()
        ):
            skipped.append(dotted)
            continue
        cleaned[key] = deepcopy(value)
    return cleaned, removed, skipped


def _remove_import_path(mapping: dict[str, Any], dotted_path: str) -> bool:
    parts = tuple(part for part in dotted_path.split(".") if part)
    if not parts:
        return False
    current: Any = mapping
    for part in parts[:-1]:
        if not isinstance(current, dict) or part not in current:
            return False
        current = current[part]
    if not isinstance(current, dict) or parts[-1] not in current:
        return False
    current.pop(parts[-1], None)
    return True


def _whole_profile(path: Path, payload: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The joined profile ``path`` is one owner file of, or ``None`` when it is no part of a stored profile."""
    from core.settings.owner_files import LAYOUT_VERSION, OWNERS, load_profile_files, owner_paths

    owner = payload.get("owner")
    if owner is None and not ("metadata" in payload and payload.get("version") == LAYOUT_VERSION):
        return None
    stem = path.stem.removesuffix(f".{owner}") if owner in OWNERS else path.stem
    main_path = path.with_name(stem + path.suffix)
    if path not in owner_paths(main_path).values():
        raise ValueError(f"{path.name} is one part of a profile, but its other files are not beside it.")
    loaded = load_profile_files(main_path, str(payload.get("profile", "")))
    if loaded.failures or loaded.snapshot is None:
        raise ValueError(f"{main_path.name}: the profile cannot be read whole ({', '.join(loaded.failures) or 'main'}).")
    return loaded.snapshot


def _settle_personal_choices(settings: dict[str, Any]) -> list[str]:
    """Turn choices that only mean something in the snapshot's own profile into ones a new profile can have.

    A Visualizer preset is stored by name and the number is only its place, so the number becomes the named preset's
    place today; a mode on its Custom preset, and a theme that is not shipped, stay as the defaults have them."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_preset_key
    from core.settings.visualizer_preset_indices import get_custom_preset_index, resolve_preset_index_from_mapping

    skipped: list[str] = []
    widgets = settings.get("widgets")
    section = widgets.get("spotify_visualizer") if isinstance(widgets, Mapping) else None
    if isinstance(section, Mapping):
        section = dict(section)
        for mode in VISUALIZER_MODE_IDS:
            key = get_preset_key(mode)
            if key not in section:
                continue
            slot = resolve_preset_index_from_mapping(mode, section)
            if slot == get_custom_preset_index(mode):
                del section[key]
                skipped.append(f"widgets.spotify_visualizer.{key} [the profile's own Custom preset]")
            else:
                section[key] = slot
        settings["widgets"] = {**widgets, "spotify_visualizer": section}
    appearance = settings.get("appearance")
    if isinstance(appearance, Mapping) and "selected_id" in appearance:
        shipped = {theme_id for _name, theme_id in _theme_choices_for_path(_THEME_DEFAULT_PATH) or ()}
        if appearance["selected_id"] not in shipped:
            settings["appearance"] = {key: value for key, value in appearance.items() if key != "selected_id"}
            skipped.append("appearance.selected_id [not a shipped theme]")
    return skipped


def load_importable_settings_snapshot(path: Path) -> ImportedDefaults:
    """Load an exported SST or a settings profile without importing private state.

    A profile is stored as several owner files; whichever of them is chosen, the whole profile is read, by the same
    reader the app starts with (it only reads). Older and hand-made one-file snapshots are read as they stand."""
    loaded = json.loads(Path(path).read_text(encoding="utf-8"))
    root: Any = loaded.get("snapshot", {}) if isinstance(loaded, Mapping) and "snapshot" in loaded else loaded
    if isinstance(loaded, Mapping):
        root = _whole_profile(Path(path), loaded) or root
    if not isinstance(root, Mapping):
        raise ValueError("The selected file does not contain a settings mapping")

    from core.settings.sst_io import normalize_sst_snapshot
    from core.steam.credentials import strip_secret_fields

    steam_cleaned, steam_removed = strip_secret_fields(root)
    private_cleaned, private_removed, skipped = _strip_private_import_fields(steam_cleaned)
    normalized = normalize_sst_snapshot(private_cleaned)
    for key in _TRANSPORT_KEYS | _HIDDEN_BASE_KEYS:
        normalized.pop(key, None)
    for dotted_path in PRESERVE_ON_RESET:
        if _remove_import_path(normalized, dotted_path):
            skipped.append(dotted_path)
    for dotted_path in _PROFILE_LOCAL_IMPORT_PATHS:
        if _remove_import_path(normalized, dotted_path):
            skipped.append(dotted_path)
    skipped.extend(_settle_personal_choices(normalized))
    return ImportedDefaults(
        settings=normalized,
        removed_secret_fields=steam_removed + private_removed,
        skipped_paths=tuple(sorted(set(skipped))),
    )


def iter_leaf_settings(
    mapping: Mapping[str, Any],
    prefix: tuple[str, ...] = (),
) -> Iterable[tuple[tuple[str, ...], Any]]:
    """Yield every editable leaf, treating an empty mapping as a value."""

    for key, value in mapping.items():
        path = (*prefix, str(key))
        if isinstance(value, Mapping) and value:
            yield from iter_leaf_settings(value, path)
        else:
            yield path, value


def get_path(mapping: Mapping[str, Any], path: tuple[str, ...], default: Any = _NO_DEFAULT) -> Any:
    current: Any = mapping
    for part in path:
        if not isinstance(current, Mapping) or part not in current:
            if default is _NO_DEFAULT:
                raise KeyError(".".join(path))
            return default
        current = current[part]
    return current


def set_path(mapping: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    current = mapping
    for part in path[:-1]:
        child = current.get(part)
        if not isinstance(child, dict):
            child = {}
            current[part] = child
        current = child
    current[path[-1]] = deepcopy(value)


def leaf_paths(mapping: Mapping[str, Any]) -> set[tuple[str, ...]]:
    return {path for path, _value in iter_leaf_settings(mapping)}


def merge_imported_profile(
    models: Mapping[str, Mapping[str, Any]],
    profile: str,
    imported: Mapping[str, Any],
    dashboard_explicit_paths: set[tuple[str, ...]],
) -> tuple[dict[str, dict[str, Any]], set[tuple[str, ...]]]:
    """Merge imported settings while preserving Dashboard's explicit inheritance breaks."""
    merged_models = {
        NORMAL_PROFILE: deepcopy(dict(models[NORMAL_PROFILE])),
        DASHBOARD_PROFILE: deepcopy(dict(models[DASHBOARD_PROFILE])),
    }
    explicit_paths = set(dashboard_explicit_paths)

    if profile == DASHBOARD_PROFILE:
        merged_models[DASHBOARD_PROFILE] = merge_default_overrides(
            merged_models[DASHBOARD_PROFILE],
            imported,
        )
        explicit_paths.update(leaf_paths(imported))
        return merged_models, explicit_paths

    old_dashboard = merged_models[DASHBOARD_PROFILE]
    explicit_values = {
        path: deepcopy(get_path(old_dashboard, path))
        for path in explicit_paths
        if get_path(old_dashboard, path, _MISSING) is not _MISSING
    }
    new_normal = merge_default_overrides(merged_models[NORMAL_PROFILE], imported)
    new_dashboard = deepcopy(new_normal)
    for path, value in explicit_values.items():
        set_path(new_dashboard, path, value)
    merged_models[NORMAL_PROFILE] = new_normal
    merged_models[DASHBOARD_PROFILE] = new_dashboard
    return merged_models, explicit_paths


def format_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)) or value is None:
        return json.dumps(value, ensure_ascii=True, separators=(", ", ": "))
    return str(value)


def value_type_name(value: Any) -> str:
    if value is None:
        return "null / JSON"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "decimal"
    if isinstance(value, str):
        return "text"
    if isinstance(value, list):
        return "list / JSON"
    if isinstance(value, dict):
        return "mapping / JSON"
    return type(value).__name__


def _pretty_name(raw: str) -> str:
    return raw.replace("_", " ").strip().title()


def _section_label(path: tuple[str, ...]) -> str:
    """A section's label: a transition's own section reads as its Settings name."""
    if len(path) == 2 and path[0] == "transitions":
        for descriptor in iter_transition_descriptors():
            if descriptor.settings_section == path[1]:
                return descriptor.setting_name
    return _pretty_name(path[-1])


def _valid_text_hint(path: tuple[str, ...]) -> str:
    key = path[-1]
    if key == "monitor":
        return "Valid text: ALL or a positive monitor number accepted by the corresponding Display control."
    if key == "position":
        return (
            "Valid text values: Top Left, Top Center, Top Right, Middle Left, Center, "
            "Middle Right, Bottom Left, Bottom Center, Bottom Right; Custom or Follow Media "
            "only when the corresponding Position control offers it."
        )
    options = text_options(path)
    if options:
        return "Valid text values: " + ", ".join(options) + "."

    if key == "font_family":
        return "Valid text: the exact family name of any font installed on the target system."
    if key == "timezone":
        return "Valid text: local, UTC, a fixed UTC offset, or an IANA timezone name."
    if key == "location":
        return "Valid text: a city, town, or place name accepted by the Weather location lookup."
    if key == "subreddit":
        return "Valid text: a subreddit name without the /r/ prefix, or All."
    if key == "filter_label":
        return "Valid text: an existing Gmail label such as INBOX."
    if key == "account_slot":
        return "Valid text: a non-negative account slot number, such as 0."
    if key == "max_workers":
        return "Valid text: auto, or a positive whole-number worker count."
    if any(token in key for token in ("path", "file", "folder", "directory")):
        return "Valid text: an empty value or a filesystem path appropriate to this setting."
    if key in {"tag", "custom_tag"}:
        return "Valid text: a provider-supported tag; custom_tag may also be empty."
    return (
        "Valid text: free text unless the corresponding main-app control presents choices; "
        "for a choice control, use its exact persisted value."
    )


def setting_tooltip(path: tuple[str, ...], value: Any, profile: str) -> str:
    """Generate a useful tooltip for every current and future setting leaf."""

    key = path[-1]
    label = _pretty_name(key)
    owner = _pretty_name(path[-2]) if len(path) > 1 else _pretty_name(path[0])
    section = _SECTION_DESCRIPTIONS.get(path[0], f"{_pretty_name(path[0])} behavior")
    if key == "enabled" or key.startswith("show_") or key.startswith("use_"):
        explanation = f"Controls whether {label.lower()} is enabled for {owner}."
    elif "opacity" in key:
        explanation = f"Sets the default transparency level for {owner}'s {label.lower()}."
    elif key.endswith("color") or "_color_" in key:
        explanation = f"Sets the default colour value used by {owner} for {label.lower()}."
    elif key in {"mode", "type", "shape", "position", "monitor", "direction", "alignment"} or key.endswith("_mode"):
        explanation = f"Selects the default {label.lower()} used by {owner}."
    elif any(token in key for token in ("duration", "interval", "refresh", "timeout", "rate")):
        explanation = f"Sets the default timing or cadence for {owner}'s {label.lower()}."
    elif any(token in key for token in ("width", "height", "size", "radius", "margin", "padding")):
        explanation = f"Sets the default geometry value for {owner}'s {label.lower()}."
    elif any(token in key for token in ("count", "limit", "maximum", "minimum", "max_", "min_")):
        explanation = f"Sets the default capacity or boundary for {owner}'s {label.lower()}."
    elif any(token in key for token in ("path", "folder", "file")):
        explanation = f"Sets the default path used by {owner} for {label.lower()}."
    else:
        explanation = f"Sets {label.lower()} for {owner} within {section}."
    profile_text = PROFILE_LABELS.get(profile, profile)
    text_hint = f"{_valid_text_hint(path)}\n\n" if isinstance(value, str) else ""
    return (
        f"{explanation}\n\n"
        f"Key: {'.'.join(path)}\n"
        f"Profile view: {profile_text}\n"
        f"Value type: {value_type_name(value)}\n\n"
        f"{text_hint}"
        "These defaults affect fresh profiles and Reset to Defaults. Runtime-enforced policy may still supersede a value."
    )


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp")
    try:
        temp_path.write_text(text, encoding="utf-8")
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def default_undo_path() -> Path:
    local_root = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return local_root / "SRPSS" / "DefaultSettingsEditor" / "most_recent_undo.json"


def _sources_digest(base_source: str, overrides_source: str) -> str:
    return hashlib.sha256("\0".join((base_source, overrides_source)).encode("utf-8")).hexdigest()


def undo_blocker(path: Path, base_source: str, overrides_source: str) -> str:
    """Why the recorded save cannot be undone, or "" when undoing it takes back that save and nothing else."""
    if read_undo_sources(path) is None:
        return "There is no save to undo."
    if json.loads(path.read_text(encoding="utf-8")).get("saved_sha256") != _sources_digest(base_source, overrides_source):
        return "The defaults were changed again after that save, outside this window; undoing it would lose that change."
    return ""


def write_undo_record(
    source_text: str,
    path: Path | None = None,
    *,
    base_source_text: str | None = None,
    saved_sources: tuple[str, str] | None = None,
) -> Path:
    """Keep the sources a save replaces. ``saved_sources`` is what that save writes (base, overrides): an undo is only
    offered while the files still hold exactly that."""
    undo_path = path or default_undo_path()
    payload = {
        "schema_version": 2 if base_source_text is not None else 1,
        "created_at": time.time(),
        "source_text": source_text,
    }
    if base_source_text is not None:
        payload["base_source_text"] = base_source_text
        payload["overrides_source_text"] = source_text
    if saved_sources is not None:
        payload["saved_sha256"] = _sources_digest(*saved_sources)
    atomic_write_text(undo_path, json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return undo_path


def read_undo_sources(path: Path | None = None) -> tuple[str | None, str] | None:
    undo_path = path or default_undo_path()
    if not undo_path.exists():
        return None
    try:
        payload = json.loads(undo_path.read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping):
            return None
        overrides_source = payload.get("overrides_source_text", payload.get("source_text"))
        base_source = payload.get("base_source_text")
        if not isinstance(overrides_source, str) or "PROFILE_DEFAULT_OVERRIDES" not in overrides_source:
            return None
        if base_source is not None and (
            not isinstance(base_source, str) or "DEFAULT_SETTINGS" not in base_source
        ):
            return None
        return base_source, overrides_source
    except Exception:
        return None


def read_undo_record(path: Path | None = None) -> str | None:
    """Backward-compatible access to the override half of the undo record."""
    sources = read_undo_sources(path)
    return sources[1] if sources is not None else None


def validate_saved_defaults() -> str:
    """Run the defaults authority check in a fresh interpreter.

    A fresh process imports the sources exactly as just written; the check
    covers second default authorities, revived derived copies and
    credential-shaped keys in every profile.
    """
    result = subprocess.run(
        [sys.executable, str(DEFAULTS_CHECK_SCRIPT)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    combined = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if result.returncode != 0:
        raise RuntimeError(combined or f"{DEFAULTS_CHECK_SCRIPT.name} exited with {result.returncode}")
    return combined


def _is_color_setting(path: tuple[str, ...] | None, value: Any) -> bool:
    return bool(
        path
        and "color" in path[-1].lower()
        and isinstance(value, (list, tuple))
        and len(value) in {3, 4}
        and all(isinstance(channel, (int, float)) for channel in value)
    )


def _color_from_value(value: Any) -> QColor:
    channels = [max(0, min(255, int(round(channel)))) for channel in value]
    if len(channels) == 3:
        channels.append(255)
    return QColor(*channels)


def _color_icon(value: Any) -> QIcon:
    pixmap = QPixmap(32, 20)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        tile = 4
        for y in range(2, 18, tile):
            for x in range(2, 30, tile):
                shade = 210 if ((x // tile) + (y // tile)) % 2 == 0 else 125
                painter.fillRect(x, y, tile, tile, QColor(shade, shade, shade))
        painter.fillRect(2, 2, 28, 16, _color_from_value(value))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 210), 1))
        painter.drawRoundedRect(1, 1, 30, 18, 4, 4)
    finally:
        painter.end()
    return QIcon(pixmap)


class DefaultsTree(QTreeWidget):
    """Restrict editing to the value column while retaining keyboard editing."""

    def edit(self, index: QModelIndex, trigger, event) -> bool:  # noqa: ANN001
        if index.column() != 1 or not index.data(PATH_ROLE):
            return False
        return super().edit(index, trigger, event)


class _FoundryColorSwatchButton(ColorSwatchButton):
    """Keep the delegate editor alive while its modal picker owns focus."""

    _picker_active = False

    def _open_picker(self) -> None:
        self._picker_active = True
        try:
            super()._open_picker()
        finally:
            self._picker_active = False


class DefaultValueDelegate(QStyledItemDelegate):
    validation_failed = Signal(str)

    def eventFilter(self, editor, event) -> bool:  # noqa: ANN001, N802
        if (
            isinstance(editor, _FoundryColorSwatchButton)
            and editor._picker_active
            and event.type() == QEvent.Type.FocusOut
        ):
            # QStyledItemDelegate normally destroys an editor on focus-out.
            # A modal picker temporarily takes focus before returning its value.
            return False
        return super().eventFilter(editor, event)

    # Editor signals reach bound methods, never lambdas closing over the delegate or the editor, so
    # neither is kept alive by its own connection.
    def _commit_sending_editor(self, *_args) -> None:
        editor = self.sender()
        if isinstance(editor, QWidget):
            self.commitData.emit(editor)

    def _commit_and_close_sending_editor(self, *_args) -> None:
        editor = self.sender()
        if isinstance(editor, QWidget):
            self.commitData.emit(editor)
            self.closeEditor.emit(editor)

    def createEditor(self, parent, option, index):  # noqa: ANN001, N802
        value = index.data(VALUE_ROLE)
        path = index.data(PATH_ROLE)
        if _is_color_setting(path, value):
            editor = _FoundryColorSwatchButton(
                _color_from_value(value),
                parent=parent,
                title=f"Choose {_pretty_name(path[-1])}",
                show_alpha=len(value) == 4,
            )
            editor.setMinimumHeight(30)
            editor.setMaximumHeight(34)
            editor.color_changed.connect(self._commit_sending_editor)
            return editor
        if isinstance(path, tuple) and path[-1].lower() == "font_family":
            editor = QFontComboBox(parent)
            editor.activated.connect(self._commit_and_close_sending_editor)
            return editor
        if isinstance(value, bool):
            editor = QComboBox(parent)
            editor.addItem("true", True)
            editor.addItem("false", False)
            return editor
        choices = value_choices(path) if isinstance(value, (str, int)) else ()
        if choices:
            editor = QComboBox(parent)
            if any(name != stored for name, stored in choices):
                editor.setMinimumWidth(280)
            for name, stored in choices:
                editor.addItem(name, stored)
            return editor
        if isinstance(value, int):
            editor = QSpinBox(parent)
            editor.setRange(-2_147_483_648, 2_147_483_647)
            return editor
        if isinstance(value, float):
            editor = QDoubleSpinBox(parent)
            editor.setRange(-1_000_000_000.0, 1_000_000_000.0)
            editor.setDecimals(6)
            editor.setSingleStep(0.1)
            return editor
        return QLineEdit(parent)

    def setEditorData(self, editor, index) -> None:  # noqa: ANN001, N802
        value = index.data(VALUE_ROLE)
        if isinstance(editor, ColorSwatchButton):
            editor.set_color(_color_from_value(value))
        elif isinstance(editor, QFontComboBox):
            editor.setCurrentFont(QFont(str(value)))
        elif isinstance(editor, QComboBox):
            if isinstance(value, bool):
                editor.setCurrentIndex(0 if bool(value) else 1)
            else:
                index = editor.findData(value)
                if index < 0:
                    # Shown as it is: opening a list never changes a value the list does not know.
                    editor.insertItem(0, str(value), value)
                    index = 0
                editor.setCurrentIndex(index)
        elif isinstance(editor, QSpinBox):
            editor.setValue(int(value))
        elif isinstance(editor, QDoubleSpinBox):
            editor.setValue(float(value))
        elif isinstance(editor, QLineEdit):
            editor.setText(format_value(value))
            editor.selectAll()

    def setModelData(self, editor, model: QAbstractItemModel, index: QModelIndex) -> None:  # noqa: ANN001, N802
        original = index.data(VALUE_ROLE)
        try:
            if isinstance(editor, ColorSwatchButton):
                color = editor.color()
                value = [color.red(), color.green(), color.blue()]
                if isinstance(original, (list, tuple)) and len(original) == 4:
                    value.append(color.alpha())
            elif isinstance(editor, QFontComboBox):
                value = editor.currentFont().family()
            elif isinstance(editor, QComboBox):
                value = type(original)(editor.currentData())
            elif isinstance(editor, QSpinBox):
                value = int(editor.value())
            elif isinstance(editor, QDoubleSpinBox):
                value = float(editor.value())
            elif isinstance(original, str):
                value = editor.text()
            else:
                value = json.loads(editor.text())
                if isinstance(original, list) and not isinstance(value, list):
                    raise ValueError("Expected a JSON list")
                if isinstance(original, dict) and not isinstance(value, dict):
                    raise ValueError("Expected a JSON object")
            model.setData(index, deepcopy(value), VALUE_ROLE)
            model.setData(index, format_value(value), Qt.ItemDataRole.EditRole)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            self.validation_failed.emit(f"Value was not changed: {exc}")


class DefaultSettingsEditor(QMainWindow):
    def __init__(
        self,
        *,
        base_path: Path = DEFAULT_SETTINGS_PATH,
        overrides_path: Path = PROFILE_OVERRIDES_PATH,
        undo_path: Path | None = None,
        validate: Callable[[], str] = validate_saved_defaults,
    ) -> None:
        super().__init__()
        self._base_path = Path(base_path)
        self._overrides_path = Path(overrides_path)
        self._undo_path = undo_path or default_undo_path()
        self._validate = validate
        self._source_settings: dict[str, Any] = {}
        self._loaded_sources: tuple[str, str] = ("", "")
        self._base: dict[str, Any] = {}
        self._overrides: dict[str, dict[str, Any]] = {}
        self._models: dict[str, dict[str, Any]] = {}
        self._initial_models: dict[str, dict[str, Any]] = {}
        self._dashboard_explicit_paths: set[tuple[str, ...]] = set()
        self._reload_sources_from_disk()
        self._profile = NORMAL_PROFILE
        self._view = VIEW_ALL
        self._building_tree = False
        self._leaf_items: dict[tuple[str, ...], QTreeWidgetItem] = {}

        self.setWindowTitle("SRPSS Defaults Foundry")
        configure_frameless_window(self)
        self._theme_resolution = resolve_tool_theme("defaults")
        self._appearance_dialog: FoundryAppearanceDialog | None = None
        icon_path = REPO_ROOT / "images" / "foundries" / "SRPSSDefaults.ico"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1220, 790)
        self.setMinimumSize(940, 620)
        self._build_ui()
        self._apply_tool_theme()
        self._reload_tree()
        self._update_undo_state()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        # The native backdrop needs the window's native handle, which exists once it is shown.
        apply_native_backdrop(self, self._theme_resolution)

    def closeEvent(self, event) -> None:  # noqa: N802
        """Unsaved edits are never dropped without a word; a save that did not go through keeps the window open."""
        edits = len(self._pending_edits())
        if edits:
            buttons = QMessageBox.StandardButton
            answer = QMessageBox.question(
                self, "Save These Defaults?",
                f"{edits} {'setting has' if edits == 1 else 'settings have'} been changed and not saved yet.",
                buttons.Save | buttons.Discard | buttons.Cancel, buttons.Save)
            if answer == buttons.Save:
                self._save_and_validate()
            if answer not in (buttons.Save, buttons.Discard) or (answer == buttons.Save and self._pending_edits()):
                event.ignore()
                return
        super().closeEvent(event)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("defaultsFoundryRoot")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        self.title_bar = FoundryTitleBar(
            "DEFAULTS FOUNDRY",
            self,
            settings_callback=self._open_appearance,
        )
        layout.addWidget(self.title_bar)
        subtitle = QLabel(
            "Edit every canonical fresh-install/reset value. Normal writes the authoritative base; Dashboard stores only its differences. Current user profiles are not modified."
        )
        subtitle.setObjectName("defaultsFoundrySubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        # A row layout joins the window before its widgets do: PySide hands a widget to Qt's
        # ownership only when its layout already has a parent widget. A widget added to a
        # parentless layout stays owned by Python while Qt also deletes it with the window,
        # and PySide's exit-time cleanup then destroys it a second time (an access violation).
        controls = QHBoxLayout()
        layout.addLayout(controls)
        controls.setSpacing(10)
        profile_label = QLabel("Build Profile")
        controls.addWidget(profile_label)
        self.profile_combo = QComboBox()
        for profile in (NORMAL_PROFILE, DASHBOARD_PROFILE):
            self.profile_combo.addItem(PROFILE_LABELS[profile], profile)
        self.profile_combo.setMinimumWidth(210)
        self.profile_combo.setToolTip(
            "Normal changes rewrite the canonical base. Dashboard changes are stored only when they differ from the resolved Normal value."
        )
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        controls.addWidget(self.profile_combo)
        self.view_buttons = QButtonGroup(self)
        self.view_buttons.setExclusive(True)
        for view, label, tip in (
            (VIEW_ALL, "All Settings", "Every default, laid out as it is stored."),
            (VIEW_TRANSITIONS, "By Transition",
             "One row per transition, named as in Settings, showing whether it is on, in the Random pool and "
             "its duration; open it for all of its own settings."),
            (VIEW_VISUALIZERS, "By Visualizer",
             "One row per Visualizer mode, named as in Settings, showing whether it is on, the preset it starts on and "
             "which one a new profile opens on; open it to change them and for all of its own settings."),
        ):
            button = QPushButton(label)
            button.setObjectName("cmdTabButton")
            button.setCheckable(True)
            button.setChecked(view == VIEW_ALL)
            button.setToolTip(tip)
            button.setProperty("view", view)
            self.view_buttons.addButton(button)
            controls.addWidget(button)
        self.view_buttons.buttonClicked.connect(self._on_view_changed)
        self.import_button = QPushButton("Import SST / JSON")
        self.import_button.setToolTip(
            "Merge a main-application SST or settings JSON snapshot into the selected Build Profile. "
            "Credentials, source lists, weather location, and machine-local absolute paths are excluded."
        )
        self.import_button.clicked.connect(self._import_snapshot)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search dotted keys, labels, values, or types...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._apply_filter)
        controls.addWidget(self.search_edit, stretch=1)
        self.changed_only_check = QCheckBox("Changed Only")
        self.changed_only_check.setToolTip(
            "Show only unsaved edits; in the Dashboard view, also every value Dashboard changes from Normal."
        )
        self.changed_only_check.toggled.connect(self._on_changed_only_toggled)
        controls.addWidget(self.changed_only_check)
        self.count_label = QLabel()
        controls.addWidget(self.count_label)

        self.tree = DefaultsTree()
        self.tree.setObjectName("defaultsFoundryTree")
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Setting", "Default Value", "Type", "Layer"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.SelectedClicked
        )
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        delegate = DefaultValueDelegate(self.tree)
        delegate.validation_failed.connect(self._set_status)
        self.tree.setItemDelegateForColumn(1, delegate)
        self.tree.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.tree, stretch=1)

        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.status_label = QLabel("Ready.")
        self.status_label.setObjectName("defaultsFoundryStatus")
        actions.addWidget(self.status_label, stretch=1)
        actions.addWidget(self.import_button)
        self.validate_button = QPushButton("Validate / Dry Run")
        self.validate_button.setToolTip(
            "Validate current edits (schema, privacy) and the checked-in defaults without writing files."
        )
        self.validate_button.clicked.connect(self._validate_dry_run)
        actions.addWidget(self.validate_button)
        self.discard_button = QPushButton("Discard Unsaved")
        self.discard_button.clicked.connect(self._discard_unsaved)
        actions.addWidget(self.discard_button)
        self.undo_button = QPushButton("Undo Most Recent Save")
        self.undo_button.clicked.connect(self._undo_and_validate)
        actions.addWidget(self.undo_button)
        self.save_button = QPushButton("Save Defaults")
        self.save_button.setObjectName("defaultsFoundryPrimary")
        self.save_button.clicked.connect(self._save_and_validate)
        actions.addWidget(self.save_button)

        # Tool appearance is applied by _apply_tool_theme(); product Settings
        # theme state is deliberately not read or mutated here.


    def _apply_tool_theme(self) -> None:
        self.setStyleSheet(render_foundry_stylesheet(self._theme_resolution.theme))

    def _set_tool_theme(self, theme_id: str) -> None:
        from tools.godzip_foundry_theme import resolve_foundry_theme

        self._theme_resolution = resolve_foundry_theme(theme_id)
        save_tool_theme_id("defaults", self._theme_resolution.theme_id)
        self._apply_tool_theme()
        apply_native_backdrop(self, self._theme_resolution)
        self._reload_tree()

    def _open_appearance(self) -> None:
        dialog = self._appearance_dialog
        if dialog is None:
            dialog = FoundryAppearanceDialog(
                self,
                title="Defaults Foundry",
                resolution=self._theme_resolution,
                apply_theme=self._set_tool_theme,
            )
            self._appearance_dialog = dialog
            dialog.finished.connect(self._on_appearance_finished)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _on_appearance_finished(self, _code: int) -> None:
        self._appearance_dialog = None

    def _theme_qcolor(self, token: str) -> QColor:
        value = self._theme_resolution.theme.color(token)
        return QColor(value.r, value.g, value.b, value.a)

    def _on_profile_changed(self) -> None:
        self._profile = str(self.profile_combo.currentData() or NORMAL_PROFILE)
        self._reload_tree()

    def _on_view_changed(self, button: QPushButton) -> None:
        self.set_view(str(button.property("view")))

    def set_view(self, view: str) -> None:
        """Show every default as stored (``VIEW_ALL``) or grouped per transition (``VIEW_TRANSITIONS``)."""
        self._view = view
        for button in self.view_buttons.buttons():
            button.setChecked(button.property("view") == view)
        self._reload_tree()

    def _is_changed(self, path: tuple[str, ...]) -> bool:
        current = get_path(self._models[self._profile], path, _MISSING)
        if current != get_path(self._initial_models[self._profile], path, _MISSING):
            return True
        return self._profile == DASHBOARD_PROFILE and self._origin_for(path) == "Dashboard override"

    def _origin_for(self, path: tuple[str, ...]) -> str:
        if self._profile == NORMAL_PROFILE:
            return (
                "Pending Base"
                if get_path(self._base, path, _MISSING)
                != get_path(self._models[NORMAL_PROFILE], path, _MISSING)
                else "Canonical Base"
            )
        return "Dashboard override" if get_path(self._models[NORMAL_PROFILE], path, _MISSING) != get_path(self._models[DASHBOARD_PROFILE], path) else "Inherited"

    def _read_sources(self) -> tuple[str, str]:
        return self._base_path.read_text(encoding="utf-8"), self._overrides_path.read_text(encoding="utf-8")

    def _pending_edits(self) -> tuple[tuple[str, tuple[str, ...], Any], ...]:
        """Every unsaved edit as (profile, path, value), Normal first: Dashboard's own differences go on top of it."""
        edits = [(NORMAL_PROFILE, path, value) for path, value in iter_leaf_settings(self._models[NORMAL_PROFILE])
                 if value != get_path(self._initial_models[NORMAL_PROFILE], path, _MISSING)]
        dashboard, initial = self._models[DASHBOARD_PROFILE], self._initial_models[DASHBOARD_PROFILE]
        edits += [(DASHBOARD_PROFILE, path, get_path(dashboard, path)) for path in sorted(self._dashboard_explicit_paths)
                  if get_path(dashboard, path, _MISSING) not in (_MISSING, get_path(initial, path, _MISSING))]
        return tuple(edits)

    def _reload_keeping_edits(self) -> list[str]:
        """Read the sources again and put the unsaved edits back on them. Returns the edited settings that the files
        changed too, or no longer have: those need the author's eyes before a save."""
        edits, before = self._pending_edits(), self._initial_models
        self._reload_sources_from_disk()
        disputed = []
        for profile, path, value in edits:
            now = get_path(self._initial_models[profile], path, _MISSING)
            if now is _MISSING:
                disputed.append(f"{'.'.join(path)} (no longer exists)")
                continue
            if now not in (value, get_path(before[profile], path, _MISSING)):
                disputed.append(f"{'.'.join(path)} (now {format_value(now)}, yours {format_value(value)})")
            self._set_value(profile, path, value)
        return disputed

    def _set_value(self, profile: str, path: tuple[str, ...], value: Any) -> None:
        """One edit. Dashboard follows Normal wherever it has no value of its own."""
        if profile == DASHBOARD_PROFILE:
            set_path(self._models[DASHBOARD_PROFILE], path, value)
            self._dashboard_explicit_paths.add(path)
            return
        old_normal = get_path(self._models[NORMAL_PROFILE], path)
        set_path(self._models[NORMAL_PROFILE], path, value)
        if (path not in self._dashboard_explicit_paths
                and get_path(self._models[DASHBOARD_PROFILE], path, _MISSING) == old_normal):
            set_path(self._models[DASHBOARD_PROFILE], path, value)

    def _reload_sources_from_disk(self) -> None:
        sources = self._read_sources()
        source_settings = load_default_settings_source(self._base_path)
        overrides = load_profile_overrides(self._overrides_path)
        self._loaded_sources = sources
        self._source_settings = source_settings
        self._base = editable_base_settings(source_settings)
        self._overrides = overrides
        self._models = build_profile_models(self._base, self._overrides)
        self._initial_models = deepcopy(self._models)
        self._dashboard_explicit_paths = leaf_paths(self._overrides.get(DASHBOARD_PROFILE, {}))

    def _reload_tree(self) -> None:
        self._building_tree = True
        self.tree.clear()
        self._leaf_items.clear()
        model = self._models[self._profile]
        if self._view == VIEW_TRANSITIONS:
            self._build_transition_view(model)
        elif self._view == VIEW_VISUALIZERS:
            self._build_visualizer_view(model)
        else:
            for top_key, top_value in model.items():
                self._add_setting(None, str(top_key), top_value, (str(top_key),))
        for index in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(index).setExpanded(False)
        self._building_tree = False
        self.count_label.setText(f"{len(self._leaf_items)} settings")
        self._apply_filter(self.search_edit.text())
        self._set_status(f"Viewing {PROFILE_LABELS[self._profile]} defaults.")

    def _add_section(self, container, label: str, tooltip: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem(container, [label, "", "", ""])
        item.setData(0, PATH_ROLE, None)
        item.setForeground(0, self._theme_qcolor("window.titlebar.text"))
        item.setFont(0, QFont("Jost", 10, QFont.Weight.Bold))
        item.setToolTip(0, tooltip)
        return item

    def _add_setting(self, parent: QTreeWidgetItem | None, key: str, value: Any, path: tuple[str, ...],
                     label: str | None = None) -> None:
        if path_is_under(path, NON_EDITABLE_PREFIXES):
            return
        container = self.tree if parent is None else parent
        if isinstance(value, Mapping) and value:
            section_label = label or _section_label(path)
            item = self._add_section(
                container, section_label, _SECTION_DESCRIPTIONS.get(path[0], f"{_pretty_name(key)} settings")
                if len(path) == 1 else f"{section_label}\n\nKey: {'.'.join(path)}")
            # Loose values first (as stored), so they never hide between subsections; then the
            # subsections by label.
            loose = [(k, v) for k, v in value.items() if not (isinstance(v, Mapping) and v)]
            nested = sorted(((k, v) for k, v in value.items() if isinstance(v, Mapping) and v),
                            key=lambda entry: _section_label((*path, str(entry[0]))).lower())
            children = loose + nested
            for child_key, child_value in children:
                self._add_setting(item, str(child_key), child_value, (*path, str(child_key)))
            return

        item = QTreeWidgetItem(
            container,
            [label or _pretty_name(key), shown_value(path, value), value_type_name(value), self._origin_for(path)],
        )
        item.setData(0, PATH_ROLE, path)
        item.setData(1, PATH_ROLE, path)
        item.setData(1, VALUE_ROLE, deepcopy(value))
        item.setData(1, TYPE_ROLE, value_type_name(value))
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        if _is_color_setting(path, value):
            item.setIcon(1, _color_icon(value))
        tooltip = setting_tooltip(path, value, self._profile)
        for column in range(4):
            item.setToolTip(column, tooltip)
        if value != get_path(self._initial_models[self._profile], path, _MISSING):
            item.setForeground(1, self._theme_qcolor("popup.icon.warning"))
        self._leaf_items[path] = item

    def _build_transition_view(self, model: Mapping[str, Any]) -> None:
        transitions = model.get("transitions", {})
        if not isinstance(transitions, Mapping):
            return
        general = self._add_section(self.tree, "All Transitions",
                                    "Settings shared by every transition: the current one, Random, timing.")
        for key, value in transitions.items():
            if not isinstance(value, Mapping):
                self._add_setting(general, str(key), value, ("transitions", str(key)))
        claimed = {name for name, _label in _TRANSITION_NAME_MAPS}
        named: dict[str, set[str]] = {name: set() for name, _label in _TRANSITION_NAME_MAPS}
        for descriptor in sorted(iter_transition_descriptors(), key=lambda item: item.setting_name.lower()):
            node = self._add_section(
                self.tree, descriptor.setting_name,
                f"{descriptor.setting_name}: Settings -> Transitions -> {descriptor.setting_name}.")
            node.setData(0, TRANSITION_ROLE, descriptor.setting_name)
            for map_key, label in _TRANSITION_NAME_MAPS:
                entries = transitions.get(map_key)
                name = descriptor.random_pool_name or descriptor.setting_name if map_key == "pool" else descriptor.setting_name
                if isinstance(entries, Mapping) and name in entries:
                    named[map_key].add(name)
                    self._add_setting(node, name, entries[name], ("transitions", map_key, name), label=label)
            section = transitions.get(descriptor.settings_section)
            if isinstance(section, Mapping):
                claimed.add(descriptor.settings_section)
                for key, value in section.items():
                    self._add_setting(node, str(key), value, ("transitions", descriptor.settings_section, str(key)))
            self._refresh_transition_summary(node)
        other = None
        for key, value in transitions.items():
            if not isinstance(value, Mapping):
                continue
            if key in claimed:
                if key in named:
                    for name, entry in value.items():
                        if name not in named[key]:
                            other = other or self._add_section(
                                self.tree, "Other Transition Settings", "Stored values that match no transition.")
                            self._add_setting(other, str(name), entry, ("transitions", key, str(name)),
                                              label=f"{name} ({_pretty_name(key)})")
                continue
            other = other or self._add_section(self.tree, "Other Transition Settings",
                                               "Stored values that match no transition.")
            self._add_setting(other, str(key), value, ("transitions", str(key)))

    def _build_visualizer_view(self, model: Mapping[str, Any]) -> None:
        from core.settings.visualizer_mode_registry import (
            get_preset_key, iter_all_visualizer_mode_descriptors, visualizer_setting_slice)

        section = get_path(model, _VISUALIZER_PATH, {})
        states = section.get("mode_activation", {})
        slices: dict[str, list[str]] = {}
        for key in section:
            slices.setdefault(visualizer_setting_slice(key), []).append(key)
        shared = self._add_section(self.tree, "All Visualizers",
                                   "The mode a new profile opens on, and everything the modes share.")
        self._add_setting(shared, "mode", section["mode"], (*_VISUALIZER_PATH, "mode"), label="Opens First")
        descriptors = sorted(iter_all_visualizer_mode_descriptors(), key=lambda one: one.display_name.lower())
        own = {one.mode_id for one in descriptors}
        in_rows = {"mode", "mode_activation", *(get_preset_key(mode) for mode in own)}
        for key in (key for name, keys in slices.items() if name not in own for key in keys):
            if key not in in_rows:
                self._add_setting(shared, key, section[key], (*_VISUALIZER_PATH, key))
        for descriptor in descriptors:
            mode, preset_key = descriptor.mode_id, get_preset_key(descriptor.mode_id)
            node = self._add_section(self.tree, descriptor.display_name,
                                     f"{descriptor.display_name}: Settings -> Visualizers -> {descriptor.display_name}.")
            node.setData(0, MODE_ROLE, mode)
            self._add_setting(node, mode, states[mode], (*_VISUALIZER_PATH, "mode_activation", mode), label="Enabled")
            self._add_setting(node, preset_key, section[preset_key], (*_VISUALIZER_PATH, preset_key),
                              label="Default Preset")
            for key in slices.get(mode, ()):
                if key not in in_rows:
                    short = next((key.removeprefix(own_prefix) for own_prefix in descriptor.setting_prefixes
                                  if key.startswith(own_prefix) and key != own_prefix), key)
                    self._add_setting(node, key, section[key], (*_VISUALIZER_PATH, key), label=_pretty_name(short))
        self._refresh_visualizer_summaries()

    def _refresh_visualizer_summaries(self) -> None:
        """Every mode's row: which mode opens first concerns two of them at once."""
        from core.settings.visualizer_mode_registry import get_preset_key

        section = get_path(self._models[self._profile], _VISUALIZER_PATH, {})
        for index in range(self.tree.topLevelItemCount()):
            node = self.tree.topLevelItem(index)
            mode = node.data(0, MODE_ROLE)
            if not mode:
                continue
            key = get_preset_key(mode)
            parts = ["On" if section["mode_activation"][mode] else "Off",
                     shown_value((*_VISUALIZER_PATH, key), section[key])]
            if section["mode"] == mode:
                parts.append("Opens First")
            node.setText(1, " · ".join(parts))

    def _refresh_transition_summary(self, node: QTreeWidgetItem) -> None:
        name = node.data(0, TRANSITION_ROLE)
        if not name:
            return
        model = self._models[self._profile].get("transitions", {})
        parts = []
        activation = model.get("activation", {}).get(name)
        if isinstance(activation, bool):
            parts.append("On" if activation else "Off")
        descriptor = next((item for item in iter_transition_descriptors() if item.setting_name == name), None)
        pool_name = (descriptor.random_pool_name if descriptor else None) or name
        if model.get("pool", {}).get(pool_name) is True:
            parts.append("Random Pool")
        duration = model.get("durations", {}).get(name)
        if isinstance(duration, (int, float)) and not isinstance(duration, bool):
            parts.append(f"{int(duration):,} ms")
        node.setText(1, " · ".join(parts))

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._building_tree or column != 1:
            return
        path = item.data(1, PATH_ROLE)
        if not isinstance(path, tuple):
            return
        value = item.data(1, VALUE_ROLE)
        self._set_value(self._profile, path, value)
        self._building_tree = True
        try:
            parent = item.parent()
            if parent is not None:
                self._refresh_transition_summary(parent)
            if self._view == VIEW_VISUALIZERS:
                self._refresh_visualizer_summaries()
            item.setText(1, shown_value(path, value))
            item.setText(3, self._origin_for(path))
            item.setIcon(1, _color_icon(value) if _is_color_setting(path, value) else QIcon())
            initial = get_path(self._initial_models[self._profile], path, _MISSING)
            item.setForeground(
                1,
                self._theme_qcolor("popup.icon.warning")
                if value != initial
                else self._theme_qcolor("control.list.text"),
            )
        finally:
            self._building_tree = False
        fault = visualizer_defaults_fault(self._models[self._profile]) if path[:2] == _VISUALIZER_PATH else ""
        self._set_status(fault or f"Unsaved change: {'.'.join(path)}")

    def _on_changed_only_toggled(self, _checked: bool) -> None:
        self._apply_filter(self.search_edit.text())

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().lower()
        changed_only = self.changed_only_check.isChecked()
        for index in range(self.tree.topLevelItemCount()):
            self._filter_item(self.tree.topLevelItem(index), False, needle, changed_only)

    # A method, not a recursive closure: a closure that calls itself holds its own cell, a reference
    # cycle through ``self`` that left the window for the cycle collector to free at any allocation.
    def _filter_item(self, item: QTreeWidgetItem, ancestor_matched: bool, needle: str, changed_only: bool) -> bool:
        own = " ".join(item.text(column) for column in range(4)).lower()
        path = item.data(0, PATH_ROLE) or item.data(1, PATH_ROLE)
        if isinstance(path, tuple):
            own += " " + ".".join(path).lower()
        # A matching section shows everything inside it.
        own_match = not needle or needle in own or ancestor_matched
        child_match = False
        for index in range(item.childCount()):
            child_match = self._filter_item(item.child(index), own_match and bool(needle), needle, changed_only) or child_match
        if isinstance(path, tuple):
            matches = own_match and (not changed_only or self._is_changed(path))
        else:
            matches = child_match or (own_match and not changed_only and item.childCount() == 0)
        item.setHidden(not matches)
        if (needle or changed_only) and child_match:
            item.setExpanded(True)
        return matches

    def _set_status(self, message: str) -> None:
        self.status_label.setText(message)

    def _set_actions_enabled(self, enabled: bool) -> None:
        self.save_button.setEnabled(enabled)
        self.validate_button.setEnabled(enabled)
        self.undo_button.setEnabled(enabled and not undo_blocker(self._undo_path, *self._read_sources()))
        self.discard_button.setEnabled(enabled)
        self.import_button.setEnabled(enabled)

    def _update_undo_state(self) -> None:
        blocker = undo_blocker(self._undo_path, *self._read_sources())
        self.undo_button.setEnabled(not blocker)
        self.undo_button.setToolTip(blocker or "Puts the defaults back as they were before the last save.")

    def _import_snapshot(self) -> None:
        selected_path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            f"Import Defaults Into {PROFILE_LABELS[self._profile]}",
            "",
            "Settings snapshots (*.sst *.json);;All files (*)",
        )
        if not selected_path:
            return
        try:
            imported = load_importable_settings_snapshot(Path(selected_path))
            schema_filtered = filter_import_to_existing_schema(
                imported.settings,
                self._models[self._profile],
                blocked_prefixes=NON_IMPORTABLE_PREFIXES,
            )
            if not schema_filtered.settings:
                raise ValueError(
                    "The snapshot had no importable canonical settings after privacy/schema filtering"
                )
            imported = ImportedDefaults(
                settings=schema_filtered.settings,
                removed_secret_fields=imported.removed_secret_fields,
                skipped_paths=tuple(
                    sorted(set(imported.skipped_paths) | set(schema_filtered.skipped_paths))
                ),
            )
            self._models, self._dashboard_explicit_paths = merge_imported_profile(
                self._models,
                self._profile,
                imported.settings,
                self._dashboard_explicit_paths,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Defaults Import Failed", str(exc))
            return

        self._reload_tree()
        imported_count = len(leaf_paths(imported.settings))
        skipped_count = len(imported.skipped_paths)
        self._set_status(
            f"Imported {imported_count} settings into {PROFILE_LABELS[self._profile]} "
            f"({imported.removed_secret_fields} secret and {skipped_count} private/profile/schema fields excluded). "
            "Review, then Save Defaults."
        )

    def _preflight_models(self) -> None:
        validate_model_schema_unchanged(self._base, self._models[NORMAL_PROFILE])
        validate_model_schema_unchanged(self._initial_models[DASHBOARD_PROFILE], self._models[DASHBOARD_PROFILE])
        validate_no_private_fields(self._models[NORMAL_PROFILE], label="Normal defaults")
        validate_no_private_fields(self._models[DASHBOARD_PROFILE], label="Dashboard defaults")
        validate_no_absolute_machine_paths(self._base, self._models[NORMAL_PROFILE])
        validate_no_absolute_machine_paths(self._initial_models[DASHBOARD_PROFILE], self._models[DASHBOARD_PROFILE])
        for profile in (NORMAL_PROFILE, DASHBOARD_PROFILE):
            widgets = self._models[profile].get("widgets")
            if not isinstance(widgets, Mapping):
                continue
            visualizer = widgets.get("spotify_visualizer")
            if not isinstance(visualizer, Mapping):
                continue
            normalized = normalize_visualizer_section_mapping(
                visualizer,
                prefix="widgets.spotify_visualizer",
                apply_preset_overlay=False,
                resolve_preset_indices=False,
            )
            fault = visualizer_defaults_fault(self._models[profile])
            if fault:
                raise ValueError(f"{PROFILE_LABELS[profile]}: {fault}")
            for key in ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS:
                visualizer[key] = normalized[key]
            if dict(visualizer) != normalized:
                raise ValueError(
                    f"{PROFILE_LABELS[profile]} visualizer defaults are not schema-v5 canonical; "
                    "Foundry refuses to save a payload runtime would rewrite."
                )

    def _validate_dry_run(self) -> None:
        try:
            self._preflight_models()
            # Read-only: candidate edits are validated above; this checks the
            # checked-in sources (the save validates the written sources).
            output = validate_saved_defaults()
        except Exception as exc:
            QMessageBox.critical(self, "Defaults Validation Failed", str(exc))
            self._set_status("Validation failed; nothing was written.")
            return
        self._set_status(output.splitlines()[-1] if output else "Validation GREEN; writes=0.")

    def _save_and_validate(self) -> None:
        try:
            if self._read_sources() != self._loaded_sources:
                disputed = self._reload_keeping_edits()
                self._reload_tree()
                if disputed:
                    QMessageBox.warning(
                        self, "Defaults Changed Outside This Window",
                        "Nothing was written. These settings were changed both here and in the files since they were "
                        "read. The window now shows the files as they are, with your values on top: check them, then "
                        "save again.\n\n" + "\n".join(disputed[:20]),
                    )
                    self._set_status("Not saved yet: check the settings that were changed in both places, then save.")
                    return
            self._preflight_models()
            # Named on copies: after a failed save the window still holds exactly what was edited.
            models = deepcopy(self._models)
            for model in models.values():
                name_edited_default_presets(model)
        except Exception as exc:
            QMessageBox.critical(self, "Defaults Validation Failed", str(exc))
            self._set_status("Save blocked by schema/privacy validation; nothing was written.")
            return
        base_source_before, overrides_source_before = self._loaded_sources
        undo_before = (
            self._undo_path.read_text(encoding="utf-8")
            if self._undo_path.exists()
            else None
        )
        canonical_settings = build_canonical_default_source(
            self._source_settings,
            models[NORMAL_PROFILE],
        )
        base_source_after = render_default_settings_module(canonical_settings)
        overrides = build_profile_overrides(
            models[NORMAL_PROFILE],
            models,
        )
        overrides_source_after = render_profile_overrides_module(overrides)

        self._set_actions_enabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            write_undo_record(
                overrides_source_before,
                self._undo_path,
                base_source_text=base_source_before,
                saved_sources=(base_source_after, overrides_source_after),
            )
            atomic_write_many({
                self._base_path: base_source_after.encode("utf-8"),
                self._overrides_path: overrides_source_after.encode("utf-8"),
            })
            output = self._validate()
        except Exception as exc:
            atomic_write_many({
                self._base_path: base_source_before.encode("utf-8"),
                self._overrides_path: overrides_source_before.encode("utf-8"),
            })
            rollback_error: Exception | None = None
            try:
                self._validate()
            except Exception as rollback_exc:
                rollback_error = rollback_exc
            if undo_before is None:
                self._undo_path.unlink(missing_ok=True)
            else:
                atomic_write_text(self._undo_path, undo_before)
            message = str(exc)
            if rollback_error is not None:
                message += f"\n\nThe restored sources also fail validation: {rollback_error}"
            QMessageBox.critical(self, "Defaults Not Saved", message)
            self._set_status(
                "Save failed; canonical base, Dashboard overrides, and undo were restored."
                if rollback_error is None
                else "Save failed; source files were restored, but they also fail validation."
            )
        else:
            self._reload_sources_from_disk()
            self._reload_tree()
            self._set_status(
                output.splitlines()[-1]
                if output
                else "Canonical Normal defaults and Dashboard differences saved and validated."
            )
        finally:
            QApplication.restoreOverrideCursor()
            self._set_actions_enabled(True)
            self._update_undo_state()

    def _undo_and_validate(self) -> None:
        restored_sources = read_undo_sources(self._undo_path)
        if restored_sources is None:
            self._update_undo_state()
            return
        restored_base_source, restored_overrides_source = restored_sources
        current_base_source, current_overrides_source = self._read_sources()
        blocker = undo_blocker(self._undo_path, current_base_source, current_overrides_source)
        if blocker:
            QMessageBox.warning(self, "Undo Not Possible", f"{blocker}\n\nNothing was written.")
            self._set_status(f"Nothing was undone. {blocker}")
            self._update_undo_state()
            return

        self._set_actions_enabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            restore_payloads = {self._overrides_path: restored_overrides_source.encode("utf-8")}
            if restored_base_source is not None:
                restore_payloads[self._base_path] = restored_base_source.encode("utf-8")
            atomic_write_many(restore_payloads)
            output = self._validate()
        except Exception as exc:
            atomic_write_many({
                self._base_path: current_base_source.encode("utf-8"),
                self._overrides_path: current_overrides_source.encode("utf-8"),
            })
            rollback_error: Exception | None = None
            try:
                self._validate()
            except Exception as rollback_exc:
                rollback_error = rollback_exc
            message = str(exc)
            if rollback_error is not None:
                message += f"\n\nThe restored sources also fail validation: {rollback_error}"
            QMessageBox.critical(self, "Undo Failed", message)
            self._set_status(
                "Undo failed; current canonical base and Dashboard overrides were restored."
                if rollback_error is None
                else "Undo failed; current sources were restored, but they also fail validation."
            )
        else:
            self._undo_path.unlink(missing_ok=True)
            self._reload_keeping_edits()
            self._reload_tree()
            self._set_status(
                output.splitlines()[-1]
                if output
                else "Most recent defaults save undone and validated."
            )
        finally:
            QApplication.restoreOverrideCursor()
            self._set_actions_enabled(True)
            self._update_undo_state()

    def _discard_unsaved(self) -> None:
        self._reload_sources_from_disk()
        self._reload_tree()
        self._set_status("Unsaved edits and imports discarded.")

    def smoke_check(self) -> tuple[int, int]:
        leaves = len(self._leaf_items)
        tooltips = sum(1 for item in self._leaf_items.values() if item.toolTip(1).strip())
        if leaves == 0 or tooltips != leaves:
            raise RuntimeError(f"Defaults editor smoke check failed leaves={leaves} tooltips={tooltips}")
        return leaves, tooltips


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Edit SRPSS canonical defaults")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Build the offscreen-compatible UI, validate discovery/tooltips, and exit",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    app = QApplication.instance() or QApplication(sys.argv)
    window = DefaultSettingsEditor()
    if args.smoke_test:
        leaves, tooltips = window.smoke_check()
        print(f"[DEFAULTS_EDITOR] leaves={leaves} tooltips={tooltips}")
        window.close()
        return 0
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
