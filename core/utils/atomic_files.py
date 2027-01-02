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

#: The same for a durable replacement, longer each time.
_REPLACE_WAITS_S = (0.010, 0.025, 0.050, 0.100)
_BUSY_ERRORS = {5, 32}                              # ACCESS_DENIED, SHARING_VIOLATION


def replace_durable(temp_path: Path, target_path: Path) -> None:
    """Put the temp file in the target's place at once, and return only when the move itself is on the disk. While
    Windows says that someone holds the target open without leave to delete (a virus scanner, an indexer, another
    reader) it is tried again, for 0.185 s in all: on a thread that may wait."""
    if os.name == "nt":
        for wait_s in (*_REPLACE_WAITS_S, None):
            try:
                _move_through(temp_path, target_path)
                return
            except OSError as exc:
                if wait_s is None or getattr(exc, "winerror", None) not in _BUSY_ERRORS:
                    raise
                time.sleep(wait_s)
    os.replace(temp_path, target_path)
    # POSIX flushes the folder's entry apart from the file. A folder that cannot be flushed is a failed write: the
    # caller takes the return for "it is on the disk".
    folder = os.open(str(target_path.parent), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


def _move_through(temp_path: Path, target_path: Path) -> None:
    import ctypes

    replace_existing, write_through = 0x1, 0x8
    move = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
    move.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
    move.restype = ctypes.c_int
    if not move(str(temp_path), str(target_path), replace_existing | write_through):
        raise ctypes.WinError(ctypes.get_last_error())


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
        if durable:
            replace_durable(Path(temp_name), path)
        else:
            os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def atomic_write_text(path: Path, text: str, *, encoding: str = "utf-8", durable: bool = False) -> None:
    """Write text to a sibling temp file, then atomically replace the target. ``durable``: see ``atomic_write_bytes``."""
    _atomic_write(path, text, encoding=encoding, durable=durable)


def atomic_write_bytes(path: Path, payload: bytes, *, durable: bool = False) -> None:
    """Atomically replace a file without changing backup bytes or line endings. ``durable`` is for what a user made and
    nothing can fetch again (a backup, a theme, pins, an export): bytes and move are on the disk when it returns
    (``replace_durable``). A cache needs neither."""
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
