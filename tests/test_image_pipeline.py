from __future__ import annotations

import inspect
import logging

import pytest
from types import SimpleNamespace

from PySide6.QtGui import QColor, QImage
from PySide6.QtCore import QSize

from engine.image_pipeline import (
    _build_scaled_cache_key,
    _cache_trace,
    ImageProcessingInfrastructureError,
    _process_display_image_candidate,
    _process_display_with_replacements,
    _process_previous_images_with_exact_reuse,
    _process_same_image_with_replacements,
    load_and_display_image_async,
    load_and_display_image_async_with_metas,
    notify_transition_complete,
    schedule_prefetch,
    schedule_prefetch_after_runtime_ready,
)
from rendering.display_modes import DisplayMode
from rendering.quick.display_processing import DisplayProcessingDescriptor


class _FakeScheduler:
    def __init__(self):
        self.callbacks = []

    def single_shot(self, delay, fn):
        self.callbacks.append((delay, fn))


def test_runtime_ready_invalidates_old_prefetch_batch_gap_before_reseed():
    """An old deferred source batch must not strand a replacement generation (R-65)."""
    scheduler = _FakeScheduler()
    events = []
    class _Prefetch:
        def clear_inflight(self):
            events.append("old_source_batch_invalidated")

        def is_in_post_transition_delay(self):
            return False

    engine = SimpleNamespace(
        _prefetcher=_Prefetch(), _cache_runtime_stats={},
        thread_manager=scheduler, _runtime_generation=4,
        image_queue=None,
    )
    schedule_prefetch_after_runtime_ready(engine)
    assert events == ["old_source_batch_invalidated"]
    assert len(scheduler.callbacks) == 1
    assert scheduler.callbacks[0][0] == 0
    scheduler.callbacks.pop(0)[1]()
    assert engine._prefetch_resume_claim is None
    assert engine._cache_runtime_stats["prefetch_resume_runs"] == 1


def _solid_qimage(width: int, height: int, color: QColor) -> QImage:
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(color)
    return image


def _processing_targets(*displays) -> tuple[DisplayProcessingDescriptor, ...]:
    targets = []
    for index, display in enumerate(displays):
        size = display.get_target_size()
        dpr = float(getattr(display, "device_pixel_ratio", 1.0))
        targets.append(
            DisplayProcessingDescriptor(
                screen_index=index,
                target_size=QSize(size),
                logical_size=QSize(
                    max(1, int(round(size.width() / dpr))),
                    max(1, int(round(size.height() / dpr))),
                ),
                display_mode=display.display_mode,
                device_pixel_ratio=dpr,
            )
        )
    return tuple(targets)


def _prefetch_settings(**overrides):
    values = {
        "display.resample_filter": "lanczos",
        "display.sharpen_downscale": False,
        "display.same_image_all_monitors": False,
    }
    values.update(overrides)
    return SimpleNamespace(
        get_application_name=lambda: "Screensaver",
        get_bool=lambda key: bool(values[key]),
        get=lambda key: values[key],
    )


def test_rejected_display_candidate_uses_bounded_queue_replacement(monkeypatch):
    bad = SimpleNamespace(local_path=r"C:\wall\decompression-bomb.jpg", url=None)
    good = SimpleNamespace(local_path=r"C:\wall\replacement.jpg", url=None)
    queued = [bad, good]
    engine = SimpleNamespace(
        image_queue=SimpleNamespace(next=lambda: queued.pop(0) if queued else None)
    )
    attempted = []

    def _process(_engine, _display, display_index, meta, _lanczos, _sharpen, perf_trace=None, cover_targets=()):
        attempted.append((display_index, str(meta.local_path)))
        if meta is bad:
            return None
        return {"path": str(meta.local_path)}

    monkeypatch.setattr("engine.image_pipeline._process_display_image_candidate", _process)

    result, selected = _process_display_with_replacements(
        engine,
        object(),
        1,
        bad,
        'smooth',
        False,
        max_replacements=2,
        source_queue=engine.image_queue,
    )

    assert result == {"path": str(good.local_path)}
    assert selected is good
    assert attempted == [
        (1, str(bad.local_path)),
        (1, str(good.local_path)),
    ]


def test_same_image_replacement_stays_atomic_across_displays(monkeypatch):
    bad = SimpleNamespace(local_path=r"C:\wall\target-size-rejected.jpg", url=None)
    good = SimpleNamespace(local_path=r"C:\wall\common-replacement.jpg", url=None)
    queued = [good]
    engine = SimpleNamespace(
        image_queue=SimpleNamespace(next=lambda: queued.pop(0) if queued else None)
    )
    attempted = []

    def _process(_engine, _display, display_index, meta, _lanczos, _sharpen, perf_trace=None, cover_targets=()):
        attempted.append((display_index, str(meta.local_path)))
        if meta is bad and display_index == 1:
            return None
        return {"path": str(meta.local_path), "display": display_index}

    monkeypatch.setattr("engine.image_pipeline._process_display_image_candidate", _process)

    processed, selected = _process_same_image_with_replacements(
        engine,
        [object(), object()],
        bad,
        'smooth',
        False,
        max_replacements=1,
        source_queue=engine.image_queue,
    )

    assert selected is good
    assert [processed[index]["path"] for index in (0, 1)] == [
        str(good.local_path),
        str(good.local_path),
    ]
    assert attempted == [
        (0, str(bad.local_path)),
        (1, str(bad.local_path)),
        (0, str(good.local_path)),
        (1, str(good.local_path)),
    ]


def test_same_image_reuses_identical_transform_processing(monkeypatch):
    meta = SimpleNamespace(local_path=r"C:\wall\shared.jpg", url=None)
    engine = SimpleNamespace(image_queue=SimpleNamespace(next=lambda: None))
    targets = [
        SimpleNamespace(
            get_target_size=lambda: QSize(2560, 1440),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=1.0,
        ),
        SimpleNamespace(
            get_target_size=lambda: QSize(2560, 1440),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=1.0,
        ),
    ]
    calls = []
    shared_result = {"path": str(meta.local_path)}

    def _process(_engine, _display, display_index, _meta, _lanczos, _sharpen, perf_trace=None, cover_targets=()):
        calls.append(display_index)
        return shared_result

    monkeypatch.setattr("engine.image_pipeline._process_display_image_candidate", _process)

    processed, selected = _process_same_image_with_replacements(
        engine,
        targets,
        meta,
        'smooth',
        False,
        source_queue=engine.image_queue,
    )

    assert selected is meta
    assert calls == [0]
    assert processed[0] is processed[1]


def test_same_image_does_not_reuse_different_dpr_processing(monkeypatch):
    meta = SimpleNamespace(local_path=r"C:\wall\shared.jpg", url=None)
    engine = SimpleNamespace(image_queue=SimpleNamespace(next=lambda: None))
    targets = [
        SimpleNamespace(
            get_target_size=lambda: QSize(1920, 1080),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=1.0,
        ),
        SimpleNamespace(
            get_target_size=lambda: QSize(1920, 1080),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=2.0,
        ),
    ]
    calls = []

    def _process(_engine, _display, display_index, _meta, _lanczos, _sharpen, perf_trace=None, cover_targets=()):
        calls.append(display_index)
        return {"path": str(meta.local_path), "display": display_index}

    monkeypatch.setattr("engine.image_pipeline._process_display_image_candidate", _process)

    processed, selected = _process_same_image_with_replacements(
        engine,
        targets,
        meta,
        'smooth',
        False,
        source_queue=engine.image_queue,
    )

    assert selected is meta
    assert calls == [0, 1]
    assert processed[0] is not processed[1]


def test_previous_image_reuses_exact_source_transform_processing(monkeypatch):
    shared = SimpleNamespace(local_path=r"C:\wall\shared-previous.jpg", url=None)
    targets = [
        SimpleNamespace(
            get_target_size=lambda: QSize(2560, 1440),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=1.0,
        ),
        SimpleNamespace(
            get_target_size=lambda: QSize(2560, 1440),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=1.0,
        ),
    ]
    calls = []
    shared_result = {"path": str(shared.local_path)}

    def _process(_engine, _display, display_index, _meta, _lanczos, _sharpen, perf_trace=None, cover_targets=()):
        calls.append(display_index)
        return shared_result

    monkeypatch.setattr("engine.image_pipeline._process_display_image_candidate", _process)

    processed = _process_previous_images_with_exact_reuse(
        SimpleNamespace(),
        targets,
        [shared, shared],
        'lanczos',
        False,
    )

    assert calls == [0]
    assert processed[0] is processed[1]


def test_previous_image_keeps_different_source_or_dpr_processing_separate(monkeypatch):
    first = SimpleNamespace(local_path=r"C:\wall\first-previous.jpg", url=None)
    second = SimpleNamespace(local_path=r"C:\wall\second-previous.jpg", url=None)
    targets = [
        SimpleNamespace(
            get_target_size=lambda: QSize(1920, 1080),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=1.0,
        ),
        SimpleNamespace(
            get_target_size=lambda: QSize(1920, 1080),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=2.0,
        ),
    ]
    calls = []

    def _process(_engine, _display, display_index, meta, _lanczos, _sharpen, perf_trace=None, cover_targets=()):
        calls.append((display_index, str(meta.local_path)))
        return {"path": str(meta.local_path), "display": display_index}

    monkeypatch.setattr("engine.image_pipeline._process_display_image_candidate", _process)

    different_dpr = _process_previous_images_with_exact_reuse(
        SimpleNamespace(),
        targets,
        [first, first],
        'smooth',
        False,
    )
    different_sources = _process_previous_images_with_exact_reuse(
        SimpleNamespace(),
        [targets[0], targets[0]],
        [first, second],
        'smooth',
        False,
    )

    assert different_dpr[0] is not different_dpr[1]
    assert different_sources[0] is not different_sources[1]
    assert calls == [
        (0, str(first.local_path)),
        (1, str(first.local_path)),
        (0, str(first.local_path)),
        (1, str(second.local_path)),
    ]


def test_scaled_cache_keeps_equal_pixel_targets_separate_across_dpr():
    path = r"C:\\wall\\same-pixels-different-dpr.jpg"
    key_1x = _build_scaled_cache_key(
        path, 4, 4, DisplayMode.FILL, 'smooth', False, 1.0
    )
    key_2x = _build_scaled_cache_key(
        path, 4, 4, DisplayMode.FILL, 'smooth', False, 2.0
    )
    assert key_1x != key_2x

    image_1x = _solid_qimage(4, 4, QColor("navy"))
    image_2x = _solid_qimage(4, 4, QColor("blue"))
    store = {key_1x: image_1x, key_2x: image_2x}
    cache = SimpleNamespace(
        get=lambda key: store.get(key),
        put=lambda key, value: store.__setitem__(key, value),
        remove=lambda key: store.pop(key, None) is not None,
    )
    engine = SimpleNamespace(_image_cache=cache, _process_supervisor=None)
    meta = SimpleNamespace(local_path=path, url=None)

    first = _process_display_image_candidate(
        engine,
        SimpleNamespace(
            get_target_size=lambda: QSize(4, 4),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=1.0,
        ),
        0, meta, 'smooth', False,
    )
    second = _process_display_image_candidate(
        engine,
        SimpleNamespace(
            get_target_size=lambda: QSize(4, 4),
            display_mode=DisplayMode.FILL,
            device_pixel_ratio=2.0,
        ),
        1, meta, 'smooth', False,
    )

    assert first is not None and second is not None
    assert first.presentation_image.pixel_size == (4, 4)
    assert second.presentation_image.pixel_size == (4, 4)
    # Each DPR consumed its own derivative (navy vs blue), and both left the
    # cache once their presentation owned the pixels.
    assert first.presentation_image.rgba8[:3] == bytes(
        (QColor("navy").red(), QColor("navy").green(), QColor("navy").blue())
    )
    assert second.presentation_image.rgba8[:3] == bytes(
        (QColor("blue").red(), QColor("blue").green(), QColor("blue").blue())
    )
    assert store == {}


def test_scaled_cache_separates_every_filter_and_sharpen_choice():
    keys = {
        _build_scaled_cache_key("photo.png", 1920, 1080, DisplayMode.FILL, name, sharpen)
        for name in ("smooth", "hamming", "lanczos") for sharpen in (False, True)
    }
    assert len(keys) == 6


def test_exact_scaled_hit_is_consumed_without_probing_raw_or_rewriting_cache():
    path = r"C:\wall\display-ready.jpg"
    scaled_key = _build_scaled_cache_key(
        path,
        4,
        4,
        DisplayMode.FILL,
        'smooth',
        False,
        1.0,
    )
    scaled = _solid_qimage(4, 4, QColor("green"))
    gets = []
    puts = []
    removed = []

    def _get(key):
        gets.append(key)
        return scaled if key == scaled_key else None

    engine = SimpleNamespace(
        _image_cache=SimpleNamespace(
            get=_get,
            put=lambda key, value: puts.append((key, value)),
            remove=lambda key: removed.append(key) or True,
        ),
        _process_supervisor=None,
    )
    display = SimpleNamespace(
        get_target_size=lambda: QSize(4, 4),
        display_mode=DisplayMode.FILL,
        device_pixel_ratio=1.0,
    )

    result = _process_display_image_candidate(
        engine,
        display,
        0,
        SimpleNamespace(local_path=path, url=None),
        'smooth',
        False,
    )

    assert result is not None
    assert result.presentation_image.pixel_size == (4, 4)
    assert gets == [scaled_key]
    assert puts == []
    # The presentation owns the pixels now; the consumed derivative leaves the
    # cache instead of displacing the nearer lookahead.
    assert removed == [scaled_key]
    assert engine._cache_runtime_stats["scaled_consumed_released"] == 1
    assert "raw_hits" not in engine._cache_runtime_stats
    assert "raw_misses" not in engine._cache_runtime_stats


def test_worker_success_caches_neither_raw_nor_its_consumed_result(
    tmp_path,
    monkeypatch,
):
    path = tmp_path / "worker-first.png"
    source = _solid_qimage(8, 8, QColor("navy"))
    assert source.save(str(path))
    store = {}
    puts = []
    cache = SimpleNamespace(
        get=lambda key: store.get(key),
        put=lambda key, value: (puts.append(key), store.__setitem__(key, value)),
    )
    engine = SimpleNamespace(
        _image_cache=cache,
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
    )
    worker_image = _solid_qimage(4, 4, QColor("green"))
    monkeypatch.setattr(
        "engine.image_pipeline.load_image_via_worker",
        lambda *_args, **_kwargs: worker_image,
    )
    monkeypatch.setattr(
        "rendering.image_processor_async.AsyncImageProcessor.process_qimage",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("parent fallback must not run")
        ),
    )
    display = SimpleNamespace(
        get_target_size=lambda: QSize(4, 4),
        display_mode=DisplayMode.FILL,
        device_pixel_ratio=1.0,
    )

    result = _process_display_image_candidate(
        engine,
        display,
        0,
        SimpleNamespace(local_path=str(path), url=None),
        'smooth',
        False,
    )

    assert result is not None
    assert result.presentation_image.pixel_size == (4, 4)
    assert result.presentation_image.source_path == str(path)
    assert str(path) not in store
    # The result is consumed by this batch's presentation; caching it only
    # duplicated the frame (reused 1 time in 53 in the Windows evidence).
    assert puts == []
    assert engine._cache_runtime_stats["worker_requests"] == 1
    assert engine._cache_runtime_stats["worker_authority_failures"] == 0


def test_worker_failure_is_classified_and_never_runs_parent_fallback(
    tmp_path,
    monkeypatch,
):
    path = tmp_path / "worker-authority-failure.png"
    source = _solid_qimage(8, 8, QColor("purple"))
    assert source.save(str(path))
    store = {}
    cache = SimpleNamespace(
        get=lambda key: store.get(key),
        put=lambda key, value: store.__setitem__(key, value),
    )
    engine = SimpleNamespace(
        _image_cache=cache,
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
    )
    def _worker_outage(*_args, **_kwargs):
        raise ImageProcessingInfrastructureError("worker transport unavailable")

    monkeypatch.setattr(
        "engine.image_pipeline.load_image_via_worker",
        _worker_outage,
    )
    monkeypatch.setattr(
        "rendering.image_processor_async.AsyncImageProcessor.process_qimage",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("parent fallback must not run")
        ),
    )
    display = SimpleNamespace(
        get_target_size=lambda: QSize(4, 4),
        display_mode=DisplayMode.FILL,
        device_pixel_ratio=1.0,
    )

    with pytest.raises(ImageProcessingInfrastructureError):
        _process_display_image_candidate(
            engine,
            display,
            0,
            SimpleNamespace(local_path=str(path), url=None),
            'smooth',
            False,
        )

    assert store == {}
    assert engine._cache_runtime_stats["worker_requests"] == 1
    assert engine._cache_runtime_stats["worker_authority_failures"] == 1


def test_worker_candidate_rejection_remains_retryable_without_parent_fallback(
    tmp_path,
    monkeypatch,
):
    path = tmp_path / "worker-candidate-rejection.png"
    source = _solid_qimage(8, 8, QColor("orange"))
    assert source.save(str(path))
    engine = SimpleNamespace(
        _image_cache=SimpleNamespace(get=lambda _key: None, put=lambda *_args: None),
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
    )
    monkeypatch.setattr(
        "engine.image_pipeline.load_image_via_worker",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "rendering.image_processor_async.AsyncImageProcessor.process_qimage",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("parent fallback must not run")
        ),
    )
    display = SimpleNamespace(
        get_target_size=lambda: QSize(4, 4),
        display_mode=DisplayMode.FILL,
        device_pixel_ratio=1.0,
    )

    assert _process_display_image_candidate(
        engine,
        display,
        0,
        SimpleNamespace(local_path=str(path), url=None),
        'smooth',
        False,
    ) is None
    assert engine._cache_runtime_stats["worker_requests"] == 1
    assert engine._cache_runtime_stats["worker_authority_failures"] == 0


def test_previous_async_reports_rejection_when_submit_and_fallback_fail(
    monkeypatch,
):
    display = SimpleNamespace(
        get_target_size=lambda: QSize(4, 4),
        display_mode=DisplayMode.FILL,
        _device_pixel_ratio=1.0,
    )
    display_manager = SimpleNamespace(
        snapshot_processing_descriptors=lambda: _processing_targets(display)
    )

    class _RejectingThreads:
        def submit_compute_task(self, *_args, **_kwargs):
            raise RuntimeError("submission rejected")

    engine = SimpleNamespace(
        thread_manager=_RejectingThreads(),
        display_manager=display_manager,
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
        _runtime_generation=1,
        _shutting_down=False,
    )
    assert load_and_display_image_async_with_metas(
        engine,
        {0: SimpleNamespace(local_path=r"C:\wall\previous.jpg", url=None)},
    ) is False


def test_what_a_display_showed_is_kept_by_its_screen_and_shown_there_again(monkeypatch):
    """The first of three monitors is not selected: what is left is display 1 and 2, first and second in every list."""
    from engine import image_pipeline as pipeline
    from engine.screensaver_engine import ScreensaverEngine

    left, right = (SimpleNamespace(local_path=rf"C:\\wall\\{name}.jpg", url=None) for name in ("left", "right"))
    engine = SimpleNamespace(_display_image_history=[], _current_image=left)
    two = [SimpleNamespace(screen_index=1), SimpleNamespace(screen_index=2)]
    pipeline._record_display_history(engine, two, [left, right], {0, 1})
    assert [ScreensaverEngine._image_on_display(engine, screen) for screen in (0, 1, 2)] == [None, left, right]

    asked, tasks = [], []
    manager = SimpleNamespace(snapshot_processing_descriptors=lambda: tuple(
        SimpleNamespace(screen_index=screen) for screen in (2, 1, 0)))              # a monitor came, and the order changed
    monkeypatch.setattr(pipeline, "_snapshot_display_processing_targets", lambda _manager: _manager.snapshot_processing_descriptors())
    monkeypatch.setattr(pipeline, "image_processing_authority_available", lambda _engine: True)
    monkeypatch.setattr(pipeline, "_get_display_quality_settings", lambda _engine: ("lanczos", False))
    monkeypatch.setattr(pipeline, "_process_previous_images_with_exact_reuse",
                        lambda _engine, _targets, metas, *_how: asked.append(list(metas)))
    engine.display_manager, engine._runtime_generation, engine._shutting_down = manager, 1, False
    engine.thread_manager = SimpleNamespace(submit_compute_task=lambda task, **_how: tasks.append(task))
    assert load_and_display_image_async_with_metas(engine, engine._display_image_history[-1])
    tasks[0]()
    assert asked == [[right, left, left]]           # the one that came gets the first one's, and has it from now on
    assert [ScreensaverEngine._image_on_display(engine, screen) for screen in (0, 1, 2)] == [left, left, right]


def test_a_display_whose_picture_failed_keeps_the_one_it_shows():
    from engine import image_pipeline as pipeline

    engine = SimpleNamespace(_display_image_history=[])
    three = [SimpleNamespace(screen_index=screen) for screen in (0, 1, 2)]
    pipeline._record_display_history(engine, three, ["a", "b", "never shown"], {0, 1})
    pipeline._record_display_history(engine, three, ["c", "broken", "d"], {0, 2})
    assert engine._display_image_history == [{0: "a", 1: "b"}, {0: "c", 1: "b", 2: "d"}]


def test_normal_async_worker_authority_failure_does_not_advance_retry_queue(monkeypatch):
    display = SimpleNamespace(
        get_target_size=lambda: QSize(4, 4),
        display_mode=DisplayMode.FILL,
        _device_pixel_ratio=1.0,
    )
    pending_calls, nothing = [], []
    display_manager = SimpleNamespace(
        snapshot_processing_descriptors=lambda: _processing_targets(display),
        set_transition_work_pending=lambda value: pending_calls.append(value),
        picture_notice=SimpleNamespace(nothing_came=lambda engine: nothing.append(engine._loading_in_progress)),
    )

    class _Threads:
        def submit_compute_task(self, task, *, callback, category):
            assert category == "image.load_and_process"
            try:
                value = task()
            except Exception as exc:
                result = SimpleNamespace(success=False, result=None, error=exc)
            else:
                result = SimpleNamespace(success=True, result=value, error=None)
            callback(result)

        def run_on_ui_thread(self, callback):
            callback()

    queue_calls = []
    engine = SimpleNamespace(
        thread_manager=_Threads(),
        display_manager=display_manager,
        settings_manager=SimpleNamespace(
            get_bool=lambda key: True if key == "display.same_image_all_monitors" else False,
            get=lambda key: "smooth",
            get_application_name=lambda: "Screensaver",
        ),
        image_queue=SimpleNamespace(next=lambda: queue_calls.append(True)),
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
        _runtime_generation=1,
        _shutting_down=False,
        _loading_in_progress=True,
    )
    initial_meta = SimpleNamespace(local_path=r"C:\wall\valid.jpg", url=None)

    def _authority_failure(*_args, **_kwargs):
        raise ImageProcessingInfrastructureError("ImageWorker unavailable")

    monkeypatch.setattr(
        "engine.image_pipeline._process_same_image_with_replacements",
        _authority_failure,
    )

    assert load_and_display_image_async(engine, initial_meta) is True
    assert queue_calls == []
    assert engine._loading_in_progress is False
    assert pending_calls == [False]
    assert nothing == [False]                       # displays without a picture are told, once the load is over


@pytest.mark.parametrize("how", ["nothing_read", "hand_over_failed"])
def test_a_load_that_ends_without_a_picture_tells_the_displays(monkeypatch, how):
    from engine import image_pipeline as pipeline

    display = SimpleNamespace(get_target_size=lambda: QSize(4, 4), display_mode=DisplayMode.FILL)
    done, nothing = [], []
    engine = SimpleNamespace(
        display_manager=SimpleNamespace(
            snapshot_processing_descriptors=lambda: _processing_targets(display),
            set_transition_work_pending=lambda _value: None,
            picture_notice=SimpleNamespace(nothing_came=lambda engine: nothing.append(engine._loading_in_progress))),
        thread_manager=SimpleNamespace(
            submit_compute_task=lambda _task, **kw: done.append(kw["callback"]), run_on_ui_thread=lambda call: call()),
        settings_manager=_prefetch_settings(), image_queue=SimpleNamespace(next=lambda: None),
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
        _runtime_generation=1, _shutting_down=False, _loading_in_progress=True)
    assert pipeline.load_and_display_image_async(engine, SimpleNamespace(local_path=r"C:\wall\broken.jpg", url=None))
    assert nothing == []
    result = None if how == "nothing_read" else {"processed": None, "same_image": False}
    done[0](SimpleNamespace(success=True, result=result))
    assert nothing == [False]


def test_normal_async_retry_retains_existing_image_change_owner():
    display = SimpleNamespace(
        get_target_size=lambda: QSize(4, 4),
        display_mode=DisplayMode.FILL,
        _device_pixel_ratio=1.0,
    )
    pending_calls = []
    display_manager = SimpleNamespace(
        snapshot_processing_descriptors=lambda: _processing_targets(display),
        set_transition_work_pending=lambda value: pending_calls.append(value),
    )

    class _Threads:
        def __init__(self):
            self.callbacks = []

        def submit_compute_task(self, _task, *, callback, category):
            self.callbacks.append((callback, category))

        def run_on_ui_thread(self, callback):
            callback()

    threads = _Threads()
    retry_meta = SimpleNamespace(local_path=r"C:\wall\retry.jpg", url=None)
    queued = [retry_meta]
    engine = SimpleNamespace(
        thread_manager=threads,
        display_manager=display_manager,
        settings_manager=SimpleNamespace(
            get_bool=lambda key: True if key == "display.same_image_all_monitors" else False
        ),
        image_queue=SimpleNamespace(
            next=lambda: queued.pop(0) if queued else None,
        ),
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
        _runtime_generation=1,
        _shutting_down=False,
        _loading_in_progress=True,
    )
    initial_meta = SimpleNamespace(local_path=r"C:\wall\initial.jpg", url=None)

    assert load_and_display_image_async(engine, initial_meta) is True
    first_callback, first_category = threads.callbacks[0]
    assert first_category == "image.load_and_process"

    first_callback(SimpleNamespace(success=False, result=None))

    assert len(threads.callbacks) == 2
    assert threads.callbacks[1][1] == "image.load_and_process"
    assert engine._loading_in_progress is True
    assert pending_calls == []


@pytest.mark.parametrize("previous", [False, True])
@pytest.mark.parametrize("boundary", ["worker_start", "completion", "stagger", "unchanged"])
def test_foreground_image_batch_cannot_publish_from_a_replaced_source_queue(monkeypatch, previous, boundary):
    import threading
    from engine import image_pipeline as pipeline
    from engine.screensaver_engine import ScreensaverEngine

    display = SimpleNamespace(get_target_size=lambda: QSize(4, 4), display_mode=DisplayMode.FILL)
    published, pending, scheduled, tasks, asked_anew = [], [], [], [], []
    manager = SimpleNamespace(
        snapshot_processing_descriptors=lambda: _processing_targets(display, display),
        set_transition_work_pending=lambda value, **kw: pending.append((value, kw)),
        has_transition_work_pending=lambda: True,
    )
    threads = SimpleNamespace(
        submit_compute_task=lambda task, **kw: tasks.append((task, kw["callback"])),
        run_on_ui_thread=lambda callback: callback(),
        single_shot=lambda delay, callback: scheduled.append(callback),
    )
    engine = SimpleNamespace(
        display_manager=manager, thread_manager=threads, settings_manager=_prefetch_settings(),
        image_queue=SimpleNamespace(next=lambda: None), _runtime_generation=1, _shutting_down=False,
        _loading_in_progress=True, _loading_lock=threading.Lock(), _refresh_transition_gate=None,
        _process_supervisor=SimpleNamespace(is_running=lambda _: True),
        _display_image_history=[], rss_coordinator=None,
    )
    monkeypatch.setattr("engine.engine_rss.show_first_picture",
                        lambda _engine, _coordinator, queue: asked_anew.append((queue, engine._loading_in_progress)))
    engine._clear_unaccepted_image_change_work = lambda: ScreensaverEngine._clear_unaccepted_image_change_work(engine)
    meta = SimpleNamespace(local_path=r"C:\removed\image.jpg", url=None)
    processed = {i: SimpleNamespace(presentation_image=object(), path=meta.local_path) for i in range(2)}
    process_calls = []

    def process(*args, **kwargs):
        process_calls.append(True)
        return processed

    monkeypatch.setattr(pipeline, "_process_previous_images_with_exact_reuse", process)
    monkeypatch.setattr(pipeline, "_process_display_with_replacements",
                        lambda *args, **kwargs: (process()[args[2]], meta))
    monkeypatch.setattr(pipeline, "_image_batch_display_stagger_ms", lambda _: 30)
    monkeypatch.setattr(pipeline, "_apply_display_presentation_with_perf",
                        lambda *args, **kwargs: published.append(kwargs["display_index"]))
    monkeypatch.setattr(pipeline, "schedule_prefetch", lambda _: None)
    if previous:
        assert pipeline.load_and_display_image_async_with_metas(engine, {0: meta, 1: meta})
    else:
        assert pipeline.load_and_display_image_async(engine, meta)
    task, complete = tasks[0]
    if boundary in ("worker_start", "completion"):
        engine.image_queue = object()
    if boundary == "worker_start":
        result = task()
        assert result is None and process_calls == []
    else:
        result = {"processed": processed, "same_image": False}
    complete(SimpleNamespace(success=True, result=result))
    if boundary in ("worker_start", "completion"):
        assert published == [] and engine._display_image_history == []
        assert engine._loading_in_progress is False and pending == [(False, {})]
        # The new sources' own request was passed over while this load ran: it is made again, now that it is over.
        assert asked_anew == ([] if previous else [(engine.image_queue, False)])
    else:
        assert asked_anew == [] and published == [0] and len(scheduled) == 1
        if boundary == "stagger":
            engine.image_queue = object()
        scheduled[0]()
        assert published == ([0] if boundary == "stagger" else [0, 1])
        if boundary == "stagger":
            assert pending[-1] == (False, {"screen_index": 1})


@pytest.mark.parametrize("same_image", [False, True])
def test_candidate_failure_after_source_replacement_cannot_advance_new_queue(monkeypatch, same_image):
    old_reads, new_reads = [], []
    old_queue = SimpleNamespace(next=lambda: old_reads.append(True))
    new_queue = SimpleNamespace(next=lambda: new_reads.append(True))
    engine = SimpleNamespace(image_queue=old_queue)
    meta = SimpleNamespace(local_path=r"C:\removed\bad.jpg", url=None)

    def fail_after_replacement(*args, **kwargs):
        engine.image_queue = new_queue
        return None

    monkeypatch.setattr("engine.image_pipeline._process_display_image_candidate", fail_after_replacement)
    if same_image:
        result, selected = _process_same_image_with_replacements(
            engine, [object()], meta, "smooth", False, source_queue=old_queue)
        assert result == {}
    else:
        result, selected = _process_display_with_replacements(
            engine, object(), 0, meta, "smooth", False, source_queue=old_queue)
        assert result is None
    assert selected is None and old_reads == [] and new_reads == []


def test_normal_async_quick_handoff_never_materializes_qpixmap_on_ui() -> None:
    source = inspect.getsource(load_and_display_image_async)
    assert "_apply_display_presentation_with_perf" in source
    assert "_pixmap_from_image_with_perf" not in source
    assert "QPixmap.fromImage" not in source


def test_cache_trace_can_emit_loud_fallback_records(monkeypatch, caplog):
    monkeypatch.setattr("engine.image_pipeline.is_cache_logging_enabled", lambda: True)

    with caplog.at_level(logging.WARNING, logger="engine.image_pipeline"):
        _cache_trace("[FALLBACK] Worker fallback reason=%s", "scaled_miss", level=logging.WARNING)

    assert any(record.levelno == logging.WARNING for record in caplog.records)
    assert "[CACHE] [FALLBACK] Worker fallback reason=scaled_miss" in caplog.text


def test_legacy_cached_pixmap_variant_api_is_absent() -> None:
    import engine.image_pipeline as image_pipeline_module

    assert not hasattr(image_pipeline_module, "_get_cached_pixmap_variants")
    source = inspect.getsource(image_pipeline_module)
    assert "QPixmap.fromImage" not in source
    assert "def load_and_display_image(" not in source


def test_schedule_prefetch_uses_preview_upcoming_and_registers_scaled_requests():
    path_a = r"C:\wall\one.jpg"
    path_b = r"C:\wall\two.jpg"
    previewed = [
        SimpleNamespace(local_path=path_a, url=None),
        SimpleNamespace(local_path=path_b, url=None),
    ]

    class _FakeQueue:
        def preview_upcoming(self, count):
            assert count == 4
            return previewed

    class _FakeCache:
        def contains(self, key):
            return False

    class _FakePrefetcher:
        def __init__(self):
            self.paths = None
            self.requests = None

        def prefetch_paths(self, paths):
            self.paths = list(paths)

        def register_scaled_requests(self, requests):
            self.requests = list(requests)

    fake_prefetcher = _FakePrefetcher()
    display = SimpleNamespace(
        get_target_size=lambda: QSize(3840, 2160),
        display_mode=DisplayMode.FIT,
    )
    settings_manager = _prefetch_settings()
    engine = SimpleNamespace(
        image_queue=_FakeQueue(),
        _prefetcher=fake_prefetcher,
        _prefetch_ahead=4,
        display_manager=SimpleNamespace(
            has_running_transition=lambda: False,
            has_transition_work_pending=lambda: False,
            snapshot_processing_descriptors=lambda: _processing_targets(display),
        ),
        _image_cache=_FakeCache(),
        settings_manager=settings_manager,
        _cache_runtime_stats={},
    )

    schedule_prefetch(engine)

    assert fake_prefetcher.paths is None
    assert fake_prefetcher.requests is not None
    assert len(fake_prefetcher.requests) == 2
    assert {
        req["cache_key"] for req in fake_prefetcher.requests
    } == {
        _build_scaled_cache_key(path_a, 3840, 2160, DisplayMode.FIT, 'lanczos', False),
        _build_scaled_cache_key(path_b, 3840, 2160, DisplayMode.FIT, 'lanczos', False),
    }
    assert engine._cache_runtime_stats["scaled_prefetch_requests"] == 2


def test_schedule_prefetch_does_not_decode_raw_for_display_ready_preview():
    ready_path = r"C:\wall\ready.jpg"
    missing_path = r"C:\wall\missing.jpg"
    previewed = [
        SimpleNamespace(local_path=ready_path, url=None),
        SimpleNamespace(local_path=missing_path, url=None),
    ]

    class _FakeQueue:
        def preview_upcoming(self, _count):
            return previewed

    ready_key = _build_scaled_cache_key(
        ready_path,
        3840,
        2160,
        DisplayMode.FILL,
        'lanczos',
        False,
    )

    class _FakeCache:
        def contains(self, key):
            return key == ready_key

    class _FakePrefetcher:
        def __init__(self):
            self.paths = []
            self.requests = []

        def prefetch_paths(self, paths):
            self.paths.extend(paths)

        def register_scaled_requests(self, requests):
            self.requests.extend(requests)
            return len(requests)

    prefetcher = _FakePrefetcher()
    display = SimpleNamespace(
        get_target_size=lambda: QSize(3840, 2160),
        display_mode=DisplayMode.FILL,
    )
    settings_manager = _prefetch_settings()
    engine = SimpleNamespace(
        image_queue=_FakeQueue(),
        _prefetcher=prefetcher,
        _prefetch_ahead=2,
        display_manager=SimpleNamespace(
            has_running_transition=lambda: False,
            has_transition_work_pending=lambda: False,
            snapshot_processing_descriptors=lambda: _processing_targets(display),
        ),
        _image_cache=_FakeCache(),
        settings_manager=settings_manager,
        _cache_runtime_stats={},
    )

    schedule_prefetch(engine)

    assert prefetcher.paths == []
    assert [request["path"] for request in prefetcher.requests] == [missing_path]
    assert engine._cache_runtime_stats["prefetch_source_paths"] == 1
    assert (
        engine._cache_runtime_stats["prefetch_skipped_display_ready"]
        == 1
    )


def test_schedule_prefetch_with_all_display_ready_variants_creates_no_work():
    paths = [r"C:\wall\ready-one.jpg", r"C:\wall\ready-two.jpg"]
    previewed = [SimpleNamespace(local_path=path, url=None) for path in paths]

    class _FakeQueue:
        def preview_upcoming(self, _count):
            return previewed

    ready_keys = {
        _build_scaled_cache_key(
            path,
            1920,
            1080,
            DisplayMode.FIT,
            'lanczos',
            False,
        )
        for path in paths
    }

    class _FakeCache:
        def contains(self, key):
            return key in ready_keys

    class _FakePrefetcher:
        def __init__(self):
            self.prefetch_calls = []
            self.register_calls = []

        def prefetch_paths(self, paths):
            self.prefetch_calls.append(list(paths))

        def register_scaled_requests(self, requests):
            self.register_calls.append(list(requests))

    prefetcher = _FakePrefetcher()
    display = SimpleNamespace(
        get_target_size=lambda: QSize(1920, 1080),
        display_mode=DisplayMode.FIT,
    )
    engine = SimpleNamespace(
        image_queue=_FakeQueue(),
        _prefetcher=prefetcher,
        _prefetch_ahead=2,
        display_manager=SimpleNamespace(
            has_running_transition=lambda: False,
            has_transition_work_pending=lambda: False,
            snapshot_processing_descriptors=lambda: _processing_targets(display),
        ),
        _image_cache=_FakeCache(),
        settings_manager=_prefetch_settings(),
        _cache_runtime_stats={},
    )

    schedule_prefetch(engine)

    assert prefetcher.prefetch_calls == []
    # R144: an empty plan must still wake/prune already-paused source intents.
    # This registers no new decode work and is not a scheduler or poll loop.
    assert prefetcher.register_calls == [[]]
    assert engine._cache_runtime_stats["prefetch_source_paths"] == 0
    assert (
        engine._cache_runtime_stats["prefetch_skipped_display_ready"]
        == 2
    )


def test_schedule_prefetch_different_images_aligns_requests_to_display_order():
    paths = [
        r"C:\wall\one.jpg",
        r"C:\wall\two.jpg",
        r"C:\wall\three.jpg",
        r"C:\wall\four.jpg",
    ]
    previewed = [SimpleNamespace(local_path=path, url=None) for path in paths]

    class _FakeQueue:
        def preview_upcoming(self, count):
            return previewed

    class _FakeCache:
        def contains(self, key):
            return False

    class _FakePrefetcher:
        def __init__(self):
            self.requests = None

        def prefetch_paths(self, paths):
            self.paths = list(paths)

        def register_scaled_requests(self, requests):
            self.requests = list(requests)

    display_a = SimpleNamespace(get_target_size=lambda: QSize(1920, 1080), display_mode=DisplayMode.FILL)
    display_b = SimpleNamespace(get_target_size=lambda: QSize(1280, 720), display_mode=DisplayMode.FIT)
    settings_manager = _prefetch_settings()
    fake_prefetcher = _FakePrefetcher()
    engine = SimpleNamespace(
        image_queue=_FakeQueue(),
        _prefetcher=fake_prefetcher,
        _prefetch_ahead=4,
        display_manager=SimpleNamespace(
            has_running_transition=lambda: False,
            has_transition_work_pending=lambda: False,
            snapshot_processing_descriptors=lambda: _processing_targets(
                display_a, display_b
            ),
        ),
        _image_cache=_FakeCache(),
        settings_manager=settings_manager,
        _cache_runtime_stats={},
    )

    schedule_prefetch(engine)

    assert fake_prefetcher.requests is not None
    assert len(fake_prefetcher.requests) == 4
    assert [request["cache_key"] for request in fake_prefetcher.requests] == [
        _build_scaled_cache_key(paths[0], 1920, 1080, DisplayMode.FILL, 'lanczos', False),
        _build_scaled_cache_key(paths[1], 1280, 720, DisplayMode.FIT, 'lanczos', False),
        _build_scaled_cache_key(paths[2], 1920, 1080, DisplayMode.FILL, 'lanczos', False),
        _build_scaled_cache_key(paths[3], 1280, 720, DisplayMode.FIT, 'lanczos', False),
    ]
    assert engine._cache_runtime_stats["scaled_prefetch_requests"] == 4


def test_schedule_prefetch_same_image_prioritizes_first_preview_for_all_display_sizes():
    paths = [
        r"C:\wall\one.jpg",
        r"C:\wall\two.jpg",
        r"C:\wall\three.jpg",
    ]
    previewed = [SimpleNamespace(local_path=path, url=None) for path in paths]

    class _FakeQueue:
        def preview_upcoming(self, count):
            return previewed

    class _FakeCache:
        def contains(self, key):
            return False

    class _FakePrefetcher:
        def __init__(self):
            self.requests = None

        def prefetch_paths(self, paths):
            self.paths = list(paths)

        def register_scaled_requests(self, requests):
            self.requests = list(requests)

    display_a = SimpleNamespace(get_target_size=lambda: QSize(1920, 1080), display_mode=DisplayMode.FILL)
    display_b = SimpleNamespace(get_target_size=lambda: QSize(1280, 720), display_mode=DisplayMode.FIT)
    settings_manager = _prefetch_settings(**{"display.same_image_all_monitors": True})
    fake_prefetcher = _FakePrefetcher()
    engine = SimpleNamespace(
        image_queue=_FakeQueue(),
        _prefetcher=fake_prefetcher,
        _prefetch_ahead=3,
        display_manager=SimpleNamespace(
            has_running_transition=lambda: False,
            has_transition_work_pending=lambda: False,
            snapshot_processing_descriptors=lambda: _processing_targets(
                display_a, display_b
            ),
        ),
        _image_cache=_FakeCache(),
        settings_manager=settings_manager,
        _cache_runtime_stats={},
    )

    schedule_prefetch(engine)

    assert fake_prefetcher.requests is not None
    assert [request["cache_key"] for request in fake_prefetcher.requests] == [
        _build_scaled_cache_key(paths[0], 1920, 1080, DisplayMode.FILL, 'lanczos', False),
        _build_scaled_cache_key(paths[0], 1280, 720, DisplayMode.FIT, 'lanczos', False),
        _build_scaled_cache_key(paths[1], 1920, 1080, DisplayMode.FILL, 'lanczos', False),
        _build_scaled_cache_key(paths[2], 1920, 1080, DisplayMode.FILL, 'lanczos', False),
    ]
    assert engine._cache_runtime_stats["scaled_prefetch_requests"] == 4


def test_notify_transition_complete_tracks_resume_counts():
    scheduler = _FakeScheduler()

    class _FakePrefetcher:
        def notify_transition_complete(self):
            self.notified = True

        def get_post_transition_delay_ms(self):
            return 75

    engine = SimpleNamespace(
        _prefetcher=_FakePrefetcher(),
        _prefetch_resume_scheduled=False,
        _cache_runtime_stats={},
        image_queue=None,
        thread_manager=scheduler,
    )

    notify_transition_complete(engine, screen_index=1)

    assert engine._cache_runtime_stats["prefetch_resume_scheduled"] == 1
    assert scheduler.callbacks and scheduler.callbacks[0][0] == 75

    scheduler.callbacks[0][1]()

    assert engine._prefetch_resume_scheduled is False
    assert engine._cache_runtime_stats["prefetch_resume_runs"] == 1


def test_notify_transition_complete_rearms_resume_while_other_display_is_pending():
    scheduler = _FakeScheduler()

    pending_state = {"pending": True}

    class _FakeDisplayManager:
        def has_running_transition(self):
            return False

        def has_transition_work_pending(self):
            return pending_state["pending"]

    class _FakePrefetcher:
        def notify_transition_complete(self):
            self.notified = True

        def get_post_transition_delay_ms(self):
            return 75

    engine = SimpleNamespace(
        _prefetcher=_FakePrefetcher(),
        _prefetch_resume_scheduled=False,
        _cache_runtime_stats={},
        image_queue=None,
        display_manager=_FakeDisplayManager(),
        thread_manager=scheduler,
    )

    notify_transition_complete(engine, screen_index=0)

    # Other-display transition work is still pending: the resume claim is
    # registered but the pipeline does NOT schedule a periodic recheck. It waits
    # for the next authoritative transition-complete event rather than polling.
    assert engine._cache_runtime_stats["prefetch_resume_scheduled"] == 1
    assert engine._prefetch_resume_claim is not None
    assert scheduler.callbacks == []

    # The pending display's transition completes and fires the event again; the
    # standing claim is now scheduled after the post-transition delay.
    pending_state["pending"] = False
    notify_transition_complete(engine, screen_index=0)

    assert scheduler.callbacks and scheduler.callbacks[0][0] == 75

    scheduler.callbacks.pop(0)[1]()

    assert engine._prefetch_resume_claim is None
    assert engine._cache_runtime_stats["prefetch_resume_runs"] == 1


def test_notify_transition_complete_rearms_until_prefetcher_cooldown_expires(monkeypatch):
    scheduler = _FakeScheduler()

    cooldown_state = {"remaining": 17, "active": True}
    schedule_calls = []

    class _FakeDisplayManager:
        def has_running_transition(self):
            return False

        def has_transition_work_pending(self):
            return False

    class _FakePrefetcher:
        def notify_transition_complete(self):
            self.notified = True

        def get_post_transition_delay_ms(self):
            return 75

        def is_in_post_transition_delay(self):
            return cooldown_state["active"]

        def get_remaining_post_transition_delay_ms(self):
            return cooldown_state["remaining"]

    engine = SimpleNamespace(
        _prefetcher=_FakePrefetcher(),
        _prefetch_resume_scheduled=False,
        _cache_runtime_stats={},
        image_queue=None,
        display_manager=_FakeDisplayManager(),
        thread_manager=scheduler,
    )

    monkeypatch.setattr("engine.image_pipeline.schedule_prefetch", lambda eng: schedule_calls.append(eng))

    notify_transition_complete(engine, screen_index=0)

    assert engine._cache_runtime_stats["prefetch_resume_scheduled"] == 1
    assert scheduler.callbacks and scheduler.callbacks[0][0] == 75

    scheduler.callbacks.pop(0)[1]()

    # Cooldown still active: the claim stays pending and reschedules itself for the
    # remaining cooldown window (event-driven honoring of the prefetcher delay).
    assert engine._prefetch_resume_claim is not None
    assert engine._cache_runtime_stats.get("prefetch_resume_runs", 0) == 0
    assert scheduler.callbacks and scheduler.callbacks[0][0] == 17
    assert schedule_calls == []

    cooldown_state["active"] = False
    scheduler.callbacks.pop(0)[1]()

    assert engine._prefetch_resume_claim is None
    assert engine._cache_runtime_stats["prefetch_resume_runs"] == 1
    assert schedule_calls == [engine]


def test_prefetch_resume_leaves_no_reference_cycle_per_rotation(monkeypatch):
    """R-99: the resume callback used to re-arm itself from inside its own
    closure, which left one garbage cycle for the cyclic GC every rotation."""
    import gc

    scheduler = _FakeScheduler()
    cooldown = {"active": True}

    class _FakeDisplayManager:
        def has_running_transition(self):
            return False

        def has_transition_work_pending(self):
            return False

    class _FakePrefetcher:
        def notify_transition_complete(self):
            pass

        def get_post_transition_delay_ms(self):
            return 75

        def is_in_post_transition_delay(self):
            return cooldown["active"]

        def get_remaining_post_transition_delay_ms(self):
            return 17

    engine = SimpleNamespace(
        _prefetcher=_FakePrefetcher(), _prefetch_resume_scheduled=False,
        _cache_runtime_stats={}, image_queue=None,
        display_manager=_FakeDisplayManager(), thread_manager=scheduler,
    )
    monkeypatch.setattr("engine.image_pipeline.schedule_prefetch", lambda eng: None)

    gc.collect()
    gc.set_debug(gc.DEBUG_SAVEALL)
    try:
        for _ in range(20):
            cooldown["active"] = True
            notify_transition_complete(engine, screen_index=0)
            scheduler.callbacks.pop(0)[1]()  # re-arms through the cooldown
            cooldown["active"] = False
            scheduler.callbacks.pop(0)[1]()  # runs
        assert engine._cache_runtime_stats["prefetch_resume_runs"] == 20
        gc.collect()
        leaked = [
            obj for obj in gc.garbage
            if type(obj).__name__ == "function"
            and getattr(obj, "__module__", "") == "engine.image_pipeline"
        ]
    finally:
        gc.set_debug(0)
        gc.garbage.clear()
    assert leaked == []


def test_image_pipeline_does_not_use_direct_qtimer_single_shot():
    import inspect
    import engine.image_pipeline as image_pipeline

    assert "QTimer.singleShot" not in inspect.getsource(image_pipeline)


def test_cover_targets_are_every_selected_display_sorted_and_deduplicated():
    """Both workers receive the same set, whatever the display order (Image_Quality.md, Decoding)."""
    from engine.image_pipeline import _cover_targets

    four_k = SimpleNamespace(get_target_size=lambda: QSize(3840, 2160), display_mode=DisplayMode.FILL)
    hd = SimpleNamespace(get_target_size=lambda: QSize(1920, 1080), display_mode=DisplayMode.FIT)
    twin = SimpleNamespace(get_target_size=lambda: QSize(3840, 2160), display_mode=DisplayMode.FILL)
    expected = ((1920, 1080, "fit"), (3840, 2160, "fill"))
    assert _cover_targets(_processing_targets(four_k, hd, twin)) == expected
    assert _cover_targets(_processing_targets(hd, four_k)) == expected
    # A display that cannot describe itself turns the reduction off.
    assert _cover_targets([four_k, SimpleNamespace()]) == ()


def test_prefetch_requests_and_batch_carry_the_selected_displays():
    from engine.image_pipeline import _build_prefetch_scaled_requests, derive_prefetch_via_worker
    from core.process.types import MessageType, WorkerType

    four_k = SimpleNamespace(get_target_size=lambda: QSize(3840, 2160), display_mode=DisplayMode.FILL)
    hd = SimpleNamespace(get_target_size=lambda: QSize(1920, 1080), display_mode=DisplayMode.FIT)
    engine = SimpleNamespace(
        _image_cache=SimpleNamespace(contains=lambda _key: False),
        display_manager=SimpleNamespace(snapshot_processing_descriptors=lambda: _processing_targets(four_k, hd)),
        settings_manager=_prefetch_settings(),
        _cache_runtime_stats={},
    )
    requests = _build_prefetch_scaled_requests(
        engine, [r"C:\wall\one.jpg"], engine.display_manager.snapshot_processing_descriptors())
    assert requests
    assert {req["cover_targets"] for req in requests} == {((1920, 1080, "fit"), (3840, 2160, "fill"))}

    sent = {}

    def _send_message(worker_type, msg_type, payload):
        sent.update(worker_type=worker_type, msg_type=msg_type, payload=payload)
        return "corr"

    engine._process_supervisor = SimpleNamespace(
        is_running=lambda _worker: True,
        send_message=_send_message,
        register_response_callback=lambda *_args, **_kwargs: True,
        abandon_response=lambda *_args, **_kwargs: None,
    )
    engine._runtime_generation = 1
    derive_prefetch_via_worker(engine, r"C:\wall\one.jpg", requests, 1, lambda *_args: None)
    assert sent["worker_type"] == WorkerType.IMAGE_PREFETCH
    assert sent["msg_type"] == MessageType.IMAGE_PREFETCH_BATCH
    assert sent["payload"]["cover_targets"] == [[1920, 1080, "fit"], [3840, 2160, "fill"]]


def test_foreground_request_carries_cover_targets_and_forgets_undecodable_sources(caplog):
    from engine.image_pipeline import load_image_via_worker
    from core.process.types import MessageType, WorkerResponse

    sent = {}
    removed = []

    def _send(_worker_type, _msg_type, *, payload, timeout_ms):
        sent.update(payload)
        return WorkerResponse(
            msg_type=MessageType.IMAGE_RESULT,
            seq_no=1,
            correlation_id="c",
            success=False,
            error="over the 512 MB cap",
            payload={"undecodable": True},
        )

    display_manager = object()
    engine = SimpleNamespace(
        _process_supervisor=SimpleNamespace(
            is_running=lambda _worker: True,
            send_request_and_await_response=_send,
            dispose_response=lambda *_args, **_kwargs: None,
        ),
        _runtime_generation=3,
        _shutting_down=False,
        display_manager=display_manager,
        image_queue=SimpleNamespace(remove_image=lambda path: removed.append(path) or True),
    )
    with caplog.at_level(logging.WARNING):
        result = load_image_via_worker(
            engine,
            r"C:\wall\huge.jpg",
            3840,
            2160,
            display_mode="fill",
            resample_filter="smooth",
            sharpen=False,
            cover_targets=((3840, 2160, "fill"),),
        )
    assert result is None
    assert sent["cover_targets"] == [[3840, 2160, "fill"]]
    assert removed == [r"C:\wall\huge.jpg"]
    assert "Skipping undecodable image for this session" in caplog.text

    # An ordinary rejection (no ``undecodable`` mark) stays retryable: the queue keeps the path.
    removed.clear()

    def _plain(_worker_type, _msg_type, *, payload, timeout_ms):
        return WorkerResponse(
            msg_type=MessageType.IMAGE_RESULT, seq_no=2, correlation_id="d", success=False, error="File not found",
        )

    engine._process_supervisor.send_request_and_await_response = _plain
    assert load_image_via_worker(
        engine, r"C:\wall\gone.jpg", 3840, 2160, display_mode="fill", resample_filter="smooth", sharpen=False,
    ) is None
    assert removed == []
