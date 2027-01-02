"""What is kept of the music over its end: ``queue.json`` and ``place.json`` in the library's standard folder, never a setting.

They are written whole and replaced, one after the other on a thread of their own, so that a slow disk holds up no command.
The queue is flushed to the disk: it can be long work of the listener's. What a killed write left behind goes at the start.
Each says the number of its form. A newer form than this version knows stays as it is, and so does nothing that could not be
read: that file is put aside. Beside a queue that stays as it is its place stays too, for it belongs to that one.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from core.logging.logger import get_logger
from core.utils.atomic_files import atomic_write_bytes, patiently

logger = get_logger(__name__)

FORM = 1
QUEUE, PLACE = "queue.json", "place.json"
#: The end waits no longer for a disk.
LAST_WRITE_S = 3.0
NO_FOLDER = "Queue and place cannot be saved just now: the disk is full, or their folder cannot be written to. It is tried again."


class Kept:
    """``told(sentence)`` hears, on the writing thread, why nothing can be kept any more, and '' when it can again.
    ``works``: whether the folder could be written to a moment ago."""

    def __init__(self, folder: Path, told: Callable[[str], None], *, works: bool = True) -> None:
        self._folder, self._told = folder, told
        self._writer = ThreadPoolExecutor(1, "music writes")
        self._unwritable: set[str] = set()                  # of a newer version: never touched
        self._written: dict[str, bytes] = {}
        self._owed: dict[str, Any] | None = None            # the newest queue that is not on the disk
        #: Why queue and place will not be there at the next start, or ''.
        self.fault = "" if works else NO_FOLDER

    @property
    def owes(self) -> bool:
        """Something could not be written that can be one day."""
        return self.fault == NO_FOLDER

    def read(self) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """The queue and the place as they were written. ``fault`` says what the listener has to know about them."""
        for name in (QUEUE, PLACE):
            for left in self._folder.glob(f".{name}.*.tmp"):
                try:
                    left.unlink()
                except OSError:
                    logger.warning("[MUSIC] %s, left by a write that was cut off, cannot be removed", left.name)
        queue, said = self._read(QUEUE)
        if said:
            self._unwritable.add(PLACE)
            self.fault = said
            return None, None
        return queue, self._read(PLACE)[0]

    def _read(self, name: str) -> tuple[dict[str, Any] | None, str]:
        """What is in it, or why it cannot be used and must not be touched."""
        file = self._folder / name
        try:
            data = patiently(file.read_bytes)
        except (FileNotFoundError, NotADirectoryError):
            return None, ""
        except OSError as exc:
            self._unwritable.add(name)
            logger.warning("[MUSIC] %s cannot be read and stays as it is: %s", name, exc)
            return None, "The queue could not be read just now. It was left as it is, and this one will not be kept."
        try:
            record = json.loads(data)
            form = record["form"]
            if type(form) is not int:
                raise ValueError("no form")
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            self.put_aside(name, exc)
            return None, ""
        if form > FORM:
            self._unwritable.add(name)
            logger.warning("[MUSIC] %s has the form %d and this version knows %d: it stays as it is", name, form, FORM)
            return None, "The queue was saved by a newer version. It was left as it is, and this one will not be kept."
        return record, ""

    def put_aside(self, name: str, why: object) -> None:
        aside = self._folder / f"{name}.unreadable-{time.strftime('%Y%m%d-%H%M%S')}"
        try:
            patiently(lambda: (self._folder / name).replace(aside))
            logger.warning("[MUSIC] %s cannot be used and lies now in %s: %s", name, aside.name, why)
        except OSError as exc:
            self._unwritable.add(name)
            logger.warning("[MUSIC] %s can neither be used nor put aside: %s; %s", name, why, exc)
            if name == QUEUE:
                self.fault = "The queue cannot be read. It was left as it is, and this one will not be kept."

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
        if QUEUE in self._unwritable:                         # said at the start, and true until the end
            return False
        fault = ""
        self._owed = queue or self._owed
        for name, record in ((QUEUE, self._owed), (PLACE, place)):
            if record is None or name in self._unwritable:
                continue
            data = json.dumps({"form": FORM, **record}, separators=(",", ":")).encode("ascii")
            try:
                if self._written.get(name) != data:
                    patiently(lambda: atomic_write_bytes(self._folder / name, data, durable=name == QUEUE))
                    self._written[name] = data
            except OSError as exc:
                fault = NO_FOLDER
                logger.warning("[MUSIC] %s could not be written: %s", name, exc)
                break                                         # the old queue and its old place still fit each other
            if name == QUEUE:
                self._owed = None
        if fault != self.fault:
            self.fault = fault
            self._told(fault)
        return not fault
