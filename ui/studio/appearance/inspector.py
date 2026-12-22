"""What the Theme Studio's side panel lists and edits: the parts of the theme, or its colours. Qt-free.

``PartsPanel`` lists parts by bucket and edits the selected one; ``ColoursPanel`` lists the theme's colours and changes
every use of the selected one together. Both read the edit session (``ui.studio.session``) and change it only inside the
gesture their bridge opened. A list is two things: ``rows`` (what stands in it, rebuilt when something is opened, found
or committed) and ``state`` (what a row shows now, which a drag changes many times a second).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Final

from ui.studio.appearance.colour_sets import ColourUse, Rgb, colour_sets, colour_uses, recoloured
from ui.studio.appearance.draft import ID, NAME, SPARSE
from ui.studio.appearance.own_styles import OwnStyle
from ui.studio.appearance.part_fields import (
    GRADIENT_STOPS_MOST, argb_text, controls, edited, has_picker, hex_text, parse_hex, shown, summary, swatches,
)
from ui.studio.appearance.parts import (
    BUCKETS, CARD, DEFAULT, FOLLOWERS, GRADIENT, OWN, PARTS, SCOPE_TITLES, Part, affected, resolved,
)

BUCKET, GROUP, PART, SET, USE = "bucket", "group", "part", "set", "use"
Row = dict[str, Any]


def _row(kind: str, row_id: str, title: str, **more: Any) -> Row:
    return {"kind": kind, "rowId": row_id, "title": title, "icon": "", "open": False, **more}


def _listed_names(names: list[str], most: int = 3) -> str:
    if len(names) > most:
        names = [*names[:most - 1], f"{len(names) - most + 1} More"]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _words(text: str) -> list[str]:
    return text.lower().split()


class PartsPanel:
    """The theme's parts, one bucket open at a time or everything that is searched for."""

    FILTERS: Final = (("all", "All"), ("own", "Set Here"), ("changed", "Changed"))

    def __init__(self, session: Any, styles: Mapping[str, tuple[OwnStyle, ...]]) -> None:
        self._session = session
        self._styles = styles                           # this user's own, over the parts of any theme
        self.scope = BUCKETS[0].scope
        self.filter = "all"
        self.search = ""
        self.open: set[str] = set()
        self._chosen: dict[str, str] = {}               # scope -> the part last selected in it

    @property
    def selected(self) -> str:
        """The key of the part being edited ("" for none): each half of the theme keeps its own."""
        return self._chosen.get(self.scope, "")

    # the list ------------------------------------------------------------------------------------------------------------
    def _listed(self) -> list[Part]:
        words = _words(self.search)
        values, changed = self._session.committed_values, self._session.changed_keys
        found = []
        for part in PARTS.values():
            if part.scope != self.scope and not words:
                continue
            if self.filter == "changed" and part.key not in changed or self.filter == "own" and values[part.key] is None:
                continue
            if words:
                said = f"{SCOPE_TITLES[part.scope]} {part.bucket.title} {part.group} {part.title} " \
                       f"{summary(part, resolved(values, part.key).value)}".lower()
                if not all(word in said for word in words):
                    continue
            found.append(part)
        return found

    def rows(self) -> list[Row]:
        """The rows as they stand. A search or a filter shows what it finds opened, in both scopes for a search."""
        parts = self._listed()
        narrowed = bool(self.search.strip()) or self.filter != "all"
        rows: list[Row] = []
        for bucket in BUCKETS:
            held = [part for part in parts if part.bucket is bucket]
            if not held:
                continue
            is_open = narrowed or bucket.bucket_id in self.open
            title = bucket.title if not self.search.strip() else f"{SCOPE_TITLES[bucket.scope]}: {bucket.title}"
            rows.append(_row(BUCKET, bucket.bucket_id, title, icon=bucket.icon, open=is_open))
            if not is_open:
                continue
            group = ""
            for part in held:
                if part.group != group:
                    group = part.group
                    if group:
                        rows.append(_row(GROUP, f"{bucket.bucket_id}/{group}", group))
                rows.append(_row(PART, part.key, part.title))
        return rows

    def state(self, row: Row) -> dict[str, Any]:
        if row["kind"] == BUCKET:
            keys = [part.key for part in PARTS.values() if part.bucket.bucket_id == row["rowId"]]
            return {"changed": bool(self._session.changed_keys & set(keys)), "count": len(keys)}
        if row["kind"] != PART:
            return {}
        part, values = PARTS[row["rowId"]], self._session.values
        found = resolved(values, part.key)
        return {"swatches": swatches(part, found.value), "text": summary(part, found.value), "own": found.origin == OWN,
                "changed": values[part.key] != self._session.baseline_values[part.key],
                "selected": part.key == self.selected}

    def touched(self, keys: frozenset[str]) -> frozenset[str]:
        """The part rows an edit of ``keys`` may have changed."""
        return affected(keys - {ID, NAME})

    def toggle(self, bucket_id: str) -> None:
        self.open ^= {bucket_id}

    def reveal(self, key: str) -> None:
        """Select ``key`` where the list shows it."""
        part = PARTS[key]
        if part not in self._listed():
            self.search, self.filter = "", "all"
        self.scope = part.scope
        self.open.add(part.bucket.bucket_id)
        self._chosen[part.scope] = key

    # the editor ----------------------------------------------------------------------------------------------------------
    def editor(self) -> dict[str, Any]:
        """The selected part's controls. They change with the selection and with a value's shape, not with its numbers."""
        part = PARTS.get(self.selected)
        if part is None:
            return {}
        value = resolved(self._session.values, part.key).value
        rows = [{key: item for key, item in {**row, "id": f"{part.key}#{row['piece']}"}.items() if key != "stored"}
                for row in controls(part, value)]
        where = " · ".join(dict.fromkeys(name for name in (SCOPE_TITLES[part.scope], part.bucket.title, part.group) if name))
        gradient = {"id": f"{part.key}#stops", "label": "Colours", "min": 2, "max": GRADIENT_STOPS_MOST, "tooltip": "",
                    "icon": ""} if part.kind == GRADIENT else {}
        return {"key": part.key, "title": part.title, "where": where, "gradient": gradient,
                "lead": [row for row in rows if row["control"] == "choice"],        # what decides what else there is
                "rows": [row for row in rows if row["control"] != "choice"],
                "colour": f"{part.key}#rgb" if has_picker(part, value) else "", "canInherit": part.key in SPARSE}

    def editor_values(self) -> dict[str, Any]:
        part = PARTS.get(self.selected)
        if part is None:
            return {}
        return {f"{part.key}#{piece}": value
                for piece, value in shown(part, resolved(self._session.values, part.key).value).items()}

    def origin(self) -> dict[str, Any]:
        """Where the selected part's value comes from: what it says itself, what it would inherit, what it opened with."""
        part = PARTS.get(self.selected)
        if part is None:
            return {}
        values, baseline = self._session.values, self._session.baseline_values
        own = values[part.key]
        found = {"own": own is not None, "changed": own != baseline[part.key], "followers": self._followers_text(part),
                 "personal": self._personal(part)}
        if part.key in SPARSE:
            above = resolved(values, part.key, without_own=True)
            source = PARTS.get(above.source)
            found["above"] = {
                "key": above.source, "swatches": [] if above.origin == CARD else swatches(part, above.value),
                "text": "" if above.origin == CARD else summary(part, above.value),
                "from": self._name_from(part, source) if source is not None else
                        {CARD: "The Card's Own", DEFAULT: "SRPSS's Own"}[above.origin]}
        original = baseline[part.key]
        found["original"] = {"swatches": swatches(part, original), "text": summary(part, original)} \
            if original is not None else {"swatches": [], "text": "Inherited"}
        return found

    def _personal(self, part: Part) -> dict[str, Any]:
        """What this user sees instead of the part's value, where a Style Override of theirs stands over it."""
        styles = self._styles.get(part.key, ())
        if not styles:
            return {}
        names = list(dict.fromkeys(name for style in styles for name in style.widgets))
        where = "" if any(not style.widgets for style in styles) else "in " + _listed_names(names)
        said = styles[0].text if len(styles) == 1 else f"{len(styles)} Values"
        return {"swatches": [colour for style in styles[:3] for colour in style.colours], "text": " ".join((said, where)).strip()}

    @staticmethod
    def _name_from(part: Part, source: Part) -> str:
        return source.full_title if source.bucket is part.bucket else f"{source.bucket.title}, {source.full_title}"

    def _followers_text(self, part: Part) -> str:
        followers = FOLLOWERS.get(part.key, ())
        if not followers:
            return ""
        own = sum(self._session.values[key] is not None for key in followers)
        said = f"{len(followers)} part{'s' * (len(followers) != 1)} inherit{'s' * (len(followers) == 1)} from this"
        return said + (f", {own} of them set their own." if own else ".")

    def change(self, field_id: str, new: Any) -> dict[tuple, Any]:
        """The edit a control asks for."""
        key, _hash, piece = field_id.rpartition("#")
        part = PARTS[key]
        return {(key,): edited(part, resolved(self._session.values, key).value, piece, new)}

    def limits(self, field_id: str) -> dict[str, Any]:
        """The number row of ``field_id``: its bounds, scale and units."""
        key, _hash, piece = field_id.rpartition("#")
        part = PARTS[key]
        for row in controls(part, resolved(self._session.values, key).value):
            if row["piece"] == piece:
                return row
        raise KeyError(f"{part.title} has no {piece}")


class ColoursPanel:
    """The theme's colours, the most used first. The selected one is open and shows its uses; each can be left out."""

    FILTERS: Final = (("all", "Everywhere"), *SCOPE_TITLES.items())

    def __init__(self, session: Any) -> None:
        self._session = session
        self.filter = "all"
        self.search = ""
        self.anchor = ""                                # a use of the selected set: a set is found again by it
        self.left_out: set[str] = set()                 # use ids
        self._held: tuple[ColourUse, ...] = ()          # the uses of the gesture in hand, whatever they become

    # the list ------------------------------------------------------------------------------------------------------------
    def _sets(self) -> dict[Rgb, tuple[ColourUse, ...]]:
        found = colour_sets(self._session.committed_values)
        if self.filter == "all":
            return found
        kept = {rgb: tuple(use for use in uses if use.part.scope == self.filter) for rgb, uses in found.items()}
        return dict(sorted(((rgb, uses) for rgb, uses in kept.items() if uses), key=lambda item: -len(item[1])))

    def selected_uses(self) -> tuple[ColourUse, ...]:
        return next((uses for uses in self._sets().values() if any(use.use_id == self.anchor for use in uses)), ())

    def changed_uses(self) -> tuple[ColourUse, ...]:
        """The uses an edit changes: the gesture's own while there is one."""
        return self._held or tuple(use for use in self.selected_uses() if use.use_id not in self.left_out)

    def rows(self) -> list[Row]:
        words = _words(self.search)
        rows: list[Row] = []
        for rgb, uses in self._sets().items():
            is_open = any(use.use_id == self.anchor for use in uses)
            title = hex_text(rgb).upper()
            if words and not is_open and not all(
                    word in f"{title} {' '.join(use.title for use in uses)}".lower() for word in words):
                continue
            rows.append(_row(SET, f"set/{uses[0].use_id}", title, open=is_open, first=uses[0].use_id, count=len(uses)))
            if is_open:
                bucket = None
                for use in uses:
                    if use.part.bucket is not bucket:
                        bucket = use.part.bucket
                        rows.append(_row(GROUP, f"set/{bucket.bucket_id}",
                                         f"{SCOPE_TITLES[bucket.scope]}: {bucket.title}"))
                    rows.append(_row(USE, f"use/{use.use_id}", use.title, use=use.use_id))
        return rows

    def state(self, row: Row) -> dict[str, Any]:
        if row["kind"] == SET:
            uses = self.changed_uses() if row["open"] else ()
            colour = self._now(uses[0].use_id if uses else row["first"])
            count = row["count"]
            return {"swatches": [argb_text((*colour[:3], 255))], "text": f"{count} Use{'s' * (count != 1)}",
                    "selected": row["open"], "title": hex_text(colour).upper()}
        if row["kind"] == USE:
            colour = self._now(row["use"])
            return {"swatches": [argb_text(colour)], "text": f"{round(colour[3] * 100 / 255)}%",
                    "used": row["use"] not in self.left_out}
        return {}

    def _now(self, use_id: str) -> tuple[int, int, int, int]:
        return self._live.get(use_id, (0, 0, 0, 255))

    def refresh(self) -> None:
        """Read the colours of the values as they are now (once a change, before any row's state)."""
        self._live = {use.use_id: use.rgba for use in colour_uses(self._session.values)}

    _live: Mapping[str, tuple[int, int, int, int]] = {}

    # the selection -------------------------------------------------------------------------------------------------------
    def select(self, use_id: str) -> None:
        self.anchor = "" if any(use.use_id == use_id for use in self.selected_uses()) else use_id
        self.left_out.clear()

    def select_colour(self, colour: Iterable[int]) -> None:
        """Open the set of ``colour``."""
        uses = self._sets().get(tuple(colour)[:3], ())
        if not uses:
            self.filter = "all"
            uses = self._sets().get(tuple(colour)[:3], ())
        self.anchor = uses[0].use_id if uses else ""
        self.search = ""
        self.left_out.clear()

    def toggle_use(self, use_id: str) -> None:
        self.left_out ^= {use_id}

    # the edit ------------------------------------------------------------------------------------------------------------
    def begin(self) -> str:
        """Take the uses the coming gesture changes; returns what the gesture is called."""
        self._held = self.changed_uses()
        if not self._held:
            raise ValueError("tick at least one place this colour is used")
        self.anchor = self._held[0].use_id              # what is left out stays behind, and the selection goes with these
        return f"{hex_text(self._held[0].rgba).upper()} in {len(self._held)} Place{'s' * (len(self._held) != 1)}"

    def change(self, hex_colour: str) -> dict[tuple, Any]:
        return recoloured(self._held, parse_hex(hex_colour))

    def end(self) -> None:
        self._held = ()
        self.left_out &= {use.use_id for use in self.selected_uses()}

    def editor(self) -> dict[str, Any]:
        uses = self.selected_uses()
        if not uses:
            return {}
        changed = len(self.changed_uses())
        said = "every place" if changed == len(uses) else f"{changed} of {len(uses)} places"
        return {"colour": "set#rgb", "places": f"Changes {said}, each at its own opacity."
                if changed else "Tick at least one place."}

    def editor_values(self) -> dict[str, Any]:
        uses = self.changed_uses() or self.selected_uses()
        return {"set#rgb": hex_text(self._now(uses[0].use_id))} if uses else {}


def palette(session: Any, most: int) -> list[str]:
    """The theme's most used colours, for a picker to offer."""
    return [hex_text(rgb) for rgb in list(colour_sets(session.committed_values))[:most]]


__all__ = ["BUCKET", "ColoursPanel", "GROUP", "PART", "PartsPanel", "SET", "USE", "palette"]
