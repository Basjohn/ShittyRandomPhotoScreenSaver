"""Extruded Bubble's free-drift step log: what the GPU drift solver integrates, published by the logical tick.

The logical tick no longer integrates the free chains, marine snow and specks. Each tick it records one step
(``STEP_FIELDS``: dt, motion phase, each layer's travel and speed (the chains ride the microbubbles', snow and specks
the particles': each the stream's speed times its Reactivity), each family's signed drift amount, the cloud counts and
the field basis) and keeps the last ``STEP_HISTORY`` of them. The float64 work the GPU must not do is done here,
once per step: the field's growing phase arguments reduced mod 2 pi and the clouds' travel split into a float pair
(fields of the step), and each free chain's knot decision (``KnotDecisions``: the reference's own ``KnotClock``), kept beside
the steps as ``knots`` (``chain_rows`` ``KNOT_DECISION`` records per step). Each active family carries an immutable
``DriftFamily`` descriptor: its stable seeded geometry, which changes only when its geometry is edited (a new
``revision`` that continues from the previous one) or grows. The renderer applies every step it has not applied,
in order, to persistent per-mote state (``rendering/quick/visualizer/implementations/extruded_bubble_drift_solver``);
nothing is read back. ``MaterialDriftReference`` integrates the same log on the CPU with the original
``MaterialPaths`` / ``ProceduralOffsets`` and packs the payloads the renderer reads: the reference the GPU solver
is checked against.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
import itertools
import math

import numpy as np

from widgets.spotify_visualizer.extruded_bubble_drift import DRIFT_DIRECTIONS, PHASE_RATES
from widgets.spotify_visualizer.extruded_bubble_material_paths import PATH_NODES, SEED_STEPS, KnotClock

FAMILIES = ("chains", "snow", "specks")
STEP_FIELDS = ("serial", "dt", "phase", "chain_travel", "chain_speed", "cloud_travel", "cloud_speed", "kind",
               "amount_chains", "amount_snow", "amount_specks", "count_snow", "count_specks", "chain_rows",
               "direction_x", "direction_y", "direction_z", "across_x", "across_y", "across_z",
               "depth_x", "depth_y", "depth_z", "origin_x", "origin_y", "origin_z",
               # Published for the GPU, exactly float32 values: t x PHASE_RATES mod 2 pi, and the clouds' travel's
               # float pair.
               "angle_wander", "angle_wander_2", "angle_deep", "angle_swish", "cloud_travel_high", "cloud_travel_low")
STEP_FLOATS = len(STEP_FIELDS)
STEP_INDEX = {name: index for index, name in enumerate(STEP_FIELDS)}
STEP_HISTORY = 128  # ~1.4 s of logical ticks: a render gap longer than this restarts drift (a lifecycle event)
# Geometry rows, all float32 (no shader reads a double): chains as three vec4s (start, span), (end, carry),
# (phase, 0, 0, 0), their knot steps being published decisions; clouds as two vec4s (start, span),
# (seed head, phase, carry / span as a float pair), the seed and the quotient rebuilt as pairs on the GPU.
CHAIN_GEOMETRY_FLOATS = 12
CHAIN_GEOMETRY_BYTES, CLOUD_GEOMETRY_BYTES = 4 * CHAIN_GEOMETRY_FLOATS, 32
_REVISIONS = itertools.count(1)


@dataclass(frozen=True, eq=False)
class DriftFamily:
    """One active drift family's geometry. ``revision`` is globally unique; ``rebase_from`` names the revision
    this one continues from after a geometry edit (0: fresh history). ``first_serial`` is the step that began
    this revision. ``capacity`` is the number of geometry rows; ``source`` keeps the float64 arrays for the CPU
    reference (never mutated). Canonical logical capture uses ``render_descriptor`` so those arrays remain on the
    simulation side of both in-process and worker presentation."""

    family: str
    revision: int
    rebase_from: int
    first_serial: int
    capacity: int
    geometry: bytes
    carry: float = 0.0
    source: tuple = field(default=(), repr=False)

    @property
    def render_descriptor(self) -> DriftFamily:
        """One source-free descriptor per immutable geometry snapshot; its packed bytes are shared, never copied."""
        if not self.source:
            return self
        descriptor = self.__dict__.get('_render_descriptor')
        if descriptor is None:
            descriptor = replace(self, source=())
            object.__setattr__(self, '_render_descriptor', descriptor)
        return descriptor


_TAU = 2.0 * math.pi
_SEED_HEAD = 2.0 ** -24


def reduced_angles(t: float) -> tuple[float, ...]:
    """The drift field's ever-growing phase arguments ``t x rate`` (``PHASE_RATES``), reduced mod 2 pi in float64
    and narrowed to float32 values: the GPU adds the bounded per-member term and takes ``sin`` in 32-bit."""
    return tuple(float(np.float32(math.fmod(t * rate, _TAU))) for rate in PHASE_RATES)


def float_pair(values):
    """``values`` (float64) as a high and a low float32 whose sum keeps about 48 significant bits."""
    values = np.asarray(values, dtype=np.float64)
    high = values.astype(np.float32)
    return high, (values - high.astype(np.float64)).astype(np.float32)


def seed_heads(seed) -> np.ndarray:
    """Cloud seeds as float32 heads ``k / 2^24``: a seed is ``k / (2^24 - 1)`` (``seeded_random``), which is
    ``head + head / 2^24`` to within 2^-48, so the GPU rebuilds the whole seed as a pair from the head alone."""
    seed = np.asarray(seed, dtype=np.float64)
    steps = np.rint(seed * SEED_STEPS)
    if not np.array_equal(steps / float(SEED_STEPS), seed):
        raise ValueError("Extruded Bubble cloud seeds must be seeded_random values")
    return (steps * _SEED_HEAD).astype(np.float32)


def pack_geometry(family: str, geometry) -> bytes:
    if family == "chains":
        base, spans, carry, phases = geometry
        rows = np.zeros((len(spans), CHAIN_GEOMETRY_FLOATS), dtype=np.float32)
        rows[:, 0:3] = base[:, 0]; rows[:, 3] = spans
        rows[:, 4:7] = base[:, -1]; rows[:, 7] = carry
        rows[:, 8] = phases
    else:
        start, spans, seed, carry, phases = geometry
        rows = np.zeros((len(spans), 2, 4), dtype=np.float32)
        rows[:, 0, :3] = start; rows[:, 0, 3] = spans
        rows[:, 1, 0] = seed_heads(seed); rows[:, 1, 1] = phases
        rows[:, 1, 2], rows[:, 1, 3] = float_pair(carry / np.asarray(spans, dtype=np.float64))
    return rows.tobytes()


@dataclass
class _Live:
    descriptor: DriftFamily
    key: tuple
    lifetime: float           # travel after which every knot/mote has recycled at least once
    zero_from: float | None = None
    edited: bool = False
    knots: KnotDecisions | None = None   # the free chains' knot clock (it continues across an edit, as the reference)


class DriftLog:
    """The simulation's free-drift log: descriptors and the step history (one owner per simulation).

    ``serial``: the step serial to continue after. A simulation reset starts a new log from the old one's serial, so
    the steps stay increasing for every consumer of the stream: a reset inside a render activation (the capture's
    source identity catching up, a clock step back) once restarted them at 1, and the native route's projector refused
    each record as "drift serial went backwards" until the new steps passed the old ones (R-266).
    """

    def __init__(self, serial: int = 0) -> None:
        self.serial = int(serial)
        self._live: dict[str, _Live] = {}
        self._steps: deque[bytes] = deque(maxlen=STEP_HISTORY)
        self._knots: deque[bytes] = deque(maxlen=STEP_HISTORY)   # beside each step: its chains' knot decisions
        self.families: tuple[DriftFamily, ...] = ()
        self.steps: bytes = b""
        self.knots: bytes = b""

    def family(self, name: str) -> DriftFamily | None:
        live = self._live.get(name)
        return live.descriptor if live is not None else None

    def retire(self, name: str) -> None:
        self._live.pop(name, None)

    def admit(self, name: str, key: tuple, capacity: int, make_geometry, lifetime_of) -> None:
        """Make ``name`` live for this tick's step with geometry for at least ``capacity`` rows.

        ``key`` identifies the geometry apart from its row count; a different key is an edit (a new revision
        continuing from the old one), a larger capacity only extends the rows (same stable seeded prefix)."""
        live = self._live.get(name)
        serial = self.serial + 1
        if live is not None and live.key == key and live.descriptor.capacity == capacity:
            return
        geometry = make_geometry(capacity)
        carry = float(geometry[3]) if name != "chains" else 0.0
        packed = pack_geometry(name, geometry)
        if live is not None and live.key == key:
            # Only the row count changed: keep the revision (rows are a stable prefix) and its history.
            old = live.descriptor
            live.descriptor = DriftFamily(name, old.revision, old.rebase_from, old.first_serial, capacity, packed,
                                          carry, geometry)
            live.lifetime = lifetime_of(geometry)
            return
        descriptor = DriftFamily(name, next(_REVISIONS), live.descriptor.revision if live is not None else 0,
                                 serial, capacity, packed, carry, geometry)
        # An edit continues the old history with a phase offset, which never decays: such a family never retires.
        knots = (live.knots if live is not None else KnotDecisions()) if name == "chains" else None
        self._live[name] = _Live(descriptor, key, lifetime_of(geometry), None, live is not None, knots)

    def record(self, *, dt, phase, chain, cloud, kind, amounts, counts, chain_rows, direction, across, depth_axis,
               origin) -> None:
        """Close this tick: publish one step and the live descriptors. ``chain`` and ``cloud``: the (travel, speed)
        the chains and the clouds (snow, specks) ride."""
        self.serial += 1
        if not self._live:
            self.families, self.steps = (), b"".join(self._steps) if self._steps else b""
            self.knots = b"".join(self._knots) if self._knots else b""
            return
        (chain_travel, chain_speed), (cloud_travel, cloud_speed) = chain, cloud
        high, low = float_pair(cloud_travel)
        row = np.array((self.serial, dt, phase, chain_travel, chain_speed, cloud_travel, cloud_speed,
                        float(DRIFT_DIRECTIONS.index(kind)),
                        amounts.get("chains", 0.0), amounts.get("snow", 0.0), amounts.get("specks", 0.0),
                        counts.get("snow", 0), counts.get("specks", 0), chain_rows,
                        *direction, *across, *depth_axis, *origin, *reduced_angles(phase), high, low),
                       dtype=np.float64)
        chains = self._live.get("chains")
        self._steps.append(row.tobytes())
        self._knots.append(chains.knots.step(chains.descriptor.source, chain_rows, chain_travel, chain_speed, dt,
                                             amounts.get("chains", 0.0)) if chains is not None else b"")
        self.families = tuple(self._live[name].descriptor for name in FAMILIES if name in self._live)
        self.steps = b"".join(self._steps)
        self.knots = b"".join(self._knots)

    def zero_gain(self, name: str, travel: float, zero: bool) -> bool:
        """Track a family whose signed drift is zero; True once it holds no displacement and can retire.

        Every knot/mote has recycled (and restarted from zero) once its layer has carried it a full lifetime
        (``travel``: the family's own layer travel) since the drift reached zero; an edited family keeps a phase offset and never retires this way."""
        live = self._live[name]
        if not zero:
            live.zero_from = None
            return False
        if live.zero_from is None:
            live.zero_from = travel
        return not live.edited and travel - live.zero_from >= live.lifetime


def chain_lifetime(geometry) -> float:
    _base, spans, carry, _phases = geometry
    # A knot retires after its progress passes the outlet ghost: one span plus two knot spacings.
    return float(np.max(spans / carry)) * (1.0 + 2.0 / (PATH_NODES - 3)) if len(spans) else 0.0


def cloud_lifetime(geometry) -> float:
    _start, spans, _seed, carry, _phases = geometry
    return float(np.max(spans)) / float(carry) if len(spans) else 0.0


def unpack_steps(steps: bytes) -> np.ndarray:
    if len(steps) % (8 * STEP_FLOATS):
        raise ValueError("Extruded Bubble drift steps must be whole float64 records")
    return np.frombuffer(steps, dtype=np.float64).reshape(-1, STEP_FLOATS)


def knot_starts(records: np.ndarray) -> np.ndarray:
    """Where each step's knot decisions begin in the knots beside ``records`` (in records), and the total last."""
    rows = records[:, STEP_INDEX["chain_rows"]].astype(np.int64)
    return np.concatenate(((0,), np.cumsum(rows)))


def newest_knots(steps: bytes, knots: bytes) -> tuple[bytes, bytes]:
    """The newest step of a published history and its knot decisions (a sparse capture keeps each step once)."""
    newest = steps[-8 * STEP_FLOATS:]
    rows = int(np.frombuffer(newest, dtype=np.float64)[STEP_INDEX["chain_rows"]])
    return newest, (knots[len(knots) - rows * KNOT_DECISION_BYTES:] if rows else b"")


class MaterialDriftReference:
    """CPU reference for the GPU drift solver: integrates the published log with the original
    ``MaterialPaths`` / ``ProceduralOffsets`` and packs the payloads (chain rows, snow, specks) the renderer
    reads. Consumes snapshots in order, applying each step once, exactly as the solver does."""

    def __init__(self) -> None:
        self.serial = 0
        self._state: dict[str, tuple] = {}   # name -> (revision, integrator, its descriptor)
        self.payload: dict[str, bytes] = {}

    def apply(self, families, steps: bytes) -> dict[str, bytes]:
        from widgets.spotify_visualizer.extruded_bubble_material_paths import MaterialPaths, ProceduralOffsets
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


# One chain's knot decision for one step, as the GPU solver reads it: the shift after the step (float32, in
# [0, 1/(PATH_NODES-3))), the phase offset after the step (float32) and how many knots the row moves (int32).
KNOT_DECISION = np.dtype([("shift", "<f4"), ("phase_offset", "<f4"), ("moved", "<i4")])
KNOT_DECISION_BYTES = KNOT_DECISION.itemsize


class KnotDecisions:
    """The free chains' knot clock on the logical side: the reference's own ``KnotClock`` arithmetic, in float64,
    run once per step over the same inputs ``MaterialPaths`` reads (``chain_inputs``). ``step`` returns the step's
    ``chain_rows`` decisions as ``KNOT_DECISION`` records; before any history has begun (no time or no drift yet)
    every row holds still with no shift, as the reference does."""

    def __init__(self) -> None:
        self.clock = KnotClock()

    def step(self, source, rows: int, travel: float, speed: float, dt: float, amount: float) -> bytes:
        base, spans, travel, speed, _phases = chain_inputs(source, rows, travel, speed)
        records = np.zeros(rows, dtype=KNOT_DECISION)
        clock = self.clock
        if clock.step(np.asarray(base), base, np.asarray(spans), np.asarray(travel), speed, dt, amount):
            records["shift"], records["phase_offset"], records["moved"] = clock.shift, clock.phase_offset, clock.moved
        return records.tobytes()


def chain_inputs(source, rows: int, travel: float, speed: float):
    """One step's free-chain rows as ``MaterialPaths`` reads them: (base, spans, travel, speed, phases), the
    stream's travel and speed carried per chain. The reference and the drift log's knot clock both read this."""
    base, spans, carry, phases = source
    if rows != len(base):
        base = base[:rows]   # the whole cached array when nothing is cut: the knot clock's identity fast path
    spans, carry, phases = spans[:rows], carry[:rows], phases[:rows]
    return base, spans, travel * carry, speed * carry, phases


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


__all__ = ["CHAIN_GEOMETRY_BYTES", "CHAIN_GEOMETRY_FLOATS", "CLOUD_GEOMETRY_BYTES", "DriftFamily", "DriftLog", "FAMILIES",
           "KNOT_DECISION", "KNOT_DECISION_BYTES", "KnotDecisions", "MaterialDriftReference", "STEP_FIELDS",
           "STEP_FLOATS", "STEP_HISTORY", "STEP_INDEX", "chain_inputs", "chain_lifetime", "cloud_lifetime",
           "float_pair", "knot_starts", "newest_knots", "pack_geometry", "reduced_angles", "seed_heads",
           "unpack_steps"]
