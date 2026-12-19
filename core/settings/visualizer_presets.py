"""Per-visualizer-mode preset system.

Each visualizer mode has a user-authored preset catalogue loaded from disk plus
a trailing Custom slot that reflects the user's live settings. Authored preset
slot numbers may be sparse and counts may grow or shrink freely; callers must
not assume a fixed count or contiguous filenames.

Presets are orthogonal to the global widget presets in core/settings/presets.py.
Global presets control *which widgets are visible*; visualizer presets control
*how a visualizer mode looks/behaves*.

Usage:
    from core.settings.visualizer_presets import get_presets, select_visualizer_preset
    presets = get_presets("spectrum")   # authored VisualizerPreset entries + trailing Custom
    # Preset 1 selected in a section (the one switch; Settings, the saver's step and its context menu):
    selection = select_visualizer_preset("spectrum", 0, section, source_index=current, custom_entry=entry)
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import builtins
import contextlib
import json
import queue
import re
from pathlib import Path
import sys
import threading
from typing import Any, Dict, List, Mapping, TYPE_CHECKING

from core.logging.logger import get_logger
from core.visualizer_preset_tree import replace_curated_visualizer_preset_tree
from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_preset_indices import (
    get_missing_preset_fallback_index,          # noqa: F401  intentional re-export
    resolve_all_preset_indices_from_getter,     # noqa: F401  intentional re-export
    resolve_all_preset_indices_from_mapping,    # noqa: F401  intentional re-export
    resolve_preset_index_from_mapping,
)
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    get_preset_key,
    get_setting_prefixes,
    get_owned_mode_setting_keys,
    get_visualizer_view_pose_keys,
)
from core.settings.visualizer_settings_contract import (
    LEGACY_GLOBAL_SHARED_VISUAL_KEYS,
    migrate_legacy_sphere_finish_keys,
    migrate_legacy_sphere_control_keys,
    normalize_spectrum_render_mode,
    strip_legacy_global_technical_keys,
)
from core.settings.visualizer_settings_snapshot import normalize_visualizer_mode_payload
from core.settings.visualizer_settings_snapshot import normalize_visualizer_section_mapping

if TYPE_CHECKING:
    from core.settings.settings_manager import SettingsManager

logger = get_logger(__name__)

VISUALIZER_CUSTOM_STORAGE_KEY = "visualizer_custom_presets"
#: The Custom slot's own camera in its cache entry (``visualizer_view_orbit.custom_home_record``): where Reset Camera
#: and selecting Custom put the view. Set by a camera saved for Custom in Settings or the Studio, never by flying.
CUSTOM_HOME_KEY = "starting_view"

_PLACEHOLDER_NAME_RE = re.compile(
    r"^preset\s*(?:\d+)?\s*$",
    flags=re.IGNORECASE,
)

GLOBAL_ALLOWED_KEYS = {"mode"}
# Presets own only the active mode's authored payload.  Widget admission,
# routing, and outer geometry (for example ``enabled``, ``position`` and
# ``monitor``) belong to the live spotify_visualizer section and must survive a
# preset/Custom round-trip unchanged.
# rainbow_enabled / rainbow_speed are now per-mode keys (e.g. spectrum_rainbow_enabled)
# and match MODE_KEY_PREFIXES automatically. Kept out of GLOBAL_ALLOWED_KEYS so presets
# only carry each mode's own rainbow state.

MODE_KEY_PREFIXES: Dict[str, List[str]] = {
    mode_id: list(get_setting_prefixes(mode_id))
    for mode_id in VISUALIZER_MODE_IDS
}

# All visualizer modes that support presets
MODES: List[str] = list(VISUALIZER_MODE_IDS)


def preset_artwork_keys(mode: str) -> tuple[str, ...]:
    """Every Settings control a curated preset must author for ``mode``: its whole typed spec except the view
    pose (optional ``starting_view`` metadata; pose leaves inside artwork are inert)."""
    from core.settings.visualizer_mode_settings import require_mode_settings
    from core.settings.visualizer_view_orbit import get_visualizer_view_pose_keys
    try:
        spec = require_mode_settings(mode)
    except KeyError:
        return ()
    pose = set(get_visualizer_view_pose_keys(mode))
    return tuple(control.key for control in spec.controls if control.key not in pose)


def _is_key_for_mode(key: str, prefixes: list[str]) -> bool:
    if not prefixes:
        return False
    candidate = key
    dotted_prefix = "widgets.spotify_visualizer."
    if candidate.startswith(dotted_prefix):
        candidate = candidate[len(dotted_prefix):]
    return any(candidate.startswith(prefix) for prefix in prefixes)


def _is_global_visualizer_key(key: str) -> bool:
    return key in GLOBAL_ALLOWED_KEYS


def _filter_snapshot_payload_ownership(
    mode_key: str,
    payload: Mapping[str, Any],
) -> Dict[str, Any]:
    """Keep only state owned by one mode snapshot.

    Older Custom caches admitted ``monitor`` as a pseudo-global preset key.
    Restoring one of those snapshots could silently reroute the widget, after
    which CUSTOM hydration quite correctly looked in a different display
    bucket and appeared to lose both location and viewport shape.  Filtering at
    both cache normalization and restore makes that shipped data forward-safe
    without retaining a layout compatibility path.
    """

    prefixes = MODE_KEY_PREFIXES.get(mode_key, [])
    excluded_view_keys = frozenset(get_visualizer_view_pose_keys(mode_key))
    filtered: Dict[str, Any] = {}
    for key, value in payload.items():
        bare_key = key.removeprefix("widgets.spotify_visualizer.")
        if bare_key in excluded_view_keys:
            continue
        if key == "mode":
            filtered[key] = mode_key
        elif _is_key_for_mode(key, prefixes):
            filtered[key] = deepcopy(value)
    return filtered


def extract_visualizer_snapshot(mode_key: str, spotify_vis_config: Mapping[str, Any]) -> Dict[str, Any]:
    prefixes = MODE_KEY_PREFIXES.get(mode_key, [])
    snapshot: Dict[str, Any] = {}
    for key, value in spotify_vis_config.items():
        if key == VISUALIZER_CUSTOM_STORAGE_KEY:
            continue
        if key.startswith("preset_") and key != f"preset_{mode_key}":
            continue
        if key in get_visualizer_view_pose_keys(mode_key):
            continue
        if _is_key_for_mode(key, prefixes) or _is_global_visualizer_key(key):
            snapshot[key] = deepcopy(value)
    return snapshot


def build_normalized_custom_snapshot(mode_key: str, spotify_vis_config: Mapping[str, Any]) -> Dict[str, Any]:
    spotify_vis_config = strip_legacy_global_technical_keys(spotify_vis_config)
    normalized_live = normalize_visualizer_section_mapping(
        dict(spotify_vis_config),
        apply_preset_overlay=False,
    )
    snapshot = extract_visualizer_snapshot(mode_key, normalized_live)
    return normalize_visualizer_mode_payload(mode_key, snapshot)


def custom_slot_entry(mode_key: str, snapshot: Mapping[str, Any], previous: Any = None, *,
                      home: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    """``snapshot`` as the mode's Custom cache entry: with ``home`` as the slot's camera, else the one it had."""
    entry = {key: value for key, value in snapshot.items() if key != CUSTOM_HOME_KEY}
    kept = custom_slot_home(mode_key, {CUSTOM_HOME_KEY: home} if home is not None else previous)
    if kept is not None:
        entry[CUSTOM_HOME_KEY] = kept
    return entry


def custom_slot_home(mode_key: str, entry: Any) -> Dict[str, Any] | None:
    """The camera a Custom cache entry holds for its slot, or None (none saved, or not one this mode can show)."""
    from core.settings.visualizer_view_orbit import custom_home_record
    record = entry.get(CUSTOM_HOME_KEY) if isinstance(entry, Mapping) else None
    try:
        return None if record is None else custom_home_record(mode_key, record)
    except (KeyError, TypeError, ValueError):
        logger.warning("[VIS_PRESETS] Ignoring an unreadable Custom camera mode=%s", mode_key)
        return None


def normalize_visualizer_custom_snapshot_cache(
    cache: Mapping[str, Any],
    *,
    unchanged_from: Mapping[str, Any] | None = None,
    raw_profile_source: Mapping[str, Any] | None = None,
) -> Dict[str, Dict[str, Any]]:
    """Return the canonical ``mode -> snapshot`` Custom-cache mapping.

    Early JSON snapshots flattened this structured root into keys such as
    ``bubble.bubble_growth``.  That shipped shape is migrated once by
    ``SettingsManager``.  Valid nested mode mappings are authoritative; flat
    material for the same mode is discarded rather than merged into a user
    snapshot.

    Unknown or malformed entries fail loudly.  Silently keeping an unreadable
    cache would make the user-owned Custom slot look valid until restoration.

    ``unchanged_from`` is the cache as already stored: a mode's snapshot equal to
    its stored one is kept as it is rather than normalized again (each normalization
    builds a whole settings model, so a one-mode edit no longer pays for every mode).
    """

    if not isinstance(cache, Mapping):
        raise TypeError("visualizer Custom cache must be a mapping")
    from core.settings.visualizer_retired_modes import strip_retired_visualizer_custom_cache

    cache = strip_retired_visualizer_custom_cache(cache)

    nested: Dict[str, Dict[str, Any]] = {}
    flat: Dict[str, Dict[str, Any]] = {}
    invalid: list[str] = []
    known_modes = set(MODES)

    for raw_key, value in cache.items():
        key = str(raw_key)
        if key in known_modes:
            if not isinstance(value, Mapping):
                invalid.append(key)
                continue
            nested[key] = deepcopy(dict(value))
            continue

        mode_key, separator, payload_key = key.partition(".")
        if separator and mode_key in known_modes and payload_key:
            flat.setdefault(mode_key, {})[payload_key] = deepcopy(value)
            continue
        invalid.append(key)

    if invalid:
        raise ValueError(
            "visualizer Custom cache contains invalid entries: "
            + ", ".join(sorted(invalid))
        )

    for mode_key, payload in flat.items():
        if mode_key not in nested:
            nested[mode_key] = payload
    stored = unchanged_from if isinstance(unchanged_from, Mapping) else {}
    for mode_key, payload in list(nested.items()):
        if mode_key in stored and stored[mode_key] == payload:
            continue
        owned = _filter_snapshot_payload_ownership(mode_key, payload)
        if isinstance(raw_profile_source, Mapping):
            from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
            from core.settings.visualizer_settings_contract import migrate_profile_lender_owned_settings
            descriptor = get_visualizer_mode_descriptor(mode_key)
            if descriptor.profile_migration_source_mode and not descriptor.lender_preset_resolved:
                # Historical mode-local Custom snapshots did not contain the
                # RAW borrowed analysis profile. Promote it from the same
                # persisted section before canonical filling can erase it.
                source_prefix = f"{descriptor.profile_migration_source_mode}_"
                source_values = {
                    key: value for key, value in raw_profile_source.items()
                    if str(key).removeprefix("widgets.spotify_visualizer.").startswith(source_prefix)
                }
                migrated = migrate_profile_lender_owned_settings({**source_values, **owned})
                owned = _filter_snapshot_payload_ownership(mode_key, migrated)
        nested[mode_key] = custom_slot_entry(mode_key, normalize_visualizer_mode_payload(mode_key, owned), payload)
    return nested


@dataclass(frozen=True)
class VisualizerActivationPayload:
    mode: str
    preset_index: int
    is_custom: bool
    preset_name: str
    preset_path: str | None
    resolved_config: Dict[str, Any]


def resolve_visualizer_activation_payload(
    config: Mapping[str, Any] | None,
    *,
    mode: str | None = None,
    prefix: str = "widgets.spotify_visualizer",
) -> VisualizerActivationPayload:
    """Resolve one canonical runtime/settings activation payload."""
    source = strip_legacy_global_technical_keys(config)
    normalized_live = normalize_visualizer_section_mapping(
        source,
        prefix=prefix,
        apply_preset_overlay=False,
    )
    mode_key = str(mode or normalized_live.get("mode") or source.get("mode") or "bubble")
    mode_key = builtins.str(mode_key).strip().lower()
    if mode_key not in MODES:
        mode_key = "bubble"

    live_mode = normalized_live.get("mode")
    normalized_live["mode"] = mode_key
    preset_index = resolve_preset_index_from_mapping(mode_key, normalized_live, prefix=prefix)
    resolved_config = apply_preset_to_config(mode_key, preset_index, dict(normalized_live))
    view_keys = get_visualizer_view_pose_keys(mode_key)
    if view_keys and not any(key in source or f"{prefix}.{key}" in source for key in view_keys):
        # Only genuinely absent live poses seed from preset metadata. Complete
        # Settings/restart/configure inputs retain the saved live view exactly.
        resolved_config = apply_preset_starting_view(mode_key, preset_index, resolved_config)
    resolved_config = apply_lender_presets_to_config(mode_key, resolved_config, prefix=prefix)
    resolved_config["mode"] = mode_key
    # When the overlays changed nothing (a preset step already applied this preset) and the mode is the section's own
    # (the first pass derived the active mode's mirrored keys for it), the section is the canonical one above, a
    # fixed point of this pass too (tests/test_visualizer_canonical_outputs.py), so it is not rebuilt.
    from core.settings.visualizer_settings_snapshot import same_canonical_section
    if live_mode != mode_key or not same_canonical_section(resolved_config, normalized_live):
        resolved_config = normalize_visualizer_section_mapping(
            resolved_config,
            prefix=prefix,
            apply_preset_overlay=False,
            resolve_preset_indices=False,
        )
    resolved_config["mode"] = mode_key

    preset_key = get_preset_key(mode_key)
    resolved_config[preset_key] = preset_index

    custom_index = get_custom_preset_index(mode_key)
    is_custom = preset_index == custom_index
    preset_name = "Custom"
    preset_path: str | None = None
    presets = get_presets(mode_key)
    if 0 <= preset_index < len(presets):
        preset_name = presets[preset_index].name
    if not is_custom:
        path = get_preset_file_path(mode_key, preset_index)
        preset_path = str(path) if path is not None else None

    return VisualizerActivationPayload(
        mode=mode_key,
        preset_index=preset_index,
        is_custom=is_custom,
        preset_name=preset_name,
        preset_path=preset_path,
        resolved_config=resolved_config,
    )


def restore_visualizer_snapshot(
    mode_key: str,
    spotify_vis_config: Dict[str, Any],
    payload: Mapping[str, Any],
) -> bool:
    if not isinstance(payload, Mapping):
        return False
    from core.settings.visualizer_retired_modes import strip_retired_visualizer_settings

    # A snapshot saved before a key was retired (the pre-rework Oscilloscope's) must not bring it
    # back; migrations have already read it by the time a snapshot is restored.
    payload = _filter_snapshot_payload_ownership(mode_key, strip_retired_visualizer_settings(payload))
    sanitized = strip_legacy_global_technical_keys(spotify_vis_config)
    if dict(sanitized) != dict(spotify_vis_config):
        spotify_vis_config.clear()
        spotify_vis_config.update(sanitized)
    changed = False
    prefixes = MODE_KEY_PREFIXES.get(mode_key, [])
    view_keys = frozenset(get_visualizer_view_pose_keys(mode_key))
    for key in list(spotify_vis_config.keys()):
        if key in payload or key in view_keys:
            continue
        if _is_key_for_mode(key, prefixes):
            spotify_vis_config.pop(key, None)
            changed = True
    for key, value in payload.items():
        if key in view_keys:
            continue
        stored = spotify_vis_config.get(key)
        if stored != value:
            spotify_vis_config[key] = deepcopy(value)
            changed = True
    return changed


@dataclass
class VisualizerPreset:
    """A named preset for a specific visualizer mode."""
    name: str
    description: str
    settings: Dict[str, Any] = field(default_factory=dict)
    is_custom: bool = False
    starting_view: Dict[str, float] | None = None


def _custom_preset() -> VisualizerPreset:
    return VisualizerPreset(
        name="Custom",
        description="Your own settings (Advanced)",
        settings={},
        is_custom=True,
    )


# Registry: mode -> user-authored preset catalogue plus trailing Custom.
# Authored filename/payload slot numbers are ordering identities, not a
# contiguity requirement: users may add arbitrary presets or delete any preset
# while retaining at least one. Runtime slider positions are always compact.
# The Custom-only seed stands for a mode until its first read (``get_presets``)
# builds the real list: no fake authored slots are manufactured and nothing is
# read at import.
_PRESETS: Dict[str, List[VisualizerPreset]] = {
    mode: [_custom_preset()] for mode in MODES
}
# Compact runtime preset index -> authored source path/source slot.
_PRESET_SOURCE_PATHS: Dict[str, List[Path]] = {mode: [] for mode in MODES}
_PRESET_SOURCE_SLOTS: Dict[str, List[int]] = {mode: [] for mode in MODES}
_LOADED_SOURCE_PATHS: Dict[str, Dict[int, Path]] = {mode: {} for mode in MODES}
# Per mode: the curated folder's files as last loaded (``reload_presets_if_changed``).
_LOADED_FOLDER_STATE: Dict[str, tuple] = {mode: () for mode in MODES}


def _looks_like_onefile_extraction_path(path: Path) -> bool:
    """True when *path* appears to be a onefile extraction tree."""
    normalized = str(path).replace("/", "\\").lower()
    if "\\srpss\\onefile" in normalized:
        return True
    return any("onefile" in str(part).lower() for part in path.parts)


def _presets_root() -> Path:
    """Return the active curated preset root for the current runtime.

    Script mode uses the repository source tree directly.

    All frozen SCR/Dashboard/Diagnostic builds converge on a shared ProgramData curated tree so both
    installs see the same shipped preset state. If that shared tree is missing
    but the packaged/bundled preset tree exists, we bootstrap ProgramData from
    the bundled copy once and then keep using the shared location.
    """
    bundled_root = _bundled_presets_root()
    shared_root = _shared_presets_root()
    frozen_like_runtime = _is_frozen_build() or _looks_like_onefile_extraction_path(bundled_root)
    if not frozen_like_runtime:
        return bundled_root

    # Frozen SCR/Dashboard builds must always resolve curated presets from the shared
    # machine-wide tree so both binaries consume the exact same authored files.
    # Never fall back to onefile extraction paths for curated preset reads.
    # The tree is looked for once (the first catalogue read, at startup): a folder found stays the root, so a later
    # lookup on the GUI thread costs no disk check (Settings_Architecture_For_Growth.md, proposal 8).
    if shared_root in _FOUND_SHARED_ROOTS or shared_root.is_dir():
        _FOUND_SHARED_ROOTS.add(shared_root)
        return shared_root

    if not bundled_root.is_dir():
        raise FileNotFoundError(f"Packaged visualizer preset tree is missing: {bundled_root}")
    try:
        # A startup bootstrap: never prunes rollback recovery folders (only a later explicit replacement does).
        with _catalogue_build():      # it parses every shipped preset: as the import-time build did, reads no catalogue
            replace_curated_visualizer_preset_tree(bundled_root, shared_root, prune_recovery=False)
    except Exception:
        logger.error("[VIS_PRESETS] Failed to bootstrap shared preset tree", exc_info=True)
        raise
    _FOUND_SHARED_ROOTS.add(shared_root)
    return shared_root


# Shared preset roots found on disk (``_presets_root``): looked for once each.
_FOUND_SHARED_ROOTS: set[Path] = set()


def get_visualizer_presets_dir(mode: str | None = None) -> Path:
    """Return the on-disk directory that stores curated presets for *mode*."""
    root = _presets_root()
    if mode is None:
        return root
    return root / mode


def get_packaged_visualizer_presets_dir(mode: str | None = None) -> Path:
    """Return the packaged/bundled curated preset tree for replacement flows."""
    root = _bundled_presets_root()
    if mode is None:
        return root
    return root / mode


def _snapshot_presets_root() -> Path:
    """Return the directory containing explicit visualizer preset overrides.

    Script mode uses the repository tree. All frozen SCR/Dashboard/Diagnostic builds share a
    ProgramData override folder so repair/import flows are not split by build.
    """
    bundled_overrides_root = _bundled_snapshot_overrides_root()
    if _is_frozen_build() or _looks_like_onefile_extraction_path(bundled_overrides_root):
        return _shared_presets_base_dir() / "visualizer_mode_overrides"
    return bundled_overrides_root


def _is_frozen_build() -> bool:
    if bool(getattr(sys, "frozen", False)):
        return True
    if globals().get("__compiled__", False):
        return True
    if bool(getattr(builtins, "__compiled__", False)):
        return True
    main_mod = sys.modules.get("__main__")
    if main_mod is not None and bool(getattr(main_mod, "__compiled__", False)):
        return True
    argv0 = Path(str(sys.argv[0]) if sys.argv else "").suffix.lower()
    if argv0 in (".exe", ".scr"):
        return True
    exe_path = Path(getattr(sys, "executable", "") or "")
    exe_name = exe_path.name.lower()
    if exe_name and exe_name not in ("python.exe", "pythonw.exe"):
        if exe_name.startswith("srpss") or exe_name.endswith(".scr"):
            return True
    return False


# The repository (or bundle) root, resolved once at import: a resolve per lookup was a disk call on every preset read.
_SOURCE_ROOT = Path(__file__).resolve().parents[2]


def _bundled_presets_root() -> Path:
    return _SOURCE_ROOT / "presets" / "visualizer_modes"


def _bundled_snapshot_overrides_root() -> Path:
    return _SOURCE_ROOT / "presets" / "visualizer_mode_overrides"


def _shared_presets_base_dir() -> Path:
    from core.platform_paths import machine_shared_root

    return machine_shared_root() / "SRPSS" / "presets"


def _shared_presets_root() -> Path:
    return _shared_presets_base_dir() / "visualizer_modes"


def _is_explicit_snapshot_override(payload: Mapping[str, Any], mode: str) -> bool:
    """True when a payload is an explicit visualizer preset override.

    We require an explicit marker + mode match + integer preset_index to avoid
    accidental ingestion of full settings snapshots.
    """
    marker = payload.get("visualizer_preset_override")
    payload_mode = payload.get("visualizer_preset_mode")
    payload_index = payload.get("preset_index")
    if marker is True and payload_mode == mode and isinstance(payload_index, int):
        return True

    # Fallback: accept legacy snapshot exports that include a spotify_visualizer
    # section with an explicit mode match plus a preset_index. This lets full
    # SST dumps (and older repair-tool outputs) act as overrides once copied
    # into the overrides folder without requiring a manual marker edit.
    if not isinstance(payload_index, int):
        return False
    snapshot = payload.get("snapshot")
    if not isinstance(snapshot, Mapping):
        return False
    widgets = snapshot.get("widgets")
    if not isinstance(widgets, Mapping):
        return False
    sv_settings = widgets.get("spotify_visualizer")
    if not isinstance(sv_settings, Mapping):
        return False
    snapshot_mode = sv_settings.get("mode")
    return snapshot_mode == mode


def _infer_preset_index_from_name(name: str) -> int | None:
    match = re.search(r"preset[\s_-]*(\d+)", name, flags=re.IGNORECASE)
    if not match:
        return None
    try:
        idx = int(match.group(1)) - 1
    except ValueError:
        return None
    return idx if idx >= 0 else None


def _infer_suffix_from_name(name: str) -> str | None:
    match = re.search(r"preset[\s_-]*\d+(?:[\s_-]+(.+))?", name, flags=re.IGNORECASE)
    if not match:
        return None
    suffix = match.group(1)
    if not suffix:
        return None
    cleaned = re.sub(r"[_-]+", " ", suffix).strip()
    return cleaned if cleaned else None


def _friendly_name_from_suffix(index: int, suffix: str | None) -> str:
    base = f"Preset {index + 1}"
    if suffix:
        titled = suffix.title().strip()
        if titled:
            return f"{base} ({titled})"
    return base


def _resolve_index_and_name(
    json_path: Path,
    payload_name: str | None,
    payload_index: Any,
    *,
    prefer_filename_index: bool = False,
    prefer_filename_name: bool = False,
) -> tuple[int | None, str]:
    filename_index = _infer_preset_index_from_name(json_path.stem)
    if prefer_filename_index and filename_index is not None:
        index: int | None = filename_index
        if isinstance(payload_index, int) and payload_index != filename_index:
            logger.warning(
                "[VIS_PRESETS] Ignoring payload preset_index=%s for %s; using filename slot=%s",
                payload_index,
                json_path.name,
                filename_index,
            )
    else:
        index = payload_index if isinstance(payload_index, int) else None
        if index is None:
            index = filename_index
    suffix: str | None = None

    if index is not None and index < 0:
        index = None

    normalized_name: str | None = None
    if payload_name and not (prefer_filename_name and filename_index is not None):
        candidate = str(payload_name).strip()
        if candidate and not _PLACEHOLDER_NAME_RE.match(candidate):
            normalized_name = candidate

    if normalized_name is None:
        suffix = _infer_suffix_from_name(json_path.stem)
        name = _friendly_name_from_suffix(index if index is not None else 0, suffix)
    else:
        name = normalized_name

    if index is None:
        return None, ""
    if not name:
        name = f"Preset {index + 1}"
    return index, name


def _collect_visualizer_sections(payload: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    """Return all mapping sections that may contain spotify_visualizer keys."""
    sections: List[Mapping[str, Any]] = []

    settings = payload.get("settings")
    if isinstance(settings, Mapping):
        # SST's flattened settings and a preset's direct settings use the same
        # admission path. Preserve the actual authored values before filtering
        # mode keys; a dotted section must never be mistaken for missing art.
        prefix = "widgets.spotify_visualizer."
        dotted = {key[len(prefix):]: value for key, value in settings.items()
                  if isinstance(key, str) and key.startswith(prefix)}
        sections.append(dotted if dotted else settings)

    direct = payload.get("spotify_visualizer")
    if isinstance(direct, Mapping):
        sections.append(direct)

    snapshot = payload.get("snapshot")
    if isinstance(snapshot, Mapping):
        custom_backup = snapshot.get("custom_preset_backup")
        if isinstance(custom_backup, Mapping):
            prefix = "widgets.spotify_visualizer."
            backup_section: Dict[str, Any] = {}
            for key, value in custom_backup.items():
                if isinstance(key, str) and key.startswith(prefix):
                    backup_section[key[len(prefix):]] = value
            if backup_section:
                sections.append(backup_section)

        widgets = snapshot.get("widgets")
        if isinstance(widgets, Mapping):
            sv_settings = widgets.get("spotify_visualizer")
            if isinstance(sv_settings, Mapping):
                sections.append(sv_settings)

    return sections


def resolve_preset_payload_settings(mode: str, payload: Mapping[str, Any]) -> Dict[str, Any]:
    """The mode settings a preset payload resolves to when it is loaded (empty: it holds none).

    The curated loader's own admission: every visualizer section, forward migration, mode filtering
    and canonical normalisation. The view pose is never part of the result (it is ``starting_view``)."""
    combined: Dict[str, Any] = {}
    for section in _collect_visualizer_sections(payload):
        # Migrate first so legacy keys (e.g. rainbow_enabled) are converted
        # to per-mode keys before the filter drops them.
        migrated = _migrate_preset_settings(mode, dict(section))
        filtered = _filter_settings_for_mode(mode, migrated)
        if filtered:
            combined.update(filtered)
    if not combined:
        return {}
    combined["mode"] = mode
    return normalize_visualizer_mode_payload(mode, combined) or {}


def _parse_preset_payload(
    json_path: Path,
    payload: Mapping[str, Any],
    mode: str,
    *,
    prefer_filename_index: bool = False,
    prefer_filename_name: bool = False,
    resolved: Mapping[str, Any] | None = None,
) -> tuple[int, VisualizerPreset] | None:
    """Parse either curated JSON or SST snapshot payloads into presets (``resolved``: the payload's
    :func:`resolve_preset_payload_settings` result, when the caller already holds it)."""
    combined = resolve_preset_payload_settings(mode, payload) if resolved is None else dict(resolved)
    if not combined:
        return None

    index, name = _resolve_index_and_name(
        json_path,
        payload.get("name"),
        payload.get("preset_index"),
        prefer_filename_index=prefer_filename_index,
        prefer_filename_name=prefer_filename_name,
    )
    if index is None:
        return None

    description = payload.get("description") or "Imported preset"
    starting_view = None
    if "starting_view" in payload:
        from core.settings.visualizer_view_orbit import validate_visualizer_starting_view
        starting_view = validate_visualizer_starting_view(mode, payload["starting_view"])
    preset = VisualizerPreset(name=name, description=description, settings=combined,
                             starting_view=starting_view)
    return index, preset


def _filter_settings_for_mode(mode: str, sv_settings: Mapping[str, Any]) -> Dict[str, Any]:
    prefixes = MODE_KEY_PREFIXES.get(mode, [])
    filtered: Dict[str, Any] = {}

    for key, value in sv_settings.items():
        if key == "mode":
            # Force the active mode later, regardless of the payload value.
            continue
        if key in get_visualizer_view_pose_keys(mode):
            continue
        if any(key.startswith(prefix) for prefix in prefixes):
            filtered[key] = value
        elif key in GLOBAL_ALLOWED_KEYS:
            filtered[key] = value
        elif key in LEGACY_GLOBAL_SHARED_VISUAL_KEYS:
            # Legacy curated payloads may still carry shared-authored bar styling.
            # Keep those long enough for canonical mode-payload normalization to
            # promote them into {mode}_bar_* keys instead of silently dropping
            # the authored colors on load/repair.
            filtered[key] = value
    # Ensure presets never flip the visualizer mode when applied.
    filtered["mode"] = mode
    # Every preset/save/repair path shares forward retirement. Mode prefixes
    # cannot retain a removed authority (e.g. framed scene overflow).
    from core.settings.visualizer_retired_modes import strip_retired_visualizer_settings
    return strip_retired_visualizer_settings(filtered)


def _migrate_preset_settings(mode: str, settings: Dict[str, Any]) -> Dict[str, Any]:
    """Apply forward-migrations for removed/renamed settings keys."""
    if mode == "extruded_bubble":
        from core.settings.visualizer_settings_contract import migrate_extruded_bubble_ray_controls
        settings = migrate_extruded_bubble_ray_controls(settings)
    if mode == "shockwave_grid":
        from core.settings.visualizer_settings_contract import migrate_retired_neon_surface_style
        settings = migrate_retired_neon_surface_style(settings)
    if mode == "sphere":
        settings = migrate_legacy_sphere_finish_keys(settings)
        settings = migrate_legacy_sphere_control_keys(settings)

    # Collapse accidental double-prefixed keys that older repair/tooling flows
    # allowed through.
    for _prefix in MODE_KEY_PREFIXES.get(mode, [""]):
        if not _prefix:
            continue
        _double_prefix = f"{_prefix}{_prefix}"
        for key in list(settings.keys()):
            if not key.startswith(_double_prefix):
                continue
            normalized = f"{_prefix}{key[len(_double_prefix):]}"
            if normalized not in settings:
                settings[normalized] = settings[key]
            settings.pop(key, None)

    # spectrum_bar_profile → removed (curved is now always-on, shaping is parameterized)
    if mode == "spectrum":
        settings.pop("spectrum_bar_profile", None)
        settings.pop("spectrum_curved_profile", None)
        if "spectrum_render_mode" not in settings:
            if "spectrum_single_piece" in settings:
                settings["spectrum_render_mode"] = (
                    "bars" if bool(settings.get("spectrum_single_piece")) else "segment"
                )
            else:
                settings["spectrum_render_mode"] = require_canonical_default(
                    "widgets.spotify_visualizer.spectrum_render_mode"
                )
        else:
            settings["spectrum_render_mode"] = normalize_spectrum_render_mode(
                settings.get("spectrum_render_mode"),
                str(require_canonical_default(
                    "widgets.spotify_visualizer.spectrum_render_mode"
                )),
            )

        if "spectrum_unique_colors" not in settings:
            if "spectrum_rainbow_per_bar" in settings:
                settings["spectrum_unique_colors"] = bool(settings.get("spectrum_rainbow_per_bar"))
            elif "rainbow_per_bar" in settings:
                settings["spectrum_unique_colors"] = bool(settings.get("rainbow_per_bar"))
            else:
                settings["spectrum_unique_colors"] = require_canonical_default(
                    "widgets.spotify_visualizer.spectrum_unique_colors"
                )

        settings.pop("spectrum_single_piece", None)
        settings.pop("spectrum_rainbow_per_bar", None)
        settings.pop("rainbow_per_bar", None)
        settings.pop("spectrum_vocal_position", None)
        _shape_default_keys = (
            "spectrum_lane_strengths_mirrored",
            "spectrum_lane_strengths_linear",
            "spectrum_wave_amplitude",
            "spectrum_profile_floor",
            "spectrum_glow_enabled",
            "spectrum_glow_intensity",
            "spectrum_glow_color",
            "spectrum_mirrored",
            "spectrum_shape_nodes",
        )
        for _sk in _shape_default_keys:
            if _sk not in settings:
                settings[_sk] = require_canonical_default(
                    f"widgets.spotify_visualizer.{_sk}"
                )
        settings.pop("spectrum_bass_emphasis", None)
        settings.pop("spectrum_mid_suppression", None)
    # rainbow_enabled / rainbow_speed → per-mode keys for modes that actually
    # own the shared Rainbow product surface. Experimental modes may opt out in
    # their descriptor; never synthesize persisted keys that the canonical
    # schema/defaults intentionally do not contain.
    rainbow_keys = get_owned_mode_setting_keys(mode, "rainbow")
    if rainbow_keys:
        _pm_re_key = rainbow_keys["rainbow_enabled"]
        _pm_rs_key = rainbow_keys["rainbow_speed"]
        if "rainbow_enabled" in settings and _pm_re_key not in settings:
            settings[_pm_re_key] = settings["rainbow_enabled"]
        if "rainbow_speed" in settings and _pm_rs_key not in settings:
            settings[_pm_rs_key] = settings["rainbow_speed"]
    settings.pop("rainbow_enabled", None)
    settings.pop("rainbow_speed", None)

    return settings


def _load_snapshot_presets(mode: str) -> Dict[int, VisualizerPreset]:
    folder = _snapshot_presets_root()
    if not folder.exists() or not folder.is_dir():
        return {}

    overrides: Dict[int, VisualizerPreset] = {}
    for json_path in sorted(folder.glob("*.json")):
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as exc:  # pragma: no cover - logged for debugging only
            logger.warning("[VIS_PRESETS] Failed to parse snapshot %s: %s", json_path.name, exc)
            continue

        if not isinstance(payload, Mapping):
            continue
        if not _is_explicit_snapshot_override(payload, mode):
            continue

        try:
            parsed = _parse_preset_payload(json_path, payload, mode)
        except Exception as exc:
            logger.warning(
                "[VIS_PRESETS] Failed to load snapshot override %s for %s: %s",
                json_path.name,
                mode,
                exc,
            )
            logger.debug("[VIS_PRESETS] Snapshot override load failure details", exc_info=True)
            continue
        if not parsed:
            continue
        index, preset = parsed
        overrides[index] = preset

    return overrides


def _load_mode_presets_from_disk(mode: str) -> Dict[int, VisualizerPreset]:
    """Load curated presets for *mode* from presets/visualizer_modes/<mode>."""
    folder = _presets_root() / mode
    if not folder.exists() or not folder.is_dir():
        return {}

    overrides: Dict[int, VisualizerPreset] = {}
    source_paths: Dict[int, Path] = {}
    unreadable = False
    for json_path in sorted(folder.glob("*.json")):
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except OSError as exc:
            # Held open by another process (an install, a scanner) or replaced while listed: not this file's
            # content. Skip it now; the folder is read again at the next open (state left unrecorded below).
            unreadable = True
            logger.warning("[VIS_PRESETS] Could not read %s right now: %s", json_path, exc)
            continue
        except Exception as exc:  # pragma: no cover - logged for debugging only
            logger.warning("[VIS_PRESETS] Failed to parse %s: %s", json_path, exc)
            continue

        try:
            parsed = _parse_preset_payload(
                json_path,
                payload,
                mode,
                prefer_filename_index=True,
                prefer_filename_name=True,
            )
        except Exception as exc:
            logger.warning(
                "[VIS_PRESETS] Failed to load curated preset %s for %s: %s",
                json_path.name,
                mode,
                exc,
            )
            logger.debug("[VIS_PRESETS] Curated preset load failure details", exc_info=True)
            continue
        if parsed:
            index, preset = parsed
            previous = source_paths.get(index)
            if previous is not None:
                logger.warning(
                    "[VIS_PRESETS] Duplicate curated slot for %s preset %d: %s overrides %s",
                    mode,
                    index + 1,
                    json_path.name,
                    previous.name,
                )
            overrides[index] = preset
            source_paths[index] = json_path
            continue

        logger.warning("[VIS_PRESETS] %s has no usable settings", json_path.name)

    _LOADED_SOURCE_PATHS[mode] = dict(source_paths)
    # A file that could not be read leaves the state unrecorded, so the next open reads the folder again.
    _LOADED_FOLDER_STATE[mode] = () if unreadable else _folder_state(folder)
    return overrides


def _folder_state(folder: Path) -> tuple:
    """What a mode's curated folder holds: each JSON file's name, size and modification time."""
    try:
        return tuple(sorted((path.name, path.stat().st_size, path.stat().st_mtime_ns)
                            for path in folder.glob("*.json")))
    except OSError:
        return ()


def reload_presets_if_changed(mode: str) -> bool:
    """Rebuild ``mode``'s catalogue when its folder no longer holds what was loaded (an install replaced the tree,
    another process saved or removed a preset). Reads the folder: the catalogue's disk owner runs it
    (``check_presets_on_disk``), never the GUI thread. Returns whether it reloaded."""
    if mode not in MODES:
        return False
    if _folder_state(_presets_root() / mode) == _LOADED_FOLDER_STATE.get(mode):
        return False
    logger.info("[VIS_PRESETS] %s presets changed on disk since they were loaded; reloading", mode)
    reload_presets(mode)
    return True


class _CatalogueDiskOwner:
    """The one thread that reads the preset folders once a process runs (Settings_Architecture_For_Growth.md,
    proposal 8: no disk on the GUI thread). Jobs run in order; the thread starts with the first job and waits on its
    queue between them (a daemon: nothing to stop at exit). A catalogue it replaces is a new list, so every result
    derived from the old one misses (``catalogue_token``)."""

    def __init__(self) -> None:
        self._jobs: "queue.SimpleQueue" = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def submit(self, job) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="SRPSSPresetCatalogue", daemon=True)
                self._thread.start()
        self._jobs.put(job)

    def wait_idle(self, timeout: float = 30.0) -> bool:
        """Every job submitted so far has run (tests and tools; the GUI never waits on it)."""
        done = threading.Event()
        self.submit(done.set)
        return done.wait(timeout)

    def _run(self) -> None:
        while True:
            job = self._jobs.get()
            try:
                job()
            except Exception:
                logger.exception("[VIS_PRESETS] Preset catalogue job failed")


_DISK_OWNER = _CatalogueDiskOwner()


def check_presets_on_disk(mode: str, on_reloaded=None) -> None:
    """Have the catalogue's disk owner compare ``mode``'s folder with what was loaded and reload the mode there when
    it changed (``reload_presets_if_changed``); ``on_reloaded()`` then runs, on the owner's thread. Where Settings and
    the Studio open a mode: the page opens on the catalogue already loaded and follows a change it reports."""
    def check() -> None:
        if reload_presets_if_changed(mode) and on_reloaded is not None:
            on_reloaded()
    _DISK_OWNER.submit(check)


def wait_for_preset_catalogue_disk_owner(timeout: float = 30.0) -> bool:
    """Every catalogue job submitted so far has run (tests and tools only)."""
    return _DISK_OWNER.wait_idle(timeout)


def replace_preset_from_saved_payload(mode: str, index: int, path: Path, payload: Mapping[str, Any],
                                      resolved: Mapping[str, Any]) -> bool:
    """After a preset file was written, make the catalogue hold that one preset as a full reload would, without
    reading the mode again. ``payload`` is what was written to ``path`` and ``resolved`` its
    :func:`resolve_preset_payload_settings` result. The list is replaced (not changed in place: ``catalogue_token``)
    and the recorded folder state follows that one file, so other changes in the folder still show at the next open.
    Returns False, with the catalogue untouched, when this cannot be exactly what a reload gives (the caller then
    reloads the mode): the slot is not the one the file loads as, a snapshot override exists, or the folder state
    is not recorded."""
    # Under the catalogue's build lock: a worker may be building this mode's list for the next click (Auditor, 19 Dec).
    with _BUILD_LOCK:
        presets = _PRESETS.get(mode)
        slots = _PRESET_SOURCE_SLOTS.get(mode, [])
        paths = _PRESET_SOURCE_PATHS.get(mode, [])
        state = _LOADED_FOLDER_STATE.get(mode)
        if (not presets or _is_unbuilt(mode) or not state or not 0 <= index < len(slots)
                or index >= len(paths) or paths[index] != path or index >= len(presets) - 1):
            return False
        try:
            if any(_snapshot_presets_root().glob("*.json")):
                return False
            parsed = _parse_preset_payload(path, payload, mode, prefer_filename_index=True, prefer_filename_name=True,
                                           resolved=resolved)
            entry = (path.name, path.stat().st_size, path.stat().st_mtime_ns)
        except Exception:
            return False
        if parsed is None or parsed[0] != slots[index]:
            return False
        rebuilt = list(presets)
        rebuilt[index] = parsed[1]
        _PRESETS[mode] = rebuilt
        _LOADED_FOLDER_STATE[mode] = tuple(sorted([item for item in state if item[0] != path.name] + [entry]))
        return True


class NoAuthoredPresets(RuntimeError):
    """A mode's curated folder holds no readable preset (missing, empty, or mid-replacement by an install)."""


def _rebuild_mode(mode: str) -> None:
    """Rebuild one mode's catalogue from disk. A rebuild that finds no readable preset keeps the catalogue already
    loaded (logged once) instead of failing the Settings page or Studio that asked: a folder can be briefly empty
    while an install replaces the tree (1C.1). A process that never loaded any preset still fails loudly."""
    previous = dict(_LOADED_SOURCE_PATHS.get(mode, {}))
    try:
        _PRESETS[mode] = _build_presets_for_mode(mode)
    except NoAuthoredPresets:
        if not _PRESET_SOURCE_PATHS.get(mode):
            raise
        _LOADED_SOURCE_PATHS[mode] = previous
        logger.warning("[VIS_PRESETS] %s has no readable presets in %s right now; keeping the %d already loaded",
                       mode, _presets_root() / mode, len(_PRESET_SOURCE_PATHS[mode]))


# One reentrant lock guards the check-and-build of a mode's catalogue (reads nest on one thread), and the build depth
# is per thread: a read on another thread must neither see this thread's build as its own nor skip its own.
_BUILD_LOCK = threading.RLock()
_BUILD_STATE = threading.local()    # .depth > 0 on a thread while it reads a mode's catalogue (the lender bridge stands aside)


def _catalogue_build_depth() -> int:
    return getattr(_BUILD_STATE, "depth", 0)


@contextlib.contextmanager
def _catalogue_build():
    """Preset payloads are being read (a mode's catalogue, or the shared tree's first bootstrap, which parses every
    shipped preset): no read inside it consults or builds another mode's catalogue."""
    _BUILD_STATE.depth = _catalogue_build_depth() + 1
    try:
        yield
    finally:
        _BUILD_STATE.depth -= 1


def _build_presets_for_mode(mode: str) -> List[VisualizerPreset]:
    with _catalogue_build():
        curated = _load_mode_presets_from_disk(mode)
        snapshot_overrides = _load_snapshot_presets(mode)
    logger.info(
        "[VIS_PRESETS] Build mode=%s curated_root=%s snapshot_root=%s curated_slots=%d snapshot_overrides=%d",
        mode,
        _presets_root(),
        _snapshot_presets_root(),
        len(curated),
        len(snapshot_overrides),
    )

    if not curated:
        raise NoAuthoredPresets(f"visualizer mode {mode!r} has no authored presets")

    # Authored slot numbers are stable ordering identities only. Users are free
    # to delete arbitrary preset files, so gaps such as [0, 1, 4] are valid.
    # Compact them into runtime slider positions without renaming/mutating files.
    authored_slots = sorted(curated)
    combined: Dict[int, VisualizerPreset] = dict(curated)
    for source_slot, override in snapshot_overrides.items():
        curated_base = combined.get(source_slot)
        if curated_base is None:
            logger.warning(
                "[VIS_PRESETS] Ignoring snapshot override for %s missing authored slot %d",
                mode,
                source_slot + 1,
            )
            continue
        combined[source_slot] = VisualizerPreset(
            name=curated_base.name,
            description=curated_base.description,
            settings=dict(override.settings),
            starting_view=deepcopy(override.starting_view if override.starting_view is not None
                                   else curated_base.starting_view),
        )

    source_paths = _LOADED_SOURCE_PATHS.get(mode, {})
    _PRESET_SOURCE_SLOTS[mode] = list(authored_slots)
    _PRESET_SOURCE_PATHS[mode] = [
        source_paths[source_slot]
        for source_slot in authored_slots
        if source_slot in source_paths
    ]

    presets = [combined[source_slot] for source_slot in authored_slots]
    presets.append(_custom_preset())
    return presets


# A mode's catalogue is read when the mode is first asked for (``get_presets``), never at import: the engine worker
# answered its first configure 3.3 s late because every mode was read at import. Until then its ``_PRESETS`` entry is
# the Custom-only seed above (a list of one stable identity); a read catalogue always holds an authored preset beside
# Custom, so "unbuilt" is read off the list itself. Importing never fails on a mode whose folder holds no readable
# preset either (a failed import made the first open of Spectrum fail and the second, a fresh import, work: 1C.1):
# that mode keeps its seed and is read again on its next use.
#
# A read made while a catalogue is being built never starts another build: normalising a preset payload asks every
# other mode for its Custom index (the settings model's per-mode preset indices), and building those on the way
# read all nine modes on the first lookup. Such a read sees the other mode's current list, its seed while unbuilt,
# as the import-time loop's later modes did.


def _is_unbuilt(mode: str) -> bool:
    presets = _PRESETS.get(mode)
    return presets is not None and len(presets) == 1 and _catalogue_build_depth() == 0


def get_presets(mode: str) -> List[VisualizerPreset]:
    """Return the authored preset list for *mode* plus trailing Custom.

    The first call for a mode reads its folder (and only that mode's). A mode whose folder holds no readable
    preset raises :class:`NoAuthoredPresets` (nothing is cached as a failure: the next call reads again)."""
    with _BUILD_LOCK:
        if _is_unbuilt(mode):
            _rebuild_mode(mode)
        try:
            return _PRESETS[mode]
        except KeyError as exc:
            raise KeyError(f"unknown visualizer preset mode: {mode!r}") from exc


def catalogue_token() -> tuple:
    """Every mode's loaded preset list, in mode order: compared by identity, it says whether any catalogue changed.

    An unbuilt mode holds its Custom-only seed list, so it never changes the token on its own; its first read
    replaces the seed. A build or reload of a mode replaces its list (``_rebuild_mode``, a Studio save's reload, a
    mode's first read); nothing changes a loaded list or its presets in place. Holding the lists keeps their identities unique.
    Results derived from the catalogue (``visualizer_mode_activation``) hold while the token is the same."""
    return tuple(_PRESETS.get(mode) for mode in MODES)


def get_preset_file_path(mode: str, preset_index: int) -> Path | None:
    """Return the authored JSON one compact runtime preset position was loaded from: the catalogue's record, never
    looked up on disk (every activation asks, on the GUI thread too: proposal 8). A file removed or replaced since the
    load is the catalogue's change check to find (``check_presets_on_disk``); a writer reading it meets the missing
    file itself."""
    custom_idx = get_custom_preset_index(mode)
    if preset_index >= custom_idx or preset_index < 0:
        return None
    paths = _PRESET_SOURCE_PATHS.get(mode, [])
    if preset_index < len(paths):
        return paths[preset_index]
    return None


def get_next_visualizer_preset_ordinal(mode: str) -> int:
    """Return a collision-free 1-based authored slot number for Save-As.

    Runtime slider positions are compact, while authored slot numbers may have
    gaps. New presets therefore append after the highest existing authored slot
    rather than assuming ``Custom``'s runtime index is also a file ordinal.
    """
    if _is_unbuilt(mode):
        try:
            get_presets(mode)           # the authored slots are known once the mode is read
        except NoAuthoredPresets:
            return 1
    slots = _PRESET_SOURCE_SLOTS.get(mode, [])
    if not slots:
        return 1
    return max(slots) + 2


def get_loaded_preset_names(mode: str) -> List[str]:
    """The display names of the list *mode* holds now, read without building it: an unbuilt mode answers its
    Custom-only seed. A key for results derived from the catalogue (``catalogue_state``): a mode's first read
    replaces its seed (a built mode always holds an authored preset beside Custom), so the key changes then."""
    return [p.name for p in _PRESETS.get(mode, ())]


def get_preset_names(mode: str) -> List[str]:
    """Return display names for the mode's presets."""
    return [p.name for p in get_presets(mode)]


def get_preset_count(mode: str) -> int:
    """Return the number of presets (including Custom) for *mode*."""
    return len(get_presets(mode))


def get_custom_preset_index(mode: str) -> int:
    """Return the trailing Custom index for *mode*."""
    return max(0, len(get_presets(mode)) - 1)


def reload_presets(mode: str | None = None) -> None:
    """Reload curated preset metadata from disk.

    Args:
        mode: When provided, only rebuild presets for that visualizer mode.
            When ``None`` (default) every mode is refreshed.
    """
    # Under the catalogue's build lock: a worker may be building a mode's list for the next click (Auditor, 19 Dec).
    with _BUILD_LOCK:
        if mode is not None:
            if mode not in MODES:
                return
            _rebuild_mode(mode)
            return

        for _mode in MODES:
            _rebuild_mode(_mode)


def get_active_preset_index(settings: "SettingsManager", mode: str) -> int:
    """Read the active preset index for *mode* from settings (0-based)."""
    from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY

    prefix = "widgets.spotify_visualizer"
    key = f"{prefix}.{get_preset_key(mode)}"
    references = f"{prefix}.{PRESET_REFERENCES_KEY}"
    # The preset references too: after a catalogue change they say where the chosen preset now sits.
    return resolve_preset_index_from_mapping(
        mode,
        {key: settings.get(key, None), references: settings.get(references, None)},
        prefix=prefix,
    )


def set_active_preset_index(settings: "SettingsManager", mode: str, index: int) -> None:
    """Persist the active preset index for *mode*."""
    key = f"widgets.spotify_visualizer.{get_preset_key(mode)}"
    custom_idx = get_custom_preset_index(mode)
    settings.set(key, max(0, min(custom_idx, index)))


def is_custom_preset(settings: "SettingsManager", mode: str) -> bool:
    """True if the active preset for *mode* is Custom (last index)."""
    return get_active_preset_index(settings, mode) == get_custom_preset_index(mode)


def get_preset_settings(mode: str, index: int) -> Dict[str, Any]:
    """Return the settings dict for a specific preset.

    For non-custom presets, this is the curated override dict (empty = defaults).
    For Custom, this returns empty — the actual custom values live in the
    normal settings keys and are loaded by the existing 8-layer pipeline.
    """
    presets = get_presets(mode)
    if not 0 <= index < len(presets):
        raise IndexError(f"visualizer preset index out of range for {mode}: {index}")
    # Old curated JSON may carry tilt/turn: treat it as inert legacy metadata.
    # Artwork never supplies live pose leaves. Optional starting_view metadata
    # enters only through the explicit selection/absent-view activation seam.
    view_keys = frozenset(get_visualizer_view_pose_keys(mode))
    return {key: deepcopy(value) for key, value in presets[index].settings.items()
            if key not in view_keys}


def apply_preset_starting_view(mode: str, index: int, config: Dict[str, Any], *,
                               custom: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    """Seed the ONE live pose on explicit preset selection, never ordinary hydration.

    Missing optional metadata selects canonical mode defaults. ``custom`` is the Custom slot's cache entry: with a
    camera of its own (``custom_slot_home``) selecting Custom seeds that. Custom without one, and modes without a
    camera, preserve the current view. Nothing is cached or written here.
    """
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
    if not get_visualizer_mode_descriptor(mode).view_orbit_settings:
        return config
    if index == get_custom_preset_index(mode) and custom_slot_home(mode, custom) is None:
        return config
    from core.settings.visualizer_view_orbit import resolve_visualizer_view_orbit
    from core.settings.framed_camera import home_view
    if not 0 <= index < get_preset_count(mode):
        raise IndexError(f"visualizer preset index out of range for {mode}: {index}")
    # The same home record Reset Camera returns to: pose, lens and eye offset from one owner.
    camera = home_view(mode, index, custom=custom)
    pose_keys = frozenset(get_visualizer_view_pose_keys(mode))
    seeded = resolve_visualizer_view_orbit(
        config, {}, mode=mode, values={key: value for key, value in camera.items() if key in pose_keys})[0]
    for key, value in camera.items():
        if key not in pose_keys:
            seeded[key] = deepcopy(value)
    return seeded


def apply_preset_to_config(mode: str, index: int, config: Dict[str, Any]) -> Dict[str, Any]:
    """Apply preset settings to a config dict using authoritative REPLACE semantics.

    For non-custom presets, all mode-specific keys are cleared first, then the
    preset's settings are applied. This ensures custom settings cannot persist
    when loading a curated preset.

    For Custom (last index), *config* is returned unchanged (user's saved values
    are already in it).

    Returns the config dict with preset applied.
    """
    if index == get_custom_preset_index(mode):
        # Custom — don't override anything
        return config

    preset_settings = get_preset_settings(mode, index)
    if not preset_settings:
        # Empty preset settings = use defaults (no override needed)
        return config

    # Use the same CLEAR-then-APPLY pattern as restore_visualizer_snapshot()
    # to ensure mode-specific keys are fully replaced, not merged
    prefixes = MODE_KEY_PREFIXES.get(mode, [])
    cleaned = dict(config)

    # Framed translation is saved by the live-view owner too. Ordinary hydration must not replace a
    # camera flown away from its preset home; explicit selection seeds it in apply_preset_starting_view.
    from core.settings.framed_camera import spec_for_mode
    camera = spec_for_mode(mode)
    position_key = camera.key("camera_position") if camera is not None else None
    # First: CLEAR mode-owned preset keys, never persistent view pose.
    view_keys = frozenset((*get_visualizer_view_pose_keys(mode), position_key))
    for key in list(cleaned.keys()):
        if key in view_keys or key in preset_settings:
            continue
        if _is_key_for_mode(key, prefixes):
            cleaned.pop(key, None)
    
    # Then: APPLY preset settings
    for key, value in preset_settings.items():
        if key == position_key and key in config:
            continue
        cleaned[key] = deepcopy(value)
    
    return cleaned


@dataclass(frozen=True)
class VisualizerPresetSelection:
    """One explicit preset selection's result (``select_visualizer_preset``)."""

    config: Dict[str, Any]
    #: The mode's new Custom cache entry, or None when the selection leaves the cache as it is.
    custom_entry: Dict[str, Any] | None
    #: Selecting Custom brought its stored values (or its camera) back.
    restored: bool


def select_visualizer_preset(
    mode: str,
    index: int,
    config: Mapping[str, Any],
    *,
    source_index: int,
    custom_entry: Any = None,
    live_config: Mapping[str, Any] | None = None,
    placed: bool = False,
) -> VisualizerPresetSelection:
    """The one preset switch of a mode's section: Settings' preset slider, the saver's preset step and its context
    menu's Select Preset all go through it. Neither input is changed.

    * Leaving Custom (``source_index`` is Custom) snapshots ``live_config`` (the values that show now) as Custom's cache
      entry, keeping the slot's camera.
    * Selecting Custom restores its cache entry ``custom_entry`` and its camera; with ``placed`` (Move To Custom from a
      curated preset) Custom is made from ``live_config`` with the view it has now, and nothing is restored.
    * Selecting a curated preset applies it with REPLACE semantics (``apply_preset_to_config`` then
      ``restore_visualizer_snapshot``), so no stale mode key survives, and seeds its starting view.
    """
    from core.settings.visualizer_view_orbit import custom_home_record

    custom_index = get_custom_preset_index(mode)
    preset_key = get_preset_key(mode)
    live = config if live_config is None else live_config
    selected = dict(config)
    new_entry: Dict[str, Any] | None = None
    restored = False
    if index == custom_index:
        if placed:
            new_entry = custom_slot_entry(mode, build_normalized_custom_snapshot(mode, live), custom_entry,
                                          home=custom_home_record(mode, live))
        elif isinstance(custom_entry, Mapping):
            restored = restore_visualizer_snapshot(mode, selected, custom_entry)
            seeded = apply_preset_starting_view(mode, custom_index, selected, custom=custom_entry)
            if seeded is not selected and seeded != selected:
                selected.update(seeded)
                restored = True
        selected[preset_key] = custom_index
        return VisualizerPresetSelection(selected, new_entry, restored)

    if source_index == custom_index:
        new_entry = custom_slot_entry(mode, build_normalized_custom_snapshot(mode, live), custom_entry)
    working = dict(selected)
    working["mode"] = mode
    restore_visualizer_snapshot(mode, selected, apply_preset_to_config(mode, index, working))
    selected[preset_key] = index
    # Seeding here admits XYZ against the target's complete view: a later save boundary would clamp it against the
    # old orbit first.
    selected = apply_preset_starting_view(mode, index, selected)
    return VisualizerPresetSelection(selected, new_entry, restored)


def apply_lender_presets_to_config(
    mode: str,
    config: Dict[str, Any],
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, Any]:
    """Resolve the modes ``mode`` borrows from (its technical and shared-bar profile lenders)
    through their own active presets, exactly as each lender resolves when it is active.

    Without this a borrower read the lender's raw stored keys, or the lender's factory defaults
    where none were stored, whatever preset the lender showed.
    """
    from core.settings.visualizer_mode_registry import get_profile_lender_modes

    for lender in get_profile_lender_modes(mode):
        index = resolve_preset_index_from_mapping(lender, config, prefix=prefix)
        config = apply_preset_to_config(lender, index, config)
    return config


def switch_to_custom_if_needed(settings: "SettingsManager", mode: str) -> bool:
    """If the active preset is NOT Custom, switch to Custom.

    Called when the user modifies a setting while Advanced is shown.
    Returns True if a switch occurred.
    """
    if is_custom_preset(settings, mode):
        return False
    set_active_preset_index(settings, mode, get_custom_preset_index(mode))
    logger.debug("[VIS_PRESETS] Auto-switched %s to Custom preset", mode)
    return True
