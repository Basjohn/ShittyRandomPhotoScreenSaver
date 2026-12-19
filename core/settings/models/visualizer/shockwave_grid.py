"""Neon Lake's slice model (mode id ``shockwave_grid``): its spec's controls, the source profile keys its spec does not
declare, and its authored terrain and terrain shaper."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from core.settings.models.visualizer._mode_model import HandRule, KeyRule, mode_model, visualizer_default
from core.settings.models.visualizer._spectrum_source import source_profile_rule, source_profile_rules

_TERRAIN = "shockwave_grid_terrain"
_SHAPER = "shockwave_grid_terrain_shaper"


def _read_as_stored(read_value, key: str, default: Any) -> Any:
    return read_value(key, default)


def _normalize_terrain(target: Any) -> None:
    from rendering.gl_programs.heightfield import normalize_heightfield

    setattr(target, _TERRAIN, normalize_heightfield(getattr(target, _TERRAIN)))


def _normalize_shaper(target: Any) -> None:
    from rendering.gl_programs.neon_terrain_reaction import normalize_terrain_shaper

    setattr(target, _SHAPER, normalize_terrain_shaper(getattr(target, _SHAPER), visualizer_default(_SHAPER)))


ShockwaveGridModel = mode_model(
    "shockwave_grid", "ShockwaveGridModel", module=__name__,
    own_rules={
        **source_profile_rules("shockwave_grid"),
        _TERRAIN: KeyRule(read=_read_as_stored, store=deepcopy),
        _SHAPER: KeyRule(read=_read_as_stored, store=deepcopy),
    },
    hand_rules=(
        HandRule((_TERRAIN,), _normalize_terrain),
        HandRule((_SHAPER,), _normalize_shaper),
        source_profile_rule("shockwave_grid"),
    ),
    doc="Neon Lake's slice: its controls, its own Spectrum source profile, its terrain and terrain shaper.",
)
