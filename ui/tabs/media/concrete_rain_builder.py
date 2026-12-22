"""Concrete Rain's Settings body: the preset row and the Studio launcher (every control is edited in the Studio)."""
from ui.tabs.media.spec_mode_builder import build_studio_owned_mode_ui

INTRO = "The rain, the light, the wet street and the camera are all edited live in the Studio."


def build_concrete_rain_ui(tab, parent_layout) -> None:
    build_studio_owned_mode_ui(tab, parent_layout, "concrete_rain", INTRO)
