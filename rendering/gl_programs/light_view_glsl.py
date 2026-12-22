"""A directional light's view in a shader (N4.h, Docs/Tasks/Design/N4_h_Shadows.md): placing a world point in the map,
and reading either kind of map back. The numbers are ``rendering.native.light_fit``'s. Vulkan only.

Two maps, for two kinds of caster:

- a **depth map** (``LIGHT_DEPTH_GLSL``) for solid things: a depth-only target read by a comparing sampler
  (``less_equal``: lit when nothing nearer the light was drawn), and plainly for the blocker's distance;
- a **light map** (``LIGHT_THROUGH_GLSL``) for see-through ones: how much light is left behind everything drawn over a
  texel, and how high above its receiver it stood, so one shadow is sharp where the caster touches and soft where it is
  raised, folds over folds shade more as far as the caster asks, and light falls between strands.
"""

LIGHT_VIEW_GLSL = """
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
"""

LIGHT_DEPTH_GLSL = """
// How a receiver's depth changes across the map (per unit of it), from its world normal: the plane it lies in, as the
// light sees it. Bounded where the light only grazes it, where it is dark by its own facing.
vec2 lightSlope(mat4 light, vec3 normal, vec2 texels) {
    vec3 across=vec3(light[0][0],light[1][0],light[2][0]), down=vec3(light[0][1],light[1][1],light[2][1]),
         forward=vec3(light[0][2],light[1][2],light[2][2]);
    vec3 n=vec3(dot(normal,across)/dot(across,across),dot(normal,down)/dot(down,down),
                dot(normal,forward)/dot(forward,forward));
    vec2 slope=-n.xy/(abs(n.z)>1e-9?n.z:1e-9);
    vec2 limit=0.05*texels;
    return clamp(slope,-limit,limit);
}
// How much of a disc round a place is lit (1 all of it). `radius`: the disc in map units (0: one hardware 2x2). Each tap
// is compared at the receiver's own depth there, less one texel of its slope: what its neighbours' stored depths may
// differ by, so a surface never shades itself and a shadow starts at the contact.
float lightDepthLit(sampler2DShadow map, vec3 place, vec2 slope, vec2 radius, int taps, float turn) {
    vec2 texels=vec2(textureSize(map,0));
    float cover=lightCover(place.xy,texels);
    if(cover<=0.0) return 1.0;
    float bias=dot(abs(slope),1.0/texels)+1e-5;
    float lit=0.0;
    for(int i=0;i<taps;i++) {
        vec2 offset=taps>1?lightDisc(i,taps,turn)*radius:vec2(0.0);
        lit+=textureLod(map,vec3(place.xy+offset,min(place.z+dot(slope,offset)-bias,1.0)),0.0);
    }
    return mix(1.0,lit/float(taps),cover);
}
// How far in front of a place its casters stand (in the map's depth), over a disc of `reach`: 0 where none does.
float lightDepthGap(sampler2D map, vec3 place, vec2 slope, vec2 reach, int taps, float turn) {
    vec2 texels=vec2(textureSize(map,0));
    if(lightCover(place.xy,texels)<=0.0) return 0.0;
    float bias=dot(abs(slope),1.0/texels)+1e-5, gap=0.0, found=0.0;
    for(int i=0;i<taps;i++) {
        vec2 offset=lightDisc(i,taps,turn)*reach;
        float here=place.z+dot(slope,offset)-bias, stored=textureLod(map,place.xy+offset,0.0).r;
        if(stored<here) { gap+=here-stored; found+=1.0; }
    }
    return found>0.0?gap/found:0.0;
}
"""

#: The light map's blend, clear and format: each caster's fragment writes ``lightThrough`` or ``lightSheet``; the colour is
#: added, the alpha multiplies what is left: the light, or for sheets the share of the place none of them covers.
LIGHT_THROUGH_BLEND = (("add", "one", "one"), ("add", "zero", "one_minus_src_alpha"))
LIGHT_THROUGH_CLEAR = (0.0, 0.0, 0.0, 1.0)
LIGHT_THROUGH_FORMAT = "rgba16f"

#: How much of its shade a see-through caster has lost where its edge is as wide as it gets (``lightSheetsLeft``).
HIGH_LIGHTER = 0.25
#: How many times its layers' share a sheet counts right at the receiver.
NEAR_LAYERS = 3.0

LIGHT_THROUGH_GLSL = """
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
const float NEAR_LAYERS=""" + repr(NEAR_LAYERS) + """, NEAR_SHARE=0.6;
const vec2 CLOSED=vec2(0.5,1.0);
const float LEAST=4.5;
// How much of its shade a caster has lost where its edge is as wide as it gets: deep at a contact, light far off.
const float HIGH_LIGHTER=""" + repr(HIGH_LIGHTER) + """;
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
"""

__all__ = ["HIGH_LIGHTER", "NEAR_LAYERS", "LIGHT_DEPTH_GLSL", "LIGHT_THROUGH_BLEND", "LIGHT_THROUGH_CLEAR", "LIGHT_THROUGH_FORMAT", "LIGHT_THROUGH_GLSL",
           "LIGHT_VIEW_GLSL"]
