"""Bubble typed Settings binding (the stored gradient label is current: older labels are migrated at load)."""
from collections.abc import Mapping

from core.settings.bubble_gradient_semantics import CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION
from ui.tabs.media.spec_mode_builder import collect_spec_mode_settings, load_spec_mode_settings


def load_bubble_mode_settings(tab, spotify_vis_config) -> None:
    load_spec_mode_settings(tab, "bubble", dict(spotify_vis_config) if isinstance(spotify_vis_config, Mapping) else {})


def collect_bubble_mode_settings(tab) -> dict:
    values = collect_spec_mode_settings(tab, "bubble")
    values["bubble_gradient_semantics_version"] = CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION
    return values
