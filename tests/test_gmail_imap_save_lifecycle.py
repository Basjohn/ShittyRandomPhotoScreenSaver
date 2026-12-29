"""IMAP Save lifecycle through the real Settings handler: one outcome, Save re-enabled, truthful status."""
import sys
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QVBoxLayout, QWidget
from shiboken6 import delete as delete_widget

import core.gmail.gmail_backend as backend_module
from ui.tabs import gmail_account
from core.gmail import imap_credentials as storage

_REFRESH = gmail_account.GmailAccount._refresh


class _Manager:
    """Holds the worker job so a test decides when it runs and what happens first."""

    def __init__(self):
        self.job = None

    def submit_io_task(self, fn, *, task_id=None, callback=None, **kwargs):
        self.job = (fn, callback)

    def run_worker(self):
        fn, callback = self.job
        try:
            result = SimpleNamespace(success=True, result=fn())
        except Exception as exc:  # the worker raised: the task result is a failure
            result = SimpleNamespace(success=False, result=None, error=str(exc))
        self.job = (None, callback)
        return result

    def deliver(self, result):
        self.job[1](result)


@pytest.fixture
def lifecycle(qapp, monkeypatch, tmp_path):
    if sys.platform.startswith("linux"):  # a test key, never the developer's own keyring (that has its own gate)
        from core import secret_service_key
        monkeypatch.setattr(secret_service_key, "user_key", lambda **kwargs: b"k" * 32)
    backend = backend_module.GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    backend._initialized = True
    backend._mode = backend_module.GmailBackendMode.IMAP
    backend._imap_email, backend._imap_password = "prior@example.test", "prior password"
    backend.test_imap_credentials = lambda email, password: True
    manager = _Manager()
    popups = []
    monkeypatch.setattr(gmail_account, "_get_gmail_backend", lambda: backend)
    monkeypatch.setattr(gmail_account.ThreadManager, "require_app_shared", staticmethod(lambda: manager))
    monkeypatch.setattr(gmail_account.GmailAccount, "_refresh", lambda account: None)
    monkeypatch.setattr(gmail_account.GmailAccount, "refresh_soon", lambda account: None)
    for name in ("show_success", "show_warning"):
        monkeypatch.setattr(gmail_account.StyledPopup, name, staticmethod(lambda *a, _n=name, **k: popups.append(_n)))

    tab = QWidget()
    around = QVBoxLayout(tab)

    def make_account():
        account = gmail_account.GmailAccount(tab)
        around.addWidget(account)
        account.setEnabled(True)
        account.email.setText("new@example.test")
        account.password.setText("new password")
        return account

    yield SimpleNamespace(backend=backend, manager=manager, popups=popups, make_account=make_account, tab=tab, path=backend._imap_creds_path)
    backend.deleteLater()


def test_save_publishes_and_reenables(lifecycle):
    account = lifecycle.make_account()
    account.save.click()
    assert not account.save.isEnabled() and account.status.text() == "Testing connection..."
    lifecycle.manager.deliver(lifecycle.manager.run_worker())
    assert account.save.isEnabled()
    assert lifecycle.backend._imap_email == "new@example.test"
    assert storage.load_imap_credentials(lifecycle.path) == ("new@example.test", "new password")
    assert lifecycle.popups == ["show_success"]


def test_a_storage_failure_says_gmail_accepted_the_password_not_that_login_failed(lifecycle, monkeypatch):
    def fail(*args, **kwargs): raise RuntimeError("Secret Service credential key unavailable")
    monkeypatch.setattr(storage, "encrypt_user_data", fail)
    account = lifecycle.make_account()
    account.save.click()
    lifecycle.manager.deliver(lifecycle.manager.run_worker())
    assert account.save.isEnabled()
    assert account.status.text().startswith("Gmail accepted the App Password")
    assert lifecycle.popups == ["show_warning"]
    assert (lifecycle.backend._imap_email, lifecycle.backend._imap_password) == ("prior@example.test", "prior password")
    assert not lifecycle.path.exists()
    # Control: Gmail refusing the password still reads as a login failure.
    lifecycle.backend.test_imap_credentials = lambda email, password: False
    account.save.click()
    lifecycle.manager.deliver(lifecycle.manager.run_worker())
    assert account.status.text() == "IMAP login failed"


def test_tab_destroyed_after_the_file_was_written_still_publishes(lifecycle):
    account = lifecycle.make_account()
    account.save.click()
    result = lifecycle.manager.run_worker()          # the worker committed the new file
    assert lifecycle.path.exists()
    delete_widget(lifecycle.tab)                     # the tab dies before the GUI callback
    lifecycle.manager.deliver(result)
    # Disk and memory agree: the new credential is the saved one.
    assert (lifecycle.backend._imap_email, lifecycle.backend._imap_password) == ("new@example.test", "new password")
    assert lifecycle.popups == []                    # no widget was touched


def test_tab_destroyed_before_the_commit_saves_nothing(lifecycle):
    account = lifecycle.make_account()
    account.save.click()
    delete_widget(lifecycle.tab)                     # destroyed -> request cancelled
    result = lifecycle.manager.run_worker()
    assert not result.success and not lifecycle.path.exists()
    lifecycle.manager.deliver(result)
    assert lifecycle.backend._imap_email == "prior@example.test"


def test_the_page_going_alone_as_gmail_is_switched_off_on_setup_lets_the_save_finish(lifecycle, caplog):
    account = lifecycle.make_account()
    account.save.click()
    delete_widget(account)
    lifecycle.manager.deliver(lifecycle.manager.run_worker())
    assert storage.load_imap_credentials(lifecycle.path) == ("new@example.test", "new password")
    assert lifecycle.backend._imap_email == "new@example.test" and lifecycle.popups == []
    assert not [record for record in caplog.records if record.exc_info]   # a dead widget touched would stand here


def test_a_page_that_dies_under_the_word_of_success_is_not_asked_again(lifecycle, monkeypatch, caplog):
    monkeypatch.setattr(gmail_account.GmailAccount, "_refresh", _REFRESH)
    monkeypatch.setattr(gmail_account.StyledPopup, "show_success", staticmethod(lambda page, *_words: delete_widget(page)))
    lifecycle.make_account().save.click()
    lifecycle.manager.deliver(lifecycle.manager.run_worker())
    assert lifecycle.backend._imap_email == "new@example.test"
    assert not [record for record in caplog.records if record.exc_info]


def test_sign_out_during_a_save_before_the_commit_reenables_save_truthfully(lifecycle):
    account = lifecycle.make_account()
    account.save.click()
    lifecycle.backend.sign_out()                     # cancels the pending request; no file yet
    result = lifecycle.manager.run_worker()
    lifecycle.manager.deliver(result)
    assert not lifecycle.path.exists() and lifecycle.backend._imap_email is None
    assert account.save.isEnabled()
    assert "cancelled" in account.status.text()
    assert lifecycle.popups == []


def test_sign_out_after_the_commit_revokes_the_save_and_reenables_save(lifecycle):
    account = lifecycle.make_account()
    account.save.click()
    result = lifecycle.manager.run_worker()
    lifecycle.backend.sign_out()                     # removes the committed file
    lifecycle.manager.deliver(result)
    assert not lifecycle.path.exists() and lifecycle.backend._imap_email is None
    assert account.save.isEnabled()
    assert "cancelled" in account.status.text()


def test_superseded_save_does_not_touch_the_newer_requests_button(lifecycle):
    account = lifecycle.make_account()
    account.save.click()
    first = lifecycle.manager.run_worker()           # first committed
    first_callback = lifecycle.manager.job[1]
    account._save()                                  # a second one supersedes it
    first_callback(first)
    # First was committed, so it is published; the second still owns the button.
    assert lifecycle.backend._imap_email == "new@example.test"
    assert not account.save.isEnabled()
    assert account.status.text() == "Testing connection..."


def test_onboarding_worker_settles_a_committed_save_after_the_page_retired(qapp):
    import threading
    from ui.onboarding.setup_page import SetupPage
    class Page:
        pass
    page = Page()
    page._retired, page._manager = threading.Event(), _Manager()
    page._retired.set()                             # the page was retired mid-save
    settled, finished = [], []
    SetupPage._worker(page, lambda: "worker result", finished.append, settled.append)
    page._manager.deliver(SimpleNamespace(success=True, result="worker result"))
    assert [r.result for r in settled] == ["worker result"] and finished == []
