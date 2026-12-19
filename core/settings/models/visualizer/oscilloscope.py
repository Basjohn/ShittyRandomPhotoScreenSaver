"""Oscilloscope's slice model: every key is its Settings spec's control."""
from __future__ import annotations

from core.settings.models.visualizer._mode_model import mode_model

OscilloscopeModel = mode_model("oscilloscope", "OscilloscopeModel", module=__name__,
                               doc="Oscilloscope's slice: its controls.")
