"""Extruded Spectrum's slice model: its spec's controls, plus the source profile keys its spec does not declare."""
from __future__ import annotations

from core.settings.models.visualizer._mode_model import mode_model
from core.settings.models.visualizer._spectrum_source import source_profile_rule, source_profile_rules

ExtrudedSpectrumModel = mode_model(
    "extruded_spectrum", "ExtrudedSpectrumModel", module=__name__,
    own_rules=source_profile_rules("extruded_spectrum"),
    hand_rules=(source_profile_rule("extruded_spectrum"),),
    doc="Extruded Spectrum's slice: its controls and its own Spectrum source profile.",
)
