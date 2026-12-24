"""Neon Lake's native record (Current_Plan.md N5.5, "The port"; persisted id ``shockwave_grid``), version 9.

A generic mode's runtime schema (D12, ``native_schema._RUNTIME_SCHEMA_MODULES``). The record carries what follows
the frame: each program's state members (``rendering.native.shockwave_grid_values.STATE_MEMBERS``, named for their
program, ``shockwave_grid_values.member_name``: the events' count, the bars, the mid-band mean and beat pulse, the
music drive, the camera's pose with its terrain-floor eye, the Sun or Moon on its orbit, the beat-star cells, the
clocks, the idle swell, the reaction's drives and off flag), the events' std430 rows
as the renderer binds them (f32, with their used length in floats), the shaft light (on, its place in the scene's uv:
the rays' ``rays_u_light``, and its colour times strength: the composite's ``u_shaft_colour``) and the skips
(``drawn``, ``reflections``; ``shaft_on`` is one too, each holding ``drawn``). The camera
and the shaft light are seen through the drawn card, so the record is encoded from the drawn snapshot
(``encode_drawn``). The Settings and the card decide everything else (``shockwave_grid_values.settings``).

A change to the fields or the layout is a new version (2, 16 Dec: the reaction's drives carry the hit, ``growth_ground``
says when Growth's sites settle again; 3: Vertex Trace's fronts; 4, 17 Dec: the nebula's drift apart from its turn, and
``sky_map``, which says when the mirrored sky is drawn again; 5, 17 Dec: ``shore_ground``, which says when the smooth
shoreline is worked out again; 6, 22 Dec: the struck water's steps, its rain and the hits the music asks for,
``neon_rain``; 7, 23 Dec: Water Swell's sea, chop and rings with the lake's own clock, ``neon_swell``, and an eclipse's
rays as the ground and the crest lines take them, ``neon_rays``; 8, 24 Dec: the two clocks as whole ticks,
``steady_clock``, and the scroll a pace, which the Settings decide; 9, 24 Dec: the sky's drift the
same, its own clock and two paces).
"""
from __future__ import annotations

from typing import Any

import numpy as np

from core.surface_field import HITS, SLOTS
from core.visualizer_engine.native_schema import (
    NativeLayout, NativeSchema, NativeSchemaError, native_schema_id, validate_record_head)
from core.visualizer_engine.packet_abi import MODE_CODES

MODE_ID = "shockwave_grid"
VERSION = 9
SCHEMA_ID = native_schema_id(MODE_CODES[MODE_ID], VERSION)
#: The most an int member's u32 field holds (the core fills an int only under a range rule within int32).
INT_LIMIT = 2147483647


def field_kind(glsl_type: str) -> tuple[str, int]:
    """A member's record field (kind, count) by its GLSL type: a vec4 an f64x4, an int a u32, every other float
    member (arrays and matrices too) its numbers as f64 (``program_blocks.h``: f64 numbers fill the components)."""
    from rendering.native.shockwave_grid_values import member_numbers, member_type

    base, count = member_type(glsl_type)
    if glsl_type == "vec4":
        return "f64x4", 1
    if base in ("int", "uint", "bool"):
        return "u32", count
    return "f64", member_numbers(glsl_type)


def _member_entries() -> tuple[tuple[str, str, int], ...]:
    from rendering.native.shockwave_grid_values import block_members, state_fields

    return tuple((name, *field_kind(block_members(program)[member])) for name, program, member in state_fields())


def _event_capacity() -> int:
    from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_CAPACITY
    from rendering.native.shockwave_grid_values import EVENT_FLOATS

    return SHOCKWAVE_CAPACITY * EVENT_FLOATS


_FIELD_COUNTS = ("field_steps", *(f"field_slot_{slot}" for slot in range(SLOTS)))
MEMBER_ENTRIES = _member_entries()
#: The events' rows at their most (``shockwave_event_records`` keeps ``SHOCKWAVE_CAPACITY``).
EVENT_CAPACITY = _event_capacity()
RECORD_ENTRIES: tuple[tuple[str, str, int], ...] = (
    ("events", "f32", EVENT_CAPACITY), ("events_floats", "u32", 1),
    ("drawn", "u32", 1), ("reflections", "u32", 1),
    ("shaft_on", "u32", 1), ("rays_u_light", "f64", 2), ("u_shaft_colour", "f64", 3), ("rays_u_fan", "f64x4", 1),
    ("rays_u_beams", "f64", 3), ("growth_ground", "u32", 1),
    ("sky_map", "u32", 1), ("shore_ground", "u32", 1),
    *((name, "u32", 1) for name in _FIELD_COUNTS), ("u_field_rain", "f64x4", 1), ("u_field_hits", "f64", 4 * HITS),
)
_ENTRIES = MEMBER_ENTRIES + RECORD_ENTRIES
LAYOUT = NativeLayout.build(_ENTRIES)
FIELD_NAMES = tuple(name for name, _kind, _count in _ENTRIES)
_FLAGS = ("drawn", "reflections", "shaft_on")
FIELD_CHECKS: tuple[tuple[str, str, int], ...] = (
    *((name, "at_most", INT_LIMIT) for name, kind, _count in MEMBER_ENTRIES if kind == "u32"),
    ("events_floats", "at_most", EVENT_CAPACITY),
    *((name, "at_most", 1) for name in _FLAGS), ("growth_ground", "at_most", INT_LIMIT),
    ("sky_map", "at_most", INT_LIMIT), ("shore_ground", "at_most", INT_LIMIT),
    *((name, "at_most", INT_LIMIT) for name in _FIELD_COUNTS),
)


def _numbers(name: str, kind: str, count: int, value: Any) -> object:
    from core.visualizer_engine.waveform_native_schema import flat_numbers

    expected = 4 * count if kind == "f64x4" else count
    numbers = flat_numbers(value)
    if len(numbers) != expected or not all(np.isfinite(numbers)):
        raise NativeSchemaError(f"{name} is not {expected} finite numbers")
    if kind == "u32":
        if not all(0 <= v <= INT_LIMIT and v == int(v) for v in numbers):
            raise NativeSchemaError(f"{name} is not {expected} whole numbers from 0 to {INT_LIMIT}")
        numbers = tuple(int(v) for v in numbers)
    return numbers if expected > 1 else numbers[0]


def project(frame: Any, presentation: Any, geometry: dict) -> dict[str, object]:
    """The record's field values (header words excluded) of a Neon Lake ``VisualizerLogicalFrame`` drawn by
    ``presentation`` on a card of ``geometry`` (``shockwave_grid_values.card_geometry``)."""
    if getattr(frame, "mode_id", None) != MODE_ID:
        raise NativeSchemaError(f"Neon Lake's native schema cannot carry a {getattr(frame, 'mode_id', None)!r} frame")
    from rendering.native.shockwave_grid_values import member_name, state_values

    members, fields = state_values(frame, presentation, geometry)
    filled = {member_name(program, member): value
              for program, values in members.items() for member, value in values.items()}
    values: dict[str, object] = {}
    for name, kind, count in MEMBER_ENTRIES:
        if name not in filled:
            raise NativeSchemaError(f"Neon Lake's frame has no value for {name}")
        values[name] = _numbers(name, kind, count, filled[name])
    events = fields["events"]
    if len(events) > LAYOUT.field("events").size or len(events) % 4:
        raise NativeSchemaError(f"Neon Lake's events hold {len(events)} bytes, past {LAYOUT.field('events').size} "
                                "or not whole floats")
    values["events"], values["events_floats"] = events, len(events) // 4
    for name, kind, count in RECORD_ENTRIES[2:]:
        values[name] = _numbers(name, kind, count, fields[name])
    return values


def encode(frame: Any, presentation: Any = None, geometry: dict | None = None) -> bytes:
    """The writer: one Neon Lake logical frame drawn by ``presentation`` on a card of ``geometry`` as the current
    record. The camera and the shaft light are seen through the card: a frame without one raises (``encode_drawn``
    takes a drawn snapshot)."""
    if presentation is None or geometry is None:
        raise NativeSchemaError("Neon Lake's record is encoded from the drawn snapshot (encode_drawn): its camera and "
                                "shaft light are seen through the card")
    return LAYOUT.pack(SCHEMA_ID, project(frame, presentation, geometry))


def encode_drawn(snapshot: Any) -> bytes:
    """The record of a drawn snapshot: its logical frame on its presentation's card."""
    from rendering.native.shockwave_grid_values import drawn_geometry

    return encode(snapshot.logical, snapshot.presentation, drawn_geometry(snapshot.presentation))


def decode(payload: bytes) -> dict[str, object]:
    """The reference reader: the record's fields by name (header words excluded); the events as their bytes."""
    validate_record_head(payload, SCHEMA)
    unpacked = LAYOUT.unpack(payload)
    values = {name: unpacked[name] for name in FIELD_NAMES}
    field_ = LAYOUT.field("events")
    values["events"] = bytes(payload[field_.offset:field_.offset + field_.size])
    return values


class _DrawnSchema(NativeSchema):
    """The schema whose records are encoded from the drawn snapshot (``encode_drawn``)."""

    __slots__ = ()

    def encode_drawn(self, snapshot: Any) -> bytes:
        return encode_drawn(snapshot)


SCHEMA = _DrawnSchema(mode_id=MODE_ID, version=VERSION, layout=LAYOUT, encode=encode, decode=decode,
                      fields=FIELD_NAMES, checks=FIELD_CHECKS)
SCHEMAS = (SCHEMA,)
