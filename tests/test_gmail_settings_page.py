"""The Gmail page: its account, which is no setting, and its own rows. What every page of a spec does is
``tests/test_widget_specs.py``'s."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QLabel, QPushButton

from core.gmail.gmail_backend import GmailBackendMode
from core.settings.default_settings import DEFAULT_SETTINGS
from core.settings.widget_settings import GMAIL
from rendering.quick.widgets.gmail import GmailPresentationConfig
from ui.tabs import gmail_account, gmail_rows
from ui.tabs.gmail_account import GmailAccount
from widgets.gmail_runtime import GmailRuntimeConfig


class _Backend(QObject):
    auth_state_changed = Signal()

    def __init__(self, mode, signed_in) -> None:
        super().__init__()
        self.mode, self.is_authenticated, self.is_initialized = mode, signed_in, True
        self.status_text, self._imap_email = "as it stands", None


@pytest.fixture
def tab(qt_app, tmp_path, monkeypatch):
    from core.settings.settings_manager import SettingsManager
    from ui.tabs.widgets_tab import WidgetsTab

    asked = []
    monkeypatch.setattr(gmail_account, "_get_gmail_backend", lambda: asked.append(1))
    manager = SettingsManager(organization="SRPSSFocusedTests", application="GmailPage", storage_base_dir=tmp_path / "p")
    manager.set("widgets.family_activation.gmail", True)
    made = WidgetsTab(manager, lazy_sections=True)
    made._build_lazy_subtab_content(made._widget_section_index("gmail"))
    yield SimpleNamespace(tab=made, page=made.gmail_page, store=manager, asked=asked)
    made.deleteLater()
    assert manager.flush(timeout=5.0)


def test_no_default_could_hold_a_credential() -> None:
    assert not [key for key in DEFAULT_SETTINGS["widgets"]["gmail"] for word in ("password", "email", "token") if word in key.lower()]


def test_the_page_asks_nobody_about_the_account_while_it_is_made_and_asks_again_when_it_is_loaded(tab, monkeypatch) -> None:
    account = tab.page.widget.findChild(GmailAccount)
    assert not tab.asked and not account.isEnabled()
    soon = []
    monkeypatch.setattr(gmail_account.ThreadManager, "single_shot", lambda _ms, ask: soon.append(ask))
    account._refresh_queued = False
    tab.tab.load_from_settings()
    tab.tab.load_from_settings()
    assert len(soon) == 1 and not tab.asked                     # once for both
    soon[0]()
    assert tab.asked


def test_what_is_typed_for_the_account_is_no_setting(tab) -> None:
    account, before = tab.page.widget.findChild(GmailAccount), tab.store.get("widgets.gmail")
    account.email.setText("someone@example.invalid")
    account.password.setText("not a real one")
    tab.tab.flush_pending_changes()
    assert tab.page.changed == {} and tab.store.get("widgets.gmail") == before


@pytest.mark.parametrize("mode, signed_in, shown", [
    (GmailBackendMode.IMAP, False, ("imap",)), (GmailBackendMode.IMAP, True, ("imap", "sign out")),
    (GmailBackendMode.OAUTH, False, ("oauth", "authorize")), (GmailBackendMode.OAUTH, True, ("oauth", "sign out"))])
def test_only_the_fields_of_the_way_it_signs_in_stand_there(qt_app, monkeypatch, mode, signed_in, shown) -> None:
    backend = _Backend(mode, signed_in)
    monkeypatch.setattr(gmail_account, "_get_gmail_backend", lambda: backend)
    account = GmailAccount()
    account._refresh()
    parts = {"imap": account._imap_panel, "oauth": account._oauth_panel, "authorize": account.authorize, "sign out": account.sign_out}
    assert tuple(name for name, part in parts.items() if not part.isHidden()) == shown
    assert account.isEnabled() and account.status.text() == "as it stands"
    assert (account.backends.currentIndex() == 0) is (mode == GmailBackendMode.IMAP)


def test_without_a_backend_the_box_says_whose_fields_stand_there(qt_app, monkeypatch) -> None:
    monkeypatch.setattr(gmail_account, "_get_gmail_backend", lambda: None)
    account = GmailAccount()
    for index in (1, 0):
        account.backends.setCurrentIndex(index)
        account._refresh()
        assert (account._imap_panel.isHidden(), account._oauth_panel.isHidden()) == (index == 1, index == 0)
    assert not account.isEnabled()


def test_the_text_balance_says_both_shares_and_shows_more_than_its_slider_offers_as_its_end(tab) -> None:
    field = tab.page.field("sender_subject_ratio")
    words = next(label for label in tab.page.widget.findChildren(QLabel) if label.text().startswith("Sender "))
    tab.store.set("widgets.gmail.sender_subject_ratio", GMAIL.value({"gmail": {"sender_subject_ratio": 900}}, "sender_subject_ratio"))
    tab.tab.load_from_settings()
    top = field.widget.maximum()
    assert field.said() == top and words.text() == f"Sender {top}% / Subject {100 - top}%" and tab.page.changed == {}
    field.widget.setValue(top - 7)
    assert words.text() == f"Sender {top - 7}% / Subject {107 - top}%" and tab.page.changed == {"sender_subject_ratio": top - 7}


def test_the_word_limits_say_off_and_what_a_column_set_in_edit_does(tab) -> None:
    for key in ("max_sender_words", "max_subject_words"):
        box = tab.page.field(key).widget
        box.setValue(0)
        assert box.text() == "Off" and "resized" in box.toolTip()


def test_the_sound_is_tried_with_what_the_page_says_and_a_silent_one_says_why(tab, monkeypatch) -> None:
    tried, said = [], []
    monkeypatch.setattr("core.audio.app_sounds.app_sounds", lambda: SimpleNamespace(
        mail=lambda path, volume, why: (tried.append((path, volume)), why("no sound here"))))
    monkeypatch.setattr(gmail_rows.StyledPopup, "show_warning", staticmethod(lambda _owner, _title, words: said.append(words)))
    tab.page.field("sound_file_path").widget.setText("  some/where.ogg ")
    tab.page.field("sound_volume_percent").widget.setValue(42)
    next(button for button in tab.page.widget.findChildren(QPushButton) if button.text() == "Test").click()
    assert tried == [("some/where.ogg", 42)] and said == ["no sound here"]
    tab.tab.flush_pending_changes()
    assert tab.store.get("widgets.gmail.sound_volume_percent") == 42


@pytest.mark.parametrize("key, typed", [("date_display_mode", "someday"), ("limit", "many"), ("sound_volume_percent", "loud"),
                                        ("account_slot", "first"), ("color", "red"), ("show_sender", "perhaps")])
def test_what_is_no_value_of_its_kind_is_the_default_on_the_page_the_card_and_in_the_runtime(tab, key, typed) -> None:
    default = DEFAULT_SETTINGS["widgets"]["gmail"][key]
    tab.store.set(f"widgets.gmail.{key}", typed)
    tab.tab.load_from_settings()
    widgets = tab.store.get("widgets")
    assert tab.page.field(key).said() == default and tab.page.changed == {}
    card, runtime = GmailPresentationConfig.from_mapping(widgets["gmail"]), GmailRuntimeConfig.from_mapping(widgets["gmail"])
    owner, name = (card, {"color": "text_color"}.get(key, key)) if key not in ("sound_volume_percent", "account_slot") else (runtime, key)
    value = getattr(owner, name)
    assert (list(value) if isinstance(value, tuple) else value) == default


def test_the_names_before_width_and_the_share_of_the_text_go_at_the_load() -> None:
    from core.settings.retired_widget_leaves import drop_retired_widget_leaves

    kept, changed = drop_retired_widget_leaves({"gmail": {"min_width": 1, "sender_column_width": 2, "width": 700}})
    assert changed and kept["gmail"] == {"width": 700}


def test_styled_combos_do_not_precreate_popup_views() -> None:
    """Calling view() in combo constructors creates top-level helper frames before show."""
    for path in (
        Path("ui/widgets/styled_combo_box.py"),
        Path("ui/widgets/styled_font_combo_box.py"),
    ):
        source = path.read_text(encoding="utf-8")
        init_source = source.split("def __init__", 1)[1].split("def showPopup", 1)[0]
        assert "self._style_popup_view()" not in init_source
        assert "self.view()" not in init_source
