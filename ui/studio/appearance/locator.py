"""Finding a theme's parts on the stage, both ways: the part under the pointer, and where a chosen part is.

The preview process answers (``preview_search``); this keeps the answers for as long as they are true. A map of whose
every pixel is stays true while colours change, so it is asked for once a page and size, until a part appears, goes or
changes its shape. What was found is shown by a light over the stage (``spotlight``).
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from ui.studio.appearance.parts import COLOUR, ELSEWHERE, GRADIENT, ONLY_WHEN, PARTS, SHADOW, WINDOW_MATERIAL, resolved
from ui.studio.appearance.preview_views import VIEWS, preview_view
from ui.studio.appearance.spotlight import PartsMap, spotlight

#: How near the pointer must be to a part to be on it (logical px).
_REACH: Final = 3.0
#: Maps kept: every page of a view at one size, and some before it.
_MOST_MAPS: Final = 24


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
    """One Studio's searching. ``bridge`` shows what it finds (``show_spot``, ``set_searching``)."""

    def __init__(self, controller) -> None:
        self._c = controller
        self.picking = False
        self._maps: dict[tuple, PartsMap] = {}
        self._map: PartsMap | None = None           # the one of the picture on the stage, while picking
        self._asked: tuple | None = None            # the map that was asked for, or ("parts", keys)
        self._pointer: tuple[float, float] | None = None
        self._under = ""
        self._waiting_light: tuple[str, Any] | None = None      # (a view's key, the mask) until that view is shown

    # what is asked --------------------------------------------------------------------------------------------------------
    def _map_key(self) -> tuple:
        scope = preview_view(self._c.bridge.workspace_id).scope
        return self._c.wanted_key(), self._c.stage, drawn_shape(self._c.session.values, scope)

    def _ask(self, what: tuple, parts: tuple[str, ...], words: str) -> None:
        self._asked = what
        self._c.bridge.set_searching(words)
        self._c.link.search(parts)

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

    def _need_map(self) -> None:
        if self._c.link is None or self._c.stage is None:
            return
        key = self._map_key()
        self._map = self._maps.get(key)
        if self._map is None and self._asked != key:
            self._ask(key, (), "Looking at the parts…")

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
        scope = preview_view(self._c.bridge.workspace_id).scope
        parts = tuple(key for key in parts if PARTS[key].scope == scope) or parts
        if parts and all(part in ELSEWHERE for part in parts):
            self._c.bridge.notify(self._nowhere(parts))
            return
        if self._c.link is not None and self._c.stage is not None and parts:
            self._ask(("parts", parts), parts, "Looking for it…")

    def on_found(self, finding: Any) -> None:
        asked, self._asked = self._asked, None
        bridge = self._c.bridge
        bridge.set_searching("")
        if asked is None:
            return
        if not finding.parts:
            self.set_picking(False)
            bridge.notify("The preview could not be searched.")
            return
        if asked[0] == "parts":
            if not finding.page:
                bridge.notify(self._nowhere(asked[1]))
                return
            view = next(view for view in VIEWS if view.view_id == finding.view)
            self._waiting_light = (self._c.view_key(view.view_id, finding.page, finding.state), finding.labels > 0)
            bridge.open_page(view.view_id, finding.page, finding.state)
            self.on_shown(self._c.shown_key)
            return
        self._maps.pop(asked, None)
        self._maps[asked] = PartsMap(finding.labels, finding.parts)
        while len(self._maps) > _MOST_MAPS:
            del self._maps[next(iter(self._maps))]
        if self.picking:
            self._need_map()                                    # the theme changed its shape meanwhile
            if self._pointer is not None:
                self.hover(*self._pointer)

    @staticmethod
    def _nowhere(parts: tuple[str, ...]) -> str:
        what = PARTS[parts[0]].full_title if len(parts) == 1 else "This colour"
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

    def on_shown(self, key: str) -> None:
        """The stage shows the view ``key``."""
        if self._waiting_light is not None and self._waiting_light[0] == key:
            (_key, mask), self._waiting_light = self._waiting_light, None
            self._light(mask, "", passing=True)
        elif self.picking and self._pointer is not None and not self._under:
            self.hover(*self._pointer)

    def _light(self, mask: Any, title: str, *, passing: bool = False) -> None:
        bridge = self._c.bridge
        if mask is None:
            bridge.show_spot()
            return
        picture = spotlight(mask, self._c.stage[2], bridge.theme.get("accent", "#ffffff"))
        bridge.show_spot({"source": self._c.lights.publish(picture), "title": title, "passing": passing})


__all__ = ["Locator", "drawn_shape"]
