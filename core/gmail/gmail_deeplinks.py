"""Where in Gmail's web page a mail, or the inbox, is."""
from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import quote

if TYPE_CHECKING:
    from core.gmail.gmail_client import EmailMetadata


def _account(account_slot: object) -> str:
    """The account's part of the address: the browser numbers the accounts signed in to Gmail from 0."""
    slot = str(account_slot or "0").strip()
    return f"https://mail.google.com/mail/u/{slot if slot.isdigit() else '0'}"


def gmail_inbox_url(account_slot: object = "0") -> str:
    return f"{_account(account_slot)}/#inbox"


def gmail_mail_url(mail: EmailMetadata, account_slot: object = "0") -> str:
    """The conversation *mail* is in; a search for it by its Message-ID where the server named none; else the inbox."""
    thread = str(mail.gmail_thread_id or "").strip()
    if thread and mail.provider != "gmail_api":         # IMAP says the number in decimal, the page and the API in hex
        thread = f"{int(thread):x}" if thread.isdigit() else ""
    if thread:
        return f"{_account(account_slot)}/#all/{thread}"
    message_id = str(mail.rfc822_message_id or "").strip().strip("<>")
    if message_id and mail.provider != "imap":
        return f"{_account(account_slot)}/#search/{quote(f'rfc822msgid:{message_id}', safe=':')}"
    return gmail_inbox_url(account_slot)
