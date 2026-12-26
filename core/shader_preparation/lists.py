"""The recipes the app has asked a driver for, and which of them the driver has ready: the one owner of both files.

- **A list of recipes** (``Entry``): the app's own ships beside the packs (``shipped``), the user's (``noted.json``) is
  written by the app that draws. One form; ``join`` makes one list of the two. An entry is its recipe's bytes under their
  key, the names of its shaders, who asked for it (``order.py``'s labels) and the longest a driver took for it.
- **What is ready** (``Ready``, one file for each program's file name, because a driver keeps what it compiled by that
  name): under a head, which is the driver, its card, Qt, the recipes' form and the program. Under another head nothing is
  ready, and the recipes stay.

Every file is written whole through a temporary one. Who changes one reads it, changes it and writes it back while holding
the folder's lock (``Store``), which the system drops with the process: the app and the preparer may both be at it, and
either may be killed. A damaged file is an empty one, and a damaged entry costs itself. A file that is there and cannot be
read, or that a newer app has written, is ``Unreadable`` and stays as it is: whoever wanted to change it writes nothing.
"""
from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Iterable, Mapping
from contextlib import suppress
from copy import deepcopy
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from core.logging.logger import get_logger
from core.shader_preparation.shader_index import ROOT, ShaderIndex
from core.utils.atomic_files import atomic_write_text, patiently
from core.utils.file_locks import system_lock

logger = get_logger(__name__)

FORM = 1
SHIPPED_PATH = ROOT / "rendering" / "quick" / "qml" / "shaders" / "shader_recipes.json"
#: Below this a compile is not told from a look-up in the driver's store.
JUDGED_MS = 100.0
#: A key that was being compiled this often when its process ended without a word is left out.
MOST_ENDS = 2
#: So many marks have to be wrong before the driver's whole store is called lost.
SEVERAL = 3
#: A recipe the driver refused in so many runs is left out.
MOST_FAILURES = 2
_LOCK_WAIT_S = 5.0


class Unreadable(OSError):
    """The file is there, and what it says is not known."""


# -------------------------------------------------------------------------------------------------- a list of recipes

@dataclass(frozen=True)
class Entry:
    key: bytes
    recipe: bytes
    shaders: tuple[str, ...]            # code names (``shader_index``)
    labels: tuple[str, ...] = ()
    ms: float = 0.0

    def with_(self, labels: Iterable[str], ms: float) -> Entry:
        return replace(self, labels=tuple(sorted({*self.labels, *labels})), ms=max(self.ms, float(ms)))

    def as_row(self) -> dict[str, Any]:
        return {"key": self.key.hex(), "ms": round(self.ms, 1), "labels": list(self.labels),
                "shaders": list(self.shaders), "recipe": base64.b64encode(self.recipe).decode("ascii")}

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Entry:
        recipe = base64.b64decode(row["recipe"], validate=True)
        key = bytes.fromhex(row["key"])
        if hashlib.blake2b(recipe, digest_size=32).digest() != key:
            raise ValueError("the recipe is not the one its key was made of")
        return cls(key, recipe, tuple(str(name) for name in row["shaders"]), tuple(str(label) for label in row["labels"]),
                   float(row["ms"]))


Entries = dict[bytes, Entry]


def join(*lists: Mapping[bytes, Entry]) -> Entries:
    """One list of several, in their order: a key's labels together, and its longest time."""
    joined: Entries = {}
    for entries in lists:
        for key, entry in entries.items():
            known = joined.get(key)
            joined[key] = entry if known is None else known.with_(entry.labels, entry.ms)
    return joined


def drawable(entries: Mapping[bytes, Entry], index: ShaderIndex) -> Entries:
    """Without those a shader of which this build does not have: an update replaced it."""
    return {key: entry for key, entry in entries.items() if index.holds(entry.shaders)}


def entries_text(entries: Mapping[bytes, Entry], **facts: Any) -> str:
    """One entry a line."""
    rows = ",\n".join(json.dumps(entry.as_row()) for entry in entries.values())
    head = json.dumps({"form": FORM, **facts})
    return f'{head[:-1]}, "entries": [\n{rows}\n]}}\n'


def _document(path: Path) -> dict[str, Any]:
    """The file's, or {}: it is not there, of an earlier form, or damaged. ``Unreadable`` where nobody can say."""
    try:
        document = json.loads(patiently(lambda: path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return {}
    except OSError as error:
        raise Unreadable(f"{path.name} cannot be read: {error}") from error
    except ValueError as error:
        logger.warning("[SHADERS] %s is damaged and starts anew: %s", path.name, error)
        return {}
    form = document.get("form") if isinstance(document, dict) else None
    if isinstance(form, int) and form > FORM:
        raise Unreadable(f"{path.name} is of form {form}, which a newer app wrote")
    return document if form == FORM else {}


def read_entries(path: Path) -> Entries:
    entries: Entries = {}
    rows = _document(path).get("entries")
    for row in rows if isinstance(rows, list) else ():
        try:
            entry = Entry.from_row(row)
        except (KeyError, TypeError, ValueError) as error:
            logger.warning("[SHADERS] An entry of %s is damaged and falls out: %s", path.name, error)
            continue
        entries[entry.key] = entry
    return entries


def read_facts(path: Path) -> dict[str, Any]:
    """What the list says of itself (``entries_text``'s ``facts``)."""
    return {name: value for name, value in _document(path).items() if name not in ("form", "entries")}


# ------------------------------------------------------------------------------------------------------- what is ready

@dataclass
class Ready:
    """What one program's driver has, under ``head``. Changed only through ``Store.change_ready``."""

    head: dict[str, Any]
    marks: dict[str, tuple[float, float]] = field(default_factory=dict)   # key (hex) -> (ms it took, when: epoch s)
    left_out: dict[str, str] = field(default_factory=dict)               # key -> why nobody tries it again here
    failed: dict[str, int] = field(default_factory=dict)                 # key -> in how many runs the driver refused it
    forgotten: int = 0                                                   # how often the driver had lost what was ready

    @property
    def off(self) -> bool:
        """This driver keeps nothing: it had lost what was ready, and again after everything was compiled once more."""
        return self.forgotten >= 2

    def under(self, head: Mapping[str, Any]) -> Ready:
        return self if self.head == dict(head) else Ready(dict(head))

    def settled(self, key: bytes) -> bool:
        """Nothing is to be done for it: it is ready, or never will be here."""
        name = key.hex()
        return name in self.marks or name in self.left_out

    def made(self, key: bytes, ms: float, now: float, listed: float = 0.0) -> None:
        """``ms`` is what it took. Under ``JUDGED_MS`` that was a look-up and says nothing of a compile: then it is what
        the list says."""
        self.marks[key.hex()] = (round(float(ms if ms >= JUDGED_MS else max(ms, listed)), 1), float(now))
        self.failed.pop(key.hex(), None)

    def refused(self, key: bytes, why: str) -> None:
        """The driver failed at it, in one more run."""
        name = key.hex()
        self.failed[name] = self.failed.get(name, 0) + 1
        if self.failed[name] >= MOST_FAILURES:
            del self.failed[name]
            self.leave_out(key, why)

    def only(self, keys: Iterable[bytes]) -> None:
        """Without what is on no list any more."""
        names = {key.hex() for key in keys}
        for held in (self.marks, self.left_out, self.failed):
            for name in held.keys() - names:
                del held[name]

    def leave_out(self, key: bytes, why: str) -> None:
        self.left_out[key.hex()] = str(why)

    def judge(self, took: Mapping[bytes, float], started: float) -> list[str]:
        """What a program that began at ``started`` really waited for each key, against what was ready then. A program
        reads the driver's store when it begins, so a mark made later says nothing about it. What was fast in itself is
        never wrong; a wrong mark goes. Where ``SEVERAL`` were wrong, and they are most of all that were judged, the store
        is gone: every mark goes, and ``forgotten`` counts it. The wrong ones."""
        wrong: set[bytes] = set()
        judged: set[bytes] = set()
        for key, ms in took.items():
            mark = self.marks.get(key.hex())
            if mark is None or mark[0] < JUDGED_MS or mark[1] >= started:
                continue
            judged.add(key)
            if ms >= JUDGED_MS and ms > mark[0] / 2:
                wrong.add(key)
        for key in wrong:
            del self.marks[key.hex()]
        if len(wrong) >= SEVERAL and 2 * len(wrong) > len(judged):
            self.marks.clear()
            self.forgotten += 1
        elif judged and not wrong:
            self.forgotten = 0                      # it has kept what was made again
        return sorted(key.hex() for key in wrong)

    def text(self) -> str:
        return json.dumps({"form": FORM, "head": self.head, "forgotten": self.forgotten,
                           "failed": self.failed, "left_out": self.left_out, "ready": self.marks}, indent=0) + "\n"

    @classmethod
    def from_document(cls, document: Mapping[str, Any]) -> Ready:
        """Damaged in any part: nothing is ready."""
        try:
            return cls(dict(document["head"]),
                       {_key(name): (float(ms), float(when)) for name, (ms, when) in document["ready"].items()},
                       {_key(name): str(why) for name, why in document["left_out"].items()},
                       {_key(name): int(times) for name, times in document["failed"].items()}, int(document["forgotten"]))
        except (AttributeError, KeyError, TypeError, ValueError):
            return cls({})


def _card(head: Mapping[str, Any]) -> dict[str, Any]:
    return {name: head.get(name) for name in ("vendor_id", "device_id", "device_name")}


def _key(name: str) -> str:
    if len(bytes.fromhex(name)) != 32:
        raise ValueError(name)
    return name


# ----------------------------------------------------------------------------------------------------------- the files

class Store:
    """The user's files in ``folder``, for the program of the file name ``program``."""

    def __init__(self, folder: Path, program: str) -> None:
        self.folder = Path(folder)
        self.program = str(program)
        self.noted_path = self.folder / "noted.json"
        self.ready_path = self.folder / f"ready-{self.program}.json"
        self.begun_path = self.folder / f"begun-{self.program}.json"

    def head(self, device: Mapping[str, Any]) -> dict[str, Any]:
        """Where what is ready holds: ``device`` is the core's word (``Pipelines.head``)."""
        return {**device, "program": self.program}

    def noted(self) -> Entries:
        return read_entries(self.noted_path)

    def ready(self, head: Mapping[str, Any]) -> Ready:
        return Ready.from_document(_document(self.ready_path)).under(head)

    def note(self, entries: Mapping[bytes, Entry], keep: Callable[[Entries], Entries], head: Mapping[str, Any]) -> bool:
        """``entries`` joined to the user's list, which ``keep`` then clears of what has no use, and the card this program
        draws on (``head``'s). Whether it changed."""
        with self._locked():
            held, cards = self.noted(), self._cards()
            joined, card = keep(join(held, entries)), _card(head)
            if joined == held and cards.get(self.program) == card:
                return False
            text = entries_text(joined, cards={**cards, self.program: card})
            patiently(lambda: atomic_write_text(self.noted_path, text))
            return True

    def draws_elsewhere(self, head: Mapping[str, Any]) -> str:
        """The card this program was last seen to draw on, if it is another than ``head``'s: what is compiled here is of no
        use to it then. "" where it is this one, or nobody knows yet."""
        card = self._cards().get(self.program)
        return "" if card is None or card == _card(head) else str(card.get("device_name", "another"))

    def _cards(self) -> dict[str, dict[str, Any]]:
        cards = _document(self.noted_path).get("cards")
        return {str(name): card for name, card in cards.items() if isinstance(card, dict)} if isinstance(cards, dict) else {}

    def change_ready(self, head: Mapping[str, Any], change: Callable[[Ready], Any]) -> Ready:
        """``change`` made to what the file says now, and written. The result."""
        with self._locked():
            ready = self.ready(head)
            before = deepcopy(ready)
            change(ready)
            if ready != before or not self.ready_path.exists():
                text = ready.text()
                patiently(lambda: atomic_write_text(self.ready_path, text))
            return ready

    def begin(self, head: Mapping[str, Any], keys: Iterable[bytes], after: Iterable[bytes] = ()) -> list[bytes]:
        """Written before ``keys`` are compiled, since the driver may take the process with it; ``after`` are those before
        them, which came back. Which of them may be: one whose compile has ended the process ``MOST_ENDS`` times nobody
        tries again. A small file of its own, so a list of short ones does not write the large one again and again."""
        with self._locked():
            begun = self._begun(head)
            for key in after:
                begun.pop(key.hex(), None)
            admitted = [key for key in keys if begun.get(key.hex(), 0) < MOST_ENDS]
            for key in admitted:
                begun[key.hex()] = begun.get(key.hex(), 0) + 1
            self._write_begun(head, begun)
            return admitted

    def over(self, head: Mapping[str, Any], keys: Iterable[bytes]) -> None:
        """Their compiles came back, or were ended on purpose: that says nothing against them."""
        with self._locked():
            begun = self._begun(head)
            if [key for key in keys if begun.pop(key.hex(), None) is not None]:
                self._write_begun(head, begun)

    def suspected(self, head: Mapping[str, Any]) -> set[bytes]:
        """What was being compiled when a process ended without a word: one of them may have ended it."""
        return {bytes.fromhex(name) for name in self._begun(head)}

    def _begun(self, head: Mapping[str, Any]) -> dict[str, int]:
        document = _document(self.begun_path)
        try:
            if document["head"] == dict(head):
                return {_key(name): int(times) for name, times in document["begun"].items()}
        except (AttributeError, KeyError, TypeError, ValueError):
            pass
        return {}

    def _write_begun(self, head: Mapping[str, Any], begun: Mapping[str, int]) -> None:
        text = json.dumps({"form": FORM, "head": dict(head), "begun": dict(begun)}) + "\n"
        patiently(lambda: atomic_write_text(self.begun_path, text))

    def clear_left_behind(self) -> None:
        """What a write left that was killed half-way. Whoever holds the lock is not writing."""
        with self._locked():
            for path in self.folder.glob(".*.json.*.tmp"):
                with suppress(OSError):
                    path.unlink()

    def _locked(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        return system_lock(self.folder / "lock", wait=_LOCK_WAIT_S)


def shipped() -> Entries:
    """The app's own list, made by ``tools/shader_recipes.py`` before a release."""
    return read_entries(SHIPPED_PATH)
