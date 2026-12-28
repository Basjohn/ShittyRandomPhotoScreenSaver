"""The ribbon's packet: its layout and its limits; no GL or runtime state."""
from dataclasses import dataclass

from core.ribbon_geometry import MAX_PATH_SAMPLES

MAX_RIBBONS = 8
KNOT_ROWS = 5  # p, q, tangent, side, tint (vec4 each)
KNOT_BYTES = KNOT_ROWS*16
METADATA_BYTES = 64
RIBBON_BYTES = METADATA_BYTES + MAX_PATH_SAMPLES*KNOT_BYTES
MAX_PACKET_BYTES = MAX_RIBBONS*RIBBON_BYTES
# Seconds of retained history in one packet's local coordinates (float32 ulp at 128 s is 1.5e-5, under the rings'
# 1e-4 minimum step). 128 since 18 Dec: the Waveform's idle history lays its knots on a half-rate clock, so its 256
# knots span up to 85 s (core.waveform_ribbon_dynamics.IDLE_STREAM); 64 held only the 42.5 s of a waking stream.
MAX_LOCAL_SPAN = 128.


@dataclass(frozen=True, slots=True)
class RibbonPacket:
    payload: bytes
    instances: int
    vertices: int
    world_origin: tuple[float, float, float] = (0., 0., 0.)
    # Absolute coordinate of local q = 0, so age fades can compare knots with an absolute "now". Its
    # paths share one lattice, as a RibbonRing's always do.
    coordinate_origin: float = 0.
