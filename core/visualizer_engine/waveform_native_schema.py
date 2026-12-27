"""Waveform Ribbon's fixed-layout native frame schema (native core N5.4; mode id ``waveform_ribbon``).

A generic mode's runtime schema (D12, ``native_schema._RUNTIME_SCHEMA_MODULES``): handed to the core when the route
binds its stream, never compiled into the module. The record carries everything Waveform's passes draw that follows
the frame, each field named as the member it fills (``rendering.gl_programs.waveform_shader_files.member_name``:
``<pass>_<member>``) and holding the Python renderer's own value (``waveform_pass_values``, byte-exact with its
packed blocks), except the members the card decides (``SETTINGS_MEMBERS``: each pass's viewport and the floor's
pre-pass mode, the route's settings). Beside them: the composite's bloom strength and HDR exposure; the five streams
(the ribbons' knot packet, the strand cohorts' births, the event sparks' births, the Pulse Rim field and the Bead's
records, f32 each with its used length in floats); the draws' counts (the ribbons' instances and vertices, the strays'
vertices, the beads) and
the compute groups of the world field and the yielding floor.

A pass the recipe leaves out (the fog's, the yielding floor's, the strays', the sparks', the floor's pre-pass) keeps
its fields at zero; its program variant leaves them unread (``native_route.waveform_program``).

The record needs the frame's framed view (its camera, N0.4): ``project`` refuses a frame without one.

Version 1. A change to the fields or the layout is a new version.
"""
from __future__ import annotations

import math
from array import array
from typing import Any

from core.visualizer_engine.native_schema import (
    NativeLayout,
    NativeSchema,
    NativeSchemaError,
    native_schema_id,
    validate_record_head,
)
from core.visualizer_engine.packet_abi import MODE_CODES

MODE_ID = "waveform_ribbon"
VERSION = 1
SCHEMA_ID = native_schema_id(MODE_CODES[MODE_ID], VERSION)

def _capacities() -> dict[str, int]:
    from core.ribbon_bursts import CAPACITY, STRIDE
    from core.ribbon_frames import MAX_SUBDIVISIONS
    from core.ribbon_geometry import MAX_PATH_SAMPLES
    from core.ribbon_packet import MAX_PACKET_BYTES, MAX_RIBBONS
    from core.ribbon_strand_cohorts import COHORT_BYTES
    from core.waveform_ribbon_beads import CAPACITY as BEADS, STRIDE as BEAD_STRIDE
    from core.waveform_ribbon_dynamics import PULSE_GRID
    from rendering.gl_programs.ribbon import BOW_STATIONS, BOW_STRIPS, CLOTH_STATIONS, CLOTH_STRIPS

    return {
        "knot_floats": MAX_PACKET_BYTES // 4,
        "cohort_floats": MAX_RIBBONS * COHORT_BYTES // 4,
        "burst_floats": CAPACITY * STRIDE,
        "burst_instances": CAPACITY,
        "pulse_floats": int(PULSE_GRID.size),
        "bead_floats": BEADS * BEAD_STRIDE,
        "bead_instances": BEADS,
        "ribbons": MAX_RIBBONS,
        # The culled body and both continuation extensions (2048 divisions), of flat ribbons, of bowed
        # ones or of cloth, whichever is more.
        "ribbon_vertices": max((MAX_PATH_SAMPLES - 1) * stations * 6 * strips + 2 * 2048 * 6 * strips
                               for stations, strips in ((MAX_SUBDIVISIONS, 1), (BOW_STATIONS, BOW_STRIPS), (CLOTH_STATIONS, CLOTH_STRIPS))),
        # Every knot's strays at the most per knot (8), 24 segments of 6 vertices each.
        "strays_vertices": MAX_PATH_SAMPLES * 8 * 24 * 6,
        "groups": 64,
    }


CAPACITIES = _capacities()


from core.visualizer_engine.waveform_native_names import CORE_MEMBERS, SHARED_MEMBERS, member_name  # noqa: E402,F401  (the rule's owner)


#: The members the card decides: the route's settings fill them (the pass's own target size, and whether the floor
#: reads its pre-pass), never the record.
SETTINGS_MEMBERS = frozenset({
    *(member_name(pass_id, "uViewport") for pass_id in ("ribbon", "ribbon_mirror", "ribbon_behind", "strays",
                                                        "strays_mirror", "bursts",
                                                        "bursts_mirror", "floor", "floor_prepass", "sky",
                                                        "sky_mirror", "cloth_mirror")),
    member_name("floor", "uSpecMode"), member_name("floor_prepass", "uSpecMode"),
    # The stones' tiles are the ground the card shows (N6.7).
    member_name("floor", "uStones"), member_name("stones", "uStoneTiles"),
})


#: The most an int member's u32 field holds (the core fills an int only under a range rule within int32).
INT_LIMIT = 2147483647


def field_kind(glsl_type: str, numbers: int) -> tuple[str, int]:
    """A member's record field (kind, count) by its GLSL type: a vec4 (or an array of them) ``f64x4`` per vec4, an
    int or int vector ``u32`` per number (under ``INT_LIMIT``), any other float member ``f64`` per number (ABI 40: the
    core fills a vec2, vec3 or mat4 from an f64 sequence)."""
    base = glsl_type.split("[")[0]
    if base == "vec4":
        return "f64x4", numbers // 4
    if base in ("int", "ivec2", "ivec3", "ivec4", "uint", "bool"):
        return "u32", numbers
    return "f64", numbers


def _member_entries() -> tuple[tuple[str, str, int], ...]:
    from core.visualizer_engine.waveform_native_members import PASS_MEMBERS

    entries, seen = [], set()
    for pass_id, members in PASS_MEMBERS:
        for member, numbers, glsl_type in members:
            name = member_name(pass_id, member)
            if name in seen or name in SETTINGS_MEMBERS or member in CORE_MEMBERS:
                continue
            seen.add(name)
            entries.append((name, *field_kind(glsl_type, numbers)))
    return tuple(entries)


MEMBER_ENTRIES = _member_entries()
STREAM_ENTRIES: tuple[tuple[str, str, int], ...] = (
    ("ribbon_knots", "f32", CAPACITIES["knot_floats"]),
    ("ribbon_cohorts", "f32", CAPACITIES["cohort_floats"]),
    ("ribbon_bursts", "f32", CAPACITIES["burst_floats"]),
    ("ribbon_pulse", "f32", CAPACITIES["pulse_floats"]),
    ("ribbon_beads", "f32", CAPACITIES["bead_floats"]),
)
COUNT_ENTRIES: tuple[tuple[str, str, int], ...] = (
    ("u_bloom_strength", "f64", 1),
    ("u_hdr_exposure", "f64", 1),
    ("ribbon_knot_floats", "u32", 1),
    ("ribbon_cohort_floats", "u32", 1),
    ("ribbon_burst_floats", "u32", 1),
    ("ribbon_pulse_floats", "u32", 1),
    ("ribbon_bead_floats", "u32", 1),
    ("ribbon_instances", "u32", 1),
    ("ribbon_vertices", "u32", 1),
    ("ribbon_behind_vertices", "u32", 1),
    ("strays_vertices", "u32", 1),
    ("bursts_instances", "u32", 1),
    ("beads_instances", "u32", 1),
    ("field_groups", "u32", 1),
    ("give_groups", "u32", 1),
    ("floor_cache_key", "u32", 1),
    ("smoke_step", "u32", 1),
)
_ENTRIES = MEMBER_ENTRIES + STREAM_ENTRIES + COUNT_ENTRIES
LAYOUT = NativeLayout.build(_ENTRIES)
FIELD_NAMES = tuple(name for name, _kind, _count in _ENTRIES)
FIELD_CHECKS: tuple[tuple[str, str, int], ...] = tuple(
    (name, "at_most", INT_LIMIT) for name, kind, _count in MEMBER_ENTRIES if kind == "u32") + (
    ("ribbon_knot_floats", "at_most", CAPACITIES["knot_floats"]),
    ("ribbon_cohort_floats", "at_most", CAPACITIES["cohort_floats"]),
    ("ribbon_burst_floats", "at_most", CAPACITIES["burst_floats"]),
    ("ribbon_pulse_floats", "at_most", CAPACITIES["pulse_floats"]),
    ("ribbon_bead_floats", "at_most", CAPACITIES["bead_floats"]),
    ("ribbon_instances", "at_most", CAPACITIES["ribbons"]),
    ("ribbon_vertices", "at_most", CAPACITIES["ribbon_vertices"]),
    ("ribbon_behind_vertices", "at_most", CAPACITIES["ribbon_vertices"]),
    ("strays_vertices", "at_most", CAPACITIES["strays_vertices"]),
    ("bursts_instances", "at_most", CAPACITIES["burst_instances"]),
    ("beads_instances", "at_most", CAPACITIES["bead_instances"]),
    ("field_groups", "at_most", CAPACITIES["groups"]),
    ("give_groups", "at_most", CAPACITIES["groups"]),
    ("smoke_step", "at_most", INT_LIMIT),
)


def flat_numbers(value: Any) -> tuple[float, ...]:
    """A member's value as its numbers in order (scalars, tuples, nested tuples, numpy values)."""
    if isinstance(value, (bytes, bytearray)):
        raise NativeSchemaError("a member's value is numbers, not bytes")
    if isinstance(value, (int, float)) or hasattr(value, "__float__") and not hasattr(value, "__len__"):
        return (float(value),)
    try:
        return tuple(array("d", value))                          # a plain row, as nearly every member is
    except TypeError:
        numbers: list[float] = []                                # rows in it
    for item in value:
        if isinstance(item, (int, float)) or hasattr(item, "__float__") and not hasattr(item, "__len__"):
            numbers.append(float(item))
        else:
            numbers.extend(flat_numbers(item))
    return tuple(numbers)


def _stream(name: str, data: bytes) -> tuple[bytes, int]:
    size = LAYOUT.field(name).size
    if len(data) > size or len(data) % 4:
        raise NativeSchemaError(f"{name} holds {len(data)} bytes, past its {size} or not whole floats")
    return bytes(data).ljust(size, b"\0"), len(data) // 4


def project(frame: Any) -> dict[str, object]:
    """The record's field values (header words excluded) of a Waveform ``VisualizerLogicalFrame``: the Python
    renderer's own pass values (``waveform_pass_values``) for its framed view."""
    if getattr(frame, "mode_id", None) != MODE_ID:
        raise NativeSchemaError(f"Waveform Ribbon's native schema cannot carry a {getattr(frame, 'mode_id', None)!r} "
                                "frame")
    state = frame.mode_state
    if not state.framed_view:
        raise NativeSchemaError("a Waveform frame without its card's framed view has no camera")
    from core.waveform_ribbon_beads import standing
    # The renderer's module is imported only by the writer (the GUI thread's route), never by a reader of the table.
    from rendering.quick.visualizer.implementations.waveform_ribbon import waveform_pass_values

    passes, counts = waveform_pass_values(state, (1, 1))
    values: dict[str, object] = {}
    filled = {member_name(pass_id, member): value for pass_id, members in passes.items()
              for member, value in members.items()}
    for name, kind, count in MEMBER_ENTRIES:
        value = filled.get(name)
        expected = 4 * count if kind == "f64x4" else count
        numbers = (0.0,) * expected if value is None else flat_numbers(value)
        # Their sum is finite only when each is: the one look nearly every member needs.
        if len(numbers) != expected or not math.isfinite(sum(numbers)) and not all(map(math.isfinite, numbers)):
            raise NativeSchemaError(f"{name} is not {expected} finite numbers")
        if kind == "u32":
            if not all(0 <= v <= INT_LIMIT and v == int(v) for v in numbers):
                raise NativeSchemaError(f"{name} is not {expected} whole numbers from 0 to {INT_LIMIT}")
            numbers = tuple(int(v) for v in numbers)
        values[name] = numbers if expected > 1 else numbers[0]
    recipe = state.scene
    values["u_bloom_strength"] = float(recipe.bloom)
    values["u_hdr_exposure"] = float(recipe.exposure)
    for stream, used, data in (("ribbon_knots", "ribbon_knot_floats", state.packet.payload),
                               ("ribbon_cohorts", "ribbon_cohort_floats", state.strands),
                               ("ribbon_bursts", "ribbon_burst_floats", state.particles),
                               ("ribbon_pulse", "ribbon_pulse_floats", state.pulse),
                               ("ribbon_beads", "ribbon_bead_floats",
                                standing(state.beads, recipe.material.cross_curve))):
        values[stream], values[used] = _stream(stream, data)
    values["ribbon_instances"] = int(counts.get("ribbon_instances", 0))
    values["ribbon_vertices"] = int(counts.get("ribbon_vertices", 0))
    values["ribbon_behind_vertices"] = values["ribbon_vertices"] if state.beads else 0   # the Bead's glass bends it
    values["strays_vertices"] = int(counts.get("strays_vertices", 0)) if "strays" in passes else 0
    values["bursts_instances"] = CAPACITIES["burst_instances"] if "bursts" in passes else 0
    values["beads_instances"] = int(counts.get("beads_instances", 0))
    values["field_groups"] = -(-int(counts.get("field_samples", 0)) // 64)
    values["give_groups"] = -(-int(counts.get("give_samples", 0)) // 64)
    values["smoke_step"] = 0 if state.smoke is None else int(state.smoke.step)   # the clock its two entries follow
    # 8.W: the floor cache only while the camera holds (the authored framing: Auto-Zoom moves the projection, and
    # Follow Pulse's truck the eye, every frame, so a cache there is redrawn every frame for nothing) and the yielding
    # floor is off (it moves the hit). Off, its key holds at 0: its pass draws once and the floor never reads it.
    held = float(state.zoom) == 1.0 and float(state.truck) == 0.0
    cached = held and values[member_name("floor", "uFloorGive")][1] <= 0.0
    values[member_name("floor", "uFloorCache")] = int(cached)
    values["floor_cache_key"] = floor_cache_key(values, recipe.floor) if cached else 0
    return values


#: The record values the floor cache's content is a function of (8.W; ``waveform_ribbon.FLOOR_FRAGMENT``'s grain and
#: rise): the floor's hit (its matrices and eye), the tile, the material's elongation and relief bias, the albedo's mip
#: bias, the view's forward axis, the yielding floor's switch and the flat floor's (its pass returns before writing),
#: each member and the components it reads (``tests/test_waveform_native_schema.py`` traces the pass's code against it).
FLOOR_CACHE_INPUTS = (("uFloorInverseMvp", None), ("uEye", None), ("uMvp", None), ("uFloor", (0,)),
                      ("uMaterialShape", (0, 1)), ("uHot", (3,)), ("uForward", None), ("uFloorGive", (1,)),
                      ("uFlat", None))


def floor_cache_key(values: dict[str, object], floor: Any) -> int:
    """The floor cache's key (ABI 60): a crc32 of the exact record values its pass reads (``FLOOR_CACHE_INPUTS``) and
    the floor maps' paths, so its pass draws again whenever any of them changes (a collision keeps a stale cache until
    the next change: 2^-32 a change). The record is a stateless projection of one frame, so a pure function of its
    inputs, never a counter; the core itself redraws at any size, allocation or build change. Never 0 (the key of a
    cache that is off). Limit (audit, 8 Dec): the maps enter by path only, and the core holds a kept run across a
    texture upload (on Vulkan a sent texture is drawn only once its job publishes), so maps changed at run time under
    one path set, or a path change drawn before its upload publishes, would leave the cache stale. The floor's maps are
    fixed assets (``Floor`` defaults; no setting names them): a map that becomes a setting needs the core's held run
    to carry its textures' generation first."""
    import struct
    import zlib

    key = 0
    for member, components in FLOOR_CACHE_INPUTS:
        value = values[member_name("floor", member)]
        numbers = (value,) if isinstance(value, (int, float)) else tuple(value)
        if components is not None:
            numbers = tuple(numbers[i] for i in components)
        key = zlib.crc32(struct.pack(f"<{len(numbers)}d", *numbers), key)
    for path in (floor.albedo, floor.roughness, floor.height):
        key = zlib.crc32(str(path).encode("utf-8") + b"\0", key)
    return (key & INT_LIMIT) or 1


def encode(frame: Any) -> bytes:
    """The writer: one Waveform logical frame as the version-1 record."""
    return LAYOUT.pack(SCHEMA_ID, project(frame))


def decode(payload: bytes) -> dict[str, object]:
    """The reference reader: the record's fields by name (header words excluded); the streams as their bytes."""
    validate_record_head(payload, SCHEMA)
    unpacked = LAYOUT.unpack(payload)
    values = {name: unpacked[name] for name in FIELD_NAMES}
    for stream, _kind, _count in STREAM_ENTRIES:
        field = LAYOUT.field(stream)
        values[stream] = bytes(payload[field.offset:field.offset + field.size])
    return values


SCHEMA = NativeSchema(mode_id=MODE_ID, version=VERSION, layout=LAYOUT, encode=encode, decode=decode,
                      fields=FIELD_NAMES, checks=FIELD_CHECKS)
SCHEMAS = (SCHEMA,)

__all__ = ["CAPACITIES", "COUNT_ENTRIES", "FIELD_CHECKS", "FIELD_NAMES", "LAYOUT", "MEMBER_ENTRIES", "MODE_ID",
           "SCHEMA", "SCHEMAS", "SCHEMA_ID", "SETTINGS_MEMBERS", "STREAM_ENTRIES", "VERSION", "decode", "encode",
           "FLOOR_CACHE_INPUTS", "flat_numbers", "floor_cache_key", "project"]
