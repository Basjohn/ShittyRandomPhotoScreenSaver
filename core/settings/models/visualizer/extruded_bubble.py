"""Extruded Bubble's slice model: every key is its Settings spec's control."""
from __future__ import annotations

from core.settings.models.visualizer._mode_model import mode_model

ExtrudedBubbleModel = mode_model("extruded_bubble", "ExtrudedBubbleModel", module=__name__,
                                 doc="Extruded Bubble's slice: its controls.")
