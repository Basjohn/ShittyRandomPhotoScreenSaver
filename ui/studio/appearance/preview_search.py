"""Which part of a theme is where on the stage, found by drawing it. Qt-free; runs in the preview process.

Nothing states which role paints which pixel: the product's own surfaces decide that, so they are asked. ``draw`` gives a
view with other values than the draft's to its surface, ends its turn (``yield``: the surface lays itself out, and a
request that arrived is never kept waiting) and returns the pixels; both searches are such generators too.

* ``map_parts`` names the topmost part of every pixel at once. Every part of the view is drawn in four pictures, in each in
  one of the six colours that have a channel full and one empty: a pixel's colours through the pictures spell the word of
  what paints it. Two words differ in two pictures at least and none is one colour four times, so a pixel that is nobody's
  hardly ever spells one: not a photograph's, which stays as it is, nor an edge's, which is some of both its sides.
* ``find_parts`` draws the parts asked for unmistakably different: what changes is where they are, whatever kind of
  value they have.
"""
from __future__ import annotations

from collections.abc import Callable, Generator, Mapping, Sequence
from itertools import product
from typing import Any, Final

import numpy as np

from ui.appearance_roles import BIAS, CORNERS, FLAG, MATERIAL, TONE
from ui.settings_theme_spec import TINTED_BACKDROP_MODES
from ui.studio.appearance.draft import ROLES, split_key
from ui.studio.appearance.parts import COLOUR, GRADIENT, PARTS, SHADOW, WINDOW_MATERIAL, resolved

Turns = Generator[None, None, Any]
Draw = Callable[[Any, Mapping[str, Any]], Turns]                # (view request, draft values) -> rows of RGBA

_PICTURES: Final = 4
#: The six colours, a bit a channel.
_COLOURS: Final = range(1, 7)
#: A picture's channels are read between its own darkest and lightest one, for the product may lighten a colour or lay it
#: on thinly; below this range (of 255) it shows no colour.
_FLAT: Final = 40
#: How far from the middle of the range a channel must be to be full or empty, a share of it.
_CLEAR: Final = 0.18
#: What paints a pixel does so as strongly in every picture: the least range of the four, a share of the greatest.
_EVEN: Final = 0.6


def _code_words() -> tuple[int, ...]:
    """Every usable word, three bits a picture: any three colours, and a fourth that says what they add up to."""
    words = []
    for first, second, third in product(range(6), repeat=3):
        colours = [_COLOURS[at] for at in (first, second, third, (first + second + third) % 6)]
        if len(set(colours)) > 1:
            words.append(sum(colour << 3 * picture for picture, colour in enumerate(colours)))
    return tuple(words)


CODE_WORDS: Final = _code_words()           # few enough for a label map of one byte a pixel, where 0 is nobody's
#: A pixel changed when a channel moved by more than this; a part is seen from this many such pixels on.
_CHANGED, _SEEN = 6, 6


# the map ---------------------------------------------------------------------------------------------------------------------

#: Settings' lowest layer. The window's material is drawn as this one where the theme leaves it clear.
_GLASS: Final = "settings.colors.window.dialog_glass"


def _painted(key: str, value: Any, colour: Sequence[int]) -> Any:
    """``value`` with its colours plain ``colour`` and solid, or None for a part that paints nothing now."""
    kind = PARTS[key].kind
    if kind == COLOUR:
        return [*colour, 255] if value[3] else None
    if kind == SHADOW:
        return {**value, "color": [*colour, 255]} if value["color"][3] else None
    if kind == GRADIENT:
        return [[position, [*colour, 255]] for position, _stop in value]
    return None


def _plainer(key: str) -> Any:
    """What a part that has no colour is set to for the pictures, so that the others' stay what they are: no material (a
    dense one leaves the surfaces over it nothing to paint), no backing behind text, as dense as it goes. None for one
    that says where something is."""
    part = PARTS[key]
    if part.kind == WINDOW_MATERIAL:
        return {"mode": "off", "tint": [0, 0, 0, 0]}
    if key == "settings.roles.window.opacity":
        return 0.0                                          # with no material this is what leaves every colour alone
    role = ROLES[split_key(key)[0]][split_key(key)[1]]
    if part.kind == FLAG:
        return False if key.endswith(".guard") else None
    return {MATERIAL: "normal", BIAS: role.high}.get(part.kind)


def _read(pixels: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(the three bits a coded picture's pixel shows, whether it shows them clearly, between which range)."""
    channels = [pixels[:, :, channel].astype(np.float32) for channel in range(3)]
    low = np.minimum(np.minimum(channels[0], channels[1]), channels[2])
    span = np.maximum(np.maximum(channels[0], channels[1]), channels[2]) - low
    bits, clearly = np.zeros(span.shape, np.uint16), span >= _FLAT
    middle, clear = low + span * 0.5, span * _CLEAR
    for at, channel in enumerate(channels):
        channel -= middle
        bits |= (channel > 0).astype(np.uint16) << at
        clearly &= np.abs(channel) >= clear
    return bits, clearly, span


def map_parts(draw: Draw, request: Any, values: Mapping[str, Any], scope: str) -> Turns:
    """Returns (labels, keys): ``labels[y, x]`` is 0, or n for ``keys[n - 1]``."""
    now = {key: resolved(values, key).value for key, part in PARTS.items() if part.scope == scope}
    material = next((key for key, value in now.items() if PARTS[key].kind == WINDOW_MATERIAL and not now[_GLASS][3]
                     and value["mode"] in TINTED_BACKDROP_MODES), "")
    keys = tuple(key for key, value in now.items() if key == material or _painted(key, value, (0, 0, 0)) is not None)
    assert len(keys) <= len(CODE_WORDS)
    plain = {key: value for key, part in PARTS.items() if part.scope == scope
             and (part.kind == WINDOW_MATERIAL or split_key(key)[0] in ROLES) and (value := _plainer(key)) is not None}
    word, clear, least, most = 0, True, np.inf, 0.0
    for picture in range(_PICTURES):
        coded = {}
        for at, key in enumerate(keys):
            colour = [255 * (CODE_WORDS[at] >> 3 * picture + channel & 1) for channel in range(3)]
            coded.update({_GLASS: [*colour, 255]} if key == material else {key: _painted(key, now[key], colour)})
        bits, clearly, span = _read((yield from draw(request, {**values, **plain, **coded})))
        word, clear = word | bits << 3 * picture, clear & clearly
        least, most = np.minimum(least, span), np.maximum(most, span)
    label = np.zeros(1 << 3 * _PICTURES, np.uint8)
    label[list(CODE_WORDS[:len(keys)])] = range(1, len(keys) + 1)
    return np.where(clear & (least >= most * _EVEN), label[word], 0).astype(np.uint8), keys


# where parts are --------------------------------------------------------------------------------------------------------------

def _loud(key: str, value: Any) -> list[Any]:
    """Values of ``key`` that nobody can miss beside ``value``: the first that changes the picture is enough."""
    part = PARTS[key]
    kind = part.kind
    colours = [[255, 0, 170, 255], [0, 255, 90, 255]]
    if kind == COLOUR:
        return colours
    if kind == SHADOW:
        moved = {name: value[name] or 3.0 for name in ("offset_x", "offset_y")}
        return [{**value, **moved, "color": colour} for colour in colours]
    if kind == GRADIENT:
        return [[[position, colour] for position, _stop in value] for colour in colours]
    if kind == WINDOW_MATERIAL:
        return [{"mode": "acrylic", "tint": colour} for colour in colours]
    role = ROLES[split_key(key)[0]][split_key(key)[1]]
    if kind == FLAG:
        return [not value]
    if kind == TONE:
        return [word for word in ("light", "dark", "auto") if word != value]
    if kind == MATERIAL:
        return [name for name in ("smoked", "normal") if name != value]
    low, high = float(role.low), float(role.high)
    if kind == CORNERS:
        return [[end] * 4 for end in sorted((low, high), key=lambda end: -abs(end - sum(value) / 4))]
    return sorted((low, high), key=lambda end: -abs(end - value))


def _changes(before: np.ndarray, after: np.ndarray) -> np.ndarray:
    return np.abs(after[:, :, :3].astype(np.int16) - before[:, :, :3]).max(axis=2) > _CHANGED


def find_parts(draw: Draw, requests: Sequence[Any], values: Mapping[str, Any], keys: Sequence[str], *, on_stage: Any
               ) -> Turns:
    """Returns (request, mask) of the first of ``requests`` that shows any of ``keys``; (None, None) when none does. A
    page that is not ``on_stage`` is drawn once before it is looked at: it may still be laying itself out."""
    each = [_loud(key, resolved(values, key).value) for key in keys]
    louder = [{key: loud[min(turn, len(loud) - 1)] for key, loud in zip(keys, each)} for turn in range(max(map(len, each)))]
    for request in requests:
        if request is not on_stage:
            yield from draw(request, values)
        still = yield from draw(request, values)
        for loud in louder:
            changed = _changes(still, (yield from draw(request, {**values, **loud})))
            if int(changed.sum()) < _SEEN:
                continue
            # What moves by itself (a card that hides after a while) is not the part.
            changed &= ~_changes(still, (yield from draw(request, values)))
            if int(changed.sum()) >= _SEEN:
                return request, changed
    return None, None


__all__ = ["CODE_WORDS", "find_parts", "map_parts"]
