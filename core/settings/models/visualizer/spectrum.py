"""Spectrum's slice model: its spec's controls, plus its own source profile (smoothing and the shape record)."""
from __future__ import annotations

from core.settings.models.visualizer._mode_model import mode_model
from core.settings.models.visualizer._spectrum_source import spectrum_own_rules

SpectrumModel = mode_model("spectrum", "SpectrumModel", module=__name__, own_rules=spectrum_own_rules(),
                           doc="Spectrum's slice: its controls and its own source profile.")
