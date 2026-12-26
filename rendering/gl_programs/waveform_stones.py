"""Waveform's stones (N6.7): the loose rock its puddles lie between, ``stones.py``'s field on ``wet_ground.py``'s ground.

The floor's plane is the water's surface. The same height that says where a puddle stands lifts the stones over it, so a
shore is made of stones coming out of the water. They are black rock with a coat of water: the rock itself is nearly
dark; what shows a stone is what its wet faces mirror. A mirrored ray is followed to the ribbons' own plane and looked up
in the picture the floor already has of them (their light drawn out, or the cloth), so a stone shows the ribbons where a
real one would, bent over its faces, and no more is drawn for it. The ribbons' light in the air falls on the side turned
to them, and a faint night sky glints on the wet edges.

Members it shares with the floor hold the floor's values (``waveform_native_names.SHARED_MEMBERS``); its own are
``uStones`` and ``uStoneTiles``. Native core only."""
from __future__ import annotations

from rendering.gl_programs.conventions import (SRPSS_CONVENTIONS_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_GLSL,
                                               SRPSS_TARGET_CLIP_VERTEX_GLSL)
from rendering.gl_programs.mist import FOG_TEXTURE_UNIT, MIST_GLSL
from rendering.gl_programs.portable import block_declaration, portable_program
from rendering.gl_programs.scene3d import SCENE_EMISSION_OUTPUT_GLSL
from rendering.gl_programs.stones import (STONES_MESH_MAIN, STONES_TASK_MAIN, STONES_VERTEX_MAIN, STONE_FIELD_GLSL,
                                          STONE_OUTPUTS, STONE_SHAPE_GLSL)
from rendering.gl_programs.waveform_ribbon import FLOOR_WORLD_FIELD_GLSL
from rendering.gl_programs.wet_ground import WET_GROUND_GLSL

#: How far the ground rises (world) over the water where it is a whole height above it (``pooledHeight``).
GROUND_RISE = 1.7
#: How far (in heights) from the water's edge the ground stays nearly level.
SHORE_FLAT = .045

_FIELD_UNIFORMS = """
uniform mat4 uMvp;
uniform vec2 uViewport;
uniform vec2 u_target_px;
uniform vec4 uPuddles;
uniform vec4 uStones;
uniform vec4 uStoneTiles[3];
"""
_GROUND = WET_GROUND_GLSL + f"""
const float GROUND_RISE={GROUND_RISE!r}, SHORE_FLAT={SHORE_FLAT!r};
""" + """
// A floor without water is level. The shore is shallow, so stones stand half sunk along it, and the ground beyond lies in
// low mounds.
float stoneGround(vec2 xz) {
    if(uPuddles.x<=0.0) return 0.02;
    float over=pooledHeight(xz*uPuddles.y,uPuddles.z,0.0)-uPuddles.x;
    float mound=0.5*(wetNoise(xz*0.55+vec2(9.1,3.7))-0.35)*smoothstep(0.02,0.12,over);
    return over*abs(over)/(abs(over)+SHORE_FLAT)*GROUND_RISE+mound;
}
"""
_FIELD = _GROUND + STONE_SHAPE_GLSL + STONE_FIELD_GLSL

VERTEX = "#version 460 core\n" + SRPSS_TARGET_CLIP_VERTEX_GLSL + _FIELD_UNIFORMS + _FIELD + STONES_VERTEX_MAIN

FRAGMENT = "#version 460 core\n" + "".join(f"{kind.replace('flat ', 'flat in ') if kind.startswith('flat') else 'in '+kind} {name};\n"
                                           for kind, name in STONE_OUTPUTS) + """
// Depth before shading. The clip to the item may throw a pixel away, so a driver would test depth last and shade every stone
// another hides, and their feet spread wide under each other: 9 of 17 ms at 4K. Outside the item no depth is ever read.
layout(early_fragment_tests) in;
layout(location=0) out vec4 FragColor;
uniform mat4 uMvp;
uniform vec2 uViewport;
uniform vec2 u_target_px;
uniform vec3 uEye;
uniform vec3 uBackdrop;
uniform vec3 uAmbient;
uniform vec3 uKey;
uniform vec4 uPuddles;
uniform vec4 uFloor;             // z: how much of the ribbons' drawn-out light the floor gives back
uniform vec4 uMaterial;
uniform vec3 uMirror;            // x: how much of the cloth's picture it shows
uniform vec3 uBound;
uniform float uPool;
uniform float uPoolZ;
uniform int uFogLit;
uniform sampler2D uReflection;
uniform sampler2D uClothPicture;
""" + SCENE_EMISSION_OUTPUT_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SRPSS_TARGET_CLIP_GLSL + FLOOR_WORLD_FIELD_GLSL + MIST_GLSL + WET_GROUND_GLSL + STONE_SHAPE_GLSL + """
// Black rock and its coat of water; how high the light in the air stands that falls on it; what it gives back of what its
// faces mirror, no finer than a level; and the night's own light on its wet edges.
const vec3 ROCK=vec3(0.040,0.034,0.030), NIGHT=vec3(1.0,0.86,0.74);
const float LIGHT_HEIGHT=2.6, COAT=0.05, COAT_GAIN=3.0, COAT_LEVEL=1.0, HAZE=0.065, ROUGH=1.7, ROUGH_LEVEL=4.5;
// The drawn-out light is a picture made to be shown faint, over a whole floor.
const float DRAWN_OUT=0.12;
// The water curls up a stone's foot: so high (world), and it shows the ribbons from every angle at once.
const float CURL=0.03, CURL_GAIN=1.1, CURL_LEVEL=3.0;
// Between the stones lies grit, too fine to be drawn: how much light it still sees, and its own grain.
const float GRIT=0.30, GRIT_GRAIN=26.0;
// The ribbons' own colours falling on the ground before them: from their picture at the stone's own place along them,
// blurred to a lamp, and how far it reaches.
const float SPILL=230.0, SPILL_LEVEL=6.0, SPILL_REACH=34.0;
const mat3 GRAIN_TURN=2.7*mat3(0.36,0.48,-0.8,-0.8,0.6,0.0,0.48,0.64,0.6);
const vec3 NIGHT_WAY=normalize(vec3(-0.35,0.8,0.5));
// What stands in the mirror toward `ray` from `at`: the ribbons, on their own plane.
// `span`: how wide a pixel lies on the surface (world) and how far its facing turns across one, both taken by the caller
// in uniform control flow. `level`: the finest of the picture's levels it shows; `low`: how far under the horizon a ray still counts, on the horizon.
vec3 mirroredFrom(vec3 at, vec3 ray, vec2 span, float level, float low) {
    float gap=uPoolZ-at.z, along=ray.z*sign(gap);
    if(along<=0.02) return vec3(0.0);
    vec3 seen=at+ray*(abs(gap)/along);
    if(seen.y<=-low) return vec3(0.0);
    seen.y=max(seen.y,0.0);
    vec4 clip=uMvp*vec4(seen.x,-seen.y,seen.z,1.0);
    if(clip.w<=1e-3) return vec3(0.0);
    float apart=span.x+2.0*span.y*abs(gap)/along;
    vec2 uv=ndcToUv(clip.xy/clip.w), wide=0.5*apart/clip.w*vec2(length(vec3(uMvp[0][0],uMvp[1][0],uMvp[2][0])),
                                                                length(vec3(uMvp[0][1],uMvp[1][1],uMvp[2][1])));
    vec2 inside=smoothstep(vec2(-0.08),vec2(0.02),uv)*smoothstep(vec2(-0.08),vec2(0.02),1.0-uv);
    vec3 light=vec3(0.0);
    if(uFloor.z>0.0) light+=textureLod(uReflection,uv,max(log2(max(wide.x,wide.y)*float(textureSize(uReflection,0).y)),level)).rgb*uFloor.z*DRAWN_OUT;
    if(uMirror.x>0.0) light+=textureLod(uClothPicture,uv,max(log2(max(wide.x,wide.y)*float(textureSize(uClothPicture,0).y)),level)).rgb
                             *(1.0-exp(-uMirror.x));
    return min(light,vec3(8.0))*inside.x*inside.y;
}
void main() {
    srpssItemOnly(uViewport,u_target_px);
    vec3 local=vLocal, away=uEye-vWorld, view=normalize(away);
    // The worn planes' own facing, and the rock's grain on it where a pixel is fine enough to show it.
    vec3 face=stoneFace(normalize(local),int(vStone.z+0.5)).xyz/vReach.xyz;
    float fine=length(fwidth(local));
    vec2 grit=vWorld.xz*GRIT_GRAIN+vWorld.y*vec2(17.0,-23.0), span=vec2(length(fwidth(vWorld)),length(fwidth(normalize(face))));
    float gritWide=length(fwidth(grit));
    // A large stone's faces are smooth and wet: grained and glinting like the grit they looked like foil.
    float small=1.0/(1.0+30.0*vReach.y*vReach.y);
    vec3 grain=vec3(0.0), at=local*5.0+vStone.w*71.0;
    float each=fine*5.0, deep=mix(0.1,0.3,small), speck=1.0;
    // Below its widest ring a stone is the grit it lies in: level ground with a grain of its own, and none of the stone's.
    float below=smoothstep(0.0,0.35*vReach.y,vReach.w-vWorld.y);
    for(int k=0;k<4 && below<1.0;k++) {
        float seen=1.0-smoothstep(0.3,0.9,each);
        if(seen<=0.0) break;
        at=GRAIN_TURN*at; each*=2.7;
        // Each plane sheared by the third axis, so no two lay their cells along the same lines.
        vec3 one=vec3(wetNoise(at.xy+at.z*vec2(0.73,0.41)),wetNoise(at.yz+at.x*vec2(0.38,-0.79)+17.0),
                      wetNoise(at.zx+at.y*vec2(-0.62,0.57)+43.0));
        grain+=deep*seen*(one-0.5); deep*=0.8;
        speck*=mix(1.0,0.35+2.6*one.x*one.y,seen);
    }
    speck=mix(1.0,speck,mix(0.3,1.0,small));
    face=normalize(face)+grain;
    vec3 normal=normalize(vec3(vStone.x*face.x-vStone.y*face.z,face.y,vStone.y*face.x+vStone.x*face.z));
    if(dot(normal,view)<0.0) normal=normalize(normal-1.02*dot(normal,view)*view);
    // Deep between its neighbours a stone sees little of anything.
    float open=mix(0.06,1.0,smoothstep(0.05,0.85,local.y))*exp(-6.0*max(vReach.w-vWorld.y,0.0)/vReach.y);
    if(below>0.0) {
        float seen=1.0-smoothstep(0.35,1.1,gritWide);
        vec2 one=vec2(wetNoise(grit),wetNoise(grit*1.9+31.0));
        normal=normalize(mix(normal,vec3(1.6*seen*(one.x-0.5),1.0,1.6*seen*(one.y-0.5)),below));
        // Further down it is a gap between stones, and dark: lit, the sides of far ones stood as posts.
        open=mix(open,GRIT*mix(1.0,0.4+2.4*one.x*one.y,seen)*exp(-2.5*max((vReach.w-vWorld.y)/vReach.y-0.3,0.0)),below);
        speck=mix(speck,mix(1.0,3.0*one.x*one.y,seen),below);
    }
    float spread=max(uMaterial.w,1.0);
    vec3 pool=uFogLit==1?groundLight(vec3(vWorld.x,0.0,uPoolZ+(vWorld.z-uPoolZ)/spread))*uPool/sqrt(spread):vec3(0.0);
    vec3 toLight=normalize(vec3(0.0,LIGHT_HEIGHT-vWorld.y,uPoolZ-vWorld.z));
    float reach=mix(uBound.z,1.0,exp(-max(vWorld.z-uPoolZ,0.0)/max(uBound.y,1e-3)));
    vec3 rock=ROCK*mix(0.5,1.7,vStone.w);
    float across=(uPoolZ-vWorld.z)/SPILL_REACH;
    vec3 spill=mirroredFrom(vWorld,normalize(vec3(0.0,0.55*LIGHT_HEIGHT-vWorld.y,uPoolZ-vWorld.z)),span,SPILL_LEVEL,3.0)/(1.0+across*across);
    vec3 colour=rock*open*((pool*6.0+spill*SPILL)*max(dot(normal,toLight)+0.25,0.0)+(uAmbient+uKey)*reach*(0.6+0.4*normal.y));
    // The coat of water.
    float facing=clamp(dot(normal,view),0.0,1.0), film=COAT+(1.0-COAT)*pow(1.0-facing,5.0);
    vec3 ray=reflect(-view,normal);
    float sees=open*smoothstep(-0.15,0.2,ray.y);
    vec3 coat=mirroredFrom(vWorld,ray,span,COAT_LEVEL,0.0)*film*COAT_GAIN*sees;
    // The rock under the coat is rough: it gives the same light back wide and soft, most where it turns away from the eye.
    coat+=mirroredFrom(vWorld,normalize(ray+vec3(0.0,0.15,0.0)),span,ROUGH_LEVEL,3.0)*ROUGH*(0.25+0.75*pow(1.0-facing,2.0))*open;
    float toNight=max(dot(normal,normalize(view+NIGHT_WAY)),0.0);
    float glint=0.05*pow(toNight,10.0)+speck*(0.35*pow(toNight,60.0)+2.4*small*speck*pow(toNight,420.0));
    vec3 around=mirroredFrom(vWorld,normalize(vec3(-view.x,0.35,-view.z)),span,ROUGH_LEVEL,3.0);
    coat+=(0.85*NIGHT+2.0*pool+2.5*around+22.0*spill)*glint*open*reach;
    // The haze overhead, lit by the ribbons: a broad soft sheen on every face turned up to it, which shows the cuts.
    float overhead=smoothstep(0.1,0.95,ray.y);
    coat+=(uBackdrop+HAZE*(0.6*pool+0.3*NIGHT+0.8*around+12.0*spill)*overhead*overhead)*sees;
    float pixel=length(away)/(0.5*uViewport.y*length(vec3(uMvp[0][1],uMvp[1][1],uMvp[2][1])));
    // As thin as the water that climbs the stone: never over the top of one that stands barely out of it.
    float high=max(min(CURL,0.22*max(vReach.w+vReach.y,0.0)),1.2*pixel), ground=vReach.w-0.12*vReach.y;
    float curl=uPuddles.x>0.0?(1.0-smoothstep(0.35*high,high,vWorld.y))*(1.0-smoothstep(high,3.0*high,ground)):0.0;
    if(curl>0.0) coat+=mirroredFrom(vWorld,reflect(-view,vec3(0.0,1.0,0.0)),span,CURL_LEVEL,1.0)*CURL_GAIN*curl*min(CURL/high,1.0)*mix(0.35,1.0,speck);
    colour+=coat;
    // The mist read once: its own light before the stone, and how much of the stone's comes through (a).
    vec4 mist=uFogRange.w>0.5?fogVolumeAt(vWorld):vec4(mistOver(vec3(0.0),uBackdrop,vWorld),mistTransmittance(vWorld));
    FragColor=vec4(colour*mist.a+mist.rgb,1.0);
    vec3 glowing=coat*mist.a;
    Emission=vec4(glowing,dot(glowing,vec3(0.2126,0.7152,0.0722)));
}
"""

SAMPLERS = {"uReflection": 2, "uFogVolume": FOG_TEXTURE_UNIT, "uBodyField": 14, "uClothPicture": 7}
VERTEX, (FRAGMENT,), BLOCK = portable_program(VERTEX, (FRAGMENT,), block="WaveformStones", samplers=SAMPLERS)

_MESH_HEAD = ("#version 460 core\n#extension GL_EXT_mesh_shader : require\n" + block_declaration(VERTEX, "WaveformStones")
              + SRPSS_TARGET_CLIP_VERTEX_GLSL + _FIELD)
MESH, TASK = _MESH_HEAD + STONES_MESH_MAIN, _MESH_HEAD + STONES_TASK_MAIN

__all__ = ["BLOCK", "FRAGMENT", "GROUND_RISE", "MESH", "SAMPLERS", "TASK", "VERTEX"]
