"""Focused ownership regressions for the shared Gmail E1 runtime."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from typing import Any

import pytest
from PySide6.QtCore import QThread

from core.gmail.gmail_backend import GmailBackendMode
from core.gmail.gmail_client import EmailMetadata, GmailFetchCancelled
from core.gmail.gmail_preparation import PreparedGmailStartup
from core.threading.manager import ThreadManager
from widgets import gmail_runtime
from widgets.gmail_runtime import (
    GmailRuntimeConfig,
    GmailRuntimeService,
    reset_shared_gmail_runtime_for_tests,
    shared_gmail_owner_count,
)


def test_registry_import_is_gmail_implementation_dormant_in_fresh_process() -> None:
    probe = r"""
import json
import sys
import rendering.widget_runtime_services  # noqa: F401

forbidden = {
    "widgets.gmail_runtime",
    "core.gmail.gmail_backend",
    "core.gmail.gmail_client",
    "core.gmail.gmail_imap",
    "core.gmail.gmail_oauth",
    "core.audio.app_sounds",
    "core.audio.core_module",
}
print(json.dumps(sorted(forbidden & set(sys.modules))))
"""
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=Path.cwd(),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1]) == []


def _email(
    message_id: str = "message",
    *,
    unread: bool = True,
    provider: str = "gmail_api",
) -> EmailMetadata:
    return EmailMetadata(
        id=message_id,
        thread_id=f"thread-{message_id}",
        sender="Sender",
        subject=f"Subject {message_id}",
        date=datetime.now(),
        labels=("INBOX", "UNREAD") if unread else ("INBOX",),
        is_unread=unread,
        provider=provider,
    )


class _Timer:
    def __init__(self, interval: int, callback: Any) -> None:
        self.interval = interval
        self.callback = callback
        self.active = True

    def stop(self) -> None:
        self.active = False

    def deleteLater(self) -> None:
        self.callback = None

    def isActive(self) -> bool:
        return self.active

    def thread(self):
        return QThread.currentThread()


class _QueuedIoManager:
    def __init__(self) -> None:
        self.tasks: list[SimpleNamespace] = []
        self.timers: list[_Timer] = []
        self.reject_categories: set[str] = set()
        self.fail_timer = False

    def submit_io_task(
        self,
        func,
        *args,
        callback=None,
        category="uncategorized",
        **kwargs,
    ):
        if category in self.reject_categories:
            raise RuntimeError(f"rejected {category}")
        task = SimpleNamespace(
            func=func,
            args=args,
            kwargs=kwargs,
            callback=callback,
            category=category,
        )
        self.tasks.append(task)
        return f"task-{len(self.tasks)}"

    def schedule_recurring(self, interval, callback, **_kwargs):
        if self.fail_timer:
            raise RuntimeError("timer setup failed")
        timer = _Timer(interval, callback)
        self.timers.append(timer)
        return timer

    def pop(self, category: str) -> SimpleNamespace:
        for index, task in enumerate(self.tasks):
            if task.category == category:
                return self.tasks.pop(index)
        raise AssertionError(f"missing queued category {category}: {self.categories}")

    @property
    def categories(self) -> list[str]:
        return [task.category for task in self.tasks]


def _run_task(task: SimpleNamespace) -> None:
    try:
        value = task.func(*task.args, **task.kwargs)
        result = SimpleNamespace(success=True, result=value, error=None)
    except Exception as exc:
        result = SimpleNamespace(success=False, result=None, error=exc)
    if task.callback is not None:
        task.callback(result)


class _Client:
    def __init__(self, emails: list[EmailMetadata] | None = None) -> None:
        self.emails = list(emails or [])
        self.list_calls: list[dict[str, Any]] = []
        self.actions: list[tuple[str, str]] = []
        self.raise_error: Exception | None = None

    def list_messages(self, **kwargs):
        self.list_calls.append(dict(kwargs))
        should_cancel = kwargs.get("should_cancel")
        if callable(should_cancel) and should_cancel():
            raise GmailFetchCancelled("retired")
        if self.raise_error is not None:
            raise self.raise_error
        return list(self.emails)

    def _action(self, name: str, message_id: str) -> bool:
        self.actions.append((name, message_id))
        return True

    def mark_as_read(self, message_id: str) -> bool:
        return self._action("mark_read", message_id)

    def mark_as_unread(self, message_id: str) -> bool:
        return self._action("mark_unread", message_id)

    def archive_message(self, message_id: str) -> bool:
        return self._action("archive", message_id)

    def spam_message(self, message_id: str) -> bool:
        return self._action("spam", message_id)

    def trash_message(self, message_id: str) -> bool:
        return self._action("trash", message_id)


class _Backend:
    def __init__(
        self,
        client: _Client | None = None,
        *,
        initialized: bool = True,
        authenticated: bool = True,
        mode: GmailBackendMode = GmailBackendMode.OAUTH,
    ) -> None:
        self.client = client or _Client()
        self.is_initialized = initialized
        self.is_authenticated = authenticated
        self.mode = mode
        self.ensure_calls = 0
        self.ensure_callbacks: list[Any] = []
        self.auth_calls = 0
        self.shutdown_calls = 0

    def ensure_initialized(self, _manager, callback) -> bool:
        self.ensure_calls += 1
        if self.is_initialized:
            callback(True)
        else:
            self.ensure_callbacks.append(callback)
        return True

    def complete_bootstrap(self, *, success: bool = True) -> None:
        self.is_initialized = bool(success)
        callbacks = list(self.ensure_callbacks)
        self.ensure_callbacks.clear()
        for callback in callbacks:
            callback(success)

    def start_oauth_flow(self) -> bool:
        self.auth_calls += 1
        return True

    def shutdown(self) -> None:
        self.shutdown_calls += 1


class _Consumer:
    def __init__(
        self,
        manager: _QueuedIoManager | None,
        *,
        generation: int = 41,
    ) -> None:
        self._thread_manager = manager
        self._runtime_generation = generation
        self.alive = True
        self.snapshots = []

    def is_gmail_consumer_alive(self) -> bool:
        return self.alive

    def on_gmail_runtime_snapshot(self, snapshot) -> None:
        self.snapshots.append(snapshot)


def _lease(
    consumer: _Consumer,
    *,
    config: GmailRuntimeConfig | None = None,
) -> GmailRuntimeService:
    service = GmailRuntimeService(config=config)
    if consumer._thread_manager is not None:
        service.set_thread_manager(consumer._thread_manager)
    service.attach_consumer(consumer)
    return service


@pytest.fixture(autouse=True)
def _isolated_runtime(monkeypatch, tmp_path):
    reset_shared_gmail_runtime_for_tests()
    backend = _Backend(_Client([_email("live")]))
    monkeypatch.setattr(
        gmail_runtime.GmailBackend,
        "instance",
        classmethod(lambda _cls: backend),
    )
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            (), None, "missing"
        ),
    )
    monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: True)
    monkeypatch.setattr(
        ThreadManager,
        "run_on_ui_thread",
        staticmethod(lambda callback, *args, **kwargs: callback(*args, **kwargs)),
    )
    yield backend, tmp_path
    reset_shared_gmail_runtime_for_tests()


def test_two_display_leases_share_one_bootstrap_cache_timer_fetch_and_snapshot(
    _isolated_runtime, monkeypatch
) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    cached = _email("cached")
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            (cached,), datetime.now(), "fresh"
        ),
    )
    first_consumer = _Consumer(manager)
    second_consumer = _Consumer(manager)
    first = _lease(first_consumer)
    second = _lease(second_consumer)

    assert first.shared_owner is second.shared_owner
    assert shared_gmail_owner_count() == 1
    assert first.start() is True
    assert second.start() is True
    assert len(manager.timers) == 1
    assert manager.categories == ["gmail_startup_cache"]
    assert backend.ensure_calls == 0

    _run_task(manager.pop("gmail_startup_cache"))

    assert [item.emails[0].id for item in first_consumer.snapshots] == ["cached"]
    assert [item.emails[0].id for item in second_consumer.snapshots] == ["cached"]
    assert backend.client.list_calls == []


def test_first_and_last_lease_lifetime_preserves_remaining_display(
    _isolated_runtime,
) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    first_consumer = _Consumer(manager)
    second_consumer = _Consumer(manager)
    first = _lease(first_consumer)
    second = _lease(second_consumer)
    first.start()
    second.start()
    owner = first.shared_owner
    assert owner is not None

    first.retire()
    assert owner.is_running() is True
    assert owner.active_consumer_count() == 1
    assert owner.attached_consumer_count() == 1
    assert manager.timers[0].active is True

    second.stop()
    assert owner.is_running() is False
    assert manager.timers[0].active is False
    second.retire()
    assert owner.is_retired() is True
    assert shared_gmail_owner_count() == 0
    assert backend.shutdown_calls == 0


def test_reconstruction_destroys_shared_timer_and_resource_record(qt_app):
    from PySide6.QtCore import QCoreApplication, QEvent
    import shiboken6
    from core.resources.manager import ResourceManager

    resources = ResourceManager()
    scheduler = SimpleNamespace(_shutdown=False, _resource_manager=resources)
    manager = _QueuedIoManager()
    manager.schedule_recurring = lambda *args, **kwargs: ThreadManager.schedule_recurring(
        scheduler, *args, **kwargs
    )
    for generation in range(3):
        consumers = [_Consumer(manager, generation=generation) for _ in range(2)]
        leases = [_lease(consumer) for consumer in consumers]
        for lease in leases:
            assert lease.start()
        owner = leases[0].shared_owner
        timer = owner.update_timer_handle._timer
        assert shared_gmail_owner_count() == 1
        assert len(resources.get_all_resources()) == 1
        assert timer._runtime_generation == generation
        leases[0].retire()
        assert timer.isActive()
        leases[1].retire()
        assert owner.is_retired()
        assert shared_gmail_owner_count() == 0
        assert not timer.isActive()
        # Only the retired generation's timer belongs to this assertion.
        # A process-global delete drain can also retire unrelated Qt scenes.
        QCoreApplication.sendPostedEvents(timer, QEvent.Type.DeferredDelete)
        assert not shiboken6.isValid(timer)
        assert resources.get_all_resources() == []
        manager.tasks.clear()


@pytest.mark.parametrize("generation", [0, 73])
def test_family_adapter_carries_generation_into_shared_owner(monkeypatch, generation):
    from rendering.quick.widgets import gmail
    from rendering.quick.widgets.family_binder import GmailFamilyAdapter
    from rendering.quick.widgets.host import OverlayWidgetGeometry
    from rendering.widget_runtime_manager import WidgetRuntimeManager
    from core.settings.default_contract import require_canonical_default

    # Substitute only retained pixels; use the production adapter/model/service
    # admission path that previously lost generation before timer registration.
    monkeypatch.setattr(gmail, "RetainedGmailPresentation", lambda **kwargs: SimpleNamespace(**kwargs))
    runtime = WidgetRuntimeManager()
    bounds = OverlayWidgetGeometry(0, 0, 1920, 1080)
    presentation = GmailFamilyAdapter().build(
        widget_id="gmail", widgets_config={"gmail": {"enabled": True}},
        host=None, geometry=bounds, display_bounds=bounds,
        display_identity="test",
        shadow_values=require_canonical_default("widgets.shadows"),
        runtime_manager=runtime,
        runtime_generation=generation,
    )
    try:
        assert presentation.model.activate(_QueuedIoManager())
        service = runtime.get_widget_service("gmail")
        assert service.runtime_generation == generation
        assert service.shared_owner._runtime_generation == generation
        runtime.cleanup()
        assert shared_gmail_owner_count() == 0
    finally:
        runtime.cleanup()
        presentation.model.retire()


def test_active_second_lease_replays_snapshot_without_duplicate_work(
    _isolated_runtime, monkeypatch
) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    cached = _email("cached")
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            (cached,), datetime.now(), "fresh"
        ),
    )
    first_consumer = _Consumer(manager)
    first = _lease(first_consumer)
    first.start()
    _run_task(manager.pop("gmail_startup_cache"))

    second_consumer = _Consumer(manager)
    second = _lease(second_consumer)
    assert second.start() is True

    assert len(manager.timers) == 1
    assert manager.tasks == []
    assert [snapshot.emails[0].id for snapshot in second_consumer.snapshots] == [
        "cached"
    ]


def test_distinct_runtime_generations_do_not_share_owner(_isolated_runtime) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    first = _lease(_Consumer(manager, generation=41))
    second = _lease(_Consumer(manager, generation=42))
    assert first.shared_owner is not second.shared_owner
    assert shared_gmail_owner_count() == 2
    first.retire()
    second.retire()


def test_every_shared_lease_reads_the_canonical_owner_config(
    _isolated_runtime,
) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    first = _lease(
        _Consumer(manager),
        config=GmailRuntimeConfig(
            refresh_minutes=9,
            filter_label="CATEGORY_PRIMARY",
        ),
    )
    second = _lease(_Consumer(manager), config=GmailRuntimeConfig())

    assert second.config.refresh_minutes == 9
    assert second.config.filter_label == "CATEGORY_PRIMARY"

    first.configure(
        GmailRuntimeConfig(
            refresh_minutes=17,
            filter_label="CATEGORY_UPDATES",
        )
    )
    assert first.config.refresh_minutes == 17
    assert second.config.refresh_minutes == 17
    assert second.config.filter_label == "CATEGORY_UPDATES"


def test_timer_creation_failure_rolls_back_activation(_isolated_runtime) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    manager.fail_timer = True
    service = _lease(_Consumer(manager))
    owner = service.shared_owner
    assert owner is not None

    assert service.start() is False
    assert service.is_running() is False
    assert owner.is_running() is False
    assert owner.active_consumer_count() == 0
    assert manager.tasks == []


def test_noupdates_keeps_cache_startup_and_manual_refresh_but_no_timer_or_auto_fetch(
    _isolated_runtime, monkeypatch
) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: False)
    service = _lease(_Consumer(manager))

    assert service.start() is True
    assert manager.timers == []
    assert manager.categories == ["gmail_startup_cache"]
    _run_task(manager.pop("gmail_startup_cache"))
    assert backend.client.list_calls == []

    assert service.refresh() is True
    assert manager.categories == ["gmail_fetch"]
    assert service.refresh() is False


def test_missing_thread_manager_admits_no_work(_isolated_runtime) -> None:
    backend, _tmp_path = _isolated_runtime
    service = _lease(_Consumer(None))
    assert service.start() is False
    assert backend.ensure_calls == 0


def test_pending_refresh_waits_for_single_backend_bootstrap(
    _isolated_runtime, monkeypatch
) -> None:
    backend, _tmp_path = _isolated_runtime
    backend.is_initialized = False
    manager = _QueuedIoManager()
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            (_email("cached"),), datetime.now(), "fresh"
        ),
    )
    service = _lease(_Consumer(manager))
    assert service.start() is True
    assert backend.ensure_calls == 1
    _run_task(manager.pop("gmail_startup_cache"))

    assert service.refresh() is True
    assert backend.ensure_calls == 1
    assert "gmail_fetch" not in manager.categories
    backend.complete_bootstrap()
    assert manager.categories == ["gmail_fetch"]


def test_late_backend_callback_is_rejected_after_stop(_isolated_runtime) -> None:
    backend, _tmp_path = _isolated_runtime
    backend.is_initialized = False
    manager = _QueuedIoManager()
    consumer = _Consumer(manager)
    service = _lease(consumer)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    service.stop()

    backend.complete_bootstrap()

    assert owner.backend_ready is False
    assert "gmail_fetch" not in manager.categories
    assert consumer.snapshots == []


def test_startup_cache_load_is_io_then_ui_and_late_cache_is_fenced(
    _isolated_runtime, monkeypatch
) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    queued_ui = []
    cached = _email("cached")
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            (cached,), datetime.now(), "fresh"
        ),
    )
    monkeypatch.setattr(
        ThreadManager,
        "run_on_ui_thread",
        staticmethod(lambda callback, *args, **kwargs: queued_ui.append((callback, args, kwargs))),
    )
    consumer = _Consumer(manager)
    service = _lease(consumer)
    service.start()
    _run_task(manager.pop("gmail_startup_cache"))
    assert consumer.snapshots == []
    assert len(queued_ui) == 1

    service.stop()
    callback, args, kwargs = queued_ui.pop()
    callback(*args, **kwargs)
    assert consumer.snapshots == []


def test_live_fetch_supersedes_older_startup_cache(_isolated_runtime, monkeypatch) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    backend.client.emails = [_email("live")]
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            (_email("cached"),), datetime.now(), "fresh"
        ),
    )
    consumer = _Consumer(manager)
    service = _lease(consumer)
    service.start()
    assert service.refresh() is True

    _run_task(manager.pop("gmail_fetch"))
    _run_task(manager.pop("gmail_startup_cache"))

    assert service.current_snapshot().emails[0].id == "live"
    assert all(
        not snapshot.emails or snapshot.emails[0].id != "cached"
        for snapshot in consumer.snapshots
    )


def test_early_fetch_error_is_replaced_by_later_valid_startup_cache(
    _isolated_runtime, monkeypatch
) -> None:
    backend, _tmp_path = _isolated_runtime
    backend.client.raise_error = RuntimeError("early network failure")
    manager = _QueuedIoManager()
    cached = _email("cached-after-error")
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            (cached,), datetime.now(), "fresh"
        ),
    )
    service = _lease(_Consumer(manager))
    service.start()
    assert service.refresh() is True

    _run_task(manager.pop("gmail_fetch"))
    error_snapshot = service.current_snapshot()
    assert error_snapshot is not None
    assert error_snapshot.error == "early network failure"

    _run_task(manager.pop("gmail_startup_cache"))
    snapshot = service.current_snapshot()
    assert snapshot is not None
    assert snapshot.emails == (cached,)
    assert snapshot.error is None
    assert snapshot.source == "cache"


def test_invalid_startup_cache_triggers_one_automatic_live_refresh(
    _isolated_runtime, monkeypatch
) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup((), None, "invalid"),
    )
    service = _lease(_Consumer(manager))
    service.start()

    _run_task(manager.pop("gmail_startup_cache"))
    assert manager.categories == ["gmail_fetch"]
    _run_task(manager.pop("gmail_fetch"))

    snapshot = service.current_snapshot()
    assert snapshot is not None
    assert snapshot.emails[0].id == "live"
    assert snapshot.source == "live"


def test_authoritative_empty_live_result_supersedes_older_startup_cache(
    _isolated_runtime, monkeypatch
) -> None:
    backend, _tmp_path = _isolated_runtime
    backend.client.emails = []
    manager = _QueuedIoManager()
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            (_email("cached"),), datetime.now(), "fresh"
        ),
    )
    service = _lease(_Consumer(manager))
    service.start()
    service.refresh()

    _run_task(manager.pop("gmail_fetch"))
    _run_task(manager.pop("gmail_startup_cache"))

    snapshot = service.current_snapshot()
    assert snapshot is not None
    assert snapshot.emails == ()
    assert snapshot.source == "live"


def test_error_and_empty_fetch_preserve_accepted_cache(_isolated_runtime, monkeypatch) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    cached = _email("cached")
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            (cached,), datetime.now(), "fresh"
        ),
    )
    service = _lease(_Consumer(manager))
    service.start()
    _run_task(manager.pop("gmail_startup_cache"))

    backend.client.raise_error = RuntimeError("network failed")
    service.refresh()
    _run_task(manager.pop("gmail_fetch"))
    snapshot = service.current_snapshot()
    assert snapshot.emails == (cached,)
    assert snapshot.error is None

    backend.client.raise_error = None
    backend.client.emails = []
    service.refresh()
    _run_task(manager.pop("gmail_fetch"))
    snapshot = service.current_snapshot()
    assert snapshot.emails == (cached,)
    assert snapshot.error is None


def test_fetch_uses_fixed_window_and_dispatch_failure_has_no_sync_fallback(
    _isolated_runtime, monkeypatch
) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: False)
    service = _lease(_Consumer(manager))
    service.start()
    _run_task(manager.pop("gmail_startup_cache"))
    service.refresh()
    _run_task(manager.pop("gmail_fetch"))
    assert backend.client.list_calls[-1]["max_results"] == 25
    assert backend.client.list_calls[-1]["label_ids"] == ["INBOX"]

    manager.reject_categories.add("gmail_fetch")
    call_count = len(backend.client.list_calls)
    assert service.refresh() is False
    assert len(backend.client.list_calls) == call_count


def test_accepted_cache_write_is_detached_from_lease_retirement(
    _isolated_runtime, monkeypatch, tmp_path
) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    cache_path = tmp_path / "gmail.json"
    writes = []
    monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: False)
    monkeypatch.setattr(gmail_runtime, "reserve_gmail_cache_write", lambda _path: 7)
    monkeypatch.setattr(
        gmail_runtime,
        "write_gmail_email_cache",
        lambda path, emails, *, write_id: writes.append(
            (Path(path), tuple(email.id for email in emails), write_id)
        ),
    )
    config = GmailRuntimeConfig(cache_path=cache_path)
    service = _lease(_Consumer(manager), config=config)
    service.start()
    _run_task(manager.pop("gmail_startup_cache"))
    service.refresh()
    _run_task(manager.pop("gmail_fetch"))
    persist = manager.pop("gmail_cache_persist")

    closure_values = tuple(
        cell.cell_contents
        for cell in (getattr(persist.func, "__closure__", None) or ())
    )
    assert all(not hasattr(value, "on_gmail_runtime_snapshot") for value in closure_values)
    service.retire()
    _run_task(persist)
    assert writes == [(cache_path, ("live",), 7)]


def test_cache_reservation_failure_does_not_suppress_accepted_snapshot(
    _isolated_runtime, monkeypatch
) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: False)
    monkeypatch.setattr(
        gmail_runtime,
        "reserve_gmail_cache_write",
        lambda _path: (_ for _ in ()).throw(RuntimeError("reservation failed")),
    )
    service = _lease(_Consumer(manager))
    service.start()
    _run_task(manager.pop("gmail_startup_cache"))
    service.refresh()
    _run_task(manager.pop("gmail_fetch"))

    snapshot = service.current_snapshot()
    assert snapshot is not None
    assert snapshot.emails[0].id == "live"
    assert "gmail_cache_persist" not in manager.categories


def test_stale_fetch_result_crossing_stop_is_not_published(
    _isolated_runtime, monkeypatch
) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    queued_ui = []
    monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: False)
    monkeypatch.setattr(
        ThreadManager,
        "run_on_ui_thread",
        staticmethod(lambda callback, *args, **kwargs: queued_ui.append((callback, args, kwargs))),
    )
    consumer = _Consumer(manager)
    service = _lease(consumer)
    service.start()
    _run_task(manager.pop("gmail_startup_cache"))
    # Deliver startup cache completion first.
    callback, args, kwargs = queued_ui.pop()
    callback(*args, **kwargs)

    service.refresh()
    _run_task(manager.pop("gmail_fetch"))
    service.stop()
    callback, args, kwargs = queued_ui.pop()
    callback(*args, **kwargs)

    assert all(snapshot.source != "live" for snapshot in consumer.snapshots)
    owner = service.shared_owner
    assert owner is not None and owner.refresh_in_progress is False


def test_serialized_action_owns_one_post_action_refresh(_isolated_runtime, monkeypatch) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: False)
    service = _lease(_Consumer(manager))
    service.start()
    _run_task(manager.pop("gmail_startup_cache"))

    assert service.dispatch_action("mark_read", "m1") is True
    assert service.dispatch_action("trash", "m2") is False
    _run_task(manager.pop("gmail_action"))

    assert backend.client.actions == [("mark_read", "m1")]
    assert manager.categories == ["gmail_fetch"]


def test_late_action_completion_cannot_refresh_retired_owner(
    _isolated_runtime, monkeypatch
) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    queued_ui = []
    monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: False)
    monkeypatch.setattr(
        ThreadManager,
        "run_on_ui_thread",
        staticmethod(lambda callback, *args, **kwargs: queued_ui.append((callback, args, kwargs))),
    )
    service = _lease(_Consumer(manager))
    service.start()
    _run_task(manager.pop("gmail_startup_cache"))
    callback, args, kwargs = queued_ui.pop()
    callback(*args, **kwargs)
    service.dispatch_action("trash", "m1")
    _run_task(manager.pop("gmail_action"))
    service.retire()
    callback, args, kwargs = queued_ui.pop()
    callback(*args, **kwargs)

    assert backend.client.actions == [("trash", "m1")]
    assert "gmail_fetch" not in manager.categories


def test_action_ui_dispatch_failure_releases_serialization(
    _isolated_runtime, monkeypatch
) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    service = _lease(_Consumer(manager))
    service.start()
    monkeypatch.setattr(
        ThreadManager,
        "run_on_ui_thread",
        staticmethod(
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                RuntimeError("UI dispatcher rejected completion")
            )
        ),
    )

    assert service.dispatch_action("trash", "m1") is True
    _run_task(manager.pop("gmail_action"))
    owner = service.shared_owner
    assert owner is not None and owner.action_in_progress is False
    assert service.dispatch_action("mark_read", "m2") is True


def test_silently_declined_action_completion_releases_serialization(
    _isolated_runtime, monkeypatch
) -> None:
    _backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    service = _lease(_Consumer(manager))
    service.start()
    monkeypatch.setattr(
        ThreadManager,
        "run_on_ui_thread",
        staticmethod(lambda *_args, **_kwargs: False),
    )

    assert service.dispatch_action("trash", "m1") is True
    _run_task(manager.pop("gmail_action"))
    owner = service.shared_owner
    assert owner is not None and owner.action_in_progress is False
    assert service.dispatch_action("mark_read", "m2") is True


def test_notification_decision_runs_once_for_all_displays(
    _isolated_runtime, monkeypatch
) -> None:
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    asked = []
    import core.audio.app_sounds as app_sounds

    monkeypatch.setattr(app_sounds, "app_sounds", lambda: SimpleNamespace(mail=lambda *wish: asked.append(wish)))
    monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: False)
    config = GmailRuntimeConfig(
        play_sound_on_new_mail=True,
        sound_file_path="sound.wav",
        sound_volume_percent=37,
    )
    first = _lease(_Consumer(manager), config=config)
    second = _lease(_Consumer(manager), config=config)
    first.start()
    second.start()
    _run_task(manager.pop("gmail_startup_cache"))

    backend.client.emails = [_email("existing")]
    first.refresh()
    _run_task(manager.pop("gmail_fetch"))
    manager.tasks.clear()  # cache persistence is not relevant to notification count
    backend.client.emails = [_email("existing"), _email("new")]
    second.refresh()
    _run_task(manager.pop("gmail_fetch"))

    assert asked == [("sound.wav", 37)]


def test_gmail_refresh_waits_for_transition_and_gui_publication(_isolated_runtime, monkeypatch):
    from core.threading.refresh_transition_gate import RefreshTransitionGate, install_gate
    backend, _ = _isolated_runtime
    manager = _QueuedIoManager()
    consumer = _Consumer(manager, generation=87)
    service = _lease(consumer)
    owner = service.shared_owner
    assert owner is not None
    gate = RefreshTransitionGate(87)
    install_gate(gate)
    try:
        assert service.start()
        manager.tasks.clear()  # startup cache is a separate freshness owner
        deliveries = []
        monkeypatch.setattr(ThreadManager, "run_on_ui_thread",
                            staticmethod(lambda cb: deliveries.append(cb) or True))
        assert gate.begin_transition() == "started"
        assert service.refresh() is True
        assert manager.categories == []
        gate.end_transition()
        assert manager.categories == ["gmail_fetch"]
        assert gate.snapshot[1] == 1
        fired = []
        assert gate.begin_transition(lambda: fired.append("transition")) == "deferred"
        task = manager.pop("gmail_fetch")
        task.func()
        assert fired == [] and gate.snapshot[1] == 1
        assert len(deliveries) == 1
        deliveries.pop()()
        assert fired == ["transition"]
        assert gate.snapshot[0] is True
        assert backend.client.list_calls
    finally:
        service.retire()
        gate.close()
        install_gate(None)


def test_gmail_stop_discards_deferred_refresh(_isolated_runtime):
    from core.threading.refresh_transition_gate import RefreshTransitionGate, install_gate
    manager = _QueuedIoManager()
    service = _lease(_Consumer(manager, generation=88))
    gate = RefreshTransitionGate(88)
    install_gate(gate)
    try:
        assert service.start()
        manager.tasks.clear()
        assert gate.begin_transition() == "started"
        assert service.refresh() is True
        assert gate.snapshot[2] == 1
        service.stop()
        assert gate.snapshot[2] == 0
        gate.end_transition()
        assert manager.categories == []
    finally:
        service.retire()
        gate.close()
        install_gate(None)


def test_a_failed_snapshot_delivery_is_logged_as_an_error(caplog) -> None:
    """A projection that raises leaves the widget on its previous state (stuck on busy, 7 Nov 2026): never quiet."""
    import logging

    from widgets.gmail_runtime import GmailRuntimeService

    class _Consumer:
        def is_gmail_consumer_alive(self):
            return True

        def on_gmail_runtime_snapshot(self, snapshot):
            raise TypeError("can't compare offset-naive and offset-aware datetimes")

    service = GmailRuntimeService.__new__(GmailRuntimeService)
    consumer = _Consumer()
    service._consumer_ref = lambda: consumer
    service._running = True
    with caplog.at_level(logging.DEBUG):
        service._deliver_snapshot(object())
    failures = [record for record in caplog.records if "Delivery to the card failed" in record.getMessage()]
    assert failures and failures[0].levelno >= logging.ERROR


@pytest.mark.parametrize("signed_in_by", ["gmail_api", "imap"])
def test_a_click_on_a_mail_opens_that_mail_in_the_chosen_account(_isolated_runtime, monkeypatch, signed_in_by) -> None:
    """The inbox opened instead, always the first account's, from the card's change to Qt Quick until 28 Dec. Over IMAP the
    card's row names a mail by its number in the inbox, which is not its id."""
    from core.windows import secure_url_launcher

    opened: list[tuple[str, str]] = []
    monkeypatch.setattr(secure_url_launcher, "open_url", lambda url, source: opened.append((url, source)) or True)
    backend, _tmp_path = _isolated_runtime
    manager = _QueuedIoManager()
    service = _lease(_Consumer(manager), config=GmailRuntimeConfig.from_mapping({"account_slot": "2"}))
    service.start()
    _run_task(manager.pop("gmail_startup_cache"))
    mail = replace(_email("1372213338078999999", provider=signed_in_by), gmail_thread_id="1372213338078123456",
                   imap_uid="4711" if signed_in_by == "imap" else None)
    row = mail.handle
    assert row == ("4711" if signed_in_by == "imap" else mail.id)
    backend.client.emails = [mail]
    service.refresh()
    _run_task(manager.pop("gmail_fetch"))

    assert service.open_message_in_browser(row) is True
    thread = "130b14c2bc3315c0" if signed_in_by == "imap" else "1372213338078123456"
    assert opened == [(f"https://mail.google.com/mail/u/2/#all/{thread}", "gmail:message")]
    assert service.open_message_in_browser("a mail that is gone") is False and len(opened) == 1
    monkeypatch.setattr(secure_url_launcher, "open_url", lambda url, source: False)
    assert service.open_message_in_browser(row) is False          # the saver stays where the helper took nothing
