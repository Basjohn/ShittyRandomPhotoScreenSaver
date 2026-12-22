"""The colours a theme itself says, and where: what changes when one colour is changed everywhere at once. Qt-free.

A **use** is one authored colour value: a colour role, a shadow's colour, a gradient's stop, the window material's tint.
A **set** is every use with the same red, green and blue; each use keeps its own opacity. A part that inherits is no use:
it follows its parent.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from ui.studio.appearance.draft import BACKDROP
from ui.studio.appearance.parts import COLOUR, GRADIENT, PARTS, SHADOW, Part

Rgb = tuple[int, int, int]
Path = tuple


@dataclass(frozen=True, slots=True)
class ColourUse:
    part: Part
    path: Path                      # where the colour is in the draft (``ui.studio.session``)
    rgba: tuple[int, int, int, int]

    @property
    def use_id(self) -> str:
        return "#".join(str(step) for step in self.path)

    @property
    def rgb(self) -> Rgb:
        return self.rgba[:3]

    @property
    def title(self) -> str:
        if self.part.kind == GRADIENT:
            return f"{self.part.full_title}, Stop {self.path[1] + 1}"
        if self.part.key == BACKDROP:
            return f"{self.part.group}: Material Tint"
        return self.part.full_title


def _places(part: Part, value: Any) -> Iterable[tuple[Path, Any]]:
    if part.kind == COLOUR:
        yield (part.key,), value
    elif part.kind == SHADOW:
        yield (part.key, "color"), value["color"]
    elif part.kind == GRADIENT:
        for index, (_position, colour) in enumerate(value):
            yield (part.key, index, 1), colour
    elif part.key == BACKDROP:
        yield (part.key, "tint"), value["tint"]


_COLOURED: Final = tuple(part for part in PARTS.values() if part.kind in (COLOUR, SHADOW, GRADIENT) or part.key == BACKDROP)


def colour_uses(values: Mapping[str, Any]) -> list[ColourUse]:
    """Every colour the draft says itself, in the order its parts are listed."""
    return [ColourUse(part, path, tuple(colour)) for part in _COLOURED if values[part.key] is not None
            for path, colour in _places(part, values[part.key])]


def colour_sets(values: Mapping[str, Any]) -> dict[Rgb, tuple[ColourUse, ...]]:
    """The draft's colours, the most used first; each with its uses."""
    found: dict[Rgb, list[ColourUse]] = {}
    for use in colour_uses(values):
        found.setdefault(use.rgb, []).append(use)
    return {rgb: tuple(uses) for rgb, uses in sorted(found.items(), key=lambda item: -len(item[1]))}


def recoloured(uses: Iterable[ColourUse], rgb: Iterable[int]) -> dict[Path, list[int]]:
    """The edits that give every one of ``uses`` the colour ``rgb``, each with the opacity it had."""
    red, green, blue = rgb
    return {use.path: [red, green, blue, use.rgba[3]] for use in uses}


__all__ = ["ColourUse", "Rgb", "colour_sets", "colour_uses", "recoloured"]
