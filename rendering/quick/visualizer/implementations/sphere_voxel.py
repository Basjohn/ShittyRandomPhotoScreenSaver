"""The Voxel Sphere's terms and shader sources, as the native route draws it.

The native generic mode draws the block shell (``rendering/native/sphere_*``): one cube mesh instanced over a stepped
shell (``sphere_voxel_geometry``), deformed entirely in the vertex shader from the immutable authored Sphere snapshot.
This module holds what the route, the engine and the Settings envelope read: the geometry, the reach and the frame the
scene target covers, the tracer colour, the cohort values, and the GLSL the native packs are baked from.
"""
from __future__ import annotations

import math

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.scene3d import (
    SCENE3D_FRAME_BLOCK_BINDING, SCENE3D_GLSL, SCENE3D_SPHERE_CAMERA_DISTANCE, SCENE3D_SPHERE_CAMERA_GLSL,
    Scene3DBlockLayout, scene3d_detail, scene_samples, scene3d_sphere_projected_radius,
)
from rendering.quick.scene3d.frame import reach_item_frame
from widgets.spotify_visualizer.sphere_zones import (
    BLOCK_GROWTH, CREST_DEEPER, CREST_LIGHT, CREST_VOICE, CREST_VOICE_FROM, CREST_VOICE_FULL, FADED_SIZE, FADED_SOLID,
    FLOW_FAR, FLOW_NEAR, FLOW_REACH, GLINT_BLOCKS, INTAKE_LEAVE, MOUND_FOLLOW, MOUND_GROWTH, MOUND_HEIGHT, MOUND_POWER, MOUND_REACH,
    MOUND_RISE, MOUND_ROOT, MOUND_ROOT_MOST, ROOM_FACING, ROOM_FREE, ROOM_LEAST, ROOM_MARGIN, ROOM_NEAR, ROOM_OWN, THROW_FAR, THROW_FROM,
    THROW_FULL, THROW_SHARE, VOICE_LEAN, VOICE_WARM, VOICE_ZONES, ZONE_COUNT, zone_table_glsl,
)

from ..implementation_values import parameter
from .sphere_voxel_geometry import VOXEL_HALF_EXTENT, VOXEL_SHELL_RADIUS


# The block shell is intentionally given headroom for authored whole-body pulse
# and radial block extrusion.  This is a new representation, not a compressed
# copy of the rejected smooth-sphere silhouette.
SPHERE_RADIUS_FRACTION = 0.215

_PARTICLE_COHORT_COUNT = 4

# The accepted tracer predates a user-facing colour swatch and was authored as
# literal shader floats.  Preserve that exact baseline for the canonical 8-bit
# swatch instead of introducing a tiny 242/255, 194/255 round-trip shift.
_TRACER_BASE_RGBA_U8 = (255, 242, 194, 255)
_TRACER_BASE_RGBA = (1.0, 0.95, 0.76, 1.0)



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
    fraction = (SPHERE_EXPANDED_RADIUS_FRACTION
                if getattr(presentation, "expanded_display", False) else SPHERE_RADIUS_FRACTION)
    radius = min(width, height) * fraction
    return x - outer_x + width * 0.5, y - outer_y + height * 0.5, radius


# The size pulse's ceiling (the runtime's growth cap at the highest Size Response): the reach is
# computed at it, so the scene target is stable for a given set of settings, never resized by music.
SPHERE_MAX_SIZE_PULSE = 0.609


def _body_bound(size_pulse: float) -> float:
    """The farthest corner of the body at ``size_pulse``, in shell radii."""
    return ((VOXEL_SHELL_RADIUS + 0.25) / VOXEL_SHELL_RADIUS * (1.0 + size_pulse)
            + math.sqrt(3.0) * VOXEL_HALF_EXTENT * 1.09 * (1.0 + BLOCK_GROWTH * size_pulse))


# Expanded sizes the body so that at this pulse (loud music) it takes 0.64 of the fitted height; the few loudest
# moments grow into the room left, still inside the frame.
_SPHERE_EXPANDED_PULSE = 0.42
SPHERE_EXPANDED_RADIUS_FRACTION = (0.8 * 0.8) * 0.48 / scene3d_sphere_projected_radius(
    _body_bound(_SPHERE_EXPANDED_PULSE))


def sphere_reach(presentation, parameters) -> tuple[float, float, float, float]:
    """The item-local (left, top, right, bottom) bounds of everything Sphere can draw: the shell,
    its farthest fragment or particle travel and, with the shadow on, the offset silhouette."""
    cx, cy, radius = sphere_pixel_geometry(presentation)
    # A mound, the ball's own growth under it and a thrown block's way, eased at this end (easedTravel).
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


def sphere_room(presentation, parameters, frame) -> tuple[float, float, float, float]:
    """How far the picture goes on past the ball's middle, (left, top, right, bottom) in shell radii: to the card's
    edge, or with overflow as far as the scene target and the window go (``frame``: the drawn card's in the window)."""
    cx, cy, radius = sphere_pixel_geometry(presentation)
    width, height = frame.logical_size
    bounds = (0.0, 0.0, width, height)
    if bool(parameters["sphere_allow_overflow"]):
        m = frame.matrix_values
        left, top = -(m[12] + 1.0) / m[0], (1.0 - m[13]) / m[5]             # the window's corner from the card's
        reach = sphere_reach(presentation, parameters)
        bounds = (max(reach[0], left), max(reach[1], top),
                  min(reach[2], left + 2.0 / m[0]), min(reach[3], top - 2.0 / m[5]))
    return tuple(max(0.0, side) / max(radius, 1.0e-6)
                 for side in (cx - bounds[0], cy - bounds[1], bounds[2] - cx, bounds[3] - cy))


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
    ('uSectionDrives', f'float[{ZONE_COUNT}]'),
    ('uFragmentStrength', 'float'),
    ('uParticleDistance', 'float'),
    ('uParticleAmount', 'float'),
    ('uPerspectiveStrength', 'float'),
    ('uRoom', 'vec4'),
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
    ('uInnerGlow', 'float'),
    ('uEdgeGlints', 'float'),
    ('uBodyLight', 'float'),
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
flat out vec4 vMusicLight;      // the voice here, the voice everywhere, the highs' glint, how far this block is out
flat out vec2 vCrest;           // how high the mound stands here, and the voice's share of it
flat out vec3 vEdgeStretch;     // how much longer than wide this block is, along each of its axes
flat out vec3 vVoiceHue;        // the voice's own colour against this preset's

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

{zone_table_glsl()}

vec2 moundField(vec3 direction) {{
    // How high the shell stands here: each place is a dome with its peak in its own middle, and where
    // domes meet the higher one leads (a 4-norm: no seam between them, no sum of them). x: every place's,
    // y: the voice's places alone.
    vec2 height = vec2(0.0);
    for (int i = 0; i < {ZONE_COUNT}; ++i) {{
        vec3 apart = direction - zoneDirections[i];
        float flank = max(0.0, 1.0 - sqrt(dot(apart, apart)) / {MOUND_REACH:.9f});
        float stands = pow(clamp(uSectionDrives[i], 0.0, 1.0), {MOUND_RISE:.9f}) * pow(flank, {MOUND_POWER:.9f});
        stands *= stands;
        stands *= stands;
        height += vec2(stands, stands * zoneLight[i].x);
    }}
    return min(sqrt(sqrt(height)), vec2(1.0));
}}

vec3 pureHue(float hue) {{
    return clamp(abs(fract(hue + vec3(0.0, 0.6666667, 0.3333333)) * 6.0 - 3.0) - 1.0, 0.0, 1.0);
}}

vec3 voiceHue() {{
    // The voice sings in the hue opposite the body's, leaned towards the warm side and pure: against any palette it is
    // the one saturated colour, and one colour over the whole ball. A body without a hue of its own (white, grey,
    // black) is answered in amber.
    float body = uRainbowPhase + 0.5 * uRainbowExtent, own = 1.0;
    if (uRainbowSurfaces == 0) {{
        vec3 fill = uFillColor.rgb;
        float most = max(fill.r, max(fill.g, fill.b)), span = most - min(fill.r, min(fill.g, fill.b));
        float over = max(span, 1.0e-4);
        body = (most == fill.r ? (fill.g - fill.b) / over
              : most == fill.g ? 2.0 + (fill.b - fill.r) / over : 4.0 + (fill.r - fill.g) / over) / 6.0;
        own = smoothstep(0.02, 0.06, span / max(most, 1.0e-4));
    }}
    float hue = body + 0.5;
    hue += {VOICE_LEAN:.9f} * sin(6.2831853 * ({VOICE_WARM:.9f} - hue));       // no jump as a rainbow drifts
    return mix(pureHue({VOICE_WARM:.9f}), pureHue(hue), own);
}}

vec2 musicLight() {{
    // What each part of the music lights beside its own place (both 0 with the three lights off): the singing
    // anywhere (the core), and the highs. Every one of the highs' places has its own few blocks, scattered
    // over the whole shell; they flash as it strikes and fade as it goes home.
    float core = 0.0, glint = 0.0;
    for (int i = 0; i < {ZONE_COUNT}; ++i) {{
        float drive = clamp(uSectionDrives[i], 0.0, 1.0);
        core += drive * zoneLight[i].x;
        float own = fract(aInstanceSeed * 91.7 + float(i) * 0.618034);
        glint = max(glint, drive * zoneLight[i].y * step({1.0 - GLINT_BLOCKS:.9f}, own));
    }}
    return vec2(core / {VOICE_ZONES:.1f}, glint);
}}

float stableFlowSelection(vec3 direction, int zone, int lane, float densityScale) {{
    // Every cohort reuses the same stable per-voxel rank. Event identity never
    // re-hashes the foundational population: the zone its sound struck only
    // admits more of the voxels around it, a few come from everywhere.
    int quadrant = (direction.x < 0.0 ? 1 : 0) | (direction.y < 0.0 ? 2 : 0);
    vec3 struck = zoneDirections[clamp(zone, 0, {ZONE_COUNT - 1})];
    float near = smoothstep({FLOW_REACH[0]:.9f}, {FLOW_REACH[1]:.9f}, dot(direction, struck));
    float admission = mix({FLOW_FAR:.9f}, {FLOW_NEAR:.9f}, near);
    admission *= clamp(densityScale, 0.0, 1.0);
    admission = clamp(admission * clamp(uParticleAmount, 0.25, 1.75), 0.0, 1.0);
    float pick = fract(
        aInstanceSeed * 19.371
        + float(quadrant) * 0.271
        + 0.137
    );
    float selected = step(1.0 - admission, pick);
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

    for (int i = 0; i < 4; ++i) {{
        if (i >= uCohortCount) break;
        float strength = clamp(uCohortStrength[i], 0.0, 1.0);
        if (strength <= 0.001) continue;
        float selected = stableFlowSelection(
            direction, uCohortSection[i], uCohortLane[i], uCohortDensity[i]
        );
        if (selected <= 0.001) continue;
        // A block travels whole or not at all: its fade takes no share of the selection, so none
        // slides outward while it still shows in its slot.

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
            outtakeAlpha = max(outtakeAlpha, sourceFade);
            float replacementFade = smoothstep(0.08, 0.72, travel);
            baseAlpha = min(baseAlpha, replacementFade);
        }} else {{
            // Intake: the actual shell voxel begins detached and returns to its
            // own canonical slot. Vocal-owned cohorts retain a small late-flight
            // outward recoil before the final settle.
            float recoilX = (progress - 0.70) / 0.115;
            float recoil = 0.15 * clamp(uCohortBounce[i], 0.0, 1.0)
                         * exp(-recoilX * recoilX);
            float remaining = clamp(1.0 - travel + recoil, 0.0, 1.20);
            // The voxel first fades out of its own slot, then arrives from outside:
            // it never blinks off the shell (its jump outward happens unseen).
            bool leaving = progress < {INTAKE_LEAVE:.9f};
            intakeRadial = max(intakeRadial, leaving ? 0.0 : selected * strength * remaining);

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
            arrival = leaving
                ? 1.0 - smoothstep(0.0, {INTAKE_LEAVE:.9f}, progress)
                : arrival * smoothstep({INTAKE_LEAVE:.9f}, {2.0 * INTAKE_LEAVE:.9f}, progress);
            baseAlpha = min(baseAlpha, arrival);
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

float easedTravel(float travel, float body, vec3 toward) {{
    // Outward travel eases off before the picture's edge, and a block coming at the
    // camera stops short of filling it. The room is the block's own way there: it
    // changes only as slowly as the ball grows and turns, round (an ellipse in the picture)
    // and a little its own, so blocks never line up at it. Inward travel is free.
    if (travel <= 0.0) return travel;
    float near = uPerspectiveStrength / {SCENE3D_SPHERE_CAMERA_DISTANCE:.9f};
    vec2 side = vec2(toward.x > 0.0 ? uRoom.z : uRoom.x, toward.y > 0.0 ? uRoom.y : uRoom.w)
              - {ROOM_MARGIN:.9f};
    float edge = 1.0 / max(length(toward.xy / max(side, vec2(1.0e-3))) + toward.z * near, 1.0e-3);
    float room = mix({ROOM_OWN:.9f}, 1.0, aInstanceSeed) * edge - body;
    room = min(room, mix(8.0, {ROOM_NEAR:.9f},
                         uPerspectiveStrength * smoothstep({ROOM_FACING[0]:.9f}, {ROOM_FACING[1]:.9f}, toward.z)));
    room = max(room, {ROOM_LEAST:.9f});
    float free = {ROOM_FREE:.9f} * room;
    return travel <= free ? travel : free + (room - free) * (1.0 - exp((free - travel) / (room - free)));
}}

void main() {{
    vec3 direction = normalize(aInstanceCenter);
    vec2 mound = moundField(direction);
    // The shell's calmer patches follow their dome a little lower: a texture on it, never a hole in it.
    float radial = mound.x * ({MOUND_HEIGHT:.9f} * uFragmentStrength)
                 * (aRadialPolarity > 0.0 ? 1.0 : {MOUND_FOLLOW:.9f});
    float rooted = radial;
    // The hardest hits throw a few of their own blocks clear for as long as the blow stands.
    float thrown = step({1.0 - THROW_SHARE:.9f}, fract(aInstanceSeed * 31.417 + 0.271))
                 * smoothstep({THROW_FROM:.9f}, {THROW_FULL:.9f}, mound.y < mound.x * 0.98 ? mound.x : 0.0);
    radial += thrown * ({THROW_FAR:.9f} * uFragmentStrength);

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
    mat3 turn = rotation();
    vec3 toward = sceneCameraSpace(turn * direction, vec4(1.0, 1.0, 0.0, 0.0),
                                   vec4(uViewPose.y, uViewPose.x, 0.0, 0.0));
    radial = easedTravel(radial, length(aInstanceCenter) * bodyScale, toward);
    vec3 center = aInstanceCenter * bodyScale + direction * radial;

    float seedVariation = (aInstanceSeed - 0.5) * 0.18 * uVoxelSizeVariation;
    float blockGrowth = 1.0 + {BLOCK_GROWTH:.9f} * uSizePulse;
    float halfExtent = {VOXEL_HALF_EXTENT:.9f}
                     * max(0.58, 1.0 + seedVariation)
                     * blockGrowth * (1.0 + {MOUND_GROWTH:.9f} * clamp(rooted, 0.0, 1.0))
                     // A fading block shrinks with its fade: no large pale one drifts by itself.
                     * mix({FADED_SIZE:.9f}, 1.0, clamp(arrivalFade, 0.0, 1.0));
    float extent = halfExtent * uVoxelScale;
    // A block on its way is only itself.
    rooted = min({2.0 * MOUND_ROOT_MOST:.9f} * extent, {MOUND_ROOT:.9f} * max(0.0, min(rooted, radial)))
           * step(thrown, 0.0) * smoothstep(0.5, 1.0, arrivalFade);
    arrivalFade = clamp(arrivalFade / {FADED_SOLID:.9f}, 0.0, 1.0);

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

    vec3 turnedCenter = turn * center;
    // A lifted block reaches back a little towards the ball along the lattice axis nearest to its direction: only its inner
    // face moves, so it stays a straight block with its own faces, normals and bevels.
    vec3 facing = abs(direction);
    vec3 axis = facing.x >= facing.y && facing.x >= facing.z ? vec3(sign(direction.x), 0.0, 0.0)
              : facing.y >= facing.z ? vec3(0.0, sign(direction.y), 0.0) : vec3(0.0, 0.0, sign(direction.z));
    vEdgeStretch = 1.0 + abs(axis) * (0.5 * rooted / extent);
    vec3 cube = aPosition * extent - axis * (dot(aPosition, axis) < 0.0 ? rooted : 0.0);
    vec3 turnedPosition = turnedCenter + turn * (localTurn * cube);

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
    vCrest = mound;
    vVoiceHue = voiceHue();
    vMusicLight = vec4(0.0);
    if (uInnerGlow > 0.0 || uEdgeGlints > 0.0 || uBodyLight > 0.0) {{
        vMusicLight = vec4(mound.y, musicLight(), max(radial, 0.0));
    }}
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

_FRAGMENT_SOURCE = "#version 460 core\n" + _SPHERE_FRAME_BLOCK.glsl(SCENE3D_FRAME_BLOCK_BINDING) + f"""
const float CREST_LIGHT = {CREST_LIGHT:.9f};
const float CREST_VOICE = {CREST_VOICE:.9f};
const float CREST_VOICE_FROM = {CREST_VOICE_FROM:.9f};
const float CREST_VOICE_FULL = {CREST_VOICE_FULL:.9f};
const float CREST_DEEPER = {CREST_DEEPER:.9f};
""" + """
in vec3 vScreenCenter;
in vec3 vLocalPosition;
in vec3 vWorldLocalPosition;
flat in vec3 vLocalFaceNormal;
flat in vec3 vWorldFaceNormal;
in float vArrivalFade;
in float vTracer;
flat in float vRainbowCoordinate;
flat in float vDepthCoordinate;
flat in vec4 vMusicLight;
flat in vec2 vCrest;
flat in vec3 vEdgeStretch;
flat in vec3 vVoiceHue;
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
    // Along a block longer than wide the bevel keeps its width: counted from the end, in widths.
    vec3 fromMiddle = 1.0 - (1.0 - abs(vLocalPosition)) * vEdgeStretch;
    vec2 faceUV = absLocalFace.x > 0.5
                ? fromMiddle.yz
                : (absLocalFace.y > 0.5 ? fromMiddle.xz : fromMiddle.xy);
    float edgeCoordinate = max(faceUV.x, faceUV.y);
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
    // A dome brightens towards its crest in its own hue, deeper and lighter but never paler; the voice's takes the
    // voice's own hue. It is the block's own colour, so light, edges and ink fall on it as on any other. Nothing of it
    // is there at rest.
    float crest = clamp(vCrest.x, 0.0, 1.0);
    float sungCrest = CREST_VOICE * smoothstep(CREST_VOICE_FROM, CREST_VOICE_FULL, vCrest.y);
    base = mix(base, base * base / max(base.r, max(base.g, base.b)), CREST_DEEPER * crest);
    // Two opposite hues meet in grey: halfway the grey they share is taken out, so the way between them has a colour.
    vec3 between = mix(base, vVoiceHue, sungCrest);
    float lit = max(between.r, max(between.g, between.b));
    between -= 2.8 * sungCrest * (1.0 - sungCrest) * min(between.r, min(between.g, between.b));
    base = between * (lit / max(max(between.r, max(between.g, between.b)), 1.0e-4));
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

    color *= 1.0 + CREST_LIGHT * crest;

    // The three lights of the music (each 0: exactly the look without it). They answer with the zones' own drives and
    // the body's growth, so they come as fast as the motion and ease off with it.
    vec3 musicEmission = vec3(0.0);
    if (uInnerGlow > 0.0 || uEdgeGlints > 0.0 || uBodyLight > 0.0) {
        float away = max(length(vScreenCenter), 1.0e-4);
        vec3 inward = -vScreenCenter / away;
        float facesCore = dot(worldNormal, inward);
        // 0 at a block's outer corners, 1 at its inner ones: what lies deep between its neighbours.
        float deep = smoothstep(-0.7, 1.3, dot(vWorldLocalPosition, inward));
        float leak = max(smoothstep(0.0, 0.8, facesCore), deep * (1.0 - smoothstep(0.35, 1.0, abs(facesCore))));

        // Body Light: blocks at rest shade one another where they meet; a rim from behind the ball and the key light
        // grow with the body of the sound.
        float closed = 1.0 - smoothstep(0.05, 0.6, vMusicLight.w);
        float loud = smoothstep(0.02, 0.55, uSizePulse);
        color *= 1.0 - 0.60 * uBodyLight * deep * closed;
        color *= 1.0 + 0.45 * uBodyLight * loud * shellDiffuse;
        float outline = smoothstep(0.62, 0.98, length(vScreenCenter.xy) / away);
        float behind = clamp(0.62 - 0.45 * directional, 0.15, 1.0);
        vec3 hue = base / max(max(base.r, base.g), max(base.b, 0.001));
        float sung = vMusicLight.x;
        // Where the block glows warm the cool rim stands back: the two lights never mix to a pale one.
        musicEmission += hue * (1.0 - 0.8 * uInnerGlow * smoothstep(0.0, 0.4, sung)) * uBodyLight * outline * behind * (0.02 + 0.30 * loud);

        // Inner Glow: a warm core, tinted by the block's own colour, seen through the gaps; where the voice sings the
        // block itself warms through.
        vec3 warm = mix(hue * 0.6, vec3(1.0, 0.24, 0.025), 0.82);
        float near = 1.0 / (1.0 + 0.35 * away * away);
        musicEmission += warm * uInnerGlow
                       * (leak * near * (0.14 + 3.6 * vMusicLight.y + 2.4 * sung) + 1.3 * sung * (0.15 + 0.85 * deep));

        // Edge Glints: the highs, on the edges and corners of a few scattered blocks, without moving them.
        float corner = smoothstep(0.55, 1.0, edgeCoordinate) * (0.45 + 0.55 * smoothstep(0.55, 1.0, min(faceUV.x, faceUV.y)));
        float glint = smoothstep(0.06, 0.50, vMusicLight.z);
        musicEmission += mix(edgeColor, vec3(1.0, 0.98, 0.94), 0.72) * uEdgeGlints * glint * (1.5 * corner + 0.10);
        color += musicEmission;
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
        vec3 tint = mix(vec3(1.0), base * 1.35, max(0.25, 0.75 * sungCrest));
        vec3 highlight = vec3(1.0, 0.985, 0.95) * (glossSheen + specEnergy + edgeSheen) + musicEmission;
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

# N1.6: both programs read only the frame block (its binding stated in the source); the wallpaper samplers take the
# units 1 and 2 in the source, and the varyings their locations. Arithmetic is untouched. These texts are the native
# packs' source (``rendering/native/sphere_shaders.py``, baked by ``tools/regen_qrc.py --shaders``).
_VERTEX_SOURCE, (_FRAGMENT_SOURCE, _SHADOW_FRAGMENT_SOURCE), _ = portable_program(
    _VERTEX_SOURCE, (_FRAGMENT_SOURCE, _SHADOW_FRAGMENT_SOURCE), block="SphereVoxelPass",
    samplers={"uBackdrop": 1, "uBackdropPrevious": 2})
_SHADOW_VERTEX_SOURCE = _VERTEX_SOURCE


def sphere_target_frame(frame, parameters):
    """The frame the scene target covers: the item, or with overflow everything Sphere can
    draw, up to the whole window (3D + frameless: not contained to its frame)."""
    if not bool(parameters["sphere_allow_overflow"]):
        return frame
    return reach_item_frame(frame, sphere_reach(frame.snapshot.presentation, parameters))


def sphere_particle_cohort_values(cohorts) -> dict[str, object]:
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
        section[index] = int(cohort.section)        # the zone its sound struck (validated by the cohort)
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


__all__ = [
    "SPHERE_RADIUS_FRACTION",
    "sphere_mirror",
    "sphere_particle_cohort_values",
    "sphere_pixel_geometry",
    "sphere_reach",
    "sphere_room",
    "sphere_samples",
    "sphere_target_frame",
    "sphere_tracer_color_rgba",
]
