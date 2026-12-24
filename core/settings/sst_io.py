"""SST (Settings Snapshot Transport) import/export logic.

Extracted from settings_manager.py to reduce monolith size.
All functions take the SettingsManager instance as their first argument.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict

from core.logging.logger import get_logger
from core.steam.credentials import strip_secret_fields as strip_steam_secret_fields
from core.settings.border_choice_input_compat import bridge_border_choices
from core.settings.legacy_setting_aliases import (
    RETIRED_SETTING_KEYS,
    fold_paused_opacity_in_section,
    promote_dashboard_section,
    promote_legacy_section_aliases,
)
from core.settings.scene3d_detail_input_compat import (
    SCENE3D_TRANSITIONS_DETAIL_KEY,
    promote_legacy_transitions_detail,
)
from core.settings.resample_filter_input_compat import (
    promote_legacy_display_resample_filter,
)
from core.settings.disk_owner import run_file_action
from core.settings.older_theme_input_compat import (
    OLDER_SETTINGS_KEYS, OLDER_WIDGET_ROOT, waiting_themes, with_waiting_themes,
)
from core.settings.steam_switch_input_compat import bridge_steam_switch
from core.settings.structured_roots import STRUCTURED_SETTINGS_ROOTS
from core.settings.transition_retired import strip_retired_transition_settings
from core.settings.structured_input_compat import normalize_legacy_structured_mapping_shape
from core.settings.visualizer_migrations import (
    migrate_visualizer_custom_cache,
    migrate_visualizer_section,
    name_unnamed_custom_choices,
)
from core.settings.visualizer_presets import (
    normalize_visualizer_custom_snapshot_cache,
)
from core.settings.visualizer_settings_snapshot import normalize_visualizer_section_mapping

if TYPE_CHECKING:
    from core.settings.settings_manager import SettingsManager

logger = get_logger(__name__)

SNAPSHOT_VERSION = 1


# The Graphics Backend is this machine's choice (core.settings.render_backend:
# a backend that works on one GPU may not on another) and hardware acceleration
# is runtime-owned. These keys remain canonical product settings, but SST
# transport never carries them between machines. Retired refresh keys are rejected at the same
# boundary rather than being duplicated between import and preview.
_SST_NON_IMPORTABLE_KEYS = frozenset({
    "display.refresh_sync",
    "display.refresh_adaptive",
    "display.render_backend_mode",
    "display.hw_accel",
}) | RETIRED_SETTING_KEYS


# Import categories offered to users ("ALL SETTINGS" is every category).
IMPORT_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("display", "Display Settings"),
    ("widgets", "Widget Settings"),
    ("transitions", "Transition Settings"),
    ("theme", "Theme Choice"),
    ("geometry", "Custom Geometry Including Layouts"),
    ("misc", "Misc Settings"),
)
_DISPLAY_ROOTS = frozenset({"display", "input", "accessibility", "timing", "scene3d"})
# The older theme pair counts as the Theme Choice too: an older snapshot's becomes one (ui/appearance_transport.py).
_THEME_UI_KEYS = frozenset({*OLDER_SETTINGS_KEYS, "settings_borders"})
# Where widgets sit, not how they look or behave: per-widget placement fields,
# per-display clock faces, CUSTOM layouts and the numbered layout slots.
_GEOMETRY_WIDGET_SECTIONS = frozenset({"custom_layout", "custom_layout_restore", "layout_slots", "monitor_bindings"})
_GEOMETRY_WIDGET_FIELDS = frozenset({"position", "monitor", "margin", "width", "height", "display_mode_overrides"})


def _split_by_category(root: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Partition a normalised snapshot into the user-facing import categories.

    Every value lands in exactly one category; anything not claimed by the
    named ones is Misc, so choosing every category equals a full import.
    """

    parts: Dict[str, Dict[str, Any]] = {key: {} for key, _label in IMPORT_CATEGORIES}
    for section, value in root.items():
        section = str(section)
        if section in _DISPLAY_ROOTS:
            parts["display"][section] = deepcopy(value)
        elif section == "transitions":
            parts["transitions"][section] = deepcopy(value)
        elif section in ("appearance", OLDER_WIDGET_ROOT):
            parts["theme"][section] = deepcopy(value)
        elif section == "visualizer_custom_presets":
            parts["widgets"][section] = deepcopy(value)
        elif section == "ui" and isinstance(value, Mapping):
            for key, leaf in value.items():
                target = "theme" if key in _THEME_UI_KEYS else "misc"
                parts[target].setdefault("ui", {})[key] = deepcopy(leaf)
        elif section == "widgets" and isinstance(value, Mapping):
            for widget_id, widget_value in value.items():
                if widget_id in _GEOMETRY_WIDGET_SECTIONS or not isinstance(widget_value, Mapping):
                    target = "geometry" if widget_id in _GEOMETRY_WIDGET_SECTIONS else "widgets"
                    parts[target].setdefault("widgets", {})[widget_id] = deepcopy(widget_value)
                    continue
                for key, leaf in widget_value.items():
                    target = "geometry" if key in _GEOMETRY_WIDGET_FIELDS else "widgets"
                    parts[target].setdefault("widgets", {}).setdefault(widget_id, {})[key] = deepcopy(leaf)
        else:
            parts["misc"][section] = deepcopy(value)
    return parts


def filter_snapshot_categories(root: Mapping[str, Any], categories) -> Dict[str, Any]:
    """Only the chosen categories of a normalised snapshot, recombined."""

    chosen = set(categories)
    unknown = chosen - {key for key, _label in IMPORT_CATEGORIES}
    if unknown:
        raise ValueError(f"unknown settings import categories: {sorted(unknown)}")
    combined: Dict[str, Any] = {}
    for category, part in _split_by_category(root).items():
        if category in chosen:
            combined = _deep_overlay_mapping(combined, part)
    return combined


def available_snapshot_categories(path: str) -> tuple[str, ...]:
    """Categories a snapshot file actually contains (for the import chooser)."""

    root = _read_snapshot_root(path)
    if root is None:
        return ()
    parts = _split_by_category(normalize_sst_snapshot(_strip_steam_secrets_from_snapshot(root)))
    return tuple(key for key, _label in IMPORT_CATEGORIES if parts[key])


def _read_text(path: str) -> str:
    """A snapshot file's text, read by the settings disk owner (a file action: the GUI thread waits responsive)."""
    return run_file_action(lambda: Path(path).read_text(encoding="utf-8"))


def _read_snapshot_root(path: str) -> Mapping[str, Any] | None:
    try:
        loaded = json.loads(_read_text(path))
    except Exception:
        logger.exception("Failed to read settings snapshot from %s", path)
        return None
    root = loaded.get("snapshot", {}) if isinstance(loaded, Mapping) and "snapshot" in loaded else loaded
    return root if isinstance(root, Mapping) else None


def _deep_overlay_mapping(base: Mapping[str, Any], overlay: Mapping[str, Any]) -> Dict[str, Any]:
    """Recursively overlay mappings without discarding untouched nested siblings."""

    merged: Dict[str, Any] = deepcopy(dict(base))
    for key, value in overlay.items():
        existing = merged.get(key)
        if isinstance(existing, Mapping) and isinstance(value, Mapping):
            merged[key] = _deep_overlay_mapping(existing, value)
        else:
            merged[key] = deepcopy(value)
    return merged


def _coerce_nested_import_mapping(
    mgr: "SettingsManager",
    prefix: str,
    mapping: Mapping[str, Any],
) -> Dict[str, Any]:
    """Coerce nested imported leaves from canonical schema types where known."""

    result: Dict[str, Any] = {}
    for raw_key, value in mapping.items():
        key = str(raw_key)
        dotted = f"{prefix}.{key}" if prefix else key
        if isinstance(value, Mapping):
            result[key] = _coerce_nested_import_mapping(mgr, dotted, value)
        else:
            result[key] = mgr._coerce_import_value(dotted, value)
    return result


def _current_store_state(mgr: "SettingsManager") -> Dict[str, Any]:
    return {
        str(key): deepcopy(mgr._settings.value(key))
        for key in mgr._settings.allKeys()
    }


def _project_import_state(
    mgr: "SettingsManager",
    normalized_root: Mapping[str, Any],
    *,
    merge: bool,
) -> Dict[str, Any]:
    """Project SST import into runtime-store shape without mutating the store.

    Import and preview both use this function so their merge, coercion and
    structured-root semantics cannot drift apart. A replace import begins from
    the canonical profile store projection; omitted product values therefore
    reset to canonical defaults rather than forming a sparse shadow schema.
    """

    if merge:
        state = _current_store_state(mgr)
    else:
        from core.settings.defaults import get_flat_defaults

        state = deepcopy(get_flat_defaults(mgr.get_application_name()))
        # A replace import resets product state to canonical defaults, but the
        # Custom visualizer cache is user-authored state and intentionally has
        # no canonical product default. Omission from an SST therefore preserves
        # the existing cache; an explicit SST section still replaces it below.
        if "visualizer_custom_presets" not in normalized_root:
            existing_state = _current_store_state(mgr)
            existing_cache = existing_state.get("visualizer_custom_presets")
            if isinstance(existing_cache, Mapping):
                state["visualizer_custom_presets"] = (
                    normalize_visualizer_custom_snapshot_cache(existing_cache)
                )
    previous_widgets = deepcopy(state.get("widgets", {}))
    older_themes = {} if merge else waiting_themes(mgr._settings.value)

    for section_key, section_value in normalized_root.items():
        section_key = str(section_key)
        if section_key in {"preset", "custom_preset_backup"}:
            continue

        if section_key == "widgets":
            if not isinstance(section_value, Mapping):
                raise TypeError("widgets SST section must be a mapping")
            if isinstance(section_value.get("global"), Mapping):
                from core.settings.widget_opacity_base_input_compat import bridge_widget_opacity_base
                bridged_global, _opacity_changed = bridge_widget_opacity_base(section_value["global"])
                section_value = {**section_value, "global": bridged_global}
            incoming = _coerce_nested_import_mapping(mgr, "widgets", section_value)
            incoming = _normalize_widgets_mapping(incoming)
            existing = state.get("widgets", {})
            if merge and isinstance(existing, Mapping):
                incoming = _normalize_widgets_mapping(_deep_overlay_mapping(existing, incoming))
            state["widgets"] = incoming
            continue

        if section_key == "transitions":
            if not isinstance(section_value, Mapping):
                raise TypeError("transitions SST section must be a mapping")
            scene3d_section = normalized_root.get("scene3d")
            section_value, promoted, _detail_changed = promote_legacy_transitions_detail(
                section_value,
                scene3d_section if isinstance(scene3d_section, Mapping) else None,
            )
            if promoted is not None and "transitions_detail" in promoted:
                state[SCENE3D_TRANSITIONS_DETAIL_KEY] = promoted["transitions_detail"]
            # Retired leaves are input-only: drop them before coercion (which refuses retired keys).
            section_value, _retired_changed = strip_retired_transition_settings(section_value)
            incoming = _coerce_nested_import_mapping(mgr, "transitions", section_value)
            existing = state.get("transitions", {})
            if merge and isinstance(existing, Mapping):
                incoming = _deep_overlay_mapping(existing, incoming)
            state["transitions"] = incoming
            continue

        if section_key == "visualizer_custom_presets":
            if not isinstance(section_value, Mapping):
                raise TypeError("visualizer_custom_presets SST section must be a mapping")
            incoming_cache = normalize_visualizer_custom_snapshot_cache(section_value)
            if merge:
                existing_cache = state.get("visualizer_custom_presets", {})
                if isinstance(existing_cache, Mapping):
                    merged_cache = normalize_visualizer_custom_snapshot_cache(existing_cache)
                    merged_cache.update(incoming_cache)
                    incoming_cache = merged_cache
            state["visualizer_custom_presets"] = incoming_cache
            continue

        if section_key == "appearance":
            # Whole values, ready to store (``incoming_snapshot``): a working copy is one document, never two merged.
            state["appearance"] = {**(state.get("appearance") or {}), **section_value}
            continue

        if section_key in STRUCTURED_SETTINGS_ROOTS:
            if not isinstance(section_value, Mapping):
                raise TypeError(f"{section_key} SST section must be a mapping")
            normalized, _ = normalize_legacy_structured_mapping_shape(section_value)
            incoming = _coerce_nested_import_mapping(mgr, section_key, normalized)
            existing = state.get(section_key, {})
            if merge and isinstance(existing, Mapping):
                existing_normalized, _ = normalize_legacy_structured_mapping_shape(existing)
                incoming = _deep_overlay_mapping(existing_normalized, incoming)
            state[section_key] = incoming
            continue

        if isinstance(section_value, Mapping):
            section_mapping, _legacy_alias_changed = promote_legacy_section_aliases(
                section_key, section_value
            )
            if section_key == "sources":
                from sources.rss.pools import project_imported_pool_section
                section_mapping = project_imported_pool_section(section_mapping)
            if section_key == "display":
                section_mapping, _resample_changed = (
                    promote_legacy_display_resample_filter(section_mapping)
                )
            for raw_subkey, subval in section_mapping.items():
                dotted = f"{section_key}.{raw_subkey}"
                if dotted in _SST_NON_IMPORTABLE_KEYS:
                    logger.info("Skipping runtime-owned/retired SST key: %s", dotted)
                    continue
                state[dotted] = mgr._coerce_import_value(dotted, subval)
            continue

        canonical_key = mgr._canonicalize_key(section_key)
        if canonical_key in _SST_NON_IMPORTABLE_KEYS:
            logger.info("Skipping runtime-owned/retired SST key: %s", canonical_key)
            continue
        state[canonical_key] = mgr._coerce_import_value(canonical_key, section_value)

    widgets_import = normalized_root.get("widgets")
    if isinstance(widgets_import, Mapping) and (
        "monitor_bindings" in widgets_import
        or any(isinstance(section, Mapping) and "monitor" in section
               for section in widgets_import.values())
    ):
        # replace_all bypasses the ordinary widgets-write seam. Apply the same
        # assignment contract here, including preview, while style-only imports
        # leave geometry metadata untouched.
        from core.settings.monitor_routes import (
            BINDINGS_KEY, current_screen_identities, reconcile_monitor_bindings,
        )
        widgets = state.get("widgets", {})
        if isinstance(widgets, Mapping):
            widgets = dict(widgets)
            widgets[BINDINGS_KEY] = reconcile_monitor_bindings(
                widgets,
                previous_widgets if isinstance(previous_widgets, Mapping) else {},
                current_screen_identities(),
            )
            state["widgets"] = widgets
    display_import = normalized_root.get("display")
    if isinstance(display_import, Mapping) and (
        "show_on_monitors" in display_import or "monitor_bindings" in display_import
    ):
        from core.settings.display_selection import SELECTION_KEY, BINDINGS_KEY, selection_bindings
        from core.settings.monitor_routes import current_screen_identities
        state[BINDINGS_KEY] = selection_bindings(
            state.get(SELECTION_KEY), state.get(BINDINGS_KEY, {}) if "show_on_monitors" not in display_import
            else display_import.get("monitor_bindings", {}), current_screen_identities(),
        )
    elif not merge:
        from core.settings.display_selection import SELECTION_KEY, BINDINGS_KEY, selection_bindings
        from core.settings.monitor_routes import current_screen_identities
        state[BINDINGS_KEY] = selection_bindings(state.get(SELECTION_KEY), {}, current_screen_identities())
    state.update(deepcopy(with_waiting_themes(state.get, older_themes)))
    return state


def _normalize_widgets_mapping(widgets_map: Mapping[str, Any]) -> Dict[str, Any]:
    widgets_dict = dict(widgets_map)
    vis_section = widgets_dict.get('spotify_visualizer')
    if isinstance(vis_section, Mapping):
        widgets_dict['spotify_visualizer'] = normalize_visualizer_section_mapping(
            vis_section,
            apply_preset_overlay=False,
        )
    return widgets_dict


def _strip_steam_secrets_from_snapshot(snapshot: Mapping[str, Any]) -> Dict[str, Any]:
    cleaned, removed = strip_steam_secret_fields(snapshot)
    if removed:
        logger.warning(
            "[SETTINGS][STEAM] Stripped %d Steam credential field(s) from settings snapshot",
            removed,
        )
    return cleaned


def export_to_sst(mgr: "SettingsManager", path: str) -> bool:
    """Export a human-readable SST snapshot of all settings to *path*.

    The snapshot is a JSON document with a simple nested structure that
    mirrors the canonical settings schema. The runtime store is
    ``JsonSettingsStore``; SST is a transport layer for moving settings
    between profiles or machines.
    """
    try:
        with mgr._lock:
            keys = list(mgr._settings.allKeys())
            snapshot: Dict[str, Any] = {}

            for key in keys:
                value = mgr._settings.value(key)

                if key == 'widgets':
                    if isinstance(value, Mapping):
                        snapshot['widgets'] = _normalize_widgets_mapping(value)
                    else:
                        snapshot['widgets'] = value
                    continue
                if key == 'visualizer_custom_presets':
                    if isinstance(value, Mapping):
                        snapshot[key] = normalize_visualizer_custom_snapshot_cache(value)
                    else:
                        snapshot[key] = value
                    continue
                if key in STRUCTURED_SETTINGS_ROOTS:
                    if isinstance(value, Mapping):
                        snapshot[key] = dict(value)
                    else:
                        snapshot[key] = value
                    continue
                if '.' in key:
                    section, subkey = key.split('.', 1)
                    container = snapshot.get(section)
                    if not isinstance(container, dict):
                        container = {}
                        snapshot[section] = container
                    container[subkey] = value
                else:
                    snapshot[key] = value

            snapshot = _strip_steam_secrets_from_snapshot(snapshot)

        from ui.appearance_transport import outgoing_snapshot
        snapshot = outgoing_snapshot(mgr, snapshot)
        app_name = mgr.get_application_name()

        payload: Dict[str, Any] = {
            'settings_version': 2,
            'application': app_name,
            'profile': app_name,
            'snapshot_version': SNAPSHOT_VERSION,
            'metadata': mgr._settings.metadata(),
            'snapshot': snapshot,
        }

        target = Path(path)
        text = json.dumps(payload, indent=2, sort_keys=True)
        run_file_action(lambda: target.write_text(text, encoding='utf-8'))
        logger.info("Exported settings snapshot to %s", target)
        return True
    except Exception:
        logger.exception("Failed to export settings snapshot to %s", path)
        return False


def import_from_sst(mgr: "SettingsManager", path: str, merge: bool = True, categories=None) -> bool:
    """Import settings from an SST snapshot at *path*.

    When *merge* is True (default), existing sections are overlaid with
    values from the snapshot instead of clearing the store first.
    ``categories`` (keys of :data:`IMPORT_CATEGORIES`) imports only those parts
    and always merges, so everything not chosen stays exactly as it is.
    Credentials are never part of a snapshot in either direction.
    """
    try:
        raw = _read_text(path)
        loaded = json.loads(raw)
    except Exception:
        logger.exception("Failed to read settings snapshot from %s", path)
        return False

    sst_version: Any = None
    sst_application: Any = None
    if isinstance(loaded, Mapping):
        sst_version = loaded.get('settings_version')
        sst_application = loaded.get('application')

    current_version = 2
    if isinstance(sst_version, int):
        if sst_version > current_version:
            logger.warning(
                "Importing settings snapshot from newer settings_version=%s (current=%s)",
                sst_version, current_version,
            )
        elif sst_version < current_version:
            logger.info(
                "Importing settings snapshot from older settings_version=%s (current=%s)",
                sst_version, current_version,
            )

    if isinstance(sst_application, str):
        current_app = mgr.get_application_name()
        if current_app and sst_application != current_app:
            logger.info(
                "Importing settings snapshot for application '%s' into '%s'",
                sst_application, current_app,
            )

    root: Any
    if isinstance(loaded, Mapping) and 'snapshot' in loaded:
        root = loaded.get('snapshot', {})
    else:
        root = loaded

    if not isinstance(root, Mapping):
        logger.warning("Settings snapshot root is not a mapping: %r", type(root))
        return False

    stripped_root = _strip_steam_secrets_from_snapshot(root)
    normalized_root = normalize_sst_snapshot(stripped_root)
    if categories is not None:
        normalized_root = filter_snapshot_categories(normalized_root, categories)
        merge = True

    try:
        from ui.appearance_transport import incoming_snapshot
        normalized_root = incoming_snapshot(mgr, normalized_root, write=True)
        with mgr._lock:
            projected = _project_import_state(mgr, normalized_root, merge=merge)
            with mgr._settings.change_set():
                mgr._settings.replace_all(projected)
                # Re-run the same canonical missing-value merge used by startup. This
                # is normally a no-op for projected state and remains the final guard
                # against future schema additions.
                mgr._set_defaults()
                mgr._mark_visualizer_schema_current_locked()
            mgr._settings.sync()
            mgr._clear_cache_locked()

        mgr._publish_store_change('*', None, mgr._MISSING)
        logger.info("Imported settings snapshot from %s", path)
        return True
    except Exception:
        logger.exception("Failed to apply settings snapshot from %s", path)
        return False


def preview_import_from_sst(mgr: "SettingsManager", path: str, merge: bool = True) -> Dict[str, Any]:
    """Preview the effect of importing an SST snapshot without mutating settings.

    Returns a mapping of setting keys to ``(old_value, new_value)`` tuples for
    every key that would change if :meth:`import_from_sst` were invoked with
    the same arguments.
    """
    try:
        raw = _read_text(path)
        loaded = json.loads(raw)
    except Exception:
        logger.exception("Failed to read settings snapshot for preview from %s", path)
        return {}

    root: Any
    if isinstance(loaded, Mapping) and 'snapshot' in loaded:
        root = loaded.get('snapshot', {})
    else:
        root = loaded

    if not isinstance(root, Mapping):
        logger.warning("Settings snapshot root is not a mapping for preview: %r", type(root))
        return {}

    stripped_root = _strip_steam_secrets_from_snapshot(root)
    normalized_root = normalize_sst_snapshot(stripped_root)

    try:
        from ui.appearance_transport import incoming_snapshot
        normalized_root = incoming_snapshot(mgr, normalized_root, write=False)
        with mgr._lock:
            old_state = _current_store_state(mgr)
            new_state = _project_import_state(mgr, normalized_root, merge=merge)

            diffs: Dict[str, Any] = {}
            for key in sorted(set(old_state) | set(new_state)):
                old_value = old_state.get(key)
                new_value = new_state.get(key)
                if old_value != new_value:
                    diffs[key] = (old_value, new_value)
            return diffs
    except Exception:
        logger.exception("Failed to compute settings snapshot preview from %s", path)
        return {}


def normalize_sst_snapshot(snapshot: Mapping[str, Any]) -> Dict[str, Any]:
    """Coerce legacy flat SST snapshots into the canonical nested form.

    The SST input seam of the Visualizer load migrations (``core.settings.visualizer_migrations``): the
    ``spotify_visualizer`` section and the Custom cache are migrated here, once, for an import, its preview and its
    category list; nothing after this migrates them."""
    normalized: Dict[str, Any] = {}
    # Read the complete incoming RAW profile before normalizing its mode-local
    # Custom cache; section order must not replace borrowed historical values
    # with canonical defaults before the one-time ownership bridge runs.
    raw_profile_source = dict(snapshot)
    raw_widgets = snapshot.get("widgets")
    if isinstance(raw_widgets, Mapping):
        raw_visualizer = raw_widgets.get("spotify_visualizer")
        if isinstance(raw_visualizer, Mapping):
            raw_profile_source.update(raw_visualizer)

    # The sections this function built: a dotted key writes only into one of these, so a nested section the snapshot
    # holds is copied before its first dotted key lands in it (proposal 3: the snapshot is never changed).
    built: Dict[str, Dict[str, Any]] = {}

    def assign(section: str, subkey: str, value: Any) -> None:
        container = built.get(section)
        if container is None:
            current = normalized.get(section)
            container = built[section] = dict(current) if isinstance(current, Mapping) else {}
            normalized[section] = container
        container[subkey] = value

    for key, value in snapshot.items():
        if key in STRUCTURED_SETTINGS_ROOTS:
            if isinstance(value, Mapping):
                normalized[key] = (
                    normalize_visualizer_custom_snapshot_cache(
                        migrate_visualizer_custom_cache(value, raw_profile_source=raw_profile_source))
                    if key == 'visualizer_custom_presets'
                    else dict(value)
                )
            else:
                normalized[key] = value
            built.pop(key, None)
            continue
        if key in {"custom_preset_backup", "preset"}:
            # Legacy global preset payloads are ignored on import.
            continue

        if '.' in key:
            section, subkey = key.split('.', 1)
            assign(section, subkey, value)
        else:
            normalized[key] = value
            built.pop(key, None)

    widgets = normalized.get("widgets")
    if isinstance(widgets, Mapping):
        # The flat dotted form (``widgets.<widget>.<leaf>``) lands here as ``<widget>.<leaf>``: fold it into its widget's
        # section (a nested value wins), so the Visualizer's migration sees every leaf it must read.
        folded: Dict[str, Any] = {key: (dict(value) if isinstance(value, Mapping) else value)
                                  for key, value in widgets.items() if not (isinstance(key, str) and "." in key)}
        for key, value in widgets.items():
            if isinstance(key, str) and "." in key:
                widget, leaf = key.split(".", 1)
                section = folded.setdefault(widget, {})
                if isinstance(section, dict):
                    section.setdefault(leaf, value)     # own copy: folded holds a dict() copy of every widget section
                else:
                    folded[key] = value
        widgets = normalized["widgets"] = bridge_steam_switch(folded, a_file=True)[0]
    if isinstance(widgets, Mapping) and isinstance(widgets.get("spotify_visualizer"), Mapping):
        section = name_unnamed_custom_choices(migrate_visualizer_section(widgets["spotify_visualizer"]),
                                              normalized.get("visualizer_custom_presets"))
        normalized["widgets"] = {**widgets, "spotify_visualizer": section}
    accessibility = normalized.get("accessibility")
    if isinstance(accessibility, Mapping):
        # The retired overall Paused Opacity, before it is skipped.
        folded_accessibility = fold_paused_opacity_in_section(accessibility)
        if folded_accessibility is not None:
            normalized["accessibility"] = folded_accessibility
    normalized, _dashboard_repaired = promote_dashboard_section(normalized, nested=True)
    normalized.update(bridge_border_choices(normalized))
    return normalized
