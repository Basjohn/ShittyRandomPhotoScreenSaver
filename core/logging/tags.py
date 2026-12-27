"""Standard logging tags for consistent log filtering.

These tags are used throughout the codebase to enable log filtering
and routing to appropriate log files.

Usage:
    from core.logging.tags import TAG_PERF, TAG_WORKER
    logger.info(f"{TAG_PERF} Operation took {elapsed:.2f}ms")
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Iterable


# Reserved structured LogRecord metadata.  A tuple is required because one
# record may intentionally belong to more than one sidecar family (for
# example, a PERF cache summary belongs to both ``perf`` and ``cache``).
LOG_FAMILY_FIELD = "srpss_log_families"
# Explicit opt-in for diagnostic records that should remain in an active
# dedicated sidecar even when their severity is WARNING.  Central handlers
# only suppress this marker when at least one declared family sidecar is live,
# so evidence is never discarded when the sidecar is disabled.
LOG_SIDECAR_ONLY_FIELD = "srpss_sidecar_only"

LOG_FAMILY_PERF = "perf"
LOG_FAMILY_WIDGET_PERF = "widget_perf"
LOG_FAMILY_USAGE = "usage"
LOG_FAMILY_VISUALIZER = "visualizer"
LOG_FAMILY_VISUALIZER_VOLUME = "visualizer_volume"
LOG_FAMILY_GEOMETRY = "geometry"
LOG_FAMILY_SETTINGS = "settings"
LOG_FAMILY_LIFECYCLE = "lifecycle"
LOG_FAMILY_CACHE = "cache"
LOG_FAMILY_STEAM = "steam"
LOG_FAMILY_FEEDS = "feeds"
LOG_FAMILY_STUDIO = "studio"

#: ``extra`` for a ``[PERF]`` threshold notice (slow callback, delivery, timer gap, GC summary): a perf-mode diagnostic,
#: not product degradation, so it lives in the perf sidecar and stays out of main and the console while that sidecar is
#: active (``Docs/Guides/Logging_Guide.md``, Main Contract). Read-only: logging copies it into each record.
PERF_NOTICE_EXTRA = MappingProxyType({LOG_FAMILY_FIELD: (LOG_FAMILY_PERF,), LOG_SIDECAR_ONLY_FIELD: True})

KNOWN_LOG_FAMILIES = frozenset(
    {
        LOG_FAMILY_PERF,
        LOG_FAMILY_WIDGET_PERF,
        LOG_FAMILY_USAGE,
        LOG_FAMILY_VISUALIZER,
        LOG_FAMILY_VISUALIZER_VOLUME,
        LOG_FAMILY_GEOMETRY,
        LOG_FAMILY_SETTINGS,
        LOG_FAMILY_LIFECYCLE,
        LOG_FAMILY_CACHE,
        LOG_FAMILY_STEAM,
        LOG_FAMILY_FEEDS,
        LOG_FAMILY_STUDIO,
    }
)


def normalize_log_families(value: object) -> tuple[str, ...]:
    """Return known, lower-case family ids in stable de-duplicated order."""

    if isinstance(value, str):
        values: Iterable[object] = (value,)
    elif isinstance(value, (tuple, list, set, frozenset)):
        values = value
    else:
        return ()

    normalized: list[str] = []
    for item in values:
        family = str(item or "").strip().lower()
        if family in KNOWN_LOG_FAMILIES and family not in normalized:
            normalized.append(family)
    return tuple(normalized)

# =============================================================================
# Performance and Metrics
# =============================================================================

TAG_PERF = "[PERF]"
"""Performance metrics - routed to screensaver_perf.log"""

TAG_WIDGET_PERF = "[PERF_WIDGET]"
"""Per-widget instrumentation metrics routed to perf_widgets.log"""

# =============================================================================
# Operation Tags
# =============================================================================

TAG_ASYNC = "[ASYNC]"
"""Async operations and callbacks."""

TAG_RSS = "[RSS]"
"""RSS feed operations."""

TAG_WORKER = "[WORKER]"
"""Worker process operations."""

# =============================================================================
# Export all tags
# =============================================================================

__all__ = [
    # Structured record family metadata
    "LOG_FAMILY_FIELD",
    "LOG_SIDECAR_ONLY_FIELD",
    "LOG_FAMILY_PERF",
    "LOG_FAMILY_WIDGET_PERF",
    "LOG_FAMILY_USAGE",
    "LOG_FAMILY_VISUALIZER",
    "LOG_FAMILY_VISUALIZER_VOLUME",
    "LOG_FAMILY_GEOMETRY",
    "LOG_FAMILY_SETTINGS",
    "LOG_FAMILY_LIFECYCLE",
    "LOG_FAMILY_CACHE",
    "LOG_FAMILY_STEAM",
    "LOG_FAMILY_FEEDS",
    "LOG_FAMILY_STUDIO",
    "KNOWN_LOG_FAMILIES",
    "normalize_log_families",
    # Performance
    "TAG_PERF",
    # Components
    "TAG_WORKER",
    # Operations
    "TAG_ASYNC",
    "TAG_RSS",
]
