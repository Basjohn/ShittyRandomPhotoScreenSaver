"""Typed readings of the stored settings: interaction, shadows and the Visualizer's.

A widget's own settings are read by its spec (``core/settings/widget_settings.py``) or by its card."""
from core.settings.models._core import (  # noqa: F401
    InputSettings,
    ShadowSettings,
)

from core.settings.models._visualizer_helpers import (  # noqa: F401
    PER_MODE_TECHNICAL_MODES,
    _ACTIVE_MODE_SHARED_VISUAL_KEYS,
    _ACTIVE_MODE_TECHNICAL_KEYS,
    _clamp_lane_strength,
    _normalize_spectrum_lane_strengths,
    _normalize_spectrum_linear_notches,
    _resolve_active_mode_technical_state,
    _resolve_active_mode_shared_visual_state,
)

from core.settings.models.visualizer import (  # noqa: F401
    VisualizerSettings,
    WHEN_NOTHING_PLAYS_IDLE,
    WHEN_NOTHING_PLAYS_PAUSE,
    VisualizerSharedModel,
    normalize_expanded_display_requested,
    normalize_when_nothing_plays,
)
