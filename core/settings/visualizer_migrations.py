"""The one owner of forward migrations of Visualizer input (Settings_Architecture, proposal 5).

Old Visualizer input is migrated only where it enters: a stored profile at load
(``SettingsManager._migrate_visualizer_inputs_before_defaults``), an SST import (``normalize_sst_snapshot``), a preset
file (``resolve_preset_payload_settings``) and the frozen test and tool fixtures. The bridges keep their own homes
(``Docs/Architecture/Persisted_Input_Compatibility.md``); this module is their only caller and fixes their order.

Nothing after a load migrates. The normaliser (each slice's model, ``from_slice``; ``VisualizerSettings.from_mapping``)
refuses input that still holds anything a migration here reads (``LegacyVisualizerInput``), so a seam that forgets its
migration fails where it is, instead of a hot path migrating it quietly on every click. A key no migration knows is
still dropped by the normaliser: it carries nothing to lose.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any, Dict

from core.logging.logger import get_logger
from core.settings.bubble_gradient_semantics import (
    CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION,
    get_bubble_gradient_semantics_version,
    resolve_bubble_gradient_direction,
)
from core.settings.default_contract import require_canonical_default
from core.settings.normalization import normalize_bool
from core.settings.visualizer_mode_registry import (
    get_owned_mode_setting_keys,
    migrate_legacy_enabled_modes_to_activation,
)
from core.settings.visualizer_retired_modes import (
    RETIRED_VISUALIZER_KEYS,
    RETIRED_VISUALIZER_MODE_IDS,
    RETIRED_VISUALIZER_PREFIXES,
    SPLIT_VISUALIZER_KEYS,
    is_retired_visualizer_mode,
    strip_retired_visualizer_custom_cache,
    strip_retired_visualizer_settings,
)
from core.settings.visualizer_settings_contract import (
    LEGACY_GLOBAL_SHARED_VISUAL_KEYS,
    LEGACY_GLOBAL_TECHNICAL_KEYS,
    LEGACY_SPHERE_MATERIAL_NAMES,
    RETIRED_NEON_SURFACE_STYLES,
    migrate_extruded_bubble_ray_controls,
    migrate_legacy_global_visual_keys,
    migrate_legacy_sphere_control_keys,
    migrate_legacy_sphere_finish_keys,
    migrate_neon_experimental_catalog_selection,
    migrate_profile_lender_owned_settings,
    migrate_retired_neon_surface_style,
    normalize_spectrum_render_mode,
    repair_schema10_extruded_owned_profile,
    strip_legacy_global_technical_keys,
)

PREFIX = "widgets.spotify_visualizer"
logger = get_logger(__name__)

# Per-mode card-height growth was pre-Quick geometry state: the retained geometry contract is viewport/aspect driven.
# Dropped from a stored or imported section (a preset repair keeps what a preset authored; the loader drops it).
RETIRED_CARD_GROWTH_KEYS = frozenset({"spectrum_growth", "osc_growth", "bubble_growth", "devcurve_growth"})

# "Enable Visualizers", a second switch above the Visualizer's own ``enabled`` until 28 Dec 2026; the saver ran only with
# both on. It was on by default, so a profile without it had it on.
RETIRED_SECOND_SWITCH = "visualizers_enabled"


class LegacyVisualizerInput(ValueError):
    """Visualizer input reached a hot path still holding what a load migration reads (a seam skipped its migration)."""


def migrate_legacy_visualizer_mode_activation_schema(
    data: Mapping[str, Any],
    *,
    prefix: str = PREFIX,
) -> Dict[str, Any]:
    """Forward-migrate retired ``enabled_modes`` into ``mode_activation``.

    This is the *only* compatibility reader for the retired persisted list. It removes the legacy key immediately.
    When old state is actually relied upon to construct current activation, emit a warning so field/test feedback
    tells us whether the temporary seam can be retired safely.
    """
    migrated = dict(data)
    legacy_plain = "enabled_modes"
    legacy_dotted = f"{prefix}.enabled_modes"
    current_plain = "mode_activation"
    current_dotted = f"{prefix}.mode_activation"
    if legacy_plain not in migrated and legacy_dotted not in migrated:
        return migrated

    if current_plain not in migrated and current_dotted not in migrated:
        legacy_value = migrated.get(legacy_plain) if legacy_plain in migrated else migrated.get(legacy_dotted)
        activation = migrate_legacy_enabled_modes_to_activation(legacy_value)
        migrated[current_plain if legacy_plain in migrated else current_dotted] = activation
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


def migrate_bubble_gradient_semantics(data: Mapping[str, Any], *, prefix: str = PREFIX) -> Dict[str, Any]:
    """Bubble's gradient label in the current semantics, stamped with the current version.

    Input older than the current version (or without one) holds labels in the old renderer's semantics: the label is
    mapped to the one that draws the same, and the version is stamped. A missing label is the canonical default read
    in the old semantics, exactly as the model read it before this ran at load (the stamp makes a second load a no-op).
    """
    migrated = dict(data)
    version = get_bubble_gradient_semantics_version(migrated, prefix=prefix)
    if version >= CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION:
        return migrated
    dotted = f"{prefix}.bubble_gradient_direction"
    key = dotted if dotted in migrated else "bubble_gradient_direction"
    default = require_canonical_default(f"{PREFIX}.bubble_gradient_direction")
    migrated[key] = resolve_bubble_gradient_direction(migrated.get(key, default), semantics_version=version,
                                                      default=default)
    dotted_version = f"{prefix}.bubble_gradient_semantics_version"
    version_key = dotted_version if dotted_version in migrated else "bubble_gradient_semantics_version"
    migrated[version_key] = CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION
    return migrated


def migrate_visualizer_section(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = PREFIX,
    schema_version: int | None = None,
    failures: list[tuple[str, str]] | None = None,
) -> Dict[str, Any]:
    """Every forward migration of a Visualizer section (or a part of one: a preset's, a Custom entry), in order.

    ``schema_version`` is a stored profile's own; the profile-only repairs gated on it run only then. Idempotent.

    A failing step raises, unless the caller passes ``failures`` (the profile seam: a session never runs on unmigrated
    data). Then a step that refuses its data (``TypeError``, ``ValueError``: the same input fails the same way) is
    skipped at once; any other failure (an import, a catalogue not ready) is retried once, and skipped if it fails
    again. A skipped step leaves its input as it was for the later steps, and ``(step, error)`` is appended: the seam
    sets aside the stored keys it owned and keeps the schema unstamped so it runs again at the next load."""
    if not isinstance(data, Mapping):
        return {}
    migrated = dict(data)
    for name, step in _section_steps(prefix, schema_version):
        try:
            migrated = step(dict(migrated))
        except (TypeError, ValueError) as exc:
            if failures is None:
                raise
            logger.exception("[VIS_MIGRATION] The Visualizer migration step %r refused its data", name)
            failures.append((name, f"{type(exc).__name__}: {exc}"))
        except Exception as exc:
            if failures is None:
                raise
            try:
                migrated = step(dict(migrated))
            except Exception as again:
                logger.exception("[VIS_MIGRATION] The Visualizer migration step %r failed twice", name)
                failures.append((name, f"{type(again).__name__}: {again} (failed again after one retry)"))
            else:
                logger.warning("[VIS_MIGRATION] The Visualizer migration step %r failed once (%s: %s) and succeeded "
                               "on its retry", name, type(exc).__name__, exc)
    return migrated


def _drop_card_growth(data: Dict[str, Any], prefix: str) -> Dict[str, Any]:
    for key in RETIRED_CARD_GROWTH_KEYS:
        data.pop(key, None)
        data.pop(f"{prefix}.{key}", None)
    return data


def _second_switch_off(data: Mapping[str, Any], prefix: str) -> bool:
    return any(not normalize_bool(data[key], True) for key in (RETIRED_SECOND_SWITCH, f"{prefix}.{RETIRED_SECOND_SWITCH}")
               if key in data)


def _one_switch(data: Dict[str, Any], prefix: str) -> Dict[str, Any]:
    """The Visualizer stays on only where both switches were on. A section that does not state ``enabled`` is told only
    that it was off."""
    if _second_switch_off(data, prefix):
        dotted = f"{prefix}.enabled"
        stated = [key for key in ("enabled", dotted) if key in data]
        data.update(dict.fromkeys(stated or ["enabled" if RETIRED_SECOND_SWITCH in data else dotted], False))
    return _drop_second_switch(data, prefix)


def _drop_second_switch(data: Dict[str, Any], prefix: str = PREFIX) -> Dict[str, Any]:
    data.pop(RETIRED_SECOND_SWITCH, None)
    data.pop(f"{prefix}.{RETIRED_SECOND_SWITCH}", None)
    return data


def migrate_layout_slots_to_one_switch(widgets: Mapping[str, Any], *, prefix: str = PREFIX) -> Mapping[str, Any]:
    """The ``widgets`` root with its saved layouts working as they did. The second switch stood above them all: off, no
    layout brought the Visualizer back, and turned on again it was there in each that held it. So with it off a layout
    that says "on" says nothing of it from now on, and loading it leaves the Visualizer as it is; one that says "off"
    still turns it off. Asked before the section itself is migrated, which takes the second switch away. The argument
    itself where nothing changes."""
    section, stored = widgets.get("spotify_visualizer"), widgets.get("layout_slots")
    slots = stored.get("slots") if isinstance(stored, Mapping) else None
    if not isinstance(slots, Mapping):
        return widgets
    hidden = isinstance(section, Mapping) and _second_switch_off(section, prefix)
    changed: Dict[str, Any] = {}
    for slot_id, slot in slots.items():
        sections = slot.get("widgets") if isinstance(slot, Mapping) else None
        saved = sections.get("spotify_visualizer") if isinstance(sections, Mapping) else None
        if not isinstance(saved, Mapping):
            continue
        migrated = _one_switch(dict(saved), prefix)
        if hidden and normalize_bool(migrated.get("enabled"), False):
            del migrated["enabled"]
        if migrated != dict(saved):
            changed[slot_id] = {**slot, "widgets": {**sections, "spotify_visualizer": migrated}}
    if not changed:
        return widgets
    return {**widgets, "layout_slots": {**stored, "slots": {**slots, **changed}}}


def _split_keys(data: Dict[str, Any], prefix: str = PREFIX) -> Dict[str, Any]:
    """Each row that became several (``SPLIT_VISUALIZER_KEYS``) hands its value to those not set yet; it is dropped here."""
    for old, news in SPLIT_VISUALIZER_KEYS.items():
        for scope in ("", f"{prefix}."):
            if scope + old in data:
                value = data.pop(scope + old)
                for new in news:
                    data.setdefault(scope + new, value)
    return data


def _section_steps(prefix: str, schema_version: int | None) -> list[tuple[str, Callable[[Dict[str, Any]], Dict[str, Any]]]]:
    """The section migration's steps, in order, each named for the failure record."""
    steps: list[tuple[str, Callable[[Dict[str, Any]], Dict[str, Any]]]] = []
    if schema_version is not None:
        if schema_version < 11:
            steps.append(("schema 10 Extruded repair", repair_schema10_extruded_owned_profile))
        if schema_version < 12:
            steps.append(("Neon Lake catalogue selection", lambda data: migrate_neon_experimental_catalog_selection(
                data, schema_version=schema_version, prefix=prefix)))
    steps += [
        ("one switch", lambda data: _one_switch(data, prefix)),
        ("enabled modes", lambda data: migrate_legacy_visualizer_mode_activation_schema(data, prefix=prefix)),
        ("Sphere finish", lambda data: migrate_legacy_sphere_finish_keys(data, prefix=prefix)),
        ("Sphere controls", lambda data: migrate_legacy_sphere_control_keys(data, prefix=prefix)),
        ("Extruded Bubble rays", lambda data: migrate_extruded_bubble_ray_controls(data, prefix=prefix)),
        ("split rows", lambda data: _split_keys(data, prefix)),
        ("retired keys", lambda data: strip_retired_visualizer_settings(data, prefix=prefix)),
        ("card growth", lambda data: _drop_card_growth(data, prefix)),
        ("Neon Lake surface style", lambda data: migrate_retired_neon_surface_style(data, prefix=prefix)),
        ("shared technical keys", lambda data: strip_legacy_global_technical_keys(data, prefix=prefix)),
        ("shared visual keys", lambda data: migrate_legacy_global_visual_keys(data, prefix=prefix)),
        ("Bubble gradient labels", lambda data: migrate_bubble_gradient_semantics(data, prefix=prefix)),
        # Last: it resolves a lender's preset from the section as now migrated.
        ("lender promotion", lambda data: migrate_profile_lender_owned_settings(data, prefix=prefix)),
    ]
    return steps


def migrate_visualizer_custom_cache(
    cache: Mapping[str, Any],
    *,
    raw_profile_source: Mapping[str, Any] | None = None,
    schema_version: int | None = None,
    failures: list[tuple[str, str]] | None = None,
    invalid_entries: Dict[str, Any] | None = None,
) -> Dict[str, Dict[str, Any]]:
    """The stored or imported Custom cache (``mode -> snapshot``) with every entry migrated.

    Retired modes' snapshots are dropped. The early flat shape (``bubble.bubble_x`` keys) folds into its mode's
    snapshot; a nested snapshot for the same mode is authoritative and the flat material is discarded.
    ``raw_profile_source`` is the profile's raw section: a mode that borrowed another's RAW analysis profile and whose
    snapshot predates owning it promotes it from there before canonical filling can erase it. Unknown or malformed
    entries raise (``normalize_visualizer_custom_snapshot_cache``'s rule: a Custom slot that cannot restore must not
    look valid), unless the caller passes ``invalid_entries``: they are moved there and the rest migrates. ``failures``
    is the section migration's, per entry."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_visualizer_mode_descriptor

    if not isinstance(cache, Mapping):
        raise TypeError("visualizer Custom cache must be a mapping")
    cache = strip_retired_visualizer_custom_cache(cache)
    known_modes = set(VISUALIZER_MODE_IDS)
    nested: Dict[str, Dict[str, Any]] = {}
    flat: Dict[str, Dict[str, Any]] = {}
    invalid: list[str] = []
    for raw_key, value in cache.items():
        key = str(raw_key)
        if key in known_modes:
            if isinstance(value, Mapping):
                nested[key] = deepcopy(dict(value))
            else:
                invalid.append(raw_key)
            continue
        mode_key, separator, payload_key = key.partition(".")
        if separator and mode_key in known_modes and payload_key:
            flat.setdefault(mode_key, {})[payload_key] = deepcopy(value)
            continue
        invalid.append(raw_key)
    if invalid and invalid_entries is not None:
        invalid_entries.update({str(key): deepcopy(cache[key]) for key in invalid})
    elif invalid:
        invalid = [str(key) for key in invalid]
        raise ValueError("visualizer Custom cache contains invalid entries: " + ", ".join(sorted(invalid)))
    for mode_key, payload in flat.items():
        nested.setdefault(mode_key, payload)

    from core.settings.visualizer_presets import CUSTOM_HOME_KEY, _filter_snapshot_payload_ownership

    migrated: Dict[str, Dict[str, Any]] = {}
    for mode_key, payload in nested.items():
        if schema_version is not None and schema_version < 11 and mode_key == "extruded_spectrum":
            payload = repair_schema10_extruded_owned_profile(payload)
        # Only the mode's own keys are its snapshot (an old cache also held ``monitor``); the slot's camera stays.
        owned = _filter_snapshot_payload_ownership(mode_key, payload)
        if isinstance(raw_profile_source, Mapping):
            descriptor = get_visualizer_mode_descriptor(mode_key)
            if descriptor.profile_migration_source_mode and not descriptor.lender_preset_resolved:
                source_prefix = f"{descriptor.profile_migration_source_mode}_"
                source_values = {
                    key: value for key, value in raw_profile_source.items()
                    if str(key).removeprefix(f"{PREFIX}.").startswith(source_prefix)
                }
                owned = _filter_snapshot_payload_ownership(
                    mode_key, migrate_profile_lender_owned_settings({**source_values, **owned}))
        # The section migrations may write other modes' keys (a lender's promotion, Bubble's stamp): not this slot's.
        entry = _filter_snapshot_payload_ownership(mode_key, migrate_visualizer_section(owned, failures=failures))
        if CUSTOM_HOME_KEY in payload:
            entry[CUSTOM_HOME_KEY] = deepcopy(payload[CUSTOM_HOME_KEY])
        migrated[mode_key] = entry
    return migrated


def name_unnamed_custom_choices(section: Mapping[str, Any], custom_cache: Any) -> Dict[str, Any]:
    """``section`` with Custom named as the choice of every mode that shows it was on Custom although only a slot says so.

    A profile last written before 12 Nov 2026 (5.1.3 and older) stores a slot and no preset name, and what that slot was
    in its catalogue is not known. One thing is: a mode on Custom had its own values in both places, the section and its
    Custom entry (each save on Custom wrote both), while a curated preset's values replaced the section's. Where the two
    agree, and the slot's preset does not hold the same values, the choice was Custom. Every other slot is left as it is
    (``resolve_preset_index_from_mapping``'s index-only rule). Both arguments are migrated ones."""
    from core.settings.visualizer_mode_registry import (
        VISUALIZER_MODE_IDS, get_preset_key, get_visualizer_view_pose_keys,
    )
    from core.settings.visualizer_preset_indices import normalize_preset_references, preset_choice
    from core.settings.visualizer_presets import (
        PRESET_REFERENCES_KEY, _filter_snapshot_payload_ownership, get_custom_preset_index, get_preset_settings,
    )

    named = dict(section)
    references = normalize_preset_references(section.get(PRESET_REFERENCES_KEY))
    for mode, entry in (custom_cache.items() if isinstance(custom_cache, Mapping) else ()):
        if mode not in VISUALIZER_MODE_IDS or mode in references or not isinstance(entry, Mapping):
            continue
        try:
            index = int(section[get_preset_key(mode)])
        except (KeyError, TypeError, ValueError):
            continue
        custom_index = get_custom_preset_index(mode)
        if index == custom_index:
            continue
        not_values = {"mode", *get_visualizer_view_pose_keys(mode)}
        values = {key: value for key, value in _filter_snapshot_payload_ownership(mode, entry).items()
                  if key not in not_values}

        def holds(other: Mapping[str, Any]) -> bool:
            return bool(values) and all(key in other and other[key] == value for key, value in values.items())

        if holds(section) and not (0 <= index < custom_index and holds(get_preset_settings(mode, index))):
            named.update(preset_choice(named, mode, custom_index))
            logger.info("[VIS_MIGRATION] %s was on Custom (slot %d of an older preset list): stored by name", mode,
                        index + 1)
    return named


def _collapse_doubled_prefixes(mode: str, settings: Dict[str, Any]) -> None:
    from core.settings.visualizer_presets import MODE_KEY_PREFIXES

    for prefix in MODE_KEY_PREFIXES.get(mode, [""]):
        if not prefix:
            continue
        doubled = f"{prefix}{prefix}"
        for key in list(settings.keys()):
            if not key.startswith(doubled):
                continue
            normalized = f"{prefix}{key[len(doubled):]}"
            if normalized not in settings:
                settings[normalized] = settings[key]
            settings.pop(key, None)


_SPECTRUM_PRESET_DEFAULTED_KEYS = (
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


def _migrate_spectrum_preset_keys(settings: Dict[str, Any]) -> None:
    """Spectrum presets from before the curved profile and render-mode contract."""
    settings.pop("spectrum_bar_profile", None)
    settings.pop("spectrum_curved_profile", None)
    render_default = str(require_canonical_default(f"{PREFIX}.spectrum_render_mode"))
    if "spectrum_render_mode" not in settings:
        if "spectrum_single_piece" in settings:
            settings["spectrum_render_mode"] = "bars" if bool(settings.get("spectrum_single_piece")) else "segment"
        else:
            settings["spectrum_render_mode"] = render_default
    else:
        settings["spectrum_render_mode"] = normalize_spectrum_render_mode(settings.get("spectrum_render_mode"),
                                                                          render_default)
    if "spectrum_unique_colors" not in settings:
        if "spectrum_rainbow_per_bar" in settings:
            settings["spectrum_unique_colors"] = bool(settings.get("spectrum_rainbow_per_bar"))
        elif "rainbow_per_bar" in settings:
            settings["spectrum_unique_colors"] = bool(settings.get("rainbow_per_bar"))
        else:
            settings["spectrum_unique_colors"] = require_canonical_default(f"{PREFIX}.spectrum_unique_colors")
    for key in ("spectrum_single_piece", "spectrum_rainbow_per_bar", "rainbow_per_bar", "spectrum_vocal_position",
                "spectrum_bass_emphasis", "spectrum_mid_suppression"):
        settings.pop(key, None)
    for key in _SPECTRUM_PRESET_DEFAULTED_KEYS:
        if key not in settings:
            settings[key] = require_canonical_default(f"{PREFIX}.{key}")


def migrate_preset_section(mode: str, section: Mapping[str, Any]) -> Dict[str, Any]:
    """One visualizer section of a preset file for ``mode``, migrated: the preset's own older shapes
    (``migrate_preset_own_shapes``), then the section migrations (``migrate_visualizer_section``)."""
    return migrate_visualizer_section(migrate_preset_own_shapes(mode, section))


def migrate_preset_own_shapes(mode: str, section: Mapping[str, Any]) -> Dict[str, Any]:
    """A preset file's own migration set, what ``tools/visualizer_preset_repair.py`` rewrites files with: the renames
    of the preset's mode (Extruded Bubble's Flicker, Neon Lake's surface styles, the Sphere keys; the section migration
    after it finds them done), and the shapes only presets had (doubled mode prefixes, Spectrum's pre-render-mode
    keys, the shared Rainbow keys of the preset's mode). A preset never turns the Visualizer on or off: the second
    switch an old file carries is dropped here, before the section migration would read it."""
    settings = _drop_second_switch(dict(section))
    if mode == "extruded_bubble":
        settings = migrate_extruded_bubble_ray_controls(settings)
    if mode == "shockwave_grid":
        settings = migrate_retired_neon_surface_style(settings)
    if mode == "sphere":
        settings = migrate_legacy_sphere_control_keys(migrate_legacy_sphere_finish_keys(settings))
    _split_keys(settings)
    _collapse_doubled_prefixes(mode, settings)
    if mode == "spectrum":
        _migrate_spectrum_preset_keys(settings)
    # The shared Rainbow keys of a preset belonged to its mode: they become that mode's own where it owns Rainbow
    # (a mode that opted out never gains keys its canonical defaults do not hold).
    rainbow_keys = get_owned_mode_setting_keys(mode, "rainbow")
    if rainbow_keys:
        for shared in ("rainbow_enabled", "rainbow_speed"):
            if shared in settings and rainbow_keys[shared] not in settings:
                settings[rainbow_keys[shared]] = settings[shared]
    settings.pop("rainbow_enabled", None)
    settings.pop("rainbow_speed", None)
    return settings


# What the refusal looks for: every key a migration above reads that no canonical section holds.
LEGACY_VISUALIZER_KEYS: frozenset[str] = frozenset({
    "enabled_modes",
    RETIRED_SECOND_SWITCH,
    "sphere_material",
    "sphere_material_color",
    "sphere_material_fx",
    "extruded_bubble_ray_flicker",
    *LEGACY_GLOBAL_TECHNICAL_KEYS,
    *LEGACY_GLOBAL_SHARED_VISUAL_KEYS,
    *RETIRED_VISUALIZER_KEYS,
    *RETIRED_CARD_GROWTH_KEYS,
})


def _legacy_visualizer_entries(data: Mapping[str, Any], prefix: str) -> list[tuple[str, str]]:
    """Each stored key a load migration would still read, with how it reads (the key, or the key and its value)."""
    entries = [(key, key) for key in sorted(LEGACY_VISUALIZER_KEYS.intersection(data))]
    dotted = f"{prefix}."
    for key in data:
        if type(key) is not str:
            continue
        if key.startswith(RETIRED_VISUALIZER_PREFIXES):
            entries.append((key, key))
        elif key.startswith(dotted):
            leaf = key[len(dotted):]
            if leaf in LEGACY_VISUALIZER_KEYS or leaf.startswith(RETIRED_VISUALIZER_PREFIXES):
                entries.append((key, key))

    def scoped(leaf: str) -> tuple[str | None, Any]:
        for key in (leaf, f"{prefix}.{leaf}"):
            if key in data:
                return key, data[key]
        return None, None

    key, mode = scoped("mode")
    if key and str(mode or "").strip().lower() in RETIRED_VISUALIZER_MODE_IDS:
        entries.append((key, f"mode={mode!r}"))
    key, activation = scoped("mode_activation")
    if key and isinstance(activation, Mapping) and any(is_retired_visualizer_mode(m) for m in activation):
        entries.append((key, "mode_activation (a retired mode)"))
    key, style = scoped("shockwave_grid_wire_display")
    if key and style in RETIRED_NEON_SURFACE_STYLES:
        entries.append((key, f"shockwave_grid_wire_display={style!r}"))
    key, finish = scoped("sphere_finish")
    if key and str(finish).strip().title() in LEGACY_SPHERE_MATERIAL_NAMES:
        entries.append((key, f"sphere_finish={finish!r}"))
    key, version = scoped("bubble_gradient_semantics_version")
    if key and get_bubble_gradient_semantics_version(data, prefix=prefix) < CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION:
        entries.append((key, f"bubble_gradient_semantics_version={version!r}"))
        # An old label without its old version would read as current: the label leaves with it.
        label_key, _label = scoped("bubble_gradient_direction")
        if label_key:
            entries.append((label_key, label_key))
    return entries


def find_legacy_visualizer_input(data: Mapping[str, Any], *, prefix: str = PREFIX) -> list[str]:
    """What in ``data`` a load migration would still read (empty: nothing). Costs a set intersection and one scan."""
    return [label for _key, label in _legacy_visualizer_entries(data, prefix)]


def quarantine_unmigrated_visualizer_input(
    data: Mapping[str, Any], *, prefix: str = PREFIX,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split ``data`` into what the live path may read and what a load migration could not migrate.

    The second part is what the profile seam preserves on disk apart from the live section (``SettingsManager``'s
    Visualizer quarantine): a key no migration consumed would otherwise make every later normalisation refuse the
    whole section, so the user would be stuck. Nothing is dropped: the two parts hold every key of ``data``."""
    stuck = {key for key, _label in _legacy_visualizer_entries(data, prefix)}
    if not stuck:
        return dict(data), {}
    live = {key: value for key, value in data.items() if key not in stuck}
    return live, {key: data[key] for key in data if key in stuck}


def refuse_legacy_visualizer_input(data: Mapping[str, Any], *, prefix: str = PREFIX, where: str) -> None:
    """Raise ``LegacyVisualizerInput`` when ``data`` holds anything a load migration reads."""
    found = find_legacy_visualizer_input(data, prefix=prefix)
    if found:
        raise LegacyVisualizerInput(
            f"{where} was given legacy Visualizer input {found[:8]}{' ...' if len(found) > 8 else ''}: old input is "
            "migrated only where it is loaded (core/settings/visualizer_migrations.py)"
        )
