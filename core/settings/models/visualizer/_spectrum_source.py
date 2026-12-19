"""The Spectrum source profile: the bounded source and shaper record Spectrum, Extruded Spectrum and Neon Lake each own.

The 3D modes use Spectrum's source machinery but own their authored profiles: the mode prefixes are deliberate, the
shared machinery receives a resolved projection at activation, never another mode's current preset. A profile key a
mode's Settings spec declares is its control's; the rest are read, repaired and stored here.
"""
from __future__ import annotations

from typing import Any, Callable, Dict

from core.settings.models._visualizer_helpers import (
    _normalize_spectrum_lane_strengths,
    _normalize_spectrum_linear_notches,
)
from core.settings.models.visualizer._mode_model import HandRule, KeyRule, coerced, visualizer_default
from core.settings.visualizer_mode_settings import spec_control

SPECTRUM_SOURCE_SUFFIXES: tuple[str, ...] = (
    'mirrored',
    'shape_nodes',
    'notch_positions_mirrored',
    'notch_positions_linear',
    'lane_strengths_mirrored',
    'lane_strengths_linear',
    'wave_amplitude',
    'profile_floor',
    'drop_speed',
    'visual_smoothing_enabled',
    'visual_smoothing',
    'solid_bar_hysteresis_enabled',
)
_SOURCE_COERCERS: Dict[str, Callable[[Any], Any]] = {
    'mirrored': bool,
    'shape_nodes': list,
    'notch_positions_mirrored': list,
    'notch_positions_linear': list,
    'lane_strengths_mirrored': dict,
    'lane_strengths_linear': dict,
    'wave_amplitude': float,
    'profile_floor': float,
    'drop_speed': float,
    'visual_smoothing_enabled': bool,
    'visual_smoothing': float,
    'solid_bar_hysteresis_enabled': bool,
}
# Bounds of the profile's sliders a mode's spec does not declare.
_SOURCE_BOUNDS: tuple[tuple[str, float, float], ...] = (
    ("wave_amplitude", 0.0, 1.0),
    ("profile_floor", 0.05, 0.30),
    ("drop_speed", 0.5, 3.0),
)


def _unchanged(value: Any) -> Any:
    return value


def _read_linear_notches(read_value, key: str, default: Any) -> Any:
    return _normalize_spectrum_linear_notches(read_value(key, default), visualizer_default(key))


def _read_lane_strengths(read_value, key: str, default: Any) -> Any:
    return _normalize_spectrum_lane_strengths(read_value(key, default), visualizer_default(key))


def spectrum_own_rules() -> Dict[str, KeyRule]:
    """Spectrum's own profile keys, in stored order: smoothing, then the shape record (its linear notch families
    relabelled to the vocal lane, its lane strengths clamped)."""
    return {
        "spectrum_visual_smoothing_enabled": coerced(bool),
        "spectrum_visual_smoothing": coerced(float),
        "spectrum_mirrored": coerced(bool),
        "spectrum_shape_nodes": coerced(list, _unchanged),
        "spectrum_notch_positions_mirrored": coerced(list, _unchanged),
        "spectrum_notch_positions_linear": KeyRule(read=_read_linear_notches, store=_unchanged),
        "spectrum_lane_strengths_mirrored": KeyRule(read=_read_lane_strengths, store=dict),
        "spectrum_lane_strengths_linear": KeyRule(read=_read_lane_strengths, store=dict),
    }


def source_profile_rules(mode: str) -> Dict[str, KeyRule]:
    """A 3D mode's profile keys its spec does not declare, each read and stored by its type."""
    return {f"{mode}_{suffix}": coerced(_SOURCE_COERCERS[suffix])
            for suffix in SPECTRUM_SOURCE_SUFFIXES if spec_control(f"{mode}_{suffix}") is None}


def source_profile_rule(mode: str) -> HandRule:
    """A 3D mode's independently owned profile validated: an empty shape or notch record is its default, lane
    strengths clamp, the bounded sliders its spec does not declare clamp, the switches are booleans."""
    prefix = f"{mode}_"
    records = tuple(f"{prefix}{suffix}" for suffix in ('shape_nodes', 'notch_positions_mirrored',
                                                        'notch_positions_linear'))
    lanes = tuple(f"{prefix}{suffix}" for suffix in ('lane_strengths_mirrored', 'lane_strengths_linear'))
    bounded = tuple((f"{prefix}{suffix}", low, high) for suffix, low, high in _SOURCE_BOUNDS
                    if spec_control(f"{prefix}{suffix}") is None)
    smoothing = f"{prefix}visual_smoothing"
    switches = tuple(f"{prefix}{suffix}" for suffix in ('mirrored', 'visual_smoothing_enabled',
                                                         'solid_bar_hysteresis_enabled'))

    def apply(target: Any) -> None:
        for key in records:
            value = getattr(target, key)
            if not isinstance(value, list) or not value:
                setattr(target, key, visualizer_default(key))
        for key in lanes:
            setattr(target, key, _normalize_spectrum_lane_strengths(getattr(target, key), visualizer_default(key)))
        setattr(target, switches[0], bool(getattr(target, switches[0])))
        for key, low, high in (*bounded, (smoothing, 0.0, 1.0)):
            setattr(target, key, max(low, min(high, float(getattr(target, key)))))
        for key in switches[1:]:
            setattr(target, key, bool(getattr(target, key)))
    keys = (*records, *lanes, *(key for key, _low, _high in bounded), smoothing, *switches)
    return HandRule(keys, apply)
