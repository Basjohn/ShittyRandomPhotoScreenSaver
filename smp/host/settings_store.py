"""The one owner of the player's settings: what somebody has changed, and only that, in ``player.json``.

It lives on the thread that decides and is asked there. What a value may be says the table (``smp/settings/table.py``); what it
does is not its business. Every change is a set of steps that are admitted, take hold together and make one revision.

**A key that nobody has changed is not in the file,** and ``NOTHING`` is the word for that: a step to it takes the key out, and
what stood before a change can be it too. So an undone first change leaves nothing behind, and a better default reaches
everyone who never touched the key.

**What belongs to a device** stands in a row of its own, known by the system's name for the device. A row is a record with that
name in it and never an entry under it: such a name may hold anything.

**What this version does not know stays:** a key, a value that a newer version has, a field of a row, something beside them.
It is written back with every change and counts as not there where a value is asked for. Nobody can set such a value, but one
that stood in the file can be put back.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.logging.logger import get_logger
from core.settings.stored_values import freeze, same_stored_value
from smp.host.kept import NEWER, STUCK, UNREAD, KeptFile
from smp.settings.table import TABLE, Table

logger = get_logger(__name__)

FILE, FORM = "player.json", 1
#: So many devices are remembered, those whose row was changed last. The audio core takes no more.
DEVICES_MOST = 64
UNSAVED = "The player's settings cannot be saved just now: the disk is full, or their folder cannot be written to. They hold until the player ends."
_STAYS = {NEWER: "The player's settings were saved by a newer version. They were left as they are: the defaults hold, and no change is saved.",
          UNREAD: "The player's settings could not be read just now. They were left as they are: the defaults hold, and no change is saved.",
          STUCK: "The player's settings cannot be read. They were left as they are: the defaults hold, and no change is saved."}


class _Word:
    def __init__(self, name: str) -> None:
        self._name = name

    def __repr__(self) -> str:
        return self._name


#: Nobody has said anything. As a value of a step: take the key out. Never ``None``, which a value may be.
NOTHING: Any = _Word("NOTHING")
#: Of a step: whatever stands there now.
ANYTHING: Any = _Word("ANYTHING")


@dataclass(frozen=True)
class Step:
    """``key`` is to have ``value``. ``device``: for that one alone, and ``name`` is what people call it; '' is the general
    value. ``only_if``: only while this stands in the file, which may be ``NOTHING`` too."""

    key: str
    value: Any
    device: str = ""
    only_if: Any = ANYTHING
    name: str = ""


@dataclass(frozen=True)
class Done:
    """What a step did: what stood in the file before, and what stands there now, which may look otherwise than what was
    sent (4 on a slider is 4.0)."""

    key: str
    device: str
    before: Any
    now: Any


@dataclass(frozen=True)
class Answer:
    """``left``: the steps that were not taken, each with the reason. ``gone``: the devices whose row made room."""

    revision: int
    done: tuple[Done, ...] = ()
    left: tuple[tuple[Step, str], ...] = ()
    gone: tuple[str, ...] = ()


class SettingsStore:
    """``submit`` gives a call to the thread that writes. ``told(sentence)`` hears there why changes are not saved any more,
    and '' when they are again."""

    def __init__(self, file: KeptFile, submit: Callable[[Callable[[], None]], object], told: Callable[[str], None],
                 table: Table = TABLE) -> None:
        self._file, self._submit, self._told, self._table = file, submit, told, table
        #: It rises with every change. It is this process's own count and stands in no file.
        self.revision = 0
        #: The device in use. Its row never makes room for another one's.
        self.in_use = ""
        #: Why changes are not saved, or ''.
        self.fault = ""
        self._unsaved = False                               # changed, and not given to the writing thread yet
        self._record: dict[str, Any] = {"form": FORM}
        self._values: Mapping[str, Any] = {}
        self._rows: tuple[Any, ...] = ()
        self._replaced: dict[tuple[str, str], Any] = {}     # values of the file that are none of this version's: Undo's way back
        self._load()

    def _load(self) -> None:
        record = self._file.read()
        if record is not None:
            values, rows = record.get("values", {}), record.get("devices", [])
            if isinstance(values, dict) and isinstance(rows, list):
                self._record, self._values, self._rows = record, freeze(values), tuple(freeze(rows))
            else:
                self._file.put_aside("its values or its devices are none")
        self.fault = _STAYS.get(self._file.stays, "")

    @property
    def aside(self) -> Path | None:
        """Where the file lies that could not be read, for whoever wants to look: the defaults hold since."""
        return self._file.aside

    # what stands ------------------------------------------------------------------------------------------------------------
    def stored(self, key: str, device: str = "") -> Any:
        """What stands in the file, as it was written, or ``NOTHING``."""
        if device:
            at = self._at(self._rows, device)
            return NOTHING if at is None else self._rows[at]["values"].get(key, NOTHING)
        return self._values.get(key, NOTHING)

    def value(self, key: str, device: str = "") -> Any:
        """What counts: the device's own, where there is none the general one, and where nobody has said anything the default. A
        stored value that is none of this version's is replaced or brought within its limits here, and stays in the file."""
        stored = self.stored(key, device) if device and key in self._table.of_device else NOTHING
        if stored is NOTHING and key not in self._table.of_device_alone:
            stored = self.stored(key)
        return self._table.defaults[key] if stored is NOTHING else self._table.admit(key, stored)

    def devices(self) -> tuple[tuple[str, str], ...]:
        """Every device somebody has said something of, and what people call it, the one that was changed last behind all."""
        return tuple((row["device"], name if isinstance(name := row.get("name"), str) else "")
                     for at, row in enumerate(self._rows) if _is_row(row) and self._at(self._rows, row["device"]) == at)

    @staticmethod
    def _at(rows: tuple[Any, ...] | list[Any], device: str) -> int | None:
        return next((at for at in reversed(range(len(rows))) if _is_row(rows[at]) and rows[at]["device"] == device), None)

    # a change ---------------------------------------------------------------------------------------------------------------
    def set(self, steps: Iterable[Step], *, every: bool = True) -> Answer:
        """All steps together are one change. ``every``: one that cannot be taken refuses them all, else it is left and the
        others hold."""
        values, rows = dict(self._values), list(self._rows)
        done: list[Done] = []
        left: list[tuple[Step, str]] = []
        for step in steps:
            if reason := self._refusal(step):
                left.append((step, reason))
                continue
            at = self._at(rows, step.device) if step.device else None
            inside = values if not step.device else {} if at is None else rows[at]["values"]
            before = inside.get(step.key, NOTHING)
            if step.only_if is not ANYTHING and not _same(before, step.only_if):
                left.append((step, "It was changed by another hand since."))
                continue
            if step.value is NOTHING or self._stood_there(step):
                now = step.value
            else:
                now = self._table.admit(step.key, step.value)
            done.append(Done(step.key, step.device, before, now))
            if _same(before, now):
                continue
            after = {name: value for name, value in inside.items() if name != step.key}
            if now is not NOTHING:
                after[step.key] = now
            if not step.device:
                values = after
            else:
                self._put(rows, at, step, freeze(after))
        if every and left:
            return Answer(self.revision, left=tuple(left))
        gone = self._make_room(rows, len(self._rows))
        changed = {one.key for one in done if not _same(one.before, one.now)}
        if changed:
            self.revision += 1
            self._replaced.update({(one.key, one.device): one.before for one in done
                                   if one.before is not NOTHING and self._table.refusal(one.key, one.before)})
            self._values, self._rows = values, tuple(rows)
            self._record = {**self._record, "values": self._values, "devices": list(self._rows)}
            self._unsaved = True
            if not changed <= self._table.rests:
                self.save()
        return Answer(self.revision, tuple(done), tuple(left), gone)

    def _refusal(self, step: Step) -> str:
        if step.key not in self._table.controls:
            return f"There is no setting {step.key}."
        if step.device and step.key not in self._table.of_device:
            return f"{step.key} is one for all devices."
        if not step.device and step.key in self._table.of_device_alone:
            return f"{step.key} is said of one device and never of all."
        return "" if step.value is NOTHING or self._stood_there(step) else self._table.refusal(step.key, step.value)

    def _stood_there(self, step: Step) -> bool:
        return _same(self._replaced.get((step.key, step.device), NOTHING), step.value)

    @staticmethod
    def _put(rows: list[Any], at: int | None, step: Step, values: Mapping[str, Any]) -> None:
        """The row with these values, behind all others. One that says nothing any more is none."""
        row = {"device": step.device, "name": ""} if at is None else dict(rows.pop(at))
        row["values"] = values
        row["name"] = step.name or row.get("name", "")
        if values or set(row) - {"device", "name", "values"}:
            rows.append(freeze(row))

    def _make_room(self, rows: list[Any], before: int) -> tuple[str, ...]:
        """Only for a new row: a file with more of them is a newer version's."""
        known = [row["device"] for row in rows if _is_row(row)]
        most = max(min(len(known) - DEVICES_MOST, len(rows) - before), 0)
        gone = [device for device in known[:-1] if device != self.in_use][:most]
        for device in gone:
            del rows[next(at for at, row in enumerate(rows) if _is_row(row) and row["device"] == device)]
        return tuple(gone)

    # the file ---------------------------------------------------------------------------------------------------------------
    @property
    def unsaved(self) -> bool:
        """Something has changed that waits until the hand rests (``Table.rests``): somebody has to call ``save``."""
        return self._unsaved

    def save(self) -> None:
        """What was changed last goes to the disk, once, however often it was changed since the last time. Also what could not
        be written before. Nothing at all when nothing is owed."""
        if self._unsaved:
            self._file.owe(self._record)
            self._unsaved = False
        if self._file.owes and not self._file.stays:
            self._submit(self._write)

    def _write(self) -> None:
        fault = "" if self._file.write() else UNSAVED
        if fault != self.fault:
            self.fault = fault
            self._told(fault)


def _is_row(row: Any) -> bool:
    """A row this version can use. Any other one stays in the file."""
    return isinstance(row, Mapping) and isinstance(row.get("device"), str) and isinstance(row.get("values"), Mapping)


def _same(one: Any, other: Any) -> bool:
    return one is other if NOTHING in (one, other) else same_stored_value(one, other)


def player_file(folder: Path) -> KeptFile:
    """The file in this folder (``storage_paths.resolve_settings_dir``)."""
    return KeptFile(folder / FILE, form=FORM)


__all__ = ["ANYTHING", "Answer", "DEVICES_MOST", "Done", "NOTHING", "SettingsStore", "Step", "UNSAVED", "player_file"]
