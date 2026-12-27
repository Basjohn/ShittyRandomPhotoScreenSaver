"""Waveform's scene values computed per frame for its passes (moved 8 Dec, step 6, from the Python GL renderer's
modules that drew them: ``floor_give``, ``fog_volume``, ``pulse_rim``, ``waveform``, ``waveform_field``): GL-free, so
Waveform's native record never loads PyOpenGL (those modules import them back)."""
from __future__ import annotations

from core.waveform_ribbon_dynamics import PULSE_GRID
from rendering.gl_programs.mist import FOG_TEXTURE_UNIT
from rendering.gl_programs.ribbon import RIBBON_GRADE_STOPS
from rendering.quick.scene3d.ribbon_values import GRADE_STOPS
from rendering.quick.scene3d.ribbon_values import ribbon_grade
from functools import lru_cache
import math
import numpy as np


# The field fades to the plane over this many world units inside each end of its span: no edge in the floor.
EDGE_FADE=8.

def floor_give_values(packet,*,translation,floor,contact,camber,side=1.):
    """(sections' dispatch members, blur's dispatch members, ``uFloorGive``) of the yielding floor (GL-free, N5.4: the
    Python dispatches' and the native record's one owner)."""
    first,last,samples=floor.give_span;samples=int(samples)
    height,gap,_softness=(float(v) for v in contact)
    step=(last-first)/(samples-1)
    # The grade stays zero: the sections read only the light's presence.
    sections={'uFieldOrigin':(*(float(a+b) for a,b in zip(packet.world_origin,translation)),packet.instances),
              'uFieldSide':float(side),'uGrade':(0.,0.,0.,0.),'uGradeStops':[(0.,0.,0.,0.)]*RIBBON_GRADE_STOPS,
              'uGiveSpan':(first,last,samples,EDGE_FADE),'uGiveShape':(height+gap,floor.give_softness,float(camber),0.)}
    blur={'uGiveBlur':(samples,floor.give_blur/step,floor.give,floor.give_radius)}
    return sections,blur,(first-.5*step,1./(last-first+step),floor.give_depth,step)


def fog_volume_values(*, view, lens, depth_range, grid, focus_depth=0.):
    """(the dispatches' volume members, the receivers' mist members) of one camera's volume (GL-free, N5.4: the Python
    dispatch's and the native record's one owner). ``view``: world->view (4x4, numpy row-major); ``lens``: Perspective
    (tangent x, y); ``depth_range``: positive (near, far) view depth; ``grid``: the volume's (x, y, slices)."""
    view = np.asarray(view, float)
    near, far = (float(v) for v in depth_range)
    if (view.shape != (4, 4) or not np.isfinite(view).all() or not near < far
            or not all(math.isfinite(v) for v in (near,far)) or near<=0):
        raise ValueError('Fog update needs a finite ordered positive depth range')
    ext_x, ext_y = float(lens[0]), float(lens[1])
    if not (ext_x > 0 and ext_y > 0 and math.isfinite(ext_x) and math.isfinite(ext_y)):
        raise ValueError('Fog lens extents must be finite and positive')
    focus=float(focus_depth)
    if not math.isfinite(focus) or (focus!=0. and not near<focus<far):
        raise ValueError('Fog focus must lie inside the admitted depth interval')
    lens4 = (ext_x, ext_y, 0., 4. if focus else 0.)  # .z unused (was the retired Orthographic flag)
    range4 = (near, far, float(grid[2]), 1.+focus)
    # std140 mat4 is column-major: the inverse view's columns (as glUniformMatrix4fv with transpose did).
    inverse = tuple(np.linalg.inv(view).astype(np.float32).flatten(order='F'))
    return ({"uFogInvView": inverse, "uFogLens": lens4, "uFogRange": range4},
            dict(uFogVolume=FOG_TEXTURE_UNIT, uFogView=tuple(view.flatten(order='F')), uFogLens=lens4, uFogRange=range4))


FIRST, LAST, SAMPLES = float(PULSE_GRID[0]), float(PULSE_GRID[-1]), int(PULSE_GRID.size)

STEP = (LAST-FIRST)/(SAMPLES-1)

# Spread of the shader's three binomial taps (world units along the history axis): the brightening fades softly
# along the rim, a little wider than the authored band, never ending in a hard edge.
SPREAD = .75

# Response = CEILING*tanh((field/REFERENCE)^2/CEILING). REFERENCE is a passing swell's level in the visible span on
# recorded music for a swell carrying half the injection, as each Centre Out swell does (an edge swell seen at full
# strength publishes core.waveform_ribbon_dynamics.RIM_EDGE_SHARE of its level; 5 Nov: in-view peak p90 .12), so Pulse Rim k
# lights a passing swell's rims to about 1+k times and leaves the plateau near 1+k/4; CEILING bounds a strong or
# Whole Swell (1+2k at most).
REFERENCE, CEILING = .12, 2.

def pulse_rim_values(strength) -> tuple[tuple, tuple]:
    """(``uPulseRim``, ``uPulseRimShape``) of the light pass at Pulse Rim ``strength`` (GL-free, N5.4)."""
    length = LAST-FIRST+STEP
    # Sample i's centre is PULSE_GRID[i]; beyond the grid the edge value continues (as ``pulse_at`` does).
    return (FIRST-.5*STEP, 1./length, float(strength), SPREAD/length), (1./REFERENCE, CEILING)


def gradient_at(stops, t) -> np.ndarray:
    """Colours of gradient nodes ``((position, rgb), ...)`` at positions ``t``, exactly as RIBBON_GRADE_GLSL eases
    between neighbouring nodes."""
    t = np.asarray(t, float)
    colour = np.broadcast_to(np.asarray(stops[0][1], float), t.shape + (3,)).copy()
    for (p0, _), (p1, c1) in zip(stops, stops[1:]):
        u = np.clip((t - p0)/(p1 - p0), 0., 1.)
        colour += (np.asarray(c1, float) - colour)*(u*u*(3. - 2.*u))[..., None]
    return colour

def colour_grade(recipe, react: float) -> tuple:
    """(nodes, x range, sheet share, mist share) from the recipe's low/high gradients at a reactivity: both are
    evaluated at the union of their node positions and blended linearly there."""
    react = min(max(float(react), 0.), 1.)
    positions, a, b = _gradients(*(tuple((float(p), tuple(map(float, colour))) for p, colour in recipe.palette[end])
                                   for end in ('low', 'high')))
    nodes = tuple(zip(positions, map(tuple, np.clip(a + (b - a)*react, 0., 1.).tolist())))
    return (nodes, recipe.grade_range, *recipe.grade_share)


@lru_cache(maxsize=8)
def _gradients(low, high) -> tuple:
    """(the union of both gradients' node positions, ``low``'s colours there, ``high``'s): a palette's, not a frame's."""
    positions = tuple(sorted({p for p, _ in (*low, *high)}))
    if len(positions) > GRADE_STOPS:
        raise ValueError(f'The low and high gradients together use more than {GRADE_STOPS} node positions')
    return positions, gradient_at(low, positions), gradient_at(high, positions)


def field_values(packet,*,translation,span,grade,side=1.):
    """The world field's dispatch members (GL-free, N5.4: the Python dispatch's and the native record's one owner)."""
    first,last,samples=span
    values=ribbon_grade(grade[0],grade[1],grade[3])
    return {'uFieldOrigin':(*(float(a+b) for a,b in zip(packet.world_origin,translation)),packet.instances),
            'uFieldSide':float(side),'uGrade':tuple(values['uGrade']),
            'uGradeStops':[tuple(stop) for stop in np.asarray(values['uGradeStops'],np.float32).reshape(6,4)],
            'uFieldSpan':(first,last,int(samples),packet.instances)}
