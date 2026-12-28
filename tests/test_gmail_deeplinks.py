"""Where in Gmail's web page a mail and the inbox are."""
from __future__ import annotations

from datetime import datetime

import pytest

from core.gmail.gmail_client import EmailMetadata
from core.gmail.gmail_deeplinks import gmail_inbox_url, gmail_mail_url

INBOX = "https://mail.google.com/mail/u/0/#inbox"


def _mail(**given) -> EmailMetadata:
    return EmailMetadata(**{"id": "41", "thread_id": "t", "sender": "A", "subject": "S", "date": datetime(2026, 4, 28),
                            "labels": (), "is_unread": False, "provider": "gmail", **given})


@pytest.mark.parametrize("given, address", [
    # The mail server numbers a conversation in decimal, the page in hex.
    ({"gmail_thread_id": "1372213338078123456", "rfc822_message_id": "<x@y>"}, "#all/130b14c2bc3315c0"),
    # Gmail's own API says it in hex already, also where every digit of it could be decimal.
    ({"provider": "gmail_api", "gmail_thread_id": "18c1f0a2b3d4e5f6"}, "#all/18c1f0a2b3d4e5f6"),
    ({"provider": "gmail_api", "gmail_thread_id": "1801234567890123"}, "#all/1801234567890123"),
    ({"rfc822_message_id": "<abc+def@example.com>"}, "#search/rfc822msgid:abc%2Bdef%40example.com"),
    ({"gmail_thread_id": "not a number"}, "#inbox"),
    ({"provider": "imap", "rfc822_message_id": "<abc@example.com>"}, "#inbox"),
    ({}, "#inbox"),
])
def test_a_mail_is_opened_where_it_is(given, address) -> None:
    assert gmail_mail_url(_mail(**given)) == f"https://mail.google.com/mail/u/0/{address}"
    assert gmail_mail_url(_mail(**given), "3") == f"https://mail.google.com/mail/u/3/{address}"


@pytest.mark.parametrize("slot, number", [("0", "0"), (2, "2"), (" 1 ", "1"), ("", "0"), (None, "0"), ("../x", "0")])
def test_only_a_number_chooses_the_account(slot, number) -> None:
    assert gmail_inbox_url(slot) == INBOX.replace("/0/", f"/{number}/")


@pytest.mark.parametrize("extensions, thread, provider", [(True, "1372213338078123456", "gmail"), (False, None, "imap")])
def test_a_fetched_mail_knows_its_conversation_where_the_server_names_it(extensions, thread, provider) -> None:
    from core.gmail.gmail_imap import GmailImapClient

    class Connection:
        def fetch(self, _message_id, _query):
            info = (b"1 (FLAGS (\\Seen) X-GM-MSGID 123 X-GM-THRID 1372213338078123456 X-GM-LABELS (\\Inbox))"
                    if extensions else b"1 (FLAGS ())")
            return "OK", [(info, b"From: a@example.com\r\nSubject: S\r\nDate: Tue, 28 Apr 2026 12:00:00 +0000\r\n"
                                 b"Message-ID: <abc@example.com>\r\n\r\n")]

    client = GmailImapClient("a@gmail.com", "app password")
    client._supports_gmail_extensions = extensions
    mail = client._fetch_message_metadata(Connection(), b"42")
    assert (mail.gmail_thread_id, mail.provider, mail.rfc822_message_id) == (thread, provider, "<abc@example.com>")
