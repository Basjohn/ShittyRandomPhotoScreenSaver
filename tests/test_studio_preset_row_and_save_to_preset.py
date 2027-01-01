"""Open Studio on every preset slot, and the Studio's Save To <Preset> (Edit Preset's Notepad path deleted).

Drives the real SettingsDialog (its Visualizers tab, lazy mode bodies and preset sliders) and the real Studio
bridge on the hidden offscreen surface; nothing is shown. Membership comes from the Studio registry and the
preset owner, never a hand list. Each case owns its temporary catalogues and exercises the canonical owner's actual
script/installed root selection; no operator-authored preset is read or changed.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
from copy import deepcopy
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QAbstractButton

from core.settings import visualizer_presets as vp
from core.settings.capability_activation import set_widget_family_activated
from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
from core.settings.visualizer_mode_settings import require_mode_settings
from ui.studio.registry import has_studio, studio_modes
from ui.studio.schema import SCALAR
from core.settings.stored_values import thaw

pytestmark = [pytest.mark.qt, pytest.mark.usefixtures("native_core")]

STUDIO_MODES = tuple(entry.mode_id for entry in studio_modes())
MODE = "waveform_ribbon"          # the Studio driven end to end (its quiet test renderer draws nothing)


def _manager(tmp_path, mode, modes):
    manager = SettingsManager(organization="SRPSSFocusedTests", application="StudioPresetRow",
                              storage_base_dir=tmp_path / "profile")
    config = deepcopy(require_canonical_default("widgets.spotify_visualizer"))
    config.update({"enabled": True, "mode": mode,
                   "mode_activation": build_visualizer_mode_activation(list(modes))})
    widgets = thaw(manager.get("widgets", {}))
    widgets["spotify_visualizer"] = config
    for family in ("media", "visualizers"):
        widgets = set_widget_family_activated(widgets, family, True)
    manager.set("widgets", widgets)
    return manager


@pytest.fixture
def real_dialog(qt_app, tmp_path, owned_catalogue):
    from ui.settings_dialog import SettingsDialog
    from ui.studio.controller import StudioController
    built = []

    def make(mode=MODE, modes=(MODE,)):
        manager = _manager(tmp_path, mode, modes)
        dialog = SettingsDialog(manager)
        QCoreApplication.processEvents()
        dialog._switch_tab(dialog._tab_index_for_key("visualizers"))
        built.append((dialog, manager))
        tab = dialog.visualizers_tab
        tab._select_mode_page(mode)                # mode bodies are lazy: build the one the test starts on
        return dialog, tab

    yield make
    active = StudioController.active()
    if active is not None:
        active.close()
    for dialog, manager in built:
        dialog.close()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert manager.flush(timeout=5.0)


def _slider(tab, mode):
    return tab._get_visualizer_preset_slider(mode)


def _launcher(tab, mode):
    return getattr(tab, f"_{require_mode_settings(mode).prefix}_studio_button", None)


# ------------------------------------------------------------------------------------- the preset row
def test_every_studio_mode_offers_open_studio_on_curated_and_custom_and_no_edit_preset(real_dialog):
    dialog, tab = real_dialog(STUDIO_MODES[0], STUDIO_MODES)
    assert STUDIO_MODES
    for mode in STUDIO_MODES:
        tab._select_mode_page(mode)
        slider, launcher = _slider(tab, mode), _launcher(tab, mode)
        assert launcher is not None and slider.isAncestorOf(launcher), mode
        row_buttons = {id(b) for b in slider.findChildren(QAbstractButton) if b is not slider._include_starting_view}
        assert row_buttons == {id(launcher), id(slider._custom_action_btn)}, mode   # never two launchers
        for index in (0, slider.custom_index()):
            slider._slider.setValue(index)
            assert launcher.isVisibleTo(tab) and launcher.isEnabled(), (mode, index)


def test_every_mode_with_curated_presets_has_a_studio():
    """Edit Preset (the preset file opened in the OS editor) is deleted: every mode the preset owner serves authors
    its curated presets in its Studio (Save To <Preset>), so none is left without a preset editor."""
    assert vp.MODES and all(has_studio(mode) for mode in vp.MODES), [m for m in vp.MODES if not has_studio(m)]


# ------------------------------------------------------------------------------- the Studio, offscreen
def _quiet_adapter():
    from ui.studio.waveform_adapter import WaveformStudioAdapter

    class Adapter(WaveformStudioAdapter):
        def create_renderer(self):
            class Quiet:
                def prepare(self, card, frame):
                    return True

                def render(self, card, frame):
                    pass

                def release(self):
                    pass
            return Quiet()

        def recorded_clips(self):
            return ()
    return Adapter()


@pytest.fixture
def offscreen_launch(monkeypatch):
    """The launcher's own click path, with the Studio on the hidden offscreen surface (never a window)."""
    from tools.gl_error_policy import disable_per_call_gl_error_checking
    from ui.studio import settings_link
    from ui.studio.surface import HiddenStudioSurface
    disable_per_call_gl_error_checking()
    real = settings_link.open_mode_studio
    opened = []

    def launch(tab, mode_id):
        surfaces = []

        def factory(controller):
            surfaces.append(HiddenStudioSurface(controller, size=(960, 600), present_on_show=False))
            return surfaces[-1]
        controller = real(tab, mode_id, adapter=_quiet_adapter(), surface_factory=factory)
        surfaces[0].pump()
        opened.append(controller)
        return controller

    monkeypatch.setattr(settings_link, "open_mode_studio", launch)
    return opened


def test_open_studio_on_a_curated_slot_opens_the_studio_on_that_slot(real_dialog, offscreen_launch):
    dialog, tab = real_dialog()
    slider = _slider(tab, MODE)
    names = vp.get_preset_names(MODE)
    curated = slider.custom_index() - 1                      # the last curated slot (never the default first)
    slider._slider.setValue(curated)
    _launcher(tab, MODE).click()
    bridge = offscreen_launch[-1].bridge
    assert bridge.presetLabel == names[curated]
    assert [p["index"] for p in bridge.presets if p["current"]] == [curated]
    assert bridge.savePresetTarget == ""                     # nothing edited yet: no Save To offered
    assert not hasattr(bridge, "editPresetFile") and not hasattr(bridge, "presetFileEditable")


# ------------------------------------------------------------------------------------ Save To <Preset>
@pytest.fixture
def owned_catalogue(tmp_path, monkeypatch):
    from collections import deque
    from core.settings import session_changes, visualizer_preset_indices as indices
    from core.settings.framed_camera import spec_for_mode
    from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys

    root = tmp_path / 'owned_presets'
    pose_keys = get_visualizer_view_pose_keys(MODE)
    settings = require_mode_settings(MODE)
    fov = spec_for_mode(MODE).key('camera_fov')
    for mode in vp.MODES:
        folder = root / mode
        folder.mkdir(parents=True)
        for slot, (name, fraction) in enumerate((('near', .4), ('far', .6)) if mode == MODE else (('owned', .5),), start=1):
            artwork = {key: deepcopy(require_canonical_default('widgets.spotify_visualizer.' + key))
                       for key in vp.preset_artwork_keys(mode)} if mode == MODE else {}
            payload = {'mode': mode, 'description': f'Owned {name} \u2014 preserved',
                       'snapshot': {'widgets': {'spotify_visualizer': {'mode': mode, **artwork}}}}
            if mode == MODE:
                values = {}
                for key in (*pose_keys, fov):
                    control = settings.control(key)
                    value = control.low + fraction * (control.high - control.low)
                    values[key] = float(control.admit(value, value))
                payload['starting_view'] = {key: values[key] for key in pose_keys}
                payload['snapshot']['widgets']['spotify_visualizer'][fov] = values[fov]
            (folder / f'preset_{slot}_{name}.json').write_bytes(
                (json.dumps(payload, indent=4, ensure_ascii=False) + '\n').encode('utf-8'))
    other_bytes = {path.relative_to(root): path.read_bytes() for path in root.rglob('*.json') if path.parent.name != MODE}
    monkeypatch.setattr(vp, '_bundled_presets_root', lambda: root)
    monkeypatch.setattr(vp, '_shared_presets_root', lambda: tmp_path / 'unused_shared')
    monkeypatch.setattr(vp, 'is_installed_runtime', lambda: False)
    monkeypatch.setattr(vp, '_snapshot_presets_root', lambda: tmp_path / 'no_overrides')
    monkeypatch.setattr(vp, '_PRESETS', {mode: [vp._custom_preset()] for mode in vp.MODES})
    for name in ('_PRESET_SOURCE_PATHS', '_PRESET_SOURCE_SLOTS', '_LOADED_SOURCE_PATHS', '_LOADED_FOLDER_STATE'):
        monkeypatch.setattr(vp, name, {mode: type(value)() for mode, value in getattr(vp, name).items()})
    monkeypatch.setattr(vp, '_FOUND_SHARED_ROOTS', set())
    monkeypatch.setattr(indices, '_REPORTED', set())
    monkeypatch.setattr(session_changes, '_outside_count', 0)
    monkeypatch.setattr(session_changes, '_outside_last_not_carried', 0)
    monkeypatch.setattr(session_changes, '_outside_recent', deque(maxlen=session_changes._outside_recent.maxlen))
    assert vp.get_visualizer_presets_dir() == root
    # Installed-route cases later switch to a Ribbon-only shared tree. Other modes keep their owned warm catalogues.
    vp.reload_presets()
    assert vp.get_custom_preset_index(MODE) == 2
    yield root
    assert vp.wait_for_preset_catalogue_disk_owner()
    for path in root.rglob('*.json'):
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    assert {path.relative_to(root): path.read_bytes() for path in root.rglob('*.json') if path.parent.name != MODE} == other_bytes


@pytest.fixture
def preset_copy(owned_catalogue):
    """The same owned catalogue the real dialog reads; permission cleanup belongs to its owner."""
    return owned_catalogue


class _Prompts(list):
    state: dict


@pytest.fixture
def popups(monkeypatch):
    """Patched StyledPopup.exec: records each prompt and answers with ``answer`` (a button value)."""
    from ui.styled_popup import StyledPopup
    seen = _Prompts()
    state = {"answer": "cancel"}

    def fake_exec(popup):
        seen.append({"icon": popup._icon_type, "buttons": [value for _label, value in popup._buttons]})
        popup._result_value = state["answer"] if state["answer"] in seen[-1]["buttons"] else None
        return 1

    monkeypatch.setattr(StyledPopup, "exec", fake_exec)
    seen.state = state
    return seen


def _edited_studio(real_dialog, offscreen_launch, *, crlf=False):
    """Studio opened on a curated slot; one scalar the slot's file authors is changed (moving to Custom)."""
    from ui.studio.waveform_adapter import build_schema
    dialog, tab = real_dialog()
    slider = _slider(tab, MODE)
    curated = slider.custom_index() - 1
    path = vp.get_preset_file_path(MODE, curated)
    if crlf:
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    else:
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
    vp.reload_presets(MODE)
    slider._slider.setValue(curated)
    _launcher(tab, MODE).click()
    bridge = offscreen_launch[-1].bridge
    text = path.read_text(encoding="utf-8")
    authored = vp.resolve_preset_payload_settings(MODE, json.loads(text))
    prop = next(p for p in build_schema().properties
                if p.instrument == SCALAR and not p.integer and len(p.path) == 1 and not p.view_pose
                and p.id in authored and text.count(f'"{p.id}"') == 1)
    shown = bridge.values[prop.id]
    span = prop.maximum - prop.minimum
    target = round(prop.minimum + span * (0.25 if float(shown) > prop.minimum + span / 2 else 0.75), 2)
    stored = deepcopy(tab._settings.get("widgets"))
    bridge.commitValue(prop.id, 0, target)
    assert bridge.values[prop.id] == pytest.approx(target)        # the session shows the edit...
    assert slider.preset_index() == curated                        # ...held on the preset: no switch to Custom
    assert tab._settings.get("widgets") == stored                  # and nothing saved until the user chooses
    return tab, bridge, curated, path, prop.id, target


@pytest.mark.parametrize("crlf", (False, True), ids=("lf", "crlf"))
def test_save_to_preset_confirms_then_writes_only_the_changed_key_in_the_files_own_shape(
        real_dialog, offscreen_launch, preset_copy, popups, crlf):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch, crlf=crlf)
    assert bridge.savePresetTarget == vp.get_preset_names(MODE)[curated]
    before = path.read_bytes()

    popups.state["answer"] = "cancel"                             # cancel writes nothing
    bridge.saveToPreset()
    assert [p["icon"] for p in popups] == ["question"] and "save" in popups[0]["buttons"]
    assert path.read_bytes() == before

    popups.state["answer"] = "save"
    bridge.saveToPreset()
    assert [p["icon"] for p in popups] == ["question", "question"]
    after = path.read_bytes()
    old_text, new_text = before.decode("utf-8"), after.decode("utf-8")
    assert ("\r\n" in new_text) == crlf and new_text.count("\n") == old_text.count("\n")
    assert new_text.endswith("\n") == old_text.endswith("\n")
    old_lines, new_lines = old_text.splitlines(), new_text.splitlines()
    differing = [i for i, (a, b) in enumerate(zip(old_lines, new_lines)) if a != b]
    assert len(old_lines) == len(new_lines) and len(differing) == 1 and f'"{key}"' in new_lines[differing[0]]
    from core.settings.visualizer_preset_file import key_order
    old_payload, new_payload = json.loads(old_text), json.loads(new_text)
    assert key_order(old_payload) == key_order(new_payload)
    old_resolved = vp.resolve_preset_payload_settings(MODE, old_payload)
    new_resolved = vp.resolve_preset_payload_settings(MODE, new_payload)
    assert new_resolved[key] == pytest.approx(target)
    assert {k: v for k, v in new_resolved.items() if k != key} == {k: v for k, v in old_resolved.items() if k != key}
    assert vp.get_preset_settings(MODE, curated)[key] == pytest.approx(target)    # presets were reloaded
    assert _slider(tab, MODE).preset_index() == curated            # the preset stays selected, now holding it
    assert not offscreen_launch[-1].store.holds_draft()             # saved explicitly: nothing left to ask about

    bridge.saveToPreset()                                          # now identical: no prompt, no write
    assert len(popups) == 2 and path.read_bytes() == after


def test_save_to_preset_on_a_read_only_file_gives_a_clear_message_and_writes_nothing(
        real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    before = path.read_bytes()
    os.chmod(path, stat.S_IREAD)
    try:
        popups.state["answer"] = "save"
        bridge.saveToPreset()
    finally:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    assert [p["icon"] for p in popups] == ["error"]                # the message, never a save prompt or crash
    assert path.read_bytes() == before
    # Negative control: the same edit on a writable file prompts instead.
    popups.state["answer"] = "cancel"
    bridge.saveToPreset()
    assert [p["icon"] for p in popups] == ["error", "question"]


def test_save_to_is_not_offered_when_the_studio_opened_on_custom(real_dialog, offscreen_launch):
    dialog, tab = real_dialog()
    slider = _slider(tab, MODE)
    slider._slider.setValue(slider.custom_index())
    _launcher(tab, MODE).click()
    bridge = offscreen_launch[-1].bridge
    assert bridge.savePresetTarget == ""                     # Custom's source is unknown: only Save Preset As


# ------------------------------------------- unsaved edits of a curated preset: asked about on close, never auto-Custom
def _close_by_button(controller):
    controller.bridge.requestCloseFrom("close button")       # what the shell's Close button asks for
    QCoreApplication.processEvents()


def _stored_section(tab):
    return deepcopy(tab._settings.get("widgets")["spotify_visualizer"])


def test_closing_after_editing_a_curated_preset_asks_with_four_choices_and_dismissing_keeps_the_studio(
        real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    before, stored = path.read_bytes(), _stored_section(tab)
    popups.state["answer"] = None                            # the prompt closed without a choice
    _close_by_button(controller)
    assert [p["buttons"] for p in popups] == [["overwrite", "new", "custom", "discard"]]
    assert popups[0]["icon"] == "question"
    assert controller.state == "presented" and controller.store.holds_draft()   # still in the Studio, edits held
    assert path.read_bytes() == before and _stored_section(tab) == stored
    assert _slider(tab, MODE).preset_index() == curated


def test_discard_leaves_settings_on_the_untouched_preset(real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    before, stored = path.read_bytes(), _stored_section(tab)
    popups.state["answer"] = "discard"
    _close_by_button(controller)
    assert controller.state == "closed" and not controller.presence.concealed
    assert path.read_bytes() == before and _stored_section(tab) == stored
    assert _slider(tab, MODE).preset_index() == curated
    assert controller.store.snapshot()[key] == pytest.approx(vp.get_preset_settings(MODE, curated)[key])


def test_place_in_custom_moves_the_edits_into_custom(real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    before = path.read_bytes()
    popups.state["answer"] = "custom"
    _close_by_button(controller)
    assert controller.state == "closed"
    slider = _slider(tab, MODE)
    assert slider.preset_index() == slider.custom_index()
    assert _stored_section(tab)[key] == pytest.approx(target) and path.read_bytes() == before


def test_overwrite_writes_the_edits_into_the_preset_file_and_settings_stays_on_it(
        real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    popups.state["answer"] = "overwrite"
    _close_by_button(controller)
    assert controller.state == "closed" and len(popups) == 1                  # one prompt, no second confirmation
    assert vp.resolve_preset_payload_settings(MODE, json.loads(path.read_text(encoding="utf-8")))[key] \
        == pytest.approx(target)
    assert _slider(tab, MODE).preset_index() == curated
    assert controller.store.snapshot()[key] == pytest.approx(target)


def test_save_as_new_preset_writes_a_new_preset_and_selects_it(real_dialog, offscreen_launch, preset_copy, popups,
                                                               monkeypatch):
    from ui.tabs.media import preset_slider
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    before, count = path.read_bytes(), len(vp.get_preset_names(MODE))
    new_file = preset_copy / MODE / "preset_99_studio.json"
    monkeypatch.setattr(preset_slider.QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(new_file), ""))
    popups.state["answer"] = "new"
    _close_by_button(controller)
    assert controller.state == "closed" and new_file.is_file() and path.read_bytes() == before
    assert len(vp.get_preset_names(MODE)) == count + 1
    slider = _slider(tab, MODE)
    assert vp.get_preset_file_path(MODE, slider.preset_index()).resolve() == new_file.resolve()
    assert vp.get_preset_settings(MODE, slider.preset_index())[key] == pytest.approx(target)


def test_a_read_only_preset_is_not_offered_for_overwrite(real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    os.chmod(path, stat.S_IREAD)
    try:
        popups.state["answer"] = None
        _close_by_button(offscreen_launch[-1])
    finally:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    assert [p["buttons"] for p in popups] == [["new", "custom", "discard"]]


def test_edits_returned_to_the_preset_close_without_asking(real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    bridge.commitValue(key, 0, vp.get_preset_settings(MODE, curated)[key])
    _close_by_button(controller)
    assert popups == [] and controller.state == "closed"
    assert _slider(tab, MODE).preset_index() == curated


def test_a_close_nobody_can_answer_keeps_the_edits_in_custom(real_dialog, offscreen_launch, preset_copy, popups):
    """Application quit / Settings going away / a programmatic close: no prompt, nothing lost."""
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    controller.close_for_quit()
    assert popups == [] and controller.state == "closed"
    slider = _slider(tab, MODE)
    assert slider.preset_index() == slider.custom_index() and _stored_section(tab)[key] == pytest.approx(target)


def test_edits_on_custom_save_at_once_and_close_without_asking_negative_control(
        real_dialog, offscreen_launch, popups):
    """Custom is the user's own slot: its edits save at once, as before, and leaving asks nothing."""
    from ui.studio.waveform_adapter import build_schema
    dialog, tab = real_dialog()
    slider = _slider(tab, MODE)
    slider._slider.setValue(slider.custom_index())
    _launcher(tab, MODE).click()
    controller = offscreen_launch[-1]
    prop = next(p for p in build_schema().properties
                if p.instrument == SCALAR and not p.integer and len(p.path) == 1 and not p.view_pose)
    target = round(prop.minimum + (prop.maximum - prop.minimum) * 0.4, 2)
    controller.bridge.commitValue(prop.id, 0, target)
    assert not controller.store.holds_draft() and _stored_section(tab)[prop.id] == pytest.approx(target)
    _close_by_button(controller)
    assert popups == [] and controller.state == "closed"


# --------------------------------------------------------------------------- the shared preset-file owner
def test_setting_changes_patch_every_loaded_section_in_place_and_add_nothing_else():
    from core.settings.visualizer_preset_file import apply_setting_changes_in_place, key_order
    spec = require_mode_settings(MODE)
    keys = [c.key for c in spec.controls][:3]
    assert len(keys) == 3
    payload = {"note": "kept", "name": "N", "snapshot": {"widgets": {"spotify_visualizer": {
        keys[2]: 1, "inert": "x", keys[0]: 2}}},
        "settings": {"widgets.spotify_visualizer." + keys[0]: 3, "other.key": 4}}
    original = deepcopy(payload)
    apply_setting_changes_in_place(payload, MODE, {keys[0]: 9})
    section = payload["snapshot"]["widgets"]["spotify_visualizer"]
    assert section[keys[0]] == 9 and section[keys[2]] == 1 and section["inert"] == "x"
    assert payload["settings"]["widgets.spotify_visualizer." + keys[0]] == 9
    assert payload["settings"]["other.key"] == 4 and payload["note"] == "kept"
    original["snapshot"]["widgets"]["spotify_visualizer"][keys[0]] = 9
    original["settings"]["widgets.spotify_visualizer." + keys[0]] = 9
    assert payload == original and key_order(payload) == key_order(original)


def test_explicit_save_overwrites_current_curated_without_another_prompt(
        real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    bridge.saveCurrent()
    assert not popups
    assert vp.get_preset_settings(MODE, curated)[key] == pytest.approx(target)
    assert not offscreen_launch[-1].store.holds_draft()
    assert _slider(tab, MODE).preset_index() == curated


def test_explicit_save_on_custom_keeps_custom_and_curated_file_unchanged(
        real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    controller.store.draft_to_custom()
    before = path.read_bytes()
    bridge.saveCurrent()
    assert not popups and path.read_bytes() == before
    assert _slider(tab, MODE).preset_index() == _slider(tab, MODE).custom_index()
    assert _stored_section(tab)[key] == pytest.approx(target)


def test_save_camera_captures_full_preview_and_keeps_unrelated_curated_draft(
        real_dialog, offscreen_launch, preset_copy, popups):
    from core.settings.framed_camera import spec_for_mode
    from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    store = controller.store
    before = vp.get_preset_settings(MODE, curated)[key]
    store.set_include_view(False)                         # Save Camera is an explicit camera request
    controller.orbit_by(90., 25.)
    controller.zoom_by(1.)
    controller.zoom_by(1., dolly=True)
    controller.start_pan(300., 200.)
    controller.pan_by(30., 20.)
    controller.end_orbit()
    actual = deepcopy(controller.evaluation_values())
    bridge.saveCamera()
    pose_keys = get_visualizer_view_pose_keys(MODE)
    camera = spec_for_mode(MODE)
    assert not popups
    assert vp.get_presets(MODE)[curated].starting_view == {k: actual[k] for k in pose_keys}
    assert vp.get_preset_settings(MODE, curated)[key] == before    # unrelated edit remains held
    assert store.holds_draft() and store.snapshot()[key] == pytest.approx(target)
    for suffix in ("camera_position", "camera_fov"):
        camera_key = camera.key(suffix)
        assert vp.get_preset_settings(MODE, curated)[camera_key] == actual[camera_key]
    # A subsequent unrelated edit and Settings save cannot bring the old preview camera back.
    bridge.commitValue(key, 0, before)
    after = controller.evaluation_values()
    assert {k: after[k] for k in pose_keys} == pytest.approx({k: actual[k] for k in pose_keys})
    tab._save_settings_now()
    restored = vp.resolve_visualizer_activation_payload(_stored_section(tab)).resolved_config
    assert {k: restored[k] for k in pose_keys} == pytest.approx({k: actual[k] for k in pose_keys})


def test_explicit_save_read_only_preserves_draft_and_file(
        real_dialog, offscreen_launch, preset_copy, popups):
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    before = path.read_bytes()
    os.chmod(path, stat.S_IREAD)
    try:
        bridge.saveCurrent()
    finally:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    assert [p["icon"] for p in popups] == ["error"]
    assert path.read_bytes() == before and offscreen_launch[-1].store.holds_draft()


@pytest.mark.parametrize("read_only", (False, True))
def test_frozen_explicit_save_targets_shared_programdata_and_never_bundle(
        tmp_path, monkeypatch, real_dialog, offscreen_launch, popups, read_only):
    bundled = tmp_path / "bundle"
    shared = tmp_path / "ProgramData" / "SRPSS" / "presets" / "visualizer_modes"
    shutil.copytree(vp.get_visualizer_presets_dir(MODE), bundled / MODE)
    shutil.copytree(bundled, shared)
    bundle_before = {p.name: p.read_bytes() for p in (bundled / MODE).glob("*.json")}
    for name in ('_PRESETS','_PRESET_SOURCE_PATHS','_PRESET_SOURCE_SLOTS','_LOADED_SOURCE_PATHS'):
        monkeypatch.setattr(vp, name, dict(getattr(vp, name)))
    monkeypatch.setattr(vp, "is_installed_runtime", lambda: True)
    monkeypatch.setattr(vp, "_bundled_presets_root", lambda: bundled)
    monkeypatch.setattr(vp, "_shared_presets_root", lambda: shared)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: tmp_path / "overrides")
    vp.reload_presets(MODE)
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    assert path.is_relative_to(shared)
    before = path.read_bytes()
    if read_only:
        os.chmod(path, stat.S_IREAD)
    try:
        bridge.saveCurrent()
    finally:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    if read_only:
        assert path.read_bytes() == before
        assert [p["icon"] for p in popups] == ["error"]
        assert offscreen_launch[-1].store.holds_draft()
    else:
        assert vp.get_preset_settings(MODE, curated)[key] == pytest.approx(target)
        assert not popups
    assert {p.name: p.read_bytes() for p in (bundled / MODE).glob("*.json")} == bundle_before


def test_save_camera_live_persistence_failure_reports_saved_preset_and_keeps_draft(
        real_dialog, offscreen_launch, preset_copy, monkeypatch):
    from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys
    tab, bridge, curated, path, key, target = _edited_studio(real_dialog, offscreen_launch)
    controller = offscreen_launch[-1]
    controller.store.set_include_view(False)
    controller.orbit_by(90., 25.)
    controller.end_orbit()
    actual = deepcopy(controller.evaluation_values())
    before = path.read_bytes()
    errors = []
    monkeypatch.setattr(controller.store, "_popup", lambda title, message, icon, **kwargs:
                        errors.append((title, message, icon)))

    def fail_live_save(*args):
        raise OSError("test live camera write failure")

    monkeypatch.setattr(tab, "save_visualizer_camera", fail_live_save)
    bridge.saveCamera()
    assert path.read_bytes() != before
    keys = get_visualizer_view_pose_keys(MODE)
    assert vp.get_presets(MODE)[curated].starting_view == {k: actual[k] for k in keys}
    assert controller.store.holds_draft()
    assert controller.store.snapshot()[key] == pytest.approx(target)
    assert len(errors) == 1 and errors[0][2] == "error"
    assert "saved into" in errors[0][1] and "live camera could not be saved" in errors[0][1]
    assert "test live camera write failure" in errors[0][1]
