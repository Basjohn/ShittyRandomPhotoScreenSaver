"""Sphere's native record (Current_Plan.md N5.3, "Sphere's port"), version 6.

A generic mode's runtime schema (D12, ``native_schema._RUNTIME_SCHEMA_MODULES``). The record carries what follows the
frame: the frame block's state members (``rendering.native.sphere_values.STATE_MEMBERS``, named for the program,
``sphere_values.member_name``: the section drives, rotation, size pulse, tracer, the voice's places on the shell, the places' lights and the
four particle cohorts, the rainbow's phase, Mirror Cubes' strength as the wallpaper's fade-in leaves it and the
crossfade's blend), the shadow layers' colour and offset (``STATE_LAYERED``: both follow the size pulse, named per
layer, ``sphere_values.layer_member_name``), ``outtake`` (a departing cohort's second draw of each layer, the ``_out``
passes' ``when``) and ``drawn`` (the content showing at the scene-folded fade, every other pass's ``when``). The
content fade is not a record member: the core fills ``uFade`` from its ``u_fade``, the card's content fade with the
scene's opacity folded in (``sphere_values.CORE_FILLED``). Mirror Cubes' crossfade has a history held per drawn item
(``extruded_spectrum_values.Reflection``), so the record is encoded from the drawn snapshot (``encode_drawn``, a fresh
history; the route's item holds its own: ``encode_held``). The Settings and the card decide everything else
(``sphere_values.settings``).

A change to the fields or the layout is a new version. Version 2 (21 Dec): the section drives are the shell's zones
(``sphere_zones.ZONE_COUNT``), eight octants before. Version 3 (22 Dec): the voice's places (``voice_places``) in, the five
aggregate ``incoming`` fields no shader read out. Version 4 (22 Dec): each patch's own light (``hit_lights``) in. Version 5 (22 Dec):
every place's, the voice's too (``zone_lights``, all ``ZONE_COUNT``). Version 6 (26 Dec): the single blocks the voice and the
tracer stand on (``voice_blocks``, ``tracer_blocks``) in, the tracer's phase, which no shader reads any more, out.
"""
from __future__ import annotations

from typing import Any

from core.visualizer_engine.native_schema import (
    NativeLayout, NativeSchema, NativeSchemaError, native_schema_id, validate_record_head)
from core.visualizer_engine.packet_abi import MODE_CODES

MODE_ID = "sphere"
VERSION = 6
SCHEMA_ID = native_schema_id(MODE_CODES[MODE_ID], VERSION)


def _member_entries() -> tuple[tuple[str, str, int], ...]:
    from core.visualizer_engine.extruded_spectrum_native_schema import field_kind
    from rendering.native.sphere_values import state_fields

    return tuple((name, *field_kind(kind)) for name, kind in state_fields())


MEMBER_ENTRIES = _member_entries()
#: The outtake draws' switch (the ``_out`` passes' ``when``) and the frame's (every other pass's ``when``: the renderer
#: draws nothing while the content fade is 0).
RECORD_ENTRIES: tuple[tuple[str, str, int], ...] = (("outtake", "u32", 1), ("drawn", "u32", 1))
_ENTRIES = MEMBER_ENTRIES + RECORD_ENTRIES
LAYOUT = NativeLayout.build(_ENTRIES)
FIELD_NAMES = tuple(name for name, _kind, _count in _ENTRIES)
_COHORTS = 4
_RANGES = {"sphere_u_cohort_count": _COHORTS}


def _int_limit() -> int:
    from core.visualizer_engine.extruded_spectrum_native_schema import INT_LIMIT

    return INT_LIMIT


#: The core's range rules (a u32 scalar's only: the cohorts' section, lane and outtake arrays are the producer's to
#: keep in range, ``SphereParticleCohort``'s validation).
FIELD_CHECKS: tuple[tuple[str, str, int], ...] = (
    *((name, "at_most", _RANGES.get(name, _int_limit())) for name, kind, count in MEMBER_ENTRIES
      if kind == "u32" and count == 1),
    ("outtake", "at_most", 1),
    ("drawn", "at_most", 1),
)


def _numbers(name: str, kind: str, count: int, value: Any) -> object:
    from core.visualizer_engine.extruded_spectrum_native_schema import _numbers as numbers

    return numbers(name, kind, count, value)


def project(frame: Any, presentation: Any, reflection: Any = None) -> dict[str, object]:
    """The record's field values (header words excluded) of a Sphere ``VisualizerLogicalFrame`` drawn by
    ``presentation``, stepping ``reflection`` (a fresh one when None)."""
    if getattr(frame, "mode_id", None) != MODE_ID:
        raise NativeSchemaError(f"Sphere's native schema cannot carry a {getattr(frame, 'mode_id', None)!r} frame")
    from rendering.native.extruded_spectrum_values import Reflection
    from rendering.native.sphere_values import layer_member_name, member_name, state_values

    members, fields = state_values(frame, presentation, Reflection() if reflection is None else reflection)
    filled = {(layer_member_name(*key) if isinstance(key, tuple) else member_name(key)): value
              for key, value in members.items()}
    values: dict[str, object] = {}
    for name, kind, count in MEMBER_ENTRIES:
        if name not in filled:
            raise NativeSchemaError(f"Sphere's frame has no value for {name}")
        values[name] = _numbers(name, kind, count, filled[name])
    values["outtake"] = _numbers("outtake", "u32", 1, fields["outtake"])
    values["drawn"] = _numbers("drawn", "u32", 1, fields["drawn"])
    return values


def encode(frame: Any, presentation: Any = None, reflection: Any = None) -> bytes:
    """The writer: one Sphere logical frame drawn by ``presentation`` as the version-4 record. The shadow's offset is
    the card's (its radius): a frame without a presentation raises (``encode_drawn`` takes a drawn snapshot)."""
    if presentation is None:
        raise NativeSchemaError("Sphere's record is encoded from the drawn snapshot (encode_drawn): its shadow offset "
                                "and content fade are the card's")
    return LAYOUT.pack(SCHEMA_ID, project(frame, presentation, reflection))


def encode_held(snapshot: Any, reflection: Any) -> bytes:
    """The record of a drawn snapshot, stepping the drawn item's ``reflection``."""
    return encode(snapshot.logical, snapshot.presentation, reflection)


def encode_drawn(snapshot: Any) -> bytes:
    """The record of a drawn snapshot with a fresh wallpaper history (a first wallpaper fades in from its frame)."""
    return encode_held(snapshot, None)


def decode(payload: bytes) -> dict[str, object]:
    """The reference reader: the record's fields by name (header words excluded)."""
    validate_record_head(payload, SCHEMA)
    unpacked = LAYOUT.unpack(payload)
    return {name: unpacked[name] for name in FIELD_NAMES}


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
