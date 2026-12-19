"""Controller-owned presentation-only Visualizer configuration state.

The state is initialized once from canonical Visualizer defaults for the active
mode, then receives the resolved preset/settings overlay.  Immutable frame
capture therefore consumes a complete configuration contract and never owns a
second set of product fallback values.
"""
from __future__ import annotations

from typing import Any


class VisualizerPresentationState:
    """Single presentation-neutral host for one generation's renderer config."""

    def __init__(self, controller: Any) -> None:
        object.__setattr__(self, "_controller", controller)

    @property
    def runtime_controller(self) -> Any:
        return self._controller


def install_default_presentation_state(state: VisualizerPresentationState) -> None:
    """Initialize presentation config from the one canonical defaults source."""

    from core.settings.default_contract import get_raw_default_settings
    from core.settings.visualizer_mode_registry import get_resolved_mode_setting_keys
    from widgets.spotify_visualizer.config_applier import (
        apply_presentation_vis_mode_kwargs,
    )

    defaults = dict(get_raw_default_settings()["widgets"]["spotify_visualizer"])
    mode_id = str(state.runtime_controller.mode_id)
    shared_bar_keys = get_resolved_mode_setting_keys(mode_id, "shared_bar")
    if shared_bar_keys:
        for shared_key, persisted_key in shared_bar_keys.items():
            if persisted_key not in defaults:
                raise KeyError(
                    "canonical Visualizer defaults missing resolved shared-bar key "
                    f"{persisted_key!r} for mode {mode_id!r}"
                )
            defaults[shared_key] = defaults[persisted_key]
    # The 3D Detail tier, as the canonical 3D Settings resolve it for this mode (the runtime's
    # activation passes the stored settings' tier through the same key).
    from core.settings.scene3d_quality import resolve_visualizer_tier
    from rendering.quick.bootstrap import last_validated_gpu

    defaults["scene3d_detail"] = resolve_visualizer_tier(None, mode_id, gpu=last_validated_gpu())
    # Every 3D quality feature's attribute exists (a mode's frame reads its own), off (a method at its first choice,
    # Render Method's Native) until the activation passes the stored one: a frame drawn without it (the reference and
    # replay harnesses) draws at full rate and size (box 2.3).
    from core.settings.scene3d_quality_features import QUALITY_FEATURES

    for feature_id, feature in QUALITY_FEATURES.items():
        defaults[f"scene3d_{feature_id}"] = feature.choices[0] if feature.kind == "method" else False
    apply_presentation_vis_mode_kwargs(state, defaults)
    if not hasattr(state, "_backdrop"):
        state._backdrop = None            # the reflected wallpaper, kept by the owner (backdrop.py)
    if not hasattr(state, "_backdrop_blend_s"):
        state._backdrop_blend_s = None    # its crossfade: the bringing transition's duration, if any


__all__ = ["VisualizerPresentationState", "install_default_presentation_state"]
