"""Where the music's process is found, and the lock that makes it the only one.

The pipe's name holds the realm our apps of one user share (``core.running_apps.shared_realm``), a digest of their data folder:
a test's player on a folder of its own never meets the user's.

**The lock** is one byte far behind the end of ``music.lock`` in the library's standard folder, held for the process's life. The
system lets go of it when the process dies, however it dies. The file's text says who holds it, and everybody can read that.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from core.logging.logger import get_logger
from core.running_apps import shared_realm, socket_folder

logger = get_logger(__name__)
WINDOWS = sys.platform == "win32"
#: The byte that is locked. A lock on the text itself would keep others from reading it.
_LOCKED_AT = 1 << 30
#: The system's word for when a process began, and the clock, may differ by this.
_CLOCKS_S = 5.0


def pipe_name(realm: str | None = None) -> str:
    """What the server listens under and a window calls: a name on Windows, a file in the user's runtime folder on Linux."""
    name = f"SRPSS-music.{realm or shared_realm()}"
    return name if WINDOWS else str(socket_folder() / name)


def lock_files() -> tuple[Path, Path]:
    """The lock, and the one that counts where the first can neither be written nor is there."""
    from core.settings.storage_paths import get_library_dir

    stand_in = Path(tempfile.gettempdir()) if WINDOWS else socket_folder()
    return get_library_dir() / "music.lock", stand_in / f"SRPSS-music.{shared_realm()}.lock"


class MusicLock:
    """``take`` once; ``release`` at the end, or never: the system does it."""

    def __init__(self, files: tuple[Path, Path] | None = None) -> None:
        self._files = files or lock_files()
        self._file: int | None = None
        self._unsaid = False
        #: Why the library's folder could not be used, if it could not.
        self.fault: OSError | None = None
        #: What the one before had said, if it died: whoever ends as it should takes its text away.
        self.left: dict[str, Any] = {}

    def take(self, who: dict[str, Any]) -> bool:
        """Whether this process is the one now. Raises where neither file can be locked at all."""
        first, stand_in = self._files
        try:
            first.parent.mkdir(parents=True, exist_ok=True)
            return self._lock(first, who)
        except OSError as exc:
            self.fault = exc
            return self._lock(stand_in, who)

    def _lock(self, file: Path, who: dict[str, Any]) -> bool:
        flags = getattr(os, "O_BINARY", 0) | getattr(os, "O_NOINHERIT", 0)
        try:
            handle, writes = os.open(file, os.O_RDWR | os.O_CREAT | flags, 0o600), True
        except PermissionError:
            if not file.exists():
                raise
            handle, writes = os.open(file, os.O_RDONLY | flags), False       # one that cannot be written locks as well
        try:
            if not _locked(handle):
                os.close(handle)
                return False
        except OSError:
            os.close(handle)
            raise
        self._file, self._writes, self.left = handle, writes, _said(file)
        self._who = {**who, "since": time.time()}
        self._say_who()
        return True

    def note(self, **more: Any) -> None:
        """This too is said there from now on. The system keeps it if this process dies the next moment. It is only a note: where
        it cannot be written the music goes on."""
        self._who.update(more)
        try:
            self._say_who()
        except OSError as exc:
            if not self._unsaid:
                logger.warning("[MUSIC_LINK] the lock's text cannot be written: %s", exc)
            self._unsaid = True

    def _say_who(self) -> None:
        self._say(json.dumps(self._who).encode("ascii"))

    def _say(self, text: bytes) -> None:
        if self._writes:
            os.ftruncate(self._file, 0)
            os.lseek(self._file, 0, os.SEEK_SET)
            os.write(self._file, text)

    def release(self) -> None:
        handle = self._file
        if handle is None:
            return
        try:
            self._say(b"")
        except OSError as exc:
            logger.warning("[MUSIC_LINK] the lock's text cannot be taken away: %s", exc)
        self._file = None
        os.close(handle)                                      # and with it the lock


def _locked(handle: int) -> bool:
    """Whether the byte is ours now. False: another process has it."""
    if not WINDOWS:
        import fcntl

        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True
    import errno
    import msvcrt

    os.lseek(handle, _LOCKED_AT, os.SEEK_SET)
    try:
        msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EDEADLK):
            return False
        raise
    return True


def _said(file: Path) -> dict[str, Any]:
    try:
        said = json.loads(file.read_bytes() or b"{}")
    except (OSError, ValueError):
        return {}
    return said if isinstance(said, dict) else {}


def holder() -> dict[str, Any] | None:
    """Who holds the lock, by its text, if that process is there. One that died leaves its text, and its number may belong to
    another program by now: that one is younger than the text."""
    import psutil

    for file in lock_files():
        who = _said(file)
        if type(who.get("process")) is int and type(who.get("since")) is float:
            try:
                if psutil.Process(who["process"]).create_time() <= who["since"] + _CLOCKS_S:
                    return who
            except (psutil.Error, ValueError, OverflowError):
                continue
    return None


__all__ = ["MusicLock", "holder", "lock_files", "pipe_name"]
