"""The shared Rainbow mirrors and the active mode's own members (the audit of settings steps 2 and 3, 20 Dec).

A mode with a Rainbow family stores its members, and the shared mirrors the runtime reads must hold the same values,
also for a hand-edited value of no usable type. A mode with no Rainbow family has no members: a stray member key in its
slice is dropped, and it must never reach the mirrors either, or the first normalising pass is not a fixed point."""
from __future__ import annotations

from copy import deepcopy

import pytest

from core.settings.defaults import get_default_settings
from core.settings.models.visualizer import VisualizerSettings
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    get_owned_mode_setting_keys,
    get_setting_prefixes,
)
from core.settings.visualizer_migrations import LegacyVisualizerInput, find_legacy_visualizer_input
from core.settings.visualizer_settings_snapshot import normalize_visualizer_section_mapping

_OWNING = [mode for mode in VISUALIZER_MODE_IDS if get_owned_mode_setting_keys(mode, "rainbow")]
_NOT_OWNING = [mode for mode in VISUALIZER_MODE_IDS if not get_owned_mode_setting_keys(mode, "rainbow")]


def _section(mode: str) -> dict:
    section = deepcopy(get_default_settings()["widgets"]["spotify_visualizer"])
    section["mode"] = mode
    return section


def test_both_kinds_of_mode_exist():
    assert _OWNING and _NOT_OWNING


@pytest.mark.parametrize("mode", _OWNING)
@pytest.mark.parametrize("junk", ["abc", None, [1]])
def test_a_junk_active_member_and_its_mirror_agree(mode, junk):
    keys = get_owned_mode_setting_keys(mode, "rainbow")
    section = _section(mode)
    section[keys["rainbow_speed"]] = junk
    stored = normalize_visualizer_section_mapping(section)
    assert stored["rainbow_speed"] == stored[keys["rainbow_speed"]]
    composite = VisualizerSettings.from_mapping(section, apply_preset_overlay=False)
    assert composite.shared.rainbow_speed == getattr(composite.mode_model(mode), keys["rainbow_speed"])
    assert normalize_visualizer_section_mapping(stored) == stored                     # a fixed point


@pytest.mark.parametrize("mode", _NOT_OWNING)
def test_a_stray_member_key_never_reaches_the_mirrors(mode):
    section = _section(mode)
    clean = normalize_visualizer_section_mapping(section)
    stray = f"{get_setting_prefixes(mode)[0]}rainbow_speed"
    section[stray] = 0.97 if clean["rainbow_speed"] != 0.97 else 0.13
    section[f"{get_setting_prefixes(mode)[0]}rainbow_enabled"] = not clean["rainbow_enabled"]
    if find_legacy_visualizer_input({key: section[key] for key in section if key.endswith(("rainbow_speed",
                                                                                         "rainbow_enabled"))}):
        # A retired Rainbow family (Sphere's): the keys are old input, migrated at load and refused on the hot path.
        with pytest.raises(LegacyVisualizerInput):
            normalize_visualizer_section_mapping(section)
        return
    stored = normalize_visualizer_section_mapping(section)
    assert stray not in stored
    assert (stored["rainbow_speed"], stored["rainbow_enabled"]) == (clean["rainbow_speed"], clean["rainbow_enabled"])
    assert normalize_visualizer_section_mapping(stored) == stored                     # a fixed point
