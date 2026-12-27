"""Waveform infinite wet-floor material; no scene lifetime or simulation."""
from rendering.gl_programs.conventions import (SRPSS_CONVENTIONS_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_GLSL,
                                               SRPSS_TARGET_CLIP_VERTEX_GLSL)
from rendering.gl_programs.light_view_glsl import LIGHT_THROUGH_GLSL, LIGHT_VIEW_GLSL
from rendering.gl_programs.mist import MIST_GLSL
from rendering.gl_programs.reflection import PLANAR_REFLECTION_UNIFORMS
from rendering.gl_programs.waveform_cloth_mirror import RIBBON_MIRROR_GLSL
from rendering.gl_programs.ribbon import FLOOR_GIVE_GLSL
from rendering.gl_programs.wet_ground import WET_GROUND_GLSL
from rendering.gl_programs.waveform_atmosphere import WORLD_FIELD_GLSL
from rendering.gl_programs.waveform_floor_give import GIVE_TILE

#: The storage binding the floor reads the scene's packet at: its samplers hold bindings 0 to 4, and the native core's
#: programs have one binding space (OpenGL's storage and texture units are separate, QRhi's are not).
FLOOR_PATHS_BINDING = 5
_PATHS_AT_0 = "layout(std430,binding=0) readonly buffer Paths"
if WORLD_FIELD_GLSL.count(_PATHS_AT_0) != 1:
    raise RuntimeError("the world field reads the packet at storage binding 0 once")
FLOOR_WORLD_FIELD_GLSL = WORLD_FIELD_GLSL.replace(
    _PATHS_AT_0, f"layout(std430,binding={FLOOR_PATHS_BINDING}) readonly buffer Paths")
from rendering.gl_programs.scene3d import SCENE_EMISSION_OUTPUT_GLSL

FLOOR_VERTEX = "#version 460 core\n" + SRPSS_TARGET_CLIP_VERTEX_GLSL + """
layout(location=0) in vec3 aPosition;
uniform vec2 uViewport;
uniform vec2 u_target_px;
out vec2 vFloorNdc;
void main() {
    vFloorNdc=aPosition.xz*2.0-1.0;
#ifdef SRPSS_FLOOR_CACHE
    // The persistent run still opens on a new key. Clip its unread mesh before any floor shading.
    if(uFloorCache!=1) { gl_Position=vec4(2.0,0.0,0.0,1.0); return; }
#endif
    gl_Position=srpssTargetClip(vec4(vFloorNdc,0.0,1.0),uViewport,u_target_px);
}
"""
# The ground is an opaque infinite world plane, not a finite actor: each Perspective
# pixel ray from the eye meets it, possibly beyond the actor far clip. Only this
# primitive clamps its projected depth; actors retain their camera-owned raster interval.
# With the floor's give on (opt-in) the ray continues past the plane to the yielding surface: it meets the plane first
# and can reach the deepest possible dent (uFloorGive.z) no farther than that depth below it, so its first crossing
# of the surface lies on that interval. A fixed march finds the first step below the surface and bisection refines it.
# Coverage is unchanged (the same rays hit), and the depth is that of the dented point.
FLOOR_WORLD_GLSL = FLOOR_GIVE_GLSL + f"const int GIVE_TILE={GIVE_TILE};\n" + """
layout(location=0) in vec2 vFloorNdc;   // the vertex stage's location (portable output): Mesa matches by location
uniform mat4 uMvp;
uniform mat4 uFloorInverseMvp;
uniform vec3 uEye;
bool floorStill=false;       // no dent reaches this ray: every depth it would read is exactly 0
float floorGiveAt(vec2 xz) { return floorStill?0.0:floorGiveDepth(xz); }
#ifdef SRPSS_GIVE_REACH
layout(std430,binding=19) readonly buffer FloorGiveReach { vec4 giveReach[]; };   // waveform_floor_give.FLOOR_GIVE_REACH_COMPUTE
// Whether the floor lies level from one point of it to another, beyond every dent of the stretch of ribbons beside them.
bool floorGiveStill(vec3 from, vec3 to) {
    float first=(from.x-uFloorGive.x)/uFloorGive.w, last=(to.x-uFloorGive.x)/uFloorGive.w;
    int tile=int(floor(first/float(GIVE_TILE)));
    if(!(abs(last-first)<12.0) || tile<0 || tile>=giveReach.length()) return false;
    vec4 reach=giveReach[tile];
    return reach.z>0.5 && (max(from.z,to.z)+0.1<reach.x || min(from.z,to.z)-0.1>reach.y);
}
#endif
bool floorWorldHit(out vec3 world, out float depth) {
    // A miss leaves the eye's foot point (defined, so the quad's derivatives taken before the miss discards read a
    // value, never an unwritten one).
    world=vec3(uEye.x,0.0,uEye.z);
    depth=1.0;
    vec4 b=uFloorInverseMvp*vec4(vFloorNdc,1.0,1.0);
    vec3 farPoint=b.xyz/b.w;
    vec3 origin=uEye;
    vec3 direction=normalize(farPoint-origin);
    if(direction.y>=0.0)return false;
    float distance_=-origin.y/direction.y;
    if(distance_<=0.0)return false;
    world=origin+direction*distance_;
    world.y=0.0;
    if(uFloorGive.y>0.0) {
        const int STEPS=24;
        float near_=distance_,far_=distance_+uFloorGive.z/max(-direction.y,1e-4);
        float above=near_,below=far_;
#ifdef SRPSS_GIVE_REACH
        // Over level ground the first step already lies below it and the bisection stays within that step: the same steps,
        // with nothing read for them.
        vec3 stepped=origin+direction*mix(near_,far_,1.0/float(STEPS));
        floorStill=stepped.y<0.0 && floorGiveStill(world,stepped);
#endif
        for(int i=1;i<STEPS;i++) {
            float t=mix(near_,far_,float(i)/float(STEPS));
            vec3 p=origin+direction*t;
            if(p.y<=-floorGiveAt(p.xz)) { below=t; break; }
            above=t;
        }
        for(int i=0;i<8;i++) {
            float t=0.5*(above+below);
            vec3 p=origin+direction*t;
            if(p.y<=-floorGiveAt(p.xz)) below=t; else above=t;
        }
        world=origin+direction*below;
        world.y=-floorGiveAt(world.xz);
    }
    vec4 clip=uMvp*vec4(world,1.0);
    // Strictly below the clear depth, so the far ground survives GL_LESS.
    depth=clamp(0.5*(clip.z/clip.w+1.0),0.0,uintBitsToFloat(0x3f7fffffu));
    return true;
}
"""
# RMS slope per uv unit of the shipped smooth wet-surface height map: relief terms work in units of it, so the
# material's shading and the reflection breakup keep their strength if the map is regenerated at another contrast.
HEIGHT_SLOPE_RMS = 5.
FLOOR_FRAGMENT = "#version 460 core\n" + FLOOR_WORLD_GLSL + """
uniform sampler2D uAlbedo;
uniform sampler2D uRoughness;
uniform sampler2D uSlope;      // height slope per uv unit (rg), from the smooth wet-surface height map
uniform int uFlat;
uniform int uFogLit;
uniform vec2 uViewport;
uniform vec2 u_target_px;
uniform vec3 uBackdrop;
uniform vec3 uAmbient;
uniform vec3 uFloorTint;
uniform vec4 uFloor;        // tile, micro tile, reflection gain, f0
uniform vec3 uFloorTone;    // albedo gain, broad relief amplitude, micro relief amplitude
uniform vec3 uRipple;       // reflection offset per unit slope: broad, micro across, micro along
uniform vec4 uStreak;       // optical streak length (world units at Reflection Spread 1), roughness min/max, broad-slope gain to roughness
uniform vec4 uHot;          // reflected luminance at full strength; wet-film breakup share; suppression power; albedo mip bias
uniform vec4 uMaterial;     // albedo contrast, relief shading, reflection relief breakup, source-light depth spread
uniform vec3 uMaterialShape; // material elongation along world z, relief mip bias, column height falloff (world)
uniform float uPool;
uniform float uPoolZ;       // the sheets' depth (world z)
uniform vec4 uColumn;       // fade length toward the camera, far sparkle strength, sparkle threshold, chroma about its luminance (1 as reflected)
uniform vec3 uBound;        // reflected-light ceiling (linear luminance), surface-light reach (world), far surface level
uniform int uSpecMode;      // reflection term: 0 inline, 1 write it alone (pre-pass), 2 read it from uSpecular, 3 none
uniform sampler2D uSpecular;
uniform vec3 uForward;
uniform vec2 uFloorGiveLook; // yielding floor: reflection reach (world), relief shading per unit tilt
uniform vec3 uKey;           // the key light on the open floor (linear), 0 without one (N4.h)
uniform mat4 uShadowLight;   // world to the key light's map of the ribbons
uniform vec4 uShadowRead;    // texels a shadow's edge widens a unit of its caster's height, the widest, the light one stops, Fold Shade
#ifdef SRPSS_FLOOR_SHADOW
uniform sampler2D uShadowMap; // the light left behind the ribbons (light_view_glsl), read only where they cast
#endif
#ifdef SRPSS_CLOTH_MIRROR
uniform sampler2D uClothPicture; // the ribbons in the mirror (waveform_cloth_mirror): their colour by how much they cover
#endif
uniform vec3 uMirror;       // how much of that image the floor shows (0: none), its softness (below 0: the crisp style; with
                            // pools the widest a pool gets), a pool of light's radius
uniform vec4 uStones;       // the loose stones on it (stones.py): size, how many of each grade
uniform vec4 uPuddles;      // water lying in the ground's hollows: how high it stands (0: none), 1 over a hollow's width
                            // (world), how ragged its shores are, how far its ripples tilt it
uniform vec4 uRippleDrift;  // where the two ripple trains have run to, in their own tiles
uniform int uFloorCache;    // 1: the view-fixed terms (albedo grain, rise) read from the floor cache (8.W; the native
                            // record's, set while the camera holds; the Python renderer leaves it 0)
layout(location=0) out vec4 FragColor;
#ifdef SRPSS_FLOOR_CACHE
// The floor cache's pass (8.W): this fragment's own grain (location 0's red) and rise, each into an r32f attachment
// of a single-sampled target on the scene's pixel grid, drawn again only when its key changes (ABI 60).
layout(location=1) out vec4 CacheGrainG;
layout(location=2) out vec4 CacheGrainB;
layout(location=3) out vec4 CacheRise;
#define FLOOR_CACHE_READ(map) 0.0
#else
#ifdef SRPSS_PREPASS
// The pre-pass (uSpecMode 1) on its own pixels: what it reads of the maps kept in the same way by a pass of its own, their
// roughness and the slope of the broad relief.
#define FLOOR_CACHE_READ(map) 0.0
#ifdef SRPSS_PREPASS_CACHE
layout(location=1) out vec4 KeptSlopeX;
layout(location=2) out vec4 KeptSlopeY;
#else
uniform sampler2D uKeptRoughness;
uniform sampler2D uKeptSlopeX;
uniform sampler2D uKeptSlopeY;
#define PREPASS_CACHE_READ(map) texelFetch(map,ivec2(gl_FragCoord.xy),0).r
#endif
#else
uniform sampler2D uCacheGrainR;
uniform sampler2D uCacheGrainG;
uniform sampler2D uCacheGrainB;
uniform sampler2D uCacheRise;
#define FLOOR_CACHE_READ(map) texelFetch(map,ivec2(gl_FragCoord.xy),0).r
#endif
#endif
""" + SCENE_EMISSION_OUTPUT_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SRPSS_TARGET_CLIP_GLSL + FLOOR_WORLD_FIELD_GLSL + MIST_GLSL + PLANAR_REFLECTION_UNIFORMS + LIGHT_VIEW_GLSL + LIGHT_THROUGH_GLSL + WET_GROUND_GLSL + """
// The puddles' ripples: a train's width, the levels its finest waves are smoothed by, and how far off what it bends is taken to be (world); the dry ground beside them:
// how much of the reflection it keeps, its stones' width, how strongly they shade and glint, the shore's own light; and how
// much of the glow over it and of the night sky water gives back at a glance.
const float RIPPLE_TILE=9.0, RIPPLE_SMOOTH=2.75, RIPPLE_REACH=6.0, STONE_TILE=1.3, STONE_SHADE=1.1, STONE_EDGE=0.2, STONE_TILT=0.3, STONE_REACH=8.0, STONE_BLUR=3.0,
            STONE_SOFT=14.0, STONE_GRIT=0.3, STONE_GLINT=1.6, NIGHT_GLINT=0.05,
            WATER_LEAN=0.14, WATER_SHINE=2.8,   // how far its small waves lean, about one spread (radians): lights lie soft on it; the light they gather
            WATER_DRAWN=0.3,   // and how far at most they draw one out (world): far water keeps its waves one by one, silver and dark; without this it was an even sheet
            WATER_ACROSS=0.22, WATER_ALONG=0.65,   // how much of the larger waves' bend moves a light aside, and along itself
            SHORE_LIGHT=0.6, WATER_GLOW=0.05, WATER_SKY=1.5;
const float HEIGHT_SLOPE_RMS=""" + repr(HEIGHT_SLOPE_RMS) + """;
// The maps' and the reflection's anisotropy (N5.4: the shader's taps, rendering/gl_programs/anisotropic.py, in both
// renderers; the samplers at 1x, as the native core's are): the maps' former hardware 8x, the reflection's 16x.
const float MAP_ANISOTROPY=8.0;
const float REFLECTION_ANISOTROPY=16.0;
// A map read at a mip bias, given the coordinate's screen gradients (taken by the caller before any lane can leave):
// the bias scales the footprint by 2^bias, the hardware's bias on its own level.
vec4 mapRead(sampler2D map, vec2 uv, vec2 dUvdx, vec2 dUvdy, float bias) {
    float scale=exp2(bias);
    return srpssAnisotropic(map,uv,dUvdx*scale,dUvdy*scale,MAP_ANISOTROPY);
}
// World-space slope of one height sample set at two incommensurate orientations (no visible tile lattice); dXz the
// screen gradients of xz.
vec2 slopeAt(vec2 xz, mat2 dXz, float tile, float bias) {
    mat2 turn=mat2(0.6,-0.8,0.8,0.6);
    vec2 uv=xz/tile;
    vec2 dx=dXz[0]/tile, dy=dXz[1]/tile;
    vec2 near=mapRead(uSlope,uv,dx,dy,bias).rg;
    vec2 far=transpose(turn)*mapRead(uSlope,turn*uv*1.37+vec2(.31,.47),turn*dx*1.37,turn*dy*1.37,bias).rg*1.37;
    return (0.6*near+0.4*far)/tile;
}
// A wet floor's column: the reflected image drawn out along the view, as smooth coloured mass. A plain average over
// a long column is the mean of every crossing sheet above it (a uniform grey veil); a column belongs to the light it
// reflects. Taps are weighted by their luminance (power COLUMN_POWER), so the column carries the strength of the
// light along it and dim reflected light stays dim. The power is gentle on purpose: a steep power is winner-take-all,
// and as sheets move the winning tap jumps, so the column's colour and level pop between frames (flicker). Its hue
// comes from the coloured light along it (chroma-weighted), so a grey haze or a white crossing never washes a column
// out to pastel. Light high above the floor spreads its column over far more floor (glossy spread grows with height),
// so each tap's light falls with its own reflected height (the emitters' luminance-weighted height in alpha). Tap
// footprints overlap (COLUMN_OVERLAP spacings tall): a sheet thinner than a reflection texel never falls between taps
// or through a footprint edge, so the column changes only as smoothly as the sheets above it, a soft smeared mass
// rather than a crisp streak.
const int COLUMN_TAPS=8;
const float COLUMN_POWER=2.0;
const float COLUMN_OVERLAP=2.0;
vec3 columnReflection(vec2 screenUv, vec2 dScreenUvdx, vec2 dScreenUvdy, vec2 offset, float halfLength, float across) {
    vec2 size=vec2(textureSize(uReflection,0));
    float pixelSpan=max(length(dScreenUvdx*size),length(dScreenUvdy*size));
    float span=max(across,pixelSpan);
    float spacing=2.0*halfLength/float(COLUMN_TAPS);
    vec2 dx=vec2(span/size.x,0.0), dy=vec2(0.0,max(span/size.y,COLUMN_OVERLAP*spacing));
    vec2 uv=screenUv+offset;
    vec3 colour=vec3(0.0);
    float tint=0.0, weight=0.0, moment=0.0, total=0.0;
    for(int i=0;i<COLUMN_TAPS;i++) {
        float t=(float(i)+0.5)*2.0/float(COLUMN_TAPS)-1.0;
        vec4 sample_=srpssAnisotropic(uReflection,clamp(uv+vec2(0.0,t*halfLength),vec2(0),vec2(1)),dx,dy,
                                      REFLECTION_ANISOTROPY);
        float raw=max(dot(sample_.rgb,vec3(0.2126,0.7152,0.0722)),0.0);
        float height=raw>1e-6?max(sample_.a/raw,0.0):0.0;
        float spread=uMaterialShape.z/(uMaterialShape.z+height);
        spread*=spread;  // the glossy lobe spreads in both image axes
        vec3 tap=sample_.rgb*spread;
        float luminance=raw*spread;
        // Light decays with its distance along the column, so a column fades away from its source, not a bar.
        float along=exp(-2.0*t*t);
        float decayed=along*luminance;
        float hot=pow(decayed,COLUMN_POWER);
        // Chroma share of this tap (0 grey .. 1 pure hue): coloured light names the column's hue.
        float peak=max(max(tap.r,tap.g),tap.b);
        float chroma=peak>1e-6?(peak-min(min(tap.r,tap.g),tap.b))/peak:0.0;
        float hue=hot*(0.05+chroma*chroma);
        colour+=hue*tap/max(luminance,1e-6); tint+=hue;
        weight+=hot; moment+=hot*decayed; total+=pow(along,COLUMN_POWER+1.0);
    }
    if(weight<=1e-12 || tint<=1e-12) return vec3(0.0);
    colour/=tint;  // unit-luminance hue of the coloured light along the column
    // Strength: the power mean of the decayed light along the column (a uniform field keeps its own level),
    // carried by the column's hue.
    float strength=pow(moment/total,1.0/(COLUMN_POWER+1.0));
    return colour*strength/max(dot(colour,vec3(0.2126,0.7152,0.0722)),1e-6);
}
""" + RIBBON_MIRROR_GLSL + """
// Where on screen a surface tilted to `normal` shows what lies `reach` along its reflected ray, less the pixel itself.
vec2 bentReflection(vec3 world, vec3 normal, vec2 screenUv, float reach) {
    vec3 target=world+reflect(normalize(world-uEye),normal)*reach;
    target.y=-target.y;
    vec4 clip=uMvp*vec4(target,1.0);
    if(clip.w<=1e-4) return vec2(0.0);
    return clamp(ndcToUv(clip.xy/clip.w)-screenUv,vec2(-0.25),vec2(0.25));
}
// The wet film follows the yielding floor: the reflected ray leaves the dented surface about its own normal, and the
// planar reflection is read where the image of what that ray reaches (uFloorGiveLook.x along it) lies on screen. On
// the undented plane this is exactly the pixel itself, so the dent bends the reflected column; it never shifts it.
// Perspective only (the sole projection): the view ray runs from the eye.
vec2 floorGiveReflection(vec3 world, vec3 normal, vec2 screenUv) {
    return bentReflection(world,normal,screenUv,uFloorGiveLook.x);
}
// How far a point of the floor lies from the sheets on the eye's side of them, in front or behind; eased where the eye
// passes their own plane.
float towardEye(vec3 world) { return max((world.z-uPoolZ)*clamp(uEye.z-uPoolZ,-1.0,1.0),0.0); }
// Mip-biased: at this grazing angle the colour scan aliases into horizontal bands once lit. The albedo is stored
// sRGB-encoded in plain RGBA8 and decoded here (N0.3 decision F4).
vec3 floorGrain(vec2 uv,vec2 dUvdx,vec2 dUvdy) {
    mat2 turn=mat2(0.6,-0.8,0.8,0.6);
    return mix(srgbToLinear(mapRead(uAlbedo,uv,dUvdx,dUvdy,uHot.w).rgb),
               srgbToLinear(mapRead(uAlbedo,turn*uv*1.37+vec2(.31,.47),turn*dUvdx*1.37,turn*dUvdy*1.37,uHot.w).rgb),.4);
}
void main() {
    srpssItemOnly(uViewport,u_target_px);
    vec2 screenUv=srpssGlFragUv(uViewport,u_target_px);  // OpenGL's form (rows bottom-up) on every target
    vec3 vWorldPos;float groundDepth;
    bool hit=floorWorldHit(vWorldPos,groundDepth);
    // Every derivative is taken here, before the miss discards: Vulkan's discard ends the lane (SPIR-V OpKill) where
    // OpenGL keeps it as a helper, so a derivative after it is undefined (R-210). The map reads below take them.
    vec2 dScreenUvdx=dFdx(screenUv), dScreenUvdy=dFdy(screenUv);
    mat2 dWorldXz=mat2(dFdx(vWorldPos.xz),dFdy(vWorldPos.xz));
#ifndef SRPSS_NO_WATER
    // Water in the ground's hollows: the hollows stand still, whatever the music does. Only its ripples move.
    // Read before the miss leaves: how far the ripples throw the pixels beside this one is a derivative too.
    bool puddled=uPuddles.x>0.0;
    WetGround wet=WetGround(0.0,0.0,0.0,1.0);
    vec2 rippled=vec2(0.0);
    if(puddled && hit) {
        vec2 spot=vWorldPos.xz*uPuddles.y;
        float across=length(dWorldXz[0])*uPuddles.y, along=length(dWorldXz[1])*uPuddles.y;
        float height=pooledHeight(spot,uPuddles.z,sqrt(across*along));
        wet=wetGround(uPuddles.x-height,0.6*max(across,along));
        if(uPuddles.w>0.0 && wet.water>0.0) {
            mat2 turn=mat2(0.6,-0.8,0.8,0.6);
            vec2 one=vWorldPos.xz/RIPPLE_TILE, two=turn*vWorldPos.xz/(0.61*RIPPLE_TILE);
            mat2 dOne=mat2(dWorldXz[0]/RIPPLE_TILE,dWorldXz[1]/RIPPLE_TILE), dTwo=mat2(turn*dOne[0]/0.61,turn*dOne[1]/0.61);
            vec2 tilt=mapRead(uSlope,one+uRippleDrift.xy,dOne[0],dOne[1],RIPPLE_SMOOTH).rg
                     +transpose(turn)*mapRead(uSlope,two+uRippleDrift.zw,dTwo[0],dTwo[1],RIPPLE_SMOOTH).rg;
            tilt*=uPuddles.w*wet.water/RIPPLE_TILE;
            rippled=bentReflection(vWorldPos,normalize(vec3(-tilt.x,1.0,-tilt.y)),screenUv,RIPPLE_REACH);
        }
    }
    vec4 ripplePixel=vec4(dFdx(rippled),dFdy(rippled));
#else
    const bool puddled=false; const WetGround wet=WetGround(0.0,0.0,0.0,1.0);   // the pre-pass and the caches know none
    const vec2 rippled=vec2(0.0); const vec4 ripplePixel=vec4(0.0);
#endif
    if(!hit)discard;
#ifndef SRPSS_NO_DEPTH
    gl_FragDepth=groundDepth;  // the pre-pass's target has no depth: its program is compiled without this write
#endif
    if(uFlat==1) { FragColor=vec4(vec3(0.25),1.0); Emission=vec4(0.0); return; }
    vec3 giveNormal=vec3(0.0,1.0,0.0);
    if(uFloorGive.y>0.0 && !floorStill) { vec2 g=floorGiveGradient(vWorldPos.xz); giveNormal=normalize(vec3(g.x,1.0,g.y)); }
    // 8.W: the grain and the rise are view-fixed (the hit and its screen gradients only), so the floor cache's pass
    // ran this same arithmetic on this same pixel grid (the same 2x2 quads) and they are read back exactly. Never on
    // the pre-pass's own grid, never with the yielding floor (its hit moves with the music).
    bool cached=false, kept=false;                // `kept`: the pre-pass has what it reads of the maps from its own cache
#ifdef SRPSS_PREPASS
#ifndef SRPSS_PREPASS_CACHE
    kept=uFloorCache==1 && uFloorGive.y<=0.0;
#endif
#else
#ifndef SRPSS_FLOOR_CACHE
    cached=uFloorCache==1 && uFloorGive.y<=0.0 && uSpecMode!=1;
#endif
#endif
    // The material is laid out elongated along world z: this camera looks along the ground at a few degrees, which
    // flattens isotropic concrete into hairline scanlines; elongated, its blotches and relief read at the
    // proportions of a wet floor seen from standing height. World-fixed, so it never swims with the view.
    vec2 materialXz=vec2(vWorldPos.x,vWorldPos.z/max(uMaterialShape.x,1.0));
    vec2 materialScale=vec2(1.0,1.0/max(uMaterialShape.x,1.0));
    mat2 dMaterialXz=mat2(dWorldXz[0]*materialScale,dWorldXz[1]*materialScale);
    vec2 uv=materialXz/uFloor.x;
    vec2 dUvdx=dMaterialXz[0]/uFloor.x, dUvdy=dMaterialXz[1]/uFloor.x;
    // Offsets and relief follow the viewed ground axes, so a turned camera streaks along its own view.
    vec3 groundForward=normalize(vec3(uForward.x,0.0,uForward.z));
    vec3 groundRight=cross(groundForward,vec3(0,1,0));
    vec2 broadSlope=vec2(0.0);  // read again only by the inline reflection term
    if(!kept && (!cached || uSpecMode<2)) broadSlope=slopeAt(materialXz,dMaterialXz,uFloor.x,uMaterialShape.y);
    float surfaceRoughness=0.0;
#ifdef SRPSS_PREPASS
#ifdef SRPSS_PREPASS_CACHE
    surfaceRoughness=mapRead(uRoughness,uv,dUvdx,dUvdy,uHot.w).r;
    FragColor=vec4(surfaceRoughness,0.0,0.0,1.0); KeptSlopeX=vec4(broadSlope.x,0.0,0.0,1.0);
    KeptSlopeY=vec4(broadSlope.y,0.0,0.0,1.0); Emission=vec4(0.0);
    return;
#else
    if(kept) {
        surfaceRoughness=PREPASS_CACHE_READ(uKeptRoughness);
        broadSlope=vec2(PREPASS_CACHE_READ(uKeptSlopeX),PREPASS_CACHE_READ(uKeptSlopeY));
    }
#endif
#endif
    // Unit-RMS rise of the broad relief along the view. Foreshortening turns it into the long horizontal breaks a
    // grazing wet floor shows; the material's shading and the reflection's breakup are both this one surface.
    float rise=cached?FLOOR_CACHE_READ(uCacheRise)
                     :dot(vec3(broadSlope.x,0,broadSlope.y),groundForward)*uFloor.x/HEIGHT_SLOPE_RMS;
#ifdef SRPSS_FLOOR_CACHE
    vec3 cache=floorGrain(uv,dUvdx,dUvdy);
    FragColor=vec4(cache.r,0.0,0.0,1.0); CacheGrainG=vec4(cache.g,0.0,0.0,1.0); CacheGrainB=vec4(cache.b,0.0,0.0,1.0);
    CacheRise=vec4(rise,0.0,0.0,1.0); Emission=vec4(0.0);
    return;
#endif
    vec3 specular=vec3(0.0);        // a floor of Reflectivity 0 reflects nothing: its mirrored view is not drawn at all
    if(uFloor.z<=0.0 || uSpecMode==3) {
    } else if(uSpecMode==2) {
        specular=textureLod(uSpecular,screenUv+rippled,0.0).rgb;   // one level: no derivative
    } else {
    if(!kept) surfaceRoughness=mapRead(uRoughness,uv,dUvdx,dUvdy,uHot.w).r;
    vec2 broad=broadSlope*uFloorTone.y;
    vec2 micro=vec2(0.0);           // it shows only where it moves the reflection
    if(uRipple.y!=0.0 || uRipple.z!=0.0) micro=slopeAt(vWorldPos.xz,dWorldXz,uFloor.y,0.0)*uFloorTone.z;
    vec2 axes=vec2(dot(vec3(broad.x,0,broad.y),groundRight),dot(vec3(broad.x,0,broad.y),groundForward));
    vec2 fine=vec2(dot(vec3(micro.x,0,micro.y),groundRight),dot(vec3(micro.x,0,micro.y),groundForward));
    vec2 offset=axes*uRipple.x+fine*vec2(uRipple.y,uRipple.z);
    offset+=rippled;
    if(uFloorGive.y>0.0) offset+=floorGiveReflection(vWorldPos,giveNormal,screenUv);
    float roughness=mix(uStreak.y,uStreak.z,clamp(surfaceRoughness+length(broad)*uStreak.w,0.0,1.0));
    // Optical streak length is fixed in world units. A fixed UV length grew with
    // the edge-resize aperture and washed the same physical reflection away.
    vec4 clip=uMvp*vec4(vWorldPos,1.0);
    vec4 direction=uMvp*vec4(groundForward,0.0);
    float projected=abs(0.5*(direction.y*clip.w-clip.y*direction.w)/(clip.w*clip.w));
    float streak=uStreak.x*uReflectionLook.x*projected;
    vec3 reflected=columnReflection(screenUv,dScreenUvdx,dScreenUvdy,offset,streak*roughness,
                                    exp2(mix(uReflectionLook.y,uReflectionLook.z,roughness)));
    vec3 view=normalize(vWorldPos-uEye);
    float cosine=clamp(abs(uFloorGive.y>0.0?dot(view,giveNormal):view.y),0.0,1.0);
    float fresnel=uFloor.w+(1.0-uFloor.w)*pow(1.0-cosine,5.0);
    // A rough wet floor shows its hot light, not a dim copy of everything: reflected light below uHot.x falls
    // away quadratically, so columns stand over dark concrete. The wet film breaks them up gently (uHot.y).
    // Relative to the scene's own reflected light (the reflection's coarsest mip): quiet and loud states both keep
    // columns over dark concrete. A fixed threshold blacked out the quiet floor and washed the loud one.
    float hot=dot(reflected,vec3(0.2126,0.7152,0.0722));
    float scene=dot(textureLod(uReflection,vec2(0.5),20.0).rgb,vec3(0.2126,0.7152,0.0722));
    reflected*=pow(clamp(hot/max(uHot.x*scene,1e-4),0.0,1.0),uHot.z);
    // The reflection carries the sheets' own saturated hue: chroma about its luminance is lifted (uColumn.w),
    // so the coloured mass reads as teal or orange over the grey concrete rather than a pastel wash.
    float hueLevel=dot(reflected,vec3(0.2126,0.7152,0.0722));
    reflected=max(vec3(hueLevel)+(reflected-vec3(hueLevel))*uColumn.w,vec3(0.0));
    // Wet-film grain and sparkle sample the albedo's finest level; at this grazing view that grain is sub-pixel
    // and shimmers as the light under it moves, so both are opt-in (uHot.y, uColumn.z; 0 is a smooth column).
    float film=1.0;
    if(uHot.y>0.0 || uColumn.z>0.0)
        film=srgbToLinear(mapRead(uAlbedo,uv*2.3+vec2(.17,.61),dUvdx*2.3,dUvdy*2.3,0.0).rgb).r
             /max(srgbToLinear(mapRead(uAlbedo,uv*2.3+vec2(.17,.61),dUvdx*2.3,dUvdy*2.3,6.0).rgb).r,1e-3);
    if(uHot.y>0.0) reflected*=mix(1.0,smoothstep(0.6,1.25,film),uHot.y);
    // Relief breakup: facets tilted along the view send the column's light toward or away from the eye. Linear in
    // the zero-mean rise, so the column's mass is broken into the relief's long horizontal bands at any filtering
    // distance, never dimmed or brightened overall.
    reflected*=max(1.0-uMaterial.z*rise,0.0);
    // Column shaping: brightest at the contact under the sheets, fading toward the camera to its far level
    // (where, with a sparkle threshold, only the wet film's brighter grains still catch it).
    float toward=towardEye(vWorldPos);
    float near=exp(-toward/max(uColumn.x,1e-3));
    float sparkle=uColumn.z>0.0?smoothstep(uColumn.z,1.0,film):1.0;
    reflected*=mix(sparkle*uColumn.y,1.0,near);
    specular=reflected*fresnel*uFloor.z;
    // Bounded at its owner: the reflected light compresses smoothly toward a ceiling (saturating, never clipped,
    // hue kept), so strong preset lighting gives coloured mass under the sheets, never a flooded plane. Below the
    // ceiling the response is nearly linear, so restrained reflections keep their look.
    float level=dot(specular,vec3(0.2126,0.7152,0.0722));
    float ceiling=max(uBound.x,1e-4);
    if(level>1e-6) specular*=ceiling*(1.0-exp(-level/ceiling))/level;
    }
    if(uSpecMode==1) { FragColor=vec4(specular,1.0); Emission=vec4(0.0); return; }
    float shows=puddled?wet.water:1.0;                        // rough dry ground holds no picture, only glints
    specular*=shows;
    // The concrete's own variation is restored around its exact mean (the 1x1 level), so legibility never changes the
    // floor's level.
    vec3 grain=cached?vec3(FLOOR_CACHE_READ(uCacheGrainR),FLOOR_CACHE_READ(uCacheGrainG),FLOOR_CACHE_READ(uCacheGrainB))
                     :floorGrain(uv,dUvdx,dUvdy);
    vec3 mean=srgbToLinear(textureLod(uAlbedo,vec2(0.5),20.0).rgb);
    vec3 albedo=max(mean+(grain-mean)*uMaterial.x,vec3(0.0))*uFloorTone.x;
    // Local source light uses the same physical cloth field as the atmosphere, never a projected envelope. A grazing
    // view compresses its depth falloff into one bright line across the image, so the receiver reads it with depth
    // spread out from the sheets' plane and its peak lowered by the square root of that spread (a soft pool, not a
    // seam; its light still reaches the ground under the sheets).
    float spread=max(uMaterial.w,1.0);
    vec3 poolPoint=vec3(vWorldPos.x,0.0,uPoolZ+(vWorldPos.z-uPoolZ)/spread);
    vec3 pool=uFogLit==1?groundLight(poolPoint)*uPool/sqrt(spread):vec3(0.0);
    // Relief shading: light arrives from beyond the sheets, so faces falling away from the eye catch it. Zero-mean
    // over the relief: the concrete reads at every reflection strength without changing its level.
    float shade=clamp(1.0-uMaterial.y*rise,0.25,2.0);
    float glint=0.0;                                          // how much of a stone's light this pixel catches,
    vec2 caught=screenUv;                                     // and where in the reflection it shows it from
    if(puddled) {
        // Water hides the ground's relief. Dry ground beside it is dark and stands up in stones: what shows them is the
        // glint of their wet faces, in the ribbons' colours near them and faintly in the night's far off.
        // Where the water lies flat over them, out of reach of its edge's light, they show in nothing below.
        vec2 stones=vec2(0.0), gravel=vec2(0.0);
        if(wet.water<1.0 || wet.shore>1e-12) {
            stones=slopeAt(vWorldPos.xz,dWorldXz,STONE_TILE,0.0)*STONE_TILE;
            gravel=slopeAt(vWorldPos.zx,mat2(dWorldXz[0].yx,dWorldXz[1].yx),0.31*STONE_TILE,0.0).yx*0.31*STONE_TILE;
        }
        float facing=-dot(vec3(stones.x,0,stones.y)+0.6*vec3(gravel.x,0,gravel.y),groundForward);
        // Where real stones lie (stones.py) the ground between them is only a dark gap; where they are too far to draw it
        // stands in for them.
        float covered=uStones.w>0.0?min(uStones.w,1.0)*(1.0-wet.water)*smoothstep(2.0,5.0,STONE_GRIT*uStones.x/max(length(dWorldXz[0]),1e-5)):0.0;
        shade=mix(clamp(shade+STONE_SHADE*facing,0.02,4.0),1.0,wet.water)*wet.ground*(1.0-0.75*covered);
        // Every wet stone is a small tilted mirror: it shows the ribbons' light from another height than its neighbour, so
        // a light over dry ground breaks into glints drawn out toward the eye instead of lying there as a picture.
        float turned=smoothstep(STONE_EDGE,STONE_EDGE+0.7,facing);
        glint=turned*(1.0-wet.water)*mix(0.45,1.0,wet.damp)*(1.0-0.94*covered);
        vec2 tilt=STONE_TILT*(stones+gravel);
        caught=clamp(screenUv+bentReflection(vWorldPos,normalize(vec3(-tilt.x,1.0,-tilt.y)),screenUv,STONE_REACH),
                     vec2(0.0),vec2(1.0));
        if(glint>0.0 && uSpecMode!=3 && uFloor.z>0.0)
            specular+=min(textureLod(uReflection,caught,STONE_BLUR).rgb,vec3(6.0))*STONE_GLINT*glint;
        specular+=(pool+uAmbient*uFloorTone.x)*NIGHT_GLINT*glint;
        // The water's edge catches the light where the grain turns it that way, so it comes and goes along the shore.
        specular+=pool*SHORE_LIGHT*wet.shore*smoothstep(0.0,0.6,facing);
        // Flat water gives back the glow that hangs over it, the more the lower it is seen: a sheen, not a hole.
        float skims=mix(0.3,1.0,pow(1.0-clamp(abs(normalize(vWorldPos-uEye).y),0.0,1.0),5.0));
        specular+=(pool*WATER_GLOW+uBackdrop*WATER_SKY)*skims*wet.water;
    }
    // The dent's slopes by the same rule: its far side, turned toward the eye, is a little darker.
    if(uFloorGive.y>0.0) shade*=clamp(1.0+uFloorGiveLook.y*dot(giveNormal.xz,groundForward.xz),0.25,2.0);
    // The night's light is the sheets': concrete is lit near them and falls off toward the camera to a dark far
    // level, so a wide view shows dark wet ground in front rather than an evenly lit grey plane (beyond the sheets
    // the mist already takes the ground into the dark). Smooth and world-fixed: no seam, no motion.
    float reach=exp(-max(vWorldPos.z-uPoolZ,0.0)/max(uBound.y,1e-3));
    vec3 ambient=uAmbient*mix(uBound.z,1.0,reach);
    // The key light: even over the floor but for what the ribbons stop of it.
    vec3 key=uKey*mix(uBound.z,1.0,reach);   // it falls off toward the viewer as the rest of the surface light does
#ifdef SRPSS_FLOOR_SHADOW
    float blur;
    vec2 there=lightPlace(uShadowLight,vWorldPos).xy;
    float lit=lightSheetsLeft(uShadowMap,there,uShadowRead.x,uShadowRead.y,uShadowRead.z,uShadowRead.w,blur);
    if(lit<0.999) key*=lit*lightThreads(uShadowMap,there,blur,4,0.0);   // no pattern where nothing stands in the light
#endif
    vec3 colour=albedo*uFloorTint*(ambient+pool+key)*shade+specular;
    vec3 mirrored=vec3(0.0);
#ifdef SRPSS_CLOTH_MIRROR
    if(uMirror.x>0.0) {
        vec2 there=screenUv+rippled;
        if(uFloorGive.y>0.0) there+=floorGiveReflection(vWorldPos,giveNormal,screenUv);
        vec3 seen=vWorldPos-uEye;
        vec4 image;
        if(uMirror.z>0.0) {
            // The floor's relief breaks the pools' edges, as it does the reflected light's.
            vec2 wide=slopeAt(materialXz,dMaterialXz,uFloor.x,uMaterialShape.y)*uFloorTone.y;
            vec2 small=vec2(0.0);
            if(uRipple.y!=0.0 || uRipple.z!=0.0) small=slopeAt(vWorldPos.xz,dWorldXz,uFloor.y,0.0)*uFloorTone.z;
            there+=vec2(dot(vec3(wide.x,0,wide.y),groundRight),dot(vec3(wide.x,0,wide.y),groundForward))*0.4*uRipple.x
                  +vec2(dot(vec3(small.x,0,small.y),groundRight),dot(vec3(small.x,0,small.y),groundForward))*0.4*uRipple.yz;
            image=mirrorPools(there,uMirror.z,uMirror.y,max(1.0-2.0*uMaterial.z*rise,0.0));
        } else {
            // How high over the floor the mirrored view meets the ribbons' axis: exact, so the softness has no steps,
            // from whichever side of the ribbons the eye looks.
            float along=seen.z<0.0?min(seen.z,-1e-3):max(seen.z,1e-3);
            float hangs=max(-seen.y*(RIBBON_AXIS_Z-vWorldPos.z)/along,0.0);
            if(!puddled) {
                vec4 at=uMvp*vec4(vWorldPos,1.0), way=uMvp*vec4(groundRight,0.0);
                image=mirrorSoft(there,max(uMirror.y,0.0)*hangs*length(0.5*(way.xy*at.w-at.xy*way.w))/(at.w*at.w));
            } else if(wet.water<=0.0) {
                image=vec4(0.0);                              // dry ground holds no picture: its share below is none
            } else {
                float far=length(seen)*abs(RIBBON_AXIS_Z-vWorldPos.z)/abs(along), lean=uMirror.y>=0.0?WATER_LEAN:0.4*WATER_LEAN;
                lean*=2.0/sqrt(1.0+lean*lean*far*far/(WATER_DRAWN*WATER_DRAWN));
                // The waves the eye does see slide the light along itself far more than across.
                there-=rippled*vec2(1.0-WATER_ACROSS,1.0-WATER_ALONG);
                vec4 pixel=vec4(dScreenUvdx,dScreenUvdy)+ripplePixel*vec2(WATER_ACROSS,WATER_ALONG).xyxy;
                image=mirrorDrawn(there,bentReflection(vWorldPos,normalize(vec3(0.0,1.0,0.0)-lean*groundForward),screenUv,far),
                                  bentReflection(vWorldPos,normalize(vec3(0.0,1.0,0.0)+lean*groundForward),screenUv,far),pixel);
                image.rgb*=WATER_SHINE;
            }
            // A dark floor keeps the hot light and lets the dim go: loud ribbons stand out in it, quiet ones sink. A
            // pale one shows the picture as it is, dark cloth too.
            float keeps=mix(uMirror.y>=0.0?0.8:0.55,1.7,smoothstep(0.1,1.1,dot(image.rgb,vec3(0.2126,0.7152,0.0722))));
            image.rgb*=mix(keeps,1.0,smoothstep(0.08,0.3,dot(colour,vec3(0.2126,0.7152,0.0722))));
            // Black water keeps a ribbon's bright edges and lets the cloth between them sink, gradually: a steep curve here cut
            // every soft light on it out with a hard edge.
            if(puddled) image.rgb*=mix(1.0,mix(0.55,2.1,smoothstep(0.03,0.6,max(image.r,max(image.g,image.b)))),wet.water);
        }
        float grazing=clamp(abs(dot(normalize(seen),giveNormal)),0.0,1.0);
        float film=mix(max(uFloor.w,0.05),1.0,pow(1.0-grazing,5.0));   // seen from above too, a floor shows it
        // Weaker toward the viewer, as the columns are.
        float share=(1.0-exp(-film*uMirror.x))*mix(uColumn.y,1.0,exp(-towardEye(vWorldPos)/max(uColumn.x,1e-3)));
        share*=shows;
        image.rgb*=share;
        colour=colour*(1.0-image.a*share)+image.rgb;
        // Its hot light glows as the ribbons' own does: in the scene's bloom.
        // The stones' glints out of the same picture, one soft read.
        if(glint>0.0) {
            vec3 stone=min(mirrorSoft(caught,STONE_SOFT/uViewport.y).rgb,vec3(6.0))*(1.0-exp(-uMirror.x))*STONE_GLINT*glint;
            colour+=stone; image.rgb+=stone;
        }
        mirrored=image.rgb*smoothstep(0.25,1.2,dot(image.rgb,vec3(0.2126,0.7152,0.0722)));
    }
#endif
    // The mist read once (``mistOver`` and how much of the floor's light comes through it).
    float clear;
    if(uFogRange.w>0.5) { vec4 fog=fogVolumeAt(vWorldPos); clear=fog.a; colour=colour*fog.a+fog.rgb; }
    else { clear=mistTransmittance(vWorldPos); colour=mix(mistColour(uBackdrop,vWorldPos),colour,clear); }
    FragColor=vec4(colour,1.0);
    vec3 glowing=(specular+mirrored)*clear;
    Emission=vec4(glowing,dot(glowing,vec3(0.2126,0.7152,0.0722)));
}
"""
FLAT = {'ribbon': (1., 0., 1.)}

# N1.6: the floor's values in one std140 pass block (``portable_program``), each sampler at the unit its owner binds
# (``rendering.quick.scene3d.waveform_plan``): albedo 0, slope 1, reflection 2, roughness 3, the specular pre-pass 4, the
# mist volume FOG_TEXTURE_UNIT, the floor cache 9-12 (8.W: the native core's only; the Python renderer leaves
# uFloorCache 0 and never reads them; in the pre-pass its own cache, 9-11), the yielding floor 13, the world body field 14, the key light's map 6 (N4.h: the
# core's only, in the shadowed floor's pack alone), the ribbons' mirror image 7 (the core's only, the scene's floor).
from rendering.gl_programs.mist import FOG_TEXTURE_UNIT as _FOG_UNIT  # noqa: E402
from rendering.gl_programs.portable import portable_program  # noqa: E402

FLOOR_SAMPLERS = {"uAlbedo": 0, "uSlope": 1, "uReflection": 2, "uRoughness": 3, "uSpecular": 4, "uFogVolume": _FOG_UNIT,
                  "uCacheGrainR": 9, "uCacheGrainG": 10, "uCacheGrainB": 11, "uCacheRise": 12, "uFloorGiveField": 13,
                  "uKeptRoughness": 9, "uKeptSlopeX": 10, "uKeptSlopeY": 11,
                  "uBodyField": 14, "uShadowMap": 6, "uClothPicture": 7}
FLOOR_VERTEX, (FLOOR_FRAGMENT,), FLOOR_BLOCK = portable_program(FLOOR_VERTEX, (FLOOR_FRAGMENT,), block="WaveformFloor",
                                                                samplers=FLOOR_SAMPLERS)
