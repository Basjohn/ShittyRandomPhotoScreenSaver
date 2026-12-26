"""Extruded Bubble's population GLSL: the scene inlet, the wake and material-drift paths, the procedural beads and
specks (their vertex-stage generators), and the glint-proxy and wake-trail stages' bodies.

Pure text: ``rendering.gl_programs.extruded_bubble_program`` assembles the programs (the version headers, the
attribute swaps that make the bead and speck vertex stages), and every name here stays importable from it.
"""
from __future__ import annotations

from core.constants.extruded_bubble_world import (WAKE_COUNT, WAKE_LEAD, WAKE_PATH, WAKE_POINTS, WAKE_RADIUS,
                                                  WAKE_SPACING, WAKE_STRIDE, WAKE_WATER)
from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.extruded_bubble_water_glsl import COMMON
from rendering.gl_programs.framed_camera import FRAMED_CAMERA_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_spheres import SCENE3D_SPHERES_GLSL, SCENE3D_SPHERES_VERTEX_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL
from rendering.gl_programs.steady_clock import STEADY_ROUNDS_GLSL
from widgets.spotify_visualizer.extruded_bubble_material_paths import CHAIN_FADE_BAND, PATH_NODES, SCENE_CYCLE_FLOOR


PARTICLE_VERTEX_BODY = FRAMED_CAMERA_GLSL + """
layout(location=0) in vec4 aPoint;   // fixed world position, world radius
layout(location=1) in vec4 aLook;    // brightness, warm (lit in the light's colour) or neutral, seed, unused
uniform mat3 uWorldToView;
uniform vec3 uEye;
uniform bool uRowMajor;
uniform mat4 uProjection;
uniform float uPixel;                // view units per pixel at unit distance
uniform vec3 uSunBelow;
uniform vec3 uLightSource;
uniform float uPositionalLight;
uniform float uLightStrength;
uniform float uParticleLighting; // 1: scattering particle, 0: CPU-lit glint proxy
uniform vec3 uLightColour;
uniform vec3 uSpeckWarm;
uniform vec3 uWater;
uniform float uSpecks;
uniform float uParticleRadiusShare; // display contraction; retain authored subpixel light energy
out vec2 vCorner;
flat out vec3 vColour;
void main() {
    vec2 corner = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
    mat3 toView = uRowMajor ? transpose(uWorldToView) : uWorldToView;
    vec3 c = toView * (aPoint.xyz - uEye);
    float depth = -c.z;
    float drawn = max(aPoint.w * uParticleRadiusShare, uPixel * framedPixelDepth(depth) * 0.75);
    float energy = min((aPoint.w * aPoint.w) / (drawn * drawn), 1.0);
    vec3 lightDirection = uSunBelow;
    if (uPositionalLight > 0.5) {
        vec3 delta = uLightSource - aPoint.xyz;
        lightDirection = delta / max(length(delta), 1e-6);
    }
    vec3 sight = normalize(aPoint.xyz - uEye);
    float phase = 0.3 + 2.2 * pow(max(dot(sight, lightDirection), 0.0), 4.0)
                            * mix(1.0, uLightStrength, uParticleLighting);
    vec3 tint = aLook.y > 0.5 ? uSpeckWarm : mix(uWater * 6.0, vec3(0.75, 0.82, 0.86), 0.5);
    vColour = tint * aLook.x * phase * energy * uSpecks;
    vCorner = corner;
    // A speck left out (radius 0) draws no quad (its zero light would still be blended over the water).
    gl_Position = depth > 0.05 && aPoint.w > 0.0 ? uProjection * vec4(c + vec3(corner * drawn * 2.0, 0.0), 1.0)
                                                 : vec4(2.0, 2.0, 2.0, 1.0);
}
"""


_SCENE_INLET_GLSL = f"const float SCENE_CYCLE_FLOOR = {SCENE_CYCLE_FLOOR:.1f};\n" + """
// Shared physical inlet geometry for SCENE. The same weighted upstream
// face law is used by the CPU bubble sampler. Camera-independent and bounded.
// The length a SCENE population cycles over (material_paths.scene_cycles): its track, never under the floor.
float sceneCycle(float span) { return max(span, SCENE_CYCLE_FLOOR); }
vec4 sceneInlet(float faceSeed, vec2 uv, vec3 direction, vec3 centre, vec3 halfExt, vec3 faceWeights) {
    vec3 d = normalize(direction);
    // Weights already resolved once by the authored CPU world authority.
    vec3 area = faceWeights;
    float choice = faceSeed * max(0.000001, area.x + area.y + area.z);
    int axis = choice < area.x ? 0 : (choice < area.x + area.y ? 1 : 2);
    // Two independent coordinates span whichever physical face was chosen.
    // The former construction derived Z from a blend of UV.x/UV.y, even for
    // the floor face, correlating its transverse coordinates and concentrating
    // rendered cohorts despite whole-face CPU admission.
    vec3 p = centre;
    if (axis == 0) {
        p.x -= sign(d.x) * halfExt.x;
        p.y += (uv.x * 2.0 - 1.0) * halfExt.y;
        p.z += (uv.y * 2.0 - 1.0) * halfExt.z;
    } else if (axis == 1) {
        p.x += (uv.x * 2.0 - 1.0) * halfExt.x;
        p.y -= sign(d.y) * halfExt.y;
        p.z += (uv.y * 2.0 - 1.0) * halfExt.z;
    } else {
        p.x += (uv.x * 2.0 - 1.0) * halfExt.x;
        p.y += (uv.y * 2.0 - 1.0) * halfExt.y;
        p.z -= sign(d.z) * halfExt.z;
    }
    vec3 toFar = centre + halfExt;
    vec3 toNear = centre - halfExt;
    float distanceOut = 1e10;
    for (int k = 0; k < 3; ++k) {
        if (d[k] > 1e-6) distanceOut = min(distanceOut, (toFar[k] - p[k]) / d[k]);
        else if (d[k] < -1e-6) distanceOut = min(distanceOut, (toNear[k] - p[k]) / d[k]);
    }
    return vec4(p, max(0.001, distanceOut));
}

// SCENE fades describe physical entry/exit and an actor crossing a wall. A
// percentage of the whole tank used to erase a wide, otherwise valid lateral
// interior slab. The small footprint owns these distances, not the camera.
// Drift can carry a mote sideways out of the tank, where scenePathFade's hard wall (two radii) would cut it off
// mid-air. Fade it instead, over a band, as drift carries it toward a wall. The band is shifted so the undrifted
// place always has full opacity: an undrifted mote (or one drifted inward) looks exactly as before, a path deep inside
// fades over the whole band, and a path that already hugs a face dims only by how far drift moved it out.
const float DRIFT_WALL_BAND = 0.06;  // share of the tank's smallest half-extent (~0.5 world unit)
float driftWallFade(vec3 drifted, vec3 base, vec3 centre, vec3 halfExt) {
    vec3 insideDrifted = halfExt - abs(drifted - centre), insideBase = halfExt - abs(base - centre);
    float clearance = min(insideDrifted.x, min(insideDrifted.y, insideDrifted.z));
    float baseClearance = min(insideBase.x, min(insideBase.y, insideBase.z));
    if (clearance >= baseClearance) return 1.0;
    float band = DRIFT_WALL_BAND * min(halfExt.x, min(halfExt.y, halfExt.z));
    return smoothstep(0.0, band, clearance + max(0.0, band - baseClearance));
}
float scenePathFade(vec3 p, vec3 centre, vec3 halfExt, float travelled, float span, float radius) {
    vec3 inside = halfExt - abs(p - centre);
    float clearance = min(inside.x, min(inside.y, inside.z));
    float wall = smoothstep(0.0, max(2.0 * radius, 1e-5), clearance);
    float width = min(0.25 * span, max(4.0 * radius, 1e-4));
    return wall * smoothstep(0.0, width, travelled)
                * (1.0 - smoothstep(span - width, span, travelled));
}
"""

# Wake trails (the goals' tendrils): behind a bubble the water it has disturbed streams off in a gentle curl, a dense
# stream of microbubbles inside a faint, soft veil of lit water. One shared path per stable wake emitter (the fizz's
# records; retiring emitters dissolve theirs), swaying with the simulation's motion phase. The veil (TRAIL_*) and the
# fizz beads (_BEAD_GLSL) both follow it, so the beads flow inside their veil. Each path is the water the bubble has
# passed through (the simulation's WakePath: sampled history, dragged after the bubble a moment, then drifting with the
# water), so the trail shows where the bubble went and the music steers only the bubble.
TRAIL_FADE = 0.26   # where a trail (its sheet and its beads) begins to thin, as a share of its length
_WAKE_PATH_GLSL = """
layout(std430, binding = 7) readonly buffer EbWakes { float ebWake[]; };    // see core.constants WAKE_STRIDE
const int WAKE_STRIDE = """ + str(WAKE_STRIDE) + """;
const int WAKE_PATH = """ + str(WAKE_PATH) + """;
const int WAKE_POINTS = """ + str(WAKE_POINTS) + """;
const int WAKE_SPACING = """ + str(WAKE_SPACING) + """;
const int WAKE_COUNT = """ + str(WAKE_COUNT) + """;
const int WAKE_WATER = """ + str(WAKE_WATER) + """;
const int WAKE_LEAD = """ + str(WAKE_LEAD) + """;
const int WAKE_RADIUS = """ + str(WAKE_RADIUS) + """;
uniform float uTrails;        // Wake Trails: 0 none .. 1 most bubbles trail a veil
uniform vec2 uTrailTime;      // the simulation's motion phase, as a clock: the veil's inner light drifts with the water
const float TRAIL_FADE = """ + str(TRAIL_FADE) + """;
float trailHash(float x) { return fract(sin(x * 12.9898) * 43758.5453); }
// The trail's chain: the bubble itself (k = 0), then the water it passed through, newest first.
vec3 wakePoint(int owner, int k) {
    int at = k <= 0 ? owner * WAKE_STRIDE : owner * WAKE_STRIDE + WAKE_PATH + 3 * (min(k, WAKE_POINTS) - 1);
    return vec3(ebWake[at], ebWake[at + 1], ebWake[at + 2]);
}
// Centripetal Catmull-Rom (knots by the square root of each segment's length): it never loops or overshoots where
// neighbouring segments differ greatly in length, as the bubble's own segment does just after it lays a new point
// (a uniform curve looped there in 3.2% of sampled roots, swinging the trail's root off its bubble).
vec3 wakeSpline(vec3 p0, vec3 p1, vec3 p2, vec3 p3, float u) {
    float t1 = sqrt(max(distance(p0, p1), 1e-6));
    float t2 = t1 + sqrt(max(distance(p1, p2), 1e-6));
    float t3 = t2 + sqrt(max(distance(p2, p3), 1e-6));
    float t = mix(t1, t2, u);
    vec3 a1 = mix(p0, p1, t / t1);
    vec3 a2 = mix(p1, p2, (t - t1) / (t2 - t1));
    vec3 a3 = mix(p2, p3, (t - t2) / (t3 - t2));
    vec3 b1 = mix(a1, a2, t / t2);
    vec3 b2 = mix(a2, a3, (t - t1) / (t3 - t1));
    return mix(b1, b2, (t - t1) / (t2 - t1));
}
float wakeField(int owner, int field) { return ebWake[owner * WAKE_STRIDE + field]; }
// How far the trail reaches behind its bubble, in spacings (its water so far, never more than its points span).
float trailReach(int owner) {
    return clamp(wakeField(owner, WAKE_LEAD) + wakeField(owner, WAKE_COUNT) - 1.0, 0.0, float(WAKE_POINTS - 1));
}
// The water c spacings behind the bubble, on the spline through the chain. Placed by water, never by a share of the
// chain's segments: the bubble's own segment grows as it moves and empties when it lays a point, and anything placed
// by segment slid with the bubble and jumped back at every new point (the beads' teleport, the root's snap).
vec3 trailWater(int owner, float c) {
    float lead = wakeField(owner, WAKE_LEAD);
    // The trail ends between points while its oldest water ages out (a fractional count): the path holds that end.
    int last = max(int(ceil(wakeField(owner, WAKE_COUNT) - 1e-4)), 1);
    float f = c <= lead ? c / max(lead, 1e-4) : 1.0 + (c - lead);   // 0 the bubble, k its k-th point
    f = clamp(f, 0.0, float(last));
    int i = min(int(floor(f)), last - 1);
    float t = f - float(i);
    vec3 p1 = wakePoint(owner, i), p2 = wakePoint(owner, i + 1);
    // Before the bubble's own segment the curve's neighbour is the bubble itself (p0 = p1), never a mirrored
    // phantom: when the bubble lays its next point it lays it where it is, and that same water's segment then has
    // the bubble as its neighbour, coincident with its newest point. A mirrored phantom (2 p1 - p2) bent that water
    // differently from the curve it became, and every bead in it jumped (0.22 of its bubble's radius) at each new
    // point: the idle wake teleport.
    vec3 p0 = i > 0 ? wakePoint(owner, i - 1) : p1;
    vec3 p3 = i + 2 <= last ? wakePoint(owner, i + 2) : 2.0 * p2 - p1;
    return wakeSpline(p0, p1, p2, p3, t);
}
"""
_DRIFT_PATH_GLSL = STEADY_ROUNDS_GLSL + """
layout(std430, binding=6) readonly buffer EbMaterialDrift { vec4 ebMaterialDrift[]; };
uniform int uChainDriftEnabled;
uniform int uSnowDriftOffset;
uniform int uSpeckDriftOffset;
// 0: the drift layer as integrated. Above 0: how far a layer whose history cannot advance in this context has faded
// out (fade, never vanish): its contribution scales by 1 - uDriftFadeOut and the clouds travel on the procedural
// progress it converges to (the integrated one with no phase offset), not on the held one, which no longer moves.
uniform float uDriftFadeOut;
float chainMaterialPhase(int chain) {
    return uChainDriftEnabled == 0 ? 0.0 : ebMaterialDrift[chain*PATH_NODE_COUNT+1].w * (1.0 - uDriftFadeOut);
}
vec3 chainDisplacement(int chain, float progress) {
    if(uChainDriftEnabled==0)return vec3(0.0);
    int base=chain*PATH_NODE_COUNT;
    float at=clamp((progress-ebMaterialDrift[base].w)*float(PATH_NODE_COUNT-3)+1.0,0.0,float(PATH_NODE_COUNT-1));
    int low=int(floor(at));
    return (1.0 - uDriftFadeOut)
         * mix(ebMaterialDrift[base+low].xyz,ebMaterialDrift[base+min(low+1,PATH_NODE_COUNT-1)].xyz,fract(at));
}
vec4 cloudMaterial(int encoded,int ident) {
    if (encoded==0) return vec4(0.0);
    vec4 material = ebMaterialDrift[encoded-1+ident];
    return uDriftFadeOut > 0.0 ? vec4(material.xyz * (1.0 - uDriftFadeOut), 0.0) : material;
}
// A cloud mote's progress along its path: the integrated one, or ``procedural`` without drift or while it fades out.
float cloudProgress(int encoded, vec4 material, float procedural) {
    return encoded==0 || uDriftFadeOut > 0.0 ? procedural : fract(material.w);
}
""".replace('PATH_NODE_COUNT',str(PATH_NODES))
_BEAD_GLSL = _DRIFT_PATH_GLSL + _WAKE_PATH_GLSL + f"const float CHAIN_FADE_BAND = {CHAIN_FADE_BAND:.1f};\n" + """// GPU procedural populations in the simulation's fixed physical world.
uniform vec3 uWorldCenter;
uniform vec3 uWorldHalf;
uniform vec3 uStreamWorld;
uniform vec3 uStreamAcross;
uniform vec3 uStreamDepth;
uniform vec3 uStreamSource; // same authored physical source as ordinary bubbles/specks
uniform vec3 uStreamEnd;    // same authored destination, no interior spawn origin
uniform vec2 uBeadTravel;      // integrated physical world travel, as a clock (steady_clock)
uniform int uBeadsPerChain;
uniform int uBeadCount;        // chains x beads; instances past it are marine snow
uniform float uBeadSize;       // bead size scale
uniform float uBeadScatter;    // 0 single-file chains .. 1 loose plumes widening as they rise
uniform float uStreamWander;   // Stream Wander: how far moving water carries a chain off its line (0: none)
uniform vec4 uBirthFloor;      // the ground the chains rise from: its height, its rise along x and z, and over what height they come in (0: no ground)
uniform vec4 uBirthEdge;       // where that ground ends: how far in the world's middle lies from its far edge, how that runs along x right and left of it, how far it goes toward the home view
uniform vec3 uBeadsUnderIce;   // the ice scene: the height from which a chain fades and that where it is gone; how wide a bead is seen at most, its radius at one unit off (0: no ice scene)
uniform float uLaneCount;      // how many lanes there are
uniform float uStreamLanes;    // 0 chains wherever their inlet falls .. 1 gathered into a few lanes near the stream's axis
uniform float uParticleSpread; // free chains and snow only: 1.0 original physical width
uniform int uSceneEmission; // SCENE uses whole upstream faces; BEAM remains identical
uniform vec3 uSceneFaces;    // physically valid face areas selected by Source
uniform float uChainFill;       // continuous (possibly fractional) number of visible chains
uniform float uChainActivity;   // all free chains fade together at rest; never affects attached wakes/snow
uniform float uSnowFill;        // continuous snow allocation; last mote fades at the boundary
uniform float uFizzFill;        // continuous allocation per stable wake, before ceil to integer stride
uniform float uTrailFizz;       // the bead stream inside a wake trail's veil (Wake Trails), independent of Particles
uniform vec2 uSnowDrift;       // how far snow has drifted along the stream (view units), as a clock
uniform int uSnowCount;        // instances past chains and snow are fizz: uFizzPer behind each stable wake emitter
uniform int uFizzPer;
uniform int uWakeCount;
vec4 aSphere;
float aLensRadius;
vec2 aExtra;
uint beadHash(uint x) {
    x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16;
    return x;
}
float beadRandom(int index, uint salt) {
    return float(beadHash(uint(index) * 0x9e3779b9u ^ salt * 0x85ebca6bu) & 0xffffffu) / 16777215.0;
}
// A bead that comes near the eye is drawn smaller about its middle, the more the nearer, as the scene's bubbles are
// (``extruded_bubble_shelf.held_small``): it stays a bead and never becomes a faint ring round the eye.
float beadHeld(vec3 p, float radius) {
    float much = radius / max(length(p - uEye) * uBeadsUnderIce.z, 1e-4);
    return radius * pow(1.0 + much * much * much, -1.0 / 3.0);
}
// Over the ledge the chains gather into a few columns, near and far from one another, some full and some thin
// (as many as Lane Count says, up to these).
const int COLUMNS = 6;
const float COLUMN[COLUMNS] = float[COLUMNS](0.13, -0.60, 0.92, -1.10, 0.56, -0.36);
const float LEDGE_SEEN = 29.0;    // how far off the water has taken the ledge
const int IN_COLUMN[12] = int[12](0, 1, 0, 2, 1, 3, 0, 4, 1, 2, 5, 0);
void beadInstance() {
    vec3 path = uStreamEnd - uStreamSource;
    float pathLength = length(path);
    // A zero path is only for isolated legacy GPU diagnostics that do not set
    // the new uniforms. Production always supplies two distinct authored nodes.
    bool pathEnabled = pathLength > 0.001;
    vec3 along = pathEnabled ? path / pathLength : normalize(uStreamWorld);
    vec3 across = uStreamAcross;
    vec3 depthAxis = uStreamDepth;
    if (gl_InstanceID < uBeadCount) {
        int chain = gl_InstanceID / uBeadsPerChain;
        int k = gl_InstanceID - chain * uBeadsPerChain;
        vec3 centre = uWorldCenter + uWorldHalf * (vec3(beadRandom(chain, 1u), beadRandom(chain, 2u),
                                                                     beadRandom(chain, 3u)) * 2.0 - 1.0);
        float scale = 1.0;
        vec4 sceneEntry = sceneInlet(beadRandom(chain, 31u),
                                     vec2(beadRandom(chain, 32u), beadRandom(chain, 33u)),
                                     along, uWorldCenter, uWorldHalf, uSceneFaces);
        float span = uSceneEmission == 1 ? sceneEntry.w
                   : (pathEnabled ? pathLength : 2.0 * length(uWorldHalf));
        float cycle = uSceneEmission == 1 ? sceneCycle(span) : span;   // N5.6: never wrapped within a frame
        float slot = (float(k) + 0.6 * beadRandom(chain * 977 + k, 4u)) / float(uBeadsPerChain);
#ifdef EB_CLEAR_GLASS
        slot += uStreamWander * 0.045 * sin(18.8495559 * slot + 6.2832 * beadRandom(chain, 46u));      // bunched
        if (uBirthFloor.w > 0.0) slot += 2.6 * (beadRandom(chain * 977 + k, 53u) - 0.5) / float(uBeadsPerChain);
#endif
        float progress = fract(slot + clockFract(uBeadTravel, scale * mix(0.7, 1.3, beadRandom(chain, 5u)) / cycle)
                               + chainMaterialPhase(chain));
        float s = progress * cycle;
        float phase = 6.2832 * beadRandom(chain, 6u);
        // The same free-chain shape, but travel now follows the authored finite Source -> End.
        float arc = sin(s / scale * 0.23 + phase + clockAngle(uBeadTravel, 0.025)) * 0.09
                  + sin(s / scale * 0.45 + phase * 1.7) * 0.01;
        float pathWidth = min(uWorldHalf.x, uWorldHalf.z) * 0.28 * uParticleSpread;
        vec3 sourceLine = uSceneEmission == 1 ? sceneEntry.xyz + along * s
                        : (pathEnabled ? mix(uStreamSource, uStreamEnd, progress)
                                       : centre + along * (s - 0.5 * span));
        vec3 p = sourceLine
               + across * ((pathEnabled && uSceneEmission == 0) ? (beadRandom(chain, 1u) * 2.0 - 1.0) * pathWidth : 0.0)
               + depthAxis * ((pathEnabled && uSceneEmission == 0) ? (beadRandom(chain, 3u) * 2.0 - 1.0) * pathWidth : 0.0)
               + across * 1.15 * scale * (arc + (beadRandom(chain * 977 + k, 7u) - 0.5) * 0.035)
               + depthAxis * (beadRandom(chain * 977 + k, 8u) - 0.5) * 0.1 * scale;
        float laneFade = 1.0;
        if (uStreamLanes > 0.0) {
            // Stream Lanes (deep red ocean goal): the chains gather into a few lanes running along the stream near
            // its authored axis, so their beads read as dense chains in distinct lanes rather than scattered
            // glitter. Only the chain's line moves (across the stream); its own sway, jitter and plume stay.
            vec3 axisPoint = 0.5 * (uStreamSource + uStreamEnd);
            vec3 rel = sourceLine - axisPoint;
            rel -= along * dot(rel, along);
            vec3 side = normalize(across - along * dot(across, along));
            vec3 deep = cross(along, side);
            int lane = int(beadRandom(chain, 41u) * uLaneCount);
            float spread = min(uWorldHalf.x, min(uWorldHalf.y * 2.0, uWorldHalf.z)) * 0.5;
            vec3 laneAt = side * (beadRandom(lane, 42u) * 2.0 - 1.0) * spread
                        + deep * (beadRandom(lane, 43u) * 2.0 - 1.0) * spread * 0.6
                        + (side * (beadRandom(chain, 44u) - 0.5) + deep * (beadRandom(chain, 45u) - 0.5)) * 0.9;
            p += (laneAt - rel) * uStreamLanes;
            // A gathered chain may start inside the water rather than at a wall: it grows in and thins out over
            // a fifth of its run instead of the wall's few radii (fade, never pop).
            laneFade = mix(1.0, smoothstep(0.0, 0.2, progress) * (1.0 - smoothstep(0.8, 1.0, progress)), uStreamLanes);
        }
#ifdef EB_CLEAR_GLASS
        {
            // Long slow bends a whole lane shares, and a shorter one each chain adds.
            float lanePhase = 6.2832 * beadRandom(int(beadRandom(chain, 41u) * uLaneCount), 47u);
            vec2 bend = vec2(0.75 * sin(0.43 * s + lanePhase + clockAngle(uBeadTravel, 0.03)) + 0.16 * sin(1.30 * s + phase),
                             0.55 * cos(0.37 * s + 1.7 * lanePhase) + 0.14 * cos(1.10 * s + 1.3 * phase));
            p += uStreamWander * (across * bend.x + depthAxis * bend.y);
        }
#endif
        int drifts = chain;
        float run = progress, gap = 1.0;
        if (uBirthFloor.w > 0.0 && uStreamLanes > 0.0) {
            // A block of its own: the lanes' own sums above must round as they always did. A column bends, drifts and
            // breaks off by where a bead is, not by how long it has risen, so its chains stay together.
            int column = IN_COLUMN[chain % 12] % clamp(int(uLaneCount), 1, COLUMNS);
            vec3 middle = 0.5 * (uStreamSource + uStreamEnd), side = normalize(across - along * dot(across, along)), deep = cross(along, side);
            float spread = min(uWorldHalf.x, min(uWorldHalf.y * 2.0, uWorldHalf.z)) * 0.5, turn = 6.2832 * beadRandom(column, 47u);
            float whole = 2.0 * dot(abs(along), uWorldHalf);
            run = clamp(dot(sourceLine - uWorldCenter, along) / max(whole, 1e-3) + 0.5, 0.0, 1.0);
            float at = run * whole;
            vec3 there = middle + along * dot(sourceLine - middle, along)
                       + side * (COLUMN[column] * spread + (beadRandom(chain, 44u) - 0.5) * 0.45 + (beadRandom(column, 54u) - 0.5) * 0.16 * (at - 0.5 * whole))   // no two lean alike
                       + deep * ((beadRandom(column, 43u) * 2.0 - 1.0) * spread * 0.6 + (beadRandom(chain, 45u) - 0.5) * 0.45)
                       + across * (1.15 * (arc + (beadRandom(chain * 977 + k, 7u) - 0.5) * 0.035)
                                   + uStreamWander * (0.75 * sin(0.43 * at + turn + clockAngle(uBeadTravel, 0.03)) + 0.16 * sin(1.30 * s + phase)))
                       + depthAxis * ((beadRandom(chain * 977 + k, 8u) - 0.5) * 0.1
                                      + uStreamWander * (0.55 * cos(0.37 * at + 1.7 * turn) + 0.14 * cos(1.10 * s + 1.3 * phase)));
            p = mix(p, there, uStreamLanes);
            drifts = column;
            float gaps = mix(2.6, 5.6, beadRandom(column, 56u));
            gap = smoothstep(0.30, 0.46, beadRandom(chain * 977 + k / 6, 52u))
                * mix(0.10, 1.0, smoothstep(0.05, 0.34, 0.5 + 0.5 * sin(6.2832 * (at / gaps - clockFract(uBeadTravel, 1.0 / gaps) + beadRandom(column, 55u)))));
        }
        if (uBeadScatter > 0.0) {
            // A plume: each bead's own (Gaussian) place across and in depth, widening as the chain rises. Stable per
            // bead, so the plume flows rather than flickers.
            vec2 g = sqrt(-2.0 * log(max(beadRandom(chain * 977 + k, 25u), 1e-6)))
                   * vec2(cos(6.2832 * beadRandom(chain * 977 + k, 26u)), sin(6.2832 * beadRandom(chain * 977 + k, 26u)));
            float plume = uBeadScatter * 0.55 * scale * (0.2 + 0.8 * progress);
            p += across * g.x * plume + depthAxis * g.y * plume;
        }
        vec3 undrifted = p;
        p += chainDisplacement(drifts, run);
        // A whole-chain lifetime, independent for each stable seed; both population changes and
        // cycling cohorts fade in and out, not jump through integer chain draw-count changes.
        float life = fract(clockFract(uBeadTravel, 0.035) + beadRandom(chain, 24u));
        float lifetimeFade = smoothstep(0.0, 0.18, life) * (1.0 - smoothstep(0.82, 1.0, life));
        // The population's edge fades across a band of chains (chain_opacity in extruded_bubble_material_paths).
        float band = clamp(2.0 * uChainFill, 1.0, CHAIN_FADE_BAND);
        vOpacity = clamp((uChainFill - (float(chain) + 0.5)) / band + 0.5, 0.0, 1.0) * lifetimeFade * uChainActivity;
        if (uStreamLanes > 0.0) vOpacity *= laneFade;
        float size = mix(0.014, 0.040, beadRandom(chain, 9u)) * uBeadSize;
        float px = size * pow(mix(0.3, 1.4, beadRandom(chain * 977 + k, 10u)), 1.5)
                 * (beadRandom(chain * 977 + k, 11u) > 0.94 ? 2.4 : 1.0);
#ifdef EB_CLEAR_GLASS
        px *= mix(1.0, 0.45 + 1.9 * pow(beadRandom(chain * 977 + k, 48u), 2.5), uStreamWander);    // few large
#endif
        if (uSceneEmission == 1) {
            vOpacity *= scenePathFade(p, uWorldCenter, uWorldHalf, s, span, px)
                      * driftWallFade(p, undrifted, uWorldCenter, uWorldHalf);
        } else {
            float ends = smoothstep(0.0, 0.10, progress) * (1.0 - smoothstep(0.84, 1.0, progress));
            vec3 edge = abs((p - uWorldCenter) / uWorldHalf);
            float boundary = 1.0 - smoothstep(0.9, 1.0, max(edge.x, max(edge.y, edge.z)));
            vOpacity *= ends * boundary;
        }
        if (uBirthFloor.w > 0.0) {               // nothing under the ground or half through it: they come in over it
            float over = p.y - px - uBirthFloor.x - dot(uBirthFloor.yz, p.xz), eyeOver = uEye.y - uBirthFloor.x - dot(uBirthFloor.yz, uEye.xz);
            float foot = 0.0;                    // a column breaks off on its way up, never at its foot: it stands on the ground
            // Past the far edge the ground falls away, and a column there comes up from behind the rock.
            float past = max(-(p.z + uBirthEdge.x + uBirthEdge.y * max(p.x, 0.0) + uBirthEdge.z * min(p.x, 0.0)), 0.0);
            vOpacity *= smoothstep(0.0, uBirthFloor.w, over + 0.35 * past - 3.6 * uBirthFloor.w * beadRandom(chain, 48u) * beadRandom(chain * 977 + k, 49u));   // no line they all start from
            if (over < eyeOver) {                // nor against it: a speck of light before the rock looks printed on it
                // How far over the rock's outline it is seen, as a slope: the outline is the far edge (worn round a little
                // before it), or where the water takes the rock, whichever is nearer.
                vec2 way = p.xz - uEye.xz;
                float away = max(length(way), 0.1), runs = p.x > 0.0 ? uBirthEdge.y : uBirthEdge.z;
                way /= away;
                float ends = max(uEye.z + uBirthEdge.x + runs * uEye.x, 1.0) / max(-(way.y + runs * way.x), 1e-3);
                float seen = eyeOver / clamp(ends - 2.0, 1.0, LEDGE_SEEN) - (eyeOver - over) / away;
                float meets = uEye.z + way.y * away * eyeOver / (eyeOver - over);
                vOpacity *= 1.0 - (1.0 - smoothstep(-0.034, -0.008, seen)) * smoothstep(-0.6, 0.6, uBirthEdge.w - meets);
                foot = 1.0 - smoothstep(0.0, 0.045, seen);
            }
            vOpacity *= mix(gap, 1.0, foot);
        }
        if (uBeadsUnderIce.z > 0.0) {            // gone before it reaches the floes, and before the eye as the lumps are
            vOpacity *= 1.0 - smoothstep(uBeadsUnderIce.x, uBeadsUnderIce.y, p.y);
            vOpacity *= smoothstep(3.0, 6.0, -(uWorldToView * (p - uEye)).z);
            px = beadHeld(p, px);
        }
        aSphere = vec4(p, px);
        aExtra = vec2(beadRandom(chain * 977 + k, 12u), 3.0); // stable environment-lit micro-glass
        return;
    }
    if (gl_InstanceID >= uBeadCount + uSnowCount) {
        // Fizz: a wake of tiny bubbles streaming off behind each bubble (against the stream), widening as it falls
        // behind and flowing back along it with the water's travel.
        int f = gl_InstanceID - uBeadCount - uSnowCount;
        if (uFizzPer <= 0) { aSphere = vec4(0.0); aExtra = vec2(0.0); vOpacity = 0.0; return; }
        int owner = f / uFizzPer;
        int k = f - owner * uFizzPer;
        if (owner >= uWakeCount) { aSphere = vec4(0.0); aExtra = vec2(0.0); vOpacity = 0.0; return; }
        // Stable emitter records survive a parent popping, fusing, leaving or changing shell-array slot.
        vec3 centre = vec3(ebWake[owner * WAKE_STRIDE], ebWake[owner * WAKE_STRIDE + 1], ebWake[owner * WAKE_STRIDE + 2]);
        float r = ebWake[owner * WAKE_STRIDE + 3];
        int seed = int(uint(ebWake[owner * WAKE_STRIDE + 4]) * 131u + uint(k));
        float retirement = ebWake[owner * WAKE_STRIDE + 5]; // -1 live, 0..1 dissolving from front to back
        float sourceAlpha = ebWake[owner * WAKE_STRIDE + 6];
        float nominalRadius = ebWake[owner * WAKE_STRIDE + 7];
        vec3 view = uWorldToView * (centre - uEye);
        float pixels = r / (uPixel * framedPixelDepth(max(-view.z, 0.1)));
        // Larger bubbles shed a fuller wake; giants and specks none.
        float share = clamp((r - 0.08) / 0.5, 0.0, 1.0);
        float population = 1.0 - smoothstep(0.30 + 0.65 * share, 0.40 + 0.65 * share, beadRandom(seed, 18u));
        // Parent reaction moves the attachment point, not the whole trail's size/shape.
        float reach = nominalRadius * 9.0;
        float along_ = pow(fract(beadRandom(seed, 19u) + clockFract(uBeadTravel, 0.05 / max(reach, 1e-3))), 0.7) * reach;
        float spread = nominalRadius * (0.15 + along_ / reach * 0.8);
        vec2 g = sqrt(-2.0 * log(max(beadRandom(seed, 20u), 1e-6))) * vec2(cos(6.2832 * beadRandom(seed, 21u)),
                                                                         sin(6.2832 * beadRandom(seed, 21u)));
        vec3 p = centre - along * (r + along_) + across * (g.x * spread + sin(along_ / nominalRadius) * nominalRadius * 0.3)
               + depthAxis * g.y * spread * 0.6;
        bool trailed = ebWake[owner * WAKE_STRIDE + 8] > 0.5;
        vec4 shape = vec4(trailed ? 1.0 : 0.0, 0.0, 0.0, 0.0);
        float trailEnds = 1.0;
        if (trailed) {
            // Inside its veil: microbubbles left in the water. Each stays where it was left (drifting only with the
            // water) while its bubble moves away; once the trail has left it behind, it is born again at the bubble.
            float span = float(WAKE_POINTS - 1);
            float water = wakeField(owner, WAKE_WATER);
            float c = fract(beadRandom(seed, 19u) + water / span) * span;      // spacings behind the bubble
            float reachNow = trailReach(owner);
            float st = c / span;
            along_ = st * reach;
            vec3 tangent = trailWater(owner, c + 0.2) - trailWater(owner, max(c - 0.2, 0.0));
            tangent = dot(tangent, tangent) > 1e-10 ? normalize(tangent) : vec3(0.0, -1.0, 0.0);
            // Its place across the veil: a stable random offset with the trail's own direction projected out, so it
            // turns with the trail continuously whatever way the trail points. A side axis crossed with a fixed
            // reference (z, blended to x) ran parallel to the tangent on a cone of directions and flipped every bead
            // across the trail in one frame (the idle wake teleport, worse behind big bubbles). 0.863 keeps the
            // spread's mean square of the old side/deep (1, 0.7) offsets.
            vec3 scatter = vec3(g, sqrt(-2.0 * log(max(beadRandom(seed, 29u), 1e-6)))
                                       * cos(6.2832 * beadRandom(seed, 30u)));
            vec3 offset = (scatter - tangent * dot(scatter, tangent)) * 0.863;
            float body = wakeField(owner, WAKE_RADIUS);
            p = trailWater(owner, c) + offset * mix(body * 0.45, nominalRadius * 0.12, sqrt(st));
            // Born at the bubble, gone where the trail ends (or before the trail has reached it).
            // Born at the bubble; thinning with the sheet down the trail (gone before the trail has reached it).
            trailEnds = smoothstep(0.0, 0.4, c) * (1.0 - smoothstep(TRAIL_FADE * reachNow, reachNow, c));
        }
        float size = nominalRadius * mix(0.04, 0.08, beadRandom(seed, 22u))
                   * uBeadSize * (1.0 - 0.5 * along_ / reach);
        // A trail's stream reads as glass beads (the goals' columns): larger, with a few larger still.
        if (shape.x > 0.5) size *= mix(1.6, 2.6, beadRandom(seed, 27u)) * (beadRandom(seed, 28u) > 0.9 ? 1.6 : 1.0);
        if (uBeadsUnderIce.z > 0.0) size = beadHeld(p, size);
        // Front = near the former source (along_/reach = 0). The dissolve walks down the remaining tail.
        float tail = along_ / reach;
        float ends = trailed ? trailEnds : smoothstep(0.0, 0.08, tail) * (1.0 - smoothstep(0.85, 1.0, tail));
        float headToTail = retirement < 0.0 ? 1.0
                         : smoothstep(retirement - 0.08, retirement + 0.12, tail);
        float fill = shape.x > 0.5 ? max(uFizzFill, uTrailFizz) : uFizzFill;
        // A trail's own stream is dense from the bubble back (the goals' bead columns), whoever its size.
        float streamed = shape.x > 0.5 ? max(population, 0.85) : population;
        vOpacity = sourceAlpha * ends * headToTail * streamed * clamp(fill - float(k), 0.0, 1.0);
        // Keep even the half-pixel raster footprint strictly below the fading parent's.
        // A tiny/transparent parent cannot acquire equal-sized beads during birth or retirement.
        float parentPixels = pixels;
        float beadPixels = max(size / (uPixel * framedPixelDepth(max(-(uWorldToView * (p - uEye)).z, 0.1))), 0.5);
        float parentGuard = smoothstep(1.05, 1.4, parentPixels / beadPixels);
        vOpacity *= parentGuard;
        if (size >= r) { size = 0.0; vOpacity = 0.0; }
        aSphere = vec4(p, size);
        aExtra = vec2(beadRandom(seed, 23u), 3.0); // micro-glass, same medium and lighting, stable sparkle
        return;
    }
    // Free marine snow: the same source/exit volume as bubbles, chains and
    // decorative specks. Stable seeds recycle ONLY through zero-opacity ends.
    // Attached fizz above deliberately remains sourced at its stable parent.
    int i = gl_InstanceID - uBeadCount;
    vOpacity = clamp(uSnowFill - float(i), 0.0, 1.0);
    vec3 seed = vec3(beadRandom(i, 13u), beadRandom(i, 14u), beadRandom(i, 15u));
    vec4 material=cloudMaterial(uSnowDriftOffset,i);
    vOpacity *= step(0.0,material.w); // actual recycled material starts invisibly at its inlet
    vec3 p;
    if (uSceneEmission == 1) {
        vec4 sceneEntry = sceneInlet(beadRandom(i, 34u), seed.xz, along, uWorldCenter, uWorldHalf, uSceneFaces);
        float cycle = sceneCycle(sceneEntry.w);
        float progress = cloudProgress(uSnowDriftOffset, material, fract(seed.y + clockFract(uSnowDrift, 1.0 / cycle)));
        p = sceneEntry.xyz + along * (progress * cycle);
        vec3 undrifted = p;
        p += material.xyz;
        vOpacity *= scenePathFade(p, uWorldCenter, uWorldHalf, progress * cycle, sceneEntry.w, 0.005)
                  * driftWallFade(p, undrifted, uWorldCenter, uWorldHalf);
    } else if (pathEnabled) {
        float progress = cloudProgress(uSnowDriftOffset, material, fract(seed.y + clockFract(uSnowDrift, 1.0 / pathLength)));
        float width = min(uWorldHalf.x, uWorldHalf.z) * 0.46 * uParticleSpread;
        p = mix(uStreamSource, uStreamEnd, progress)
          + across * (seed.x * 2.0 - 1.0) * width
          + depthAxis * (seed.z * 2.0 - 1.0) * width;
        p += material.xyz;
        vOpacity *= smoothstep(0.0, 0.14, progress)
                  * (1.0 - smoothstep(0.82, 1.0, progress));
    } else {
        // Retains the original contract for old native bead diagnostic tests.
        vec3 pace = along / (2.0 * uWorldHalf);
        vec3 at = fract(seed + vec3(clockFract(uSnowDrift, pace.x), clockFract(uSnowDrift, pace.y), clockFract(uSnowDrift, pace.z)));
        p = uWorldCenter + (at * 2.0 - 1.0) * uWorldHalf;
    }
    if (uSceneEmission != 1) {
        vec3 edge = abs((p - uWorldCenter) / uWorldHalf);
        vOpacity *= 1.0 - smoothstep(0.9, 1.0, max(edge.x, max(edge.y, edge.z)));
    }
    aSphere = vec4(p, 0.005);
    aLensRadius = aSphere.w;
    aExtra = vec2(beadRandom(i, 17u), 1.0);
}
"""
_SPECK_GLSL = _DRIFT_PATH_GLSL + """// Particulate in the same fixed water domain, with seeded stream-aligned clouds.
uniform vec3 uStreamWorld;     // the stream's unit direction in the world
uniform vec3 uStreamAcross;
uniform vec3 uWorldCenter;
uniform vec3 uWorldHalf;
uniform float uWorldUnit;
uniform vec2 uSpeckTravel;     // integrated physical travel at 30% of the bubble stream, as a clock
uniform float uParticleSpread; // transverse width only; no change to music, lifetime or speed
uniform int uSceneEmission; // world-wide boundary inlet when SCENE
uniform vec3 uSceneFaces;    // physically valid face areas selected by Source
uniform vec3 uSpeckSource;       // world source of seeded particulate paths
uniform vec3 uSpeckEnd;          // world end and fade-out region
uniform float uWarmShare;      // share lit in the particle colour
uniform vec3 uClouds;          // cloud contrast, floor, glow
uniform float uBandFreq;
uniform float uBandGather;      // SCENE: 0 the bands vary the field's glow .. 1 they gather the specks themselves
uniform float uSpeckSize;
vec4 aPoint;
vec4 aLook;
uint speckHash(uint x) {
    x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16;
    return x;
}
float speckRandom(int index, uint salt) {
    return float(speckHash(uint(index) * 0x9e3779b9u ^ salt * 0x85ebca6bu) & 0xffffffu) / 16777215.0;
}
vec2 speckGauss(int index, uint salt) {
    float r = sqrt(-2.0 * log(max(speckRandom(index, salt), 1e-7)));
    float a = 6.2831853 * speckRandom(index, salt + 1u);
    return r * vec2(cos(a), sin(a));
}
void speckInstance() {
    int i = gl_InstanceID;
    vec3 seed = vec3(speckRandom(i,1u),speckRandom(i,3u),speckRandom(i,5u));
    vec3 anchor = (seed * 2.0 - 1.0) * uWorldHalf;
    vec3 along = uStreamWorld;
    vec3 across = uStreamAcross;
    float a = dot(anchor, across) / uWorldUnit, b = dot(anchor, along) / uWorldUnit;
    float phase = a * uBandFreq + 1.4 * sin(b * 2.3 + a * 3.0) + 0.8 * sin(b * 5.1 - a * 7.0);
    float clouds = pow(clamp(0.5 + 0.5 * sin(phase), 0.0, 1.0), uClouds.x);
    // BEAM retains its authored, cloud-shaped particle bands. SCENE's whole-
    // face inlet must not turn into a few isolated patches merely because the
    // old BEAM cloud rejection mask drops whole instances. In SCENE the same
    // authored band variation modulates light, not spatial admission; a stable
    // deterministic threshold bounds speck work without camera-dependent births.
    float sceneKeep = clamp(uClouds.y + 0.45 * uClouds.z, 0.35, 0.9);
    // Band Gathering asks for exactly those patches: the diagonal bands with dark water between them (lab, sixth
    // mock), gathering the specks into the clouds as BEAM does.
    bool kept = speckRandom(i, 6u) < (uSceneEmission == 1 ? mix(sceneKeep, uClouds.y + 0.88 * clouds, uBandGather)
                                                         : uClouds.y + 0.88 * clouds);
    // Along the exact Stream Source -> End path. Cohorts recycle *after* fading
    // at End and *before* fading in at Source, avoiding static midpoint debris.
    vec3 path = uSpeckEnd - uSpeckSource;
    float lengthPath = max(length(path), 0.001);
    vec3 pathDir = path / lengthPath;
    vec3 side = normalize(abs(pathDir.y) < 0.9 ? cross(pathDir, vec3(0.0, 1.0, 0.0))
                                                   : cross(pathDir, vec3(0.0, 0.0, 1.0)));
    vec3 depthAxis = normalize(cross(pathDir, side));
    vec4 sceneEntry = sceneInlet(speckRandom(i, 23u), seed.xz, pathDir,
                                  uWorldCenter, uWorldHalf, uSceneFaces);
    vec4 material=cloudMaterial(uSpeckDriftOffset,i);
    float cycle = uSceneEmission == 1 ? sceneCycle(sceneEntry.w) : lengthPath;
    float progress = cloudProgress(uSpeckDriftOffset, material, fract(seed.y + clockFract(uSpeckTravel, 1.0 / cycle)));
    float sideWidth = min(uWorldHalf.x, uWorldHalf.z) * 0.52 * uParticleSpread;
    vec3 p = uSceneEmission == 1 ? sceneEntry.xyz + pathDir * (progress * cycle)
             : mix(uSpeckSource, uSpeckEnd, progress)
               + side * (seed.x * 2.0 - 1.0) * sideWidth
               + depthAxis * (seed.z * 2.0 - 1.0) * sideWidth;
    vec3 undrifted = p;
    p += material.xyz;
    float radius = pow(mix(0.25, 1.1, speckRandom(i, 8u)), 1.3) * 0.025 * uSpeckSize;
    float ends;
    if (uSceneEmission == 1) {
        ends = scenePathFade(p, uWorldCenter, uWorldHalf, progress * cycle, sceneEntry.w,
                             radius * uParticleRadiusShare)
             * driftWallFade(p, undrifted, uWorldCenter, uWorldHalf);
    } else {
        vec3 edge = abs((p - uWorldCenter) / uWorldHalf);
        float boundsFade = 1.0 - smoothstep(0.88, 1.0, max(edge.x, max(edge.y,edge.z)));
        ends = smoothstep(0.00, 0.12, progress)
             * (1.0 - smoothstep(0.82, 1.0, progress)) * boundsFade;
    }
    float cloudLight = uSceneEmission == 1 ?
        (0.35 + uClouds.z * (0.45 + 0.55 * clouds)) : (0.35 + uClouds.z * clouds);
    float bright = exp(0.7 * speckGauss(i, 9u).x) * cloudLight * ends * step(0.0,material.w);
    aPoint = vec4(p, kept ? radius : 0.0);
    aLook = vec4(kept ? bright : 0.0, speckRandom(i, 11u) < uWarmShare ? 1.0 : 0.0, speckRandom(i, 12u), 0.0);
}
"""

TRAIL_SEGMENTS = 40
TRAIL_VERTEX_BODY = FRAMED_CAMERA_GLSL + """
uniform mat3 uWorldToView;
uniform vec3 uEye;
uniform mat4 uProjection;
uniform float uPixel;         // view units per pixel at unit distance
uniform float uFocus;         // the bubbles' near defocus (shared): a blurred bubble trails a blurred wake
uniform float uAperture;
uniform float uNearCoc;
uniform float uNearMax;
uniform float uTrailOpacity;  // Trail Opacity: how much of each veil shows (its beads have their own)
""" + SCENE3D_SPHERES_VERTEX_GLSL + _WAKE_PATH_GLSL + """
const int SEGMENTS = """ + str(TRAIL_SEGMENTS) + """;
out vec2 vAcross;             // across the veil (-1..1), along it (0 at the bubble .. 1)
out float vDepth;
out float vWidthPx;           // the veil's half-width on screen here
out float vAlong;             // place in the water along the trail, in its bubble's radii (the strands stay put)
flat out float vBlur;         // its bubble's near-defocus circle (pixels)
out float vUnder;             // distance below the bubble's centre, in its radii (inside the bubble below 1)
out float vHalf;              // the sheet's half-width here, in its bubble's radii
flat out float vStrength;
flat out float vShapeSeed;
void main() {
    int owner = gl_InstanceID, base = owner * WAKE_STRIDE;
    float r = ebWake[base + 3], retirement = ebWake[base + 5], alpha = ebWake[base + 6], nominal = ebWake[base + 7];
    float trailed = ebWake[base + 8], spacing = wakeField(owner, WAKE_SPACING);
    float reachNow = trailReach(owner), trailLength = reachNow * spacing;
    float seed = trailHash(ebWake[base + 4] * 0.618034 + 0.17);
    float fade = retirement < 0.0 ? 1.0 : 1.0 - retirement;
    // A newborn trail grows out of its bubble as the bubble moves away (never popping in at full length).
    vStrength = trailed * alpha * fade * (0.7 + 0.3 * trailHash(seed * 7.1)) * min(1.0, uTrails * 1.5) * uTrailOpacity
              * smoothstep(0.0, 2.0 * nominal, trailLength);
    vec3 bubble = uWorldToView * (vec3(ebWake[base], ebWake[base + 1], ebWake[base + 2]) - uEye);
    vBlur = min(sceneNearCircle(-bubble.z - r, uFocus, uAperture, uNearCoc), uNearMax);
    vShapeSeed = seed;
    int i = gl_VertexID >> 1;
    float sideSign = (gl_VertexID & 1) == 0 ? -1.0 : 1.0;
    float s = float(i) / float(SEGMENTS);
    float c = s * reachNow;                                         // spacings behind the bubble
    float dc = max(0.02 * reachNow, 0.05);
    vec3 here = uWorldToView * (trailWater(owner, c) - uEye);
    vec3 next = uWorldToView * (trailWater(owner, min(c + dc, reachNow)) - uEye);
    vec3 previous = uWorldToView * (trailWater(owner, max(c - dc, 0.0)) - uEye);
    vec3 tangent = next - previous;
    tangent = dot(tangent, tangent) > 1e-12 ? normalize(tangent) : vec3(0.0, -1.0, 0.0);
    vec3 across = normalize(cross(tangent, normalize(-here)));
    // A sheet of disturbed water hanging from the bubble: its edges leave the bubble's widest point (its full width,
    // at its centre plane) and curve inward under it, then run on as a long, slowly narrowing sheet.
    float d = c * spacing / max(r, 1e-4);                           // distance down, in bubble radii (real)
    // At the bubble the edges meet its true outline: a sphere's perspective silhouette is wider than a sheet through
    // its centre by 1 / sqrt(1 - (r / D)^2) (a visible pixel gap on nearer bubbles otherwise).
    vec3 bubble_ = uWorldToView * (vec3(ebWake[base], ebWake[base + 1], ebWake[base + 2]) - uEye);
    float outline = inversesqrt(max(1.0 - r * r / max(dot(bubble_, bubble_), 1e-6), 0.05));
    // The root follows the bubble as it swells with the music; the body its size followed slowly.
    float body = mix(r, wakeField(owner, WAKE_RADIUS), smoothstep(0.5, 2.0, d));
    float width = body * (0.72 + 0.28 * exp(-0.6 * d * d)) * (1.0 - 0.45 * pow(s, 1.6))
                * mix(outline, 1.0, smoothstep(0.0, 1.5, d)) + nominal * 0.05 * smoothstep(0.0, 1.0, d);
    vUnder = d;
    vHalf = width / max(r, 1e-4);
    vWidthPx = width / (uPixel * framedPixelDepth(max(-here.z, 0.1)));
    vAcross = vec2(sideSign, s);
    vAlong = (wakeField(owner, WAKE_WATER) - c) * spacing / max(nominal, 1e-3);   // fixed in the water
    vDepth = -here.z;
    gl_Position = vStrength > 0.0 && here.z < -0.05
                ? uProjection * vec4(here + across * sideSign * width, 1.0) : vec4(2.0, 2.0, 2.0, 1.0);
}
"""
TRAIL_FRAGMENT_BODY = (SCENE3D_SPHERES_GLSL + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + COMMON
                       + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
uniform sampler2D uBackground;
uniform vec2 uTargetSize;
uniform vec2 uTrailTime;
const float TRAIL_FADE = """ + str(TRAIL_FADE) + """;
in vec2 vAcross;
in float vDepth;
in float vWidthPx;
in float vAlong;
flat in float vBlur;
in float vUnder;
in float vHalf;
flat in float vStrength;
flat in float vShapeSeed;
void main() {
    // Interpolation overshoots the strip's ends by a hair: clamp before any pow (a negative base drew black pixels).
    float s = clamp(vAcross.y, 0.0, 1.0);
    float x = clamp(vAcross.x, -1.0, 1.0);
    float pixel = clamp(1.0 / max(vWidthPx, 1e-3), 1e-3, 1.0);       // one screen pixel, across the sheet
    float blur = clamp(vBlur / max(vWidthPx, 1e-3), 0.0, 1.0);         // its bubble's defocus, across the sheet
    float sharp = 1.0 / (1.0 + 0.5 * vBlur);                          // fine detail a defocused wake keeps
    // Whole from the bubble, thinning away toward the tail.
    // Thinning gently from under a third of the way down, over the whole rest of its length.
    float fade = smoothstep(0.0, 0.02, s) * (1.0 - smoothstep(TRAIL_FADE, 1.0, s));
    // A sheet of clear disturbed water with real edges: it ends crisply (antialiased to a pixel), never a blur.
    float body = 1.0 - smoothstep(1.0 - 1.5 * pixel - blur, 1.0, abs(x));
    // Its two walls, seen edge-on, catch the light as fine bright rims (the goals' glassy outlines).
    float rimWidth = max(1.4 * pixel + blur, 0.05);
    float rim = exp(-pow((1.0 - abs(x)) / rimWidth, 2.0)) * body * mix(1.0, sharp, 0.7);
    // Inside, the light the water focuses runs down it in fine strands (the caustic web drawn out along the flow):
    // they meander, fan apart down the trail, and come and go as the water carries them.
    vec2 q = vec2(x * (1.6 + 1.2 * s) + vShapeSeed * 9.0, vAlong * 0.16);
    float web = waterCaustics(vec2(q.x * 2.2, q.y), uTrailTime, 0.12, vShapeSeed * 5.0);
    float strands = pow(web, 5.0) * body * sharp;
    float fine = 0.0;
    vec2 strand, strandWidth;
    strand.x = (x * (1.0 + 0.8 * s) + (skyNoise2(vec2(vAlong * 0.18, vShapeSeed * 17.0), 191u) - 0.5)) * 2.5
               + vShapeSeed * 5.0;
    strand.y = (x * (1.0 + 0.8 * s) + (skyNoise2(vec2(vAlong * 0.18 + 7.1, vShapeSeed * 17.0 + 3.0), 191u) - 0.5))
               * 4.5 + vShapeSeed * 5.0 + 0.37;
    strandWidth = fwidth(strand);
    for (int k = 0; k < 2; ++k) {
        float u = strand[k];
        float line = 1.0 - smoothstep(0.0, 1.3, abs(fract(u) - 0.5) / max(strandWidth[k], 1e-4));
        float presence = smoothstep(0.4, 0.8, skyNoise2(vec2(vAlong * 0.12,
                                                             floor(u) * 3.7 + vShapeSeed * 11.0 + float(k) * 19.0), 197u));
        // Every strand runs unbroken out of the bubble's underside, coming and going only farther down.
        presence = mix(1.0, presence, smoothstep(1.2, 3.0, vUnder));
        fine += line * presence * (0.6 - 0.2 * float(k));
    }
    fine *= body * smoothstep(0.85, 0.55, abs(x)) * sharp;
    // Narrower than a few pixels it is one fine thread: keep its rim, lose the inside.
    float resolved = smoothstep(2.0, 6.0, vWidthPx);
    // A wake spanning much of the frame (a big bubble right by the lens) reads only as stray lines across the view:
    // it fades out as it widens, as such bubbles themselves do.
    float strength = vStrength * fade * (1.0 - smoothstep(0.06, 0.16, vWidthPx / max(uTargetSize.y, 1.0)));
    // The water bends what lies behind it like a clear tube (strongest toward its sides).
    vec2 acrossScreen = vec2(dFdx(x), dFdy(x));
    acrossScreen = acrossScreen / max(length(acrossScreen), 1e-6);
    // Under the bubble's own lower half only the walls show (its sides running on into the sheet): the sheet's water,
    // its bend and its inside appear below the bubble, never as a milky fill or a seam across it.
    // The wake comes out of the bubble, not after it: its water and strands rise into the bubble's lower half (seen
    // through its glass), so no dark band of empty water separates the bubble's outline from its wake.
    // Hidden only where it lies inside the bubble's outline (no milky glass); in the crescent between the bubble's
    // curving lower outline and the sheet's straight edges the water shows, filling right up to the bubble's side (it
    // was hidden there too: a dark crescent, then a lone edge, read as a detached wake on larger bubbles).
    float fromCentre = length(vec2(x * vHalf, vUnder));              // radii from the bubble's centre
    float below = max(smoothstep(0.3, 0.9, vUnder), smoothstep(0.95, 1.08, fromCentre));
    // Where it leaves the bubble the disturbed water glows most: one luminous junction binds bubble and wake.
    float junction = exp(-pow((vUnder - 0.9) / 0.45, 2.0)) * body * (1.0 - 0.5 * abs(x));
    vec2 shift = acrossScreen * x * sqrt(max(1.0 - x * x, 0.0)) * min(vWidthPx * 0.18, 7.0) * strength * body * below;
    if (!(abs(shift.x) + abs(shift.y) < 1e4)) shift = vec2(0.0);
    vec3 bent = textureLod(uBackground, (fragPixel(uTargetSize) + shift) / uTargetSize, 0.0).rgb;
    vec3 light = (mix(uSkyTint, uShaftColour, 0.5) * 1.4 + uLightColour * 0.2) * max(uLightStrength, 0.3);
    // Thin water's colour: cyan in the body, a violet cast toward its walls (the goals' iridescent edges).
    vec3 tint = mix(vec3(0.4, 0.82, 1.0), vec3(0.72, 0.55, 1.0), smoothstep(0.55, 1.0, abs(x)));
    if (uWakeTint > 0.0) {
        // Wake Tint: the strands carry the light that lights them (a copper light draws copper strands), paling a
        // little toward the walls as thin water does. 0 keeps the cyan/violet glass tint.
        vec3 hue = uLightColour / max(max(uLightColour.r, max(uLightColour.g, uLightColour.b)), 1e-3);
        vec3 lightTint = mix(hue, vec3(1.0, 0.9, 0.8), 0.25 * smoothstep(0.55, 1.0, abs(x)));
        tint = mix(tint, lightTint * 1.15, uWakeTint);
    }
    float a = clamp(body * 0.12 * strength * below, 0.0, 0.4);
    // A soft luminous fill where it leaves the bubble (lit disturbed water), clearing down the trail.
    float fill = body * (0.03 + 0.14 * (1.0 - smoothstep(0.0, 0.5, s))) * mix(1.0, 0.6, abs(x));
    fill *= below;
    strands *= below;
    fine *= below;
    vec3 glow = light * tint * (rim * 1.1 + (strands * 1.2 + fine * 0.6 + fill + junction * 0.22) * resolved) * strength;
    sceneTransparent(bent * a + glow, a, vDepth);
    Emission = vec4(0.0);
}
""")
