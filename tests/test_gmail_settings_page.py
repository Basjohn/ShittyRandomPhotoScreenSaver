"""The Gmail page: its account, which is no setting, and its own rows. What every page of a spec does is
``tests/test_widget_specs.py``'s."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QWidget
from shiboken6 import delete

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
        self.status_text, self._imap_email = "as it stands", "stored@example.invalid"
        self.oauth_manager, self.app_data_path = _Oauth(), "nowhere"
        self.checks, self.did = [], []

    def get_bootstrap_thread_manager(self):
        return None

    def reload_oauth_client_config(self, _manager, done):
        self.checks.append(done)

    def start_oauth_flow(self):
        self.did.append("browser")
        return True

    def sign_out(self):
        self.did.append("signed out")


class _Oauth(QObject):
    auth_failed = Signal(str)
    client_id = "invented"

    def cancel_auth_flow(self):
        pass


@pytest.fixture
def account(qt_app, monkeypatch):
    """An account's page on a tab, asked once: ``account(mode, signed_in)``."""
    tab = QWidget()

    def make(mode, signed_in):
        backend = _Backend(mode, signed_in)
        monkeypatch.setattr(gmail_account, "_get_gmail_backend", lambda: backend)
        made = GmailAccount(tab)
        made._refresh()
        return made, backend
    yield make
    delete(tab)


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
def test_only_the_fields_of_the_way_it_signs_in_stand_there(account, mode, signed_in, shown) -> None:
    account, _backend = account(mode, signed_in)
    parts = {"imap": account._imap_panel, "oauth": account._oauth_panel, "authorize": account.authorize, "sign out": account.sign_out}
    assert tuple(name for name, part in parts.items() if not part.isHidden()) == shown
    assert account.isEnabled() and account.status.text() == "as it stands"
    assert (account.backends.currentIndex() == 0) is (mode == GmailBackendMode.IMAP)
    assert account.email.text() == "stored@example.invalid"


def test_the_app_password_is_never_shown_as_typed(account) -> None:
    account, _backend = account(GmailBackendMode.IMAP, False)
    account.password.setText("not a real one")
    shown = account.password.displayText()
    assert len(shown) == len("not a real one") and not set(shown) & set("not a real one")


@pytest.mark.parametrize("yes", [True, False])
def test_sign_out_asks_first(account, monkeypatch, yes) -> None:
    account, backend = account(GmailBackendMode.IMAP, True)
    monkeypatch.setattr(gmail_account.StyledPopup, "question", staticmethod(lambda *_said: yes))
    account.sign_out.click()
    assert backend.did == (["signed out"] if yes else [])


def test_a_second_click_on_authorize_starts_nothing(account) -> None:
    account, backend = account(GmailBackendMode.OAUTH, False)
    account.authorize.click()
    account.authorize.click()
    assert len(backend.checks) == 1
    backend.checks[0](False)
    account.authorize.click()
    assert len(backend.checks) == 2                             # after a refusal it can be tried again


def test_a_sign_in_never_reaches_a_page_that_is_gone_and_the_page_after_it_hears_how_it_ended(account, monkeypatch) -> None:
    monkeypatch.setattr("core.windows.secure_url_launcher.on_secure_desktop", lambda: False)
    said = []
    monkeypatch.setattr(gmail_account.StyledPopup, "show_warning", staticmethod(lambda owner, *_words: said.append(owner)))
    gone, backend = account(GmailBackendMode.OAUTH, False)
    gone.authorize.click()
    delete(gone)
    backend.checks[0](True)
    assert backend.did == []
    after = GmailAccount(QWidget())
    after._refresh()
    backend.is_authenticated, backend.status_text = True, "signed in"
    backend.auth_state_changed.emit()
    assert after.status.text() == "signed in"
    backend.oauth_manager.auth_failed.emit("refused")
    assert said == [after]


def test_a_page_that_dies_under_a_question_is_not_touched_again(account, monkeypatch, caplog) -> None:
    page, backend = account(GmailBackendMode.OAUTH, True)
    monkeypatch.setattr(gmail_account.StyledPopup, "question", staticmethod(lambda owner, *_said: delete(owner) or True))
    page._sign_out()
    assert backend.did == ["signed out"] and "Sign-out failed" not in caplog.text    # yes was the answer
    page, backend = account(GmailBackendMode.OAUTH, True)
    backend.sign_out = lambda: 1 / 0                            # it fails, and nobody is there to be told
    page._sign_out()
    page, backend = account(GmailBackendMode.OAUTH, False)
    backend.oauth_manager.client_id = ""
    monkeypatch.setattr(gmail_account.StyledPopup, "exec", lambda popup: (setattr(popup, "_result_value", "retry"), delete(page)))
    page._authorize()
    backend.checks[0](True)
    assert len(backend.checks) == 1


def test_without_a_backend_the_box_says_whose_fields_stand_there(qt_app, monkeypatch) -> None:
    monkeypatch.setattr(gmail_account, "_get_gmail_backend", lambda: None)
    tab = QWidget()
    account = GmailAccount(tab)
    for index in (1, 0):
        account.backends.setCurrentIndex(index)
        account._refresh()
        assert (account._imap_panel.isHidden(), account._oauth_panel.isHidden()) == (index == 1, index == 0)
    assert not account.isEnabled()


def test_a_click_on_a_card_without_an_account_leads_to_the_button_that_signs_in(tab) -> None:
    from ui.settings_launch_targets import resolve_settings_launch_target

    target = resolve_settings_launch_target("gmail_authorization")
    assert getattr(tab.tab, target.focus_attr) is tab.page.widget.findChild(GmailAccount).authorize


def test_the_date_style_is_greyed_without_the_time(tab) -> None:
    timed, style = (tab.page.field(key).widget for key in ("show_timestamp", "date_display_mode"))
    for on in (False, True):
        timed.setChecked(on)
        assert style.isEnabledTo(tab.page.widget) is on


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


def test_a_sound_chosen_with_browse_is_checked_at_once(tab, monkeypatch) -> None:
    checked, said = [], []
    monkeypatch.setattr("core.audio.app_sounds.app_sounds", lambda: SimpleNamespace(
        check=lambda path, why: (checked.append(path), why("no sound"))))
    monkeypatch.setattr(gmail_rows.StyledPopup, "show_warning", staticmethod(lambda _owner, _title, words: said.append(words)))
    monkeypatch.setattr(gmail_rows.QFileDialog, "getOpenFileName", staticmethod(lambda *_asked: ("new.ogg", "")))
    next(button for button in tab.page.widget.findChildren(QPushButton) if button.text() == "Browse...").click()
    assert tab.page.field("sound_file_path").said() == "new.ogg" and checked == ["new.ogg"] and said == ["no sound"]


def test_the_runtime_is_told_everything_the_user_set() -> None:
    told = {"refresh_minutes": 17, "filter_label": "SOMETHING", "sound_file_path": "some.ogg", "sound_volume_percent": 37,
            "account_slot": 3, "play_sound_on_new_mail": not DEFAULT_SETTINGS["widgets"]["gmail"]["play_sound_on_new_mail"]}
    runtime = GmailRuntimeConfig.from_mapping(told)
    assert {key: getattr(runtime, key) for key in told} == told


@pytest.mark.parametrize("key, typed, read", [
    ("account_slot", "12", 12), ("account_slot", 99, 99), ("date_display_mode", "WORDS", "words"),
    ("date_display_mode", " Relative ", "relative")])
def test_a_value_typed_by_hand_that_can_be_understood_is(tab, key, typed, read) -> None:
    assert GMAIL.value({"gmail": {key: typed}}, key) == read
    tab.store.set(f"widgets.gmail.{key}", typed)
    tab.tab.load_from_settings()
    tab.tab.flush_pending_changes()
    assert tab.page.changed == {} and tab.store.get(f"widgets.gmail.{key}") == typed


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
