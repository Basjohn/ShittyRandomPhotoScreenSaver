"""The Gmail REST client against a stand-in service: what it asks, what it gives back, what it says of a failure."""
from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest
import requests


def test_email_metadata_frozen() -> None:
    """Verify EmailMetadata is frozen dataclass."""
    from core.gmail.gmail_client import EmailMetadata

    em = EmailMetadata(
        id="msg123",
        thread_id="thread456",
        sender="test@example.com",
        subject="Test Subject",
        date=datetime.now(),
        labels=("INBOX", "UNREAD"),
        is_unread=True,
    )

    # Verify it's frozen
    with pytest.raises(Exception):  # FrozenInstanceError
        em.id = "new_id"


def test_email_metadata_hashable() -> None:
    """Verify EmailMetadata is hashable for set operations."""
    from core.gmail.gmail_client import EmailMetadata

    em1 = EmailMetadata(
        id="msg123",
        thread_id="thread456",
        sender="test@example.com",
        subject="Test Subject",
        date=datetime.now(),
        labels=("INBOX",),
        is_unread=True,
    )

    em2 = EmailMetadata(
        id="msg456",
        thread_id="thread789",
        sender="other@example.com",
        subject="Other Subject",
        date=datetime.now(),
        labels=("INBOX",),
        is_unread=False,
    )

    # Should be hashable
    email_set = {em1, em2}
    assert len(email_set) == 2


class _Service:
    """Google's side: answers by path, or refuses every request whose path holds ``refuse``."""

    def __init__(self) -> None:
        self.asked, self.answers, self.refuse = [], {}, None

    def request(self, method, url, *, params=None, json=None, **_kwargs):
        path = url.split("/users/me/", 1)[1]
        self.asked.append((method, path, params, json))
        if self.refuse is not None and self.refuse in path:
            raise requests.exceptions.ConnectionError("refused")
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: self.answers.get(path, {}))


@pytest.fixture
def service(monkeypatch):
    import core.network.http

    service = _Service()
    monkeypatch.setattr(core.network.http, "bounded_request", service.request)
    return service


@pytest.fixture
def client():
    from core.gmail.gmail_client import GmailClient

    return GmailClient(SimpleNamespace(credentials=SimpleNamespace(access_token="fake_access_token")))


def _message(sender: str, labels: list[str]) -> dict:
    return {"threadId": "t-" + sender, "labelIds": labels, "payload": {"headers": [
        {"name": "From", "value": sender}, {"name": "Subject", "value": "About " + sender},
        {"name": "Date", "value": "Mon, 28 Dec 2026 10:00:00 +0000"}]}}


def test_the_list_is_what_the_service_gave_and_one_unreadable_mail_costs_only_itself(service, client) -> None:
    service.answers = {"messages": {"messages": [{"id": "m1"}, {"id": "m2"}]},
                       "messages/m1": _message("Ada", ["INBOX", "UNREAD"]), "messages/m2": _message("Lee", ["INBOX"])}
    mails = client.list_messages(label_ids=["INBOX"], query="is:unread", max_results=7)
    assert service.asked[0] == ("GET", "messages", {"maxResults": 7, "labelIds": "INBOX", "q": "is:unread"}, None)
    assert [(mail.id, mail.thread_id, mail.sender, mail.subject, mail.is_unread) for mail in mails] == [
        ("m1", "t-Ada", "Ada", "About Ada", True), ("m2", "t-Lee", "Lee", "About Lee", False)]
    service.refuse = "messages/m1"
    assert [mail.id for mail in client.list_messages()] == ["m2"]


def test_a_list_the_service_refuses_is_a_failure_and_never_an_empty_inbox(service, client) -> None:
    service.refuse = "messages"
    with pytest.raises(requests.exceptions.RequestException):
        client.list_messages()


@pytest.mark.parametrize("action, path, change", (
    ("mark_as_read", "modify", {"removeLabelIds": ["UNREAD"]}),
    ("mark_as_unread", "modify", {"addLabelIds": ["UNREAD"]}),
    ("archive_message", "modify", {"removeLabelIds": ["INBOX"]}),
    ("spam_message", "modify", {"addLabelIds": ["SPAM"]}),
    ("trash_message", "trash", None),
))
def test_an_action_asks_for_its_own_change_and_says_whether_it_was_done(service, client, action, path, change) -> None:
    assert getattr(client, action)("m1") is True
    assert service.asked == [("POST", f"messages/m1/{path}", None, change)]
    service.refuse = "m1"
    assert getattr(client, action)("m1") is False
