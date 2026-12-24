"""Concrete Rain's native record, version 5 (``native_schema._RUNTIME_SCHEMA_MODULES``).

``MEMBERS`` is the whole of it: each block member of the program's texts and each field a compute entry reads, filled by
name from ``rendering.native.concrete_rain_values.record_values``. A member the drawing gains is one line here and its
value there. The record is the drawn snapshot's (the street is seen from the card's camera) and steps the drawn item's
kept street (``encode_held``; ``core.kept_street``). A change of the fields is a new version.
"""
from __future__ import annotations

import math
from typing import Any

from core.visualizer_engine.native_schema import (
    NativeLayout, NativeSchema, NativeSchemaError, native_schema_id, validate_record_head)
from core.visualizer_engine.packet_abi import MODE_CODES

MODE_ID = "concrete_rain"
VERSION = 5
SCHEMA_ID = native_schema_id(MODE_CODES[MODE_ID], VERSION)
#: The most groups an entry of the program dispatches along one side.
MOST_GROUPS = 1024
#: (name, kind, numbers).
MEMBERS: tuple[tuple[str, str, int], ...] = (
    # the kept street
    ("u_street_size", "f64", 4), ("u_street_plan", "f64", 4), ("u_street_eye", "f64", 4), ("u_street_aim", "f64", 4),
    ("u_street_ground", "f64", 4),
    # the water and the air, the pipe and the grate, the lamps, the picture
    ("u_water", "f64", 4), ("u_pour", "f64", 4), ("u_lamp_light", "f64", 32), ("u_strikes", "f64", 128),
    ("u_leaves", "f64", 4), ("u_show", "f64", 4),
    # the clocks, the lamps' sparks, the last seconds of the music
    ("u_clock", "f64", 4), ("u_flare", "f64", 8), ("u_heard", "f64", 256), ("u_waves", "f64", 4),
    # what a voice adds to the lit windows' own light
    ("u_windows", "f64", 4),
    # what the compute entries run on
    ("street_step", "u32", 1), ("street_groups", "u32", 1), ("street_groups_x", "u32", 1), ("street_groups_whole", "u32", 1),
    ("mirror_groups", "u32", 1), ("mirror_groups_x", "u32", 1), ("mirror_groups_whole", "u32", 1), ("both_groups", "u32", 1),
)
LAYOUT = NativeLayout.build(MEMBERS)
FIELD_NAMES = tuple(name for name, _kind, _count in MEMBERS)
FIELD_CHECKS = tuple((name, "at_most", MOST_GROUPS) for name, kind, _count in MEMBERS
                     if kind == "u32" and name != "street_step")


def project(values: dict[str, Any]) -> dict[str, object]:
    """``values`` as the record holds them: every member there, each the right count of finite numbers."""
    if set(values) != set(FIELD_NAMES):
        raise NativeSchemaError(f"Concrete Rain's record is short of or past {sorted(set(values) ^ set(FIELD_NAMES))}")
    out: dict[str, object] = {}
    for name, kind, count in MEMBERS:
        if kind == "u32":
            out[name] = int(values[name])
            if not 0 <= out[name] <= 0xFFFFFFFF:
                raise NativeSchemaError(f"{name} is not a u32")
            continue
        numbers = tuple(float(v) for v in values[name])
        if len(numbers) != count or not all(map(math.isfinite, numbers)):
            raise NativeSchemaError(f"{name} is not {count} finite numbers")
        out[name] = numbers
    return out


def encode(frame: Any) -> bytes:
    raise NativeSchemaError("Concrete Rain's record is encoded from the drawn snapshot (encode_held): its street is seen "
                            "from the card's camera")


def encode_held(snapshot: Any, held: Any) -> bytes:
    """The record of a drawn snapshot, one step further on the drawn item's kept street."""
    if getattr(snapshot.logical, "mode_id", None) != MODE_ID:
        raise NativeSchemaError(f"Concrete Rain's native schema cannot carry a {snapshot.logical.mode_id!r} frame")
    from rendering.native.concrete_rain_values import record_values

    return LAYOUT.pack(SCHEMA_ID, project(record_values(snapshot, held)))


def encode_drawn(snapshot: Any) -> bytes:
    """The record of a drawn snapshot as the first of its street."""
    from core.kept_street import KeptStreet

    return encode_held(snapshot, KeptStreet())


def decode(payload: bytes) -> dict[str, object]:
    """The reference reader: the record's fields by name (header words excluded)."""
    validate_record_head(payload, SCHEMA)
    unpacked = LAYOUT.unpack(payload)
    return {name: unpacked[name] for name in FIELD_NAMES}


class _DrawnSchema(NativeSchema):
    """The schema whose records are encoded from the drawn snapshot with its item's kept street."""

    __slots__ = ()

    def encode_drawn(self, snapshot: Any) -> bytes:
        return encode_drawn(snapshot)

    def encode_held(self, snapshot: Any, held: Any) -> bytes:
        return encode_held(snapshot, held)


SCHEMA = _DrawnSchema(mode_id=MODE_ID, version=VERSION, layout=LAYOUT, encode=encode, decode=decode,
                      fields=FIELD_NAMES, checks=FIELD_CHECKS)
SCHEMAS = (SCHEMA,)
