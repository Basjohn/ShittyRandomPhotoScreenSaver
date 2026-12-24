"""One-shot cache-first feed source transaction.

There is deliberately no scheduler here.  ``widgets.feed_runtime`` owns due
times and workers; this source makes one bounded transaction and cannot create
polling/churn on its own.
"""
from __future__ import annotations

from dataclasses import replace
from email.utils import parsedate_to_datetime
import logging
import math
import time
from typing import TYPE_CHECKING, Callable

from .cache import FeedCacheStore
from .models import FeedCacheRecord, FeedHealth, FeedRefreshResult, FeedSnapshot, FeedSourceSpec
from .normalization import endpoint_fingerprint

if TYPE_CHECKING:
    from .transport import FeedHttpTransport


logger = logging.getLogger(__name__)


class FeedRefreshCancelled(RuntimeError):
    """An unobserved source was retired; not a provider failure or backoff."""


_BACKOFF_SECONDS = (60, 5 * 60, 15 * 60, 60 * 60, 6 * 60 * 60)


def _backoff_until(now: float, failures: int) -> float:
    index = min(max(1, failures), len(_BACKOFF_SECONDS)) - 1
    return now + _BACKOFF_SECONDS[index]


class FeedSource:
    def __init__(
        self,
        spec: FeedSourceSpec,
        *,
        transport: "FeedHttpTransport | None" = None,
        transport_factory: Callable[[], "FeedHttpTransport"] | None = None,
        cache: FeedCacheStore | None = None,
        should_continue: Callable[[], bool] | None = None,
        now=time.time,
        document_adapter: Callable[[bytes, str, int], object] | None = None,
        document_parser: Callable[[bytes, str, int], object] | None = None,
        response_examiner: Callable[[object, str, int], object] | None = None,
        max_discovery_fetches: int | None = None,
        empty_is_sound: bool = False,
    ) -> None:
        if transport is not None and transport_factory is not None:
            raise ValueError("provide transport or transport_factory, not both")
        self.spec = spec
        # Keep transport/parser machinery asleep during cache-only admission.
        # A fresh last-good snapshot can therefore paint without constructing a
        # requests.Session or importing feedparser at all.
        self.transport: "FeedHttpTransport | None" = transport
        self._transport_factory = transport_factory
        self.cache = cache or FeedCacheStore()
        self.now = now
        self._should_continue = should_continue
        # Optional reader for structured non-feed sources (wallpaper image
        # listings); FEEDS widgets never pass one.
        self._document_adapter = document_adapter
        # FEEDS widgets inject one family-owned isolated parser.  Other source
        # users retain the direct parser path.  Keeping the dependency injected
        # preserves cache-only startup neutrality and avoids importing
        # feedparser merely because a source object exists.
        self._document_parser = document_parser
        # FEEDS may isolate examination in its family parser child. Wallpaper
        # pools inject strict provider examination here; custom wallpaper URLs
        # keep generic parsing/discovery through the document adapter above.
        self._response_examiner = response_examiner
        if max_discovery_fetches is not None and (type(max_discovery_fetches) is not int or max_discovery_fetches < 1):
            raise ValueError("max_discovery_fetches must be a positive integer")
        self._max_discovery_fetches = max_discovery_fetches
        # A search's page may hold nothing: only its owner can tell that from a feed that broke.
        self._empty_is_sound = bool(empty_is_sound)

    def _ensure_needed(self) -> None:
        if self._should_continue is not None and not self._should_continue():
            raise FeedRefreshCancelled("feed source no longer active")

    def _transport_for_refresh(self) -> "FeedHttpTransport":
        if self.transport is None:
            if self._transport_factory is not None:
                self.transport = self._transport_factory()
            else:
                from .transport import FeedHttpTransport
                self.transport = FeedHttpTransport()
        return self.transport

    @property
    def fingerprint(self) -> str:
        return endpoint_fingerprint(self.spec.url)

    def load_cached(self) -> FeedRefreshResult:
        record = self._load_compatible_record()
        if record is None:
            return FeedRefreshResult("unavailable", None, FeedHealth(), failure="no_cache")
        return self._result_from_record(
            record,
            status="available" if record.snapshot is not None else "unavailable",
            failure=record.health.last_failure,
        )

    def _artwork_cache(self):
        root = getattr(self.cache, "root", None)
        if root is None:
            return None
        from .artwork import FeedArtworkCache
        return FeedArtworkCache(root / "artwork")

    def _restored_artwork(
        self, record: FeedCacheRecord
    ) -> tuple[tuple[tuple[str, str], ...], tuple[tuple[str, str], ...]]:
        """Validated local artwork for one durable last-good record.

        Missing/evicted images are dropped individually.  They never quarantine
        or invalidate the article cache that referred to them.
        """
        if record.snapshot is None or not record.artwork_files_by_item:
            return (), ()
        cache = self._artwork_cache()
        if cache is None:
            return (), ()
        valid_item_ids = {item.item_id for item in record.snapshot.document.items}
        local: list[tuple[str, str]] = []
        files: list[tuple[str, str]] = []
        for item_id, filename in record.artwork_files_by_item:
            if item_id not in valid_item_ids:
                continue
            uri = cache.cached_filename(filename)
            if not uri:
                continue
            local.append((item_id, uri))
            files.append((item_id, filename))
        return tuple(local), tuple(files)

    def _result_from_record(
        self, record: FeedCacheRecord, *, status: str, changed: bool = False, failure: str = ""
    ) -> FeedRefreshResult:
        local, files = self._restored_artwork(record)
        return FeedRefreshResult(
            status, record.snapshot, record.health, changed=changed, failure=failure,
            local_artwork_by_item=local, artwork_files_by_item=files,
        )

    def persist_artwork_bindings(self, result: FeedRefreshResult) -> FeedRefreshResult:
        """Persist accepted item -> artwork-file bindings beside last-good text.

        Called from the existing FEEDS IO worker after an artwork batch.  The
        feed cache remains authoritative and atomic; QML never sees filenames.
        If the underlying article generation changed before this write, the
        binding is rejected rather than being attached to the wrong snapshot.
        """
        if result.snapshot is None:
            return result
        record = self._load_compatible_record()
        if (record is None or record.snapshot is None
                or record.snapshot.document != result.snapshot.document):
            return result
        cache = self._artwork_cache()
        if cache is None:
            return result
        allowed = {item.item_id for item in record.snapshot.document.items}
        merged: dict[str, str] = {}
        for item_id, filename in (*record.artwork_files_by_item, *result.artwork_files_by_item):
            if item_id not in allowed:
                continue
            if cache.cached_filename(filename):
                merged[item_id] = filename
        updated = replace(record, artwork_files_by_item=tuple(merged.items()))
        if self._persist_best_effort(updated):
            local, files = self._restored_artwork(updated)
            return replace(result, local_artwork_by_item=local, artwork_files_by_item=files)
        return result

    def refresh(self) -> FeedRefreshResult:
        self._ensure_needed()
        now = float(self.now())
        record = self._load_compatible_record()
        if record is None:
            record = FeedCacheRecord(source_id=self.spec.source_id, endpoint_fingerprint=self.fingerprint)
        self._ensure_needed()
        health = record.health
        if health.backoff_until is not None and now < health.backoff_until:
            return self._result_from_record(
                record,
                status="backoff_cache" if record.snapshot is not None else "unavailable",
                failure=health.last_failure or "backoff_active",
            )

        # Parser and HTTP dependencies are imported only for an actual network
        # refresh, never for cache-only startup.
        from .discovery import resolve_feed
        from .normalization import redacted_url_for_log
        from .parser import FeedParseError
        from .transport import FeedTransportError

        try:
            same_endpoint = record.endpoint_fingerprint == self.fingerprint
            # A site address resolves once to its feed; steady refreshes go
            # straight to that feed with its own validators. Discovery runs
            # again only when the resolution is gone or no longer a feed.
            resolved_url = record.resolved_url if same_endpoint else ""
            home_url = (
                record.snapshot.document.home_url
                if same_endpoint and record.snapshot is not None else ""
            )
            resolution = resolve_feed(
                self._transport_for_refresh().fetch,
                resolved_url or self.spec.url,
                etag=record.etag if same_endpoint else "",
                last_modified=record.last_modified if same_endpoint else "",
                configured_url=self.spec.url,
                home_url=home_url,
                max_items=self.spec.max_items,
                should_continue=self._should_continue,
                document_adapter=self._document_adapter,
                document_parser=self._document_parser,
                response_examiner=self._response_examiner,
                **({"max_fetches": self._max_discovery_fetches} if self._max_discovery_fetches is not None else {}),
            )
            self._ensure_needed()
            response = resolution.response
            if response.status == "not_modified":
                if record.snapshot is None or not same_endpoint:
                    return self._failure(record, now, "not_modified_without_matching_cache")
                updated = replace(
                    record,
                    etag=response.etag or record.etag,
                    last_modified=response.last_modified or record.last_modified,
                    health=FeedHealth(
                        last_checked_at=now,
                        last_success_at=now,
                        consecutive_failures=0,
                    ),
                )
                self._persist_best_effort(updated)
                return self._result_from_record(updated, status="not_modified", changed=False)

            document = resolution.document
            if document is not None and not document.items and self._empty_is_sound:
                # The site answered and has nothing here: no failure, no backoff, and the last-good listing stays.
                checked = replace(record, health=FeedHealth(last_checked_at=now, last_success_at=now))
                self._persist_best_effort(checked)
                return replace(self._result_from_record(checked, status="empty"),
                               snapshot=FeedSnapshot(document=document, fetched_at=now))
            if document is None or not document.items:
                # A syntactically valid but empty replacement is not allowed to
                # erase established state.  Treat it like a transient source
                # failure and retain last-good under normal backoff.
                raise FeedParseError("feed contains no usable items")
            if resolution.discovered:
                logger.info(
                    "[FEEDS][DISCOVERY] source=%s address=%s feed=%s via=%s fetches=%d",
                    self.spec.source_id, redacted_url_for_log(self.spec.url),
                    redacted_url_for_log(resolution.feed_url), resolution.via, resolution.attempts,
                )
            snapshot = FeedSnapshot(document=document, fetched_at=now)
            changed = record.snapshot is None or record.snapshot.document != document
            updated = FeedCacheRecord(
                source_id=self.spec.source_id,
                endpoint_fingerprint=self.fingerprint,
                snapshot=snapshot,
                health=FeedHealth(last_checked_at=now, last_success_at=now),
                etag=response.etag,
                last_modified=response.last_modified,
                resolved_url="" if resolution.feed_url == self.spec.url else resolution.feed_url,
                # An unchanged document keeps its already-validated artwork
                # association. A changed document starts with no binding and the
                # ordinary optional artwork follow-on repopulates it.
                artwork_files_by_item=(
                    record.artwork_files_by_item
                    if record.snapshot is not None and record.snapshot.document == document
                    else ()
                ),
            )
            self._persist_best_effort(updated)
            return self._result_from_record(updated, status="available", changed=changed)
        except (FeedTransportError, FeedParseError, ValueError, OSError) as exc:
            self._ensure_needed()
            status = getattr(exc, "status_code", None)
            failure = f"HTTP {status}" if isinstance(status, int) else type(exc).__name__
            return self._failure(record, now, failure, retry_after=getattr(exc, "retry_after", ""))


    def _persist_best_effort(self, record: FeedCacheRecord) -> bool:
        self._ensure_needed()
        try:
            self.cache.write(self.spec.cache_key, record)
            return True
        except (OSError, ValueError) as exc:
            # A cache/storage failure must not convert a valid in-memory feed
            # generation into a runtime outage or destroy an already-loaded
            # last-good snapshot.  The next coordinator pulse may retry.
            logger.warning("Feed cache write failed for %s: %s", self.spec.source_id, type(exc).__name__)
            return False

    def _load_compatible_record(self) -> FeedCacheRecord | None:
        record = self.cache.read(self.spec.cache_key)
        if record is None:
            return None
        if record.source_id != self.spec.source_id:
            return None
        if record.endpoint_fingerprint != self.fingerprint and not self.spec.allow_endpoint_migration:
            return None
        return record

    def _failure(self, record: FeedCacheRecord, now: float, failure: str, *, retry_after: str = "") -> FeedRefreshResult:
        failures = min(999, record.health.consecutive_failures + 1)
        until = _backoff_until(now, failures)
        if retry_after:
            try:
                delay = float(retry_after) if retry_after.isascii() and retry_after.isdigit() else parsedate_to_datetime(retry_after).timestamp() - now
                if math.isfinite(delay) and delay > 0:
                    until = max(until, now + delay)
            except (ValueError, TypeError, OverflowError):
                logger.warning("[FEEDS] Ignoring malformed Retry-After header")
        health = FeedHealth(
            last_checked_at=now,
            last_success_at=record.health.last_success_at,
            consecutive_failures=failures,
            last_failure=str(failure)[:240],
            backoff_until=until,
        )
        updated = replace(record, health=health)
        self._persist_best_effort(updated)
        return self._result_from_record(
            updated,
            status="stale_cache" if record.snapshot is not None else "unavailable",
            changed=False,
            failure=health.last_failure,
        )
