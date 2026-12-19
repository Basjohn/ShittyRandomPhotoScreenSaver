"""Canonical normalization helpers for visualizer section mappings."""
from __future__ import annotations

from copy import deepcopy
import threading
from typing import Any, Dict, Mapping

from core.logging.logger import get_logger
from core.settings.default_contract import require_canonical_default
from core.settings.models import SpotifyVisualizerSettings
from core.settings.stored_values import changed_keys, same_stored_value
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    coerce_visualizer_mode_id,
    get_setting_prefixes,
    get_owned_mode_setting_keys,
    mode_has_rainbow_controls,
    migrate_legacy_enabled_modes_to_activation,
)
from core.settings.visualizer_retired_modes import strip_retired_visualizer_settings
from core.settings.visualizer_settings_contract import (
    migrate_legacy_global_visual_keys,
    migrate_profile_lender_owned_settings,
    migrate_legacy_sphere_finish_keys,
    migrate_legacy_sphere_control_keys,
    strip_legacy_global_technical_keys,
)

_PREFIX = "widgets.spotify_visualizer"
logger = get_logger(__name__)
_TECHNICAL_GLOBAL_KEYS = frozenset(
    {
        "adaptive_sensitivity",
        "agc_strength",
        "audio_block_size",
        "bar_count",
        "dynamic_floor",
        "dynamic_range_enabled",
        "input_gain",
        "kick_lane_gain",
        "manual_floor",
        "sensitivity",
        "transient_clamp",
        "transient_pulse_gain",
    }
)
_RETIRED_AUTHORED_SHARED_VISUAL_KEYS = frozenset(
    {
        "bar_fill_color",
        "bar_border_color",
        "bar_border_opacity",
    }
)
RETIRED_AUTHORED_TECH_SUFFIXES = frozenset({"energy_boost", "use_raw_energy"})
_RETIRED_AUTHORED_TECH_SUFFIXES = RETIRED_AUTHORED_TECH_SUFFIXES

_RETIRED_GROWTH_KEYS = frozenset(
    {
        "spectrum_growth",
        "osc_growth",
        "bubble_growth",
        "devcurve_growth",
    }
)
_RETIRED_AUTHORED_GLOBAL_VISUAL_KEYS = frozenset(
    {
        "ghosting_enabled",
        "ghost_alpha",
        "ghost_decay",
    }
)

def migrate_legacy_visualizer_mode_activation_schema(
    data: Mapping[str, Any],
    *,
    prefix: str = _PREFIX,
) -> Dict[str, Any]:
    """Forward-migrate retired ``enabled_modes`` into ``mode_activation``.

    This is the *only* compatibility reader for the retired persisted list. It
    removes the legacy key immediately. When old state is actually relied upon
    to construct current activation, emit a warning so field/test feedback tells
    us whether the temporary seam can be retired safely.
    """

    migrated = dict(data)
    legacy_plain = "enabled_modes"
    legacy_dotted = f"{prefix}.enabled_modes"
    current_plain = "mode_activation"
    current_dotted = f"{prefix}.mode_activation"
    legacy_present = legacy_plain in migrated or legacy_dotted in migrated
    if not legacy_present:
        return migrated

    current_present = current_plain in migrated or current_dotted in migrated
    if not current_present:
        legacy_value = (
            migrated.get(legacy_plain)
            if legacy_plain in migrated
            else migrated.get(legacy_dotted)
        )
        activation = migrate_legacy_enabled_modes_to_activation(legacy_value)
        if legacy_plain in migrated:
            migrated[current_plain] = activation
        else:
            migrated[current_dotted] = activation
        logger.warning(
            "[VIS_MODE_ACTIVATION][LEGACY] Retired enabled_modes was relied on; "
            "migrated immediately to mode_activation and removed old key"
        )
    else:
        logger.info(
            "[VIS_MODE_ACTIVATION][LEGACY] Dropping redundant enabled_modes because "
            "current mode_activation is already present"
        )

    migrated.pop(legacy_plain, None)
    migrated.pop(legacy_dotted, None)
    return migrated

def _forward_migrate_alias_keys(
    data: Mapping[str, Any],
    *,
    prefix: str,
) -> Dict[str, Any]:
    """Rewrite retired visualizer aliases to their canonical modern keys.

    This is the forward-only migration seam for persisted/live settings.
    We upgrade the mapping once here and keep leaf/runtime call sites free of
    legacy alias reads.
    """
    migrated = dict(data)

    # The last alias (osc_sensitivity) went with the Oscilloscope rework: retired, not renamed.
    alias_pairs: tuple[tuple[str, str], ...] = ()

    for alias_key, canonical_key in alias_pairs:
        plain_alias_present = alias_key in migrated
        dotted_alias_key = f"{prefix}.{alias_key}"
        dotted_alias_present = dotted_alias_key in migrated
        if not plain_alias_present and not dotted_alias_present:
            continue

        plain_canonical_key = canonical_key
        dotted_canonical_key = f"{prefix}.{canonical_key}"
        alias_value = (
            migrated.get(alias_key)
            if plain_alias_present
            else migrated.get(dotted_alias_key)
        )

        if plain_canonical_key not in migrated and dotted_canonical_key not in migrated:
            if plain_alias_present:
                migrated[plain_canonical_key] = alias_value
            else:
                migrated[dotted_canonical_key] = alias_value

        migrated.pop(alias_key, None)
        migrated.pop(dotted_alias_key, None)

    return migrated


def _lookup_scoped_value(
    data: Mapping[str, Any],
    key: str,
    *,
    prefix: str,
) -> Any:
    if key in data:
        return data.get(key)
    dotted = f"{prefix}.{key}"
    if dotted in data:
        return data.get(dotted)
    return None


#: The legacy shared Rainbow keys of a canonical section: mirrors of the active mode's own Rainbow keys, written by
#: every normalisation (the model reads ``<mode prefix>rainbow_*``, never these, and ``_resolve_per_mode_rainbow_mapping``
#: takes the mirror from the model's output). No normalisation reads them back from its input, so with ``mode`` they
#: are the section keys a mode write changes that no activation depends on (``visualizer_mode_activation``).
ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS: tuple[str, ...] = ("rainbow_enabled", "rainbow_speed")


def _resolve_per_mode_rainbow_mapping(
    data: Mapping[str, Any],
    normalized: Dict[str, Any],
    *,
    prefix: str,
) -> Dict[str, Any]:
    active_mode = str(normalized["mode"])
    global_enabled = bool(normalized["rainbow_enabled"])
    global_speed = float(normalized["rainbow_speed"])

    for mode in VISUALIZER_MODE_IDS:
        rainbow_keys = get_owned_mode_setting_keys(mode, "rainbow")
        if not rainbow_keys:
            continue
        enabled_key = rainbow_keys["rainbow_enabled"]
        speed_key = rainbow_keys["rainbow_speed"]
        enabled_value = None
        speed_value = None
        for setting_prefix in get_setting_prefixes(mode):
            enabled_value = _lookup_scoped_value(data, f"{setting_prefix}rainbow_enabled", prefix=prefix)
            if enabled_value is not None:
                break
        for setting_prefix in get_setting_prefixes(mode):
            speed_value = _lookup_scoped_value(data, f"{setting_prefix}rainbow_speed", prefix=prefix)
            if speed_value is not None:
                break

        enabled_default = require_canonical_default(f"{prefix}.{enabled_key}")
        speed_default = require_canonical_default(f"{prefix}.{speed_key}")
        if enabled_value is None:
            # A legacy shared Rainbow value belonged to the then-active mode;
            # inactive modes inherit their own canonical baseline instead of a
            # hard-coded secondary default.
            enabled_value = global_enabled if mode == active_mode else enabled_default
        if speed_value is None:
            speed_value = global_speed if mode == active_mode else speed_default

        normalized[enabled_key] = bool(enabled_value)
        try:
            normalized[speed_key] = float(speed_value)
        except (TypeError, ValueError):
            normalized[speed_key] = float(speed_default)

    return normalized


# The normaliser's last few outputs, per (prefix, overlay, index resolution) and preset catalogue. The normaliser is
# idempotent without the preset overlay (R-212; proven per mode in tests/test_visualizer_canonical_outputs.py; with the
# overlay it is not, so overlay passes are never remembered), so an input equal to one of them,
# value for value and type for type, is already canonical: it costs a comparison and a copy, not a rebuild (a preset
# click re-normalised its canonical section in the activation twice more, 18 Dec). Poison-proof by construction:
# only the normaliser's own outputs are kept, each as a private deep copy taken before anyone sees the result; a hit
# hands out a fresh deep copy; a catalogue that changed during the pass stores nothing; a catalogue that changed
# since misses; the comparison is type-strict (``same_stored_value``), so a retyped or nested edit misses.
_CANONICAL_OUTPUTS: list[tuple[tuple, Any, int, Dict[str, Any]]] = []
_SIGNATURE_SCALARS = (bool, int, float, str, type(None))
_CANONICAL_OUTPUTS_SIZE = 4
_CANONICAL_OUTPUTS_LOCK = threading.Lock()
# The same for mode payloads (``normalize_visualizer_mode_payload``, idempotent for every mode: proven in
# tests/test_visualizer_canonical_outputs.py), two per mode, apart from the sections so the section passes between a
# step's preparation and its click never evict them: a mode's first preset step seeds its Custom snapshot on the worker
# and the click's completion normalises the same snapshot again (19 Dec side defect: one pass and one model build at
# the click's write, on the GUI thread).
_CANONICAL_PAYLOADS: list[tuple[tuple, Any, int, Dict[str, Any]]] = []
_CANONICAL_PAYLOADS_SIZE = 2 * len(VISUALIZER_MODE_IDS)


def _same_section(data: Mapping[str, Any], known: Mapping[str, Any]) -> bool:
    if type(data) is not dict or data.keys() != known.keys():
        return False
    for key, value in data.items():
        other = known[key]
        if value is not other and not same_stored_value(value, other):
            return False
    return True


def same_canonical_section(data: Mapping[str, Any], canonical: Mapping[str, Any]) -> bool:
    """Whether ``data`` is ``canonical`` value for value and type for type (a plain dict with the same keys)."""
    return type(canonical) is dict and _same_section(data, canonical)


def _scalar_signature(data: Mapping[str, Any]) -> int:
    """A cheap first test before a full comparison: the scalar values with their keys and types (a preset step
    changes at least its preset index). Equal sections always share it; a full comparison still decides."""
    return hash(tuple((key, type(value), value) for key, value in data.items() if type(value) in _SIGNATURE_SCALARS))


def _known_canonical(params: tuple, catalogue: Any, data: Mapping[str, Any], *,
                     outputs: list | None = None) -> Dict[str, Any] | None:
    if type(data) is not dict:
        return None
    signature = _scalar_signature(data)
    with _CANONICAL_OUTPUTS_LOCK:
        candidates = [output for key, state, sign, output in (_CANONICAL_OUTPUTS if outputs is None else outputs)
                      if sign == signature and key == params and state == catalogue]
    for output in reversed(candidates):
        if _same_section(data, output):
            return deepcopy(output)
    return None


def _remember_canonical(params: tuple, catalogue: Any, output: Mapping[str, Any], *,
                        outputs: list | None = None) -> None:
    private = deepcopy(dict(output))
    signature = _scalar_signature(private)
    kept, size = ((_CANONICAL_OUTPUTS, _CANONICAL_OUTPUTS_SIZE) if outputs is None
                  else (outputs, _CANONICAL_PAYLOADS_SIZE))
    with _CANONICAL_OUTPUTS_LOCK:
        kept.append((params, catalogue, signature, private))
        del kept[:-size]


def forget_canonical_visualizer_sections() -> None:
    """Drop every remembered output (tests that change what normalisation reads, e.g. canonical defaults)."""
    with _CANONICAL_OUTPUTS_LOCK:
        _CANONICAL_OUTPUTS.clear()
        _CANONICAL_PAYLOADS.clear()


def _catalogue_or_none() -> Any:
    try:
        from core.settings.visualizer_preset_indices import catalogue_state
        return catalogue_state()
    except Exception:
        return None


def normalize_visualizer_section_mapping(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = _PREFIX,
    apply_preset_overlay: bool = False,
    resolve_preset_indices: bool = True,
) -> Dict[str, Any]:
    """Return a canonical spotify_visualizer section mapping (the caller's own, nested values included).

    Unknown/obsolete keys are intentionally dropped so reset/import/export and
    repair-style flows all converge on the same persisted schema. An input that is
    one of the last outputs (same parameters and preset catalogue) is returned as a
    copy of it without a rebuild (``_CANONICAL_OUTPUTS``).
    """
    if not isinstance(data, Mapping):
        return {}
    params = (prefix, bool(apply_preset_overlay), bool(resolve_preset_indices))
    # Only where idempotence is proven for every mode: the preset overlay is not (Bubble's section changes when
    # normalised twice with it), so overlay passes are never remembered.
    catalogue = None if apply_preset_overlay else _catalogue_or_none()
    if catalogue is not None:
        known = _known_canonical(params, catalogue, data)
        if known is not None:
            return known
    result = _normalize_visualizer_section_whole(
        data, prefix=prefix, apply_preset_overlay=apply_preset_overlay,
        resolve_preset_indices=resolve_preset_indices)
    if catalogue is not None and _catalogue_or_none() == catalogue:
        _remember_canonical(params, catalogue, result)
    return result


def _normalize_visualizer_section_whole(
    data: Mapping[str, Any],
    *,
    prefix: str,
    apply_preset_overlay: bool,
    resolve_preset_indices: bool,
) -> Dict[str, Any]:

    migrated = migrate_legacy_visualizer_mode_activation_schema(data, prefix=prefix)
    migrated = migrate_legacy_sphere_finish_keys(migrated, prefix=prefix)
    migrated = migrate_legacy_sphere_control_keys(migrated, prefix=prefix)
    from core.settings.visualizer_settings_contract import migrate_extruded_bubble_ray_controls
    migrated = migrate_extruded_bubble_ray_controls(migrated, prefix=prefix)
    migrated = strip_retired_visualizer_settings(migrated, prefix=prefix)
    # Per-mode card-height growth was pre-Quick geometry state. The current
    # retained geometry contract is viewport/aspect driven; strip shipped
    # growth leaves once here instead of teaching every consumer about them.
    migrated = dict(migrated)
    for retired_key in _RETIRED_GROWTH_KEYS:
        migrated.pop(retired_key, None)
        migrated.pop(f"{prefix}.{retired_key}", None)
    migrated = _forward_migrate_alias_keys(migrated, prefix=prefix)
    from core.settings.visualizer_settings_contract import migrate_retired_neon_surface_style
    migrated = migrate_retired_neon_surface_style(migrated, prefix=prefix)
    migrated = strip_legacy_global_technical_keys(migrated, prefix=prefix)
    migrated = migrate_legacy_global_visual_keys(migrated, prefix=prefix)
    migrated = migrate_profile_lender_owned_settings(migrated, prefix=prefix)

    model = SpotifyVisualizerSettings.from_mapping(
        migrated,
        prefix=prefix,
        apply_preset_overlay=apply_preset_overlay,
        resolve_preset_indices=resolve_preset_indices,
    )
    dotted = model.to_dict(prefix=prefix)
    prefix_with_sep = f"{prefix}."
    normalized: Dict[str, Any] = {}
    for key, value in dotted.items():
        if not key.startswith(prefix_with_sep):
            continue
        normalized[key[len(prefix_with_sep):]] = deepcopy(value)
    normalized = _resolve_per_mode_rainbow_mapping(migrated, normalized, prefix=prefix)
    return strip_retired_visualizer_settings(normalized, prefix=prefix)


_same_stored_value = same_stored_value


def normalize_visualizer_section_from_canonical(
    base_in: Mapping[str, Any],
    base_out: Mapping[str, Any],
    incoming: Mapping[str, Any],
    *,
    prefix: str = _PREFIX,
) -> Dict[str, Any] | None:
    """``normalize_visualizer_section_mapping(incoming)`` from a known pair, or None when it cannot be derived.

    ``base_out`` is the normalisation of ``base_in`` (same preset catalogue). When ``incoming`` holds the same keys
    as ``base_in`` and differs only in key-local settings (the widget's outer route), its normalisation is
    ``base_out`` with those values coerced: nothing else reads them (``KEY_LOCAL_VISUALIZER_SETTINGS``). Any other
    difference returns None and the caller normalises the whole section.

    The result shares ``base_out``'s values (pass a ``base_out`` nothing changes in place: a stored or private
    canonical section). Only the values of ``incoming`` that are not ``base_in``'s own objects are looked at, so an
    ``incoming`` built from the stored section's own values (``SettingsManager.get_widgets_map_to_write``) costs
    what changed, not a walk of the section.
    """
    from core.settings.models._spotify_visualizer import (
        KEY_LOCAL_VISUALIZER_SETTINGS,
        normalize_key_local_visualizer_value,
    )

    if not isinstance(incoming, Mapping) or incoming.keys() != base_in.keys():
        return None
    candidates = (
        changed_keys(incoming, base_in)
        if type(incoming) is dict and type(base_in) is dict
        else list(incoming)
    )
    changed: list[str] = []
    for key in candidates:
        if same_stored_value(incoming[key], base_in[key]):
            continue
        if key not in KEY_LOCAL_VISUALIZER_SETTINGS:
            return None
        changed.append(key)
    if any(f"{prefix}.{key}" in incoming for key in changed):
        return None  # a dotted duplicate would shadow the plain key in the full normaliser
    normalized = dict(base_out)
    for key in changed:
        normalized[key] = normalize_key_local_visualizer_value(key, incoming[key])
    return normalized


def normalize_visualizer_mode_payload(
    mode: str,
    data: Mapping[str, Any] | None,
    *,
    prefix: str = _PREFIX,
) -> Dict[str, Any]:
    """Return a canonical mode-scoped payload for presets/custom snapshots.

    This keeps only mode-owned authored visual and technical controls. Widget
    admission, routing, and outer geometry stay in the live section and are not
    preset/Custom payload state. An input that is one of the last payloads it returned for the mode (same prefix
    and preset catalogue) is returned as a copy of it without a rebuild (``_CANONICAL_PAYLOADS``).
    """
    canonical_mode = coerce_visualizer_mode_id(mode)
    params = ("mode_payload", canonical_mode, prefix)
    catalogue = _catalogue_or_none() if isinstance(data, Mapping) else None
    if catalogue is not None:
        known = _known_canonical(params, catalogue, data, outputs=_CANONICAL_PAYLOADS)
        if known is not None:
            return known
    filtered = _normalize_visualizer_mode_payload_whole(canonical_mode, data, prefix=prefix)
    if filtered and catalogue is not None and _catalogue_or_none() == catalogue:
        _remember_canonical(params, catalogue, filtered, outputs=_CANONICAL_PAYLOADS)
    return filtered


def _normalize_visualizer_mode_payload_whole(
    canonical_mode: str,
    data: Mapping[str, Any] | None,
    *,
    prefix: str,
) -> Dict[str, Any]:
    normalized = normalize_visualizer_section_mapping(
        data,
        prefix=prefix,
        apply_preset_overlay=False,
        resolve_preset_indices=False,
    )
    if not normalized:
        return {}

    from core.settings.visualizer_presets import _filter_settings_for_mode

    filtered = _filter_settings_for_mode(canonical_mode, normalized)
    for key in _TECHNICAL_GLOBAL_KEYS:
        filtered.pop(key, None)
    for key in _RETIRED_AUTHORED_SHARED_VISUAL_KEYS:
        filtered.pop(key, None)
    for key in _RETIRED_AUTHORED_GLOBAL_VISUAL_KEYS:
        filtered.pop(key, None)
    for retired_suffix in _RETIRED_AUTHORED_TECH_SUFFIXES:
        filtered.pop(retired_suffix, None)
        filtered.pop(f"{canonical_mode}_{retired_suffix}", None)
    filtered["mode"] = canonical_mode
    return filtered
