"""What the search box of Settings knows (``ui/settings_search.py``): every setting with its words, its place and what has to
be on before it stands in sight.

There is no list of settings here. What is declared is read from its declaration, without a page being built: the widgets'
(``core/settings/widget_settings.py``), the transitions' (``rendering/transition_settings.py``) and the Visualizers'
(``core/settings/visualizer_mode_settings.py``). Everything else is read from the controls of its page once that stands: a
tab with pages of its own says which they are (``settings_pages``), and a control that another one hides or greys names it
where it is wired (``ui/settings_reading_order.py``, ``goes_by``). A hidden control that nobody answers for is one this
machine or this build does not offer, and is not found.

It reads and never writes. Nothing here runs before the first letter is typed.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache
import re
import weakref
from typing import Any

from PySide6.QtWidgets import QAbstractButton, QGroupBox, QWidget
from shiboken6 import isValid

from core.settings.capability_activation import is_transition_activated, is_widget_family_activated
from core.settings.controls import Choice, Toggle, control_condition, name_of
from core.settings.visualizer_mode_registry import (
    is_mode_active, iter_all_visualizer_mode_descriptors, mode_unmet_reason, resolve_effective_enabled_modes,
)
from core.settings.widget_family_catalog import get_widget_family_descriptors
from core.settings.section_spec import Checks, Explained, Folded, Note, Own, Rows, Several, Strength
from core.settings.widget_settings import Line, Margin, Place, WidgetSettings
from rendering.widget_descriptors import CUSTOM_POSITION_OPTION_LABEL, get_widgets_tab_settings_section_descriptors
from ui.settings_reading_order import fold_header, governor_of, stops_of
from ui.settings_tabs import settings_tab_descriptor
from ui.widgets.bucket_tree import BucketTreeBody
from ui.widgets.continuous_border import BucketToggle
from ui.widgets.nav_pill import NavPill

#: Two spellings of one word. Whoever types either finds both.
_SPELLINGS = (("colour", "color"), ("grey", "gray"), ("centre", "center"))
_WORD = re.compile(r"[^\W_]+(?:-[^\W_]+)*")


def words_in(text: str) -> list[str]:
    """The words of ``text`` in small letters. One with a hyphen counts in its parts and as one word."""
    found: list[str] = []
    for word in _WORD.findall(text.lower()):
        found.extend(word.split("-"))
        if "-" in word:
            found.append(word.replace("-", ""))
    return found


@lru_cache(maxsize=4096)
def _searchable(text: str) -> str:
    """``text`` as it is searched: a blank before every word, so that ``" col"`` is in it where a word begins with col."""
    words = words_in(text)
    for one, other in _SPELLINGS:
        words += [word.replace(a, b) for a, b in ((one, other), (other, one)) for word in words if a in word]
    return "".join(f" {word}" for word in words) + " "


@dataclass(frozen=True)
class Target:
    """Where a control is: its tab, the page of the tab (its view state) and the control there, under the name it has on the
    tab (``item``: that one of a mapping, or the button of that name in it) or itself."""

    tab: str
    view: Mapping[str, Any] = field(default_factory=dict)
    attr: str = ""
    item: str = ""
    widget: Callable[[], QWidget | None] | None = None

    def control(self, tab: QWidget) -> QWidget | None:
        found = self.widget() if self.widget is not None else getattr(tab, self.attr, None)
        if self.item and isinstance(found, QWidget):
            found = next((one for one in found.findChildren(QAbstractButton) if one.text() == self.item), found)
        elif self.item:
            found = (found or {}).get(self.item)
        return found if found is not None and isValid(found) else None


#: One condition: any of these settings has one of these values. A setting's name here is its section's and its own.
Term = tuple[tuple[str, ...], tuple[Any, ...]]


@dataclass(frozen=True)
class Gate:
    """What must hold for a control to stand on its page, or, with ``greys``, to be usable there. ``or_terms`` do as
    well. ``unless``: the values are the ones that must not be."""

    terms: tuple[Term, ...]
    or_terms: tuple[Term, ...] = ()
    greys: bool = False
    unless: bool = False


@dataclass(frozen=True)
class Entry:
    """One setting. ``gates`` stand in the order of the page, the outermost first. ``edited_in``: where the control itself
    is, when what the target names only leads there. ``answers``: what can be chosen there, searched as the tooltip is."""

    label: str
    place: tuple[str, ...]
    target: Target
    tooltip: str = ""
    gates: tuple[Gate, ...] = ()
    edited_in: str = ""
    answers: tuple[str, ...] = ()

    def searched(self) -> tuple[str, str, str]:
        return _searchable(self.label), _searchable(" ".join(self.place)), _searchable(
            " ".join((self.tooltip, *self.answers)))


@dataclass(frozen=True)
class Governor:
    """What keeps a setting out of sight or out of use: the words for it, and where it is."""

    words: str
    target: Target


# ------------------------------------------------------------------------------------------------ the widgets, declared

def _terms(owner: str, holder: object, attribute: str) -> tuple[Term, ...]:
    return tuple((tuple(f"{owner}.{key}" for key in ((keys,) if isinstance(keys, str) else keys)), accepted)
                 for keys, accepted in control_condition(holder, attribute))


def _any_on(specs: Mapping[str, WidgetSettings], names: Iterable[str]) -> tuple[Gate, ...]:
    """That one of these sections is on; nothing where one of them has no switch."""
    switched = [specs[name] for name in names]
    if not switched or any(spec.switch is None for spec in switched):
        return ()
    return (Gate(((tuple(f"{spec.widget_id}.{spec.switch.key}" for spec in switched), (True,)),)),)


def _kept_by(rows: tuple, own: str) -> Iterator[tuple[str, ...]]:
    """Which sections keep each heading of a page (``SpecPage._kept``)."""
    for row in rows:
        if isinstance(row, Folded):
            yield (own,) if row.while_on is None else row.while_on
            yield from _kept_by(row.rows, own)
        elif isinstance(row, Rows):
            if row.while_on:
                yield row.while_on
            yield from _kept_by(row.rows, own)


class _WidgetPage:
    """The entries of one widget's page, with the terms ``ui/tabs/spec_page.py`` shows them on."""

    def __init__(self, spec: WidgetSettings, label: str, section_id: str, gates: tuple[Gate, ...]) -> None:
        self._specs = {section.widget_id: section for section in spec.sections}
        self._view = {"subtab_id": section_id}
        self.entries: list[tuple[str, Entry]] = []
        self._section(spec, ("Widgets", label), gates, page=True)

    def _add(self, spec: WidgetSettings, key: str, label: str, tip: str, place: tuple[str, ...],
             gates: tuple[Gate, ...], answers: tuple[str, ...] = ()) -> None:
        name = f"{spec.widget_id}.{key}"
        if key in spec.sizes:                       # Edit has the size while it has the place
            gates = (*gates, Gate((((f"{spec.widget_id}.position",), (CUSTOM_POSITION_OPTION_LABEL,)),), greys=True,
                                  unless=True))
        self.entries.append((name, Entry(label.strip().rstrip(":"), place,
                                         Target("widgets", self._view, spec.control_attr(key)), tip, gates,
                                         answers=answers)))

    def _control(self, spec: WidgetSettings, control: object, place: tuple[str, ...], gates: tuple[Gate, ...],
                 label: str = "") -> None:
        if terms := _terms(spec.widget_id, control, "enabled_when"):
            gates = (*gates, Gate(terms, _terms(spec.widget_id, control, "or_enabled_when"), greys=True))
        if isinstance(control, Several) and not control.label:     # each of them is a choice of its own
            for one in control.names:
                target = Target("widgets", self._view, spec.control_attr(control.key), one)
                self.entries.append((f"{spec.widget_id}.{control.key}.{one}", Entry(one, place, target, control.tooltip, gates)))
            return
        words = label or name_of(control)
        answers = (control.labels or control.choices) if isinstance(control, Choice) else ()
        self._add(spec, control.key, words, getattr(control, "tooltip", ""), place, gates, answers)

    def _section(self, spec: WidgetSettings, place: tuple[str, ...], gates: tuple[Gate, ...], page: bool = False) -> None:
        if spec.switch and spec.line is None:
            self._control(spec, spec.switch, place, gates)
        on = _any_on(self._specs, (spec.widget_id,))
        for row in spec.while_off:
            self._control(spec, row.toggle, place, (*gates, *(replace(gate, greys=True) for gate in on)))
        hosted = bool(spec.switch) if page else any(isinstance(row, Folded) for row in spec.rows)
        shown = gates
        if hosted:
            kept = tuple(_kept_by(spec.rows, spec.widget_id))
            if all(kept):                           # one that always stays keeps the whole page there
                shown = (*gates, *_any_on(self._specs, dict.fromkeys((spec.widget_id, *(n for names in kept for n in names)))))
        self._rows(spec, spec.rows, place, shown, hosted, gates)

    def _rows(self, spec: WidgetSettings, rows: tuple, place: tuple[str, ...], gates: tuple[Gate, ...], hosted: bool,
              around: tuple[Gate, ...]) -> None:
        """``around``: the gates without that of the rows' host, which stands wherever a heading in it does."""
        for row in rows:
            if isinstance(row, Folded):
                names = (spec.widget_id,) if row.while_on is None else row.while_on
                inside = (*around, *(_any_on(self._specs, names) if hosted and names else ()))
                self._rows(spec, row.rows, (*place, row.title), inside, hosted, inside)
            elif isinstance(row, Rows):
                inside = (*around, *_any_on(self._specs, row.while_on)) if row.while_on and hosted else gates
                if terms := _terms(spec.widget_id, row, "when"):
                    inside = (*inside, Gate(terms, _terms(spec.widget_id, row, "or_when")))
                if terms := _terms(spec.widget_id, row, "enabled_when"):
                    inside = (*inside, Gate(terms, greys=True))
                self._rows(spec, row.rows, place, inside, hosted, inside)
            elif isinstance(row, WidgetSettings):
                self._section(row, place if row.title == place[-1] else (*place, row.title), gates)
            elif isinstance(row, Line):
                self._control(spec, spec.switch, place, gates, label=row.label)
                self._placed(spec, "", "", place, gates)
                self._control(spec, row.control, place, gates)
            elif isinstance(row, Place):
                self._placed(spec, row.position_tip, row.display_tip, place, gates)
            elif isinstance(row, Margin):
                self._add(spec, "margin", row.box.label, row.box.tooltip, place, gates)
            elif isinstance(row, tuple):
                self._rows(spec, row, place, gates, hosted, around)
            elif isinstance(row, Checks):
                self._rows(spec, row.toggles, place, gates, hosted, around)
            elif isinstance(row, Strength):
                self._control(spec, row.colour, place, gates, label=name_of(row.colour) or row.label)
                self._control(spec, row.opacity, place, gates, label=name_of(row.opacity) or row.label)
            elif isinstance(row, (Own, Explained)):
                if row.control is not None:
                    self._control(spec, row.control, place, gates)
            elif not isinstance(row, Note):
                self._control(spec, row, place, gates)

    def _placed(self, spec: WidgetSettings, position_tip: str, display_tip: str, place: tuple[str, ...],
                gates: tuple[Gate, ...]) -> None:
        self._add(spec, "position", "Position", position_tip, place, gates)
        self._add(spec, "monitor", "Display", display_tip, place, gates)


def _family_gates(section_id: str) -> tuple[Gate, ...]:
    return tuple(Gate((((f"family:{family.family_id}",), (True,)),)) for family in get_widget_family_descriptors()
                 if family.settings_section_id == section_id)


def _widgets() -> Iterator[tuple[str, Entry]]:
    for section in get_widgets_tab_settings_section_descriptors():
        if section.spec is not None:
            gates = _family_gates(section.section_id)
            yield from _WidgetPage(section.spec, section.button_label, section.section_id, gates).entries


# -------------------------------------------------------------------------------------------- the transitions, declared

def _transitions() -> Iterator[tuple[str, Entry]]:
    from rendering.transition_registry import is_transition_available, is_transition_available_on_backend
    from rendering.transition_settings import iter_transition_settings, widget_attr

    tab = settings_tab_descriptor("transitions").label
    for spec in iter_transition_settings():
        if not (is_transition_available(spec.name) and is_transition_available_on_backend(spec.name)):
            continue
        offered = Gate((((f"transition:{spec.name}",), (True,)),))
        # What every transition has of the page's one box, each for itself; the other controls are its own.
        shared = (("Duration", "duration_slider"), *((("Direction", "direction_combo"),) if spec.directions else ()))
        for label, attr in shared:
            yield f"{spec.section}/{attr}", Entry(label, (tab, spec.name), Target("transitions", {"pill": spec.name}, attr),
                                                  gates=(offered,))
        for control in (*spec.controls, *spec.advanced):        # the others stand on a page made by hand, and are read there
            place = (tab, spec.name, *(("Advanced",) if control in spec.advanced else ()))
            gates = (offered,)
            if term := getattr(control, "enabled_when", None):
                gates = (offered, Gate((((f"{spec.section}/{term[0]}",), (term[1],)),), greys=True))
            yield f"{spec.section}/{control.key}", Entry(
                name_of(control).rstrip(":"), place,
                Target("transitions", {"pill": spec.name}, widget_attr(spec.section, control)), control.tooltip, gates)


# -------------------------------------------------------------------------------------------- the Visualizers, declared

_ENABLED = "spotify_visualizer.enabled"
_VISUALIZERS_OFFERED = (Gate(((("family:media",), (True,)),)), Gate(((("family:visualizers",), (True,)),)))


def _visualizers() -> Iterator[tuple[str, Entry]]:
    """A mode's settings are edited in its Studio: what stands on its page is the button that opens it."""
    from core.settings.visualizer_mode_settings import mode_settings
    from ui.studio.schema import control_label, control_tooltip, control_unavailable_reason

    tab = settings_tab_descriptor("visualizers").label
    seen: set[tuple] = set()
    for mode in iter_all_visualizer_mode_descriptors():
        spec = mode_settings(mode.mode_id)
        if spec is None or not is_mode_active(mode.mode_id) or mode_unmet_reason(mode.mode_id):
            continue
        buckets = {bucket.key: bucket.title for bucket in spec.buckets}
        kept_back = set(spec.technical_controls(offered=False)) - set(spec.technical_controls())
        gates = (*_VISUALIZERS_OFFERED, Gate((((_ENABLED,), (True,)),)), Gate((((f"mode:{mode.mode_id}",), (True,)),)))
        target = Target("visualizers", {"page": "mode", "mode_id": mode.mode_id}, f"_{spec.prefix}_studio_button")
        for control in spec.controls:
            if control in kept_back or control_unavailable_reason(spec, control):
                continue
            label = control_label(control, f"{spec.prefix}_")
            bucket = buckets.get(control.bucket) or control.bucket.replace("_", " ").title()
            place = (tab, mode.display_name, *((bucket,) if bucket else ()))
            if (label, place) in seen:              # two of one name lead to one place
                continue
            seen.add((label, place))
            yield control.key, Entry(label, place, target, control_tooltip(control, label), gates,
                                     f"In {mode.display_name}'s Studio")


# ------------------------------------------------------------------------------------- what stands on a page, read there

#: A heading that counts what is under it.
_COUNTED = re.compile(r"\s+\W\s+\d+$")


def _place_of(control: QWidget, tab: QWidget, pages: Mapping[QWidget, tuple[str, Mapping[str, Any]]]):
    """The headings around a control from the outermost in, and the page of its tab it stands on."""
    inside: list[str] = []
    page: tuple[str, Mapping[str, Any]] | None = None
    above = control.parentWidget()
    while above is not None and above is not tab:
        if above in pages:
            page = page or pages[above]
        elif isinstance(above, QGroupBox):
            inside.append(_COUNTED.sub("", above.title()))
        elif isinstance(above, BucketTreeBody) and (header := fold_header(above)) is not None:
            inside.append(header.text())
        above = above.parentWidget()
    if page is None:
        return inside[::-1], {}
    name = page[0].lower()                          # a page's one box says its name again: "Gmail Widget"
    return [page[0], *(title for title in reversed(inside) if not name.startswith(title.split()[0].lower()))], page[1]


def read_tab(key: str, tab: QWidget, known: set[QWidget]) -> list[Entry]:
    """The settings of a tab's built pages that no declaration has (``known``: the controls of those that one has). A page
    without a name is what stands for others, and has nothing of its own."""
    pages = tab.settings_pages() if hasattr(tab, "settings_pages") else {}
    title = settings_tab_descriptor(key).label
    entries: list[Entry] = []
    seen: set[tuple] = set()
    answers = ""
    for control in stops_of(tab):
        if isinstance(control, (NavPill, BucketToggle)) or any(
                one in known for one in _around(control, tab)):
            continue
        if not words_in(label := _called(control)):
            continue
        inside, view = _place_of(control, tab, pages)
        if inside[:1] == [""]:
            continue
        place = tuple(dict.fromkeys(filter(None, (title, *(name for name in inside if name != label)))))
        if (label, place) in seen:                  # two controls of one line: the first of them stands for it
            continue
        answer = isinstance(control, QAbstractButton) and control.isCheckable() and not control.text()
        name = label.rsplit(" ", 1)[0]
        if answer and answers and entries[-1].place == place and entries[-1].label in (name, f"{name} {answers}"):
            entries[-1] = replace(entries[-1], label=name)       # one choice, with a button for each answer
            continue
        answers = label.rsplit(" ", 1)[-1] if answer else ""
        seen.add((label, place))
        target = Target(key, view, widget=weakref.ref(control))
        gates = _VISUALIZERS_OFFERED if key == "visualizers" else _family_gates(str(view.get("subtab_id") or ""))
        entries.append(Entry(label, place, target, control.toolTip(), gates))
    return entries


# ----------------------------------------------------------------------------------------------------------- what stands now

class Standing:
    """What the settings say at this moment: on the pages that stand, else in the store."""

    def __init__(self, settings: Any, tab_of: Callable[[str], QWidget | None]) -> None:
        self._settings, self._tab_of = settings, tab_of
        self._widgets = settings.get("widgets") or {}
        self._specs = {spec.widget_id: spec for section in get_widgets_tab_settings_section_descriptors()
                       if section.spec is not None for spec in section.spec.sections}

    def value(self, name: str) -> Any:
        kind, _, one = name.partition(":")
        if kind == "family":
            return is_widget_family_activated(self._widgets, one)
        if kind == "transition":
            return is_transition_activated(self._settings.get("transitions") or {}, one)
        section = self._widgets.get("spotify_visualizer") or {}
        if kind == "mode":
            return one in resolve_effective_enabled_modes(section.get("mode_activation"))
        if name == _ENABLED:
            return bool(section.get("enabled"))
        if "/" in name:
            return (self._settings.get(f"transitions.{name.replace('/', '.')}"))
        widget_id, _, key = name.partition(".")
        spec, tab = self._specs[widget_id], self._tab_of("widgets")
        page = getattr(tab, spec.page_attr, None)
        if page is not None:
            return page.field(key).said()
        if key == "position":
            return (self._widgets.get(widget_id) or {}).get(key)
        return spec.value(self._widgets, key)

    def failed(self, gate: Gate) -> Term | None:
        """The first condition of ``gate`` that does not hold, or none."""
        def fails(terms: tuple[Term, ...]) -> Term | None:
            return next((term for term in terms
                         if any(self.value(key) in term[1] for key in term[0]) is gate.unless), None)

        failed = fails(gate.terms)
        return None if failed is None or gate.or_terms and fails(gate.or_terms) is None else failed


def _said(label: str, accepted: tuple[Any, ...], *, greys: bool, unless: bool = False) -> str:
    states = " or ".join("on" if one is True else "off" if one is False else str(one) for one in accepted)
    return f"{'Works' if greys else 'Shown'} while {label} is {'not ' if unless else ''}{states}"


class SettingsIndex:
    """The settings of one open Settings window. ``tab_of`` gives a tab that is built, else none."""

    def __init__(self, settings: Any, tab_of: Callable[[str], QWidget | None]) -> None:
        self._settings, self._tab_of = settings, tab_of
        self._declared = [*_widgets(), *_transitions(), *_visualizers()]
        self._by_name = dict(self._declared)
        self._read: dict[str, tuple[object, list[Entry]]] = {}
        self._searched: list[tuple[Entry, tuple[str, str, str]]] = []
        self._read_since = True
        # One whose words its page alone has is read there.
        self._words = [(entry, entry.searched()) for _name, entry in self._declared if entry.label]

    @property
    def entries(self) -> list[Entry]:
        return [entry for entry, _words in self._all()]

    def _all(self) -> list[tuple[Entry, tuple[str, str, str]]]:
        if self._read_since:
            self._searched = [*self._words, *((entry, entry.searched()) for _pages, entries in self._read.values() for entry in entries)]
            self._read_since = False
        return self._searched

    def unread(self, tab_keys: Iterable[str]) -> list[str]:
        """The tabs that stand and have pages nobody has read."""
        return [key for key in tab_keys if (tab := self._tab_of(key)) is not None
                and self._read.get(key, (None,))[0] != self._pages_of(tab)]

    @staticmethod
    def _pages_of(tab: QWidget) -> object:
        return id(tab), tuple(id(page) for page in tab.settings_pages()) if hasattr(tab, "settings_pages") else ()

    def read(self, key: str) -> None:
        tab = self._tab_of(key)
        if tab is None:
            return
        known = {control for _name, entry in self._declared
                 if entry.target.tab == key and entry.label and (control := entry.target.control(tab)) is not None}
        self._read[key] = (self._pages_of(tab), read_tab(key, tab, known))
        self._read_since = True

    def find(self, typed: str, most: int) -> tuple[list[Entry], int]:
        """The settings with every typed word in them, the best first: a word in the label comes before one in the name of
        the place, and that before one in the tooltip. ``most`` of them, and how many more there are."""
        wanted = [f" {word}" for word in _WORD.findall(typed.lower().replace("-", ""))]
        for one, other in _SPELLINGS:
            wanted = [word.replace(other, one) for word in wanted]
        if not wanted:
            return [], 0
        hits = []
        for number, (entry, (label, place, tooltip)) in enumerate(self._all()):
            found = 0
            for word in wanted:
                if word in label:
                    found += 0
                elif word in place:
                    found += 1
                elif word in tooltip:
                    found += 100                    # any number of words in the names come before one in a tooltip
                else:
                    break
            else:
                begins = not label.startswith(wanted[0])
                whole = not all(f"{word} " in label for word in wanted)
                hits.append(((found, whole, begins, len(label), number), entry))
        hits.sort(key=lambda hit: hit[0])
        found, seen = [], 0
        for _rank, entry in hits:
            if len(found) == most:
                break
            seen += 1
            if self.offered(entry):
                found.append(entry)
        return found, len(hits) - seen

    # ------------------------------------------------------------------------------------------------- what stands in the way

    def standing(self) -> Standing:
        return Standing(self._settings, self._tab_of)

    def offered(self, entry: Entry) -> bool:
        """Whether the control is there at all: one that was read may be gone since, or hidden for good."""
        if entry.target.widget is None:
            return True
        control, tab = entry.target.widget(), self._tab_of(entry.target.tab)
        if control is None or tab is None or not isValid(control):
            return False
        return all(governor_of(one) is not None for one in _stopped(control, tab) if one.isHidden())

    def governor(self, entry: Entry, now: Standing | None = None) -> Governor | None:
        """What keeps ``entry`` out of sight or out of use, the nearest that is in sight itself; none where it stands."""
        return self._governor(entry.gates, entry.target, now or self.standing(), 8)

    def _governor(self, gates: tuple[Gate, ...], target: Target, now: Standing, depth: int) -> Governor | None:
        for gate in gates:
            if (failed := now.failed(gate)) is not None:
                return self._said_by(failed, gate, now, depth)
        tab = self._tab_of(target.tab)
        if tab is None or (control := target.control(tab)) is None:
            return None
        for stopped in _stopped(control, tab):
            if (known := governor_of(stopped)) is None:
                continue
            switch, accepted = known
            leads = Target(target.tab, target.view, widget=weakref.ref(switch))
            above = self._governor((), leads, now, depth - 1) if depth else None
            return above or Governor(_said(_called(switch), accepted, greys=not stopped.isHidden()), leads)
        return None

    def _said_by(self, failed: Term, gate: Gate, now: Standing, depth: int) -> Governor | None:
        name, accepted = failed[0][0], failed[1]
        kind, _, one = name.partition(":")
        if kind == "family":
            label = next(family.label for family in get_widget_family_descriptors() if family.family_id == one)
            return Governor(f"Shown while {label} is on under Widgets, Setup",
                            Target("widgets", {"subtab_id": "setup"}, "_family_activation_checkboxes", one))
        if kind == "transition":
            from ui.tabs.transitions_tab import SETUP_NAV_KEY
            return Governor(f"Shown while {one} is on under Transitions, Setup",
                            Target("transitions", {"pill": SETUP_NAV_KEY}, "_activation_checkboxes", one))
        if kind == "mode":
            label = next(mode.display_name for mode in iter_all_visualizer_mode_descriptors() if mode.mode_id == one)
            return Governor(f"Shown while {label} is on under Visualizers, Setup",
                            Target("visualizers", {"page": "setup"}, "_mode_admission_checkboxes", one))
        if name == _ENABLED:
            tab = self._tab_of("visualizers")
            label = tab.vis_enabled_checkbox.text() if tab is not None else "the Visualizer"
            return Governor(_said(label, (True,), greys=False), Target("visualizers", {"page": "setup"}, "vis_enabled_checkbox"))
        entry = self._by_name[name]
        above = self._governor(entry.gates, entry.target, now, depth - 1) if depth else None
        tab = self._tab_of(entry.target.tab)
        control = entry.target.control(tab) if tab is not None and not entry.label else None
        words = _said(entry.label or (_called(control) if control is not None else "another choice"), self._shown_as(name, accepted), greys=gate.greys, unless=gate.unless)
        return above or Governor(words, entry.target)

    @staticmethod
    def _shown_as(name: str, accepted: tuple[Any, ...]) -> tuple[Any, ...]:
        """The accepted values as the page calls them."""
        widget_id, _, key = name.partition(".")
        for section in get_widgets_tab_settings_section_descriptors():
            for spec in section.spec.sections if section.spec is not None else ():
                control = next((one for one in spec.page_controls if spec.widget_id == widget_id and one.key == key), None)
                if control is not None and not isinstance(control, (Toggle, Several)) and getattr(control, "labels", ()):
                    called = dict(zip(control.choices, control.labels))
                    return tuple(called.get(value, value) for value in accepted)
        return accepted


def _called(control: QWidget) -> str:
    """The words a control has: its own, or those of its line."""
    words = (control.text() if isinstance(control, QAbstractButton) else "") or control.accessibleName()
    return " ".join(re.sub("&(.)", r"\1", words).split()).rstrip(".:… ")


def _stopped(control: QWidget, tab: QWidget) -> list[QWidget]:
    """What is hidden or greyed by itself, from the outside in: the control and all around it on its page. A fold that is
    closed and a page that is not chosen are neither."""
    pages = tab.settings_pages() if hasattr(tab, "settings_pages") else {}
    stopped = [one for one in _around(control, tab) if one not in pages and (one.isHidden() or not one.isEnabled())]
    return [one for one in reversed(stopped)
            if ((header := fold_header(one)) is not None and header.isHidden() if isinstance(one, BucketTreeBody)
                else one.isHidden() or one.parentWidget().isEnabled())]


def _around(control: QWidget, tab: QWidget) -> Iterator[QWidget]:
    """``control`` and all that holds it on its tab, from the inside out."""
    one = control
    while one is not None and one is not tab:
        yield one
        one = one.parentWidget()


__all__ = ["Entry", "Gate", "Governor", "SettingsIndex", "Standing", "Target", "read_tab", "words_in"]
