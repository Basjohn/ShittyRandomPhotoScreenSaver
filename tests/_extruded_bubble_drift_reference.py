"""The CPU reference of Extruded Bubble's free drift, in float64: what the GPU solver
(``rendering/quick/visualizer/implementations/extruded_bubble_drift_solver.py``) is checked against. The product never ran it
since the solver came."""
from __future__ import annotations

import numpy as np

from widgets.spotify_visualizer.extruded_bubble_drift import DRIFT_DIRECTIONS, velocity
from widgets.spotify_visualizer.extruded_bubble_drift_log import FAMILIES, STEP_INDEX, chain_inputs, unpack_steps
from widgets.spotify_visualizer.extruded_bubble_material_paths import PATH_NODES, KnotClock


class MaterialPaths:
    """Lagrangian material knots, with two boundary ghosts and no resampling diffusion.

    Knots move through progress with the stream and integrate physical drift at
    their own current positions. A bounded ring reindex preserves every retained
    knot; only fresh upstream material starts at zero. The renderer interpolates
    once between knots, including true inlet/outlet neighbours. The knot shift,
    the knot steps and the phase offset are the ``KnotClock``'s.
    """
    def __init__(self, nodes=PATH_NODES):
        if nodes < 5:
            raise ValueError('Material paths need interior knots and boundary ghosts')
        self.nodes = nodes
        self.progress = (np.arange(nodes)-1.)/(nodes-3.)
        self.displacement = None
        self.base = None
        self.clock = KnotClock(nodes)

    shift = property(lambda self: self.clock.shift)
    phase_offset = property(lambda self: self.clock.phase_offset)
    spans = property(lambda self: self.clock.spans)
    travel = property(lambda self: self.clock.travel)

    def _resize(self, definition):
        """Keep the retained rows' displacement; a newly admitted row starts fresh, exactly as a new path would."""
        keep = min(len(definition), len(self.displacement))
        displacement = np.zeros_like(definition); displacement[:keep] = self.displacement[:keep]
        fresh = definition[keep:, :1] + (definition[keep:, -1:] - definition[keep:, :1]) * self.progress[None, :, None]
        self.displacement = displacement
        self.base = np.concatenate((self.base[:keep], fresh))

    def _sample(self, rows, coordinates, *, linear=True):
        at = (np.asarray(coordinates)-self.shift[:,None])*(self.nodes-3.)+1.
        at = np.clip(at,0.,self.nodes-1.)
        low=np.floor(at).astype(np.intp);high=np.minimum(low+1,self.nodes-1)
        path=np.arange(len(rows))[:,None];f=(at-low)[...,None]
        return rows[path,low]*(1.-f)+rows[path,high]*f

    def advance(self, base, spans, travel, speed, phases, dt, *, kind, phase, direction, across, depth_axis,
                origin, amount):
        definition=np.asarray(base);spans=np.asarray(spans);travel=np.asarray(travel)
        if definition.ndim!=3 or definition.shape[1:]!=(self.nodes,3):
            raise ValueError('Material paths require complete world-space inlet/exit rows')
        clock=self.clock
        if not clock.step(definition,base,spans,travel,speed,dt,amount):
            return None
        if self.displacement is None:
            self.displacement=np.zeros_like(definition)
        elif clock.resized:
            self._resize(definition)
        if clock.edited:
            # Preserve progress phase (the clock's phase offset) and world centreline at a path edit.
            # Static bead arc/scatter is still authored by the existing shader;
            # this does not claim to preserve that independently edited geometry.
            q=self.progress[None,:]+clock.before[:,None]
            new_base=definition[:,:1]+(definition[:,-1:]-definition[:,:1])*q[...,None]
            self.displacement += self.base-new_base
        rate,moved=clock.rate,clock.moved
        if np.any(moved):
            # Only the paths that advanced a knot shift their history; the others keep theirs as it is.
            rows=np.flatnonzero(moved)
            source=np.arange(self.nodes)[None,:]-moved[rows,None]
            shifted_rows=self.displacement[rows[:,None],np.maximum(source,0)]
            shifted_rows[source<0]=0.
            self.displacement[rows]=shifted_rows
        q=self.progress[None,:]+self.shift[:,None]
        node_base=definition[:,:1]+(definition[:,-1:]-definition[:,:1])*q[...,None]
        world=node_base+self.displacement
        field=velocity(kind,tuple(world[...,i] for i in range(3)),np.asarray(phases)[:,None],phase,
                       direction,across,depth_axis,origin,amount,ops=np)
        available=np.maximum(0.,np.minimum(dt,q/np.maximum(rate[:,None],1e-12)))
        for axis,component in enumerate(field):
            self.displacement[...,axis] += component*available
        self.displacement[q<=0.]=0.
        self.base=node_base
        return self.displacement


class ProceduralOffsets:
    """Batched physical drift for stable GPU mote IDs, with no per-mote Python objects.

    The shader's existing analytic stream bases remain authoritative. Only extra
    displacement/phase crosses the snapshot. Reset at actual inlet recycling is
    explicitly invisible for one logical sample, never a visible offset reset.
    """
    def __init__(self):
        self.displacement=np.zeros((0,3))
        self.phase_offset=np.zeros(0)
        self.previous_base=np.zeros((0,3))
        self.geometry_key=None
        self.spans=np.zeros(0);self.carry=0.;self.travel=0.
        self._geometry=self._progress=None  # last call's geometry object and progress, reused when unchanged

    def advance(self, geometry, key, travel, speed, dt, *, kind, phase, direction, across, depth_axis, origin, amount):
        start,spans,seed,carry,phases=geometry
        count=len(seed);old_count=len(self.displacement);overlap=min(count,old_count)
        if count!=old_count:
            offsets=np.zeros((count,3));offsets[:overlap]=self.displacement[:overlap]
            phase_offsets=np.zeros(count);phase_offsets[:overlap]=self.phase_offset[:overlap]
            self.displacement,self.phase_offset=offsets,phase_offsets
        if self.geometry_key is not None and key!=self.geometry_key:
            self.phase_offset[:overlap]=np.mod(self.phase_offset[:overlap]
                +self.travel*self.carry/self.spans[:overlap]-self.travel*carry/spans[:overlap],1.)
            previous_q=np.mod(seed[:overlap]+self.travel*carry/spans[:overlap]+self.phase_offset[:overlap],1.)
            new_previous_base=start[:overlap]+np.asarray(direction)[None,:]*(previous_q*spans[:overlap])[:,None]
            self.displacement[:overlap]+=self.previous_base[:overlap]-new_previous_base
        if geometry is self._geometry and key==self.geometry_key and count==old_count:
            previous_q=self._progress   # the same expression over the same arrays as last call's progress
        else:
            previous_q=np.mod(seed+self.travel*carry/spans+self.phase_offset,1.)
        progress=np.mod(seed+travel*carry/spans+self.phase_offset,1.)
        recycled=(progress<previous_q-1e-10)|((travel-self.travel)*carry/spans>=1.) if old_count else np.zeros(count,dtype=bool)
        self.displacement[recycled]=0.
        base=start+np.asarray(direction)[None,:]*(progress*spans)[:,None]
        world=base+self.displacement
        field=velocity(kind,tuple(world.T),phases,phase,direction,across,depth_axis,origin,amount,ops=np)
        available=np.where(recycled,np.minimum(dt,progress*spans/max(speed*carry,1e-12)),dt)
        for axis,component in enumerate(field):
            self.displacement[:,axis]+=component*available
        packed=np.empty((count,4),dtype=np.float32);packed[:,:3]=self.displacement
        # Publish resolved progress too: the renderer must not independently
        # round a lifetime wrap from a large travel/span quotient.
        packed[:,3]=progress-recycled.astype(float)
        self.previous_base=base;self.spans=spans;self.carry=carry;self.travel=travel;self.geometry_key=key
        self._geometry,self._progress=geometry,progress
        return packed


class MaterialDriftReference:
    """CPU reference for the GPU drift solver: integrates the published log with the original
    ``MaterialPaths`` / ``ProceduralOffsets`` and packs the payloads (chain rows, snow, specks) the renderer
    reads. Consumes snapshots in order, applying each step once, exactly as the solver does."""

    def __init__(self) -> None:
        self.serial = 0
        self._state: dict[str, tuple] = {}   # name -> (revision, integrator, its descriptor)
        self.payload: dict[str, bytes] = {}

    def apply(self, families, steps: bytes) -> dict[str, bytes]:
        rows = unpack_steps(steps)
        live = {f.family: f for f in families}
        for name in tuple(self._state):
            if name not in live:
                del self._state[name]
                self.payload.pop(name, None)
        for record in rows:
            serial = int(record[STEP_INDEX["serial"]])
            if serial <= self.serial:
                continue
            self.serial = serial
            for name, family in live.items():
                revision, paths, applied = self._state.get(name, (0, None, None))
                if serial < family.first_serial:
                    # A step of the revision this one continues from, not yet applied: on the old geometry.
                    if paths is not None and revision == family.rebase_from:
                        self.payload[name] = _reference_step(name, applied, paths, record)
                    continue
                if paths is None or (revision != family.revision and family.rebase_from != revision):
                    paths = MaterialPaths() if name == "chains" else ProceduralOffsets()
                self._state[name] = (family.revision, paths, family)
                self.payload[name] = _reference_step(name, family, paths, record)
        return {name: self.payload[name] for name in FAMILIES if name in self.payload and name in live}


def _field(record) -> dict:
    r = STEP_INDEX
    return dict(kind=DRIFT_DIRECTIONS[int(record[r["kind"]])], phase=float(record[r["phase"]]),
                direction=tuple(float(v) for v in record[r["direction_x"]:r["direction_z"] + 1]),
                across=tuple(float(v) for v in record[r["across_x"]:r["across_z"] + 1]),
                depth_axis=tuple(float(v) for v in record[r["depth_x"]:r["depth_z"] + 1]),
                origin=tuple(float(v) for v in record[r["origin_x"]:r["origin_z"] + 1]))


def _reference_step(name, family, paths, record) -> bytes:
    r = STEP_INDEX
    layer = "chain" if name == "chains" else "cloud"
    dt, travel, speed = (float(record[r["dt"]]), float(record[r[f"{layer}_travel"]]),
                         float(record[r[f"{layer}_speed"]]))
    amount = float(record[r[f"amount_{name}"]])
    if name == "chains":
        base, spans, travel, speed, phases = chain_inputs(family.source, int(record[r["chain_rows"]]), travel, speed)
        displacement = paths.advance(base, spans, travel, speed, phases, dt, amount=amount, **_field(record))
        if displacement is None:
            return b""
        packed = np.zeros((*displacement.shape[:2], 4), dtype=np.float32)
        packed[..., :3] = displacement
        packed[:, 0, 3] = paths.shift; packed[:, 1, 3] = paths.phase_offset
        return packed.tobytes()
    count = int(record[r[f"count_{name}"]])
    start, spans, seed, carry, phases = family.source
    geometry = (start[:count], spans[:count], seed[:count], carry, phases[:count])
    key = (family.revision, count)
    return paths.advance(geometry, key, travel, speed, dt, amount=amount, **_field(record)).tobytes()
