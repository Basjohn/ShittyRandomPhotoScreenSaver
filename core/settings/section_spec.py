"""The general half of a settings table: one stored section declared once, with the rows of its page.

A ``Section`` says which keys it stores, each with one control (``core/settings/controls.py``), and how its page sets them
out. Whoever keeps the values *gives* it what is stored and the defaults; it looks nothing up, so that it can stand in
any process. The widgets' sections and what only a card has are in ``core/settings/widget_settings.py``. Free of Qt.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from importlib import import_module
from typing import Any, Union

from core.settings.controls import (
    Choice, Colour, EnabledWhen, FontFamily, Range, Slider, Text, Toggle, When, name_of, names_beside,
)


@dataclass(frozen=True)
class Kept:
    """A name whose list is not the spec's to say (the players differ by system, a timezone can be one the system found):
    an unknown one is kept as it is stored and never becomes the default. ``admitted_by``: ``module:function`` of
    ``(value, default=...)``, where the name has other spellings. ``offered_by``: ``module:function`` that gives the list,
    ``(words, name)`` each; without it the page's owner makes the row (``Own``)."""

    key: str
    label: str
    admitted_by: str = ""
    offered_by: str = ""
    tooltip: str = ""

    def admit(self, value: object, default: object) -> str:
        if not self.admitted_by:
            return (value.strip() if isinstance(value, str) else "") or str(default)
        module, _, name = self.admitted_by.partition(":")
        return getattr(import_module(module), name)(value, default=str(default))


@dataclass(frozen=True)
class Several:
    """Any number of ``choices``, always in their order; a name that is none of them is ignored. None at all is a choice
    too. ``names``: what each is called on the page."""

    key: str
    choices: tuple[str, ...]
    names: tuple[str, ...] = ()
    label: str = ""
    tooltip: str = ""

    def admit(self, value: object, default: object) -> list[str]:
        said = {str(one).strip() for one in (value if isinstance(value, (list, tuple)) else default)}
        return [choice for choice in self.choices if choice in said]


#: Whoever owns a section may have kinds of its own beside these: a ``key`` and an ``admit`` make one.
Control = Union[Slider, Toggle, Choice, Colour, Range, FontFamily, Text, Kept, Several]


class Arranged:
    """What stands on a page and is no control itself."""

    @property
    def within(self) -> tuple:
        """The rows and controls it puts there, in their order."""
        return ()

    @property
    def called(self) -> Iterable[str]:
        """What a closed heading around it names of it."""
        return _names_in(self.within)


@dataclass(frozen=True)
class Note(Arranged):
    """Words that stand on the page. ``look``: ``info`` explains, ``good`` says that something is as it should be,
    ``aside`` is smaller and quieter, about the rows under it. ``wraps``: a text longer than the page is wide goes on in
    the next line."""

    words: str
    look: str = "info"
    wraps: bool = False


@dataclass(frozen=True)
class Explained(Arranged):
    """A control, and behind it on the same line the words that explain it."""

    control: Control
    words: str

    @property
    def within(self) -> tuple:
        return (self.control,)


@dataclass(frozen=True)
class Checks(Arranged):
    """Switches of one kind in ``columns``, under a line that says what they choose (none: without one)."""

    says: str
    toggles: tuple[Toggle, ...]
    columns: int = 2

    @property
    def within(self) -> tuple:
        return self.toggles


@dataclass(frozen=True)
class Strength(Arranged):
    """A colour and how much of it, on one row: a swatch, then a slider and its percent."""

    label: str
    colour: Colour
    opacity: Slider

    @property
    def within(self) -> tuple:
        return self.colour, self.opacity


@dataclass(frozen=True)
class Own(Arranged):
    """A place on the page that its owner's own code fills, for what no other page has. ``built_by``:
    ``module:function`` of ``(page, rows, control)``, which returns the control's ``Field``. ``words``: the controls
    elsewhere on the page whose tooltips and greying are that code's to say. What is no setting (an account) has no
    ``control``; its code returns what is called each time the page shows what is stored."""

    control: Control | None
    built_by: str
    words: tuple[str, ...] = ()

    @property
    def within(self) -> tuple:
        return (self.control,) if self.control else ()

    @property
    def called(self) -> Iterable[str]:
        return self.control.names if isinstance(self.control, Several) else super().called


#: One row of a page: words, a control, or several that belong together side by side; or another section, whose rows
#: stand there (``Section.sections``).
Row = Union[Arranged, Control, tuple]


@dataclass(frozen=True)
class Rows(Arranged):
    """Rows that another control hides (``when``) or greys (``enabled_when``) as one. A single control that another one
    greys says so itself (``enabled_when`` of its kind); inside such rows it needs both. ``or_when``: what shows them all
    the same, where ``when`` would hide them. ``while_on``: the page's
    sections any one of which keeps them there while it is on, as a heading's (``Folded``); for rows that stand under
    no heading."""

    rows: tuple[Row, ...]
    when: When = ()
    or_when: When = ()
    enabled_when: EnabledWhen = ()
    while_on: tuple[str, ...] = ()

    @property
    def within(self) -> tuple:
        return self.rows


@dataclass(frozen=True)
class Folded(Arranged):
    """Rows under a heading that opens and closes. ``key``: under it the page remembers that it was open.

    ``while_on``: the page's sections any one of which keeps the heading on the page while it is on. Without it that is
    the section it belongs to; empty: the heading always stays. ``words``: what stands beside it while it is closed, where
    the names of its rows would say it badly."""

    key: str
    title: str
    rows: tuple[Row, ...]
    while_on: tuple[str, ...] | None = None
    words: str = ""

    @property
    def within(self) -> tuple:
        return self.rows


@dataclass(frozen=True)
class WhileOff:
    """A switch that stays on the page while its section is off, greyed, and ``reason`` with it: something else shows by
    it what the section has."""

    toggle: Toggle
    reason: str


def words_of(folded: Folded) -> str:
    """What stands beside a closed heading: the names of what is in it, in the order of its page."""
    if folded.words:
        return folded.words
    own = [row for row in folded.rows if isinstance(row, Section) and row.title == folded.title]
    return names_beside(_names_in(own[0].rows if own else folded.rows))


def _names_in(rows: tuple) -> Iterator[str]:
    for row in rows:
        if isinstance(row, tuple):
            yield from _names_in(row)
        elif isinstance(row, Arranged):
            yield from row.called
        else:
            yield name_of(row)


def _controls_in(rows: tuple) -> Iterator[Any]:
    for row in rows:
        if isinstance(row, (tuple, Arranged)):
            yield from _controls_in(_within(row))
        else:
            yield row


def _sections_in(rows: tuple) -> Iterator[Section]:
    for row in rows:
        if isinstance(row, Section):
            yield from row.sections
        elif isinstance(row, (tuple, Arranged)):
            yield from _sections_in(_within(row))


def _within(row: tuple | Arranged) -> tuple:
    return row if isinstance(row, tuple) else row.within


def first_of(kind: type, rows: tuple) -> Any:
    """The page's one row of that kind, or none."""
    for row in rows:
        found = row if isinstance(row, kind) else first_of(kind, _within(row)) if isinstance(row, (tuple, Arranged)) else None
        if found is not None:
            return found
    return None


@dataclass(frozen=True)
class Section(Arranged):
    """One stored section, and the page it opens. ``switch`` turns on what it is about (None: nothing to turn on);
    ``rows`` are shown while it is, ``while_off`` always. ``offpage``: keys that are stored and read but have no row here.

    A section can stand among another one's rows: its switch and its rows are drawn there, and it stays a section of its
    own. Rows without headings are shown whether it is on or not, headings go with its switch unless they say otherwise
    (``Folded.while_on``). Everything but ``sections`` is this section's alone."""

    section_id: str
    title: str
    switch: Toggle | None
    rows: tuple[Row, ...]
    while_off: tuple[WhileOff, ...] = ()
    offpage: tuple[Control, ...] = ()
    foot: int = 8                               # the room under the last heading

    @property
    def called(self) -> Iterable[str]:
        """Among another one's rows it is one thing, and what is in it is its own."""
        return (self.title,)

    @cached_property
    def page_controls(self) -> tuple[Control, ...]:
        """The controls with a place on the page, in its order."""
        return (*((self.switch,) if self.switch else ()), *(row.toggle for row in self.while_off), *_controls_in(self.rows))

    @cached_property
    def controls(self) -> tuple[Control, ...]:
        return (*self.page_controls, *self.offpage)

    @cached_property
    def sections(self) -> tuple[Section, ...]:
        """The sections whose rows the page shows: this one, then those among its rows."""
        return (self, *_sections_in(self.rows))

    @cached_property
    def keys(self) -> tuple[str, ...]:
        """Every key the section stores."""
        return tuple(control.key for control in self.controls)

    def admitted(self, stored: object, defaults: Mapping[str, Any]) -> dict[str, Any]:
        """Its values out of what is stored of it, each admitted; the default where there is none."""
        stored = stored if isinstance(stored, Mapping) else {}
        return {control.key: control.admit(stored.get(control.key, defaults[control.key]), defaults[control.key])
                for control in self.controls}

    def admitted_one(self, stored: object, defaults: Mapping[str, Any], key: str) -> Any:
        """One of them, for who needs no other."""
        control = next(control for control in self.controls if control.key == key)
        stored = stored if isinstance(stored, Mapping) else {}
        return control.admit(stored.get(key, defaults[key]), defaults[key])


__all__ = ["Arranged", "Checks", "Control", "Explained", "Folded", "Kept", "Note", "Own", "Row", "Rows", "Section", "Several",
           "Strength", "WhileOff", "first_of", "words_of"]
