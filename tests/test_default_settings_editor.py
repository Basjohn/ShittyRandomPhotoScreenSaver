from __future__ import annotations
from tests._invisible_windows import keep_off_screen  # real but never on screen

from copy import deepcopy
import json

import pytest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QFontComboBox, QMessageBox, QStyleOptionViewItem, QTreeWidgetItemIterator

from core.settings.default_contract import require_canonical_default
from core.settings.defaults import (
    DASHBOARD_PROFILE,
    NORMAL_PROFILE,
    get_base_default_settings,
    get_default_settings,
)
from tools.default_settings_editor import (
    DEFAULT_SETTINGS_PATH,
    MODE_ROLE,
    PATH_ROLE,
    VALUE_ROLE,
    VIEW_VISUALIZERS,
    DefaultSettingsEditor,
    build_profile_models,
    build_profile_overrides,
    editable_base_settings,
    filter_import_to_existing_schema,
    get_path,
    iter_leaf_settings,
    load_default_settings_source,
    load_importable_settings_snapshot,
    load_profile_overrides,
    merge_imported_profile,
    read_undo_record,
    read_undo_sources,
    render_default_settings_module,
    render_profile_overrides_module,
    set_path,
    setting_tooltip,
    text_options,
    write_undo_record,
)
from ui.styled_popup import ColorSwatchButton


@pytest.fixture(autouse=True)
def _unsaved_edits_are_dropped(monkeypatch):
    """A test's window may close over edits it made; nobody is there to answer the question."""
    monkeypatch.setattr("tools.default_settings_editor.QMessageBox.question",
                        lambda *_args: QMessageBox.StandardButton.Discard)


def _copy_base_source(tmp_path):
    path = tmp_path / "default_settings.py"
    path.write_text(DEFAULT_SETTINGS_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    return path


def test_profile_defaults_resolve_normal_and_dashboard_without_mutating_base() -> None:
    base = get_base_default_settings()
    base_before = deepcopy(base)
    normal = get_default_settings(NORMAL_PROFILE)
    mc = get_default_settings(DASHBOARD_PROFILE)

    assert base == base_before
    for profile, resolved in ((NORMAL_PROFILE, normal), (DASHBOARD_PROFILE, mc)):
        for key in (
            "display.show_on_monitors",
            "input.interaction_mode",
            "widgets.gmail.monitor",
            "widgets.media.monitor",
        ):
            current = resolved
            for part in key.split("."):
                current = current[part]
            assert current == require_canonical_default(key, profile)


def test_editor_model_discovers_new_settings_and_compacts_profile_differences(tmp_path) -> None:
    base = {"display": {"mode": "fill"}, "widgets": {"new_card": {"enabled": False, "levels": [1, 2]}}}
    overrides = {
        NORMAL_PROFILE: {"widgets": {"new_card": {"enabled": True}}},
        DASHBOARD_PROFILE: {"display": {"mode": "fit"}},
    }
    models = build_profile_models(base, overrides)
    paths = {path for path, _value in iter_leaf_settings(models[NORMAL_PROFILE])}

    assert ("widgets", "new_card", "levels") in paths
    assert models[NORMAL_PROFILE]["widgets"]["new_card"]["enabled"] is True
    assert models[DASHBOARD_PROFILE]["display"]["mode"] == "fit"
    assert {name: own for name, own in build_profile_overrides(base, models).items() if own} == {
        DASHBOARD_PROFILE: {"display": {"mode": "fit"}},
    }

    path = tmp_path / "default_profile_overrides.py"
    path.write_text(render_profile_overrides_module(overrides), encoding="utf-8")
    assert {name: own for name, own in load_profile_overrides(path).items() if own} == overrides
    assert "Controls whether" in setting_tooltip(
        ("widgets", "new_card", "enabled"),
        True,
        NORMAL_PROFILE,
    )


def test_editor_transactional_save_and_single_level_undo(qt_app, tmp_path) -> None:
    base_path = _copy_base_source(tmp_path)
    original_base_source = base_path.read_text(encoding="utf-8")
    overrides = {NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}}
    overrides_path = tmp_path / "default_profile_overrides.py"
    undo_path = tmp_path / "undo.json"
    original_source = render_profile_overrides_module(overrides)
    overrides_path.write_text(original_source, encoding="utf-8")
    regenerations: list[bool] = []
    editor = DefaultSettingsEditor(
        base_path=base_path,
        overrides_path=overrides_path,
        undo_path=undo_path,
        validate=lambda: regenerations.append(True) or "Regenerated test artifacts",
    )
    try:
        leaves, tooltips = editor.smoke_check()
        assert leaves >= 700
        assert tooltips == leaves

        path = ("widgets", "achievement_pulse", "square_artwork_size")
        editor._set_value(NORMAL_PROFILE, path, 155)
        editor._save_and_validate()

        saved = load_profile_overrides(overrides_path)
        canonical = editable_base_settings(load_default_settings_source(base_path))
        assert canonical["widgets"]["achievement_pulse"]["square_artwork_size"] == 155
        assert saved[NORMAL_PROFILE] == {}
        assert saved[DASHBOARD_PROFILE] == {}
        assert read_undo_record(undo_path) == original_source
        assert read_undo_sources(undo_path) == (original_base_source, original_source)

        editor._undo_and_validate()

        assert base_path.read_text(encoding="utf-8") == original_base_source
        assert overrides_path.read_text(encoding="utf-8") == original_source
        assert not undo_path.exists()
        assert len(regenerations) == 2
    finally:
        editor.close()


def test_a_default_preset_changed_by_its_number_is_saved_by_its_name(qt_app, tmp_path, monkeypatch) -> None:
    from core.settings import visualizer_presets as vp
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_preset_key
    from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY

    mode = "bubble"
    monkeypatch.setattr(vp, "get_preset_names", lambda _mode: [*(f"Preset {n} (Look {n})" for n in range(1, 9)), "Custom"])
    base_path = _copy_base_source(tmp_path)
    source = load_default_settings_source(base_path)           # its own start: names of this test's catalogue only
    source["widgets"]["spotify_visualizer"].update({
        PRESET_REFERENCES_KEY: {}, **{get_preset_key(one): 0 for one in VISUALIZER_MODE_IDS}})
    base_path.write_text(render_default_settings_module(source), encoding="utf-8")
    overrides_path = tmp_path / "default_profile_overrides.py"
    overrides_path.write_text(render_profile_overrides_module({NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}}),
                              encoding="utf-8")
    editor = DefaultSettingsEditor(base_path=base_path, overrides_path=overrides_path,
                                   undo_path=tmp_path / "undo.json", validate=lambda: "")
    try:
        section = ("widgets", "spotify_visualizer")
        before = load_default_settings_source(base_path)["widgets"]["spotify_visualizer"]
        slot = before[get_preset_key(mode)] + 1
        for model in editor._models.values():
            set_path(model, (*section, get_preset_key(mode)), slot)
        editor._save_and_validate()
        after = load_default_settings_source(base_path)["widgets"]["spotify_visualizer"]
        assert after[PRESET_REFERENCES_KEY][mode]["preset"] == f"Look {slot + 1}"
        others = [{name: value for name, value in one[PRESET_REFERENCES_KEY].items() if name != mode}
                  for one in (before, after)]
        assert others[0] == others[1]                     # a default not touched keeps its entry
        for model in editor._models.values():
            set_path(model, (*section, get_preset_key(mode)), 0)
        editor._save_and_validate()                       # number 0: the first preset, whichever stands there, so no name
        again = load_default_settings_source(base_path)["widgets"]["spotify_visualizer"]
        assert mode not in again[PRESET_REFERENCES_KEY] and again[get_preset_key(mode)] == 0
        assert load_profile_overrides(overrides_path)[DASHBOARD_PROFILE] == {}
    finally:
        editor.close()


def test_failed_save_restores_previous_undo_source_and_artifacts(qt_app, tmp_path, monkeypatch) -> None:
    base_path = _copy_base_source(tmp_path)
    base_source_before = base_path.read_text(encoding="utf-8")
    overrides_path = tmp_path / "default_profile_overrides.py"
    undo_path = tmp_path / "undo.json"
    source_before = render_profile_overrides_module({NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}})
    previous_source = render_profile_overrides_module(
        {NORMAL_PROFILE: {"timing": {"update_interval": 321}}, DASHBOARD_PROFILE: {}}
    )
    overrides_path.write_text(source_before, encoding="utf-8")
    write_undo_record(previous_source, undo_path)
    calls: list[int] = []

    def _regenerate() -> str:
        calls.append(len(calls) + 1)
        if len(calls) == 1:
            raise RuntimeError("injected generation failure")
        return "Rolled back test artifacts"

    monkeypatch.setattr("tools.default_settings_editor.QMessageBox.critical", lambda *_args: None)
    editor = DefaultSettingsEditor(
        base_path=base_path,
        overrides_path=overrides_path,
        undo_path=undo_path,
        validate=_regenerate,
    )
    try:
        path = ("widgets", "achievement_pulse", "square_artwork_size")
        editor._set_value(NORMAL_PROFILE, path, 155)
        editor._save_and_validate()

        assert base_path.read_text(encoding="utf-8") == base_source_before
        assert overrides_path.read_text(encoding="utf-8") == source_before
        assert read_undo_record(undo_path) == previous_source
        assert calls == [1, 2]
    finally:
        editor.close()


def test_failed_undo_restores_current_source_and_artifacts(qt_app, tmp_path, monkeypatch) -> None:
    base_path = _copy_base_source(tmp_path)
    original_base_source = base_path.read_text(encoding="utf-8")
    current_base_settings = load_default_settings_source(base_path)
    current_base_settings["timing"]["interval"] = 77
    current_base_source = render_default_settings_module(current_base_settings)
    base_path.write_text(current_base_source, encoding="utf-8")
    overrides_path = tmp_path / "default_profile_overrides.py"
    undo_path = tmp_path / "undo.json"
    original_source = render_profile_overrides_module({NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}})
    current_source = render_profile_overrides_module(
        {NORMAL_PROFILE: {"timing": {"update_interval": 321}}, DASHBOARD_PROFILE: {}}
    )
    overrides_path.write_text(current_source, encoding="utf-8")
    write_undo_record(
        original_source,
        undo_path,
        base_source_text=original_base_source,
        saved_sources=(current_base_source, current_source),
    )
    calls: list[int] = []

    def _regenerate() -> str:
        calls.append(len(calls) + 1)
        if len(calls) == 1:
            raise RuntimeError("injected undo generation failure")
        return "Restored current test artifacts"

    monkeypatch.setattr("tools.default_settings_editor.QMessageBox.critical", lambda *_args: None)
    editor = DefaultSettingsEditor(
        base_path=base_path,
        overrides_path=overrides_path,
        undo_path=undo_path,
        validate=_regenerate,
    )
    try:
        editor._undo_and_validate()

        assert base_path.read_text(encoding="utf-8") == current_base_source
        assert overrides_path.read_text(encoding="utf-8") == current_source
        assert read_undo_record(undo_path) == original_source
        assert calls == [1, 2]
    finally:
        editor.close()


def test_snapshot_import_strips_secrets_and_profile_specific_values(tmp_path) -> None:
    snapshot_path = tmp_path / "settings.sst"
    snapshot_path.write_text(
        json.dumps({
            "settings_version": 2,
            "profile": NORMAL_PROFILE,
            "snapshot": {
                "timing": {"interval": 77},
                "sources": {
                    "folders": [r"C:\Users\Private\Pictures"],
                    "rss_feeds": ["https://example.invalid/private"],
                },
                "widgets": {
                    "achievement_pulse": {
                        "font_family": "Jost",
                        "color": [12, 34, 56, 78],
                    },
                    "gmail": {"sound_file_path": r"C:\Users\Private\alert.ogg"},
                    "steam": {"api_key": "SECRET", "enabled": True},
                    "weather": {"location": "Private Home"},
                    "custom_layout": {"version": 2, 
                        "displays": {"serial:PRIVATE-MONITOR": {"clock": {"digital": {"x": 1}}}},
                    },
                    "layout_slots": {
                        "slots": {"1": {"monitor_name": "PRIVATE-MONITOR"}},
                        "version": 1,
                    },
                },
            },
        }),
        encoding="utf-8",
    )

    imported = load_importable_settings_snapshot(snapshot_path)
    serialized = json.dumps(imported.settings, sort_keys=True)

    assert imported.settings["timing"]["interval"] == 77
    assert imported.settings["widgets"]["achievement_pulse"]["font_family"] == "Jost"
    assert imported.settings["widgets"]["achievement_pulse"]["color"] == [12, 34, 56, 78]
    assert imported.settings["widgets"]["steam"]["enabled"] is True
    assert "SECRET" not in serialized
    assert "Private Home" not in serialized
    assert "Private\\Pictures" not in serialized
    assert "Private\\alert.ogg" not in serialized
    assert "PRIVATE-MONITOR" not in serialized
    assert imported.removed_secret_fields >= 1
    assert "sources.folders" in imported.skipped_paths
    assert "widgets.weather.location" in imported.skipped_paths
    assert "widgets.custom_layout" in imported.skipped_paths
    assert "widgets.layout_slots" in imported.skipped_paths


def test_every_text_setting_tooltip_describes_valid_text_domain() -> None:
    settings = editable_base_settings(load_default_settings_source())
    text_leaves = [
        (path, value)
        for path, value in iter_leaf_settings(settings)
        if isinstance(value, str)
    ]

    assert text_leaves
    for path, value in text_leaves:
        assert "Valid text" in setting_tooltip(path, value, NORMAL_PROFILE)

    selection_tip = setting_tooltip(
        ("widgets", "achievement_pulse", "selection_mode"),
        "most_recent",
        NORMAL_PROFILE,
    )
    assert all(
        value in selection_tip
        for value in ("most_recent", "recent_5", "custom")
    )
    font_tip = setting_tooltip(
        ("widgets", "clock", "font_family"),
        "Inter",
        NORMAL_PROFILE,
    )
    assert "font installed on the target system" in font_tip


def test_normal_snapshot_import_preserves_explicit_dashboard_differences() -> None:
    models = {
        NORMAL_PROFILE: {
            "timing": {"interval": 60},
            "widgets": {"clock": {"font_family": "Inter"}},
        },
        DASHBOARD_PROFILE: {
            "timing": {"interval": 180},
            "widgets": {"clock": {"font_family": "Inter"}},
        },
    }

    merged, explicit = merge_imported_profile(
        models,
        NORMAL_PROFILE,
        {
            "timing": {"interval": 77},
            "widgets": {"clock": {"font_family": "Jost"}},
        },
        {DASHBOARD_PROFILE: {("timing", "interval")}},
    )

    assert merged[NORMAL_PROFILE]["timing"]["interval"] == 77
    assert merged[DASHBOARD_PROFILE]["timing"]["interval"] == 180
    assert merged[NORMAL_PROFILE]["widgets"]["clock"]["font_family"] == "Jost"
    assert merged[DASHBOARD_PROFILE]["widgets"]["clock"]["font_family"] == "Jost"
    assert explicit == {DASHBOARD_PROFILE: {("timing", "interval")}}


def test_editor_uses_alpha_swatch_and_font_delegate_editors(qt_app, tmp_path) -> None:
    base_path = _copy_base_source(tmp_path)
    overrides_path = tmp_path / "default_profile_overrides.py"
    overrides_path.write_text(
        render_profile_overrides_module({NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}}),
        encoding="utf-8",
    )
    editor = DefaultSettingsEditor(
        base_path=base_path,
        overrides_path=overrides_path,
        undo_path=tmp_path / "undo.json",
        validate=lambda: "",
    )
    try:
        delegate = editor.tree.itemDelegateForColumn(1)
        color_item = editor._leaf_items[("widgets", "achievement_pulse", "color")]
        font_item = editor._leaf_items[("widgets", "achievement_pulse", "font_family")]
        color_editor = delegate.createEditor(
            editor.tree,
            None,
            editor.tree.indexFromItem(color_item, 1),
        )
        font_editor = delegate.createEditor(
            editor.tree,
            None,
            editor.tree.indexFromItem(font_item, 1),
        )

        assert isinstance(color_editor, ColorSwatchButton)
        assert isinstance(font_editor, QFontComboBox)
        assert color_item.icon(1).isNull() is False
        color_editor.deleteLater()
        font_editor.deleteLater()
    finally:
        editor.close()


def test_editor_color_swatch_survives_modal_picker_and_persists(qt_app, tmp_path, monkeypatch) -> None:
    base_path = _copy_base_source(tmp_path)
    overrides_path = tmp_path / "default_profile_overrides.py"
    overrides_path.write_text(
        render_profile_overrides_module({NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}}),
        encoding="utf-8",
    )
    regenerated: list[bool] = []
    editor = DefaultSettingsEditor(
        base_path=base_path,
        overrides_path=overrides_path,
        undo_path=tmp_path / "undo.json",
        validate=lambda: regenerated.append(True) or "",
    )
    try:
        path = ("widgets", "abandonment_issues", "accent_color")
        item = editor._leaf_items[path]
        original = item.data(1, VALUE_ROLE)
        parent = item.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        keep_off_screen(editor)
        editor.show()
        editor.tree.setCurrentItem(item, 1)
        editor.tree.scrollToItem(item)
        qt_app.processEvents()

        picker_results = iter((None, QColor(12, 34, 56, 78)))

        def _modal_picker(*_args, **_kwargs):
            dialog = QDialog(editor)
            dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            QTimer.singleShot(0, dialog.accept)
            assert dialog.exec() == QDialog.DialogCode.Accepted
            return next(picker_results)

        monkeypatch.setattr("ui.styled_popup.StyledColorPicker.get_color", _modal_picker)
        editor.tree.editItem(item, 1)
        qt_app.processEvents()
        swatch = next(
            control
            for control in editor.tree.findChildren(ColorSwatchButton)
            if control.isVisible()
        )

        swatch.click()
        qt_app.processEvents()
        assert item.data(1, VALUE_ROLE) == original
        assert swatch.isVisible() is True

        swatch.click()
        qt_app.processEvents()

        assert item.data(1, VALUE_ROLE) == [12, 34, 56, 78]
        assert editor._models[NORMAL_PROFILE]["widgets"]["abandonment_issues"][
            "accent_color"
        ] == [12, 34, 56, 78]
        assert swatch.color().getRgb() == (12, 34, 56, 78)

        editor._save_and_validate()

        assert regenerated == [True]
        assert load_default_settings_source(base_path)["widgets"]["abandonment_issues"][
            "accent_color"
        ] == [12, 34, 56, 78]
    finally:
        editor.close()


def test_editor_children_are_owned_by_qt_not_python(qt_app, tmp_path) -> None:
    """Every widget inside the window is Qt's to delete. A child still owned by Python is deleted twice: once with
    the window, once by PySide's exit-time cleanup of Python-owned objects (an access violation at process exit)."""
    import shiboken6
    from PySide6.QtCore import QObject

    base_path = _copy_base_source(tmp_path)
    overrides_path = tmp_path / "default_profile_overrides.py"
    overrides_path.write_text(render_profile_overrides_module({NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}}), encoding="utf-8")
    editor = DefaultSettingsEditor(base_path=base_path, overrides_path=overrides_path,
                                   undo_path=tmp_path / "undo.json", validate=lambda: "")

    def _inside_editor(obj: QObject) -> bool:
        parent = obj.parent()
        while parent is not None:
            if parent is editor:
                return True
            parent = parent.parent()
        return False

    try:
        # Read ownership from the live wrappers first: findChildren() itself hands what it returns to Qt.
        wrappers = [
            (obj, shiboken6.ownedByPython(obj))
            for obj in shiboken6.getAllValidWrappers()
            if isinstance(obj, QObject)
        ]
        children = [(obj, owned) for obj, owned in wrappers if _inside_editor(obj)]
        assert children
        python_owned = [f"{type(obj).__name__}({obj.objectName()!r})" for obj, owned in children if owned]
        assert python_owned == []
    finally:
        editor.close()


def _plain_editor(tmp_path) -> DefaultSettingsEditor:
    base_path = _copy_base_source(tmp_path)
    overrides_path = tmp_path / "default_profile_overrides.py"
    overrides_path.write_text(render_profile_overrides_module({NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}}), encoding="utf-8")
    return DefaultSettingsEditor(base_path=base_path, overrides_path=overrides_path,
                                 undo_path=tmp_path / "undo.json", validate=lambda: "")


def test_editor_window_is_freed_where_its_owner_lets_it_go(qt_app, tmp_path) -> None:
    """A closed editor is freed by reference counting the moment its last reference goes.

    A connected lambda closing over the window kept it alive for the whole process, and a recursive closure
    in the filter (a reference cycle through the window) left it for the cycle collector, which runs at any
    allocation: inside Qt's dispatch of an event to one of the window's widgets it deleted the window under
    that dispatch ("Internal C++ object already deleted", heap corruption)."""
    import gc
    import weakref

    editor = _plain_editor(tmp_path)
    # The paths that held the window: the Changed Only filter, and a delegate editor with its connections.
    editor.changed_only_check.setChecked(True)
    editor.changed_only_check.setChecked(False)
    delegate = editor.tree.itemDelegateForColumn(1)
    for key in ("color", "font_family"):
        item = editor._leaf_items[("widgets", "achievement_pulse", key)]
        delegate.createEditor(editor.tree, None, editor.tree.indexFromItem(item, 1))
    del delegate, item
    editor.close()
    ref = weakref.ref(editor)

    collector_was_enabled = gc.isenabled()
    gc.disable()
    try:
        del editor
        assert ref() is None, "something still holds the closed editor, or only the cycle collector can free it"
    finally:
        if collector_was_enabled:
            gc.enable()
    qt_app.processEvents()


def test_editor_applies_its_native_backdrop_when_shown_not_when_built(qt_app, tmp_path, monkeypatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr("tools.default_settings_editor.apply_native_backdrop",
                        lambda window, _resolution: calls.append(window) or True)
    editor = _plain_editor(tmp_path)
    try:
        qt_app.processEvents()
        assert calls == []                       # nothing queued at construction
        keep_off_screen(editor)
        editor.show()
        qt_app.processEvents()
        assert calls == [editor]
    finally:
        editor.close()


def test_by_transition_view_gathers_each_transitions_settings_and_edits_in_place(qt_app, tmp_path) -> None:
    from rendering.transition_registry import iter_transition_descriptors
    from tools.default_settings_editor import PATH_ROLE, VIEW_TRANSITIONS, get_path

    base_path = _copy_base_source(tmp_path)
    overrides_path = tmp_path / "default_profile_overrides.py"
    overrides_path.write_text(render_profile_overrides_module({NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}}), encoding="utf-8")
    editor = DefaultSettingsEditor(base_path=base_path, overrides_path=overrides_path,
                                   undo_path=tmp_path / "undo.json", validate=lambda: "")
    keep_off_screen(editor)
    try:
        stored = {path for path in editor._leaf_items if path[0] == "transitions"}
        editor.set_view(VIEW_TRANSITIONS)
        assert set(editor._leaf_items) == stored                 # nothing lost or doubled
        tops = {editor.tree.topLevelItem(i).text(0): editor.tree.topLevelItem(i)
                for i in range(editor.tree.topLevelItemCount())}
        transitions = editor._models[NORMAL_PROFILE]["transitions"]
        for descriptor in iter_transition_descriptors():
            node = tops[descriptor.setting_name]
            paths = {node.child(i).data(0, PATH_ROLE) for i in range(node.childCount())}
            assert ("transitions", "durations", descriptor.setting_name) in paths
            assert ("transitions", "activation", descriptor.setting_name) in paths
            for key in transitions.get(descriptor.settings_section, {}):
                assert ("transitions", descriptor.settings_section, key) in paths
        assert "Other Transition Settings" not in tops

        path = ("transitions", "durations", "Beam")
        editor._leaf_items[path].setData(1, VALUE_ROLE, 4321)
        assert get_path(editor._models[NORMAL_PROFILE], path) == 4321
        assert "4,321 ms" in tops["Beam"].text(1)

        editor.changed_only_check.setChecked(True)
        assert [p for p, item in editor._leaf_items.items() if not item.isHidden()] == [path]
        assert not tops["Beam"].isHidden() and tops["Burn"].isHidden()
    finally:
        editor.close()


@pytest.fixture
def made_up_product(monkeypatch) -> str:
    """A further product, as the next one will stand in ``core.product``: no list of names anywhere says it."""
    from dataclasses import replace

    from core.product import PRODUCTS, SCREENSAVER

    monkeypatch.setattr("tools.default_settings_editor.PRODUCTS", (*PRODUCTS, replace(SCREENSAVER, name="Made Up")))
    return "Made Up"


def test_what_every_product_changes_of_normal_survives_a_save_an_import_and_an_edit(
        qt_app, tmp_path, monkeypatch, made_up_product) -> None:
    """Until 2 Jan 2027 a save wrote the Dashboard's differences and emptied any other product's without a word."""
    own, followed = ("timing", "interval"), ("accessibility", "dimming", "opacity")
    editor, said = _editor_on_copies(tmp_path, monkeypatch)
    try:
        differences = {NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {"timing": {"interval": 91}}, made_up_product: {"timing": {"interval": 17}}}
        editor._overrides_path.write_text(render_profile_overrides_module(differences), "utf-8")
        editor._reload_sources_from_disk()
        assert [editor.profile_combo.itemData(row) for row in range(editor.profile_combo.count())][-1] == made_up_product

        def saved() -> dict:
            editor._save_and_validate()
            assert said == []
            stored = load_profile_overrides(editor._overrides_path)
            return {name: stored[name] for name in differences}

        editor._set_value(NORMAL_PROFILE, followed, 33)
        editor._set_value(NORMAL_PROFILE, own, 55)
        assert saved() == differences
        editor._models, editor._own_paths = merge_imported_profile(
            editor._models, NORMAL_PROFILE, {"timing": {"interval": 44}, "accessibility": {"dimming": {"opacity": 21}}},
            editor._own_paths)
        assert saved() == differences
        assert [get_path(editor._models[name], followed) for name in differences] == [21, 21, 21]
        editor._set_value(made_up_product, followed, 12)
        assert saved() == {**differences, made_up_product: {"timing": {"interval": 17}, "accessibility": {"dimming": {"opacity": 12}}}}
        editor._profile = made_up_product
        assert editor._is_changed(followed) and editor._origin_for(followed) == "Made Up override"
        # A file changed from outside while this product has an edit of its own: both are kept.
        editor._set_value(made_up_product, own, 18)
        assert made_up_product in {edit[0] for edit in editor._pending_edits()}
        _change_the_file(editor, THEIRS, 77)
        assert saved() == {**differences, made_up_product: {"timing": {"interval": 18}, "accessibility": {"dimming": {"opacity": 12}}}}
        assert _saved(editor, THEIRS) == 77
        # And what may not be saved is refused for it as for the others.
        editor._set_value(made_up_product, own, object())
        with pytest.raises((TypeError, ValueError)):
            editor._preflight_models()
    finally:
        editor.close()


def _editor_on_copies(tmp_path, monkeypatch, validate=lambda: "") -> tuple[DefaultSettingsEditor, list[str]]:
    base_path = _copy_base_source(tmp_path)
    overrides_path = tmp_path / "default_profile_overrides.py"
    overrides_path.write_text(render_profile_overrides_module({NORMAL_PROFILE: {}, DASHBOARD_PROFILE: {}}), "utf-8")
    said: list[str] = []
    for kind in ("critical", "warning"):
        monkeypatch.setattr(f"tools.default_settings_editor.QMessageBox.{kind}", lambda *args: said.append(args[-1]))
    editor = DefaultSettingsEditor(base_path=base_path, overrides_path=overrides_path,
                                   undo_path=tmp_path / "undo.json", validate=validate)
    return editor, said


def _change_the_file(editor: DefaultSettingsEditor, path: tuple[str, ...], value) -> None:
    settings = load_default_settings_source(editor._base_path)
    set_path(settings, path, value)
    editor._base_path.write_text(render_default_settings_module(settings), encoding="utf-8")


def _saved(editor: DefaultSettingsEditor, path: tuple[str, ...]):
    return get_path(load_default_settings_source(editor._base_path), path)


MINE, THEIRS = ("accessibility", "dimming", "opacity"), ("accessibility", "pause", "auto_idle_minutes")


def test_a_save_keeps_what_the_files_gained_while_the_window_was_open(qt_app, tmp_path, monkeypatch) -> None:
    editor, said = _editor_on_copies(tmp_path, monkeypatch)
    try:
        editor._set_value(NORMAL_PROFILE, MINE, 33)
        editor._set_value(DASHBOARD_PROFILE, ("timing", "interval"), 91)
        _change_the_file(editor, THEIRS, 77)

        editor._save_and_validate()

        assert (_saved(editor, MINE), _saved(editor, THEIRS), said) == (33, 77, [])
        assert load_profile_overrides(editor._overrides_path)[DASHBOARD_PROFILE] == {"timing": {"interval": 91}}
    finally:
        editor.close()


def test_a_setting_changed_in_both_places_is_shown_before_it_is_saved(qt_app, tmp_path, monkeypatch) -> None:
    editor, said = _editor_on_copies(tmp_path, monkeypatch)
    try:
        editor._set_value(NORMAL_PROFILE, MINE, 33)
        _change_the_file(editor, MINE, 77)

        editor._save_and_validate()
        assert _saved(editor, MINE) == 77
        assert len(said) == 1 and "accessibility.dimming.opacity (now 77, yours 33)" in said[0]

        editor._save_and_validate()
        assert _saved(editor, MINE) == 33 and len(said) == 1
    finally:
        editor.close()


def test_files_that_cannot_be_read_block_a_save_and_keep_the_edits(qt_app, tmp_path, monkeypatch) -> None:
    editor, said = _editor_on_copies(tmp_path, monkeypatch)
    try:
        editor._set_value(NORMAL_PROFILE, MINE, 33)
        editor._base_path.write_text("<<<<<<< a merge that is not finished\n", encoding="utf-8")

        editor._save_and_validate()

        assert editor._base_path.read_text(encoding="utf-8").startswith("<<<<<<<") and len(said) == 1
        assert get_path(editor._models[NORMAL_PROFILE], MINE) == 33
    finally:
        editor.close()


def test_an_undo_never_takes_back_a_later_change(qt_app, tmp_path, monkeypatch) -> None:
    editor, said = _editor_on_copies(tmp_path, monkeypatch)
    try:
        editor._set_value(NORMAL_PROFILE, MINE, 33)
        editor._save_and_validate()
        assert editor.undo_button.isEnabled()
        _change_the_file(editor, THEIRS, 77)

        editor._undo_and_validate()

        assert (_saved(editor, MINE), _saved(editor, THEIRS), len(said)) == (33, 77, 1)
        assert not editor.undo_button.isEnabled() and "changed again" in editor.undo_button.toolTip()
    finally:
        editor.close()


def test_an_undo_keeps_the_edits_not_saved_yet(qt_app, tmp_path, monkeypatch) -> None:
    editor, _said = _editor_on_copies(tmp_path, monkeypatch)
    try:
        before = _saved(editor, MINE)
        editor._set_value(NORMAL_PROFILE, MINE, 33)
        editor._save_and_validate()
        editor._set_value(NORMAL_PROFILE, THEIRS, 78)

        editor._undo_and_validate()

        assert _saved(editor, MINE) == before
        assert get_path(editor._models[NORMAL_PROFILE], THEIRS) == 78
    finally:
        editor.close()


def test_a_save_that_failed_can_be_made_again(qt_app, tmp_path, monkeypatch) -> None:
    """Naming a changed default preset adds a key to the section; that must not stay behind in the window's model."""
    fail = [True]

    def validate() -> str:
        if fail.pop() if fail else False:
            raise RuntimeError("injected")
        return ""

    editor, said = _editor_on_copies(tmp_path, monkeypatch, validate)
    try:
        path = ("widgets", "spotify_visualizer", "preset_bubble")
        editor._set_value(NORMAL_PROFILE, path, 1)
        editor._save_and_validate()
        assert len(said) == 1

        editor._save_and_validate()
        assert _saved(editor, path) == 1 and len(said) == 1
    finally:
        editor.close()


@pytest.mark.parametrize("answer, save_works, closes, written", [
    ("Save", True, True, True), ("Save", False, False, False),
    ("Discard", True, True, False), ("Cancel", True, False, False)])
def test_closing_over_unsaved_edits_asks_first(
        qt_app, tmp_path, monkeypatch, answer, save_works, closes, written) -> None:
    def validate() -> str:
        if not save_works:
            raise RuntimeError("injected")
        return ""

    editor, _said = _editor_on_copies(tmp_path, monkeypatch, validate)
    asked: list[str] = []
    try:
        monkeypatch.setattr("tools.default_settings_editor.QMessageBox.question",
                            lambda *args: asked.append(args[2]) or getattr(QMessageBox.StandardButton, answer))
        editor._set_value(NORMAL_PROFILE, MINE, 33)

        assert editor.close() is closes
        assert len(asked) == 1 and asked[0].startswith("1 setting has")
        assert (_saved(editor, MINE) == 33) is written
        assert closes or get_path(editor._models[NORMAL_PROFILE], MINE) == 33
    finally:
        monkeypatch.setattr("tools.default_settings_editor.QMessageBox.question",
                            lambda *_args: QMessageBox.StandardButton.Discard)
        editor.close()


def test_closing_without_edits_asks_nothing(qt_app, tmp_path, monkeypatch) -> None:
    editor, _said = _editor_on_copies(tmp_path, monkeypatch)
    monkeypatch.setattr("tools.default_settings_editor.QMessageBox.question",
                        lambda *_args: pytest.fail("asked with nothing to save"))
    assert editor.close()


def _write_profile(folder, snapshot) -> dict:
    from core.settings.owner_files import owner_paths, serialize_owner, split_snapshot

    paths = owner_paths(folder / "settings_v3.json")
    for owner, part in split_snapshot(snapshot).items():
        paths[owner].write_bytes(serialize_owner(owner, profile=NORMAL_PROFILE, partition=part))
    return paths


@pytest.mark.parametrize("chosen", ["main", "visualizer", "terrain"])
def test_any_file_of_a_profile_brings_the_whole_profile(tmp_path, chosen) -> None:
    snapshot = load_default_settings_source()
    set_path(snapshot, MINE, 44)
    set_path(snapshot, ("widgets", "spotify_visualizer", "bubble_big_count"), 9)
    paths = _write_profile(tmp_path, snapshot)
    terrain = snapshot["widgets"]["spotify_visualizer"]["shockwave_grid_terrain"]
    before = {path: path.read_bytes() for path in tmp_path.iterdir()}

    imported = load_importable_settings_snapshot(paths[chosen]).settings

    assert get_path(imported, MINE) == 44
    assert get_path(imported, ("widgets", "spotify_visualizer", "bubble_big_count")) == 9
    assert get_path(imported, ("widgets", "spotify_visualizer", "shockwave_grid_terrain")) == terrain
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_a_profile_with_a_damaged_part_is_refused(tmp_path) -> None:
    paths = _write_profile(tmp_path, load_default_settings_source())
    paths["visualizer"].write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot be read whole"):
        load_importable_settings_snapshot(paths["main"])


def test_an_import_brings_presets_by_name_and_no_personal_choice(tmp_path) -> None:
    from core.settings.visualizer_preset_indices import get_custom_preset_index, preset_choice

    source = load_default_settings_source()
    snapshot = load_default_settings_source()
    section = snapshot["widgets"]["spotify_visualizer"]
    section.update(preset_choice(section, "sphere", 1))
    section["preset_references"] = dict(section["preset_references"])
    section["preset_references"]["sphere"] = {**section["preset_references"]["sphere"], "slot": 2, "catalogue": "older"}
    section["preset_sphere"] = 2                                     # where that preset stood in an older catalogue
    section.update(preset_choice(section, "bubble", get_custom_preset_index("bubble")))
    snapshot["appearance"] = {**snapshot["appearance"], "selected_id": "custom:mine", "custom": '{"name": "Mine"}'}
    snapshot["display"]["monitor_bindings"] = {"1": "SERIAL"}
    snapshot["sources"]["rss_save_directory"] = "D:/Private"
    snapshot["widgets"]["abandonment_issues"]["never_show_appids"] = [987654321]
    paths = _write_profile(tmp_path, snapshot)

    imported = load_importable_settings_snapshot(paths["main"])
    kept = filter_import_to_existing_schema(imported.settings, editable_base_settings(source)).settings

    visualizer = kept["widgets"]["spotify_visualizer"]
    assert visualizer["preset_sphere"] == 1 and "preset_bubble" not in visualizer
    text = json.dumps(kept)
    assert not any(personal in text for personal in ("Mine", "custom:mine", "SERIAL", "Private", "987654321"))


def test_every_choice_the_app_declares_is_offered_and_holds_its_default() -> None:
    from core.media.provider_registry import iter_media_providers
    from core.settings.controls import Choice
    from rendering.transition_settings import iter_transition_settings

    settings = editable_base_settings(load_default_settings_source())
    offered = {path: text_options(path) for path, value in iter_leaf_settings(settings) if isinstance(value, str)}
    assert {".".join(path): get_path(settings, path) for path, options in offered.items()
            if options and get_path(settings, path) not in options} == {}
    assert set(offered["widgets", "media", "provider"]) == {one.provider_id for one in iter_media_providers()}
    assert not [path for path in offered if path[0] == "scene3d" and not offered[path]]
    for spec in iter_transition_settings():
        for control in spec.all_controls:
            if isinstance(control, Choice):
                assert offered["transitions", spec.section, control.key] == control.choices


def _choose(editor: DefaultSettingsEditor, path: tuple[str, ...], shown: str) -> None:
    """Pick an entry of a setting's list the way its editor in the window does."""
    index = editor.tree.indexFromItem(editor._leaf_items[path], 1)
    delegate = editor.tree.itemDelegateForColumn(1)
    box = delegate.createEditor(editor.tree, QStyleOptionViewItem(), index)
    delegate.setEditorData(box, index)
    assert box.findText(shown) >= 0, [box.itemText(at) for at in range(box.count())]
    box.setCurrentIndex(box.findText(shown))
    delegate.setModelData(box, editor.tree.model(), index)


def _mode_rows(editor: DefaultSettingsEditor) -> dict[str, str]:
    rows = (editor.tree.topLevelItem(at) for at in range(editor.tree.topLevelItemCount()))
    return {row.data(0, MODE_ROLE): row.text(1) for row in rows if row.data(0, MODE_ROLE)}


def test_the_visualizer_view_shows_and_changes_each_modes_state_and_preset(qt_app, tmp_path, monkeypatch) -> None:
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
    from core.settings.visualizer_presets import get_preset_names

    editor, said = _editor_on_copies(tmp_path, monkeypatch)
    section = ("widgets", "spotify_visualizer")
    try:
        everything = {path for path in editor._leaf_items if path[:2] == section}
        editor.set_view(VIEW_VISUALIZERS)
        assert set(editor._leaf_items) == everything
        rows = QTreeWidgetItemIterator(editor.tree)
        listed = []
        while rows.value() is not None:
            listed.append(rows.value().data(1, PATH_ROLE))
            rows += 1
        assert len([path for path in listed if path]) == len(everything)      # none is listed twice
        assert set(_mode_rows(editor)) == set(VISUALIZER_MODE_IDS)
        stored = get_path(editor._models[NORMAL_PROFILE], section)
        first = stored["mode"]
        other = next(mode for mode in VISUALIZER_MODE_IDS if mode != first)
        name = get_preset_names(other)[1]
        assert "Opens First" in _mode_rows(editor)[first] and "Opens First" not in _mode_rows(editor)[other]

        _choose(editor, (*section, "mode_activation", other), "true")
        _choose(editor, (*section, f"preset_{other}"), name)
        assert _mode_rows(editor)[other] == f"On · {name}"
        editor._save_and_validate()

        saved = get_path(load_default_settings_source(editor._base_path), section)
        assert saved["mode_activation"][other] is True and saved[f"preset_{other}"] == 1 and said == []
        assert saved["preset_references"][other]["preset"] and _mode_rows(editor)[other] == f"On · {name}"
    finally:
        editor.close()


def test_a_new_profile_never_opens_on_a_mode_that_is_off(qt_app, tmp_path, monkeypatch) -> None:
    editor, said = _editor_on_copies(tmp_path, monkeypatch)
    section = ("widgets", "spotify_visualizer")
    try:
        editor.set_view(VIEW_VISUALIZERS)
        before = editor._base_path.read_text(encoding="utf-8")
        first = get_path(editor._models[NORMAL_PROFILE], (*section, "mode"))
        _choose(editor, (*section, "mode_activation", first), "false")
        assert "which is off" in editor.status_label.text()

        editor._save_and_validate()
        assert len(said) == 1 and "which is off" in said[0]
        assert editor._base_path.read_text(encoding="utf-8") == before
    finally:
        editor.close()


def test_any_mode_can_be_the_one_that_opens_first(qt_app, tmp_path, monkeypatch) -> None:
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

    editor, said = _editor_on_copies(tmp_path, monkeypatch)
    section = ("widgets", "spotify_visualizer")
    try:
        editor.set_view(VIEW_VISUALIZERS)
        for descriptor in iter_all_visualizer_mode_descriptors():
            mode = descriptor.mode_id
            _choose(editor, (*section, "mode_activation", mode), "true")
            _choose(editor, (*section, "mode"), descriptor.display_name)
            assert "Opens First" in _mode_rows(editor)[mode]
            editor._preflight_models()
        editor._save_and_validate()
        assert _saved(editor, (*section, "mode")) == mode and said == [] and editor._pending_edits() == ()
    finally:
        editor.close()


def test_every_shared_mirror_is_derived_not_edited() -> None:
    from core.settings.visualizer_settings_snapshot import ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS
    from tools.defaults_foundry_core import NON_EDITABLE_PREFIXES

    assert {("widgets", "spotify_visualizer", key) for key in ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS} <= set(
        NON_EDITABLE_PREFIXES)


def test_a_named_default_preset_is_shown_where_it_stands_today() -> None:
    from core.settings.visualizer_preset_indices import preset_choice

    source = load_default_settings_source()
    section = source["widgets"]["spotify_visualizer"]
    section.update(preset_choice(section, "sphere", 1))
    section["preset_references"]["sphere"].update(slot=3, catalogue="older")
    section["preset_sphere"] = 3
    assert editable_base_settings(source)["widgets"]["spotify_visualizer"]["preset_sphere"] == 1


def test_opening_a_list_on_a_value_it_does_not_know_changes_nothing(qt_app, tmp_path, monkeypatch) -> None:
    editor, _said = _editor_on_copies(tmp_path, monkeypatch)
    try:
        path = ("display", "mode")
        editor._set_value(NORMAL_PROFILE, path, "tomorrow's mode")
        editor._reload_tree()
        index = editor.tree.indexFromItem(editor._leaf_items[path], 1)
        delegate = editor.tree.itemDelegateForColumn(1)
        box = delegate.createEditor(editor.tree, QStyleOptionViewItem(), index)
        delegate.setEditorData(box, index)
        delegate.setModelData(box, editor.tree.model(), index)
        assert get_path(editor._models[NORMAL_PROFILE], path) == "tomorrow's mode"
    finally:
        editor.close()
