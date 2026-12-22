"""How one part of a theme is edited: its controls, what they show and what an edit makes of its value. Qt-free.

A part's value is edited whole: a control changes its own piece of the value the part has now, which for an inheriting
part is the inherited one, so the first touch makes the part say that value itself with one piece changed. The control
rows are those the shared Studio controls read (``ui/studio/qml``: ``ScalarRow``, ``SwitchRow``, ``ChoiceRow``,
``GradientRow``); their ids are ``<part's key>#<piece>``.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

from rendering.quick.widgets.surface_material import SURFACE_MATERIAL_LABELS, SURFACE_MATERIALS
from ui.appearance_roles import BIAS, CORNERS, FLAG, FRACTION, INHERIT_MATERIAL, LENGTH, MATERIAL, TONE
from ui.settings_theme_spec import NATIVE_BACKDROP_MODES, TINTED_BACKDROP_MODES
from ui.studio.appearance.draft import ROLES, split_key
from ui.studio.appearance.parts import COLOUR, GRADIENT, SHADOW, WINDOW_MATERIAL, Part

_WINDOW_MATERIALS: Final[Mapping[str, str]] = {
    "off": "Off", **{mode: SURFACE_MATERIAL_LABELS[mode] for mode in SURFACE_MATERIALS if mode in NATIVE_BACKDROP_MODES}}
_TONES: Final[Mapping[str, str]] = {"auto": "Automatic", "light": "Light", "dark": "Dark"}
_CORNERS: Final = ("Top Left", "Top Right", "Bottom Right", "Bottom Left")
GRADIENT_STOPS_MOST: Final = 6


def hex_text(colour: Sequence[int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*colour[:3])


def argb_text(colour: Sequence[int]) -> str:
    return "#{:02x}{:02x}{:02x}{:02x}".format(colour[3], *colour[:3])


def parse_hex(text: str) -> tuple[int, int, int]:
    digits = str(text).strip().lstrip("#")
    if len(digits) == 3:
        digits = "".join(digit * 2 for digit in digits)
    if len(digits) != 6:
        raise ValueError("a colour is six hexadecimal digits, as in #1A2B3C")
    return tuple(int(digits[at:at + 2], 16) for at in (0, 2, 4))


def _number(piece: str, label: str, low: float, high: float, *, scale: float = 1.0, decimals: int = 0, units: str = "",
            integer: bool = False, tip: str = "") -> dict[str, Any]:
    return {"piece": piece, "control": "scalar", "label": label, "min": low, "max": high, "integer": integer,
            "shownScale": scale, "decimals": decimals, "units": units, "tooltip": tip}


def _choice(piece: str, label: str, choices: Mapping[str, str], tip: str = "") -> dict[str, Any]:
    return {"piece": piece, "control": "choice", "label": label, "tooltip": tip, "choices": list(choices.values()),
            "stored": list(choices)}


_OPACITY: Final = _number("alpha", "Opacity", 0, 255, scale=100 / 255, units="%", integer=True)


def _materials(part: Part) -> dict[str, str]:
    own = {name: SURFACE_MATERIAL_LABELS[name] for name in SURFACE_MATERIALS}
    if _role(part).default != INHERIT_MATERIAL:
        return own
    return {INHERIT_MATERIAL: "As Its Card", **own}


def _role(part: Part):
    kind, role = split_key(part.key)
    return ROLES[kind][role]


def controls(part: Part, value: Any) -> list[dict[str, Any]]:
    """The rows that edit ``part`` when it has ``value`` (a colour's own picker is not a row)."""
    kind = part.kind
    if kind == COLOUR:
        return [_OPACITY]
    if kind == SHADOW:
        return [
            {**_OPACITY, "label": "Strength"},
            _number("blur_radius", "Blur", 0, 60, units=" px"),
            _number("offset_x", "Across", -24, 24, decimals=1, units=" px"),
            _number("offset_y", "Down", -24, 24, decimals=1, units=" px"),
            _number("disabled_alpha_scale", "When Disabled", 0, 1, scale=100, units="%",
                    tip="How much of the shadow is left under a control that is switched off."),
        ]
    if kind == GRADIENT:
        return []
    if kind == WINDOW_MATERIAL:
        rows = [_choice("mode", "Material", _WINDOW_MATERIALS)]
        return rows + [{**_OPACITY, "label": "Tint Strength", "min": 1}] if value["mode"] in TINTED_BACKDROP_MODES else rows
    role = _role(part)
    if kind == BIAS:
        return [_number("number", part.title, role.low, role.high, scale=100, units="%",
                        tip="Above zero is denser, below zero is clearer.")]
    if kind == FRACTION:
        return [_number("number", part.title, role.low, role.high, scale=100, units="%")]
    if kind == LENGTH:
        return [_number("number", part.title, role.low, role.high, decimals=1, units=" px")]
    if kind == CORNERS:
        rows = [_number("all", "All Corners", role.low, role.high, units=" px")]
        return rows + [_number(str(at), name, role.low, role.high, units=" px") for at, name in enumerate(_CORNERS)]
    if kind == FLAG:
        return [_choice("flag", part.title, _flag_words(part))]
    if kind == TONE:
        return [_choice("word", part.title, _TONES)]
    assert kind == MATERIAL
    return [_choice("word", part.title, _materials(part))]


def _flag_words(part: Part) -> dict[Any, str]:
    return {True: "Shown", False: "Hidden"} if part.key.endswith("border.shown") else {True: "On", False: "Off"}


def _colour_of(part: Part, value: Any) -> list[int] | None:
    """The one colour of ``value`` its picker edits; None where it has none, or several."""
    if part.kind == COLOUR:
        return value
    if part.kind == SHADOW:
        return value["color"]
    if part.kind == WINDOW_MATERIAL and value["mode"] in TINTED_BACKDROP_MODES:
        return value["tint"]
    return None


def has_picker(part: Part, value: Any) -> bool:
    return _colour_of(part, value) is not None


def shown(part: Part, value: Any) -> dict[str, Any]:
    """Every control's value, by piece: numbers, a choice's words, a gradient's stops, the picker's colour (``rgb``)."""
    found: dict[str, Any] = {}
    colour = _colour_of(part, value)
    if colour is not None:
        found.update(rgb=hex_text(colour), alpha=colour[3])
    if part.kind == SHADOW:
        found.update({piece: value[piece] for piece in ("blur_radius", "offset_x", "offset_y", "disabled_alpha_scale")})
    elif part.kind == GRADIENT:
        found["stops"] = [{"pos": position, "hex": hex_text(stop)} for position, stop in value]
    elif part.kind == WINDOW_MATERIAL:
        found["mode"] = _WINDOW_MATERIALS[value["mode"]]
    elif part.kind in (BIAS, FRACTION, LENGTH):
        found["number"] = value
    elif part.kind == CORNERS:
        found.update({"all": max(value), **{str(at): radius for at, radius in enumerate(value)}})
    elif part.kind == FLAG:
        found["flag"] = _flag_words(part)[value]
    elif part.kind == TONE:
        found["word"] = _TONES[value]
    elif part.kind == MATERIAL:
        found["word"] = _materials(part)[value]
    return found


def edited(part: Part, value: Any, piece: str, new: Any) -> Any:
    """``value`` after the control of ``piece`` was set to ``new``: what the control shows, not what is stored."""
    if piece in ("rgb", "alpha"):
        old = _colour_of(part, value)
        if old is None:
            raise ValueError(f"{part.title} has no colour to set")
        colour = [*parse_hex(new), old[3]] if piece == "rgb" else [*old[:3], int(round(float(new)))]
        if part.kind == COLOUR:
            return colour
        return {**value, ("color" if part.kind == SHADOW else "tint"): colour}
    if part.kind == SHADOW:
        return {**value, piece: float(new)}
    if part.kind == GRADIENT:
        # A new stop takes the opacity of the one it was put beside; one that was there keeps its own.
        opacity = [stop[3] for _position, stop in value]
        return [[float(node["pos"]), [*parse_hex(node["hex"]),
                                      opacity[node["from"]] if node["from"] >= 0 else opacity[min(at, len(opacity) - 1)]]]
                for at, node in enumerate(new)]
    if part.kind == WINDOW_MATERIAL:
        return {**value, "mode": _stored(_WINDOW_MATERIALS, new)}
    if part.kind == CORNERS:
        radii = [float(new)] * 4 if piece == "all" else list(value)
        if piece != "all":
            radii[int(piece)] = float(new)
        return radii
    if part.kind == FLAG:
        return _stored(_flag_words(part), new)
    if part.kind == TONE:
        return _stored(_TONES, new)
    if part.kind == MATERIAL:
        return _stored(_materials(part), new)
    return float(new)


def _stored(words: Mapping[Any, str], shown_word: str) -> Any:
    for stored, word in words.items():
        if word == shown_word:
            return stored
    raise ValueError(f"there is no choice {shown_word!r}")


def swatches(part: Part, value: Any) -> list[str]:
    """The colours that stand for ``value`` in a list, each with its opacity."""
    if part.kind == GRADIENT:
        return [argb_text(stop) for _position, stop in value]
    colour = _colour_of(part, value)
    return [argb_text(colour)] if colour is not None else []


def _px(value: float) -> str:
    return f"{value:g}"


def summary(part: Part, value: Any) -> str:
    """``value`` in a few characters."""
    kind = part.kind
    if kind == COLOUR:
        share = round(value[3] * 100 / 255)
        return hex_text(value).upper() + (f"  {share}%" if value[3] != 255 else "")
    if kind == SHADOW:
        return f"{_px(value['blur_radius'])} px Blur"
    if kind == GRADIENT:
        return f"{len(value)} Stops"
    if kind == CORNERS:
        return " / ".join(_px(radius) for radius in (value[:1] if len(set(value)) == 1 else value)) + " px"
    if kind == LENGTH:
        return f"{_px(round(value, 1))} px"
    if kind == BIAS:
        return f"{round(value * 100):+d}%" if round(value * 100) else "0%"
    if kind == FRACTION:
        return f"{round(value * 100)}%"
    pieces = shown(part, value)
    return next(pieces[piece] for piece in ("mode", "flag", "word") if piece in pieces)


__all__ = ["GRADIENT_STOPS_MOST", "argb_text", "controls", "edited", "has_picker", "hex_text", "parse_hex", "shown",
           "summary", "swatches"]
