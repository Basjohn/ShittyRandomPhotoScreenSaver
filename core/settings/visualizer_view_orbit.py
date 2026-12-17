"""Settle 3D view pose without granting visualizer presets geometry authority.

Orbit and optional internal pan/scale remain canonical, mode-specific live settings.
Camera-capable curated presets may supply a validated starting view on explicit activation. Only this
live-view owner applies/persists poses; ordinary reloads preserve user adjustments.
A finished gesture makes one settings commit; no per-frame writes.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping
import math

from core.settings.visualizer_mode_registry import (
    coerce_visualizer_mode_id, get_visualizer_view_pose_keys, get_visualizer_mode_descriptor,
)


def validate_visualizer_starting_view(mode: str, values: Mapping[str, Any]) -> Dict[str, float]:
    """Validate optional preset metadata using the live owner's exact pose schema.

    Legacy pose leaves inside artwork remain inert. This complete metadata record
    is opt-in for modes declaring a camera orbit; malformed records fail loudly at preset input.
    Composition admission remains with the existing presentation/configure path.
    """
    from core.settings.visualizer_mode_settings import require_mode_settings
    if not get_visualizer_mode_descriptor(mode).view_orbit_settings:
        raise ValueError(f"{mode} does not support a starting view")
    keys = get_visualizer_view_pose_keys(mode)
    if not isinstance(values, Mapping) or set(values) != set(keys):
        raise ValueError(f"{mode} starting_view requires exactly {keys}")
    spec = require_mode_settings(mode)
    result = {}
    for key in keys:
        raw = values[key]
        if type(raw) not in (int, float):
            raise ValueError(f"{key} starting view must be a finite number")
        try:
            value = float(raw)
        except OverflowError:
            raise ValueError(f"{key} starting view must be a finite number") from None
        if not math.isfinite(value):
            raise ValueError(f"{key} starting view must be a finite number")
        if spec.control(key).admit(value, value) != value:
            raise ValueError(f"{key} starting view is outside its canonical range")
        result[key] = value
    return result


def resolve_visualizer_view_orbit(
    visualizer_config: Mapping[str, Any],
    custom_presets: Mapping[str, Any],
    *,
    mode: str,
    values: Mapping[str, float],
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Update only the requested mode's persisted view keys, leave all presets intact."""
    if not isinstance(visualizer_config, Mapping):
        raise TypeError("visualizer_config must be a mapping")
    if not isinstance(custom_presets, Mapping):
        raise TypeError("custom_presets must be a mapping")
    mode_key = coerce_visualizer_mode_id(str(mode))
    admitted = frozenset(get_visualizer_view_pose_keys(mode_key))
    if not admitted or set(values) != admitted:
        raise ValueError(f"Unexpected view pose keys for {mode_key}: {set(values) ^ admitted}")
    section = dict(visualizer_config)
    for key in admitted:
        section[key] = float(values[key])
    # Custom cache is a separate authority, passed back unchanged. Never
    # normalize/rebuild it simply because someone moved the camera.
    return section, dict(custom_presets)


def visualizer_view_keys(mode: str) -> tuple[str, ...]:
    """Every live-view key of an orbiting mode a view write may store: its pose (``get_visualizer_view_pose_keys``)
    and, for a framed camera, its lens and eye offset (``framed_camera.LENS_SUFFIXES``). Empty for a mode that does
    not orbit. Derived from the registry and the framed-camera spec, so a new orbiting mode needs nothing here."""
    from core.settings.framed_camera import LENS_SUFFIXES, spec_for_mode
    mode_key = coerce_visualizer_mode_id(str(mode))
    if not get_visualizer_mode_descriptor(mode_key).view_orbit_settings:
        return ()
    spec = spec_for_mode(mode_key)
    lens = tuple(spec.key(suffix) for suffix in LENS_SUFFIXES) if spec is not None else ()
    return (*get_visualizer_view_pose_keys(mode_key), *lens)


def custom_home_record(mode: str, values: Mapping[str, Any]) -> Dict[str, Any] | None:
    """The camera in ``values`` (a Visualizer section, a Studio camera) as the Custom slot's home: the pose and, for a
    framed camera, the eye offset. The lens is Custom's own setting, not part of it. None without a whole pose."""
    pose = get_visualizer_view_pose_keys(coerce_visualizer_mode_id(str(mode)))
    if not pose or not isinstance(values, Mapping) or not set(pose) <= set(values):
        return None
    keys = [key for key in visualizer_view_keys(mode) if key in values and not key.endswith("_camera_fov")]
    return canonical_visualizer_view(mode, {key: values[key] for key in keys})


def canonical_visualizer_view(mode: str, values: Mapping[str, Any]) -> Dict[str, Any]:
    """The stored form of one camera view write (an orbit save, a camera reset), key by key.

    ``values`` holds the mode's whole pose and, optionally, its lens/eye-offset keys (``visualizer_view_keys``).
    Each value is admitted and serialized by its own spec control, exactly as the whole-section normaliser stores
    that key: no view key reads another setting there, so a view write never needs the section normalised
    (``tests/test_visualizer_view_persist_off_frame_path.py`` holds the two equal for every orbiting mode).
    """
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_mode_settings import require_mode_settings
    if not isinstance(values, Mapping):
        raise TypeError("values must be a mapping")
    mode_key = coerce_visualizer_mode_id(str(mode))
    allowed = visualizer_view_keys(mode_key)
    pose = set(get_visualizer_view_pose_keys(mode_key))
    if not allowed or not pose <= set(values) or not set(values) <= set(allowed):
        raise ValueError(f"Unexpected view keys for {mode_key}: {sorted(set(values) ^ pose)}")
    spec = require_mode_settings(mode_key)
    stored: Dict[str, Any] = {}
    for key in allowed:
        if key in values:
            control = spec.control(key)
            stored[key] = control.coerce(control.admit(
                values[key], require_canonical_default(f"widgets.spotify_visualizer.{key}")))
    return stored


def starting_camera_pose(mode: str, preset_index: int) -> Dict[str, float]:
    """Read one curated preset's authored starting view, or canonical camera home.

    Custom has no immutable starting pose and resets to mode defaults. Nothing is
    written to the curated preset nor to the Custom snapshot by this lookup.
    """
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_presets import get_custom_preset_index, get_presets
    keys = get_visualizer_view_pose_keys(mode)
    values = None
    presets = get_presets(mode)
    if 0 <= preset_index < len(presets) and preset_index != get_custom_preset_index(mode):
        values = presets[preset_index].starting_view
    if values is None:
        values = {key: require_canonical_default(f"widgets.spotify_visualizer.{key}") for key in keys}
    return validate_visualizer_starting_view(mode, values)
