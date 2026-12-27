layout(std140, binding = 18) uniform WaveformFloor {
    vec2 uViewport;
    vec2 u_target_px;
    vec4 uFloorGive;
    mat4 uMvp;
    mat4 uFloorInverseMvp;
    vec3 uEye;
    int uFlat;
    int uFogLit;
    vec3 uBackdrop;
    vec3 uAmbient;
    vec3 uFloorTint;
    vec4 uFloor;
    vec3 uFloorTone;
    vec3 uRipple;
    vec4 uStreak;
    vec4 uHot;
    vec4 uMaterial;
    vec3 uMaterialShape;
    float uPool;
    float uPoolZ;
    vec4 uColumn;
    vec3 uBound;
    int uSpecMode;
    vec3 uForward;
    vec2 uFloorGiveLook;
    vec3 uKey;
    mat4 uShadowLight;
    vec4 uShadowRead;
    vec3 uMirror;
    vec4 uStones;
    vec4 uPuddles;
    vec4 uRippleDrift;
    int uFloorCache;
    vec4 uFieldOrigin;
    float uFieldSide;
    vec4 uGradeStops[6];
    vec4 uGrade;
    vec2 uBodySpan;
    vec4 uBodyShape;
    vec4 uMist;
    vec4 uMistShape;
    mat4 uFogView;
    vec4 uFogLens;
    vec4 uFogRange;
    vec4 uReflectionLook;
    vec4 uReflectionContact;
} blk_WaveformFloor;

layout(binding = 13) uniform sampler2D uFloorGiveField;
  // field edge x (world), inverse covered length (0: off), maximum depth, x derivative step
float floorGiveDepth(vec2 xz) {
    float u=(xz.x-blk_WaveformFloor.uFloorGive.x)*blk_WaveformFloor.uFloorGive.y;
    if(u<=0.0 || u>=1.0) return 0.0;
    vec4 depth=textureLod(uFloorGiveField,vec2(u,0.5/3.0),0.0);
    vec4 centre=textureLod(uFloorGiveField,vec2(u,1.5/3.0),0.0);
    vec4 inverse=textureLod(uFloorGiveField,vec2(u,2.5/3.0),0.0);
    vec4 d=xz.y-centre;
    float total=dot(depth,exp(-d*d*inverse));
    return blk_WaveformFloor.uFloorGive.z*(1.0-exp(-total/blk_WaveformFloor.uFloorGive.z));
}
// d depth / d (x, z): central differences, one field column along x.
vec2 floorGiveGradient(vec2 xz) {
    vec2 e=vec2(blk_WaveformFloor.uFloorGive.w,0.05);
    vec2 above=xz+vec2(0.0,e.y), below=xz-vec2(0.0,e.y);
    float u=(above.x-blk_WaveformFloor.uFloorGive.x)*blk_WaveformFloor.uFloorGive.y;
    float zDifference=0.0;
    if(!(u<=0.0 || u>=1.0)) {
        vec4 depth=textureLod(uFloorGiveField,vec2(u,0.5/3.0),0.0);
        vec4 centre=textureLod(uFloorGiveField,vec2(u,1.5/3.0),0.0);
        vec4 inverse=textureLod(uFloorGiveField,vec2(u,2.5/3.0),0.0);
        vec4 dAbove=above.y-centre, dBelow=below.y-centre;
        float totalAbove=dot(depth,exp(-dAbove*dAbove*inverse));
        float totalBelow=dot(depth,exp(-dBelow*dBelow*inverse));
        float depthAbove=blk_WaveformFloor.uFloorGive.z*(1.0-exp(-totalAbove/blk_WaveformFloor.uFloorGive.z));
        float depthBelow=blk_WaveformFloor.uFloorGive.z*(1.0-exp(-totalBelow/blk_WaveformFloor.uFloorGive.z));
        zDifference=depthAbove-depthBelow;
    }
    return vec2(floorGiveDepth(xz+vec2(e.x,0.0))-floorGiveDepth(xz-vec2(e.x,0.0)),
                zDifference)/(2.0*e);
}
const int GIVE_TILE=32;

layout(location = 0) in vec2 vFloorNdc;   // the vertex stage's location (portable output): Mesa matches by location



bool floorStill=false;       // no dent reaches this ray: every depth it would read is exactly 0
float floorGiveAt(vec2 xz) { return floorStill?0.0:floorGiveDepth(xz); }
#ifdef SRPSS_GIVE_REACH
layout(std430,binding=19) readonly buffer FloorGiveReach { vec4 giveReach[]; } blk_FloorGiveReach;   // waveform_floor_give.FLOOR_GIVE_REACH_COMPUTE
// Whether the floor lies level from one point of it to another, beyond every dent of the stretch of ribbons beside them.
bool floorGiveStill(vec3 from, vec3 to) {
    float first=(from.x-blk_WaveformFloor.uFloorGive.x)/blk_WaveformFloor.uFloorGive.w, last=(to.x-blk_WaveformFloor.uFloorGive.x)/blk_WaveformFloor.uFloorGive.w;
    int tile=int(floor(first/float(GIVE_TILE)));
    if(!(abs(last-first)<12.0) || tile<0 || tile>=blk_FloorGiveReach.giveReach.length()) return false;
    vec4 reach=blk_FloorGiveReach.giveReach[tile];
    return reach.z>0.5 && (max(from.z,to.z)+0.1<reach.x || min(from.z,to.z)-0.1>reach.y);
}
#endif
bool floorWorldHit(out vec3 world, out float depth) {
    // A miss leaves the eye's foot point (defined, so the quad's derivatives taken before the miss discards read a
    // value, never an unwritten one).
    world=vec3(blk_WaveformFloor.uEye.x,0.0,blk_WaveformFloor.uEye.z);
    depth=1.0;
    vec4 b=blk_WaveformFloor.uFloorInverseMvp*vec4(vFloorNdc,1.0,1.0);
    vec3 farPoint=b.xyz/b.w;
    vec3 origin=blk_WaveformFloor.uEye;
    vec3 direction=normalize(farPoint-origin);
    if(direction.y>=0.0)return false;
    float distance_=-origin.y/direction.y;
    if(distance_<=0.0)return false;
    world=origin+direction*distance_;
    world.y=0.0;
    if(blk_WaveformFloor.uFloorGive.y>0.0) {
        const int STEPS=24;
        float near_=distance_,far_=distance_+blk_WaveformFloor.uFloorGive.z/max(-direction.y,1e-4);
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
    vec4 clip=blk_WaveformFloor.uMvp*vec4(world,1.0);
    // Strictly below the clear depth, so the far ground survives GL_LESS.
    depth=clamp(0.5*(clip.z/clip.w+1.0),0.0,uintBitsToFloat(0x3f7fffffu));
    return true;
}

layout(binding = 0) uniform sampler2D uAlbedo;
layout(binding = 3) uniform sampler2D uRoughness;
layout(binding = 1) uniform sampler2D uSlope;      // height slope per uv unit (rg), from the smooth wet-surface height map







        // tile, micro tile, reflection gain, f0
    // albedo gain, broad relief amplitude, micro relief amplitude
       // reflection offset per unit slope: broad, micro across, micro along
       // optical streak length (world units at Reflection Spread 1), roughness min/max, broad-slope gain to roughness
          // reflected luminance at full strength; wet-film breakup share; suppression power; albedo mip bias
     // albedo contrast, relief shading, reflection relief breakup, source-light depth spread
 // material elongation along world z, relief mip bias, column height falloff (world)

       // the sheets' depth (world z)
       // fade length toward the camera, far sparkle strength, sparkle threshold, chroma about its luminance (1 as reflected)
        // reflected-light ceiling (linear luminance), surface-light reach (world), far surface level
      // reflection term: 0 inline, 1 write it alone (pre-pass), 2 read it from uSpecular, 3 none
layout(binding = 4) uniform sampler2D uSpecular;

 // yielding floor: reflection reach (world), relief shading per unit tilt
           // the key light on the open floor (linear), 0 without one (N4.h)
   // world to the key light's map of the ribbons
    // texels a shadow's edge widens a unit of its caster's height, the widest, the light one stops, Fold Shade
#ifdef SRPSS_FLOOR_SHADOW
layout(binding = 6) uniform sampler2D uShadowMap; // the light left behind the ribbons (light_view_glsl), read only where they cast
#endif
#ifdef SRPSS_CLOTH_MIRROR
layout(binding = 7) uniform sampler2D uClothPicture; // the ribbons in the mirror (waveform_cloth_mirror): their colour by how much they cover
#endif
       // how much of that image the floor shows (0: none), its softness (below 0: the crisp style; with
                            // pools the widest a pool gets), a pool of light's radius
       // the loose stones on it (stones.py): size, how many of each grade
      // water lying in the ground's hollows: how high it stands (0: none), 1 over a hollow's width
                            // (world), how ragged its shores are, how far its ripples tilt it
  // where the two ripple trains have run to, in their own tiles
    // 1: the view-fixed terms (albedo grain, rise) read from the floor cache (8.W; the native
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
layout(binding = 9) uniform sampler2D uKeptRoughness;
layout(binding = 10) uniform sampler2D uKeptSlopeX;
layout(binding = 11) uniform sampler2D uKeptSlopeY;
#define PREPASS_CACHE_READ(map) texelFetch(map,ivec2(gl_FragCoord.xy),0).r
#endif
#else
layout(binding = 9) uniform sampler2D uCacheGrainR;
layout(binding = 10) uniform sampler2D uCacheGrainG;
layout(binding = 11) uniform sampler2D uCacheGrainB;
layout(binding = 12) uniform sampler2D uCacheRise;
#define FLOOR_CACHE_READ(map) texelFetch(map,ivec2(gl_FragCoord.xy),0).r
#endif
#endif
#ifdef SRPSS_NO_EMISSION
vec4 Emission;
#else
layout(location=1) out vec4 Emission;
#endif

#define SRPSS_CONVENTIONS_FRAGMENT
#ifndef SRPSS_CONVENTIONS_MAPPING
#define SRPSS_CONVENTIONS_MAPPING
layout(std140, binding = 17) uniform SrpssConventions {
    vec4 srpssConventions;   // the target's: x 1 flips the fragment row; y 1 negates the clip NDC's Y; z, w reserved
} blk_SrpssConventions;
#ifdef SRPSS_NATIVE_CORE
vec2 ndcToUv(vec2 ndc) { return vec2(ndc.x, blk_SrpssConventions.srpssConventions.y > 0.5 ? -ndc.y : ndc.y) * 0.5 + 0.5; }
vec2 uvToNdc(vec2 uv) {
    vec2 ndc = uv * 2.0 - 1.0;
    return vec2(ndc.x, blk_SrpssConventions.srpssConventions.y > 0.5 ? -ndc.y : ndc.y);
}
#else
// This renderer: y is 0 for every target and never changes, so these are the authored arithmetic, bit for bit.
vec2 ndcToUv(vec2 ndc) { return ndc * 0.5 + 0.5; }
vec2 uvToNdc(vec2 uv) { return uv * 2.0 - 1.0; }
#endif
float viewDepthFromDepthTexture(float depth) { return depth; }
// IEC 61966-2-1, exactly, for an sRGB asset uploaded as plain RGBA8 (decided F4: no backend's sRGB flag is relied on;
// the GPU filters the encoded values before this decode).
vec3 srgbToLinear(vec3 encoded) {
    return mix(pow((encoded + 0.055) / 1.055, vec3(2.4)), encoded / 12.92, lessThanEqual(encoded, vec3(0.04045)));
}
#endif
#if defined(SRPSS_CONVENTIONS_FRAGMENT) && !defined(SRPSS_CONVENTIONS_FRAGMENT_DECLARED)
#define SRPSS_CONVENTIONS_FRAGMENT_DECLARED
vec2 fragPixel(vec2 targetSize) {
    return vec2(gl_FragCoord.x, blk_SrpssConventions.srpssConventions.x > 0.5 ? targetSize.y - gl_FragCoord.y : gl_FragCoord.y);
}
ivec2 fragTexel(ivec2 targetSize) { return ivec2(fragPixel(vec2(targetSize))); }
vec2 fragUv(vec2 targetSize) { return fragPixel(targetSize) / targetSize; }
#endif

#ifndef SRPSS_TARGET_CLIP
#define SRPSS_TARGET_CLIP
vec4 srpssTargetClip(vec4 clip, vec2 viewport, vec2 targetPx) {
#ifndef SRPSS_GL_FORM_TARGET
    if (blk_SrpssConventions.srpssConventions.z > 0.5) {
        vec2 s = viewport / targetPx;
        clip.xy = clip.xy * s + clip.w * (s - 1.0);
        clip.y = -clip.y;
    }
#endif
    if (blk_SrpssConventions.srpssConventions.w > 0.5) clip.z = 0.5 * (clip.z + clip.w);
    return clip;
}
vec2 srpssSceneUv(vec2 glUv) {
#ifdef SRPSS_GL_FORM_TARGET
    return glUv;
#else
    return blk_SrpssConventions.srpssConventions.z > 0.5 ? vec2(glUv.x, 1.0 - glUv.y) : glUv;
#endif
}
#endif
#if defined(SRPSS_CONVENTIONS_FRAGMENT) && !defined(SRPSS_TARGET_CLIP_FRAGMENT)
#define SRPSS_TARGET_CLIP_FRAGMENT
vec2 srpssGlFragPixel(vec2 targetPx) {
    vec2 p = fragPixel(targetPx);
#ifdef SRPSS_GL_FORM_TARGET
    return p;
#else
    return vec2(p.x, blk_SrpssConventions.srpssConventions.z > 0.5 ? targetPx.y - p.y : p.y);
#endif
}
vec2 srpssGlFragUv(vec2 viewport, vec2 targetPx) { return srpssGlFragPixel(targetPx) / viewport; }
vec4 srpssSceneLod(sampler2D scene, vec2 glUv, float lod) { return textureLod(scene, srpssSceneUv(glUv), lod); }
#ifdef SRPSS_SCENE_ITEM_ONLY
// A pixel's middle never lies on the edge; that of a block of two (VRS) does where the last pixel of an odd size is
// one of them, and that pixel is the scene's.
bool srpssOutsideItem(vec2 viewport, vec2 targetPx) {
    vec2 p = srpssGlFragPixel(targetPx);
    return p.x > viewport.x || p.y > viewport.y;
}
#define srpssItemOnly(viewport, targetPx) if (srpssOutsideItem(viewport, targetPx)) discard
#else
#define srpssItemOnly(viewport, targetPx)
#endif
#endif

struct Knot {vec4 p;vec4 q;vec4 tangent;vec4 side;vec4 tint;};
struct Path {vec4 meta;vec4 extra;vec4 colourA;vec4 colourB;Knot knots[256];};
layout(std430,binding=5) readonly buffer Paths {Path paths[];} blk_Paths;
 // packet origin+scroll, ribbon count
   // Travel Direction: -1 maps world x to the history axis mirrored (0/unset: +1)

const float CARRIED_LOW=0.5;
const float CARRIED_CRESTS=0.39;
const float CARRIED_LONG=0.28;
const float CARRIED_SPACING=0.29;
const float CARRIED_DEPTH=0.3;
const float CARRIED_SETTLE=7.0;
const float CARRIED_HEIGHT=0.3;
const float CARRIED_FAR=20.0;

Knot continuationControl(int owner,int i) {
    int count=int(blk_Paths.paths[owner].meta.x),cap=int(blk_Paths.paths[owner].extra.z),start=int(blk_Paths.paths[owner].extra.y);
    return blk_Paths.paths[owner].knots[(start+clamp(i,0,count-1))%cap];
}
// Components: transverse centre y/z, half width, axial twist.
vec4 continuationValues(Knot k) { return vec4(k.p.yz,k.p.w,k.q.y); }
vec4 continuationWeights(float u) {
    float u2=u*u,u3=u2*u,v=1.0-u;
    return vec4(v*v*v,3.0*u3-6.0*u2+4.0,-3.0*u3+3.0*u2+3.0*u+1.0,u3)/6.0;
}
vec4 clothField(int owner,float x) {
    int last=int(blk_Paths.paths[owner].meta.x)-1,lo=0,hi=last;
    while(hi-lo>1) { int mid=(lo+hi)/2;if(continuationControl(owner,mid).p.x<=x)lo=mid;else hi=mid; }
    Knot a=continuationControl(owner,lo-1),b=continuationControl(owner,lo),
         c=continuationControl(owner,hi),d=continuationControl(owner,hi+1);
    vec4 av=continuationValues(a),bv=continuationValues(b),cv=continuationValues(c),dv=continuationValues(d);
    if(lo==0) { a.p.xyz=2.0*b.p.xyz-c.p.xyz;av.xy=a.p.yz; }
    if(hi==last) { d.p.xyz=2.0*c.p.xyz-b.p.xyz;dv.xy=d.p.yz; }
    vec4 xs=vec4(a.p.x,b.p.x,c.p.x,d.p.x);
    float u=clamp((x-b.p.x)/(c.p.x-b.p.x),0.0,1.0);
    for(int i=0;i<5;i++) {
        vec4 w=continuationWeights(u);
        vec4 dw=vec4(-3.0*(1.0-u)*(1.0-u),9.0*u*u-12.0*u,-9.0*u*u+6.0*u+3.0,3.0*u*u)/6.0;
        u=clamp(u-(dot(w,xs)-x)/max(dot(dw,xs),1e-8),0.0,1.0);
    }
    vec4 w=continuationWeights(u);
    return av*w.x+bv*w.y+cv*w.z+dv*w.w;
}
const int ANCHOR_INSET=2;
bool continuationAnchored(int owner) { return int(blk_Paths.paths[owner].meta.x)>=2*ANCHOR_INSET+2; }
// The anchor segment's first chronological knot: its controls never include an admitted or evicted knot.
int continuationAnchorKnot(int owner,bool before) {
    return before?ANCHOR_INSET:int(blk_Paths.paths[owner].meta.x)-2-ANCHOR_INSET;
}
float continuationAnchor(int owner,bool before) {
    int last=int(blk_Paths.paths[owner].meta.x)-1;
    if(!continuationAnchored(owner)) return continuationControl(owner,before?0:last).p.x;
    int i=continuationAnchorKnot(owner,before);
    return mix(continuationControl(owner,i).p.x,continuationControl(owner,i+1).p.x,clamp(blk_Paths.paths[owner].extra.w,0.0,1.0));
}
// Exact cloth value and its first/second axial derivatives at x (same spline and guards as clothField).
void clothJet(int owner,float x,out vec4 value,out vec4 first,out vec4 second) {
    int last=int(blk_Paths.paths[owner].meta.x)-1,lo=0,hi=last;
    while(hi-lo>1) { int mid=(lo+hi)/2;if(continuationControl(owner,mid).p.x<=x)lo=mid;else hi=mid; }
    Knot a=continuationControl(owner,lo-1),b=continuationControl(owner,lo),
         c=continuationControl(owner,hi),d=continuationControl(owner,hi+1);
    vec4 av=continuationValues(a),bv=continuationValues(b),cv=continuationValues(c),dv=continuationValues(d);
    if(lo==0) { a.p.xyz=2.0*b.p.xyz-c.p.xyz;av.xy=a.p.yz; }
    if(hi==last) { d.p.xyz=2.0*c.p.xyz-b.p.xyz;dv.xy=d.p.yz; }
    vec4 xs=vec4(a.p.x,b.p.x,c.p.x,d.p.x);
    float u=clamp((x-b.p.x)/(c.p.x-b.p.x),0.0,1.0);
    for(int i=0;i<5;i++) {
        vec4 w=continuationWeights(u);
        vec4 dw=vec4(-3.0*(1.0-u)*(1.0-u),9.0*u*u-12.0*u,-9.0*u*u+6.0*u+3.0,3.0*u*u)/6.0;
        u=clamp(u-(dot(w,xs)-x)/max(dot(dw,xs),1e-8),0.0,1.0);
    }
    vec4 w=continuationWeights(u);
    vec4 dw=vec4(-3.0*(1.0-u)*(1.0-u),9.0*u*u-12.0*u,-9.0*u*u+6.0*u+3.0,3.0*u*u)/6.0;
    vec4 ddw=vec4(6.0*(1.0-u),18.0*u-12.0,-18.0*u+6.0,6.0*u)/6.0;
    float dx=dot(dw,xs),ddx=dot(ddw,xs);
    vec4 du=av*dw.x+bv*dw.y+cv*dw.z+dv*dw.w,ddu=av*ddw.x+bv*ddw.y+cv*ddw.z+dv*ddw.w;
    value=av*w.x+bv*w.y+cv*w.z+dv*w.w;
    first=du/dx;second=(ddu*dx-du*ddx)/(dx*dx*dx);
}
// How far the centre has moved `delta` past the join: the wave of the ribbon's number with the join's slope and bend,
// about its own middle, its crests uneven and its swing in depth settling (core.ribbon_continuation._carried_on).
float continuationSettled(float phase,float share,float within) {
    float s=min(abs(phase)/within,100.0);s*=s;
    return share+(1.0-share)/(1.0+s*s);
}
vec2 continuationCentre(int owner,float delta,vec2 first,vec2 second) {
    float wave=blk_Paths.paths[owner].colourB.a,phase=wave*delta;
    float turn=phase+0.5*CARRIED_LONG*(sin(CARRIED_SPACING*phase)/CARRIED_SPACING-phase);
    float low=0.5-0.5*cos(CARRIED_CRESTS*phase);
    vec2 share=vec2((1.0-CARRIED_LOW*low*low)*continuationSettled(phase,CARRIED_HEIGHT,CARRIED_FAR),
                    continuationSettled(phase,CARRIED_DEPTH,CARRIED_SETTLE));
    vec2 slope=first/wave,bend=second/(wave*wave);
    return bend+share*(slope*sin(turn)-bend*cos(turn));
}
vec4 continuationField(int owner,float x) {
    int last=int(blk_Paths.paths[owner].meta.x)-1;
    if(continuationAnchored(owner)) {
        float tail=continuationAnchor(owner,true),head=continuationAnchor(owner,false);
        bool before=x<=0.5*(tail+head);
        float origin=before?tail:head,delta=x-origin,sign_=before?-1.0:1.0;
        vec4 f,first,second;
        clothJet(owner,origin,f,first,second);
        int i=continuationAnchorKnot(owner,before);
        float reach=max(abs(continuationControl(owner,i+1).p.x-continuationControl(owner,i).p.x),1e-5);
        vec4 result=f;
        result.xy+=continuationCentre(owner,delta,first.xy,second.xy);
        float s=abs(delta),scaled=min(s/reach,80.0),decay=exp(-scaled);
        vec2 g1=first.zw*sign_,g2=second.zw;
        g2.x=g2.x/f.z-pow(g1.x/f.z,2.0);g1.x/=f.z;
        vec2 correction=(g1*reach*scaled+(0.5*g2*reach*reach+g1*reach)*scaled*scaled)*decay;
        result.z=f.z*exp(correction.x);result.w=f.w+correction.y;
        return result;
    }
    bool before=x<=0.5*(continuationControl(owner,0).p.x+continuationControl(owner,last).p.x);
    Knot b=continuationControl(owner,before?0:last-1),c=continuationControl(owner,before?1:last);
    Knot a=continuationControl(owner,before?0:last-2),d=continuationControl(owner,before?2:last);
    vec4 av=continuationValues(a),bv=continuationValues(b),cv=continuationValues(c),dv=continuationValues(d);
    // Geometric guard positions extrapolate; scalar width/twist guards repeat, exactly as station().
    if(before) { a.p.xyz=2.0*b.p.xyz-c.p.xyz;av.xy=a.p.yz; }
    else { d.p.xyz=2.0*c.p.xyz-b.p.xyz;dv.xy=d.p.yz; }
    vec4 f=before?(av+4.0*bv+cv)/6.0:(bv+4.0*cv+dv)/6.0;
    vec4 du=before?(cv-av)*0.5:(dv-bv)*0.5;
    vec4 ddu=before?av-2.0*bv+cv:bv-2.0*cv+dv;
    float dx=before?(c.p.x-a.p.x)*0.5:(d.p.x-b.p.x)*0.5;
    float ddx=before?a.p.x-2.0*b.p.x+c.p.x:b.p.x-2.0*c.p.x+d.p.x;
    vec4 first=du/dx,second=(ddu*dx-du*ddx)/(dx*dx*dx);
    float origin=before?b.p.x:c.p.x,delta=x-origin,sign_=before?-1.0:1.0;
    vec4 result=f;
    result.xy+=continuationCentre(owner,delta,first.xy,second.xy);
    // Positive widths: continue log(width). Twist and width settle smoothly over one control spacing.
    float reach=max(abs(c.p.x-b.p.x),1e-5),s=abs(delta),scaled=min(s/reach,80.0),decay=exp(-scaled);
    vec2 g1=first.zw*sign_,g2=second.zw;
    g2.x=g2.x/f.z-pow(g1.x/f.z,2.0);g1.x/=f.z;
    vec2 correction=(g1*reach*scaled+(0.5*g2*reach*reach+g1*reach)*scaled*scaled)*decay;
    result.z=f.z*exp(correction.x);result.w=f.w+correction.y;
    return result;
}

// World colour grade (a preset look): up to GRADE_STOPS colour nodes at ascending positions across a world-x range,
// and the share they take of the ribbon's own colour. Share 0 leaves every ribbon its own colours. Between two nodes
// the colour eases (smoothstep), so a node is a soft waypoint, never a visible seam.
const int GRADE_STOPS=6;
  // rgb, position along the range (0..1, strictly ascending)
                    // world x of position 0, world x of position 1, share, node count
vec3 graded(vec3 colour, float worldX) {
    if(blk_WaveformFloor.uGrade.z<=0.0) return colour;
    float t=clamp((worldX-blk_WaveformFloor.uGrade.x)/max(blk_WaveformFloor.uGrade.y-blk_WaveformFloor.uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(blk_WaveformFloor.uGrade.w),1,GRADE_STOPS);
    vec3 grade=blk_WaveformFloor.uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,blk_WaveformFloor.uGradeStops[i].rgb,smoothstep(blk_WaveformFloor.uGradeStops[i-1].w,blk_WaveformFloor.uGradeStops[i].w,t));
    return mix(colour,grade,clamp(blk_WaveformFloor.uGrade.z,0.0,1.0));
}

void packetField(float x,int owner,out vec4 shape,out vec4 light) {
    float local=(blk_WaveformFloor.uFieldSide<0.0?-x:x)-blk_WaveformFloor.uFieldOrigin.x;
        shape=vec4(0);light=vec4(0);
        if(owner<int(blk_WaveformFloor.uFieldOrigin.w) && blk_Paths.paths[owner].colourA.a>0.0) {
            int last=int(blk_Paths.paths[owner].meta.x)-1;
            if(last>0) {
                float tail=continuationAnchor(owner,true),head=continuationAnchor(owner,false);
                shape=local<tail || local>head?continuationField(owner,local):clothField(owner,local);
                shape.xy+=blk_WaveformFloor.uFieldOrigin.yz;
                shape.w+=blk_Paths.paths[owner].extra.x;
                int lo=0,hi=last;
                while(hi-lo>1) {int mid=(lo+hi)/2;if(continuationControl(owner,mid).p.x<=local)lo=mid;else hi=mid;}
                Knot a=continuationControl(owner,lo),b=continuationControl(owner,hi);
                float t=clamp((local-a.p.x)/max(b.p.x-a.p.x,1e-6),0.0,1.0);
                vec3 header=0.5*(blk_Paths.paths[owner].colourA.rgb+blk_Paths.paths[owner].colourB.rgb);
                vec3 ca=mix(header,a.tint.rgb,clamp(a.tint.a,0.0,1.0));
                vec3 cb=mix(header,b.tint.rgb,clamp(b.tint.a,0.0,1.0));
                vec3 colour=mix(ca,cb,t);
                light=vec4(graded(colour,x)*mix(a.side.w,b.side.w,t),1.0);
            }
        }
}

layout(binding = 14) uniform sampler2D uBodyField;
 // texture edge x, inverse covered world length
 // floor+gap, floor softness, cross camber, clearance
float fieldFloor(float y) {
    float x=(y-blk_WaveformFloor.uBodyShape.x)/blk_WaveformFloor.uBodyShape.y;
    return blk_WaveformFloor.uBodyShape.x+blk_WaveformFloor.uBodyShape.y*(max(x,0.0)+log(1.0+exp(-abs(x))));
}
vec2 fieldSection(vec4 shape,float across) {
    vec2 side=vec2(cos(shape.w),sin(shape.w));
    vec2 bow=vec2(-side.y,side.x);
    vec2 point=shape.xy+shape.z*(across*side+(1.0-across*across)*blk_WaveformFloor.uBodyShape.z*bow);
    point.x=fieldFloor(point.x);
    return point;
}
void sourceField(float x,int owner,out vec4 shape,out vec4 light);
vec3 groundLight(vec3 world) {
    vec3 light=vec3(0);
    for(int owner=0;owner<4;owner++) {
        vec4 shape,source;sourceField(world.x,owner,shape,source);
        float height=max(fieldFloor(shape.x)-shape.z*abs(cos(shape.w)),0.0);
        light+=source.rgb*source.a*exp(-height)*exp(-abs(world.z-shape.y)/1.5);
    }
    return light;
}
void sourceField(float x,int owner,out vec4 shape,out vec4 light) {
    float u=(x-blk_WaveformFloor.uBodySpan.x)*blk_WaveformFloor.uBodySpan.y;
    if(u>=0.0 && u<=1.0) {
        shape=textureLod(uBodyField,vec2(u,(float(owner*2)+0.5)/8.0),0.0);   // one level: no derivative
        light=textureLod(uBodyField,vec2(u,(float(owner*2)+1.5)/8.0),0.0);return;
    }
    packetField(x,owner,shape,light);
}
vec4 bodyField(vec3 world) {
    float distance_=1e4;vec3 illumination=vec3(0);
    for(int owner=0;owner<4;owner++) {
        vec4 shape,light;sourceField(world.x,owner,shape,light);
        if(light.a<=0.0)continue;
        // The floor map is 1-Lipschitz: this disk encloses every cambered cross-section point.
        float lowerBound=max(length(world.yz-vec2(fieldFloor(shape.x),shape.y))
            -shape.z*(1.0+abs(blk_WaveformFloor.uBodyShape.z)),0.0);
        // At 20 units even four maximum-64 HDR sources contribute <0.00016 radiance before fog weighting.
        if(lowerBound>20.0)continue;
        float d=1e4;vec2 a=fieldSection(shape,-1.0);
        for(int i=1;i<=8;i++) {
            vec2 b=fieldSection(shape,-1.0+float(i)*0.25),v=b-a;
            vec2 nearest=a+v*clamp(dot(world.yz-a,v)/max(dot(v,v),1e-8),0.0,1.0);
            d=min(d,length(world.yz-nearest));a=b;
        }
        distance_=min(distance_,d);
        illumination+=light.rgb*exp(-d/1.4);
    }
    return vec4(illumination,distance_);
}

        // clear-air centre x, centre z, radius x, radius z (world units)
   // falloff (radii beyond the edge per e-fold), floor thickening, thickening height, low glow
layout(binding = 8) uniform sampler3D uFogVolume; // integrated in-scatter (rgb) and transmittance (a), exponential view-depth slices
     // world -> the volume camera's view
     // Perspective tangents, unused, asinh scale (0: positive logarithmic depth)
    // near, far, slices, 1 + optional focus depth (0: disabled)

float fogDepthFraction(float depth) {
    if(blk_WaveformFloor.uFogLens.w>0.0) {
        float focus=max(blk_WaveformFloor.uFogRange.w-1.0,0.0);
        return (asinh((depth-focus)/blk_WaveformFloor.uFogLens.w)-asinh((blk_WaveformFloor.uFogRange.x-focus)/blk_WaveformFloor.uFogLens.w)) /
            (asinh((blk_WaveformFloor.uFogRange.y-focus)/blk_WaveformFloor.uFogLens.w)-asinh((blk_WaveformFloor.uFogRange.x-focus)/blk_WaveformFloor.uFogLens.w));
    }
    return log(max(depth,blk_WaveformFloor.uFogRange.x)/blk_WaveformFloor.uFogRange.x)/log(blk_WaveformFloor.uFogRange.y/blk_WaveformFloor.uFogRange.x);
}
float fogSliceDepth(float f) {
    if(blk_WaveformFloor.uFogLens.w>0.0) {
        float focus=max(blk_WaveformFloor.uFogRange.w-1.0,0.0);
        return focus+blk_WaveformFloor.uFogLens.w*sinh(mix(asinh((blk_WaveformFloor.uFogRange.x-focus)/blk_WaveformFloor.uFogLens.w),
            asinh((blk_WaveformFloor.uFogRange.y-focus)/blk_WaveformFloor.uFogLens.w),f/blk_WaveformFloor.uFogRange.z));
    }
    return blk_WaveformFloor.uFogRange.x*pow(blk_WaveformFloor.uFogRange.y/blk_WaveformFloor.uFogRange.x,f/blk_WaveformFloor.uFogRange.z);
}

#ifndef SRPSS_CONVENTIONS_MAPPING
#define SRPSS_CONVENTIONS_MAPPING
layout(std140, binding = 17) uniform SrpssConventions {
    vec4 srpssConventions;   // the target's: x 1 flips the fragment row; y 1 negates the clip NDC's Y; z, w reserved
} blk_SrpssConventions;
#ifdef SRPSS_NATIVE_CORE
vec2 ndcToUv(vec2 ndc) { return vec2(ndc.x, blk_SrpssConventions.srpssConventions.y > 0.5 ? -ndc.y : ndc.y) * 0.5 + 0.5; }
vec2 uvToNdc(vec2 uv) {
    vec2 ndc = uv * 2.0 - 1.0;
    return vec2(ndc.x, blk_SrpssConventions.srpssConventions.y > 0.5 ? -ndc.y : ndc.y);
}
#else
// This renderer: y is 0 for every target and never changes, so these are the authored arithmetic, bit for bit.
vec2 ndcToUv(vec2 ndc) { return ndc * 0.5 + 0.5; }
vec2 uvToNdc(vec2 uv) { return uv * 2.0 - 1.0; }
#endif
float viewDepthFromDepthTexture(float depth) { return depth; }
// IEC 61966-2-1, exactly, for an sRGB asset uploaded as plain RGBA8 (decided F4: no backend's sRGB flag is relied on;
// the GPU filters the encoded values before this decode).
vec3 srgbToLinear(vec3 encoded) {
    return mix(pow((encoded + 0.055) / 1.055, vec3(2.4)), encoded / 12.92, lessThanEqual(encoded, vec3(0.04045)));
}
#endif
#if defined(SRPSS_CONVENTIONS_FRAGMENT) && !defined(SRPSS_CONVENTIONS_FRAGMENT_DECLARED)
#define SRPSS_CONVENTIONS_FRAGMENT_DECLARED
vec2 fragPixel(vec2 targetSize) {
    return vec2(gl_FragCoord.x, blk_SrpssConventions.srpssConventions.x > 0.5 ? targetSize.y - gl_FragCoord.y : gl_FragCoord.y);
}
ivec2 fragTexel(ivec2 targetSize) { return ivec2(fragPixel(vec2(targetSize))); }
vec2 fragUv(vec2 targetSize) { return fragPixel(targetSize) / targetSize; }
#endif

// Volume coordinates of a world point: xy over the view, z the continuous slice (0 at near, slices at far).
vec3 fogCoordinate(vec3 world) {
    vec3 v=(blk_WaveformFloor.uFogView*vec4(world,1.0)).xyz;
    float depth=blk_WaveformFloor.uFogLens.w>0.0?-v.z:max(-v.z,1e-4);
    vec2 ndc=v.xy/(blk_WaveformFloor.uFogLens.xy*depth);
    float slice=fogDepthFraction(depth);
    return vec3(ndcToUv(ndc),slice*blk_WaveformFloor.uFogRange.z);
}
vec4 fogVolumeAt(vec3 world) {
    vec3 c=fogCoordinate(world);
    // Texel k holds the integral to the far boundary of slice k; before the first boundary blend from clear air.
    // Level 0 named (the volume has one): no implicit derivative, so a pass may read it after a discard (R-210).
    vec4 s=textureLod(uFogVolume,clamp(vec3(c.xy,(c.z-0.5)/blk_WaveformFloor.uFogRange.z),vec3(0.0),vec3(1.0)),0.0);
    return mix(vec4(0.0,0.0,0.0,1.0),s,clamp(c.z,0.0,1.0));
}
float mistTransmittance(vec3 world) {
    if(blk_WaveformFloor.uFogRange.w>0.5) return fogVolumeAt(world).a;
    if(blk_WaveformFloor.uMistShape.x<=0.0) return 1.0;
    vec2 radii=max(blk_WaveformFloor.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_WaveformFloor.uMist.xy)/radii)-1.0)/blk_WaveformFloor.uMistShape.x;
    float low=blk_WaveformFloor.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_WaveformFloor.uMistShape.z):0.0;
    return exp(-beyond*beyond*(1.0+blk_WaveformFloor.uMistShape.y*low));
}
// The mist's own colour: the backdrop, lit where the haze is low and near the edge of the clear air, fading into
// darkness deeper in. (Glow by height alone lit the whole far floor.)
vec3 mistColour(vec3 backdrop, vec3 world) {
    vec2 radii=max(blk_WaveformFloor.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_WaveformFloor.uMist.xy)/radii)-1.0)/max(blk_WaveformFloor.uMistShape.x,1e-3);
    float low=blk_WaveformFloor.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_WaveformFloor.uMistShape.z):0.0;
    // Deeper mist also darkens (the far floor: dark toward the horizon, lit low).
    return backdrop*(0.35+0.65*exp(-0.25*beyond))*(1.0+blk_WaveformFloor.uMistShape.w*low*exp(-0.6*beyond*beyond));
}
// An opaque surface seen through the mist: the volume's in-scatter in front of it, or the analytic mix.
vec3 mistOver(vec3 surface, vec3 backdrop, vec3 world) {
    if(blk_WaveformFloor.uFogRange.w>0.5) { vec4 fog=fogVolumeAt(world); return surface*fog.a+fog.rgb; }
    return mix(mistColour(backdrop,world),surface,mistTransmittance(world));
}

// Anisotropic filtering in the shader (rendering/gl_programs/anisotropic.py): taps on a lattice along the footprint's
// major axis, each weighted by its overlap with the footprint and filtered at the minor axis's level.
vec4 srpssAnisotropic(sampler2D tex, vec2 uv, vec2 dPdx, vec2 dPdy, float maxAnisotropy)
{
    vec2 size = vec2(textureSize(tex, 0));
    vec2 px = dPdx * size;
    vec2 py = dPdy * size;
    float lx = dot(px, px);
    float ly = dot(py, py);
    bool xMajor = lx >= ly;
    vec2 major = xMajor ? dPdx : dPdy;
    vec2 minor = xMajor ? dPdy : dPdx;
    float pMax = sqrt(max(lx, ly));
    float pMin = sqrt(min(lx, ly));
    float r = clamp(pMax / max(pMin, 1e-8), 1.0, min(maxAnisotropy, 15.0));
    int reach = int(ceil((r - 1.0) * 0.5));
    vec2 stepUv = major / r;
    vec4 sum = vec4(0.0);
    for (int j = -7; j <= 7; ++j) {
        if (j < -reach || j > reach)
            continue;
        float t = float(j);
        float w = max(0.0, min(t + 0.5, 0.5 * r) - max(t - 0.5, -0.5 * r));
        sum += w * textureGrad(tex, uv + stepUv * t, stepUv, minor);
    }
    return sum / r;
}

layout(binding = 2) uniform sampler2D uReflection;
   // streak half-length (uv), min/max optical mip, Gaussian sigma (receiver pixels)
 // plane height (world), spread (uv per world unit of height; 0 off), along/across, probe mip

// A light's view (light_fit.py): a world point's place in the map, (across, down, depth), each 0 to 1.
vec3 lightPlace(mat4 light, vec3 world) { return (light*vec4(world,1.0)).xyz; }
// Where a caster at that place is drawn (Vulkan's clip space: down is down, depth 0 to 1).
vec4 lightClip(vec3 place) { return vec4(place.xy*2.0-1.0,place.z,1.0); }
// How much of the map is under a place: 1 inside, 0 past its edge, over its last texels, so a shadow that reaches the
// edge fades there and nothing is read past it.
float lightCover(vec2 uv, vec2 texels) {
    vec2 inner=min(uv,1.0-uv)*texels;
    return clamp(min(inner.x,inner.y)-1.0,0.0,1.0);
}
// The i-th of n points spread evenly over the unit disc, turned by `turn` radians.
vec2 lightDisc(int i, int n, float turn) {
    float angle=float(i)*2.39996323+turn;
    return sqrt((float(i)+0.5)/float(n))*vec2(cos(angle),sin(angle));
}

// What a see-through caster writes: `opacity` of the light it stops, standing `height` above what receives it.
vec4 lightThrough(float opacity, float height) { return vec4(opacity*height,opacity,0.0,opacity); }
// What a caster writes that makes ONE shadow with the others (lightSheetsLeft): `sheets` of them, less than 1 where it lets
// some light by, more where it is thicker, standing `height` above what receives it. `more`: its fine pattern, how much
// more light than its own shade leaves gets through here (less where negative; none on the whole), read by lightThreads
// sharper than the shadow's own edge.
const float SHADOW_HATCH_BLUR=0.3;
vec4 lightSheet(float sheets, float height, float more) { return vec4(sheets*height,sheets,more,min(sheets,1.0)); }
// One level of the map as a smooth curve through its texels (a cubic B-spline in four reads between them).
vec4 lightCurve(sampler2D map, vec2 uv, int level) {
    vec2 size=vec2(textureSize(map,level)), at=uv*size-0.5, cell=floor(at), f=at-cell, g=1.0-f;
    vec2 w0=g*g*g/6.0, w1=(4.0+f*f*(3.0*f-6.0))/6.0, w3=f*f*f/6.0, near=w0+w1, far=1.0-near;
    vec2 a=(cell-0.5+w1/near)/size, b=(cell+1.5+w3/far)/size;
    float l=float(level);
    return near.y*(near.x*textureLod(map,a,l)+far.x*textureLod(map,vec2(b.x,a.y),l))
          +far.y*(near.x*textureLod(map,vec2(a.x,b.y),l)+far.x*textureLod(map,b,l));
}
// The map as soft as `level` makes it, between two of its levels: about 0.65 of a texel of that level.
vec4 lightSmooth(sampler2D map, vec2 uv, float level) {
    float lower=floor(level);
    return mix(lightCurve(map,uv,int(lower)),lightCurve(map,uv,int(lower)+1),level-lower);
}
// The light left at a place (1 all of it) behind such casters, and its blur in texels. One sheet stops `stops` of the
// light; each more behind it adds `layers` of what it would stop alone. At 1 they darken as panes of glass do and every
// one's outline shows inside the shadow; at 0 they shade as one. `spread`: how many texels wide a caster's edge gets for
// each unit of its height, near the receiver; `softest`: the widest it may get, reached gently, or the shadow of
// something high above lost its shape. Over that widest disc first: the casters' height, how many lie over each other
// (so a fold inside the shadow is a soft tone, with no edge of its own) and how nearly they close (a small gap shut in by
// them all round is no hole in the shadow: CLOSED, from where it begins to fill to where it is full). Then the outline,
// read as wide as that height makes it. Never narrower than LEAST texels: an edge lying on the receiver showed the map's
// own steps. Both are read through the mip chain as smooth curves (lightSmooth): its coarse texels read straight from one
// to the next, and rounded by a ring of taps, stood in the shadow as squares a hand wide, blotches along every soft edge.
// The levels a blur of `width` texels is read at: the wide look round, and the outline.
const float WIDE_LEVEL=-1.08, OUTLINE_LEVEL=-0.86;
// Near the receiver each sheet counts for more, so a shadow is darkest where they gather and nearly touch: this many
// times `layers`, down to once where the edge has grown to that share of its widest.
const float NEAR_LAYERS=3.0, NEAR_SHARE=0.6;
const vec2 CLOSED=vec2(0.5,1.0);
const float LEAST=4.5;
// How much of its shade a caster has lost where its edge is as wide as it gets: deep at a contact, light far off.
const float HIGH_LIGHTER=0.25;
float lightSheetsLeft(sampler2D map, vec2 uv, float spread, float softest, float stops, float layers, out float blur) {
    vec2 texels=vec2(textureSize(map,0));
    blur=0.0;
    float cover=lightCover(uv,texels);
    if(cover<=0.0) return 1.0;
    float wide=max(log2(max(softest,1.0))+WIDE_LEVEL,0.0);
    vec3 stood=lightSmooth(map,uv,wide).rga;
    if(stood.g<=1e-5) return 1.0;
    blur=softest*(1.0-exp(-spread*stood.r/(stood.g*softest)));
    stops*=1.0-HIGH_LIGHTER*blur/softest;
    layers=mix(min(NEAR_LAYERS*layers,1.0),layers,smoothstep(0.0,NEAR_SHARE,blur/softest));
    float left=lightSmooth(map,uv,max(log2(max(blur,LEAST))+OUTLINE_LEVEL,0.0)).a, around=1.0-stood.b;
    left=left*left*(3.0-2.0*left);    // an edge that ends: the curve's own long tails were a smudge beside the shadow
    float shaded=1.0-left*(1.0-smoothstep(CLOSED.x,CLOSED.y,around));
    float more=max(stood.g/max(around,1e-4)-1.0,0.0);
    return 1.0-cover*shaded*(1.0-pow(1.0-stops,1.0+layers*more));
}
// What the casters' patterns make of the light left there, `blur` the one lightSheetsLeft found.
float lightThreads(sampler2D map, vec2 uv, float blur, int taps, float turn) {
    vec2 texels=vec2(textureSize(map,0));
    if(lightCover(uv,texels)<=0.0) return 1.0;
    float wide=SHADOW_HATCH_BLUR*blur, level=max(log2(max(wide,1.0))-1.0,0.0), threads=0.0;
    vec2 radius=max(0.5*wide,1.0)/texels;
    vec2 all=vec2(0.0);
    for(int i=0;i<taps;i++) {
        vec4 there=textureLod(map,uv+lightDisc(i,taps,turn)*radius,level);
        threads+=there.b; all+=there.ga;
    }
    // Where casters lie over each other their patterns cross in a grid, so only what one alone shades keeps its own. One
    // alone stops just what the light lacks; two stop together more than it lacks, by g/(4-g) of it where they are alike.
    all/=float(taps);
    float over=all.x/max(1.0-all.y,1e-4)-1.0, two=all.x/max(4.0-all.x,1e-3);
    return exp(threads/float(taps)*(1.0-smoothstep(0.15,0.75,over/max(two,1e-4))));
}

const float DAMP_REACH=0.16, DAMP_COLOUR=0.28, FILM_DEPTH=0.014, CLEAR_DEPTH=0.3;

struct WetGround {
    float damp;     // 0 dry .. 1 as dark as wet ground gets
    float water;    // 0 the ground's own grain .. 1 flat water over it
    float shore;    // 1 on the line where the water meets the ground, where it curls up and catches light
    float ground;   // what is left of the ground's colour there: it darkens under water and never vanishes
};
// `depth`: the water's height less the ground's. `blur`: how far the depth runs over one pixel, so a far shore is a tone
// and no row of teeth.
WetGround wetGround(float depth, float blur) {
    WetGround wet;
    float soft=0.5*blur;
    float near=clamp(1.0+(depth-soft)/(DAMP_REACH+blur),0.0,1.0);
    wet.damp=near*near;
    wet.water=smoothstep(-soft,FILM_DEPTH+soft,depth);
    float line=(depth-0.5*FILM_DEPTH)/(FILM_DEPTH+soft);
    wet.shore=exp(-2.0*line*line)*FILM_DEPTH/(FILM_DEPTH+soft);
    wet.ground=mix(1.0,DAMP_COLOUR,wet.damp)*exp(-0.7*max(depth,0.0)/CLEAR_DEPTH);
    return wet;
}
float wetHash(ivec2 cell) {
    uvec2 q=uvec2(cell)*uvec2(1597334673u,3812015801u);
    uint n=(q.x^q.y)*1597334673u;
    n^=n>>15; n*=2246822519u; n^=n>>13;
    return float(n>>8)/16777215.0;
}
float wetNoise(vec2 p) {
    ivec2 cell=ivec2(floor(p));
    vec2 f=fract(p);
    f=f*f*f*(f*(f*6.0-15.0)+10.0);
    return mix(mix(wetHash(cell),wetHash(cell+ivec2(1,0)),f.x),
               mix(wetHash(cell+ivec2(0,1)),wetHash(cell+ivec2(1,1)),f.x),f.y);
}
// Ground with broad hollows, about 0 to 1 high (half of it above 0.5), `at` in hollows' widths. `ragged`: how far finer
// ground breaks the shores up. `footprint`: one pixel's width in the same units; ground finer than it is left level.
float pooledHeight(vec2 at, float ragged, float footprint) {
    const mat2 TURN=mat2(0.8,0.6,-0.6,0.8);
    float height=0.0, share=0.5, whole=0.0, width=1.0;
    for(int i=0;i<3;i++) {
        height+=share*(wetNoise(at)-0.5); whole+=share*share;
        at=TURN*at*2.03+vec2(17.3,9.1); share*=0.5; width*=0.49;
    }
    height=0.5+height/sqrt(whole)*0.62;
    share=0.09*ragged;
    for(int i=0;i<3;i++) {
        height+=share*(wetNoise(at)-0.5)*(1.0-smoothstep(0.4,1.6,footprint/width));
        at=TURN*at*2.61+vec2(5.7,31.9); share*=0.6; width*=0.38;
    }
    return height;
}

// The puddles' ripples: a train's width, the levels its finest waves are smoothed by, and how far off what it bends is taken to be (world); the dry ground beside them:
// how much of the reflection it keeps, its stones' width, how strongly they shade and glint, the shore's own light; and how
// much of the glow over it and of the night sky water gives back at a glance.
const float RIPPLE_TILE=9.0, RIPPLE_SMOOTH=2.75, RIPPLE_REACH=6.0, STONE_TILE=1.3, STONE_SHADE=1.1, STONE_EDGE=0.2, STONE_TILT=0.3, STONE_REACH=8.0, STONE_BLUR=3.0,
            STONE_SOFT=14.0, STONE_GRIT=0.3, STONE_GLINT=1.6, NIGHT_GLINT=0.05,
            WATER_LEAN=0.14, WATER_SHINE=2.8,   // how far its small waves lean, about one spread (radians): lights lie soft on it; the light they gather
            WATER_DRAWN=0.3,   // and how far at most they draw one out (world): far water keeps its waves one by one, silver and dark; without this it was an even sheet
            WATER_ACROSS=0.22, WATER_ALONG=0.65,   // how much of the larger waves' bend moves a light aside, and along itself
            SHORE_LIGHT=0.6, WATER_GLOW=0.05, WATER_SKY=1.5;
const float HEIGHT_SLOPE_RMS=5.0;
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
        float spread=blk_WaveformFloor.uMaterialShape.z/(blk_WaveformFloor.uMaterialShape.z+height);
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

#ifdef SRPSS_CLOTH_MIRROR
const float RIBBON_AXIS_Z=0.0;   // where the ribbons hang, along the floor

vec4 mirrorColour(vec3 stored, float cover) {
    return vec4(stored/max(1.0-dot(stored,vec3(0.2126,0.7152,0.0722)),0.02)*cover,cover);
}
// A true picture of the ribbons, softened by a Gaussian drawn out along the view, as a wet floor draws a light out.
// `sigma`: how far along the view it spreads, in widths of the view (0: the picture itself).
const int MIRROR_TAPS=24;
const float MIRROR_LONGEST=0.09, MIRROR_SIDE=0.4, MIRROR_REACH=2.2;   // heights of the view; of sigma; in sigmas
vec4 mirrorSoft(vec2 uv, float sigma) {
    vec2 texels=vec2(textureSize(uClothPicture,0));
    float along=min(sigma*texels.x,MIRROR_LONGEST*texels.y);
    vec2 radius=MIRROR_REACH*along*vec2(MIRROR_SIDE,1.0);
    float level=max(log2(max(sqrt(3.14159*radius.x*radius.y/float(MIRROR_TAPS)),1.0)),0.0), sum=0.0;
    vec4 image=vec4(0.0);
    if(along<=0.0) image=textureLod(uClothPicture,uv,0.0);
    else {
        for(int i=0;i<MIRROR_TAPS;i++) {
            vec2 at=lightDisc(i,MIRROR_TAPS,0.0);
            float weight=exp(-0.5*MIRROR_REACH*MIRROR_REACH*dot(at,at));
            image+=textureLod(uClothPicture,uv+at*radius/texels,level)*weight;
            sum+=weight;
        }
        image/=sum;
    }
    return mirrorColour(image.rgb/max(image.a,1e-5),image.a);
}
// The picture on open water: its small waves, too fine to see, lean every way at once and draw each light out along the view,
// from `from` to `to` (about `uv`, two spreads of their lean either way). The bright parts lead, so a light keeps its core.
// `pixel`: how far apart in the picture two neighbouring pixels look (its two sides). A ripple's flank throws them far apart:
// the light that lies between them is the pixel's too, or it broke up into single pixels. The same taps gather it, spread
// over the pixel as well: read out of a blurred picture instead it lost its brightness, since a rim many times brighter
// than white is stored as little more than white.
const int WATER_TAPS=16;
vec4 mirrorDrawn(vec2 uv, vec2 from, vec2 to, vec4 pixel) {
    vec2 texels=vec2(textureSize(uClothPicture,0));
    float apart=max(length(pixel.xy*texels),length(pixel.zw*texels));
    float level=max(log2(max(max(1.5*length((to-from)*texels)/float(WATER_TAPS),0.5*apart),1.0)),0.0), sum=0.0, cover=0.0, bright=0.0, hot=1e-9;
    vec3 colour=vec3(0.0);
    for(int i=0;i<WATER_TAPS;i++) {
        float t=(float(i)+0.5)*2.0/float(WATER_TAPS)-1.0, weight=exp(-2.0*t*t);
        vec2 off=1.5*(fract(vec2(0.7549,0.5698)*(float(i)+0.5))-0.5);
        vec4 tap=textureLod(uClothPicture,uv+(t<0.0?-t*from:t*to)+pixel.xy*off.x+pixel.zw*off.y,level);
        float lum=dot(tap.rgb,vec3(0.2126,0.7152,0.0722));
        sum+=weight; cover+=weight*tap.a; bright+=weight*lum*lum; hot+=weight*lum;
        colour+=weight*lum*tap.rgb;
    }
    colour/=hot;                                             // the hue and level of the light along it, the bright first
    float level2=dot(colour,vec3(0.2126,0.7152,0.0722));
    colour*=sqrt(bright/sum)/max(level2,1e-6);
    return vec4(colour/max(1.0-dot(colour,vec3(0.2126,0.7152,0.0722)),0.02),cover/sum);
}
// Pools of light, as a city's on a wet street: the picture in cells, each cell's light one round soft pool where that light
// lies in it, larger and brighter with it. Cells are averages, so a pool slides and swells as the ribbons pass; it never
// jumps. Under each its light smears toward the eye, broken by the road (`grain`: 1 where it is even). `radius`: a full
// pool's, in heights of the view; `widest`: the most it gets with the music, which alone lays the cells out: laid by the
// radius of the moment, every lamp slid over the floor as the music grew.
const float SMEAR_LENGTH=1.4, SMEAR_WIDTH=0.45, SMEAR_LIGHT=1.1;   // cells; of a pool's radius; of its light
float poolHash(vec2 cell) { return fract(sin(dot(cell,vec2(127.1,311.7)))*43758.5453); }
vec4 mirrorPools(vec2 uv, float radius, float widest, float grain) {
    vec2 texels=vec2(textureSize(uClothPicture,0));
    float side=1.05*max(widest,radius)*texels.y;              // a cell, in texels
    vec2 here=uv*texels/side, base=floor(here);
    float level=log2(max(0.5*side,1.0)), cover=0.0;
    vec3 colour=vec3(0.0);
    for(int y=-1;y<=3;y++) for(int x=-1;x<=1;x++) {
        vec2 cell=base+vec2(x,y), lot=vec2(poolHash(cell),poolHash(cell+19.7));
        vec3 light=vec3(0.0);
        vec2 place=vec2(0.0);
        float sum=0.0, weights=1e-12;
        for(int i=0;i<4;i++) {
            vec2 at=vec2(float(i&1),float(i>>1))*0.5+0.25;
            vec3 tap=textureLod(uClothPicture,(cell+at)*side/texels,level).rgb;
            float bright=dot(tap,vec3(0.2126,0.7152,0.0722));
            float most=bright*bright*bright;      // a lamp has the colour of its brightest part, not of all that passes it
            light+=tap*most; place+=at*most; sum+=bright; weights+=most;
        }
        if(sum<=1e-6) continue;
        light/=weights; place/=weights;
        float grey=dot(light,vec3(0.2126,0.7152,0.0722));
        light=max(grey+(light-grey)*1.6,vec3(0.0));
        // Each lamp has its own place and strength, always the same: a street's lights, not a grid's.
        float bright=mix(0.2,1.5,lot.x*lot.x)*(1.0-exp(-0.25*sum/0.07));
        float size=radius*texels.y/side*mix(0.5,1.0,min(bright,1.0));
        vec2 from=(here-cell-mix(0.1+0.8*lot.yx,place,0.45))/size;
        float pool=1.0-smoothstep(0.35,1.0,length(from));
        float below=max(-from.y,0.0)*size, across=from.x/SMEAR_WIDTH;
        float smear=exp(-below/SMEAR_LENGTH-0.5*across*across)*smoothstep(0.0,0.6,-from.y)*(1.0-smoothstep(1.8,2.6,below));
        pool=max(pool,SMEAR_LIGHT*smear*grain);
        float peak=dot(light,vec3(0.2126,0.7152,0.0722));
        colour+=light/max(1.0-peak,0.2)*pool*bright;
        cover=max(cover,min(pool*bright,1.0));
    }
    return vec4(colour,cover);
}
#endif

// Where on screen a surface tilted to `normal` shows what lies `reach` along its reflected ray, less the pixel itself.
vec2 bentReflection(vec3 world, vec3 normal, vec2 screenUv, float reach) {
    vec3 target=world+reflect(normalize(world-blk_WaveformFloor.uEye),normal)*reach;
    target.y=-target.y;
    vec4 clip=blk_WaveformFloor.uMvp*vec4(target,1.0);
    if(clip.w<=1e-4) return vec2(0.0);
    return clamp(ndcToUv(clip.xy/clip.w)-screenUv,vec2(-0.25),vec2(0.25));
}
// The wet film follows the yielding floor: the reflected ray leaves the dented surface about its own normal, and the
// planar reflection is read where the image of what that ray reaches (uFloorGiveLook.x along it) lies on screen. On
// the undented plane this is exactly the pixel itself, so the dent bends the reflected column; it never shifts it.
// Perspective only (the sole projection): the view ray runs from the eye.
vec2 floorGiveReflection(vec3 world, vec3 normal, vec2 screenUv) {
    return bentReflection(world,normal,screenUv,blk_WaveformFloor.uFloorGiveLook.x);
}
// How far a point of the floor lies from the sheets on the eye's side of them, in front or behind; eased where the eye
// passes their own plane.
float towardEye(vec3 world) { return max((world.z-blk_WaveformFloor.uPoolZ)*clamp(blk_WaveformFloor.uEye.z-blk_WaveformFloor.uPoolZ,-1.0,1.0),0.0); }
// Mip-biased: at this grazing angle the colour scan aliases into horizontal bands once lit. The albedo is stored
// sRGB-encoded in plain RGBA8 and decoded here (N0.3 decision F4).
vec3 floorGrain(vec2 uv,vec2 dUvdx,vec2 dUvdy) {
    mat2 turn=mat2(0.6,-0.8,0.8,0.6);
    return mix(srgbToLinear(mapRead(uAlbedo,uv,dUvdx,dUvdy,blk_WaveformFloor.uHot.w).rgb),
               srgbToLinear(mapRead(uAlbedo,turn*uv*1.37+vec2(.31,.47),turn*dUvdx*1.37,turn*dUvdy*1.37,blk_WaveformFloor.uHot.w).rgb),.4);
}
void main() {
    srpssItemOnly(blk_WaveformFloor.uViewport,blk_WaveformFloor.u_target_px);
    vec2 screenUv=srpssGlFragUv(blk_WaveformFloor.uViewport,blk_WaveformFloor.u_target_px);  // OpenGL's form (rows bottom-up) on every target
    vec3 vWorldPos;float groundDepth;
    bool hit=floorWorldHit(vWorldPos,groundDepth);
    // Every derivative is taken here, before the miss discards: Vulkan's discard ends the lane (SPIR-V OpKill) where
    // OpenGL keeps it as a helper, so a derivative after it is undefined (R-210). The map reads below take them.
    vec2 dScreenUvdx=dFdx(screenUv), dScreenUvdy=dFdy(screenUv);
    mat2 dWorldXz=mat2(dFdx(vWorldPos.xz),dFdy(vWorldPos.xz));
#ifndef SRPSS_NO_WATER
    // Water in the ground's hollows: the hollows stand still, whatever the music does. Only its ripples move.
    // Read before the miss leaves: how far the ripples throw the pixels beside this one is a derivative too.
    bool puddled=blk_WaveformFloor.uPuddles.x>0.0;
    WetGround wet=WetGround(0.0,0.0,0.0,1.0);
    vec2 rippled=vec2(0.0);
    if(puddled && hit) {
        vec2 spot=vWorldPos.xz*blk_WaveformFloor.uPuddles.y;
        float across=length(dWorldXz[0])*blk_WaveformFloor.uPuddles.y, along=length(dWorldXz[1])*blk_WaveformFloor.uPuddles.y;
        float height=pooledHeight(spot,blk_WaveformFloor.uPuddles.z,sqrt(across*along));
        wet=wetGround(blk_WaveformFloor.uPuddles.x-height,0.6*max(across,along));
        if(blk_WaveformFloor.uPuddles.w>0.0 && wet.water>0.0) {
            mat2 turn=mat2(0.6,-0.8,0.8,0.6);
            vec2 one=vWorldPos.xz/RIPPLE_TILE, two=turn*vWorldPos.xz/(0.61*RIPPLE_TILE);
            mat2 dOne=mat2(dWorldXz[0]/RIPPLE_TILE,dWorldXz[1]/RIPPLE_TILE), dTwo=mat2(turn*dOne[0]/0.61,turn*dOne[1]/0.61);
            vec2 tilt=mapRead(uSlope,one+blk_WaveformFloor.uRippleDrift.xy,dOne[0],dOne[1],RIPPLE_SMOOTH).rg
                     +transpose(turn)*mapRead(uSlope,two+blk_WaveformFloor.uRippleDrift.zw,dTwo[0],dTwo[1],RIPPLE_SMOOTH).rg;
            tilt*=blk_WaveformFloor.uPuddles.w*wet.water/RIPPLE_TILE;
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
    if(blk_WaveformFloor.uFlat==1) { FragColor=vec4(vec3(0.25),1.0); Emission=vec4(0.0); return; }
    vec3 giveNormal=vec3(0.0,1.0,0.0);
    if(blk_WaveformFloor.uFloorGive.y>0.0 && !floorStill) { vec2 g=floorGiveGradient(vWorldPos.xz); giveNormal=normalize(vec3(g.x,1.0,g.y)); }
    // 8.W: the grain and the rise are view-fixed (the hit and its screen gradients only), so the floor cache's pass
    // ran this same arithmetic on this same pixel grid (the same 2x2 quads) and they are read back exactly. Never on
    // the pre-pass's own grid, never with the yielding floor (its hit moves with the music).
    bool cached=false, kept=false;                // `kept`: the pre-pass has what it reads of the maps from its own cache
#ifdef SRPSS_PREPASS
#ifndef SRPSS_PREPASS_CACHE
    kept=blk_WaveformFloor.uFloorCache==1 && blk_WaveformFloor.uFloorGive.y<=0.0;
#endif
#else
#ifndef SRPSS_FLOOR_CACHE
    cached=blk_WaveformFloor.uFloorCache==1 && blk_WaveformFloor.uFloorGive.y<=0.0 && blk_WaveformFloor.uSpecMode!=1;
#endif
#endif
    // The material is laid out elongated along world z: this camera looks along the ground at a few degrees, which
    // flattens isotropic concrete into hairline scanlines; elongated, its blotches and relief read at the
    // proportions of a wet floor seen from standing height. World-fixed, so it never swims with the view.
    vec2 materialXz=vec2(vWorldPos.x,vWorldPos.z/max(blk_WaveformFloor.uMaterialShape.x,1.0));
    vec2 materialScale=vec2(1.0,1.0/max(blk_WaveformFloor.uMaterialShape.x,1.0));
    mat2 dMaterialXz=mat2(dWorldXz[0]*materialScale,dWorldXz[1]*materialScale);
    vec2 uv=materialXz/blk_WaveformFloor.uFloor.x;
    vec2 dUvdx=dMaterialXz[0]/blk_WaveformFloor.uFloor.x, dUvdy=dMaterialXz[1]/blk_WaveformFloor.uFloor.x;
    // Offsets and relief follow the viewed ground axes, so a turned camera streaks along its own view.
    vec3 groundForward=normalize(vec3(blk_WaveformFloor.uForward.x,0.0,blk_WaveformFloor.uForward.z));
    vec3 groundRight=cross(groundForward,vec3(0,1,0));
    vec2 broadSlope=vec2(0.0);  // read again only by the inline reflection term
    if(!kept && (!cached || blk_WaveformFloor.uSpecMode<2)) broadSlope=slopeAt(materialXz,dMaterialXz,blk_WaveformFloor.uFloor.x,blk_WaveformFloor.uMaterialShape.y);
    float surfaceRoughness=0.0;
#ifdef SRPSS_PREPASS
#ifdef SRPSS_PREPASS_CACHE
    surfaceRoughness=mapRead(uRoughness,uv,dUvdx,dUvdy,blk_WaveformFloor.uHot.w).r;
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
                     :dot(vec3(broadSlope.x,0,broadSlope.y),groundForward)*blk_WaveformFloor.uFloor.x/HEIGHT_SLOPE_RMS;
#ifdef SRPSS_FLOOR_CACHE
    vec3 cache=floorGrain(uv,dUvdx,dUvdy);
    FragColor=vec4(cache.r,0.0,0.0,1.0); CacheGrainG=vec4(cache.g,0.0,0.0,1.0); CacheGrainB=vec4(cache.b,0.0,0.0,1.0);
    CacheRise=vec4(rise,0.0,0.0,1.0); Emission=vec4(0.0);
    return;
#endif
    vec3 specular=vec3(0.0);        // a floor of Reflectivity 0 reflects nothing: its mirrored view is not drawn at all
    if(blk_WaveformFloor.uFloor.z<=0.0 || blk_WaveformFloor.uSpecMode==3) {
    } else if(blk_WaveformFloor.uSpecMode==2) {
        specular=textureLod(uSpecular,screenUv+rippled,0.0).rgb;   // one level: no derivative
    } else {
    if(!kept) surfaceRoughness=mapRead(uRoughness,uv,dUvdx,dUvdy,blk_WaveformFloor.uHot.w).r;
    vec2 broad=broadSlope*blk_WaveformFloor.uFloorTone.y;
    vec2 micro=vec2(0.0);           // it shows only where it moves the reflection
    if(blk_WaveformFloor.uRipple.y!=0.0 || blk_WaveformFloor.uRipple.z!=0.0) micro=slopeAt(vWorldPos.xz,dWorldXz,blk_WaveformFloor.uFloor.y,0.0)*blk_WaveformFloor.uFloorTone.z;
    vec2 axes=vec2(dot(vec3(broad.x,0,broad.y),groundRight),dot(vec3(broad.x,0,broad.y),groundForward));
    vec2 fine=vec2(dot(vec3(micro.x,0,micro.y),groundRight),dot(vec3(micro.x,0,micro.y),groundForward));
    vec2 offset=axes*blk_WaveformFloor.uRipple.x+fine*vec2(blk_WaveformFloor.uRipple.y,blk_WaveformFloor.uRipple.z);
    offset+=rippled;
    if(blk_WaveformFloor.uFloorGive.y>0.0) offset+=floorGiveReflection(vWorldPos,giveNormal,screenUv);
    float roughness=mix(blk_WaveformFloor.uStreak.y,blk_WaveformFloor.uStreak.z,clamp(surfaceRoughness+length(broad)*blk_WaveformFloor.uStreak.w,0.0,1.0));
    // Optical streak length is fixed in world units. A fixed UV length grew with
    // the edge-resize aperture and washed the same physical reflection away.
    vec4 clip=blk_WaveformFloor.uMvp*vec4(vWorldPos,1.0);
    vec4 direction=blk_WaveformFloor.uMvp*vec4(groundForward,0.0);
    float projected=abs(0.5*(direction.y*clip.w-clip.y*direction.w)/(clip.w*clip.w));
    float streak=blk_WaveformFloor.uStreak.x*blk_WaveformFloor.uReflectionLook.x*projected;
    vec3 reflected=columnReflection(screenUv,dScreenUvdx,dScreenUvdy,offset,streak*roughness,
                                    exp2(mix(blk_WaveformFloor.uReflectionLook.y,blk_WaveformFloor.uReflectionLook.z,roughness)));
    vec3 view=normalize(vWorldPos-blk_WaveformFloor.uEye);
    float cosine=clamp(abs(blk_WaveformFloor.uFloorGive.y>0.0?dot(view,giveNormal):view.y),0.0,1.0);
    float fresnel=blk_WaveformFloor.uFloor.w+(1.0-blk_WaveformFloor.uFloor.w)*pow(1.0-cosine,5.0);
    // A rough wet floor shows its hot light, not a dim copy of everything: reflected light below uHot.x falls
    // away quadratically, so columns stand over dark concrete. The wet film breaks them up gently (uHot.y).
    // Relative to the scene's own reflected light (the reflection's coarsest mip): quiet and loud states both keep
    // columns over dark concrete. A fixed threshold blacked out the quiet floor and washed the loud one.
    float hot=dot(reflected,vec3(0.2126,0.7152,0.0722));
    float scene=dot(textureLod(uReflection,vec2(0.5),20.0).rgb,vec3(0.2126,0.7152,0.0722));
    reflected*=pow(clamp(hot/max(blk_WaveformFloor.uHot.x*scene,1e-4),0.0,1.0),blk_WaveformFloor.uHot.z);
    // The reflection carries the sheets' own saturated hue: chroma about its luminance is lifted (uColumn.w),
    // so the coloured mass reads as teal or orange over the grey concrete rather than a pastel wash.
    float hueLevel=dot(reflected,vec3(0.2126,0.7152,0.0722));
    reflected=max(vec3(hueLevel)+(reflected-vec3(hueLevel))*blk_WaveformFloor.uColumn.w,vec3(0.0));
    // Wet-film grain and sparkle sample the albedo's finest level; at this grazing view that grain is sub-pixel
    // and shimmers as the light under it moves, so both are opt-in (uHot.y, uColumn.z; 0 is a smooth column).
    float film=1.0;
    if(blk_WaveformFloor.uHot.y>0.0 || blk_WaveformFloor.uColumn.z>0.0)
        film=srgbToLinear(mapRead(uAlbedo,uv*2.3+vec2(.17,.61),dUvdx*2.3,dUvdy*2.3,0.0).rgb).r
             /max(srgbToLinear(mapRead(uAlbedo,uv*2.3+vec2(.17,.61),dUvdx*2.3,dUvdy*2.3,6.0).rgb).r,1e-3);
    if(blk_WaveformFloor.uHot.y>0.0) reflected*=mix(1.0,smoothstep(0.6,1.25,film),blk_WaveformFloor.uHot.y);
    // Relief breakup: facets tilted along the view send the column's light toward or away from the eye. Linear in
    // the zero-mean rise, so the column's mass is broken into the relief's long horizontal bands at any filtering
    // distance, never dimmed or brightened overall.
    reflected*=max(1.0-blk_WaveformFloor.uMaterial.z*rise,0.0);
    // Column shaping: brightest at the contact under the sheets, fading toward the camera to its far level
    // (where, with a sparkle threshold, only the wet film's brighter grains still catch it).
    float toward=towardEye(vWorldPos);
    float near=exp(-toward/max(blk_WaveformFloor.uColumn.x,1e-3));
    float sparkle=blk_WaveformFloor.uColumn.z>0.0?smoothstep(blk_WaveformFloor.uColumn.z,1.0,film):1.0;
    reflected*=mix(sparkle*blk_WaveformFloor.uColumn.y,1.0,near);
    specular=reflected*fresnel*blk_WaveformFloor.uFloor.z;
    // Bounded at its owner: the reflected light compresses smoothly toward a ceiling (saturating, never clipped,
    // hue kept), so strong preset lighting gives coloured mass under the sheets, never a flooded plane. Below the
    // ceiling the response is nearly linear, so restrained reflections keep their look.
    float level=dot(specular,vec3(0.2126,0.7152,0.0722));
    float ceiling=max(blk_WaveformFloor.uBound.x,1e-4);
    if(level>1e-6) specular*=ceiling*(1.0-exp(-level/ceiling))/level;
    }
    if(blk_WaveformFloor.uSpecMode==1) { FragColor=vec4(specular,1.0); Emission=vec4(0.0); return; }
    float shows=puddled?wet.water:1.0;                        // rough dry ground holds no picture, only glints
    specular*=shows;
    // The concrete's own variation is restored around its exact mean (the 1x1 level), so legibility never changes the
    // floor's level.
    vec3 grain=cached?vec3(FLOOR_CACHE_READ(uCacheGrainR),FLOOR_CACHE_READ(uCacheGrainG),FLOOR_CACHE_READ(uCacheGrainB))
                     :floorGrain(uv,dUvdx,dUvdy);
    vec3 mean=srgbToLinear(textureLod(uAlbedo,vec2(0.5),20.0).rgb);
    vec3 albedo=max(mean+(grain-mean)*blk_WaveformFloor.uMaterial.x,vec3(0.0))*blk_WaveformFloor.uFloorTone.x;
    // Local source light uses the same physical cloth field as the atmosphere, never a projected envelope. A grazing
    // view compresses its depth falloff into one bright line across the image, so the receiver reads it with depth
    // spread out from the sheets' plane and its peak lowered by the square root of that spread (a soft pool, not a
    // seam; its light still reaches the ground under the sheets).
    float spread=max(blk_WaveformFloor.uMaterial.w,1.0);
    vec3 poolPoint=vec3(vWorldPos.x,0.0,blk_WaveformFloor.uPoolZ+(vWorldPos.z-blk_WaveformFloor.uPoolZ)/spread);
    vec3 pool=blk_WaveformFloor.uFogLit==1?groundLight(poolPoint)*blk_WaveformFloor.uPool/sqrt(spread):vec3(0.0);
    // Relief shading: light arrives from beyond the sheets, so faces falling away from the eye catch it. Zero-mean
    // over the relief: the concrete reads at every reflection strength without changing its level.
    float shade=clamp(1.0-blk_WaveformFloor.uMaterial.y*rise,0.25,2.0);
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
        float covered=blk_WaveformFloor.uStones.w>0.0?min(blk_WaveformFloor.uStones.w,1.0)*(1.0-wet.water)*smoothstep(2.0,5.0,STONE_GRIT*blk_WaveformFloor.uStones.x/max(length(dWorldXz[0]),1e-5)):0.0;
        shade=mix(clamp(shade+STONE_SHADE*facing,0.02,4.0),1.0,wet.water)*wet.ground*(1.0-0.75*covered);
        // Every wet stone is a small tilted mirror: it shows the ribbons' light from another height than its neighbour, so
        // a light over dry ground breaks into glints drawn out toward the eye instead of lying there as a picture.
        float turned=smoothstep(STONE_EDGE,STONE_EDGE+0.7,facing);
        glint=turned*(1.0-wet.water)*mix(0.45,1.0,wet.damp)*(1.0-0.94*covered);
        vec2 tilt=STONE_TILT*(stones+gravel);
        caught=clamp(screenUv+bentReflection(vWorldPos,normalize(vec3(-tilt.x,1.0,-tilt.y)),screenUv,STONE_REACH),
                     vec2(0.0),vec2(1.0));
        if(glint>0.0 && blk_WaveformFloor.uSpecMode!=3 && blk_WaveformFloor.uFloor.z>0.0)
            specular+=min(textureLod(uReflection,caught,STONE_BLUR).rgb,vec3(6.0))*STONE_GLINT*glint;
        specular+=(pool+blk_WaveformFloor.uAmbient*blk_WaveformFloor.uFloorTone.x)*NIGHT_GLINT*glint;
        // The water's edge catches the light where the grain turns it that way, so it comes and goes along the shore.
        specular+=pool*SHORE_LIGHT*wet.shore*smoothstep(0.0,0.6,facing);
        // Flat water gives back the glow that hangs over it, the more the lower it is seen: a sheen, not a hole.
        float skims=mix(0.3,1.0,pow(1.0-clamp(abs(normalize(vWorldPos-blk_WaveformFloor.uEye).y),0.0,1.0),5.0));
        specular+=(pool*WATER_GLOW+blk_WaveformFloor.uBackdrop*WATER_SKY)*skims*wet.water;
    }
    // The dent's slopes by the same rule: its far side, turned toward the eye, is a little darker.
    if(blk_WaveformFloor.uFloorGive.y>0.0) shade*=clamp(1.0+blk_WaveformFloor.uFloorGiveLook.y*dot(giveNormal.xz,groundForward.xz),0.25,2.0);
    // The night's light is the sheets': concrete is lit near them and falls off toward the camera to a dark far
    // level, so a wide view shows dark wet ground in front rather than an evenly lit grey plane (beyond the sheets
    // the mist already takes the ground into the dark). Smooth and world-fixed: no seam, no motion.
    float reach=exp(-max(vWorldPos.z-blk_WaveformFloor.uPoolZ,0.0)/max(blk_WaveformFloor.uBound.y,1e-3));
    vec3 ambient=blk_WaveformFloor.uAmbient*mix(blk_WaveformFloor.uBound.z,1.0,reach);
    // The key light: even over the floor but for what the ribbons stop of it.
    vec3 key=blk_WaveformFloor.uKey*mix(blk_WaveformFloor.uBound.z,1.0,reach);   // it falls off toward the viewer as the rest of the surface light does
#ifdef SRPSS_FLOOR_SHADOW
    float blur;
    vec2 there=lightPlace(blk_WaveformFloor.uShadowLight,vWorldPos).xy;
    float lit=lightSheetsLeft(uShadowMap,there,blk_WaveformFloor.uShadowRead.x,blk_WaveformFloor.uShadowRead.y,blk_WaveformFloor.uShadowRead.z,blk_WaveformFloor.uShadowRead.w,blur);
    if(lit<0.999) key*=lit*lightThreads(uShadowMap,there,blur,4,0.0);   // no pattern where nothing stands in the light
#endif
    vec3 colour=albedo*blk_WaveformFloor.uFloorTint*(ambient+pool+key)*shade+specular;
    vec3 mirrored=vec3(0.0);
#ifdef SRPSS_CLOTH_MIRROR
    if(blk_WaveformFloor.uMirror.x>0.0) {
        vec2 there=screenUv+rippled;
        if(blk_WaveformFloor.uFloorGive.y>0.0) there+=floorGiveReflection(vWorldPos,giveNormal,screenUv);
        vec3 seen=vWorldPos-blk_WaveformFloor.uEye;
        vec4 image;
        if(blk_WaveformFloor.uMirror.z>0.0) {
            // The floor's relief breaks the pools' edges, as it does the reflected light's.
            vec2 wide=slopeAt(materialXz,dMaterialXz,blk_WaveformFloor.uFloor.x,blk_WaveformFloor.uMaterialShape.y)*blk_WaveformFloor.uFloorTone.y;
            vec2 small=vec2(0.0);
            if(blk_WaveformFloor.uRipple.y!=0.0 || blk_WaveformFloor.uRipple.z!=0.0) small=slopeAt(vWorldPos.xz,dWorldXz,blk_WaveformFloor.uFloor.y,0.0)*blk_WaveformFloor.uFloorTone.z;
            there+=vec2(dot(vec3(wide.x,0,wide.y),groundRight),dot(vec3(wide.x,0,wide.y),groundForward))*0.4*blk_WaveformFloor.uRipple.x
                  +vec2(dot(vec3(small.x,0,small.y),groundRight),dot(vec3(small.x,0,small.y),groundForward))*0.4*blk_WaveformFloor.uRipple.yz;
            image=mirrorPools(there,blk_WaveformFloor.uMirror.z,blk_WaveformFloor.uMirror.y,max(1.0-2.0*blk_WaveformFloor.uMaterial.z*rise,0.0));
        } else {
            // How high over the floor the mirrored view meets the ribbons' axis: exact, so the softness has no steps,
            // from whichever side of the ribbons the eye looks.
            float along=seen.z<0.0?min(seen.z,-1e-3):max(seen.z,1e-3);
            float hangs=max(-seen.y*(RIBBON_AXIS_Z-vWorldPos.z)/along,0.0);
            if(!puddled) {
                vec4 at=blk_WaveformFloor.uMvp*vec4(vWorldPos,1.0), way=blk_WaveformFloor.uMvp*vec4(groundRight,0.0);
                image=mirrorSoft(there,max(blk_WaveformFloor.uMirror.y,0.0)*hangs*length(0.5*(way.xy*at.w-at.xy*way.w))/(at.w*at.w));
            } else if(wet.water<=0.0) {
                image=vec4(0.0);                              // dry ground holds no picture: its share below is none
            } else {
                float far=length(seen)*abs(RIBBON_AXIS_Z-vWorldPos.z)/abs(along), lean=blk_WaveformFloor.uMirror.y>=0.0?WATER_LEAN:0.4*WATER_LEAN;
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
            float keeps=mix(blk_WaveformFloor.uMirror.y>=0.0?0.8:0.55,1.7,smoothstep(0.1,1.1,dot(image.rgb,vec3(0.2126,0.7152,0.0722))));
            image.rgb*=mix(keeps,1.0,smoothstep(0.08,0.3,dot(colour,vec3(0.2126,0.7152,0.0722))));
            // Black water keeps a ribbon's bright edges and lets the cloth between them sink, gradually: a steep curve here cut
            // every soft light on it out with a hard edge.
            if(puddled) image.rgb*=mix(1.0,mix(0.55,2.1,smoothstep(0.03,0.6,max(image.r,max(image.g,image.b)))),wet.water);
        }
        float grazing=clamp(abs(dot(normalize(seen),giveNormal)),0.0,1.0);
        float film=mix(max(blk_WaveformFloor.uFloor.w,0.05),1.0,pow(1.0-grazing,5.0));   // seen from above too, a floor shows it
        // Weaker toward the viewer, as the columns are.
        float share=(1.0-exp(-film*blk_WaveformFloor.uMirror.x))*mix(blk_WaveformFloor.uColumn.y,1.0,exp(-towardEye(vWorldPos)/max(blk_WaveformFloor.uColumn.x,1e-3)));
        share*=shows;
        image.rgb*=share;
        colour=colour*(1.0-image.a*share)+image.rgb;
        // Its hot light glows as the ribbons' own does: in the scene's bloom.
        // The stones' glints out of the same picture, one soft read.
        if(glint>0.0) {
            vec3 stone=min(mirrorSoft(caught,STONE_SOFT/blk_WaveformFloor.uViewport.y).rgb,vec3(6.0))*(1.0-exp(-blk_WaveformFloor.uMirror.x))*STONE_GLINT*glint;
            colour+=stone; image.rgb+=stone;
        }
        mirrored=image.rgb*smoothstep(0.25,1.2,dot(image.rgb,vec3(0.2126,0.7152,0.0722)));
    }
#endif
    // The mist read once (``mistOver`` and how much of the floor's light comes through it).
    float clear;
    if(blk_WaveformFloor.uFogRange.w>0.5) { vec4 fog=fogVolumeAt(vWorldPos); clear=fog.a; colour=colour*fog.a+fog.rgb; }
    else { clear=mistTransmittance(vWorldPos); colour=mix(mistColour(blk_WaveformFloor.uBackdrop,vWorldPos),colour,clear); }
    FragColor=vec4(colour,1.0);
    vec3 glowing=(specular+mirrored)*clear;
    Emission=vec4(glowing,dot(glowing,vec3(0.2126,0.7152,0.0722)));
}
