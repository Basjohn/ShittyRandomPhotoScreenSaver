"""Bubble's slice model: its spec's controls, its gradient direction read through the current semantics, and the
semantics stamp it stores."""
from __future__ import annotations

from typing import Any

from core.settings.bubble_gradient_semantics import (
    CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION,
    normalize_bubble_gradient_direction,
)
from core.settings.models.visualizer._mode_model import mode_model


def _read_gradient_direction(value: Any, fallback: Any) -> Any:
    return normalize_bubble_gradient_direction(value, default=fallback)


BubbleModel = mode_model(
    "bubble", "BubbleModel", module=__name__,
    stamps={"bubble_gradient_semantics_version": CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION},
    read_rules={"bubble_gradient_direction": _read_gradient_direction},
    doc="Bubble's slice: its controls; its stored gradient semantics are always the current ones.",
)
