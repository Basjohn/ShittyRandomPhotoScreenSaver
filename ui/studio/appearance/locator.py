"""Finding a theme's parts on the stage: the part under the pointer, where a chosen part is, and where what is edited is.

The preview process answers (``preview_search``); this keeps the answers for as long as they are true. A map of whose
every pixel is stays true while colours change, so it is asked for once a page and size, until a part appears, goes or
changes its shape. Pointing, and asking for a part, light it over the dimmed rest (``spotlight``). What the editor edits
is always outlined (``outline``) while the stage shows it; while it does not, the stage offers the page that does.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from ui.studio.appearance.outline import Box, part_boxes
from ui.studio.appearance.parts import COLOUR, ELSEWHERE, GRADIENT, ONLY_WHEN, PARTS, SHADOW, WINDOW_MATERIAL, resolved
from ui.studio.appearance.preview_views import REST, STATE_TITLES, preview_view
from ui.studio.appearance.spotlight import PartsMap, spotlight

#: How near the pointer must be to a part to be on it (logical px).
_REACH: Final = 3.0
#: Maps kept: every page of a view at one size, and some before it. And places.
_MOST_MAPS, _MOST_PLACES = 24, 64
#: The kinds of parts a map can name.
_PAINTED: Final = frozenset({COLOUR, GRADIENT, SHADOW, WINDOW_MATERIAL})
#: What a search is for: a map of the picture on the stage, a part to light, the place of what is edited.
MAP, LIGHT, PLACE = "map", "light", "place"


@dataclass(frozen=True, slots=True)
class _Asked:
    what: str
    parts: tuple[str, ...] = ()
    #: What the answer holds for: a map's own key, or a place's (``Locator._truth``).
    key: tuple = ()


@dataclass(frozen=True, slots=True)
class _Place:
    """Where parts are: a page ("" when none shows them), and on it."""
    view: str = ""
    page: str = ""
    state: str = REST
    boxes: tuple[Box, ...] = ()


def _kept(store: dict, key: Any, value: Any, most: int) -> None:
    store.pop(key, None)
    store[key] = value
    while len(store) > most:
        del store[next(iter(store))]


def drawn_shape(values: Mapping[str, Any], scope: str) -> tuple:
    """What of a theme's half decides which part paints a pixel: everything but the colours, and of those whether they are
    there at all."""
    shape: list[Any] = []
    for key, part in PARTS.items():
        if part.scope != scope:
            continue
        value = resolved(values, key).value
        if part.kind == COLOUR:
            shape.append(value[3] > 0)
        elif part.kind == SHADOW:
            shape.append((value["color"][3] > 0, value["blur_radius"], value["offset_x"], value["offset_y"]))
        elif part.kind == GRADIENT:
            shape.append(len(value))
        elif part.kind == WINDOW_MATERIAL:
            shape.append(value["mode"])
        else:
            shape.append(tuple(value) if isinstance(value, list) else value)
    return tuple(shape)


class Locator:
    """One Studio's searching. ``bridge`` shows what it finds (``show_spot``, ``show_outline``, ``show_offer``,
    ``set_searching``)."""

    def __init__(self, controller) -> None:
        self._c = controller
        self.picking = False
        self._maps: dict[tuple, PartsMap] = {}
        self._map: PartsMap | None = None           # the one of the picture on the stage, while picking
        self._asked: _Asked | None = None
        self._pointer: tuple[float, float] | None = None
        self._under = ""
        self._waiting_light: tuple[str, Any] | None = None      # (a view's key, the mask) until that view is shown
        self._edited: tuple[str, ...] = ()          # the parts the editor edits
        self._places: dict[tuple, _Place | None] = {}           # None: nobody could say
        self._followed: tuple | None = None         # the truth whose place the stage tells now
        self._outlined: tuple[tuple, tuple[Box, ...]] = ((), ())        # (the view's key and the stage, the boxes on it)

    # what is asked --------------------------------------------------------------------------------------------------------
    def _map_key(self, page: tuple[str, str, str] | None = None) -> tuple:
        """What a map holds for: the picture of ``page`` (view, page, state; without it the one on the stage)."""
        bridge = self._c.bridge
        page = page or (bridge.workspace_id, bridge.page_id, bridge.state_id)
        return self._c.view_key(*page), self._c.stage, drawn_shape(self._c.session.values, preview_view(page[0]).scope)

    def _ask(self, asked: _Asked, words: str = "") -> None:
        """The newest question takes the place of the one before it. ``words``: what the user waits for."""
        self._asked = asked
        self._c.bridge.set_searching(words)
        self._c.link.search(asked.parts)

    def _give_up(self) -> None:
        if self._asked is not None:
            self._asked = None
            self._c.bridge.set_searching("")
            if self._c.link is not None:
                self._c.link.stop_searching()

    # picking -----------------------------------------------------------------------------------------------------------------
    def set_picking(self, on: bool) -> None:
        self.picking = on
        self._map, self._pointer, self._under = None, None, ""
        self._waiting_light = None
        self._c.bridge.show_spot()
        self._give_up()
        if on:
            self._need_map()
        self._follow()

    def _need_map(self) -> None:
        if self._c.link is None or self._c.stage is None:
            return
        key = self._map_key()
        self._map = self._maps.get(key)
        asked = _Asked(MAP, key=key)
        if self._map is None and self._asked != asked:
            self._ask(asked, "Looking at the parts…")

    def hover(self, x: float, y: float) -> None:
        """The pointer is over this pixel of the frame."""
        self._pointer = (x, y)
        found = self._map
        if found is None:
            return
        part = found.at(x, y, _REACH * self._c.stage[2])
        if part != self._under:
            self._under = part
            self._light(found.mask(part) if part else None, PARTS[part].full_title if part else "")

    def leave(self) -> None:
        self._pointer = None
        if self._under:
            self._under = ""
            self._c.bridge.show_spot()

    def pick(self, x: float, y: float) -> str:
        """The part at a pixel ("" for none, or while the map is still being made); picking ends with one."""
        self.hover(x, y)
        part = self._under
        if part:
            self.set_picking(False)
        return part

    # showing ------------------------------------------------------------------------------------------------------------------
    def show(self, parts: tuple[str, ...]) -> None:
        """Light ``parts`` on the stage for a moment, on whichever page shows them: those of the half the stage is drawn
        with, or of the other when there are none."""
        self.set_picking(False)
        parts = self._near_half(parts)
        if parts and all(part in ELSEWHERE for part in parts):
            self._c.bridge.notify(self._nowhere(parts))
        elif self._c.link is not None and self._c.stage is not None and parts:
            self._ask(_Asked(LIGHT, parts), "Looking for it…")

    def _near_half(self, parts: tuple[str, ...]) -> tuple[str, ...]:
        scope = preview_view(self._c.bridge.workspace_id).scope
        return tuple(key for key in parts if PARTS[key].scope == scope) or parts

    def on_found(self, finding: Any) -> None:
        asked, self._asked = self._asked, None
        self._c.bridge.set_searching("")
        if asked is None:
            return
        if not finding.parts:
            if self.picking or asked.what == LIGHT:
                self.set_picking(False)
                self._c.bridge.notify("The preview could not be searched.")
            else:
                _kept(self._places, self._truth(), None, _MOST_PLACES)          # not asked again before something changed
        elif asked.what == PLACE:
            boxes = part_boxes([finding.labels > 0], self._c.stage[2]) if finding.page else ()
            place = _Place(finding.view, finding.page, finding.state, boxes)
            _kept(self._places, asked.key, place, _MOST_PLACES)
            # Known there too, when that page is opened; not of several parts, which only a map tells apart.
            if boxes and len(asked.parts) == 1:
                there = self._map_key((place.view, place.page, place.state))
                _kept(self._places, (asked.key[0], there), place, _MOST_PLACES)
        elif asked.what == LIGHT:
            self._on_light_found(asked.parts, finding)
        else:
            _kept(self._maps, asked.key, PartsMap(finding.labels, finding.parts), _MOST_MAPS)
            if self.picking:
                self._need_map()                                # the theme changed its shape meanwhile
                if self._pointer is not None:
                    self.hover(*self._pointer)
        self._follow()

    def _on_light_found(self, parts: tuple[str, ...], finding: Any) -> None:
        if not finding.page:
            self._c.bridge.notify(self._nowhere(parts))
            return
        self._waiting_light = (self._c.view_key(finding.view, finding.page, finding.state), finding.labels > 0)
        self._c.bridge.open_page(finding.view, finding.page, finding.state)
        self.on_shown(self._c.shown_key)

    # what is edited -----------------------------------------------------------------------------------------------------------
    def choose(self, parts: tuple[str, ...]) -> None:
        """The editor edits ``parts`` now (none: nothing is chosen)."""
        if parts != self._edited:
            self._edited = parts
            self._outline_nothing()
            self._follow()

    def settle(self) -> None:
        """No gesture is in hand: a part may have got another shape."""
        self._follow()

    def _truth(self) -> tuple:
        """What a place holds for: the parts, the picture they are looked for from and the theme's shape in it."""
        return self._edited, self._map_key()

    def _outline_nothing(self) -> None:
        self._followed, self._outlined = None, ((), ())
        self._c.bridge.show_outline(())
        self._c.bridge.show_offer()

    def _follow(self) -> None:
        """Have the stage tell where what is edited is, unless it does."""
        if not self._edited or self.picking:
            self._outline_nothing()
            return
        if self._c.link is None or self._c.stage is None:
            return
        truth = self._truth()
        if truth == self._followed or self._asked is not None and (
                self._asked.what == LIGHT or self._asked.key in (truth, truth[1])):
            return                                              # told, being looked for, or in turn after what was asked
        parts = self._near_half(self._edited)
        if truth not in self._places:
            known = self._maps.get(truth[1])
            if known is None and any(PARTS[key].kind in _PAINTED for key in parts):
                self._ask(_Asked(MAP, key=truth[1]))            # it answers for every other part of this picture too
                return
            boxes = part_boxes(known.masks(parts), self._c.stage[2]) if known is not None else ()
            if boxes:
                bridge = self._c.bridge
                place = _Place(bridge.workspace_id, bridge.page_id, bridge.state_id, boxes)
            elif all(part in ELSEWHERE for part in parts):
                place = _Place()
            else:
                self._ask(_Asked(PLACE, parts, truth))
                return
            _kept(self._places, truth, place, _MOST_PLACES)
        self._tell(truth, self._places[truth])

    def _tell(self, truth: tuple, place: _Place | None) -> None:
        self._followed, self._outlined = truth, ((), ())
        bridge = self._c.bridge
        here = bridge.workspace_id, bridge.page_id, bridge.state_id
        if place is None:
            bridge.show_offer()
        elif not place.page:
            bridge.show_offer(self._nowhere(self._near_half(self._edited)))
        elif (place.view, place.page, place.state) != here:
            view = preview_view(place.view)
            title = [view.page(place.page).title]
            if place.view != here[0]:
                title.insert(0, view.title)
            if place.state != here[2]:
                title.append(STATE_TITLES[place.state])
            bridge.show_offer(f"{self._called(self._edited)} is not on this page.", f"Show {', '.join(title)}",
                              (place.view, place.page, place.state))
        else:
            bridge.show_offer()
            self._outlined = (truth[1][:2], place.boxes)
        self._show_outline()

    def _show_outline(self) -> None:
        """The boxes, while the picture they are of is the one on the stage."""
        where, boxes = self._outlined
        self._c.bridge.show_outline(boxes if where == (self._c.shown_key, self._c.stage) else ())

    @staticmethod
    def _called(parts: tuple[str, ...]) -> str:
        return PARTS[parts[0]].full_title if len(parts) == 1 else "This colour"

    @classmethod
    def _nowhere(cls, parts: tuple[str, ...]) -> str:
        what = cls._called(parts)
        when = {next((when for end, when in ONLY_WHEN.items() if part.endswith(end)), "") for part in parts}
        if len(when) == 1 and "" not in when:
            return f"{what} shows only {when.pop()}."
        places = {ELSEWHERE.get(part, "") for part in parts} - {""}
        return f"{what} shows {' and '.join(sorted(places))}." if places else f"{what} does not show on any of these pages."

    # what happens on the stage ---------------------------------------------------------------------------------------------------
    def on_changed(self) -> None:
        """Another view, size or theme was asked for: what is lit belongs to the picture before it."""
        self._map, self._under = None, ""
        if self._waiting_light is None or self._waiting_light[0] != self._c.wanted_key():
            self._waiting_light = None
            self._c.bridge.show_spot()
        if self.picking:
            self._need_map()
        if self._outlined[0] and self._outlined[0] != (self._c.wanted_key(), self._c.stage):
            self._outline_nothing()
        if not self._c.session.gesture_active:                  # while one goes on the outline stays where it is
            self._follow()

    def on_shown(self, key: str) -> None:
        """The stage shows the view ``key``."""
        if self._waiting_light is not None and self._waiting_light[0] == key:
            (_key, mask), self._waiting_light = self._waiting_light, None
            self._light(mask, "", passing=True)
        elif self.picking and self._pointer is not None and not self._under:
            self.hover(*self._pointer)
        self._show_outline()

    def _light(self, mask: Any, title: str, *, passing: bool = False) -> None:
        bridge = self._c.bridge
        if mask is None:
            bridge.show_spot()
            return
        picture = spotlight(mask, self._c.stage[2], bridge.theme.get("stageMark", "#ffffff"))
        bridge.show_spot({"source": self._c.lights.publish(picture), "title": title, "passing": passing})


__all__ = ["Locator", "drawn_shape"]
