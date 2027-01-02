"""Gmail's sign-in on the disk of a Windows PC: sealed for this user, whole or not at all, and never in the clear. (Linux:
``tests/test_credential_protection.py``.)"""
from __future__ import annotations

import pickle
import sys

import pytest

from core.gmail import gmail_bootstrap, gmail_oauth
from core.utils import atomic_files
from core.windows import dpapi

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows seals it by DPAPI")
TOKEN = {"token": "a-made-token", "refresh_token": "another", "scopes": [], "expiry": None}


class _Credentials:
    def to_dict(self):
        return dict(TOKEN)


def _by_the_worker(path, _monkeypatch):
    gmail_bootstrap._write_encrypted_atomic(path, pickle.dumps(TOKEN))


def _by_the_manager(path, _monkeypatch):
    manager = gmail_oauth.GmailOAuthManager.__new__(gmail_oauth.GmailOAuthManager)
    manager._token_path, manager._credentials = path, None
    manager._save_credentials(_Credentials())


@pytest.fixture(params=[_by_the_worker, _by_the_manager], ids=["the worker", "the manager"])
def write(request):
    return request.param


def test_it_is_sealed_and_comes_back(write, tmp_path, monkeypatch) -> None:
    flushed: list[int] = []
    real = atomic_files.os.fsync
    monkeypatch.setattr(atomic_files.os, "fsync", lambda number: flushed.append(number) or real(number))
    path = tmp_path / "token.bin"
    write(path, monkeypatch)
    stored = path.read_bytes()
    assert dpapi.is_protected(stored) and b"a-made-token" not in stored
    assert pickle.loads(dpapi.load_encrypted(path, purpose="gmail-oauth")) == TOKEN
    assert flushed and [entry.name for entry in tmp_path.iterdir()] == ["token.bin"]


@pytest.mark.parametrize("broken", ["the seal", "the disk"])
def test_what_fails_leaves_the_old_one_whole(write, broken, tmp_path, monkeypatch) -> None:
    path = tmp_path / "token.bin"
    path.write_bytes(b"the old one")
    if broken == "the seal":
        for module in (gmail_bootstrap, gmail_oauth):
            monkeypatch.setattr(module, "encrypt_user_data", lambda payload, **_how: payload)
    else:
        def full(*_args, **_more):
            raise OSError("disk full")
        monkeypatch.setattr(atomic_files, "replace_durable", full)
    try:
        write(path, monkeypatch)
    except (OSError, RuntimeError):
        pass                                            # the worker tells its caller, the manager its log
    assert path.read_bytes() == b"the old one" and [entry.name for entry in tmp_path.iterdir()] == ["token.bin"]
