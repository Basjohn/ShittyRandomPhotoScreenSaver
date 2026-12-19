"""A preset step prepared off the GUI thread is the click's own result (Performance.md, box "A preset or mode click
pays for what it changes"; ``core.settings.visualizer_prepared_steps``).

After an activation a worker resolves the preset steps the next click may make; the click takes one while the stored
section, Custom cache, preset catalogue and drawing abilities are the ones it was resolved from. These tests hold that a
taken step is what the click would have resolved, that its write stores what the click's own write stores without a
whole-section pass, that anything which changed the inputs leaves the click to resolve as before, and that the display
manager's click takes the prepared step. Fresh default stores only: no preset contents are named or pinned.
"""
from __future__ import annotations

import uuid
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.settings import settings_manager as settings_manager_module
from core.settings import visualizer_mode_activation as activation_module
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
from core.settings.visualizer_runtime_preset_cycle import resolve_next_visualizer_runtime_preset
from core.settings.visualizer_settings_snapshot import _same_stored_value
from tests._display_manager_doubles import bare_display_manager, visualizer_owner_double


def _manager(tmp_path: Path, mode: str) -> SettingsManager:
    manager = SettingsManager(organization="TestOrg", application=f"TestApp_{uuid.uuid4().hex}",
                              storage_base_dir=tmp_path / uuid.uuid4().hex)
    manager.set("widgets.spotify_visualizer.mode", mode)
    return manager


def _steppable_modes():
    from core.settings.visualizer_mode_registry import is_mode_active
    from core.settings.visualizer_preset_indices import VISUALIZER_MODE_IDS
    from core.settings.visualizer_presets import get_preset_count
    return [mode for mode in VISUALIZER_MODE_IDS if is_mode_active(mode) and get_preset_count(mode) >= 2]


def _click(manager: SettingsManager, mode: str, direction: int):
    """What the click resolves itself (``DisplayManager._request_quick_visualizer_preset_change``'s own path)."""
    target = resolve_next_visualizer_runtime_preset(
        manager.get("widgets.spotify_visualizer"), manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}), mode=mode,
        direction=direction, normalize_section=manager.prepare_visualizer_section_for_write)
    activation, model = activation_module.resolve_visualizer_mode_activation(target.visualizer_config, target.mode)
    return target, activation, model


def _stored(manager: SettingsManager):
    return (deepcopy(manager.get_widgets_map()["spotify_visualizer"]),
            deepcopy(manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {})))


@pytest.fixture
def counted(monkeypatch):
    """Counts whole-section normalisations, wherever the step's path calls one."""
    from core.settings import visualizer_runtime_preset_cycle as cycle_module
    from core.settings import visualizer_presets as presets_module

    calls = []
    for module in (settings_manager_module, cycle_module, presets_module):
        original = module.normalize_visualizer_section_mapping

        def counting(*args, _original=original, **kwargs):
            calls.append(1)
            return _original(*args, **kwargs)
        monkeypatch.setattr(module, "normalize_visualizer_section_mapping", counting)
    return calls


@pytest.mark.parametrize("mode", _steppable_modes())
@pytest.mark.parametrize("direction", (1, -1))
def test_a_taken_step_is_what_the_click_resolves(tmp_path, mode, direction):
    manager = _manager(tmp_path, mode)
    assert manager.prepare_visualizer_preset_steps(mode) == 2
    step = manager.take_prepared_visualizer_preset_step(mode, direction)
    target, activation, model = _click(_manager(tmp_path, mode), mode, direction)
    assert step.target == target
    assert step.activation == activation
    assert asdict(step.model) == asdict(model)


@pytest.mark.parametrize("mode", _steppable_modes())
def test_a_taken_steps_write_stores_what_the_clicks_own_write_stores_with_no_whole_pass(tmp_path, counted, mode):
    own = _manager(tmp_path, mode)
    target, _activation, _model = _click(own, mode, 1)
    own.replace_visualizer_runtime_preset_state(target.visualizer_config, target.custom_presets)

    manager = _manager(tmp_path, mode)
    manager.prepare_visualizer_preset_steps(mode)
    before = len(counted)
    step = manager.take_prepared_visualizer_preset_step(mode, 1)
    manager.adopt_prepared_visualizer_preset_step(step)                 # the owner accepted the click
    manager.replace_visualizer_runtime_preset_state(step.target.visualizer_config, step.target.custom_presets)
    assert len(counted) == before                      # the click and its write: no whole pass on the GUI thread
    stored, cache = _stored(manager)
    own_stored, own_cache = _stored(own)
    assert _same_stored_value(stored, own_stored)
    assert _same_stored_value(cache, own_cache)


def test_a_step_is_taken_once_and_its_sibling_waits_for_the_next_write(tmp_path):
    mode = _steppable_modes()[0]
    manager = _manager(tmp_path, mode)
    manager.prepare_visualizer_preset_steps(mode)
    assert manager.prepare_visualizer_preset_steps(mode) == 0          # prepared from these inputs already
    assert manager.take_prepared_visualizer_preset_step(mode, 1) is not None
    assert manager.take_prepared_visualizer_preset_step(mode, 1) is None
    assert manager.take_prepared_visualizer_preset_step(mode, -1) is not None


def test_a_write_after_the_preparation_leaves_the_click_to_resolve(tmp_path):
    mode, other = _steppable_modes()[:2]
    manager = _manager(tmp_path, mode)
    manager.prepare_visualizer_preset_steps(mode)
    # A write that changes the section replaces the stored object (one that changes nothing keeps it, and the step
    # stays good); away and back again, the values are the same but the object is not.
    manager.set("widgets.spotify_visualizer.mode", other)
    manager.set("widgets.spotify_visualizer.mode", mode)
    assert manager.take_prepared_visualizer_preset_step(mode, 1) is None
    assert manager.prepare_visualizer_preset_steps(mode) == 2           # and the next preparation starts again


def test_a_write_during_the_preparation_keeps_nothing(tmp_path, monkeypatch):
    mode, other = _steppable_modes()[:2]
    manager = _manager(tmp_path, mode)
    original = settings_manager_module.resolve_visualizer_mode_activation

    def writing_meanwhile(section, target_mode):
        manager.set("widgets.spotify_visualizer.mode", other)           # another thread's write lands mid-way
        return original(section, target_mode)
    monkeypatch.setattr(settings_manager_module, "resolve_visualizer_mode_activation", writing_meanwhile)
    assert manager.prepare_visualizer_preset_steps(mode) == 0
    monkeypatch.setattr(settings_manager_module, "resolve_visualizer_mode_activation", original)
    assert manager.take_prepared_visualizer_preset_step(mode, 1) is None


def test_another_catalogue_or_drawing_ability_leaves_the_click_to_resolve(tmp_path, monkeypatch):
    mode = _steppable_modes()[0]
    manager = _manager(tmp_path, mode)
    manager.prepare_visualizer_preset_steps(mode)
    current = activation_module.inputs_token()
    monkeypatch.setattr(activation_module, "inputs_token", lambda: (*current, object()))
    assert manager.take_prepared_visualizer_preset_step(mode, 1) is None


def test_a_step_for_another_mode_is_not_taken(tmp_path):
    mode, other = _steppable_modes()[:2]
    manager = _manager(tmp_path, mode)
    manager.prepare_visualizer_preset_steps(mode)
    assert manager.take_prepared_visualizer_preset_step(other, 1) is None


def _normalization_memo(manager):
    entry = settings_manager_module._VISUALIZER_NORMALIZATION_MEMOS.get(manager._settings)
    return None if entry is None else deepcopy(entry)


def test_preparing_and_taking_leave_the_write_memo_alone_until_the_click_is_accepted(tmp_path):
    mode = _steppable_modes()[0]
    manager = _manager(tmp_path, mode)
    before = _normalization_memo(manager)
    manager.prepare_visualizer_preset_steps(mode)
    step = manager.take_prepared_visualizer_preset_step(mode, 1)
    assert _normalization_memo(manager) == before                     # a refused click changes nothing
    manager.adopt_prepared_visualizer_preset_step(step)
    assert _normalization_memo(manager) != before


def test_a_taken_step_shares_nothing_with_its_sibling_the_store_or_the_memo(tmp_path):
    mode = _steppable_modes()[0]
    manager = _manager(tmp_path, mode)
    manager.prepare_visualizer_preset_steps(mode)
    stored_before = deepcopy(_stored(manager))
    step = manager.take_prepared_visualizer_preset_step(mode, 1)
    manager.adopt_prepared_visualizer_preset_step(step)
    memo_before = _normalization_memo(manager)
    reference = _click(_manager(tmp_path, mode), mode, -1)[0]
    for mapping in (step.target.visualizer_config, step.target.custom_presets):
        for key in list(mapping)[:40]:
            mapping[key] = "poison"                                    # the caller edits what it was handed
    assert _same_stored_value(_stored(manager)[0], stored_before[0])
    assert _normalization_memo(manager) == memo_before
    assert manager.take_prepared_visualizer_preset_step(mode, -1).target == reference


def test_a_custom_presets_write_after_the_preparation_leaves_the_click_to_resolve(tmp_path):
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY

    mode = _steppable_modes()[0]
    manager = _manager(tmp_path, mode)
    manager.prepare_visualizer_preset_steps(mode)
    manager.set(VISUALIZER_CUSTOM_STORAGE_KEY, {"another": {"written": True}})
    assert manager.take_prepared_visualizer_preset_step(mode, 1) is None


def test_an_activation_resolved_while_the_inputs_changed_is_not_remembered(tmp_path, monkeypatch):
    """A preset reload during the resolve (Settings or the Studio over a parked owner) must not label the old
    result current."""
    mode, other = _steppable_modes()[:2]
    manager = _manager(tmp_path, mode)
    original = settings_manager_module.resolve_visualizer_mode_activation
    current = activation_module.inputs_token()
    calls = []

    def reloading_meanwhile(section, target_mode):
        calls.append(target_mode)
        monkeypatch.setattr(activation_module, "inputs_token", lambda: (*current, "reloaded"))
        return original(section, target_mode)
    monkeypatch.setattr(settings_manager_module, "resolve_visualizer_mode_activation", reloading_meanwhile)
    manager.resolve_visualizer_mode_activation(other)
    manager.resolve_visualizer_mode_activation(other)
    assert calls == [other, other]                                     # the first result was never served


# --- the display manager's click ----------------------------------------------------------------------------------

class _Owner:
    """The admitted owner's preset seam: records each request; ``complete`` finishes the oldest."""

    def __init__(self, mode: str) -> None:
        self.requests: list[dict] = []
        self.double = visualizer_owner_double(SimpleNamespace(mode_id=mode, settings_model=None),
                                              request_preset_change=self.request_preset_change)

    def request_preset_change(self, target_mode, **kwargs):
        self.requests.append({"mode": target_mode, **kwargs})
        return True

    def complete(self) -> None:
        request = self.requests[-1]
        request["on_complete"](request["mode"])


class _InlineCompute:
    """The thread manager's COMPUTE seam, run at once on the caller's thread."""

    def __init__(self) -> None:
        self.submitted: list[str] = []

    def submit_compute_task(self, func, *args, category=None, **kwargs):
        self.submitted.append(category)
        func(*args, **kwargs)
        return "task"


def _saver(store: SettingsManager, mode: str):
    owner = _Owner(mode)
    compute = _InlineCompute()
    manager = bare_display_manager(_quick_visualizer_owner=owner.double, settings_manager=store,
                                   _thread_manager=compute)
    manager._refresh_all_quick_context_menus = lambda: None
    manager._refresh_quick_visualizer_edit_content_envelope = lambda: None
    manager._announce_quick_visualizer_activation_to_takeover = lambda: None
    return manager, owner, compute


def test_the_click_after_an_activation_takes_its_prepared_step_and_resolves_nothing(tmp_path, monkeypatch, qt_app):
    mode = _steppable_modes()[0]
    store = _manager(tmp_path, mode)
    expected, _activation, _model = _click(_manager(tmp_path, mode), mode, 1)
    manager, owner, compute = _saver(store, mode)

    manager._prepare_quick_visualizer_next_steps()
    assert compute.submitted == ["visualizer_next_click"]
    from core.settings import visualizer_runtime_preset_cycle as cycle_module

    def no_resolve(*_args, **_kwargs):
        raise AssertionError("the click resolved its step on the GUI thread")
    monkeypatch.setattr(cycle_module, "resolve_next_visualizer_runtime_preset", no_resolve)
    monkeypatch.setattr(activation_module, "resolve_visualizer_mode_activation", no_resolve)

    assert manager._request_quick_visualizer_preset_change(1) is True
    [request] = owner.requests
    assert request["resolved_activation"].preset_index == expected.target_index
    owner.complete()                                                     # persisted, then the next click prepared
    assert compute.submitted == ["visualizer_next_click", "visualizer_next_click"]
    stored, _cache = _stored(store)
    assert _same_stored_value(stored, expected.visualizer_config)


def test_a_click_with_nothing_prepared_resolves_as_before(tmp_path, qt_app):
    mode = _steppable_modes()[0]
    store = _manager(tmp_path, mode)
    expected, _activation, _model = _click(_manager(tmp_path, mode), mode, -1)
    manager, owner, _compute = _saver(store, mode)
    assert manager._request_quick_visualizer_preset_change(-1) is True
    [request] = owner.requests
    assert request["resolved_activation"].preset_index == expected.target_index


def test_the_preparation_starts_once_the_activation_has_presented_its_settling_frames(tmp_path, qt_app):
    """Started at the completion, the preparation held the GIL against the apply's own GUI work (19 Dec hidden run):
    it waits for the settling frames, and a new activation meanwhile starts the count again."""
    from PySide6.QtCore import QCoreApplication, QObject, Signal

    from engine.display_manager import _NEXT_CLICK_SETTLE_FRAMES

    class _Window(QObject):
        frameSwapped = Signal()

    def present(count):
        for _ in range(count):
            window.frameSwapped.emit()
            QCoreApplication.processEvents()

    mode = _steppable_modes()[0]
    manager, _owner, compute = _saver(_manager(tmp_path, mode), mode)
    window = _Window()
    manager._quick_visualizer_unit = SimpleNamespace(runtime=SimpleNamespace(window=window))
    manager._prepare_quick_visualizer_next_steps()
    present(_NEXT_CLICK_SETTLE_FRAMES - 1)
    assert compute.submitted == []
    manager._prepare_quick_visualizer_next_steps()                     # another activation: the count starts over
    present(_NEXT_CLICK_SETTLE_FRAMES - 1)
    assert compute.submitted == []
    present(1)
    assert compute.submitted == ["visualizer_next_click"]
    present(_NEXT_CLICK_SETTLE_FRAMES)                                  # and the edge is disarmed after it
    assert compute.submitted == ["visualizer_next_click"]


def _counting_saver(tmp_path):
    from PySide6.QtCore import QObject, Signal

    class _Window(QObject):
        frameSwapped = Signal()

    mode = _steppable_modes()[0]
    manager, owner, compute = _saver(_manager(tmp_path, mode), mode)
    window = _Window()
    manager._quick_visualizer_unit = SimpleNamespace(runtime=SimpleNamespace(window=window))
    return manager, owner, compute, window


def _present(window, count):
    from PySide6.QtCore import QCoreApplication

    for _ in range(count):
        window.frameSwapped.emit()
        QCoreApplication.processEvents()


def test_a_settings_write_prepares_again_once_the_window_settles(tmp_path, qt_app):
    from engine.display_manager import _NEXT_CLICK_SETTLE_FRAMES

    manager, _owner, compute, window = _counting_saver(tmp_path)
    manager.visualizer_settings_written()
    QCoreApplication_process()
    _present(window, _NEXT_CLICK_SETTLE_FRAMES)
    assert compute.submitted == ["visualizer_next_click"]


def test_an_ended_admission_or_a_retired_manager_never_prepares(tmp_path, qt_app):
    from engine.display_manager import _NEXT_CLICK_SETTLE_FRAMES

    manager, _owner, compute, window = _counting_saver(tmp_path)
    manager._prepare_quick_visualizer_next_steps()
    manager._drop_quick_visualizer_preparation()                       # the admission ends: the count is dropped
    _present(window, _NEXT_CLICK_SETTLE_FRAMES)
    assert compute.submitted == [] and not manager._quick_visualizer_settle_edge.armed
    manager, _owner, compute, window = _counting_saver(tmp_path)
    manager._prepare_quick_visualizer_next_steps()
    manager._retired = True
    _present(window, _NEXT_CLICK_SETTLE_FRAMES)
    assert compute.submitted == []


def test_with_no_window_the_preparation_starts_at_once(tmp_path, qt_app):
    mode = _steppable_modes()[0]
    manager, _owner, compute = _saver(_manager(tmp_path, mode), mode)
    manager._quick_visualizer_unit = None
    manager._prepare_quick_visualizer_next_steps()
    assert compute.submitted == ["visualizer_next_click"]


def QCoreApplication_process():
    from PySide6.QtCore import QCoreApplication

    QCoreApplication.processEvents()
