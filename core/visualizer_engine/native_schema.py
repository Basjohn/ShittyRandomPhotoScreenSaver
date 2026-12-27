"""The frame packet's ``payload_schema`` namespace and the fixed-layout native schemas (native core N2.3).

Transport rule 3 to 5 (``Docs/Future_Work/Native_Core_P3_Decisions.md``, "The transport rule", numbering decided by
the lead on 12 Nov 2026):

- ``payload_schema`` 1 is the tagged Python codec (``frame_codec.CODEC_SCHEMA``); values 0 and 2 to 0xFF are
  reserved and never valid.
- A native schema is ``(version << 16) | 0x100 | mode_code``: the mode code (``packet_abi.MODE_CODES``, append-only)
  in the low byte, bit 8 set, bits 9 to 15 and 24 to 31 zero, the version (1 to 255) in bits 16 to 23. Its low 16
  bits are therefore at least 0x101, so the codec's own u16 prefix (1) can never match a native payload's first u32.
- A native schema is a fixed-layout record: explicit offsets, little-endian, every array and four-component value
  16-byte aligned, the record's size a multiple of 16, the record's first two u32 words its own schema id and size.
  A reader validates it by size and offsets; it never decodes a tagged stream.
- A reader admits a slot at its head, before any payload copy (``admit_slot_head``): an unknown schema, an unknown
  mode code, a version newer than (or other than) the reader knows, or a size that disagrees with the layout is
  refused (``PayloadRefused``), counted, not acknowledged, and the stream is reported failed. It never guesses, skips
  silently or falls back to the other decoder.

The per-mode schemas live in their own modules, each imported when its mode is first asked for, in two registries (audit
N29 M5.1):

- ``_SCHEMA_MODULES``: the schemas the module compiles (``compiled_schemas``): a hand-written C++ consumer reads them
  (Spectrum). ``tools/native_frame_abi_header.py`` writes them into the C++ header and
  ``rendering.native.packet_reader.schema_table_differences`` compares them with a built module's.
- ``_RUNTIME_SCHEMA_MODULES``: the schemas a generic mode's stream carries (``runtime_schemas``): the Python transport
  knows them (``schema_for_mode``: the route's encoder; ``admit_slot_head``: the reference reader) and the core receives each at bind
  (``rendering.native.mode.schema_table_entry``), so adding or changing one never needs a module build and never makes a
  built module's table differ.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass, field as dataclass_field
from importlib import import_module
from typing import Any, Callable, Literal

from core.visualizer_engine.frame_codec import CODEC_SCHEMA
from core.visualizer_engine.packet_abi import MODE_CODES, PacketAbiError

NATIVE_BASE = 0x100
NATIVE_ALIGNMENT = 16
#: The schemas the module compiles: mode id -> the module that defines them (``SCHEMAS``: ``NativeSchema`` objects).
_SCHEMA_MODULES = {
    "spectrum": "core.visualizer_engine.spectrum_native_schema",
}
#: The runtime schemas (generic modes, handed to the core at bind): mode id -> its module, as above. A mode is in one
#: registry only.
_RUNTIME_SCHEMA_MODULES: dict[str, str] = {
    "devcurve": "core.visualizer_engine.devcurve_native_schema",
    "bubble": "core.visualizer_engine.bubble_native_schema",
    "oscilloscope": "core.visualizer_engine.oscilloscope_native_schema",
    "waveform_ribbon": "core.visualizer_engine.waveform_native_schema",
    "extruded_bubble": "core.visualizer_engine.extruded_bubble_native_schema",
    "extruded_spectrum": "core.visualizer_engine.extruded_spectrum_native_schema",
    "shockwave_grid": "core.visualizer_engine.shockwave_grid_native_schema",
    "sphere": "core.visualizer_engine.sphere_native_schema",
    "concrete_rain": "core.visualizer_engine.concrete_rain_native_schema",
}

PayloadKind = Literal["codec", "native"]


class PayloadRefused(PacketAbiError):
    """A slot whose payload this reader does not admit (refused at the slot head, before any payload copy).

    ``cause``: ``schema`` (unknown or not this reader's kind), ``mode`` (an unknown mode code, or one disagreeing with
    the schema's), ``version`` (newer than, or other than, the versions this build knows), ``size`` (disagreeing with
    the layout) or ``record`` (an admitted record whose own field is out of its range: the reference decoder's)."""

    def __init__(self, cause: str, message: str) -> None:
        super().__init__(message)
        self.cause = cause


class NativeSchemaError(ValueError):
    """A frame the native encoder cannot carry (wrong mode, a value outside its field's shape)."""


def native_schema_id(mode_code: int, version: int) -> int:
    mode_code, version = int(mode_code), int(version)
    if not 1 <= mode_code <= 0xFF or not 1 <= version <= 0xFF:
        raise ValueError(f"no native schema id for mode code {mode_code}, version {version}")
    return (version << 16) | NATIVE_BASE | mode_code


def parse_native_schema_id(schema: int) -> tuple[int, int] | None:
    """(mode code, version) of a well-formed native id, else None (the codec's 1, a reserved value, stray bits)."""
    schema = int(schema)
    if schema & ~0x00FF01FF or not schema & NATIVE_BASE:
        return None
    mode_code, version = schema & 0xFF, (schema >> 16) & 0xFF
    if not mode_code or not version:
        return None
    return mode_code, version


# --------------------------------------------------------------------------------------------- record layouts

#: kind -> (struct format of one element, element bytes, alignment)
#: ``f32`` (D15 choice B): an array of 32-bit floats a stream takes verbatim (the std430 bytes the Python renderer packs);
#: it fills no block member, only a stream (``rendering.native.mode.ModeStream``), and its used length is a ``u32``
#: field beside it with an ``at_most`` rule.
_KINDS = {
    "u32": ("I", 4, 4),
    "f64": ("d", 8, 8),
    "f64x4": ("4d", 32, NATIVE_ALIGNMENT),
    "f32": ("f", 4, 4),
}
#: The most fields a record names, the two header words not counted. The C++ reader names these four too
#: (``mode_schema.h``; ``runtime_info()``'s ``limits``).
MAX_FIELDS = 1024
#: The most elements a field holds: 4096, or 262,144 for an ``f32`` stream (1 MiB, Waveform's packet and cohorts with
#: room).
MAX_FIELD_COUNT = 4096
MAX_STREAM_FIELD_COUNT = 262144
#: The largest record.
MAX_RECORD_BYTES = 1 << 21


@dataclass(frozen=True, slots=True)
class NativeField:
    name: str
    kind: str          # "u32", "f64", "f64x4" or "f32"
    count: int         # 1, or the array length
    offset: int

    @property
    def size(self) -> int:
        return _KINDS[self.kind][1] * self.count

    @property
    def is_array(self) -> bool:
        return self.count > 1


@dataclass(frozen=True, slots=True)
class NativeLayout:
    fields: tuple[NativeField, ...]
    size: int
    #: The one ``struct`` format that writes the record: each field at its offset, an ``f32`` stream as its bytes.
    format: str = dataclass_field(init=False, compare=False, repr=False)

    def __post_init__(self) -> None:
        text, at = ["<"], 0
        for f in self.fields:
            numbers = 4 * f.count if f.kind == "f64x4" else f.count
            text.append(f"{f.offset - at}x" + (f"{f.size}s" if f.kind == "f32" else f"{numbers}{_KINDS[f.kind][0][-1]}"))
            at = f.offset + f.size
        object.__setattr__(self, "format", "".join(text) + f"{self.size - at}x")

    @classmethod
    def build(cls, fields: tuple[tuple[str, str, int], ...]) -> "NativeLayout":
        """Lay out ``(name, kind, count)`` entries: the header words (``payload_schema``, ``record_bytes``) first,
        then every 16-byte aligned entry (arrays and four-component values), then f64 scalars, then u32 scalars, each
        group in the given order; each entry at its alignment, the record padded to 16 bytes."""
        names = [name for name, _kind, _count in fields]
        if len(set(names)) != len(names) or {"payload_schema", "record_bytes"} & set(names):
            raise ValueError("native layout field names must be unique and not the header's")
        if len(names) > MAX_FIELDS:
            raise ValueError(f"a native layout names at most {MAX_FIELDS} fields, not {len(names)}")
        for name, kind, count in fields:
            limit = MAX_STREAM_FIELD_COUNT if kind == "f32" else MAX_FIELD_COUNT
            if kind not in _KINDS or not 1 <= int(count) <= limit:
                raise ValueError(f"native layout field {name!r}: kind {kind!r} with {count} element(s) is not admitted")

        def alignment(entry) -> int:
            _name, kind, count = entry
            return NATIVE_ALIGNMENT if count > 1 else _KINDS[kind][2]
        ordered = ([("payload_schema", "u32", 1), ("record_bytes", "u32", 1)]
                   + [e for e in fields if alignment(e) == NATIVE_ALIGNMENT]
                   + [e for e in fields if alignment(e) == 8]
                   + [e for e in fields if alignment(e) == 4])
        placed, offset = [], 0
        for entry in ordered:
            name, kind, count = entry
            align = alignment(entry) if name not in ("payload_schema", "record_bytes") else 4
            offset = -(-offset // align) * align
            placed.append(NativeField(name, kind, int(count), offset))
            offset += _KINDS[kind][1] * int(count)
        size = -(-offset // NATIVE_ALIGNMENT) * NATIVE_ALIGNMENT
        return cls(tuple(placed), size)

    def field(self, name: str) -> NativeField:
        for entry in self.fields:
            if entry.name == name:
                return entry
        raise KeyError(name)

    def fingerprint(self) -> str:
        """A digest of the layout table (names, kinds, counts, offsets, size): a change without a version bump shows."""
        text = ";".join(f"{f.name}:{f.kind}:{f.count}:{f.offset}" for f in self.fields) + f";size={self.size}"
        return hashlib.sha256(text.encode("ascii")).hexdigest()[:16]

    def table(self) -> str:
        """The layout as a Markdown table (offset, size, type, name)."""
        rows = ["| offset | bytes | type | field |", "|---:|---:|---|---|"]
        for f in self.fields:
            kind = f.kind if f.count == 1 else f"{f.kind}[{f.count}]"
            rows.append(f"| {f.offset} | {f.size} | {kind} | {f.name} |")
        rows.append(f"| {self.size} | | | (record size) |")
        return "\n".join(rows)

    def pack(self, schema: int, values: dict[str, Any]) -> bytes:
        """The record of ``values``, written in one go: a frame of every mode is packed with every picture."""
        numbers: list = [int(schema), self.size]
        for f in self.fields[2:]:
            value = values[f.name]
            if f.kind == "f64x4":
                # One vec4, or an array of them (Bubble's positions: N5.1) given flat or as four-number rows.
                flat = (tuple(float(v) for row in value for v in row)
                        if f.count > 1 and value and not isinstance(value[0], (int, float)) else tuple(value))
                if len(flat) != 4 * f.count:
                    raise NativeSchemaError(f"{f.name}: {len(flat)} numbers for {f.count} four-number element(s)")
                numbers.extend(flat)
            elif f.kind == "f32":
                # A stream's bytes as the renderer packed them (D15 choice B): copied verbatim, the rest zero.
                data = (value if isinstance(value, bytes) else bytes(value)
                        if isinstance(value, (bytearray, memoryview))
                        else struct.pack(f"<{f.count}f", *(value if f.count > 1 else (value,))))
                if len(data) > f.size or len(data) % 4:
                    raise NativeSchemaError(f"{f.name}: {len(data)} bytes do not fit its {f.count} f32 elements")
                numbers.append(data)
            elif f.count > 1:
                if len(value) != f.count:            # one writing for the whole record: a miscount would shift the rest
                    raise struct.error(f"{f.name}: {len(value)} numbers for its {f.count}")
                numbers.extend(value)
            else:
                numbers.append(value)
        return struct.pack(self.format, *numbers)

    def unpack(self, payload, *, names: tuple[str, ...] | None = None) -> dict[str, Any]:
        """Fields by name (all, including headers, by default); the caller validated the size.

        An admitted-record observer may select fields without allocating its unused arrays. Unknown names refuse.
        """
        view = memoryview(payload)
        values: dict[str, Any] = {}
        selected = self.fields if names is None else tuple(self.field(name) for name in names)
        for f in selected:
            element = _KINDS[f.kind][0]
            if f.kind == "f64x4" and f.count == 1:
                values[f.name] = struct.unpack_from("<4d", view, f.offset)
            elif f.kind == "f64x4":
                flat = struct.unpack_from(f"<{4 * f.count}d", view, f.offset)
                values[f.name] = tuple(flat[i:i + 4] for i in range(0, len(flat), 4))
            elif f.count > 1:
                values[f.name] = struct.unpack_from(f"<{f.count}{element}", view, f.offset)
            else:
                values[f.name] = struct.unpack_from(f"<{element}", view, f.offset)[0]
        return values


#: A record field's own range rule (``NativeSchema.checks``): ``at_most`` (value <= limit), ``boolean`` (0 or 1),
#: ``enum`` (below limit, the table's length, or ``ENUM_OUTSIDE``).
FIELD_CHECK_KINDS = ("at_most", "boolean", "enum")
#: An enum value outside its table (the renderer's own fallback applies to it).
ENUM_OUTSIDE = 0xFFFFFFFF


@dataclass(frozen=True, slots=True)
class NativeSchema:
    """One mode's fixed-layout record at one version: the worker's encoder and the pure-Python reference decoder.

    ``fields``: the decoded record's field names in their order (header words excluded); ``checks``: the record's own
    range rules ``(field, kind, limit)`` in the order the decoder applies them (``FIELD_CHECK_KINDS``). The C++ reader
    reads both from the header ``tools/native_frame_abi_header.py`` generates, so the two decoders share one table."""
    mode_id: str
    version: int
    layout: NativeLayout
    encode: Callable[[Any], bytes]          # a VisualizerLogicalFrame of ``mode_id`` -> the record
    decode: Callable[[bytes], dict]         # the record -> its fields by name (validated by size and offsets)
    fields: tuple[str, ...] = ()
    checks: tuple[tuple[str, str, int], ...] = ()

    @property
    def mode_code(self) -> int:
        return MODE_CODES[self.mode_id]

    @property
    def schema_id(self) -> int:
        return native_schema_id(self.mode_code, self.version)

    def encode_drawn(self, snapshot: Any) -> bytes:
        """The record of a drawn snapshot (``logical`` and ``presentation``): its logical frame's, unless the mode's
        record is seen through the card (Extruded Bubble's camera pose)."""
        return self.encode(snapshot.logical)


#: mode id -> its schemas by id, filled when the mode is first asked for. Two threads that ask at once import the module
#: once (Python's import lock) and store the same objects.
_loaded: dict[str, dict[int, NativeSchema]] = {}


def _mode_schemas(mode_id: str | None) -> dict[int, NativeSchema]:
    """``mode_id``'s native schemas by id, its module alone loaded; empty for a mode without one."""
    known = _loaded.get(mode_id)
    if known is not None:
        return known
    both = set(_SCHEMA_MODULES) & set(_RUNTIME_SCHEMA_MODULES)
    if both:
        raise RuntimeError(f"modes {sorted(both)} are in both schema registries")
    module = _SCHEMA_MODULES.get(mode_id) or _RUNTIME_SCHEMA_MODULES.get(mode_id)
    if module is None:
        return {}
    table = {}
    for schema in import_module(module).SCHEMAS:
        if schema.mode_id != mode_id:
            raise RuntimeError(f"{module} defines a schema for {schema.mode_id}, not {mode_id}")
        table[schema.schema_id] = schema
    _loaded[mode_id] = table
    return table


def _table(modules: dict[str, str]) -> dict[int, NativeSchema]:
    return {schema_id: schema for mode_id in modules for schema_id, schema in _mode_schemas(mode_id).items()}


def native_schemas() -> dict[int, NativeSchema]:
    """Every native schema this build knows (compiled and runtime), by schema id. It loads every mode's module: for
    tools and tests; a running Visualizer asks for its own mode's (``schema_for_mode``)."""
    return {**compiled_schemas(), **runtime_schemas()}


def compiled_schemas() -> dict[int, NativeSchema]:
    """The schemas the module compiles (a hand-written consumer's): the C++ header's table, and what a built module's
    table is compared with as the core loads."""
    return _table(_SCHEMA_MODULES)


def runtime_schemas() -> dict[int, NativeSchema]:
    """The runtime schemas (generic modes): handed to the core at bind, never compiled. Loads each one's module."""
    return _table(_RUNTIME_SCHEMA_MODULES)


def schema_for_mode(mode_id: str | None) -> NativeSchema:
    """The newest native schema of ``mode_id``; a mode without one fails explicitly. The first question about a mode
    imports its module, so a coming mode is asked for ahead, off the interface's thread (``native_route.prepare_mode``)."""
    candidates = _mode_schemas(mode_id)
    if not candidates:
        raise NativeSchemaError(f"mode {mode_id!r} has no native schema")
    return max(candidates.values(), key=lambda schema: schema.version)


def validate_record_head(payload, schema: NativeSchema) -> None:
    """The record's own header words agree with ``schema`` and its layout (size first: nothing read past the end)."""
    if len(payload) != schema.layout.size:
        raise PayloadRefused("size", f"a {len(payload)}-byte payload is not the {schema.layout.size}-byte "
                                     f"record of schema {schema.schema_id:#x}")
    head, size = struct.unpack_from("<II", payload, 0)
    if head != schema.schema_id or size != schema.layout.size:
        raise PayloadRefused("schema", f"the record names schema {head:#x} ({size} bytes), not "
                                       f"{schema.schema_id:#x} ({schema.layout.size} bytes)")


# ------------------------------------------------------------------------------------------- head admission

_MODES_BY_CODE = {code: mode_id for mode_id, code in MODE_CODES.items()}


def admit_slot_head(payload_schema: int, mode_code: int, payload_bytes: int, *, accept: PayloadKind) -> None:
    """Admit a slot by its head alone (no payload read), or raise ``PayloadRefused``.

    ``accept``: what this reader consumes. ``codec``: the tagged Python codec only (a native payload on a stream the
    Python codec consumes is refused: D2's one consumer per stream). ``native``: the native schemas this build knows."""
    schema, mode_code, payload_bytes = int(payload_schema), int(mode_code), int(payload_bytes)
    if mode_code and mode_code not in _MODES_BY_CODE:
        raise PayloadRefused("mode", f"unknown mode code {mode_code} in the slot head")
    if schema == CODEC_SCHEMA:
        if accept != "codec":
            raise PayloadRefused("schema", "a tagged-codec payload on a native stream")
        return
    parsed = parse_native_schema_id(schema)
    if parsed is None:
        raise PayloadRefused("schema", f"unknown payload schema {schema:#x}")
    if accept != "native":
        raise PayloadRefused("schema", f"a native payload (schema {schema:#x}) on a stream the Python codec consumes")
    schema_mode, version = parsed
    if schema_mode not in _MODES_BY_CODE:
        raise PayloadRefused("mode", f"schema {schema:#x} names unknown mode code {schema_mode}")
    if schema_mode != mode_code:
        raise PayloadRefused("mode", f"schema {schema:#x} is for mode code {schema_mode}, the slot's is {mode_code}")
    known = _mode_schemas(_MODES_BY_CODE[schema_mode])
    found = known.get(schema)
    if found is None:
        versions = [s.version for s in known.values()]
        if not versions:
            raise PayloadRefused("schema", f"mode code {schema_mode} has no native schema in this build")
        newest = max(versions)
        relation = "newer than" if version > newest else "not one of"
        raise PayloadRefused("version", f"schema {schema:#x}: version {version} is {relation} this build's "
                                        f"{sorted(versions)}")
    if payload_bytes != found.layout.size:
        raise PayloadRefused("size", f"schema {schema:#x}: a {payload_bytes}-byte payload disagrees with its "
                                     f"{found.layout.size}-byte layout")


def decode_native_payload(payload_schema: int, payload: bytes) -> dict:
    """The reference reader's decode of an admitted slot's payload (the record's own head validated again)."""
    schema_id = int(payload_schema)
    mode_code, _version = parse_native_schema_id(schema_id) or (0, 0)
    return _mode_schemas(_MODES_BY_CODE.get(mode_code))[schema_id].decode(payload)


__all__ = [
    "ENUM_OUTSIDE",
    "FIELD_CHECK_KINDS",
    "NATIVE_ALIGNMENT",
    "NATIVE_BASE",
    "NativeField",
    "NativeLayout",
    "NativeSchema",
    "NativeSchemaError",
    "PayloadRefused",
    "admit_slot_head",
    "compiled_schemas",
    "decode_native_payload",
    "runtime_schemas",
    "native_schema_id",
    "native_schemas",
    "parse_native_schema_id",
    "schema_for_mode",
    "validate_record_head",
]
