"""Detached H8 resolver for the running saver's preset selections: the preset step and Select Preset."""

from __future__ import annotations

from core.settings.stored_values import freeze
from dataclasses import dataclass
from typing import Any, Callable, Dict, Mapping

from core.settings.visualizer_drawable import drawable_preset_index, step_preset_index
from core.settings.visualizer_mode_registry import (
    coerce_visualizer_mode_id,
    get_preset_key,
    is_mode_active,
)
from core.settings.visualizer_preset_indices import resolve_preset_index_from_mapping
from core.settings.visualizer_presets import (
    build_normalized_custom_snapshot,
    get_custom_preset_index,
    get_preset_count,
    normalize_visualizer_custom_snapshot_cache,
    select_visualizer_preset,
)
from core.settings.visualizer_settings_snapshot import (
    normalize_visualizer_section_mapping,
)


@dataclass(frozen=True)
class VisualizerRuntimePresetCycleTarget:
    """One detached same-mode target plus its companion Custom-cache state."""

    mode: str
    source_index: int
    target_index: int
    visualizer_config: Dict[str, Any]
    custom_presets: Dict[str, Dict[str, Any]]
    custom_presets_changed: bool


def _runtime_preset_source(visualizer_config: Mapping[str, Any], custom_presets: Mapping[str, Any],
                           mode: str | None) -> tuple[str, Dict[str, Any]]:
    if not isinstance(visualizer_config, Mapping):
        raise TypeError("visualizer_config must be a mapping")
    if not isinstance(custom_presets, Mapping):
        raise TypeError("custom_presets must be a mapping")
    requested = str(mode or visualizer_config.get("mode") or "").strip().lower()
    mode_key = coerce_visualizer_mode_id(requested)
    if mode_key != requested or not is_mode_active(mode_key):
        raise ValueError(f"inactive or invalid visualizer mode: {requested!r}")
    # A top level of its own over the frozen stored values (proposal 3): the step assigns entries only, and a nested
    # value it changes is taken as a thaw of it.
    source = dict(freeze(visualizer_config))
    source["mode"] = mode_key
    return mode_key, source


def resolve_next_visualizer_runtime_preset(
    visualizer_config: Mapping[str, Any],
    custom_presets: Mapping[str, Any],
    *,
    mode: str | None = None,
    direction: int = 1,
    normalize_section: Callable[[Mapping[str, Any]], Dict[str, Any]] | None = None,
) -> VisualizerRuntimePresetCycleTarget:
    """Resolve exactly one directional preset step without mutating either input: from the preset that plays to the
    next one this run draws (``visualizer_drawable``), then as ``resolve_visualizer_runtime_preset``."""

    if direction not in (-1, 1):
        raise ValueError("preset direction must be -1 or 1")
    mode_key, source = _runtime_preset_source(visualizer_config, custom_presets, mode)
    preset_count = get_preset_count(mode_key)
    if preset_count < 2:
        raise ValueError(f"visualizer mode has no cyclable presets: {mode_key}")
    source_index = resolve_preset_index_from_mapping(mode_key, source)
    target_index = step_preset_index(mode_key, drawable_preset_index(mode_key, source_index), direction, preset_count)
    if target_index == source_index:
        raise ValueError(f"visualizer mode has no other preset this run draws: {mode_key}")
    return resolve_visualizer_runtime_preset(visualizer_config, custom_presets, mode=mode_key, index=target_index,
                                             normalize_section=normalize_section)


def resolve_visualizer_runtime_preset(
    visualizer_config: Mapping[str, Any],
    custom_presets: Mapping[str, Any],
    *,
    mode: str | None = None,
    index: int,
    normalize_section: Callable[[Mapping[str, Any]], Dict[str, Any]] | None = None,
) -> VisualizerRuntimePresetCycleTarget:
    """Resolve the running saver's selection of preset ``index`` of the current mode (the preset step, the context
    menu's Select Preset) without mutating either input. The switch itself is the one owner's
    (``visualizer_presets.select_visualizer_preset``, Settings' slider's too); the stored section is the live state.

    A missing per-mode Custom snapshot is seeded from the persisted raw section
    before any curated replacement.  This makes first use deterministic while
    preserving a previously authored Custom snapshot whenever one exists.

    ``normalize_section`` is the store's preparation (``SettingsManager.prepare_visualizer_section_for_write``): the
    one whole-section pass of the step, remembered by the store so the step's write derives from it instead of
    normalising again (Performance.md, "A preset or mode click pays for what it changes"). Without it the section
    is normalised here as before and the write normalises it again.
    """

    mode_key, source = _runtime_preset_source(visualizer_config, custom_presets, mode)
    target_index = int(index)
    if not 0 <= target_index < get_preset_count(mode_key):
        raise ValueError(f"visualizer preset index out of range for {mode_key}: {target_index}")
    source_index = resolve_preset_index_from_mapping(mode_key, source)
    if target_index == source_index:
        raise ValueError(f"visualizer preset {target_index} is already selected: {mode_key}")
    custom_index = get_custom_preset_index(mode_key)

    # Only this mode's snapshot is read or replaced, and only when the step leaves or lands on Custom; otherwise every
    # snapshot passes through as stored (normalizing one builds a whole settings model: a preset click paid ~13 ms on
    # the GUI thread for a snapshot it never read).
    touches_custom = custom_index in (source_index, target_index)
    cache = normalize_visualizer_custom_snapshot_cache(
        custom_presets,
        unchanged_from=({key: value for key, value in custom_presets.items() if key != mode_key}
                        if touches_custom else custom_presets),
    )
    if source_index != custom_index and not isinstance(cache.get(mode_key), Mapping):
        # The raw section is the only persisted pre-mutation authority on a
        # profile that has never materialized this mode's Custom cache.
        cache[mode_key] = build_normalized_custom_snapshot(mode_key, source)
    if target_index == custom_index and not isinstance(cache.get(mode_key), Mapping):
        raise ValueError(f"visualizer Custom snapshot is unavailable: {mode_key}")

    selection = select_visualizer_preset(
        mode_key, target_index, source, source_index=source_index, custom_entry=cache.get(mode_key),
    )
    if selection.custom_entry is not None:
        cache[mode_key] = selection.custom_entry
    candidate = selection.config
    candidate["mode"] = mode_key
    candidate[get_preset_key(mode_key)] = target_index
    if normalize_section is not None:
        candidate = normalize_section(candidate)
    else:
        candidate = normalize_visualizer_section_mapping(
            candidate,
            apply_preset_overlay=False,
            resolve_preset_indices=False,
        )
    candidate["mode"] = mode_key
    candidate[get_preset_key(mode_key)] = target_index

    return VisualizerRuntimePresetCycleTarget(
        mode=mode_key,
        source_index=source_index,
        target_index=target_index,
        visualizer_config=candidate,
        custom_presets=cache,
        custom_presets_changed=(dict(custom_presets) != cache),
    )


__all__ = [
    "VisualizerRuntimePresetCycleTarget",
    "resolve_next_visualizer_runtime_preset",
    "resolve_visualizer_runtime_preset",
]
