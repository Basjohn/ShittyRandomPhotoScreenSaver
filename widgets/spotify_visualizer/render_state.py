"""Immutable visualizer state crossing the future Qt Quick render boundary.

Logical mode implementations produce :class:`VisualizerLogicalFrame` values on
the sole authored clock.  The GUI/Quick synchronization owner combines the
latest frame with already-resolved presentation geometry and policy, producing
one :class:`VisualizerRenderSnapshot`.  Render code receives only that complete
value; it never reads a live widget, QObject, provider, settings object, or mode
registry.
"""

from __future__ import annotations

import math
import struct
from array import array
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from typing import Protocol, TypeAlias

from core.settings.concrete_rain_streets import HEARD_SAMPLES, LAMPS
from core.settings.visualizer_mode_registry import (
    VisualizerClipPolicy,
    VisualizerShellPolicy,
)
from widgets.spotify_visualizer.sphere_zones import ZONE_COUNT
from widgets.spotify_visualizer.presentation_orientation import (
    normalize_content_rotation_quarters,
)


RectTuple: TypeAlias = tuple[float, float, float, float]
SizeTuple: TypeAlias = tuple[float, float]


# Visualizer baseline geometry authority. Distinguish three concepts:
#   1. default/baseline ASPECT (1.5) - the sensible default shape for ordinary
#      non-CUSTOM visualizer layout, shared by all five current modes;
#   2. resolved runtime SIZE - outer_rect = viewport_extent * uniform scale,
#      resolved per display (the layout owner picks width from media/free-space
#      rules; height derives from the baseline aspect) with uniform screen-fit;
#   3. explicit viewport EXTENT - the logical/render world, defaulting to the
#      reference below but allowed to depart from 1.5 via the Phase-G edge-resize
#      operation (modes reflow rather than stretching finished pixels).
#
# CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE is an INTERNAL REFERENCE coordinate
# extent corresponding to the 1.5 baseline aspect. The literal 420x280 arose from
# layout history and is NOT a required/sacred visible or runtime output size; it
# is retained only as a stable reference for normalization and authored
# stroke/radius scaling (e.g. DevCurve's baseline_content_extent). Do not freeze
# runtime visualizers to 420x280, and do not delete the 1.5 default aspect in
# favour of arbitrary mode-specific card shapes. The retired per-mode *_growth
# controls are not an alternate aspect/height authority.
CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE: SizeTuple = (420.0, 280.0)
CANONICAL_VISUALIZER_BASELINE_ASPECT_RATIO = 1.5


def _finite(value: object, *, name: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _thaw(value: object) -> object:
    if isinstance(value, FrozenFields):
        return value.as_dict()
    if isinstance(value, tuple):
        return tuple(_thaw(item) for item in value)
    return value


@dataclass(frozen=True, slots=True)
class FrozenFields(Mapping[str, object]):
    """Small deterministic immutable mapping used for authored mode fields."""

    entries: tuple[tuple[str, object], ...] = ()

    def __post_init__(self) -> None:
        names = tuple(name for name, _value in self.entries)
        if not all(isinstance(name, str) and name for name in names):
            raise ValueError("frozen field names must be non-empty strings")
        if names != tuple(sorted(names)) or len(names) != len(set(names)):
            raise ValueError("frozen field names must be unique and sorted")
        object.__setattr__(
            self,
            "entries",
            tuple(
                (name, freeze_render_value(value))
                for name, value in self.entries
            ),
        )

    def __getitem__(self, key: str) -> object:
        for name, value in self.entries:
            if name == key:
                return value
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        return (name for name, _value in self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def as_dict(self) -> dict[str, object]:
        return {name: _thaw(value) for name, value in self.entries}

    @classmethod
    def _from_frozen_entries(
        cls,
        entries: tuple[tuple[str, object], ...],
    ) -> "FrozenFields":
        """Adopt entries that ``freeze_render_fields`` already froze and validated.

        The public constructor re-freezes and re-validates every entry, which
        doubled the per-tick cost of every capture (and compounded for nested
        mappings). Callers must pass unique, sorted, non-empty names whose values
        are already deep-frozen.
        """
        instance = object.__new__(cls)
        object.__setattr__(instance, "entries", entries)
        return instance


def freeze_render_value(value: object) -> object:
    """Deep-freeze a render value without retaining its mutable source.

    NumPy arrays and Qt colors are detected without importing either runtime,
    keeping this contract usable by presentation-neutral tests and owners.
    """

    if value is None or isinstance(value, (bool, int, str, bytes)):
        return value                      # bytes: immutable pixels (a reflected wallpaper)
    if isinstance(value, float):
        return _finite(value, name="render value")
    if isinstance(value, FrozenFields):
        # Deep-frozen by construction; rebuilding it only repeats the work.
        return value
    if isinstance(value, Enum):
        return freeze_render_value(value.value)
    if isinstance(value, Mapping):
        return freeze_render_fields(value)
    if isinstance(value, (tuple, list)):
        return tuple(freeze_render_value(item) for item in value)

    value_type = type(value)
    module_name = str(getattr(value_type, "__module__", ""))
    if module_name.startswith("numpy"):
        to_list = getattr(value, "tolist", None)
        if callable(to_list):
            return freeze_render_value(to_list())

    get_rgba = getattr(value, "getRgb", None)
    if module_name.startswith("PySide6") and callable(get_rgba):
        rgba = get_rgba()
        return tuple(int(channel) for channel in rgba[:4])

    if is_dataclass(value) and not isinstance(value, type):
        return freeze_render_fields(
            {field.name: getattr(value, field.name) for field in fields(value)}
        )

    raise TypeError(f"unsupported visualizer render value: {value_type.__name__}")


def freeze_render_fields(
    values: Mapping[str, object] | None = None,
) -> FrozenFields:
    if values is None:
        return FrozenFields()
    frozen: dict[str, object] = {}
    for raw_name, value in values.items():
        name = str(raw_name).strip()
        if not name:
            raise ValueError("render field names must not be empty")
        if name in frozen:
            raise ValueError(f"duplicate render field: {name}")
        frozen[name] = freeze_render_value(value)
    return FrozenFields._from_frozen_entries(tuple(sorted(frozen.items())))


def wake_record_bytes(values: Sequence[float]) -> bytes:
    """The float32 native bytes of a float sequence: exactly ``array("f", values).tobytes()``, packed by ``struct``
    (about twice as fast for the thousands of wake floats a tick carries). A value ``struct`` refuses (out of
    float32 range, not a number) takes the ``array`` path, so the outcome, error or bytes, is the same."""
    try:
        return struct.pack(f"{len(values)}f", *values)
    except (OverflowError, struct.error):
        return array("f", values).tobytes()


_PLAIN_IMMUTABLE = (int, str, bytes, bool, type(None))


def strictly_equal_render_value(a: object, b: object) -> bool:
    """Whether ``a`` and ``b`` are the same immutable value as far as ``freeze_render_value`` can tell them apart:
    same type all the way down, equal, and floats with the same sign of zero. Only plain scalars, tuples of them
    and ``FrozenFields`` (by identity) ever qualify; anything mutable, or NaN, never does."""
    kind = type(a)
    if kind is not type(b):
        return False
    if kind is float:
        return a == b and (a != 0.0 or math.copysign(1.0, a) == math.copysign(1.0, b))
    if kind in _PLAIN_IMMUTABLE:
        return a is b or a == b
    if kind is tuple:
        return len(a) == len(b) and all(map(strictly_equal_render_value, a, b))
    return kind is FrozenFields and a is b


class FrozenFieldsMemo:
    """``freeze_render_fields`` for an owner that freezes much the same fields on every logical tick.

    A field whose value is strictly equal (``strictly_equal_render_value``) to the one it had last time keeps last
    time's frozen value, and when no field changed the very same ``FrozenFields`` is returned. The result always
    equals freezing afresh; only the repeated work disappears. A different set or order of field names starts over.
    Single-threaded: one memo per capture owner (the logical thread's mode runtime).
    """

    __slots__ = ("_keys", "_order", "_raw", "_frozen", "_result")

    def __init__(self) -> None:
        self._keys: tuple | None = None
        self._order: tuple[tuple[str, object], ...] = ()     # (name, key) in name order
        self._raw: dict = {}
        self._frozen: dict = {}
        self._result: FrozenFields | None = None

    def freeze(self, values: Mapping[str, object]) -> FrozenFields:
        keys = tuple(values)
        if keys != self._keys:
            return self._rebuild(keys, values)
        raw, frozen = self._raw, self._frozen
        changed = False
        try:
            for _name, key in self._order:
                value = values[key]
                if not strictly_equal_render_value(value, raw[key]):
                    frozen[key] = freeze_render_value(value)
                    changed = True
                raw[key] = value
        except BaseException:
            self._keys = None        # a value freezing refused: the next call starts over
            raise
        if changed or self._result is None:
            self._result = FrozenFields._from_frozen_entries(tuple((name, frozen[key]) for name, key in self._order))
        return self._result

    def _rebuild(self, keys: tuple, values: Mapping[str, object]) -> FrozenFields:
        self._keys = None            # a failure below leaves no half-built memo behind
        frozen: dict = {}
        names: dict[str, object] = {}
        for key, value in values.items():
            name = str(key).strip()
            if not name:
                raise ValueError("render field names must not be empty")
            if name in names:
                raise ValueError(f"duplicate render field: {name}")
            names[name] = key
            frozen[key] = freeze_render_value(value)
        self._order = tuple(sorted(names.items()))
        self._raw, self._frozen = dict(values), frozen
        self._result = FrozenFields._from_frozen_entries(tuple((name, frozen[key]) for name, key in self._order))
        self._keys = keys
        return self._result


def _float_tuple(values: Sequence[object], *, name: str) -> tuple[float, ...]:
    # Same conversion and check as _finite per value, in C-level loops (wake records run to thousands of floats).
    # A finite sum proves every value finite (a NaN or infinity always reaches the sum); only a non-finite sum,
    # which finite values can also give by overflowing, needs the per-value check.
    numbers = tuple(map(float, values))
    if not math.isfinite(sum(numbers)) and not all(map(math.isfinite, numbers)):
        raise ValueError(f"{name} must be finite")
    return numbers


def _float_tuple_rows(
    values: Sequence[Sequence[object]],
    *,
    name: str,
) -> tuple[tuple[float, ...], ...]:
    return tuple(_float_tuple(row, name=name) for row in values)


def _coerce_frozen_fields(value: object, *, name: str) -> FrozenFields:
    if isinstance(value, FrozenFields):
        return value
    if isinstance(value, Mapping):
        return freeze_render_fields(value)
    raise TypeError(f"{name} must be immutable render fields")


@dataclass(frozen=True, slots=True)
class VisualizerEnergyState:
    bass: float = 0.0
    mid: float = 0.0
    high: float = 0.0
    overall: float = 0.0

    def __post_init__(self) -> None:
        for name in ("bass", "mid", "high", "overall"):
            object.__setattr__(self, name, _finite(getattr(self, name), name=name))


@dataclass(frozen=True, slots=True)
class VisualizerTransientState:
    bass: float = 0.0
    mid: float = 0.0
    high: float = 0.0
    onset_detected: bool = False
    onset_type: str = ""
    onset_strength: float = 0.0

    def __post_init__(self) -> None:
        for name in ("bass", "mid", "high", "onset_strength"):
            object.__setattr__(self, name, _finite(getattr(self, name), name=name))
        object.__setattr__(self, "onset_detected", bool(self.onset_detected))
        object.__setattr__(self, "onset_type", str(self.onset_type or ""))


@dataclass(frozen=True, slots=True)
class VisualizerCommonState:
    bars: tuple[float, ...]
    bar_count: int
    waveform: tuple[float, ...] = ()
    waveform_count: int = 0
    energy: VisualizerEnergyState = VisualizerEnergyState()
    transient: VisualizerTransientState = VisualizerTransientState()
    style: FrozenFields = FrozenFields()

    def __post_init__(self) -> None:
        count = int(self.bar_count)
        waveform_count = int(self.waveform_count)
        if count < 0 or waveform_count < 0:
            raise ValueError("visualizer sample counts must be non-negative")
        object.__setattr__(self, "bar_count", count)
        object.__setattr__(self, "waveform_count", waveform_count)
        object.__setattr__(self, "bars", _float_tuple(self.bars, name="bar"))
        object.__setattr__(
            self,
            "waveform",
            _float_tuple(self.waveform, name="waveform sample"),
        )
        if not isinstance(self.energy, VisualizerEnergyState):
            raise TypeError("energy must be VisualizerEnergyState")
        if not isinstance(self.transient, VisualizerTransientState):
            raise TypeError("transient must be VisualizerTransientState")
        object.__setattr__(
            self,
            "style",
            _coerce_frozen_fields(self.style, name="common style"),
        )


class VisualizerModeState(Protocol):
    @property
    def mode_id(self) -> str: ...


@dataclass(frozen=True, slots=True)
class SpectrumFrame:
    peaks: tuple[float, ...] = ()
    ghost_bars: tuple[float, ...] = ()
    animation_time: float = 0.0
    parameters: FrozenFields = FrozenFields()

    def __post_init__(self) -> None:
        object.__setattr__(self, "peaks", _float_tuple(self.peaks, name="spectrum peak"))
        object.__setattr__(
            self,
            "ghost_bars",
            _float_tuple(self.ghost_bars, name="spectrum ghost bar"),
        )
        object.__setattr__(
            self,
            "animation_time",
            _finite(self.animation_time, name="spectrum animation time"),
        )
        if self.animation_time < 0.0:
            raise ValueError("spectrum animation time must be non-negative")
        object.__setattr__(
            self,
            "parameters",
            _coerce_frozen_fields(self.parameters, name="spectrum parameters"),
        )

    @property
    def mode_id(self) -> str:
        return "spectrum"


@dataclass(frozen=True, slots=True)
class ExtrudedSpectrumFrame(SpectrumFrame):
    """Spectrum's authored payload for the Extruded Spectrum renderer.

    The same frame runtime resolves it; only the mode identity (and the renderer that
    admits it) differ, so the bars keep Spectrum's authored response exactly."""

    @property
    def mode_id(self) -> str:
        return "extruded_spectrum"


@dataclass(frozen=True, slots=True)
class WaterSwell:
    """Neon Lake's Water Swell this frame (``neon_swell_runtime``): the sea and the chop (0..1), each ring as (x as a
    share of the half width, z, seconds since its hit, strength, how sudden it was), the newest first; whether the
    water moves, and its own clock."""

    sea: float = 0.0
    chop: float = 0.0
    rings: tuple[tuple[float, float, float, float, float], ...] = ()
    moving: bool = False
    clock: float = 0.0


WATER_STILL = WaterSwell()


@dataclass(frozen=True, slots=True)
class ShockwaveGridFrame(SpectrumFrame):
    """Spectrum's authored payload plus the live shockwave events for the Shockwave Grid
    renderer: (age in seconds, origin x as a share of the grid's half width, origin z, strength),
    aged on the logical clock at capture, oldest first, at most ``SHOCKWAVE_EVENT_RING``."""

    events: tuple[tuple[float, float, float, float], ...] = ()
    # Terrain Reaction: the eased drive (0..1) of each shaper lane (Bass .. Treble) and the landforms' wander.
    terrain_bands: tuple[float, ...] = (0.0,) * 5
    terrain_phase: float = 0.0
    # Growth and Indents: the music's eased fixed-scale drive (0..1) of each, then the eased hit alone, which lights
    # Spire Glow (all zero while both amounts are).
    terrain_forms: tuple[float, ...] = (0.0, 0.0, 0.0)
    # Vertex Trace: each front alive as (how far it has run through the land's order, how deep its colour goes), the
    # newest first; none while the trace is off or the music is silent.
    terrain_trace: tuple[tuple[float, float], ...] = ()
    # The clouds' and the nebula's drift clock: the animation clock, run up to 30 % faster with the music
    # (``ShockwaveGridFrameRuntime.advance_sky_drift``).
    sky_drift_time: float = 0.0
    # Water Swell: the sea, the chop and the rings the music raises (all still while it is off).
    water_swell: WaterSwell = WATER_STILL

    def __post_init__(self) -> None:
        SpectrumFrame.__post_init__(self)
        swell = self.water_swell
        if not (0.0 <= swell.sea <= 1.0 and 0.0 <= swell.chop <= 1.0 and 0.0 <= swell.clock < math.inf
                and all(math.isfinite(v) for ring in swell.rings for v in ring)):
            raise ValueError("Water Swell carries a sea and a chop within 0..1 and finite rings")
        sky = _finite(self.sky_drift_time, name="sky drift time")
        if sky < 0.0:
            raise ValueError("sky drift time must be non-negative")
        object.__setattr__(self, "sky_drift_time", sky)
        bands = _float_tuple(self.terrain_bands, name="terrain bands")
        if len(bands) != 5 or any(value < 0.0 or value > 1.0 for value in bands):
            raise ValueError("terrain reaction requires five lane drives within 0..1")
        object.__setattr__(self, "terrain_bands", bands)
        forms = _float_tuple(self.terrain_forms, name="terrain forms")
        if len(forms) != 3 or any(value < 0.0 or value > 1.0 for value in forms):
            raise ValueError("terrain reaction requires the Growth, Indents and hit drives within 0..1")
        object.__setattr__(self, "terrain_forms", forms)
        trace = tuple((float(head), float(depth)) for head, depth in self.terrain_trace)
        if len(trace) > 8 or not all(math.isfinite(head) and 0.0 < depth <= 1.0 for head, depth in trace):
            raise ValueError("Vertex Trace carries at most eight fronts, each a finite place and a depth within 0..1")
        object.__setattr__(self, "terrain_trace", trace)
        phase = float(self.terrain_phase)
        if not math.isfinite(phase):
            raise ValueError("terrain reaction phase must be finite")
        object.__setattr__(self, "terrain_phase", phase)

    @property
    def mode_id(self) -> str:
        return "shockwave_grid"


@dataclass(frozen=True, slots=True)
class SphereParticleCohort:
    """Immutable Sphere-only detached voxel travel cohort.

    ``progress`` is normalized authored travel time (0 = launch, 1 = settled/expired).
    Direction is captured at launch so toggling outtake never reverses an in-flight
    cohort.  ``section`` is the zone its sound struck (``sphere_zones``).  The renderer
    owns only presentation of this already-authored state.
    """

    progress: float = 1.0
    strength: float = 0.0
    density: float = 0.0
    section: int = 0
    lane: int = 0
    velocity_accent: float = 0.0
    vocal_bounce: float = 0.0
    outtake: bool = False

    def __post_init__(self) -> None:
        for attr in ("progress", "strength", "density", "velocity_accent", "vocal_bounce"):
            value = _finite(getattr(self, attr), name=f"sphere cohort {attr}")
            if value < 0.0 or value > 1.0:
                raise ValueError(f"sphere cohort {attr} must be within 0..1")
            object.__setattr__(self, attr, value)
        section = int(self.section)
        if section < 0 or section >= ZONE_COUNT:
            raise ValueError(f"sphere cohort section must be within 0..{ZONE_COUNT - 1}")
        object.__setattr__(self, "section", section)
        lane = int(self.lane)
        if lane < 0 or lane >= 4:
            raise ValueError("sphere cohort lane must be within 0..3")
        object.__setattr__(self, "lane", lane)
        object.__setattr__(self, "outtake", bool(self.outtake))


@dataclass(frozen=True, slots=True)
class SphereFrame:
    """Immutable authored Voxel Sphere payload.

    ``section_drives`` are mode-owned 3D spatial reaction envelopes.  The renderer
    consumes them passively; it does not derive motion from absolute audio levels.
    ``voice_places`` is where on the shell the voice's of them stand: x, y and z of each, one after the other.
    ``voice_blocks`` and ``tracer_blocks`` are the single blocks the two light (``sphere_blocks``), three at the most.
    ``zone_lights`` is each place's light, which swells and dims gently beside its drive (empty: the drives).
    """

    authored_time: float = 0.0
    size_pulse: float = 0.0
    rotation_drive: float = 0.0
    rotation_phase: float = 0.0
    tracer_drive: float = 0.0
    tracer_phase: float = 0.0
    section_drives: tuple[float, ...] = ()
    voice_places: tuple[float, ...] = ()
    voice_blocks: tuple[float, ...] = ()
    tracer_blocks: tuple[float, ...] = ()
    zone_lights: tuple[float, ...] = ()
    incoming_drive: float = 0.0
    incoming_density: float = 1.0
    particle_cohorts: tuple[SphereParticleCohort, ...] = ()
    parameters: FrozenFields = FrozenFields()

    def __post_init__(self) -> None:
        authored_time = _finite(self.authored_time, name="sphere authored time")
        if authored_time < 0.0:
            raise ValueError("sphere authored time must be non-negative")
        object.__setattr__(self, "authored_time", authored_time)
        size_pulse = _finite(self.size_pulse, name="sphere size pulse")
        if size_pulse < 0.0:
            raise ValueError("sphere size pulse must be non-negative")
        object.__setattr__(self, "size_pulse", size_pulse)
        rotation_drive = _finite(self.rotation_drive, name="sphere rotation drive")
        if rotation_drive < 0.0 or rotation_drive > 1.0:
            raise ValueError("sphere rotation drive must be within 0..1")
        object.__setattr__(self, "rotation_drive", rotation_drive)
        rotation_phase = _finite(self.rotation_phase, name="sphere rotation phase")
        if rotation_phase < 0.0:
            raise ValueError("sphere rotation phase must be non-negative")
        object.__setattr__(self, "rotation_phase", rotation_phase)
        tracer_drive = _finite(self.tracer_drive, name="sphere tracer drive")
        if tracer_drive < 0.0 or tracer_drive > 1.0:
            raise ValueError("sphere tracer drive must be within 0..1")
        object.__setattr__(self, "tracer_drive", tracer_drive)
        # A longitude on the ball, either side of where it began: the tracer goes back over it where the ball turns away.
        object.__setattr__(self, "tracer_phase", _finite(self.tracer_phase, name="sphere tracer phase"))
        object.__setattr__(
            self, "section_drives", _float_tuple(self.section_drives, name="sphere section drive")
        )
        object.__setattr__(self, "voice_places", _float_tuple(self.voice_places, name="sphere voice place"))
        object.__setattr__(self, "voice_blocks", _float_tuple(self.voice_blocks, name="sphere voice block"))
        object.__setattr__(self, "tracer_blocks", _float_tuple(self.tracer_blocks, name="sphere tracer block"))
        object.__setattr__(self, "zone_lights", _float_tuple(self.zone_lights, name="sphere zone light"))
        incoming_drive = _finite(self.incoming_drive, name="sphere incoming drive")
        if incoming_drive < 0.0 or incoming_drive > 1.0:
            raise ValueError("sphere incoming drive must be within 0..1")
        object.__setattr__(self, "incoming_drive", incoming_drive)
        incoming_density = _finite(self.incoming_density, name="sphere incoming density")
        if incoming_density < 0.0 or incoming_density > 1.0:
            raise ValueError("sphere incoming density must be within 0..1")
        object.__setattr__(self, "incoming_density", incoming_density)
        cohorts = tuple(self.particle_cohorts)
        if len(cohorts) > 4 or any(not isinstance(item, SphereParticleCohort) for item in cohorts):
            raise ValueError("sphere particle cohorts must contain at most four SphereParticleCohort values")
        object.__setattr__(self, "particle_cohorts", cohorts)
        object.__setattr__(
            self, "parameters", _coerce_frozen_fields(self.parameters, name="sphere parameters")
        )

    @property
    def mode_id(self) -> str:
        return "sphere"


@dataclass(frozen=True, slots=True)
class OscilloscopeFrame:
    """The Oscilloscope's traces and beam state (``oscilloscope_frame_runtime``).

    ``points`` holds every trace's points (float32 x, y in the content's unit square, y up) back
    to back, oldest first; ``trace_alphas`` one brightness per trace, the live trace last.
    ``flare``, ``drive`` and ``tone`` are the beam's reactions; the renderer only draws them.
    """

    points: bytes = b""
    trace_alphas: tuple[float, ...] = ()
    flare: float = 0.0
    drive: float = 0.0
    tone: float = 0.5
    animation_time: float = 0.0
    parameters: FrozenFields = FrozenFields()

    def __post_init__(self) -> None:
        if not isinstance(self.points, bytes):
            raise TypeError("oscilloscope points must be bytes")
        alphas = _float_tuple(self.trace_alphas, name="oscilloscope trace alpha")
        if len(alphas) > 16:
            raise ValueError("oscilloscope frames carry at most 16 traces")
        if any(alpha < 0.0 or alpha > 1.0 for alpha in alphas):
            raise ValueError("oscilloscope trace alphas must be within 0..1")
        if bool(alphas) != bool(self.points):
            raise ValueError("oscilloscope points and trace alphas go together")
        if alphas and len(self.points) % (8 * len(alphas)):
            raise ValueError("oscilloscope points must split evenly into its traces")
        if alphas and not 2 <= len(self.points) // (8 * len(alphas)) <= 384:
            raise ValueError("oscilloscope traces hold 2..384 points")
        object.__setattr__(self, "trace_alphas", alphas)
        for name in ("flare", "drive", "tone", "animation_time"):
            value = _finite(getattr(self, name), name=f"oscilloscope {name}")
            if value < 0.0:
                raise ValueError(f"oscilloscope {name} must be non-negative")
            object.__setattr__(self, name, value)
        object.__setattr__(
            self,
            "parameters",
            _coerce_frozen_fields(self.parameters, name="oscilloscope parameters"),
        )

    @property
    def trace_points(self) -> int:
        """Points per trace."""
        return len(self.points) // (8 * len(self.trace_alphas)) if self.trace_alphas else 0

    @property
    def mode_id(self) -> str:
        return "oscilloscope"


@dataclass(frozen=True, slots=True)
class BubbleFrame:
    positions: tuple[float, ...] = ()
    extras: tuple[float, ...] = ()
    trails: tuple[float, ...] = ()
    bubble_count: int = 0
    # Eight uint32 words (bubble_hero_occlusion); four are admitted and padded.
    big_class_bits: tuple[int, ...] = (0, 0, 0, 0)
    ambient_points: tuple[float, ...] = ()
    ambient_occluders: tuple[float, ...] = ()
    source_timestamp: float = 0.0
    simulation_timestamp: float = 0.0
    parameters: FrozenFields = FrozenFields()
    geometry_diagnostics: FrozenFields = FrozenFields()
    # The simulation's capacity zoom for this card (bubble_viewport_profile): 1 unless the card's area
    # needs more heroes than the renderer holds. The renderer projects radius and pixel-like sizes with it.
    world_scale: float = 1.0

    def __post_init__(self) -> None:
        count = int(self.bubble_count)
        if count < 0:
            raise ValueError("bubble count must be non-negative")
        world_scale = _finite(self.world_scale, name="bubble world scale")
        if world_scale <= 0.0:
            raise ValueError("bubble world scale must be positive")
        object.__setattr__(self, "world_scale", world_scale)
        object.__setattr__(self, "bubble_count", count)
        from widgets.spotify_visualizer.bubble_hero_occlusion import admit_big_class_bits
        object.__setattr__(self, "big_class_bits", admit_big_class_bits(self.big_class_bits, count))
        object.__setattr__(self, "positions", _float_tuple(self.positions, name="bubble position"))
        object.__setattr__(self, "extras", _float_tuple(self.extras, name="bubble extra"))
        object.__setattr__(self, "trails", _float_tuple(self.trails, name="bubble trail"))
        ambient = _float_tuple(self.ambient_points, name="bubble ambient point")
        if len(ambient) % 6 or len(ambient) > 192 * 6:
            raise ValueError("Bubble ambient records are not bounded complete points")
        object.__setattr__(self, "ambient_points", ambient)
        occluders = _float_tuple(self.ambient_occluders, name="Bubble ambient occluder")
        from widgets.spotify_visualizer.bubble_viewport_profile import BUBBLE_RENDER_CAPACITY
        if len(occluders) % 4 or len(occluders) > BUBBLE_RENDER_CAPACITY * 4:
            raise ValueError("Bubble ambient occluders must be bounded complete circles")
        if not ambient and occluders:
            raise ValueError("Bubble ambient occluders require an active ambient layer")
        object.__setattr__(self, "ambient_occluders", occluders)
        object.__setattr__(
            self,
            "parameters",
            _coerce_frozen_fields(self.parameters, name="bubble parameters"),
        )
        object.__setattr__(
            self,
            "geometry_diagnostics",
            _coerce_frozen_fields(
                self.geometry_diagnostics,
                name="bubble geometry diagnostics",
            ),
        )
        object.__setattr__(
            self,
            "source_timestamp",
            _finite(self.source_timestamp, name="bubble source timestamp"),
        )
        object.__setattr__(
            self,
            "simulation_timestamp",
            _finite(self.simulation_timestamp, name="bubble simulation timestamp"),
        )

    @property
    def mode_id(self) -> str:
        return "bubble"


@dataclass(frozen=True, slots=True)
class DevCurveFrame:
    curves: tuple[tuple[str, tuple[float, ...]], ...] = ()
    ghost_curves: tuple[tuple[str, tuple[float, ...]], ...] = ()
    draw_order: tuple[str, ...] = ()
    foreground_layer_id: int = -1
    specular_slots: tuple[tuple[float, ...], ...] = ()
    parameters: FrozenFields = FrozenFields()

    def __post_init__(self) -> None:
        curves: list[tuple[str, tuple[float, ...]]] = []
        for raw_name, values in self.curves:
            name = str(raw_name or "").strip()
            if not name:
                raise ValueError("DevCurve curve name must not be empty")
            curves.append((name, _float_tuple(values, name=f"{name} curve sample")))
        object.__setattr__(self, "curves", tuple(curves))
        ghost_curves: list[tuple[str, tuple[float, ...]]] = []
        for raw_name, values in self.ghost_curves:
            name = str(raw_name or "").strip()
            if not name:
                raise ValueError("DevCurve ghost curve name must not be empty")
            ghost_curves.append(
                (name, _float_tuple(values, name=f"{name} ghost curve sample"))
            )
        object.__setattr__(self, "ghost_curves", tuple(ghost_curves))
        object.__setattr__(
            self,
            "draw_order",
            tuple(str(name or "").strip() for name in self.draw_order),
        )
        object.__setattr__(
            self,
            "foreground_layer_id",
            int(self.foreground_layer_id),
        )
        object.__setattr__(
            self,
            "specular_slots",
            _float_tuple_rows(self.specular_slots, name="DevCurve specular slot"),
        )
        object.__setattr__(
            self,
            "parameters",
            _coerce_frozen_fields(self.parameters, name="DevCurve parameters"),
        )

    @property
    def mode_id(self) -> str:
        return "devcurve"


@dataclass(frozen=True, slots=True)
class ExtrudedBubbleFrame:
    """Extruded Bubble's authored state (its own simulation's snapshot, ``extruded_bubble_simulation``): packed
    bubble records (x, y, z, radius, alpha, swell, identity, cluster) and cluster records (members, then member
    slots), the scene scalars the GPU-procedural layers read, and the renderer parameters."""

    bubbles: tuple[float, ...] = ()
    clusters: tuple[float, ...] = ()
    time: float = 0.0
    level: float = 0.0
    flash: float = 0.0
    sustain: float = 0.0
    drift: float = 0.0
    emission: float = 0.0
    stream: tuple[float, float, float] = (0.0, 1.0, 0.0)
    stream_speed: float = 0.0
    travel: float = 0.0
    rays: float = 0.0
    shimmer: float = 0.0
    parameters: FrozenFields = FrozenFields()
    motion_phase: float = 0.0  # music-owned integrated visual phase; never elapsed wall time
    # Stable wake emitters, live/retiring, WAKE_STRIDE floats each, as the float32 records the renderer uploads
    # (native little-endian bytes; a float sequence is converted here). See ``wake_floats`` for the values.
    wakes: bytes = b""
    passage: float = 0.0  # how loud the passage is, 0..1: where the renderer's quiet-to-loud Ranges sit
    chain_activity: float = 0.0  # logical free-chain visibility; never inferred from audio in the renderer
    drift_families: tuple = ()  # live free-drift families (extruded_bubble_drift_log.DriftFamily)
    drift_steps: bytes = b""    # their step log, float64 records, oldest first; the GPU solver integrates it
    chain_drive: float = 0.0    # where the free chains sit in their Bead Chains Range (the simulation's slow drive)
    # Beside drift_steps: each step's free-chain knot decisions (chain_rows KNOT_DECISION records per step), the
    # float64 decisions the logical side makes once so the GPU solver needs no 64-bit float.
    drift_knots: bytes = b""
    # Each procedural layer's own travel (world units): the particles (specks, snow) and the microbubbles (chains,
    # plumes, wake fizz), each the stream's speed times its Reactivity, integrated.
    particle_travel: float = 0.0
    microbubble_travel: float = 0.0
    lanterns: tuple[float, ...] = ()  # Abyssal Lanterns' clock (``core.abyssal_lanterns``); empty while they are off
    ice: tuple[float, ...] = ()       # the ice's clock (``core.extruded_ice``); empty while it is off
    ice_ways: tuple[float, ...] = ()  # beside it each bubble's place on its way and how far it has frozen there, four numbers a bubble,
    ice_joins: tuple[float, ...] = ()  # and how far a formation's joins have frozen, three a formation
    ice_course: bytes = b""           # what Drift has done to the ice that is never stored (``DriftCourse.rows``)
    dissolved: tuple[float, ...] = ()  # of each bubble how much is gone at the surface, from its top, and 1 where its fade is that; or nothing
    leans: tuple[float, ...] = ()     # how far aside Drift takes each bubble a unit of the stream: who, and three numbers
    surface: tuple[float, ...] = ()   # over the sunlit shelf: the surface's own travel, its swells' height, its glints; else empty

    def __post_init__(self) -> None:
        import numpy as np

        wakes = self.wakes
        if not isinstance(wakes, bytes):
            wakes = array("f", _float_tuple(wakes, name="extruded bubble wake record")).tobytes()
        if wakes and not np.isfinite(np.frombuffer(wakes, dtype=np.float32)).all():
            raise ValueError("extruded bubble wake record must be finite")
        if (not isinstance(self.drift_steps, bytes) or not isinstance(self.drift_knots, bytes)
                or not isinstance(self.drift_families, tuple)):
            raise TypeError("Extruded Bubble drift log must be immutable")
        if self.drift_families:
            from widgets.spotify_visualizer.extruded_bubble_drift_log import (
                KNOT_DECISION_BYTES, DriftFamily, knot_starts, unpack_steps,
            )
            if not all(isinstance(family, DriftFamily) for family in self.drift_families):
                raise TypeError("Extruded Bubble drift families must be DriftFamily descriptors")
            steps = unpack_steps(self.drift_steps)
            if not len(steps) or not np.isfinite(steps).all():
                raise ValueError("Extruded Bubble drift steps must be present and finite")
            if len(self.drift_knots) != int(knot_starts(steps)[-1]) * KNOT_DECISION_BYTES:
                raise ValueError("Extruded Bubble knot decisions must match their steps' chain rows")
        from core.constants.extruded_bubble_world import WAKE_STRIDE
        if len(wakes) % (4 * WAKE_STRIDE):
            raise ValueError(f"Extruded Bubble wake records must be whole ({WAKE_STRIDE} floats per source)")
        object.__setattr__(self, "wakes", wakes)
        bubbles = _float_tuple(self.bubbles, name="extruded bubble record")
        clusters = _float_tuple(self.clusters, name="extruded bubble cluster")
        if len(bubbles) % 8 or len(clusters) % 4:
            raise ValueError("Extruded Bubble records must be whole (8 floats a bubble, 4 a cluster)")
        object.__setattr__(self, "bubbles", bubbles)
        object.__setattr__(self, "clusters", clusters)
        if self.lanterns:
            from core.abyssal_lanterns import NUMBERS
            object.__setattr__(self, "lanterns", _float_tuple(self.lanterns, name="abyssal lanterns"))
            if len(self.lanterns) != NUMBERS:
                raise ValueError(f"Abyssal Lanterns' clock is {NUMBERS} numbers")
        if self.ice:
            from core.extruded_ice import NUMBERS
            object.__setattr__(self, "ice", _float_tuple(self.ice, name="extruded bubble ice"))
            if len(self.ice) != NUMBERS:
                raise ValueError(f"the ice's clock is {NUMBERS} numbers")
        for name, whole in (("ice_ways", 4 * (len(bubbles) // 8)), ("ice_joins", 3 * (len(clusters) // 4))):
            if getattr(self, name):
                object.__setattr__(self, name, _float_tuple(getattr(self, name), name=f"extruded bubble {name}"))
                if len(getattr(self, name)) != whole:
                    raise ValueError(f"Extruded Bubble's ice has {whole} numbers in {name}, not {len(getattr(self, name))}")
        if not isinstance(self.ice_course, bytes) or len(self.ice_course) % 16 or not np.isfinite(np.frombuffer(self.ice_course, np.float32)).all():
            raise ValueError("Extruded Bubble's ice course is finite float32 rows of four")
        if self.dissolved:
            object.__setattr__(self, "dissolved", _float_tuple(self.dissolved, name="extruded bubble dissolved"))
            if len(self.dissolved) != len(bubbles) // 4 or not all(0.0 <= gone <= 1.0 for gone in self.dissolved):
                raise ValueError("Extruded Bubble's dissolved is two shares for each bubble")
        if self.leans:
            object.__setattr__(self, "leans", _float_tuple(self.leans, name="extruded bubble leans"))
            if len(self.leans) % 4:
                raise ValueError("Extruded Bubble's leans are four numbers each")
        if self.surface:
            object.__setattr__(self, "surface", _float_tuple(self.surface, name="extruded bubble surface"))
            if len(self.surface) != 3:
                raise ValueError("Extruded Bubble's surface is its travel, its swells and its glints")
        stream = _float_tuple(self.stream, name="extruded bubble stream")
        if len(stream) != 3:
            raise ValueError("Extruded Bubble stream must be a 3D direction")
        object.__setattr__(self, "stream", stream)
        for name in ("time", "level", "flash", "sustain", "drift", "emission", "stream_speed", "travel",
                     "rays", "shimmer", "motion_phase", "passage", "chain_activity", "chain_drive",
                     "particle_travel", "microbubble_travel"):
            object.__setattr__(self, name, _finite(getattr(self, name), name=f"extruded bubble {name}"))
        object.__setattr__(self, "parameters",
                           _coerce_frozen_fields(self.parameters, name="extruded bubble parameters"))

    @property
    def mode_id(self) -> str:
        return "extruded_bubble"

    def wake_floats(self) -> tuple[float, ...]:
        """The wake records as Python floats (their float32 values), for tools and checks."""
        return tuple(array("f", self.wakes))


_WAVEFORM_FRAME_CONTRACT: tuple = ()


def _waveform_frame_contract() -> tuple:
    """The types and sizes a ``WaveformRibbonFrame`` validates against, imported once on first use (lazily, so this
    contract stays importable without the ribbon owners; the import statements used to run on every logical tick)."""
    global _WAVEFORM_FRAME_CONTRACT
    if not _WAVEFORM_FRAME_CONTRACT:
        from types import MappingProxyType
        from core.ribbon_bursts import CAPACITY, STRIDE
        from core.ribbon_packet import RibbonPacket, RIBBON_BYTES
        from core.ribbon_strand_cohorts import COHORT_BYTES
        from core.waveform_ribbon_beads import PAYLOAD_BYTES, STRIDE as BEAD_STRIDE
        from core.waveform_ribbon_dynamics import PULSE_GRID
        from core.waveform_ribbon_scene import Recipe
        _WAVEFORM_FRAME_CONTRACT = (RibbonPacket, RIBBON_BYTES, Recipe, MappingProxyType, CAPACITY*STRIDE*4,
                                    COHORT_BYTES, PULSE_GRID.size*4, (BEAD_STRIDE*4, PAYLOAD_BYTES))
    return _WAVEFORM_FRAME_CONTRACT


@dataclass(frozen=True, slots=True)
class WaveformRibbonFrame:
    """Detached selected-hybrid geometry and resolved scene; rendering owns no musical evolution."""
    packet: object
    scene: object
    time: float
    travel: float
    rotation_angle: float
    rotation_speed: float
    drives: tuple
    realized: tuple
    ready: bool = True
    particles: bytes = b''
    particle_origin: float = 0.
    particle_serial: int = 0
    passage: float = 0.
    parameters: FrozenFields = FrozenFields()
    strands: bytes = b''
    strand_origin: float = 0.
    zoom: float = 1.
    truck: float = 0.   # Auto-Zoom's Follow Pulse: world x the eye and its look-at point move by (physical_view)
    pulse: bytes = b''  # the logical owner's pulse appearance field on PULSE_GRID (float32, history x), or empty
    beads: bytes = b''  # the Bead's visible records (core.waveform_ribbon_beads, float32, history x), or empty
    smoke: object = None  # core.smoke_sheets.SmokeFrame (immutable), or None: the smoke's step, air and whirls
    # The drawn card's framed view the logical side built this frame for (``core.framed_view.FramedView``'s three
    # numbers), or () before a card is drawn: the native record builds the camera from it (N0.4, D5.5; N5.4), and the
    # route publishes a frame only to a card whose framed view it equals (a resize edge holds the previous frame).
    framed_view: tuple = ()

    def __post_init__(self):
        (RibbonPacket,RIBBON_BYTES,Recipe,MappingProxyType,PARTICLE_BYTES,COHORT_BYTES,PULSE_BYTES,
         (BEAD_BYTES,BEADS_BYTES))=_waveform_frame_contract()
        if not isinstance(self.packet,RibbonPacket) or not isinstance(self.packet.payload,bytes):
            raise TypeError('Waveform geometry must be an immutable ribbon packet')
        if len(self.packet.payload)!=self.packet.instances*RIBBON_BYTES:
            raise ValueError('Waveform packet size mismatch')
        if not isinstance(self.scene,Recipe) or not isinstance(self.scene.palette,MappingProxyType):
            raise TypeError('Waveform scene must be detached immutable configuration')
        for key in ('time','travel','rotation_angle','rotation_speed'):
            object.__setattr__(self,key,_finite(getattr(self,key),name='waveform '+key))
        if not isinstance(self.particles,bytes) or len(self.particles) not in (0,PARTICLE_BYTES):
            raise ValueError('Waveform particle records must be immutable and bounded')
        object.__setattr__(self,'particle_origin',_finite(self.particle_origin,name='waveform particle origin'))
        passage=_finite(self.passage,name='waveform passage')
        if not 0.<=passage<=1.:raise ValueError('Waveform passage must be in 0..1')
        object.__setattr__(self,'passage',passage)
        object.__setattr__(self,'parameters',_coerce_frozen_fields(self.parameters,name='waveform parameters'))
        if not isinstance(self.strands,bytes) or len(self.strands) not in (0,self.packet.instances*COHORT_BYTES):
            raise ValueError('Waveform strand cohorts must be immutable and match physical knot slots')
        object.__setattr__(self,'strand_origin',_finite(self.strand_origin,name='strand birth origin'))
        zoom=_finite(self.zoom,name='waveform dynamic zoom')
        if not .5<=zoom<=2.:raise ValueError('Waveform dynamic zoom must be in 0.5..2')
        object.__setattr__(self,'zoom',zoom)
        truck=_finite(self.truck,name='waveform truck')
        if abs(truck)>64.:raise ValueError('Waveform truck must be within 64 world units')
        object.__setattr__(self,'truck',truck)
        if not isinstance(self.pulse,bytes) or len(self.pulse) not in (0,PULSE_BYTES):
            raise ValueError('Waveform pulse field must be immutable and match the pulse grid')
        if not isinstance(self.beads,bytes) or len(self.beads)>BEADS_BYTES or len(self.beads)%BEAD_BYTES:
            raise ValueError('Waveform bead records must be immutable, whole and bounded')
        if self.smoke is not None and type(self.smoke).__name__!='SmokeFrame':
            raise TypeError('Waveform smoke must be an immutable smoke frame')
        view=tuple(self.framed_view)
        if view and (len(view)!=3 or not all(isinstance(v,(int,float)) and math.isfinite(v) and v>0. for v in view)):
            raise ValueError('Waveform framed view must be three finite positive numbers or empty')
        object.__setattr__(self,'framed_view',tuple(float(v) for v in view))

    @property
    def mode_id(self):
        return 'waveform_ribbon'


#: The most hits whose rings Concrete Rain shows at once (its record's and its water's list).
CONCRETE_RAIN_STRIKES = 32


@dataclass(frozen=True, slots=True)
class ConcreteRainFrame:
    """Concrete Rain's authored state (``concrete_rain_frame_runtime``): its clocks in seconds, the real one, the weather's
    and the falling rain's, both slower while nothing plays; whether anything plays (eased), how loud the music is now
    (absolute; the loudest a little over 1), the water's stir, the voice, how far it turns the lit windows up, what of the loudness still runs off, the last kick's fading surge and the hats,
    each 0..1; what each of the highest bands gives its lamp, 0..1; the hits on the near road, newest first, four numbers
    each (x, z, size with a snare's below 0, age); the last seconds of the music, newest first, three numbers a sample (how
    high the road stands 0..1, how far the voice bends it -1..1, its stir), how strong the hit was that each of them is of
    0..1, and the newest one's age; and the renderer parameters."""

    time: float = 0.0
    weather: float = 0.0
    fall: float = 0.0
    heard: float = 0.0
    loud: float = 0.0
    stir: float = 0.0
    voice: float = 0.0
    window: float = 0.0
    runoff: float = 0.0
    surge: float = 0.0
    glitter: float = 0.0
    flares: tuple[float, ...] = ()
    strikes: tuple[float, ...] = ()
    past: tuple[float, ...] = ()
    waves: tuple[float, ...] = ()
    past_age: float = 0.0
    parameters: FrozenFields = FrozenFields()

    def __post_init__(self) -> None:
        for name in ("time", "weather", "fall", "heard", "loud", "stir", "voice", "window", "runoff", "surge", "glitter", "past_age"):
            object.__setattr__(self, name, _finite(getattr(self, name), name=f"concrete rain {name}"))
        for name, of, most in (("flares", 1, LAMPS), ("strikes", 4, CONCRETE_RAIN_STRIKES), ("past", 3, HEARD_SAMPLES), ("waves", 1, HEARD_SAMPLES)):
            rows = _float_tuple(getattr(self, name), name=f"concrete rain {name}")
            if len(rows) % of or len(rows) > of * most:
                raise ValueError(f"Concrete Rain's {name} must be whole ({of} floats each) and at most {most}")
            object.__setattr__(self, name, rows)
        object.__setattr__(self, "parameters",
                           _coerce_frozen_fields(self.parameters, name="concrete rain parameters"))

    @property
    def mode_id(self) -> str:
        return "concrete_rain"


ModeFrame: TypeAlias = (
    SpectrumFrame | SphereFrame | OscilloscopeFrame | BubbleFrame | DevCurveFrame | ExtrudedBubbleFrame | WaveformRibbonFrame
    | ConcreteRainFrame
)


@dataclass(frozen=True, slots=True)
class VisualizerProtectedEdge:
    """One consume-once visible result that must survive slot coalescing."""

    token: int
    kind: str
    authored_timestamp: float
    result_timestamp: float
    result: FrozenFields

    def __post_init__(self) -> None:
        token = int(self.token)
        if token < 0:
            raise ValueError("protected edge token must be non-negative")
        kind = str(self.kind or "").strip()
        if not kind:
            raise ValueError("protected edge kind must not be empty")
        object.__setattr__(self, "token", token)
        object.__setattr__(self, "kind", kind)
        object.__setattr__(
            self,
            "authored_timestamp",
            _finite(self.authored_timestamp, name="edge authored timestamp"),
        )
        object.__setattr__(
            self,
            "result_timestamp",
            _finite(self.result_timestamp, name="edge result timestamp"),
        )
        object.__setattr__(
            self,
            "result",
            _coerce_frozen_fields(self.result, name="protected-edge result"),
        )


@dataclass(frozen=True, slots=True)
class VisualizerLogicalFrame:
    runtime_generation: int
    engine_generation: int
    activation_id: int
    source_generation: int
    source_activation_id: int
    mode_id: str
    playing: bool
    logical_timestamp: float
    source_timestamp: float | None
    changed: bool
    present_frame: bool
    mode_reveal_ready: bool
    common: VisualizerCommonState
    mode_state: ModeFrame
    protected_edges: tuple[VisualizerProtectedEdge, ...] = ()

    def __post_init__(self) -> None:
        for name in (
            "runtime_generation",
            "engine_generation",
            "activation_id",
            "source_generation",
            "source_activation_id",
        ):
            identity = int(getattr(self, name))
            if identity < -1:
                raise ValueError(f"{name} must be -1 or non-negative")
            object.__setattr__(self, name, identity)
        mode_id = str(self.mode_id or "").strip().lower()
        if not mode_id or mode_id != self.mode_state.mode_id:
            raise ValueError("logical mode identity must match its mode state")
        if not isinstance(self.common, VisualizerCommonState):
            raise TypeError("common state must be VisualizerCommonState")
        if not isinstance(
            self.mode_state,
            (SpectrumFrame, SphereFrame, OscilloscopeFrame, BubbleFrame, DevCurveFrame, ExtrudedBubbleFrame, WaveformRibbonFrame,
             ConcreteRainFrame),
        ):
            raise TypeError("mode state must be one of the canonical immutable frames")
        edges = tuple(self.protected_edges)
        if not all(isinstance(edge, VisualizerProtectedEdge) for edge in edges):
            raise TypeError("protected edges must be VisualizerProtectedEdge values")
        object.__setattr__(self, "protected_edges", edges)
        object.__setattr__(self, "mode_id", mode_id)
        object.__setattr__(self, "playing", bool(self.playing))
        object.__setattr__(self, "changed", bool(self.changed))
        object.__setattr__(self, "present_frame", bool(self.present_frame))
        object.__setattr__(self, "mode_reveal_ready", bool(self.mode_reveal_ready))
        object.__setattr__(
            self,
            "logical_timestamp",
            _finite(self.logical_timestamp, name="logical timestamp"),
        )
        if self.source_timestamp is not None:
            object.__setattr__(
                self,
                "source_timestamp",
                _finite(self.source_timestamp, name="source timestamp"),
            )


def _rect_tuple(value: Sequence[object], *, name: str) -> RectTuple:
    if len(value) != 4:
        raise ValueError(f"{name} must contain x, y, width, height")
    rect = tuple(_finite(part, name=name) for part in value)
    if rect[2] < 0.0 or rect[3] < 0.0:
        raise ValueError(f"{name} size must be non-negative")
    return rect  # type: ignore[return-value]


def _size_tuple(value: Sequence[object], *, name: str) -> SizeTuple:
    if len(value) != 2:
        raise ValueError(f"{name} must contain width and height")
    size = tuple(_finite(part, name=name) for part in value)
    if size[0] <= 0.0 or size[1] <= 0.0:
        raise ValueError(f"{name} must be positive")
    return size  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class ResolvedVisualizerPresentation:
    """GUI-resolved presentation facts; no live registry or geometry reads."""

    shell_policy: VisualizerShellPolicy
    clip_policy: VisualizerClipPolicy
    viewport_resize_capable: bool
    outer_rect: RectTuple
    content_rect: RectTuple
    dpr: float
    baseline_viewport_size: SizeTuple
    baseline_aspect_ratio: float
    uniform_visual_scale: float
    viewport_extent: SizeTuple
    # Quick fade layers. ``scene_fade`` is the owner-authored visualizer scene
    # reveal resolved by ``QuickDisplayVisualizerOwner``. ``content_fade`` is
    # the renderer-side layer used for mode-transition/content attenuation and
    # is multiplied at the retained render seam by inherited Quick opacity
    # (including scene/startup reveal). Neither field owns a timer or cadence;
    # no QWidget/presentation-fade side channel exists.
    current_aspect_ratio: float
    scene_fade: float
    content_fade: float
    border_width: float
    # CUSTOM layout-owned content orientation. The persisted physical viewport
    # remains ``viewport_extent``; accepted modes derive their logical world from
    # this token without changing the outer card geometry.
    content_rotation_quarters: int = 0
    shell_style: FrozenFields = FrozenFields()
    # True only for the Expanded Visualizer's display-wide record (``resolve_expanded_visualizer_presentation``);
    # a mode may draw it differently (Spectrum: ``spectrum_display_bar_count``). Never persisted.
    expanded_display: bool = False
    # The display-wide record's display style (``core.settings.fullscreen_overlays.DISPLAY_STYLES``;
    # "default" for every other record). Its margin and frame are already resolved into the geometry above; consumers
    # read it only for what follows from the card meeting the display's edges (a renderer's overflow is held to the
    # card). Never persisted.
    display_style: str = "default"
    # The chrome the full-display overlays' own optional cards draw (border width, corner radius, shadow) when the
    # card's frame is not it: the widget cards' chrome, kept whatever the expanded card's frame is. Set on a frameless
    # shell's records (its frame draws no chrome; authored, scale-free) and on a non-Default display-wide record.
    # Empty: the frame's own (a card shell's records but those). Never persisted.
    overlay_chrome: FrozenFields = FrozenFields()

    def __post_init__(self) -> None:
        if not isinstance(self.shell_policy, VisualizerShellPolicy):
            raise TypeError("shell policy must already be resolved")
        if not isinstance(self.clip_policy, VisualizerClipPolicy):
            raise TypeError("clip policy must already be resolved")
        object.__setattr__(self, "viewport_resize_capable", bool(self.viewport_resize_capable))
        object.__setattr__(self, "expanded_display", bool(self.expanded_display))
        if not isinstance(self.display_style, str) or not self.display_style:
            raise TypeError("display style must be a resolved style id")
        object.__setattr__(
            self, "overlay_chrome", _coerce_frozen_fields(self.overlay_chrome, name="overlay chrome")
        )
        object.__setattr__(self, "outer_rect", _rect_tuple(self.outer_rect, name="outer rect"))
        object.__setattr__(self, "content_rect", _rect_tuple(self.content_rect, name="content rect"))
        object.__setattr__(self, "dpr", _finite(self.dpr, name="DPR"))
        if self.dpr <= 0.0:
            raise ValueError("DPR must be positive")
        object.__setattr__(
            self,
            "baseline_viewport_size",
            _size_tuple(self.baseline_viewport_size, name="baseline viewport size"),
        )
        if self.baseline_viewport_size != CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE:
            raise ValueError("visualizer baseline viewport size is not canonical")
        object.__setattr__(
            self,
            "viewport_extent",
            _size_tuple(self.viewport_extent, name="viewport extent"),
        )
        object.__setattr__(
            self,
            "content_rotation_quarters",
            normalize_content_rotation_quarters(self.content_rotation_quarters),
        )
        for name in (
            "baseline_aspect_ratio",
            "uniform_visual_scale",
            "current_aspect_ratio",
        ):
            value = _finite(getattr(self, name), name=name)
            if value <= 0.0:
                raise ValueError(f"{name} must be positive")
            object.__setattr__(self, name, value)
        if not math.isclose(
            self.baseline_aspect_ratio,
            CANONICAL_VISUALIZER_BASELINE_ASPECT_RATIO,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            raise ValueError("visualizer baseline aspect ratio is not canonical")
        if self.content_rotation_quarters & 1:
            expected_aspect = self.viewport_extent[1] / self.viewport_extent[0]
        else:
            expected_aspect = self.viewport_extent[0] / self.viewport_extent[1]
        if not math.isclose(
            self.current_aspect_ratio,
            expected_aspect,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            raise ValueError("current aspect ratio does not match viewport extent")
        for name in ("scene_fade", "content_fade"):
            value = _finite(getattr(self, name), name=name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be in [0, 1]")
            object.__setattr__(self, name, value)
        border_width = _finite(self.border_width, name="border width")
        if border_width < 0.0:
            raise ValueError("border width must be non-negative")
        object.__setattr__(self, "border_width", border_width)
        object.__setattr__(
            self,
            "shell_style",
            _coerce_frozen_fields(self.shell_style, name="shell style"),
        )

    @property
    def logical_viewport_extent(self) -> SizeTuple:
        # Preserve the pre-feature steady-state tuple on 0°/180°; only odd
        # quarter-turns need a derived allocation.
        if self.content_rotation_quarters & 1:
            return (self.viewport_extent[1], self.viewport_extent[0])
        return self.viewport_extent

    @property
    def content_viewport_size(self) -> SizeTuple:
        return self.logical_viewport_extent


@dataclass(frozen=True, slots=True)
class VisualizerRenderSnapshot:
    logical_revision: int
    logical: VisualizerLogicalFrame
    presentation: ResolvedVisualizerPresentation

    def __post_init__(self) -> None:
        revision = int(self.logical_revision)
        if revision <= 0:
            raise ValueError("logical revision must be positive")
        if not isinstance(self.logical, VisualizerLogicalFrame):
            raise TypeError("logical state must be VisualizerLogicalFrame")
        if not isinstance(self.presentation, ResolvedVisualizerPresentation):
            raise TypeError("presentation must be ResolvedVisualizerPresentation")
        object.__setattr__(self, "logical_revision", revision)


def compose_visualizer_render_snapshot(
    logical: VisualizerLogicalFrame,
    presentation: ResolvedVisualizerPresentation,
    *,
    logical_revision: int,
) -> VisualizerRenderSnapshot:
    """Compose one complete render snapshot at the GUI/Quick sync boundary."""

    if not isinstance(logical, VisualizerLogicalFrame):
        raise TypeError("logical frame must be immutable VisualizerLogicalFrame")
    if not isinstance(presentation, ResolvedVisualizerPresentation):
        raise TypeError("presentation must already be resolved")
    return VisualizerRenderSnapshot(
        logical_revision=logical_revision,
        logical=logical,
        presentation=presentation,
    )


__all__ = [
    "BubbleFrame",
    "CANONICAL_VISUALIZER_BASELINE_ASPECT_RATIO",
    "CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE",
    "CONCRETE_RAIN_STRIKES",
    "ConcreteRainFrame",
    "DevCurveFrame",
    "FrozenFields",
    "ModeFrame",
    "OscilloscopeFrame",
    "ResolvedVisualizerPresentation",
    "SphereFrame",
    "SpectrumFrame",
    "VisualizerCommonState",
    "VisualizerEnergyState",
    "VisualizerLogicalFrame",
    "VisualizerProtectedEdge",
    "VisualizerRenderSnapshot",
    "VisualizerTransientState",
    "compose_visualizer_render_snapshot",
    "freeze_render_fields",
    "freeze_render_value",
]
