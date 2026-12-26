layout(std140, binding = 18) uniform WaveformStones {
    mat4 uMvp;
    vec2 uViewport;
    vec2 u_target_px;
    vec4 uPuddles;
    vec4 uStones;
    vec4 uStoneTiles[3];
    vec3 uEye;
    vec3 uBackdrop;
    vec3 uAmbient;
    vec3 uKey;
    vec4 uFloor;
    vec4 uMaterial;
    vec3 uMirror;
    vec3 uBound;
    float uPool;
    float uPoolZ;
    int uFogLit;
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
} blk_WaveformStones;
layout(location = 0) in vec3 vWorld;
layout(location = 1) in vec3 vLocal;
layout(location = 2) flat in vec4 vStone;
layout(location = 3) flat in vec4 vReach;

// Depth before shading. The clip to the item may throw a pixel away, so a driver would test depth last and shade every stone
// another hides, and their feet spread wide under each other: 9 of 17 ms at 4K. Outside the item no depth is ever read.
layout(early_fragment_tests) in;
layout(location=0) out vec4 FragColor;








             // z: how much of the ribbons' drawn-out light the floor gives back

            // x: how much of the cloth's picture it shows




layout(binding = 2) uniform sampler2D uReflection;
layout(binding = 7) uniform sampler2D uClothPicture;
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
    if(blk_WaveformStones.uGrade.z<=0.0) return colour;
    float t=clamp((worldX-blk_WaveformStones.uGrade.x)/max(blk_WaveformStones.uGrade.y-blk_WaveformStones.uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(blk_WaveformStones.uGrade.w),1,GRADE_STOPS);
    vec3 grade=blk_WaveformStones.uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,blk_WaveformStones.uGradeStops[i].rgb,smoothstep(blk_WaveformStones.uGradeStops[i-1].w,blk_WaveformStones.uGradeStops[i].w,t));
    return mix(colour,grade,clamp(blk_WaveformStones.uGrade.z,0.0,1.0));
}

void packetField(float x,int owner,out vec4 shape,out vec4 light) {
    float local=(blk_WaveformStones.uFieldSide<0.0?-x:x)-blk_WaveformStones.uFieldOrigin.x;
        shape=vec4(0);light=vec4(0);
        if(owner<int(blk_WaveformStones.uFieldOrigin.w) && blk_Paths.paths[owner].colourA.a>0.0) {
            int last=int(blk_Paths.paths[owner].meta.x)-1;
            if(last>0) {
                float tail=continuationAnchor(owner,true),head=continuationAnchor(owner,false);
                shape=local<tail || local>head?continuationField(owner,local):clothField(owner,local);
                shape.xy+=blk_WaveformStones.uFieldOrigin.yz;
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
    float x=(y-blk_WaveformStones.uBodyShape.x)/blk_WaveformStones.uBodyShape.y;
    return blk_WaveformStones.uBodyShape.x+blk_WaveformStones.uBodyShape.y*(max(x,0.0)+log(1.0+exp(-abs(x))));
}
vec2 fieldSection(vec4 shape,float across) {
    vec2 side=vec2(cos(shape.w),sin(shape.w));
    vec2 bow=vec2(-side.y,side.x);
    vec2 point=shape.xy+shape.z*(across*side+(1.0-across*across)*blk_WaveformStones.uBodyShape.z*bow);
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
    float u=(x-blk_WaveformStones.uBodySpan.x)*blk_WaveformStones.uBodySpan.y;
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
            -shape.z*(1.0+abs(blk_WaveformStones.uBodyShape.z)),0.0);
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
    if(blk_WaveformStones.uFogLens.w>0.0) {
        float focus=max(blk_WaveformStones.uFogRange.w-1.0,0.0);
        return (asinh((depth-focus)/blk_WaveformStones.uFogLens.w)-asinh((blk_WaveformStones.uFogRange.x-focus)/blk_WaveformStones.uFogLens.w)) /
            (asinh((blk_WaveformStones.uFogRange.y-focus)/blk_WaveformStones.uFogLens.w)-asinh((blk_WaveformStones.uFogRange.x-focus)/blk_WaveformStones.uFogLens.w));
    }
    return log(max(depth,blk_WaveformStones.uFogRange.x)/blk_WaveformStones.uFogRange.x)/log(blk_WaveformStones.uFogRange.y/blk_WaveformStones.uFogRange.x);
}
float fogSliceDepth(float f) {
    if(blk_WaveformStones.uFogLens.w>0.0) {
        float focus=max(blk_WaveformStones.uFogRange.w-1.0,0.0);
        return focus+blk_WaveformStones.uFogLens.w*sinh(mix(asinh((blk_WaveformStones.uFogRange.x-focus)/blk_WaveformStones.uFogLens.w),
            asinh((blk_WaveformStones.uFogRange.y-focus)/blk_WaveformStones.uFogLens.w),f/blk_WaveformStones.uFogRange.z));
    }
    return blk_WaveformStones.uFogRange.x*pow(blk_WaveformStones.uFogRange.y/blk_WaveformStones.uFogRange.x,f/blk_WaveformStones.uFogRange.z);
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
    vec3 v=(blk_WaveformStones.uFogView*vec4(world,1.0)).xyz;
    float depth=blk_WaveformStones.uFogLens.w>0.0?-v.z:max(-v.z,1e-4);
    vec2 ndc=v.xy/(blk_WaveformStones.uFogLens.xy*depth);
    float slice=fogDepthFraction(depth);
    return vec3(ndcToUv(ndc),slice*blk_WaveformStones.uFogRange.z);
}
vec4 fogVolumeAt(vec3 world) {
    vec3 c=fogCoordinate(world);
    // Texel k holds the integral to the far boundary of slice k; before the first boundary blend from clear air.
    // Level 0 named (the volume has one): no implicit derivative, so a pass may read it after a discard (R-210).
    vec4 s=textureLod(uFogVolume,clamp(vec3(c.xy,(c.z-0.5)/blk_WaveformStones.uFogRange.z),vec3(0.0),vec3(1.0)),0.0);
    return mix(vec4(0.0,0.0,0.0,1.0),s,clamp(c.z,0.0,1.0));
}
float mistTransmittance(vec3 world) {
    if(blk_WaveformStones.uFogRange.w>0.5) return fogVolumeAt(world).a;
    if(blk_WaveformStones.uMistShape.x<=0.0) return 1.0;
    vec2 radii=max(blk_WaveformStones.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_WaveformStones.uMist.xy)/radii)-1.0)/blk_WaveformStones.uMistShape.x;
    float low=blk_WaveformStones.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_WaveformStones.uMistShape.z):0.0;
    return exp(-beyond*beyond*(1.0+blk_WaveformStones.uMistShape.y*low));
}
// The mist's own colour: the backdrop, lit where the haze is low and near the edge of the clear air, fading into
// darkness deeper in. (Glow by height alone lit the whole far floor.)
vec3 mistColour(vec3 backdrop, vec3 world) {
    vec2 radii=max(blk_WaveformStones.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_WaveformStones.uMist.xy)/radii)-1.0)/max(blk_WaveformStones.uMistShape.x,1e-3);
    float low=blk_WaveformStones.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_WaveformStones.uMistShape.z):0.0;
    // Deeper mist also darkens (the far floor: dark toward the horizon, lit low).
    return backdrop*(0.35+0.65*exp(-0.25*beyond))*(1.0+blk_WaveformStones.uMistShape.w*low*exp(-0.6*beyond*beyond));
}
// An opaque surface seen through the mist: the volume's in-scatter in front of it, or the analytic mix.
vec3 mistOver(vec3 surface, vec3 backdrop, vec3 world) {
    if(blk_WaveformStones.uFogRange.w>0.5) { vec4 fog=fogVolumeAt(world); return surface*fog.a+fog.rgb; }
    return mix(mistColour(backdrop,world),surface,mistTransmittance(world));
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

const int STONE_CUTS=9;
const vec4 STONE_CUT[90]=vec4[90](vec4(-0.6233,0.7818,0.0163,0.6719),vec4(0.5248,0.7379,-0.4243,0.5344),vec4(0.0492,0.6176,0.7849,0.8565),vec4(-0.4773,0.4953,-0.7258,0.5831),vec4(0.9765,0.1199,-0.1791,0.7888),vec4(-0.6733,0.0059,0.7393,0.5424),vec4(-0.0160,0.0892,-0.9959,0.7717),vec4(0.2801,-0.0738,0.9571,0.7690),vec4(-0.7571,-0.4392,-0.4837,0.7676),vec4(0.4324,0.7548,-0.4933,0.7037),vec4(0.3630,0.5646,0.7413,0.6812),vec4(-0.5166,0.5872,-0.6232,0.7009),vec4(0.9087,0.4114,-0.0711,0.8148),vec4(-0.8896,0.1630,0.4266,0.5722),vec4(0.1074,0.1486,-0.9831,0.5157),vec4(0.8320,-0.2151,0.5114,0.8237),vec4(-0.9744,-0.1625,-0.1556,0.8331),vec4(0.7320,-0.4500,-0.5115,0.8277),vec4(0.4074,0.9127,0.0309,0.5376),vec4(-0.6964,0.5921,0.4056,0.8211),vec4(-0.2478,0.6402,-0.7271,0.5006),vec4(0.4719,0.3954,0.7880,0.5236),vec4(-0.9596,0.2810,-0.0139,0.5684),vec4(0.5920,-0.0633,-0.8035,0.5670),vec4(-0.4783,0.0207,0.8780,0.5030),vec4(-0.3007,-0.1257,-0.9454,0.5494),vec4(0.9080,-0.3344,0.2524,0.7924),vec4(0.1153,0.8467,0.5195,0.5894),vec4(-0.6243,0.6718,-0.3986,0.7813),vec4(0.7158,0.6936,0.0808,0.6651),vec4(-0.8154,0.3259,0.4785,0.5990),vec4(0.1947,0.2881,-0.9376,0.8218),vec4(0.4322,0.0697,0.8991,0.6464),vec4(-0.9839,-0.1477,0.1005,0.7813),vec4(0.7083,-0.3565,-0.6093,0.6548),vec4(0.0599,-0.2472,0.9671,0.8537),vec4(-0.2961,0.7700,-0.5652,0.7968),vec4(0.7669,0.6233,0.1527,0.5778),vec4(-0.5583,0.6966,0.4507,0.8181),vec4(0.4511,0.4866,-0.7482,0.7038),vec4(0.5323,0.2699,0.8024,0.7795),vec4(-0.9605,0.0179,-0.2776,0.5572),vec4(0.9955,0.0039,-0.0950,0.7994),vec4(-0.2552,-0.1544,0.9545,0.5666),vec4(0.0612,-0.3851,-0.9208,0.5679),vec4(-0.6489,0.7458,-0.1505,0.7081),vec4(0.6909,0.7143,0.1117,0.6068),vec4(-0.7020,0.4424,0.5581,0.5564),vec4(0.0946,0.3806,-0.9199,0.7192),vec4(0.5915,0.0930,0.8010,0.6100),vec4(-0.9501,0.1179,0.2887,0.7623),vec4(0.6577,-0.2155,-0.7218,0.8582),vec4(-0.2547,-0.1414,0.9566,0.6752),vec4(-0.7554,-0.2748,-0.5949,0.6767),vec4(0.1989,0.9800,-0.0060,0.8584),vec4(-0.3226,0.7475,0.5807,0.6126),vec4(0.3383,0.5050,-0.7941,0.6658),vec4(0.3981,0.3861,0.8321,0.7882),vec4(-0.9193,0.1425,-0.3670,0.8397),vec4(0.9452,0.0632,-0.3203,0.6729),vec4(-0.1911,0.0568,0.9799,0.7659),vec4(-0.2644,-0.1523,-0.9523,0.7656),vec4(0.8395,-0.3084,0.4474,0.6749),vec4(0.2950,0.9063,-0.3027,0.8498),vec4(0.1066,0.7993,0.5914,0.7578),vec4(-0.4702,0.5148,-0.7169,0.7341),vec4(0.9057,0.4232,0.0227,0.5134),vec4(-0.7100,0.1969,0.6761,0.7198),vec4(-0.0159,0.1856,-0.9825,0.6962),vec4(0.7887,-0.0920,0.6078,0.6299),vec4(-0.7899,-0.3139,-0.5268,0.6920),vec4(0.8314,-0.3540,-0.4283,0.6713),vec4(-0.0356,0.8119,-0.5827,0.7881),vec4(0.2650,0.7573,0.5969,0.7084),vec4(-0.8053,0.5772,-0.1350,0.7641),vec4(0.8101,0.5114,-0.2867,0.7865),vec4(-0.4702,0.2089,0.8575,0.7033),vec4(-0.2180,0.0332,-0.9754,0.5905),vec4(0.8016,-0.0552,0.5954,0.7995),vec4(-0.9149,-0.1896,0.3565,0.7532),vec4(0.1865,-0.3855,-0.9037,0.6238),vec4(0.1717,0.7498,-0.6390,0.5964),vec4(0.4009,0.6410,0.6545,0.5439),vec4(-0.7542,0.6210,0.2134,0.7858),vec4(0.4742,0.5466,-0.6902,0.6972),vec4(-0.1860,0.2102,0.9598,0.7573),vec4(-0.6793,0.1994,-0.7062,0.6715),vec4(0.9944,-0.0946,0.0460,0.7159),vec4(-0.7381,-0.3683,0.5653,0.5758),vec4(0.4425,-0.4106,-0.7973,0.6641));

// The cut ball's own measure of the unit direction `q` (one over how far it reaches there) and, in xyz, which way it
// faces. The higher the power the sharper the edges: at 32 the stones were chips of slate, at 12 water has worn them.
vec4 stoneFace(vec3 q, int shape) {
    float whole=1.0;
    vec3 way=q;
    for(int k=0;k<STONE_CUTS;k++) {
        vec4 cut=STONE_CUT[shape*STONE_CUTS+k];
        float c=max(dot(q,cut.xyz),0.0)/cut.w, c2=c*c, c4=c2*c2, c11=c4*c4*c2*c;
        whole+=c11*c; way+=cut.xyz*(c11/cut.w);
    }
    return vec4(way,pow(whole,1.0/12.0));
}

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
    float gap=blk_WaveformStones.uPoolZ-at.z, along=ray.z*sign(gap);
    if(along<=0.02) return vec3(0.0);
    vec3 seen=at+ray*(abs(gap)/along);
    if(seen.y<=-low) return vec3(0.0);
    seen.y=max(seen.y,0.0);
    vec4 clip=blk_WaveformStones.uMvp*vec4(seen.x,-seen.y,seen.z,1.0);
    if(clip.w<=1e-3) return vec3(0.0);
    float apart=span.x+2.0*span.y*abs(gap)/along;
    vec2 uv=ndcToUv(clip.xy/clip.w), wide=0.5*apart/clip.w*vec2(length(vec3(blk_WaveformStones.uMvp[0][0],blk_WaveformStones.uMvp[1][0],blk_WaveformStones.uMvp[2][0])),
                                                                length(vec3(blk_WaveformStones.uMvp[0][1],blk_WaveformStones.uMvp[1][1],blk_WaveformStones.uMvp[2][1])));
    vec2 inside=smoothstep(vec2(-0.08),vec2(0.02),uv)*smoothstep(vec2(-0.08),vec2(0.02),1.0-uv);
    vec3 light=vec3(0.0);
    if(blk_WaveformStones.uFloor.z>0.0) light+=textureLod(uReflection,uv,max(log2(max(wide.x,wide.y)*float(textureSize(uReflection,0).y)),level)).rgb*blk_WaveformStones.uFloor.z*DRAWN_OUT;
    if(blk_WaveformStones.uMirror.x>0.0) light+=textureLod(uClothPicture,uv,max(log2(max(wide.x,wide.y)*float(textureSize(uClothPicture,0).y)),level)).rgb
                             *(1.0-exp(-blk_WaveformStones.uMirror.x));
    return min(light,vec3(8.0))*inside.x*inside.y;
}
void main() {
    srpssItemOnly(blk_WaveformStones.uViewport,blk_WaveformStones.u_target_px);
    vec3 local=vLocal, away=blk_WaveformStones.uEye-vWorld, view=normalize(away);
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
    float spread=max(blk_WaveformStones.uMaterial.w,1.0);
    vec3 pool=blk_WaveformStones.uFogLit==1?groundLight(vec3(vWorld.x,0.0,blk_WaveformStones.uPoolZ+(vWorld.z-blk_WaveformStones.uPoolZ)/spread))*blk_WaveformStones.uPool/sqrt(spread):vec3(0.0);
    vec3 toLight=normalize(vec3(0.0,LIGHT_HEIGHT-vWorld.y,blk_WaveformStones.uPoolZ-vWorld.z));
    float reach=mix(blk_WaveformStones.uBound.z,1.0,exp(-max(vWorld.z-blk_WaveformStones.uPoolZ,0.0)/max(blk_WaveformStones.uBound.y,1e-3)));
    vec3 rock=ROCK*mix(0.5,1.7,vStone.w);
    float across=(blk_WaveformStones.uPoolZ-vWorld.z)/SPILL_REACH;
    vec3 spill=mirroredFrom(vWorld,normalize(vec3(0.0,0.55*LIGHT_HEIGHT-vWorld.y,blk_WaveformStones.uPoolZ-vWorld.z)),span,SPILL_LEVEL,3.0)/(1.0+across*across);
    vec3 colour=rock*open*((pool*6.0+spill*SPILL)*max(dot(normal,toLight)+0.25,0.0)+(blk_WaveformStones.uAmbient+blk_WaveformStones.uKey)*reach*(0.6+0.4*normal.y));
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
    coat+=(blk_WaveformStones.uBackdrop+HAZE*(0.6*pool+0.3*NIGHT+0.8*around+12.0*spill)*overhead*overhead)*sees;
    float pixel=length(away)/(0.5*blk_WaveformStones.uViewport.y*length(vec3(blk_WaveformStones.uMvp[0][1],blk_WaveformStones.uMvp[1][1],blk_WaveformStones.uMvp[2][1])));
    // As thin as the water that climbs the stone: never over the top of one that stands barely out of it.
    float high=max(min(CURL,0.22*max(vReach.w+vReach.y,0.0)),1.2*pixel), ground=vReach.w-0.12*vReach.y;
    float curl=blk_WaveformStones.uPuddles.x>0.0?(1.0-smoothstep(0.35*high,high,vWorld.y))*(1.0-smoothstep(high,3.0*high,ground)):0.0;
    if(curl>0.0) coat+=mirroredFrom(vWorld,reflect(-view,vec3(0.0,1.0,0.0)),span,CURL_LEVEL,1.0)*CURL_GAIN*curl*min(CURL/high,1.0)*mix(0.35,1.0,speck);
    colour+=coat;
    // The mist read once: its own light before the stone, and how much of the stone's comes through (a).
    vec4 mist=blk_WaveformStones.uFogRange.w>0.5?fogVolumeAt(vWorld):vec4(mistOver(vec3(0.0),blk_WaveformStones.uBackdrop,vWorld),mistTransmittance(vWorld));
    FragColor=vec4(colour*mist.a+mist.rgb,1.0);
    vec3 glowing=coat*mist.a;
    Emission=vec4(glowing,dot(glowing,vec3(0.2126,0.7152,0.0722)));
}
