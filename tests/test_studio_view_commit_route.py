"""A Studio commit of view keys only goes to the view write, not the Visualizers tab's whole save (camera save stall,
ruling B).

A lens edit and an orbit release with "Include current camera view" used to run the tab's generic save: the whole
``widgets`` copied, the 721-key section normalised, the Custom cache set and a whole-root ``widgets`` notice (80 to
130 ms). They now store the view's leaves in one revision with leaf notices. The stored section and the Custom cache
are what the old route stored; a commit with any other key keeps the old route.
Hidden offscreen surfaces only; nothing is shown.
"""
from __future__ import annotations

import pytest

from core.settings.visualizer_presets import CUSTOM_HOME_KEY
from core.settings.visualizer_view_orbit import visualizer_view_keys
from tests.test_studio_camera_survives_edits import (  # noqa: F401  (fixtures and the hidden-Studio session)
    CAMERA_MODES, Session, _no_open_studio, mode_dialog, no_gl_checks, settings_manager,
)

pytestmark = pytest.mark.usefixtures("native_core")

MODES = [mode for mode in ("shockwave_grid", "extruded_bubble") if mode in CAMERA_MODES]
SCENARIOS = ("orbit", "lens", "orbit_and_lens")      # a Studio orbit release / a lens edit / both together


@pytest.fixture
def own_dialog(qt_app, tmp_path):
    """``mode_dialog`` on a profile of its own per call (two runs must start from the same stored state)."""
    from PySide6.QtWidgets import QDialog, QVBoxLayout
    from core.settings.settings_manager import SettingsManager
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
    from core.settings.visualizer_presets import get_custom_preset_index
    from ui.tabs.visualizers_tab import VisualizersTab
    built, managers = [], []

    def build(mode, name):
        manager = SettingsManager(organization="SRPSSFocusedTests", application=f"ViewCommit_{name}",
                                  storage_base_dir=tmp_path / name)
        managers.append(manager)
        manager.set("widgets", {"spotify_visualizer": {
            "enabled": True, "visualizers_enabled": True, "mode": mode,
            "mode_activation": build_visualizer_mode_activation([mode]),
            f"preset_{mode}": get_custom_preset_index(mode)}})
        dialog = QDialog()
        QVBoxLayout(dialog).addWidget(tab := VisualizersTab(manager))
        tab._select_mode_page(mode)
        built.append(dialog)
        return tab
    yield build
    for dialog in built:
        dialog.deleteLater()
    qt_app.processEvents()
    for manager in managers:
        manager.flush(timeout=5.)


class Recorder:
    def __init__(self, settings) -> None:
        self.settings = settings
        self.keys: list[str] = []
        self.revision = settings._store_state_revision()
        settings.settings_changed.connect(lambda key, _value: self.keys.append(key))

    def revisions(self) -> int:
        return self.settings._store_state_revision()[0] - self.revision[0]


def _moved_values(store, mode, scenario):
    """The store's values with the scenario's keys moved to admitted, different values; the keys moved."""
    from core.settings.framed_camera import spec_for_mode
    from core.settings.visualizer_mode_settings import require_mode_settings
    spec = spec_for_mode(mode)
    before = dict(store.snapshot())
    values = dict(before)
    moved = set()
    if "orbit" in scenario:
        for suffix in ("turn", "tilt"):
            key = spec.key(suffix)
            control = require_mode_settings(mode).control(key)
            target = float(before[key]) + (0.1 if float(before[key]) + 0.1 <= control.high else -0.1)
            values[key] = float(control.admit(target, before[key]))
            moved.add(key)
    if "lens" in scenario:
        key = spec.key("camera_fov")
        control = require_mode_settings(mode).control(key)
        low, high = spec.fov_range
        pick = low + (high - low) * 0.35
        if abs(pick - float(before[key])) < 2:
            pick = low + (high - low) * 0.65
        values[key] = float(control.admit(pick, before[key]))
        moved.add(key)
    assert all(values[key] != before[key] for key in moved)
    return values, moved


def _scenario(tab, mode, scenario):
    from ui.studio.settings_link import VisualizerSettingsStore
    store = VisualizerSettingsStore(tab, mode)
    values, moved = _moved_values(store, mode, scenario)
    recorder = Recorder(tab._settings)
    store.commit(values, frozenset(moved))
    return store, recorder, moved


@pytest.mark.parametrize("scenario", SCENARIOS)
@pytest.mark.parametrize("mode", MODES)
def test_view_only_commit_is_one_revision_of_leaf_notices_and_stores_what_the_tab_save_stored(
        qt_app, own_dialog, no_gl_checks, monkeypatch, mode, scenario):
    from ui.studio import settings_link
    # The old route, on its own profile.
    monkeypatch.setattr(settings_link.VisualizerSettingsStore, "_commit_view_only", lambda *_a: False)
    old_tab = own_dialog(mode, "old")
    _scenario(old_tab, mode, scenario)
    old_section = old_tab._settings.get("widgets.spotify_visualizer")
    old_cache = old_tab._settings.get("visualizer_custom_presets")
    monkeypatch.undo()

    tab = own_dialog(mode, "new")
    _store, recorder, moved = _scenario(tab, mode, scenario)
    new_section = tab._settings.get("widgets.spotify_visualizer")
    new_cache = tab._settings.get("visualizer_custom_presets")

    assert recorder.revisions() == 1
    assert "widgets" not in recorder.keys, recorder.keys
    leaves = {key.rsplit(".", 1)[-1] for key in recorder.keys if key.startswith("widgets.spotify_visualizer.")}
    assert moved <= leaves <= set(visualizer_view_keys(mode)), recorder.keys
    differing = sorted(key for key in set(old_section) | set(new_section) if old_section.get(key) != new_section.get(key))
    assert differing == [], [(key, old_section.get(key), new_section.get(key)) for key in differing]
    assert new_cache[mode] == old_cache[mode]
    # The cache holds Custom's lens and its home: a lens leaf or a moved camera writes it, and a lens edit alone never
    # takes the view that happens to be live for Custom's home.
    assert "visualizer_custom_presets" in recorder.keys
    assert (CUSTOM_HOME_KEY in new_cache[mode]) == ("orbit" in scenario)


def test_a_commit_with_another_key_keeps_the_tab_save(qt_app, mode_dialog, no_gl_checks):
    mode = MODES[0]
    tab = mode_dialog(mode, "custom")
    from ui.studio.settings_link import VisualizerSettingsStore
    store = VisualizerSettingsStore(tab, mode)
    values, keys = _moved_values(store, mode, "orbit")
    other = next(key for key in values if key not in keys and isinstance(values[key], bool))
    values[other] = not values[other]
    recorder = Recorder(tab._settings)
    store.commit(values, frozenset(keys | {other}))
    assert "widgets" in recorder.keys


def test_an_orbit_release_with_include_view_is_view_leaf_notices_only(qt_app, mode_dialog, no_gl_checks):
    mode = MODES[0]
    session = Session(mode_dialog(mode, "custom"), mode)
    controller = session.controller
    controller.store.set_include_view(True)
    recorder = Recorder(controller.store._tab._settings)
    session.move_camera()
    assert "widgets" not in recorder.keys, recorder.keys
    assert any(key.startswith("widgets.spotify_visualizer.") for key in recorder.keys)


def test_custom_body_commit_pays_its_slice_once_with_identical_state_notices_and_revision(
        qt_app, own_dialog, no_gl_checks, monkeypatch):
    """The commit through the store's preparation and the previous direct normalisation store the same state, with
    the same notices and revision, and each pays the edited mode's slice at most once and no other (the store write
    holds the slices the first normalisation remembered; the second commit of the same values finds them all)."""
    from core.settings import sliced_roots
    from core.settings.visualizer_mode_settings import require_mode_settings
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
    from core.settings.visualizer_settings_snapshot import normalize_visualizer_section_mapping
    from ui.studio.settings_link import VisualizerSettingsStore
    mode = "waveform_ribbon"
    slice_pass = sliced_roots._slice_pass
    control = require_mode_settings(mode).control("waveform_ribbon_pulse_speed")
    records = []
    for baseline in (True, False):
        tab = own_dialog(mode, "baseline" if baseline else "prepared")
        manager = tab._settings
        store = VisualizerSettingsStore(tab, mode)
        values = dict(store.snapshot())
        values[control.key] = control.low if values[control.key] != control.low else control.high
        calls = []

        def counted(root, slice_id, *args, **kwargs):
            calls.append(slice_id)
            return slice_pass(root, slice_id, *args, **kwargs)
        with monkeypatch.context() as patch:
            patch.setattr(sliced_roots, "_slice_pass", counted)
            if baseline:
                # The previous UI merge normalised directly and supplied no prepared value to the manager.
                patch.setattr(manager, "prepare_visualizer_section_for_write",
                              lambda section: normalize_visualizer_section_mapping(section, apply_preset_overlay=False))
            recorder = Recorder(manager)
            result = store.commit(values, frozenset((control.key,)))
        assert calls.count(mode) <= 1 and set(calls) <= {mode}, calls
        custom = manager.get(VISUALIZER_CUSTOM_STORAGE_KEY)
        assert custom[mode] and custom[mode][control.key] == result[control.key]
        records.append((manager.get("widgets.spotify_visualizer"), custom,
                        recorder.keys, recorder.revisions(), dict(result)))
    assert records[0] == records[1]


def test_curated_body_draft_does_not_prepare_a_store_write(
        qt_app, mode_dialog, no_gl_checks, monkeypatch):
    from core.settings.visualizer_mode_settings import require_mode_settings
    from ui.studio.settings_link import VisualizerSettingsStore
    mode = "waveform_ribbon"
    tab = mode_dialog(mode, "curated")
    manager = tab._settings
    store = VisualizerSettingsStore(tab, mode)
    values = dict(store.snapshot())
    control = require_mode_settings(mode).control("waveform_ribbon_pulse_speed")
    values[control.key] = control.low if values[control.key] != control.low else control.high
    before = manager.get("widgets.spotify_visualizer")
    recorder = Recorder(manager)

    def unexpected(*_args, **_kwargs):
        pytest.fail("a curated read-only draft prepared a store write")
    monkeypatch.setattr(manager, "prepare_visualizer_section_for_write", unexpected)
    result = store.commit(values, frozenset((control.key,)))
    assert result[control.key] == values[control.key]
    assert store.holds_draft()
    assert manager.get("widgets.spotify_visualizer") is before                 # the stored section itself
    assert recorder.revisions() == 0 and recorder.keys == []
