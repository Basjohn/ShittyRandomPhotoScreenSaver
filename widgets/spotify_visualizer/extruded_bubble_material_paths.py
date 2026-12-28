"""Bounded logical material paths for GPU procedural EB populations.

Lagrangian material knots retain history while stream material moves through an
inlet. The GPU samples these frozen paths; it never advances a solver.
"""
from __future__ import annotations
import math
import numpy as np
from core.constants.extruded_bubble_world import WORLD_CENTER, WORLD_HALF, WORLD_UNIT

PATH_NODES = 128
CHAIN_PATHS = 240
CHAINS_PER_STEP = 12  # free chains per step of the Bead Chains Range (the renderer's _CHAINS_PER_STEP)
BEAD_CARRY = 5. / WORLD_UNIT
# A free chain enters and leaves the drawn population across a band of this many chains of fill (narrower only below
# two chains, so no fill still draws nothing), and the logical fill moves at most CHAIN_FADE_RATE chains a second: a
# chain takes at least CHAIN_FADE_BAND / CHAIN_FADE_RATE seconds to fade in or out, however the music moves the fill.
# With a one-chain band and the beat follower in the fill, a column at the fill's edge blinked off and on (2026-10-31).
CHAIN_FADE_BAND = 4.0
CHAIN_FADE_RATE = 4.0


SEED_STEPS = 0xffffff  # seeded_random's values are k / SEED_STEPS for a 24-bit integer k


def seeded_random(indices, salt):
    """The existing procedural 24-bit hash; stable CPU/GPU identities."""
    x = np.asarray(indices, dtype=np.uint32) * np.uint32(0x9e3779b9) ^ np.uint32((salt * 0x85ebca6b) & 0xffffffff)
    x ^= x >> 16; x *= np.uint32(0x7feb352d); x ^= x >> 15; x *= np.uint32(0x846ca68b); x ^= x >> 16
    return (x & SEED_STEPS).astype(np.float64) / float(SEED_STEPS)


# A SCENE population cycles over its inlet's track inside the tank (scene_entries' span). An inlet near the exit
# corner has a track of a few hundredths of a unit: its 160 beads were packed into it and wrapped around it faster
# than a frame, so at the emission face they landed somewhere new every frame, each along its own plume ray (the
# flickering starfish of Preset 9, N5.6), and a short track held a dense pinned clump. A cycle never shorter than
# this keeps a bead's spacing and step physical; the part of the cycle past the track is outside the tank, where
# the exit fade hides it. World units (about 1.3 tank heights). One value for the GPU (_SCENE_INLET_GLSL) and here.
SCENE_CYCLE_FLOOR = 12.0


def scene_cycles(spans):
    """The length each SCENE population cycles over: its track, never under SCENE_CYCLE_FLOOR."""
    return np.maximum(np.asarray(spans, dtype=float), SCENE_CYCLE_FLOOR)


def scene_entries(face_seed, uv, direction, weights):
    """Same physical inlet and exit lengths as sceneInlet in the procedural shader."""
    d = np.asarray(direction); half = np.asarray(WORLD_HALF); centre = np.asarray(WORLD_CENTER)
    choice = np.asarray(face_seed) * sum(weights)
    axis = np.where(choice < weights[0], 0, np.where(choice < weights[0]+weights[1],1,2))
    uv = np.asarray(uv)
    points = np.empty((len(axis),3))
    for k in range(3):
        mask = axis == k; other = [i for i in range(3) if i != k]
        points[mask,k] = centre[k] - np.sign(d[k]) * half[k]
        points[np.ix_(mask,other)] = centre[other] + (uv[mask]*2.-1.) * half[other]
    distances = np.full_like(points, 1e10)
    for k in range(3):
        if abs(d[k]) > 1e-6:
            distances[:,k] = (centre[k] + np.sign(d[k])*half[k] - points[:,k]) / d[k]
    return points, np.maximum(.001,np.min(distances,axis=1))


class KnotClock:
    """What a path's knots do in whole steps, in float64: each path's knot shift (how far its knot row has slid since the
    last whole knot), how many knots the row moves this step, and its phase offset (kept across a geometry edit). The
    drift log runs it, and the GPU solver's per-step knot decisions are this arithmetic, made once (no float64 in any
    shader).

    ``step`` is one logical step. It returns False while no history has begun (zero time or zero drift: nothing
    happens yet); otherwise it admits the step's rows (a new row starts fresh), rebases the phase offset at a
    geometry edit and moves the shift, leaving ``moved``, ``rate``, ``before`` (the shift the step started from)
    and the step's ``resized`` / ``edited`` events for the caller."""

    def __init__(self, nodes=PATH_NODES):
        self.nodes = nodes
        self.shift = self.phase_offset = self.spans = self.travel = None
        self.before = self.moved = self.rate = None
        self.resized = self.edited = False
        self._definition = None
        self._source = None  # the caller's (never mutated) definition array last seen, for an identity fast path

    def step(self, definition, base, spans, travel, speed, dt, amount) -> bool:
        if self.shift is None and (dt<=0 or amount==0.):
            return False
        count=len(definition)
        self.resized=self.shift is None or count!=len(self.shift)
        if self.shift is None:
            self.shift=np.zeros(count);self.phase_offset=np.zeros(count)
        elif count!=len(self.shift):
            # Keep the retained rows' state; a newly admitted row starts fresh, exactly as a new path would.
            keep=min(count,len(self.shift))
            shift=np.zeros(count);shift[:keep]=self.shift[:keep]
            phase_offset=np.zeros(count);phase_offset[:keep]=self.phase_offset[:keep]
            self.shift,self.phase_offset=shift,phase_offset
            self.spans=np.concatenate((self.spans[:keep],spans[keep:]))
            self.travel=np.concatenate((self.travel[:keep],travel[keep:]))
            self._definition=np.concatenate((self._definition[:keep],definition[keep:]))
            self._source=None
        self.edited=(self._definition is not None and base is not self._source
                     and not np.array_equal(definition,self._definition))
        if self.edited:
            # Preserve progress phase at a path edit.
            self.phase_offset=np.mod(self.phase_offset+self.travel/self.spans-self.travel/spans,1.)
        self.before=self.shift
        self.rate=np.asarray(speed)/spans
        shifted=self.shift+self.rate*dt
        step=1./(self.nodes-3.)
        self.moved=np.floor(shifted/step+1e-10).astype(np.intp)
        self.shift=shifted-self.moved*step
        self.spans,self.travel=spans.copy(),travel.copy()
        if base is not self._source:
            # The caller's cached geometry is never mutated: the same object means the same definition.
            self._definition=definition.copy();self._source=base
        return True


def drawable_chains(bead_chains) -> int:
    """The most free chains the renderer can ever draw for this Bead Chains Range (its high end x chains per step at
    the full particle share); rows past it are never read, so the logical side need not solve them."""
    return min(CHAIN_PATHS, math.ceil(max(float(v) for v in bead_chains) * CHAINS_PER_STEP))


def chain_band(fill: float) -> float:
    """How many chains of fill the edge of the free-chain population fades across (the bead shader's band)."""
    return min(CHAIN_FADE_BAND, max(1.0, 2.0 * float(fill)))


def chain_opacity(fill: float, chain: int) -> float:
    """Free chain ``chain``'s population opacity at this fill; the opacities sum to the fill. Mirrors the shader."""
    return min(1.0, max(0.0, (float(fill) - (chain + 0.5)) / chain_band(fill) + 0.5))


def chain_draw_count(fill: float, bead_chains) -> int:
    """The chains whose population opacity can be above zero at this fill, within the rows the logical side solves."""
    fill = float(fill)
    if fill <= 0.0:
        return 0
    return max(0, min(drawable_chains(bead_chains), math.ceil(fill + 0.5 * chain_band(fill) - 0.5)))


def chain_geometry(controls, direction, across, depth_axis, face_weights, nodes=PATH_NODES, paths=CHAIN_PATHS):
    """The first ``paths`` stable chains: each row depends only on its own seeded identity."""
    from core.settings.visualizer_paths import world_point
    ids=np.arange(paths,dtype=np.uint32)
    source=np.asarray(world_point(controls.stream_path[:3],WORLD_HALF))
    end=np.asarray(world_point(controls.stream_path[3:],WORLD_HALF))
    if controls.emission_geometry=='SCENE':
        start,spans=scene_entries(seeded_random(ids,31),
            np.stack((seeded_random(ids,32),seeded_random(ids,33)),axis=-1),direction,face_weights)
        spans=scene_cycles(spans)
    else:
        width=min(WORLD_HALF[0],WORLD_HALF[2])*.28*controls.particle_spread
        start=(source+np.asarray(across)[None,:]*(seeded_random(ids,1)*2.-1.)[:,None]*width
               +np.asarray(depth_axis)[None,:]*(seeded_random(ids,3)*2.-1.)[:,None]*width)
        spans=np.full(paths,np.linalg.norm(end-source))
    q=np.linspace(0.,1.,nodes)
    base=start[:,None,:]+np.asarray(direction)[None,None,:]*spans[:,None,None]*q[None,:,None]
    return base,spans,BEAD_CARRY*(.7+.6*seeded_random(ids,5)),6.2832*seeded_random(ids,6)


def cloud_geometry(controls, direction, across, depth_axis, face_weights, family, count):
    """Stable seeded bases of actual GPU motes, cached until authored geometry changes."""
    from core.settings.visualizer_paths import world_point
    ids=np.arange(count,dtype=np.uint32)
    salts=(13,14,15,34) if family=='snow' else (1,3,5,23)
    seed=np.stack([seeded_random(ids,salt) for salt in salts[:3]],axis=-1)
    source=np.asarray(world_point(controls.stream_path[:3],WORLD_HALF))
    end=np.asarray(world_point(controls.stream_path[3:],WORLD_HALF))
    if controls.emission_geometry=='SCENE':
        start,spans=scene_entries(seeded_random(ids,salts[3]),seed[:,(0,2)],direction,face_weights)
        spans=scene_cycles(spans)
    else:
        if family=='specks':
            transverse=np.cross(direction,(0.,1.,0.) if abs(direction[1])<.9 else (0.,0.,1.))
            transverse/=np.linalg.norm(transverse);deep=np.cross(direction,transverse);width=.52
        else:
            transverse,deep=np.asarray(across),np.asarray(depth_axis);width=.46
        width*=min(WORLD_HALF[0],WORLD_HALF[2])*controls.particle_spread
        start=source+transverse[None,:]*(seed[:,0]*2.-1.)[:,None]*width+deep[None,:]*(seed[:,2]*2.-1.)[:,None]*width
        spans=np.full(count,np.linalg.norm(end-source))
    return start,spans,seed[:,1],8./WORLD_UNIT if family=='snow' else .30,6.2832*seeded_random(ids,6)
