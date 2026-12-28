"""The block and storage layouts Python packs: std140 and std430 offsets, strides and bytes."""
from __future__ import annotations

import numpy as np
import pytest

from rendering.gl_programs.scene3d import Scene3DBlockLayout, Scene3DStorageLayout

_MIXED = Scene3DBlockLayout.of("MixedBlock", (
    ("a", "vec2"), ("b", "float"), ("c", "vec3"), ("d", "int"), ("e", "vec2"), ("f", "mat4"), ("g", "vec4"), ("h", "uint"),
))


def test_std140_offsets_follow_the_rules():
    assert _MIXED.offsets == (0, 8, 16, 28, 32, 48, 112, 128)
    assert _MIXED.size == 144
    assert "layout(std140) uniform MixedBlock" in _MIXED.glsl()


_ARRAYS = Scene3DBlockLayout.of("ArrayBlock", (
    ("weights", "float[8]"), ("lanes", "int[4]"), ("centres", "vec3[2]"),
))


def test_fixed_arrays_have_std140_stride_and_reject_incomplete_records():
    import struct
    assert _ARRAYS.offsets == (0, 128, 192)
    assert _ARRAYS.size == 224
    values = {"weights": tuple(range(8)), "lanes": (1, 2, 3, 4), "centres": ((5, 6, 7), (8, 9, 10))}
    packed = _ARRAYS.pack(values)
    assert [struct.unpack_from("<f", packed, index * 16)[0] for index in range(8)] == list(range(8))
    assert struct.unpack_from("<3f", packed, 208) == (8, 9, 10)
    assert _ARRAYS.pack_fields({"weights": tuple(range(8))}) == ((0, packed[:128]),)
    with pytest.raises(ValueError, match="exactly 8"):
        _ARRAYS.pack({**values, "weights": (1,)})


def test_packing_a_frames_block_imports_nothing():
    """Every Scene3D frame packs its blocks: a function-level ``import struct`` there cost each pack a trip through
    PySide's import hook (Sphere -105 Python calls per frame, 11 Nov)."""
    import builtins

    values = {"weights": tuple(range(8)), "lanes": (1, 2, 3, 4), "centres": ((5, 6, 7), (8, 9, 10))}
    mixed = {field: (tuple(range(16)) if glsl == "mat4" else tuple(range(int(glsl[-1]))) if glsl[-1].isdigit()
                     else 1) for field, glsl in _MIXED.fields}
    imports, original = [], builtins.__import__

    def counted(name, *args, **kwargs):
        imports.append(name)
        return original(name, *args, **kwargs)
    builtins.__import__ = counted
    try:
        _ARRAYS.pack(values)
        _ARRAYS.pack_fields({"lanes": (1, 2, 3, 4)})
        _MIXED.pack(mixed)
    finally:
        builtins.__import__ = original
    assert imports == []


_WIDTHS = {"float": 1, "int": 1, "uint": 1, "vec2": 2, "ivec2": 2, "vec3": 3, "vec4": 4, "mat4": 16}
_LAYOUTS = (
    # Three floats: std430 strides 12 where std140 would pad the record to 16.
    Scene3DStorageLayout.of("Scalars", "Scalar", (("a", "float"), ("b", "float"), ("c", "float"))),
    Scene3DStorageLayout.of("Packed", "PackedRecord", (("position", "vec3"), ("size", "float"))),
    Scene3DStorageLayout.of("Mixed", "MixedRecord", (
        ("a", "float"), ("b", "vec2"), ("c", "int"), ("d", "vec4"), ("e", "uint"), ("f", "mat4"), ("g", "ivec2"),
    )),
)


def test_std430_offsets_and_strides_follow_the_rules():
    scalars, packed, mixed = _LAYOUTS
    assert (scalars.offsets, scalars.stride) == ((0, 4, 8), 12)
    assert (packed.offsets, packed.stride) == ((0, 12), 16)
    assert (mixed.offsets, mixed.stride) == ((0, 8, 16, 32, 48, 64, 128), 144)
    assert "layout(std430, binding = 3) readonly buffer Packed" in packed.glsl(3)
    assert packed.dtype().itemsize == packed.stride


def _values(layout: Scene3DStorageLayout, record: int) -> dict[str, object]:
    values = {}
    for position, (field, glsl_type) in enumerate(layout.fields, start=1):
        numbers = [record * 100 + position * 10 + item for item in range(_WIDTHS[glsl_type])]
        values[field] = numbers[0] if len(numbers) == 1 else tuple(numbers)
    return values


def test_numpy_records_pack_to_the_same_bytes():
    for layout in _LAYOUTS:
        records = [_values(layout, index) for index in range(5)]
        array = np.zeros(len(records), dtype=layout.dtype())
        for index, record in enumerate(records):
            for field, value in record.items():
                array[index][field] = value
        assert array.tobytes() == layout.pack(records)
