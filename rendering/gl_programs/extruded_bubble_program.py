"""Extruded Bubble's GLSL programs: the underwater water and light, volumetric shafts, traced glass shells (and the
near-field defocus layer), fused clusters and particulate.

Proven in the composition lab (``tools/labs/extruded_bubble_lab.py``, against the operator's mocks) and drawn by the
mode's renderer (``rendering/quick/visualizer/implementations/extruded_bubble.py``): one source for both, so every
lab comparison is a comparison of the product's shaders. Uniforms are documented where they are declared.

This file assembles the programs (the version headers, stage outputs and per-instance attribute swaps) and keeps their
final texts. The GLSL bodies live beside it: ``extruded_bubble_water_glsl`` (the shared scene block, backdrop and
shafts), ``extruded_bubble_shade_glsl`` (the lens and the glass shading), ``extruded_bubble_glass_glsl`` (shells and
clusters) and ``extruded_bubble_populations_glsl`` (inlet, wake, drift, beads, specks and trails). Every name they
hold stays importable from here.
"""
from __future__ import annotations

from core.constants.extruded_bubble_world import (WAKE_COUNT, WAKE_LEAD, WAKE_PATH, WAKE_POINTS, WAKE_RADIUS,  # noqa: F401
                                                  WAKE_SPACING, WAKE_STRIDE, WAKE_WATER)
from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.extruded_bubble_glass_glsl import (BUBBLE_FRAGMENT_BODY, BUBBLE_VERTEX_BODY,
                                                              CLUSTER_FRAGMENT_BODY, CLUSTER_VERTEX_BODY)
from rendering.gl_programs.extruded_bubble_light_grid import SHADE_GRID_GLSL  # noqa: F401
from rendering.gl_programs.extruded_bubble_populations_glsl import (  # noqa: F401
    PARTICLE_VERTEX_BODY, TRAIL_FADE, TRAIL_FRAGMENT_BODY, TRAIL_SEGMENTS, TRAIL_VERTEX_BODY, _BEAD_GLSL,
    _DRIFT_PATH_GLSL, _SCENE_INLET_GLSL, _SPECK_GLSL, _WAKE_PATH_GLSL)
from rendering.gl_programs.extruded_bubble_shade_glsl import EB_LENS_FADE, EB_LENS_GLSL, SHADE_GLSL  # noqa: F401
from rendering.gl_programs.extruded_bubble_water_glsl import (BASIN_MEDIUM_GLSL, COMMON, SHAFT_FRAGMENT_BODY,  # noqa: F401
                                                              SHAFT_SAMPLING_GLSL, SPECKS_GLSL, _BACKDROP_BODY)
from rendering.gl_programs.framed_camera import FRAMED_CAMERA_GLSL  # noqa: F401
from rendering.gl_programs.scene3d import SCENE_OIT_GLSL
from rendering.gl_programs.scene3d_defocus import SCENE_DEFOCUS_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL  # noqa: F401
from rendering.gl_programs.scene3d_probe import SCENE3D_PROBE_GLSL  # noqa: F401
from rendering.gl_programs.scene3d_spheres import SCENE3D_SPHERES_GLSL, SCENE3D_SPHERES_VERTEX_GLSL  # noqa: F401
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL  # noqa: F401
from widgets.spotify_visualizer.extruded_bubble_material_paths import (CHAIN_FADE_BAND, PATH_NODES,  # noqa: F401
                                                                       SCENE_CYCLE_FLOOR)

FULL_VERTEX = """#version 460 core
out vec2 vNdc;
uniform vec2 uLensShift;        // Scene Pan: where the view's centre sits on screen (NDC; zero in the probe)
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(p * 2.0 - 1.0, 0.9999, 1.0);
    vNdc = p * 2.0 - 1.0 - uLensShift;
}
"""

_BACKDROP_HEADER = "#version 460 core\nlayout(location=0) out vec4 FragColor;\nin vec2 vNdc;\n"
BACKDROP_FRAGMENT = (_BACKDROP_HEADER + "layout(location=1) out vec4 Emission;\n"
                     "uniform sampler2D uShafts;\nuniform vec2 u_target_px;\nuniform vec2 uShaftContentPx;\n"
                     + _BACKDROP_BODY)
PROBE_BACKDROP_FRAGMENT = _BACKDROP_HEADER + "#define EB_PROBE_BACKDROP\n" + _BACKDROP_BODY


# Volumetric shafts at half resolution, jittered, then blurred: smooth beams without per-pixel grain.
SHAFT_FRAGMENT = "#version 460 core\nout vec4 FragColor;\nin vec2 vNdc;\n" + SHAFT_FRAGMENT_BODY
BLUR_FRAGMENT = """#version 460 core
out vec4 FragColor;
uniform sampler2D uSource;
uniform vec2 uStep;
uniform vec2 u_target_px;  // the explicit content size shared by the ping-pong targets
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + """
void main() {
    // Both blur targets have the same allocation and content.
    vec2 allocation = vec2(textureSize(uSource, 0));
    vec2 here = fragPixel(allocation) - shaftContentOrigin(allocation, u_target_px);
    const float w[5] = float[5](0.227027, 0.1945946, 0.1216216, 0.054054, 0.016216);
    float sum = textureLod(uSource, shaftSampleUv(here / u_target_px, allocation, u_target_px), 0.0).r * w[0];
    for (int i = 1; i < 5; ++i) {
        sum += textureLod(uSource, shaftSampleUv((here + uStep * float(i) * 1.5) / u_target_px, allocation, u_target_px), 0.0).r * w[i];
        sum += textureLod(uSource, shaftSampleUv((here - uStep * float(i) * 1.5) / u_target_px, allocation, u_target_px), 0.0).r * w[i];
    }
    FragColor = vec4(sum);
}
"""

BUBBLE_VERTEX = "#version 460 core\n" + BUBBLE_VERTEX_BODY
BUBBLE_FRAGMENT = ("#version 460 core\n" + SCENE_OIT_GLSL + "layout(location=2) out vec4 Emission;\n"
                   + BUBBLE_FRAGMENT_BODY)
NEAR_FRAGMENT = ("#version 460 core\n#define NEAR_LAYER\n" + SCENE_DEFOCUS_GLSL
                 + "uniform float uNearCoc;\nuniform float uFocus;\nuniform float uAperture;\nuniform float uNearGain;\n" + BUBBLE_FRAGMENT_BODY)

CLUSTER_VERTEX = "#version 460 core\n" + CLUSTER_VERTEX_BODY
CLUSTER_FRAGMENT = ("#version 460 core\n" + SCENE_OIT_GLSL + "layout(location=2) out vec4 Emission;\n"
                    + CLUSTER_FRAGMENT_BODY)
NEAR_CLUSTER_FRAGMENT = ("#version 460 core\n#define NEAR_LAYER\n" + SCENE_DEFOCUS_GLSL
                         + "uniform float uNearCoc;\nuniform float uFocus;\nuniform float uAperture;\nuniform float uNearGain;\n"
                         + CLUSTER_FRAGMENT_BODY)

PARTICLE_VERTEX = "#version 460 core\n" + PARTICLE_VERTEX_BODY
PARTICLE_FRAGMENT = """#version 460 core
layout(location=0) out vec4 FragColor;
layout(location=1) out vec4 Emission;
in vec2 vCorner;
flat in vec3 vColour;
uniform float uSpeckBloom;
uniform float uParticleActivity; // logical quiet release; light proxies explicitly use 1
void main() {
    float g = exp(-dot(vCorner, vCorner) * 8.0);
    FragColor = vec4(vColour * g * 2.6, 0.0);
    // The embers' own light also feeds the bloom: a smoky glow exactly where they gather (mock 6), never a separate
    // cloud that misses them.
    vec3 glow = max(vColour * g - 1.0, 0.0) * 0.3 + vColour * g * uSpeckBloom;
    glow *= uParticleActivity;
    Emission = vec4(glow, dot(glow, vec3(0.2126, 0.7152, 0.0722)));
}
"""

# The procedural small bubbles' vertex stage: the bubble vertex stage with its per-instance attributes generated.
_ATTRIBUTES = """layout(location=0) in vec4 aSphere;   // world centre, radius
layout(location=1) in vec2 aExtra;    // seed, kind (0 bubble, 1 snow)
layout(location=2) in float aOpacity; // logical lifetime, independent of physical radius
layout(location=3) in float aLensRadius; // steady (nominal) radius for the lens: breathing never refocuses
"""
assert BUBBLE_VERTEX.count(_ATTRIBUTES) == 1 and BUBBLE_VERTEX.count("void main() {\n") == 1
_SPECK_ATTRIBUTES = """layout(location=0) in vec4 aPoint;   // fixed world position, world radius
layout(location=1) in vec4 aLook;    // brightness, warm (lit in the light's colour) or neutral, seed, unused
"""
assert PARTICLE_VERTEX.count(_SPECK_ATTRIBUTES) == 1 and PARTICLE_VERTEX.count("void main() {\n") == 1
# The procedural particulate's vertex stage: the particle vertex stage with its per-instance attributes generated.
SPECK_VERTEX = (PARTICLE_VERTEX.replace(_SPECK_ATTRIBUTES, "")
                .replace("void main() {\n", _SCENE_INLET_GLSL + _SPECK_GLSL + "void main() {\n    speckInstance();\n"))
BEAD_VERTEX = (BUBBLE_VERTEX.replace(_ATTRIBUTES, "")
               .replace("void main() {\n    vOpacity = aOpacity;\n",
               _SCENE_INLET_GLSL + _BEAD_GLSL + "void main() {\n    vOpacity = 1.0;\n    beadInstance();\n"))

TRAIL_VERTEX = "#version 460 core\n" + TRAIL_VERTEX_BODY
TRAIL_FRAGMENT = ("#version 460 core\n" + SCENE_OIT_GLSL + "layout(location=2) out vec4 Emission;\n"
                  + TRAIL_FRAGMENT_BODY)

# N1.6 (``portable_family``): each family's loose uniforms become ONE std140 pass block its every stage declares, the
# samplers at the units the renderer binds (the shafts 4, the captured background 5, the probe 6; the blur's source
# and the never-bound environment at 0, the unit they read as loose uniforms). The renderer
# (``rendering.quick.visualizer.implementations.extruded_bubble``) keeps each program's values as its uniforms held
# them and binds the packed block once per draw.
from rendering.gl_programs.portable import pack_block, portable_family  # noqa: E402

# The traced-glass vertex stage also binds material drift at 6 and wake storage at 7.
EB_SAMPLERS = {"uShafts": 4, "uBackground": 5, "uProbe": 8, "uSource": 0, "uKelpShade": 9,
               "uKelpStone": 10, "uKelpStoneMid": 11, "uKelpStoneFar": 14, "uKelpBlade": 15, "uKelpBladeFar": 16,
               "uFrameEdge": 12}
# The water, the shafts and their blur over the fullscreen triangle.
_FULLSCREEN, FULLSCREEN_BLOCK = portable_family(
    {"vertex": FULL_VERTEX, "backdrop": BACKDROP_FRAGMENT, "probe_backdrop": PROBE_BACKDROP_FRAGMENT,
     "shafts": SHAFT_FRAGMENT, "blur": BLUR_FRAGMENT},
    (("vertex", ("backdrop",)), ("vertex", ("probe_backdrop",)), ("vertex", ("shafts",)), ("vertex", ("blur",))),
    block="EbFullscreen", samplers=EB_SAMPLERS)
FULL_VERTEX, BACKDROP_FRAGMENT, PROBE_BACKDROP_FRAGMENT, SHAFT_FRAGMENT, BLUR_FRAGMENT = (
    _FULLSCREEN["vertex"], _FULLSCREEN["backdrop"], _FULLSCREEN["probe_backdrop"], _FULLSCREEN["shafts"], _FULLSCREEN["blur"])
# What a fullscreen program's block starts from: the unshaped scene light (the shafts' extent; zero elsewhere).
FULLSCREEN_DEFAULTS = {"uLightFaces": (0.0, 1.0, 0.0), "uLightTravel": (0.0, -1.0, 0.0),
                       "uLightAxis": (0.0, -1.0, 0.0), "uLightReach": (0.0, 0.0, 0.0)}


# The glint proxies and the procedural particulate (one fragment, two vertex stages).
_PARTICLES, PARTICLE_BLOCK = portable_family(
    {"proxies": PARTICLE_VERTEX, "specks": SPECK_VERTEX, "fragment": PARTICLE_FRAGMENT},
    (("proxies", ("fragment",)), ("specks", ("fragment",))), block="EbParticles", samplers=EB_SAMPLERS)
PARTICLE_VERTEX, SPECK_VERTEX, PARTICLE_FRAGMENT = _PARTICLES["proxies"], _PARTICLES["specks"], _PARTICLES["fragment"]


# The traced glass shares one packed layout across ordinary shells, procedural beads, fused clusters and the near layer.
_GLASS, GLASS_BLOCK = portable_family(
    {"shell": BUBBLE_VERTEX, "beads": BEAD_VERTEX, "cluster": CLUSTER_VERTEX,
     "shell_fragment": BUBBLE_FRAGMENT, "near_fragment": NEAR_FRAGMENT,
     "cluster_fragment": CLUSTER_FRAGMENT, "near_cluster_fragment": NEAR_CLUSTER_FRAGMENT},
    (("shell", ("shell_fragment", "near_fragment")), ("beads", ("shell_fragment",)),
     ("cluster", ("cluster_fragment", "near_cluster_fragment"))),
    block="EbGlass", samplers=EB_SAMPLERS)
BUBBLE_VERTEX, BEAD_VERTEX, CLUSTER_VERTEX = _GLASS["shell"], _GLASS["beads"], _GLASS["cluster"]
BUBBLE_FRAGMENT, NEAR_FRAGMENT = _GLASS["shell_fragment"], _GLASS["near_fragment"]
CLUSTER_FRAGMENT, NEAR_CLUSTER_FRAGMENT = _GLASS["cluster_fragment"], _GLASS["near_cluster_fragment"]

# The wake trails' veils: their refraction reads the captured background on its unit, as the traced glass does (from
# f0ead35b until 1D.11 it read unit 0, which the shafts' blur always leaves empty: a veil bent black, not the water).
_TRAILS, TRAIL_BLOCK = portable_family({"vertex": TRAIL_VERTEX, "fragment": TRAIL_FRAGMENT},
                                       (("vertex", ("fragment",)),), block="EbTrails", samplers=EB_SAMPLERS)
TRAIL_VERTEX, TRAIL_FRAGMENT = _TRAILS["vertex"], _TRAILS["fragment"]


def block_defaults(layout) -> bytes:
    """The packed block a program of ``layout``'s family starts from (its uniforms' initial values)."""
    return pack_block(layout, FULLSCREEN_DEFAULTS if layout is FULLSCREEN_BLOCK else {})


__all__ = [
    "BACKDROP_FRAGMENT",
    "BASIN_MEDIUM_GLSL",
    "PROBE_BACKDROP_FRAGMENT",
    "BEAD_VERTEX",
    "BLUR_FRAGMENT",
    "BUBBLE_FRAGMENT",
    "BUBBLE_FRAGMENT_BODY",
    "BUBBLE_VERTEX",
    "CLUSTER_FRAGMENT",
    "CLUSTER_VERTEX",
    "COMMON",
    "EB_SAMPLERS",
    "FULLSCREEN_BLOCK",
    "GLASS_BLOCK",
    "FULLSCREEN_DEFAULTS",
    "FULL_VERTEX",
    "TRAIL_BLOCK",
    "NEAR_FRAGMENT",
    "NEAR_CLUSTER_FRAGMENT",
    "PARTICLE_BLOCK",
    "PARTICLE_FRAGMENT",
    "PARTICLE_VERTEX",
    "SHADE_GLSL",
    "SHAFT_FRAGMENT",
    "SHAFT_SAMPLING_GLSL",
    "SPECK_VERTEX",
    "SPECKS_GLSL",
    "TRAIL_FRAGMENT",
    "TRAIL_SEGMENTS",
    "TRAIL_VERTEX",
]
