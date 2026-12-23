"""A Studio's pages: one literal table a mode writes, from the tab bar down to the order of a group's rows.

A ``Page`` is a tab, a ``Panel`` one of its side-by-side columns under the viewport, a ``Group`` a titled list of
controls in it. The table is the only place a mode says where a control sits, so the tabs, the panels, the groups'
icons and the rows' order cannot disagree. How to fill it: ``Docs/Reference/Visualizer_Studio.md`` ("Page, group and
order").

A registry control the table does not name still appears: after the controls of its own Settings bucket, or on the
``fallback`` page under the bucket's title when the table names none of them (``Layout.buckets``)."""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import Iterable, Mapping, Sequence

from ui.studio.schema import RESPONSE_PANEL, SHAPE, SWITCH, StudioProperty, Workspace, WorkspaceColumn, spec_properties


@dataclass(frozen=True)
class Group:
    """A titled list of controls; ``keys`` are registry keys without the mode's prefix (keys that belong to a shared
    family are written whole). A group whose rows the mode builds itself names no keys."""
    title: str
    keys: tuple[str, ...] = ()
    icon: str = ""
    open: bool = True


CURVE = 1.6      # a node curve is drawn and dragged along its length: it needs more width than rows do
LONG_LIST = 2.0  # a list that would scroll beside short ones: with this share its rows stand in two columns


def second_column(rows: Sequence[StudioProperty]) -> int:
    """Where the second of two columns starts when a panel is wide enough for its rows in two: the place nearest the
    middle that parts the fewest rows which belong together. Those are a row and the one it works under, a switch and
    the row below it, and neighbours named alike ("Transient Pulse", "Transient Clamp").

    It counts hidden rows too, so that flipping a switch never moves a row to the other column. 0: always one column
    (three rows or fewer, or a node curve, which needs the whole width)."""
    count = len(rows)
    if count < 4 or any(row.instrument == SHAPE for row in rows):
        return 0
    place = {row.id: index for index, row in enumerate(rows)}
    drivers = [{place[key] for key, _accepted in (*row.when, *row.when_any, *row.enabled_when) if key in place}
               for row in rows]

    def parted(start: int) -> int:
        above, below = rows[start - 1], rows[start]
        words, others = above.label.split(), below.label.split()
        return (len({driver for below_it in drivers[start:] for driver in below_it if driver < start})
                + (above.instrument == SWITCH and start - 1 not in drivers[start])
                + (words[0] == others[0] or words[-1] == others[-1]))

    least = max(2, count // 3)
    return min(range(least, count - least + 1), key=lambda start: (parted(start), abs(2 * start - count), -start))


@dataclass(frozen=True)
class Panel:
    """One column of a page. With ``keys`` (or nothing) it is one group of its own title; ``groups`` stacks several.
    A panel holding a curve editor takes ``CURVE`` of the width a list of rows does."""
    title: str
    icon: str = ""
    subtitle: str = ""
    keys: tuple[str, ...] = ()
    groups: tuple[Group, ...] = ()
    weight: float = 1.0

    @property
    def sections(self) -> tuple[Group, ...]:
        return self.groups or (Group(self.title, self.keys, self.icon),)


@dataclass(frozen=True)
class Page:
    id: str
    title: str
    icon: str
    help: str
    panels: tuple[Panel, ...]


class Layout:
    """The table as a mode's schema reads it: its Settings controls as rows in their places (``rows``), where a group
    the mode builds itself stands (``workspace_of``), the tabs (``workspaces``) and the groups' icons."""

    def __init__(self, prefix: str, pages: tuple[Page, ...], *, fallback: str):
        self.prefix, self.pages, self.fallback = prefix, pages, fallback
        if fallback not in {page.id for page in pages}:
            raise ValueError(f"the fallback page {fallback!r} is not one of the pages")
        self.places: dict[str, tuple[str, str]] = {}
        self.priority: dict[str, int] = {}
        for page in pages:
            for panel in page.panels:
                for group in panel.sections:
                    for rank, key in enumerate(group.keys):
                        full = key if key.startswith(prefix) else prefix + key
                        if full in self.places:
                            raise ValueError(f"{full} has two places: {self.places[full]} and {page.id}, {group.title}")
                        self.places[full], self.priority[full] = (page.id, group.title), rank

    @cached_property
    def group_icons(self) -> dict[str, str]:
        return {group.title: group.icon for page in self.pages for panel in page.panels for group in panel.sections
                if group.icon}

    def workspace_of(self, group: str) -> str:
        """The page of ``group`` (its first, should two pages hold one of that title)."""
        for page in self.pages:
            if any(group == section.title for panel in page.panels for section in panel.sections):
                return page.id
        raise KeyError(f"no page holds {group!r}")

    def rows(self, spec, **options) -> list[StudioProperty]:
        """``spec_properties`` with every control where the table puts it; ``options`` are its other arguments."""
        return spec_properties(spec, self.prefix, buckets=self.buckets(spec), fallback=self.fallback,
                               places=self.places, priority=self.priority, **options)

    def buckets(self, spec) -> dict[str, tuple[str, str]]:
        """Where an unnamed control goes: the group holding the last named control of its Settings bucket."""
        return {control.bucket: self.places[control.key] for control in spec.body_controls
                if control.bucket and control.key in self.places}

    def workspaces(self, props: Iterable[StudioProperty]) -> tuple[Workspace, ...]:
        """The tabs for ``props``: groups without rows are left out, then panels without groups and empty pages; a
        group the table does not name gets a panel of its own at the end of its page."""
        rows: Mapping[str, dict[str, None]] = {page.id: {} for page in self.pages}
        for prop in props:
            rows[prop.workspace][prop.group] = None
        out = []
        for page in self.pages:
            held, groups, opened, columns = rows[page.id], [], [], []
            for panel in page.panels:
                shown = [group for group in panel.sections if group.title in held or group.title == RESPONSE_PANEL]
                if not shown:
                    continue
                columns.append(WorkspaceColumn(panel.title, tuple(g.title for g in shown), panel.icon, panel.subtitle,
                                               panel.weight))
                groups += [group.title for group in shown if group.title != RESPONSE_PANEL]
                opened += [group.title for group in shown if group.open and group.title != RESPONSE_PANEL]
            for title in held:
                if title not in groups:
                    columns.append(WorkspaceColumn(title, (title,)))
                    groups.append(title)
                    opened.append(title)
            if columns:
                out.append(Workspace(page.id, page.title, tuple(groups), open_groups=tuple(opened), icon=page.icon,
                                     help=page.help, columns=tuple(columns)))
        return tuple(out)


__all__ = ["CURVE", "Group", "LONG_LIST", "Layout", "Page", "Panel", "second_column"]
