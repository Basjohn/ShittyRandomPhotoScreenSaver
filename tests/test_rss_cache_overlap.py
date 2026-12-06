"""Overlapping retired/successor passes must commit progress without replaying stale snapshots."""
import json
import os

import pytest

from sources.rss.cache import RSSCache
from sources.rss.coordinator import RSSCoordinator


@pytest.mark.parametrize("old_finishes_last", [True, False])
def test_retired_pass_and_successor_preserve_both_progress_sets(tmp_path, monkeypatch, old_finishes_last):
    old = RSSCoordinator(feed_urls=["https://synthetic.invalid/old.rss"], cache_dir=tmp_path,
                         target_total_images=2)
    old.warm_cache()
    old_url, new_url = "https://synthetic.invalid/old.jpg", "https://synthetic.invalid/new.jpg"
    path = tmp_path / "old.jpg"
    path.write_bytes(b"\xff\xd8" + b"synthetic image header" * 8)
    old._cache.add(path, width=1920, height=1080, url=old_url, source="old feed", title="old title")
    old._cache.remember_rejected(old_url, None)
    successor = None

    def acquire(_feeds, _wanted, *, attempts=None):
        nonlocal successor
        old.request_stop()
        successor = RSSCache(cache_dir=tmp_path)
        successor.load_from_disk(purge_retired=False)
        successor.remember_rejected(new_url, None)
        if old_finishes_last:
            successor.save_state()
        return iter(())

    monkeypatch.setattr(old, "_acquire", acquire)
    old.refresh_next_sources()
    assert successor is not None
    if not old_finishes_last:
        successor.save_state()
    restored = RSSCache(cache_dir=tmp_path)
    restored.load_from_disk(purge_retired=False)
    assert restored.is_rejected(old_url, (1920, 1080))
    assert restored.is_rejected(new_url, (1920, 1080))
    image = restored.entries[0].metadata
    assert image.url == old_url
    assert image.title == "old title"
    assert image.source_id == "old feed"


def test_stale_update_and_removal_cannot_replace_newer_rows(tmp_path, caplog):
    initial = RSSCache(cache_dir=tmp_path)
    initial._index = {"updated.jpg": {"title": "initial"}, "removed.jpg": {"title": "initial"}}
    initial.save_state()
    old, new = RSSCache(cache_dir=tmp_path), RSSCache(cache_dir=tmp_path)
    old._read_state()
    new._read_state()
    new._index = {name: {"title": "new"} for name in new._index}
    new.save_state()
    old._index["updated.jpg"] = {"title": "stale"}
    old._index.pop("removed.jpg")
    old.save_state()
    saved = json.loads(old._state_file.read_text(encoding="utf-8"))
    assert saved["entries"] == new._index
    assert "conflict" in caplog.text.lower()
    old.save_state()  # An acknowledged conflict must not be replayed on a later save.
    assert json.loads(old._state_file.read_text(encoding="utf-8"))["entries"] == new._index


def test_stale_save_preserves_successor_retirement_and_old_retirement(tmp_path):
    old, new = RSSCache(cache_dir=tmp_path), RSSCache(cache_dir=tmp_path)
    old._read_state()
    new._read_state()
    old._retired.add("old.jpg")
    new._retired.add("new.jpg")
    new.save_state()
    old.save_state()
    restored = RSSCache(cache_dir=tmp_path)
    restored._read_state()
    assert restored._retired == {"old.jpg", "new.jpg"}


def test_failed_delta_commit_keeps_progress_for_retry(tmp_path, monkeypatch):
    import sources.rss.cache as module

    old, new = RSSCache(cache_dir=tmp_path), RSSCache(cache_dir=tmp_path)
    old._read_state()
    new._read_state()
    old.remember_rejected("https://synthetic.invalid/old.jpg", None)
    with monkeypatch.context() as patch:
        patch.setattr(module.os, "replace", lambda *_args: (_ for _ in ()).throw(PermissionError("injected")))
        old.save_state()
    new.remember_rejected("https://synthetic.invalid/new.jpg", None)
    new.save_state()
    old.save_state()
    restored = RSSCache(cache_dir=tmp_path)
    restored._read_state()
    assert restored.is_rejected("https://synthetic.invalid/old.jpg", (1, 1))
    assert restored.is_rejected("https://synthetic.invalid/new.jpg", (1, 1))


@pytest.mark.parametrize("corrupt", ["not json", '{"version":999}'])
def test_corrupt_latest_index_recovers_intact_retained_metadata(tmp_path, caplog, corrupt):
    cache = RSSCache(cache_dir=tmp_path)
    cache._index = {"kept.jpg": {"title": "retained"}, "changed.jpg": {"title": "before"}}
    cache.save_state()
    cache._read_state()
    cache._state_file.write_text(corrupt, encoding="utf-8")
    cache._index["changed.jpg"] = {"title": "after"}
    cache.remember_rejected("https://synthetic.invalid/new.jpg", None)
    cache.save_state()
    restored = RSSCache(cache_dir=tmp_path)
    restored._read_state()
    assert restored._index == cache._index
    assert restored.is_rejected("https://synthetic.invalid/new.jpg", (1, 1))
    assert "retained metadata" in caplog.text


def test_inflight_replace_serializes_the_other_delta_commit(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    import threading
    import sources.rss.cache as module

    old, new = RSSCache(cache_dir=tmp_path), RSSCache(cache_dir=tmp_path)
    old.remember_rejected("https://synthetic.invalid/old.jpg", None)
    new.remember_rejected("https://synthetic.invalid/new.jpg", None)
    replacing, release, second_attempt = threading.Event(), threading.Event(), threading.Event()
    lock, replace = RSSCache._index_file_lock, module.os.replace

    @contextmanager
    def observed_lock(cache):
        if replacing.is_set():
            second_attempt.set()
        with lock(cache):
            yield

    def hold_first_replace(source, destination):
        if not replacing.is_set():
            replacing.set()
            assert release.wait(3)
        replace(source, destination)

    monkeypatch.setattr(RSSCache, "_index_file_lock", observed_lock)
    monkeypatch.setattr(module.os, "replace", hold_first_replace)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(old.save_state)
        try:
            assert replacing.wait(3)
            second = executor.submit(new.save_state)
            assert second_attempt.wait(3)
        finally:
            release.set()
        first.result(timeout=3)
        second.result(timeout=3)
    restored = RSSCache(cache_dir=tmp_path)
    restored._read_state()
    assert restored.is_rejected("https://synthetic.invalid/old.jpg", (1, 1))
    assert restored.is_rejected("https://synthetic.invalid/new.jpg", (1, 1))


def test_other_process_lock_refuses_write_without_losing_retry_delta(tmp_path, caplog):
    import subprocess
    import sys
    import time

    cache = RSSCache(cache_dir=tmp_path)
    cache.remember_rejected("https://synthetic.invalid/saved.jpg", None)
    cache.save_state()
    before = cache._state_file.read_bytes()
    cache.remember_rejected("https://synthetic.invalid/pending.jpg", None)
    ready = tmp_path / "child-ready"
    code = """
from pathlib import Path
import sys
from sources.rss.cache import RSSCache
cache = RSSCache(cache_dir=Path(sys.argv[1]))
with cache._index_file_lock():
    Path(sys.argv[2]).write_text('ready')
    sys.stdin.readline()
"""
    child = subprocess.Popen([sys.executable, "-c", code, str(tmp_path), str(ready)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.monotonic() + 5
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists(), "child did not acquire the real file lock"
        cache.save_state()
        assert cache._state_file.read_bytes() == before
        assert "Pool index write failed" in caplog.text
    finally:
        try:
            stdout, stderr = child.communicate("release\n", timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            raise
    assert child.returncode == 0, stdout + stderr
    cache.save_state()
    restored = RSSCache(cache_dir=tmp_path)
    restored._read_state()
    assert restored.is_rejected("https://synthetic.invalid/saved.jpg", (1, 1))
    assert restored.is_rejected("https://synthetic.invalid/pending.jpg", (1, 1))


@pytest.mark.skipif(os.name != "nt", reason="Windows native file-lock overlap proof")
def test_retired_worker_final_commit_waits_for_other_process_without_manual_retry(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import msvcrt
    import subprocess
    import sys
    import threading
    import time

    old = RSSCoordinator(feed_urls=["https://synthetic.invalid/old.rss"], cache_dir=tmp_path,
                         target_total_images=2)
    old.warm_cache()
    old._cache.remember_rejected("https://synthetic.invalid/pending.jpg", None)
    ready = tmp_path / "child-ready"
    code = """
from pathlib import Path
import sys
from sources.rss.cache import RSSCache
cache = RSSCache(cache_dir=Path(sys.argv[1]))
cache._read_state()
cache.remember_rejected('https://synthetic.invalid/successor.jpg', None)
cache.save_state()
with cache._index_file_lock():
    Path(sys.argv[2]).write_text('ready')
    sys.stdin.readline()
"""
    child = subprocess.Popen([sys.executable, "-c", code, str(tmp_path), str(ready)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    blocked = threading.Event()
    locking = msvcrt.locking

    def observed_lock(*args):
        try:
            return locking(*args)
        except OSError:
            blocked.set()
            raise

    def acquire(*_args, **_kwargs):
        old.request_stop()
        return iter(())

    monkeypatch.setattr(msvcrt, "locking", observed_lock)
    monkeypatch.setattr(old, "_acquire", acquire)
    try:
        deadline = time.monotonic() + 5
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists()
        with ThreadPoolExecutor(max_workers=1) as executor:
            result = executor.submit(old.refresh_next_sources)
            try:
                assert blocked.wait(2), "retired pass never reached the contended OS lock"
            finally:
                stdout, stderr = child.communicate("release\n", timeout=5)
            assert result.result(timeout=5) == []
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate()
    assert child.returncode == 0, stdout + stderr
    restored = RSSCache(cache_dir=tmp_path)
    restored._read_state()
    assert restored.is_rejected("https://synthetic.invalid/pending.jpg", (1, 1))
    assert restored.is_rejected("https://synthetic.invalid/successor.jpg", (1, 1))


def test_gui_commit_does_not_wait_on_a_busy_in_process_worker(tmp_path, monkeypatch, caplog):
    import sources.rss.cache as module

    cache = RSSCache(cache_dir=tmp_path)
    cache.remember_rejected("https://synthetic.invalid/pending.jpg", None)

    with cache._index_file_lock():
        with monkeypatch.context() as patch:
            patch.setattr(module.time, "sleep", lambda _seconds: pytest.fail("GUI waited on the busy commit"))
            cache.save_state()
            assert not cache._state_file.exists()
            assert "Pool index write failed" in caplog.text
    cache.save_state()
    restored = RSSCache(cache_dir=tmp_path)
    restored._read_state()
    assert restored.is_rejected("https://synthetic.invalid/pending.jpg", (1, 1))


@pytest.mark.parametrize("stopped", [False, True])
@pytest.mark.parametrize("failure", ["replace", "lock", "exception"])
def test_failed_final_save_reports_error_and_releases_pass_without_claiming_success(
        tmp_path, monkeypatch, caplog, stopped, failure):
    from contextlib import contextmanager
    import logging
    import sources.rss.cache as cache_module
    from sources.rss.coordinator import RSSState

    coordinator = RSSCoordinator(feed_urls=["https://synthetic.invalid/feed"], cache_dir=tmp_path,
                                 target_total_images=2)
    coordinator.warm_cache()
    last_good = coordinator._cache._state_file.read_bytes()
    path = tmp_path / "downloaded.jpg"
    path.write_bytes(b"\xff\xd8" + b"synthetic header" * 16)

    def acquire(*_args, **_kwargs):
        entry = coordinator._cache.add(path, width=1920, height=1080,
                                       url="https://synthetic.invalid/downloaded.jpg",
                                       source="test feed", title="retained metadata")
        if stopped:
            coordinator.request_stop()
        yield entry

    @contextmanager
    def busy_lock():
        raise TimeoutError("injected lock timeout")
        yield  # contextmanager protocol

    def denied_replace(*_args):
        raise PermissionError("injected disk denial")

    released = []
    monkeypatch.setattr(coordinator, "_acquire", acquire)
    monkeypatch.setattr(coordinator, "_release_transports", lambda: released.append(True))
    if failure == "lock":
        monkeypatch.setattr(coordinator._cache, "_index_file_lock", busy_lock)
    elif failure == "exception":
        monkeypatch.setattr(coordinator._cache, "save_state",
                            lambda: (_ for _ in ()).throw(RuntimeError("injected unexpected commit failure")))
    else:
        monkeypatch.setattr(cache_module.os, "replace", denied_replace)
    caplog.set_level(logging.INFO)
    images = coordinator.refresh_next_sources()
    assert len(images) == 1 and images[0].title == "retained metadata"
    assert coordinator.state is RSSState.ERROR
    assert released == [True] and not coordinator._pass_lock.locked()
    assert coordinator._cache._state_file.read_bytes() == last_good
    assert "final cache commit failed" in caplog.text
    assert "Pass complete:" not in caplog.text


@pytest.mark.parametrize("saved", [False, True])
def test_pass_stays_loading_until_final_commit_is_acknowledged(tmp_path, monkeypatch, saved):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    from sources.rss.coordinator import RSSState

    coordinator = RSSCoordinator(feed_urls=["https://synthetic.invalid/feed"], cache_dir=tmp_path,
                                 target_total_images=2)
    coordinator.warm_cache()
    entered, release = threading.Event(), threading.Event()

    def held_commit():
        entered.set()
        assert release.wait(3)
        return saved

    monkeypatch.setattr(coordinator._cache, "save_state", held_commit)
    monkeypatch.setattr(coordinator, "_acquire", lambda *_args, **_kwargs: iter(()))
    with ThreadPoolExecutor(max_workers=1) as executor:
        result = executor.submit(coordinator.refresh_next_sources)
        try:
            assert entered.wait(3)
            assert coordinator.state is RSSState.LOADING
        finally:
            release.set()
        assert result.result(timeout=3) == []
    assert coordinator.state is (RSSState.LOADED if saved else RSSState.ERROR)
