"""RSSCache - the wallpaper-feed image pool on disk and in memory.

Responsibilities:
    - The pool: image files directly under the cache directory, newest first,
      bounded by count and bytes, with an index of each file's real pixel size,
      fetch time and origin (``state/pool.json``) so startup never probes files.
    - Retirement: a file replaced by the session rotation is hidden at once and
      deleted at the next session start, so nothing still in this session's
      history loses its file.
    - Rejected-URL memory: image URLs that cannot fill the displays (with the
      size they had) are not fetched again while that still holds.
    - Shown memory: an image that has left the pool is not the next to come back.

State lives under ``state/`` so the pool's eviction sweep never touches it.
Writes commit instance-local changes under a bounded OS lock and atomically
replace the index. Corrupt state is rebuilt from retained metadata, never
fatal. Copy-on-write lists keep reads lock-free for the UI thread.
"""
from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
import threading
import uuid
from typing import Dict, Iterable, List, Optional, Set, Tuple

from sources.base_provider import ImageMetadata, ImageSourceType
from sources.rss.constants import (
    DEFAULT_MAX_CACHE_SIZE_MB,
    MAX_CACHED_IMAGES_TO_LOAD,
    MAX_REJECTED_URLS,
    MAX_SHOWN_URLS,
    MIN_CACHE_BEFORE_CLEANUP,
    REJECTED_URL_TTL_DAYS,
    ROTATE_AGAIN_HOURS,
    SHOWN_URL_TTL_DAYS,
)
from core.logging.logger import get_logger

logger = get_logger(__name__)

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
_STATE_VERSION = 1


def pool_state_dir(cache_dir: Path) -> Path:
    """The pool's state directory (the index, and the wallpaper sources' feed records under ``feeds/``)."""
    return Path(cache_dir) / "state"


def url_key(url: str) -> str:
    """The stable file stem / memory key for an image URL."""
    return hashlib.md5(str(url).encode("utf-8", errors="replace")).hexdigest()


@dataclass(frozen=True)
class PoolEntry:
    metadata: ImageMetadata
    width: Optional[int]
    height: Optional[int]
    fetched_at: float
    origin: str = ""  # the pool id or custom feed it came from; "" for images from before this was kept

    @property
    def path(self) -> Path:
        return Path(self.metadata.local_path)


class RSSCache:
    """Manages the on-disk wallpaper pool and its small persisted index."""

    def __init__(
        self,
        cache_dir: Optional[Path] = None,
        max_cache_size_mb: int = DEFAULT_MAX_CACHE_SIZE_MB,
        resource_manager=None,
    ):
        if cache_dir:
            self.cache_dir = Path(cache_dir)
        else:
            from core.settings.storage_paths import get_rss_cache_dir
            self.cache_dir = get_rss_cache_dir()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.state_dir = pool_state_dir(self.cache_dir)
        self.max_cache_size = max_cache_size_mb * 1024 * 1024
        self._entries: List[PoolEntry] = []
        self._index: Dict[str, dict] = {}
        self._retired: Set[str] = set()
        self._rejected: Dict[str, list] = {}
        self._shown: Dict[str, float] = {}
        self._came_back: Set[str] = set()  # added since the last commit: whoever retired them before is overruled
        self._saved_inputs = self._state_inputs()
        self._resource_id: Optional[str] = None
        if resource_manager is not None:
            try:
                from core.resources.types import ResourceType
                self._resource_id = resource_manager.register(
                    self,
                    resource_type=ResourceType.IMAGE_CACHE,
                    description=f"RSSCache: {self.cache_dir}",
                )
            except Exception as e:
                logger.debug(f"[RSS_CACHE] ResourceManager registration failed: {e}")

    # ------------------------------------------------------------------
    # Pool reads (any thread)
    # ------------------------------------------------------------------

    @property
    def entries(self) -> List[PoolEntry]:
        return self._entries  # reference read is atomic under CPython

    @property
    def images(self) -> List[ImageMetadata]:
        return [entry.metadata for entry in self._entries]

    @property
    def count(self) -> int:
        return len(self._entries)

    def existing_paths(self) -> Set[str]:
        return {str(entry.path) for entry in self._entries}

    def has_url(self, image_url: str) -> bool:
        key = url_key(image_url)
        return any(entry.path.stem == key for entry in self._entries)

    # ------------------------------------------------------------------
    # Load (startup; cheap: one small JSON read plus a magic-byte check)
    # ------------------------------------------------------------------

    def load_from_disk(self, *, purge_retired: bool = True) -> int:
        """Load the pool.

        ``purge_retired`` (a new process session) deletes files retired by an
        earlier session; a settings rebuild within the same session keeps them
        on disk (they may be in this session's history) but still hidden.
        """
        try:
            self._read_state()
            if purge_retired:
                for name in sorted(self._retired):
                    self._unlink(self.cache_dir / name)
                    self._index.pop(name, None)
                self._retired.clear()
            files = [f for f in self.cache_dir.iterdir()
                     if f.is_file() and f.suffix.lower() in _IMAGE_EXTENSIONS
                     and f.name not in self._retired]
            present = {f.name for f in files} | self._retired
            # Files removed outside the pool (Cache Maintenance) leave no index rows.
            self._index = {name: row for name, row in self._index.items() if name in present}
            files.sort(key=lambda f: self._fetched_at(f), reverse=True)
            pending: List[PoolEntry] = []
            removed = 0
            for cache_file in files[:MAX_CACHED_IMAGES_TO_LOAD]:
                try:
                    size = cache_file.stat().st_size
                    if size < 100 or not self._validate_image_header(cache_file):
                        self._unlink(cache_file)
                        self._index.pop(cache_file.name, None)
                        removed += 1
                        continue
                    pending.append(self._entry_for(cache_file, size))
                except OSError as e:
                    logger.debug(f"[RSS_CACHE] Skipping {cache_file.name}: {e}")
            self._entries = pending
            if removed:
                logger.info(f"[RSS_CACHE] Removed {removed} corrupt cached images")
            self._write_state()
            logger.info(f"[RSS_CACHE] Loaded {len(pending)} cached images from disk")
            return len(pending)
        except Exception as e:
            logger.error(f"[RSS_CACHE] Failed to load cached images: {e}")
            return 0

    def _fetched_at(self, path: Path) -> float:
        row = self._index.get(path.name) or {}
        value = row.get("fetched")
        if type(value) in {int, float}:
            return float(value)
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0

    def _entry_for(self, path: Path, file_size: int) -> PoolEntry:
        row = self._index.get(path.name) or {}
        width = row.get("w") if type(row.get("w")) is int else None
        height = row.get("h") if type(row.get("h")) is int else None
        fetched = self._fetched_at(path)
        metadata = ImageMetadata(
            source_type=ImageSourceType.RSS,
            source_id=str(row.get("source") or "cached"),
            image_id=path.name,
            local_path=path,
            url=str(row.get("url") or "") or None,
            title=str(row.get("title") or path.stem),
            width=width,
            height=height,
            fetched_date=datetime.fromtimestamp(fetched, tz=timezone.utc).replace(tzinfo=None),
            file_size=file_size,
            format=path.suffix[1:].upper(),
        )
        return PoolEntry(metadata, width, height, fetched, str(row.get("origin") or ""))

    # ------------------------------------------------------------------
    # Pool writes (IO worker)
    # ------------------------------------------------------------------

    def add(self, path: Path, *, width: int, height: int, url: str, source: str, title: str,
            fetched_at: Optional[float] = None, origin: str = "") -> PoolEntry:
        stamp = time.time() if fetched_at is None else float(fetched_at)
        self._retired.discard(path.name)  # back in the pool, so not deleted at the next session start
        self._came_back.add(path.name)    # also where another process had retired it
        self._index[path.name] = {"w": int(width), "h": int(height), "fetched": stamp,
                                  "url": str(url)[:4096], "source": str(source)[:4096],
                                  "title": str(title)[:300], "origin": str(origin)[:4096]}
        entry = self._entry_for(path, path.stat().st_size)
        self._entries = [*self._entries, entry]
        return entry

    def record_size(self, entry: PoolEntry, width: int, height: int) -> PoolEntry:
        """Index a legacy file's measured size (first session after the rebuild)."""
        row = self._index.setdefault(entry.path.name, {})
        row.update({"w": int(width), "h": int(height), "fetched": entry.fetched_at})
        updated = self._entry_for(entry.path, entry.metadata.file_size or 0)
        self._entries = [updated if e.path == entry.path else e for e in self._entries]
        return updated

    def retire(self, entries: Iterable[PoolEntry]) -> List[str]:
        """Hide entries now; their files are deleted at the next session start."""
        names = {entry.path.name for entry in entries}
        if not names:
            return []
        self._retired |= names
        self._came_back -= names
        self._entries = [e for e in self._entries if e.path.name not in names]
        for name in names:
            self._remember_shown(name)
        return [str(self.cache_dir / name) for name in sorted(names)]

    def _remember_shown(self, file_name: str) -> None:
        self._shown[Path(file_name).stem] = time.time()  # the stem is the URL's key (``url_key``)

    def was_shown(self, image_url: str) -> bool:
        """It was in the pool and has left it, not long ago."""
        stamp = self._shown.get(url_key(image_url))
        return stamp is not None and time.time() - stamp <= SHOWN_URL_TTL_DAYS * 86400

    def remember_rejected(self, image_url: str, size: Optional[Tuple[int, int]], *,
                          seconds: float = REJECTED_URL_TTL_DAYS * 86400) -> None:
        """Leave this address alone for ``seconds``: its picture is too small, is none, or did not come (no ``size``)."""
        self._rejected[url_key(image_url)] = [
            int(size[0]) if size else 0, int(size[1]) if size else 0,
            time.time() + min(0.0, seconds - REJECTED_URL_TTL_DAYS * 86400)]  # the stamp counts as this much older
        if len(self._rejected) > MAX_REJECTED_URLS:
            oldest = sorted(self._rejected, key=lambda k: self._rejected[k][2])
            for key in oldest[: len(self._rejected) - MAX_REJECTED_URLS]:
                del self._rejected[key]

    def is_rejected(self, image_url: str, required: Tuple[int, int]) -> bool:
        """Known not to fill displays of at least ``required`` (or not an image at all)."""
        row = self._rejected.get(url_key(image_url))
        if not row:
            return False
        width, height, stamp = row
        if time.time() - float(stamp) > REJECTED_URL_TTL_DAYS * 86400:
            return False
        if not width or not height:
            return True
        return not (width >= required[0] and height >= required[1])

    def save_state(self) -> bool:
        """Acknowledge the index commit; failure keeps local changes for a later explicit save."""
        return self._write_state()

    # ------------------------------------------------------------------
    # Eviction (bounded; never touches state/ or retired-but-listed files)
    # ------------------------------------------------------------------

    def cleanup(self, min_keep: int = MIN_CACHE_BEFORE_CLEANUP) -> None:
        """Evict the oldest image files when the pool exceeds its count or byte bounds."""
        try:
            self._delete_long_retired()
            in_pool = {entry.path.name for entry in self._entries}
            files = []
            total = 0
            for f in self.cache_dir.iterdir():
                # Retired files stay until the next session start (they may be in
                # this session's history); they are deleted by load_from_disk.
                if f.is_file() and f.suffix.lower() in _IMAGE_EXTENSIONS and f.name not in self._retired:
                    size = f.stat().st_size
                    files.append((f, size, self._fetched_at(f)))
                    total += size
            max_files = max(min_keep * 2, MAX_CACHED_IMAGES_TO_LOAD)
            if total <= self.max_cache_size and len(files) <= max_files:
                return
            files.sort(key=lambda row: (row[0].name in in_pool, row[2]))  # outside the pool, oldest first
            removable = max(0, len(files) - min_keep)
            removed = 0
            for path, size, _ in files[:removable]:
                if total <= self.max_cache_size * 0.8 and len(files) - removed <= max_files:
                    break
                if path.name in in_pool:
                    self._entries = [e for e in self._entries if e.path.name != path.name]
                self._unlink(path)
                self._index.pop(path.name, None)
                self._remember_shown(path.name)
                removed += 1
                total -= size
            if removed:
                logger.info(f"[RSS_CACHE] Evicted {removed} files, kept {len(files) - removed}")
            self._write_state()
        except Exception as e:
            logger.error(f"[RSS_CACHE] Cleanup failed: {e}")

    def _delete_long_retired(self) -> None:
        """A process that runs for days retires pictures every day. After one they are in nobody's queue any more."""
        before = time.time() - ROTATE_AGAIN_HOURS * 3600.0
        for name in [name for name in self._retired if self._shown.get(Path(name).stem, 0.0) < before]:
            self._unlink(self.cache_dir / name)
            self._retired.discard(name)
            self._index.pop(name, None)

    def clear_all(self) -> int:
        """Remove every cached image file (Cache Maintenance). Returns count removed."""
        removed = 0
        for f in list(self.cache_dir.iterdir()):
            if f.is_file():
                self._unlink(f)
                removed += 1
        self._entries = []
        self._index.clear()
        self._retired.clear()
        self._write_state()
        return removed

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @property
    def _state_file(self) -> Path:
        return self.state_dir / "pool.json"

    def _read_state(self) -> None:
        try:
            self._index, self._retired, self._rejected, self._shown = self._load_state_inputs()
        except OSError:
            logger.warning("[RSS_CACHE] Unreadable pool index replaced")
            self._index, self._retired, self._rejected, self._shown = {}, set(), {}, {}
        self._saved_inputs = self._state_inputs()

    def _load_state_inputs(self, *, for_commit: bool = False) -> tuple[dict, set, dict, dict] | None:
        try:
            payload = json.loads(self._state_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}, set(), {}, {}
        except ValueError:
            if for_commit:
                logger.warning("[RSS_CACHE] Rebuilding unreadable pool index from retained metadata")
                return None
            logger.warning("[RSS_CACHE] Unreadable pool index replaced")
            return {}, set(), {}, {}
        if not isinstance(payload, dict) or payload.get("version") != _STATE_VERSION:
            if for_commit:
                logger.warning("[RSS_CACHE] Rebuilding unsupported pool index from retained metadata")
                return None
            return {}, set(), {}, {}
        index = payload.get("entries")
        index = {str(k): v for k, v in index.items() if isinstance(v, dict)} if isinstance(index, dict) else {}
        retired = payload.get("retired")
        retired = {name for name in retired if isinstance(name, str) and "/" not in name
                   and "\\" not in name} if isinstance(retired, list) else set()
        rejected = payload.get("rejected")
        rejected = {str(k): list(v) for k, v in rejected.items()
                    if isinstance(v, list) and len(v) == 3} if isinstance(rejected, dict) else {}
        shown = payload.get("shown")
        shown = {str(k): float(v) for k, v in shown.items() if type(v) in {int, float}} if isinstance(shown, dict) else {}
        return index, retired, rejected, shown

    def _state_inputs(self) -> tuple[dict, set, dict, dict]:
        return deepcopy(self._index), set(self._retired), deepcopy(self._rejected), dict(self._shown)

    @contextmanager
    def _index_file_lock(self):
        """Workers wait a bounded disk-commit budget; GUI callers only try once."""
        self.state_dir.mkdir(parents=True, exist_ok=True)
        # Never unlink this stable sidecar: all product processes must lock the
        # same inode/file even while pool.json itself is atomically replaced.
        fd = os.open(self.state_dir / "pool.lock", os.O_CREAT | os.O_RDWR, 0o600)
        try:
            from core.utils.file_locks import LOCK_WAIT_SECONDS, flock_exclusive

            wait = 0.0 if threading.current_thread() is threading.main_thread() else LOCK_WAIT_SECONDS
            if os.name == "nt":
                import msvcrt

                deadline = time.monotonic() + wait
                while True:
                    try:
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(0.02)
            else:
                flock_exclusive(fd, wait=wait)
            yield
        finally:
            os.close(fd)

    @staticmethod
    def _merge_changes(baseline: dict, local: dict, latest: dict) -> dict:
        """Commit changed rows only; a concurrently changed disk row wins a conflict."""
        merged = dict(latest)
        absent = object()
        conflicts = 0
        for key in baseline.keys() | local.keys():
            before, after = baseline.get(key, absent), local.get(key, absent)
            if before == after:
                continue
            current = latest.get(key, absent)
            if current != before and current != after:
                conflicts += 1
                continue
            if after is absent:
                merged.pop(key, None)
            else:
                merged[key] = after
        if conflicts:
            logger.warning("[RSS_CACHE] Pool index commit kept %d newer conflicting rows", conflicts)
        return merged

    def _write_state(self) -> bool:
        temp = None
        created = False
        try:
            with self._index_file_lock():
                local = self._state_inputs()
                latest = self._load_state_inputs(for_commit=True)
                if latest is None:
                    # Corrupt cache files are recoverable, but an empty delta
                    # base would discard intact, unchanged in-memory rows.
                    latest = local
                index = self._merge_changes(self._saved_inputs[0], local[0], latest[0])
                back = set(self._came_back)
                retired = (latest[1] | (local[1] - self._saved_inputs[1])) - (self._saved_inputs[1] - local[1]) - back
                rejected = self._merge_changes(self._saved_inputs[2], local[2], latest[2])
                if len(rejected) > MAX_REJECTED_URLS:
                    keep = sorted(rejected, key=lambda key: rejected[key][2], reverse=True)[:MAX_REJECTED_URLS]
                    rejected = {key: rejected[key] for key in keep}
                shown = self._merge_changes(self._saved_inputs[3], local[3], latest[3])
                oldest = time.time() - SHOWN_URL_TTL_DAYS * 86400
                shown = {key: shown[key] for key in sorted(shown, key=shown.get, reverse=True)[:MAX_SHOWN_URLS]
                         if shown[key] >= oldest}
                payload = {"version": _STATE_VERSION, "entries": index,
                           "retired": sorted(retired), "rejected": rejected, "shown": shown}
                self.state_dir.mkdir(parents=True, exist_ok=True)
                # One exclusive unique create: no tempfile permission retry loop.
                temp = self.state_dir / f".pool.{uuid.uuid4().hex}.tmp"
                with temp.open("x", encoding="utf-8") as handle:
                    created = True
                    json.dump(payload, handle, separators=(",", ":"))
                os.replace(temp, self._state_file)
                created = False
                # Track our acknowledged inputs, not merged rows this instance
                # never loaded. Re-saving it must not replay a discarded conflict.
                self._saved_inputs = local
                self._came_back -= back
                return True
        except OSError as e:
            logger.warning(f"[RSS_CACHE] Pool index write failed: {e}")
            return False
        finally:
            if created and temp is not None:
                try:
                    temp.unlink()
                except OSError as exc:
                    logger.warning("[RSS_CACHE] Failed to remove incomplete pool index %s: %s", temp.name, exc)

    @staticmethod
    def _unlink(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    @staticmethod
    def _validate_image_header(path: Path) -> bool:
        """Quick validation via magic bytes."""
        try:
            with open(path, "rb") as f:
                header = f.read(16)
            return (
                header[:2] == b"\xff\xd8"
                or header[:8] == b"\x89PNG\r\n\x1a\n"
                or header[:4] == b"RIFF"
                or header[:6] in (b"GIF87a", b"GIF89a")
            )
        except OSError:
            return False
