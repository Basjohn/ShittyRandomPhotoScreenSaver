"""A mode with no analysis notches of its own reads Spectrum's stored analysis split at activation (audit of settings
steps 2 and 3, 20 Dec 2026): the activation borrows ``spectrum_mirrored`` and both notch lists
(``get_borrowed_setting_keys``), so ``resolve_mode_source_config`` hands the engine the stored split, as the flat model
did before step 3, and not the canonical one.

Every split here is written by the test; expectations come from the whole-section model of the same section, never
from a default or a preset.
"""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.models.visualizer import VisualizerSettings
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation
from core.settings.visualizer_mode_registry import (
    SPECTRUM_ANALYSIS_SPLIT_KEYS,
    VISUALIZER_MODE_IDS,
    get_borrowed_setting_keys,
    is_mode_active,
    mode_reads_spectrum_analysis_split,
)
from widgets.spotify_visualizer.source_config_applier import resolve_mode_source_config

SECTION = "widgets.spotify_visualizer"
SPLIT_READERS = tuple(mode for mode in VISUALIZER_MODE_IDS
                      if is_mode_active(mode) and mode_reads_spectrum_analysis_split(mode))


def _moved_split(section: dict) -> dict:
    """TEST INPUT: the linear split with every inner boundary moved, and the linear split chosen."""
    linear = [list(point) for point in require_canonical_default(f"{SECTION}.spectrum_notch_positions_linear")]
    for point in linear[1:-1]:
        point[0] = round(float(point[0]) + 0.05, 3)
    moved = dict(section)
    moved["spectrum_notch_positions_linear"] = linear
    moved["spectrum_mirrored"] = not bool(require_canonical_default(f"{SECTION}.spectrum_mirrored"))
    return moved


def _expected_split(section: dict) -> list:
    whole = VisualizerSettings.from_mapping(section)
    key = "spectrum_notch_positions_mirrored" if whole.spectrum_mirrored else "spectrum_notch_positions_linear"
    return [list(point) for point in getattr(whole, key)]


def _engine_split(mode: str, model) -> list:
    return [list(point) for point in resolve_mode_source_config(mode, model.kwargs())["_source_analysis_notches"]]


def _manager(root: Path) -> SettingsManager:
    return SettingsManager(organization="TestOrg", application=f"TestApp_{uuid.uuid4().hex}", storage_base_dir=root)


def test_some_mode_reads_the_spectrum_split():
    assert SPLIT_READERS
    for mode in SPLIT_READERS:
        assert set(SPECTRUM_ANALYSIS_SPLIT_KEYS) <= set(get_borrowed_setting_keys(mode))


@pytest.mark.parametrize("mode", SPLIT_READERS)
def test_the_activation_hands_the_engine_spectrums_stored_split(tmp_path, mode):
    section = _moved_split(_manager(tmp_path).get(SECTION))
    expected = _expected_split(section)
    canonical = _expected_split(_manager(tmp_path / "canonical").get(SECTION))
    assert expected != canonical                                   # the test input really moves the split
    resolved = resolve_visualizer_mode_activation(dict(section), mode)
    assert _engine_split(mode, resolved.model) == expected


@pytest.mark.parametrize("mode", SPLIT_READERS)
def test_an_edit_of_the_split_reaches_the_remembered_activation(tmp_path, mode):
    manager = _manager(tmp_path)
    before = _engine_split(mode, manager.resolve_visualizer_mode_activation(mode).model)
    moved = _moved_split(manager.get(SECTION))
    for key in SPECTRUM_ANALYSIS_SPLIT_KEYS:
        manager.set(f"{SECTION}.{key}", moved[key])
    after = _engine_split(mode, manager.resolve_visualizer_mode_activation(mode).model)
    assert after != before
    assert after == _expected_split(manager.get(SECTION))
