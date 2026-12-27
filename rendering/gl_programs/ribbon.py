"""Independent oriented-strip expansion and its filament material; no mode, simulation or camera owner. Its points are
drawn by Waveform's axial projection (``axial_clip_glsl``), whose packet frame assumes the packet origin on Waveform's
rest axis (``core.waveform_ribbon_view.PACKET_REST``); another producer's ribbons are flattened about a line beside
its own first sample.

Three fragment programs share one vertex stage:

- ``RIBBON_FRAGMENT``: diagnostics (flat colour, face normals, strand phase).
- ``RIBBON_BODY_FRAGMENT``: the faint translucent sheet, written inside ``SceneTarget.transparent_writes``
  through the shared weighted-blended OIT (order-independent, depth-tested, no depth writes).
- ``RIBBON_LIGHT_FRAGMENT``: sheet glow, rims, longitudinal filament strands, the woven diagonal lattice and glints,
  added to colour (location 0) and to the overlay's emission (location 1) after the OIT resolve. Addition is
  order-independent, and crossings sum in HDR until the target's single tone map turns them white-hot.

The material knows widths, strands and light, never music: callers feed per-knot emission (``side.w``) and
per-ribbon colours, and choose the knobs. Strands and rims are box-filtered over the pixel footprint and fade
to their average density once sub-pixel to limit crawling under slow motion.
"""
from core.ribbon_geometry import MAX_PATH_SAMPLES
from core.waveform_ribbon_dynamics import PULSE_GRID
from rendering.gl_programs.conventions import SRPSS_TARGET_CLIP_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_VERTEX_GLSL
from rendering.gl_programs.mist import MIST_GLSL
from rendering.gl_programs.scene3d import SCENE_EMISSION_OUTPUT_GLSL, SCENE_OIT_GLSL
from rendering.gl_programs.light_view_glsl import LIGHT_THROUGH_GLSL, LIGHT_VIEW_GLSL
from core.waveform_ribbon_view import AXIAL_ACROSS, AXIAL_RATIO, AXIAL_REST, AXIAL_REST_PACKET

#: Every ribbon-attached point's projection (``core.waveform_ribbon_view.axial_clip``, its arithmetic and its
#: owner): screen x at the depth of the reference line beside the point (the rest axis's foot on the mirror plane),
#: height and depth the true perspective's. A program text includes the variant of its matrix's frame, once:
#: ``AXIAL_CLIP_WORLD_GLSL`` for world (history-axis) points (beads, bursts), ``AXIAL_CLIP_PACKET_GLSL`` for a
#: packet-rebased matrix (the ribbons, sparks, strays). ``axialShift`` moves a billboard's corner by its anchor's
#: shift, so a ball or a burst keeps its true shape.
def axial_clip_glsl(rest):
    return f"""
const float AXIAL_LEAST={AXIAL_RATIO[0]!r}, AXIAL_MOST={AXIAL_RATIO[1]!r};
const vec2 AXIAL_REST=vec2({float(rest[0])!r},{float(rest[1])!r}), AXIAL_ACROSS=vec2({AXIAL_ACROSS[0]!r},{AXIAL_ACROSS[1]!r});
vec4 axialClip(mat4 mvp, vec3 p) {{
    vec4 clip=mvp*vec4(p,1.0);
    float rest=mvp[0][3]*p.x+mvp[1][3]*AXIAL_REST.x+mvp[2][3]*AXIAL_REST.y+mvp[3][3];
    vec3 side=vec3(mvp[0][0],mvp[1][0],mvp[2][0]);  // the camera's sideways direction
    float share=smoothstep(AXIAL_ACROSS.x,AXIAL_ACROSS.y,abs(side.x)/length(side));
    if(rest>0.0 && clip.w>0.0) clip.x*=mix(1.0,clamp(clip.w/rest,AXIAL_LEAST,AXIAL_MOST),share);
    return clip;
}}
vec4 axialShift(mat4 mvp, vec3 anchor, vec4 clip) {{
    vec4 plain=mvp*vec4(anchor,1.0), shifted=axialClip(mvp,anchor);
    if(plain.w>0.0) clip.x+=(shifted.x-plain.x)/plain.w*clip.w;
    return clip;
}}
"""


AXIAL_CLIP_WORLD_GLSL = axial_clip_glsl(AXIAL_REST)
AXIAL_CLIP_PACKET_GLSL = axial_clip_glsl(AXIAL_REST_PACKET)

# The grade in three parts so a compute program can carry its two uniforms in a block (``RIBBON_GRADE_FIELDS``) while
# the draws keep ``RIBBON_GRADE_GLSL`` as it is.
RIBBON_GRADE_STOPS = 6
RIBBON_GRADE_HEAD = """
// World colour grade (a preset look): up to GRADE_STOPS colour nodes at ascending positions across a world-x range,
// and the share they take of the ribbon's own colour. Share 0 leaves every ribbon its own colours. Between two nodes
// the colour eases (smoothstep), so a node is a soft waypoint, never a visible seam.
const int GRADE_STOPS=6;
"""
RIBBON_GRADE_UNIFORMS = """uniform vec4 uGradeStops[GRADE_STOPS];  // rgb, position along the range (0..1, strictly ascending)
uniform vec4 uGrade;                    // world x of position 0, world x of position 1, share, node count
"""
# The same two as block members (``Scene3DBlockLayout`` fields).
RIBBON_GRADE_FIELDS = (("uGradeStops", f"vec4[{RIBBON_GRADE_STOPS}]"), ("uGrade", "vec4"))
RIBBON_GRADE_FUNCTION = """vec3 graded(vec3 colour, float worldX) {
    if(uGrade.z<=0.0) return colour;
    float t=clamp((worldX-uGrade.x)/max(uGrade.y-uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(uGrade.w),1,GRADE_STOPS);
    vec3 grade=uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,uGradeStops[i].rgb,smoothstep(uGradeStops[i-1].w,uGradeStops[i].w,t));
    return mix(colour,grade,clamp(uGrade.z,0.0,1.0));
}
"""
RIBBON_GRADE_GLSL = RIBBON_GRADE_HEAD + RIBBON_GRADE_UNIFORMS + RIBBON_GRADE_FUNCTION

# A yielding floor (opt-in; uFloorGive.y 0 is off and nothing samples it). A small field reduced once per frame from
# the published cloth holds, per world x and per ribbon (one channel each), how deep the floor gives under that
# ribbon, the depth (world z) of the dent's centre and its inverse squared z radius: three rows. Each dent is a Gaussian
# across z; the dents add and the sum is soft-capped at uFloorGive.z, so the surface is smooth everywhere (no crease)
# and bounded (no hole). The floor's ray hit, its shading and the ribbons' floor contact all read this one surface.
FLOOR_GIVE_GLSL = """
uniform sampler2D uFloorGiveField;
uniform vec4 uFloorGive;  // field edge x (world), inverse covered length (0: off), maximum depth, x derivative step
float floorGiveDepth(vec2 xz) {
    float u=(xz.x-uFloorGive.x)*uFloorGive.y;
    if(u<=0.0 || u>=1.0) return 0.0;
    vec4 depth=textureLod(uFloorGiveField,vec2(u,0.5/3.0),0.0);
    vec4 centre=textureLod(uFloorGiveField,vec2(u,1.5/3.0),0.0);
    vec4 inverse=textureLod(uFloorGiveField,vec2(u,2.5/3.0),0.0);
    vec4 d=xz.y-centre;
    float total=dot(depth,exp(-d*d*inverse));
    return uFloorGive.z*(1.0-exp(-total/uFloorGive.z));
}
// d depth / d (x, z): central differences, one field column along x.
vec2 floorGiveGradient(vec2 xz) {
    vec2 e=vec2(uFloorGive.w,0.05);
    vec2 above=xz+vec2(0.0,e.y), below=xz-vec2(0.0,e.y);
    float u=(above.x-uFloorGive.x)*uFloorGive.y;
    float zDifference=0.0;
    if(!(u<=0.0 || u>=1.0)) {
        vec4 depth=textureLod(uFloorGiveField,vec2(u,0.5/3.0),0.0);
        vec4 centre=textureLod(uFloorGiveField,vec2(u,1.5/3.0),0.0);
        vec4 inverse=textureLod(uFloorGiveField,vec2(u,2.5/3.0),0.0);
        vec4 dAbove=above.y-centre, dBelow=below.y-centre;
        float totalAbove=dot(depth,exp(-dAbove*dAbove*inverse));
        float totalBelow=dot(depth,exp(-dBelow*dBelow*inverse));
        float depthAbove=uFloorGive.z*(1.0-exp(-totalAbove/uFloorGive.z));
        float depthBelow=uFloorGive.z*(1.0-exp(-totalBelow/uFloorGive.z));
        zDifference=depthAbove-depthBelow;
    }
    return vec2(floorGiveDepth(xz+vec2(e.x,0.0))-floorGiveDepth(xz-vec2(e.x,0.0)),
                zDifference)/(2.0*e);
}
"""

# How many flat pieces stand for the curve, across the sheet and from knot to knot (a quarter of a unit). A piece lies off
# the curve by its length squared over eight times the curve's radius. A curled sheet of cloth rolls over tightly: with 24
# across its outline on a pale floor went in bumps of 2 to 4 pixels at 4K; along it, a crest half a unit round is 1.2 pixels
# off with two stations and half a pixel with three. A bowed sheet of light bends far less across: 16 lie within a third of a
# pixel where 8 were nearly four off, and four stations are enough along it: as many pieces as the eight by eight of before.
CLOTH_STRIPS, CLOTH_STATIONS = 48, 3
BOW_STRIPS, BOW_STATIONS = 16, 4
_RIBBON_SURFACE_GLSL = FLOOR_GIVE_GLSL + AXIAL_CLIP_PACKET_GLSL + f"const int CLOTH_STATIONS={CLOTH_STATIONS}, BOW_STATIONS={BOW_STATIONS};\n" + """
struct Knot { vec4 p; vec4 q; vec4 tangent; vec4 side; vec4 tint; };  // tint: colour and its share
uniform vec3 uSurface;     // camber in half-widths; transverse subdivision count; how far the camber is a round curl
uniform vec3 uSweepAxis;   // zero: transported width; otherwise fixed cross-section plane
vec3 curve(vec3 a, vec3 b, vec3 c, vec3 d, float u) {
    if(u==0.0 || all(equal(b,c))) return b;
    if(u==1.0) return c;
    float t1=sqrt(max(distance(a,b),1e-6));
    float t2=t1+sqrt(max(distance(b,c),1e-6));
    float t3=t2+sqrt(max(distance(c,d),1e-6));
    float t=mix(t1,t2,u);
    vec3 a1=mix(a,b,t/t1), a2=mix(b,c,(t-t1)/(t2-t1)), a3=mix(c,d,(t-t2)/(t3-t2));
    return mix(mix(a1,a2,t/t2),mix(a2,a3,(t-t1)/(t3-t1)),(t-t1)/(t2-t1));
}
// A knot owns ONE slope, the harmonic mean of its two adjacent secants. Limiting separately against each
// interval's delta gave different slopes at the same knot, leaving little corners on the edges of the sheet.
float monotoneSlope(float a, float b, float c) {
    float left=b-a, right=c-b;
    if(left==0.0 || right==0.0 || sign(left)!=sign(right)) return 0.0;
    float small=min(abs(left),abs(right)), large=max(abs(left),abs(right));
    return sign(left)*2.0*small/(1.0+small/large);
}
// Shape-preserving cubic Hermite on the uniform knot lattice: C1 and bounded by the endpoint values.
float monotone(float a, float b, float c, float d, float u) {
    float m1=monotoneSlope(a,b,c), m2=monotoneSlope(b,c,d);
    float u2=u*u, u3=u2*u;
    return (2.0*u3-3.0*u2+1.0)*b+(u3-2.0*u2+u)*m1+(3.0*u2-2.0*u3)*c+(u3-u2)*m2;
}
vec3 hermite(vec3 a, vec3 b, vec3 c, vec3 d, float u) {
    float u2=u*u, u3=u2*u;
    return (2.0*u3-3.0*u2+1.0)*b+(u3-2.0*u2+u)*0.5*(c-a)+(3.0*u2-2.0*u3)*c+(u3-u2)*0.5*(d-b);
}
vec4 clothWeights(float u) {
    // Uniform cubic B-spline: convex weights keep positive widths and monotone axial samples monotone.
    // Both slope and curvature agree across knots. History samples are controls, not forced interpolation
    // points; forcing every control point left small shoulders even after the slope discontinuity was fixed.
    float u2=u*u, u3=u2*u, v=1.0-u;
    return vec4(v*v*v,3.0*u3-6.0*u2+4.0,-3.0*u3+3.0*u2+3.0*u+1.0,u3)/6.0;
}
vec3 clothPoint(vec3 a, vec3 b, vec3 c, vec3 d, float u) {
    vec4 w=clothWeights(u);
    return a*w.x+b*w.y+c*w.z+d*w.w;
}
vec3 pathPoint(vec3 a, vec3 b, vec3 c, vec3 d, float u) {
    return dot(uSweepAxis,uSweepAxis)>0.5?clothPoint(a,b,c,d,u):curve(a,b,c,d,u);
}
// Guard knots outside the drawable run repeat the endpoint: zero slope there, never a value from across a break.
Knot guardBefore, guardAfter;
bool station(vec3 a, vec3 b, vec3 c, vec3 d, Knot left, Knot right, float originTwist, float u,
             out vec3 lo, out vec3 hi, out vec3 normal, out vec3 pathTangent) {
    vec3 localA=a-b, localC=c-b, localD=d-b;
    vec3 at=b+pathPoint(localA,vec3(0),localC,localD,u);
    vec3 tangent=pathPoint(localA,vec3(0),localC,localD,min(1.0,u+0.001))
                -pathPoint(localA,vec3(0),localC,localD,max(0.0,u-0.001));
    if(dot(tangent,tangent)<1e-18) return false;
    tangent=normalize(tangent);
    pathTangent=tangent;
    bool cloth=dot(uSweepAxis,uSweepAxis)>0.5;
    vec3 axis=cloth?uSweepAxis:tangent;
    // A fixed sweep plane has a fixed world reference: authored twist is its sole rotation. Projecting a
    // transported path frame into this plane amplified its torsion near steep bends, creating tight turns.
    vec3 reference=abs(axis.y)<0.95?vec3(0,1,0):vec3(0,0,1);
    vec3 side=cloth?reference:hermite(guardBefore.side.xyz,left.side.xyz,right.side.xyz,guardAfter.side.xyz,u);
    side-=axis*dot(side,axis);
    if(dot(side,side)<1e-12) return false;
    side=normalize(side);
    vec4 weights=clothWeights(u);
    float twist=originTwist+(cloth?dot(weights,vec4(guardBefore.q.y,left.q.y,right.q.y,guardAfter.q.y))
                                 :monotone(guardBefore.q.y,left.q.y,right.q.y,guardAfter.q.y,u));
    side=cos(twist)*side+sin(twist)*cross(axis,side);
    float width=cloth?dot(weights,vec4(guardBefore.p.w,left.p.w,right.p.w,guardAfter.p.w))
                      :clamp(monotone(guardBefore.p.w,left.p.w,right.p.w,guardAfter.p.w,u),
                      min(left.p.w,right.p.w),max(left.p.w,right.p.w));
    lo=at-width*side; hi=at+width*side;
    normal=normalize(cross(tangent,side));
    return !all(equal(lo,hi));
}
// Floor contact: where the sheet would pass below the floor it deforms along it, like cloth settling. Height is eased
// (softplus) onto the floor plus a small gap: a smooth, strictly increasing map of y alone, so the sheet can never
// fold over itself or crease, and points clear of the floor keep their shape. A sideways spread was rejected: it
// folded the sheet at its centre into sharp corners. Softness 0 is off.
uniform vec3 uFloorContact;  // floor height (packet-local y), gap, softness
float floorEased(float y) {
    float low=uFloorContact.x+uFloorContact.y;
    float x=(y-low)/uFloorContact.z;
    return low+uFloorContact.z*(x>0.0?x+log(1.0+exp(-x)):log(1.0+exp(x)));
}
float floorSlope(float y) {  // d floorEased / dy
    return 1.0/(1.0+exp(-(y-uFloorContact.x-uFloorContact.y)/uFloorContact.z));
}
// With the floor's give the same map eases onto the yielding surface: the ribbon dips into the dent under it.
uniform vec3 uFloorGiveFrame;  // packet-local -> world: x, z offsets; Travel Direction sign (-1 mirrors x; 0: +1)
vec2 floorGiveWorld(vec3 p) {
    vec2 xz=p.xz+uFloorGiveFrame.xy;
    return vec2(uFloorGiveFrame.z<0.0?-xz.x:xz.x,xz.y);
}
float floorGiveSurface(vec3 p) {  // the yielding floor's height under a packet-local point, relative to the plane
    return -floorGiveDepth(floorGiveWorld(p));
}
vec3 floorContact(vec3 p) {
    if(uFloorContact.z>0.0 && uFloorGive.y>0.0) {
        float h=floorGiveSurface(p);
        return vec3(p.x,h+floorEased(p.y-h),p.z);
    }
    return uFloorContact.z>0.0?vec3(p.x,floorEased(p.y),p.z):p;
}
// Cloth curls as an arc with the same edges and the same rise as the bow, so it bends alike all the way across: a bow
// bends hardest along its middle and is all but straight beside it, and a deep one showed that as a ridge. The point (along
// the sheet's width, out of its plane) in half widths, q -1 to 1, and its slope in q.
vec2 clothCurl(float q, out vec2 slope) {
    float turn=2.0*atan(uSurface.x), radius=1.0/max(sin(turn),1e-3), angle=q*turn;
    slope=vec2(cos(angle),-sin(angle))*radius*turn;
    slope=mix(vec2(1.0,-2.0*uSurface.x*q),slope,uSurface.z);
    return mix(vec2(q,uSurface.x*(1.0-q*q)),vec2(sin(angle),cos(angle)-cos(turn))*radius,uSurface.z);
}
bool clothCurls() { return uSurface.z>0.0 && uSurface.x>1e-3; }
bool sheetBows() { return uSurface.x>1e-3; }     // cloth or light: it has folds to round off
// How far a surface at p faces the picture (below 0: its back): 0 exactly where it is drawn edge-on. The line of sight is
// the direction the drawn point does not move along; the axial projection bends it well away from the eye's own ray.
float pictureSlant(mat4 mvp, vec3 p, vec3 n) {
    vec4 clip=mvp*vec4(p,1.0);
    float rest=mvp[0][3]*p.x+mvp[1][3]*AXIAL_REST.x+mvp[2][3]*AXIAL_REST.y+mvp[3][3];
    if(clip.w<=1e-4 || rest<=1e-4) return 1.0;
    vec3 right=vec3(mvp[0][0],mvp[1][0],mvp[2][0]), up=vec3(mvp[0][1],mvp[1][1],mvp[2][1]), deep=vec3(mvp[0][3],mvp[1][3],mvp[2][3]);
    float ratio=clip.w/rest;
    bool axial=ratio>AXIAL_LEAST && ratio<AXIAL_MOST;
    vec3 sight=cross(axial?right-clip.x/rest*vec3(deep.x,0.0,0.0):right-clip.x/clip.w*deep,up-clip.y/clip.w*deep);
    return (dot(sight,deep)>0.0?-1.0:1.0)*dot(n,sight)/max(length(sight),1e-9);
}
// The curl's radius in pixels there: an arc over a chord of twice `halfWidth`, rising uSurface.x half-widths.
float foldPixels(mat4 mvp, vec3 p, float halfWidth, vec2 viewport) {
    float w=max((mvp*vec4(p,1.0)).w,1e-4), rise=max(uSurface.x,1e-3);
    return halfWidth*(1.0+rise*rise)/(2.0*rise)*0.5*viewport.y*length(vec3(mvp[0][1],mvp[1][1],mvp[2][1]))/w;
}
// A bowed sheet of light: how far its section stands from the ribbon's own line in the picture, square to it, is a parabola
// of q (-1..1 across): x times q less y times q squared, in pixels. The two say where it folds and how far any point lies
// inside its outline (ribbonEdges); z: q itself, read inside its own triangle: past a sliver's edge behind the fold it ran on
// and left single bright pixels along the outline. (By height alone a ribbon seen from the side had its fold a sixth of its
// width off, a dark lane along it.) Its light ends in a soft foot of up to two pixels: `outlineShift` (clip units)
// draws the section LIGHT_OUTSIDE pixels wider on either side, folds too, so what shows of it ends where the sheet does.
const float LIGHT_OUTSIDE=1.0;
vec2 outlineShift=vec2(0.0);
vec3 bowOutline(mat4 mvp, vec3 p, vec3 along, vec3 side, vec3 bow, float halfWidth, float q, vec2 viewport) {
    vec4 clip=mvp*vec4(p,1.0);
    float rest=mvp[0][3]*p.x+mvp[1][3]*AXIAL_REST.x+mvp[2][3]*AXIAL_REST.y+mvp[3][3];
    if(clip.w<=1e-4 || rest<=1e-4) return vec3(1e3,0.0,q);
    vec3 right=vec3(mvp[0][0],mvp[1][0],mvp[2][0]), up=vec3(mvp[0][1],mvp[1][1],mvp[2][1]), deep=vec3(mvp[0][3],mvp[1][3],mvp[2][3]);
    float ratio=clip.w/rest;
    right=ratio>AXIAL_LEAST && ratio<AXIAL_MOST?(right-clip.x/rest*vec3(deep.x,0.0,0.0))*ratio:right-clip.x/clip.w*deep;
    right*=0.5*viewport.x/clip.w; up=(up-clip.y/clip.w*deep)*0.5*viewport.y/clip.w;     // pixels a unit
    vec2 run=vec2(dot(along,right),dot(along,up));
    run/=max(length(run),1e-9);
    vec3 off=halfWidth*(up*run.x-right*run.y);
    float rise=dot(side,off), bend=uSurface.x*dot(bow,off);
    float low=-abs(rise)-bend, high=abs(rise)-bend;           // its two cut edges, and the fold if there is one
    if(abs(rise)<2.0*abs(bend)) { float fold=0.25*rise*rise/bend; low=min(low,fold); high=max(high,fold); }
    float tall=max(high-low,1e-3), out_=LIGHT_OUTSIDE*(2.0*(q*(rise-bend*q)-low)/tall-1.0);
    outlineShift=vec2(-run.y,run.x)*out_*2.0*clip.w/viewport;
    return vec3(vec2(rise,bend)*(1.0+2.0*LIGHT_OUTSIDE/tall),q);
}
vec3 surfacePoint(vec3 low, vec3 high, vec3 normal, float across) {
    vec3 side=normalize(high-low);
    vec3 bow=dot(uSweepAxis,uSweepAxis)>0.5?cross(uSweepAxis,side):normal;
    float q=2.0*across-1.0;
    if(clothCurls()) {
        vec2 slope, curl=clothCurl(q,slope);
        return floorContact(0.5*(low+high)+0.5*length(high-low)*(curl.x*side+curl.y*bow));
    }
    return floorContact(mix(low,high,across)+bow*0.5*length(high-low)*uSurface.x*(1.0-q*q));
}
"""

RIBBON_VERTEX = ("#version 460 core\n" + SRPSS_TARGET_CLIP_VERTEX_GLSL + _RIBBON_SURFACE_GLSL + """
struct Ribbon { vec4 meta; vec4 extra; vec4 colourA; vec4 colourB; Knot knots[MAX_KNOTS]; };
layout(std430, binding=0) readonly buffer Paths { Ribbon paths[]; };
uniform mat4 uMvp;
uniform vec2 uViewport;     // pixels; with uRim.w (minimum on-screen width) zero, no widening
uniform vec2 u_target_px;   // the drawn target's pixels (the native core's member; srpssTargetClip)
uniform vec4 uRim;
uniform vec3 uEye;
out vec3 vWorld;
out vec3 vNormal;
out float vPhase;
out float vAcross;
out float vEmission;
out float vLocal;
out float vCoverage;
out float vExpanded;
out float vFaceScale;
centroid out vec3 vFacing;   // cloth: the same, never read past its own triangle; its curl's radius in pixels. Light: bowOutline
flat out vec4 vColour;
flat out vec4 vColourB;
out vec4 vTint;
// Chronological knot i lives in ring slot (start+i)%capacity; a stateless packet has start 0.
int ringStart, ringCapacity;
Knot knotAt(int owner, int i) { return paths[owner].knots[(ringStart+i)%ringCapacity]; }
void main() {
    int owner=gl_InstanceID;
    ringCapacity=clamp(int(paths[owner].extra.z),1,MAX_KNOTS);
    ringStart=clamp(int(paths[owner].extra.y),0,ringCapacity-1);
    int count=clamp(int(paths[owner].meta.x),0,ringCapacity);
    int divisions=clamp(int(paths[owner].meta.y),1,clothCurls()?CLOTH_STATIONS:(sheetBows()?BOW_STATIONS:8));
    int crossDiv=max(int(uSurface.y),1);
    int vertexId=gl_VertexID;
    int interval=vertexId/(6*crossDiv), corner=vertexId%6;
    int acrossStrip=(vertexId/6)%crossDiv;
    int segment=interval/divisions;
    gl_Position=vec4(2,2,2,1); vWorld=vec3(0); vNormal=vec3(0,0,1); vPhase=0; vAcross=0; vEmission=0;
    vColour=vec4(0); vColourB=vec4(0); vTint=vec4(0);
    if(segment>=count-1) return;
    Knot left=knotAt(owner,segment), right=knotAt(owner,segment+1);
    // q.w marks a knot that starts a new strip (ring break/reseed): nothing joins into it.
    if(left.q.z<0.5 || right.q.z<0.5 || right.q.w>0.5 || all(equal(left.p.xyz,right.p.xyz))) return;
    // Independent triangles: L0 L1 R0, R0 L1 R1. No bridge across invalid intervals.
    bool next=corner==1 || corner>=4;
    bool highAcross=corner==2 || corner==3 || corner==5;
    float acrossFraction=float(acrossStrip+(highAcross?1:0))/float(crossDiv);
    float signWidth=acrossFraction*2.0-1.0;
    float u=float(interval%divisions+(next?1:0))/float(divisions);
    vec3 b=left.p.xyz,c=right.p.xyz;
    Knot before=knotAt(owner,max(segment-1,0)), after=knotAt(owner,min(segment+2,count-1));
    vec3 a=segment>0?before.p.xyz:2*b-c;
    vec3 d=segment+2<count?after.p.xyz:2*c-b;
    // Invalid guard knots must not pull an otherwise valid interval across a gap.
    bool joinsBefore=segment>0 && before.q.z>0.5 && left.q.w<0.5;
    bool joinsAfter=segment+2<count && after.q.z>0.5 && after.q.w<0.5;
    if(segment>0 && !joinsBefore) a=2*b-c;
    if(segment+2<count && !joinsAfter) d=2*c-b;
    guardBefore=joinsBefore?before:left;
    guardAfter=joinsAfter?after:right;
    float u0=float(interval%divisions)/float(divisions), u1=float(interval%divisions+1)/float(divisions);
    vec3 l0,r0,l1,r1,n0,n1,t0,t1;
    // Both endpoints must admit before ANY corner is emitted; partial rejection
    // would stretch the surviving triangle towards the offscreen sentinel.
    if(!station(a,b,c,d,left,right,paths[owner].extra.x,u0,l0,r0,n0,t0) ||
       !station(a,b,c,d,left,right,paths[owner].extra.x,u1,l1,r1,n1,t1)) return;
    vec3 low=next?l1:l0, high=next?r1:r0;
    vec3 side=normalize(high-low), normal=next?n1:n0;
    float halfWidth=0.5*length(high-low);
    // A bowed cross section remains a smooth sheet through an edge-on fold instead of pinching to a flat line.
    // Edges are unchanged; the surface and its analytic cross derivative are continuous across all strips.
    vec3 bow=dot(uSweepAxis,uSweepAxis)>0.5?cross(uSweepAxis,side):normal;
    vWorld=surfacePoint(low,high,normal,acrossFraction);
    // Differentiate the actual swept surface, including width, twist and camber changes along its length.
    // Centreline tangents alone give incorrect grazing light on a twisting sheet. Both samples are local to
    // this interval, so breaks never enter the derivative; shared knot slopes make the one-sided limits agree.
    vec3 lm,hm,nm,tm,lp,hp,np,tp;
    if(!station(a,b,c,d,left,right,paths[owner].extra.x,max(0.0,u-0.002),lm,hm,nm,tm) ||
       !station(a,b,c,d,left,right,paths[owner].extra.x,min(1.0,u+0.002),lp,hp,np,tp)) return;
    vec3 along=surfacePoint(lp,hp,np,acrossFraction)-surfacePoint(lm,hm,nm,acrossFraction);
    vec3 acrossSlope=side-2.0*uSurface.x*signWidth*bow;
    // The floor contact squashes height: the across derivative's y scales with the eased height's slope.
    vec3 unsquashed=mix(low,high,acrossFraction)+bow*0.5*length(high-low)*uSurface.x*(1.0-signWidth*signWidth);
    if(clothCurls()) {
        vec2 slope, curl=clothCurl(signWidth,slope);
        acrossSlope=slope.x*side+slope.y*bow;
        unsquashed=0.5*(low+high)+0.5*length(high-low)*(curl.x*side+curl.y*bow);
    }
    if(uFloorContact.z>0.0 && uFloorGive.y>0.0) {
        // Eased onto the yielding surface h(x,z): y' = h + E(y-h), so dy'/da = E'(y-h)(dy/da-dh/da)+dh/da.
        float h=floorGiveSurface(unsquashed);
        vec2 slope=floorGiveGradient(floorGiveWorld(unsquashed));
        if(uFloorGiveFrame.z<0.0) slope.x=-slope.x;  // d world x / d local x
        float dh=-dot(slope,acrossSlope.xz);
        float s=floorSlope(unsquashed.y-h);
        acrossSlope.y=s*(acrossSlope.y-dh)+dh;
    } else if(uFloorContact.z>0.0) acrossSlope.y*=floorSlope(unsquashed.y);
    vNormal=normalize(cross(along,acrossSlope));
    vAcross=acrossFraction;
    vEmission=monotone(guardBefore.side.w,left.side.w,right.side.w,guardAfter.side.w,u);
    vLocal=mix(left.q.x,right.q.x,u);
    vPhase=paths[owner].meta.z+mix(left.q.x,right.q.x,u)/paths[owner].meta.w;
    vColour=paths[owner].colourA;
    vColourB=vec4(paths[owner].colourB.rgb,float(owner));
    vTint=mix(left.tint,right.tint,u);
    // A curled sheet is never widened: the value then says how far it faces the picture (weaveFade).
    vCoverage=1.0; vExpanded=0.0; vFaceScale=clothCurls()?pictureSlant(uMvp,vWorld,vNormal):1.0;
    vFacing=clothCurls()?vec3(vFaceScale,foldPixels(uMvp,vWorld,halfWidth,uViewport),1.0)
           :(sheetBows()?bowOutline(uMvp,vWorld,along,side,bow,halfWidth,signWidth,uViewport):vec3(1.0));
    gl_Position=srpssTargetClip(axialClip(uMvp,vWorld)+vec4(outlineShift,0.0,0.0),uViewport,u_target_px);
    // An edge-on sheet projects narrower than a pixel and MSAA catches it in dashes. Keep at least uRim.w pixels
    // across the screen-space tangent. Light per unit length must stay that of the real sheet through the fold:
    // the fragment's path-length gain becomes (face-on width)/(drawn width), which equals 1/|N.V| where widening
    // starts, so the two meet continuously (a capped gain times shrinking coverage went dark at the fold).
    float minimum=uSurface.x>0.0?0.0:uRim.w;
    if(minimum>0.0) {
        vec3 lo=next?l1:l0, hi=next?r1:r0;
        vec4 clo=axialClip(uMvp,lo), chi=axialClip(uMvp,hi),
             cc=axialClip(uMvp,(lo+hi)*0.5);
        vec2 half_=0.5*uViewport;
        float drawn=length((chi.xy/chi.w-clo.xy/clo.w)*half_);
        vec4 ca=axialClip(uMvp,(l0+r0)*0.5), cb=axialClip(uMvp,(l1+r1)*0.5);
        vec2 along=(cb.xy/cb.w-ca.xy/ca.w)*half_;
        if(drawn<minimum && dot(along,along)>1e-8) {
            vec3 middle=(lo+hi)*0.5;
            vec3 view=normalize(middle-uEye);
            // Orient the widened edges by the sheet's facing, sign(N.V), computed in world space: it flips once
            // where the sheet turns over. The sign of the projected width is numerical noise along a long
            // near-edge-on stretch, and each flip drew a bow-tie (the fold broke into a gap). In screen space
            // the projected across direction is -sign(N.V) times the tangent's left normal.
            vec2 perp=normalize(vec2(-along.y,along.x))*(dot(next?n1:n0,view)>0.0?-1.0:1.0);
            vec2 centre=cc.xy/cc.w*half_+perp*signWidth*0.5*minimum;
            gl_Position=srpssTargetClip(vec4(centre/half_*cc.w,cc.z,cc.w),uViewport,u_target_px);
            vCoverage=max(drawn,1e-3)/minimum;
            vec3 across=cross(view,(l1+r1)*0.5-(l0+r0)*0.5);
            if(dot(across,across)>1e-24) {
                across=normalize(across)*0.5*length(hi-lo);
                vec4 fa=axialClip(uMvp,middle+across),
                     fb=axialClip(uMvp,middle-across);
                vFaceScale=length((fa.xy/fa.w-fb.xy/fb.w)*half_)/minimum;
                vExpanded=1.0;
            }
        }
    }
}
""").replace('MAX_KNOTS', str(MAX_PATH_SAMPLES))

# A separate opt-in vertex variant leaves every finite primitive consumer's
# program, geometry, uniform traffic and draw count unchanged.
from rendering.gl_programs.ribbon_continuation import CONTINUATION_GLSL

_CONTINUATION_VERTEX = """
// One draw (N5.4): the culled body, then the before and the after extension, as consecutive vertex ranges (the native
// core's draw is a count from vertex 0, D15 point 6; one pass where three draws were). Each part's vertex count and its
// first vertex in the culled strip, and each extension's packet-local min/max x, subdivisions and side (-1, +1).
// The ranges are whole numbers held as floats (exact below 2^24): the native core fills a vec4 from the record, an
// int vector only under a range rule its schema gives scalars alone.
uniform vec4 uDrawCounts;
uniform vec4 uDrawBases;
uniform vec4 uContinuationBefore;
uniform vec4 uContinuationAfter;
int drawnVertex;
vec4 drawnContinuation;  // the body's 0: no continuation
void continuationMain(int owner,int crossDiv);
bool continuationAnchored(int owner);
int continuationAnchorKnot(int owner,bool before);
"""
_CONTINUATION_MAIN = """
vec3 continuedSurface(int owner,float x,float across) {
    vec4 f=continuationField(owner,x);
    vec3 centre=vec3(x,f.xy);
    float angle=paths[owner].extra.x+f.w;
    vec3 side=vec3(0,cos(angle),sin(angle));
    return surfacePoint(centre-f.z*side,centre+f.z*side,cross(vec3(1,0,0),side),across);
}
void continuationMain(int owner,int crossDiv) {
    int last=int(paths[owner].meta.x)-1;
    bool before=drawnContinuation.w<0.0;
    float edgeX=continuationAnchor(owner,before);
    float limit=before?drawnContinuation.x:drawnContinuation.y;
    if((before && limit>=edgeX) || (!before && limit<=edgeX))return;
    int vertexId=drawnVertex;
    int interval=vertexId/(6*crossDiv),corner=vertexId%6;
    int strip=(vertexId/6)%crossDiv;
    bool next=corner==1 || corner>=4,highAcross=corner==2 || corner==3 || corner==5;
    float across=float(strip+(highAcross?1:0))/float(crossDiv);
    float t=float(interval+(next?1:0))/drawnContinuation.z;
    // Cluster stations at the C2 join without moving any world-space point.
    float x=mix(edgeX,limit,t*t);
    vec4 f=continuationField(owner,x);
    vWorld=continuedSurface(owner,x,across);
    vec3 along=continuedSurface(owner,x+0.001,across)-continuedSurface(owner,x-0.001,across);
    vec3 across_=continuedSurface(owner,x,across+0.001)-continuedSurface(owner,x,across-0.001);
    vNormal=normalize(cross(along,across_));
    // Local time, emission and tint continue from the anchor segment (phase-weighted, so they never step either).
    int i=continuationAnchored(owner)?continuationAnchorKnot(owner,before):(before?0:last-1);
    Knot k0=continuationControl(owner,i),k1=continuationControl(owner,i+1);
    float share=continuationAnchored(owner)?clamp(paths[owner].extra.w,0.0,1.0):(before?0.0:1.0);
    vAcross=across;vEmission=mix(k0.side.w,k1.side.w,share);
    vLocal=k0.q.x+(x-k0.p.x)*(k1.q.x-k0.q.x)/(k1.p.x-k0.p.x);
    vPhase=paths[owner].meta.z+vLocal/paths[owner].meta.w;
    vColour=paths[owner].colourA;vColourB=vec4(paths[owner].colourB.rgb,float(owner));vTint=mix(k0.tint,k1.tint,share);
    vCoverage=1.0;vExpanded=0.0;vFaceScale=clothCurls()?pictureSlant(uMvp,vWorld,vNormal):1.0;
    float angle=paths[owner].extra.x+f.w;
    vec3 side=vec3(0,cos(angle),sin(angle));
    vFacing=clothCurls()?vec3(vFaceScale,foldPixels(uMvp,vWorld,f.z,uViewport),1.0)
           :(sheetBows()?bowOutline(uMvp,vWorld,along,side,cross(vec3(1,0,0),side),f.z,2.0*across-1.0,uViewport):vec3(1.0));
    gl_Position=srpssTargetClip(axialClip(uMvp,vWorld)+vec4(outlineShift,0.0,0.0),uViewport,u_target_px);
}
"""
# The main strip draws only the anchored history [tail anchor, head anchor]; the continuation draws the rest.
_ANCHORED_STRIP = """
    if(continuationAnchored(owner)) {
        int tailKnot=continuationAnchorKnot(owner,true),headKnot=continuationAnchorKnot(owner,false);
        if(segment<tailKnot || segment>headKnot) return;
        float share=clamp(paths[owner].extra.w,0.0,1.0);
        float low=segment==tailKnot?share:0.0,high=segment==headKnot?share:1.0;
        if(high<=low) return;
        u0=mix(low,high,u0);u1=mix(low,high,u1);u=mix(low,high,u);
    }
"""
_DRAWN_PART = """
    int drawn=gl_VertexID;
    ivec4 drawCounts=ivec4(uDrawCounts), drawBases=ivec4(uDrawBases);
    int part=drawn<drawCounts.x?0:(drawn<drawCounts.x+drawCounts.y?1:2);
    drawnVertex=drawn-(part==0?0:(part==1?drawCounts.x:drawCounts.x+drawCounts.y))+drawBases[part];
    drawnContinuation=part==0?vec4(0.0):(part==1?uContinuationBefore:uContinuationAfter);
"""
RIBBON_CONTINUOUS_VERTEX = (RIBBON_VERTEX.replace('void main() {', _CONTINUATION_VERTEX+'\nvoid main() {'+_DRAWN_PART,1)
    .replace('    int vertexId=gl_VertexID;\n    int interval=vertexId/(6*crossDiv), corner=vertexId%6;',
             '    int vertexId=drawnVertex;\n    int interval=vertexId/(6*crossDiv), corner=vertexId%6;',1)
    .replace('if(segment>=count-1) return;',
             'if(drawnContinuation.w!=0.0) { continuationMain(owner,crossDiv); return; }\n    if(segment>=count-1) return;',1)
    .replace('    vec3 l0,r0,l1,r1,n0,n1,t0,t1;\n',_ANCHORED_STRIP+'    vec3 l0,r0,l1,r1,n0,n1,t0,t1;\n',1)
    +CONTINUATION_GLSL+_CONTINUATION_MAIN)

# The ribbon in the key light's view (N4.h, Shadow Theatre): the same cloth, stood where the camera sees it (the axial
# projection draws a point beside its true place toward the frame's sides, and a shadow has to meet the ribbon there),
# drawn into the light map: how much light each sheet stops and how high it stands. The world's floor is y 0.
_SHADOW_POSITION = "gl_Position=shadowPosition(vWorld);"
_CAMERA_POSITION = "gl_Position=srpssTargetClip(axialClip(uMvp,vWorld)+vec4(outlineShift,0.0,0.0),uViewport,u_target_px);"
_SHADOW_VERTEX_HEAD = """
uniform mat4 uShadowLight;  // world to the light map
uniform vec4 uShadow;       // light one sheet stops, the history's side (-1: mirrored), densest path through a sheet,
                            // texels an edge widens a unit of its height
uniform vec3 uMistOrigin;   // packet-local -> the history axis's world
out float vHeight;
""" + LIGHT_VIEW_GLSL + """
// A sheet standing edge-on to the light still has the thickness of its strands: drawn with none, its shadow tore open
// wherever it turned over. What to move its two edges apart by (times -1 and 1) so it is never narrower than that.
const float SHEET_THICKNESS=0.05;
vec3 shadowThickness(vec3 low, vec3 high, vec3 along) {
    vec3 forward=normalize(vec3(uShadowLight[0][2]*uShadow.y,uShadowLight[1][2],uShadowLight[2][2]));
    vec3 open=high-low;
    open-=forward*dot(open,forward);
    vec3 apart=cross(forward,along);
    float shown=length(open), square=dot(apart,apart);
    if(shown>=SHEET_THICKNESS || square<1e-12) return vec3(0.0);
    return apart*(inversesqrt(square)*0.5*(SHEET_THICKNESS-shown)*(dot(open,apart)<0.0?-1.0:1.0));
}
vec4 shadowPosition(vec3 p) {
    vec4 plain=uMvp*vec4(p,1.0);
    if(plain.w>0.0) {
        float seen=axialClip(uMvp,p).x/plain.w, along=uMvp[0][0]-seen*uMvp[0][3];
        if(abs(along)>1e-6) p.x+=(seen*plain.w-plain.x)/along;
    }
    vec3 world=p+uMistOrigin;
    world.x*=uShadow.y;
    vHeight=max(world.y,0.0);
    return lightClip(vec3(lightPlace(uShadowLight,world).xy,0.5));
}
"""
RIBBON_SHADOW_VERTEX = RIBBON_CONTINUOUS_VERTEX
for _old, _new, _count in ((_CAMERA_POSITION, _SHADOW_POSITION, 2),
                           ("float minimum=uSurface.x>0.0?0.0:uRim.w;",
                            "const float minimum=0.0;\n    gl_Position=shadowPosition(vWorld+shadowThickness(low,high,next?t1:t0)"
                            "*signWidth);", 1),
                           ("out vec3 vWorld;\n", _SHADOW_VERTEX_HEAD + "out vec3 vWorld;\n", 1),
                           ("    gl_Position=vec4(2,2,2,1); vWorld=vec3(0);",
                            "    vHeight=0.0;\n    gl_Position=vec4(2,2,2,1); vWorld=vec3(0);", 1)):
    if RIBBON_SHADOW_VERTEX.count(_old) != _count:
        raise RuntimeError(f"the ribbon's vertex text holds {_old!r} {_count} time(s)")
    RIBBON_SHADOW_VERTEX = RIBBON_SHADOW_VERTEX.replace(_old, _new)

# Sparks attached to the ribbon's history (no state, no CPU per tick): every knot owns a few spark slots; tangent.w
# is the share alive (the highs when the knot was admitted). A spark is born on the ribbon between its knot and the
# next, then drifts off along a hashed direction as it ages on the ribbon's own clock, fading over its lifetime. Its
# identity hashes the knot's absolute coordinate (stable across rebases) with integers: a sine hash of an interpolated
# or large float is not stable (3D foundation lessons).
RIBBON_SPARK_VERTEX = ("#version 460 core\n" + _RIBBON_SURFACE_GLSL + """
struct Ribbon { vec4 meta; vec4 extra; vec4 colourA; vec4 colourB; Knot knots[MAX_KNOTS]; };
layout(std430, binding=0) readonly buffer Paths { Ribbon paths[]; };
uniform mat4 uMvp;
uniform vec4 uSpark;       // slots per knot, lifetime (s), drift speed (units/s), rise bias
uniform vec4 uSparkLook;   // smallest size (px), largest size (px), light, twinkle (Hz)
uniform vec2 uSparkClock;  // local now (s), absolute coordinate origin mod 1000 (stable identity)
out vec3 vWorld;
out float vBright;
flat out vec3 vColour;
int ringStart, ringCapacity;
Knot knotAt(int owner, int i) { return paths[owner].knots[(ringStart+i)%ringCapacity]; }
uint mixBits(uint x) { x^=x>>16; x*=0x7feb352dU; x^=x>>15; x*=0x846ca68bU; x^=x>>16; return x; }
float unit(uint x) { return float(mixBits(x)&0xffffffU)/16777216.0; }
void main() {
    int owner=gl_InstanceID;
    ringCapacity=clamp(int(paths[owner].extra.z),1,MAX_KNOTS);
    ringStart=clamp(int(paths[owner].extra.y),0,ringCapacity-1);
    int count=clamp(int(paths[owner].meta.x),0,ringCapacity);
    int perKnot=max(int(uSpark.x),1);
    int index=gl_VertexID/perKnot, slot=gl_VertexID%perKnot;
    gl_Position=vec4(2.0,2.0,2.0,1.0); gl_PointSize=0.0; vBright=0.0; vWorld=vec3(0.0); vColour=vec3(0.0);
    if(index>=count-1) return;
    Knot k=knotAt(owner,index), n=knotAt(owner,index+1);
    if(k.q.z<0.5 || n.q.z<0.5 || n.q.w>0.5 || k.tangent.w<=0.0) return;
    // Each slot re-emits in staggered cycles for as long as its knot lives: knots are born at the head, far off
    // view, so sparks tied to the knot's birth died before the ribbon carried them into the hall.
    uint key=uint(floor(mod(k.q.x+uSparkClock.y,1000.0)*256.0+0.5));
    uint base=mixBits(key*747796405U+uint(slot)*2891336453U+uint(owner)*104729U);
    float cycle=uSpark.y*1.6;
    float since=uSparkClock.x-k.q.x+unit(base)*cycle;
    if(since<0.0) return;
    float generation=floor(since/cycle);
    float age=since-generation*cycle;
    if(age>uSpark.y) return;
    uint seed=mixBits(base+uint(generation)*2246822519U);
    float r1=unit(seed), r2=unit(seed+1U), r3=unit(seed+2U), r4=unit(seed+3U), r5=unit(seed+4U), r6=unit(seed+5U);
    if(r1>k.tangent.w) return;                       // the knot's sparkle is the share of its slots alive
    Knot before=knotAt(owner,max(index-1,0)), after=knotAt(owner,min(index+2,count-1));
    bool joinsBefore=index>0 && before.q.z>0.5 && k.q.w<0.5;
    bool joinsAfter=index+2<count && after.q.z>0.5 && after.q.w<0.5;
    guardBefore=joinsBefore?before:k;
    guardAfter=joinsAfter?after:n;
    vec3 a=joinsBefore?before.p.xyz:2.0*k.p.xyz-n.p.xyz;
    vec3 d=joinsAfter?after.p.xyz:2.0*n.p.xyz-k.p.xyz;
    vec3 lo,hi,normal,tangent;
    if(!station(a,k.p.xyz,n.p.xyz,d,k,n,paths[owner].extra.x,r3,lo,hi,normal,tangent)) return;
    vec3 birth=surfacePoint(lo,hi,normal,r2);
    vec3 direction=normalize(vec3(r4-0.5,r5-0.5+uSpark.w,r6-0.5)+vec3(1e-4));
    vec3 position=birth+direction*uSpark.z*(0.25+r1)*age/(1.0+0.5*age);
    if(uFloorContact.z>0.0 && uFloorGive.y>0.0) position=floorContact(position);
    else if(uFloorContact.z>0.0) position.y=floorEased(position.y);
    float life=age/uSpark.y;
    float fade=smoothstep(0.0,0.06,life)*(1.0-smoothstep(0.55,1.0,life));
    float twinkle=0.55+0.45*sin(6.2831853*(uSparkLook.w*age+r2));
    vBright=uSparkLook.z*fade*twinkle*(0.35+0.65*r5)*mix(k.side.w,n.side.w,r3);
    gl_PointSize=mix(uSparkLook.x,uSparkLook.y,r6*r6);
    vec4 tint=mix(k.tint,n.tint,r3);
    vColour=mix(mix(paths[owner].colourA.rgb,paths[owner].colourB.rgb,r2),tint.rgb,clamp(tint.a,0.0,1.0));
    vWorld=position;
    gl_Position=axialClip(uMvp,position);
}
""").replace('MAX_KNOTS', str(MAX_PATH_SAMPLES))

# Free strands: liquid filaments that peel off a sheet and flow with its history. Each is attached at its first knot
# and leaves the surface along a smooth curve (offset zero and flat at the attachment, growing with distance along
# it and with the knot's age), wobbles gently, tapers to a free tip and carries droplet beads. Every term is a smooth
# function of (stray coordinate, knot age), so no setting can kink one. The knot's sparkle gates how many live.
RIBBON_STRAY_VERTEX = ("#version 460 core\n" + SRPSS_TARGET_CLIP_VERTEX_GLSL + _RIBBON_SURFACE_GLSL + """
uniform int uVertexBase;  // the draw's first vertex (N5.4)
struct Ribbon { vec4 meta; vec4 extra; vec4 colourA; vec4 colourB; Knot knots[MAX_KNOTS]; };
layout(std430, binding=0) readonly buffer Paths { Ribbon paths[]; };
uniform mat4 uMvp;
uniform vec2 uViewport;
uniform vec2 u_target_px;
uniform vec4 uStray;       // strays per knot, length (knots), reach (world units), chance
uniform vec4 uStrayLook;   // width (px), light, beads per stray, peel time (s)
uniform vec2 uStrayClock;  // local now (s), absolute coordinate origin mod 1000 (stable identity)
uniform float uStrayAdmission;
out vec3 vWorld;
out float vAlong;
out float vAcross;
out float vBright;
out float vSeed;
flat out vec3 vColour;
const int STRAY_SEGMENTS=24;
int ringStart, ringCapacity, ringCount;
Knot knotAt(int owner, int i) { return paths[owner].knots[(ringStart+i)%ringCapacity]; }
uint mixBits(uint x) { x^=x>>16; x*=0x7feb352dU; x^=x>>15; x*=0x846ca68bU; x^=x>>16; return x; }
float unit(uint x) { return float(mixBits(x)&0xffffffU)/16777216.0; }
// The sheet point at fractional knot coordinate kp and across fraction, with its across and normal directions.
bool sheetAt(int owner, float kp, float across, out vec3 p, out vec3 side, out vec3 normal) {
    int segment=int(floor(kp));
    float u=kp-float(segment);
    if(segment<0 || segment>=ringCount-1) return false;
    Knot left=knotAt(owner,segment), right=knotAt(owner,segment+1);
    if(left.q.z<0.5 || right.q.z<0.5 || right.q.w>0.5) return false;
    Knot before=knotAt(owner,max(segment-1,0)), after=knotAt(owner,min(segment+2,ringCount-1));
    bool joinsBefore=segment>0 && before.q.z>0.5 && left.q.w<0.5;
    bool joinsAfter=segment+2<ringCount && after.q.z>0.5 && after.q.w<0.5;
    guardBefore=joinsBefore?before:left;
    guardAfter=joinsAfter?after:right;
    vec3 a=joinsBefore?before.p.xyz:2.0*left.p.xyz-right.p.xyz;
    vec3 d=joinsAfter?after.p.xyz:2.0*right.p.xyz-left.p.xyz;
    vec3 lo,hi,t;
    if(!station(a,left.p.xyz,right.p.xyz,d,left,right,paths[owner].extra.x,u,lo,hi,normal,t)) return false;
    p=surfacePoint(lo,hi,normal,across);
    side=normalize(hi-lo);
    return true;
}
vec3 strayPoint(vec3 p, vec3 side, vec3 normal, float s, float peel, float theta, float wobble) {
    float leave=s*s*(3.0-2.0*s);  // zero and flat at the attachment
    // The leaving direction turns along the stray (a curl, like a splash leaving the crest), smoothly in s.
    float curl=theta+(wobble-0.5)*4.0*s;
    vec3 away=normalize(normal*cos(curl)+side*sin(curl));
    vec3 q=p+away*uStray.z*peel*leave+side*uStray.z*0.25*peel*leave*sin(6.2831853*(1.2*s+wobble));
    return floorContact(q);
}
void main() {
    int owner=gl_InstanceID;
    ringCapacity=clamp(int(paths[owner].extra.z),1,MAX_KNOTS);
    ringStart=clamp(int(paths[owner].extra.y),0,ringCapacity-1);
    ringCount=clamp(int(paths[owner].meta.x),0,ringCapacity);
    int perKnot=max(int(uStray.x),1);
    int vertexId=gl_VertexID+uVertexBase;   // the draw counts from vertex 0 (N5.4), its first vertex a member
    int stray=vertexId/(6*STRAY_SEGMENTS), corner=vertexId%6, segment=(vertexId/6)%STRAY_SEGMENTS;
    int index=stray/perKnot, slot=stray%perKnot;
    gl_Position=vec4(2.0,2.0,2.0,1.0); vWorld=vec3(0.0); vAlong=0.0; vAcross=0.0; vBright=0.0; vSeed=0.0;
    vColour=vec3(0.0);
    float length_=max(uStray.y,1.0);
    if(index+int(ceil(length_))>=ringCount) return;
    Knot k=knotAt(owner,index);
    if(k.q.z<0.5) return;
    uint key=uint(floor(mod(k.q.x+uStrayClock.y,1000.0)*256.0+0.5));
    uint seed=mixBits(key*747796405U+uint(slot)*2891336453U+uint(owner)*104729U+17U);
    float r1=unit(seed), r2=unit(seed+1U), r3=unit(seed+2U), r4=unit(seed+3U), r5=unit(seed+4U);
    float gate=k.tangent.w*uStray.w;
    float admission=uStrayAdmission>0.0?smoothstep(r1,r1+uStrayAdmission*max(gate,1e-4),gate):step(r1,gate);
    if(admission<=0.0) return;
    bool next=corner==1 || corner>=4;
    bool outer=corner==2 || corner==3 || corner==5;
    float s=float(segment+(next?1:0))/float(STRAY_SEGMENTS);
    float ds=1.0/float(STRAY_SEGMENTS);
    // Strays grow out of a rim line, exactly on it (the bow is zero at the edges), so each emerges from a line
    // instead of starting in mid-air.
    float across=r2<0.5?0.0:1.0;
    float theta=(r4-0.5)*2.4+(r2<0.5?-0.6:0.6);
    float age=max(uStrayClock.x-k.q.x,0.0);
    float peel=admission*(0.35+0.65*r5)*(1.0-exp(-age/max(uStrayLook.w,1e-3)));
    float kp=float(index)+s*length_;
    float kq=float(index)+min(s+ds,1.0)*length_;
    float kr=float(index)+max(s-ds,0.0)*length_;
    vec3 p,side,normal,pq,sq,nq,pr,sr,nr;
    if(!sheetAt(owner,kp,across,p,side,normal) || !sheetAt(owner,kq,across,pq,sq,nq)
       || !sheetAt(owner,kr,across,pr,sr,nr)) return;
    vec3 here=strayPoint(p,side,normal,s,peel,theta,r3);
    vec3 ahead=strayPoint(pq,sq,nq,min(s+ds,1.0),peel,theta,r3);
    vec3 behind=strayPoint(pr,sr,nr,max(s-ds,0.0),peel,theta,r3);
    vec4 c=axialClip(uMvp,here), ca=axialClip(uMvp,ahead),
         cb=axialClip(uMvp,behind);
    vec2 half_=0.5*uViewport;
    vec2 along=(ca.xy/ca.w-cb.xy/cb.w)*half_;
    if(dot(along,along)<1e-10) return;
    vec2 perp=normalize(vec2(-along.y,along.x));
    // The droplet beads fill its width, the line's core stays narrow; the quad reaches to where its halo and the light it
    // shares with the pixels beside it are gone (cut off at the width, it lit whichever pixels it caught, in dots).
    float width=max(admission*uStrayLook.x*(1.0-0.6*s),1e-3), reach=1.8*width+0.7;
    vec2 offset=perp*(outer?1.0:-1.0)*reach;
    gl_Position=srpssTargetClip(vec4((c.xy/c.w*half_+offset)/half_*c.w,c.z,c.w),uViewport,u_target_px);
    vWorld=here;
    vAlong=s;
    vAcross=(outer?1.0:-1.0)*reach/width;
    vSeed=r4;
    float tip=1.0-smoothstep(0.75,1.0,s);
    // From nothing on the rim to full as it peels away: no visible start.
    float attach=smoothstep(0.0,0.25,s);
    vBright=admission*uStrayLook.y*k.side.w*tip*attach*(0.5+0.5*r5);
    vec3 own=mix(paths[owner].colourA.rgb,paths[owner].colourB.rgb,across);
    vColour=mix(own,k.tint.rgb,clamp(k.tint.a,0.0,1.0));
}
""").replace('MAX_KNOTS', str(MAX_PATH_SAMPLES))

# Opt-in logical cohorts hold admission/look and gently retire from tip to root.
STRAND_LIFE_GLSL = """
float strandRemaining(float age,vec4 life) {
    age=max(age,0.0);
    if(life.x<=0.0)return 0.0;
    float expiry=1.0-smoothstep(max(life.x-life.y,0.0),life.x,age);
    float restoration=mix(life.z,1.0,1.0-exp(-age/max(0.1,min(0.4,life.x*0.1))));
    return min(expiry,restoration);
}
float strandLifeCoverage(float remaining,float along) {
    // No moving cutoff: the tip loses light sooner while the root decays slowly through the whole fade.
    return pow(clamp(remaining,0.0,1.0),1.0+2.0*clamp(along,0.0,1.0));
}
"""
RIBBON_COHORT_STRAY_VERTEX = RIBBON_STRAY_VERTEX.replace(
    'uniform float uStrayAdmission;',
    'uniform float uStrayAdmission;\nuniform float uStrayBirthNow;\nuniform vec2 uStrayPulse;\n'
    'struct StrandBirth { vec4 timing; vec4 shape; vec4 finish; vec4 life; };\n'
    'layout(std430,binding=1) readonly buffer StrandBirths { StrandBirth strandBirths[]; };\n'
    'vec4 cohortStray,cohortLook;\nflat out vec4 vCohortLook;\nflat out vec2 vCohortGlow;\n'
    'flat out float vCohortRemaining;\n'+STRAND_LIFE_GLSL
).replace('float length_=max(uStray.y,1.0);',
    f'StrandBirth record_=strandBirths[owner*{MAX_PATH_SAMPLES}+(ringStart+index)%ringCapacity];\n'
    '    vec4 birth=record_.timing;\n'
    '    float cohortAge=uStrayBirthNow-birth.y;\n'
    '    if(birth.x<=0.0 || cohortAge<0.0) return;\n'
    '    vCohortRemaining=strandRemaining(uStrayBirthNow-record_.life.w,record_.life);\n'
    '    if(vCohortRemaining<=0.0) return;\n'
    '    float sincePulse=max(uStrayBirthNow-birth.z,0.0);\n'
    '    float pulse=clamp((birth.w+(1.0-birth.w)*1.3*(1.0-exp(-sincePulse/0.025)))\n'
    '        *exp(-sincePulse/0.35),0.0,1.0);\n'
    '    cohortStray=vec4(8.0,record_.shape.x*(1.0+uStrayPulse.x*pulse),record_.shape.y,1.0);\n'
    '    cohortLook=vec4(record_.shape.z,record_.shape.w*(1.0+uStrayPulse.y*pulse),record_.finish.x,record_.finish.y);\n'
    '    vCohortLook=cohortLook;vCohortGlow=record_.finish.zw;\n'
    '    float length_=max(cohortStray.y,1.0);'
).replace('float gate=k.tangent.w*uStray.w;','float gate=birth.x;'
).replace('if(admission<=0.0) return;',
    'admission*=smoothstep(0.0,0.2,cohortAge);\n'
    '    if(admission<=0.0) return;'
).replace('if(index+int(ceil(length_))>=ringCount) return;',
    'length_=min(length_,max(0.0,float(ringCount-1-index)-1e-4));if(length_<=0.0) return;'
).replace('float age=max(uStrayClock.x-k.q.x,0.0);','float age=cohortAge;'
).replace('uStray.z','cohortStray.z'
).replace('uStrayLook.w','cohortLook.w'
).replace('uStrayLook.x','cohortLook.x'
).replace('uStrayLook.y*k.side.w','cohortLook.y*(0.8+0.4*max(k.side.w,0.0)/(1.0+max(k.side.w,0.0)))')

RIBBON_STRAY_FRAGMENT = ("#version 460 core\n" + SRPSS_TARGET_CLIP_FRAGMENT_GLSL +
                         "layout(location=0) out vec4 FragColor;\n" + SCENE_EMISSION_OUTPUT_GLSL +
                         "in vec3 vWorld;\nin float vAlong;\nin float vAcross;\nin float vBright;\nin float vSeed;\n"
                         "flat in vec3 vColour;\nuniform vec3 uMistOrigin;\nuniform vec4 uStrayLook;\n"
                         "uniform vec2 uStrayGlow;  // soft halo around the filament, share sent to the bloom\n"
                         "uniform vec2 uViewport;\nuniform vec2 u_target_px;\n"
                         + MIST_GLSL + RIBBON_GRADE_GLSL + """
// A round light exp(-k a), a the square of how far across it is in widths, shared out over pixels `pixel` widths wide: as
// the ribbons' threads are (LINE_PIXELS), and as much light in all.
float strayRound(float a, float k, float pixel) {
    float own=0.5/k, spread=own+0.1764*pixel*pixel;
    return sqrt(own/spread)*exp(-0.5*a/spread);
}
void main() {
    srpssItemOnly(uViewport,u_target_px);
    float a=vAcross*vAcross, pixel=length(vec2(dFdx(vAcross),dFdy(vAcross)));
    float line=strayRound(a,9.0,pixel);                       // the filament: a core a third of its width
    float along=fract(vAlong*uStrayLook.z+vSeed)-0.5;         // droplets strung along it, round over the full quad
    // Droplets gather toward the free tip, where the liquid breaks up.
    float bead=exp(-along*along*uStrayLook.z*uStrayLook.z*1.225)*strayRound(a,3.5,pixel)*smoothstep(0.3,0.9,vAlong);
    float halo=uStrayGlow.x*strayRound(a,1.2,pixel)*(1.0-0.5*vAlong);  // a fuzzy splash around the clean line
    float light=(line+halo+1.6*bead)*vBright;
    if(light<=1e-4) discard;
    vec3 colour=graded(vColour,vWorld.x+uMistOrigin.x)*light*mistTransmittance(vWorld+uMistOrigin);
    FragColor=vec4(colour,dot(colour,vec3(0.2126,0.7152,0.0722))*(vWorld.y+uMistOrigin.y));  // as the light pass
    Emission=vec4(colour,dot(colour,vec3(0.2126,0.7152,0.0722)))*uStrayGlow.y;
}
""")


RIBBON_COHORT_STRAY_FRAGMENT = RIBBON_STRAY_FRAGMENT.replace(
    'uniform vec4 uStrayLook;', 'flat in vec4 vCohortLook;\nflat in float vCohortRemaining;\n'+STRAND_LIFE_GLSL
).replace('uniform vec2 uStrayGlow;', 'flat in vec2 vCohortGlow;'
).replace('uStrayLook','vCohortLook').replace('uStrayGlow','vCohortGlow'
).replace('float light=(line+halo+1.6*bead)*vBright;',
          'float light=(line+halo+1.6*bead)*vBright*strandLifeCoverage(vCohortRemaining,vAlong);')

RIBBON_SPARK_FRAGMENT = ("#version 460 core\nlayout(location=0) out vec4 FragColor;\nlayout(location=1) out vec4 Emission;\n"
                         "in vec3 vWorld;\nin float vBright;\nflat in vec3 vColour;\nuniform vec3 uMistOrigin;\n"
                         "uniform float uSparkWhite;\n" + MIST_GLSL + RIBBON_GRADE_GLSL + """
void main() {
    vec2 c=gl_PointCoord*2.0-1.0;
    float d2=dot(c,c);
    if(d2>1.0) discard;
    float core=exp(-d2*4.0)*(1.0-d2);
    vec3 light=mix(graded(vColour,vWorld.x+uMistOrigin.x),vec3(1.0),uSparkWhite)*core*vBright
               *mistTransmittance(vWorld+uMistOrigin);
    FragColor=vec4(light,dot(light,vec3(0.2126,0.7152,0.0722))*(vWorld.y+uMistOrigin.y));  // as the light pass
    Emission=vec4(light,dot(light,vec3(0.2126,0.7152,0.0722)));
}
""")

RIBBON_FRAGMENT = """#version 460 core
in vec3 vWorld;
in float vPhase;
flat in vec4 vColour;
uniform int uDiagnostic;
out vec4 FragColor;
void main() {
    vec3 colour=vColour.rgb;
    if(uDiagnostic==1) {
        vec3 n=cross(dFdx(vWorld),dFdy(vWorld));
        if(dot(n,n)<1e-20) discard;
        n=normalize(n)*(gl_FrontFacing?1.0:-1.0);
        colour=n*0.5+0.5;
    } else if(uDiagnostic==2) colour=vec3(fract(vPhase));
    FragColor=vec4(colour,vColour.a);
}
"""

RIBBON_STRAND_COORDINATE_GLSL = """
// A monotone stretch of the material coordinate: gather at one edge and fan at the other, without folding or
// creating/destroying strand identities. An additive sine warp could reverse its derivative at large strengths.
float ribbonStrandCoordinate(float across,float phase,float strength,float frequency,float jitter) {
    float stretch=exp(clamp(4.0*strength*sin(6.2831853*phase*frequency),-4.0,4.0));
    float warped=across/max(across+(1.0-across)*stretch,1e-6);
    return warped+jitter*sin(6.2831853*warped*3.0+1.3)/(6.2831853*3.0);
}
"""

# A glint cell's draw from its integer (strand, phase cell) pair, exact on every backend. The phase cell grows with the
# absolute path phase, and the former fract(sin(large)*43758) depended on each compiler's sin reduction: OpenGL and
# Vulkan lit different cells of the same frame (N5.4 rule (b), Frozen Past input 4433: the reflection's first mip 3.7x
# apart at three texels; with this hash every reflection texel agrees within 4.5 of 762).
RIBBON_CELL_HASH_GLSL = """
uint ribbonCellHash(uint x) {
    x^=x>>16; x*=0x7feb352du; x^=x>>15; x*=0x846ca68bu; x^=x>>16;
    return x;
}
float cellHash(float k, float j) {
    return float(ribbonCellHash(uint(int(k))*0x9e3779b9u^uint(int(j))*0x85ebca6bu)&0xffffffu)/16777215.0;
}
"""

# Shared by the body and light passes; every input is packet-local (the owner rebases eye/view with the MVP).
_RIBBON_MATERIAL_GLSL = """
in vec3 vWorld;
in vec3 vNormal;
in float vPhase;
in float vAcross;
in float vEmission;
in float vLocal;
in float vCoverage;
in float vExpanded;
in float vFaceScale;        // a widened sheet's share of its face-on width; a curled one's slant to the picture
centroid in vec3 vFacing;     // x the same inside its own triangle: at a pixel's middle, past a sliver's edge, it ran on beyond 0
flat in vec4 vColour;
flat in vec4 vColourB;       // rgb, the ribbon's number
in vec4 vTint;
uniform vec4 uViewZ;        // local -> view-space z (row 2 of the rebased view matrix)
uniform vec3 uEye;          // local eye
uniform vec4 uRim;          // half-width (across units), light, path-length cap, minimum on-screen width (px)
uniform vec4 uStrands;      // count across the width, half-width (strand spacing units), light, warp
uniform vec4 uBody;         // alpha, tint, strand intensity variation, warp frequency (per phase unit)
uniform vec4 uFill;         // emissive sheet light, its centre level (edges are 1), rim glow width (across), rim glow light
uniform vec4 uGlint;        // glints per strand per phase unit, chance, light, radius (strand units)
uniform vec4 uTone;         // strand whiteness, rim whiteness, strand spacing jitter, glint minimum radius (px)
uniform vec4 uEnds;         // how far along from the middle the ribbons begin to fade, and are gone; their light's share
uniform vec3 uMistOrigin;   // packet-local -> mist world translation (packet origin plus the caller's frame)
uniform vec3 uGlow;         // local bloom share, white-hot share, local musical highlight admission
uniform vec4 uLattice;      // spacings across the width, spacings per phase unit (whole), half-width (spacings), light
uniform vec2 uLatticeTone;  // musical gain above the quiet emission, share sent to the bloom
uniform vec4 uWeave;        // the sheet as cloth of its strands (0: an even sheet), how open the spaces between them are,
                            // the key light's sheen on them, how much of that pattern the sheets past the first keep
uniform vec3 uKey;          // the key light (linear), black without one
uniform vec3 uKeyWay;       // the way it travels, in this frame
""" + RIBBON_GRADE_GLSL + MIST_GLSL + RIBBON_STRAND_COORDINATE_GLSL + """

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
    float u=across*uLattice.x, v=phase*uLattice.y;
    float a=u+v, b=u-v;
    float la=strandCoverage(a,uLattice.z,max(fwidth(a),1e-4));
    float lb=strandCoverage(b,uLattice.z,max(fwidth(b),1e-4));
    return la+lb-la*lb;
}
float strandHash(float k) { return fract(sin(k*12.9898+3.1)*43758.5453); }
vec3 threadStrengths(float k, float variation) {     // the thread before, this one, the next
    vec3 hash=vec3(strandHash(k-1.0),strandHash(k),strandHash(k+1.0));
    return mix(0.55+0.45*hash,0.08+2.1*hash*hash,variation);
}
""" + RIBBON_CELL_HASH_GLSL + """
// One-sided rim of half-width h (across units) at an edge, box-filtered over w.
float rimCoverage(float edgeDistance, float h, float w) {
    return clamp((h-edgeDistance)/max(w,1e-4)+0.5,0.0,1.0)*min(1.0,2.0*h/max(w,1e-4)+0.25);
}
float viewDepth() { return -dot(uViewZ,vec4(vWorld,1.0)); }
// A thin emissive translucent sheet seen at an angle: light and optical depth grow with the path through it,
// 1/|N.V| (capped), while its projected width shrinks by the same factor, so light per unit length is conserved.
// A fixed "grazing" boost instead lit the whole near-edge-on stretch as one flat neon band.
uniform vec3 uSurface;     // as the vertex stage reads it
// How far the sheet faces the viewer here (below 0: its back). A curled one is judged as it is drawn: by the eye's own ray
// its lit side changed along a line across the open sheet. A sheet of light keeps the eye's ray: it has no lit side, and
// the light it gathers where it turns away belongs to its look.
float facingViewer() {
    return uSurface.z>0.0 && uSurface.x>1e-3?vFaceScale:-dot(normalize(vNormal),normalize(vWorld-uEye));
}
float pathLength() {
    float path=min(1.0/max(abs(facingViewer()),1e-4),max(uRim.z,1.0));
    return mix(path,vFaceScale,clamp(vExpanded,0.0,1.0));
}
// MSAA shades a covered sample at the pixel centre, which on an edge-on sliver lies far outside the triangle:
// interpolants extrapolate there (across reached -50 and exp() overflowed into the bloom). Clamp before use.
float acrossClamped() { return clamp(vAcross,0.0,1.0); }
// The ribbons run on past any frame that looks across them. A camera looking along them would see where they stop, so
// there they fade away to both sides (``core.waveform_ribbon_view.ribbon_ends``).
float endFade() { return 1.0-smoothstep(uEnds.x,uEnds.y,abs(vWorld.x+uMistOrigin.x)); }
// The sheet as cloth (uWeave.x): strands with a thickness of their own, more of them than space. Along `slant` (1 square
// to the sheet, more at a slant) the strands close over the spaces beside them, as a blind's slats do.
const float STRAND_HALF=0.25;
float weaveAcross(float across) { return ribbonStrandCoordinate(across,vPhase,uStrands.w,uBody.w,uTone.z)*uStrands.x; }
// The open share at a point, seen `w` spacings wide, with soft edges. Two sheets' patterns seen through each other beat in
// rings as the folds move, so the first ribbon alone is gauze: the others are close cloth, `kept` as open and with no
// pattern to their spaces.
float weaveSpace(float x, float w, float slant, float kept) {
    float closed=min(2.0*STRAND_HALF*slant,1.0);
    float open=1.0-strandCoverage(x,0.5*closed,max(1.25*w,0.18));   // the exact share over the pixel, a little wide
    return vColourB.a<0.5?open:(1.0-closed)*kept;
}
float weaveOpen(float x, float w, float slant, float kept) { return weaveSpace(x,w,slant,kept)*uWeave.y; }
// The share of the body standing there: strands and rims whole, the spaces between them let the rest through.
float weaveCover(float across, float slant, float blur, float kept) {
    float x=weaveAcross(across), wa=max(fwidth(across)*blur,1e-5);
    float rims=max(rimCoverage(across,max(2.0*uRim.x,1.5*wa),wa),rimCoverage(1.0-across,max(2.0*uRim.x,1.5*wa),wa));
    return 1.0-weaveOpen(x,max(fwidth(x)*blur,1e-4),slant,kept)*(1.0-clamp(rims,0.0,1.0))*uWeave.x;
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
    vec2 left=(1.0-uWeave.x)*mix(vec2(1.0),rest,min(4.0*uWeave.x,1.0))+uWeave.x*cloth;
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
    float h=uRim.x, steep=(abs(slope.x)+abs(slope.y))/max(length(slope),1e-9), least=RIM_LEAST*steep;
    seen=vec3(0.0);
    if(uSurface.x<=1e-3) {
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
    return graded(own,vWorld.x+uMistOrigin.x);
}
"""

# Pulse Rim (opt-in; uPulseRim.z 0 is off and nothing samples it): where the travelling pulse is, the rims (crisp line
# and rim glow) brighten further. The field is the logical owner's published pulse appearance (``pulse_at``, on the
# history axis: the fragment's history x is vWorld.x+uMistOrigin.x, the same x the grade reads, so Travel Direction's
# mirror needs nothing here), uploaded once per frame. Three binomial taps widen it slightly so the brightening fades
# along the rim instead of ending where the band does. The response is the square of the field over a reference level
# (uPulseRimShape.x is its inverse), softly capped at uPulseRimShape.y: on recorded music the visible span carries the
# swell's band over a lower plateau of older swells, and squaring keeps the plateau's rims close to their own light
# while a passing swell's rims light up (linear, the whole rim set brightened together and the pulse did not read).
# Smooth in the field (a square and a tanh), so the brightening has the field's own soft falloff and never a hard edge.
# The published pulse field (``rendering.quick.scene3d.waveform_values``) is a storage buffer of its samples read linearly
# here (N5.4: the native core uploads no float texture per frame; a storage stream and this read need no core change):
# u in the field's texture coordinates, sample i's centre at (i + 0.5) / n, beyond either end the edge sample (the
# R32F texture's clamp-to-edge linear filter it replaces, at full float weights).
PULSE_RIM_BINDING = 2
PULSE_RIM_GLSL = """
layout(std430,binding=""" + str(PULSE_RIM_BINDING) + """) readonly buffer PulseRimField { float pulseRimSamples[]; };
uniform vec4 uPulseRim;       // field edge x (history axis), inverse covered length, strength (0: off), tap spread (u)
uniform vec2 uPulseRimShape;  // inverse reference field level, response ceiling
const int PULSE_RIM_SAMPLES=""" + str(int(PULSE_GRID.size)) + """;
float pulseRimTap(float u) {
    // Every index stays inside the bound buffer whatever its size (no robust buffer access).
    int last=min(PULSE_RIM_SAMPLES,pulseRimSamples.length())-1;
    float s=u*float(PULSE_RIM_SAMPLES)-0.5;
    float i=floor(s);
    int a=clamp(int(i),0,last), b=clamp(int(i)+1,0,last);
    return mix(pulseRimSamples[a],pulseRimSamples[b],s-i);
}
float pulseRimField(float x) {
    float u=(x-uPulseRim.x)*uPulseRim.y;
    return 0.25*pulseRimTap(u-uPulseRim.w)+0.5*pulseRimTap(u)+0.25*pulseRimTap(u+uPulseRim.w);
}
float pulseRimResponse(float x) {
    float level=max(pulseRimField(x),0.0)*uPulseRimShape.x;
    return uPulseRimShape.y*tanh(level*level/uPulseRimShape.y);
}
"""
# The one line the light pass gains; without it (or with uPulseRim.z 0) the rims are exactly today's.
PULSE_RIM_LINE = "    if(uPulseRim.z>0.0) boundary*=1.0+uPulseRim.z*pulseRimResponse(vWorld.x+uMistOrigin.x);\n"
# The sheet's own light: the light pass's whole, and the cloth's body paints it on itself.
RIBBON_LIGHT_GLSL = (PULSE_RIM_GLSL + """
// A strand's lit ridge: bright along its middle, dark beside it, its average once a pixel holds a whole one.
float weaveRidge(float x, float w) {
    float d=clamp(abs(fract(x)-0.5)/STRAND_HALF,0.0,1.0);
    return mix(0.3+0.9*pow(1.0-d*d,2.0),0.6,smoothstep(0.15,0.45,w));
}
// All of it at this point but, for cloth, its fading outline; `net` its woven net's part, `ribbonGlow` the light its bloom is
// made of: a glow has no edge to step, so its light keeps an even foot.
vec3 ribbonGlow;
vec3 ribbonLightWhole(out vec3 net) {
    float across=acrossClamped();
    float x=ribbonStrandCoordinate(across,vPhase,uStrands.w,uBody.w,uTone.z)*uStrands.x;
    float w=max(fwidth(x),1e-4);
    vec2 threads=threadLight(x,uStrands.y,w,uBody.z);
    float strands=threads.x, strength=threads.y;
    // For light a pixel's width before the clamp: a pair of pixels astride the edge measured half of it, and faded in steps.
    float wa=max(fwidth(across),1e-5), whole=fwidth(vAcross);
    // (A sheet of cloth may be drawn as light alone, in the floor's mirror: it curls all the same.)
    bool cloth=uWeave.x>0.0 || uSurface.z>0.0;
    if(!cloth) wa=clamp(whole,1e-5,0.5);
    // The boundaries are luminous filaments, not a slab of emissive sheet. Give both a resolved core even in
    // quiet/narrow sheets. Their brightness must not depend on the two edges' different surface normals.
    float rimWidth=max(uRim.x,min(.5,mix(1.2,3.2,uWeave.x)*wa));     // cloth fades its last pixels: the rim stands inside them
    float scale=max(vEmission,0.0)*endFade()*uEnds.z*mistTransmittance(vWorld+uMistOrigin);
    vec3 colour=ribbonColour(), rimColour=mix(colour,vec3(1.0),uTone.y);
    float rims=cloth?rimCoverage(across,rimWidth,wa)+rimCoverage(1.0-across,rimWidth,wa):0.0;
    // The sheet itself glows (both references): a fill brightening toward the edges, a wide rim glow beside
    // the crisp rim line, then strands and their glints on top.
    float edge=min(across,1.0-across);
    float fill=uFill.x*mix(uFill.y,1.0,pow(1.0-2.0*edge,2.0));
    float rimGlow=uFill.w*exp(-edge/max(uFill.z,min(.5,2.0*wa)));
    // Cloth glows on its strands, not in the spaces between them, and holds no woven net.
    if(uWeave.x>0.0) {
        float strand=mix(1.0,weaveRidge(x,w),uWeave.x);
        fill*=strand;
        rimGlow*=strand;
        // A sliver of a fold seen edge-on is no rim, though a pixel there takes in both edges, nor is a cut edge that
        // lies in a fold's last pixels: it came out in some of them and not in others, a row of red dots along the fold.
        float sliver=max(smoothstep(0.2,0.45,wa),1.0-smoothstep(0.0,0.7,weaveFade(across).y))*uWeave.x;
        rims*=1.0-sliver;
        rimGlow*=1.0-sliver;
    }
    float glints=0.0;
    if(uGlint.x>0.0 && uGlint.z>0.0) {
        // Sparse bright points riding strands, fixed to the absolute path phase: they travel with the history.
        // Differentiate continuous coordinates before the divergent cell test. The hashed cell offset is
        // constant within each cell and must never enter derivatives at a neighbouring strand boundary.
        vec2 alongGradient=vec2(dFdx(vPhase),dFdy(vPhase))*uGlint.x;
        vec2 acrossGradient=vec2(dFdx(x),dFdy(x));
        float determinant=alongGradient.x*acrossGradient.y-alongGradient.y*acrossGradient.x;
        float k=floor(x);
        float along=vPhase*uGlint.x+strandHash(k)*7.0;
        float j=floor(along);
        float chance=clamp(uGlint.y*(1.0+uGlow.z*max(vEmission-0.6,0.0)),0.0,1.0);
        if(cellHash(k,j)<chance && abs(determinant)>1e-10) {
            // Invert the local surface-to-screen Jacobian. Dividing each coordinate by fwidth separately
            // assumes perpendicular projected axes and stretches points into dashes on skewed folds.
            vec2 delta=vec2(fract(along)-0.5,fract(x)-0.5);
            vec2 pixel=vec2(acrossGradient.y*delta.x-alongGradient.y*delta.y,
                            -acrossGradient.x*delta.x+alongGradient.x*delta.y)/determinant;
            float radiusPx=max(uGlint.w/max(w,1e-4),max(uTone.w,0.75));
            float r2=dot(pixel,pixel)/(radiusPx*radiusPx);
            // Glints belong to resolved strands: they fade with them, never smear across a sub-pixel sheet.
            glints=exp(-3.0*r2)*min(1.0,radiusPx*radiusPx)*(1.0-smoothstep(0.35,0.9,w));
        }
    }
    // The lattice glows in the sheet's own colour, quiet at rest and lit by the knot's music above its quiet level.
    float lattice=0.0;
    if(uLattice.w>0.0 && uWeave.x<0.5)
        lattice=ribbonLattice(x/uStrands.x,vPhase)*uLattice.w*(1.0-2.0*uWeave.x)
                *(1.0+uLatticeTone.x*max(vEmission-0.6,0.0));
    // The body glows in its saturated colour; strands and rims carry the near-white light (the mock's look).
    // The brightest strands burn white-hot at their cores; the rest keep their colour.
    float hot=clamp(uTone.x+uGlow.y*smoothstep(0.9,1.9,strength),0.0,1.0);
    vec3 sheet=colour*fill+mix(colour,vec3(1.0),hot)*strands*uStrands.z
               +mix(colour,vec3(1.0),0.6)*glints*uGlint.z;
    vec3 boundary=colour*rimGlow+rimColour*rims*uRim.y, rim=rimColour*uRim.y*scale, seen=vec3(0.0), edges=vec3(1.0);
""" + PULSE_RIM_LINE + PULSE_RIM_LINE.replace("boundary", "rim") + """    if(!cloth) edges=ribbonEdges(rim,seen);
    float sheetScale=min(pathLength()*edges.z,max(uRim.z,1.0))*clamp(vCoverage,0.0,1.0);
    net=colour*lattice*sheetScale*scale;
    vec3 light=(sheet*sheetScale+boundary)*scale+net;
    ribbonGlow=light;
    if(cloth) return light;
    ribbonGlow=(light+rim*edges.y)*glowLeft(edges.x);
    net*=glowLeft(edges.x);
    return lightLeft(light+seen,vec3(edges.x));
}
vec3 ribbonLight(out vec3 net) {
    vec3 light=ribbonLightWhole(net);
    float outline=weaveLightOutline(acrossClamped());
    ribbonGlow*=outline;
    return light*outline;
}
""")

# The cloth under the key light (Kajiya and Kay's thread): each strand a small cylinder with a lit and a dark side; along
# the strands the light gathers in one broad band where the cloth turns through it, the satin's sheen. Lit from behind, the
# dye glows through. The gleam on a strand is a line narrower than a pixel at most distances: it is read as wide as the
# pixel, and as bright as that leaves it (sampled at a point it broke into dashes).
RIBBON_WEAVE_GLSL = """
// How far a thread's gleam is spread over its neighbours even close by: at none of it lit cloth was a comb of bright and
// black lines.
const float THREADS_BLEND=0.6;
vec3 weaveLit(float across, vec3 dye, float threads) {   // threads: 0 the weave's even average, 1 as woven
    vec3 to=normalize(uEye-vWorld), light=-uKeyWay, n=normalize(vNormal);
    if(dot(uKey,uKey)<=0.0) return dye;
    // The sheet is swept along x, so across it is square to both the sweep and the sheet's face: smooth as the normal is.
    // (Taken from the screen's own derivatives it was one direction a triangle, and the sheen came out in ticks.)
    vec3 over=cross(n,vec3(1.0,0.0,0.0));
    over/=max(length(over),1e-4);
    if(facingViewer()<0.0) n=-n;
    vec3 along=cross(over,n);
    float x=weaveAcross(across), w=max(fwidth(x),1e-4), whole=mix(1.0,mix(THREADS_BLEND,1.0,smoothstep(0.15,0.45,w)),threads);
    // A thread's own roundness, brought back to flat at the middle of the space beside it: held at its edge's lean all the
    // way there, it met the next thread's opposite lean in one step, a jagged line along every thread.
    float s=(fract(x)-0.5)/STRAND_HALF, held=sign(s)*min(abs(s),(0.5/STRAND_HALF-abs(s))/(0.5/STRAND_HALF-1.0))*(1.0-whole);
    vec3 ridge=normalize(n*sqrt(1.0-0.85*held*held)+over*0.92*held);
    float facing=dot(n,light), lit=max(dot(ridge,light),0.0);
    vec3 halfway=normalize(light+to);
    float turned=max(1.0-dot(along,halfway)*dot(along,halfway),0.0);
    float satin=0.4*pow(turned,30.0)+0.6*pow(turned,3.0);
    vec2 leaning=vec2(dot(halfway,n),dot(halfway,over));
    float middle=clamp(leaning.y/max(length(leaning),1e-4)/0.92,-0.8,0.8);
    const float LINE=0.34;
    float seen=sqrt(LINE*LINE+pow(0.8*w/STRAND_HALF,2.0)), off=(s-middle)/seen;
    float line=LINE/seen*exp(-0.5*off*off);
    float gleam=satin*mix(line,2.5066*LINE*STRAND_HALF,whole)*smoothstep(-0.25,0.35,facing);
    vec3 through=dye*max(-facing,0.0);
    // Even turned from the light the threads stand out: the room's own light lies on their ridges, more on what looks up.
    float room=(0.6+0.4*n.y)*mix(weaveRidge(x,1.0),weaveRidge(x,w),threads);
    // Silk's gleam takes some of its dye; the soft light on it is the room's, with no colour of its own.
    vec3 own=ribbonColour();
    vec3 silk=mix(vec3(1.0),own/max(max(own.r,own.g),max(own.b,1e-4)),0.12);
    float strength=dot(uKey,vec3(0.2126,0.7152,0.0722));
    return dye*(0.35+0.65*lit)+uWeave.z*(uKey*silk*0.6*gleam+strength*(0.03*lit+0.05*room*room))+uKey*through*0.5;
}
"""

# Cloth hides what is behind it. The scene's own order-independent weight tells near from far over a whole scene: two sheets
# a unit apart weigh nearly the same, so every layer came out averaged with the ones behind it, as light does. Cloth weighs
# by how far a point stands before the ribbons' own axis beside it: a sheet half a unit nearer outweighs the other eleven
# times, and the folds and rims behind it still show through, which is what makes it see-through cloth.
# What must not show through is the threads: two sheets' beat in a basket weave. So only the sheet nearest the viewer
# (``RIBBON_FRONT_FRAGMENT``'s picture) draws its threads; one behind it keeps its colour, light and rims, its weave evened
# out (``clothThreads``). Tried and taken out: hiding the sheets behind altogether, by depth (wedges with hard ends where two
# pass through each other) or by a fixed order; either way it stopped being see-through and went flat.
CLOTH_AXIS_GLSL = f"""
const vec2 CLOTH_AXIS=vec2({float(AXIAL_REST_PACKET[0])!r},{float(AXIAL_REST_PACKET[1])!r});
#define clothBefore() (dot(uViewZ,vec4(vWorld,1.0))-dot(uViewZ,vec4(vWorld.x,CLOTH_AXIS,1.0)))
"""
CLOTH_HIDDEN_GLSL = CLOTH_AXIS_GLSL + """
const float CLOTH_EVENS=200.0;    // halvings of the threads' contrast a unit behind the nearest sheet
// How much of its threads a sheet standing `before` the axis draws: all of them where it is the nearest that counts. 1
// where the program draws no such picture.
#ifdef SRPSS_CLOTH_FRONT
uniform sampler2D uClothFront;   // the nearest sheet, in the card's pixels, rows up
float clothThreads(float before, vec2 targetPx) {
    float front=texelFetch(uClothFront,ivec2(srpssGlFragPixel(targetPx)),0).r;
    return exp2(-CLOTH_EVENS*max(front-before-0.004,0.0));
}
#else
float clothThreads(float before, vec2 targetPx) { return 1.0; }
#endif
"""
CLOTH_OIT_GLSL = """
void clothTransparent(vec3 premultiplied, float alpha, float before) {
    float weight=exp2(clamp(7.0*before,-12.0,11.0));
    weight=min(weight,2048.0/max(1.0,max(max(premultiplied.r,premultiplied.g),premultiplied.b)));
    SceneAccum=vec4(premultiplied,alpha)*weight;
    SceneReveal=vec4(alpha);
}
"""
#: The same write where the core draws in the ribbons' order (``waveform_shader_files.sorted_body``).
CLOTH_SORTED_GLSL = """
void clothTransparent(vec3 premultiplied, float alpha, float before) {
    SceneColour=vec4(premultiplied,alpha);
}
"""

# The light painted on cloth levels off a little above white, its hue kept. A rim many times brighter than white covering
# one of a pixel's four samples still showed as a whole one, and its fading outline did not fade: rows of red dots and
# steps along rims and folds. So it levels off first and fades after. What it loses nobody sees on the cloth; its halo is
# the light pass's, of the full light.
CLOTH_PAINT_KNEE, CLOTH_PAINT_CEILING = 0.5, 1.6
CLOTH_PAINT_GLSL = f"""
vec3 clothPaintCeiling(vec3 light) {{
    float largest=max(max(light.r,light.g),light.b), over=max(largest-{CLOTH_PAINT_KNEE!r},0.0);
    const float ROOM={CLOTH_PAINT_CEILING-CLOTH_PAINT_KNEE!r};
    return over>0.0?light*(({CLOTH_PAINT_KNEE!r}+ROOM*(1.0-exp(-over/ROOM)))/largest):light;
}}
"""

#: The largest channel one light write may carry (N5.4, the Group Wave squares; the Python renderer's defect too). The
#: scene targets are 4x half floats that add every layer's write: Group Wave's folds stacked up to 12 writes of up to
#: ~8000 into one sample (31,344 single-sampled), and OpenGL's 4x resolve went infinite where Vulkan's did not (still so
#: with every write under 4096, so every sample finite: its arithmetic overflows, as summing in half floats would); the
#: bloom chain spread that texel into squares. At this ceiling a sample of 15
#: writes still resolves finite (4 x 15 x 1024 < 65504), the frame that failed resolves at most 8,792, and the light
#: it clips is far past white: the frame's look keeps to the unclipped Vulkan one but for a halo edge a pixel or two in.
#: Variant a (emission at most a few hundred) is untouched, pixel for pixel.
RIBBON_LIGHT_CEILING = 1024.0
RIBBON_LIGHT_CEILING_GLSL = """
const float RIBBON_LIGHT_CEILING=""" + repr(RIBBON_LIGHT_CEILING) + """;
// The write scaled down (its hue kept) so its largest channel stays at most the ceiling; below it, unchanged.
vec3 ribbonLightCeiling(vec3 light) {
    float largest=max(max(light.r,light.g),light.b);
    return largest>RIBBON_LIGHT_CEILING?light*(RIBBON_LIGHT_CEILING/largest):light;
}
// A reflection target adds every write's luminance-weighted height in its half-float alpha: Group Wave's stacked
// light passed 65504 there (human input 252; OpenGL's blend went infinite, its mips NaN, the floor's reflection dark
// where Vulkan's saturated). Kept to one ceiling a write, so 63 stacked writes stay finite; only light far past
// white is weighted less (its contact hardening reads it a little lower, as Vulkan's saturated alpha did).
float ribbonHeightWeight(float weighted) {
    return clamp(weighted,-RIBBON_LIGHT_CEILING,RIBBON_LIGHT_CEILING);
}
// What a sheet of this glow sends to the bloom. The lattice keeps its own (smaller) share: a lit net must stay a net, not a
// white haze.
vec4 ribbonBloom(vec3 glow, vec3 net) {
    vec3 glowing=ribbonLightCeiling((glow-net*(1.0-uLatticeTone.y))*uGlow.x);
    return vec4(glowing,dot(glowing,vec3(0.2126,0.7152,0.0722)));
}
"""
RIBBON_BODY_FRAGMENT = ("#version 460 core\n" + SRPSS_TARGET_CLIP_FRAGMENT_GLSL + SCENE_OIT_GLSL
                        + "uniform vec2 u_target_px;\n" + CLOTH_HIDDEN_GLSL + CLOTH_OIT_GLSL + "layout(location=2) out vec4 Emission;\n"
                        + _RIBBON_MATERIAL_GLSL + RIBBON_LIGHT_GLSL + RIBBON_LIGHT_CEILING_GLSL + RIBBON_WEAVE_GLSL + CLOTH_PAINT_GLSL + """
void main() {
    srpssItemOnly(uViewport,u_target_px);
    Emission=vec4(0.0);
    float alpha=clamp((1.0-pow(1.0-uBody.x,pathLength()))*clamp(vCoverage,0.0,1.0)*endFade()
                      *mistTransmittance(vWorld+uMistOrigin)*clamp(vColour.a,0.0,1.0),0.0,0.95);
    vec3 body=ribbonColour()*uBody.y;
    if(uWeave.x>0.0) {
        float across=acrossClamped();
        float outline=weaveOutline(across);
        float before=clothBefore(), threads=clothThreads(before,u_target_px);
        alpha*=mix(weaveCover(across,pathLength(),8.0,uWeave.w),weaveCover(across,pathLength(),1.0,uWeave.w),threads)*outline;
        // Its light is painted on it here, so a sheet in front dims what glows behind it.
        vec3 net;
        body=mix(body,weaveLit(across,body,threads),uWeave.x);
        float left=weaveLightOutline(across);
        vec3 paint=clothPaintCeiling(ribbonLightWhole(net))*left;
        clothTransparent(body*alpha+paint*uWeave.x,alpha,before);
        // All cloth leaves the light pass nothing but its bloom, made of the light just worked out: written here, the light
        // pass draws no sheet (``light_draws``).
        if(uWeave.x>=1.0) Emission=ribbonBloom(ribbonGlow*left,net);
    } else sceneTransparent(body*alpha,alpha,viewDepth());
}
""")

# The cloth as a polished floor shows it (drawn through the mirrored camera): its paint, averaged as above, and what is
# left behind it with the height it stands at, in any order (``LIGHT_THROUGH_GLSL``): ``waveform_cloth_mirror`` makes one
# picture of them. Too small there for its threads, so its weave is evened out.
RIBBON_MIRROR_FRAGMENT = ("#version 460 core\nlayout(location=0) out vec4 ClothPaint;\n"
                          "layout(location=1) out vec4 ClothLeft;\n" + CLOTH_AXIS_GLSL
                          + _RIBBON_MATERIAL_GLSL + RIBBON_LIGHT_GLSL + RIBBON_WEAVE_GLSL + LIGHT_VIEW_GLSL
                          + LIGHT_THROUGH_GLSL + """
void main() {
    float across=acrossClamped();
    float alpha=clamp((1.0-pow(1.0-uBody.x,pathLength()))*clamp(vCoverage,0.0,1.0)*endFade()
                      *clamp(vColour.a,0.0,1.0),0.0,0.95);
    vec3 net, body=ribbonColour()*uBody.y;
    alpha*=weaveCover(across,pathLength(),8.0,uWeave.w)*weaveOutline(across);
    vec3 light=ribbonLight(net), paint=mix(body,weaveLit(across,body,0.0),uWeave.x)*alpha+light;
    // Ribbons of light hide as much as they shine: a glow past the sheet's edge has nothing else to stand on.
    alpha=mix(1.0-(1.0-alpha)*exp(-dot(light,vec3(0.2126,0.7152,0.0722))),alpha,uWeave.x);
    // The weights stay small: many folds lie on one texel here, and their sum is a half float.
    float weight=exp2(clamp(7.0*clothBefore(),-10.0,9.0)-4.0);
    weight=min(weight,1024.0/max(1.0,max(max(paint.r,paint.g),paint.b)));
    ClothPaint=vec4(paint,alpha)*weight;
    ClothLeft=lightThrough(alpha,max(vWorld.y+uMistOrigin.y,0.0));
}
""")

# The sheet of cloth nearest the viewer at each of the card's pixels: how far it stands before the ribbons' own axis. One
# that is more than half gone there (its fading outline, the open part between a gauze's strands) does not count, and the
# next one does: a faint edge that counted by how solid it was hid the sheet that evens out what is behind them both, and
# a row of dots stood along its rim.
CLOTH_NOWHERE, CLOTH_FRONT_FORMAT = -100., "r32f"
RIBBON_FRONT_FRAGMENT = ("#version 460 core\nlayout(location=0) out vec4 FragColor;\n" + CLOTH_AXIS_GLSL
                         + _RIBBON_MATERIAL_GLSL + """
void main() {
    float across=acrossClamped();
    if(uWeave.x<=0.0) discard;
    float solid=weaveOutline(across)*endFade()*smoothstep(0.35,0.65,weaveCover(across,pathLength(),1.0,uWeave.w));
    if(solid<0.5) discard;
    FragColor=vec4(clothBefore(),0.0,0.0,1.0);
}
""")

# What a sheet does to the key light behind it: it stops uShadow.x of it (a sheet of light more at a slant; cloth only as
# its spaces close), fading in over its edge's last two texels (one sample a texel). The gauze's threads go beside that
# share, blurred here by the sheet's own height, for the floor to read where nothing else shades (``lightThreads``).
RIBBON_SHADOW_FRAGMENT = ("#version 460 core\nlayout(location=0) out vec4 FragColor;\n" + _RIBBON_MATERIAL_GLSL
                          + LIGHT_VIEW_GLSL + LIGHT_THROUGH_GLSL + """
in float vHeight;
uniform mat4 uShadowLight;
uniform vec4 uShadow;
// Two sheets' patterns beat in a shadow as in the view (a trace of the second already drew rings), so the gauze alone
// shows its threads there, faintly: they are hair lines in a shadow, not stripes. (The root of Filament Gaps: a little
// more light between them than the sheet shows the eye, or none would be seen.)
const float SHADOW_THREADS=0.4;
void main() {
    float across=acrossClamped(), wa=max(fwidth(across),1e-5);
    vec3 forward=normalize(vec3(uShadowLight[0][2]*uShadow.y,uShadowLight[1][2],uShadowLight[2][2]));
    float path=min(1.0/max(abs(dot(normalize(vNormal),forward)),1e-4),max(uShadow.z,1.0));
    // A sheet of light thickens at a slant. Cloth does not: its threads are solid, and only the spaces between them close.
    float stopped=1.0-pow(1.0-clamp(uShadow.x,0.0,0.98),mix(path,1.0,uWeave.x));
    float edge=clamp(0.5*min(across,1.0-across)/wa+0.1,0.0,1.0)*endFade()*clamp(vColour.a,0.0,1.0);
    float x=weaveAcross(across), blur=max(0.5*SHADOW_HATCH_BLUR*uShadow.w*vHeight,1.0);
    float closed=min(2.0*STRAND_HALF*sqrt(path),1.0), between=sqrt(uWeave.y)*uWeave.x;
    float open=1.0-strandCoverage(x,0.5*closed,max(1.25*max(fwidth(x)*blur,1e-4),0.18));
    float opacity=stopped*edge*(1.0-(1.0-closed)*between);
    // The threads go beside the shadow, not into it: its edges are soft long before its threads should be gone.
    float threads=vColourB.a<0.5?(open-(1.0-closed))*between*SHADOW_THREADS:0.0;
    float one=clamp(uShadow.x,1e-3,0.98), sheets=opacity>one?log(1.0-min(opacity,0.999))/log(1.0-one):opacity/one;
    FragColor=lightSheet(sheets,vHeight,stopped*edge*threads/max(1.0-opacity,0.05));
}
""")

RIBBON_LIGHT_FRAGMENT = ("#version 460 core\n" + SRPSS_TARGET_CLIP_FRAGMENT_GLSL +
                         "layout(location=0) out vec4 FragColor;\nuniform vec2 u_target_px;\n" +
                         SCENE_EMISSION_OUTPUT_GLSL + _RIBBON_MATERIAL_GLSL + RIBBON_LIGHT_GLSL + RIBBON_LIGHT_CEILING_GLSL
                         + """
void main() {
    srpssItemOnly(uViewport,u_target_px);
    vec3 net;
    vec3 light=ribbonLight(net);
    // Alpha: luminance-weighted world height, for contact-hardened reflections. Scene targets keep their
    // alpha (blend ZERO, ONE); a reflection target accumulates it (ONE, ONE).
    // Cloth has painted its own share on itself (the body pass); its bloom is still this pass's.
    vec3 written=ribbonLightCeiling(light*(1.0-uWeave.x));
    FragColor=vec4(written,ribbonHeightWeight(dot(written,vec3(0.2126,0.7152,0.0722))*(vWorld.y+uMistOrigin.y)));
    Emission=ribbonBloom(ribbonGlow,net);
}
""")

# N1.6: the programs above as authored for OpenGL, rewritten portable (``rendering.gl_programs.portable``): each family's
# loose uniforms in one pass block its owner packs (``rendering.quick.scene3d.ribbon_values``), samplers bound to the units
# the owner uses (the yielding floor 13, the Pulse Rim field 7, the mist volume 8), varyings located. Binding plan per
# program: the packet's storage 0, the strand cohorts' storage 1, the samplers above, the pass block 18.
from rendering.gl_programs.mist import FOG_TEXTURE_UNIT as _FOG_UNIT  # noqa: E402
from rendering.gl_programs.portable import portable_program  # noqa: E402

RIBBON_FLOOR_GIVE_UNIT = 13
_SAMPLERS = {"uFloorGiveField": RIBBON_FLOOR_GIVE_UNIT, "uFogVolume": _FOG_UNIT, "uClothFront": 12}
(RIBBON_VERTEX, RIBBON_CONTINUOUS_VERTEX), \
    (RIBBON_FRAGMENT, RIBBON_BODY_FRAGMENT, RIBBON_LIGHT_FRAGMENT, RIBBON_FRONT_FRAGMENT, RIBBON_MIRROR_FRAGMENT), \
    RIBBON_BLOCK = portable_program((RIBBON_VERTEX, RIBBON_CONTINUOUS_VERTEX),
                                    (RIBBON_FRAGMENT, RIBBON_BODY_FRAGMENT, RIBBON_LIGHT_FRAGMENT,
                                     RIBBON_FRONT_FRAGMENT, RIBBON_MIRROR_FRAGMENT),
                                    block="RibbonDraw", samplers=_SAMPLERS)
RIBBON_SHADOW_VERTEX, (RIBBON_SHADOW_FRAGMENT,), RIBBON_SHADOW_BLOCK = portable_program(
    RIBBON_SHADOW_VERTEX, (RIBBON_SHADOW_FRAGMENT,), block="RibbonShadowDraw", samplers=_SAMPLERS)
RIBBON_SPARK_VERTEX, (RIBBON_SPARK_FRAGMENT,), RIBBON_SPARK_BLOCK = portable_program(
    RIBBON_SPARK_VERTEX, (RIBBON_SPARK_FRAGMENT,), block="RibbonSparkDraw", samplers=_SAMPLERS)
RIBBON_STRAY_VERTEX, (RIBBON_STRAY_FRAGMENT,), RIBBON_STRAY_BLOCK = portable_program(
    RIBBON_STRAY_VERTEX, (RIBBON_STRAY_FRAGMENT,), block="RibbonStrayDraw", samplers=_SAMPLERS)
RIBBON_COHORT_STRAY_VERTEX, (RIBBON_COHORT_STRAY_FRAGMENT,), RIBBON_COHORT_STRAY_BLOCK = portable_program(
    RIBBON_COHORT_STRAY_VERTEX, (RIBBON_COHORT_STRAY_FRAGMENT,), block="RibbonCohortStrayDraw", samplers=_SAMPLERS)
