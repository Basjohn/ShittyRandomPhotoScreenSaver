"""Oscilloscope's layout, settings and per-frame values: a phosphor beam drawn from the frame's traces.

The native core draws it from the shader files beside the 2D modes' fragments
(``widgets/spotify_visualizer/shaders/oscilloscope_*``): every trace (the afterglow ones and the live one,
``OscilloscopeFrame.points``) one std430 array, drawn by one instanced pass into a single-sample scene target laid over
the card, the optional graticule one quad drawn first, the beam's light spread into the glow by the target's bloom
(Glow 0: none). Shapes and reaction rules: ``rendering/gl_programs/oscilloscope_program.py``.

Every block member comes from one of three sources, by its name, as the native route fills it: the card (the item
matrix, the oriented size and quarter turns), ``oscilloscope_settings_values`` (what follows the Settings and the card)
and ``oscilloscope_frame_values`` (what follows the music, from the logical frame alone: the native record,
``core.visualizer_engine.oscilloscope_native_schema``).
"""

from __future__ import annotations

import colorsys
import math

from rendering.gl_programs.oscilloscope_program import MAX_TRACES, RING_RADIUS
from widgets.spotify_visualizer.render_state import OscilloscopeFrame

from ..implementation_values import parameter, rgba, shader_block

_GRATICULE_STYLES = {"Grid": 1, "Crosshair": 2}
_PADDING = 0.06               # the field's margin around the drawing (share of its smaller side)
_TRACE_HEIGHT = 0.92          # the trace's swing (share of the padded half height)
_FLARE_WIDTH = 0.9            # how much a full flare widens the beam (share of its width)
_GLOW_LIGHT = 1.8             # the light a beam pixel sends to the bloom (a thin beam needs plenty)

#: The two blocks' layouts from their own declarations (``shader_block``).
OSC_BEAM_BLOCK = shader_block("oscilloscope_beam.vert", "OscilloscopeBeam")
OSC_GRATICULE_BLOCK = shader_block("oscilloscope_graticule.vert", "OscilloscopeGraticule")


def oscilloscope_layout(field, display: str, item_width: float | None = None,
                        overrun: float = 0.0) -> tuple[tuple[float, float], float]:
    """(logical px per unit along x and y, the drawing's length in px) for a content ``field``.

    Given the item's width (in the field's oriented space), the Trace runs ``overrun`` px past both
    of its edges, so the card's clip cuts it under the border instead of the trace ending short of it."""
    x, _y, width, height = (float(value) for value in field)
    pad = _PADDING * min(width, height)
    if display == "Trace":
        half = width * 0.5 - pad
        if item_width is not None:
            centre = x + 0.5 * width
            half = max(centre, float(item_width) - centre) + float(overrun)
        scale = (max(1.0, half), max(1.0, (height * 0.5 - pad) * _TRACE_HEIGHT))
        return scale, 2.0 * scale[0]
    radius = max(1.0, min(width, height) * 0.5 - pad)
    length = 2.0 * math.pi * RING_RADIUS * radius if display == "Ring" else 2.0 * radius
    return (radius, radius), length


def tone_colour(tone: float) -> tuple[float, float, float]:
    """The beam's spectral tint: warm for bass-heavy sound, cool for bright sound."""
    return colorsys.hsv_to_rgb(0.02 + 0.55 * max(0.0, min(1.0, float(tone))), 0.85, 1.0)


def _oscilloscope_frame(logical) -> OscilloscopeFrame:
    state = logical.mode_state
    if not isinstance(state, OscilloscopeFrame):
        raise TypeError("Oscilloscope renderer received another mode frame")
    return state


def _graticule_screen(field, display: str) -> tuple[float, float, float, float]:
    """The graticule covers the scope's screen, centred in the field (the Trace itself runs on under the card's
    border; its screen keeps the field's margin)."""
    scale = oscilloscope_layout(field, display)[0]
    centre_x, centre_y = field[0] + 0.5 * field[2], field[1] + 0.5 * field[3]
    return centre_x - scale[0], centre_y - scale[1], 2.0 * scale[0], 2.0 * scale[1]


def oscilloscope_settings_values(logical, field, oriented_size, dpr: float, visual_scale: float) -> dict[str, object]:
    """Every member of the beam's and the graticule's blocks that follows the Settings and the card, by name, as this
    renderer writes it and the native route sends it as settings. ``field``: the content rect in the oriented item
    (``frame.logical_content_rect``; the native card's ``content_rect``); ``oriented_size``: the item's oriented logical
    size; ``dpr`` and ``visual_scale``: the drawn card's. With Glow above 0 the composite's exposure (0: no tone map)."""
    parameters = _oscilloscope_frame(logical).parameters
    display = str(parameter(parameters, "osc_display"))
    field = tuple(float(value) for value in field)
    x, _y, width, height = field
    if display == "Trace":
        # The Trace's horizontal scale runs past the item by the beam's reach (per frame: the shader adds it).
        pad = _PADDING * min(width, height)
        centre = x + 0.5 * width
        layout = (max(centre, float(oriented_size[0]) - centre),
                  max(1.0, (height * 0.5 - pad) * _TRACE_HEIGHT), 0.0, 0.0)
    else:
        (radius, _radius), length = oscilloscope_layout(field, display)
        layout = (0.0, 0.0, radius, length)
    graticule = str(parameter(parameters, "osc_graticule"))
    values: dict[str, object] = {
        "uField": field,
        "uLayout": layout,
        "uTrace": 1 if display == "Trace" else 0,
        "uPixel": 1.0 / max(0.5, float(dpr)),
        "uCoreBase": 0.5 * float(parameter(parameters, "osc_beam_width")) * float(visual_scale),
        "uGlowColour": tuple(rgba(parameter(parameters, "osc_beam_glow_color"))),
        "uGlow": _GLOW_LIGHT,
        "uAnalog": float(parameter(parameters, "osc_analog")),
        "uCentreFade": 1.0 if display == "Phase" else 0.0,
        "uScreen": _graticule_screen(field, display),
        "uGraticuleColour": tuple(rgba(parameter(parameters, "osc_graticule_color"))),
        "uStyle": _GRATICULE_STYLES.get(graticule, 0),
        "uDivisions": (10.0, 8.0) if display == "Trace" else (8.0, 8.0),
    }
    if float(parameter(parameters, "osc_glow")) > 0.0:
        values.update(u_hdr_exposure=0.0)        # the glow composite's: no tone map (a setting, never the card's)
    return values


#: The record's fields (``oscilloscope_frame_values``): the blocks' per-frame members, the traces' points with their used
#: length, the beam's instance count and the graticule's vertex count.
OSCILLOSCOPE_FRAME_MEMBERS = ("u_alpha", "u_points", "u_widen", "u_bright", "u_hot", "u_beam", "u_bloom_strength")


def oscilloscope_frame_values(logical) -> dict[str, object]:
    """Every per-frame value of the Oscilloscope's native record, by name, from the logical frame alone, in double
    precision (the core rounds each to float as the Python block packer does): each trace's alpha (zero past the count),
    the points per trace, the flare's widening of the beam, its brightness and white-hot centre, its colour (the tone's
    tint under Spectral), the bloom strength (0 at Glow 0), the traces' points as the float32 bytes this renderer
    uploads with their used length in floats, the beam's instances (a quad a segment) and the graticule's vertices (4
    when its style draws one, else 0)."""
    state = _oscilloscope_frame(logical)
    parameters = state.parameters
    flare = float(state.flare) * float(parameter(parameters, "osc_flare"))
    pulse = float(parameter(parameters, "osc_pulse"))
    drive = float(state.drive)
    glow = float(parameter(parameters, "osc_glow"))
    beam = rgba(parameter(parameters, "osc_beam_color"))[:3]
    spectral = float(parameter(parameters, "osc_spectral"))
    if spectral > 0.0:
        tint = tone_colour(state.tone)
        beam = tuple(b + (t - b) * spectral for b, t in zip(beam, tint))
    count = len(state.trace_alphas)
    points = state.trace_points
    graticule = str(parameter(parameters, "osc_graticule"))
    return {
        "u_alpha": tuple(float(alpha) for alpha in state.trace_alphas) + (0.0,) * (MAX_TRACES - count),
        "u_points": points,
        "u_widen": 1.0 + _FLARE_WIDTH * flare,
        "u_bright": (1.0 - pulse + pulse * (0.5 + 0.5 * drive)) * (1.0 + 0.6 * flare),
        "u_hot": min(0.6, 0.12 + 0.18 * drive + 0.3 * flare),
        "u_beam": (*(float(v) for v in beam), 0.0),
        "u_bloom_strength": glow * (0.55 + 0.3 * pulse * drive + 0.45 * flare) if glow > 0.0 else 0.0,
        "osc_points": state.points,
        "osc_point_floats": len(state.points) // 4,
        "osc_segments": count * (points - 1) if count else 0,
        "osc_graticule_vertices": 4 if graticule in _GRATICULE_STYLES and count else 0,
    }


__all__ = ["OSCILLOSCOPE_FRAME_MEMBERS", "OSC_BEAM_BLOCK", "OSC_GRATICULE_BLOCK", "oscilloscope_frame_values",
           "oscilloscope_layout", "oscilloscope_settings_values", "tone_colour"]
