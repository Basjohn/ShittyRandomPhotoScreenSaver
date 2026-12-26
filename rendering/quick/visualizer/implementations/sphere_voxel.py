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
from widgets.spotify_visualizer.sphere_blocks import BLOCKS, TRACER_BLOCK_FLOATS, TRACER_OUT, VOICE_BLOCK_FLOATS
from widgets.spotify_visualizer.sphere_voxel_geometry import VOXEL_HALF_EXTENT, VOXEL_SHELL_RADIUS
from widgets.spotify_visualizer.sphere_zones import (
    BLOCK_GROWTH, FILL_STANDS, FILL_WIDTH, FLOW_CLEAR, FLOW_CORNER, FLOW_CRUMB, FLOW_HOLE, FLOW_HOMEWARD, FLOW_LATE, FLOW_LIT, FLOW_OUT, FLOW_OWN, FLOW_REACH, FLOW_SHARE, FLOW_SHRINKS, FLOW_TURNS,
    FLOW_SHADE, FLOW_STRAY, FLOW_TUMBLE, GLINT_BLOCKS,
    HIT_LIGHT, HIT_REACH, HIT_RIM, HIT_SPILL, MOUND_FOLLOW, MOUND_GROWTH, PATCH_HEIGHT, PATCH_REACH, PATCH_RISE, PATCH_TOP,
    REST_LIGHT, ROOM_FACING, ROOM_FREE, ROOM_LEAST, ROOM_MARGIN, ROOM_NEAR, ROOM_OWN, SHELL_ZONES, STRENGTH_ROOM, STRENGTH_WHOLE, VOICE_ACROSS, VOICE_CLEARER, VOICE_COOL, VOICE_HEIGHT, VOICE_PALE_ACROSS, VOICE_STANDS, VOICE_SURE, VOICE_LIGHTER, VOICE_PALE_EDGE,
    VOICE_PALE_FACE, VOICE_PALE_RAINBOW, VOICE_PLACES, VOICE_QUIETS, VOICE_REACH, VOICE_RIM, VOICE_SHOWN, VOICE_TURN, VOICE_WARM, VOICE_WHITE, VOICE_WHOLE, ZONE_COUNT,
    zone_table_glsl,
)

from ..implementation_values import parameter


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


def raises(strength: float) -> float:
    """Fragment Strength as the shader takes it: 1 at the accepted value, in proportion below it, ever less beyond."""
    strength = max(0.0, float(strength)) / STRENGTH_WHOLE
    return strength if strength <= 1.0 else 1.0 + STRENGTH_ROOM * (1.0 - math.exp((1.0 - strength) / STRENGTH_ROOM))


#: The ball at its largest, its highest place at the viewer's edge of it, as projected (shell radii), with the room
#: ``easedTravel`` keeps before a picture's end.
SPHERE_LARGEST = ROOM_MARGIN + scene3d_sphere_projected_radius(
    _body_bound(SPHERE_MAX_SIZE_PULSE)
    + max(VOICE_HEIGHT, PATCH_HEIGHT) * (1.0 + STRENGTH_ROOM) * (1.0 + SPHERE_MAX_SIZE_PULSE))

# Expanded sizes the body so that at this pulse (loud music) it takes 0.64 of the fitted height; the few loudest
# moments grow into the room left, still inside the frame.
_SPHERE_EXPANDED_PULSE = 0.42
SPHERE_EXPANDED_RADIUS_FRACTION = (0.8 * 0.8) * 0.48 / scene3d_sphere_projected_radius(
    _body_bound(_SPHERE_EXPANDED_PULSE))


def sphere_reach(presentation, parameters) -> tuple[float, float, float, float]:
    """The item-local (left, top, right, bottom) bounds of everything Sphere can draw: the shell,
    its farthest fragment or particle travel and, with the shadow on, the offset silhouette."""
    cx, cy, radius = sphere_pixel_geometry(presentation)
    # The ball at its largest with a raised place on it; blocks that travel go farther.
    hero_extent = SPHERE_LARGEST
    if bool(parameters["sphere_fade_incoming_blocks"]):
        hero_extent = max(hero_extent, 2.10 + 0.42 * max(0.0, float(parameters["sphere_particle_distance"])))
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
    return scene_samples(scene3d_detail(parameter(parameters, "scene3d_detail")))


#: Two directions this close (the cosine) are one and the same block: no two blocks lie nearer than 0.14 radians.
SAME_BLOCK = 0.9995
#: A block of the voice shows its colour by its share of the light to this power: the dimmer two some three quarters.
VOICE_SHARE_SHOWN = 0.4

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
    ('uVoicePlaces', f'float[{3 * VOICE_PLACES}]'),
    ('uVoiceBlocks', f'float[{VOICE_BLOCK_FLOATS * BLOCKS}]'),
    ('uZoneLights', f'float[{ZONE_COUNT}]'),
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
    ('uTracerBlocks', f'float[{TRACER_BLOCK_FLOATS * BLOCKS}]'),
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
layout(location = 5) in float aInstanceFill;     // 0: the block itself; 1.. : one of those under it


out vec3 vScreenCenter;
out vec3 vLocalPosition;
out vec3 vWorldLocalPosition;
flat out vec3 vLocalFaceNormal;
flat out vec3 vWorldFaceNormal;
out float vTracer;
flat out float vRainbowCoordinate;
flat out float vDepthCoordinate;
flat out vec4 vMusicLight;      // the voice here, the voice everywhere, the highs' glint, how far this block is out
flat out vec4 vCrest;           // the voice's own blocks, how loud it sings there, a hit's light, a block under another
flat out float vVoiceShare;      // how much of the voice's colour this block has: all on its bright one
flat out vec3 vOutward;         // away from the ball's middle, in the picture
flat out float vFlies;          // 1 on a block that flies off the ball, 0 as soon as it nears its place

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

vec4 moundField(vec3 direction, out float whole, out float voiceShare) {{
    // x: how high the shell stands here, in shell radii at the accepted Fragment Strength. Each patch is a small hill,
    // and where hills meet the higher one leads (a 4-norm: no seam between them, no sum of them). y: how much of this
    // block is seen as the voice's. z: how much a hit lights it, its own or a neighbour's (it gives way to the voice's
    // light). w: how bright the voice sings here. These three come and go with the places' lights (uZoneLights),
    // the heights with the music itself. whole: how much of this block the voice's hill raises, which
    // stands alone, whatever else sounds.
    float height = 0.0, lit = 0.0, quiets = 0.0, voiceDrive = 0.0, voiceLight = 0.0;
    for (int i = 0; i < {SHELL_ZONES}; ++i) {{
        float drive = clamp(uSectionDrives[i], 0.0, 1.0), light = clamp(uZoneLights[i], 0.0, 1.0);
        if (max(drive, light) <= 0.0) continue;
        vec3 apart = direction - zoneDirections[i];
        float off = sqrt(dot(apart, apart));
        if (off >= {HIT_REACH:.9f}) continue;
        float flank = clamp((1.0 - off / {PATCH_REACH:.9f}) / {1.0 - PATCH_TOP:.9f}, 0.0, 1.0), spill = 1.0 - off / {HIT_REACH:.9f};
        flank *= flank * (3.0 - 2.0 * flank);
        lit = max(lit, light * mix({HIT_SPILL:.9f} * spill, 1.0, smoothstep(0.10, 0.55, flank)));
        float stands = pow(drive, {PATCH_RISE:.9f}) * flank;
        stands *= stands;
        height += stands * stands;
    }}
    for (int i = 0; i < {VOICE_PLACES}; ++i) {{
        float drive = clamp(uSectionDrives[{SHELL_ZONES} + i], 0.0, 1.0);
        float light = clamp(uZoneLights[{SHELL_ZONES} + i], 0.0, 1.0);
        voiceDrive = max(voiceDrive, drive);
        voiceLight = max(voiceLight, light);
        if (drive <= 0.0) continue;
        vec3 apart = (direction - vec3(uVoicePlaces[3 * i], uVoicePlaces[3 * i + 1], uVoicePlaces[3 * i + 2]))
                   / mix({VOICE_REACH[0]:.9f}, {VOICE_REACH[1]:.9f}, drive);
        float dome = 1.0 - dot(apart, apart);
        if (dome <= 0.0) continue;
        float middle = smoothstep({VOICE_RIM[0]:.9f}, {VOICE_RIM[1]:.9f}, dome);
        quiets = max(quiets, middle * smoothstep(0.0, {VOICE_QUIETS:.9f}, drive));
    }}
    // The voice itself stands on three blocks at most, one of them in its full light (``sphere_blocks.VoiceBlocks``).
    float share = 0.0, tall = 0.0;
    for (int i = 0; i < {BLOCKS}; ++i) {{
        vec3 stands = vec3(uVoiceBlocks[5 * i], uVoiceBlocks[5 * i + 1], uVoiceBlocks[5 * i + 2]);
        if (dot(direction, stands) <= {SAME_BLOCK:.9f}) continue;
        share = max(share, uVoiceBlocks[5 * i + 3]);
        tall = max(tall, uVoiceBlocks[5 * i + 4]);
    }}
    float own = share * smoothstep({VOICE_SHOWN[0]:.9f}, {VOICE_SHOWN[1]:.9f}, voiceLight), sings = share * voiceLight;
    whole = min(1.0, 2.0 * tall) * smoothstep({VOICE_WHOLE[0]:.9f}, {VOICE_WHOLE[1]:.9f}, voiceDrive);
    float voice = tall * voiceDrive;
    voice *= voice;
    voice *= voice;
    voiceShare = pow(share, {VOICE_SHARE_SHOWN:.9f});      // the dimmer ones are the voice's colour, too, only not as light
    float left = 1.0 - quiets, low = left * left;
    float patches = height * low * low * {PATCH_HEIGHT ** 4:.12f};
    return vec4(sqrt(sqrt(patches + voice * {VOICE_HEIGHT ** 4:.12f})), own, lit * (1.0 - own), sings);
}}

float raises() {{
    // Fragment Strength: the hills as they stand at its accepted value, in proportion below it, ever less beyond.
    float strength = uFragmentStrength / {STRENGTH_WHOLE:.9f};
    return strength <= 1.0 ? strength : 1.0 + {STRENGTH_ROOM:.9f} * (1.0 - exp((1.0 - strength) / {STRENGTH_ROOM:.9f}));
}}

vec2 musicLight() {{
    // What each part of the music lights beside its own place (both 0 with the three lights off): the singing
    // anywhere (the core), and the highs. Every one of the highs' places has its own few blocks, scattered
    // over the whole shell: a sparkle on the edges of single blocks, which flashes with the drive itself.
    float core = 0.0, glint = 0.0;
    for (int i = 0; i < {VOICE_PLACES}; ++i) core = max(core, clamp(uZoneLights[{SHELL_ZONES} + i], 0.0, 1.0));
    for (int i = 0; i < {SHELL_ZONES}; ++i) {{
        float drive = clamp(uSectionDrives[i], 0.0, 1.0);
        float own = fract(aInstanceSeed * 91.7 + float(i) * 0.618034);
        glint = max(glint, drive * zoneGlint[i] * step({1.0 - GLINT_BLOCKS:.9f}, own));
    }}
    return vec2(0.5 * core, glint);
}}

vec3 cohortZone(int i) {{
    return zoneDirections[clamp(uCohortSection[i], 0, {SHELL_ZONES - 1})];
}}

float ownShare(float salt) {{
    return fract(aInstanceSeed * salt + salt * 0.137);
}}

bool inCohort(vec3 direction, int i) {{
    // A cohort breaks single blocks off round its zone, more of them and from farther round for a fuller one, most in its
    // middle. Which ones is the cohort's own draw: the next hit there takes others.
    float fullness = clamp(clamp(uCohortDensity[i], 0.0, 1.0) * clamp(uParticleAmount, 0.25, 1.75), 0.0, 1.0);
    vec3 apart = direction - cohortZone(i);
    float reach = mix({FLOW_REACH[0]:.9f}, {FLOW_REACH[1]:.9f}, fullness), off = length(apart) / reach;
    float drawn = fract(aInstanceSeed * 57.31 + float(uCohortLane[i]) * 0.618034);
    return off < 1.0 && drawn < mix({FLOW_SHARE[0]:.9f}, {FLOW_SHARE[1]:.9f}, fullness) * (1.0 - 0.55 * off * off);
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

float particleFlow(vec3 direction, out float size) {{
    // How far out this block is of the way a fragment goes, and how large it is there. The base pass moves the shell's own
    // blocks home (the blocks under them stand in meanwhile); the pass after it draws copies that leave, over a whole ball.
    size = 1.0;
    float away = 0.0;
    if (uFadeIncoming == 0) return away;
    for (int i = 0; i < 4; ++i) {{
        if (i >= uCohortCount) break;
        float strength = clamp(uCohortStrength[i], 0.0, 1.0);
        bool leaves = uCohortOuttake[i] != 0;
        if (strength <= 0.001 || leaves != (uRenderPass == 1) || !inCohort(direction, i)) continue;

        // Every block in its own time: the cohort is a burst, not a slab.
        float velocity = clamp(uCohortVelocity[i], 0.0, 1.0);
        float progress = clamp(uCohortProgress[i] * {1.0 + FLOW_LATE:.9f} - {FLOW_LATE:.9f} * ownShare(131.7), 0.0, 1.0);
        if (progress <= 0.0 || progress >= 1.0) continue;
        float far = strength * mix({FLOW_OWN[0]:.9f}, {FLOW_OWN[1]:.9f}, ownShare(73.9)), whole;
        if (leaves) {{
            // It bursts off and drifts on, whole for half of its way, then shrinks to nothing, fastest at the end: no specks.
            far *= 1.0 - pow(1.0 - progress, mix(1.7, 2.4, velocity));
            whole = max(progress - {FLOW_SHRINKS:.9f}, 0.0) * {1.0 / (1.0 - FLOW_SHRINKS):.9f};
            whole = smoothstep(0.0, 0.06, progress) * (1.0 - whole * whole * whole);
            whole *= step({FLOW_CRUMB:.9f}, whole);
            if (far > away) {{
                away = far;
                size = whole;
            }}
        }} else {{
            // It breaks off its own place, flies out and comes home to it, whole all the way; a voice's block gives one
            // small bounce before it settles.
            float home = max(progress - {FLOW_OUT:.9f}, 0.0) * {1.0 / (1.0 - FLOW_OUT):.9f}, bounce = (home - 0.70) / 0.115;
            far *= {FLOW_HOMEWARD:.9f} * smoothstep(0.0, {FLOW_OUT:.9f}, progress)
                 * clamp(1.0 - cohortTravel(home, velocity) + 0.15 * clamp(uCohortBounce[i], 0.0, 1.0) * exp(-bounce * bounce), 0.0, 1.0);
            // A block two cohorts want goes with the one that has it farther out: from place to place it never leaps.
            away = max(away, max(far, 1.0e-5));
        }}
    }}
    return away;
}}

float tracerField(vec3 direction) {{
    // Three blocks at most, each with its own share of the light (``sphere_blocks.TracerBlocks``): one comes up as
    // another goes out.
    float share = 0.0;
    for (int i = 0; i < {BLOCKS}; ++i) {{
        vec3 stands = vec3(uTracerBlocks[4 * i], uTracerBlocks[4 * i + 1], uTracerBlocks[4 * i + 2]);
        if (dot(direction, stands) > {SAME_BLOCK:.9f}) share = max(share, uTracerBlocks[4 * i + 3]);
    }}
    return share * smoothstep({TRACER_OUT:.9f}, 0.18, clamp(uTracerDrive, 0.0, 1.0));
}}

float easedInto(float travel, float room) {{
    // The first of its room a block travels freely; the rest it nears and never passes.
    float free = {ROOM_FREE:.9f} * room;
    return travel <= free ? travel : free + (room - free) * (1.0 - exp((free - travel) / (room - free)));
}}

float easedTravel(float travel, float body, vec3 toward, float seed) {{
    // Outward travel eases off before the picture's edge, and a block coming at the
    // camera stops short of filling it. The room is the block's own way there: it
    // changes only as slowly as the ball grows and turns, round (an ellipse in the picture)
    // and a little its own, so blocks never line up at it. Inward travel is free.
    if (travel <= 0.0) return travel;
    float near = uPerspectiveStrength / {SCENE3D_SPHERE_CAMERA_DISTANCE:.9f};
    vec2 side = vec2(toward.x > 0.0 ? uRoom.z : uRoom.x, toward.y > 0.0 ? uRoom.y : uRoom.w)
              - {ROOM_MARGIN:.9f};
    float edge = 1.0 / max(length(toward.xy / max(side, vec2(1.0e-3))) + toward.z * near, 1.0e-3);
    float room = mix({ROOM_OWN:.9f}, 1.0, seed) * edge - body;
    room = min(room, mix(8.0, {ROOM_NEAR:.9f},
                         uPerspectiveStrength * smoothstep({ROOM_FACING[0]:.9f}, {ROOM_FACING[1]:.9f}, toward.z)));
    return easedInto(travel, max(room, {ROOM_LEAST:.9f}));
}}

float flightTravel(float travel, vec3 from, vec3 way, float corner, float seed) {{
    // The same for a block that flies off the ball, on its own way from where it stands (camera space): it turns back
    // a little before its farthest corner (``corner`` from its middle) meets the picture's edge, however near the camera.
    float near = uPerspectiveStrength / {SCENE3D_SPHERE_CAMERA_DISTANCE:.9f};
    vec2 ahead = from.xy + way.xy;
    vec2 side = max(mix(uRoom.xw, uRoom.zy, smoothstep(vec2(-0.3), vec2(0.3), ahead)) - {FLOW_CLEAR:.9f}, vec2(1.0e-3));
    float open = 1.0 - from.z * near - corner * length(vec3(ahead / (max(length(ahead), 1.0e-3) * side), near)), closes = way.z * near;
    vec2 at = from.xy / side, goes = way.xy / side;
    // Where the ellipse of the picture, which narrows toward the camera, is met: the way's first crossing of a cone.
    float a = dot(goes, goes) - closes * closes, b = dot(at, goes) + open * closes, c = min(dot(at, at) - open * open, 0.0);
    float edge = open <= 0.0 ? 0.0 : -c / max(b + sqrt(max(b * b - a * c, 0.0)), 1.0e-3);
    float room = min(mix({FLOW_TURNS:.9f}, 1.0, seed) * edge, mix(8.0, {ROOM_NEAR:.9f},
                     uPerspectiveStrength * smoothstep({ROOM_FACING[0]:.9f}, {ROOM_FACING[1]:.9f}, way.z)));
    return easedInto(travel, max(room, 0.02));
}}

void main() {{
    vec3 direction = normalize(aInstanceCenter);
    mat3 turn = rotation();
    vec4 lens = vec4(1.0, 1.0, 0.0, 0.0), pose = vec4(uViewPose.y, uViewPose.x, 0.0, 0.0);
    vec3 toward = sceneCameraSpace(turn * direction, lens, pose);
    float whole, voiceShare;
    vec4 mound = moundField(direction, whole, voiceShare);
    bool fills = aInstanceFill > 0.5;
    // Two blocks stand under this one (1: halfway down, 2: near its foot on the ball), so a raised place is a solid heap
    // and what a travelling block leaves behind is no hole. On a calm ball only the foot is drawn: it closes the gaps
    // between the blocks before it.
    bool lowest = aInstanceFill > 1.5, next = fills && !lowest;
    float grown;
    float gone = particleFlow(direction, grown);
    // The voice's blocks are at home, whatever flies round them, and the copies that leave carry none of its colour: it is
    // three blocks side by side, never one adrift.
    if (uRenderPass == 1) {{
        mound.yw = vec2(0.0);
        voiceShare = 0.0;
    }} else gone *= max(0.0, 1.0 - 2.0 * voiceShare);       // the two dimmer ones, too
    if (uRenderPass == 1 ? fills || gone <= 0.0 : next && mound.x * raises() < 0.02) {{
        gl_Position = vec4(0.0, 0.0, 2.0, 1.0);
        vScreenCenter = vLocalPosition = vWorldLocalPosition = vec3(0.0);
        vLocalFaceNormal = vWorldFaceNormal = aNormal;
        vTracer = 0.0;
        vRainbowCoordinate = vDepthCoordinate = 0.0;
        vMusicLight = vec4(0.0);
        vCrest = vec4(0.0);
        vVoiceShare = 0.0;
        vOutward = vec3(0.0, 0.0, 1.0);
        vFlies = 0.0;
        return;
    }}
    // The shell's calmer blocks follow their hill a little lower: a texture on it, never a hole in it. The voice's own
    // hill is whole.
    float follow = aRadialPolarity > 0.0 ? 1.0 : mix({MOUND_FOLLOW:.9f}, 1.0, whole);
    // As the blocks grow with the ball, so do its hills: always so many block widths.
    float bodyScale = 1.0 + uSizePulse;
    float radial = mound.x * raises() * follow * bodyScale;

    float flowScale = 0.88 + 0.42 * clamp(uParticleDistance, 0.0, 4.5);
    float afar = fills ? 0.0 : flowScale * gone;

    radial = easedTravel(radial, length(aInstanceCenter) * bodyScale, toward, aInstanceSeed);
    float stands = !fills ? radial : max(radial, 0.0) * (lowest ? {FILL_STANDS[1]:.9f} : {FILL_STANDS[0]:.9f});
    // Its own block is on its way: this one takes its place, sinks into the gap as that flies off and stands again as it
    // lands. The gap is closed below and dark, no hole through the ball.
    bool standsIn = lowest && gone > 0.0;
    float flies = smoothstep(0.04, 0.30, gone), sunk = standsIn ? flies : 0.0;
    float behind = standsIn ? {FLOW_HOLE:.9f} * sunk : fills ? 0.05 * clamp(1.0 - 10.0 * radial, 0.0, 1.0) : 0.0;
    vec3 center = aInstanceCenter * bodyScale + direction * (stands - behind * bodyScale);

    float seedVariation = (aInstanceSeed - 0.5) * 0.18 * uVoxelSizeVariation;
    float halfExtent = {VOXEL_HALF_EXTENT:.9f} * max(0.58, 1.0 + seedVariation)
                     * (1.0 + {BLOCK_GROWTH:.9f} * uSizePulse + {MOUND_GROWTH:.9f} * stands);
    if (fills) {{
        // As wide as its share of the ball there: no slit beside it.
        float share = {FILL_WIDTH * 0.5 / VOXEL_SHELL_RADIUS:.9f} * (bodyScale + stands);
        halfExtent = standsIn ? mix(halfExtent, share, sunk) : share;
    }}
    // A fragment sets off from where its block stands, on top of its hill, a little beside its own way out, and tumbles;
    // one that comes home does the same backwards and lands as it sits there.
    vec3 localAxis = normalize(vec3(
        fract(aInstanceSeed * 7.137 + 0.11) - 0.5,
        fract(aInstanceSeed * 11.731 + 0.37) - 0.5,
        fract(aInstanceSeed * 17.193 + 0.73) - 0.5
    ) + vec3(0.07, 0.11, 0.13));
    float tumble = 0.0;
    if (afar > 0.0) {{
        vec3 way = normalize(direction + {FLOW_STRAY:.9f} * localAxis);
        halfExtent *= grown;
        center += way * flightTravel(afar, sceneCameraSpace(turn * center, lens, pose), sceneCameraSpace(turn * way, lens, pose),
                                     {FLOW_CORNER:.9f} * halfExtent * uVoxelScale, aInstanceSeed);
        tumble = afar * mix({FLOW_TUMBLE[0]:.9f}, {FLOW_TUMBLE[1]:.9f}, ownShare(29.3));
    }}
    float extent = halfExtent * uVoxelScale;

    // Intentional version of the useful "one bright block" accident.  Stronger
    // articulation extends the head into a short snake. Selected cubes rotate
    // around deterministic local axes before the rigid shell rotation.
    float tracer = uRenderPass == 1 || fills ? 0.0 : tracerField(direction);
    float localAngle = tracer * mix(0.008, 0.050, clamp(uTracerDrive, 0.0, 1.0));
    mat3 localTurn = axisAngle(localAxis, localAngle + tumble);

    vec3 turnedCenter = turn * center;
    vec3 turnedPosition = turnedCenter + turn * (localTurn * (aPosition * extent));

    vScreenCenter = turnedCenter;
    vLocalPosition = aPosition;
    vWorldLocalPosition = turn * (localTurn * aPosition);
    // Binding invariant: stable face/bevel identity stays unrotated even when a
    // tracer cube receives local geometric rotation. A separate smoothly rotated
    // face normal is supplied only for physically directed finish lighting.
    vLocalFaceNormal = aNormal;
    vWorldFaceNormal = normalize(turn * (localTurn * aNormal));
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
    vCrest = vec4(mound.y, mound.w, mound.z, standsIn ? 2.0 * sunk : fills ? 1.0 : 0.0);
    vVoiceShare = voiceShare;
    vOutward = turn * direction;
    vFlies = fills ? 0.0 : flies;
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
const float REST_LIGHT = {REST_LIGHT:.9f};
const float HIT_LIGHT = {HIT_LIGHT:.9f};
const vec2 FLOW_LIT = vec2({FLOW_LIT[0]:.9f}, {FLOW_LIT[1]:.9f});
const float FLOW_SHADE = {FLOW_SHADE:.9f};
const float HIT_RIM = {HIT_RIM:.9f};
const vec2 VOICE_LIGHTER = vec2{VOICE_LIGHTER};
const float VOICE_TURN = {math.radians(VOICE_TURN):.9f};
const float VOICE_WARM = {math.radians(VOICE_WARM):.9f};
const float VOICE_PALE_EDGE = {VOICE_PALE_EDGE:.9f};
const float VOICE_PALE_FACE = {VOICE_PALE_FACE:.9f};
const float VOICE_PALE_RAINBOW = {VOICE_PALE_RAINBOW:.9f};
const float VOICE_CLEARER = {VOICE_CLEARER:.9f};
const float VOICE_STANDS = {VOICE_STANDS:.9f};
const float VOICE_SURE = {VOICE_SURE:.9f};
const vec2 VOICE_COOL = vec2({VOICE_COOL[0]:.9f}, {VOICE_COOL[1]:.9f});
const float VOICE_PALE_ACROSS = {VOICE_PALE_ACROSS:.9f};
const vec2 VOICE_ACROSS = vec2({VOICE_ACROSS[0]:.9f}, {VOICE_ACROSS[1]:.9f});
const vec3 VOICE_WHITE = vec3{VOICE_WHITE};
""" + """
in vec3 vScreenCenter;
in vec3 vLocalPosition;
in vec3 vWorldLocalPosition;
flat in vec3 vLocalFaceNormal;
flat in vec3 vWorldFaceNormal;
in float vTracer;
flat in float vRainbowCoordinate;
flat in float vDepthCoordinate;
flat in vec4 vMusicLight;
flat in vec4 vCrest;
flat in float vVoiceShare;
flat in vec3 vOutward;
flat in float vFlies;
out vec4 fragColor;

uniform sampler2D uBackdrop;    // the displayed wallpaper, a small mipmapped copy
uniform sampler2D uBackdropPrevious; // the wallpaper before a change, faded out by uBackdropBlend
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
vec3 rainbowRgb(float hue) {
    vec3 p = abs(fract(hue + vec3(0.0, 0.6666667, 0.3333333)) * 6.0 - 3.0);
    vec3 pure = clamp(p - 1.0, 0.0, 1.0);
    return mix(vec3(1.0), pure, 0.82);
}

vec3 sungColour(vec3 seen, float edge, float sings, float shown) {
    // The voice's blocks, from the ball's own colour as it is seen there: its hue turned a little towards the warm side
    // (not at all where that side is as far either way: no hue on the wheel jumps), lighter, and paler at the edges.
    float lit = max(seen.r, max(seen.g, seen.b)), grey = min(seen.r, min(seen.g, seen.b));
    float hue = atan(1.7320508 * (seen.g - seen.b), 2.0 * seen.r - seen.g - seen.b);
    float turn = VOICE_TURN * clamp(1.5 * sin(VOICE_WARM - hue), -1.0, 1.0);
    vec3 axis = vec3(0.57735027);
    vec3 turned = seen * cos(turn) + cross(axis, seen) * sin(turn) + axis * dot(axis, seen) * (1.0 - cos(turn));
    turned = max(turned, vec3(0.0));
    turned *= lit / max(max(turned.r, max(turned.g, turned.b)), 0.001);
    turned = mix(lit * VOICE_WHITE, turned, smoothstep(0.06, 0.24, (lit - grey) / max(lit, 0.001)));
    turned *= 1.0 + mix(VOICE_LIGHTER.x, VOICE_LIGHTER.y, sings);
    float over = max(turned.r, max(turned.g, turned.b));
    if (over > 1.0) turned = mix(turned / over, vec3(1.0), 0.8 * (1.0 - 1.0 / over));     // no brighter: paler
    // A ball in every hue has none of its own for the voice to turn: there its blocks are all but white, each face
    // with its own shade and the edges whole.
    float every = uRainbowSurfaces != 0 ? smoothstep(0.35, 0.80, uRainbowExtent) : 0.0;
    float pale = mix(VOICE_PALE_FACE * mix(0.3, 1.0, sings), VOICE_PALE_RAINBOW, every);
    // A cool colour pales to a plain white, its hue kept. Blue lies straight across from the warm side, no hue to turn
    // to: there the voice goes to that white.
    float hued = smoothstep(0.06, 0.24, (lit - grey) / max(lit, 0.001));
    float across = (1.0 - every) * hued * smoothstep(VOICE_ACROSS.x, VOICE_ACROSS.y, -cos(VOICE_WARM - hue));
    pale = max(pale, VOICE_PALE_ACROSS * across);
    float cool = (1.0 - every) * hued * smoothstep(VOICE_COOL.x, VOICE_COOL.y, -cos(VOICE_WARM - hue));
    vec3 clear = mix(VOICE_WHITE, vec3(1.0), cool) * (1.0 - 0.22 * cool * (1.0 - sings) * (1.0 - edge));
    float shade = mix(clamp(0.42 + 0.78 * lit, 0.0, 1.0) * (0.86 + 0.14 * sings), 1.0, 0.75 * edge);
    // Over a warm part of that rainbow warm is no contrast: there the voice is a clear, brighter white, all of it, and
    // shows as such from its first breath (a little of that white over orange or rose is only a paler skin tone).
    float warm = every * smoothstep(0.10, 0.70, cos(VOICE_WARM - hue)) * hued;
    shade = mix(shade, 1.0, VOICE_CLEARER * warm);
    vec3 white = mix(clear, vec3(1.0), 0.8 * warm) * mix(1.0, shade, every);
    vec3 voice = mix(turned, mix(max(turned, white), white, max(every, cool)), clamp(max(pale, warm) + VOICE_PALE_EDGE * edge, 0.0, 1.0));
    // Too little lighter than the block was (a soft voice, a bright ball): what it lacks makes it a bright, nearly
    // white tint of itself, which shows from its first breath.
    const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);
    float lacks = (1.0 - every) * clamp(1.0 - dot(voice - seen, LUMA) / VOICE_STANDS, 0.0, 1.0);
    vec3 tint = mix(turned / max(max(turned.r, max(turned.g, turned.b)), 0.001), clear, max(0.72, VOICE_PALE_ACROSS * across));
    voice = mix(voice, max(voice, tint * mix(0.74 + 0.2 * lit + 0.06 * sings, 1.0, edge)), VOICE_SURE * lacks);
    float early = (1.0 - shown) * (1.0 - shown);
    return mix(seen, voice, mix(shown, 1.0 - early * early * early, max(warm, max(lacks, across))));
}

void main() {
    // The edge's derivative is taken before the departed cube's discard: fwidth in uniform control flow (the
    // native port's derivative scan, N5.3); the same values, the face identity read from the varyings alone.
    vec3 absLocalFace = abs(normalize(vLocalFaceNormal));
    vec3 fromMiddle = abs(vLocalPosition);
    vec2 faceUV = absLocalFace.x > 0.5
                ? fromMiddle.yz
                : (absLocalFace.y > 0.5 ? fromMiddle.xz : fromMiddle.xy);
    float edgeCoordinate = max(faceUV.x, faceUV.y);
    float edgeAA = max(fwidth(edgeCoordinate), 0.006);
    vec3 light = normalize(uLight);
    vec2 lightXY = normalize(light.xy);
    vec2 lightPerp = vec2(-lightXY.y, lightXY.x);

    // Key illumination is screen anchored.  Rigid shell rotation and tracer-local
    // cube rotation cannot move the authored light quadrant.
    // By the ball's own size: it does not brighten on one side as the body grows with the music.
    float directional = dot(vScreenCenter.xy, lightXY) / (1.0 + uSizePulse);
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
    // The voice's blocks are lit as the ball's own and coloured from what is seen of it (sungColour, below). Where the
    // faces are dark glass between bright edges, the edges' colour is the ball's: a sung block fills with it.
    float sung = clamp(vCrest.x, 0.0, 1.0), hit = clamp(vCrest.z, 0.0, 1.0);
    float glass = 1.0 - smoothstep(0.03, 0.16, max(base.r, max(base.g, base.b)));
    base = mix(base, 0.42 * edgeColor, sung * glass);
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
        // One key light, lower over the picture than the highlights' (a block's face toward the viewer is neither its
        // brightest nor its darkest): its faces are told apart by how they stand to it, and the ball by its side of it.
        vec3 keyLight = normalize(light * vec3(1.0, 1.0, 0.55));
        float key = smoothstep(-0.45, 0.95, dot(worldNormal, keyLight));
        // A flying block tumbles, and is as bright as its face was on the ball: its sides differ, none goes dull.
        float most = max(key, smoothstep(-0.45, 0.95, dot(normalize(vOutward), keyLight)));
        key = mix(key, most * mix(FLOW_SHADE, 1.0, key / max(most, 0.001)), vFlies);
        color = base * mix(0.07, 1.25, key) * (0.42 + 0.62 * shellDiffuse) * faceModel;
        color = mix(color, edgeColor, edgeDefinition * 0.46);
        color += vec3(1.0, 0.985, 0.95) * (glossSheen + specEnergy);
        color += mix(edgeColor, vec3(1.0), 0.70) * edgeSheen;
        float rim = smoothstep(0.67, 1.03, length(vScreenCenter.xy));
        color += mix(base, vec3(1.0), 0.48) * rim * (0.025 + 0.18 * gloss);
    }

    vec3 outward = normalize(vOutward);
    // Polished blocks mirror a studio, each its own part of it (by where it sits on the ball): dark below, bright above,
    // two strips of light, and the key light itself as a glint. Nothing of it on a matt finish.
    float polished = gloss * gloss * min(specularStrength, 1.3);
    float studio = 1.0, glints = 0.0;                             // what it shades and what it adds, in linear light
    if (polished > 0.001) {
        // A face is a little domed, so its reflection runs from dark to bright across it.
        // Every tile sits a little askew, its own way, so no two carry the same glint.
        vec3 askew = fract(vRainbowCoordinate * vec3(417.31, 733.97, 951.73)) - 0.5;
        vec3 stands = worldNormal + 0.42 * outward + 0.55 * askew;
        vec3 mirrors = reflect(-viewDir, normalize(stands + 0.30 * faceOffset));
        float sky = smoothstep(-0.15, 0.85, mirrors.y - 0.35 * mirrors.x);
        // What is seen in it has straight sides, for a block has: the mirrored direction as it changes from the face's
        // middle on, evenly across it, so a line of light is a line on the block and never bends into an arc or a disc.
        vec3 middle = normalize(stands), bends = 0.30 / length(stands) * (faceOffset - middle * dot(middle, faceOffset));
        vec3 straight = reflect(-viewDir, middle) + 2.0 * (dot(bends, viewDir) * middle + dot(middle, viewDir) * bends);
        float strips = smoothstep(0.86, 0.95, sin(6.0 * straight.y - 5.0 * straight.x + 0.6));
        // The key light is a long pane and a narrow one beside it, across the way it comes from: a line over the face, and
        // where only a corner catches it a bright triangle there. All blocks mirror the one light, so its lines run the
        // same way on all of them, and they fade out toward the light's ends, partway over a face too: the operator chose
        // this over lines that always reach the edge and over a line of each block's own place and lean (26 Dec).
        vec2 fromLight = straight.xy - light.xy;
        float pane = dot(fromLight, lightXY);
        float glintHere = max(1.0 - smoothstep(0.065, 0.085, abs(pane)), 0.6 * (1.0 - smoothstep(0.014, 0.030, abs(pane + 0.150))))
                        * (1.0 - smoothstep(0.25, 0.60, abs(dot(fromLight, lightPerp)))) * smoothstep(0.0, 0.5, dot(straight, light))
                        * (0.35 + 1.3 * fract(askew.x * 7.0 + askew.y * 5.0));
        float shows = min(1.0, polished);
        // Metal goes dark where the room is; tinted glass keeps the light that comes through it.
        float tinted = 1.0 - min(base.r, min(base.g, base.b)) / max(base.r, max(base.g, base.b));
        studio = mix(1.0, mix(0.15, 0.62, smoothstep(0.25, 0.70, tinted)) + 1.50 * sky * sky, shows);
        glints = shows * (0.42 * strips * sky + 2.4 * glintHere);
        color = color * studio + vec3(1.0, 0.985, 0.95) * glints;
    }

    // Between the blocks it is dark: a block's sides, the more the nearer to its foot, and the blocks that only fill a
    // raised column. What stands out of the ball is told from what does not by this, face-on too. A flying block has no
    // neighbours to darken it.
    float side = (1.0 - vFlies) * (1.0 - smoothstep(0.15, 0.75, dot(worldNormal, outward)));
    float foot = 0.5 - 0.5 * clamp(dot(vWorldLocalPosition, outward), -1.0, 1.0);
    color *= (1.0 - side * (0.18 + 0.50 * foot)) * (1.0 - 0.35 * clamp(vCrest.w, 0.0, 2.0));

    // A hit lights its blocks and spills onto the ones beside them, in the block's own hue, as bright as that
    // hue goes and never paler (pale is the voice's). The rest of the ball is darker for it.
    vec3 hue = base / max(max(base.r, base.g), max(base.b, 0.001));
    // Where only the edges are coloured, theirs is the block's hue.
    float edgeMost = max(max(edgeColor.r, edgeColor.g), max(edgeColor.b, 0.001));
    float edgeTint = 1.0 - min(edgeColor.r, min(edgeColor.g, edgeColor.b)) / edgeMost;
    float fillTint = 1.0 - min(hue.r, min(hue.g, hue.b));
    vec3 own = mix(hue, edgeColor / edgeMost, smoothstep(0.0, 0.3, edgeTint - fillTint));
    // It flies in the ball's light too, brightest toward the ball, and its edges are as light as a block's can be.
    float byBall = mix(FLOW_LIT.y, FLOW_LIT.x, smoothstep(-0.2, 0.9, dot(worldNormal, -outward)));
    color = mix(color, max(color, own * mix(0.8 * byBall, 1.0, edgeDefinition)), vFlies);
    color *= mix(REST_LIGHT, HIT_LIGHT, hit);
    color = mix(color, own, HIT_RIM * hit * edgeDefinition);
    float over = max(color.r, max(color.g, color.b));
    color = mix(color, color / max(over, 1.0), hit);

    // The three lights of the music (each 0: exactly the look without it). They answer with the places' lights and the
    // body's growth.
    vec3 musicEmission = vec3(0.0);
    if (uInnerGlow > 0.0 || uEdgeGlints > 0.0 || uBodyLight > 0.0) {
        float away = max(length(vScreenCenter), 1.0e-4);
        vec3 inward = -vScreenCenter / away;
        float facesCore = dot(worldNormal, inward);
        // 0 at a block's outer corners, 1 at its inner ones: what lies deep between its neighbours.
        float deep = smoothstep(-0.7, 1.3, dot(vWorldLocalPosition, inward));
        float leak = max(smoothstep(0.0, 0.8, facesCore), deep * (1.0 - smoothstep(0.35, 1.0, abs(facesCore))));

        // Body Light: blocks at rest shade one another where they meet; a rim from behind the ball grows with
        // the body of the sound.
        float closed = 1.0 - smoothstep(0.05, 0.6, vMusicLight.w);
        float loud = smoothstep(0.02, 0.55, uSizePulse);
        color *= 1.0 - 0.60 * uBodyLight * deep * closed;
        float outline = smoothstep(0.62, 0.98, length(vScreenCenter.xy) / away);
        float behind = clamp(0.62 - 0.45 * directional, 0.15, 1.0);
        float here = vMusicLight.x;
        // Where the block glows warm the cool rim stands back: the two lights never mix to a pale one.
        musicEmission += hue * (1.0 - 0.8 * uInnerGlow * smoothstep(0.0, 0.4, here)) * uBodyLight * outline * behind * (0.02 + 0.30 * loud);

        // Inner Glow: a warm core, tinted by the block's own colour, seen through the gaps; where the voice sings the
        // block itself warms through.
        vec3 warm = mix(hue * 0.6, vec3(1.0, 0.24, 0.025), 0.82);
        float near = 1.0 / (1.0 + 0.35 * away * away);
        musicEmission += warm * uInnerGlow
                       * (leak * near * (1.15 + 1.6 * vMusicLight.y))
                       + hue * uInnerGlow * 0.5 * here * (0.3 + 0.7 * deep);

        // Edge Glints: the highs, on the edges and corners of a few scattered blocks, without moving them.
        float corner = smoothstep(0.76, 1.0, edgeCoordinate)
                     * (0.45 + 0.55 * smoothstep(0.55, 1.0, min(faceUV.x, faceUV.y)));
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
    // The tracers pass under the voice: its blocks stay its own.
    float tracerMix = clamp(vTracer * 0.72 * uTracerColor.a, 0.0, 0.76) * (1.0 - 0.85 * sung);
    // It is light on the blocks, not paint: their shading stays in it and their hue, deeper, so it
    // is never a grey chip.
    vec3 traced = uTracerColor.rgb * mix(vec3(1.0), own * own, 0.88);
    float facing = smoothstep(-0.45, 0.95, dot(worldNormal, normalize(light * vec3(1.0, 1.0, 0.55))));
    color = mix(color, traced * mix(0.85, 2.2, facing), tracerMix);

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
        vec3 highlight = vec3(1.0, 0.985, 0.95) * (glossSheen + specEnergy + edgeSheen + glints) + musicEmission;
        // The room's light on it as on any face (the hit's, the dark between the blocks, the studio's), in display space.
        float lights = mix(REST_LIGHT, HIT_LIGHT, hit) * (1.0 - side * (0.18 + 0.50 * foot)) * mix(1.0, studio, 0.7);
        vec3 mirrored = (seen * tint + color * 0.1) * pow(lights, 1.0 / 2.2) + pow(highlight, vec3(1.0 / 2.2)) * 0.8;
        float fresnel = 0.8 + 0.2 * pow(1.0 - max(dot(worldNormal, eyeToward), 0.0), 5.0);
        faceMirror = clamp(uMirror * fresnel * (1.0 - 0.35 * sung) * (1.0 - edgeDefinition) * (1.0 - tracerMix / 0.76), 0.0, 1.0);
        color = mix(color, mirrored, faceMirror);
    }

    // One block has all of the voice's colour at its full light, the two beside it most of it and less light.
    float share = max(vVoiceShare, 0.001);
    vec3 voiced = sungColour(clamp(color, 0.0, 1.0), edgeDefinition, clamp(vCrest.y / share, 0.0, 1.0), clamp(sung / share, 0.0, 1.0));
    color = mix(color, voiced, vVoiceShare * (1.0 - tracerMix / 0.76));

    // Fill and edge alpha are independent authored channels. Fully opaque
    // edges remain opaque around a translucent fill interior.
    // Alpha separation needs a decisive edge mask, not the same soft coverage
    // used for RGB shading. This makes a full-alpha Edge Color remain visibly
    // opaque even when the authored fill is very translucent.
    float alphaEdge = smoothstep(0.22, 0.58, edgeDefinition);
    float authoredAlpha = mix(uFillColor.a, uEdgeColor.a, alphaEdge);
    // A mirrored face is mostly surface: it hides more of what lies behind it.
    authoredAlpha = mix(authoredAlpha, 1.0, 0.5 * faceMirror);
    // The voice is never a dim glass block.
    authoredAlpha = mix(authoredAlpha, 1.0, 0.92 * sung);
    fragColor = vec4(
        color,
        clamp(uFade * authoredAlpha, 0.0, 1.0)
    );
}
"""

_SHADOW_VERTEX_SOURCE = _VERTEX_SOURCE

_SHADOW_FRAGMENT_SOURCE = "#version 460 core\n" + _SPHERE_FRAME_BLOCK.glsl(SCENE3D_FRAME_BLOCK_BINDING) + """
out vec4 fragColor;
void main() {
    // This is deliberately not a second lit voxel object. The shared Sphere
    // vertex shader supplies the exact rotating/deforming/projected silhouette;
    // this fragment path contributes one flat shadow colour only.
    float alpha = uShadowColor.a * uFade * uLayerAlpha;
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
