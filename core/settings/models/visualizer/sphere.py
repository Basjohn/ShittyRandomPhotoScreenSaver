"""Sphere's slice model: its spec's controls, plus its analysis notches (the exact splits it consumes)."""
from __future__ import annotations

from typing import Any

from core.settings.models.visualizer._mode_model import HandRule, coerced, mode_model

_NOTCHES = "sphere_analysis_notch_positions"


def _normalize_notches(target: Any) -> None:
    from core.settings.sphere_analysis_contract import normalize_sphere_analysis_notches

    setattr(target, _NOTCHES, normalize_sphere_analysis_notches(getattr(target, _NOTCHES)))


SphereModel = mode_model(
    "sphere", "SphereModel", module=__name__,
    own_rules={_NOTCHES: coerced(list)},
    hand_rules=(HandRule((_NOTCHES,), _normalize_notches),),
    doc="Sphere's slice: its controls and its analysis notches.",
)
