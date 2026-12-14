"""Gmail's cache stays fresh through an unchanged fetch (14 Dec log, Soak_Followups 7f item 1).

Gmail dates its cache by the file's modified time. An unchanged fetch skipped the write, so the time never moved: the
cache read 28 h old at every activation and each resume fetched again (11 fetches in 19 minutes, none due).
"""

from __future__ import annotations

import os
import time
from datetime import datetime
from types import SimpleNamespace

from core.gmail.gmail_client import EmailMetadata
from core.gmail.gmail_preparation import (
    load_gmail_startup_snapshot,
    touch_gmail_email_cache,
    write_gmail_email_cache,
)
from widgets.service_widget_runtime import get_automatic_startup_refresh_decision

_DAY_AND_A_BIT = 28 * 3600


def _email() -> EmailMetadata:
    return EmailMetadata(
        id="m1",
        thread_id="t1",
        sender="a@example.test",
        subject="Hello",
        date=datetime(2026, 12, 13, 18, 0),
        labels=("INBOX",),
        is_unread=True,
    )


def _aged_cache(tmp_path):
    path = tmp_path / "gmail_cache.json"
    assert write_gmail_email_cache(path, (_email(),))
    old = time.time() - _DAY_AND_A_BIT
    os.utime(path, (old, old))
    return path, old


def _decision(path):
    snapshot = load_gmail_startup_snapshot(path, max_age_hours=48)
    return get_automatic_startup_refresh_decision(cache_timestamp=snapshot.cache_timestamp)


def _owner(path, submitted):
    from widgets.gmail_runtime import GmailRuntimeConfig, _SharedGmailRuntimeOwner

    def _submit_io_task(func, *args, category=None, **kwargs):
        submitted.append(category)
        func(*args)

    runtime = _SharedGmailRuntimeOwner(
        config=GmailRuntimeConfig(cache_path=path),
        thread_manager=SimpleNamespace(submit_io_task=_submit_io_task),
        runtime_generation=5,
        backend=SimpleNamespace(is_initialized=True, is_authenticated=True, client=None),
    )
    runtime._running = True
    runtime._owner_generation = 5
    runtime._fetch_request_id = 1
    return runtime


def test_an_unchanged_fetch_leaves_the_next_activation_reading_a_fresh_cache(tmp_path):
    path, old = _aged_cache(tmp_path)
    content = path.read_bytes()
    assert _decision(path).reason == "cache_stale"
    submitted: list = []
    runtime = _owner(path, submitted)
    runtime._emails = (_email(),)
    runtime._unread_count = 1
    runtime._has_valid_data = True
    runtime._last_error = None

    runtime._commit_fetch(5, 1, (_email(),), 1)

    assert submitted == ["gmail_cache_touch"], "an unchanged fetch dispatches only the touch, on the I/O thread"
    assert path.stat().st_mtime > old + _DAY_AND_A_BIT - 60
    assert path.read_bytes() == content, "an unchanged fetch never rewrites the cache's content"
    decision = _decision(path)
    assert (decision.run, decision.reason) == (False, "cache_fresh")


def test_a_changed_fetch_still_writes_and_does_not_touch(tmp_path):
    path, old = _aged_cache(tmp_path)
    submitted: list = []
    runtime = _owner(path, submitted)
    runtime._emails = ()
    runtime._has_valid_data = False

    runtime._commit_fetch(5, 1, (_email(),), 1)

    assert submitted == ["gmail_cache_persist"]
    assert path.stat().st_mtime > old + _DAY_AND_A_BIT - 60


def test_touching_a_missing_cache_creates_nothing(tmp_path):
    path = tmp_path / "absent.json"
    touch_gmail_email_cache(path)
    assert not path.exists()


def test_a_retired_fetch_touches_nothing(tmp_path):
    path, old = _aged_cache(tmp_path)
    submitted: list = []
    runtime = _owner(path, submitted)
    runtime._emails = (_email(),)
    runtime._unread_count = 1
    runtime._has_valid_data = True
    runtime._last_error = None

    runtime._commit_fetch(4, 1, (_email(),), 1)  # a late result from a retired owner generation

    assert submitted == []
    assert abs(path.stat().st_mtime - old) < 2


def test_the_activation_rule_counts_due_by_gmails_own_cadence(tmp_path, monkeypatch):
    """A cache older than Gmail's cadence (5 min) but inside the shared 15 min startup window is due."""
    path, _old = _aged_cache(tmp_path)
    recent = time.time() - 6 * 60
    os.utime(path, (recent, recent))
    runtime = _owner(path, [])
    runtime._config = type(runtime._config)(cache_path=path, refresh_minutes=5)
    refreshed: list = []
    monkeypatch.setattr(runtime, "refresh", lambda: refreshed.append(True) or True)
    snapshot = load_gmail_startup_snapshot(path, max_age_hours=48)

    runtime._complete_startup_refresh(snapshot.cache_timestamp)
    assert refreshed == [True], "six minutes past a five minute cadence is due"

    fresh = time.time() - 2 * 60
    os.utime(path, (fresh, fresh))
    runtime._complete_startup_refresh(load_gmail_startup_snapshot(path, max_age_hours=48).cache_timestamp)
    assert refreshed == [True], "two minutes into a five minute cadence is not due"
