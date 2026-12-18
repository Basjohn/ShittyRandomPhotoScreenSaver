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


def _custom_edit(mode: str) -> tuple[str, float]:
    """A Custom value no curated preset (nor the default) holds: a plain slider of the mode's spec, at a step-exact
    value read from the spec and the catalogue as they are now."""
    from core.settings.visualizer_mode_settings import Slider, mode_settings
    from core.settings.visualizer_presets import get_preset_settings

    curated = [get_preset_settings(mode, index) for index in range(get_custom_preset_index(mode))]
    for control in mode_settings(mode).controls:
        if (not isinstance(control, Slider) or control.when or control.enabled_when or control.needs
                or control.percent or control.integer or control.display_multiplier != 1.0):
            continue
        default = require_canonical_default(f"{_SECTION}.{control.key}")
        held = [value for value in (default, *(preset.get(control.key, default) for preset in curated))
                if isinstance(value, (int, float)) and not isinstance(value, bool)]
        step = 1.0 / control.scale
        for k in range(1, 50):
            value = round(round((control.low + (control.high - control.low) * k / 50) / step) * step,
                          control.decimals)
            if (control.low < value < control.high and all(abs(value - other) > 2 * step for other in held)
                    and control.admit(value, default) == value):
                return control.key, value
    pytest.skip(f"{mode} has no plain slider to hold a distinct Custom value")


def _store(tmp_path, mode: str, preset_index: int, edit: tuple[str, float] | None = None) -> SettingsManager:
    manager = SettingsManager(organization="SRPSSFocusedTests", application=f"SelectPreset_{tmp_path.name}",
                              storage_base_dir=tmp_path)
    section = deepcopy(require_canonical_default(_SECTION))
    section.update({"enabled": True, "visualizers_enabled": True, "mode": mode,
                    "mode_activation": build_visualizer_mode_activation([mode]),
                    get_preset_key(mode): preset_index})
    if edit is not None:
        section[edit[0]] = edit[1]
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
    """The admitted Visualizer owner's same-mode preset seam: records each request and holds its completion until
    ``complete`` (a fully presented activation completes later, on the presentation's edge). ``accepts`` False refuses
    the request, as a busy transaction does."""

    def __init__(self, mode: str) -> None:
        self.requests: list[tuple[str, dict]] = []
        self.accepts = True
        self._pending: list[tuple[str, object]] = []
        self.double = visualizer_owner_double(SimpleNamespace(mode_id=mode, settings_model=None),
                                              request_preset_change=self.request_preset_change)

    def request_preset_change(self, target_mode, **kwargs):
        self.requests.append((target_mode, kwargs))
        if self.accepts:
            self._pending.append((target_mode, kwargs["on_complete"]))
        return self.accepts

    def complete(self) -> None:
        target_mode, on_complete = self._pending.pop(0)
        on_complete(target_mode)


def _saver(store: SettingsManager, mode: str, monkeypatch):
    owner = _Owner(mode)
    manager = bare_display_manager(_quick_visualizer_owner=owner.double, settings_manager=store)
    finished: list[bool] = []
    monkeypatch.setattr(manager, "_finish_quick_visualizer_activation", lambda: finished.append(True))
    saves: list[bool] = []
    real = store.replace_visualizer_runtime_preset_state
    monkeypatch.setattr(store, "replace_visualizer_runtime_preset_state",
                        lambda *args: saves.append(True) or real(*args))
    manager.saves = saves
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
    reloaded = rows.rows(mode, second)
    assert reloaded is not moved
    assert rows.rows(mode, second) is reloaded
    # The device's abilities are learned mid-run (its first hosted window): the rows' enabled states are judged again.
    import rendering.quick.bootstrap as bootstrap

    learned = frozenset(bootstrap.quick_backend_abilities() | {"learned_ability"})
    monkeypatch.setattr(bootstrap, "quick_backend_abilities", lambda: learned)
    assert rows.rows(mode, second) is not reloaded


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
    assert manager.saves == [] and finished == []                         # nothing saved before the completion
    assert get_active_preset_index(store, mode) == source
    owner.complete()
    assert manager.saves == [True]                                        # one save, on completion
    assert get_active_preset_index(store, mode) == target
    assert finished == [True]                                             # menus refreshed: the new row is checked
    assert QuickPresetMenuRows().rows(mode, get_active_preset_index(store, mode))[target].checked


def test_custom_round_trips_through_the_menu(mode, tmp_path, monkeypatch, qt_app):
    custom, target = get_custom_preset_index(mode), _drawable_curated(mode)[0]
    key, value = _custom_edit(mode)
    store = _store(tmp_path, mode, custom, (key, value))
    before = build_normalized_custom_snapshot(mode, store.get(_SECTION))
    assert before[key] == pytest.approx(value)
    manager, owner, _finished = _saver(store, mode, monkeypatch)
    parent = QObject()

    for pick in (target, custom):
        model, _rows = _menu(manager, store, mode, parent)
        assert model.open_at(5.0, 5.0)
        assert model.requestAction(SELECT_PRESET_ACTION, f"{mode}:{pick}", True) is True
        owner.complete()
        assert get_active_preset_index(store, mode) == pick
        if pick == target:                                                # the preset replaced the Custom edit
            assert store.get(f"{_SECTION}.{key}") != pytest.approx(value)
            assert isinstance(store.get(VISUALIZER_CUSTOM_STORAGE_KEY).get(mode), dict)
    assert store.get(f"{_SECTION}.{key}") == pytest.approx(value)          # Custom brought it back
    assert build_normalized_custom_snapshot(mode, store.get(_SECTION)) == before
    assert len(owner.requests) == 2 and manager.saves == [True, True]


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
    assert manager.saves == []


def test_a_refused_activation_saves_nothing(mode, tmp_path, monkeypatch, qt_app):
    source, target = _drawable_curated(mode)[:2]
    store = _store(tmp_path, mode, source)
    manager, owner, finished = _saver(store, mode, monkeypatch)
    owner.accepts = False
    parent = QObject()
    model, _rows = _menu(manager, store, mode, parent)

    assert model.open_at(5.0, 5.0)
    assert model.requestAction(SELECT_PRESET_ACTION, f"{mode}:{target}", True) is False
    assert len(owner.requests) == 1                                       # it reached the owner, which refused
    assert manager.saves == [] and finished == []
    assert get_active_preset_index(store, mode) == source


def test_a_preset_this_run_cannot_draw_is_refused_on_the_menu_and_at_the_pick(mode, tmp_path, monkeypatch, qt_app):
    import core.settings.visualizer_drawable as drawable

    source, target = _drawable_curated(mode)[:2]
    real = drawable.preset_unmet_reason
    monkeypatch.setattr(drawable, "preset_unmet_reason",
                        lambda m, index: "Needs what this run lacks." if index == target else real(m, index))
    store = _store(tmp_path, mode, source)
    manager, owner, _finished = _saver(store, mode, monkeypatch)
    parent = QObject()
    model, rows = _menu(manager, store, mode, parent)

    assert rows[target].enabled is False                                  # shown disabled
    assert model.open_at(5.0, 5.0)
    assert model.requestAction(SELECT_PRESET_ACTION, f"{mode}:{target}", True) is False       # the menu refuses it
    # A pick that bypasses the row (the rows built before the abilities were known) is refused by the pick itself.
    assert manager._handle_quick_context_action(display_unit_double(), SELECT_PRESET_ACTION, f"{mode}:{target}") \
        is False
    assert owner.requests == [] and manager.saves == []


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
    key, value = _custom_edit(mode)
    store = _store(tmp_path, mode, custom, (key, value))
    dialog = SettingsDialog(store, AnimationManager())                   # never shown
    try:
        dialog._switch_tab(dialog._tab_index_for_key("visualizers"), animate=False)
        tab = dialog.__dict__["visualizers_tab"]
        tab._select_mode_page(mode)
        slider = tab._get_visualizer_preset_slider(mode)
        shown = build_normalized_custom_snapshot(mode, tab._build_current_spotify_visualizer_config(
            store.get(_SECTION)))
        assert shown[key] == pytest.approx(value)                         # the controls show the Custom edit

        slider._slider.setValue(target)                                   # the user's move: its real signal
        tab._flush_pending_visualizer_save()
        assert resolve_preset_index_from_mapping(mode, store.get(_SECTION)) == target
        assert store.get(f"{_SECTION}.{key}") != pytest.approx(value)     # the preset replaced it
        kept = store.get(VISUALIZER_CUSTOM_STORAGE_KEY)[mode]               # leaving Custom kept what it showed
        assert {key: value for key, value in kept.items() if key != CUSTOM_HOME_KEY} == shown

        slider._slider.setValue(custom)
        tab._flush_pending_visualizer_save()
        assert resolve_preset_index_from_mapping(mode, store.get(_SECTION)) == custom
        assert store.get(f"{_SECTION}.{key}") == pytest.approx(value)     # Custom brought it back
        assert build_normalized_custom_snapshot(mode, store.get(_SECTION)) == shown
        assert calls == [(target, custom), (custom, target)]
    finally:
        dialog.close()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert store.flush(timeout=5.0)
