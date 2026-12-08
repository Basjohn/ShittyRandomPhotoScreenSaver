"""The light shafts' source description, GLSL and program declarations (moved from
``rendering.quick.scene3d.shafts`` 8 Dec, step 6): GL-free, so Neon Lake's native program and values never load
PyOpenGL (that module's ``LightShafts`` imports them back)."""
from __future__ import annotations

from dataclasses import dataclass

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.portable import portable_program
from rendering.quick.scene3d.post import FULLSCREEN_VERTEX_SOURCE

SHAFT_TAPS = 16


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
void main() {
    vec2 way = (uLight - vUv) * uReach;
    float sum = 0.0;
    for (int i = 0; i < %d; ++i) sum += textureLod(uSource, vUv + way * (float(i) + 0.5) / %d.0, 0.0).r;
    FragColor = vec4(sum / %d.0, 0.0, 0.0, 1.0);
}
""" % (SHAFT_TAPS, SHAFT_TAPS, SHAFT_TAPS)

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


__all__ = ['DOWNSAMPLE_FRAGMENT', 'DOWNSAMPLE_SAMPLES_BLOCK', 'DOWNSAMPLE_SAMPLES_FRAGMENT', 'GATHER_BLOCK', 'GATHER_FRAGMENT', 'SHAFT_PROGRAMS', 'SHAFT_SAMPLES_PROGRAMS', 'SHAFT_TAPS', 'ShaftLight']
