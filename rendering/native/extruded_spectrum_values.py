"""Extruded Spectrum's native values (Current_Plan.md N5.3, "The port, Extruded Spectrum first": worker record and
settings): every member of the bar program's pass block (``extruded_spectrum_program.EXTRUDED_BLOCK``, the Python
program ``bars``) as the Python renderer sets it (``QuickExtrudedSpectrumRenderer.render``), split by what decides it:

- ``state_values``: what follows the frame (the bar count, the hue drift's phase, Mirror Faces' strength as the
  wallpaper's fade-in leaves it and the crossfade's blend), the route's record
  (``core.visualizer_engine.extruded_spectrum_native_schema``), each member named for the program (``member_name``),
  plus the record's own fields (the bars' std430 rows in draw order, the skip ``drawn``);
- ``settings_values``: what the Settings and the card decide (every other member), the route's settings, read once per
  change of a parameter they read, of the card, of the bar count or of the bar colours (``settings``).

The member the renderer flips between draws (``VARIANT_MEMBERS``: ``uPass``) is neither: each native pass is compiled
with its own value. ``uTargetSize`` (the scene target's allocation, for ``fragPixel``) is the core's ``u_target_px``
natively (``DROPPED_MEMBERS``), and ``uBackdropMap`` is the window's viewport the wallpaper spans, (x, y, width,
height) in the oriented frame's pixels: the native fragment reaches the window's pixel through the core's
``u_window_from_target_x/y`` where Python adds the target's origin (``rendering.native.extruded_spectrum_shaders``).

The arithmetic is the renderer's own: its ``_scene`` (the layout, the view and the fit) is called on the card's frame,
and its module's helpers are called, never copied. The cast shadow is never drawn (``EXTRUDED_CAST_SHADOW_AVAILABLE``
is False), so its members are the zeros Python's block packs for members never set.

Mirror Faces' wallpaper environment (``BackdropEnvironment``: two slots, the new wallpaper crossfading from the old
over the bringing transition's duration or 2 s on the logical clock, the first fading in from no reflection) has a
history, held per drawn item as Python's renderer holds it (``Reflection``), stepped on the frames Python's would draw.
"""
from __future__ import annotations

from typing import Any

#: The Python program (``QuickExtrudedSpectrumRenderer._initialize``'s ``bars``).
PROGRAM = "bars"
#: The per-draw flip, a compile-time constant of each native pass (never a record or settings value).
VARIANT_MEMBERS = frozenset({"uPass"})
#: Python's members the native block does not hold: the scene target's allocation is the core's ``u_target_px``.
DROPPED_MEMBERS = frozenset({"uTargetSize"})
#: The members the frame decides (the record's): every other member is a setting.
STATE_MEMBERS = frozenset({"uBarCount", "uHueShift", "uMirror", "uBackdropBlend"})
#: A bar's std430 record (level, peak, bar index; ``extruded_bar_records``).
BAR_FLOATS = 3
_NUMBERS = {"float": 1, "int": 1, "uint": 1, "bool": 1, "vec2": 2, "vec3": 3, "vec4": 4, "mat3": 9, "mat4": 16}


def max_bars() -> int:
    from rendering.gl_programs.spectrum_options import SPECTRUM_MAX_BARS

    return int(SPECTRUM_MAX_BARS)


def block_layout():
    """The bar program's pass block (``ExtrudedSpectrum``)."""
    from rendering.gl_programs.extruded_spectrum_program import EXTRUDED_BLOCK

    return EXTRUDED_BLOCK


def member_name(member: str) -> str:
    """A block member's name in the native text, the record or settings field that fills it
    (``member_name("uField")`` -> ``bars_u_field``; the rule's owner is Waveform's, as Extruded Bubble's)."""
    from rendering.native.extruded_bubble_shaders import member_name as named

    return named(PROGRAM, member)


def member_type(glsl_type: str) -> tuple[str, int]:
    """(element type, elements) of a block member's GLSL type."""
    if "[" in glsl_type:
        base, count = glsl_type[:-1].split("[")
        return base, int(count)
    return glsl_type, 1


def member_numbers(glsl_type: str) -> int:
    base, count = member_type(glsl_type)
    return _NUMBERS[base] * count


def block_members() -> dict[str, str]:
    """The block's members (unprefixed) -> GLSL type: the core's own, the variant and the dropped left out."""
    from rendering.native.mode import MODE_CORE_MEMBERS

    return {name: kind for name, kind in block_layout().fields
            if name not in MODE_CORE_MEMBERS and name not in VARIANT_MEMBERS and name not in DROPPED_MEMBERS}


def state_fields() -> tuple[tuple[str, str, str], ...]:
    """(record field, program, member) of every state member, in block order."""
    return tuple((member_name(m), PROGRAM, m) for m in block_members() if m in STATE_MEMBERS)


# ------------------------------------------------------------------------------------------------- the card

def card_geometry(presentation: Any, viewport: tuple[int, int, int, int] | None = None) -> dict:
    """What the card decides of the frame, from the render node's frame for ``presentation`` (``drawn_card_frame``
    in ``viewport``, the window's device pixels; default the smallest holding the card) oriented as the renderer
    orients it: the oriented content's logical rect, the logical viewport extent and the uniform visual scale (the
    renderer's layout reads), and the oriented frame's viewport (Mirror Faces' wallpaper map)."""
    from rendering.quick.scene3d.frame import orient_visualizer_scene_frame
    from rendering.quick.visualizer.framed_view import drawn_card_frame

    frame = orient_visualizer_scene_frame(drawn_card_frame(presentation, viewport=viewport))
    oriented = frame.snapshot.presentation
    return {"content": tuple(float(v) for v in frame.logical_content_rect),
            "extent": tuple(float(v) for v in oriented.logical_viewport_extent),
            "scale": float(oriented.uniform_visual_scale),
            "expanded_display": bool(oriented.expanded_display),
            "viewport": tuple(int(v) for v in frame.viewport)}


def _geometry_key(geometry: dict) -> tuple:
    return tuple(sorted(geometry.items()))


def _scene_key(geometry: dict) -> tuple:
    """What the renderer's ``_scene`` reads of the card (the viewport is the wallpaper map's only): the record's
    card and the settings' window card share one scene."""
    return tuple(sorted((k, v) for k, v in geometry.items() if k != "viewport"))


def _scene_terms(parameters, geometry_key: tuple, count: int) -> dict:
    """The renderer's ``_scene`` (layout, field, centre, depth, tilt, turn, reflection, overflow, fit; None with
    nothing to draw) on the card's frame, and the painter's order of the bars (``extruded_draw_order``)."""
    from types import SimpleNamespace

    from rendering.gl_programs.extruded_spectrum_program import extruded_draw_order
    from rendering.quick.visualizer.implementations.extruded_spectrum import extruded_fit_memo, extruded_scene

    geometry = dict(geometry_key)
    snapshot = SimpleNamespace(
        presentation=SimpleNamespace(logical_viewport_extent=geometry["extent"],
                                     uniform_visual_scale=geometry["scale"],
                                     expanded_display=geometry["expanded_display"]),
        logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=parameters),
                                common=SimpleNamespace(bar_count=count)))
    frame = SimpleNamespace(snapshot=snapshot, logical_content_rect=geometry["content"])
    # A fresh fit memo: the fit is recomputed from this card's terms.
    scene = extruded_scene(frame, extruded_fit_memo())
    if scene is None:
        return {"scene": None, "order": ()}
    layout, field, centre, _depth, tilt, turn, _reflection, _overflow, _fit = scene
    height = field[3]
    row_centre = (layout.bars_left + 0.5 * layout.bar_span) if geometry["expanded_display"] else centre
    first = (layout.bars_left + 0.5 * layout.bar_width - row_centre) / height
    step = (layout.bar_width + layout.bar_gap) / height
    return {"scene": scene, "first": first, "step": step,
            "order": tuple(extruded_draw_order(first, step, count, tilt, turn))}


# ------------------------------------------------------------------------------------------ the wallpaper

def _field(backdrop: Any, name: str) -> Any:
    try:
        return backdrop[name]
    except TypeError:
        return getattr(backdrop, name)


def backdrop_identity(backdrop: Any) -> str:
    return str(_field(backdrop, "identity"))


def backdrop_pixels(backdrop: Any) -> tuple[bytes, tuple[int, int]]:
    """A ``VisualizerBackdrop``'s RGBA8 rows (bottom row first, as Python uploads them) and size."""
    size = tuple(int(v) for v in _field(backdrop, "size"))
    return bytes(_field(backdrop, "rgba")), (size[0], size[1])


class Reflection:
    """Mirror Faces' wallpaper environment for one drawn item, as ``BackdropEnvironment`` keeps its two slots: a new
    wallpaper goes into the other slot and the reflection crossfades from the old one over ``blend_s`` (the bringing
    transition's duration, else ``BLEND_S``) on the logical clock; the first (into an empty environment) fades in from
    no reflection. ``step`` is ``textures`` without the pixels: (blend, the previous wallpaper while it still shows
    or None). ``reset`` is ``release``. Stepping the same frame again changes nothing."""

    __slots__ = ("current", "previous", "changed_at", "blend_s", "has_previous")

    def __init__(self) -> None:
        self.reset()

    @staticmethod
    def blend_default() -> float:
        from rendering.quick.scene3d.environment import BackdropEnvironment

        return float(BackdropEnvironment.BLEND_S)

    def reset(self) -> None:
        self.current: Any = None
        self.previous: Any = None
        self.changed_at: float | None = None
        self.blend_s = self.blend_default()
        self.has_previous = False

    def step(self, backdrop: Any, now: float, blend_s: float | None = None) -> tuple[float, Any]:
        now = float(now)
        if self.current is None or backdrop_identity(self.current) != backdrop_identity(backdrop):
            if self.current is not None:
                self.previous = self.current          # the other slot takes the new one; the old one shows through
            self.has_previous = self.current is not None
            self.current = backdrop
            self.changed_at = now
            self.blend_s = float(blend_s) if blend_s and blend_s > 0.0 else self.blend_default()
        blend = 1.0
        if self.changed_at is not None and now >= self.changed_at:
            blend = min(1.0, (now - self.changed_at) / self.blend_s)
        previous = self.previous if self.has_previous and blend < 1.0 else None
        if blend >= 1.0:
            self.has_previous = False
        return blend, previous

    def shown(self) -> tuple[Any, Any]:
        """(current, previous) wallpapers the textures hold: the previous while it still shows, else the current
        (Python binds the current in both units then)."""
        if self.current is None:
            return None, None
        return self.current, (self.previous if self.has_previous else self.current)


# ------------------------------------------------------------------------------------------------- the frame

def _count(logical: Any) -> int:
    return min(max_bars(), int(logical.common.bar_count))


def state_values(logical: Any, presentation: Any, geometry: dict,
                 reflection: Reflection) -> tuple[dict[str, Any], dict[str, Any]]:
    """The frame's state members (by unprefixed name) and the record's own fields: the bars' rows in the painter's
    order (one zero row while nothing is drawn), ``bar_instances`` (the bars each pass draws: the count while drawn,
    else 0) and ``drawn`` (the renderer draws a pass: bars to draw, the content fading in, a bar field with an area,
    and something of a bar showing, ``extruded_spectrum_program.pass_names``). ``reflection`` is stepped on the frames
    the renderer reaches its wallpaper on (the first three of those), as its environment is (Mirror Faces off there
    resets it, as ``release`` does), whether or not a pass then draws."""
    from rendering.native.extruded_spectrum_program import pass_names, variant_of_values
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations.extruded_spectrum import (
        extruded_bar_records, extruded_hue_shift, extruded_quality)
    from rendering.quick.visualizer.implementations.spectrum import prepare_spectrum_shader_levels

    state = logical.mode_state
    parameters = state.parameters
    count = _count(logical)
    terms = _terms(parameters, _scene_key(geometry), count) if count > 0 else None
    reached = bool(count > 0 and float(presentation.content_fade) > 0.0 and terms is not None
                   and terms["scene"] is not None)
    drawn = 0
    if reached:
        fill, border = style_colours(logical)
        drawn = int(bool(pass_names(variant_of_values(parameters, count, fill, border))))
    mirror, blend_member = 0.0, 1.0
    if reached:
        _samples, mirror = extruded_quality(parameters)
        if mirror > 0.0:
            blend, previous = reflection.step(parameter(parameters, "backdrop"), logical.logical_timestamp,
                                              parameter(parameters, "backdrop_blend_s"))
            if previous is None:
                mirror *= blend                      # the first wallpaper fades in from no reflection
            else:
                blend_member = blend
        elif reflection.current is not None:
            reflection.reset()                       # Mirror Faces off: hold nothing
        levels, peaks = prepare_spectrum_shader_levels(logical.common.bars, state.peaks, bar_count=count)
        bars = extruded_bar_records(levels, peaks, count, terms["order"])
    else:
        bars = bytes(4 * BAR_FLOATS)
    members = {
        "uBarCount": max(0, count),
        "uHueShift": float(extruded_hue_shift(state.animation_time,
                                              float(parameter(parameters, "extruded_spectrum_hue_drift")))),
        "uMirror": float(mirror),
        "uBackdropBlend": float(blend_member),
    }
    return members, {"bars": bars, "bar_instances": count if drawn else 0, "drawn": drawn}


# ----------------------------------------------------------------------------------------------- the settings

def settings_values(parameters, geometry: dict, count: int, fill: tuple, border: tuple) -> dict[str, Any]:
    """The route's settings by name (``bars_<member>``): every member no frame state decides, as the renderer draws
    it, for ``count`` bars of the style's ``fill`` and ``border`` colours (``rgba``). With nothing to draw (no bars
    or no bar field) the layout's members are zero: no pass is drawn then."""
    from rendering.gl_programs.extruded_spectrum_options import EXTRUDED_COLOURINGS
    from rendering.quick.visualizer.implementation_values import parameter

    terms = _terms(parameters, _scene_key(geometry), count) if count > 0 else {"scene": None}
    colouring = EXTRUDED_COLOURINGS.index(str(parameter(parameters, "extruded_spectrum_colouring")))
    ghost_alpha = (max(0.0, min(1.0, float(parameter(parameters, "spectrum_ghost_alpha"))))
                   if bool(parameter(parameters, "spectrum_ghosting_enabled")) else 0.0)
    values: dict[str, Any] = {
        "uFill": tuple(float(v) for v in fill), "uBorder": tuple(float(v) for v in border),
        "uGloss": float(parameter(parameters, "extruded_spectrum_gloss")),
        "uEdgePx": max(1.0, float(geometry["scale"])),
        "uGhostAlpha": ghost_alpha,
        "uRainbowGhost": 1 if bool(parameter(parameters, "extruded_spectrum_rainbow_ghost")) else 0,
        "uColouring": colouring,
        "uSmooth": 1.0 if bool(parameter(parameters, "extruded_spectrum_smooth_edges")) else 0.0,
        "uReflection": float(parameter(parameters, "extruded_spectrum_reflection")),
        # The cast shadow is never admitted (EXTRUDED_CAST_SHADOW_AVAILABLE): its members are never set.
        "uShadowVector": (0.0, 0.0), "uShadowMode": 0, "uShadowColor": (0.0, 0.0, 0.0, 0.0),
        "uBackdropMap": tuple(float(v) for v in geometry["viewport"]),
    }
    scene = terms["scene"]
    if scene is None:
        values.update({"uField": (0.0,) * 4, "uCentre": (0.0, 0.0), "uBarGeometry": (0.0,) * 4, "uFit": (1.0, 0.0),
                       "uView": (0.0, 0.0), "uHeightScale": 0.0, "uFloorSpan": (0.0, 0.0)})
    else:
        layout, field, centre, depth, tilt, turn, reflection, _overflow, fit = scene
        height = field[3]
        field_bottom = field[1] + field[3]
        values.update({
            "uField": tuple(float(v) for v in field),
            "uCentre": (float(centre), float(field_bottom)),
            "uBarGeometry": (float(terms["first"]), float(terms["step"]), float(0.5 * layout.bar_width / height),
                             float(depth)),
            "uFit": tuple(float(v) for v in fit),
            "uView": (float(tilt), float(turn)),
            "uHeightScale": float(layout.height_scale),
            "uReflection": float(reflection),
            "uFloorSpan": (float(field_bottom - fit[1] * height), float(field_bottom)),
        })
    members = block_members()
    return {member_name(m): _plain(v) for m, v in values.items() if m in members and m not in STATE_MEMBERS}


def style_colours(logical: Any) -> tuple[tuple, tuple]:
    """The bars' fill and border colours (``rgba`` of the frame's style)."""
    from rendering.quick.visualizer.implementation_values import rgba

    style = logical.common.style
    return tuple(rgba(style["fill_color"])), tuple(rgba(style["border_color"]))


def _settings_of(parameters, geometry_key: tuple, count: int, fill: tuple, border: tuple) -> dict:
    from rendering.native.extruded_spectrum_program import reads, variant_of_values

    # The core refuses a setting no declared pass reads: the drawn variant's names only.
    read = reads(variant_of_values(parameters, count, fill, border))
    return {name: value for name, value in settings_values(parameters, dict(geometry_key), count, fill,
                                                           border).items() if name in read}


def _memos():
    from rendering.native.extruded_bubble_values import _ByIdentity, _ReadMemo

    return (_ReadMemo(_scene_terms), _ReadMemo(_settings_of), _ByIdentity(card_geometry),
            _ByIdentity(lambda _presentation: {}))


_terms, _settings, _geometries, _windows = _memos()


def drawn_geometry(presentation: Any, window_pixels: tuple[int, int] | None = None) -> dict:
    """``card_geometry`` of the drawn card, kept while the presentation is the same (the route asks every frame).
    ``window_pixels``: the window's framebuffer, the viewport the Python renderer's frame holds (Mirror Faces'
    wallpaper map reads it); None: the smallest holding the card (the record reads no viewport)."""
    if window_pixels is None:
        return _geometries(presentation)
    held = _windows(presentation)
    key = (int(window_pixels[0]), int(window_pixels[1]))
    geometry = held.get(key)
    if geometry is None:
        geometry = held[key] = card_geometry(presentation, viewport=(0, 0, *key))
    return geometry


def settings(snapshot: Any, card: dict) -> dict:
    """The route's settings function (``GENERIC_MODE_SETTINGS``): computed once per change of a parameter it reads,
    of the card, of the bar count or of the bar colours (never per frame: the music and the clock read none).
    ``card``: the route's whole card, whose ``window_pixels`` (the window's framebuffer) is the viewport Python's
    frame holds: Mirror Faces' wallpaper spans the window, never the card (the default viewport, the smallest
    holding the card, mapped the wallpaper several times faster across the faces: 244 levels at 2880x1620)."""
    geometry = drawn_geometry(snapshot.presentation, card["window_pixels"])
    logical = snapshot.logical
    fill, border = style_colours(logical)
    return _settings(logical.mode_state.parameters, _geometry_key(geometry), _count(logical), fill, border)


def _plain(value: Any) -> Any:
    """A value as JSON numbers (tuples of floats, ints kept)."""
    if isinstance(value, (bool, int)):
        return int(value)
    if isinstance(value, float) or hasattr(value, "__float__") and not hasattr(value, "__len__"):
        return float(value)
    return tuple(_plain(v) for v in value)


__all__ = ["BAR_FLOATS", "DROPPED_MEMBERS", "PROGRAM", "Reflection", "STATE_MEMBERS", "VARIANT_MEMBERS",
           "backdrop_identity", "backdrop_pixels", "block_layout", "block_members", "card_geometry", "drawn_geometry",
           "max_bars", "member_name", "member_numbers", "member_type", "settings", "settings_values", "state_fields",
           "state_values", "style_colours"]
