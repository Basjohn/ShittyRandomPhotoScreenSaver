"""Instanced block-shell renderer for the Voxel Sphere visualizer.

The rejected smooth icosphere representation deliberately does not survive in
this module.  One cube mesh and one static stepped-shell instance buffer are
allocated lazily on the owning GL context, deformed entirely in the vertex
shader from the immutable authored Sphere snapshot, and retired with the normal
visualizer renderer lifecycle.
"""
from __future__ import annotations

import math
from contextlib import contextmanager, nullcontext

import numpy as np
from OpenGL import GL as gl

from core.logging.logger import get_logger, is_viz_diagnostics_enabled
from core.settings.shadow_direction import ShadowDirection, shadow_direction_signs
from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL, front_face_clockwise
from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.scene3d import (
    SCENE3D_FRAME_BLOCK_BINDING, SCENE3D_GLSL, SCENE3D_SPHERE_CAMERA_GLSL, Scene3DBlockLayout, scene3d_detail,
    scene_samples,
)
from rendering.quick import gl_query
from rendering.quick.scene3d.environment import BackdropEnvironment
from rendering.quick.scene3d.frame import item_pixel_rect, reach_item_frame
from rendering.quick.scene3d.resources import MeshResources, warm_programs
from rendering.quick.scene3d.target import SceneTarget, scene_target_programs
from rendering.quick.scene3d.stream import StreamRing
from rendering.quick.scene3d.uniforms import UniformBlock
from widgets.spotify_visualizer.render_state import SphereFrame

from ..implementation_values import parameter
from ..render_contract import QuickVisualizerRenderFrame
from .sphere_voxel_geometry import (
    VOXEL_HALF_EXTENT,
    VOXEL_INSTANCE_STRIDE_FLOATS,
    VOXEL_VERTEX_STRIDE_FLOATS,
    build_voxel_cube_mesh,
    build_voxel_shell_instances,
)


# The block shell is intentionally given headroom for authored whole-body pulse
# and radial block extrusion.  This is a new representation, not a compressed
# copy of the rejected smooth-sphere silhouette.
SPHERE_RADIUS_FRACTION = 0.215

_SPHERE_SECTION_COUNT = 8
_PARTICLE_COHORT_COUNT = 4

# The accepted tracer predates a user-facing colour swatch and was authored as
# literal shader floats.  Preserve that exact baseline for the canonical 8-bit
# swatch instead of introducing a tiny 242/255, 194/255 round-trip shift.
_TRACER_BASE_RGBA_U8 = (255, 242, 194, 255)
_TRACER_BASE_RGBA = (1.0, 0.95, 0.76, 1.0)

logger = get_logger(__name__)


def _winding(matrix_values) -> int:
    """The culled passes' front face (N0.3 rule 4): one function of the item matrix's handedness and the backend's
    clip-space Y, chosen where a pipeline variant would be."""
    return gl.GL_CW if front_face_clockwise(matrix_values) else gl.GL_CCW


def sphere_tracer_color_rgba(value) -> tuple[float, float, float, float]:
    """Resolve authored tracer RGBA while preserving the accepted baseline exactly."""

    rgba = tuple(int(max(0, min(255, int(component)))) for component in value)
    if len(rgba) != 4:
        raise ValueError("Sphere tracer colour must contain exactly four RGBA channels")
    if rgba == _TRACER_BASE_RGBA_U8:
        return _TRACER_BASE_RGBA
    return tuple(component / 255.0 for component in rgba)


def sphere_pixel_geometry(presentation) -> tuple[float, float, float]:
    """Resolve isotropic Sphere geometry from the assigned content footprint."""

    x, y, width, height = presentation.content_rect
    outer_x, outer_y, _, _ = presentation.outer_rect
    radius = min(width, height) * SPHERE_RADIUS_FRACTION
    return x - outer_x + width * 0.5, y - outer_y + height * 0.5, radius


# The size pulse's ceiling (the runtime's growth cap at the highest Size Response): the reach is
# computed at it, so the scene target is stable for a given set of settings, never resized by music.
SPHERE_MAX_SIZE_PULSE = 0.42


def sphere_reach(presentation, parameters) -> tuple[float, float, float, float]:
    """The item-local (left, top, right, bottom) bounds of everything Sphere can draw: the shell,
    its farthest fragment or particle travel and, with the shadow on, the offset silhouette."""
    cx, cy, radius = sphere_pixel_geometry(presentation)
    fragment_radial = 0.68 * max(0.0, float(parameters["sphere_fragment_strength"]))
    particle_radial = 0.88 + 0.42 * max(0.0, float(parameters["sphere_particle_distance"]))
    hero_extent = 1.22 + max(fragment_radial, particle_radial)
    max_extent = hero_extent
    if bool(parameters["sphere_shadow_enabled"]):
        softness_norm = max(0.0, min(1.0, float(parameters["sphere_shadow_softness"]) / 0.45))
        silhouette_extent = (hero_extent * max(0.6, min(1.6, float(parameters["sphere_shadow_size"])))
                             * (1.0 + 0.12 * softness_norm))
        offset_extent = ((0.34 + SPHERE_MAX_SIZE_PULSE * 0.55)
                         * max(0.0, min(2.5, float(parameters["sphere_shadow_distance"]))))
        max_extent = max(max_extent, silhouette_extent + offset_extent)
    extent = radius * max_extent
    return cx - extent, cy - extent, cx + extent, cy + extent


def sphere_mirror(parameters) -> float:
    """Mirror Cubes as drawn: off where the tier has no reflections or no wallpaper is there."""
    if not scene3d_detail(parameter(parameters, "scene3d_detail")).reflections:
        return 0.0
    if parameter(parameters, "backdrop") is None:
        return 0.0
    return max(0.0, min(1.0, float(parameter(parameters, "sphere_mirror"))))


def sphere_samples(parameters) -> int:
    """The scene target's multisampling for the activation's 3D Detail tier (1: single-sampled)."""
    return scene_samples(scene3d_detail(parameter(parameters, "scene3d_detail")), at_least=1)


_SPHERE_FRAME_BLOCK = Scene3DBlockLayout.of("SphereFrameBlock", (
    ('uMatrix', 'mat4'),
    ('uGeometry', 'vec3'),
    ('uItemSize', 'vec2'),
    ('uViewPose', 'vec2'),
    ('uSectionDrives', 'float[8]'),
    ('uFragmentStrength', 'float'),
    ('uParticleDistance', 'float'),
    ('uParticleAmount', 'float'),
    ('uPerspectiveStrength', 'float'),
    ('uRotationPhase', 'float'),
    ('uSpinMode', 'int'),
    ('uSizePulse', 'float'),
    ('uVoxelSizeVariation', 'float'),
    ('uProjectionOffset', 'vec2'),
    ('uProjectionScale', 'float'),
    ('uVoxelScale', 'float'),
    ('uFadeIncoming', 'int'),
    ('uIncomingDrive', 'float'),
    ('uIncomingDensity', 'float'),
    ('uIncomingSection', 'int'),
    ('uIncomingPreviousSection', 'int'),
    ('uIncomingBlend', 'float'),
    ('uCohortCount', 'int'),
    ('uCohortProgress', 'float[4]'),
    ('uCohortStrength', 'float[4]'),
    ('uCohortDensity', 'float[4]'),
    ('uCohortVelocity', 'float[4]'),
    ('uCohortBounce', 'float[4]'),
    ('uCohortSection', 'int[4]'),
    ('uCohortLane', 'int[4]'),
    ('uCohortOuttake', 'int[4]'),
    ('uRenderPass', 'int'),
    ('uTracerDrive', 'float'),
    ('uTracerPhase', 'float'),
    ('uLight', 'vec3'),
    ('uGloss', 'float'),
    ('uSpecular', 'float'),
    ('uFillColor', 'vec4'),
    ('uEdgeColor', 'vec4'),
    ('uTracerColor', 'vec4'),
    ('uEdgeWeight', 'float'),
    ('uDepthShading', 'float'),
    ('uFade', 'float'),
    ('uCelShading', 'int'),
    ('uRainbowSurfaces', 'int'),
    ('uRainbowEdges', 'int'),
    ('uRainbowPhase', 'float'),
    ('uRainbowExtent', 'float'),
    ('uMirror', 'float'),
    ('uBackdropMap', 'vec4'),
    ('uBackdropBlend', 'float'),
    ('uShadowColor', 'vec4'),
    ('uLayerAlpha', 'float'),
    ('uTargetSize', 'vec2'),         # the scene target's pixels: the backdrop uv's pixel (fragPixel, N1.4)
))


_VERTEX_SOURCE = f"""#version 460 core
{_SPHERE_FRAME_BLOCK.glsl(SCENE3D_FRAME_BLOCK_BINDING)}
{SCENE3D_GLSL}
{SCENE3D_SPHERE_CAMERA_GLSL}
layout(location = 0) in vec3 aPosition;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec3 aInstanceCenter;
layout(location = 3) in float aInstanceSeed;
layout(location = 4) in float aRadialPolarity;


out vec3 vScreenCenter;
out vec3 vLocalPosition;
out vec3 vWorldLocalPosition;
flat out vec3 vLocalFaceNormal;
flat out vec3 vWorldFaceNormal;
out float vArrivalFade;
out float vTracer;
flat out float vRainbowCoordinate;
flat out float vDepthCoordinate;

mat3 rotation() {{
    vec3 axes = uSpinMode == 1 ? vec3(-0.21, -0.57, -0.29)
              : uSpinMode == 2 ? vec3(0.0, 0.57, 0.0)
              : uSpinMode == 3 ? vec3(0.0, -0.57, 0.0)
              : vec3(0.21, 0.57, 0.29);
    vec3 angle = uRotationPhase * axes;
    vec3 c = cos(angle), s = sin(angle);
    mat3 rx = mat3(1,0,0, 0,c.x,s.x, 0,-s.x,c.x);
    mat3 ry = mat3(c.y,0,-s.y, 0,1,0, s.y,0,c.y);
    mat3 rz = mat3(c.z,s.z,0, -s.z,c.z,0, 0,0,1);
    return rz * ry * rx;
}}

mat3 axisAngle(vec3 axis, float angle) {{
    axis = normalize(axis);
    float c = cos(angle);
    float s = sin(angle);
    float t = 1.0 - c;
    return mat3(
        t*axis.x*axis.x + c,          t*axis.x*axis.y + s*axis.z, t*axis.x*axis.z - s*axis.y,
        t*axis.x*axis.y - s*axis.z,   t*axis.y*axis.y + c,        t*axis.y*axis.z + s*axis.x,
        t*axis.x*axis.z + s*axis.y,   t*axis.y*axis.z - s*axis.x, t*axis.z*axis.z + c
    );
}}

float sectionField(vec3 direction) {{
    const vec3 sectionDirs[8] = vec3[8](
        normalize(vec3( 1.0,  1.0,  1.0)),
        normalize(vec3(-1.0,  1.0,  1.0)),
        normalize(vec3( 1.0, -1.0,  1.0)),
        normalize(vec3(-1.0, -1.0,  1.0)),
        normalize(vec3( 1.0,  1.0, -1.0)),
        normalize(vec3(-1.0,  1.0, -1.0)),
        normalize(vec3( 1.0, -1.0, -1.0)),
        normalize(vec3(-1.0, -1.0, -1.0))
    );
    float drive = 0.0;
    for (int i = 0; i < 8; ++i) {{
        float alignment = dot(direction, normalize(sectionDirs[i]));
        float weight = smoothstep(0.62, 0.95, alignment);
        weight *= weight;
        drive += uSectionDrives[i] * weight;
    }}
    return clamp(drive, 0.0, 1.0);
}}

float stableFlowSelection(vec3 direction, int dominant, int lane, float densityScale) {{
    // Every cohort reuses the same stable per-voxel rank. Event identity and
    // current dominance never re-hash the foundational population. The selected
    // quadrant receives the familiar +24% fringe while all four participate.
    int quadrant = (direction.x < 0.0 ? 1 : 0) | (direction.y < 0.0 ? 2 : 0);
    float admission = 0.46 + (quadrant == (dominant & 3) ? 0.24 : 0.0);
    admission *= clamp(densityScale, 0.0, 1.0);
    admission = clamp(admission * clamp(uParticleAmount, 0.25, 1.75), 0.0, 1.0);
    float pick = fract(
        aInstanceSeed * 19.371
        + float(quadrant) * 0.271
        + 0.137
    );
    float threshold = 1.0 - admission;
    float selected = smoothstep(threshold - 0.028, threshold + 0.028, pick);
    // Four fixed cohort lanes partition the eligible population. Concurrent
    // cohorts therefore travel independently instead of repeatedly resetting
    // the same majority of shell voxels. The partition is spatially scrambled,
    // so it cannot form visible quadrant/lattice seams.
    float lanePick = fract(aInstanceSeed * 43.117 + float(quadrant) * 0.193 + 0.419);
    int stableLane = int(floor(lanePick * 4.0)) & 3;
    selected *= stableLane == (lane & 3) ? 1.0 : 0.0;
    float axisDistance = min(abs(direction.x), abs(direction.y));
    float seamFeather = smoothstep(0.00, 0.16, axisDistance);
    return selected * mix(0.82, 1.0, seamFeather);
}}

float incomingField(vec3 direction) {{
    // Legacy aggregate fallback retained only for no-cohort compatibility.
    // Live Sphere travel is cohort-authored below.
    int dominant = clamp(uIncomingSection, 0, 7) & 3;
    int previousDominant = clamp(uIncomingPreviousSection, 0, 7) & 3;
    int quadrant = (direction.x < 0.0 ? 1 : 0) | (direction.y < 0.0 ? 2 : 0);
    float dominanceBlend = smoothstep(0.0, 1.0, clamp(uIncomingBlend, 0.0, 1.0));
    float previousBoost = quadrant == previousDominant ? 0.24 : 0.0;
    float currentBoost = quadrant == dominant ? 0.24 : 0.0;
    float admission = 0.46 + mix(previousBoost, currentBoost, dominanceBlend);
    admission *= clamp(uIncomingDensity, 0.0, 1.0);
    admission = clamp(admission * clamp(uParticleAmount, 0.25, 1.75), 0.0, 1.0);
    float pick = fract(aInstanceSeed * 19.371 + float(quadrant) * 0.271 + 0.137);
    float threshold = 1.0 - admission;
    float selected = smoothstep(threshold - 0.028, threshold + 0.028, pick);
    float axisDistance = min(abs(direction.x), abs(direction.y));
    float seamFeather = smoothstep(0.00, 0.16, axisDistance);
    return clamp(uIncomingDrive, 0.0, 1.0) * selected * mix(0.82, 1.0, seamFeather);
}}

float cohortTravel(float progress, float velocityAccent) {{
    float p = clamp(progress, 0.0, 1.0);
    float gentle = p * p * (3.0 - 2.0 * p);
    // A strong transient may move faster early, but both curves decelerate to a
    // true settle at p=1. This changes geometry only; cohort admission is already
    // authored by the runtime.
    float transientFast = 1.0 - pow(max(0.0, 1.0 - p), 1.70);
    // Captured duration now carries most of the speed response. Keep only a small
    // curve accent here so a strong hit feels eager without making the visual
    // trajectory collapse back to the old near-binary fast path.
    return mix(gentle, transientFast, 0.18 * clamp(velocityAccent, 0.0, 1.0));
}}

void particleFlow(
    vec3 direction,
    out float intakeRadial,
    out float baseAlpha,
    out float outtakeRadial,
    out float outtakeAlpha,
    out float flowActivity
) {{
    intakeRadial = 0.0;
    baseAlpha = 1.0;
    outtakeRadial = 0.0;
    outtakeAlpha = 0.0;
    flowActivity = 0.0;

    if (uFadeIncoming == 0) return;

    if (uCohortCount <= 0) {{
        float legacy = incomingField(direction);
        intakeRadial = legacy;
        if (legacy > 0.0) {{
            float incomingReturn = 1.0 - smoothstep(0.08, 0.92, legacy);
            baseAlpha = min(baseAlpha, mix(0.08, 1.0, incomingReturn));
            flowActivity = legacy;
        }}
        return;
    }}

    for (int i = 0; i < 4; ++i) {{
        if (i >= uCohortCount) break;
        float strength = clamp(uCohortStrength[i], 0.0, 1.0);
        if (strength <= 0.001) continue;
        float selected = stableFlowSelection(
            direction, uCohortSection[i], uCohortLane[i], uCohortDensity[i]
        );
        if (selected <= 0.001) continue;

        float progress = clamp(uCohortProgress[i], 0.0, 1.0);
        float travel = cohortTravel(progress, uCohortVelocity[i]);
        flowActivity = max(flowActivity, selected * strength * (1.0 - progress));

        if (uCohortOuttake[i] != 0) {{
            // Outtake: source voxel leaves the shell while its canonical
            // replacement fades in underneath. The replacement is rendered in
            // the base pass; the departing source is rendered by uRenderPass=1.
            float radial = selected * strength * travel;
            outtakeRadial = max(outtakeRadial, radial);
            float sourceFade = 1.0 - smoothstep(0.16, 0.96, travel);
            outtakeAlpha = max(outtakeAlpha, selected * sourceFade);
            float replacementFade = smoothstep(0.08, 0.72, travel);
            baseAlpha = min(baseAlpha, mix(1.0, replacementFade, selected));
        }} else {{
            // Intake: the actual shell voxel begins detached and returns to its
            // own canonical slot. Vocal-owned cohorts retain a small late-flight
            // outward recoil before the final settle.
            float recoilX = (progress - 0.70) / 0.115;
            float recoil = 0.15 * clamp(uCohortBounce[i], 0.0, 1.0)
                         * exp(-recoilX * recoilX);
            float remaining = clamp(1.0 - travel + recoil, 0.0, 1.20);
            intakeRadial = max(intakeRadial, selected * strength * remaining);

            // Intake fade is intentionally gentler than outtake and follows
            // authored cohort time rather than the accelerated travel curve.
            // Strong acoustic impacts may become visible sooner, while quiet/flat
            // admitted events fade in across most of their longer journey.
            float velocity = clamp(uCohortVelocity[i], 0.0, 1.0);
            float fadeEnd = mix(0.96, 0.72, velocity);
            float fadeFloor = mix(0.018, 0.060, velocity);
            float arrival = mix(
                fadeFloor, 1.0, smoothstep(0.02, fadeEnd, progress)
            );

            // Vocal recoil is allowed to push an intake voxel farther outward
            // than its launch distance.  Instead of exposing a hard viewport/card
            // clip when that happens, fade only the over-launch excursion through
            // a small radial field; canonical travel/recoil amplitude is untouched.
            float excursionFade = 1.0 - smoothstep(1.00, 1.18, remaining);
            arrival *= excursionFade;
            baseAlpha = min(baseAlpha, mix(1.0, arrival, selected));
        }}
    }}
}}

float wrappedAngle(float angle) {{
    return atan(sin(angle), cos(angle));
}}

float tracerField(vec3 direction) {{
    float drive = clamp(uTracerDrive, 0.0, 1.0);
    if (drive <= 0.002) return 0.0;

    // One connected spherical ribbon segment rather than several tiny moving
    // point heads. The old point sampling crossed gaps between discrete voxels
    // and looked like stationary flicker even while phase was advancing.
    float longitude = atan(direction.z, direction.x);
    float latitude = asin(clamp(direction.y, -1.0, 1.0));
    float pathLatitude = 0.30 * sin(longitude * 1.55 + 0.55);
    float lateral = abs(latitude - pathLatitude);
    // Long and narrow: keep enough soft cross-fade that discrete voxels hand the
    // highlight to neighbours rather than blinking one block on/off in place.
    // Keep geometry nearly constant while intensity changes. Earlier versions
    // resized the ribbon as drive decayed, causing one voxel to blink even when
    // phase movement was numerically correct.
    float ribbonWidth = 0.102;
    float crossGate = 1.0 - smoothstep(ribbonWidth, ribbonWidth + 0.135, lateral);

    float longitudinal = wrappedAngle(longitude - uTracerPhase);
    float tailLength = 0.82 + 0.16 * drive;
    float frontGate = 1.0 - smoothstep(0.08, 0.34, longitudinal);
    float rearGate = smoothstep(-tailLength - 0.24, -tailLength + 0.10, longitudinal);
    float tailTaper = mix(0.34, 1.0, smoothstep(-tailLength, 0.08, longitudinal));
    float driveGate = smoothstep(0.05, 0.18, drive);
    return clamp(crossGate * frontGate * rearGate * tailTaper * driveGate, 0.0, 1.0);
}}

void main() {{
    vec3 direction = normalize(aInstanceCenter);
    float localDrive = sectionField(direction);

    float polarityScale = aRadialPolarity > 0.0 ? 1.12 : 0.72;
    float radial = localDrive * (0.68 * uFragmentStrength) * aRadialPolarity * polarityScale;

    float intakeRadial = 0.0;
    float baseAlpha = 1.0;
    float outtakeRadial = 0.0;
    float outtakeAlpha = 0.0;
    float flowActivity = 0.0;
    particleFlow(
        direction, intakeRadial, baseAlpha, outtakeRadial, outtakeAlpha, flowActivity
    );
    float flowScale = 0.88 + 0.42 * clamp(uParticleDistance, 0.0, 4.5);

    float arrivalFade = 1.0;
    if (uRenderPass == 1) {{
        // Dedicated outgoing-source overlay. The base pass has already rendered
        // the canonical replacement geometry at its authored fade level.
        radial += outtakeRadial * flowScale;
        arrivalFade = outtakeAlpha;
    }} else {{
        radial += intakeRadial * flowScale;
        arrivalFade = baseAlpha;
    }}

    float bodyScale = 1.0 + uSizePulse;
    vec3 center = aInstanceCenter * bodyScale + direction * radial;

    float seedVariation = (aInstanceSeed - 0.5) * 0.18 * uVoxelSizeVariation;
    float blockGrowth = 1.0 + 0.28 * uSizePulse;
    float halfExtent = {VOXEL_HALF_EXTENT:.9f}
                     * max(0.58, 1.0 + seedVariation)
                     * blockGrowth;

    // Intentional version of the useful "one bright block" accident.  Stronger
    // articulation extends the head into a short snake. Selected cubes rotate
    // around deterministic local axes before the rigid shell rotation.
    float tracer = uRenderPass == 1 ? 0.0 : tracerField(direction);
    vec3 localAxis = normalize(vec3(
        fract(aInstanceSeed * 7.137 + 0.11) - 0.5,
        fract(aInstanceSeed * 11.731 + 0.37) - 0.5,
        fract(aInstanceSeed * 17.193 + 0.73) - 0.5
    ) + vec3(0.07, 0.11, 0.13));
    float localAngle = tracer * mix(0.008, 0.050, clamp(uTracerDrive, 0.0, 1.0));
    localAngle *= 0.94 + 0.06 * sin(aInstanceSeed * 23.17 + uTracerPhase * 0.61);
    mat3 localTurn = axisAngle(localAxis, localAngle);

    mat3 turn = rotation();
    vec3 turnedCenter = turn * center;
    vec3 turnedPosition = turnedCenter + turn * (localTurn * (aPosition * halfExtent * uVoxelScale));

    vScreenCenter = turnedCenter;
    vLocalPosition = aPosition;
    vWorldLocalPosition = turn * (localTurn * aPosition);
    // Binding invariant: stable face/bevel identity stays unrotated even when a
    // tracer cube receives local geometric rotation. A separate smoothly rotated
    // face normal is supplied only for physically directed finish lighting.
    vLocalFaceNormal = aNormal;
    vWorldFaceNormal = normalize(turn * (localTurn * aNormal));
    vArrivalFade = arrivalFade;
    vTracer = tracer;
    // A coherent shell-space coordinate gives neighbouring voxels neighbouring
    // hues. Only ~22% of the spectrum is visible across the shell at once; the
    // whole window drifts over time in the fragment stage.
    // Cheap coherent shell-space plane gradient: no atan/trig and no extra
    // per-voxel CPU state. Neighbouring voxels receive neighbouring hues.
    vRainbowCoordinate = clamp(
        0.5 + 0.5 * dot(direction, normalize(vec3(0.71, 0.46, 0.31))),
        0.0,
        1.0
    );
    // Depth Shading reuses transformed shell depth only. Normalize away radial
    // reaction/travel distance so the cue follows front/back orientation rather
    // than becoming an accidental second reactivity multiplier.
    float depthRadius = max(length(turnedCenter), 1.0e-5);
    vDepthCoordinate = clamp(0.5 + 0.5 * turnedCenter.z / depthRadius, 0.0, 1.0);
    // 1.0 is the accepted projection exactly; lower values only flatten it
    // toward orthographic so this optional control can never exceed the golden
    // perspective/overflow envelope.
    // Common Scene3D camera/near-plane projection, including proper clip depth.
    // Camera pose is independent of the animated shell's authored rotation.
    gl_Position = sceneProjectSphere(uMatrix, uItemSize, turnedPosition,
                                    uGeometry, uPerspectiveStrength,
                                    uProjectionOffset, uProjectionScale, uViewPose);
}}
"""

_FRAGMENT_SOURCE = "#version 460 core\n" + _SPHERE_FRAME_BLOCK.glsl(SCENE3D_FRAME_BLOCK_BINDING) + """
in vec3 vScreenCenter;
in vec3 vLocalPosition;
in vec3 vWorldLocalPosition;
flat in vec3 vLocalFaceNormal;
flat in vec3 vWorldFaceNormal;
in float vArrivalFade;
in float vTracer;
flat in float vRainbowCoordinate;
flat in float vDepthCoordinate;
out vec4 fragColor;

uniform sampler2D uBackdrop;    // the displayed wallpaper, a small mipmapped copy
uniform sampler2D uBackdropPrevious; // the wallpaper before a change, faded out by uBackdropBlend
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
vec3 rainbowRgb(float hue) {
    vec3 p = abs(fract(hue + vec3(0.0, 0.6666667, 0.3333333)) * 6.0 - 3.0);
    vec3 pure = clamp(p - 1.0, 0.0, 1.0);
    return mix(vec3(1.0), pure, 0.82);
}

void main() {
    // The edge's derivative is taken before the departed cube's discard: fwidth in uniform control flow (the
    // native port's derivative scan, N5.3); the same values, the face identity read from the varyings alone.
    vec3 absLocalFace = abs(normalize(vLocalFaceNormal));
    vec2 faceUV = absLocalFace.x > 0.5
                ? vLocalPosition.yz
                : (absLocalFace.y > 0.5 ? vLocalPosition.xz : vLocalPosition.xy);
    float edgeCoordinate = max(abs(faceUV.x), abs(faceUV.y));
    float edgeAA = max(fwidth(edgeCoordinate), 0.006);
    if (vArrivalFade <= 0.001) discard;
    vec3 light = normalize(uLight);
    vec2 lightXY = normalize(light.xy);
    vec2 lightPerp = vec2(-lightXY.y, lightXY.x);

    // Key illumination is screen anchored.  Rigid shell rotation and tracer-local
    // cube rotation cannot move the authored light quadrant.
    float directional = dot(vScreenCenter.xy, lightXY);
    float shellDiffuse = clamp(0.56 + 0.44 * directional, 0.12, 1.0);

    // Stable local face identity is the accepted anti-snap seam.
    float faceModel = 0.88
                    + absLocalFace.y * 0.10
                    + absLocalFace.z * 0.06
                    - absLocalFace.x * 0.04;
    // 1.0 resolves exactly to the accepted 0.72 -> 0.90 edge thresholds.
    // Lower values thin the authored edge; higher values thicken it without
    // changing topology, instance count or adding a render pass.
    float edgeWeight = clamp(uEdgeWeight, 0.25, 1.75);
    float edgeStart = 0.72 + (1.0 - edgeWeight) * 0.30;
    float edgeEnd = 0.90 + (1.0 - edgeWeight) * 0.14;
    float edgeDefinition = smoothstep(edgeStart - edgeAA, edgeEnd + edgeAA, edgeCoordinate);

    float gloss = clamp(uGloss, 0.0, 1.0);
    float specularStrength = clamp(uSpecular, 0.0, 2.0);

    // Finish is tied to the actual fixed light source, not an arbitrary face-UV
    // stripe. The stable local face normal still owns bevel/edge identity; this
    // separately rotated normal may only affect continuous lighting, so it cannot
    // recreate the old UV-axis snapping bug.
    vec3 worldNormal = normalize(vWorldFaceNormal);
    vec3 viewDir = vec3(0.0, 0.0, 1.0);
    vec3 halfDir = normalize(light + viewDir);
    float faceDiffuse = max(0.0, dot(worldNormal, light));
    float sourceSide = smoothstep(0.02, 0.46, directional);
    float specExponent = mix(10.0, 96.0, gloss);
    float specLobe = pow(max(0.0, dot(worldNormal, halfDir)), specExponent) * sourceSide;

    // A narrow edge sheen is permitted only on the side of each face pointing
    // toward the light. This is the "gloss line" and it cannot appear on the
    // dark/opposite side simply because of local UV orientation.
    vec3 faceOffset = vWorldLocalPosition - worldNormal * dot(vWorldLocalPosition, worldNormal);
    float offsetLength = max(length(faceOffset), 1.0e-5);
    float towardLight = dot(faceOffset / offsetLength, light);
    float lineThreshold = mix(0.08, 0.58, gloss);
    float sourceEdge = edgeDefinition * smoothstep(lineThreshold, 0.96, towardLight) * sourceSide;
    float glossSheen = gloss * sourceEdge * (0.08 + 0.20 * faceDiffuse);
    float specEnergy = specularStrength * specLobe * mix(0.05, 0.34, gloss);
    float edgeSheen = sourceEdge * specularStrength * mix(0.04, 0.14, gloss);

    vec3 base = max(uFillColor.rgb, vec3(0.001));
    vec3 edgeColor = uEdgeColor.rgb;
    if (uRainbowSurfaces != 0 || uRainbowEdges != 0) {
        float rainbowHue = fract(uRainbowPhase + uRainbowExtent * vRainbowCoordinate);
        vec3 rainbowColor = rainbowRgb(rainbowHue);
        if (uRainbowSurfaces != 0) base = max(rainbowColor, vec3(0.001));
        if (uRainbowEdges != 0) edgeColor = rainbowColor;
    }
    vec3 color;

    if (uCelShading != 0) {
        // Proper toon: hard diffuse plateaus, strong ink, and a hard highlight
        // patch. No smooth diffuse interpolation survives this branch.
        float toonLighting = clamp(shellDiffuse * 0.38 + faceDiffuse * 0.62, 0.0, 1.0);
        float toonBand = toonLighting < 0.24 ? 0.16
                       : (toonLighting < 0.46 ? 0.40
                       : (toonLighting < 0.70 ? 0.68 : 1.04));
        vec3 toonBase = max(base, vec3(0.045));
        color = toonBase * toonBand * faceModel;
        float ink = clamp(smoothstep(0.42, 0.72, edgeDefinition), 0.0, 1.0);
        color = mix(color, edgeColor * 0.16, ink);
        float toonHighlight = step(0.62, specLobe) * step(0.54, toonLighting);
        color += vec3(1.0, 0.97, 0.86)
               * toonHighlight
               * (0.08 + 0.14 * gloss + 0.14 * specularStrength);
    } else {
        color = base * (0.20 + 0.88 * shellDiffuse) * faceModel;
        color = mix(color, edgeColor, edgeDefinition * 0.46);
        color += vec3(1.0, 0.985, 0.95) * (glossSheen + specEnergy);
        color += mix(edgeColor, vec3(1.0), 0.70) * edgeSheen;
        float rim = smoothstep(0.67, 1.03, length(vScreenCenter.xy));
        color += mix(base, vec3(1.0), 0.48) * rim * (0.025 + 0.18 * gloss);
    }

    // Optional front/back luminance cue. This is not AO or mutual shadowing:
    // it samples no neighbours and adds no render pass. Front-facing voxels are
    // unchanged; rear voxels receive at most the authored restrained darkening.
    if (uDepthShading > 0.0001) {
        float rearAmount = 1.0 - smoothstep(0.05, 0.95, vDepthCoordinate);
        color *= 1.0 - clamp(uDepthShading, 0.0, 0.5) * rearAmount;
    }

    // Intentional tracer: preserve the happy-accident bright block as a causal
    // articulation cue. Stronger drive creates a short snake in the vertex stage.
    // The default RGBA resolves exactly to the former hard-coded warm cream.
    float tracerMix = clamp(vTracer * 0.72 * uTracerColor.a, 0.0, 0.76);
    color = mix(color, uTracerColor.rgb, tracerMix);

    // Much gentler mapping than the rejected finish path; it no longer compresses
    // matte and glossy results back toward the same output.
    color = max(color, vec3(0.0));
    color = color / (vec3(1.0) + color * 0.18);
    color = pow(color, vec3(1.0 / 2.2));

    // Mirror Cubes: polished faces reflecting the wallpaper around the Visualizer, in display
    // space so the photograph reads as itself. The backdrop where this pixel sits, displaced by
    // the reflected ray toward a near virtual eye (the real camera is far, so a flat face would
    // mirror one patch), mirrored past the picture's edges; a mirror is polished, so it is as
    // sharp as the greater of Gloss and Mirror Cubes. Every cube face turns with the shell, so
    // differently facing faces show different parts of the picture and it slides across them as
    // the shell spins. Lightly tinted by the fill, its highlights kept on top, stronger at grazing
    // angles; edge lines and the tracer stay as they are.
    float faceMirror = 0.0;
    if (uMirror > 0.0) {
        vec3 eyeToward = normalize(vec3(0.0, 0.0, 2.4) - vScreenCenter);
        vec3 reflected = reflect(-eyeToward, worldNormal);
        // Soften only the reflected-wallpaper lookup. Fast-changing face normals
        // previously walked many texels per degree and shimmered on each frame.
        vec2 uv = (fragPixel(uTargetSize) + uBackdropMap.xy) / uBackdropMap.zw + reflected.xy * 0.16;
        uv = 1.0 - abs(1.0 - mod(uv, 2.0));
        float polish = max(gloss, clamp(uMirror, 0.0, 1.0));
        float lod = mix(3.6, 1.8, polish);
        vec3 seen = mix(textureLod(uBackdropPrevious, uv, lod).rgb, textureLod(uBackdrop, uv, lod).rgb,
                        uBackdropBlend);
        vec3 tint = mix(vec3(1.0), base * 1.35, 0.25);
        vec3 highlight = vec3(1.0, 0.985, 0.95) * (glossSheen + specEnergy + edgeSheen);
        vec3 mirrored = seen * tint + color * 0.1 + pow(highlight, vec3(1.0 / 2.2)) * 0.8;
        float fresnel = 0.8 + 0.2 * pow(1.0 - max(dot(worldNormal, eyeToward), 0.0), 5.0);
        faceMirror = clamp(uMirror * fresnel * (1.0 - edgeDefinition) * (1.0 - tracerMix / 0.76), 0.0, 1.0);
        color = mix(color, mirrored, faceMirror);
    }

    // Fill and edge alpha are independent authored channels. Fully opaque
    // edges remain opaque around a translucent fill interior.
    // Alpha separation needs a decisive edge mask, not the same soft coverage
    // used for RGB shading. This makes a full-alpha Edge Color remain visibly
    // opaque even when the authored fill is very translucent.
    float alphaEdge = smoothstep(0.22, 0.58, edgeDefinition);
    float authoredAlpha = mix(uFillColor.a, uEdgeColor.a, alphaEdge);
    // A mirrored face is mostly surface: it hides more of what lies behind it.
    authoredAlpha = mix(authoredAlpha, 1.0, 0.5 * faceMirror);
    fragColor = vec4(
        color,
        clamp(uFade * vArrivalFade * authoredAlpha, 0.0, 1.0)
    );
}
"""

_SHADOW_VERTEX_SOURCE = _VERTEX_SOURCE

_SHADOW_FRAGMENT_SOURCE = "#version 460 core\n" + _SPHERE_FRAME_BLOCK.glsl(SCENE3D_FRAME_BLOCK_BINDING) + """
in float vArrivalFade;
out vec4 fragColor;
void main() {
    // This is deliberately not a second lit voxel object. The shared Sphere
    // vertex shader supplies the exact rotating/deforming/projected silhouette;
    // this fragment path contributes one flat shadow colour only.
    float alpha = uShadowColor.a * uFade * uLayerAlpha * clamp(vArrivalFade, 0.0, 1.0);
    if (alpha <= 0.001) discard;
    fragColor = vec4(uShadowColor.rgb, alpha);
}
"""

# N1.6: both programs read only the frame block (its binding stated in the source, where ``UniformBlock.attach``
# points it as well); the wallpaper samplers take the units the renderer binds them to (1 and 2) in the source, and
# the varyings their locations. Arithmetic is untouched.
_VERTEX_SOURCE, (_FRAGMENT_SOURCE, _SHADOW_FRAGMENT_SOURCE), _ = portable_program(
    _VERTEX_SOURCE, (_FRAGMENT_SOURCE, _SHADOW_FRAGMENT_SOURCE), block="SphereVoxelPass",
    samplers={"uBackdrop": 1, "uBackdropPrevious": 2})
_SHADOW_VERTEX_SOURCE = _VERTEX_SOURCE
# (key, vertex, fragment): what a first frame compiles, for the prepared reveal.
_PROGRAMS = (
    ("hero", _VERTEX_SOURCE, _FRAGMENT_SOURCE),
    ("shadow", _SHADOW_VERTEX_SOURCE, _SHADOW_FRAGMENT_SOURCE),
)
_MESH_ATTRIBUTES = (3, 3)                    # position, normal
_INSTANCE_ATTRIBUTES = (3, 1, 1)             # centre, seed, radial polarity


class QuickSphereVoxelRenderer:
    mode_id = "sphere"

    def __init__(self) -> None:
        self._resources = MeshResources("Quick Sphere voxel")
        self._stream = StreamRing("Quick Sphere voxel")
        self._frame_block = UniformBlock(_SPHERE_FRAME_BLOCK, "Quick Sphere voxel", self._stream)
        self._target = SceneTarget("Quick Sphere voxel")
        self._backdrop = BackdropEnvironment("Quick Sphere voxel")
        self._program = 0
        self._shadow_program = 0
        self._vao = 0
        self._vertex_count = 0
        self._instance_count = 0
        self._parameters = None
        self._light = (0.0, 0.0, 1.0)
        self._light_xy = (0.0, 0.0)

    @property
    def has_resources(self) -> bool:
        return (self._resources.has_resources or self._target.has_resources or self._backdrop.has_resources
                or self._stream.has_resources)

    def settle_backdrop(self, backdrop, now: float, blend_s: float | None = None) -> None:
        """Mirror Cubes' environment ``backdrop`` as already settled at logical time ``now`` (no fade-in): the
        Studio draws one instant of a fixture whose wallpaper the saver would have been showing for a while.
        Needs the render context current; the saver itself never calls it."""
        self._backdrop.settle(backdrop, now, blend_s)

    def _target_frame(self, frame: QuickVisualizerRenderFrame, parameters):
        """The frame the scene target covers: the item, or with overflow everything Sphere can
        draw, up to the whole window (3D + frameless: not contained to its frame)."""
        if not bool(parameters["sphere_allow_overflow"]):
            return frame
        return reach_item_frame(frame, sphere_reach(frame.snapshot.presentation, parameters))

    def prepare_step(self, frame: QuickVisualizerRenderFrame) -> bool:
        """One unit of what a first visible frame would otherwise compile or build (a program, the
        voxel mesh, the scene target), on a hidden reveal frame; True once nothing is left."""
        parameters = frame.snapshot.logical.mode_state.parameters
        samples = sphere_samples(parameters)
        r = self._resources
        if not warm_programs([*((r, *program) for program in _PROGRAMS),
                              *((r, *program) for program in scene_target_programs(samples, False, False,
                                                                                   overlay=True))]):
            return False
        if not r.has_mesh("voxels"):
            self._initialize()
            return False
        if not self._stream.warm():
            return False
        if not self._target.warm(item_pixel_rect(self._target_frame(frame, parameters))[2:], samples, overlay=True):
            return False
        if sphere_mirror(parameters) > 0.0:
            return self._backdrop.warm(parameter(parameters, "backdrop"))
        return True

    @staticmethod
    def _particle_cohort_values(cohorts) -> dict[str, object]:
        """Pack at most four immutable Sphere travel cohorts for hero and shadow."""

        items = tuple(cohorts[:_PARTICLE_COHORT_COUNT])
        progress = [1.0] * _PARTICLE_COHORT_COUNT
        strength = [0.0] * _PARTICLE_COHORT_COUNT
        density = [0.0] * _PARTICLE_COHORT_COUNT
        velocity = [0.0] * _PARTICLE_COHORT_COUNT
        bounce = [0.0] * _PARTICLE_COHORT_COUNT
        section = [0] * _PARTICLE_COHORT_COUNT
        lane = [0] * _PARTICLE_COHORT_COUNT
        outtake = [0] * _PARTICLE_COHORT_COUNT
        for index, cohort in enumerate(items):
            progress[index] = max(0.0, min(1.0, float(cohort.progress)))
            strength[index] = max(0.0, min(1.0, float(cohort.strength)))
            density[index] = max(0.0, min(1.0, float(cohort.density)))
            velocity[index] = max(0.0, min(1.0, float(cohort.velocity_accent)))
            bounce[index] = max(0.0, min(1.0, float(cohort.vocal_bounce)))
            section[index] = int(cohort.section) & 3
            lane[index] = int(cohort.lane) & 3
            outtake[index] = 1 if bool(cohort.outtake) else 0
        return {
            "uCohortCount": len(items),
            "uCohortProgress": tuple(progress),
            "uCohortStrength": tuple(strength),
            "uCohortDensity": tuple(density),
            "uCohortVelocity": tuple(velocity),
            "uCohortBounce": tuple(bounce),
            "uCohortSection": tuple(section),
            "uCohortLane": tuple(lane),
            "uCohortOuttake": tuple(outtake),
        }

    def _voxel_transform_values(
        self,
        frame: QuickVisualizerRenderFrame,
        *,
        state: SphereFrame,
        parameters,
        section_drives: np.ndarray,
        fade_incoming: bool,
        projection_offset: tuple[float, float] = (0.0, 0.0),
        projection_scale: float = 1.0,
        voxel_scale: float = 1.0,
        render_pass: int = 0,
    ) -> dict[str, object]:
        """Pack the one Sphere geometry transform contract for hero or shadow.

        Both programs compile the same vertex source. Keeping every authored
        rotation/deformation/cohort/projection input in this one uploader prevents
        the projected shadow from becoming a second approximation of Sphere motion.
        """

        presentation = frame.snapshot.presentation
        values = {"uMatrix": tuple(frame.matrix_values)}
        values["uGeometry"] = sphere_pixel_geometry(presentation)
        values["uItemSize"] = tuple(float(v) for v in frame.logical_size)
        values["uViewPose"] = (float(parameters.get("sphere_turn", 0.0)) * math.pi,
                               float(parameters.get("sphere_tilt", 0.0)) * (math.pi / 2.0))
        values["uSectionDrives"] = tuple(section_drives)
        values["uFragmentStrength"] = float(parameters["sphere_fragment_strength"])
        values["uParticleDistance"] = float(parameters["sphere_particle_distance"])
        values["uParticleAmount"] = float(parameters["sphere_particle_amount"])
        values["uPerspectiveStrength"] = float(parameters["sphere_perspective_strength"])
        values["uRotationPhase"] = state.rotation_phase
        values['uSpinMode'] = {
            'Default': 0, 'Reverse': 1, 'Y Clockwise': 2, 'Y Counterclockwise': 3
        }[str(parameters['sphere_spin_direction'])]
        values["uSizePulse"] = state.size_pulse
        values["uTracerDrive"] = state.tracer_drive
        values["uTracerPhase"] = state.tracer_phase
        values["uVoxelSizeVariation"] = float(parameters["sphere_voxel_size_variation"])
        values["uProjectionOffset"] = projection_offset
        values["uProjectionScale"] = float(projection_scale)
        values["uVoxelScale"] = float(voxel_scale)
        values["uFadeIncoming"] = 1 if fade_incoming else 0
        values["uIncomingDrive"] = float(state.incoming_drive)
        values["uIncomingDensity"] = float(state.incoming_density)
        values["uIncomingSection"] = int(state.incoming_section)
        values["uIncomingPreviousSection"] = int(state.incoming_previous_section)
        values["uIncomingBlend"] = float(state.incoming_blend)
        values.update(self._particle_cohort_values(state.particle_cohorts))
        values["uRenderPass"] = int(render_pass)

        return values

    def render(self, frame: QuickVisualizerRenderFrame) -> None:
        state = frame.snapshot.logical.mode_state
        if not isinstance(state, SphereFrame):
            raise TypeError("Sphere voxel renderer received another mode frame")
        if not self._program:
            self._initialize()

        parameters = state.parameters
        if parameters != self._parameters:
            direction = ShadowDirection(parameters["sphere_light_direction"])
            x, y = shadow_direction_signs(direction)
            length = math.sqrt(x * x + y * y + 2.25)
            self._light = (x / length, -y / length, 1.5 / length)
            self._light_xy = (float(x), float(y))
            self._parameters = parameters
            if is_viz_diagnostics_enabled():
                logger.debug(
                    "[SPHERE_RENDER] fill_rgba=%s edge_rgba=%s tracer_rgba=%s "
                    "edge_weight=%.2f voxel_var=%.2f depth=%s/%.2f "
                    "toon=%s tracer=%s gloss=%.3f specular=%.3f "
                    "shadow=%s op=%.2f soft=%.2f dist=%.2f size=%.2f "
                    "rainbow=%s/%s/%s light=%s",
                    parameters["sphere_fill_color"],
                    parameters["sphere_edge_color"],
                    parameters["sphere_tracer_color"],
                    float(parameters["sphere_edge_weight"]),
                    float(parameters["sphere_voxel_size_variation"]),
                    bool(parameters["sphere_depth_shading_enabled"]),
                    float(parameters["sphere_depth_shading_strength"]),
                    bool(parameters["sphere_cel_shading"]),
                    bool(parameters["sphere_light_tracer_enabled"]),
                    float(parameters["sphere_gloss"]),
                    float(parameters["sphere_specular"]),
                    bool(parameters["sphere_shadow_enabled"]),
                    float(parameters["sphere_shadow_opacity"]),
                    float(parameters["sphere_shadow_softness"]),
                    float(parameters["sphere_shadow_distance"]),
                    float(parameters["sphere_shadow_size"]),
                    bool(parameters["sphere_taste_the_rainbow_enabled"]),
                    bool(parameters["sphere_taste_the_rainbow_surfaces"]),
                    bool(parameters["sphere_taste_the_rainbow_edges"]),
                    parameters["sphere_light_direction"],
                )

        count = min(_SPHERE_SECTION_COUNT, len(state.section_drives))
        section_drives = np.zeros(_SPHERE_SECTION_COUNT, dtype=np.float32)
        if count:
            section_drives[:count] = np.asarray(
                [max(0.0, min(1.0, float(value))) for value in state.section_drives[:count]],
                dtype=np.float32,
            )

        presentation = frame.snapshot.presentation
        fade_incoming = bool(parameters["sphere_fade_incoming_blocks"])
        cel_shading = bool(parameters["sphere_cel_shading"])
        samples = sphere_samples(parameters)
        target_frame = self._target_frame(frame, parameters)
        origin = item_pixel_rect(target_frame)
        if min(origin[2:]) <= 0:
            return
        # The host fences blending, culling and depth enables, the depth mask, program, VAO and
        # viewport; the scene target hands back framebuffers, viewport and scissor. Sphere also
        # sets the winding, culled face and depth test, so it hands those back itself.
        mirror = sphere_mirror(parameters)
        backdrop, previous, blend = 0, 0, 1.0
        if mirror > 0.0:
            # The displayed wallpaper, crossfading from the last one (or in from none).
            backdrop, previous, blend = self._backdrop.textures(parameter(parameters, "backdrop"),
                                                                frame.snapshot.logical.logical_timestamp,
                                                                parameter(parameters, "backdrop_blend_s"))
            if not previous:
                previous, mirror = backdrop, mirror * blend
        elif self._backdrop.has_resources:
            self._backdrop.release()                                # Mirror Cubes off: hold nothing
        values = self._voxel_transform_values(
            frame, state=state, parameters=parameters,
            section_drives=section_drives, fade_incoming=fade_incoming,
        )
        rainbow_enabled = bool(parameters["sphere_taste_the_rainbow_enabled"])
        vx, vy, vw, vh = frame.viewport
        values.update({
            "uLight": self._light,
            "uGloss": float(parameters["sphere_gloss"]),
            "uSpecular": float(parameters["sphere_specular"]),
            "uFillColor": tuple(float(v) / 255.0 for v in parameters["sphere_fill_color"]),
            "uEdgeColor": tuple(float(v) / 255.0 for v in parameters["sphere_edge_color"]),
            "uTracerColor": sphere_tracer_color_rgba(parameters["sphere_tracer_color"]),
            "uEdgeWeight": float(parameters["sphere_edge_weight"]),
            "uDepthShading": float(parameters["sphere_depth_shading_strength"]) if bool(parameters["sphere_depth_shading_enabled"]) else 0.0,
            # The content fade alone: the render owner has already folded the scene opacity into it
            # (render_contract.scene_faded_snapshot), so multiplying scene_fade in again squared it.
            "uFade": presentation.content_fade,
            "uCelShading": 1 if cel_shading else 0,
            "uRainbowSurfaces": 1 if rainbow_enabled and bool(parameters["sphere_taste_the_rainbow_surfaces"]) else 0,
            "uRainbowEdges": 1 if rainbow_enabled and bool(parameters["sphere_taste_the_rainbow_edges"]) else 0,
            "uRainbowPhase": math.fmod(max(0.0, float(frame.snapshot.logical.logical_timestamp)) * float(parameters["sphere_taste_the_rainbow_speed"]), 1.0),
            "uRainbowExtent": float(parameters["sphere_taste_the_rainbow_extent"]),
            "uMirror": mirror,
            "uBackdropMap": (origin[0] - vx, origin[1] - vy, vw, vh),
            "uBackdropBlend": blend if previous != backdrop else 1.0,
            "uShadowColor": (0.0, 0.0, 0.0, 0.0),
            "uLayerAlpha": 1.0,
        })
        has_outtake = fade_incoming and any(cohort.outtake for cohort in state.particle_cohorts)
        front_face = gl_query.get_int(gl.GL_FRONT_FACE)
        cull_face = gl_query.get_int(gl.GL_CULL_FACE_MODE)
        depth_function = gl_query.get_int(gl.GL_DEPTH_FUNC)
        try:
            # Sphere's own colour + depth target (cleared by the scope): the projected shadow's
            # depth is a silhouette mask, cleared again before the hero so it cannot occlude it.
            # The content fade stays per fragment (uFade), as Sphere has always drawn it. The block is
            # packed once the scope has allocated the target (its size is the frame's uTargetSize).
            with self._target.scope(target_frame, samples, self._resources, overlay=1.0), (
                self._packed_frame(values, bind=not has_outtake)
            ) as packed:
                gl.glEnable(gl.GL_DEPTH_TEST)
                gl.glDepthMask(gl.GL_TRUE)
                gl.glDepthFunc(gl.GL_LESS)
                shadow_drawn = self._draw_scene_shadow(
                    frame,
                    state=state,
                    parameters=parameters,
                    packed=packed,
                    fade_incoming=fade_incoming,
                )
                if shadow_drawn:
                    gl.glClear(gl.GL_DEPTH_BUFFER_BIT)

                gl.glUseProgram(self._program)
                if backdrop:
                    gl.glBindTextures(1, 2, (backdrop, previous))

                # Without outtake, base + two shadow layers + hero fit one
                # canonical hold, so save/restore its indexed binding once.
                # Outtake adds a draw per layer and uses bounded per-layer holds.
                with self._frame_block.bound(packed) if has_outtake else nullcontext():
                    if shadow_drawn and not has_outtake:
                        self._frame_block.update_packed(packed)
                    gl.glEnable(gl.GL_CULL_FACE)
                    gl.glCullFace(gl.GL_BACK)
                    gl.glFrontFace(_winding(frame.matrix_values))
                    gl.glEnable(gl.GL_BLEND)
                    gl.glBlendFuncSeparate(
                        gl.GL_SRC_ALPHA,
                        gl.GL_ONE_MINUS_SRC_ALPHA,
                        gl.GL_ONE,
                        gl.GL_ONE_MINUS_SRC_ALPHA,
                    )
                    gl.glBindVertexArray(self._vao)
                    gl.glDrawArraysInstanced(
                        gl.GL_TRIANGLES,
                        0,
                        self._vertex_count,
                        self._instance_count,
                    )

                    # Outtake source voxels are an optional second draw of the same static
                    # instance buffer. The first pass rendered the canonical replacement
                    # fade; this overlay moves only departing cohort members outward and
                    # fades them away. No extra geometry owner or per-voxel Python state.
                    if has_outtake:
                        self._frame_block.update_fields({"uRenderPass": 1})
                        gl.glDepthMask(gl.GL_FALSE)
                        gl.glDrawArraysInstanced(
                            gl.GL_TRIANGLES,
                            0,
                            self._vertex_count,
                            self._instance_count,
                        )
                # The composite quad must not be culled.
                gl.glDisable(gl.GL_CULL_FACE)
        finally:
            gl.glFrontFace(front_face)
            gl.glCullFace(cull_face)
            gl.glDepthFunc(depth_function)

    @contextmanager
    def _packed_frame(self, values: dict, *, bind: bool):
        """The frame block packed for the open scope's target (``uTargetSize``: its allocation, the pixel space the
        fragment's ``fragPixel`` reads), bound for the enclosed draws when ``bind``; yields the packed bytes."""
        allocation = self._target.allocation
        values["uTargetSize"] = (float(allocation[0]), float(allocation[1]))
        packed = _SPHERE_FRAME_BLOCK.pack(values)
        if not bind:
            yield packed
            return
        with self._frame_block.bound(packed):
            yield packed

    def _draw_scene_shadow(
        self,
        frame: QuickVisualizerRenderFrame,
        *,
        state: SphereFrame,
        parameters,
        packed: bytes,
        fade_incoming: bool,
    ) -> bool:
        """Draw a flat-colour projection of the actual Sphere voxel geometry.

        The shadow program compiles the exact hero vertex shader and therefore
        follows rigid rotation, local tracer turns, fragmentation, size pulse and
        detached intake/outtake cohorts. Its fragment shader owns no lighting or
        edge/material semantics. Depth is used only as a temporary silhouette mask
        so overlapping cube faces do not compound alpha into an opaque centre.
        """

        presentation = frame.snapshot.presentation
        style = presentation.shell_style
        if not bool(parameters["sphere_shadow_enabled"]) or not self._shadow_program:
            return False

        _, _, radius = sphere_pixel_geometry(presentation)
        light_x, light_y = self._light_xy
        distance = float(parameters["sphere_shadow_distance"])
        shadow_offset = (
            -light_x * radius * (0.34 + float(state.size_pulse) * 0.55) * distance,
            -light_y * radius * (0.34 + float(state.size_pulse) * 0.55) * distance,
        )
        raw = style["shadow_color"]
        rgba = tuple(max(0.0, min(1.0, float(channel) / 255.0)) for channel in raw)
        alpha = rgba[3] * (0.28 + min(0.16, float(state.size_pulse) * 1.6))
        alpha *= float(parameters["sphere_shadow_opacity"])
        alpha = max(0.0, min(1.0, alpha))
        if alpha <= 0.0:
            return False

        gl.glUseProgram(self._shadow_program)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_TRUE)
        gl.glDepthFunc(gl.GL_LESS)
        gl.glEnable(gl.GL_CULL_FACE)
        gl.glCullFace(gl.GL_BACK)
        gl.glFrontFace(_winding(frame.matrix_values))
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFuncSeparate(
            gl.GL_SRC_ALPHA,
            gl.GL_ONE_MINUS_SRC_ALPHA,
            gl.GL_ONE,
            gl.GL_ONE_MINUS_SRC_ALPHA,
        )
        gl.glBindVertexArray(self._vao)

        has_outtake = fade_incoming and any(
            cohort.outtake for cohort in state.particle_cohorts
        )
        shadow_size = float(parameters["sphere_shadow_size"])
        softness = float(parameters["sphere_shadow_softness"])
        softness_norm = max(0.0, min(1.0, softness / 0.45))

        def draw_layer(*, voxel_scale: float, layer_alpha: float) -> None:
            layer_values = _SPHERE_FRAME_BLOCK.patch(packed, {
                "uShadowColor": (rgba[0], rgba[1], rgba[2], alpha),
                "uProjectionOffset": shadow_offset,
                "uProjectionScale": shadow_size,
                "uVoxelScale": voxel_scale,
                "uLayerAlpha": float(layer_alpha),
            })
            with self._frame_block.bound(layer_values) if has_outtake else nullcontext():
                if not has_outtake:
                    self._frame_block.update_packed(layer_values)
                gl.glDrawArraysInstanced(
                    gl.GL_TRIANGLES, 0, self._vertex_count, self._instance_count
                )
                if has_outtake:
                    self._frame_block.update_fields({"uRenderPass": 1})
                    gl.glDrawArraysInstanced(
                        gl.GL_TRIANGLES, 0, self._vertex_count, self._instance_count
                    )

        if softness_norm > 0.001:
            # One cheap expanded layer approximates softness without allocating an
            # offscreen mask/blur texture. Clear depth before the core silhouette
            # so the expanded geometry cannot occlude it.
            draw_layer(
                voxel_scale=1.0 + 0.12 * softness_norm,
                layer_alpha=0.32 * softness_norm,
            )
            gl.glClear(gl.GL_DEPTH_BUFFER_BIT)

        draw_layer(voxel_scale=1.0, layer_alpha=1.0)
        return True

    def _initialize(self) -> None:
        """Compile both programs and build the voxel mesh through the shared owner (a prepared
        reveal has already done each unit; the first frame then finds them)."""
        r = self._resources
        try:
            self._program = r.program("hero", _VERTEX_SOURCE, _FRAGMENT_SOURCE)
            self._shadow_program = r.program("shadow", _SHADOW_VERTEX_SOURCE, _SHADOW_FRAGMENT_SOURCE)
            self._frame_block.attach(self._program)
            self._frame_block.attach(self._shadow_program)
            mesh = build_voxel_cube_mesh()
            instances = build_voxel_shell_instances()
            self._vao, self._vertex_count = r.mesh("voxels", mesh.tobytes(), _MESH_ATTRIBUTES,
                                                   instances=instances.tobytes(),
                                                   instance_attributes=_INSTANCE_ATTRIBUTES)
            self._instance_count = len(instances) // VOXEL_INSTANCE_STRIDE_FLOATS
        except Exception:
            self.release_resources()
            raise

    def release_resources(self) -> None:
        errors: list[str] = []
        for release in (self._target.release, self._backdrop.release, self._resources.release_resources,
                        self._frame_block.release, self._stream.release):
            try:
                release()
            except Exception as exc:
                errors.append(str(exc))
        if errors:
            raise RuntimeError("Quick Sphere voxel cleanup incomplete: " + " | ".join(errors))
        self._program = self._shadow_program = self._vao = 0
        self._vertex_count = 0
        self._instance_count = 0
        self._parameters = None


def create_visualizer_renderer() -> QuickSphereVoxelRenderer:
    return QuickSphereVoxelRenderer()


__all__ = [
    "QuickSphereVoxelRenderer",
    "SPHERE_RADIUS_FRACTION",
    "create_visualizer_renderer",
    "sphere_mirror",
    "sphere_pixel_geometry",
    "sphere_reach",
    "sphere_samples",
]
