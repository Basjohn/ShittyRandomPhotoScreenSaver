"""Retained Y-up static scene geometry, independent of Qt, camera, lights and materials.

The first construction is an open floor/back-wall corner: +X across the width,
+Y up, +Z into the room. One world unit is one caller-defined scene unit (the
proof uses metres). Its concave quarter-circle bevel is tangent to both planes.
Triangles face the room, CCW when viewed from their normal. Receiver coordinates
are world-unit X and distance along the unfolded floor/bevel/wall profile; the
shared seam vertices have identical attributes. Tangent XYZ follows +X, W=+1
so cross(normal, tangent) follows increasing receiver V. Material slots are data,
not baked roughness, lighting, transforms or camera state.

No cache or upload owner lives here: retain the returned immutable bytes, key them
by CornerShape.key, and resend only after shape/detail change or resource loss.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct

VERTEX_FLOATS = 13  # position3, normal3, tangent4, receiver2, material_slot1
VERTEX_STRIDE = VERTEX_FLOATS * 4
MAX_BEVEL_SEGMENTS = 256


@dataclass(frozen=True, slots=True)
class CornerShape:
    width: float = 8.0
    depth: float = 6.0
    height: float = 3.0
    bevel: float = 0.4
    bevel_segments: int = 12

    def __post_init__(self):
        for name in ("width", "depth", "height", "bevel"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("Corner dimensions must be finite numbers")
            object.__setattr__(self, name, float(value))
        if not all(0 < value <= 1e4 for value in (self.width, self.depth, self.height)):
            raise ValueError("Corner dimensions must be positive and bounded")
        if not 0 < self.bevel < min(self.depth, self.height):
            raise ValueError("Bevel must fit inside both planes")
        if (isinstance(self.bevel_segments, bool) or not isinstance(self.bevel_segments, int)
                or not 1 <= self.bevel_segments <= MAX_BEVEL_SEGMENTS):
            raise ValueError("Bevel detail must be an integer in the bounded segment range")

    @property
    def key(self) -> tuple:
        """Every shape/detail input; renderer/material state intentionally has no place here."""
        return ("floor_wall_corner_v1", self.width, self.depth, self.height, self.bevel, self.bevel_segments)


@dataclass(frozen=True, slots=True)
class StaticMesh:
    key: tuple
    vertices: bytes

    @property
    def vertex_count(self) -> int:
        return len(self.vertices) // VERTEX_STRIDE


def floor_wall_corner(shape: CornerShape) -> StaticMesh:
    """Build a triangle list once. The open ends allow adjacent slices without caps.

    Floor spans Z=[-depth, 0], wall is at Z=-depth. The bevel replaces only
    their intersection, leaving the outside footprint and wall height unchanged.
    Slot 0 is the floor and slot 1 is the wall; the scalar interpolates across
    the bevel, permitting a material transition without a geometric discontinuity.
    """
    r, d = shape.bevel, shape.depth
    # Profile entries: Y, Z, normal Y/Z, unfolded V, material slot.
    floor_length = d - r
    profile = [(0.0, 0.0, 1.0, 0.0, 0.0, 0.0),
               (0.0, -d + r, 1.0, 0.0, floor_length, 0.0)]
    for i in range(1, shape.bevel_segments + 1):
        angle = i * math.pi / (2 * shape.bevel_segments)
        # Exact endpoints matter for seams, not epsilon-length plane/bevel cracks.
        ny, nz = (0.0, 1.0) if i == shape.bevel_segments else (math.cos(angle), math.sin(angle))
        profile.append((r * (1 - ny), -d + r * (1 - nz), ny, nz,
                        floor_length + r * angle, i / shape.bevel_segments))
    profile.append((shape.height, -d, 0.0, 1.0,
                    floor_length + r * math.pi / 2 + shape.height - r, 1.0))
    # Admission follows the emitted precision, rather than imposing an art-scale
    # minimum. Extreme ratios can collapse distinct double-precision seam rows
    # or receiver coordinates when packed into the native f32 vertex layout.
    packed_profile = [struct.unpack("<6f", struct.pack("<6f", *row)) for row in profile]
    packed_half_width = struct.unpack("<f", struct.pack("<f", shape.width / 2))[0]
    if not packed_half_width or any((a[:2] == b[:2] or not b[4] > a[4])
                                    for a, b in zip(packed_profile, packed_profile[1:])):
        raise ValueError("Corner shape/detail collapses geometry or receiver coordinates at float32 precision")

    def vertex(x, row):
        y, z, ny, nz, receiver_v, material = row
        return (x, y, z, 0.0, ny, nz, 1.0, 0.0, 0.0, 1.0,
                x + shape.width / 2, receiver_v, material)

    result = bytearray()
    left, right = -shape.width / 2, shape.width / 2
    for a, b in zip(profile, profile[1:]):
        # +X crossed with the increasing profile direction points into the room.
        for x, row in ((left, a), (right, a), (right, b),
                       (left, a), (right, b), (left, b)):
            result.extend(struct.pack("<13f", *vertex(x, row)))
    return StaticMesh(shape.key, bytes(result))
