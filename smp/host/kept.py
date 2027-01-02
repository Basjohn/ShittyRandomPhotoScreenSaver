"""What is kept of the music over its end, each in a file that is written whole and replaced (``KeptFile``): ``queue.json`` and
``place.json`` in the library's standard folder (``Kept``), and the player's settings (``settings_store.py``).

Files are written one after the other on a thread of their own, so that a slow disk holds up no command. What a killed write
left behind goes at the start. Each says the number of its form. A newer form than this version knows stays as it is, and so
does nothing that could not be read: that file is put aside.
"""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from core.logging.logger import get_logger
from core.utils.atomic_files import atomic_write_bytes, patiently

logger = get_logger(__name__)

FORM = 1
QUEUE, PLACE = "queue.json", "place.json"
#: Why a file stays as it is and is never written: a newer version's, one that gives no answer just now, or one of no use that
#: cannot even be put aside.
NEWER, UNREAD, STUCK = "newer", "unread", "stuck"
#: The end waits no longer for a disk.
LAST_WRITE_S = 3.0
NO_FOLDER = "Queue and place cannot be saved just now: the disk is full, or their folder cannot be written to. It is tried again."
_STAYS = {NEWER: "The queue was saved by a newer version. It was left as it is, and this one will not be kept.",
          UNREAD: "The queue could not be read just now. It was left as it is, and this one will not be kept.",
          STUCK: "The queue cannot be read. It was left as it is, and this one will not be kept."}


class KeptFile:
    """One of them: a record, and in it the number of its ``form``. ``durable``: it is flushed to the disk, because nobody can
    make it again. ``older``: what brings a record of that form one further; then the file as it was stays beside the new one
    under the number of its form. What is in a record is its owner's to say: this changes nothing of it."""

    def __init__(self, path: Path, *, form: int = FORM, durable: bool = True,
                 older: Mapping[int, Callable[[dict[str, Any]], dict[str, Any]]] | None = None) -> None:
        self.path = path
        #: NEWER, UNREAD, STUCK, or ''.
        self.stays = ""
        #: Where a file lies now that could not be used.
        self.aside: Path | None = None
        self._form, self._durable, self._older = form, durable, older or {}
        self._before: tuple[Path, bytes] | None = None      # the file in its older form, until that lies beside the new one
        self._written: bytes | None = None
        self._lock = threading.Lock()
        self._owed: dict[str, Any] | None = None            # the newest record that is not on the disk

    def clear_away(self) -> None:
        """What a write left that was cut off."""
        for left in self.path.parent.glob(f".{self.path.name}.*.tmp"):
            try:
                left.unlink()
            except OSError:
                logger.warning("[MUSIC] %s, left by a write that was cut off, cannot be removed", left.name)

    def read(self) -> dict[str, Any] | None:
        """What is in it. None: nothing, or nothing of use, and ``stays`` and ``aside`` say what became of it."""
        self.clear_away()
        name = self.path.name
        try:
            data = patiently(self.path.read_bytes)
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError as exc:
            self.stays = UNREAD
            logger.warning("[MUSIC] %s cannot be read and stays as it is: %s", name, exc)
            return None
        try:
            record = json.loads(data)
            form = record["form"]
            if type(form) is not int:
                raise ValueError("no form")
            if form < self._form:
                before = self.path.with_name(f"{self.path.stem}.form-{form}{self.path.suffix}"), data
                while form < self._form:
                    record = self._older[form](record)
                    form += 1
                record, self._before = {**record, "form": form}, before
                logger.info("[MUSIC] %s is brought up to the form %d", name, form)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
            self.put_aside(exc)
            return None
        if form > self._form:
            self.stays = NEWER
            logger.warning("[MUSIC] %s has the form %d and this version knows %d: it stays as it is", name, form, self._form)
            return None
        return record

    def put_aside(self, why: object) -> None:
        """It cannot be used, and is never written over."""
        wanted = f"{self.path.name}.unreadable-{time.strftime('%Y%m%d-%H%M%S')}"
        aside, number = self.path.with_name(wanted), 1
        while aside.exists():                                # two in one second
            number += 1
            aside = self.path.with_name(f"{wanted}-{number}")
        try:
            patiently(lambda: self.path.replace(aside))
        except OSError as exc:
            self.stays = STUCK
            logger.warning("[MUSIC] %s can neither be used nor put aside: %s; %s", self.path.name, why, exc)
        else:
            self.aside = aside
            logger.warning("[MUSIC] %s cannot be used and lies now in %s: %s", self.path.name, aside.name, why)

    def owe(self, record: dict[str, Any]) -> None:
        """This is to be written, in place of what waits. Nobody may change it any more."""
        with self._lock:
            self._owed = record

    @property
    def owes(self) -> bool:
        return self._owed is not None

    def write(self) -> bool:
        """On the writing thread. Whether all there is to write is on the disk; if not it is still owed."""
        if self.stays:
            return False
        with self._lock:
            record, self._owed = self._owed, None
        if record is None:
            return True
        data = json.dumps({"form": self._form, **record}, separators=(",", ":")).encode("ascii")
        try:
            if data != self._written:
                if self._before is not None:
                    patiently(lambda: atomic_write_bytes(*self._before, durable=True))
                    self._before = None
                patiently(lambda: atomic_write_bytes(self.path, data, durable=self._durable))
                self._written = data
        except OSError as exc:
            logger.warning("[MUSIC] %s could not be written: %s", self.path.name, exc)
            with self._lock:
                if self._owed is None:
                    self._owed = record
            return False
        return True


class Kept:
    """Queue and place, never a setting. The queue is flushed to the disk: it can be long work of the listener's. Beside a
    queue that stays as it is its place stays too, for it belongs to that one. ``told(sentence)`` hears, on the writing thread,
    why nothing can be kept any more, and '' when it can again. ``works``: whether the folder could be written to a moment
    ago."""

    def __init__(self, folder: Path, told: Callable[[str], None], *, works: bool = True) -> None:
        self._told = told
        self._writer = ThreadPoolExecutor(1, "music writes")
        self._queue, self._place = KeptFile(folder / QUEUE), KeptFile(folder / PLACE, durable=False)
        #: Why queue and place will not be there at the next start, or ''.
        self.fault = "" if works else NO_FOLDER

    @property
    def owes(self) -> bool:
        """Something could not be written that can be one day."""
        return self.fault == NO_FOLDER

    def read(self) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """The queue and the place as they were written. ``fault`` says what the listener has to know about them."""
        queue = self._queue.read()
        self.fault = _STAYS.get(self._queue.stays, self.fault)
        if self._queue.stays in (NEWER, UNREAD):
            self._place.clear_away()
            self._place.stays = self._queue.stays
            return None, None
        return queue, self._place.read()

    def put_aside(self, name: str, why: object) -> None:
        file = self._queue if name == QUEUE else self._place
        file.put_aside(why)
        if file is self._queue:
            self.fault = _STAYS.get(file.stays, self.fault)

    def write(self, queue: dict[str, Any] | None, place: dict[str, Any]) -> Future:
        """The queue first, if it has changed or could not be written before: a place without its queue is of no use, a queue
        without its place is."""
        return self._writer.submit(self._write, queue, place)

    def close(self, queue: dict[str, Any] | None, place: dict[str, Any]) -> bool:
        """The last write. Whether it is on the disk."""
        last = self.write(queue, place)
        self._writer.shutdown(wait=False)
        try:
            return last.result(LAST_WRITE_S)
        except TimeoutError:
            logger.warning("[MUSIC] the disk has not taken queue and place within %.0f s", LAST_WRITE_S)
            return False

    def wait(self) -> None:
        """Until the last write is over, however long a disk takes. Only then may another process write here."""
        self._writer.shutdown(wait=True)

    def _write(self, queue: dict[str, Any] | None, place: dict[str, Any]) -> bool:
        if self._queue.stays:                                 # said at the start, and true until the end
            return False
        if queue:
            self._queue.owe(queue)
        good = self._queue.write()
        if good and not self._place.stays:                    # else the old queue and its old place still fit each other
            self._place.owe(place)
            good = self._place.write()
        fault = "" if good else NO_FOLDER
        if fault != self.fault:
            self.fault = fault
            self._told(fault)
        return good
