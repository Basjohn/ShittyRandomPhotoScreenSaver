"""Image Loading Pipeline - Extracted from screensaver_engine.py.

Contains image loading, prescaling, prefetching, and display coordination
logic. All functions accept the engine instance as the first parameter
to preserve the original interface.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from functools import partial
from typing import Any, Callable, Dict, Iterable, List, Optional, TYPE_CHECKING
import time

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage

from core.logging.logger import (
    get_logger,
    is_cache_logging_enabled,
    is_perf_metrics_enabled,
    is_verbose_logging,
)
from core.logging.tags import TAG_WORKER, TAG_PERF, TAG_ASYNC
from core.constants.timing import FIRST_IMAGE_STAGGER_MS, PREFETCH_STAGGER_MS, TRANSITION_STAGGER_MS
from core.threading.manager import ThreadManager
from core.process.types import WorkerType, MessageType
from core.task_control import ExpectedTaskCancellation
from core.settings import SettingsManager
from core.settings.default_contract import require_canonical_default
from rendering.display_modes import DisplayMode
from rendering.image_decode import MAX_COVER_TARGETS
from rendering.quick.display_processing import DisplayProcessingDescriptor
from rendering.quick.display_image_route import presentation_image_from_processed_qimage
from rendering.quick.image_state import PresentationImage
from sources.base_provider import ImageMetadata

if TYPE_CHECKING:
    from engine.image_change_trace import ImageChangePerfTrace
    from engine.screensaver_engine import ScreensaverEngine

logger = get_logger(__name__)


class ImageProcessingAbortError(RuntimeError):
    """Non-media failure that must abort this image-change transaction.

    Candidate decode/prescale rejection remains ordinary ``None`` so bounded
    replacement can continue. Subclasses represent reasons that must *not* mark
    the candidate bad or advance the retry queue.
    """


class ImageProcessingInfrastructureError(ImageProcessingAbortError):
    """Required async image-processing authority/transport contract failed."""


class ImageProcessingStaleRuntimeError(ImageProcessingAbortError, ExpectedTaskCancellation):
    """The submitting display/runtime generation retired before completion: an exit or a rebuild, never a fault."""


def _abort_level(exc: BaseException) -> int:
    return logging.INFO if isinstance(exc, ExpectedTaskCancellation) else logging.ERROR


def image_processing_authority_available(engine: "ScreensaverEngine") -> bool:
    """Return whether the required foreground ImageWorker is currently live."""

    supervisor = getattr(engine, "_process_supervisor", None)
    return bool(supervisor and supervisor.is_running(WorkerType.IMAGE))



def _capture_runtime_identity(engine: "ScreensaverEngine") -> tuple[int, object | None]:
    capture = getattr(engine, "_capture_runtime_identity", None)
    if callable(capture):
        return capture()
    return (
        int(getattr(engine, "_runtime_generation", 0)),
        getattr(engine, "display_manager", None),
    )


def _runtime_identity_is_current(
    engine: "ScreensaverEngine",
    generation: int,
    display_manager: object | None,
    *,
    label: str,
) -> bool:
    check = getattr(engine, "_is_runtime_identity_current", None)
    if callable(check):
        current = bool(check(generation, display_manager))
    else:
        current = (
            int(getattr(engine, "_runtime_generation", generation)) == int(generation)
            and getattr(engine, "display_manager", None) is display_manager
            and not bool(getattr(engine, "_shutting_down", False))
        )
    if not current:
        record = getattr(engine, "_record_stale_runtime_callback", None)
        if callable(record):
            record(label, generation)
        else:
            logger.info(
                "[LIFECYCLE] Rejected stale image callback label=%s generation=%d",
                label,
                generation,
            )
    return current


def _source_queue_is_current(engine: "ScreensaverEngine", queue: object | None, *, label: str) -> bool:
    """A source rebuild can replace the queue while keeping the display generation."""
    if getattr(engine, "image_queue", None) is queue:
        return True
    logger.info("[SOURCES] Rejected image work from a replaced source queue label=%s", label)
    return False


def _schedule_engine_delay(
    engine: "ScreensaverEngine",
    delay_ms: int,
    func: Callable[[], None],
    *,
    reason: str,
    display_index: int | None = None,
    callable_label: str | None = None,
) -> None:
    """Route delayed UI work through ThreadManager with runtime ownership."""
    scheduler = getattr(engine, "thread_manager", None)
    runtime_generation, display_manager = _capture_runtime_identity(engine)
    normalized_delay_ms = max(0, int(delay_ms))
    perf_enabled = is_perf_metrics_enabled()
    scheduled_ts = time.perf_counter() if perf_enabled else 0.0
    due_ts = scheduled_ts + (normalized_delay_ms / 1000.0)
    callback_name = ""
    if perf_enabled:
        callback_name = str(
            callable_label
            or getattr(func, "__qualname__", None)
            or getattr(func, "__name__", None)
            or type(func).__name__
        )[-160:]

    def _run_if_current() -> None:
        started_ts = time.perf_counter() if perf_enabled else 0.0
        guard_finished_ts: float | None = None
        callback_started_ts: float | None = None
        outcome = "stale"
        try:
            is_current = _runtime_identity_is_current(
                engine,
                runtime_generation,
                display_manager,
                label=reason,
            )
            guard_finished_ts = time.perf_counter() if perf_enabled else 0.0
            if not is_current:
                return
            outcome = "completed"
            callback_started_ts = guard_finished_ts
            func()
        except Exception:
            outcome = "error"
            raise
        finally:
            if perf_enabled:
                finished_ts = time.perf_counter()
                effective_guard_finished_ts = (
                    guard_finished_ts
                    if guard_finished_ts is not None
                    else finished_ts
                )
                guard_ms = max(
                    0.0,
                    (effective_guard_finished_ts - started_ts) * 1000.0,
                )
                callback_ms = (
                    max(0.0, (finished_ts - callback_started_ts) * 1000.0)
                    if callback_started_ts is not None
                    else 0.0
                )
                logger.info(
                    "[PERF] [IMAGE_UI_DELAY] reason=%s display=%s callable=%s "
                    "generation=%d delay_ms=%d queue_late_ms=%.2f "
                    "guard_ms=%.2f callback_ms=%.2f total_age_ms=%.2f "
                    "scheduled_mono_ms=%.3f due_mono_ms=%.3f "
                    "start_mono_ms=%.3f end_mono_ms=%.3f outcome=%s",
                    reason,
                    display_index if display_index is not None else "shared",
                    callback_name,
                    runtime_generation,
                    normalized_delay_ms,
                    max(0.0, (started_ts - due_ts) * 1000.0),
                    guard_ms,
                    callback_ms,
                    max(0.0, (finished_ts - scheduled_ts) * 1000.0),
                    scheduled_ts * 1000.0,
                    due_ts * 1000.0,
                    started_ts * 1000.0,
                    finished_ts * 1000.0,
                    outcome,
                )

    _run_if_current._srpss_runtime_generation = runtime_generation

    try:
        if scheduler is not None and hasattr(scheduler, "single_shot"):
            scheduler.single_shot(normalized_delay_ms, _run_if_current)
            return
        logger.warning(
            "[CACHE] [FALLBACK] Image pipeline delayed work using app ThreadManager "
            "reason=%s delay_ms=%d",
            reason,
            normalized_delay_ms,
        )
        ThreadManager.single_shot(normalized_delay_ms, _run_if_current)
    except Exception:
        logger.exception(
            "[CACHE] [FALLBACK] Image pipeline delayed work scheduling failed "
            "reason=%s delay_ms=%d",
            reason,
            normalized_delay_ms,
        )


def _apply_display_presentation_with_perf(
    display_manager: object,
    presentation_image: PresentationImage,
    image_path: str,
    *,
    reason: str,
    display_index: int,
    perf_trace: "ImageChangePerfTrace | None" = None,
) -> None:
    """Publish already-detached Quick image state on the UI thread.

    All pixel conversion/deep-copy work belongs to the compute task.  This
    seam is intentionally presentation-only so normal rotations do not
    materialize a QPixmap or copy a full RGBA frame on the GUI thread.
    """

    stage = "present_detached_image"
    perf_enabled = is_perf_metrics_enabled()
    started_ts = time.perf_counter() if perf_enabled else 0.0
    if perf_trace is not None:
        perf_trace.mark(
            "display_handoff",
            display=display_index,
            reason=reason,
            image=image_path,
        )
    try:
        presenter = getattr(display_manager, "present_processed_presentation_image", None)
        if not callable(presenter):
            raise TypeError(
                "DisplayManager has no detached processed-image publication contract"
            )
        presentation_outcome = presenter(
            display_index,
            presentation_image,
            image_path,
        )
        if perf_trace is not None:
            if presentation_outcome == "base_published":
                perf_trace.mark(
                    "base_image_published",
                    display=display_index,
                    reason=reason,
                )
            else:
                perf_trace.mark(
                    "transition_started",
                    display=display_index,
                    reason=reason,
                )
    finally:
        if perf_enabled:
            width, height = presentation_image.pixel_size
            logger.info(
                "[PERF] [IMAGE_UI_SEGMENT] reason=%s display=%d stage=%s "
                "duration_ms=%.2f size=%dx%d",
                reason,
                display_index,
                stage,
                max(0.0, (time.perf_counter() - started_ts) * 1000.0),
                width,
                height,
            )


def _cache_trace(message: str, *args: Any, level: int = logging.INFO) -> None:
    if is_cache_logging_enabled():
        logger.log(level, "[CACHE] " + message, *args)


# ------------------------------------------------------------------
# Cache helpers
# ------------------------------------------------------------------

def _normalize_display_mode(display_mode: Any) -> DisplayMode:
    if isinstance(display_mode, DisplayMode):
        return display_mode
    return DisplayMode.from_string(str(display_mode or DisplayMode.FILL.value))


def _normalize_device_pixel_ratio(device_pixel_ratio: Any) -> float:
    try:
        value = float(device_pixel_ratio)
    except (TypeError, ValueError):
        return 1.0
    if not math.isfinite(value) or value <= 0.0:
        return 1.0
    return value


def _build_scaled_cache_key(
    image_path: str,
    target_width: int,
    target_height: int,
    display_mode: DisplayMode,
    resample_filter: str,
    sharpen: bool,
    device_pixel_ratio: float = 1.0,
) -> str:
    mode = _normalize_display_mode(display_mode)
    normalized_dpr = _normalize_device_pixel_ratio(device_pixel_ratio)
    dpr_suffix = (
        ""
        if math.isclose(normalized_dpr, 1.0, rel_tol=0.0, abs_tol=1e-9)
        else f":dpr{format(normalized_dpr, '.8g')}"
    )
    return (
        f"{image_path}|scaled:{mode.value}:{target_width}x{target_height}"
        f":f{resample_filter}:s{1 if sharpen else 0}{dpr_suffix}"
    )


def _ensure_cache_runtime_stats(engine: ScreensaverEngine) -> Dict[str, int]:
    stats = getattr(engine, "_cache_runtime_stats", None)
    if isinstance(stats, dict):
        return stats
    stats = {
        "scaled_hits": 0,
        "scaled_misses": 0,
        "worker_requests": 0,
        "worker_authority_failures": 0,
        "prefetch_resume_scheduled": 0,
        "prefetch_resume_runs": 0,
        "scaled_prefetch_requests": 0,
        "scaled_prefetch_completed": 0,
        "prefetch_source_paths": 0,
        "prefetch_skipped_display_ready": 0,
        "scaled_consumed_released": 0,
    }
    setattr(engine, "_cache_runtime_stats", stats)
    return stats


def _bump_cache_runtime_stat(engine: ScreensaverEngine, key: str, amount: int = 1) -> None:
    stats = _ensure_cache_runtime_stats(engine)
    stats[key] = int(stats.get(key, 0)) + amount


def _probe_cache(
    engine: ScreensaverEngine,
    cache_key: str,
    *,
    bucket: str,
) -> Optional[QImage]:
    cache = getattr(engine, "_image_cache", None)
    if cache is None or not cache_key:
        return None
    cached = cache.get(cache_key)
    if cached is None:
        _bump_cache_runtime_stat(engine, f"{bucket}_misses")
    else:
        _bump_cache_runtime_stat(engine, f"{bucket}_hits")
    return cached


def _get_display_quality_settings(engine: ScreensaverEngine) -> tuple[str, bool]:
    settings = getattr(engine, "settings_manager", None)
    application = settings.get_application_name() if settings is not None else None
    canonical_filter = str(
        require_canonical_default("display.resample_filter", application)
    )
    canonical_sharpen = bool(
        require_canonical_default("display.sharpen_downscale", application)
    )
    if settings is None:
        return canonical_filter, canonical_sharpen
    return (
        settings.get("display.resample_filter"),
        settings.get_bool("display.sharpen_downscale"),
    )


def _get_prefetch_target_specs(engine: ScreensaverEngine) -> List[Dict[str, Any]]:
    specs: List[Dict[str, Any]] = []
    display_manager = getattr(engine, "display_manager", None)
    seen: set[tuple[int, int, str, float]] = set()
    for descriptor in _snapshot_display_processing_targets(display_manager):
        try:
            dpr = _normalize_device_pixel_ratio(descriptor.device_pixel_ratio)
            target_size = descriptor.target_size
            width = int(target_size.width())
            height = int(target_size.height())
            if width <= 0 or height <= 0:
                continue
            mode = _normalize_display_mode(descriptor.display_mode)
            signature = (width, height, mode.value, dpr)
            if signature in seen:
                continue
            seen.add(signature)
            specs.append(
                {
                    "width": width,
                    "height": height,
                    "display_mode": mode,
                    "device_pixel_ratio": dpr,
                }
            )
        except Exception as e:
            logger.debug("[PREFETCH] Failed to inspect display target size: %s", e)
    return specs


def _get_prefetch_target_specs_in_display_order(
    targets: tuple[DisplayProcessingDescriptor, ...],
) -> List[Dict[str, Any]]:
    """Return ordered display target specs without cross-product fan-out."""
    specs: List[Dict[str, Any]] = []
    for descriptor in targets:
        try:
            dpr = _normalize_device_pixel_ratio(descriptor.device_pixel_ratio)
            target_size = descriptor.target_size
            width = int(target_size.width())
            height = int(target_size.height())
            if width <= 0 or height <= 0:
                continue
            specs.append(
                {
                    "width": width,
                    "height": height,
                    "display_mode": _normalize_display_mode(descriptor.display_mode),
                    "device_pixel_ratio": dpr,
                }
            )
        except Exception as e:
            logger.debug("[PREFETCH] Failed to inspect ordered display target size: %s", e)
    return specs


def _get_prefetch_request_plan(
    engine: ScreensaverEngine,
    paths: List[str],
    targets: tuple[DisplayProcessingDescriptor, ...],
) -> List[tuple[str, Dict[str, Any]]]:
    """Plan scaled warmup requests using the same broad image-consumption contract as runtime.

    The previous implementation built a full cross-product of preview paths and
    display target specs, which floods scaled warmup with requests that are
    unlikely to complete before the next transition. We instead prioritize the
    images the runtime will actually consume next:
    - different-images mode: map preview order onto display order in round-robin
    - same-image mode: warm the first preview image for every distinct display
      target, then keep later previews on the primary target only
    """
    if not paths:
        return []

    ordered_specs = _get_prefetch_target_specs_in_display_order(targets)
    if not ordered_specs:
        return []

    settings_manager = getattr(engine, "settings_manager", None)
    if settings_manager is None:
        same_image = bool(require_canonical_default("display.same_image_all_monitors"))
    else:
        same_image = settings_manager.get_bool("display.same_image_all_monitors")

    if not same_image:
        return [
            (path, ordered_specs[idx % len(ordered_specs)])
            for idx, path in enumerate(paths)
        ]

    distinct_specs: List[Dict[str, Any]] = []
    seen_signatures: set[tuple[int, int, str, float]] = set()
    for spec in ordered_specs:
        signature = (
            spec["width"],
            spec["height"],
            spec["display_mode"].value,
            spec["device_pixel_ratio"],
        )
        if signature in seen_signatures:
            continue
        seen_signatures.add(signature)
        distinct_specs.append(spec)

    plan: List[tuple[str, Dict[str, Any]]] = [(paths[0], spec) for spec in distinct_specs]
    primary_spec = distinct_specs[0]
    for path in paths[1:]:
        plan.append((path, primary_spec))
    return plan


def _build_prefetch_scaled_requests(
    engine: ScreensaverEngine,
    paths: List[str],
    targets: tuple[DisplayProcessingDescriptor, ...],
) -> List[Dict[str, Any]]:
    cache = getattr(engine, "_image_cache", None)
    if cache is None or not paths:
        return []

    resample_filter, sharpen = _get_display_quality_settings(engine)
    cover_targets = _cover_targets(targets)
    requests: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()
    for path, spec in _get_prefetch_request_plan(engine, paths, targets):
        cache_key = _build_scaled_cache_key(
            path,
            spec["width"],
            spec["height"],
            spec["display_mode"],
            resample_filter,
            sharpen,
            spec["device_pixel_ratio"],
        )
        if cache_key in seen_keys or cache.contains(cache_key):
            continue
        seen_keys.add(cache_key)
        requests.append(
            {
                "stats": _ensure_cache_runtime_stats(engine),
                "path": path,
                "cache_key": cache_key,
                "width": spec["width"],
                "height": spec["height"],
                "display_mode": spec["display_mode"],
                "resample_filter": resample_filter,
                "sharpen": sharpen,
                "cover_targets": cover_targets,
            }
        )
    if requests:
        _cache_trace(
            "Prepared scaled warmup requests count=%d unique_paths=%d",
            len(requests),
            len(paths),
        )
    return requests


def _build_immediate_prefetch_protected_keys(
    engine: ScreensaverEngine,
    paths: List[str],
    targets: tuple[DisplayProcessingDescriptor, ...],
) -> List[str]:
    """Return display-ready keys for exactly the next predicted image batch.

    Deeper prefetch entries are useful but expendable.  The immediate next
    batch is different: evicting it merely because later warmups filled the LRU
    recreates ImageWorker prescale work immediately before a natural rotation.
    """
    if not paths:
        return []
    plan = _get_prefetch_request_plan(engine, paths, targets)
    if not plan:
        return []

    ordered_specs = _get_prefetch_target_specs_in_display_order(targets)
    settings_manager = getattr(engine, "settings_manager", None)
    application = (
        settings_manager.get_application_name()
        if settings_manager is not None
        else None
    )
    canonical_same_image = bool(
        require_canonical_default("display.same_image_all_monitors", application)
    )
    same_image = (
        settings_manager.get_bool("display.same_image_all_monitors")
        if settings_manager is not None
        else canonical_same_image
    )
    if same_image:
        first_path = paths[0]
        immediate_plan = []
        for path, spec in plan:
            if path != first_path:
                break
            immediate_plan.append((path, spec))
    else:
        immediate_plan = plan[: max(1, len(ordered_specs))]

    resample_filter, sharpen = _get_display_quality_settings(engine)
    keys: List[str] = []
    seen: set[str] = set()
    for path, spec in immediate_plan:
        key = _build_scaled_cache_key(
            path,
            spec["width"],
            spec["height"],
            spec["display_mode"],
            resample_filter,
            sharpen,
            spec["device_pixel_ratio"],
        )
        if key not in seen:
            seen.add(key)
            keys.append(key)
    return keys


def _describe_prefetcher_state(engine: ScreensaverEngine) -> str:
    prefetcher = getattr(engine, "_prefetcher", None)
    snapshot = None
    if prefetcher is not None:
        snapshot_state = getattr(prefetcher, "snapshot_state", None)
        if callable(snapshot_state):
            try:
                snapshot = snapshot_state()
            except Exception as exc:
                logger.debug("[CACHE] Failed to snapshot prefetcher state: %s", exc)
    if not isinstance(snapshot, dict):
        return "prefetch_state=unavailable"
    return (
        "prefetch_state="
        f"scaled_inflight:{int(snapshot.get('scaled_inflight', 0))},"
        f"scaled_pending:{int(snapshot.get('scaled_pending', 0))}"
    )


# ------------------------------------------------------------------
# ImageWorker-based loading
# ------------------------------------------------------------------

def _copy_shared_rgba_to_owned_qimage(view: memoryview, width: int, height: int) -> QImage:
    """Copy into Qt-owned storage without holding Python's GIL for the copy.

    The supervisor lease keeps the source mapping alive. The fresh QImage owns
    its destination before publication; neither buffer can be resized/shared
    while ctypes' CFUNCTYPE memmove releases the GIL. No mapping escapes here.
    """
    import ctypes

    size = width * height * 4
    if width <= 0 or height <= 0 or view.nbytes != size or not view.c_contiguous or view.readonly:
        raise ValueError("Invalid shared RGBA buffer or dimensions")
    image = QImage(width, height, QImage.Format.Format_RGBA8888)
    if image.isNull() or image.bytesPerLine() != width * 4 or image.sizeInBytes() != size:
        raise ValueError("QImage failed to allocate packed RGBA storage")
    destination = image.bits()
    try:
        source_anchor = ctypes.c_char.from_buffer(view)
        destination_anchor = ctypes.c_char.from_buffer(destination)
        try:
            # ctypes.memmove is a CFUNCTYPE foreign call, which releases the
            # GIL. QImage.copy() holds it for this full wallpaper-sized copy.
            ctypes.memmove(ctypes.addressof(destination_anchor), ctypes.addressof(source_anchor), size)
        finally:
            del destination_anchor, source_anchor
    finally:
        destination.release()
    return image


def load_image_via_worker(
    engine: ScreensaverEngine,
    image_path: str,
    target_width: int,
    target_height: int,
    *,
    display_mode: str,
    resample_filter: str,
    sharpen: bool,
    timeout_ms: int = 500,
    cover_targets: tuple[tuple[int, int, str], ...] = (),
) -> Optional[QImage]:
    """
    Load and prescale image using ImageWorker process.

    Uses the ImageWorker for decode/prescale in a separate process, avoiding
    GIL contention. ``None`` means the worker authoritatively rejected this
    image candidate (for example decode/prescale failure). Worker/transport/
    contract failure raises ``ImageProcessingInfrastructureError`` so callers
    stop replacement retries without ever decoding/scaling in the parent.

    Args:
        engine: ScreensaverEngine instance
        image_path: Path to image file
        target_width: Target width in pixels
        target_height: Target height in pixels
        display_mode: Display mode (fill, fit, shrink)
        sharpen: Whether to apply sharpening
        timeout_ms: Timeout for worker response

    Returns:
        QImage if successful, ``None`` for an unusable image candidate.

    Raises:
        ImageProcessingInfrastructureError: if the required worker authority,
            transport, or response contract fails.
    """
    supervisor = engine._process_supervisor
    if not supervisor or not supervisor.is_running(WorkerType.IMAGE):
        raise ImageProcessingInfrastructureError(
            "Foreground ImageWorker is not running"
        )

    runtime_generation, runtime_display_manager = _capture_runtime_identity(engine)
    response = None
    payload = {
        "path": image_path,
        "target_width": target_width,
        "target_height": target_height,
        "mode": display_mode,
        "resample_filter": resample_filter,
        "sharpen": sharpen,
    }
    if cover_targets:
        payload["cover_targets"] = [list(target) for target in cover_targets]
    try:
        response = supervisor.send_request_and_await_response(
            WorkerType.IMAGE,
            MessageType.IMAGE_PRESCALE,
            payload=payload,
            timeout_ms=timeout_ms,
        )

        if not response:
            message = f"ImageWorker timeout after {timeout_ms}ms"
            logger.error("%s %s", TAG_WORKER, message)
            raise ImageProcessingInfrastructureError(message)

        if not _runtime_identity_is_current(
            engine,
            runtime_generation,
            runtime_display_manager,
            label="image_worker_response",
        ):
            supervisor.dispose_response(
                response,
                reason="runtime_generation_rejected",
            )
            raise ImageProcessingStaleRuntimeError(
                "ImageWorker response belongs to a retired runtime generation"
            )

        if not response.success:
            error = response.error or "Unknown error"
            undecodable = bool(response.payload.get("undecodable"))
            supervisor.dispose_response(response, reason="worker_error")
            if response.msg_type == MessageType.IMAGE_RESULT:
                # The worker itself is alive and authoritatively classified this
                # candidate as unusable. Preserve bounded queue replacement, but
                # never perform parent-process decode/scale.
                if undecodable:
                    _forget_undecodable_source(engine, image_path)
                else:
                    logger.warning("%s ImageWorker rejected candidate: %s", TAG_WORKER, error)
                return None
            message = f"ImageWorker contract failure: {error}"
            logger.error("%s %s", TAG_WORKER, message)
            raise ImageProcessingInfrastructureError(message)

        payload = response.payload
        width = int(payload.get("width", 0) or 0)
        height = int(payload.get("height", 0) or 0)
        if width <= 0 or height <= 0:
            supervisor.dispose_response(response, reason="invalid_dimensions")
            raise ImageProcessingInfrastructureError(
                "ImageWorker success response contained invalid dimensions"
            )

        expected_size = width * height * 4
        shm_name = payload.get("shared_memory_name")
        if shm_name:
            declared_size = int(
                payload.get(
                    "shared_memory_data_size",
                    payload.get("shared_memory_size", 0),
                )
                or 0
            )
            if declared_size != expected_size:
                logger.warning(
                    f"{TAG_WORKER} ImageWorker shared-memory size mismatch: "
                    "%d != %d",
                    declared_size,
                    expected_size,
                )
                supervisor.dispose_response(
                    response,
                    reason="invalid_payload_size",
                )
                raise ImageProcessingInfrastructureError(
                    "ImageWorker shared-memory payload size violated the response contract"
                )

            def _copy_shared_rgba(
                rgba_view: memoryview,
                _descriptor: object,
            ) -> QImage:
                if len(rgba_view) != expected_size:
                    raise ValueError(
                        "Mapped image payload does not match RGBA dimensions"
                    )
                return _copy_shared_rgba_to_owned_qimage(rgba_view, width, height)

            qimage = supervisor.consume_shared_memory_response(
                response,
                _copy_shared_rgba,
            )
            if is_perf_metrics_enabled():
                logger.debug(
                    f"{TAG_PERF} {TAG_WORKER} ImageWorker used shared memory: %.1f MB",
                    declared_size / (1024 * 1024),
                )
        else:
            rgba_data = payload.get("rgba_data")
            if not rgba_data or len(rgba_data) != expected_size:
                raise ImageProcessingInfrastructureError(
                    "ImageWorker returned invalid inline RGBA payload"
                )
            source_qimage = QImage(
                rgba_data,
                width,
                height,
                width * 4,
                QImage.Format.Format_RGBA8888,
            )
            try:
                if source_qimage.isNull():
                    raise ImageProcessingInfrastructureError(
                        "QImage rejected ImageWorker inline RGBA payload"
                    )
                qimage = source_qimage.copy()
                if qimage.isNull():
                    raise ImageProcessingInfrastructureError(
                        "QImage failed to detach ImageWorker inline RGBA payload"
                    )
            finally:
                del source_qimage

        if is_perf_metrics_enabled():
            proc_time = response.processing_time_ms or 0
            logger.info(
                f"{TAG_PERF} {TAG_WORKER} ImageWorker prescale: %dx%d in %.1fms",
                width,
                height,
                proc_time,
            )
        return qimage

    except ImageProcessingAbortError:
        # Preserve the reason the admitted operation was aborted. In particular,
        # a retired-runtime cancellation must not be relabelled as worker
        # infrastructure failure by this transport boundary.
        raise
    except Exception as e:
        if response is not None:
            supervisor.dispose_response(
                response,
                reason="parent_consumer_exception",
            )
        message = f"ImageWorker transport/consume failure: {e}"
        logger.error("%s %s", TAG_WORKER, message)
        raise ImageProcessingInfrastructureError(message) from e


def derive_prefetch_via_worker(
    engine: ScreensaverEngine,
    image_path: str,
    requests: list[dict[str, Any]],
    generation: int,
    complete: Callable[[dict[str, QImage], BaseException | None], None],
) -> Callable[[], None]:
    """Submit one speculative batch and let the supervisor own its completion."""
    import os
    import threading
    from core.performance.frame_trace import FrameTraceEvent, current_frame_trace

    supervisor = engine._process_supervisor
    if not supervisor or not supervisor.is_running(WorkerType.IMAGE_PREFETCH):
        complete({}, ImageProcessingInfrastructureError("Prefetch ImageWorker is not running"))
        return lambda: None
    try:
        derivatives = [
            {
                "cache_key": request["cache_key"],
                "width": int(request["width"]),
                "height": int(request["height"]),
                "mode": _normalize_display_mode(request["display_mode"]).value,
                "resample_filter": request["resample_filter"],
                "sharpen": request["sharpen"],
            }
            for request in requests
        ]
        # Every request of one source carries the same selected displays (``_build_prefetch_scaled_requests``).
        cover_targets = [list(target) for target in requests[0].get("cover_targets", ())]
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        complete({}, ImageProcessingInfrastructureError(f"Invalid prefetch request: {exc}"))
        return lambda: None

    runtime_generation, display_manager = _capture_runtime_identity(engine)
    state_lock = threading.Lock()
    state = {
        "cancelled": False,
        "completion_started": False,
        "finished": False,
        "correlation_id": None,
    }

    def _cancel(*, reason: str = "prefetch_cancelled") -> None:
        correlation_id = None
        with state_lock:
            if state["cancelled"] or state["finished"]:
                return
            state["cancelled"] = True
            # The supervisor already removed the registered callback before it
            # invoked us. Once that callback owns the response, cancellation
            # only fences publication; adding a tombstone would retain an entry
            # for a reply that cannot arrive again.
            if state["completion_started"]:
                return
            correlation_id = state["correlation_id"]
        if correlation_id:
            supervisor.abandon_response(
                WorkerType.IMAGE_PREFETCH,
                correlation_id,
                reason=reason,
            )

    def _response_complete(response: object | None) -> None:
        if response is None:
            with state_lock:
                if state["cancelled"] or state["completion_started"]:
                    return
                state["completion_started"] = True
                state["finished"] = True
            complete({}, ImageProcessingInfrastructureError("Prefetch ImageWorker stopped"))
            return

        with state_lock:
            if state["cancelled"] or state["completion_started"]:
                supervisor.dispose_response(response, reason="prefetch_cancelled_callback")
                return
            state["completion_started"] = True

        images: dict[str, QImage] = {}
        completion_error: BaseException | None = None
        try:
            if not _runtime_identity_is_current(
                engine,
                runtime_generation,
                display_manager,
                label="prefetch_worker_response",
            ):
                raise ImageProcessingStaleRuntimeError(
                    "Prefetch response belongs to a retired runtime"
                )
            if not response.success:
                undecodable = bool(response.payload.get("undecodable"))
                supervisor.dispose_response(response, reason="prefetch_source_rejected")
                if response.msg_type == MessageType.IMAGE_RESULT:
                    if undecodable:
                        _forget_undecodable_source(engine, image_path)
                    else:
                        logger.warning(
                            "[PREFETCH] ImageWorker rejected source %s: %s",
                            image_path,
                            response.error,
                        )
                else:
                    raise ImageProcessingInfrastructureError(
                        f"Prefetch worker contract failure: {response.error}"
                    )
            else:
                payload = response.payload
                if (
                    payload.get("path") != image_path
                    or payload.get("generation") != generation
                    or payload.get("decode_count") != 1
                    or not isinstance(payload.get("worker_pid"), int)
                    or payload["worker_pid"] <= 0
                    or payload["worker_pid"] == os.getpid()
                    or payload.get("format") != "RGBA"
                ):
                    raise ImageProcessingInfrastructureError(
                        "Prefetch worker attribution/identity contract failed"
                    )
                manifest = payload.get("derivatives")
                if not isinstance(manifest, list) or len(manifest) != len(derivatives):
                    raise ImageProcessingInfrastructureError(
                        "Prefetch worker derivative count changed"
                    )
                total_bytes = 0
                for index, (expected, actual) in enumerate(zip(derivatives, manifest)):
                    size = expected["width"] * expected["height"] * 4
                    if (
                        not isinstance(actual, dict)
                        or any(actual.get(key) != value for key, value in expected.items())
                        or actual.get("offset") != total_bytes
                        or actual.get("size") != size
                    ):
                        expected_fields = {**expected, "offset": total_bytes, "size": size}
                        actual_fields = (
                            {key: actual.get(key) for key in expected_fields}
                            if isinstance(actual, dict) else type(actual).__name__
                        )
                        raise ImageProcessingInfrastructureError(
                            "Prefetch worker RGBA manifest contract failed "
                            f"derivative={index} expected={expected_fields!r} actual={actual_fields!r}"
                        )
                    total_bytes += size
                if (
                    not payload.get("shared_memory_name")
                    or payload.get("shared_memory_data_size") != total_bytes
                ):
                    raise ImageProcessingInfrastructureError(
                        "Prefetch worker shared-memory size contract failed"
                    )

                def _copy_derivatives(
                    view: memoryview,
                    _descriptor: object,
                ) -> dict[str, QImage]:
                    if len(view) != total_bytes:
                        raise ValueError("Prefetch mapping does not match its manifest")
                    images = {}
                    for derivative in manifest:
                        start = derivative["offset"]
                        region = view[start:start + derivative["size"]]
                        try:
                            images[derivative["cache_key"]] = _copy_shared_rgba_to_owned_qimage(
                                region, derivative["width"], derivative["height"],
                            )
                        finally:
                            region.release()
                    return images

                sink = current_frame_trace()
                batch_id = time.perf_counter_ns() if sink is not None else 0
                if sink is not None:
                    sink.record(
                        FrameTraceEvent.PREFETCH_HANDOFF_BEGIN,
                        revision=batch_id,
                        auxiliary=total_bytes,
                    )
                try:
                    images = supervisor.consume_shared_memory_response(
                        response,
                        _copy_derivatives,
                    )
                finally:
                    if sink is not None:
                        sink.record(FrameTraceEvent.PREFETCH_HANDOFF_END, revision=batch_id)
                if is_perf_metrics_enabled():
                    logger.info(
                        "[PERF] [PREFETCH] worker_pid=%d generation=%d decodes=1 "
                        "derivatives=%d bytes=%d worker_ms=%.3f",
                        payload["worker_pid"],
                        generation,
                        len(images),
                        total_bytes,
                        response.processing_time_ms,
                    )
        except Exception as exc:
            supervisor.dispose_response(response, reason="prefetch_response_rejected")
            if isinstance(exc, ImageProcessingStaleRuntimeError):   # handled: a rebuild retired its runtime
                logger.info("[PREFETCH] Worker batch dropped: its runtime retired path=%s", image_path)
            else:
                logger.error("[PREFETCH] Worker batch aborted\n  path: %s\n  reason: %s", image_path, exc)
            if not isinstance(exc, ImageProcessingAbortError):
                completion_error = ImageProcessingInfrastructureError(
                    f"Prefetch transport/consume failure: {exc}"
                )
            else:
                completion_error = exc
            images = {}

        with state_lock:
            if state["cancelled"]:
                return
            state["finished"] = True
        complete(images, completion_error)

    correlation_id = supervisor.send_message(
        WorkerType.IMAGE_PREFETCH,
        MessageType.IMAGE_PREFETCH_BATCH,
        payload={
            "path": image_path,
            "generation": generation,
            "derivatives": derivatives,
            "cover_targets": cover_targets,
        },
    )
    if not correlation_id:
        complete({}, ImageProcessingInfrastructureError("Prefetch ImageWorker rejected request"))
        return lambda: None
    with state_lock:
        state["correlation_id"] = correlation_id
    if not supervisor.register_response_callback(
        WorkerType.IMAGE_PREFETCH,
        correlation_id,
        _response_complete,
    ):
        _cancel(reason="prefetch_callback_registration_failed")
        complete({}, ImageProcessingInfrastructureError("Prefetch ImageWorker callback unavailable"))
        return lambda: None
    return _cancel


def build_image_prefetcher(engine: ScreensaverEngine, *, max_concurrent: int | None = None):
    """Single construction authority for bootstrap and source reinitialisation."""
    import weakref
    from utils.image_prefetcher import ImagePrefetcher

    engine_ref = weakref.ref(engine)

    def _derive(path, requests, generation, complete):
        live_engine = engine_ref()
        if live_engine is None:
            complete({}, ImageProcessingStaleRuntimeError("Prefetch engine retired"))
            return lambda: None
        return derive_prefetch_via_worker(live_engine, path, requests, generation, complete)

    def _defer_next_source_batch(delay_ms: int, callback: Callable[[], None]) -> None:
        live_engine = engine_ref()
        if live_engine is None:
            return
        # One bounded, generation-fenced continuation through the *existing*
        # ThreadManager, never an independent polling scheduler.
        generation, manager = _capture_runtime_identity(live_engine)

        def _run_if_current() -> None:
            current = engine_ref()
            if current is not None and _runtime_identity_is_current(
                current, generation, manager, label="prefetch_source_batch_stagger"
            ):
                callback()

        # This continuation is a nested callback, not a QObject method. Tag
        # it explicitly so ThreadManager's existing generation-retirement
        # registry can cancel it rather than retaining it until timeout.
        _run_if_current._srpss_runtime_generation = generation
        scheduler = getattr(live_engine, "thread_manager", None)
        if scheduler is None or not callable(getattr(scheduler, "single_shot", None)):
            raise RuntimeError("prefetch source continuation requires ThreadManager")
        scheduler.single_shot(int(delay_ms), _run_if_current)

    def _may_start_speculative_source() -> bool:
        live_engine = engine_ref()
        if live_engine is None:
            return False
        # The GUI owns both fields; they are scalar, GIL-atomic admission
        # snapshots. This callback may run on the supervisor response listener:
        # never call QQuickWindow, inspect a scene node, or acquire a GUI lock.
        # A foreground batch opens _transition_work_pending *before* selection.
        manager = getattr(live_engine, "display_manager", None)
        if not (
            manager is not None
            and not getattr(live_engine, "_loading_in_progress", False)
            and not getattr(manager, "_transition_work_pending", False)
            and not getattr(manager, "_retired", False)
        ):
            return False
        # The optional prefetch child starts in the background and is unavailable while it starts or restarts
        # (ProcessSupervisor.is_running takes only the short state lock). Until it is ready the bounded pending queue
        # keeps its requests for the next pump (a registration or the transition-complete reseed) instead of failing
        # every batch at once and dropping the warm-up.
        supervisor = getattr(live_engine, "_process_supervisor", None)
        return bool(supervisor is not None and supervisor.is_running(WorkerType.IMAGE_PREFETCH))

    if max_concurrent is None:
        max_concurrent = max(1, min(4, int(engine.settings_manager.get("cache.max_concurrent"))))
    return ImagePrefetcher(
        cache=engine._image_cache,
        max_concurrent=max_concurrent,
        derive=_derive,
        schedule_next_batch=_defer_next_source_batch,
        batch_stagger_ms=PREFETCH_STAGGER_MS,
        may_start_source_batch=_may_start_speculative_source,
    )


# ------------------------------------------------------------------
# Async image loading and display
# ------------------------------------------------------------------

_DISPLAY_IMAGE_REPLACEMENT_LIMIT = 3


@dataclass(frozen=True)
class _ProcessedDisplayImage:
    """Thread-safe compute result with fully detached Quick presentation state."""

    presentation_image: PresentationImage
    width: int
    height: int
    display_mode: DisplayMode
    resample_filter: str
    sharpen: bool
    path: str


def _snapshot_display_processing_targets(
    display_manager: object,
) -> tuple[DisplayProcessingDescriptor, ...]:
    snapshot = getattr(display_manager, "snapshot_processing_descriptors", None)
    if not callable(snapshot):
        raise TypeError("DisplayManager has no processing-target snapshot contract")
    targets = snapshot()
    if not isinstance(targets, tuple) or not all(
        isinstance(target, DisplayProcessingDescriptor) for target in targets
    ):
        raise TypeError("DisplayManager returned invalid processing-target snapshots")
    return targets


def _cover_targets(displays: Iterable[Any]) -> tuple[tuple[int, int, str], ...]:
    """Every selected display's derivative size and mode, so an over-cap JPEG decodes reduced only while it still
    covers all of them.

    The foreground and speculative requests both carry this same set, so both workers pick the same reduction
    and their bytes stay identical (``Docs/Reference/Image_Quality.md``, Decoding). Sorted, so display order
    never changes it.
    """
    targets: set[tuple[int, int, str]] = set()
    for display in displays:
        try:
            size = display.get_target_size()
            width, height = int(size.width()), int(size.height())
            mode = _normalize_display_mode(display.display_mode).value
        except Exception:
            # A display that cannot describe itself turns the reduction off rather than risking an enlargement.
            return ()
        if width > 0 and height > 0:
            targets.add((width, height, mode))
    if len(targets) > MAX_COVER_TARGETS:
        return ()
    return tuple(sorted(targets))


def _forget_undecodable_source(engine: "ScreensaverEngine", image_path: str) -> None:
    """A worker refused this source for good (corrupt, or over the decode cap): skip it for the session."""
    queue = getattr(engine, "image_queue", None)
    remove = getattr(queue, "remove_image", None)
    removed = bool(remove(image_path)) if callable(remove) else False
    if removed:
        logger.warning("%s Skipping undecodable image for this session: %s", TAG_WORKER, image_path)


def _image_meta_path(meta: Optional[ImageMetadata]) -> str:
    if meta is None:
        return ""
    return str(meta.local_path) if meta.local_path else (meta.url or "")


def _next_image_replacement(
    engine: "ScreensaverEngine",
    source_queue: object | None,
    display_index: int,
    rejected_paths: set[str],
    *,
    queue_attempts: int = 5,
) -> Optional[ImageMetadata]:
    """Return a queue candidate not already rejected by this processing pass."""
    queue = source_queue
    if queue is None:
        return None
    if not _source_queue_is_current(engine, queue, label="image_replacement"):
        return None

    for attempt in range(max(1, int(queue_attempts))):
        candidate = queue.next()
        if candidate is None:
            return None
        candidate_path = _image_meta_path(candidate)
        if candidate_path and candidate_path not in rejected_paths:
            return candidate
        logger.debug(
            "%s Skipping unusable replacement for display %d, attempt %d",
            TAG_ASYNC,
            display_index,
            attempt + 1,
        )
    return None


def _process_display_image_candidate(
    engine: "ScreensaverEngine",
    display: Any,
    display_index: int,
    meta: ImageMetadata,
    resample_filter: str,
    sharpen: bool,
    *,
    perf_trace: "ImageChangePerfTrace | None" = None,
    cover_targets: tuple[tuple[int, int, str], ...] = (),
) -> Optional[_ProcessedDisplayImage]:
    """Load/prescale and detach one candidate into Quick presentation state."""
    from pathlib import Path

    img_path = _image_meta_path(meta)
    if not img_path:
        logger.warning("%s No path for display %d", TAG_ASYNC, display_index)
        return None

    target_size = display.get_target_size()
    display_mode = _normalize_display_mode(display.display_mode)
    display_mode_str = display_mode.value
    width = int(target_size.width())
    height = int(target_size.height())

    cache = getattr(engine, "_image_cache", None)
    processed_qimage: Optional[QImage] = None
    scaled_cache_hit = False
    process_source = "unknown"
    scaled_key = _build_scaled_cache_key(
        img_path,
        width,
        height,
        display_mode,
        resample_filter,
        sharpen,
        getattr(display, "device_pixel_ratio", 1.0),
    )
    if perf_trace is not None:
        perf_trace.mark(
            "display_process_start",
            display=display_index,
            target=f"{width}x{height}",
            image=img_path,
        )

    if cache is not None:
        cached_scaled = cache.get(scaled_key)
        if isinstance(cached_scaled, QImage) and not cached_scaled.isNull():
            processed_qimage = cached_scaled
            scaled_cache_hit = True
            process_source = "scaled_cache"
            _bump_cache_runtime_stat(engine, "scaled_hits")
        else:
            _bump_cache_runtime_stat(engine, "scaled_misses")

    worker_available = image_processing_authority_available(engine)
    if processed_qimage is None:
        if not worker_available:
            _bump_cache_runtime_stat(engine, "worker_authority_failures")
            message = (
                f"Foreground ImageWorker unavailable for display={display_index}; "
                f"parent-process decode/scale fallback is forbidden path={img_path}"
            )
            logger.error("%s %s", TAG_ASYNC, message)
            raise ImageProcessingInfrastructureError(message)
        if not Path(img_path).exists():
            logger.warning("%s Image file not found: %s", TAG_ASYNC, img_path)
            return None
        _bump_cache_runtime_stat(engine, "worker_requests")
        try:
            worker_qimage = load_image_via_worker(
                engine, img_path, width, height,
                display_mode=display_mode_str,
                resample_filter=resample_filter,
                sharpen=sharpen,
                timeout_ms=3000,
                cover_targets=cover_targets,
            )
        except ImageProcessingInfrastructureError:
            # Count authoritative worker/transport failures separately from
            # ordinary candidate rejection. No parent fallback exists.
            _bump_cache_runtime_stat(engine, "worker_authority_failures")
            raise
        if worker_qimage is None or worker_qimage.isNull():
            # The live worker rejected this particular media candidate. That is
            # not permission to decode/scale in the parent, but it *is* ordinary
            # bounded replacement input rather than an infrastructure outage.
            logger.warning(
                "%s ImageWorker rejected display candidate display=%d path=%s",
                TAG_ASYNC,
                display_index,
                img_path,
            )
            return None
        processed_qimage = worker_qimage
        process_source = "image_worker"

    if processed_qimage is None or processed_qimage.isNull():
        return None

    if perf_trace is not None:
        perf_trace.mark(
            "display_processed",
            display=display_index,
            source=process_source,
            target=f"{width}x{height}",
        )

    presentation_image = presentation_image_from_processed_qimage(
        processed_qimage,
        image_path=img_path,
    )
    # The presentation now owns these pixels. Exact reuse is per batch
    # (``processed_by_transform``), so neither a consumed prefetch derivative
    # nor a fresh worker result has a later consumer. Keeping them cached
    # duplicated every displayed frame, and a consumed derivative at the LRU's
    # recent end displaced the nearer lookahead: 49% of prefetched derivatives
    # were evicted unused and rebuilt in the 2026-09-22..25 evidence (R-99).
    if scaled_cache_hit and cache is not None:
        cache.remove(scaled_key)
        _bump_cache_runtime_stat(engine, "scaled_consumed_released")
    if perf_trace is not None:
        perf_trace.mark(
            "presentation_captured",
            display=display_index,
            bytes=presentation_image.byte_count,
        )

    return _ProcessedDisplayImage(
        presentation_image=presentation_image,
        width=width,
        height=height,
        display_mode=display_mode,
        resample_filter=resample_filter,
        sharpen=bool(sharpen),
        path=img_path,
    )

def _process_display_with_replacements(
    engine: "ScreensaverEngine",
    display: Any,
    display_index: int,
    initial_meta: ImageMetadata,
    resample_filter: str,
    sharpen: bool,
    *,
    source_queue: object | None,
    max_replacements: int = _DISPLAY_IMAGE_REPLACEMENT_LIMIT,
    perf_trace: "ImageChangePerfTrace | None" = None,
    cover_targets: tuple[tuple[int, int, str], ...] = (),
) -> tuple[Optional[_ProcessedDisplayImage | Dict[str, Any]], Optional[ImageMetadata]]:
    """Process one display, advancing the queue after bounded candidate failures."""
    candidate = initial_meta
    rejected_paths: set[str] = set()

    for replacement_index in range(max(0, int(max_replacements)) + 1):
        result = _process_display_image_candidate(
            engine,
            display,
            display_index,
            candidate,
            resample_filter,
            sharpen,
            perf_trace=perf_trace,
            cover_targets=cover_targets,
        )
        if result is not None:
            if replacement_index:
                logger.info(
                    "%s Recovered display %d with replacement image after %d rejection(s): %s",
                    TAG_ASYNC,
                    display_index,
                    replacement_index,
                    getattr(result, "path", result.get("path", "") if isinstance(result, dict) else ""),
                )
            return result, candidate

        candidate_path = _image_meta_path(candidate)
        if candidate_path:
            rejected_paths.add(candidate_path)
        if replacement_index >= max_replacements:
            break
        replacement = _next_image_replacement(
            engine,
            source_queue,
            display_index,
            rejected_paths,
        )
        if replacement is None:
            break
        candidate = replacement

    logger.warning(
        "%s Exhausted image candidates for display %d after %d replacement attempt(s)",
        TAG_ASYNC,
        display_index,
        min(max_replacements, len(rejected_paths)),
    )
    return None, None


def _display_processing_reuse_key(display: Any) -> tuple[Any, ...]:
    """Return an exact transform key, or a unique key for structural fakes."""
    try:
        size = display.get_target_size()
        return (
            int(size.width()),
            int(size.height()),
            _normalize_display_mode(display.display_mode).value,
            float(getattr(display, "device_pixel_ratio", 1.0)),
        )
    except Exception:
        return ("unique", id(display))


def _process_same_image_with_replacements(
    engine: "ScreensaverEngine",
    displays: List[Any],
    initial_meta: ImageMetadata,
    resample_filter: str,
    sharpen: bool,
    *,
    source_queue: object | None,
    max_replacements: int = _DISPLAY_IMAGE_REPLACEMENT_LIMIT,
    perf_trace: "ImageChangePerfTrace | None" = None,
    cover_targets: tuple[tuple[int, int, str], ...] = (),
) -> tuple[Dict[int, _ProcessedDisplayImage | Dict[str, Any]], Optional[ImageMetadata]]:
    """Keep same-image mode atomic while replacing a candidate rejected by any display."""
    candidate = initial_meta
    rejected_paths: set[str] = set()

    for replacement_index in range(max(0, int(max_replacements)) + 1):
        processed: Dict[int, _ProcessedDisplayImage | Dict[str, Any]] = {}
        processed_by_transform: Dict[tuple[Any, ...], _ProcessedDisplayImage | Dict[str, Any]] = {}
        for display_index, display in enumerate(displays):
            transform_key = _display_processing_reuse_key(display)
            result = processed_by_transform.get(transform_key)
            if result is None:
                result = _process_display_image_candidate(
                    engine,
                    display,
                    display_index,
                    candidate,
                    resample_filter,
                    sharpen,
                    perf_trace=perf_trace,
                    cover_targets=cover_targets,
                )
                if result is not None:
                    processed_by_transform[transform_key] = result
            if result is None:
                break
            processed[display_index] = result

        if len(processed) == len(displays):
            if replacement_index:
                logger.info(
                    "%s Recovered all displays with common replacement after %d rejection(s): %s",
                    TAG_ASYNC,
                    replacement_index,
                    _image_meta_path(candidate),
                )
            return processed, candidate

        candidate_path = _image_meta_path(candidate)
        if candidate_path:
            rejected_paths.add(candidate_path)
        if replacement_index >= max_replacements:
            break
        replacement = _next_image_replacement(engine, source_queue, -1, rejected_paths)
        if replacement is None:
            break
        candidate = replacement

    logger.warning(
        "%s Exhausted common image candidates after %d replacement attempt(s)",
        TAG_ASYNC,
        min(max_replacements, len(rejected_paths)),
    )
    return {}, None


def _process_previous_images_with_exact_reuse(
    engine: "ScreensaverEngine",
    displays: List[Any],
    image_metas: List[ImageMetadata],
    resample_filter: str,
    sharpen: bool,
) -> Dict[int, _ProcessedDisplayImage | Dict[str, Any]]:
    """Process previous-image targets once per exact source/transform identity."""
    cover_targets = _cover_targets(displays)

    processed: Dict[int, _ProcessedDisplayImage | Dict[str, Any]] = {}
    processed_by_identity: Dict[
        tuple[Any, ...],
        _ProcessedDisplayImage | Dict[str, Any],
    ] = {}
    for display_index, display in enumerate(displays):
        meta = image_metas[display_index] if display_index < len(image_metas) else None
        if meta is None:
            continue
        source_path = _image_meta_path(meta)
        source_identity: Any = source_path if source_path else ("unique", id(meta))
        reuse_key = (
            source_identity,
            _display_processing_reuse_key(display),
            resample_filter,
            bool(sharpen),
        )
        result = processed_by_identity.get(reuse_key)
        if result is None:
            result = _process_display_image_candidate(
                engine,
                display,
                display_index,
                meta,
                resample_filter,
                sharpen,
                cover_targets=cover_targets,
            )
            if result is not None:
                processed_by_identity[reuse_key] = result
        if result is not None:
            processed[display_index] = result
    return processed


def load_and_display_image_async(
    engine: ScreensaverEngine,
    image_meta: ImageMetadata,
    retry_count: int = 0,
    *,
    perf_trace: "ImageChangePerfTrace | None" = None,
) -> bool:
    """
    Load and display image asynchronously. Processes image on background thread.

    ARCHITECTURAL NOTE: This method moves heavy image processing off the UI thread
    to eliminate frame timing spikes during image changes. The flow is:
    1. Load QImage on IO thread (or from cache)
    2. Process/scale QImage on COMPUTE thread
    3. Publish detached PresentationImage state through the Quick GUI admission edge

    For "different images on each monitor" mode, this loads separate images for
    each display from the queue.

    Args:
        engine: ScreensaverEngine instance
        image_meta: Image metadata for first display
        retry_count: Number of retries attempted (max 10)
    """
    if not engine.thread_manager or not engine.display_manager:
        logger.error(
            "[ASYNC] Quick image publication requires ThreadManager + DisplayManager; "
            "legacy synchronous fallback is forbidden"
        )
        return False

    runtime_generation, display_manager = _capture_runtime_identity(engine)
    source_queue = getattr(engine, "image_queue", None)
    # Every display, the one under the Expanded Visualizer too: its run is a Crossfade (DisplayManager, plan 01 E0 C).
    processing_targets = _snapshot_display_processing_targets(display_manager)
    if not processing_targets:
        logger.error("[ASYNC] Quick image publication has no processing targets")
        return False
    if not image_processing_authority_available(engine):
        logger.error(
            "[ASYNC] Foreground ImageWorker unavailable before queue fan-out; "
            "refusing image admission without parent-process fallback"
        )
        if perf_trace is not None:
            perf_trace.mark("worker_authority_preflight_failed")
        return False

    # Check same_image setting to determine how many images to load
    same_image = engine.settings_manager.get_bool('display.same_image_all_monitors')

    # Build list of images to load - one per display if different images mode
    image_metas = [image_meta]  # First display gets the provided image

    if not same_image and len(processing_targets) > 1:
        # Load different images for each additional display
        used_paths = set()
        first_path = str(image_meta.local_path) if image_meta.local_path else (image_meta.url or "")
        used_paths.add(first_path)

        for i in range(1, len(processing_targets)):
            next_meta = None
            for attempt in range(5):
                candidate = engine.image_queue.next() if engine.image_queue else None
                if not candidate:
                    break

                candidate_path = str(candidate.local_path) if candidate.local_path else (candidate.url or "")
                if candidate_path not in used_paths:
                    next_meta = candidate
                    used_paths.add(candidate_path)
                    break
                elif attempt < 4:
                    logger.debug(f"{TAG_ASYNC} Skipping duplicate image for display {i}, attempt {attempt + 1}")
                else:
                    next_meta = candidate
                    logger.warning(f"{TAG_ASYNC} Could not find unique image for display {i} after 5 attempts")

            if next_meta:
                image_metas.append(next_meta)
            else:
                image_metas.append(image_meta)
                logger.warning(f"{TAG_ASYNC} Queue empty, reusing first image for display {i}")

        logger.debug(
            f"{TAG_ASYNC} Loading {len(image_metas)} different images for "
            f"{len(processing_targets)} displays"
        )

    if perf_trace is not None:
        perf_trace.mark(
            "worker_submit_ready",
            displays=len(processing_targets),
            same_image=same_image,
        )

    def _do_load_and_process() -> Optional[Dict]:
        """Background task: load and process images for all displays."""
        if perf_trace is not None:
            perf_trace.mark("worker_started", displays=len(processing_targets))
        try:
            if not _runtime_identity_is_current(
                engine,
                runtime_generation,
                display_manager,
                label="image_worker_start",
            ):
                return None
            if not _source_queue_is_current(engine, source_queue, label="image_worker_start"):
                return None
            display_list = list(processing_targets)
            if not display_list:
                return None

            resample_filter, sharpen = _get_display_quality_settings(engine)
            cover_targets = _cover_targets(display_list)

            if same_image:
                processed_images, selected_meta = _process_same_image_with_replacements(
                    engine,
                    display_list,
                    image_metas[0],
                    resample_filter,
                    sharpen,
                    source_queue=source_queue,
                    perf_trace=perf_trace,
                    cover_targets=cover_targets,
                )
                if not processed_images or selected_meta is None:
                    return None
                image_metas[:] = [selected_meta for _ in display_list]
            else:
                processed_images = {}
                for display_index, display in enumerate(display_list):
                    initial_meta = (
                        image_metas[display_index]
                        if display_index < len(image_metas)
                        else image_metas[0]
                    )
                    processed, selected_meta = _process_display_with_replacements(
                        engine,
                        display,
                        display_index,
                        initial_meta,
                        resample_filter,
                        sharpen,
                        source_queue=source_queue,
                        perf_trace=perf_trace,
                        cover_targets=cover_targets,
                    )
                    if processed is None or selected_meta is None:
                        continue
                    processed_images[display_index] = processed
                    if display_index < len(image_metas):
                        image_metas[display_index] = selected_meta
                    else:
                        image_metas.append(selected_meta)

            if not processed_images:
                return None

            if perf_trace is not None:
                perf_trace.mark(
                    "worker_completed",
                    processed=len(processed_images),
                )
            return {
                "processed": processed_images,
                "same_image": same_image,
            }
        except ImageProcessingAbortError as exc:
            if perf_trace is not None:
                perf_trace.mark("worker_processing_aborted", error=type(exc).__name__)
            logger.log(
                _abort_level(exc),
                "[ASYNC] Image processing aborted without invalidating queue candidates type=%s: %s",
                type(exc).__name__,
                exc,
            )
            raise
        except Exception as exc:
            if perf_trace is not None:
                perf_trace.mark("worker_failed", error=type(exc).__name__)
            logger.exception("[ASYNC] Background image processing failed: %s", exc)
            return None

    def _on_process_complete(result) -> None:
        """Publish only if the submitting runtime still owns the display stack."""
        if not _runtime_identity_is_current(
            engine,
            runtime_generation,
            display_manager,
            label="image_worker_complete",
        ):
            return
        if not _source_queue_is_current(engine, source_queue, label="image_worker_complete"):
            engine._clear_unaccepted_image_change_work()
            if perf_trace is not None:
                perf_trace.finish("source_queue_replaced")
            return
        try:
            if perf_trace is not None:
                perf_trace.mark("ui_callback_started")
            authority_error = (
                getattr(result, "error", None)
                if result is not None and not bool(getattr(result, "success", False))
                else None
            )
            if isinstance(authority_error, ImageProcessingAbortError):
                if perf_trace is not None:
                    perf_trace.finish(
                        "worker_processing_aborted",
                        error=type(authority_error).__name__,
                    )
                logger.error(
                    "[ASYNC] Image processing aborted after admission; preserving "
                    "media validity and ending this image-change attempt type=%s: %s",
                    type(authority_error).__name__,
                    authority_error,
                )
                engine._loading_in_progress = False
                try:
                    pending = getattr(display_manager, "set_transition_work_pending", None)
                    if callable(pending):
                        pending(False)
                except Exception:
                    logger.debug(
                        "[ASYNC] Failed to clear transition pending state after worker outage",
                        exc_info=True,
                    )
                return
            data = result.result if result and result.success else None
            if data is None:
                if perf_trace is not None:
                    perf_trace.mark("worker_result_empty", retry=retry_count)
                logger.warning(f"[ASYNC] Image processing failed, retrying (attempt {retry_count + 1}/10)")
                if retry_count < 10 and engine.image_queue:
                    next_meta = engine.image_queue.next()
                    if perf_trace is not None:
                        perf_trace.mark("retry_selected", retry=retry_count + 1)
                    if next_meta and load_and_display_image_async(
                        engine,
                        next_meta,
                        retry_count + 1,
                        perf_trace=perf_trace,
                    ):
                        return
                engine._loading_in_progress = False
                try:
                    pending = getattr(display_manager, "set_transition_work_pending", None)
                    if callable(pending):
                        pending(False)
                except Exception:
                    logger.debug("[ASYNC] Failed to clear transition pending state", exc_info=True)
                return

            processed = data['processed']
            is_same_image = bool(data['same_image'])
            remaining_handoffs = [len(processed)]

            def _complete_handoff() -> None:
                if perf_trace is None:
                    return
                remaining_handoffs[0] = max(0, remaining_handoffs[0] - 1)
                if remaining_handoffs[0] == 0:
                    perf_trace.finish(
                        "admitted",
                        displays=len(processed),
                        same_image=is_same_image,
                    )

            for i, descriptor in enumerate(processing_targets):
                if i not in processed:
                    setter = getattr(display_manager, "set_transition_work_pending", None)
                    if callable(setter):
                        setter(False, screen_index=descriptor.screen_index)
            displayed_paths = []

            # Authored multi-display desync: each further display starts its
            # transition TRANSITION_STAGGER_MS after the previous one.
            stagger_ms = _image_batch_display_stagger_ms(display_manager)
            for i, descriptor in enumerate(processing_targets):
                if i not in processed:
                    continue

                proc_data = processed[i]
                presentation_image = proc_data.presentation_image
                img_path = proc_data.path

                delay_ms = i * stagger_ms
                if delay_ms > 0:
                    def _delayed_set(
                        manager=display_manager,
                        pi=presentation_image,
                        ip=img_path,
                        screen_index=descriptor.screen_index,
                    ):
                        if not _source_queue_is_current(engine, source_queue, label="image_display_stagger"):
                            manager.set_transition_work_pending(False, screen_index=screen_index)
                            if perf_trace is not None:
                                perf_trace.finish("source_queue_replaced")
                            return
                        _apply_display_presentation_with_perf(
                            manager,
                            pi,
                            ip,
                            reason="transition_display_stagger",
                            display_index=screen_index,
                            perf_trace=perf_trace,
                        )
                        _complete_handoff()
                    _schedule_engine_delay(
                        engine,
                        delay_ms,
                        _delayed_set,
                        reason="transition_display_stagger",
                        display_index=descriptor.screen_index,
                        callable_label="display_image_apply",
                    )
                else:
                    _apply_display_presentation_with_perf(
                        display_manager,
                        presentation_image,
                        img_path,
                        reason="transition_display_immediate",
                        display_index=descriptor.screen_index,
                        perf_trace=perf_trace,
                    )
                    _complete_handoff()

                displayed_paths.append(img_path)

            # Emit signal for first image
            if displayed_paths:
                engine.image_changed.emit(displayed_paths[0])
                if is_same_image:
                    logger.info(f"[ASYNC] Same image displayed on all monitors: {displayed_paths[0]}")
                else:
                    logger.info(f"[ASYNC] Different images displayed on {len(displayed_paths)} displays")

            # Record per-display history for previous-image support
            _record_display_history(engine, image_metas)

            schedule_prefetch(engine)
            engine._loading_in_progress = False
            try:
                if engine.display_manager and not engine.display_manager.has_transition_work_pending():
                    pending = getattr(display_manager, "set_transition_work_pending", None)
                    if callable(pending):
                        pending(False)
            except Exception:
                logger.debug("[ASYNC] Failed to reconcile transition pending state", exc_info=True)

        except Exception as e:
            logger.exception(f"[ASYNC] UI callback failed: {e}")
            engine._loading_in_progress = False
            try:
                pending = getattr(display_manager, "set_transition_work_pending", None)
                if callable(pending):
                    pending(False)
            except Exception:
                logger.debug("[ASYNC] Failed to clear transition pending state", exc_info=True)

    # Submit to COMPUTE pool for processing
    try:
        engine.thread_manager.submit_compute_task(
            _do_load_and_process,
            callback=lambda r: engine.thread_manager.run_on_ui_thread(lambda: _on_process_complete(r)),
            category="image.load_and_process",
        )
        if perf_trace is not None:
            perf_trace.mark("worker_submitted")
        return True
    except Exception as e:
        logger.error(
            "[ASYNC] Failed to submit image task; synchronous/QPixmap fallback is forbidden: %s",
            e,
        )
        if perf_trace is not None:
            perf_trace.mark("worker_submit_failed", error=type(e).__name__)
        return False


# ------------------------------------------------------------------
# Per-display history recording
# ------------------------------------------------------------------

def _record_display_history(engine: "ScreensaverEngine", image_metas: list) -> None:
    """Push a per-display snapshot onto the engine's display history stack.

    Args:
        engine: ScreensaverEngine instance
        image_metas: List of ImageMetadata, one per display
    """
    try:
        history = engine._display_image_history
        history.append(list(image_metas))
        # Cap at 50 entries to bound memory
        while len(history) > 50:
            history.pop(0)
    except Exception as e:
        logger.debug("[HISTORY] Failed to record display history: %s", e)


# ------------------------------------------------------------------
# Async image loading with pre-resolved metas (for previous-image)
# ------------------------------------------------------------------

def load_and_display_image_async_with_metas(
    engine: "ScreensaverEngine",
    image_metas: list,
) -> bool:
    """Load and display specific images on each display without advancing the queue.

    This is used by the previous-image feature to show pre-resolved
    ImageMetadata on each display.  The logic mirrors
    load_and_display_image_async but skips queue advancement.
    """
    if not engine.thread_manager or not engine.display_manager:
        logger.error(
            "[ASYNC-PREV] Quick previous-image publication requires ThreadManager + "
            "DisplayManager; synchronous fallback is forbidden"
        )
        return False

    runtime_generation, display_manager = _capture_runtime_identity(engine)
    source_queue = getattr(engine, "image_queue", None)
    processing_targets = _snapshot_display_processing_targets(display_manager)
    if not image_processing_authority_available(engine):
        logger.error(
            "[ASYNC-PREV] Foreground ImageWorker unavailable; preserving previous-image history"
        )
        return False
    # Pad metas to match display count
    while len(image_metas) < len(processing_targets):
        image_metas.append(image_metas[-1] if image_metas else None)

    def _do_load() -> Optional[Dict]:
        try:
            if not _runtime_identity_is_current(
                engine,
                runtime_generation,
                display_manager,
                label="previous_image_worker_start",
            ):
                return None
            if not _source_queue_is_current(engine, source_queue, label="previous_image_worker_start"):
                return None
            resample_filter, sharpen = _get_display_quality_settings(engine)
            processed_images = _process_previous_images_with_exact_reuse(
                engine,
                list(processing_targets),
                image_metas,
                resample_filter,
                sharpen,
            )
            return {"processed": processed_images} if processed_images else None
        except ImageProcessingAbortError as exc:
            logger.log(
                _abort_level(exc),
                "[ASYNC-PREV] Image processing aborted; previous-image history remains valid type=%s: %s",
                type(exc).__name__,
                exc,
            )
            raise
        except Exception as exc:
            logger.exception("[ASYNC-PREV] Background processing failed: %s", exc)
            return None
    def _on_complete(result) -> None:
        if not _runtime_identity_is_current(
            engine,
            runtime_generation,
            display_manager,
            label="previous_image_worker_complete",
        ):
            return
        if not _source_queue_is_current(engine, source_queue, label="previous_image_worker_complete"):
            engine._clear_unaccepted_image_change_work()
            return
        try:
            authority_error = (
                getattr(result, "error", None)
                if result is not None and not bool(getattr(result, "success", False))
                else None
            )
            if isinstance(authority_error, ImageProcessingAbortError):
                logger.error(
                    "[ASYNC-PREV] Image processing aborted after admission; preserving "
                    "previous-image history type=%s: %s",
                    type(authority_error).__name__,
                    authority_error,
                )
                engine._loading_in_progress = False
                try:
                    pending = getattr(display_manager, "set_transition_work_pending", None)
                    if callable(pending):
                        pending(False)
                except Exception:
                    logger.debug(
                        "[ASYNC-PREV] Failed to clear transition pending state after worker outage",
                        exc_info=True,
                    )
                return
            data = result.result if result and result.success else None
            if data is None:
                engine._loading_in_progress = False
                try:
                    pending = getattr(display_manager, "set_transition_work_pending", None)
                    if callable(pending):
                        pending(False)
                except Exception:
                    logger.debug("[ASYNC-PREV] Failed to clear transition pending state", exc_info=True)
                return
            processed = data['processed']
            for i, descriptor in enumerate(processing_targets):
                if i not in processed:
                    setter = getattr(display_manager, "set_transition_work_pending", None)
                    if callable(setter):
                        setter(False, screen_index=descriptor.screen_index)
            stagger_ms = _image_batch_display_stagger_ms(display_manager)
            displayed = []
            for i, descriptor in enumerate(processing_targets):
                if i not in processed:
                    continue
                proc = processed[i]
                presentation_image = proc.presentation_image
                delay_ms = i * stagger_ms
                if delay_ms > 0:
                    def _delayed(
                        manager=display_manager,
                        pi=presentation_image,
                        ip=proc.path,
                        screen_index=descriptor.screen_index,
                    ):
                        if not _source_queue_is_current(engine, source_queue, label="previous_image_display_stagger"):
                            manager.set_transition_work_pending(False, screen_index=screen_index)
                            return
                        _apply_display_presentation_with_perf(
                            manager,
                            pi,
                            ip,
                            reason="previous_image_display_stagger",
                            display_index=screen_index,
                        )
                    _schedule_engine_delay(
                        engine,
                        delay_ms,
                        _delayed,
                        reason="previous_image_display_stagger",
                        display_index=descriptor.screen_index,
                        callable_label="previous_image_apply",
                    )
                else:
                    _apply_display_presentation_with_perf(
                        display_manager,
                        presentation_image,
                        proc.path,
                        reason="previous_image_display_immediate",
                        display_index=descriptor.screen_index,
                    )
                displayed.append(proc.path)
            if displayed:
                engine.image_changed.emit(displayed[0])
                logger.info("[ASYNC-PREV] Previous images displayed on %d displays", len(displayed))
            engine._loading_in_progress = False
            try:
                if engine.display_manager and not engine.display_manager.has_transition_work_pending():
                    pending = getattr(display_manager, "set_transition_work_pending", None)
                    if callable(pending):
                        pending(False)
            except Exception:
                logger.debug("[ASYNC-PREV] Failed to reconcile transition pending state", exc_info=True)
        except Exception as e:
            logger.exception("[ASYNC-PREV] UI callback failed: %s", e)
            engine._loading_in_progress = False
            try:
                pending = getattr(display_manager, "set_transition_work_pending", None)
                if callable(pending):
                    pending(False)
            except Exception:
                logger.debug("[ASYNC-PREV] Failed to clear transition pending state", exc_info=True)

    try:
        engine.thread_manager.submit_compute_task(
            _do_load,
            callback=lambda r: engine.thread_manager.run_on_ui_thread(lambda: _on_complete(r)),
            category="image.previous_load",
        )
        return True
    except Exception as e:
        logger.error(
            "[ASYNC-PREV] Failed to submit task; synchronous/QPixmap fallback is forbidden: %s",
            e,
        )
        return False


# ------------------------------------------------------------------
# Prefetch scheduling
# ------------------------------------------------------------------

def _has_transition_work_pending(engine: ScreensaverEngine) -> bool:
    """Return True while any display still owns transition/image-change work."""
    try:
        if engine.display_manager and (
            engine.display_manager.has_running_transition()
            or engine.display_manager.has_transition_work_pending()
        ):
            return True
    except Exception as e:
        logger.debug("[ENGINE] Exception suppressed: %s", e)
    return False


def _image_batch_display_stagger_ms(display_manager: object) -> int:
    """Spread real transitions, but retain the quick first-image/gentle-start path.

    A first-frame batch has no prior wallpaper transition to conceal; making its
    second image wait 1.2 seconds would regress the accepted startup reveal.
    Duration compensation is owned by DisplayManager's per-display request.
    """
    has_image = getattr(display_manager, "has_presented_image", None)
    return (TRANSITION_STAGGER_MS if callable(has_image) and has_image()
            else FIRST_IMAGE_STAGGER_MS)


def schedule_prefetch(engine: ScreensaverEngine) -> None:
    """Schedule prefetch of upcoming images."""
    try:
        if not engine.image_queue or not engine._prefetcher or engine._prefetch_ahead <= 0:
            return
        if _has_transition_work_pending(engine):
            if is_verbose_logging():
                logger.debug("Prefetch deferred: transition still active or pending")
            return
        preview_many = getattr(engine.image_queue, "preview_upcoming", None)
        if callable(preview_many):
            upcoming = preview_many(engine._prefetch_ahead)
            preview_source = "preview_upcoming"
        else:
            upcoming = engine.image_queue.peek_many(engine._prefetch_ahead)
            preview_source = "peek_many"

        paths: List[str] = []
        seen_paths: set[str] = set()
        for m in upcoming:
            try:
                p = str(m.local_path) if m and m.local_path else (m.url or "")
                if p and p not in seen_paths:
                    seen_paths.add(p)
                    paths.append(p)
            except Exception as _e:
                logger.debug("[ENGINE] Exception suppressed: %s", _e)
                continue
        if not paths:
            protector = getattr(getattr(engine, "_image_cache", None), "set_protected_keys", None)
            if callable(protector):
                protector(())
            return

        # One display snapshot per prefetch cycle: the protected keys, the plan and the cover targets share it.
        targets = _snapshot_display_processing_targets(getattr(engine, "display_manager", None))
        protected_keys = _build_immediate_prefetch_protected_keys(engine, paths, targets)
        protector = getattr(getattr(engine, "_image_cache", None), "set_protected_keys", None)
        if callable(protector):
            protector(protected_keys)

        scaled_requests = _build_prefetch_scaled_requests(engine, paths, targets)
        source_paths = list(dict.fromkeys(request["path"] for request in scaled_requests))
        # Register the complete derivative plan together so one worker decode
        # can feed every planned display variant. No raw parent producer exists.
        _bump_cache_runtime_stat(
            engine,
            "prefetch_source_paths",
            len(source_paths),
        )
        _bump_cache_runtime_stat(
            engine,
            "prefetch_skipped_display_ready",
            max(0, len(paths) - len(source_paths)),
        )
        _cache_trace(
            "Prefetch preview source=%s path_count=%d source_batches=%d "
            "display_ready_skips=%d paths=%s",
            preview_source,
            len(paths),
            len(source_paths),
            max(0, len(paths) - len(source_paths)),
            " | ".join(paths[:5]),
        )
        # Always wake already-registered source intents on the accepted
        # transition-complete reseed, even when the *new* preview produces no
        # derivative requests. Otherwise a foreground-paused source batch can
        # remain stranded indefinitely when the lookahead was already queued.
        # An empty registration only prunes the bounded queue and pumps it;
        # it never decodes a source or adds another scheduler.
        if scaled_requests:
            _bump_cache_runtime_stat(engine, "scaled_prefetch_requests", len(scaled_requests))
        queued_count = engine._prefetcher.register_scaled_requests(scaled_requests)
        if scaled_requests or queued_count:
            _cache_trace(
                "Queued scaled warmup request_count=%d prepared=%d preview_source=%s",
                queued_count,
                len(scaled_requests),
                preview_source,
            )

        if is_perf_metrics_enabled():
            logger.info(
                "[PERF] [PREFETCH] scheduled preview_paths=%d source_batches=%d "
                "scaled_requests=%d protected_immediate=%d source=%s",
                len(paths),
                len(source_paths),
                len(scaled_requests),
                len(protected_keys),
                preview_source,
            )
        elif is_verbose_logging():
            logger.debug("Prefetch scheduled for %d upcoming images", len(paths))
    except Exception:
        logger.exception("[PREFETCH] Preview registration failed")
        raise


def _schedule_prefetch_resume(
    engine: ScreensaverEngine,
    *,
    initial_delay_ms: int,
    screen_index: Optional[int],
    reason: str,
) -> None:
    """Resume one generation-scoped prefetch intent when image work is idle.

    The old process-wide boolean could be stranded when a delayed callback was
    rejected as stale before its body ran.  Ownership is now a
    ``(runtime_generation, token, reason)`` claim.  A newer generation may always
    supersede an older claim, and an active transition does not cause a periodic
    recheck: the intent simply waits for the authoritative transition-complete
    event to call this function again.
    """

    prefetcher = getattr(engine, "_prefetcher", None)
    if prefetcher is None:
        return

    generation = int(getattr(engine, "_runtime_generation", 0))
    claim = getattr(engine, "_prefetch_resume_claim", None)
    if claim is not None and int(claim[0]) != generation:
        _cache_trace(
            "Discarding stale prefetch-resume claim old_generation=%s new_generation=%s",
            claim[0],
            generation,
        )
        engine._prefetch_resume_claim = None
        claim = None

    if claim is None:
        token = int(getattr(engine, "_prefetch_resume_token", 0)) + 1
        engine._prefetch_resume_token = token
        claim = (generation, token, str(reason))
        engine._prefetch_resume_claim = claim
        _bump_cache_runtime_stat(engine, "prefetch_resume_scheduled")
    else:
        token = int(claim[1])

    if _has_transition_work_pending(engine):
        _cache_trace(
            "Deferred prefetch resume waiting on transition event "
            "origin=%s generation=%d token=%d screen=%s",
            reason,
            generation,
            token,
            screen_index if screen_index is not None else "shared",
        )
        return

    delay_ms = max(0, int(initial_delay_ms))
    in_cooldown = getattr(prefetcher, "is_in_post_transition_delay", None)
    if callable(in_cooldown) and in_cooldown():
        remaining_reader = getattr(
            prefetcher,
            "get_remaining_post_transition_delay_ms",
            None,
        )
        if callable(remaining_reader):
            try:
                delay_ms = max(delay_ms, int(remaining_reader()))
            except Exception:
                pass

    _cache_trace(
        "Deferred prefetch resume scheduled reason=%s generation=%d token=%d "
        "screen=%s delay_ms=%d",
        reason,
        generation,
        token,
        screen_index if screen_index is not None else "shared",
        delay_ms,
    )

    _schedule_engine_delay(
        engine,
        delay_ms,
        partial(_resume_prefetch, engine, prefetcher, claim, reason, screen_index),
        reason=f"prefetch_resume_{reason}_initial",
        display_index=screen_index,
        callable_label="prefetch_resume",
    )


def _resume_prefetch(
    engine: ScreensaverEngine,
    prefetcher: Any,
    claim: tuple,
    reason: str,
    screen_index: Optional[int],
) -> None:
    """Run one claimed prefetch resume, or re-arm it through its cooldown.

    Module-level and bound with ``partial``: a nested closure that re-armed
    itself referred to its own cell and left one garbage cycle per rotation.
    """
    generation, token = int(claim[0]), int(claim[1])
    current_claim = getattr(engine, "_prefetch_resume_claim", None)
    if current_claim != claim:
        return
    # A transition may have begun after the event scheduled this callback.
    # Do not poll.  Leave the claim pending; the next authoritative
    # transition-complete event will schedule it again.
    if _has_transition_work_pending(engine):
        _cache_trace(
            "Deferred prefetch resume returned to transition wait "
            "origin=%s generation=%d token=%d",
            reason,
            generation,
            token,
        )
        return

    in_cooldown_now = getattr(prefetcher, "is_in_post_transition_delay", None)
    if callable(in_cooldown_now) and in_cooldown_now():
        remaining_ms = 0
        remaining_reader = getattr(
            prefetcher,
            "get_remaining_post_transition_delay_ms",
            None,
        )
        if callable(remaining_reader):
            try:
                remaining_ms = max(0, int(remaining_reader()))
            except Exception:
                remaining_ms = 0
        if remaining_ms > 0:
            _cache_trace(
                "Deferred prefetch resume honoring remaining cooldown "
                "origin=%s generation=%d token=%d delay_ms=%d",
                reason,
                generation,
                token,
                remaining_ms,
            )
            _schedule_engine_delay(
                engine,
                remaining_ms,
                partial(_resume_prefetch, engine, prefetcher, claim, reason, screen_index),
                reason=f"prefetch_resume_{reason}_cooldown",
                display_index=screen_index,
                callable_label="prefetch_resume",
            )
            return

    engine._prefetch_resume_claim = None
    _bump_cache_runtime_stat(engine, "prefetch_resume_runs")
    _cache_trace(
        "Deferred prefetch resume running origin=%s generation=%d token=%d",
        reason,
        generation,
        token,
    )
    schedule_prefetch(engine)

def schedule_prefetch_after_runtime_ready(engine: ScreensaverEngine) -> None:
    """Reseed exact-next warmup after a rebuilt runtime owns first frames.

    Multi-display first-image publication is staggered.  The ordinary completion
    callback can therefore attempt ``schedule_prefetch()`` while the batch still
    owns an unpublished destination, then return with no transition-complete
    signal to rescue it.  Queue one generation-fenced retry through the existing
    prefetch owner after authoritative first frames instead.
    """

    # A delayed source-batch continuation belongs to the old runtime's
    # display dimensions even when the engine has retained its ImagePrefetcher.
    # Invalidate that queue before the new generation reseeds it. Otherwise a
    # stale generation-fenced callback could be dropped while its local
    # "next batch pending" latch blocks the new generation indefinitely (R-65).
    prefetcher = getattr(engine, "_prefetcher", None)
    clear = getattr(prefetcher, "clear_inflight", None)
    if callable(clear):
        clear()
    if is_perf_metrics_enabled():
        logger.info(
            "[PERF] [PREFETCH] runtime_ready_reseed generation=%s",
            getattr(engine, "_runtime_generation", "unknown"),
        )
    _schedule_prefetch_resume(
        engine,
        initial_delay_ms=0,
        screen_index=None,
        reason="runtime_ready",
    )


def notify_transition_complete(engine: ScreensaverEngine, screen_index: Optional[int] = None) -> None:
    """Notify the shared prefetch pipeline that a display transition finished."""

    prefetcher = getattr(engine, "_prefetcher", None)
    if prefetcher is None:
        return

    try:
        prefetcher.notify_transition_complete()
    except Exception as e:
        logger.debug("[PREFETCH] Failed to mark transition completion: %s", e)
        return

    delay_ms = 0
    try:
        delay_ms = max(0, int(prefetcher.get_post_transition_delay_ms()))
    except Exception as e:
        logger.debug("[PREFETCH] Failed to read post-transition delay: %s", e)
        delay_ms = 0

    if is_perf_metrics_enabled():
        logger.info(
            "[PERF] [PREFETCH] transition_complete screen=%s delay_ms=%d",
            screen_index if screen_index is not None else "shared",
            delay_ms,
        )
    _schedule_prefetch_resume(
        engine,
        initial_delay_ms=delay_ms,
        screen_index=screen_index,
        reason="transition_complete",
    )
