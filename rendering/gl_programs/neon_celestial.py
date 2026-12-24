"""Pure position math and GLSL for Neon Lake's optional celestial scene.

The caller owns its logical animation clock, scene pose, shader program and render
resources.  ``basin_body_position`` is only an analytic mirror for the body orbit;
the GLSL fragment below owns no clock or camera transform.
"""
from __future__ import annotations

import math

from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL


def basin_body_position(
    x: float,
    y: float,
    z: float,
    half_width: float,
    animation_time: float,
    orbit_enabled: bool,
    orbit_speed: float,
) -> tuple[float, float, float]:
    """Resolve authored basin body coordinates and optional logical-clock orbit.

    ``x`` is authored as a multiple of ``half_width``; ``y`` and ``z`` are scene
    units.  Orbit speed is revolutions per second around the visible basin centre
    at ``(0, 0, -1.2)``.  When disabled, time and speed are deliberately unused
    and the authored world position is returned directly.
    """
    x = float(x)
    y = float(y)
    z = float(z)
    half_width = float(half_width)
    authored_x = x * half_width
    if not all(math.isfinite(value) for value in (x, y, z, half_width, authored_x)):
        raise ValueError("celestial body position must be finite")
    if half_width <= 0.0:
        raise ValueError("basin half-width must be positive")
    if not orbit_enabled:
        return authored_x, y, z

    animation_time = float(animation_time)
    orbit_speed = float(orbit_speed)
    if not math.isfinite(animation_time) or not math.isfinite(orbit_speed):
        raise ValueError("celestial orbit time and speed must be finite")
    angle = animation_time * orbit_speed * math.tau
    if not math.isfinite(angle):
        raise ValueError("celestial orbit angle must be finite")

    cosine = math.cos(angle)
    sine = math.sin(angle)
    offset_z = z + 1.2
    world_x = authored_x * cosine + offset_z * sine
    world_z = -1.2 - authored_x * sine + offset_z * cosine
    return world_x, y, world_z


def basin_body_authored(world, half_width: float, animation_time: float, orbit_enabled: bool,
                        orbit_speed: float) -> tuple[float, float, float]:
    """The authored X / Y / Z that puts the body at ``world`` (``basin_body_position``'s inverse)."""
    x, y, z = (float(value) for value in world)
    if orbit_enabled:
        angle = float(animation_time) * float(orbit_speed) * math.tau
        cosine, sine = math.cos(angle), math.sin(angle)
        x, z = x * cosine - (z + 1.2) * sine, x * sine + (z + 1.2) * cosine - 1.2
    return x / float(half_width), y, z


# Sun and Moon sit at infinity (operator 2026-10-24: they must not change with the camera). The authored position
# is where the body appears from a fixed reference viewpoint in front of the basin; that names its direction and,
# with Size, its apparent size. Each frame the body is placed this far from the actual eye along that direction
# (beyond all terrain, inside the far plane) and scaled to keep its angular size, so flying the camera never moves,
# grows or re-phases it, and its light on the land is effectively directional.
CELESTIAL_DISTANCE = 40.0
CELESTIAL_REFERENCE = (0.0, 1.0, 2.0)


def celestial_placement(position, size: float, eye) -> tuple[tuple[float, float, float], float]:
    """(world centre, world radius) of a body at infinity seen from ``eye``."""
    offset = tuple(p - c for p, c in zip(position, CELESTIAL_REFERENCE))
    distance = max(0.5, math.sqrt(sum(v * v for v in offset)))
    direction = tuple(v / distance for v in offset)
    centre = tuple(e + CELESTIAL_DISTANCE * d for e, d in zip(eye, direction))
    return centre, float(size) * CELESTIAL_DISTANCE / distance


def basin_body_camera_coverage(camera_distance: float, body_radius: float) -> float:
    """Visible-disc attenuation only, leaving the orbit and scene radiance intact.

    Near-camera spheres create an enormous angular disc even though their
    centre and radius are valid. Blend the visible body out before the eye can
    intersect it; glass/reflection and light continue to use the real sphere.
    """
    camera_distance, body_radius = float(camera_distance), float(body_radius)
    if not math.isfinite(camera_distance) or not math.isfinite(body_radius):
        raise ValueError("celestial camera distance and radius must be finite")
    if body_radius <= 0.0:
        return 0.0
    ratio = body_radius / max(camera_distance, 1e-6)
    t = max(0.0, min(1.0, (ratio - 0.16) / (0.28 - 0.16)))
    return 1.0 - t*t*(3.0 - 2.0*t)


#: The mirrored sky's map (``neon_sky_map``): its width and height in texels. A texel is about a degree
#: of sky: what it holds (dusk, broad gas, clouds) is softer than that.
NEON_SKY_MAP_SIZE = 256

# Where a direction lies on the map and back: the sphere folded open into a square, straight up in its middle, the
# horizon its diamond. The outermost texels' centres lie on the fold itself, where both sides are the same direction, so
# a filtered read never meets a seam.
NEON_SKY_MAP_GLSL = f"""
const int NEON_SKY_MAP_SIZE = {NEON_SKY_MAP_SIZE};
vec2 basinSkyMapFold(vec2 p) {{ return (1.0 - abs(p.yx)) * vec2(p.x < 0.0 ? -1.0 : 1.0, p.y < 0.0 ? -1.0 : 1.0); }}
vec2 basinSkyMapUv(vec3 ray) {{
    vec2 p = ray.xz / (abs(ray.x) + abs(ray.y) + abs(ray.z));
    if (ray.y < 0.0) p = basinSkyMapFold(p);
    return 0.5 + 0.5 * p * float(NEON_SKY_MAP_SIZE - 1) / float(NEON_SKY_MAP_SIZE);
}}
vec3 basinSkyMapRay(ivec2 at) {{
    vec2 p = 2.0 * vec2(at) / float(NEON_SKY_MAP_SIZE - 1) - 1.0;
    float up = 1.0 - abs(p.x) - abs(p.y);
    if (up < 0.0) p = basinSkyMapFold(p);
    return normalize(vec3(p.x, up, p.y));
}}
"""

NEON_CELESTIAL_GLSL = SCENE3D_SKY_GLSL + r"""
uniform vec3 uBodyPosition;
uniform float uBodySize;
uniform int uBodyKind;              // 0 Sun, 1 Moon
uniform int uSunEnabled;            // canonical Show Sun / Moon body gate
uniform vec4 uSunColor;
uniform vec4 uMoonColor;
uniform float uMoonPhase;
uniform int uMoonStyle;             // 0 Disc: the whole Moon; 1 Crescent: the light alone; 2 Eclipse: a black Moon, its lit side white-hot
uniform vec3 uMoonRim;              // the colour of its rays, brightest channel 1: an eclipse's lit edge is a pale tint of it
// Camera-nearbody attenuation affects visible sky only, not reflections/light.
float basinCameraBodyCoverage(float cameraDistance,float radius) {
    if (radius<=0.0) return 0.0;
    float ratio=radius/max(cameraDistance,1e-6);
    return 1.0-smoothstep(0.16,0.28,ratio);
}
uniform int uSkyEnabled;
uniform vec4 uSkyColor;
uniform float uSkyStrength;
uniform vec4 uStarColor;
uniform vec4 uStarGlowColor; // beat stars' colour; alpha mixes it in over the star colour
vec3 basinBeatStarColour() { return mix(uStarColor.rgb, uStarGlowColor.rgb, clamp(uStarGlowColor.a, 0.0, 1.0)); }
uniform vec3 uStarGlow; // intensity, response and size (0..1) for selected beat stars
uniform int uBeatStarCount;
uniform vec4 uBeatStarCells[24]; // panorama star-grid x/y, fade strength (three per beat, eight beats: STARSCAPE_BEAT_STARS)
uniform vec4 uCloudColor;
uniform vec4 uHorizonColor;
uniform vec4 uClouds;      // volumetric clouds: coverage, softness, scale, opacity (opacity 0 = off)
uniform vec2 uCloudDrift;  // their drift a second
uniform vec2 uSkyClock;    // the drift's own clock (steady_clock): the scene's, sped up by the music
uniform float uCloudThreads; // 0: billows; 1: the clouds drawn out into long fine threads
uniform vec4 uNebula;      // intensity (0 = off), scale, filaments, dust
uniform float uNebulaTurn; // its turn about the vertical: Nebula Position
uniform float uNebulaDrift; // how fast its gas streams, in radians of sky a second
uniform vec4 uNebulaColorA;
uniform vec4 uNebulaColorB;

uniform float uMoonTilt;   // radians the lit side leans down from level, on whichever side the phase lights
// The way the lit side lies across the picture, from the body's own right (cross(forward, up)): level at no tilt.
vec3 basinMoonLitWay(vec3 right,vec3 up,float side) {
    return uMoonTilt==0.0 ? right*side : right*side*cos(uMoonTilt)-up*abs(side)*sin(uMoonTilt);
}
vec3 basinMoonLightDirection(vec3 eye) {
    // Moon Phase is authored, not a date clock or an orbit-speed derivative.
    // Resolve its light in the current viewing basis: moving the camera or
    // orbiting the Moon must not silently turn a selected crescent into a full
    // Moon. Keep the material's 3-D crater/maria sampling in world space.
    vec3 towardViewer=normalize(eye-uBodyPosition);
    vec3 right=cross(vec3(0.0,1.0,0.0),towardViewer);
    if (dot(right,right)<1e-5) right=cross(vec3(0.0,0.0,1.0),towardViewer);
    right=normalize(right);
    float phase=clamp(uMoonPhase,0.0,1.0);
    // sin(2*pi*phase) from the reduced argument nearest its zero, so the new, half and full phases light the Moon
    // exactly symmetrically: sin(pi) is not 0 in float32, and a driver's sin near pi left a lopsided half Moon
    // (20 Dec, Mesa d3d12: rims 3e-6 apart).
    float side=phase<0.25 ? sin(6.28318530718*phase)
             : (phase>0.75 ? sin(6.28318530718*(phase-1.0)) : sin(3.14159265359*(1.0-2.0*phase)));
    return normalize(basinMoonLitWay(right,cross(towardViewer,right),side)-towardViewer*cos(6.28318530718*phase));
}
// The lit face leaves its bloom room, so it keeps its own colour.
const float MOON_FACE = 0.95;
float basinMoonLitShare() { return 0.5-0.5*cos(clamp(uMoonPhase,0.0,1.0)*6.28318530718); }
// A point of the Moon's face (x toward the light, in body radii), and the arc that parts its light from its shade: how deep
// into the smaller of the two it bows, its radius, and which way (away: -1 while the shade is the larger, else 1).
vec2 basinMoonFace(vec3 normal,vec3 eye,out vec2 arc,out float away) {
    // Single terminator authority for the Disc's and the Eclipse's lit face. A drawn Moon's, not a globe's: one clean arc
    // through the two tips, bowed by as much of the Moon as is lit. The tips lie on the limb itself, where the arc and the
    // Moon's own circle meet, so the light (or the shade) thins to nothing there: short of the limb, its end was cut off
    // square. Toward New and Full the arc opens past the limb, so the one is all dusk and the other all light.
    vec3 forward=normalize(uBodyPosition-eye), right=cross(forward,vec3(0.0,1.0,0.0));
    if (dot(right,right)<1e-5) right=cross(forward,vec3(0.0,0.0,1.0));
    right=normalize(right);
    vec3 lit=basinMoonLitWay(right,cross(right,forward),uMoonPhase<=0.5 ? 1.0 : -1.0);
    float bow=2.0*basinMoonLitShare()-1.0, open=smoothstep(0.86,1.0,abs(bow));
    float tip=mix(1.0,1.03,open), deep=max(abs(bow)*mix(1.0,1.03,open),0.004);
    away=bow<0.0 ? -1.0 : 1.0;
    arc=vec2(deep,0.5*(deep+tip*tip/deep));
    return vec2(dot(normal,lit),dot(normal,cross(lit,forward)));
}
// How far inside the light a point of the Moon's face lies, in body radii; below 0 in its shade.
float basinMoonLitDepth(vec3 normal,vec3 eye) {
    vec2 arc;
    float away;
    vec2 at=basinMoonFace(normal,eye,arc,away);
    return away*max(arc.y-length(vec2(at.x*away+arc.x-arc.y,at.y)),at.x*away);
}
// What an eclipse's lit edge sends over its own black face: every point of the arc gives its light all round, as much as the
// crescent is wide there, so the glow dies out toward both tips by itself and has no edge of its own. About 1 at the arc's
// middle: x the bright seam along it, y the wide glow.
vec2 basinMoonSpill(vec3 normal,vec3 eye) {
    vec2 arc;
    float away;
    vec2 at=basinMoonFace(normal,eye,arc,away), from=vec2(at.x-away*(arc.y-arc.x),at.y);
    float far=max(length(from),1e-4), tall=arc.y*from.y/far;       // the height of the arc's point nearest to here
    float seam=from.x>0.0 ? max(1.0-tall*tall,0.0)*exp(-abs(arc.y-far)/0.040) : 0.0, wide=0.0;
    const int POINTS=14;
    for (int i=0; i<POINTS; ++i) {
        float turn=(float(i)+0.5)/float(POINTS)*3.14159265-1.57079633, high=sin(turn), wideHere=cos(turn);
        vec2 off=at-vec2(away*(arc.y-arc.x)+sqrt(max(arc.y*arc.y-high*high,0.0)),high);
        float near=1.0+dot(off,off)/0.0676;
        wide+=wideHere/(near*near);
    }
    return vec2(seam,wide/1.82);
}
float basinMoonIllumination(vec3 normal,vec3 eye) { return smoothstep(-0.01,0.01,basinMoonLitDepth(normal,eye)); }

// The night air's own colour, brightest channel 1: the sky and its horizon, and the nebula's gas while there is one.
// What the Moon's glow takes on with distance and what its shaded side is seen through, so it belongs to its sky.
vec3 basinAirColour() {
    if (uSkyEnabled == 0) return vec3(1.0);
    vec3 air=max(uSkyColor.rgb,vec3(0.0))+0.6*max(uHorizonColor.rgb,vec3(0.0))*clamp(uHorizonColor.a,0.0,1.0)
             +0.12*max(uNebula.x,0.0)*(max(uNebulaColorA.rgb,vec3(0.0))*uNebulaColorA.a
                                       +max(uNebulaColorB.rgb,vec3(0.0))*uNebulaColorB.a)+0.002;
    return air/max(max(air.r,air.g),air.b);
}
// The Moon's shaded side against its lit face: the air's colour, dim on a new Moon (earthshine alone) and lifted by the
// bright face's own glare as more of it is lit, so a gibbous Moon's sliver is a luminous dusk and never a black bite.
vec3 basinMoonShade(vec3 normal,vec3 eye) {
    float lit=basinMoonLitShare();
    // Deepest far from the lit side, so a crescent's dark body is not a cut-out.
    float turn=smoothstep(-1.0,0.15,dot(normal,basinMoonLightDirection(eye)));
    return mix(vec3(1.0),basinAirColour(),0.58)*mix(0.08,0.74,lit*lit)*mix(0.80,1.0,turn);
}

float basinMoonRimIllumination(vec3 eye, vec3 ray) {
    // The illuminated visible limb, feathered rather than sampled at one hard
    // tangent point, so crescent and gibbous halo ends taper naturally.
    vec3 toCentre=uBodyPosition-eye;
    float distanceToCentre=length(toCentre);
    if (distanceToCentre<=1e-6) return 0.0;
    vec3 forward=toCentre/distanceToCentre;
    float facing=dot(ray,forward);
    if (facing<=0.0) return 0.0;
    vec3 radial=ray-forward*facing;
    float radialLength=length(radial);
    if (radialLength<=1e-6) return 0.0;
    vec3 radialDir=radial/radialLength;
    vec3 normalA=normalize(radialDir-0.03*forward);
    vec3 normalB=normalize(radialDir-0.10*forward);
    float litA=smoothstep(0.0,0.06,dot(normalA,basinMoonLightDirection(eye)));
    float litB=smoothstep(0.0,0.08,dot(normalB,basinMoonLightDirection(eye)));
    return clamp(0.70*litA+0.30*litB,0.0,1.0);
}

float basinCelestialHaloGain(vec2 glow,float midband,float beatPulse) {
    // Preserve acoustic headroom before applying authored Reactivity. A hard
    // clamp after Reactivity pinned real music at its ceiling for most frames.
    float drive=0.22*max(midband,0.0)+1.35*max(beatPulse,0.0);
    float response=drive/(0.45+drive);
    return max(glow.x,0.0)*(0.54+0.92*clamp(glow.y,0.0,2.0)*response);
}

// The Crescent's shape (operator, 17 Dec: it "never shows the dark side"): the disc less one round bite. As Moon Phase
// fills it the bite shrinks and its opening narrows, so the two tips reach round toward each other. Past half full they
// are near, and the gap between them keeps its size and dissolves: its edge softens until it is all slope, and what is
// left of its dark slips out over the Moon's edge while the rim closes behind it. A gap that went on shrinking, or went
// out where it was, stood in the Moon like a pupil in an eye.
float basinMoonFilled() { return smoothstep(0.55,0.995,basinMoonLitShare()); }           // how far the gap has dissolved
// (the bite's offset from the disc's middle, its radius), in body radii.
vec2 basinMoonBite() {
    const float NEAR = 1.06;                                           // the thickness at which the tips come near
    float thick=clamp(2.0*basinMoonLitShare(),0.07,NEAR);              // at its thickest; a new Moon keeps a hair
    float reach=pow(thick/1.15,0.85);                                  // the cosine of the opening's half angle
    float offset=thick*(1.0-0.5*thick)/max(1.0+reach-thick,1e-4);
    return vec2(offset+0.62*basinMoonFilled(),1.0+offset-thick);
}
// How much of the Moon is here (0..1) at ``shape`` (``basinMoonCrescent``), its edge antialiased over ``edge`` radii.
float basinMoonCrescentCover(vec2 shape,float outer,float edge) {
    float filled=basinMoonFilled();
    // Softened to both sides of its edge, so the dissolving gap draws no ring of its own.
    float soft=edge+1.15*sqrt(filled)*basinMoonBite().y, gap=smoothstep(edge-soft,soft,-shape.y)*(1.0-filled*filled);
    return (1.0-smoothstep(-edge,0.0,outer))*(1.0-gap);
}
const float MOON_CRESCENT_LEAN = 0.42;                                // the light comes from a little below, toward the horizon
// (distance to the crescent, how far inside it from the bite's edge), in body radii; the distance is negative inside, and
// all along the gap that has filled.
vec2 basinMoonCrescent(vec3 eye,vec3 ray) {
    vec3 toward=normalize(uBodyPosition-eye);
    float facing=dot(ray,toward);
    if (facing<=0.0) return vec2(1e3,0.0);
    vec3 right=cross(toward,vec3(0.0,1.0,0.0));
    if (dot(right,right)<1e-5) right=cross(toward,vec3(0.0,0.0,1.0));
    right=normalize(right);
    vec3 up=cross(right,toward), outward=(ray-toward*facing)/(facing*uBodySize/max(length(uBodyPosition-eye),1e-5));
    float side=uMoonPhase<=0.5 ? 1.0 : -1.0;                          // waxing is lit from the right, waning from the left
    vec2 light=vec2(side*cos(MOON_CRESCENT_LEAN+uMoonTilt),-sin(MOON_CRESCENT_LEAN+uMoonTilt)), at=vec2(dot(outward,right),dot(outward,up));
    vec2 p=vec2(-dot(at,light),abs(at.x*light.y-at.y*light.x)), bite=basinMoonBite();
    float inner=length(p-vec2(bite.x,0.0))-bite.y;
    // The tips: where the two circles cross; a point nearest to a tip is nearer to neither circle's own arc.
    float tip=(1.0-bite.y*bite.y+bite.x*bite.x)/(2.0*bite.x), high=sqrt(max(1.0-tip*tip,0.0));
    if (bite.x*(p.x*high-p.y*tip)>bite.x*bite.x*max(high-p.y,0.0)) return vec2(length(p-vec2(tip,high)),inner);
    return vec2(max(length(p)-1.0,-inner),inner);
}
// The Crescent's colour: the Moon's own along the outer edge, the air's toward the bite.
vec3 basinMoonCrescentColour(float inner) {
    float thick=2.0*basinMoonLitShare(), turned=1.0-smoothstep(0.0,0.85*min(thick+0.07,1.0),max(inner,0.0));
    // A hairline is all light, and so is a full Moon.
    turned*=smoothstep(0.10,0.45,thick)*(1.0-basinMoonFilled());
    return max(uMoonColor.rgb,vec3(0.0))*MOON_FACE*mix(vec3(1.0),mix(vec3(1.0),basinAirColour(),0.55)*0.74,turned*turned*(1.35-0.35*turned));
}

// angleGradient: (dFdx, dFdy) of normalizedAngle, the caller's, taken in uniform control flow (R-210).
float basinCelestialRimMarks(vec3 eye,vec3 ray,float normalizedAngle,vec2 angleGradient) {
    // Sparse screen-antialiased marks on the same analytic outer silhouette.
    // This helper is evaluated only for the optional experiment, never a mesh.
    vec3 forward=normalize(uBodyPosition-eye);
    vec3 right=cross(vec3(0.0,1.0,0.0),forward);
    if (dot(right,right)<1e-5) right=cross(vec3(0.0,0.0,1.0),forward);
    right=normalize(right);
    vec3 up=cross(forward,right);
    float angle=atan(dot(ray,up),dot(ray,right));
    float radialPixel=max(length(angleGradient),1e-5);
    float circumference=6.28318530718/radialPixel;
    // Fixed angular slots: resizing fades additional marks into place rather
    // than moving every mark whenever an integer population changes.
    float desired=clamp(circumference/24.0,8.0,32.0);
    float sector=6.28318530718/32.0;
    float index=floor((angle+0.5*sector)/sector);
    float membership=mod(index,4.0)==0.0 ? 1.0 :
                     (mod(index,2.0)==0.0 ? smoothstep(8.0,16.0,desired)
                                          : smoothstep(16.0,32.0,desired));
    float tangent=abs(mod(angle+0.5*sector,sector)-0.5*sector)/radialPixel;
    float radial=(normalizedAngle-1.0)/radialPixel;
    float mark=1.0-smoothstep(0.65,1.65,length(vec2(tangent,radial)));
    float lit=uBodyKind!=1 ? 1.0 : uMoonStyle==1 ? 1.0-smoothstep(0.02,0.12,basinMoonCrescent(eye,ray).x)
                                                  : basinMoonRimIllumination(eye,ray);
    return mark*lit*membership;
}

// An eclipse's lit edge: the Moon's own light, tinted pale with its rays' colour.
vec3 basinMoonEdgeColour() { return max(uMoonColor.rgb,vec3(0.0))*mix(uMoonRim,vec3(1.0),0.30)*0.94; }

// The Disc's colour at a point of its sphere, as the goal picture draws it (operator, 17 Dec): one even glowing face with
// no texture, for craters and seas do not belong among the scene's clean lines, and a crisp sliver of dusk.
vec3 basinMoonSurface(vec3 normal,vec3 eye) {
    if(uMoonStyle==2) {
        // Its lit edge is of its rays' own colour, pale; white-hot is only a thin core where the crescent is widest.
        float lit=basinMoonLitDepth(normal,eye), thick=2.0*basinMoonLitShare();
        vec2 spill=basinMoonSpill(normal,eye);
        vec3 edge=basinMoonEdgeColour();
        vec3 hot=mix(edge,mix(max(uMoonColor.rgb,vec3(0.0)),vec3(1.0),0.6),0.92*smoothstep(0.42*thick,0.80*thick,lit));
        return mix(mix(edge,uMoonRim,0.5)*(0.40*spill.x+0.13*spill.y),hot,smoothstep(-0.014,0.006,lit));
    }
    return max(uMoonColor.rgb,vec3(0.0))*mix(basinMoonShade(normal,eye),vec3(MOON_FACE),basinMoonIllumination(normal,eye));
}

// A nearest positive ray-sphere hit.  ``hitPoint`` is in the caller's shared
// Scene3D world space and can be projected through that scene's camera for depth.
float basinCelestialSkyMask(vec3 eye,vec3 worldRay) {
    if ((uBodyKind != 0 && uBodyKind != 1) || uSunEnabled == 0 || uBodySize <= 0.0) {
        return 0.0;
    }
    // Transparent/near-camera-cull bodies may not carve starless holes in sky.
    float bodyAlpha=(uBodyKind==1 ? uMoonColor.a : uSunColor.a);
    if (bodyAlpha<=0.0001) return 0.0;
    float rayLength=length(worldRay);
    if (rayLength<=1e-8) return 0.0;
    vec3 ray=worldRay/rayLength;
    vec3 offset=eye-uBodyPosition;
    float halfB=dot(offset,ray);
    float discriminant=halfB*halfB-(dot(offset,offset)-uBodySize*uBodySize);
    if (discriminant<0.0) return 0.0;
    float root=sqrt(max(discriminant,0.0));
    float distance=-halfB-root;
    if (distance<=1e-5) distance=-halfB+root;
    if (distance<=1e-5) return 0.0;
    vec3 centre=uBodyPosition-eye;
    float separation=length(centre);
    vec3 forward=centre/max(separation,1e-5);
    float facing=dot(ray,forward);
    float radius=uBodySize/max(separation,1e-5);
    float normalizedAngle=length(cross(ray,forward))/max(facing*radius,1e-5);
    float bodyCoverage=basinCameraBodyCoverage(separation,uBodySize);
    if (uBodyKind==1) {
        if (uMoonStyle==1) return bodyCoverage*bodyAlpha*basinMoonCrescentCover(basinMoonCrescent(eye,ray),normalizedAngle-1.0,0.03);
        // The Moon is a solid 3-D body, including its dim shaded hemisphere.
        // Its exact antialiased disc coverage also owns star suppression.
        vec3 normal=(eye+ray*distance-uBodyPosition)/uBodySize;
        float limb=smoothstep(0.015,0.10,max(dot(normal,-ray),0.0));
        return bodyCoverage*bodyAlpha*limb;
    }
    return bodyCoverage*step(0.0,facing)*(1.0-smoothstep(0.998,1.014,normalizedAngle));
}

// The Sun's lower-hemisphere cut phase at this ray's sphere hit, as basinCelestial takes it, on every lane: a ray
// that misses takes the nearest approach's point, so its quad neighbours' width stays finite. The caller takes its
// width in uniform control flow, before any lane can leave (R-210), and passes it to basinCelestial.
float basinCelestialStripePhase(vec3 eye, vec3 worldRay) {
    vec3 ray = worldRay / max(length(worldRay), 1e-8);
    vec3 offset = eye - uBodyPosition;
    float halfB = dot(offset, ray);
    float discriminant = halfB * halfB - (dot(offset, offset) - uBodySize * uBodySize);
    float root = sqrt(max(discriminant, 0.0));
    float distance = -halfB - root;
    if (distance <= 1e-5) distance = -halfB + root;
    vec3 normal = (eye + ray * distance - uBodyPosition) / uBodySize;
    float lowerHemisphere = -normal.y;
    return lowerHemisphere * 7.0;
}

// stripeWidth: the screen width of basinCelestialStripePhase along this ray (fwidth, the caller's).
vec4 basinCelestial(vec3 eye, vec3 worldRay, float stripeWidth, out vec3 hitPoint) {
    hitPoint = vec3(0.0);
    if ((uBodyKind != 0 && uBodyKind != 1) || uSunEnabled == 0 || uBodySize <= 0.0) {
        return vec4(0.0);
    }
    float rayLength = length(worldRay);
    if (rayLength <= 1e-8) return vec4(0.0);
    vec3 ray = worldRay / rayLength;
    vec3 offset = eye - uBodyPosition;
    float halfB = dot(offset, ray);
    float discriminant = halfB * halfB - (dot(offset, offset) - uBodySize * uBodySize);
    if (discriminant < 0.0) return vec4(0.0);
    float root = sqrt(max(discriminant, 0.0));
    float distance = -halfB - root;
    if (distance <= 1e-5) distance = -halfB + root;
    if (distance <= 1e-5) return vec4(0.0);

    hitPoint = eye + ray * distance;
    vec3 normal = (hitPoint - uBodyPosition) / uBodySize;
    float facing = max(dot(normal, -ray), 0.0);
    float limb = smoothstep(0.015, 0.10, facing);
    if (uBodyKind == 0) {
        float intensity = 1.0;
        float cutCoverage = 1.0;
        if (normal.y < 0.0) {
            float lowerHemisphere = -normal.y;
            float stripePhase = lowerHemisphere * 7.0;
            float cutDistance = abs(fract(stripePhase) - 0.5);
            float aa = max(stripeWidth, 0.004);
            cutCoverage = smoothstep(0.11 - aa, 0.11 + aa, cutDistance);
            intensity = mix(0.82, 1.0, 0.5 + 0.5 * sin(lowerHemisphere * 3.14159265));
        }
        vec3 sun = max(uSunColor.rgb, vec3(0.0)) * intensity;
        float alpha = clamp(uSunColor.a, 0.0, 1.0) * limb * cutCoverage;
        return vec4(sun, alpha);
    }

    if (uMoonStyle==1) {
        vec2 crescent=basinMoonCrescent(eye,ray);
        return vec4(basinMoonCrescentColour(crescent.y),clamp(uMoonColor.a,0.0,1.0)*basinMoonCrescentCover(crescent,-facing,0.03));
    }
    vec3 moon=basinMoonSurface(normal,eye);
    return vec4(moon,clamp(uMoonColor.a,0.0,1.0)*limb);
}

float basinStarHash(vec2 cell) {
    return fract(sin(dot(cell, vec2(41.37, 289.13))) * 24634.6345);
}

// The stars' lattice in this (unit) ray's direction, shared by the field and the beat stars.
vec2 basinStarGrid(vec3 ray) {
    return vec2(atan(ray.x, -ray.z), asin(clamp(ray.y, -1.0, 1.0))) * 420.0;
}
// The screen widths (fwidth) of the star lattices along a unit ray: the cells, the faint field's finer lattice and
// the bright stars' coarse one. Taken by the caller in uniform control flow, before any lane can leave (R-210:
// Vulkan ends a discarded lane, so a width taken after it reads a lane that is gone), and passed in.
struct BasinStarWidths { vec2 grid; vec2 fine; vec2 coarse; };
#ifndef BASIN_NO_DERIVATIVES
BasinStarWidths basinStarWidths(vec3 ray) {
    vec2 grid = basinStarGrid(ray);
    return BasinStarWidths(fwidth(grid), fwidth(grid * 1.7 + vec2(0.37, 0.71)), fwidth(grid / 16.0));
}
#endif

// crowd: 0..1, how much denser the field is here (inside a nebula); tone: a per-star 0..1 for tinting.
float basinStarField(vec3 ray, float crowd, BasinStarWidths widths, out float tone) {
    vec2 grid = basinStarGrid(ray);
    vec2 cell = floor(grid);
    vec2 pixelDistance = (fract(grid) - 0.5) / max(widths.grid, vec2(1e-4));
    // Each star a soft glowing core (a pixel-wide Gaussian with a faint skirt), not a hard dot.
    float r2 = dot(pixelDistance, pixelDistance);
    float pixelAlpha = exp(-r2 / 0.45) + 0.12 * exp(-r2 / 3.0);
    float aboveHorizon = smoothstep(-0.45, -0.25, ray.y);
    float hash = basinStarHash(cell);
    tone = fract(hash * 37.0);
    // Magnitudes: most stars are faint, a few bright (the same star cells as ever, so beat stars still sit on
    // visible stars).
    // Steep: most are barely there, a scattered few clearly visible (the mocks' sparse sky).
    // Pass 5: about two thirds of the cells sit near the threshold of sight (the mocks' sparse sky: a dusting of
    // tiny points, few clearly visible).
    float magnitude = 0.035 + 0.965 * pow(fract(hash * 211.0), 6.0);
    float field = step(0.99 - 0.03 * crowd, hash) * pixelAlpha * magnitude;
    // A dense field of faint stars on a finer lattice (the mocks' dusting of tiny points between the bright ones),
    // dimmer still, crowding inside the nebula.
    vec2 fineGrid = grid * 1.7 + vec2(0.37, 0.71);
    float fineHash = basinStarHash(floor(fineGrid) + vec2(311.0, 97.0));
    vec2 fineDistance = (fract(fineGrid) - 0.5) / max(widths.fine, vec2(1e-4));
    float faint = step(0.996 - 0.03 * crowd, fineHash) * exp(-dot(fineDistance, fineDistance) / 0.35)
                * (0.04 + 0.10 * fract(fineHash * 173.0));
    field += faint;
    // A sparse layer of brighter stars, each a sharp core in a soft glow a few pixels wide, placed anywhere in
    // its coarse cell: the sky's few prominent stars. Each star's light is gathered from the 3x3 cells round this
    // one and its glow ends within one cell of its centre, so no glow is ever cut at a cell edge (a square halo).
    vec2 coarse = grid / 16.0;
    vec2 coarseScale = max(widths.coarse, vec2(1e-4));
    vec2 bigCell = floor(coarse);
    float bright = 0.0;
    float brightTone = 0.0;
    for (int y = -1; y <= 1; ++y) {
        for (int x = -1; x <= 1; ++x) {
            vec2 c = bigCell + vec2(float(x), float(y));
            float bigHash = basinStarHash(c + vec2(17.0, 53.0));
            if (bigHash <= 0.92) continue;
            vec2 centre = c + vec2(0.2) + 0.6 * vec2(fract(bigHash * 97.0), fract(bigHash * 389.0));
            vec2 cellOffset = coarse - centre;
            vec2 offset = cellOffset / coarseScale;
            float r2 = dot(offset, offset);
            float rank = fract(bigHash * 53.0);
            float strength = 1.3 * (0.30 + 0.70 * rank * rank);
            // Most are points; the sky's few great stars have a small hot core in a wide glow, not only more light.
            float great = pow(rank, 7.0);
            // A soft bright core in a gentle glow, no spikes (the mocks' bright stars have no diffraction cross),
            // the glow reaching a few pixels and ending inside a cell's reach.
            float reach = 1.0 - smoothstep(0.55, 0.95, length(cellOffset));
            float light = strength * (exp(-r2 / (1.1 + 3.4 * great)) + 0.32 * exp(-r2 / (5.0 + 20.0 * great))
                                      + 0.06 * strength * exp(-r2 / (22.0 + 150.0 * great)) * reach);
            if (light > bright) brightTone = fract(bigHash * 61.0);
            bright += light;
        }
    }
    if (bright > 0.02) tone = brightTone;
    return min(field + bright, 1.6) * aboveHorizon;
}

// Beat stars peak as diamond starbursts: a sharp diamond point, four spikes that taper to nothing and, toward the
// largest Star Size, four shorter diagonals. Size (glow.z) sets how far the spikes reach at the peak; as a star
// fades its burst draws back in with its light. visibility: this pixel's clearance of the solid Sun/Moon. Each
// burst shows by the lesser of that and its own star's clearance, so a hidden star's spikes never reach out past
// the limb and a visible star's spikes still pass behind the disc. gridWidth: fwidth(basinStarGrid(ray)), the
// caller's (basinStarWidths).
float basinBeatStarLight(vec3 eye,vec3 ray,vec3 glow,float visibility,vec2 gridWidth) {
    if (uBeatStarCount<=0) return 0.0;
    vec2 grid=basinStarGrid(ray);
    float light=0.0;
    vec2 pixelScale=max(gridWidth,vec2(1e-4));
    float size=clamp(glow.z,0.0,1.0);
    for (int i=0; i<24; ++i) {
        if (i>=uBeatStarCount) break;
        float fade=uBeatStarCells[i].z;
        float reach=(2.5+34.0*size*size)*(0.4+0.6*fade);   // spike length, pixels
        // Cull far cells before the burst math: only a handful of stars take part.
        vec2 difference=grid-uBeatStarCells[i].xy-0.5;
        if (any(greaterThan(abs(difference),vec2(1.0)+(reach+3.0)*pixelScale))) continue;
        vec2 delta=difference/pixelScale;
        vec2 span=abs(delta);
        float diamond=1.0-smoothstep(0.0,1.0+0.8*size,span.x+span.y);
        // A glow a few pixels wide at the largest size (a wider one read as a white blob, not a star).
        float halo=exp(-dot(delta,delta)/(2.0+40.0*size*size*fade));
        // Each spike: a thin bright line inside a softer sheath of glow, both tapering to nothing.
        vec2 along=vec2(pow(max(0.0,1.0-span.x/reach),1.3),pow(max(0.0,1.0-span.y/reach),1.3));
        float spikes=along.x*(exp(-span.y*span.y/0.45)+0.15*exp(-span.y*span.y/2.0))
                    +along.y*(exp(-span.x*span.x/0.45)+0.15*exp(-span.x*span.x/2.0));
        vec2 turned=abs(vec2(delta.x+delta.y,delta.x-delta.y))*0.70710678;
        float diagonalReach=reach*0.45;
        float diagonals=(pow(max(0.0,1.0-turned.x/diagonalReach),2.5)*exp(-turned.y*turned.y/0.35)
                        +pow(max(0.0,1.0-turned.y/diagonalReach),2.5)*exp(-turned.x*turned.x/0.35))
                       *smoothstep(0.4,1.0,size);
        vec2 centre=(uBeatStarCells[i].xy+0.5)/420.0;
        float hidden=basinCelestialSkyMask(eye,vec3(sin(centre.x)*cos(centre.y),sin(centre.y),
                                                    -cos(centre.x)*cos(centre.y)));
        float gain=glow.x*(0.62+0.78*clamp(glow.y*fade*2.2,0.0,1.0))*min(1.0-hidden,visibility);
        // Soft: a glowing core in a wide gentle halo; the spikes are only a faint hint (the mocks' stars have no
        // hard four-point cross).
        light+=gain*fade*(1.0*diamond+0.45*halo+0.18*spikes+0.08*diagonals);
    }
    return light;
}

// The land's horizon in this heading: the steepest sight line from the eye to the distant ground (far hills
// falling away with the world's curvature), as a ray's y. The horizon glow rises from it, so it stays at the
// visible horizon whatever the eye's height (terrain reaching the horizon hides the sky below it).
#ifdef BASIN_HAS_DISTANT_LAND
float basinHorizonElevation(vec3 eye, vec3 ray) {
    vec2 heading = normalize(ray.xz + vec2(1e-6, 0.0));
    float best = -1.0;
    float reach = 0.6;
    for (int i = 0; i < 14; ++i) {
        vec2 p = eye.xz + heading * reach;
        vec2 uv = vec2(p.x / (2.0 * uHalfWidth) + 0.5, -p.y / SHOCKWAVE_DEPTH);
        float ground = basinFarHills(uv) * uLand.x - basinDistantDrop(uv);
        best = max(best, (ground - eye.y) / reach);
        reach *= 1.35;
    }
    return best * inversesqrt(1.0 + best * best);
}
#else
// Without the land (standalone sky programs and probes): the old fixed horizon.
float basinHorizonElevation(vec3 eye, vec3 ray) { return -0.5; }
#endif

// The light-shaft source (0..1): the Sun/Moon's disc and a soft glow round it that spread (0..1) widens, dimmed
// by clouds in front of it. The caller's depth test leaves out whatever stands nearer.
uniform float uShaftSpread;
float basinShaftSource(vec3 eye, vec3 view, vec3 ray) {      // the picture's own ray, and the body's
    if ((uBodyKind != 0 && uBodyKind != 1) || uSunEnabled == 0 || uBodySize <= 0.0) return 0.0;
    vec3 centre = uBodyPosition - eye;
    float separation = length(centre);
    vec3 forward = centre / max(separation, 1e-5);
    float facing = dot(ray, forward);
    if (facing <= 0.0) return 0.0;
    float radius = uBodySize / max(separation, 1e-5);
    float angle = length(cross(ray, forward)) / max(facing * radius, 1e-5);   // in body radii
    float width = mix(0.3, 3.0, clamp(uShaftSpread, 0.0, 1.0));
    float disc = 1.0 - smoothstep(0.92, 1.04, angle), glow = 0.45 * exp(-pow(max(angle - 1.0, 0.0) / width, 2.0));
    if (uBodyKind == 1 && uMoonStyle == 1) {
        vec2 shape = basinMoonCrescent(eye, ray);
        float away = shape.x * (1.0 - basinMoonFilled() * step(angle, 1.0));
        disc = 0.6 * basinMoonCrescentCover(shape, angle - 1.0, 0.06);
        glow = 0.45 * exp(-pow(max(away, 0.0) / width, 2.0));
    } else if (uBodyKind == 1) {
        // Only what is lit casts rays: the Moon's bright side, and the glow that leans to it.
        vec3 light = basinMoonLightDirection(eye), outward = ray - forward * facing;
        float across = min(length(outward) / max(facing * radius, 1e-5), 1.0);
        vec3 normal = normalize(outward) * across - forward * sqrt(max(1.0 - across * across, 0.0));
        disc *= 0.6 * smoothstep(-0.02, 0.35, dot(normal, light));   // the rays fall on the face too: they leave it its shape
        glow *= mix(uMoonStyle == 2 ? 0.0 : basinMoonLitShare(), 1.0, smoothstep(0.0, 0.8, 0.5 + 0.5 * dot(normalize(outward + 1e-6), light)));
    }
    float source = max(disc, glow);
    // An eclipse's face stands before its light: below -1, so the last pass lays no rays on it (the dark side stays black,
    // the lit edge keeps its colour), by what the light behind it gives, which the rays past its edge are gathered from.
    // Over the outermost hair of the face they fade in, or a dark line would part the lit edge from the rays that leave it.
    if (uBodyKind == 1 && uMoonStyle == 2 && angle < 1.0)
        return (angle < 0.955 ? -(1.0 + source) : -smoothstep(1.0, 0.955, angle)) * basinCameraBodyCoverage(separation, uBodySize);
    source *= clamp(uBodyKind == 0 ? uSunColor.a : uMoonColor.a, 0.0, 1.0) * basinCameraBodyCoverage(separation, uBodySize);
    if (source > 1e-3 && uSkyEnabled != 0 && uClouds.w > 0.0 && uCloudThreads < 1.0) {      // threads are too thin to stop it
        vec2 at;
        float over;
        source *= 1.0 - uClouds.w * (1.0 - uCloudThreads) * clamp(uCloudColor.a, 0.0, 1.0) *
                  skyCloudDensity(view, uClouds, uCloudDrift, uSkyClock, 17u, 5, basinHorizonElevation(eye, view), at, over);
    }
    return source;
}

// Straight-alpha sky radiance.  The independent enable gate makes the sky
// transparent when disabled; the Sun/Moon remains a separate body pass.
float basinDusk(vec3 ray, float horizonDip) {
    return exp(-pow((ray.y - horizonDip) / (ray.y > horizonDip ? 0.22 : 0.16), 2.0));
}
// The night air along a unit ray: the sky's colour, the horizon's dusk and the thin cloud bands. horizonDip: the
// land's horizon in this heading (basinHorizonElevation).
vec3 basinSkyAir(vec3 ray, float horizonDip) {
    float latitude = asin(clamp(ray.y, -1.0, 1.0));
    // The horizon glow rises well above the land's horizon line (terrain to the horizon hides everything below
    // it), so the haze stands behind the ranges as atmosphere rather than a thin line at their feet.
    float dusk = basinDusk(ray, horizonDip);
    vec3 colour = max(uSkyColor.rgb, vec3(0.0)) * (0.65 + 0.35 * dusk);
    colour += max(uHorizonColor.rgb, vec3(0.0)) *
              clamp(uHorizonColor.a, 0.0, 1.0) * dusk;
    // The bands lie well below the horizon (their highest edge at -0.255), and volumetric clouds replace them.
    if (latitude > -0.25 || uClouds.w > 0.0 || uCloudColor.a <= 0.0) return colour;
    float longitude = atan(ray.x, -ray.z);
    float clouds = 0.0;
    for (int band = 0; band < 3; ++band) {
        float bandIndex = float(band);
        float phase = bandIndex * 1.7;
        // Wide, discontinuous wisps rather than three near-constant latitude
        // strokes. Those narrow parallel strokes read as a false geometric
        // horizon when the camera swivels above the real mountains.
        float centre = -0.32 - bandIndex * 0.055 +
                       0.024 * sin(longitude * 5.0 + phase) +
                       0.014 * sin(longitude * 17.0 - phase);
        float thickness = 0.014 + 0.004 * bandIndex;
        float shape = 1.0 - smoothstep(thickness, thickness + 0.013,
                                       abs(latitude - centre));
        float gaps = 0.35 + 0.24 * sin(longitude * 11.0 + phase)
                    + 0.24 * sin(longitude * 27.0 - phase);
        float broken = smoothstep(0.33, 0.66, gaps);
        float density = 0.5 + 0.5 * sin(ray.y * 170.0 + longitude * 7.0);
        clouds += shape * broken * density;
    }
    return colour + max(uCloudColor.rgb, vec3(0.0)) * clamp(uCloudColor.a, 0.0, 1.0) * clamp(clouds, 0.0, 1.0);
}
vec3 basinNebulaRim() { return max(uNebulaColorA.rgb, vec3(0.0)) * uNebulaColorA.a; }
vec3 basinNebulaCore() { return max(uNebulaColorB.rgb, vec3(0.0)) * uNebulaColorB.a; }
// The nebula along a unit ray (skyNebula): gathered toward the sky the card faces (above the far shore), then turned by
// Nebula Position; its gas streams along its band by Nebula Drift.
vec4 basinSkyGas(vec3 ray, int octaves, out float region) {
    vec3 turned = vec3(ray.x * cos(uNebulaTurn) - ray.z * sin(uNebulaTurn), ray.y,
                       ray.x * sin(uNebulaTurn) + ray.z * cos(uNebulaTurn));
    return skyNebula(turned, basinNebulaRim(), basinNebulaCore(), uNebula, vec3(0.0, 0.33, -0.944), uNebulaDrift,
                     uSkyClock, 29u, octaves, region);
}
// One sheaf of threads: long level strokes, tapered to both ends, that bend together. fine: threads to a radian of height;
// pace: how fast they run along at.x.
float basinThreadSheaf(vec2 at, float pace, float fine, float bend, uint seed) {
    float bent = at.y + bend * (skyNoise2(vec2(at.x * 9.0, at.y * 14.0), vec2(9.0 * pace, 0.0), uSkyClock, seed) - 0.5)
                      + 0.42 * bend * (skyNoise2(vec2(at.x * 23.0, at.y * 40.0), vec2(23.0 * pace, 0.0), uSkyClock, seed + 1u) - 0.5);
    float thread = skyNoise2(vec2(at.x * 7.0 + 0.05 * fine * at.y, bent * fine), vec2(7.0 * pace, 0.0), uSkyClock, seed + 2u);
    return smoothstep(0.45, 0.95, thread) * (0.35 + 0.65 * skyNoise2(vec2(at.x * 17.0, bent * 1.7 * fine), vec2(17.0 * pace, 0.0), uSkyClock, seed + 3u));
}
// Cloud Threads: high cloud the wind has drawn out into a few long banks, each a sheaf of fine threads that part, bend and
// cross. How much cloud stands along the ray, 0..1. In the lake's mirror (mirrored) a bank is only its soft body: its
// threads there were hairlines on the waves.
float basinThreadedCloud(vec3 ray, float horizonDip, bool mirrored) {
    float up = ray.y - min(horizonDip, 0.0);
    if (up <= 0.0) return 0.0;
    float along = atan(ray.x, -ray.z) * mix(0.6, 1.4, uClouds.z), pace = 0.35 * uCloudDrift.x;
    // The banks climb and sink on their way, and thin out to both ends.
    float height = up + 0.085 * (skyFbm2(vec2(along * 2.3, 3.1), vec2(2.3 * pace, 0.0), uSkyClock, 2, 61u) - 0.5);
    float cover = mix(0.88, 0.36, uClouds.x), bank = skyNoise2(vec2(along * 1.5 + 5.3, height * 13.0), vec2(1.5 * pace, 0.0), uSkyClock, 62u);
    // They lie low over the land; the sky above them is clear.
    bank = smoothstep(cover, cover + mix(0.12, 0.45, uClouds.y), bank) * (1.0 - smoothstep(0.125, 0.185, up));
    if (bank <= 0.0) return 0.0;
    // Thick here and there along a bank, where its threads crowd and catch the light.
    float knot = 0.45 + 0.95 * smoothstep(0.35, 0.85, skyNoise2(vec2(along * 7.0 + 1.3, height * 8.0), vec2(7.0 * pace, 0.0), uSkyClock, 75u));
    float body = bank * knot * smoothstep(0.0, 0.015, up);
    if (mirrored) return min(0.32 * body, 1.0);
    vec2 at = vec2(along, height);
    float broad = basinThreadSheaf(at, pace, 90.0, 0.034, 63u);
    float slim = basinThreadSheaf(at + vec2(2.7, 0.0), pace, 160.0, 0.046, 67u), hair = basinThreadSheaf(at + vec2(6.1, 0.0), pace, 260.0, 0.040, 71u);
    return min(body * (0.07 + 0.70 * broad + 1.25 * slim + 1.10 * hair), 1.0);
}
// The volumetric clouds, in front of everything else in the sky; premultiplied.
vec4 basinSkyCloud(vec3 eye, vec3 ray, float horizonDip, bool mirrored) {
    if (uClouds.w <= 0.0) return vec4(0.0);
    // Lit in the Cloud colour leaning to the body's, more so round the body; their shadows take the sky's own colours
    // and the horizon's dusk, with only a little of the Cloud's. Clouds pass in front of the stars.
    vec3 toBody = normalize(uBodyPosition - eye + vec3(0.0, 1e-3, 0.0));
    vec3 bodyColour = uSunEnabled == 1 ? (uBodyKind == 0 ? uSunColor.rgb : uMoonColor.rgb) : uCloudColor.rgb;
    float round = uSunEnabled == 1 ? pow(max(dot(ray, toBody), 0.0), 14.0) : 0.0;
    vec3 lit = mix(uCloudColor.rgb, bodyColour, 0.15 + 0.45 * round) * (1.0 + 0.6 * round);
    vec3 shade = max(uSkyColor.rgb, vec3(0.0)) * 0.9 + uCloudColor.rgb * 0.12
               + max(uHorizonColor.rgb, vec3(0.0)) * clamp(uHorizonColor.a, 0.0, 1.0) * (0.15 + 0.55 * basinDusk(ray, horizonDip));
    float opacity = uClouds.w * clamp(uCloudColor.a, 0.0, 1.0);
    vec4 cloud = uCloudThreads < 1.0 ? skyClouds(ray, toBody, vec4(uClouds.xyz, opacity * (1.0 - uCloudThreads)), uCloudDrift, uSkyClock,
                                                 shade, lit, 17u, 5, horizonDip) : vec4(0.0);
    if (uCloudThreads > 0.0) {
        // Too thin to have a dark side: they are as light as the body stands near.
        float thread = basinThreadedCloud(ray, horizonDip, mirrored) * opacity * uCloudThreads;
        float shine = uSunEnabled == 1 ? 0.62 + 0.60 * exp(-2.6 * acos(clamp(dot(ray, toBody), -1.0, 1.0))) : 0.6;
        cloud = cloud * (1.0 - thread) + vec4(lit * shine * thread, thread);
    }
    return cloud;
}
// Keep sky alpha continuous across the camera. The old latitude-based opacity transition created a ruler-straight
// wallpaper seam unrelated to the terrain skyline, especially when the distant skirt faded out. Dusk/horizon atmosphere
// varies in *colour* above, not in coverage. Terrain owns its fade/occlusion independently, so no second horizon
// authority is needed in the sky shader.
float basinSkyAlpha() { return uSkyEnabled == 0 ? 0.0 : clamp(uSkyColor.a * uSkyStrength, 0.0, 1.0); }
// What the lake and the glass mirror along a unit ray (neon_sky_map): all of the sky but its stars.
vec3 basinSkyMirrored(vec3 eye, vec3 ray) {
    float region;
    vec4 gas = basinSkyGas(ray, 2, region);
    float horizonDip = basinHorizonElevation(eye, ray);
    vec4 cloud = basinSkyCloud(eye, ray, horizonDip, true);
    return (basinSkyAir(ray, horizonDip) * (1.0 - gas.a) + gas.rgb) * (1.0 - cloud.a) + cloud.rgb;
}
// widths: basinStarWidths of this ray made unit (worldRay / length(worldRay)), the caller's.
// starVisibility: how much of a star the Sun/Moon leaves; on return, how much the clouds leave too.
vec4 basinSkyBackground(vec3 eye,vec3 worldRay,inout float starVisibility,BasinStarWidths widths) {
    if (uSkyEnabled == 0 || uSkyStrength <= 0.0) return vec4(0.0);
    float rayLength = length(worldRay);
    if (rayLength <= 1e-8) return vec4(0.0);
    vec3 ray = worldRay / rayLength;
    float horizonDip = basinHorizonElevation(eye, ray);
    vec4 cloud = basinSkyCloud(eye, ray, horizonDip, false);
    // A star is brighter than any cloud: one that only dimmed it by its own thickness would be shone through.
    starVisibility *= (1.0 - cloud.a) * (1.0 - cloud.a) * (1.0 - cloud.a);
    vec3 colour = basinSkyAir(ray, horizonDip);
    float region, tone = 0.0;
    vec4 nebula = basinSkyGas(ray, 5, region);
    // Inside a nebula the field crowds and takes on its colours; its dust swallows stars and sky alike.
    float stars = basinStarField(ray, region, widths, tone) * clamp(uStarColor.a, 0.0, 1.0) * starVisibility;
    vec3 starColour = max(uStarColor.rgb, vec3(0.0));
    starColour *= mix(vec3(1.14, 0.97, 0.80), vec3(0.84, 0.97, 1.14), tone);       // each a little warmer or cooler
    colour += mix(starColour, starColour * (0.55 + 0.9 * mix(basinNebulaRim(), basinNebulaCore(), tone)), region * 0.3) * stars;
    colour = colour * (1.0 - nebula.a) + nebula.rgb;
    colour += max(basinBeatStarColour(), vec3(0.0)) * basinBeatStarLight(eye,ray,uStarGlow,starVisibility,widths.grid);
    return vec4(colour * (1.0 - cloud.a) + cloud.rgb, basinSkyAlpha());
}

// Premultiplied radiance for reflection.  The caller supplies the exact visible
// body after its scene-depth/terrain tests, so buried celestial geometry cannot
// leak into the sky's reflection.
vec3 basinCompositeSkyBody(vec4 sky, vec4 body) {
    float bodyAlpha = clamp(body.a, 0.0, 1.0);
    float skyAlpha = clamp(sky.a, 0.0, 1.0);
    return body.rgb * bodyAlpha + sky.rgb * skyAlpha * (1.0 - bodyAlpha);
}
"""
