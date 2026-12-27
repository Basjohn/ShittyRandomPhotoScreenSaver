"""What the native schemas share about a member's numbers: how a GLSL member becomes a record field, and its value as that
field's numbers. It loads no mode's schema (``native_schema`` loads the asked mode's alone)."""
from __future__ import annotations

from array import array
from typing import Any

import numpy as np

from core.visualizer_engine.native_schema import NativeSchemaError

#: The most an int member's u32 field holds (the core fills an int only under a range rule within int32).
INT_LIMIT = 2147483647


def field_kind(glsl_type: str, numbers: int) -> tuple[str, int]:
    """A block member's record field (kind, count) by its GLSL type and how many numbers it holds: a vec4 an f64x4, an int
    (or an array of them) u32, every other float member its numbers as f64 (``program_blocks.h``: f64 numbers fill the
    components)."""
    if glsl_type == "vec4":
        return "f64x4", 1
    if glsl_type.split("[")[0] in ("int", "uint", "bool"):
        return "u32", numbers
    return "f64", numbers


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


def record_numbers(name: str, kind: str, count: int, value: Any) -> object:
    """``value`` as the record field ``name`` holds it (``count`` elements of ``kind``), or ``NativeSchemaError``."""
    expected = 4 * count if kind == "f64x4" else count
    numbers = flat_numbers(value)
    if len(numbers) != expected or not all(np.isfinite(numbers)):
        raise NativeSchemaError(f"{name} is not {expected} finite numbers")
    if kind == "u32":
        if not all(0 <= v <= INT_LIMIT and v == int(v) for v in numbers):
            raise NativeSchemaError(f"{name} is not {expected} whole numbers from 0 to {INT_LIMIT}")
        numbers = tuple(int(v) for v in numbers)
    return numbers if expected > 1 else numbers[0]
