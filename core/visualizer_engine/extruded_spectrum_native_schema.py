"""Extruded Spectrum's native record (Current_Plan.md N5.3, "The port, Extruded Spectrum first"), version 1.

A generic mode's runtime schema (D12, ``native_schema._RUNTIME_SCHEMA_MODULES``). The record carries what follows
the frame: the bar program's state members (``rendering.native.extruded_spectrum_values.STATE_MEMBERS``, named for
the program, ``extruded_spectrum_values.member_name``: the bar count, the hue drift's phase, Mirror Faces' strength as
the wallpaper's fade-in leaves it and the crossfade's blend), the bars' std430 rows in the painter's order as the
renderer binds them (f32, with their used length in floats) and the skip (``drawn``). The bar field is the drawn
card's, and Mirror Faces' crossfade has a history held per drawn item (``extruded_spectrum_values.Reflection``), so
the record is encoded from the drawn snapshot (``encode_drawn``, a fresh history; the route's item holds its own:
``encode_held``). The Settings and the card decide everything else (``extruded_spectrum_values.settings``).

A change to the fields or the layout is a new version.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from core.visualizer_engine.native_schema import (
    NativeLayout, NativeSchema, NativeSchemaError, native_schema_id, validate_record_head)
from core.visualizer_engine.packet_abi import MODE_CODES

MODE_ID = "extruded_spectrum"
VERSION = 1
SCHEMA_ID = native_schema_id(MODE_CODES[MODE_ID], VERSION)
#: The most an int member's u32 field holds (the core fills an int only under a range rule within int32).
INT_LIMIT = 2147483647


def field_kind(glsl_type: str) -> tuple[str, int]:
    """A member's record field (kind, count) by its GLSL type: a vec4 an f64x4, an int a u32, every other float
    member its numbers as f64 (``program_blocks.h``: f64 numbers fill the components)."""
    from rendering.native.extruded_spectrum_values import member_numbers, member_type

    base, count = member_type(glsl_type)
    if glsl_type == "vec4":
        return "f64x4", 1
    if base in ("int", "uint", "bool"):
        return "u32", count
    return "f64", member_numbers(glsl_type)


def _member_entries() -> tuple[tuple[str, str, int], ...]:
    from rendering.native.extruded_spectrum_values import block_members, state_fields

    return tuple((name, *field_kind(block_members()[member])) for name, _program, member in state_fields())


def _bar_capacity() -> int:
    from rendering.native.extruded_spectrum_values import BAR_FLOATS, max_bars

    return max_bars() * BAR_FLOATS


MEMBER_ENTRIES = _member_entries()
#: The bars' rows at their most (``extruded_bar_records`` of ``SPECTRUM_MAX_BARS`` bars).
BAR_CAPACITY = _bar_capacity()
#: The bars, their used length, the instances each pass draws (its own field: the core gives a record field one
#: owner, and ``bars_u_bar_count`` is a block member) and the skip.
RECORD_ENTRIES: tuple[tuple[str, str, int], ...] = (
    ("bars", "f32", BAR_CAPACITY), ("bars_floats", "u32", 1), ("bar_instances", "u32", 1), ("drawn", "u32", 1),
)
_ENTRIES = MEMBER_ENTRIES + RECORD_ENTRIES
LAYOUT = NativeLayout.build(_ENTRIES)
FIELD_NAMES = tuple(name for name, _kind, _count in _ENTRIES)
_BAR_COUNT = "bars_u_bar_count"
FIELD_CHECKS: tuple[tuple[str, str, int], ...] = (
    *((name, "at_most", INT_LIMIT) for name, kind, _count in MEMBER_ENTRIES if kind == "u32" and name != _BAR_COUNT),
    (_BAR_COUNT, "at_most", BAR_CAPACITY // 3),
    ("bar_instances", "at_most", BAR_CAPACITY // 3),
    ("bars_floats", "at_most", BAR_CAPACITY),
    ("drawn", "at_most", 1),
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


def project(frame: Any, presentation: Any, geometry: dict, reflection: Any = None) -> dict[str, object]:
    """The record's field values (header words excluded) of an Extruded Spectrum ``VisualizerLogicalFrame`` drawn by
    ``presentation`` on a card of ``geometry`` (``extruded_spectrum_values.card_geometry``), stepping
    ``reflection`` (a fresh one when None)."""
    if getattr(frame, "mode_id", None) != MODE_ID:
        raise NativeSchemaError(f"Extruded Spectrum's native schema cannot carry a {getattr(frame, 'mode_id', None)!r} "
                                "frame")
    from rendering.native.extruded_spectrum_values import Reflection, member_name, state_values

    members, fields = state_values(frame, presentation, geometry, Reflection() if reflection is None else reflection)
    filled = {member_name(member): value for member, value in members.items()}
    values: dict[str, object] = {}
    for name, kind, count in MEMBER_ENTRIES:
        if name not in filled:
            raise NativeSchemaError(f"Extruded Spectrum's frame has no value for {name}")
        values[name] = _numbers(name, kind, count, filled[name])
    bars = fields["bars"]
    if len(bars) > LAYOUT.field("bars").size or len(bars) % 4:
        raise NativeSchemaError(f"Extruded Spectrum's bars hold {len(bars)} bytes, past {LAYOUT.field('bars').size} "
                                "or not whole floats")
    values["bars"], values["bars_floats"] = bars, len(bars) // 4
    values["bar_instances"] = _numbers("bar_instances", "u32", 1, fields["bar_instances"])
    values["drawn"] = _numbers("drawn", "u32", 1, fields["drawn"])
    return values


def encode(frame: Any, presentation: Any = None, geometry: dict | None = None, reflection: Any = None) -> bytes:
    """The writer: one Extruded Spectrum logical frame drawn by ``presentation`` on a card of ``geometry`` as the
    version-1 record. The bar field is the card's: a frame without one raises (``encode_drawn`` takes a drawn
    snapshot)."""
    if presentation is None or geometry is None:
        raise NativeSchemaError("Extruded Spectrum's record is encoded from the drawn snapshot (encode_drawn): its "
                                "bar field is the card's")
    return LAYOUT.pack(SCHEMA_ID, project(frame, presentation, geometry, reflection))


def encode_held(snapshot: Any, reflection: Any) -> bytes:
    """The record of a drawn snapshot on its presentation's card, stepping the drawn item's ``reflection``."""
    from rendering.native.extruded_spectrum_values import drawn_geometry

    return encode(snapshot.logical, snapshot.presentation, drawn_geometry(snapshot.presentation), reflection)


def encode_drawn(snapshot: Any) -> bytes:
    """The record of a drawn snapshot with a fresh wallpaper history (a first wallpaper fades in from its frame)."""
    return encode_held(snapshot, None)


def decode(payload: bytes) -> dict[str, object]:
    """The reference reader: the record's fields by name (header words excluded); the bars as their bytes."""
    validate_record_head(payload, SCHEMA)
    unpacked = LAYOUT.unpack(payload)
    values = {name: unpacked[name] for name in FIELD_NAMES}
    field_ = LAYOUT.field("bars")
    values["bars"] = bytes(payload[field_.offset:field_.offset + field_.size])
    return values


class _DrawnSchema(NativeSchema):
    """The schema whose records are encoded from the drawn snapshot (``encode_drawn``), or with the drawn item's
    wallpaper history (``encode_held``)."""

    __slots__ = ()

    def encode_drawn(self, snapshot: Any) -> bytes:
        return encode_drawn(snapshot)

    def encode_held(self, snapshot: Any, reflection: Any) -> bytes:
        return encode_held(snapshot, reflection)


SCHEMA = _DrawnSchema(mode_id=MODE_ID, version=VERSION, layout=LAYOUT, encode=encode, decode=decode,
                      fields=FIELD_NAMES, checks=FIELD_CHECKS)
SCHEMAS = (SCHEMA,)
