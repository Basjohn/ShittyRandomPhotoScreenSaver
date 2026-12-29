"""What Steam's Settings page has for itself (``ui/tabs/steam_rows.py``, ``STEAM`` in ``core/settings/widget_settings.py``);
what every page has is ``test_widget_specs``'s, the account ``test_steam_account``'s."""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QModelIndex, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLineEdit, QWidget
from shiboken6 import Shiboken

import core.steam.abandonment_cache as library
import core.steam.achievement_pulse_cache as recent
import core.steam.credentials as credentials
from core.settings.default_contract import require_canonical_default
from core.settings.widget_settings import STEAM, WIDGET_SETTINGS
from core.threading.manager import ThreadManager
from tests._invisible_windows import keep_off_screen
from ui.tabs.widgets_tab import WidgetsTab

pytestmark = pytest.mark.qt
OWNED = ((10, "Alpha Game"), (20, "Beta Game: Remastered"))


@pytest.fixture
def cache(monkeypatch):
    """An account whose cards have cached names; the workers' tasks end at once."""
    account = SimpleNamespace(saved=SimpleNamespace(profile_cache_key="profile_x"), owned=OWNED, wiped=0)
    monkeypatch.setattr(credentials, "read_credential_metadata", lambda **_k: account.saved)
    monkeypatch.setattr(credentials, "load_credentials", lambda **_k: "credential")
    monkeypatch.setattr(credentials, "clear_account_private_state",
                        lambda **_k: setattr(account, "wiped", account.wiped + 1))
    monkeypatch.setattr(recent, "load_recent_game_titles_from_cache", lambda **_k: ("Third Game", "Second Game"))
    monkeypatch.setattr(library, "load_owned_game_choices_from_cache", lambda **_k: account.owned)

    def submit(work, *, task_id="", callback=None, **_k):
        try:
            callback(SimpleNamespace(success=True, result=work()))
        except Exception:
            callback(SimpleNamespace(success=False, result=None))
    monkeypatch.setattr(ThreadManager, "require_app_shared", classmethod(lambda _cls: SimpleNamespace(submit_io_task=submit)))
    monkeypatch.setattr(ThreadManager, "run_on_ui_thread", staticmethod(lambda callback: callback()))
    return account


@pytest.fixture
def tab(qt_app, settings_manager, cache):
    settings_manager.set("widgets.steam.enabled", True)
    made = WidgetsTab(settings_manager, lazy_sections=True, initial_view_state={"subtab_id": "steam"})
    yield made
    made.deleteLater()


def _told(settings) -> list:
    told: list = []
    settings.settings_changed.connect(lambda key, value: told.append((key, value)))
    return told


def test_opening_settings_elsewhere_loads_nothing_of_steams_page(qt_app, settings_manager):
    kept = {name: sys.modules.pop(name) for name in ("ui.tabs.steam_account", "ui.tabs.steam_rows") if name in sys.modules}
    tab = WidgetsTab(settings_manager, lazy_sections=True, initial_view_state={"subtab_id": "clock"})
    try:
        assert not hasattr(tab, STEAM.page_attr) and not {"ui.tabs.steam_account", "ui.tabs.steam_rows"} & set(sys.modules)
    finally:
        sys.modules.update(kept)
        tab.deleteLater()


def test_the_last_games_stand_behind_the_choices_and_nothing_is_stored_for_it(tab, settings_manager):
    box, told = tab.achievement_pulse_selection_mode, _told(settings_manager)
    before = box.currentData()
    assert "(Third Game)" in box.itemText(0) and "(Second Game)" in box.itemText(1) and "(" not in box.itemText(2)
    tab._steam_games.read()
    tab.flush_pending_changes()
    assert box.currentData() == before and told == []


def test_the_pinned_game_is_found_by_any_part_of_its_title(tab, settings_manager):
    box = tab.abandonment_issues_pinned_appid
    tab.abandonment_issues_page.field("selection_mode").show("pinned_game")
    keep_off_screen(tab)
    tab.show()
    box.lineEdit().selectAll()
    QTest.keyClicks(box.lineEdit(), "remast")
    completer = box.completer()
    assert completer.completionCount() == 1
    completer.activated[QModelIndex].emit(completer.currentIndex())          # chosen in the list under the line
    tab.flush_pending_changes()
    assert settings_manager.get("widgets.abandonment_issues.pinned_appid") == 20


def test_the_list_of_games_goes_with_the_account_and_the_pinned_one_stays(tab, settings_manager, cache):
    box = tab.abandonment_issues_pinned_appid
    settings_manager.set("widgets.abandonment_issues.pinned_appid", 20)
    tab.load_from_settings()
    assert box.currentText() == OWNED[1][1]
    told = _told(settings_manager)
    cache.saved = None
    tab._steam_account.changed.tell()                       # what Disconnect does when it is through
    assert [box.itemData(row) for row in range(box.count())] == [None, 20] and OWNED[1][1] not in box.currentText()
    assert "(" not in tab.achievement_pulse_selection_mode.itemText(0)
    tab.flush_pending_changes()
    assert told == []


def test_the_games_never_to_show_are_stored_once_the_writing_ends_and_only_if_they_changed(tab, settings_manager):
    line, told = tab.abandonment_issues_never_show_appids, _told(settings_manager)
    for written, stored in (("440, 570; 440 x", [[440, 570]]), ("440  570", []), ("", [[]])):
        line.setText(written)
        tab.flush_pending_changes()
        assert told == []
        line.editingFinished.emit()
        assert bool(tab.abandonment_issues_page.changed) is bool(stored)
        tab.flush_pending_changes()
        assert [value for _key, value in told] == stored
        told.clear()
    line.setText("570;440")
    line.editingFinished.emit()
    assert line.text() == "570, 440"


@pytest.mark.parametrize("key, stored, read", [
    ("steam.enabled", "false", False),
    ("steam.privacy_mode", " strict ", "Strict"),
    ("steam.refresh_minutes", "19.6", 20),
    ("steam.refresh_minutes", "soon", None),
    ("steam_progress.artwork_shape", " SQUARE", "square"),
    ("achievement_pulse.custom_appid", "440", 440),
    ("achievement_pulse.custom_appid", [440, 570], None),
    ("achievement_pulse.custom_appid", [float("inf")], None),
    ("achievement_pulse.progress_ring_surface_material", "Flat", "normal"),
    ("achievement_pulse.capsule_fill_color", "red", None),
    ("abandonment_issues.artwork_shape", "square", "portrait"),
    ("abandonment_issues.artwork_shape", "round", None),
    ("abandonment_issues.pinned_appid", "990011", 990011),
    ("abandonment_issues.never_show_appids", "570, 440", [570, 440]),
    ("friend_pulse.view_mode", "ROWS", "rows"),
])
def test_what_was_typed_by_hand_is_read_and_shown(tab, settings_manager, key, stored, read):
    """None: the default, which for a game is none."""
    widget_id, _, name = key.partition(".")
    section = {**settings_manager.get(f"widgets.{widget_id}"), name: stored}
    read = read if read is not None else require_canonical_default(f"widgets.{key}")
    assert WIDGET_SETTINGS[widget_id].read({widget_id: section})[name] == read
    settings_manager.set(f"widgets.{widget_id}", section)
    tab.load_from_settings()
    page = getattr(tab, WIDGET_SETTINGS[widget_id].page_attr)
    assert page.field(name).said() == read and page.changed == {}


def test_abandonments_portrait_was_called_square_once_whatever_the_default_is():
    shape = next(control for control in WIDGET_SETTINGS["abandonment_issues"].page_controls if control.key == "artwork_shape")
    assert shape.admit(" Square ", "wide") == "portrait"


@pytest.mark.parametrize("shelf, pulse, free", [(False, False, True), (True, True, True), (True, False, False)])
def test_the_capsules_colour_is_free_while_anything_is_filled_with_it(tab, shelf, pulse, free):
    page = tab.achievement_pulse_page
    page.field("shelf_style").show(shelf)
    page.field("progress_pulse").show(pulse)
    assert page.field("capsule_fill_color").widget.isEnabled() is free
    assert page.field("double_capsules").widget.isEnabled() is not shelf


@pytest.mark.parametrize("load", (False, True))
def test_a_cards_rows_stay_while_it_is_off_and_go_with_steam(tab, settings_manager, load):
    def switch(widget_id: str, on: bool) -> None:
        settings_manager.set(f"widgets.{widget_id}.enabled", on)
        tab.load_from_settings() if load else tab.steam_page.field("enabled").show(on) if widget_id == "steam" else \
            getattr(tab, f"{widget_id}_enabled").setChecked(on)

    for card in STEAM.sections[1:]:
        switch("steam", True)
        switch(card.widget_id, False)
        fold = getattr(tab, f"{card.widget_id}_enabled").parentWidget()
        assert all(heading.isVisibleTo(fold) for heading, _body, _names in getattr(tab, card.page_attr)._kept)
        assert not tab.steam_page._rows.isHidden()
        switch("steam", False)
        assert tab.steam_page._rows.isHidden()


def test_the_line_under_a_place_follows_steams_switch_and_friend_pulses_view(tab, settings_manager):
    for card, on in (("friend_pulse", True), ("steam_progress", True), ("achievement_pulse", False), ("abandonment_issues", False)):
        settings_manager.set(f"widgets.{card}", {**settings_manager.get(f"widgets.{card}"), "enabled": on, "position": "Top Left",
                                                 "monitor": "ALL"})
    tab.load_from_settings()
    line = getattr(tab, "friend_pulse_stack_status")
    assert "Games You Follow" in line.text()
    tab.steam_enabled.setChecked(False)
    assert "Games You Follow" not in line.text()
    tab.steam_enabled.setChecked(True)
    assert "Games You Follow" in line.text()
    asked = []
    tab._update_stack_status = lambda: asked.append(True)
    tab.friend_pulse_page.field("view_mode").show("rows")
    tab.friend_pulse_page.field("view_mode").show("grid")
    assert asked


def test_a_refresh_outlives_the_page_and_leaves_nothing_of_an_account_that_went_meanwhile(tab, cache, monkeypatch):
    waiting = []

    def submit(work, *, task_id="", callback=None, **_k):
        waiting.append((work, callback))
    asked = {}

    def refresh(**said):
        asked.update(said)
        return SimpleNamespace(snapshot=SimpleNamespace(owned_result=SimpleNamespace(ok=True)))
    monkeypatch.setattr(library, "refresh_abandonment_cache", refresh)
    monkeypatch.setattr(ThreadManager, "require_app_shared", classmethod(lambda _cls: SimpleNamespace(submit_io_task=submit)))
    games = tab._steam_games

    def end() -> None:
        work, callback = waiting.pop(0)
        callback(SimpleNamespace(success=True, result=work()))
    page = tab.abandonment_issues_page
    page.field("minimum_inactivity_weeks").show(3)
    button = next(button for button in page._tab.findChildren(QWidget) if getattr(button, "text", str)() == "Refresh Steam Library")
    button.click()
    assert games.busy and not button.isEnabled()
    tab._retire_widget_section("steam")
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not Shiboken.isValid(button)
    cache.owned = ((30, "Gamma"),)
    end()
    end()                                                   # the names are read anew
    assert asked["selection"].minimum_inactivity_days == 21 and games.look == "success" and games.owned == cache.owned
    assert cache.wiped == 0
    tab._build_lazy_subtab_content(tab._widget_section_index("steam"))
    assert tab.abandonment_issues_pinned_appid.findText("Gamma") > 0
    end()                                                   # a page that is filled asks for the names again, once
    assert waiting == []

    games.refresh(asked["selection"], 5)
    cache.saved = None
    end()
    assert cache.wiped == 1 and games.look != "success" and not games.busy


def test_the_key_is_pasted_in_plain_sight_after_steams_page_was_opened(tab, monkeypatch):
    import ui.tabs.steam_account as steam

    opened, seen = [], {}
    monkeypatch.setattr(steam, "StyledPopup", lambda *_a, **_k: SimpleNamespace(exec=lambda: 0, result_value="open"))
    monkeypatch.setattr(steam, "open_url", lambda url, **_k: opened.append(url) or True)

    def look() -> None:
        dialog = tab.findChild(QDialog, "steamApiKeyDialog")
        field = dialog.findChild(QLineEdit, "steamApiKeyInput")
        seen.update(echo=field.echoMode(), text=field.text(), frameless=bool(dialog.windowFlags() & Qt.WindowType.FramelessWindowHint),
                    body=dialog.findChild(QWidget, "popupContainer"), keyboard=dialog._keyboard_focus)
        dialog.reject()
    QTimer.singleShot(0, look)
    tab._steam_account.connect_key()
    assert opened == [steam.API_KEY_URL] and seen["echo"] == QLineEdit.EchoMode.Normal and seen["text"] == ""
    assert seen["frameless"] and seen["body"] is not None and seen["keyboard"] is not None      # a popup like every other


def test_opening_the_page_reads_what_is_stored_and_decrypts_nothing(qt_app, settings_manager, monkeypatch, cache):
    import ui.tabs.steam_account as steam

    asked = []
    monkeypatch.setattr(steam, "get_storage_status", lambda **said: asked.append(said["profile"]) or
                        credentials.SteamCredentialStorageStatus(True, True, "Saved."))
    monkeypatch.setattr(credentials, "load_credentials", lambda **_k: pytest.fail("decrypted"))
    settings_manager.set("widgets.steam.enabled", True)
    tab = WidgetsTab(settings_manager, lazy_sections=True, initial_view_state={"subtab_id": "steam"})
    try:
        tab.load_from_settings()
        assert set(asked) == {settings_manager.get_storage_root()} and tab._steam_account.said.key_ready
    finally:
        tab.deleteLater()


def test_a_key_that_cannot_be_tested_stays_in_its_dialog_with_the_reason(tab):
    from ui.tabs.steam_account import KeyDialog

    account = tab._steam_account
    dialog = KeyDialog(tab, account)
    try:
        dialog.key.setText("0123456789ABCDEF0123456789ABCDEF")                      # a sound key, and no Steam ID yet
        assert account._linked is None
        dialog._save_it()
        assert not account.busy and dialog.key.text() and dialog.result() == 0
        assert dialog.refusal.text() == account.said.message != "" and not dialog.refusal.isHidden()
    finally:
        dialog.deleteLater()


def test_what_names_no_game_goes_when_the_pinned_games_box_is_left(tab, settings_manager):
    box = tab.abandonment_issues_pinned_appid
    tab.abandonment_issues_page.field("selection_mode").show("pinned_game")
    keep_off_screen(tab)
    tab.show()
    chosen = box.currentText()
    box.lineEdit().selectAll()
    QTest.keyClicks(box.lineEdit(), "zzz")
    assert box.currentText() != chosen
    box.lineEdit().editingFinished.emit()
    assert box.currentText() == chosen == box.itemText(box.currentIndex())


def test_an_account_that_guided_setup_connected_stands_there_as_the_page_is_filled_again(tab, monkeypatch):
    import ui.tabs.steam_account as steam

    before = tab._steam_account.said.key_ready
    stored = credentials.SteamCredentialStorageStatus(True, not before, "Saved.")
    monkeypatch.setattr(steam, "get_storage_status", lambda **_said: stored)
    tab.load_from_settings()
    assert tab._steam_account.said.key_ready is not before


def test_the_games_of_an_account_that_guided_setup_removed_go_as_the_page_is_filled_again(tab, cache):
    box = tab.abandonment_issues_pinned_appid
    tab.load_from_settings()
    assert box.count() > 1
    cache.saved = None
    tab.load_from_settings()
    assert box.count() == 1 and tab._steam_games.recent == ()
