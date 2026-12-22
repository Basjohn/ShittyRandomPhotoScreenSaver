"""Concrete Rain's slice model: every key is its Settings spec's control."""
from __future__ import annotations

from core.settings.models.visualizer._mode_model import mode_model

ConcreteRainModel = mode_model("concrete_rain", "ConcreteRainModel", module=__name__,
                               doc="Concrete Rain's slice: its controls.")
