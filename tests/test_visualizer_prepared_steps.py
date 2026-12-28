"""A preset step prepared off the GUI thread is the click's own result (Performance.md, box "A preset or mode click
pays for what it changes"; ``core.settings.visualizer_prepared_steps``).

After an activation a worker resolves the preset steps the next click may make; the click takes one while the stored
section, Custom cache, preset catalogue and drawing abilities are the ones it was resolved from. These tests hold that a
taken step is what the click would have resolved, that its write stores what the click's own write stores without a
slice pass (it holds the slices the worker's preparation remembered), that anything which changed the inputs leaves the
click to resolve as before, and that the display manager's click takes the prepared step. Fresh default stores only: no
preset contents are named or pinned.
"""
from __future__ import annotations

import uuid
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.settings import settings_manager as settings_manager_module
from core.settings import visualizer_mode_activation as activation_module
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
from core.settings.visualizer_runtime_preset_cycle import resolve_next_visualizer_runtime_preset
from core.settings.stored_values import same_stored_value
from tests._display_manager_doubles import admit_double, bare_display_manager, visualizer_owner_double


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
    """What the click resolves itself (``VisualizerChange.request_preset``'s own path)."""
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
    """Counts slice passes (the slice memo's misses), wherever the step's path asks for a section."""
    from core.settings import sliced_roots

    calls = []
    original = sliced_roots._slice_pass

    def counting(*args, **kwargs):
        calls.append(args[1])
        return original(*args, **kwargs)
    monkeypatch.setattr(sliced_roots, "_slice_pass", counting)
    return calls


def _memo_entries():
    """The slice memo's remembered canonical slices, as plain copies."""
    from core.settings.stored_values import thaw
    from core.settings.visualizer_settings_snapshot import visualizer_slice_memo
    return {slice_id: [thaw(entry.canonical) for entry in entries]
            for slice_id, entries in visualizer_slice_memo()._entries.items()}


@pytest.mark.parametrize("mode", _steppable_modes())
@pytest.mark.parametrize("direction", (1, -1))
def test_a_taken_step_is_what_the_click_resolves(tmp_path, mode, direction):
    manager = _manager(tmp_path, mode)
    assert manager.prepare_visualizer_preset_steps(mode) == 2
    step = manager.take_prepared_visualizer_preset_step(mode, direction)
    target, activation, model = _click(_manager(tmp_path, mode), mode, direction)
    assert step.target == target
    assert step.activation == activation
    assert step.model.kwargs() == model.kwargs()


@pytest.mark.parametrize("mode", _steppable_modes())
def test_a_taken_steps_write_stores_what_the_clicks_own_write_stores_with_no_slice_pass(tmp_path, counted, mode):
    own = _manager(tmp_path, mode)
    target, _activation, _model = _click(own, mode, 1)
    own.replace_visualizer_runtime_preset_state(target.visualizer_config, target.custom_presets)

    manager = _manager(tmp_path, mode)
    manager.prepare_visualizer_preset_steps(mode)
    before = len(counted)
    step = manager.take_prepared_visualizer_preset_step(mode, 1)
    manager.replace_visualizer_runtime_preset_state(step.target.visualizer_config, step.target.custom_presets)
    assert len(counted) == before, counted[before:]    # the click and its write: no slice pass on the GUI thread
    stored, cache = _stored(manager)
    own_stored, own_cache = _stored(own)
    assert same_stored_value(stored, own_stored)
    assert same_stored_value(cache, own_cache)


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


def test_preparing_and_taking_a_step_writes_nothing(tmp_path):
    """A refused click (taken, never written) leaves the store as it was: what the preparation remembered are the
    canonical forms of the slices it normalised, true whether or not the click is accepted."""
    mode = _steppable_modes()[0]
    manager = _manager(tmp_path, mode)
    section = manager.get("widgets.spotify_visualizer")
    manager.prepare_visualizer_preset_steps(mode)
    assert manager.take_prepared_visualizer_preset_step(mode, 1) is not None
    assert manager.get("widgets.spotify_visualizer") is section


def test_a_taken_step_shares_nothing_with_its_sibling_the_store_or_the_memo(tmp_path):
    mode = _steppable_modes()[0]
    manager = _manager(tmp_path, mode)
    manager.prepare_visualizer_preset_steps(mode)
    stored_before = deepcopy(_stored(manager))
    step = manager.take_prepared_visualizer_preset_step(mode, 1)
    memo_before = _memo_entries()
    reference = _click(_manager(tmp_path, mode), mode, -1)[0]
    memo_before = _memo_entries()
    for mapping in (step.target.visualizer_config, step.target.custom_presets):
        for key in list(mapping)[:40]:
            mapping[key] = "poison"                                    # the caller edits what it was handed
    assert same_stored_value(_stored(manager)[0], stored_before[0])
    assert _memo_entries() == memo_before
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
    manager = bare_display_manager(visualizer=owner.double, settings_manager=store,
                                   _thread_manager=compute)
    manager.context_menus.refresh_all = lambda: None
    manager.visualizer_edit_frame.refresh = lambda: None
    manager.visualizer_change._tell_takeover = lambda: None
    return manager, owner, compute


def test_the_click_after_an_activation_takes_its_prepared_step_and_resolves_nothing(tmp_path, monkeypatch, qt_app):
    mode = _steppable_modes()[0]
    store = _manager(tmp_path, mode)
    expected, _activation, _model = _click(_manager(tmp_path, mode), mode, 1)
    manager, owner, compute = _saver(store, mode)

    manager.visualizer_next_steps.prepare()
    assert compute.submitted == ["visualizer_next_click"]
    from core.settings import visualizer_runtime_preset_cycle as cycle_module

    def no_resolve(*_args, **_kwargs):
        raise AssertionError("the click resolved its step on the GUI thread")
    monkeypatch.setattr(cycle_module, "resolve_next_visualizer_runtime_preset", no_resolve)
    monkeypatch.setattr(activation_module, "resolve_visualizer_mode_activation", no_resolve)

    assert manager.visualizer_change.request_preset(1) is True
    [request] = owner.requests
    assert request["resolved_activation"].preset_index == expected.target_index
    owner.complete()                                                     # persisted, then the next click prepared
    assert compute.submitted == ["visualizer_next_click", "visualizer_next_click"]
    stored, _cache = _stored(store)
    assert same_stored_value(stored, expected.visualizer_config)


def test_a_click_with_nothing_prepared_resolves_as_before(tmp_path, qt_app):
    mode = _steppable_modes()[0]
    store = _manager(tmp_path, mode)
    expected, _activation, _model = _click(_manager(tmp_path, mode), mode, -1)
    manager, owner, _compute = _saver(store, mode)
    assert manager.visualizer_change.request_preset(-1) is True
    [request] = owner.requests
    assert request["resolved_activation"].preset_index == expected.target_index


def test_the_preparation_starts_once_the_activation_has_presented_its_settling_frames(tmp_path, qt_app):
    """Started at the completion, the preparation held the GIL against the apply's own GUI work (19 Dec hidden run):
    it waits for the settling frames, and a new activation meanwhile starts the count again."""
    from PySide6.QtCore import QCoreApplication, QObject, Signal

    from engine.visualizer_next_steps import SETTLE_FRAMES

    class _Window(QObject):
        frameSwapped = Signal()

    def present(count):
        for _ in range(count):
            window.frameSwapped.emit()
            QCoreApplication.processEvents()

    mode = _steppable_modes()[0]
    manager, _owner, compute = _saver(_manager(tmp_path, mode), mode)
    window = _Window()
    admit_double(manager, manager.visualizer_admission.visualizer,
                 SimpleNamespace(runtime=SimpleNamespace(window=window)))
    manager.visualizer_next_steps.prepare()
    present(SETTLE_FRAMES - 1)
    assert compute.submitted == []
    manager.visualizer_next_steps.prepare()                     # another activation: the count starts over
    present(SETTLE_FRAMES - 1)
    assert compute.submitted == []
    present(1)
    assert compute.submitted == ["visualizer_next_click"]
    present(SETTLE_FRAMES)                                  # and the edge is disarmed after it
    assert compute.submitted == ["visualizer_next_click"]


def _counting_saver(tmp_path):
    from PySide6.QtCore import QObject, Signal

    class _Window(QObject):
        frameSwapped = Signal()

    mode = _steppable_modes()[0]
    manager, owner, compute = _saver(_manager(tmp_path, mode), mode)
    window = _Window()
    admit_double(manager, manager.visualizer_admission.visualizer,
                 SimpleNamespace(runtime=SimpleNamespace(window=window)))
    return manager, owner, compute, window


def _present(window, count):
    from PySide6.QtCore import QCoreApplication

    for _ in range(count):
        window.frameSwapped.emit()
        QCoreApplication.processEvents()


def test_a_settings_write_prepares_again_once_the_window_settles(tmp_path, qt_app):
    from engine.visualizer_next_steps import SETTLE_FRAMES

    manager, _owner, compute, window = _counting_saver(tmp_path)
    manager.visualizer_next_steps.settings_written()
    QCoreApplication_process()
    _present(window, SETTLE_FRAMES)
    assert compute.submitted == ["visualizer_next_click"]


def test_an_ended_admission_or_a_retired_manager_never_prepares(tmp_path, qt_app):
    from engine.visualizer_next_steps import SETTLE_FRAMES

    manager, _owner, compute, window = _counting_saver(tmp_path)
    manager.visualizer_next_steps.prepare()
    manager.visualizer_next_steps.end()                       # the admission ends: the count is dropped
    _present(window, SETTLE_FRAMES)
    assert compute.submitted == [] and not manager.visualizer_next_steps.countdown.armed
    manager, _owner, compute, window = _counting_saver(tmp_path)
    manager.visualizer_next_steps.prepare()
    manager._retired = True
    _present(window, SETTLE_FRAMES)
    assert compute.submitted == []


def test_with_no_window_the_preparation_starts_at_once(tmp_path, qt_app):
    mode = _steppable_modes()[0]
    manager, _owner, compute = _saver(_manager(tmp_path, mode), mode)
    admit_double(manager, manager.visualizer_admission.visualizer, SimpleNamespace())          # its window is gone
    manager.visualizer_next_steps.prepare()
    assert compute.submitted == ["visualizer_next_click"]


def test_every_mode_a_click_may_ask_for_is_loaded_after_the_steps_the_next_one_first(tmp_path, monkeypatch, qt_app):
    """The first Visualizer loads its own mode alone, so a switch must not be the one to import another's."""
    from PySide6.QtCore import QCoreApplication

    from rendering.quick.visualizer import native_route
    from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id

    asked = []
    mode = _steppable_modes()[0]
    manager, _owner, compute = _saver(_manager(tmp_path, mode), mode)
    monkeypatch.setattr(native_route, "load_ahead", lambda modes, pool: asked.append((list(modes), pool, list(compute.submitted))))
    admit_double(manager, manager.visualizer_admission.visualizer, SimpleNamespace())          # its window is gone
    manager.visualizer_next_steps.prepare()
    QCoreApplication.processEvents()
    [(names, pool, before)] = asked
    assert pool is compute and before == ["visualizer_next_click"]
    assert names and names[0] == str(next_visualizer_mode_id(mode, None)) and mode not in names
    assert len(names) == len(set(names)) and str(next_visualizer_mode_id(names[-1], None)) == mode      # the whole round


def test_an_owner_tells_once_that_its_first_frame_is_shown(qt_app):
    from types import SimpleNamespace

    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    class _Host:
        told = 0

        def shown(self):
            self.told += 1

    host, came = _Host(), []
    from tests._display_manager_doubles import bare_visualizer_owner

    owner = bare_visualizer_owner()
    owner._retired, owner._mode_transition_phase, owner._worker = False, "idle", None
    owner._preparation_held = owner._first_preparation_held = False
    owner._sync = SimpleNamespace(sync_latest=lambda: came.pop(0))
    owner.when_first_shown(host.shown)
    came[:] = [False, True, True]
    assert owner._sync_present_transaction() is False and host.told == 0      # nothing has gone to the scene yet
    assert owner._sync_present_transaction() is True and host.told == 1
    assert owner._sync_present_transaction() is True and host.told == 1



def QCoreApplication_process():
    from PySide6.QtCore import QCoreApplication

    QCoreApplication.processEvents()


def _orbit_saver(tmp_path):
    """A steppable mode with a camera, its saver admitted (watching its inputs) and its steps prepared."""
    from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys

    mode = next(mode for mode in _steppable_modes() if get_visualizer_view_pose_keys(mode))
    store = _manager(tmp_path, mode)
    manager, owner, compute = _saver(store, mode)
    admit_double(manager, manager.visualizer_admission.visualizer, SimpleNamespace())          # no window: a request prepares at once
    manager.visualizer_next_steps.begin()
    manager.visualizer_next_steps.prepare()
    assert compute.submitted == ["visualizer_next_click"]
    return mode, store, manager, owner, compute


def _orbit_save(store, mode):
    """What an orbit save stores (``DisplayManager.visualizer_view.store``): the mode's pose, turned a little."""
    from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys

    section = store.get("widgets.spotify_visualizer")
    pose = {key: section[key] for key in get_visualizer_view_pose_keys(mode)}
    turn = next(key for key in pose if key.endswith("_turn"))
    pose[turn] = float(pose[turn]) + 7.0
    store.write_visualizer_view(mode, pose)


def test_an_orbit_save_prepares_again_so_the_next_click_resolves_nothing(tmp_path, monkeypatch, qt_app):
    """Settings proposal 2, step 1 (20 Dec): a view write replaces the section a step was prepared from, and before the
    store watch nothing prepared again (its notice is a dotted leaf the engine's route never matched), so the next
    click resolved on the GUI thread (~8 ms against ~3, at a 90 Hz frame of 11 ms)."""
    mode, store, manager, owner, compute = _orbit_saver(tmp_path)
    _orbit_save(store, mode)
    QCoreApplication_process()                                         # the watch's post is queued to the GUI thread
    assert compute.submitted == ["visualizer_next_click", "visualizer_next_click"]
    from core.settings import visualizer_runtime_preset_cycle as cycle_module

    def no_resolve(*_args, **_kwargs):
        raise AssertionError("the click resolved its step on the GUI thread")
    monkeypatch.setattr(cycle_module, "resolve_next_visualizer_runtime_preset", no_resolve)
    monkeypatch.setattr(activation_module, "resolve_visualizer_mode_activation", no_resolve)
    assert manager.visualizer_change.request_preset(1) is True and owner.requests


def test_a_silent_route_write_or_a_custom_presets_write_prepares_again(tmp_path, qt_app):
    mode, store, manager, _owner, compute = _orbit_saver(tmp_path)
    widgets = dict(store.get_widgets_map())
    section = dict(widgets["spotify_visualizer"])
    section["monitor"] = "2" if section.get("monitor") != "2" else "1"
    widgets["spotify_visualizer"] = section
    store.set_widgets_map(widgets, emit_change=False)                  # a route save publishes no notice
    QCoreApplication_process()
    assert compute.submitted.count("visualizer_next_click") == 2
    store.set(VISUALIZER_CUSTOM_STORAGE_KEY, {**dict(store.get(VISUALIZER_CUSTOM_STORAGE_KEY, {})), mode: {}})
    QCoreApplication_process()
    assert compute.submitted.count("visualizer_next_click") == 3


def test_another_widgets_write_settings_open_or_an_ended_admission_never_prepare(tmp_path, qt_app):
    from engine.pause_owner import PAUSE_SETTINGS_SESSION

    mode, store, manager, _owner, compute = _orbit_saver(tmp_path)
    store.set("widgets.clock.enabled", not store.get("widgets.clock.enabled", True))
    QCoreApplication_process()
    assert compute.submitted == ["visualizer_next_click"]             # not the Visualizer's inputs
    manager.pause.state = SimpleNamespace(reasons={PAUSE_SETTINGS_SESSION})
    _orbit_save(store, mode)
    QCoreApplication_process()
    assert compute.submitted == ["visualizer_next_click"]             # parked: the exit's new owner prepares
    manager.pause.state = SimpleNamespace(reasons=set())
    manager.visualizer_next_steps.end()                       # the admission ends: the watch goes
    _orbit_save(store, mode)
    QCoreApplication_process()
    assert compute.submitted == ["visualizer_next_click"] and manager.visualizer_next_steps.watch is None
