"""AC-19: Reset to Defaults and Import make the active theme follow the store in the same session, drawing it once.

What is stored (``appearance``) and the process-local active theme are two owners; the dialog's reset/import reload edge
re-derives the second from the first. Drives the real SettingsDialog (never shown, ``StyledPopup.exec`` patched) on a
test-owned profile. Every expected theme is resolved from what is stored at the time, never a pinned theme id; the
themes the test switches to are picked from the shipped catalogue by property.
"""
from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from core.animation import AnimationManager
from core.settings.settings_manager import SettingsManager

pytestmark = pytest.mark.qt


@pytest.fixture
def manager(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.styled_popup import StyledPopup
    from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme

    # No popup may block: a dismissed popup answers nothing.
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: setattr(popup, "_result_value", None))
    before = (get_active_settings_theme(), get_active_widget_theme())
    manager = SettingsManager(application="theme_rederive", storage_base_dir=tmp_path)
    manager.set("sources.folders", [str(tmp_path)])
    yield manager
    assert manager.flush(timeout=5.0)
    set_active_widget_theme(before[1])
    set_active_settings_theme(before[0])


def _dialog(manager):
    from ui.settings_dialog import SettingsDialog
    dialog = SettingsDialog(manager, AnimationManager())
    QCoreApplication.processEvents()
    return dialog


def _destroy(dialog):
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


def _entries():
    from ui.appearance_catalog import get_current_appearance_catalog
    return get_current_appearance_catalog().entries


def _another():
    """A theme that draws both scopes differently from the active one."""
    from ui.appearance_active import get_active_appearance
    active = get_active_appearance()
    return next(entry.theme for entry in _entries() if entry.theme.settings != active.settings
                and entry.theme.widgets != active.widgets and not entry.is_builtin)


@pytest.fixture
def drawings():
    from ui.settings_theme_runtime import subscribe_settings_theme
    from ui.widget_theme_active import subscribe_widget_theme
    heard = []
    off = [subscribe_settings_theme(lambda theme: heard.append("window")),
           subscribe_widget_theme(lambda theme: heard.append("widgets"))]
    yield heard
    for unsubscribe in off:
        unsubscribe()


def test_reset_to_defaults_re_derives_the_active_theme_and_the_themes_tab(manager, drawings):
    from ui.appearance_active import get_active_appearance
    from ui.appearance_selection import resolve_stored_appearance, select_appearance
    dialog = _dialog(manager)
    try:
        themes_tab = dialog._get_tab_instance("themes")
        chosen = select_appearance(manager, _another().theme_id).theme
        assert themes_tab.theme_list.currentItem() is not None
        drawings.clear()

        dialog._on_reset_to_defaults_clicked()

        expected = resolve_stored_appearance(manager)
        assert expected.theme is not chosen, "the reset must store a different theme for this test to mean anything"
        assert get_active_appearance() is expected.theme and drawings == ["window", "widgets"]
        assert themes_tab.theme_list.currentItem().data(0x0100) == expected.selected_id
    finally:
        _destroy(dialog)


def _import_theme_only(dialog, path, monkeypatch):
    """The user's own steps: Import Settings, only "Theme" ticked."""
    import ui.settings_import as importing
    from ui.styled_popup import StyledPopup

    def choose_only_theme(popup):
        chooser = getattr(popup, "_content", None)
        if chooser is not None and hasattr(chooser, "boxes"):
            chooser.all.setChecked(False)
            chooser.boxes["theme"].setChecked(True)
            popup._result_value = "import"
        else:
            popup._result_value = None
    shown = []
    monkeypatch.setattr(StyledPopup, "exec", choose_only_theme)
    monkeypatch.setattr(StyledPopup, "show_success", staticmethod(lambda *a, **k: shown.append(a)))
    monkeypatch.setattr(importing, "choose_snapshot_file", lambda parent: str(path))
    dialog._on_import_settings_clicked()
    return shown


def test_a_snapshot_of_an_older_version_with_two_themes_applies_both_now(manager, tmp_path, monkeypatch, drawings):
    """The pair becomes one theme of the user's own: it is drawn at once, listed and selected."""
    from ui.appearance_active import get_active_appearance
    from ui.appearance_older_themes import OlderThemes
    from ui.appearance_projection import project_appearance
    from ui.settings_theme_paths import resolve_settings_themes_directory

    older = OlderThemes(resolve_settings_themes_directory())
    active_window, active_cards = project_appearance(get_active_appearance())
    window = next(theme for theme in map(older.settings_theme, older.settings_paths)
                  if not theme.theme.draws_like(active_window))
    cards = next(theme for theme in older.widgets.values() if theme.theme.linked_settings_theme_id != window.theme_id
                 and not theme.theme.draws_like(active_cards))
    dialog = _dialog(manager)
    try:
        themes_tab = dialog._get_tab_instance("themes")
        path = tmp_path / "other_pc.sst"
        assert manager.export_to_sst(str(path))
        payload = json.loads(path.read_text(encoding="utf-8"))
        snapshot = payload["snapshot"]
        snapshot.pop("appearance")
        snapshot.setdefault("ui", {})["settings_theme_selection"] = window.theme_id
        snapshot["widget_theme"] = {"selected_id": cards.theme_id, "keep_synced": False, "custom": None}
        path.write_text(json.dumps(payload), encoding="utf-8")
        drawings.clear()

        _import_theme_only(dialog, path, monkeypatch)

        drawn = project_appearance(get_active_appearance())
        assert drawn[0].draws_like(window.theme) and drawn[1].draws_like(cards.theme)
        assert drawings == ["window", "widgets"]
        current = themes_tab.theme_list.currentItem()
        assert current.data(0x0100) == get_active_appearance().theme_id == manager.get("appearance.selected_id")
        assert current.text() == get_active_appearance().name
    finally:
        _destroy(dialog)


def test_an_import_says_when_the_theme_could_not_come_with_it(manager, tmp_path, monkeypatch, drawings):
    from ui.appearance_active import get_active_appearance
    dialog = _dialog(manager)
    try:
        path = tmp_path / "other_pc.sst"
        assert manager.export_to_sst(str(path))
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["snapshot"]["appearance"]["selected_id"] = "user:0123456789abcdef"
        path.write_text(json.dumps(payload), encoding="utf-8")
        before, stored = get_active_appearance(), manager.get("appearance.selected_id")
        drawings.clear()
        shown = _import_theme_only(dialog, path, monkeypatch)
        assert get_active_appearance() is before and manager.get("appearance.selected_id") == stored
        assert drawings == [] and any("current theme was kept" in str(text) for call in shown for text in call)
    finally:
        _destroy(dialog)
