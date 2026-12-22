"""Waveform Ribbon's frame plan: every per-frame value its passes draw with, GL-free (Current_Plan.md N5.4).

Why it exists: the native core draws Waveform from a record and settings filled by name, while the Python renderer
(``rendering.quick.scene3d.waveform.WaveformScene``) computed its values inside its GL calls. This module is the one
owner of that arithmetic, and both read it: the Python scene draws with these values, and the native record and
settings are packed from them, so the two renderers draw from the same numbers.

``frame_geometry`` is the frame's cameras, history mirror, scroll, culled span and the ribbons' shared draw inputs
(the scene's ``_render_packet``); the other functions give one program's members each: the world field's receivers
(``field_receiver_values``), the fog medium (``medium_values``), the sky (``sky_values``) and the floor
(``floor_values``, with ``floor_prepass`` for its reduced pre-pass) and the key light (``shadow_values``, its light map
fitted round what casts, with ``shadow_reach`` for casters outside the frame). The ribbons', strays', event sparks', fog
volumes', world field's and yielding floor's own members are their owners' (``RibbonValues``, ``burst_values``,
``fog_volume_values``, ``field_values``, ``floor_give_values``).
"""
from __future__ import annotations

import math
import struct

from types import SimpleNamespace

import numpy as np

from rendering.native.light_fit import box_corners, fit_light, light_block
from core.ribbon_continuation import continuation_bounds, frustum_axial_span
from core.waveform_ribbon_scene import FLOOR_CONTACT, LIGHT_POOLS, MIRROR, SPEC, STREAKS
from core.waveform_ribbon_view import MIRROR_PLANE_Y, axial_share, axial_w_row, mist_away, ribbon_ends
from rendering.gl_programs.mist import FOG_OFF
from rendering.gl_programs.scene3d import scene_samples
from rendering.gl_programs.reflection import mirror_view
from rendering.quick.scene3d import waveform_prefetch
from rendering.quick.scene3d.ribbon_values import ribbon_grade   # GL-free (scene3d.ribbon loads PyOpenGL)

# Travel Direction's x mirror from the history axis into the world: one read-only constant, not rebuilt every frame.
HISTORY_X_MIRROR = np.diag((-1., 1., 1., 1.))
HISTORY_X_MIRROR.setflags(write=False)

# The scene's own constants, owned here (GL-free) so the native route's program and resources never import the Python
# renderer's GL modules: ``scene3d.waveform`` and ``scene3d.ribbon_bursts`` pull PyOpenGL and the GL programs, ~0.7 s
# cold on the GUI thread at Waveform's first entry (step 6, D1 8 Dec). Those modules import them from here.
# The scene target's multisampling: Waveform Ribbon's declared fixed request (N3.1, D14 choice D: whatever the tier),
# through the one sampling owner; 2 since 8 Dec 2026 (the visualizers' most; its edge-on sheets stay continuous: the
# minimum width in ``ribbon.py`` needs multisampling, not four samples).
SCENE_SAMPLES = scene_samples(None, fixed=2)
#: The sparks' quad: four corners (x, y) of a triangle strip over the unit square (the native core's ``burst_quad``).
BURST_QUAD = (0., 0., 1., 0., 0., 1., 1., 1.)


def floor_vertices() -> bytes:
    """Retained coverage footprint; the fragment evaluates the actual infinite world plane."""
    corners = ((0., 0., 0.), (1., 0., 0.), (1., 0., 1.), (0., 0., 0.), (1., 0., 1.), (0., 0., 1.))
    return b''.join(struct.pack('3f', *c) for c in corners)


def floor_maps(floor) -> tuple[str, str, str]:
    """The key of ``floor``'s maps (the prefetch's and the native route's resources')."""
    return (str(floor.albedo), str(floor.roughness), str(floor.height))


def floor_images(floor) -> dict:
    """The floor's maps, prepared once per process (plan 13.2t, ``waveform_prefetch``): the kept decode when it is of the
    same maps (no work at all); else the pool's reserved decode (waited for while it runs); else decoded here, which is
    the only GUI-thread decode: the pool job had not started (the send takes the reservation over rather than waiting
    behind the pool's queue), none was requested, or the reserved maps' key is not this floor's (a key mismatch). A decode is kept only while a
    consumer exists
    (``waveform_prefetch.remember``). See :func:`_decode_floor_images`."""
    key = floor_maps(floor)
    kept = waveform_prefetch.prepared(key)
    if kept is not None:
        waveform_prefetch.discard()       # a reservation still pending is not needed now: cancelled, never filled twice
        return kept
    future = waveform_prefetch.take()
    if future is not None and not future.cancel():
        got_key, maps = future.result()
        if got_key == key:
            waveform_prefetch.remember(key, maps)
            return maps
    maps = _decode_floor_images(floor)
    waveform_prefetch.remember(key, maps)
    return maps


def prefetched_floor_images(floor) -> tuple[tuple[str, str, str], dict]:
    """``floor``'s key and maps, decoded in the calling thread (``waveform_prefetch.fill``'s decode, on the pool)."""
    return floor_maps(floor), _decode_floor_images(floor)


def _decode_floor_images(floor) -> dict:
    """The floor's maps as both renderers upload them, rows top first: ``albedo`` and ``roughness`` RGBA8 (colour
    sRGB-encoded, decoded by the floor shader), and ``slope`` RGBA16F, the height's slope per uv unit by periodic
    central differences (r, g; b 0, a 1), baked once so the floor fetches two values instead of eight. Each entry:
    (pixels as a numpy array, (width, height), format). The level chains are each renderer's box kernel. Missing
    assets fail."""
    from pathlib import Path

    from PIL import Image

    root = Path(__file__).resolve().parents[3]
    images = {}
    for key, path in (("albedo", floor.albedo), ("roughness", floor.roughness), ("height", floor.height)):
        with Image.open(root / path) as source:
            pixels = np.ascontiguousarray(np.asarray(source.convert("RGBA"), np.uint8))
        size = (int(pixels.shape[1]), int(pixels.shape[0]))
        if key != "height":
            images[key] = (pixels, size, "rgba8")
            continue
        images["slope"] = (slope_pixels(pixels[:, :, 0].astype(np.float32) / 255.), size, "rgba16f")
    return images


def slope_pixels(height: np.ndarray) -> np.ndarray:
    """A height map's slope per uv unit (periodic central differences) as RGBA16F rows: (d/du, d/dv, 0, 1)."""
    rows, columns = height.shape
    slope = np.zeros((rows, columns, 4), np.float32)
    slope[..., 0] = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * np.float32(columns / 2)
    slope[..., 1] = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * np.float32(rows / 2)
    slope[..., 3] = 1.
    return np.ascontiguousarray(slope.astype(np.float16))


def capped(size, scale: float, max_height: int) -> tuple[float, float]:
    """A reduced-resolution target: ``scale`` of the viewport, but never taller than ``max_height`` (same aspect).
    Detail per screen fraction stays that of the approved look; cost stops growing with display resolution."""
    factor = min(scale, max_height/max(size[1], 1))
    return size[0]*factor, size[1]*factor


def reflection_size(size, floor) -> tuple[int, int]:
    """The planar reflection target's size for a scene of ``size``."""
    return tuple(int(v) for v in capped(size, floor.resolution, floor.resolution_max_height))


#: How far a sheet a unit over the floor softens at Reflection Spread 1 (world units along the view); the streaks sparks and
#: strands leave beside a mirror image; a light pool's radius at Reflection Spread 0 and 1 (heights of the view);
#: how strongly the floor reflects the light beside a mirror image (mist, sparks, the columns under the pools) for its strength:
#: as strongly as the image, the mist lifted the whole floor.
MIRROR_SPREAD, MIRROR_LIGHT_STREAK, POOL_SMALLEST, POOL_LARGEST, LIGHT_SHARE = .3, 1., .02, .075, .3

def ribbons_mirrored(recipe) -> bool:
    """Whether the floor shows the ribbons' mirror image (every Reflection Style but Streaks, on a floor that
    reflects)."""
    return recipe.floor.reflects and recipe.floor.style != STREAKS


def ribbons_drawn_out(recipe) -> bool:
    """Whether the floor draws the ribbons' light out into columns: Streaks, and Light Pools under its pools, as lamps on
    a wet street smear toward the eye."""
    return recipe.floor.reflects and recipe.floor.style in (STREAKS, LIGHT_POOLS)


def mirror_values(recipe) -> tuple[float, tuple[float, float, float]]:
    """(the reflected light's streak, ``uMirror``: the mirror image's strength, its softness, a pool's radius) of
    the floor's style. Mirror's softness is below 0: a Soft Mirror whose spread the music takes to 0 stays one. With
    Light Pools it is the widest a pool gets, by which they are laid out. Beside a mirror image, sparks and strands are the reflected light left: short streaks, never the
    blots a length of 0 makes of them."""
    streak = recipe.floor.streak[0]
    if not ribbons_mirrored(recipe):
        return streak, (0., 0., 0.)
    if recipe.floor.style == LIGHT_POOLS:
        widest, now = (POOL_SMALLEST+(POOL_LARGEST-POOL_SMALLEST)*spread for spread in (max(recipe.floor.spread_most, streak), streak))
        return streak, (recipe.floor.reflection, widest, now)
    return MIRROR_LIGHT_STREAK, (recipe.floor.reflection, -1. if recipe.floor.style == MIRROR else MIRROR_SPREAD*streak, 0.)


def light_mirrored(recipe, beads=()) -> bool:
    """Whether the floor reflects light that is not in the ribbons' mirror image: their own drawn out, mist, strands,
    sparks or a Bead (``beads``: one may still be fading out). Where the image stands alone the reflected light is
    black, and its passes were half of a frame with a polished floor."""
    return recipe.floor.reflects and not (not ribbons_drawn_out(recipe) and recipe.fog is None and recipe.strays is None
                                          and recipe.sparks is None and not recipe.bead.enabled and not len(beads))


def floor_light_pass(size, recipe, beads=()) -> tuple[int, tuple[int, int] | None]:
    """(``uSpecMode`` of the floor's full pass, its pre-pass's size or None): 0 the reflected light inline, 2 read from the
    pre-pass, 3 none of it."""
    if recipe.floor.reflects and not light_mirrored(recipe, beads):
        return 3, None
    prepass = floor_prepass_size(size, recipe.floor)
    return (0 if prepass is None else 2), prepass


def cloth_mirror_size(size) -> tuple[int, int]:
    """The size of the floor's mirror image of the cloth, for a scene of ``size``: as sharp as the scene on a small card,
    and at most 720 rows of it."""
    return tuple(max(1, int(v)) for v in capped(size, 1., 720))


def bead_view_size(size) -> tuple[int, int]:
    """The size of the small picture of the ribbons the Bead's glass bends, for a scene of ``size``: a ball shows about
    three times its own width, so a third of the scene's resolution is all it can resolve."""
    return tuple(max(1, int(v)) for v in capped(size, 1./3., 480))


def floor_prepass_size(size, floor) -> tuple[int, int] | None:
    """The floor's reduced pre-pass target (the reflection term alone, read back by the full pass), or None when the
    scene is short enough to evaluate it inline or the floor reflects nothing (``Floor.reflects``)."""
    if not floor.reflects:
        return None
    factor = min(1., floor.specular_max_height/max(size[1], 1))
    if factor >= 1.:
        return None
    return int(size[0]*factor), int(size[1]*factor)


def fog_grid(size, cell, slices) -> tuple[int, int, int]:
    """A fog volume's grid for a scene of ``size`` (cells of ``cell`` pixels, at most 128 x 72)."""
    return min(128, -(-size[0]//cell)), min(72, -(-size[1]//cell)), slices


def fog_focus(view) -> float:
    """The fog's focus depth: the scene pivot's view depth."""
    return -float((np.asarray(view, float)@np.array((*SPEC.pivot, 1.)))[2])


def history_mist(mist, mirror):
    """Mist uniforms for history-bound draws: their world positions are on the history axis, so the volume's
    world -> view transform takes the Travel Direction mirror first."""
    if mirror is None or 'uFogView' not in mist:
        return mist
    view = np.asarray(mist['uFogView'], float).reshape(4, 4, order='F') @ mirror
    return {**mist, 'uFogView': tuple(view.flatten(order='F'))}


def history_grade(grade, mirror):
    """(nodes, world x range, share) of the colour grade as read at history-axis x: with the history mirrored the
    range and its nodes are mirrored, so the grade stays where it is in the world."""
    if mirror is None:
        return grade
    nodes, (x0, x1), share = grade
    return tuple((1.-position, colour) for position, colour in reversed(nodes)), (-x1, -x0), share


def history_mvp(matrix, mirror):
    """A world clip matrix for history-axis positions (bursts' births)."""
    return matrix if mirror is None else matrix @ mirror


def _drawn_span(matrix, transverse):
    """The history-axis x span a clip matrix's frame can show of the ribbons (their y and z in ``transverse``), as they
    are drawn: a side plane by the axial projection's w (``axial_w_row``), by the true one's once the ribbons run into
    the picture, and the wider of both while one eases into the other."""
    share = axial_share(matrix)
    spans = [frustum_axial_span(matrix, transverse, row) for row, used in ((axial_w_row(matrix), share > 0.),
                                                                          (None, share < 1.)) if used]
    return min(low for low, _high in spans), max(high for _low, high in spans)


def _held(span, reach):
    """``span`` inside ``reach`` to either side of the middle."""
    return tuple(min(max(edge, -reach), reach) for edge in span)


#: The widest a key light's shadow edge may get, in world units: the same softness whatever the map's texel is, which
#: follows Shadow Quality, the card's width and what is in view (in texels, all three changed how soft a shadow was).
SHADOW_SOFTEST = 1.63


def shadow_reach(key, main, transverse, side, gone=math.inf):
    """What the key light's shadow needs of the ribbons (N4.h): (the history-axis x span whose shadow the camera can
    see, the world box casting it as (low, high) corners). ``main``: the history axis's clip matrix; ``transverse``: the
    ribbons' (y, z) bounds; ``gone``: how far along they are drawn at all (``ribbon_ends``). The floor is y 0; a caster ``h`` above it throws its shadow ``h`` slopes away."""
    (_low_y, top), (near_z, far_z) = transverse
    top = max(float(top), 0.)
    across, along = (float(v)/-key.direction[1] for v in (key.direction[0], key.direction[2]))
    thrown = top*along
    # The floor is drawn in true perspective, so no axial w here.
    seen = frustum_axial_span(main, ((0., 0.), (min(near_z, near_z+thrown), max(far_z, far_z+thrown))))
    shift = side*top*across
    span = _held((min(seen[0], seen[0]-shift), max(seen[1], seen[1]-shift)), gone)
    ends = sorted((side*span[0], side*span[1]))
    return span, ((ends[0], 0., near_z), (ends[1], top, far_z))


def shadow_fit(key, box):
    """The key light's map over the casting ``box``, laid by the block its widest blur asks for at the texel it gets:
    the block's own rounding may take the texel one step up, never the blur past the block."""
    fitted = lambda block: fit_light(key.direction, box_corners(*box), key.map_size, block=block, on_floor=True)
    return fitted(light_block(SHADOW_SOFTEST/fitted(1).texel))


def shadow_values(recipe, box) -> tuple[dict, dict]:
    """(the floor's members, the ribbons' shadow pass's) of the key light's map over the casting ``box``."""
    key = recipe.key
    fit = shadow_fit(key, box)
    side = -1. if recipe.flow.direction < 0. else 1.
    return ({'uShadowLight': fit.place,
             'uShadowRead': (key.softness/fit.texel, SHADOW_SOFTEST/fit.texel, min(key.shadow, .98), key.layers)},
            {'uShadow': (key.shadow, side, recipe.material.path_cap, key.softness/fit.texel)})


def frame_geometry(packet, *, capacity, now, travel, recipe, size, view, projection, grade, pulse_rim=None,
                   floor_give=None):
    """The frame's shared geometry (``WaveformScene._render_packet``'s): the scroll, the scene's clip matrix, the
    Travel Direction mirror, the ribbons' and the mirrored camera's views and clip matrices, the culled span and the
    ribbons' draw inputs (``draw``: ``RibbonPrimitive.draw``'s keywords in their values form: ``pulse_rim`` = (rim,
    shape) or None, ``floor_give`` = (uFloorGive[, side]) or None). ``grade``: ``colour_grade`` of the frame."""
    width, height = size
    environment, flow = recipe.environment, recipe.flow
    scroll = np.identity(4)
    scroll[0, 3] = flow.head_x - travel
    mvp = (projection @ view).flatten(order='F')
    # Travel Direction: the history (ribbons, sparks, strands, their fields) lives on its own axis, mirrored into
    # the world here (world x = side * axis) and nowhere else. +1 is the identity and multiplies nothing.
    side = -1. if flow.direction < 0. else 1.
    mirror = None if side > 0. else HISTORY_X_MIRROR
    history_view = view if mirror is None else view @ mirror
    ribbon_view = history_view @ scroll
    ribbon_mvp = tuple((projection @ ribbon_view).flatten(order='F'))
    continuation_origin = tuple(np.asarray(packet.world_origin)+scroll[:3, 3])
    transverse = continuation_bounds(packet, scroll[:3, 3], recipe.material.cross_curve)
    main = projection@history_view
    main_span = _drawn_span(main, transverse)
    mirrored = mirror_view(view, MIRROR_PLANE_Y)
    reflected = projection@(mirrored if mirror is None else mirrored@mirror)
    reflected_span = _drawn_span(reflected, transverse)
    back = view[2, :3]
    ends = ribbon_ends(back, np.linalg.inv(view)[:3, 3])
    span = _held((min(main_span[0], reflected_span[0]), max(main_span[1], reflected_span[1])), ends[1])
    casting = None
    if recipe.key.casts:   # what stands outside the frame may still throw its shadow into it
        thrown, casting = shadow_reach(recipe.key, main, transverse, side, ends[1])
        span = (min(span[0], thrown[0]), max(span[1], thrown[1]))
    draw = dict(view=tuple(ribbon_view.flatten(order='F')), material=recipe.material,
                sweep_axis=(1., 0., 0.), floor=FLOOR_CONTACT,
                ends=ends, continuation=(*span, 2048),
                mist=environment.mist, mist_frame=(scroll[0, 3], 0., 0.),
                grade=ribbon_grade(*history_grade(grade[:3], mirror)),
                pulse_rim=pulse_rim, viewport=(width, height),
                floor_give=None if floor_give is None else (floor_give,) if mirror is None else (floor_give, side))
    reflected_view = (mirrored if mirror is None else mirrored @ mirror) @ scroll
    return SimpleNamespace(scroll=scroll, mvp=mvp, side=side, mirror=mirror, ribbon_view=ribbon_view,
                           ribbon_mvp=ribbon_mvp, continuation_origin=continuation_origin,
                           continuation_count=packet.instances, span=span, casting=casting, draw=draw, mirrored=mirrored,
                           away=mist_away(back),
                           reflected_view=reflected_view,
                           reflected_mvp=tuple((projection @ reflected_view).flatten(order='F')))


def field_receiver_values(recipe, *, origin, count, mirror, grade) -> dict:
    """The world body field's receiver members (``WORLD_FIELD_GLSL``: the floor and the fog medium read the field)."""
    fog = recipe.fog
    first, last, samples = fog.field_span
    step = (last-first)/(samples-1)
    values = {'uFieldOrigin': (*origin, float(count)), 'uFieldSide': 1. if mirror is None else -1.}
    values.update(ribbon_grade(grade[0], grade[1], grade[3]))
    values['uBodySpan'] = (first-step*.5, 1./(last-first+step))
    values['uBodyShape'] = (FLOOR_CONTACT[0]+FLOOR_CONTACT[1], FLOOR_CONTACT[2], recipe.material.cross_curve,
                            fog.clearance)
    return values


def medium_values(recipe, *, now, origin, count, mirror, grade, away) -> dict:
    """The fog medium's own members (its one block also holds the volume's: ``fog_volume_values``)."""
    fog = recipe.fog
    values = field_receiver_values(recipe, origin=origin, count=count, mirror=mirror, grade=grade)
    values['uAtmosphere'] = (fog.density, fog.height, fog.softness, fog.light)
    values['uAtmosphereMotion'] = (now, fog.drift, fog.noise, fog.noise_scale)
    values['uAtmosphereAmbient'] = tuple(fog.ambient)
    values['uAtmosphereLight'] = (fog.light_ceiling, fog.light_tint, *away)
    return values


#: The smoke's two spots: which ribbon each leaves, how far along from the first (world units), how much of it; and how
#: far along the ribbon (world units) a spot looks for the crest it leaves from.
SMOKE_SPOTS, SMOKE_REACH = ((0, 0., 1.), (1, 5., .7)), 3.


def smoke_values(recipe, smoke, *, eye, side) -> tuple[dict, dict, dict]:
    """(the wicks', the air's, the sheets') own members of the frame's ``smoke`` (``core.smoke_sheets.SmokeFrame``)."""
    from core.smoke_sheets import STEPS_PER_SECOND

    look, wicks, amounts = recipe.smoke, [], []
    for wick, (offset, riding, serial) in enumerate(smoke.rides):
        owner, along, share = SMOKE_SPOTS[wick//2]
        wicks.append((smoke.at+(along+offset)*side, look.length*side, float(owner), serial))
        amounts.append(smoke.amount*share*riding)
    air = smoke.air
    return ({'uSmokeWicks': tuple(wicks), 'uSmokeAmounts': tuple(amounts),
             'uSmokeCloth': (FLOOR_CONTACT[0]+FLOOR_CONTACT[1], FLOOR_CONTACT[2], recipe.material.cross_curve, SMOKE_REACH)},
            {'uSmokeAir': (air.rise, air.wind, air.curl, 0.), 'uSmokeLife': (look.life, 1.3, 1., 0.),
             'uSmokeMoved': (*smoke.moved, 0.), 'uSmokeWhirls': smoke.whirls},
            {'uSmokeFrame': (side, smoke.past/STEPS_PER_SECOND, float(smoke.step), look.life),
             'uSmokeLook': (look.strands, look.body, look.light, look.cooling), 'uSmokeColour': (*look.colour, 1.)})


def sky_values(fog_uniforms, *, backdrop, reflection, size) -> dict:
    """The sky's members: the volume's receiver uniforms, the backdrop, whether it draws the mirrored sky and its
    target's size (the scene's or the reflection's)."""
    return {**fog_uniforms, 'uBackdrop': tuple(backdrop), 'uSkyReflection': int(reflection),
            'uViewport': (float(size[0]), float(size[1]))}


#: How fast the two ripple trains run over the puddles (their own tiles a second, along world x and z).
RIPPLE_DRIFT = (.031, .043, -.052, .027)


def puddle_values(floor, now) -> tuple[tuple, tuple]:
    """(``uPuddles``, ``uRippleDrift``) of the water in the floor's hollows at time ``now``. Puddles 0 to 1 raises the
    water from the deepest hollow over the highest ground."""
    if floor.puddles <= 0.:
        return (0., 1., 0., 0.), (0., 0., 0., 0.)
    # Full means no dry ground: the last tenth rises over the highest of it.
    level=.2+.62*floor.puddles+2.5*max(floor.puddles-.9, 0.)
    return ((level, 1./floor.puddle_size, floor.puddle_edge, floor.ripples),
            tuple((rate*now) % 1. for rate in RIPPLE_DRIFT))


def floor_values(recipe, *, mvp, eye, view, size, flat=False, lit, give_span=None, field=None, fog_uniforms=None,
                 mist_off=False, beads=(), now=0.) -> dict:
    """The floor's members for its full pass (``uSpecMode``: ``floor_light_pass``).
    ``lit``: the fog volume lights it (``field``: ``field_receiver_values``, ``fog_uniforms``: the camera volume's
    receiver uniforms); ``give_span``: the yielding floor's ``uFloorGive`` or None."""
    floor, environment = recipe.floor, recipe.environment
    u = {}
    inverse = np.linalg.inv(np.asarray(mvp, float).reshape(4, 4, order='F'))
    u['uFloorInverseMvp'] = tuple(np.asarray(inverse.flatten(order='F'), np.float32))
    u['uFlat'] = int(flat)
    u['uMvp'] = tuple(np.asarray(mvp, np.float32))
    u['uFogLit'] = int(lit)
    light_streak, u['uMirror'] = mirror_values(recipe)
    u['uReflectionLook'] = (light_streak, floor.lod[0], floor.lod[1], 0.)
    u['uHot'] = (*floor.hot, floor.albedo_bias)
    u['uPool'] = floor.pool if lit else 0.
    u['uColumn'] = (*floor.column, floor.hue)
    u['uBound'] = (floor.glow_limit, floor.light_reach, floor.light_far)
    if give_span is None:
        u['uFloorGive'] = (0., 0., 1., 1.)
    else:
        u['uFloorGive'] = tuple(give_span)
        u['uFloorGiveLook'] = (floor.give_reach, floor.shading)
    if lit:
        u.update(field)
    u['uStreak'] = (floor.streak_length, floor.streak[1], floor.streak[2], 8.)
    u['uMaterial'] = (floor.contrast, floor.shading, floor.breakup, floor.pool_spread)
    u['uMaterialShape'] = (floor.elongation, floor.relief_bias, floor.column_height)
    u['uViewport'] = tuple(size)
    u['uBackdrop'] = tuple(environment.backdrop)
    u['uAmbient'] = tuple(floor.ambient)
    u['uFloorTint'] = tuple(floor.tint)
    u['uKey'] = tuple(recipe.key.light)
    columns = floor.reflection*(LIGHT_SHARE if ribbons_mirrored(recipe) else 1.)
    u['uFloor'] = (floor.tile, floor.micro_tile, columns, floor.f0)
    u['uFloorTone'] = (floor.albedo_gain, *floor.relief)
    u['uRipple'] = tuple(floor.ripple)
    u['uPuddles'], u['uRippleDrift'] = puddle_values(floor, now)
    u['uEye'] = tuple(eye)
    u['uForward'] = tuple(-np.asarray(view)[2, :3])
    u['uMist'] = environment.mist['uMist']
    u['uMistShape'] = (0., 0., 0., 0.) if mist_off else environment.mist['uMistShape']
    if lit and not mist_off:  # one integrated medium, sampled to this exact world-floor hit
        u['uFogView'] = fog_uniforms['uFogView']
        u['uFogLens'] = fog_uniforms['uFogLens']
        u['uFogRange'] = fog_uniforms['uFogRange']
    else:
        u['uFogRange'] = FOG_OFF['uFogRange']
    u['uSpecMode'] = 0 if flat else floor_light_pass(size, recipe, beads)[0]
    return u


def floor_prepass(values, size) -> dict:
    """The floor's pre-pass members: the full pass's with the reflection term alone (``uSpecMode`` 1) at its size."""
    return {**values, 'uSpecMode': 1, 'uViewport': tuple(size)}


__all__ = ["HISTORY_X_MIRROR", "capped", "field_receiver_values", "floor_light_pass", "floor_prepass", "floor_prepass_size",
           "floor_values", "fog_focus", "fog_grid", "frame_geometry", "history_grade", "history_mist", "history_mvp",
           "bead_view_size", "cloth_mirror_size", "medium_values", "mirror_values", "reflection_size", "ribbons_drawn_out", "ribbons_mirrored", "shadow_values", "sky_values"]
