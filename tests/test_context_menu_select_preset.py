"""Select Preset in the saver's context menu, and the one preset switch it shares with Settings' slider.

Presets are mutable and change often: nothing here names, counts or pins a preset. The mode is the first active one
whose catalogue offers two curated presets this run draws, and every expectation comes from the preset owner
(``visualizer_presets``) over that catalogue as it is now.
"""
from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject

from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_drawable import preset_unmet_reason
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    build_visualizer_mode_activation,
    get_preset_key,
    is_mode_active,
)
from core.settings.visualizer_presets import (
    CUSTOM_HOME_KEY,
    VISUALIZER_CUSTOM_STORAGE_KEY,
    build_normalized_custom_snapshot,
    get_active_preset_index,
    get_custom_preset_index,
    get_preset_count,
    get_preset_names,
    resolve_preset_index_from_mapping,
)
from rendering.quick.context_menu import (
    SELECT_PRESET_ACTION,
    QuickContextMenuModel,
    QuickPresetMenuRows,
    build_quick_context_menu_entries,
)
from tests._display_manager_doubles import bare_display_manager, display_unit_double, visualizer_owner_double

_SECTION = "widgets.spotify_visualizer"


def _drawable_curated(mode: str) -> list[int]:
    return [index for index in range(get_custom_preset_index(mode)) if not preset_unmet_reason(mode, index)]


@pytest.fixture(scope="module")
def mode() -> str:
    for candidate in VISUALIZER_MODE_IDS:
        if is_mode_active(candidate) and get_preset_count(candidate) >= 3 and len(_drawable_curated(candidate)) >= 2:
            return candidate
    pytest.skip("no active mode offers two curated presets this run draws")


def _store(tmp_path, mode: str, preset_index: int) -> SettingsManager:
    manager = SettingsManager(organization="SRPSSFocusedTests", application=f"SelectPreset_{tmp_path.name}",
                              storage_base_dir=tmp_path)
    section = deepcopy(require_canonical_default(_SECTION))
    section.update({"enabled": True, "visualizers_enabled": True, "mode": mode,
                    "mode_activation": build_visualizer_mode_activation([mode]),
                    get_preset_key(mode): preset_index})
    manager.set("widgets", {"spotify_visualizer": section})
    return manager


def _entries(preset_entries) -> tuple:
    return build_quick_context_menu_entries(
        transition_names=("Crossfade",), current_transition="Crossfade", random_enabled=False,
        random_selectable=False, visualizer_modes=(("m", "M"),), current_visualizer="m", visualizer_available=True,
        dimming_enabled=False, interaction_mode_enabled=False, interaction_mode_locked=False, edit_mode_active=False,
        preset_entries=preset_entries,
    )


class _Owner:
    """The admitted Visualizer owner's same-mode preset seam: records each request and completes it at once, as a
    fully presented activation does."""

    def __init__(self, mode: str) -> None:
        self.requests: list[tuple[str, dict]] = []
        self.double = visualizer_owner_double(SimpleNamespace(mode_id=mode, settings_model=None),
                                              request_preset_change=self.request_preset_change)

    def request_preset_change(self, target_mode, **kwargs):
        self.requests.append((target_mode, kwargs))
        kwargs["on_complete"](target_mode)
        return True


def _saver(store: SettingsManager, mode: str, monkeypatch):
    owner = _Owner(mode)
    manager = bare_display_manager(_quick_visualizer_owner=owner.double, settings_manager=store)
    finished: list[bool] = []
    monkeypatch.setattr(manager, "_finish_quick_visualizer_activation", lambda: finished.append(True))
    return manager, owner, finished


def _menu(manager, store: SettingsManager, mode: str, parent: QObject):
    rows = QuickPresetMenuRows().rows(mode, get_active_preset_index(store, mode))
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1, parent=parent)
    model.replace_entries(_entries(rows))
    unit = display_unit_double(screen_index=0)
    from engine.display_manager import DisplayManager

    model.set_action_handler(lambda action, payload: DisplayManager._handle_quick_context_action(
        manager, unit, action, payload))
    return model, rows


# --- the rows ------------------------------------------------------------------------------------------------------------

def test_select_preset_is_in_the_menu_beside_change_visualizer_with_the_owners_rows(mode):
    active = _drawable_curated(mode)[0]
    rows = QuickPresetMenuRows().rows(mode, active)
    assert [row.label for row in rows] == get_preset_names(mode)          # Settings' order, Custom last
    assert [row.checked for row in rows] == [index == active for index in range(len(rows))]
    assert {row.action_id for row in rows} == {SELECT_PRESET_ACTION}
    assert [row.enabled for row in rows] == [not preset_unmet_reason(mode, index) for index in range(len(rows))]
    labels = [entry.label for entry in _entries(rows)]
    assert labels.index("⟳  Select Preset") == labels.index("⟳  Change Visualizer") + 1
    assert "⟳  Select Preset" not in [entry.label for entry in _entries(())]


def test_rows_are_rebuilt_only_when_the_catalogue_mode_or_active_preset_changes(mode, monkeypatch):
    import core.settings.visualizer_presets as presets

    first, second = _drawable_curated(mode)[:2]
    rows = QuickPresetMenuRows()
    built = rows.rows(mode, first)
    assert rows.rows(mode, first) is built                                # an open with nothing changed builds nothing
    moved = rows.rows(mode, second)
    assert moved is not built and [row.checked for row in moved].index(True) == second
    # A reload replaces the mode's list (the catalogue token changes): the rows are built again.
    monkeypatch.setitem(presets._PRESETS, mode, list(presets._PRESETS[mode]))
    assert rows.rows(mode, second) is not moved


def test_a_mode_without_a_preset_to_pick_has_no_submenu(mode, monkeypatch):
    import core.settings.visualizer_presets as presets

    custom_alone = list(presets.get_presets(mode))[-1:]
    monkeypatch.setattr(presets, "get_presets", lambda _mode: custom_alone)
    assert QuickPresetMenuRows().rows(mode, 0) == ()

    def unreadable(_mode):
        raise presets.NoAuthoredPresets(_mode)

    monkeypatch.setattr(presets, "get_presets", unreadable)
    assert QuickPresetMenuRows().rows(mode, 0) == ()


# --- picking a preset ------------------------------------------------------------------------------------------------------

def test_a_menu_pick_switches_the_stored_preset_through_the_same_mode_activation(mode, tmp_path, monkeypatch, qt_app):
    source, target = _drawable_curated(mode)[:2]
    store = _store(tmp_path, mode, source)
    manager, owner, finished = _saver(store, mode, monkeypatch)
    parent = QObject()
    model, _rows = _menu(manager, store, mode, parent)

    assert model.open_at(5.0, 5.0)
    assert model.requestAction(SELECT_PRESET_ACTION, f"{mode}:{target}", True) is True
    assert not model.menuVisible
    [(requested_mode, kwargs)] = owner.requests                        # the preset seam, never a mode change
    assert requested_mode == mode
    assert kwargs["resolved_activation"].preset_index == target
    assert get_active_preset_index(store, mode) == target                 # persisted on completion
    assert finished == [True]                                             # menus refreshed: the new row is checked
    assert QuickPresetMenuRows().rows(mode, get_active_preset_index(store, mode))[target].checked


def test_custom_round_trips_through_the_menu(mode, tmp_path, monkeypatch, qt_app):
    custom, target = get_custom_preset_index(mode), _drawable_curated(mode)[0]
    store = _store(tmp_path, mode, custom)
    before = build_normalized_custom_snapshot(mode, store.get(_SECTION))
    manager, owner, _finished = _saver(store, mode, monkeypatch)
    parent = QObject()

    for pick in (target, custom):
        model, _rows = _menu(manager, store, mode, parent)
        assert model.open_at(5.0, 5.0)
        assert model.requestAction(SELECT_PRESET_ACTION, f"{mode}:{pick}", True) is True
        assert get_active_preset_index(store, mode) == pick
        if pick == target:                                                # leaving Custom kept it
            assert isinstance(store.get(VISUALIZER_CUSTOM_STORAGE_KEY).get(mode), dict)
    assert build_normalized_custom_snapshot(mode, store.get(_SECTION)) == before
    assert len(owner.requests) == 2


def test_the_guard_refuses_unadmitted_stale_and_current_picks(mode, tmp_path, monkeypatch, qt_app):
    """Negative controls: only a row the open menu admits reaches the owner, and only for the running mode."""
    source, target = _drawable_curated(mode)[:2]
    store = _store(tmp_path, mode, source)
    manager, owner, _finished = _saver(store, mode, monkeypatch)
    parent = QObject()
    model, _rows = _menu(manager, store, mode, parent)

    assert model.requestAction(SELECT_PRESET_ACTION, f"{mode}:{target}", True) is False       # menu not open
    assert model.open_at(5.0, 5.0)
    assert model.requestAction(SELECT_PRESET_ACTION, f"{mode}:{get_preset_count(mode)}", True) is False  # no such row
    assert model.requestAction(SELECT_PRESET_ACTION, f"{mode}:{source}", True) is False       # already selected
    other = next(m for m in VISUALIZER_MODE_IDS if m != mode)
    assert manager._handle_quick_context_action(display_unit_double(), SELECT_PRESET_ACTION, f"{other}:{target}") \
        is False                                                          # the mode changed under the open menu
    assert owner.requests == []
    assert get_active_preset_index(store, mode) == source
    model.close()
    assert model.requestAction(SELECT_PRESET_ACTION, f"{mode}:{target}", True) is False       # a closed generation
    assert owner.requests == []


# --- Settings' slider through the same owner ------------------------------------------------------------------------------

@pytest.mark.qt
def test_settings_preset_slider_switches_through_the_shared_owner(mode, tmp_path, monkeypatch, qt_app):
    from core.animation import AnimationManager
    import ui.tabs.visualizer_settings_context as context
    from ui.settings_dialog import SettingsDialog

    calls: list[tuple[int, int]] = []
    real = context.select_visualizer_preset

    def recording(mode_key, index, config, **kwargs):
        calls.append((index, kwargs["source_index"]))
        return real(mode_key, index, config, **kwargs)

    monkeypatch.setattr(context, "select_visualizer_preset", recording)
    custom, target = get_custom_preset_index(mode), _drawable_curated(mode)[0]
    store = _store(tmp_path, mode, custom)
    dialog = SettingsDialog(store, AnimationManager())                   # never shown
    try:
        dialog._switch_tab(dialog._tab_index_for_key("visualizers"), animate=False)
        tab = dialog.__dict__["visualizers_tab"]
        tab._select_mode_page(mode)
        slider = tab._get_visualizer_preset_slider(mode)
        shown = build_normalized_custom_snapshot(mode, tab._build_current_spotify_visualizer_config(
            store.get(_SECTION)))

        slider._slider.setValue(target)                                   # the user's move: its real signal
        tab._flush_pending_visualizer_save()
        assert resolve_preset_index_from_mapping(mode, store.get(_SECTION)) == target
        kept = store.get(VISUALIZER_CUSTOM_STORAGE_KEY)[mode]               # leaving Custom kept what it showed
        assert {key: value for key, value in kept.items() if key != CUSTOM_HOME_KEY} == shown

        slider._slider.setValue(custom)
        tab._flush_pending_visualizer_save()
        assert resolve_preset_index_from_mapping(mode, store.get(_SECTION)) == custom
        assert build_normalized_custom_snapshot(mode, store.get(_SECTION)) == shown
        assert calls == [(target, custom), (custom, target)]
    finally:
        dialog.close()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert store.flush(timeout=5.0)
