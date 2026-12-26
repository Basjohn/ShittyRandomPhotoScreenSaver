#extension GL_EXT_mesh_shader : require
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

const float GROUND_RISE=1.7, SHORE_FLAT=0.045;

// A floor without water is level. The shore is shallow, so stones stand half sunk along it, and the ground beyond lies in
// low mounds.
float stoneGround(vec2 xz) {
    if(blk_WaveformStones.uPuddles.x<=0.0) return 0.02;
    float over=pooledHeight(xz*blk_WaveformStones.uPuddles.y,blk_WaveformStones.uPuddles.z,0.0)-blk_WaveformStones.uPuddles.x;
    float mound=0.5*(wetNoise(xz*0.55+vec2(9.1,3.7))-0.35)*smoothstep(0.02,0.12,over);
    return over*abs(over)/(abs(over)+SHORE_FLAT)*GROUND_RISE+mound;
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

const vec4 STONE_GRADE[3]=vec4[3](vec4(2.6000,0.1000,0.5600,0.8500),vec4(0.7200,0.1600,0.7400,0.9000),vec4(0.1500,0.3400,0.9200,0.0000));
const int STONE_TILE_CELLS=8;
const ivec4 STONE_LEVEL[6]=ivec4[6](ivec4(4, 2, 12, 1),ivec4(6, 3, 6, 1),ivec4(10, 5, 2, 1),ivec4(16, 7, 1, 1),ivec4(12, 10, 1, 2),ivec4(10, 12, 1, 4));
const float STONE_LEVEL_END[5]=float[5](8.0,18.0,44.0,110.0,240.0);
const int STONE_SHAPES=10;

uvec3 stoneHash(uvec3 v) {
    v=v*1664525u+1013904223u;
    v.x+=v.y*v.z; v.y+=v.z*v.x; v.z+=v.x*v.y;
    v^=v>>16u;
    v.x+=v.y*v.z; v.y+=v.z*v.x; v.z+=v.x*v.y;
    return v;
}
vec3 stoneRandom(ivec2 cell, int grade, int draw) {
    return vec3(stoneHash(uvec3(ivec3(cell+32768,grade*16+draw)))>>8u)/16777215.0;
}
struct Stone { vec3 at; vec3 reach; vec2 turn; int shape; float tone; };
// The stone in a cell, or none: its middle a little over the ground, its half widths, its turn.
bool stoneIn(int grade, ivec2 cell, out Stone stone) {
    vec4 kind=STONE_GRADE[grade];
    vec3 one=stoneRandom(cell,grade,0), two=stoneRandom(cell,grade,1), three=stoneRandom(cell,grade,2);
    float wide=kind.x*blk_WaveformStones.uStones.x;
    stone.at=vec3((vec2(cell)+0.5+0.8*(one.xy-0.5))*wide,0.0).xzy;
    // The large ones gather: more of them where a broad noise is high.
    float share=blk_WaveformStones.uStones[1+grade]*mix(1.0,2.0*smoothstep(0.35,0.75,wetNoise(stone.at.xz*0.13+vec2(41.7,8.3))),kind.w);
    if(one.z>=share) return false;
    // Few are large: a bank of equal stones reads as a mat.
    float size=wide*mix(kind.y,kind.z,two.x*two.x*two.x);
    stone.reach=size*vec3(1.0,mix(0.5,0.92,two.y),mix(0.68,1.0,two.z));
    float ground=stoneGround(stone.at.xz);
    stone.at.y=ground+0.12*stone.reach.y;
    float angle=6.2831853*three.x;
    stone.turn=vec2(cos(angle),sin(angle));
    stone.shape=min(int(three.y*float(STONE_SHAPES)),STONE_SHAPES-1);
    stone.tone=three.z;
    // One the water all but covers is left out: its flat top lay on the water like a chip.
    return stone.at.y+0.3*stone.reach.y>0.0;
}
vec3 stoneTurned(Stone stone, vec3 v) {
    return vec3(stone.turn.x*v.x-stone.turn.y*v.z,v.y,stone.turn.y*v.x+stone.turn.x*v.z);
}
// Pixels a unit of the world covers at a point (the shorter card side's scale), 0 behind the eye.
float stonePixels(vec3 at) {
    float w=(blk_WaveformStones.uMvp*vec4(at,1.0)).w;
    return w<=1e-3?0.0:0.5*blk_WaveformStones.uViewport.y*length(vec3(blk_WaveformStones.uMvp[0][1],blk_WaveformStones.uMvp[1][1],blk_WaveformStones.uMvp[2][1]))/w;
}
// Far off a stone shrinks into the ground it lies on, which is drawn rough there.
float stoneShown(float widePixels) { return smoothstep(2.0,5.5,widePixels); }
int stoneLevel(float widePixels) {
    int level=0;
    while(level<STONE_LEVEL_END.length() && widePixels>=STONE_LEVEL_END[level]) level++;
    return level;
}
// A round's vertices: a wedge has one more than its sides, a whole stone closes on its first.
int stoneRound(int level) { return STONE_LEVEL[level].x+(STONE_LEVEL[level].w>1?1:0); }
// Vertex `index` of a stone's wedge at a fineness: where it stands in the stone (`local`, on the cut ball) and in the world.
void stoneVertex(Stone stone, int level, int part, int index, out vec3 world, out vec3 local) {
    ivec4 form=STONE_LEVEL[level];
    int each=stoneRound(level), ring=index==0?0:1+(index-1)/each, side=(index==0?0:(index-1)%each)+part*form.x;
    float down=1.5707963*float(min(ring,form.y-1))/float(form.y-1);
    float around=6.2831853*(float(side)+0.5*float(min(ring,form.y-1)&1))/float(form.x*form.w);
    vec3 way=vec3(sin(down)*cos(around),cos(down),sin(down)*sin(around));
    local=way/stoneFace(way,stone.shape).w;
    world=stone.at+stoneTurned(stone,local*stone.reach);
    if(ring==form.y) {
        // The bank it lies in falls away from it: straight down, a far stone alone stood as a post.
        float foot=min(-0.04,world.y);
        world.xz+=normalize(world.xz-stone.at.xz+vec2(1e-6))*0.9*(world.y-foot);
        world.y=foot;
    }
}
// The three vertices of a wedge's triangle, facing out.
ivec3 stoneTriangle(int level, int index) {
    int n=STONE_LEVEL[level].x, each=stoneRound(level);
    if(index<n) return ivec3(0,1+(index+1)%each,1+index);
    index-=n;
    int start=1+(index/(2*n))*each, side=(index%(2*n))>>1, next=(side+1)%each;
    return (index&1)==0?ivec3(start+side,start+next,start+each+side):ivec3(start+next,start+each+next,start+each+side);
}
int stoneVertices(int level) { return 1+stoneRound(level)*STONE_LEVEL[level].y; }
int stoneTriangles(int level) { return STONE_LEVEL[level].x*(2*STONE_LEVEL[level].y-1); }
// Which of `size.x` by `size.y` places comes at `index`, row by row away from the eye (a clip position's w is how deep a
// point lies in the view). Tiles come so and a tile's stones too, so what the nearer cover is never shaded: a stone's
// pixel is a dear one.
ivec2 stoneNearest(int index, ivec2 size) {
    vec2 deeper=vec2(blk_WaveformStones.uMvp[0][3],blk_WaveformStones.uMvp[2][3]);
    ivec2 at=abs(deeper.x)>abs(deeper.y)?ivec2(index/size.y,index%size.y):ivec2(index%size.x,index/size.x);
    if(deeper.x<0.0) at.x=size.x-1-at.x;
    if(deeper.y<0.0) at.y=size.y-1-at.y;
    return at;
}
// Tile `index` of all the grades': its grade and its first cell; grade 3 past the last.
ivec3 stoneTile(int index) {
    for(int grade=0;grade<3;grade++) {
        ivec4 tiles=ivec4(blk_WaveformStones.uStoneTiles[grade]);
        int count=tiles.z*tiles.w;
        if(index<count) return ivec3((tiles.xy+stoneNearest(index,tiles.zw))*STONE_TILE_CELLS,grade);
        index-=count;
    }
    return ivec3(0,0,3);
}

layout(local_size_x=64) in;

// `ends`: where each fineness's stones end in the list of the tile's cells. The finest stand first: they are the largest
// on screen and hide the most.
struct StoneTile { ivec2 cell; int grade; uint ends[6]; uint cells[16]; };
taskPayloadSharedEXT StoneTile tile;

int stonesBefore(int level) { return level+1<STONE_LEVEL.length()?int(tile.ends[level+1]):0; }
// The workgroups that draw a fineness's stones.
int stoneGroups(int level) {
    int each=STONE_LEVEL[level].z;
    return (int(tile.ends[level])-stonesBefore(level)+each-1)/each*STONE_LEVEL[level].w;
}

shared uint standing[12];            // for each fineness a bit for each place of the tile where a stone of it stands

shared uint list[64];
bool tileSeen(vec3 middle, float radius) {
    vec4 rows[4];
    for(int r=0;r<4;r++) rows[r]=vec4(blk_WaveformStones.uMvp[0][r],blk_WaveformStones.uMvp[1][r],blk_WaveformStones.uMvp[2][r],blk_WaveformStones.uMvp[3][r]);
    for(int side=0;side<4;side++) {
        vec4 plane=rows[3]+((side&1)==0?1.0:-1.0)*rows[side>>1];
        if(dot(plane,vec4(middle,1.0))<-radius*length(plane.xyz)) return false;
    }
    return dot(rows[3],vec4(middle,1.0))>-radius;
}
void main() {
    int me=int(gl_LocalInvocationIndex);
    if(me<standing.length()) standing[me]=0u;
    barrier();
    ivec3 place=stoneTile(int(gl_WorkGroupID.x));
    int grade=place.z;
    float wide=grade<3?STONE_GRADE[grade].x*blk_WaveformStones.uStones.x:1.0, span=0.5*float(STONE_TILE_CELLS)*wide;
    vec3 middle=vec3((vec2(place.xy)+0.5*float(STONE_TILE_CELLS))*wide,0.0).xzy;
    float away=max(dot(vec4(blk_WaveformStones.uMvp[0][3],blk_WaveformStones.uMvp[1][3],blk_WaveformStones.uMvp[2][3],blk_WaveformStones.uMvp[3][3]),vec4(middle,1.0))-span,1e-2);
    float pixels=2.0*(grade<3?STONE_GRADE[grade].z*wide:0.0)*stonePixels(middle);
    ivec2 at=stoneNearest(me,ivec2(STONE_TILE_CELLS));
    int level=-1;
    if(grade<3 && tileSeen(middle,1.6*span+wide) && (pixels>2.0 || away<span)) {
        Stone stone;
        if(stoneIn(grade,place.xy+at,stone)) level=stoneLevel(2.0*stone.reach.x*stonePixels(stone.at));
    }
    if(level>=0) atomicOr(standing[2*level+(me>>5)],1u<<(me&31));
    barrier();
    uint kept=0u;
    for(int k=STONE_LEVEL.length()-1;k>=0;k--) {
        if(k==level) list[int(kept)+bitCount(standing[2*k+(me>>5)]&((1u<<(me&31))-1u))+(me<32?0:bitCount(standing[2*k]))]=uint(at.x+at.y*STONE_TILE_CELLS);
        kept+=uint(bitCount(standing[2*k])+bitCount(standing[2*k+1]));
        if(me==0) tile.ends[k]=kept;
    }
    barrier();
    if(me<16) {
        uint word=0u;
        for(int k=0;k<4;k++) if(uint(4*me+k)<kept) word|=list[4*me+k]<<(8*k);
        tile.cells[me]=word;
    }
    if(me==0) { tile.cell=place.xy; tile.grade=grade; }
    barrier();
    int groups=0;
    for(int k=0;k<STONE_LEVEL.length();k++) groups+=stoneGroups(k);
    EmitMeshTasksEXT(uint(groups),1,1);
}
