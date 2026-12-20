"""A camera view write labels the stored Visualizer section canonical only when it was (audit of settings steps 2 and
3, 20 Dec 2026). A stored section that is not canonical (a hand edit, an import) keeps its unrepaired slices
unlabelled through an orbit save, so the next normalised write still repairs them. Before the fix, the view write
remembered every stored slice as canonical and the repair never came.

The non-canonical value is written by the test (a bool stored as an int); the repaired form is the normaliser's own
answer for the same section, never a pinned default.
"""
from __future__ import annotations

import uuid
from pathlib import Path

from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, is_mode_active
from core.settings.visualizer_settings_snapshot import (
    forget_canonical_visualizer_sections,
    normalize_visualizer_section_mapping,
    visualizer_slices_known_canonical,
)
from core.settings.visualizer_view_orbit import visualizer_view_keys

SECTION = "widgets.spotify_visualizer"
HAND_EDITED_KEY = "spectrum_mirrored"


def _manager(root: Path) -> SettingsManager:
    return SettingsManager(organization="TestOrg", application=f"TestApp_{uuid.uuid4().hex}", storage_base_dir=root)


def _orbiting_mode() -> str:
    return next(mode for mode in VISUALIZER_MODE_IDS if is_mode_active(mode) and visualizer_view_keys(mode))


def _moved_view(section, mode: str) -> dict:
    """TEST INPUT: the mode's stored view with each numeric pose value nudged."""
    view = {key: section[key] for key in visualizer_view_keys(mode)}
    return {key: (value + 0.5 if isinstance(value, (int, float)) and not isinstance(value, bool) else value)
            for key, value in view.items()}


def _hand_edited(manager: SettingsManager) -> dict:
    section = dict(manager.get(SECTION))
    section[HAND_EDITED_KEY] = int(bool(section[HAND_EDITED_KEY]))     # TEST INPUT: a bool stored as an int
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": section})
    stored = manager.get(SECTION)
    assert type(stored[HAND_EDITED_KEY]) is int                       # the store keeps the hand edit as written
    return section


def _normalised_write(manager: SettingsManager) -> None:
    enabled = dict(require_canonical_default(f"{SECTION}.mode_activation"))
    modes = [mode for mode in VISUALIZER_MODE_IDS if is_mode_active(mode)]
    enabled[modes[-1]] = not bool(enabled.get(modes[-1], True))      # TEST INPUT, NOT A DEFAULT GOLDEN
    manager.set(f"{SECTION}.mode_activation", enabled)


def test_an_orbit_save_on_a_hand_edited_section_leaves_it_to_the_next_repair(tmp_path):
    forget_canonical_visualizer_sections()
    manager = _manager(tmp_path)
    section = _hand_edited(manager)
    repaired = normalize_visualizer_section_mapping(dict(section), apply_preset_overlay=False)[HAND_EDITED_KEY]
    assert type(repaired) is not int                                  # the normaliser repairs the hand edit
    mode = _orbiting_mode()
    manager.write_visualizer_view(mode, _moved_view(manager.get(SECTION), mode))
    _normalised_write(manager)
    stored = manager.get(SECTION)[HAND_EDITED_KEY]
    assert type(stored) is type(repaired) and stored == repaired


def test_an_orbit_save_on_a_canonical_section_still_costs_identity_checks(tmp_path):
    """The fix keeps the fast path: a canonical store's view write labels the patched slices canonical, so the next
    write that holds them is answered by identity checks."""
    forget_canonical_visualizer_sections()
    manager = _manager(tmp_path)
    mode = _orbiting_mode()
    manager.set(f"{SECTION}.mode", manager.get(SECTION)["mode"])     # a normalised write labels the store
    before = manager._peek_locked("widgets")["spotify_visualizer"].slices
    assert visualizer_slices_known_canonical(before)
    manager.write_visualizer_view(mode, _moved_view(manager.get(SECTION), mode))
    after = manager._peek_locked("widgets")["spotify_visualizer"].slices
    assert any(after[slice_id] is not before[slice_id] for slice_id in after)   # the view changed a slice
    assert visualizer_slices_known_canonical(after)
