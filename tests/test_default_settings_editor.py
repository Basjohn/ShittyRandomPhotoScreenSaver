from __future__ import annotations
from tests._invisible_windows import keep_off_screen  # real but never on screen

from copy import deepcopy
import json

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QFontComboBox

from core.settings.default_contract import require_canonical_default
from core.settings.defaults import (
    DASHBOARD_PROFILE,
    NORMAL_PROFILE,
    get_base_default_settings,
    get_default_settings,
)
from tools.default_settings_editor import (
    DEFAULT_SETTINGS_PATH,
    VALUE_ROLE,
    DefaultSettingsEditor,
    build_profile_models,
    build_profile_overrides,
    editable_base_settings,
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
    write_undo_record,
)
from ui.styled_popup import ColorSwatchButton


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
    assert build_profile_overrides(base, models) == {
        NORMAL_PROFILE: {},
        DASHBOARD_PROFILE: {"display": {"mode": "fit"}},
    }

    path = tmp_path / "default_profile_overrides.py"
    path.write_text(render_profile_overrides_module(overrides), encoding="utf-8")
    assert load_profile_overrides(path) == overrides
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
        set_path(editor._models[NORMAL_PROFILE], path, 155)
        set_path(editor._models[DASHBOARD_PROFILE], path, 155)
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
    from core.settings.visualizer_mode_registry import get_preset_key
    from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY

    mode = "bubble"
    monkeypatch.setattr(vp, "get_preset_names", lambda _mode: [*(f"Preset {n} (Look {n})" for n in range(1, 9)), "Custom"])
    base_path = _copy_base_source(tmp_path)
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
        set_path(editor._models[NORMAL_PROFILE], path, 155)
        set_path(editor._models[DASHBOARD_PROFILE], path, 155)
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
        {("timing", "interval")},
    )

    assert merged[NORMAL_PROFILE]["timing"]["interval"] == 77
    assert merged[DASHBOARD_PROFILE]["timing"]["interval"] == 180
    assert merged[NORMAL_PROFILE]["widgets"]["clock"]["font_family"] == "Jost"
    assert merged[DASHBOARD_PROFILE]["widgets"]["clock"]["font_family"] == "Jost"
    assert explicit == {("timing", "interval")}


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


def test_a_save_keeps_an_entry_for_every_product(monkeypatch) -> None:
    from dataclasses import replace

    from core.product import PRODUCTS, SCREENSAVER
    from tools import default_settings_editor as editor

    player = replace(SCREENSAVER, name="Player")
    monkeypatch.setattr(editor, "PRODUCTS", (*PRODUCTS, player))
    payload = editor._profile_payload({"Player": {"ui": {"last_tab": 3}}})
    assert list(payload) == [*(product.name for product in PRODUCTS), "Player"]
    assert payload["Player"] == {"ui": {"last_tab": 3}}
