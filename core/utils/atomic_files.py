"""Atomic file replacement for data shared by concurrently running builds.

The normal saver and Dashboard share one data root (``core.settings.storage_paths``),
and per-path locks are in-process only. A reader in either process must see
the old file or the new one, never a partial write.
"""
from __future__ import annotations

from collections.abc import Callable
import os
import tempfile
import time
from pathlib import Path
from typing import Any

#: A virus scanner or a sync client holds a new file for a moment; this long is waited for it.
BUSY_TRIES, BUSY_WAIT_S = 5, 0.02


def _atomic_write(path: Path, payload: str | bytes, *, encoding: str = "utf-8", durable: bool = False) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        options = {"encoding": encoding} if isinstance(payload, str) else {}
        with os.fdopen(fd, "w" if isinstance(payload, str) else "wb", **options) as handle:
            handle.write(payload)
            if durable:
                handle.flush()
                os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def atomic_write_text(path: Path, text: str, *, encoding: str = "utf-8") -> None:
    """Write text to a sibling temp file, then atomically replace the target."""
    _atomic_write(path, text, encoding=encoding)


def atomic_write_bytes(path: Path, payload: bytes, *, durable: bool = False) -> None:
    """Atomically replace a file without changing backup bytes or line endings. ``durable`` flushes the bytes to the
    disk before the replace, for a file something else will rely on (a backup, a user's own theme)."""
    _atomic_write(path, payload, durable=durable)


def patiently(act: Callable):
    """``act()``, tried again for a moment while the system says "Permission denied"."""
    for _attempt in range(BUSY_TRIES - 1):
        try:
            return act()
        except PermissionError:
            time.sleep(BUSY_WAIT_S)
    return act()


def write_and_check(path: Path, write: Callable[[], Any], is_there: Callable[[], bool]) -> None:
    """Write and read back. A second process may be writing the same bytes to the same name; Windows then refuses one
    of the two, and that one's work is done as well."""
    try:
        write()
    except OSError:
        if not path.is_file() or not is_there():
            raise
    else:
        if not is_there():
            raise OSError(f"{path} does not hold what was written to it")
