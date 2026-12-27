layout(std140, binding = 18) uniform RibbonDraw {
    vec4 uFloorGive;
    vec3 uSurface;
    vec3 uSweepAxis;
    vec3 uFloorContact;
    vec3 uFloorGiveFrame;
    mat4 uMvp;
    vec2 uViewport;
    vec2 u_target_px;
    vec4 uRim;
    vec3 uEye;
    vec4 uDrawCounts;
    vec4 uDrawBases;
    vec4 uContinuationBefore;
    vec4 uContinuationAfter;
    int uDiagnostic;
    vec4 uViewZ;
    vec4 uStrands;
    vec4 uBody;
    vec4 uFill;
    vec4 uGlint;
    vec4 uTone;
    vec4 uEnds;
    vec3 uMistOrigin;
    vec3 uGlow;
    vec4 uLattice;
    vec2 uLatticeTone;
    vec4 uWeave;
    vec3 uKey;
    vec3 uKeyWay;
    vec4 uGradeStops[6];
    vec4 uGrade;
    vec4 uMist;
    vec4 uMistShape;
    mat4 uFogView;
    vec4 uFogLens;
    vec4 uFogRange;
    vec4 uPulseRim;
    vec2 uPulseRimShape;
} blk_RibbonDraw;
layout(location=0) out vec4 FragColor;

const vec2 CLOTH_AXIS=vec2(-2.0,0.0);
#define clothBefore() (dot(blk_RibbonDraw.uViewZ,vec4(vWorld,1.0))-dot(blk_RibbonDraw.uViewZ,vec4(vWorld.x,CLOTH_AXIS,1.0)))

layout(location = 0) in vec3 vWorld;
layout(location = 1) in vec3 vNormal;
layout(location = 2) in float vPhase;
layout(location = 3) in float vAcross;
layout(location = 4) in float vEmission;
layout(location = 5) in float vLocal;
layout(location = 6) in float vCoverage;
layout(location = 7) in float vExpanded;
layout(location = 8) in float vFaceScale;        // a widened sheet's share of its face-on width; a curled one's slant to the picture
layout(location = 9) centroid in vec3 vFacing;     // x the same inside its own triangle: at a pixel's middle, past a sliver's edge, it ran on beyond 0
layout(location = 10) flat in vec4 vColour;
layout(location = 11) flat in vec4 vColourB;       // rgb, the ribbon's number
layout(location = 12) in vec4 vTint;
        // local -> view-space z (row 2 of the rebased view matrix)
          // local eye
          // half-width (across units), light, path-length cap, minimum on-screen width (px)
      // count across the width, half-width (strand spacing units), light, warp
         // alpha, tint, strand intensity variation, warp frequency (per phase unit)
         // emissive sheet light, its centre level (edges are 1), rim glow width (across), rim glow light
        // glints per strand per phase unit, chance, light, radius (strand units)
         // strand whiteness, rim whiteness, strand spacing jitter, glint minimum radius (px)
         // how far along from the middle the ribbons begin to fade, and are gone; their light's share
   // packet-local -> mist world translation (packet origin plus the caller's frame)
         // local bloom share, white-hot share, local musical highlight admission
      // spacings across the width, spacings per phase unit (whole), half-width (spacings), light
  // musical gain above the quiet emission, share sent to the bloom
        // the sheet as cloth of its strands (0: an even sheet), how open the spaces between them are,
                            // the key light's sheen on them, how much of that pattern the sheets past the first keep
          // the key light (linear), black without one
       // the way it travels, in this frame

// World colour grade (a preset look): up to GRADE_STOPS colour nodes at ascending positions across a world-x range,
// and the share they take of the ribbon's own colour. Share 0 leaves every ribbon its own colours. Between two nodes
// the colour eases (smoothstep), so a node is a soft waypoint, never a visible seam.
const int GRADE_STOPS=6;
  // rgb, position along the range (0..1, strictly ascending)
                    // world x of position 0, world x of position 1, share, node count
vec3 graded(vec3 colour, float worldX) {
    if(blk_RibbonDraw.uGrade.z<=0.0) return colour;
    float t=clamp((worldX-blk_RibbonDraw.uGrade.x)/max(blk_RibbonDraw.uGrade.y-blk_RibbonDraw.uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(blk_RibbonDraw.uGrade.w),1,GRADE_STOPS);
    vec3 grade=blk_RibbonDraw.uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,blk_RibbonDraw.uGradeStops[i].rgb,smoothstep(blk_RibbonDraw.uGradeStops[i-1].w,blk_RibbonDraw.uGradeStops[i].w,t));
    return mix(colour,grade,clamp(blk_RibbonDraw.uGrade.z,0.0,1.0));
}

        // clear-air centre x, centre z, radius x, radius z (world units)
   // falloff (radii beyond the edge per e-fold), floor thickening, thickening height, low glow
layout(binding = 8) uniform sampler3D uFogVolume; // integrated in-scatter (rgb) and transmittance (a), exponential view-depth slices
     // world -> the volume camera's view
     // Perspective tangents, unused, asinh scale (0: positive logarithmic depth)
    // near, far, slices, 1 + optional focus depth (0: disabled)

float fogDepthFraction(float depth) {
    if(blk_RibbonDraw.uFogLens.w>0.0) {
        float focus=max(blk_RibbonDraw.uFogRange.w-1.0,0.0);
        return (asinh((depth-focus)/blk_RibbonDraw.uFogLens.w)-asinh((blk_RibbonDraw.uFogRange.x-focus)/blk_RibbonDraw.uFogLens.w)) /
            (asinh((blk_RibbonDraw.uFogRange.y-focus)/blk_RibbonDraw.uFogLens.w)-asinh((blk_RibbonDraw.uFogRange.x-focus)/blk_RibbonDraw.uFogLens.w));
    }
    return log(max(depth,blk_RibbonDraw.uFogRange.x)/blk_RibbonDraw.uFogRange.x)/log(blk_RibbonDraw.uFogRange.y/blk_RibbonDraw.uFogRange.x);
}
float fogSliceDepth(float f) {
    if(blk_RibbonDraw.uFogLens.w>0.0) {
        float focus=max(blk_RibbonDraw.uFogRange.w-1.0,0.0);
        return focus+blk_RibbonDraw.uFogLens.w*sinh(mix(asinh((blk_RibbonDraw.uFogRange.x-focus)/blk_RibbonDraw.uFogLens.w),
            asinh((blk_RibbonDraw.uFogRange.y-focus)/blk_RibbonDraw.uFogLens.w),f/blk_RibbonDraw.uFogRange.z));
    }
    return blk_RibbonDraw.uFogRange.x*pow(blk_RibbonDraw.uFogRange.y/blk_RibbonDraw.uFogRange.x,f/blk_RibbonDraw.uFogRange.z);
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
    vec3 v=(blk_RibbonDraw.uFogView*vec4(world,1.0)).xyz;
    float depth=blk_RibbonDraw.uFogLens.w>0.0?-v.z:max(-v.z,1e-4);
    vec2 ndc=v.xy/(blk_RibbonDraw.uFogLens.xy*depth);
    float slice=fogDepthFraction(depth);
    return vec3(ndcToUv(ndc),slice*blk_RibbonDraw.uFogRange.z);
}
vec4 fogVolumeAt(vec3 world) {
    vec3 c=fogCoordinate(world);
    // Texel k holds the integral to the far boundary of slice k; before the first boundary blend from clear air.
    // Level 0 named (the volume has one): no implicit derivative, so a pass may read it after a discard (R-210).
    vec4 s=textureLod(uFogVolume,clamp(vec3(c.xy,(c.z-0.5)/blk_RibbonDraw.uFogRange.z),vec3(0.0),vec3(1.0)),0.0);
    return mix(vec4(0.0,0.0,0.0,1.0),s,clamp(c.z,0.0,1.0));
}
float mistTransmittance(vec3 world) {
    if(blk_RibbonDraw.uFogRange.w>0.5) return fogVolumeAt(world).a;
    if(blk_RibbonDraw.uMistShape.x<=0.0) return 1.0;
    vec2 radii=max(blk_RibbonDraw.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_RibbonDraw.uMist.xy)/radii)-1.0)/blk_RibbonDraw.uMistShape.x;
    float low=blk_RibbonDraw.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_RibbonDraw.uMistShape.z):0.0;
    return exp(-beyond*beyond*(1.0+blk_RibbonDraw.uMistShape.y*low));
}
// The mist's own colour: the backdrop, lit where the haze is low and near the edge of the clear air, fading into
// darkness deeper in. (Glow by height alone lit the whole far floor.)
vec3 mistColour(vec3 backdrop, vec3 world) {
    vec2 radii=max(blk_RibbonDraw.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_RibbonDraw.uMist.xy)/radii)-1.0)/max(blk_RibbonDraw.uMistShape.x,1e-3);
    float low=blk_RibbonDraw.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_RibbonDraw.uMistShape.z):0.0;
    // Deeper mist also darkens (the far floor: dark toward the horizon, lit low).
    return backdrop*(0.35+0.65*exp(-0.25*beyond))*(1.0+blk_RibbonDraw.uMistShape.w*low*exp(-0.6*beyond*beyond));
}
// An opaque surface seen through the mist: the volume's in-scatter in front of it, or the analytic mix.
vec3 mistOver(vec3 surface, vec3 backdrop, vec3 world) {
    if(blk_RibbonDraw.uFogRange.w>0.5) { vec4 fog=fogVolumeAt(world); return surface*fog.a+fog.rgb; }
    return mix(mistColour(backdrop,world),surface,mistTransmittance(world));
}

// A monotone stretch of the material coordinate: gather at one edge and fan at the other, without folding or
// creating/destroying strand identities. An additive sine warp could reverse its derivative at large strengths.
float ribbonStrandCoordinate(float across,float phase,float strength,float frequency,float jitter) {
    float stretch=exp(clamp(4.0*strength*sin(6.2831853*phase*frequency),-4.0,4.0));
    float warped=across/max(across+(1.0-across)*stretch,1e-6);
    return warped+jitter*sin(6.2831853*warped*3.0+1.3)/(6.2831853*3.0);
}


// Integral of the periodic pulse, then exact box filtering over the pixel footprint. The old single-line
// approximation faded at 0.35 spacings/pixel and erased still-resolved filaments into a solid sheet.
float strandIntegral(float x, float halfWidth) {
    return floor(x)*2.0*halfWidth+clamp(fract(x)-(0.5-halfWidth),0.0,2.0*halfWidth);
}
float strandCoverage(float x, float halfWidth, float w) {
    float filtered=(strandIntegral(x+0.5*w,halfWidth)-strandIntegral(x-0.5*w,halfWidth))/max(w,1e-4);
    return mix(filtered,2.0*halfWidth,smoothstep(0.65,1.2,w));
}
// Threads of light, each with its own strength, of one another's width 2h and spacing 1. A line far brighter than white may
// not end in the pixel it starts in: half of three times white is still white, and its soft edge came out as a hard step. So
// it is round in section, a Gaussian over its own width and the pixel's, with the light a line of that width has, and its
// long foot is what the eye sees as smooth. x: the light, y: how strong the threads are that it came from.
const float LINE_PIXELS=0.42, LIGHT_OUTSIDE=1.0;
vec3 threadStrengths(float k, float variation);
vec2 threadLight(float x, float h, float w, float variation) {
    float own=0.5*h, spread=LINE_PIXELS*w, foot=0.5/(own*own+spread*spread);
    float off=fract(x)-0.5, peak=0.7979*h*sqrt(2.0*foot);
    vec3 near=peak*exp(-foot*vec3((off+1.0)*(off+1.0),off*off,(off-1.0)*(off-1.0)));   // the thread's own and its neighbours'
    vec3 strong=threadStrengths(floor(x),variation);
    float all=near.x+near.y+near.z, light=dot(near,strong);
    // Closer than the pixels they are one even light: their average, not whichever one a pixel lands on.
    float even=smoothstep(0.65,1.2,w), mean=mix(0.775,0.78,variation);
    return vec2(mix(light,2.0*h*mean,even),mix(light/max(all,1e-5),mean,even));
}
// What is left of a light `inside` pixels from where it ends. Under white it goes over one pixel, exactly the share of that
// pixel it covers. Light above white shows no step until it falls below it, so it starts sooner and its excess goes first:
// the seen edge is one soft pixel wide and stands in the same place however bright the light is. Each channel by itself: a
// red rim's green and blue lie under white, and with the red's long foot it came out thin and deep where it had been hot.
vec3 lightOver(vec3 light) { return smoothstep(vec3(0.8),vec3(2.0),light); }
vec3 lightLeft(vec3 light, vec3 inside) {
    vec3 over=lightOver(light), c=clamp((inside-0.5*(1.0-over))/(1.0+0.8*over),0.0,1.0);
    vec3 shown=min(light,vec3(1.0));
    return shown*c+(light-shown)*pow(c,1.0+3.0*over);
}
float glowLeft(float inside) { return clamp(inside-0.5,0.0,1.0); }      // for a glow, which has no edge to step
// A rim of this light, the thread along an edge: `inside` pixels from its outline, `wide` across. Added to `seen`; returned
// for its glow, a share of the light. It shows as much light, as wide, as a line cut out of the sheet would.
const float RIM_LEAST=1.2;       // the thinnest, in pixels along the rows and the columns: as bright to the eye on a slope
float rimLight(float inside, float wide, vec3 light, float share, inout vec3 seen) {
    float inner=wide+2.0*LIGHT_OUTSIDE-inside;
    seen+=lightLeft(light,vec3(inner))*share;
    return glowLeft(inner)*share;
}
// The woven lattice: two diagonal line families in the sheet's own (warped across, path phase) coordinates.
// Each family is box-filtered like the strands and fades to its average once a spacing nears a pixel, so
// distant or grazing cells settle into an even glow instead of moire. Families combine as a union: a node
// where they cross is no brighter than a line, so the net never knots into white points.
float ribbonLattice(float across, float phase) {
    float u=across*blk_RibbonDraw.uLattice.x, v=phase*blk_RibbonDraw.uLattice.y;
    float a=u+v, b=u-v;
    float la=strandCoverage(a,blk_RibbonDraw.uLattice.z,max(fwidth(a),1e-4));
    float lb=strandCoverage(b,blk_RibbonDraw.uLattice.z,max(fwidth(b),1e-4));
    return la+lb-la*lb;
}
float strandHash(float k) { return fract(sin(k*12.9898+3.1)*43758.5453); }
vec3 threadStrengths(float k, float variation) {     // the thread before, this one, the next
    vec3 hash=vec3(strandHash(k-1.0),strandHash(k),strandHash(k+1.0));
    return mix(0.55+0.45*hash,0.08+2.1*hash*hash,variation);
}

uint ribbonCellHash(uint x) {
    x^=x>>16; x*=0x7feb352du; x^=x>>15; x*=0x846ca68bu; x^=x>>16;
    return x;
}
float cellHash(float k, float j) {
    return float(ribbonCellHash(uint(int(k))*0x9e3779b9u^uint(int(j))*0x85ebca6bu)&0xffffffu)/16777215.0;
}

// One-sided rim of half-width h (across units) at an edge, box-filtered over w.
float rimCoverage(float edgeDistance, float h, float w) {
    return clamp((h-edgeDistance)/max(w,1e-4)+0.5,0.0,1.0)*min(1.0,2.0*h/max(w,1e-4)+0.25);
}
float viewDepth() { return -dot(blk_RibbonDraw.uViewZ,vec4(vWorld,1.0)); }
// A thin emissive translucent sheet seen at an angle: light and optical depth grow with the path through it,
// 1/|N.V| (capped), while its projected width shrinks by the same factor, so light per unit length is conserved.
// A fixed "grazing" boost instead lit the whole near-edge-on stretch as one flat neon band.
     // as the vertex stage reads it
// How far the sheet faces the viewer here (below 0: its back). A curled one is judged as it is drawn: by the eye's own ray
// its lit side changed along a line across the open sheet. A sheet of light keeps the eye's ray: it has no lit side, and
// the light it gathers where it turns away belongs to its look.
float facingViewer() {
    return blk_RibbonDraw.uSurface.z>0.0 && blk_RibbonDraw.uSurface.x>1e-3?vFaceScale:-dot(normalize(vNormal),normalize(vWorld-blk_RibbonDraw.uEye));
}
float pathLength() {
    float path=min(1.0/max(abs(facingViewer()),1e-4),max(blk_RibbonDraw.uRim.z,1.0));
    return mix(path,vFaceScale,clamp(vExpanded,0.0,1.0));
}
// MSAA shades a covered sample at the pixel centre, which on an edge-on sliver lies far outside the triangle:
// interpolants extrapolate there (across reached -50 and exp() overflowed into the bloom). Clamp before use.
float acrossClamped() { return clamp(vAcross,0.0,1.0); }
// The ribbons run on past any frame that looks across them. A camera looking along them would see where they stop, so
// there they fade away to both sides (``core.waveform_ribbon_view.ribbon_ends``).
float endFade() { return 1.0-smoothstep(blk_RibbonDraw.uEnds.x,blk_RibbonDraw.uEnds.y,abs(vWorld.x+blk_RibbonDraw.uMistOrigin.x)); }
// The sheet as cloth (uWeave.x): strands with a thickness of their own, more of them than space. Along `slant` (1 square
// to the sheet, more at a slant) the strands close over the spaces beside them, as a blind's slats do.
const float STRAND_HALF=0.25;
float weaveAcross(float across) { return ribbonStrandCoordinate(across,vPhase,blk_RibbonDraw.uStrands.w,blk_RibbonDraw.uBody.w,blk_RibbonDraw.uTone.z)*blk_RibbonDraw.uStrands.x; }
// The open share at a point, seen `w` spacings wide, with soft edges. Two sheets' patterns seen through each other beat in
// rings as the folds move, so the first ribbon alone is gauze: the others are close cloth, `kept` as open and with no
// pattern to their spaces.
float weaveSpace(float x, float w, float slant, float kept) {
    float closed=min(2.0*STRAND_HALF*slant,1.0);
    float open=1.0-strandCoverage(x,0.5*closed,max(1.25*w,0.18));   // the exact share over the pixel, a little wide
    return vColourB.a<0.5?open:(1.0-closed)*kept;
}
float weaveOpen(float x, float w, float slant, float kept) { return weaveSpace(x,w,slant,kept)*blk_RibbonDraw.uWeave.y; }
// The share of the body standing there: strands and rims whole, the spaces between them let the rest through.
float weaveCover(float across, float slant, float blur, float kept) {
    float x=weaveAcross(across), wa=max(fwidth(across)*blur,1e-5);
    float rims=max(rimCoverage(across,max(2.0*blk_RibbonDraw.uRim.x,1.5*wa),wa),rimCoverage(1.0-across,max(2.0*blk_RibbonDraw.uRim.x,1.5*wa),wa));
    return 1.0-weaveOpen(x,max(fwidth(x)*blur,1e-4),slant,kept)*(1.0-clamp(rims,0.0,1.0))*blk_RibbonDraw.uWeave.x;
}
// The sheet's own outline, faded in over its last pixels, at its cut edges and where it folds away from the eye (there
// the squared slant grows evenly from 0 on the outline inwards). The scene's samples cannot smooth it: a pale floor is so
// far above white that a pixel half covered by dark cloth still shows white. So the fade is shaped for what is seen; at a
// fold two layers end on one line, and each takes half of it.
const float FOLD_PIXELS=2.2, EDGE_PIXELS=2.2, EDGE_BODY=1.7, EDGE_LIGHT=1.7;
vec2 weaveFade(float across) {   // the share left at the point: x at its cut edges, y at its folds, even steps a pixel
    // How far inside the fold's outline, in pixels: an arc of radius r seen at a slant s stands r*s*s/2 from it. (Taken from
    // the slant's change from pixel to pixel it was a different guess a triangle, and frayed the outline.)
    float inside=0.5*vFacing.y*vFacing.x*vFacing.x;
    return vec2(clamp(min(across,1.0-across)/clamp(EDGE_PIXELS*fwidth(across),1e-5,0.3),0.0,1.0),
                clamp((inside-0.25)/FOLD_PIXELS,0.0,1.0));
}
// What the cloth does not take of a sheet (all but its Filament Body) stood whole up to the last pixel, body and light, and
// ended there in steps. It runs out over the first END_FADE of those pixels, and the light gives what that takes to the pixels
// just inside (END_GIVES: over all of them the sum stays). But where a cut edge lies in a fold's own last pixels there is no
// inside: the rim there is a line narrower than a pixel and all that outlines a sheet seen nearly edge-on. It stays as it was,
// and the body under it, for light without a body stands there as white dashes. (An even sheet, 0, has its own way to end:
// ribbonEdges.)
const float END_FADE=0.6;
const float END_GIVES=0.5*END_FADE/(END_FADE*(0.5-0.35*END_FADE)+0.5*(1.0-END_FADE)*(1.0-END_FADE));
float weaveLeft(vec2 fade, vec2 cloth, float gives) {   // `cloth`: the share its own fade leaves, at a cut edge and at a fold
    vec2 rest=smoothstep(0.0,END_FADE,fade)*(1.0+gives*(1.0-fade));
    rest=mix(rest,vec2(1.0),smoothstep(0.0,0.6,(1.0-fade.x)*(1.0-fade.y)));
    vec2 left=(1.0-blk_RibbonDraw.uWeave.x)*mix(vec2(1.0),rest,min(4.0*blk_RibbonDraw.uWeave.x,1.0))+blk_RibbonDraw.uWeave.x*cloth;
    return min(left.x,left.y);
}
float weaveOutline(float across) {
    vec2 fade=weaveFade(across), gone=1.0-fade;
    return weaveLeft(fade,1.0-vec2(pow(gone.x,EDGE_BODY),pow(gone.y,0.5*EDGE_BODY)),0.0);
}
// The light painted on the cloth fades the other way: a rim is far brighter than what it borders, so half of it still
// looks whole, and its outer side was a row of steps. Fading much faster than the body left a black fringe over a sheet
// behind.
float weaveLightOutline(float across) {
    vec2 fade=weaveFade(across);
    return weaveLeft(fade,vec2(pow(fade.x,EDGE_LIGHT),pow(fade.y,0.5*EDGE_LIGHT)),END_GIVES);
}
// A sheet of light: x how far inside its outlines this point lies, in pixels, y its rims' share of their light for
// their glow, z how much more light a fold gathers here than the sheet does; `seen` the rims' light as it is seen (`rimLight`).
// All from pixels that are counted along the bow itself (bowOutline), not from how fast the numbers change from pixel to
// pixel: near a fold that is no measure of how far the edge is. A flat one drawn wider than it is (edge-on) keeps its edges.
vec3 ribbonEdges(vec3 light, out vec3 seen) {
    vec2 slope=vec2(dFdx(vAcross),dFdy(vAcross));
    float h=blk_RibbonDraw.uRim.x, steep=(abs(slope.x)+abs(slope.y))/max(length(slope),1e-9), least=RIM_LEAST*steep;
    seen=vec3(0.0);
    if(blk_RibbonDraw.uSurface.x<=1e-3) {
        // A pixel its mesh only just touches may have its middle outside: counted there too, or it kept the edge's own light.
        float pixel=max(length(slope),1e-6);
        vec2 inside=vec2(vAcross,1.0-vAcross)/pixel+0.5*LIGHT_OUTSIDE;
        float whole=clamp(vExpanded,0.0,1.0), wide=max(h/pixel,least);
        float glow=rimLight(inside.x,wide,light,1.0,seen)+rimLight(inside.y,wide,light,1.0,seen);
        return vec3(mix(min(inside.x,inside.y),4.0,whole),glow,1.0);
    }
    // q runs towards the side the sheet folds away on; `outer`: pixels to the outline there, the fold or, without one, the
    // cut edge; `under`: pixels of the sheet beyond the fold, folded back behind it; `cut`: to this layer's own cut edge.
    float rise=abs(vFacing.x), bend=max(abs(vFacing.y),1e-3), q=clamp(vFacing.z,-0.9998,0.9998)*(vFacing.x*vFacing.y<0.0?-1.0:1.0);
    float fold=rise/(2.0*bend), rim=1.0-2.0*h;                // where the near edge's rim ends, by its own width
    bool folds=fold<1.0, behind=folds && q>fold;
    float under=folds?bend*(1.0-fold)*(1.0-fold):0.0;
    float outer=folds?bend*(q-fold)*(q-fold):(1.0-q)*(rise-bend*(1.0+q));
    float cut=behind?under-outer:(1.0+q)*(rise+bend*(1.0-q));
    // A pinch of a few pixels has room for no more than a part of the foot, or the ribbon's brightest place would be a hole.
    float tall=folds?bend*(1.0+fold)*(1.0+fold):2.0*rise;
    float left=min(outer,cut)/clamp(tall/3.0,0.4,1.0);
    // An edge that lies less than a rim's own room behind the fold has its rim on the outline, drawn by the sheet in front;
    // where the two places meet the strip behind takes it over. Each as wide as the rim is there, seen from here.
    // (Up to a few pixels apart the fold and the edge both shine: the one line there is as strong as the two.)
    float line=least;
    least*=1.0+0.62*smoothstep(0.5,2.0,under)*(1.0-smoothstep(2.5,4.0,under));
    float back=rim>fold?bend*(1.0-rim)*(1.0+rim-2.0*fold):under, front=rim<fold?bend*(fold-rim)*(fold-rim):0.0;
    float wide=max(folds?max(back,front):(1.0-rim)*(rise-bend*(1.0+rim)),least);
    float meet=wide+2.0*LIGHT_OUTSIDE+0.2, here=1.0-smoothstep(meet-0.3,meet+0.3,under);
    // A fold shines too, the less the further its cut edge has gone: the ribbon is outlined on both sides wherever it turns.
    float shines=folds?max(here,min(1.15*steep/max(under,1e-3),1.0)):1.0;
    float glow=behind?rimLight(cut,max(back,least),light,1.0-here,seen)
                     :rimLight(outer,mix(line,wide,here),light,shines,seen)
                      +rimLight(cut,max(2.0*h*(rise+2.0*bend*(1.0-h)),least),light,1.0,seen);
    // Towards a fold the path through the sheet grows as one over the root of the distance. The soft foot begins outside the
    // sheet and would let the last pixels' share go: this much more there is the average over the pixel of the sheet's own.
    float own=max(outer-LIGHT_OUTSIDE,0.0);
    float gathers=folds?clamp(2.0*(sqrt(own+0.5)-sqrt(max(own-0.5,0.0)))*sqrt(outer),1.0,2.5):1.0;
    return vec3(left,glow,gathers);
}
vec3 ribbonColour() {
    vec3 own=mix(mix(vColour.rgb,vColourB.rgb,acrossClamped()),vTint.rgb,clamp(vTint.a,0.0,1.0));
    return graded(own,vWorld.x+blk_RibbonDraw.uMistOrigin.x);
}

void main() {
    float across=acrossClamped();
    if(blk_RibbonDraw.uWeave.x<=0.0) discard;
    float solid=weaveOutline(across)*endFade()*smoothstep(0.35,0.65,weaveCover(across,pathLength(),1.0,blk_RibbonDraw.uWeave.w));
    if(solid<0.5) discard;
    FragColor=vec4(clothBefore(),0.0,0.0,1.0);
}
