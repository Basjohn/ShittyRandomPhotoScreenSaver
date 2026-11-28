"""Pure mesh, bounded-grid math and shaders for Directional Pixel Accretion."""

from __future__ import annotations

import functools
import math
from collections.abc import Mapping

from rendering.gl_programs.portable import cached_call, portable_program, program_names
from rendering.gl_programs.scene3d import SCENE3D_GLSL, scene3d_motion_sources


PIXEL_ACCRETION_MAX_INSTANCES = 60_000
PIXEL_ACCRETION_FLIGHT_PROGRESS = .28
PIXEL_ACCRETION_QUAD_VERTICES = (
    -.5, -.5, 0., 0., .5, -.5, 1., 0., .5, .5, 1., 1.,
    -.5, -.5, 0., 0., .5, .5, 1., 1., -.5, .5, 0., 1.,
)


def pixel_accretion_parameters(parameters: Mapping[str, object]) -> tuple[int, int, float]:
    seed, tile_size, travel = parameters.get("seed"), parameters.get("tile_size"), parameters.get("travel")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 1 <= seed <= 65535:
        raise ValueError("Directional Pixel Accretion seed must be an integer between 1 and 65535")
    if isinstance(tile_size, bool) or not isinstance(tile_size, int) or not 4 <= tile_size <= 32:
        raise ValueError("Directional Pixel Accretion tile_size must be an integer between 4 and 32")
    if isinstance(travel, bool) or not isinstance(travel, (int, float)) or not math.isfinite(float(travel)) or not .1 <= float(travel) <= 1.0:
        raise ValueError("Directional Pixel Accretion travel must be finite and between 0.1 and 1.0")
    return seed, tile_size, float(travel)


def pixel_accretion_grid(width: int, height: int, tile_size: int, *, maximum: int = PIXEL_ACCRETION_MAX_INSTANCES) -> tuple[int, int, int]:
    """Return an adaptive physical-pixel grid that cannot exceed ``maximum``."""

    if width <= 0 or height <= 0:
        raise ValueError("Directional Pixel Accretion requires a positive viewport")
    if maximum < 1:
        raise ValueError("Directional Pixel Accretion maximum must be positive")
    size = int(tile_size)
    while math.ceil(width / size) * math.ceil(height / size) > maximum:
        size += 1
    columns, rows = math.ceil(width / size), math.ceil(height / size)
    return columns, rows, size


def pixel_accretion_tile_state(progress: float, start: float) -> tuple[float, float]:
    """Return local arrival and geometry scale; inactive tiles cover nothing."""

    raw = max(0.0, min(1.0, (float(progress) - float(start)) / PIXEL_ACCRETION_FLIGHT_PROGRESS))
    local = raw * raw * (3.0 - 2.0 * raw)
    appearance = max(0.0, min(1.0, raw / .08))
    return local, appearance * appearance * (3.0 - 2.0 * appearance)


_VERTEX_SOURCE = """#version 460 core
layout(location = 0) in vec2 aPosition;
layout(location = 1) in vec2 aUv;
uniform mat4 uMatrix;
uniform vec2 uItemSize;
uniform vec2 uGrid;
uniform vec2 uDirection;
uniform float uProgress;
uniform float uTravel;
uniform float uSeed;
out vec2 vUv;
""" + SCENE3D_GLSL + """
// Per-tile randoms from the exact integer hash (identical on every GPU).
float tileRandom(vec2 cell, uint salt) {
    return sceneRandom(uint(cell.x) + uint(cell.y) * 65536u, salt, uint(uSeed + 0.5));
}
void main() {
    float id = float(gl_InstanceID);
    vec2 cell = vec2(mod(id, uGrid.x), floor(id / uGrid.x));
    vec2 centre = (cell + vec2(.5)) / uGrid;
    vec2 direction = normalize(uDirection);
    float rank = .5 + dot(centre - vec2(.5), direction) / (abs(direction.x) + abs(direction.y));
    float start = clamp(.025 + rank * .64 + (tileRandom(cell, 1u) - .5) * .075, 0., .70);
    // Each tile has a bounded flight. This leaves landed destination tiles
    // behind while the coherent front advances, instead of one shared finale.
    float raw = clamp((uProgress - start) / .28, 0., 1.);
    if (raw <= 0.) {
        gl_Position = vec4(2., 2., 2., 1.);
        vUv = (cell + aUv) / uGrid;
        return;
    }
    float local = raw * raw * (3. - 2. * raw);
    float appearance = smoothstep(0., .08, raw);
    float landing = 1. + (1. - local) * (.08 + tileRandom(cell, 5u) * .08);
    vec2 size = landing * appearance / uGrid;
    // A tile comes from the opposite side and travels *toward* uDirection.
    vec2 translation = -direction * uTravel * (1. - local);
    vec2 point = centre + aPosition * size + translation;
    float height = (1. - local) * (.008 + tileRandom(cell, 9u) * .014);
    float aspect = uItemSize.x / uItemSize.y;
    vec3 world = vec3((point.x - .5) * aspect, .5 - point.y, height);
    // The shared camera at Accretion's authored resting distance, keeping its
    // authored linear depth.
    gl_Position = sceneProjectAt(uMatrix, uItemSize, world, 3.0);
    gl_Position.z = clamp(-world.z / 5.0, -.9, .9) * gl_Position.w;
    vUv = (cell + aUv) / uGrid;
}
"""

_FRAGMENT_SOURCE = """#version 460 core
in vec2 vUv;
out vec4 FragColor;
uniform sampler2D uOldTex;
uniform sampler2D uNewTex;
void main() { FragColor = texture(uNewTex, vUv); }
"""

# N1.6: each program's values in one std140 pass block (``portable_program``; the motion-writing tiles and their
# ghosts share one), the photographs at their units. Fix 7 (N5.2h): each program converts on first use (cached), so the
# module's import builds no text and the warm-up builds one program per unit.
_SAMPLERS = {"uOldTex": 0, "uNewTex": 1}


@functools.cache
def pixel_accretion_program():
    return portable_program(_VERTEX_SOURCE, (_FRAGMENT_SOURCE,), block="PixelAccretion", samplers=_SAMPLERS)


#: The motion-writing texts and their ghost (``scene3d_motion_sources``): composed one warm-up unit ahead of
#: their conversion, so neither passes a unit's bound.
pixel_accretion_motion_sources = cached_call(scene3d_motion_sources, _VERTEX_SOURCE, _FRAGMENT_SOURCE)


@functools.cache
def pixel_accretion_motion_program():
    return portable_program(*pixel_accretion_motion_sources(), block="PixelAccretionMotion", samplers=_SAMPLERS)


__getattr__ = program_names(__name__, {
    pixel_accretion_program: ("PIXEL_ACCRETION_VERTEX_SOURCE", ("PIXEL_ACCRETION_FRAGMENT_SOURCE",),
                              "PIXEL_ACCRETION_BLOCK"),
    pixel_accretion_motion_program: ("PIXEL_ACCRETION_MOTION_VERTEX_SOURCE", ("PIXEL_ACCRETION_MOTION_FRAGMENT_SOURCE",
                                     "PIXEL_ACCRETION_GHOST_FRAGMENT_SOURCE"), "PIXEL_ACCRETION_MOTION_BLOCK"),
})
