"""Concrete Rain's native values: what of the frame, the Settings and the card decides each member of its record
(``core.visualizer_engine.concrete_rain_native_schema``), and its program over the baked packs as the route builds it.

Everything the program draws from comes in the record (its one settings member is ``settings``' own): the street's own plan
(``concrete_rain_program``), the framed camera's view of it, and what the music does to the water and to each lamp.
A new member of the drawing is a line in the schema's ``MEMBERS`` and a line in ``water_values`` here.
"""
from __future__ import annotations

import math

from functools import lru_cache
from typing import Any

from core.settings.concrete_rain_streets import STREETS, Street

#: 3D Detail: how much of the view one step marches (Mpx: low enough that no frame of the music is late for it) and how many samples a place gets.
DETAIL = {"High": (0.125, 96), "Balanced": (0.09, 80), "Performance": (0.06, 64), "KAK": (0.03, 48)}
#: The picture's exposure and how much of its glow is laid over it (``u_show``).
SHOW = (0.6, 0.085)
#: Of the water's stir, what stands when nothing plays and what the music adds.
STIR_RESTS, STIR_PLAYS = 0.55, 1.85
#: How far a kick at its most lifts what the pipe gives.
SURGE = 0.35
#: The grate's steam in dry air.
STEAM = 0.7
#: Of the haze the Settings ask for, what hangs in dry air and what the rain adds.
HAZE_RESTS, HAZE_RAINS = 0.3, 0.9
#: The voice as the lamps take it: below the first they are at their lowest, this much above it near their highest. Steep in
#: the middle, where a held passage lives: there it moves the light most, and its quiet half stays well under its loud one.
VOICE_SCALE = (0.18, 0.66)
VOICE_STEEP = (1.15, 1.9)
#: How a colour's share of the eye's brightness is made up for, and by how much at the most: a violet lamp lights a
#: street as an amber one does.
EVEN, EVEN_MOST = 0.35, 1.6
#: The shadow in the lit window (``concrete_window``) leans this far to each side at most, and takes this long there and back.
ROCK_RADIANS, ROCK_SECONDS = 0.105, 12.0
#: The view's numbers are told apart to this many places (metres, radians, widths): below it nobody sees another street.
VIEW_PLACES = 5
#: What the program is made with before the route sends the drawn sizes.
IDLE_SIZE = (64, 64)


def card_view(presentation: Any) -> tuple[tuple[int, int], float, float]:
    """The drawn card: its oriented content's device pixels, their aspect and the framed aperture."""
    from rendering.quick.scene3d.frame import item_pixel_rect, orient_visualizer_scene_frame
    from rendering.quick.visualizer.framed_view import drawn_card_frame, framed_view_of_frame

    frame = drawn_card_frame(presentation)
    _x, _y, width, height = item_pixel_rect(orient_visualizer_scene_frame(frame))
    size = (max(16, int(width)), max(16, int(height)))
    view = framed_view_of_frame(frame)
    return (size, size[0] / size[1], 1.0) if view is None else (size, view.pixel_aspect, view.extent_aperture_scale)


def _views():
    from rendering.native.extruded_bubble_values import _ByIdentity

    return _ByIdentity(card_view)


_drawn_view = _views()


def detail(parameters: Any) -> tuple[float, int]:
    from rendering.gl_programs.scene3d import scene3d_detail

    return DETAIL[scene3d_detail(parameters["scene3d_detail"]).name]


def street_of(parameters: Any) -> Street:
    return STREETS[str(parameters["concrete_rain_street"])]


def street_values(parameters: Any, presentation: Any, held: Any) -> dict[str, Any]:
    """The street's members and fields: the view of the drawn card, and one more step of ``held``
    (``core.kept_street.KeptStreet``), which starts over when anything the kept images show has changed."""
    from core.settings.concrete_rain_camera import street_view
    from rendering.native import concrete_rain_program as street

    size, aspect, aperture = _drawn_view(presentation)
    megapixels, samples = detail(parameters)
    eye, aim = street_view(parameters, aspect, aperture)
    eye, aim = (tuple(round(v, VIEW_PLACES) + 0.0 for v in numbers) for numbers in (eye, aim))
    wetness = float(parameters["concrete_rain_wetness"])
    rows = street.band_rows(size, megapixels)
    step = held.advance((str(parameters["concrete_rain_street"]), size, eye, aim, wetness, rows, samples), street.steps_wanted(size, rows, samples))
    return {**street.plan_values(size, rows, step.view, samples), street.STEP: step.step,
            f"{street.STREET_GROUPS}_x": -(-size[0] // 8), f"{street.MIRROR_GROUPS}_x": -(-size[0] // 16),
            "u_street_eye": eye, "u_street_aim": (*aim, 0.0, 0.0), "u_street_ground": (wetness, 0.0, 0.0, 0.0)}


@lru_cache(maxsize=32)
def lamp_colour(marched: tuple[float, float, float], colour: tuple[int, ...]) -> tuple[float, float, float]:
    """An sRGB ``colour`` as a multiple of ``marched``, the light its lamp was marched with."""
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (c / 255.0 for c in colour[:3])]
    seen, own = (max(1e-4, 0.2126 * r + 0.7152 * g + 0.0722 * b) / max(1e-4, r, g, b)
                 for r, g, b in (linear, marched))
    even = max(1.0 / EVEN_MOST, min(EVEN_MOST, (own / seen) ** EVEN))
    return tuple(even * a / b for a, b in zip(linear, marched))


def lamp_light(state: Any) -> tuple[float, ...]:
    """Each lamp's light now, four numbers a lamp: its colour, and what the voice or a hit makes of it."""
    read, street = state.parameters, street_of(state.parameters)
    (low, span), (gain, steep) = VOICE_SCALE, VOICE_STEEP
    moved = {"voice": 1.0 - math.exp(-(gain * max(0.0, state.voice - low) / span) ** steep), "kick": state.kick, "snare": state.snare}
    amount = {mover: float(read[f"concrete_rain_{mover}_light"]) for mover in moved}
    out: list[float] = []
    for lamp in street.lamps:
        # a street nobody plays to stands in its own light: only music brings a lamp down to be sung up again
        level = 1.0 + amount[lamp.mover] * (lamp.above * moved[lamp.mover] - lamp.below * state.heard)
        colour = lamp_colour(street.marched[lamp.colour], tuple(read[f"concrete_rain_{lamp.colour}_color"]))
        out += [level * v for v in colour] + [0.0]
    # What a kick's and a snare's size were multiplied by: how a strike breaks and how long it is seen stay the hit's own.
    out[3], out[7] = float(read["concrete_rain_kick_size"]), float(read["concrete_rain_snare_size"])
    return tuple(out)


def window_values(state: Any) -> tuple[float, float]:
    """Who stands in the lit window, and how far that one leans now: its own slow clock, whatever plays."""
    from rendering.gl_programs.concrete_window import SILHOUETTES

    who = SILHOUETTES.index(state.parameters["concrete_rain_silhouette"])
    turn = 2.0 * math.pi * math.fmod(state.time / ROCK_SECONDS, 1.0)
    return float(who), float(state.parameters["concrete_rain_silhouette_rock"]) * ROCK_RADIANS * math.sin(turn)


def water_values(state: Any) -> dict[str, Any]:
    """What the weather and the music are now, as the Settings weigh them (``render_state.ConcreteRainFrame``)."""
    from widgets.spotify_visualizer.render_state import CONCRETE_RAIN_STRIKES, CONCRETE_RAIN_WAVES

    read = state.parameters
    rests = float(read["concrete_rain_rain"])
    rises = (1.0 - rests) * float(read["concrete_rain_rain_reactivity"])
    rain = rests + rises * state.passage
    haze = float(read["concrete_rain_haze"]) * (HAZE_RESTS + HAZE_RAINS * rain)
    stir = float(read["concrete_rain_stir"]) * (STIR_RESTS + STIR_PLAYS * state.stir)
    kick, snare = float(read["concrete_rain_kick_size"]), float(read["concrete_rain_snare_size"])
    strikes = [v * (snare if v < 0.0 else kick) if n % 4 == 2 else v for n, v in enumerate(state.strikes)]
    waves = [v * float(read["concrete_rain_voice_ripples"]) if n % 4 == 1 else v for n, v in enumerate(state.waves)]
    return {"u_water": (state.time, rain, stir, haze),
            # the pipe follows the rain's own slow tail, and the grate steams as the rain falls off
            "u_pour": (*((rests + rises * state.runoff + SURGE * float(read["concrete_rain_surge"]) * state.surge, STEAM * (1.0 - rain))
                         if street_of(read).pours else (0.0, 0.0)), float(read["concrete_rain_glitter"]) * state.glitter, 0.0),
            "u_lamp_light": lamp_light(state),
            "u_strikes": (*strikes, *(0.0,) * (4 * CONCRETE_RAIN_STRIKES - len(strikes))),
            "u_waves": (*waves, *(0.0,) * (4 * CONCRETE_RAIN_WAVES - len(waves))),
            "u_leaves": (float(read["concrete_rain_leaves"]), float(read["concrete_rain_leaf_drift"]), *window_values(state)),
            "u_show": (*SHOW, 0.0, 0.0)}


def record_values(snapshot: Any, held: Any) -> dict[str, Any]:
    """Every field of the drawn snapshot's record."""
    state = snapshot.logical.mode_state
    return {**street_values(state.parameters, snapshot.presentation, held), **water_values(state)}


# ---------------------------------------------------------------------------------------------- the route's program

def settings(snapshot: Any, card: dict) -> dict:
    """The record carries everything but the view as a projection, which only an upscaler's program has."""
    if variant_of(snapshot)[1] is None:
        return {}
    from core.settings.concrete_rain_camera import street_view
    from rendering.gl_programs.concrete_water import lens

    size, aspect, aperture = _drawn_view(snapshot.presentation)
    return {"u_street_lens": lens(street_view(snapshot.logical.mode_state.parameters, aspect, aperture)[0][3], size[0] / size[1])}


def variant_of(snapshot: Any) -> tuple:
    """What a program is made for: the street's name, "dlss" or "fsr" (None: the Render Method is Native), and VRS."""
    from rendering.native.extruded_bubble_upscale import upscale_method

    parameters = snapshot.logical.mode_state.parameters
    return str(parameters["concrete_rain_street"]), upscale_method(parameters), bool(parameters.get("scene3d_vrs", False))


def program(variant: tuple) -> dict:
    from rendering.native.concrete_rain_program import program as built
    from rendering.native.concrete_rain_shaders import packs

    street, upscaler, vrs = variant
    return {"streams": (), **built(packs(street), IDLE_SIZE, upscaler, vrs)}


def target_sizes(snapshot: Any, settings: dict | None = None) -> dict:
    """The kept images follow the drawn card (``NativeMode.image_size``); their street then starts over by its key."""
    from rendering.native.concrete_rain_program import image_sizes

    return image_sizes(_drawn_view(snapshot.presentation)[0])


__all__ = ["DETAIL", "card_view", "lamp_colour", "lamp_light", "program", "record_values", "settings", "street_values", "target_sizes", "variant_of",
           "water_values", "window_values"]
