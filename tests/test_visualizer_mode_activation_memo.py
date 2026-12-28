"""Audit G6 item 1 (what remained): a mode switch's activation is resolved once per set of inputs at the Settings
owner, ``SettingsManager.get`` copies a stored value once, and the expanded preset announce reads only its keys.

Every input here is written by the test (a mode-enable set, a mode, a cache-only catalogue replacement); no preset
contents are asserted: results are compared with the uncached resolution of the same stored section.
"""
from __future__ import annotations

import uuid
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

import core.settings.visualizer_presets as visualizer_presets
from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, is_mode_active
from core.settings.visualizer_settings_snapshot import ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS
from tests._display_manager_doubles import admit_double

SECTION = "widgets.spotify_visualizer"
MODES = tuple(mode for mode in VISUALIZER_MODE_IDS if is_mode_active(mode))


def _manager(root: Path) -> SettingsManager:
    return SettingsManager(organization="TestOrg", application=f"TestApp_{uuid.uuid4().hex}", storage_base_dir=root)


def _uncached(manager: SettingsManager, mode: str):
    return resolve_visualizer_mode_activation(manager.get(SECTION), mode)


def _same_result(a, b) -> bool:
    return a.activation == b.activation and a.model.kwargs() == b.model.kwargs()


def test_a_mode_write_keeps_every_modes_resolved_activation(tmp_path):
    manager = _manager(tmp_path)
    first = {mode: manager.resolve_visualizer_mode_activation(mode) for mode in MODES[:3]}
    for mode in MODES[:3]:
        manager.set(f"{SECTION}.mode", mode)                 # what each completed switch persists
        for target, resolved in first.items():
            again = manager.resolve_visualizer_mode_activation(target)
            assert again.activation is resolved.activation and again.model is resolved.model
            assert _same_result(again, _uncached(manager, target))


def test_a_settings_edit_drops_the_resolved_activations(tmp_path):
    manager = _manager(tmp_path)
    mode = MODES[0]
    before = manager.resolve_visualizer_mode_activation(mode)
    enabled = dict(require_canonical_default(f"{SECTION}.mode_activation"))
    enabled[MODES[-1]] = not bool(enabled.get(MODES[-1], True))   # TEST INPUT, NOT A DEFAULT GOLDEN
    manager.set(f"{SECTION}.mode_activation", enabled)
    after = manager.resolve_visualizer_mode_activation(mode)
    assert after.model is not before.model
    assert _same_result(after, _uncached(manager, mode))


def test_a_catalogue_rebuild_drops_the_resolved_activations(tmp_path, monkeypatch):
    manager = _manager(tmp_path)
    mode = MODES[0]
    before = manager.resolve_visualizer_mode_activation(mode)
    # A rebuild replaces a mode's list; the same entries in a new list stand for it without touching any preset.
    monkeypatch.setitem(visualizer_presets._PRESETS, mode, list(visualizer_presets._PRESETS[mode]))
    after = manager.resolve_visualizer_mode_activation(mode)
    assert after.model is not before.model
    assert _same_result(after, _uncached(manager, mode))


@pytest.mark.parametrize("mode", MODES)
def test_the_activation_never_reads_the_shared_rainbow_mirrors(tmp_path, mode):
    manager = _manager(tmp_path)
    section = manager.get(SECTION)
    flipped = deepcopy(section)
    flipped["rainbow_enabled"] = not bool(section["rainbow_enabled"])
    flipped["rainbow_speed"] = float(section["rainbow_speed"]) + 1.25
    assert set(ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS) == {"rainbow_enabled", "rainbow_speed"}
    assert _same_result(resolve_visualizer_mode_activation(flipped, mode),
                        resolve_visualizer_mode_activation(section, mode))


def test_get_returns_the_stored_value_itself_and_it_cannot_change_the_store(tmp_path):
    """A read costs nothing (proposal 3): ``get`` hands out the stored, read-only section with no copy, and any change
    of it (at any depth) raises instead of reaching the store. Negative control: a ``get`` that copies fails the
    identity check, a store that keeps plain values fails the read-only checks."""
    from core.settings.stored_values import StoredValueReadOnly

    manager = _manager(tmp_path)
    stored = manager._settings.peek("widgets")["spotify_visualizer"]
    expected = deepcopy(stored)
    value = manager.get(SECTION)
    assert value is stored and value == expected
    with pytest.raises(StoredValueReadOnly):
        value["mode_activation"][MODES[0]] = "mutated"
    with pytest.raises(StoredValueReadOnly):
        value["mode"] = "mutated"
    assert manager.get(SECTION) == expected
    assert manager.get(f"{SECTION}.mode_activation") == expected["mode_activation"]


def test_the_expanded_preset_announce_reads_only_its_keys(tmp_path):
    from tests._display_manager_doubles import bare_display_manager
    from widgets.spotify_visualizer.expanded_overlays import resolve_active_preset_display_name

    manager = _manager(tmp_path)
    manager.set(f"{SECTION}.mode", MODES[1])
    announced: list[str] = []
    scene = SimpleNamespace(announce_visualizer_preset=lambda name, reveal=False: announced.append(name))
    display = bare_display_manager(settings_manager=manager)
    admit_double(display, display=SimpleNamespace(is_retired=False, runtime=SimpleNamespace(scene_controller=scene)))
    expected = resolve_active_preset_display_name(manager.get(SECTION))

    reads: list[str] = []
    real_get = manager.get
    manager.get = lambda key, *args: reads.append(key) or real_get(key, *args)
    display.expanded_overlays.announce_preset()

    assert reads and SECTION not in reads
    assert announced == [expected]


def test_the_expanded_overlays_publish_reads_only_its_keys(tmp_path):
    """Every widgets write republishes the overlays (the engine's settings route): a copy of the whole section there
    cost each preset click ~5-14 ms of GUI time (19 Dec)."""
    from tests._display_manager_doubles import bare_display_manager
    from widgets.spotify_visualizer.expanded_overlays import (
        resolve_active_preset_display_name,
        resolve_expanded_overlay_config,
    )

    manager = _manager(tmp_path)
    manager.set(f"{SECTION}.mode", MODES[1])
    configured: list[dict] = []
    announced: list[str] = []
    scene = SimpleNamespace(set_visualizer_expanded_overlay_config=configured.append,
                            announce_visualizer_preset=lambda name, reveal=False: announced.append(name),
                            set_visualizer_overlay_media_model=lambda _model: None,
                            set_visualizer_overlay_stats_model=lambda _model: None)
    display = bare_display_manager(settings_manager=manager)
    admit_double(display, display=SimpleNamespace(is_retired=False, runtime=SimpleNamespace(scene_controller=scene)))
    whole = manager.get(SECTION)

    reads: list[str] = []
    real_get = manager.get
    manager.get = lambda key, *args: reads.append(key) or real_get(key, *args)
    display.expanded_overlays.publish()

    assert reads and SECTION not in reads
    assert configured == [resolve_expanded_overlay_config(whole)]
    assert announced == [resolve_active_preset_display_name(whole)]
