"""Waveform Ribbon's slice model: every key is its Settings spec's control."""
from __future__ import annotations

from core.settings.models.visualizer._mode_model import mode_model

WaveformRibbonModel = mode_model("waveform_ribbon", "WaveformRibbonModel", module=__name__,
                                 doc="Waveform Ribbon's slice: its controls.")
