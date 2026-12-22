"""The light shafts' source description, GLSL and program declarations (moved from
``rendering.quick.scene3d.shafts`` 8 Dec, step 6): GL-free, so Neon Lake's native program and values never load
PyOpenGL (that module's ``LightShafts`` imports them back)."""
from __future__ import annotations

from dataclasses import dataclass

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.portable import portable_program
from rendering.quick.scene3d.post import FULLSCREEN_VERTEX_SOURCE

SHAFT_TAPS = 16
#: How near the light the rays gather, as a share of a pixel's way to it (a full reach never arrives at 0).
SHAFT_NEAREST = 0.02


def fine_reach(reach: float) -> float:
    """The second gather's reach: one step of the first's."""
    return 1.0 - max(1.0 - reach, SHAFT_NEAREST) ** (1.0 / SHAFT_TAPS)


@dataclass(frozen=True, slots=True)
class ShaftLight:
    """One frame's light for the shafts. ``item_point``: the light in the item's logical coordinates (it may lie
    outside the item). ``reach``: 0..1, the share of each pixel's way to the light the rays gather over (1: rays
    reach every pixel). ``colour``: linear RGB already scaled by the shafts' strength."""

    item_point: tuple[float, float]
    reach: float
    colour: tuple[float, float, float]


DOWNSAMPLE_FRAGMENT = """#version 460 core
layout(location = 0) in vec2 vUv;
out vec4 FragColor;
uniform sampler2D uSource;
void main() {
    // Half size, bilinear between the four texels a level texel covers.
    FragColor = vec4(texture(uSource, vUv).r, 0.0, 0.0, 1.0);
}
"""

DOWNSAMPLE_SAMPLES_FRAGMENT = """#version 460 core
out vec4 FragColor;
uniform sampler2DMS uSource;
uniform int uSamples;
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
void main() {
    // The four full-size texels under this half-size texel, every sample of each.
    ivec2 base = fragTexel(textureSize(uSource) / 2) * 2;
    float sum = 0.0;
    for (int y = 0; y < 2; ++y)
        for (int x = 0; x < 2; ++x)
            for (int i = 0; i < uSamples; ++i) sum += texelFetch(uSource, base + ivec2(x, y), i).r;
    FragColor = vec4(sum / float(4 * uSamples), 0.0, 0.0, 1.0);
}
"""

GATHER_FRAGMENT = """#version 460 core
layout(location = 0) in vec2 vUv;
out vec4 FragColor;
uniform sampler2D uSource;
uniform vec2 uLight;   // the light, in uv (may lie outside 0..1)
uniform float uReach;  // the share of the way to the light this pass gathers over
uniform float uThrow;  // how slowly the rays fall off with the way from the light: 1 the plain mean of it, less carries farther
void main() {
    // Each tap stands the same share nearer the light than the last, and weighs the length of way it stands for. A second
    // pass over one such share then fills every gap of the first exactly: taps evenly apart left gaps near the light,
    // which showed as rings and as bars across the rays.
    float nearer = pow(max(1.0 - uReach, %.2f), 1.0 / %d.0), at = 1.0, sum = 0.0, all = 0.0;
    float weight = 1.0, lighter = pow(nearer, uThrow);
    for (int i = 0; i < %d; ++i) {
        sum += weight * textureLod(uSource, uLight + (vUv - uLight) * at, 0.0).r;
        all += weight;
        at *= nearer;
        weight *= lighter;
    }
    FragColor = vec4(sum / all, 0.0, 0.0, 1.0);
}
""" % (SHAFT_NEAREST, SHAFT_TAPS, SHAFT_TAPS)

# N1.6 (``portable_program``): each pass's values in one std140 pass block, its source at unit 0 (the unit it read as
# a loose uniform); the gather's two draws each bind their own copy.
_, (DOWNSAMPLE_FRAGMENT,), _ = portable_program(None, (DOWNSAMPLE_FRAGMENT,), block="ShaftDownsample",
                                                                 samplers={"uSource": 0})
_, (DOWNSAMPLE_SAMPLES_FRAGMENT,), DOWNSAMPLE_SAMPLES_BLOCK = portable_program(
    None, (DOWNSAMPLE_SAMPLES_FRAGMENT,), block="ShaftDownsampleSamples", samplers={"uSource": 0})
_, (GATHER_FRAGMENT,), GATHER_BLOCK = portable_program(None, (GATHER_FRAGMENT,), block="ShaftGather",
                                                         samplers={"uSource": 0})

SHAFT_PROGRAMS = (
    ("shaft_down", FULLSCREEN_VERTEX_SOURCE, DOWNSAMPLE_FRAGMENT),
    ("shaft_gather", FULLSCREEN_VERTEX_SOURCE, GATHER_FRAGMENT),
)
SHAFT_SAMPLES_PROGRAMS = (
    ("shaft_down_samples", FULLSCREEN_VERTEX_SOURCE, DOWNSAMPLE_SAMPLES_FRAGMENT),
    ("shaft_gather", FULLSCREEN_VERTEX_SOURCE, GATHER_FRAGMENT),
)


__all__ = ['DOWNSAMPLE_FRAGMENT', 'DOWNSAMPLE_SAMPLES_BLOCK', 'DOWNSAMPLE_SAMPLES_FRAGMENT', 'GATHER_BLOCK', 'GATHER_FRAGMENT', 'SHAFT_PROGRAMS', 'SHAFT_SAMPLES_PROGRAMS', 'SHAFT_NEAREST', 'SHAFT_TAPS', 'ShaftLight', 'fine_reach']
