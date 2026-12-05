"""A legacy plain:: Google OAuth token is never unpickled, on any platform."""
import logging
import pickle

import pytest

from core.gmail import gmail_bootstrap
from core.windows import dpapi

UNPICKLED = []


def _trip():
    UNPICKLED.append("executed")


class _Tripwire:
    def __reduce__(self):
        return (_trip, ())


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_plain_oauth_token_is_refused_unread_and_left_on_disk(monkeypatch, tmp_path, caplog, platform):
    monkeypatch.setattr(dpapi, "_PLATFORM", platform)
    monkeypatch.setattr(gmail_bootstrap, "_plain_token_refusal_logged", False, raising=False)
    UNPICKLED.clear()
    path = tmp_path / "gmail_token.enc"
    blob = b"plain::" + pickle.dumps(_Tripwire())
    path.write_bytes(blob)
    with caplog.at_level(logging.WARNING):
        assert gmail_bootstrap._load_oauth_credentials(path) is None
        assert gmail_bootstrap._load_oauth_credentials(path) is None
    assert UNPICKLED == []
    assert path.read_bytes() == blob
    refusals = [r for r in caplog.records if "unprotected legacy token" in r.getMessage()]
    assert len(refusals) == 1
    assert "Tripwire" not in caplog.text and "executed" not in caplog.text


def test_plain_imap_and_steam_style_json_stay_readable_on_windows(monkeypatch, tmp_path):
    from core.gmail import imap_credentials as storage
    monkeypatch.setattr(dpapi, "_PLATFORM", "win32")
    monkeypatch.setattr(storage, "IS_LINUX", False)
    path = tmp_path / "imap.enc"
    path.write_bytes(b'plain::{"email":"fake@example.test","app_password":"fake_password"}')
    assert storage.load_imap_credentials(path) == ("fake@example.test", "fake_password")
    assert dpapi.decrypt_user_data(b'plain::{"api_key":"fake"}') == b'{"api_key":"fake"}'
