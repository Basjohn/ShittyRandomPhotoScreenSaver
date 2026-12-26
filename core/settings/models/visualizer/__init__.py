"""The Visualizer's slice models (Settings_Architecture, proposals 1 and 4): one shared model and one model
per mode, each built from its own slice of the stored section.

``visualizer_slice_model(slice_id)`` is the Visualizer sliced root's ``slice_model``: the shared model for the shared
slice, the mode's model for a mode's slice. Readers take ``VisualizerSettings`` (``composite``): the shared model, the
mode models built for it and the active mode's derived values.
"""
from __future__ import annotations

from typing import Dict, Tuple

from core.settings.models.visualizer._mode_model import (
    HandRule,
    KeyRule,
    VisualizerModeModel,
    mode_model,
    shared_bar_rule,
    visualizer_default,
)
from core.settings.models.visualizer._shared import (
    VISUALIZER_ROUTE_SETTINGS,
    WHEN_NOTHING_PLAYS_IDLE,
    WHEN_NOTHING_PLAYS_PAUSE,
    VisualizerSharedModel,
    normalize_expanded_display_requested,
    normalize_when_nothing_plays,
    visualizer_route_value,
)
from core.settings.models.visualizer.bubble import BubbleModel
from core.settings.models.visualizer.concrete_rain import ConcreteRainModel
from core.settings.models.visualizer.devcurve import DevCurveModel
from core.settings.models.visualizer.extruded_bubble import ExtrudedBubbleModel
from core.settings.models.visualizer.extruded_spectrum import ExtrudedSpectrumModel
from core.settings.models.visualizer.oscilloscope import OscilloscopeModel
from core.settings.models.visualizer.shockwave_grid import ShockwaveGridModel
from core.settings.models.visualizer.sphere import SphereModel
from core.settings.models.visualizer.spectrum import SpectrumModel
from core.settings.models.visualizer.waveform_ribbon import WaveformRibbonModel
from core.settings.sliced_roots import SHARED_SLICE
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS

VISUALIZER_MODE_MODELS: Dict[str, type] = {model.mode_id: model for model in (
    SpectrumModel, OscilloscopeModel, BubbleModel, DevCurveModel, SphereModel, ExtrudedSpectrumModel,
    ShockwaveGridModel, ExtrudedBubbleModel, WaveformRibbonModel, ConcreteRainModel,
)}
_missing = sorted(set(VISUALIZER_MODE_IDS) - set(VISUALIZER_MODE_MODELS))
if _missing:
    raise ImportError(f"Visualizer modes without a slice model: {_missing}")


def visualizer_mode_models() -> Tuple[type, ...]:
    """Every registered mode's model, in registry order."""
    return tuple(VISUALIZER_MODE_MODELS[mode_id] for mode_id in VISUALIZER_MODE_IDS)


def visualizer_slice_model(slice_id: str) -> type:
    """The model of one slice of the Visualizer section (the sliced root's ``slice_model``)."""
    if slice_id == SHARED_SLICE:
        return VisualizerSharedModel
    return VISUALIZER_MODE_MODELS[slice_id]


from core.settings.models.visualizer.composite import (  # noqa: E402 (reads the two functions above)
    DERIVED_VISUALIZER_KEYS,
    VisualizerSettings,
    activation_modes,
    plain_copy,
    visualizer_section_order,
    visualizer_section_store_rules,
)


__all__ = [
    "BubbleModel",
    "ConcreteRainModel",
    "DERIVED_VISUALIZER_KEYS",
    "DevCurveModel",
    "ExtrudedBubbleModel",
    "ExtrudedSpectrumModel",
    "HandRule",
    "KeyRule",
    "OscilloscopeModel",
    "ShockwaveGridModel",
    "SpectrumModel",
    "SphereModel",
    "VISUALIZER_MODE_MODELS",
    "VISUALIZER_ROUTE_SETTINGS",
    "VisualizerModeModel",
    "VisualizerSettings",
    "VisualizerSharedModel",
    "WaveformRibbonModel",
    "activation_modes",
    "mode_model",
    "WHEN_NOTHING_PLAYS_IDLE",
    "WHEN_NOTHING_PLAYS_PAUSE",
    "normalize_expanded_display_requested",
    "normalize_when_nothing_plays",
    "plain_copy",
    "shared_bar_rule",
    "visualizer_default",
    "visualizer_mode_models",
    "visualizer_route_value",
    "visualizer_section_order",
    "visualizer_section_store_rules",
    "visualizer_slice_model",
]
