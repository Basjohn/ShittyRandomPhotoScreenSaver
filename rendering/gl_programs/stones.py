"""Loose stones on rough ground as real geometry (N6.7), for any mode that has a ground: Waveform's wet floor first, a
street in the rain later.

A stone is a ball cut by a few flat planes whose edges are worn (``STONE_SHAPE_GLSL``): one function says how far the cut
ball reaches and which way it faces there, so the mesh gives a stone's outline on few triangles and each pixel works out
the very same cuts for its own light. Stones stand in the cells of three grids, one a grade (large stones, pebbles,
grit), each cell its own size, turn, shape and place from its number alone: nothing is stored and nothing moves. Below
its widest ring a stone's sides fall away to the ground as the bank it lies in, so no light shows under a pile of them.

The mode gives ``stoneGround(xz)``, how high its ground stands over the plane it is drawn on (below 0: under water, where
no stone is drawn), its block with the members named here, and the light (``rendering.gl_programs.waveform_stones``).

A workgroup of the task stage takes a tile of 8 by 8 cells: out of view, too far to see or under water it sends
nothing; else each of its stones goes to a mesh workgroup of the fineness that stone's own size on screen asks for. The
vertex form draws one stone an instance at one fineness, for a device without mesh shaders; ``uStoneTiles`` lists the
large grades first, so it draws those and leaves out the grit.

Members: ``uStones`` (size, how much of each grade stands: large, pebbles, grit), ``uStoneTiles[3]`` (each grade's first
tile x and z, tiles across and deep), and the mode's ``uMvp``, ``uViewport``."""
from __future__ import annotations

import math
import random
from functools import lru_cache

#: The grades, large to small: a cell's width (world, at size 1), a stone's half width in cells from the smallest to the
#: largest, and how much larger stones gather in drifts (0: spread evenly).
GRADES = ((2.6, .10, .56, .85), (.72, .16, .74, .9), (.15, .34, .92, 0.))
TILE_CELLS = 8
SHAPES, CUTS = 10, 9
#: Each fineness: the sides one mesh workgroup draws, rings from the top to the ground, the stones it draws, and the
#: workgroups one stone is shared by, a wedge each. A round of n sides lies off its circle by 5/n^2 of the radius: the
#: widths below (pixels, where each fineness ends) keep an outline within a pixel of it.
LEVELS = ((4, 2, 12, 1), (6, 3, 6, 1), (10, 5, 2, 1), (16, 7, 1, 1), (12, 10, 1, 2), (10, 12, 1, 4))
LEVEL_ENDS = (8., 18., 44., 110., 240.)
MAX_VERTICES = max((1+(sides+(parts > 1))*rings)*stones for sides, rings, stones, parts in LEVELS)
MAX_TRIANGLES = max(sides*(2*rings-1)*stones for sides, rings, stones, _parts in LEVELS)
#: Of the vertex form's stones: their fineness.
PLAIN_LEVEL = 1
PLAIN_VERTICES = 3*LEVELS[PLAIN_LEVEL][0]*(2*LEVELS[PLAIN_LEVEL][1]-1)


def _cuts() -> list[tuple[float, float, float, float]]:
    """Every shape's planes: (normal, how far out it cuts), spread over the ball with more of them on its upper half."""
    turn, cuts = random.Random(20261222), []
    for _shape in range(SHAPES):
        spin = turn.uniform(0., math.tau)
        for k in range(CUTS):
            up = min(.98, max(-.45, .96-1.42*(k+.5)/CUTS+turn.uniform(-.16, .16)))
            around = spin+k*math.pi*(3.-math.sqrt(5.))+turn.uniform(-.35, .35)
            flat = math.sqrt(1.-up*up)
            cuts.append((flat*math.cos(around), up, flat*math.sin(around), turn.uniform(.5, .86)))
    return cuts


def _floats(rows) -> str:
    return ",".join("vec4("+",".join(f"{v:.4f}" for v in row)+")" for row in rows)


STONE_SHAPE_GLSL = f"""
const int STONE_CUTS={CUTS};
const vec4 STONE_CUT[{SHAPES*CUTS}]=vec4[{SHAPES*CUTS}]({_floats(_cuts())});
""" + """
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
"""

STONE_FIELD_GLSL = f"""
const vec4 STONE_GRADE[3]=vec4[3]({_floats(GRADES)});
const int STONE_TILE_CELLS={TILE_CELLS};
const ivec4 STONE_LEVEL[{len(LEVELS)}]=ivec4[{len(LEVELS)}]({",".join(f"ivec4{level}" for level in LEVELS)});
const float STONE_LEVEL_END[{len(LEVEL_ENDS)}]=float[{len(LEVEL_ENDS)}]({",".join(map(str, LEVEL_ENDS))});
const int STONE_SHAPES={SHAPES};
""" + """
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
    float wide=kind.x*uStones.x;
    stone.at=vec3((vec2(cell)+0.5+0.8*(one.xy-0.5))*wide,0.0).xzy;
    // The large ones gather: more of them where a broad noise is high.
    float share=uStones[1+grade]*mix(1.0,2.0*smoothstep(0.35,0.75,wetNoise(stone.at.xz*0.13+vec2(41.7,8.3))),kind.w);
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
    float w=(uMvp*vec4(at,1.0)).w;
    return w<=1e-3?0.0:0.5*uViewport.y*length(vec3(uMvp[0][1],uMvp[1][1],uMvp[2][1]))/w;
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
    vec2 deeper=vec2(uMvp[0][3],uMvp[2][3]);
    ivec2 at=abs(deeper.x)>abs(deeper.y)?ivec2(index/size.y,index%size.y):ivec2(index%size.x,index/size.x);
    if(deeper.x<0.0) at.x=size.x-1-at.x;
    if(deeper.y<0.0) at.y=size.y-1-at.y;
    return at;
}
// Tile `index` of all the grades': its grade and its first cell; grade 3 past the last.
ivec3 stoneTile(int index) {
    for(int grade=0;grade<3;grade++) {
        ivec4 tiles=ivec4(uStoneTiles[grade]);
        int count=tiles.z*tiles.w;
        if(index<count) return ivec3((tiles.xy+stoneNearest(index,tiles.zw))*STONE_TILE_CELLS,grade);
        index-=count;
    }
    return ivec3(0,0,3);
}
"""

#: What the mesh and vertex stages give the pixels: the place, the place in the stone, (its turn, shape and tone) and (its
#: half widths, how high its widest ring stands).
STONE_OUTPUTS = (("vec3", "vWorld"), ("vec3", "vLocal"), ("flat vec4", "vStone"), ("flat vec4", "vReach"))

_PAYLOAD = f"""
// `ends`: where each fineness's stones end in the list of the tile's cells. The finest stand first: they are the largest
// on screen and hide the most.
struct StoneTile {{ ivec2 cell; int grade; uint ends[{len(LEVELS)}]; uint cells[16]; }};
taskPayloadSharedEXT StoneTile tile;
""" + """
int stonesBefore(int level) { return level+1<STONE_LEVEL.length()?int(tile.ends[level+1]):0; }
// The workgroups that draw a fineness's stones.
int stoneGroups(int level) {
    int each=STONE_LEVEL[level].z;
    return (int(tile.ends[level])-stonesBefore(level)+each-1)/each*STONE_LEVEL[level].w;
}
"""

STONES_TASK_MAIN = """
layout(local_size_x=64) in;
""" + _PAYLOAD + f"""
shared uint standing[{2*len(LEVELS)}];            // for each fineness a bit for each place of the tile where a stone of it stands
""" + """
shared uint list[64];
bool tileSeen(vec3 middle, float radius) {
    vec4 rows[4];
    for(int r=0;r<4;r++) rows[r]=vec4(uMvp[0][r],uMvp[1][r],uMvp[2][r],uMvp[3][r]);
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
    float wide=grade<3?STONE_GRADE[grade].x*uStones.x:1.0, span=0.5*float(STONE_TILE_CELLS)*wide;
    vec3 middle=vec3((vec2(place.xy)+0.5*float(STONE_TILE_CELLS))*wide,0.0).xzy;
    float away=max(dot(vec4(uMvp[0][3],uMvp[1][3],uMvp[2][3],uMvp[3][3]),vec4(middle,1.0))-span,1e-2);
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
"""

STONES_MESH_MAIN = f"""
layout(local_size_x=32) in;
layout(triangles,max_vertices={MAX_VERTICES},max_primitives={MAX_TRIANGLES}) out;
""" + _PAYLOAD + "".join(f"layout(location={at}) {kind.replace('flat ', 'flat out ') if kind.startswith('flat') else 'out '+kind} {name}[];\n"
                        for at, (kind, name) in enumerate(STONE_OUTPUTS)) + f"""
shared Stone stones[{max(level[2] for level in LEVELS)}];
""" + """
void main() {
    int me=int(gl_LocalInvocationIndex), group=int(gl_WorkGroupID.x), level=STONE_LEVEL.length()-1;
    while(level>0 && group>=stoneGroups(level)) group-=stoneGroups(level--);
    int each=STONE_LEVEL[level].z, parts=STONE_LEVEL[level].w, part=group%parts;
    int first=stonesBefore(level)+(group/parts)*each, count=min(each,int(tile.ends[level])-first);
    if(me<count) {
        int which=first+me;
        int cell=int((tile.cells[which>>2]>>(8*(which&3)))&255u);
        Stone stone;
        stoneIn(tile.grade,tile.cell+ivec2(cell%STONE_TILE_CELLS,cell/STONE_TILE_CELLS),stone);
        float shown=stoneShown(2.0*stone.reach.x*stonePixels(stone.at));
        stone.at.y-=(1.0-shown)*0.8*stone.reach.y; stone.reach*=shown;
        stones[me]=stone;
    }
    barrier();
    int vertices=stoneVertices(level), triangles=stoneTriangles(level);
    SetMeshOutputsEXT(uint(vertices*count),uint(triangles*count));
    for(int v=me;v<vertices*count;v+=32) {
        Stone stone=stones[v/vertices];
        vec3 world,local;
        stoneVertex(stone,level,part,v%vertices,world,local);
        gl_MeshVerticesEXT[v].gl_Position=stone.reach.x>0.0?srpssTargetClip(uMvp*vec4(world,1.0),uViewport,u_target_px)
                                                           :vec4(2.0,2.0,2.0,1.0);
        vWorld[v]=world; vLocal[v]=local;
        vStone[v]=vec4(stone.turn,float(stone.shape),stone.tone); vReach[v]=vec4(stone.reach,stone.at.y);
    }
    for(int t=me;t<triangles*count;t+=32)
        gl_PrimitiveTriangleIndicesEXT[t]=uvec3(stoneTriangle(level,t%triangles)+vertices*(t/triangles));
}
"""

STONES_VERTEX_MAIN = "".join(f"{kind.replace('flat ', 'flat out ') if kind.startswith('flat') else 'out '+kind} {name};\n"
                             for kind, name in STONE_OUTPUTS) + f"""
const int PLAIN_LEVEL={PLAIN_LEVEL};
""" + """
void main() {
    int cells=STONE_TILE_CELLS*STONE_TILE_CELLS, cell=gl_InstanceID%cells;
    ivec3 place=stoneTile(gl_InstanceID/cells);
    Stone stone;
    vWorld=vec3(0.0); vLocal=vec3(0.0,1.0,0.0); vStone=vec4(0.0); vReach=vec4(1.0);
    gl_Position=vec4(2.0,2.0,2.0,1.0);
    if(place.z>2 || !stoneIn(place.z,place.xy+ivec2(cell%STONE_TILE_CELLS,cell/STONE_TILE_CELLS),stone)) return;
    float shown=stoneShown(2.0*stone.reach.x*stonePixels(stone.at));
    if(shown<=0.0) return;
    stone.at.y-=(1.0-shown)*0.8*stone.reach.y; stone.reach*=shown;
    stoneVertex(stone,PLAIN_LEVEL,0,stoneTriangle(PLAIN_LEVEL,gl_VertexID/3)[gl_VertexID%3],vWorld,vLocal);
    vStone=vec4(stone.turn,float(stone.shape),stone.tone); vReach=vec4(stone.reach,stone.at.y);
    gl_Position=srpssTargetClip(uMvp*vec4(vWorld,1.0),uViewport,u_target_px);
}
"""


#: The rays into the card the tiles are found by: 5 across, 17 up.
_RAYS = tuple((x, y) for x in (-1., -.5, 0., .5, 1.) for y in (.125*step-1. for step in range(17)))


def stone_tiles(mvp, eye, card_height: float, size: float, shares, *, smallest: float = 3.2, limit: int = 1600) -> list:
    """Each grade's tiles over the ground (y 0) the camera sees, as far off as its largest stones are ``smallest`` pixels
    wide on a card ``card_height`` pixels high: (first tile x, first tile z, across, deep), whole numbers, so the same
    view gives the same tiles. ``mvp``: column-major; a grade with no share has none; at most ``limit`` a grade.

    Asked for with every picture, on the interface's thread: a camera that holds gets the last answer back."""
    return list(_seen_tiles(tuple(map(float, mvp)), tuple(map(float, eye)), float(card_height), float(size),
                            tuple(map(float, shares)), smallest, limit))


@lru_cache(maxsize=4)                                        # a card on each of four displays
def _seen_tiles(mvp, eye, card_height, size, shares, smallest, limit) -> tuple:
    import numpy as np

    matrix = np.asarray(mvp, float).reshape(4, 4, order="F")
    back, eye, deeper = np.linalg.inv(matrix), np.asarray(eye, float), matrix[3, :3]
    scale = .5*card_height*np.linalg.norm(matrix[1, :3])
    rays = np.array(_RAYS)
    far = rays[:, :1]*back[:, 0]+rays[:, 1:]*back[:, 1]+.9*back[:, 2]+back[:, 3]
    ways = far[:, :3]/far[:, 3:]-eye
    ways = np.where((ways*deeper).sum(1, keepdims=True) < 0., -ways, ways)
    ways = ways[ways[:, 1]*eye[1] < 0.]
    ways = ways*(-eye[1]/ways[:, 1:2])                       # to where each meets the ground
    along = np.maximum((ways*deeper).sum(1), 1e-6)           # how deep in the view that is
    ground, stands = ways[:, ::2], eye[::2]
    tiles = []
    for (cell, _low, high, _drift), share in zip(GRADES, shares):
        wide = cell*size
        reach = min(scale*2.*high*wide/smallest, 400.)
        if share <= 0. or not len(ways):
            tiles.append((0., 0., 0., 0.))
            continue
        tile = TILE_CELLS*wide
        while True:
            ends = stands+ground*np.minimum(1., reach/along)[:, None]
            low, high_end = np.floor((ends.min(0)-wide)/tile), np.floor((ends.max(0)+wide)/tile)
            across, deep = (high_end-low+1.)
            if across*deep <= limit:
                break
            reach *= .85
        tiles.append((float(low[0]), float(low[1]), float(across), float(deep)))
    return tuple(tiles)


__all__ = ["CUTS", "GRADES", "LEVELS", "LEVEL_ENDS", "MAX_TRIANGLES", "MAX_VERTICES", "PLAIN_VERTICES", "SHAPES", "STONES_MESH_MAIN",
           "STONES_TASK_MAIN", "STONES_VERTEX_MAIN", "STONE_FIELD_GLSL", "STONE_OUTPUTS", "STONE_SHAPE_GLSL", "TILE_CELLS",
           "stone_tiles"]
