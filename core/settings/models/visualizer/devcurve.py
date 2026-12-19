"""DevCurve's slice model: its spec's controls, plus its layer stack (four layers, each with its shape, colour, alpha,
power, offset, outline and rank) and the active layer, which its spec does not declare."""
from __future__ import annotations

from typing import Any, Callable, Dict, Tuple

from core.settings.models.visualizer._mode_model import HandRule, KeyRule, coerced, mode_model, visualizer_default

LAYERS: Tuple[str, ...] = ("bass", "vocals", "mids", "transients")
_ACTIVE_LAYER = "devcurve_active_layer"
_OUTLINE_WIDTH_LIMITS = (0.001, 0.020)


def _outline_rgb(color_value: Any) -> list[int]:
    """An outline colour stored as RGB with full alpha."""
    return [int(color_value[0]), int(color_value[1]), int(color_value[2]), 255]


def _layer_key(layer: str, member: str) -> str:
    return f"devcurve_layer_{layer}_{member}"


# Per layer member: how it is read, how it is stored.
_LAYER_MEMBERS: Tuple[Tuple[str, Callable[[Any], Any], Callable[[Any], Any]], ...] = (
    ("enabled", bool, bool),
    ("color", list, list),
    ("alpha", float, float),
    ("power", float, float),
    ("offset", float, float),
    ("outline_color", list, _outline_rgb),
    ("outline_width", float, float),
    ("order", int, int),
)


def _own_rules() -> Dict[str, KeyRule]:
    rules: Dict[str, KeyRule] = {_ACTIVE_LAYER: coerced(str)}
    rules.update({_layer_key(layer, "shape_nodes"): coerced(list) for layer in LAYERS})
    for layer in LAYERS:
        rules.update({_layer_key(layer, member): coerced(read, store) for member, read, store in _LAYER_MEMBERS})
    return rules


_SHAPES = tuple(_layer_key(layer, "shape_nodes") for layer in LAYERS)
_COLOURS = tuple(_layer_key(layer, "color") for layer in LAYERS)
_OUTLINE_COLOURS = tuple(_layer_key(layer, "outline_color") for layer in LAYERS)
_OUTLINE_WIDTHS = tuple(_layer_key(layer, "outline_width") for layer in LAYERS)
_ORDERS = tuple(_layer_key(layer, "order") for layer in LAYERS)


def _missing_lists_are_defaults(target: Any) -> None:
    for key in (*_SHAPES, *_COLOURS):
        if getattr(target, key) is None:
            setattr(target, key, visualizer_default(key))


def _active_layer_is_a_layer(target: Any) -> None:
    text = str(getattr(target, _ACTIVE_LAYER)).strip().lower()
    setattr(target, _ACTIVE_LAYER, text if text in LAYERS else "bass")


def _outline_widths_clamp(target: Any) -> None:
    low, high = _OUTLINE_WIDTH_LIMITS
    for key in _OUTLINE_WIDTHS:
        setattr(target, key, max(low, min(high, float(getattr(target, key)))))


def _outline_colours_are_opaque(target: Any) -> None:
    for key in _OUTLINE_COLOURS:
        value = list(getattr(target, key))
        while len(value) < 4:
            value.append(255)
        value[3] = 255
        setattr(target, key, value[:4])


def _shapes_are_not_empty(target: Any) -> None:
    for key in _SHAPES:
        value = getattr(target, key)
        if not isinstance(value, list) or not value:
            setattr(target, key, visualizer_default(key))


def _ranks_are_one_to_four(target: Any) -> None:
    """The layers' draw order as ranks 1..4, in the order their current ranks give."""
    ranked = sorted(((key, int(getattr(target, key))) for key in _ORDERS), key=lambda item: item[1])
    for rank, (key, _old) in enumerate(ranked, start=1):
        setattr(target, key, rank)


DevCurveModel = mode_model(
    "devcurve", "DevCurveModel", module=__name__,
    own_rules=_own_rules(),
    hand_rules=(
        HandRule((*_SHAPES, *_COLOURS), _missing_lists_are_defaults),
        HandRule((_ACTIVE_LAYER,), _active_layer_is_a_layer),
        HandRule(_OUTLINE_WIDTHS, _outline_widths_clamp),
        HandRule(_OUTLINE_COLOURS, _outline_colours_are_opaque),
        HandRule(_SHAPES, _shapes_are_not_empty),
        HandRule(_ORDERS, _ranks_are_one_to_four),
    ),
    doc="DevCurve's slice: its controls, its layer stack and its active layer.",
)
