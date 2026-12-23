"""
Integration tests for ThreadManager.

Tests the centralized threading functionality including:
- Thread pool initialization
- Task submission and execution
- IO and Compute pool separation
- Task callbacks and results
- Shutdown behavior
- UI thread dispatch
"""
import logging
import threading
import time
import pytest
from concurrent.futures import Future
from core.threading import manager as manager_module
from core.threading.manager import _describe_timer_callable_context

from core.threading.manager import (
    ThreadManager,
    ThreadPoolType,
    TaskPriority,
    TaskResult,
    Task,
)
from widgets.overlay_timers import create_overlay_timer, OverlayTimerHandle
from PySide6.QtCore import QObject, QThread
from core.task_control import ExpectedTaskCancellation


class TestThreadManagerInit:
    """Thread manager initialization tests."""

    def test_init_creates_instance(self):
        """Test that ThreadManager can be instantiated."""
        manager = ThreadManager()
        assert manager is not None
        manager.shutdown()

    def test_init_creates_io_pool(self):
        """Test that IO pool is created."""
        manager = ThreadManager()
        assert ThreadPoolType.IO in manager._executors
        manager.shutdown()

    def test_init_creates_compute_pool(self):
        """Test that COMPUTE pool is created."""
        manager = ThreadManager()
        assert ThreadPoolType.COMPUTE in manager._executors
        manager.shutdown()

    def test_init_with_custom_config(self):
        """Test initialization with custom pool sizes."""
        config = {
            ThreadPoolType.IO: 2,
            ThreadPoolType.COMPUTE: 1,
        }
        manager = ThreadManager(config=config)
        assert manager.config[ThreadPoolType.IO] == 2
        assert manager.config[ThreadPoolType.COMPUTE] == 1
        manager.shutdown()

    def test_init_default_io_workers(self):
        """Test default IO worker count."""
        manager = ThreadManager()
        assert manager.config[ThreadPoolType.IO] == 4
        manager.shutdown()

    def test_app_shared_manager_registration_roundtrip(self):
        manager = ThreadManager()
        try:
            ThreadManager.set_app_shared(manager)
            assert ThreadManager.get_app_shared() is manager
        finally:
            manager.shutdown()
            ThreadManager.set_app_shared(None)

    def test_get_or_create_app_shared_reuses_live_manager(self):
        manager = ThreadManager()
        try:
            ThreadManager.set_app_shared(manager)
            shared = ThreadManager.get_or_create_app_shared()
            assert shared is manager
        finally:
            manager.shutdown()
            ThreadManager.set_app_shared(None)

    def test_create_helper_manager_uses_narrow_pool_sizes(self):
        manager = ThreadManager.create_helper_manager(io_workers=2, compute_workers=1)
        try:
            assert manager.config[ThreadPoolType.IO] == 2
            assert manager.config[ThreadPoolType.COMPUTE] == 1
        finally:
            manager.shutdown()

    def test_shutdown_clears_app_shared_manager_when_owned(self):
        manager = ThreadManager()
        ThreadManager.set_app_shared(manager)
        manager.shutdown()
        assert ThreadManager.get_app_shared() is None


class TestTaskClass:
    """Tests for Task wrapper class."""

    def test_task_creation(self):
        """Test Task can be created with function."""
        def sample_func():
            return 42
        
        task = Task(sample_func)
        assert task.func == sample_func
        assert task.priority == TaskPriority.NORMAL

    def test_task_with_args(self):
        """Test Task with positional arguments."""
        def add(a, b):
            return a + b
        
        task = Task(add, 1, 2)
        assert task.args == (1, 2)

    def test_task_with_kwargs(self):
        """Test Task with keyword arguments."""
        def greet(name="World"):
            return f"Hello, {name}"
        
        task = Task(greet, name="Test")
        assert task.kwargs == {"name": "Test"}

    def test_task_with_priority(self):
        """Test Task with custom priority."""
        task = Task(lambda: None, priority=TaskPriority.HIGH)
        assert task.priority == TaskPriority.HIGH

    def test_task_with_task_id(self):
        """Test Task with custom task ID."""
        task = Task(lambda: None, task_id="my_task")
        assert task.task_id == "my_task"

    def test_task_category_is_passive_metadata(self):
        task = Task(lambda: None, category="visualizer.audio_analysis")
        assert task.category == "visualizer.audio_analysis"
        assert task.kwargs == {}

    def test_task_comparison_by_priority(self):
        """Test Task comparison uses priority."""
        low = Task(lambda: None, priority=TaskPriority.LOW)
        high = Task(lambda: None, priority=TaskPriority.HIGH)
        # Higher priority should be "less than" for priority queue
        assert high < low


class TestTaskResult:
    """Tests for TaskResult dataclass."""

    def test_success_result(self):
        """Test successful TaskResult."""
        result = TaskResult(success=True, result=42)
        assert result.success is True
        assert result.result == 42
        assert result.error is None

    def test_failure_result(self):
        """Test failed TaskResult."""
        error = ValueError("test error")
        result = TaskResult(success=False, error=error)
        assert result.success is False
        assert result.error == error

    def test_result_with_execution_time(self):
        """Test TaskResult with execution time."""
        result = TaskResult(success=True, execution_time=1.5)
        assert result.execution_time == 1.5

    def test_result_with_task_id(self):
        """Test TaskResult with task ID."""
        result = TaskResult(success=True, task_id="task_123")
        assert result.task_id == "task_123"


class TestThreadManagerSubmit:
    """Task submission tests."""

    def test_fast_executor_completion_does_not_leave_stale_active_task(self):
        """A task that completes inside submit() must not become active afterward."""

        class InlineExecutor:
            def submit(self, fn):
                future = Future()
                try:
                    future.set_result(fn())
                except Exception as exc:
                    future.set_exception(exc)
                return future

            def shutdown(self, wait=True, cancel_futures=False):
                return None

        manager = ThreadManager()
        original_executor = manager._executors[ThreadPoolType.COMPUTE]
        manager._executors[ThreadPoolType.COMPUTE] = InlineExecutor()
        try:
            task_id = manager.submit_task(ThreadPoolType.COMPUTE, lambda: "done", task_id="instant_task")
            assert task_id == "instant_task"
            assert "instant_task" not in manager.get_active_tasks()
        finally:
            original_executor.shutdown(wait=False, cancel_futures=True)
            manager.shutdown()

    def test_category_counts_are_authoritative_without_ui_drain(self):
        class InlineExecutor:
            def submit(self, fn):
                future = Future()
                future.set_result(fn())
                return future

            def shutdown(self, wait=True, cancel_futures=False):
                return None

        manager = ThreadManager()
        original_executor = manager._executors[ThreadPoolType.COMPUTE]
        manager._executors[ThreadPoolType.COMPUTE] = InlineExecutor()
        try:
            manager.submit_compute_task(
                lambda: "done",
                task_id="categorized_fast_task",
                category="visualizer.audio_analysis",
            )
            snapshot = manager.get_task_category_stats()
            assert snapshot["visualizer.audio_analysis"] == {
                "submitted": 1,
                "completed": 1,
                "failed": 0,
                "cancelled": 0,
                "rejected": 0,
                "active": 0,
            }
        finally:
            original_executor.shutdown(wait=False, cancel_futures=True)
            manager.shutdown()

    def test_executor_rejection_rolls_back_pool_total_but_keeps_category_evidence(self):
        class RejectingExecutor:
            def submit(self, _fn):
                raise RuntimeError("executor rejected")

            def shutdown(self, wait=True, cancel_futures=False):
                return None

        manager = ThreadManager()
        original_executor = manager._executors[ThreadPoolType.COMPUTE]
        manager._executors[ThreadPoolType.COMPUTE] = RejectingExecutor()
        try:
            with pytest.raises(RuntimeError, match="executor rejected"):
                manager.submit_compute_task(
                    lambda: None,
                    task_id="rejected_task",
                    category="benchmark.rejected",
                )

            assert manager.get_active_tasks() == []
            assert manager.get_pool_stats()["compute"] == {
                "submitted": 0,
                "completed": 0,
                "failed": 0,
            }
            assert manager.get_task_category_stats()["benchmark.rejected"] == {
                "submitted": 1,
                "completed": 0,
                "failed": 0,
                "cancelled": 0,
                "rejected": 1,
                "active": 0,
            }
        finally:
            original_executor.shutdown(wait=False, cancel_futures=True)
            manager.shutdown()

    def test_delivery_diagnostics_separate_queue_worker_and_callback_cost(self):
        class InlineExecutor:
            def submit(self, fn):
                future = Future()
                future.set_result(fn())
                return future

            def shutdown(self, wait=True, cancel_futures=False):
                return None

        callback_results = []
        manager = ThreadManager()
        original_executor = manager._executors[ThreadPoolType.COMPUTE]
        manager._executors[ThreadPoolType.COMPUTE] = InlineExecutor()
        try:
            manager.submit_compute_task(
                lambda: "done",
                callback=lambda result: callback_results.append(result.result),
                category="visualizer.bubble_simulation",
            )

            full = manager.get_diagnostic_snapshot()["pools"]["compute"]

            assert callback_results == ["done"]
            assert full["tasks_started"] == 1
            assert full["tasks_finished"] == 1
            assert full["worker_active"] == 0
            assert full["callbacks_delivered"] == 1
            assert full["callbacks_active"] == 0
            assert full["last_task_category"] == "visualizer.bubble_simulation"
            assert full["queue_wait_ms_total"] >= 0.0
            assert full["execution_ms_total"] >= 0.0
            assert full["callback_ms_total"] >= 0.0
        finally:
            original_executor.shutdown(wait=False, cancel_futures=True)
            manager.shutdown()

    def test_task_statistics_never_schedule_gui_callbacks(self):
        """High-rate worker accounting must not create GUI timer/callback work."""

        class InlineExecutor:
            def submit(self, fn):
                future = Future()
                future.set_result(fn())
                return future

            def shutdown(self, wait=True, cancel_futures=False):
                return None

        manager = ThreadManager()
        original_executor = manager._executors[ThreadPoolType.COMPUTE]
        manager._executors[ThreadPoolType.COMPUTE] = InlineExecutor()
        scheduled = []
        manager.single_shot = lambda *args, **kwargs: scheduled.append((args, kwargs))
        try:
            for index in range(50):
                manager.submit_compute_task(
                    lambda: None,
                    task_id=f"no_gui_stats_{index}",
                    category="benchmark.tiny_compute",
                )

            assert scheduled == []
            assert manager.get_pool_stats()["compute"] == {
                "submitted": 50,
                "completed": 50,
                "failed": 0,
            }
        finally:
            original_executor.shutdown(wait=False, cancel_futures=True)
            manager.shutdown()

    def test_resource_manager_does_not_duplicate_task_future_ownership(self):
        """ThreadManager owns Futures through its active-task registry alone."""

        class RecordingResourceManager:
            def __init__(self):
                self.descriptions = []

            def register(self, _resource, _resource_type, description, **_metadata):
                self.descriptions.append(description)
                return f"resource-{len(self.descriptions)}"

        class InlineExecutor:
            def submit(self, fn):
                future = Future()
                future.set_result(fn())
                return future

            def shutdown(self, wait=True, cancel_futures=False):
                return None

        resources = RecordingResourceManager()
        manager = ThreadManager(resource_manager=resources)
        original_executor = manager._executors[ThreadPoolType.COMPUTE]
        manager._executors[ThreadPoolType.COMPUTE] = InlineExecutor()
        try:
            manager.submit_compute_task(
                lambda: "done",
                task_id="sole_task_owner",
                category="benchmark.tiny_compute",
            )

            assert not any(
                description.startswith("Task future for ")
                for description in resources.descriptions
            )
            assert "sole_task_owner" not in manager.get_active_tasks()
            assert manager.get_task_category_stats()["benchmark.tiny_compute"][
                "completed"
            ] == 1
        finally:
            original_executor.shutdown(wait=False, cancel_futures=True)
            manager.shutdown()

    def test_category_cardinality_is_bounded_with_overflow_bucket(self):
        class InlineExecutor:
            def submit(self, fn):
                future = Future()
                future.set_result(fn())
                return future

            def shutdown(self, wait=True, cancel_futures=False):
                return None

        manager = ThreadManager()
        original_executor = manager._executors[ThreadPoolType.COMPUTE]
        manager._executors[ThreadPoolType.COMPUTE] = InlineExecutor()
        try:
            for index in range(65):
                manager.submit_compute_task(
                    lambda: None,
                    task_id=f"bounded_category_{index}",
                    category=f"dynamic.{index}",
                )

            snapshot = manager.get_task_category_stats()
            assert len(snapshot) == manager._max_task_categories
            assert snapshot["other"]["submitted"] == 2
        finally:
            original_executor.shutdown(wait=False, cancel_futures=True)
            manager.shutdown()

    def test_category_snapshot_reports_active_and_failed_tasks(self):
        manager = ThreadManager()
        started = threading.Event()
        release = threading.Event()

        def blocking_task():
            started.set()
            release.wait(timeout=1.0)
            raise RuntimeError("expected")

        manager.submit_compute_task(
            blocking_task,
            category="image.processing",
        )
        assert started.wait(timeout=0.5)
        active = manager.get_task_category_stats()["image.processing"]
        assert active["submitted"] == 1
        assert active["active"] == 1

        release.set()
        deadline = time.time() + 1.0
        while time.time() < deadline:
            snapshot = manager.get_task_category_stats()["image.processing"]
            if snapshot["active"] == 0:
                break
            time.sleep(0.01)
        assert snapshot["failed"] == 1
        assert snapshot["active"] == 0
        manager.shutdown()

    def test_submit_io_task(self):
        """Test submitting task to IO pool."""
        manager = ThreadManager()
        results = []
        
        def task_func():
            results.append("executed")
            return "done"
        
        task_id = manager.submit_task(ThreadPoolType.IO, task_func)
        assert task_id is not None
        
        # Wait for completion
        time.sleep(0.2)
        assert "executed" in results
        manager.shutdown()

    def test_submit_compute_task(self):
        """Test submitting task to COMPUTE pool."""
        manager = ThreadManager()
        results = []
        
        def task_func():
            results.append("computed")
            return 42
        
        task_id = manager.submit_task(ThreadPoolType.COMPUTE, task_func)
        assert task_id is not None
        
        time.sleep(0.2)
        assert "computed" in results
        manager.shutdown()

    def test_submit_task_with_args(self):
        """Test submitting task with arguments."""
        manager = ThreadManager()
        results = []
        
        def add(a, b):
            result = a + b
            results.append(result)
            return result
        
        manager.submit_task(ThreadPoolType.IO, add, 5, 3)
        time.sleep(0.2)
        assert 8 in results
        manager.shutdown()

    def test_submit_task_with_callback(self):
        """Test submitting task with callback."""
        manager = ThreadManager()
        callback_results = []
        
        def task_func():
            return "task_result"
        
        def callback(result: TaskResult):
            callback_results.append(result)
        
        manager.submit_task(ThreadPoolType.IO, task_func, callback=callback)
        time.sleep(0.2)
        
        assert len(callback_results) == 1
        assert callback_results[0].success is True
        assert callback_results[0].result == "task_result"
        manager.shutdown()

    def test_callback_failure_logs_traceback_and_task_context(self, caplog):
        """Callback failures should identify the source instead of hiding dark errors."""

        class InlineExecutor:
            def submit(self, fn):
                future = Future()
                try:
                    future.set_result(fn())
                except Exception as exc:
                    future.set_exception(exc)
                return future

            def shutdown(self, wait=True, cancel_futures=False):
                return None

        def task_func():
            return "done"

        def callback(_result: TaskResult):
            raise IndexError("pop index out of range")

        manager = ThreadManager()
        original_executor = manager._executors[ThreadPoolType.COMPUTE]
        manager._executors[ThreadPoolType.COMPUTE] = InlineExecutor()
        try:
            with caplog.at_level(logging.ERROR, logger="core.threading.manager"):
                manager.submit_task(
                    ThreadPoolType.COMPUTE,
                    task_func,
                    task_id="diagnostic_task",
                    callback=callback,
                )
        finally:
            original_executor.shutdown(wait=False, cancel_futures=True)
            manager.shutdown()

        messages = "\n".join(record.getMessage() for record in caplog.records)
        assert "diagnostic_task" in messages
        assert "task_func" in messages
        assert "callback" in messages
        assert "execution_ms=" in messages
        assert any(record.exc_info for record in caplog.records)

    def test_submit_task_error_handling(self):
        """Test that task errors are captured."""
        manager = ThreadManager()
        callback_results = []
        
        def failing_task():
            raise ValueError("intentional error")
        
        def callback(result: TaskResult):
            callback_results.append(result)
        
        manager.submit_task(ThreadPoolType.IO, failing_task, callback=callback)
        time.sleep(0.2)
        
        assert len(callback_results) == 1
        assert callback_results[0].success is False
        assert isinstance(callback_results[0].error, ValueError)
        manager.shutdown()

    def test_submit_after_shutdown_raises(self):
        """Test that submitting after shutdown raises error."""
        manager = ThreadManager()
        manager.shutdown()
        
        with pytest.raises(RuntimeError):
            manager.submit_task(ThreadPoolType.IO, lambda: None)

    def test_active_task_visible_immediately_after_submit(self):
        """Active-task bookkeeping should not depend on the UI mutation drain."""
        manager = ThreadManager()
        started = threading.Event()
        release = threading.Event()

        def blocking_task():
            started.set()
            release.wait(timeout=1.0)
            return "done"

        task_id = manager.submit_task(ThreadPoolType.IO, blocking_task)
        assert started.wait(timeout=0.5)
        assert task_id in manager.get_active_tasks()

        release.set()
        time.sleep(0.1)
        manager.shutdown()

    def test_get_task_result_works_without_ui_mutation_drain(self):
        """Result retrieval should work for an active task even before Qt drains mutations."""
        manager = ThreadManager()
        started = threading.Event()
        release = threading.Event()

        def blocking_task():
            started.set()
            release.wait(timeout=1.0)
            return 123

        task_id = manager.submit_task(ThreadPoolType.IO, blocking_task)
        assert started.wait(timeout=0.5)

        result_ready: list[TaskResult] = []

        def waiter():
            result_ready.append(manager.get_task_result(task_id, timeout=1.0))

        t = threading.Thread(target=waiter)
        t.start()
        time.sleep(0.05)
        release.set()
        t.join(timeout=1.0)

        assert len(result_ready) == 1
        assert result_ready[0].success is True
        assert result_ready[0].result == 123
        manager.shutdown()


class TestThreadManagerConvenience:
    """Convenience method tests."""

    def test_submit_io_task_convenience(self):
        """Test submit_io_task convenience method."""
        manager = ThreadManager()
        results = []
        
        def task():
            results.append("io")
        
        manager.submit_io_task(task)
        time.sleep(0.2)
        assert "io" in results
        manager.shutdown()

    def test_submit_compute_task_convenience(self):
        """Test submit_compute_task convenience method."""
        manager = ThreadManager()
        results = []
        
        def task():
            results.append("compute")
        
        manager.submit_compute_task(task)
        time.sleep(0.2)
        assert "compute" in results
        manager.shutdown()

    def test_submit_background_task_is_lazy_and_owned(self):
        """Best-effort CPU work starts one lazy serial lane owned by ThreadManager."""
        manager = ThreadManager()
        assert manager.get_diagnostic_snapshot()["background_cpu"]["worker_threads"] == 0
        completed = threading.Event()
        results = []

        def task():
            return "background"

        def done(result):
            results.append(result)
            completed.set()

        manager.submit_background_task(
            task,
            callback=done,
            category="image.prefetch_scaled",
        )
        assert completed.wait(2.0)
        assert results[0].success is True
        assert results[0].result == "background"
        snapshot = manager.get_diagnostic_snapshot()["background_cpu"]
        assert snapshot["worker_threads"] == 1
        assert snapshot["tasks_completed"] == 1
        assert manager.shutdown(wait=True, timeout=2.0) is True


class TestThreadManagerConcurrency:
    """Concurrency and thread safety tests."""

    def test_multiple_concurrent_tasks(self):
        """Test multiple tasks run concurrently."""
        manager = ThreadManager()
        results = []
        lock = threading.Lock()
        
        def task(task_id):
            time.sleep(0.05)
            with lock:
                results.append(task_id)
        
        # Submit 10 tasks
        for i in range(10):
            manager.submit_task(ThreadPoolType.IO, task, i)
        
        # Wait for completion
        time.sleep(0.5)
        
        assert len(results) == 10
        manager.shutdown()

    def test_io_and_compute_pools_independent(self):
        """Test IO and COMPUTE pools work independently."""
        manager = ThreadManager()
        io_results = []
        compute_results = []
        
        def io_task():
            time.sleep(0.05)
            io_results.append("io")
        
        def compute_task():
            time.sleep(0.05)
            compute_results.append("compute")
        
        # Submit to both pools
        for _ in range(5):
            manager.submit_task(ThreadPoolType.IO, io_task)
            manager.submit_task(ThreadPoolType.COMPUTE, compute_task)
        
        time.sleep(0.5)
        
        assert len(io_results) == 5
        assert len(compute_results) == 5
        manager.shutdown()


class TestThreadManagerShutdown:
    """Shutdown behavior tests."""

    def test_shutdown_completes_pending_tasks(self):
        """Test shutdown waits for pending tasks."""
        manager = ThreadManager()
        results = []
        
        def slow_task():
            time.sleep(0.1)
            results.append("done")
        
        manager.submit_task(ThreadPoolType.IO, slow_task)
        manager.shutdown(wait=True)
        
        # Task should have completed
        assert "done" in results

    def test_shutdown_sets_flag(self):
        """Test shutdown sets shutdown flag."""
        manager = ThreadManager()
        assert manager._shutdown is False
        manager.shutdown()
        assert manager._shutdown is True

    def test_double_shutdown_safe(self):
        """Test calling shutdown twice preserves the shutdown state."""
        manager = ThreadManager()
        manager.shutdown()
        assert manager._shutdown is True

        manager.shutdown()
        assert manager._shutdown is True

    def test_shutdown_waits_for_active_tasks_without_ui_drain(self):
        """Shutdown should see in-flight tasks without requiring a queued registry update."""
        manager = ThreadManager()
        started = threading.Event()
        release = threading.Event()
        results = []

        def slow_task():
            started.set()
            release.wait(timeout=1.0)
            results.append("done")

        manager.submit_task(ThreadPoolType.IO, slow_task)
        assert started.wait(timeout=0.5)

        def releaser():
            time.sleep(0.05)
            release.set()

        threading.Thread(target=releaser, daemon=True).start()
        manager.shutdown(wait=True, timeout=1.0)

        assert results == ["done"]


class TestThreadManagerStats:
    """Statistics tracking tests."""

    def test_stats_initialized(self):
        """Stats are initialized for every current pool enum member."""
        manager = ThreadManager()
        assert set(manager._stats) == set(ThreadPoolType)
        manager.shutdown()

    def test_stats_dict_structure(self):
        """Test stats dict has expected structure."""
        manager = ThreadManager()
        # Stats are stored internally
        assert isinstance(manager._stats, dict)
        assert ThreadPoolType.IO in manager._stats
        assert ThreadPoolType.COMPUTE in manager._stats
        manager.shutdown()


class TestTaskPriority:
    """Task priority enum tests."""

    def test_priority_values(self):
        """Test priority enum values."""
        assert TaskPriority.LOW.value == 0
        assert TaskPriority.NORMAL.value == 1
        assert TaskPriority.HIGH.value == 2
        assert TaskPriority.CRITICAL.value == 3

    def test_priority_ordering(self):
        """Test priority ordering."""
        assert TaskPriority.LOW.value < TaskPriority.NORMAL.value
        assert TaskPriority.NORMAL.value < TaskPriority.HIGH.value
        assert TaskPriority.HIGH.value < TaskPriority.CRITICAL.value


class TestThreadPoolType:
    """Thread pool type enum tests."""

    def test_pool_type_values(self):
        """Test pool type enum values."""
        assert ThreadPoolType.IO.value == "io"
        assert ThreadPoolType.COMPUTE.value == "compute"


class TestOverlayTimerIntegration:
    """Overlay timer tests now live with ThreadManager assertions."""

    class _DummyWidget(QObject):
        def __init__(self, parent: QObject | None = None) -> None:
            super().__init__(parent)
            self._thread_manager: ThreadManager | None = None

    def test_overlay_timer_uses_thread_manager_when_available(self, qt_app):
        widget = self._DummyWidget()
        manager = ThreadManager()
        widget._thread_manager = manager  # type: ignore[attr-defined]

        calls = []

        def _cb() -> None:
            calls.append("fire")

        handle = create_overlay_timer(widget, 10, _cb, description="test")
        assert isinstance(handle, OverlayTimerHandle)

        # schedule_recurring inserts a real timer; just ensure manager recorded it.
        qt_app.processEvents()
        time.sleep(0.05)
        qt_app.processEvents()
        assert handle.is_active()
        handle.stop()
        assert not handle.is_active()
        manager.shutdown()

    def test_overlay_timer_missing_thread_manager_raises(self):
        widget = self._DummyWidget()

        with pytest.raises(RuntimeError):
            create_overlay_timer(widget, 5, lambda: None, description="missing")

    def test_overlay_timer_passes_description_and_owner_to_thread_manager(self):
        widget = self._DummyWidget()
        captured: dict[str, object] = {}

        class _StubTimer:
            def isActive(self) -> bool:
                return True

        class _StubManager:
            def schedule_recurring(self, interval_ms, callback, *args, description=None, **kwargs):
                captured["interval_ms"] = interval_ms
                captured["callback"] = callback
                captured["description"] = description
                return _StubTimer()

        widget._thread_manager = _StubManager()  # type: ignore[attr-defined]

        handle = create_overlay_timer(widget, 2500, lambda: None, description="Weather runtime refresh")

        assert isinstance(handle, OverlayTimerHandle)
        assert captured["interval_ms"] == 2500
        assert captured["description"] == "Weather runtime refresh"
        callback = captured["callback"]
        assert getattr(callback, "_srpss_timer_owner", None) is widget


class TestUiThreadDispatch:
    """run_on_ui_thread helper coverage."""

    def test_run_on_ui_thread_from_ui_thread(self, qt_app):
        """Executing from UI thread should run synchronously."""
        called = []
        thread_ids = []
        manager = ThreadManager()
        before = manager.get_diagnostic_snapshot()["ui"]

        def _fn():
            called.append(True)
            thread_ids.append(QThread.currentThread())

        admitted = ThreadManager.run_on_ui_thread(_fn)
        after = manager.get_diagnostic_snapshot()["ui"]
        manager.shutdown()

        assert called == [True]
        assert admitted is True
        assert thread_ids[0] is qt_app.thread()
        assert after["delivered"] == before["delivered"] + 1
        assert after["active"] == 0
        assert after["last_callback"].endswith("._fn")

    def test_run_on_ui_thread_from_worker_thread(self, qt_app):
        """Worker threads should dispatch back to Qt main thread."""
        called = []
        thread_ids = []

        def _fn():
            called.append(True)
            thread_ids.append(QThread.currentThread())

        def _worker():
            ThreadManager.run_on_ui_thread(_fn)

        t = threading.Thread(target=_worker)
        t.start()

        deadline = time.time() + 2.0
        while not called and time.time() < deadline:
            qt_app.processEvents()
            time.sleep(0.01)

        t.join(timeout=1.0)

        assert called == [True]
        assert thread_ids[0] is qt_app.thread()

    def test_run_on_ui_thread_reports_missing_event_loop(self, monkeypatch):
        class _NoApplication:
            @staticmethod
            def instance():
                return None

            @staticmethod
            def closingDown():
                return False

        monkeypatch.setattr(manager_module, "QCoreApplication", _NoApplication)

        assert ThreadManager.run_on_ui_thread(lambda: None) is False


class TestRecurringTimers:
    """schedule_recurring helper tests."""

    @pytest.mark.qt_no_exception_capture
    def test_schedule_recurring_invokes_callback(self, qt_app):
        manager = ThreadManager()
        ticks: list[float] = []

        timer = manager.schedule_recurring(5, lambda: ticks.append(time.time()))

        deadline = time.time() + 0.2
        while len(ticks) < 2 and time.time() < deadline:
            qt_app.processEvents()
            time.sleep(0.01)

        timer.stop()
        manager.shutdown()

        assert len(ticks) >= 1

    def test_schedule_recurring_gap_diagnostics_use_live_timer_interval(
        self,
        qt_app,
        monkeypatch,
        caplog,
    ):
        manager = ThreadManager()
        clock = [100.0]
        monkeypatch.setattr(manager_module, "is_perf_metrics_enabled", lambda: True)
        monkeypatch.setattr(manager_module.time, "time", lambda: clock[0])

        timer = manager.schedule_recurring(1000, lambda: None, description="retuned_timer")
        try:
            with caplog.at_level("WARNING"):
                timer.timeout.emit()  # baseline
                timer.setInterval(2500)  # restarts the countdown: new epoch
                clock[0] += 2.6
                timer.timeout.emit()  # first fire of the new epoch is a baseline
                clock[0] += 2.6
                timer.timeout.emit()  # 2.6 s < 2 x 2500 ms
                assert "Large gap for retuned_timer" not in caplog.text

                timer.setInterval(1000)
                clock[0] += 1.0
                timer.timeout.emit()
                clock[0] += 2.6
                timer.timeout.emit()  # 2.6 s > 2 x live 1000 ms
                assert "Large gap for retuned_timer" in caplog.text
                assert "interval=1000ms" in caplog.text
        finally:
            timer.stop()
            manager.shutdown()

    def test_restarting_a_recurring_timer_is_not_reported_as_a_stall(
        self,
        qt_app,
        monkeypatch,
        caplog,
    ):
        """LC-04 / R-87: manual rotation rebases restart the countdown."""

        manager = ThreadManager()
        clock = [500.0]
        monkeypatch.setattr(manager_module, "is_perf_metrics_enabled", lambda: True)
        monkeypatch.setattr(manager_module.time, "time", lambda: clock[0])

        timer = manager.schedule_recurring(40_000, lambda: None, description="_on_rotation_timer")
        try:
            with caplog.at_level("WARNING"):
                timer.timeout.emit()  # natural fire
                for _ in range(3):  # three manual Next presses, 39 s apart
                    clock[0] += 39.0
                    timer.start()  # _rebase_rotation_timer
                clock[0] += 40.0
                timer.timeout.emit()  # 157 s after the last natural fire
                assert "Large gap" not in caplog.text

                clock[0] += 95.0  # a genuine 95 s stall on a 40 s timer
                timer.timeout.emit()
                assert "Large gap for _on_rotation_timer: 95000.00ms" in caplog.text
        finally:
            timer.stop()
            manager.shutdown()


def test_timer_context_describes_the_owner_generically(qt_app):
    class _Display(QObject):
        screen_index = 1

    class _Owner(QObject):
        def __init__(self, parent: QObject) -> None:
            super().__init__(parent)
            self.setObjectName("clock_overlay")

    display = _Display()
    owner = _Owner(display)

    def _callback() -> None:
        return None

    setattr(_callback, "_srpss_timer_owner", owner)
    context = _describe_timer_callable_context(_callback)

    assert context == {
        "owner_type": "_Owner",
        "object_name": "clock_overlay",
        "parent_screen_index": 1,
    }

@pytest.mark.qt_no_exception_capture
def test_schedule_recurring_respects_description(qt_app):
    manager = ThreadManager()
    ticks: list[float] = []

    timer = manager.schedule_recurring(
        5,
        lambda: ticks.append(time.time()),
        description="test_timer",
    )

    deadline = time.time() + 0.2
    while len(ticks) < 2 and time.time() < deadline:
        qt_app.processEvents()
        time.sleep(0.01)

    timer.stop()
    manager.shutdown()

    assert len(ticks) >= 1


def test_retiring_a_recurring_timer_releases_its_owner_before_deferred_deletion(qt_app):
    """A recurring timer's callback usually holds its parent (owner) strongly.

    If ``deleteLater()`` left that release to the deferred delete, the owner's
    last reference would drop inside the timer's own C++ destructor and the
    owner's destructor would delete the half-destroyed timer again: a native
    abort in the next nested event loop (seen as a cross-file test abort when a
    later test ran ``QDialog.exec()``). Retirement releases it synchronously.
    """

    import gc
    import weakref

    class _Owner(QObject):
        def tick(self) -> None:
            pass

    manager = ThreadManager()
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        owner = _Owner()
        timer = manager.schedule_recurring(1000, owner.tick, description="owner_timer")
        assert timer.parent() is owner
        owner_ref = weakref.ref(owner)
        del owner
        assert owner_ref() is not None, "only the timer's callback keeps the owner alive"

        timer.deleteLater()

        assert owner_ref() is None, "owner must be released now, not in the timer's destructor"
    finally:
        if was_enabled:
            gc.enable()
        manager.shutdown()


def test_expected_task_cancellation_is_accounted_as_cancelled_not_failed():
    class InlineExecutor:
        def submit(self, fn):
            future = Future()
            future.set_result(fn())
            return future

        def shutdown(self, wait=True, cancel_futures=False):
            return None

    manager = ThreadManager()
    original_executor = manager._executors[ThreadPoolType.IO]
    manager._executors[ThreadPoolType.IO] = InlineExecutor()
    callback_results = []
    try:
        manager.submit_io_task(
            lambda: (_ for _ in ()).throw(ExpectedTaskCancellation("retired")),
            task_id="expected_cancel",
            category="feeds",
            callback=lambda result: callback_results.append(result),
        )
        assert callback_results and callback_results[0].success is False
        assert isinstance(callback_results[0].error, ExpectedTaskCancellation)
        assert manager.get_task_category_stats()["feeds"]["cancelled"] == 1
        assert manager.get_task_category_stats()["feeds"]["failed"] == 0
    finally:
        original_executor.shutdown(wait=False, cancel_futures=True)
        manager.shutdown()


def test_recurring_timer_type_is_precise_only_where_a_coarse_tick_is_too_loose():
    """Qt's coarse timer holds 5 % and a Windows tick is 15.625 ms: second- and minute-long refreshes (the Weather,
    Media, Gmail, RSS, rotation and usage timers) are coarse, the sub-313 ms frame-rate kind stays precise."""
    from PySide6.QtCore import Qt

    kind = manager_module.recurring_timer_type
    assert kind(16) == kind(20) == kind(manager_module.PRECISE_TIMER_MAX_MS) == Qt.TimerType.PreciseTimer
    for interval_ms in (manager_module.PRECISE_TIMER_MAX_MS + 1, 1_000, 30_000, 60_000, 1_770_619):
        assert kind(interval_ms) == Qt.TimerType.CoarseTimer, interval_ms


def _precise_timer_refusals(qt_app, intervals, timer_type=None):
    """Qt's precise-timer refusals while one recurring timer per interval is scheduled (``timer_type``: forced, the old
    rule's control)."""
    from PySide6.QtCore import qInstallMessageHandler

    messages: list[str] = []
    previous = qInstallMessageHandler(lambda _level, _context, text: messages.append(text))
    manager = ThreadManager()
    try:
        for interval_ms in intervals:
            timer = manager.schedule_recurring(interval_ms, lambda: None, description="precision bound probe")
            if timer_type is not None:
                timer.stop()
                timer.setTimerType(timer_type)
                timer.start(interval_ms)
            qt_app.processEvents()
        return [text for text in messages if "precise timer" in text]
    finally:
        qInstallMessageHandler(previous)
        manager.shutdown()


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="Windows multimedia timers")
def test_many_long_refresh_timers_leave_the_multimedia_slots_to_the_short_ones(qt_app):
    """Operator, 19 Dec: opening Settings over a running saver logged three "Failed to create a precise timer with
    interval 20 ms". Windows gives a process 16 multimedia timers (measured: the 17th is refused); a precise timer is
    one, so every long refresh held a slot. Coarse past ``PRECISE_TIMER_MAX_MS``, twenty-four of them plus a 20 ms timer (the log's kind)
    take none; the control forces the old rule (every one precise) and Qt refuses."""
    from PySide6.QtCore import Qt

    intervals = [1_000, 60_000, 1_800_000] * 8 + [20]
    assert _precise_timer_refusals(qt_app, intervals) == []
    refusals = _precise_timer_refusals(qt_app, intervals, Qt.TimerType.PreciseTimer)
    assert refusals  # the old rule: slots 17 and up are refused


def test_a_slow_ui_callback_notice_is_a_perf_sidecar_diagnostic(qt_app, monkeypatch, caplog):
    """Operator, 7 Dec: every run's main log was [PERF] cards while everything worked. A slow callback's notice carries
    the perf family and the sidecar-only marker (screensaver_perf.log only); a callback that raised stays central."""
    from core.logging.tags import LOG_FAMILY_FIELD, LOG_FAMILY_PERF, LOG_SIDECAR_ONLY_FIELD

    monkeypatch.setattr(manager_module, "is_perf_metrics_enabled", lambda: True)

    def slow():
        time.sleep(0.03)

    def slow_failure():
        time.sleep(0.03)
        raise RuntimeError("fixture failure")

    with caplog.at_level(logging.WARNING, logger=manager_module.logger.name):
        manager_module._run_tracked_ui_callable(slow, (), {}, was_queued=False)
        with pytest.raises(RuntimeError):
            manager_module._run_tracked_ui_callable(slow_failure, (), {}, was_queued=False)
    notices = [record for record in caplog.records if "[PERF][UI_CALLBACK]" in record.getMessage()]
    assert len(notices) == 2, [record.getMessage() for record in notices]
    ok, failed = notices
    assert getattr(ok, LOG_SIDECAR_ONLY_FIELD, False) is True
    assert getattr(ok, LOG_FAMILY_FIELD, ()) == (LOG_FAMILY_PERF,)
    assert "failed=True" in failed.getMessage() and not getattr(failed, LOG_SIDECAR_ONLY_FIELD, False)


def test_handing_over_work_never_prints_what_it_carries():
    """A ``partial`` is named by its function: its own repr prints its arguments (a 33 MB frame: 250 ms, GIL held)."""
    from functools import partial

    class Cargo:
        def __repr__(self) -> str:
            raise AssertionError("the work's arguments were printed")

    manager = ThreadManager()
    try:
        done = threading.Event()
        manager.submit_io_task(partial(lambda _cargo: done.set(), Cargo()))
        assert done.wait(5.0)
        assert "test_handing_over" in manager_module._callable_debug_name(partial(partial(lambda _cargo: None, Cargo())))
    finally:
        manager.shutdown()
