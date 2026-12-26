"""The stones' own task and mesh stages (``rendering.gl_programs.stones``) drawing a list in place of a picture: every
stone a dot of its own, or every tile a dot that says whether its stones came in order. Only where a corner stands is
the test's (``stoneVertex``); which stones are sent, in what order and in how many workgroups is the product's text."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from rendering.gl_programs.stones import (GRADES, PLAIN_VERTICES, STONE_FIELD_GLSL, STONE_OUTPUTS, STONE_SHAPE_GLSL,
                                          STONES_MESH_MAIN, STONES_TASK_MAIN, STONES_VERTEX_MAIN, TILE_CELLS)
from rendering.gl_programs.wet_ground import WET_GROUND_GLSL

TILES = 6                                       # the picture has room for so many a side
SET = (4, TILES)                                # tiles across and deep: unlike, as the product's sets are
CELLS, APART = TILES*TILE_CELLS, 4              # a dot each cell, so many pixels apart
SIDE = CELLS*APART

_BLOCK = """
layout(std140, binding = 18) uniform Told {
    mat4 u_mvp; vec4 u_stones; vec4 u_stone_tiles[3]; vec2 u_viewport; vec2 u_axis; float u_wide;
};
#define uMvp u_mvp
#define uStones u_stones
#define uStoneTiles u_stone_tiles
#define uViewport u_viewport
"""
#: ``%s``: where a stone's dot lies and how deep.
_CORNER = """
#define srpssTargetClip(clip,viewport,target) vec4(PLACE.xy/%d.0*2.0-1.0,PLACE.z,1.0)
""" % SIDE + """
void stoneVertex(Stone stone, int level, int part, int index, out vec3 world, out vec3 local) {
    ivec2 cell=ivec2(floor(stone.at.xz/u_wide))-ivec2(u_stone_tiles[0].xy+u_stone_tiles[1].xy+u_stone_tiles[2].xy)*STONE_TILE_CELLS;
    ivec2 within=cell%%STONE_TILE_CELLS, tile=cell/STONE_TILE_CELLS;
    int each=stoneRound(level), ring=index==0?0:1+(index-1)/each, side=(index==0?0:(index-1)%%each)+part*STONE_LEVEL[level].x;
    float around=6.2831853*float(side)/float(STONE_LEVEL[level].x*STONE_LEVEL[level].w);
    local=vec3(float(level+1),float(stoneLevel(2.0*stone.reach.x*stonePixels(stone.at))+1),2.0*stone.reach.x*stonePixels(stone.at));
    world=vec3(vec2(%s)*float(DOTS)+0.5+(ring==0?vec2(0.13,0.07):1.4*vec2(cos(around),sin(around))),%s);
}
"""
_SENT = ("cell", "0.5")
#: A tile's stones of one fineness on one dot, a row further off a little deeper: drawn in order, only the first is let
#: through.
_ORDER = ("tile*STONE_TILE_CELLS+ivec2(level,0)", "0.1+0.1*(3.5+dot(vec2(within)-3.5,u_axis))")
_GROUND = "float stoneGround(vec2 xz) { return 0.3+0.5*sin(xz.x*0.9)*cos(xz.y*0.7); }\n"


def _texts() -> dict[str, str]:
    field = re.sub(r"\bvoid stoneVertex\(", "void stoneVertexDrawn(", STONE_FIELD_GLSL)

    def head(where, version, place="world"):
        corner = (_CORNER % where).replace("DOTS", str(APART)).replace("PLACE", place)
        return version + _BLOCK + "const vec2 u_target_px=vec2(1.0);\n" + WET_GROUND_GLSL + _GROUND + STONE_SHAPE_GLSL + field + corner

    meshes = "#version 460\n#extension GL_EXT_mesh_shader : require\n"
    whole = "#version 460\n#define gl_InstanceID gl_InstanceIndex\n#define gl_VertexID gl_VertexIndex\n"
    vertex = STONES_VERTEX_MAIN
    for at, (_kind, name) in enumerate(STONE_OUTPUTS):
        vertex = re.sub(rf"^((?:flat )?out \w+ {name};)", rf"layout(location={at}) \1", vertex, flags=re.M)
    inputs = "".join(f"layout(location={at}) {kind.replace('flat ', 'flat in ') if kind.startswith('flat') else 'in '+kind} {name};\n"
                     for at, (kind, name) in enumerate(STONE_OUTPUTS))
    return {"sent.mesh": head(_SENT, meshes)+STONES_MESH_MAIN, "sent.task": head(_SENT, meshes)+STONES_TASK_MAIN,
            "order.mesh": head(_ORDER, meshes)+STONES_MESH_MAIN, "each.vert": head(_SENT, whole, "vWorld")+vertex,
            "told.frag": "#version 460\n"+_BLOCK+inputs+"layout(location=0) out vec4 told;\n"
                         "void main() { told=vec4(1.0,vLocal)+0.0*(vStone+vReach+vWorld.xyzx+u_wide); }\n"}


class Told:
    """The stages on the process's core. ``each``: every cell's stone once, drawn an instance each by the product's
    vertex form; ``sent``: what the task and mesh stages draw of the same; ``order``: how many stones of each tile (the
    dot's row and column) and fineness (so many columns on) were let through (one, in order)."""

    def __init__(self, core, folder: Path) -> None:
        import sys

        harness = str(Path(__file__).resolve().parents[1]/"native"/"core"/"python")
        if harness not in sys.path:
            sys.path.insert(0, harness)
        import probe_rings
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtQml import QQmlEngine
        from round_harness import Bench, Run
        from rendering.native.mode import (BlendState, MeshShader, ModePass, ModeTarget, PassGeometry, TargetAttachment)
        from tools.mesh_shader_bake import compile_stage

        packs = {name: compile_stage(text, name) if name.endswith((".mesh", ".task")) else
                 probe_rings.bake(text, f"stones_{name}", folder) for name, text in _texts().items()}
        added = BlendState(("add", "one", "one"), ("add", "one", "one"))

        def drawn(name, geometry, **depth):
            return ModePass(name, packs["told.frag"], added, target=name, geometry=geometry, **depth)

        def stages(mesh):
            return PassGeometry(mesh_shader=MeshShader(packs[mesh], ("groups", 1, 1), packs["sent.task"]))

        targets = [ModeTarget(name, (TargetAttachment("colour", "rgba16f"),), size=(SIDE, SIDE), depth=name == "order",
                              allocation="exact") for name in ("each", "sent", "order")]
        passes = [drawn("each", PassGeometry(packs["each.vert"], vertices=PLAIN_VERTICES, instances="draws")),
                  drawn("sent", stages("sent.mesh")),
                  drawn("order", stages("order.mesh"), depth_test="less", depth_write=True),
                  ModePass("show", probe_rings.bake("#version 440\nlayout(location=0) out vec4 c;\nvoid main() { c=vec4(0.0); }\n",
                                                    "stones_show.frag", folder), "replace")]
        self._run = Run(Bench(core, QQmlEngine(), QCoreApplication.instance(), packs, True, folder), passes, targets,
                        self.settings(1, 1., np.eye(4), (0., 1.)))

    def __enter__(self):
        return self

    def __exit__(self, *problem):
        self._run.__exit__(*problem)

    @staticmethod
    def settings(grade: int, size: float, mvp, axis, height: float = 2160.) -> dict:
        tiles = [v for k in range(3) for v in ((-SET[0]//2, -SET[1]//2, *SET) if k == grade else (0,)*4)]
        return {"u_mvp": np.asarray(mvp, float).flatten(order="F").tolist(), "u_stones": [size, 1., 1., 1.],
                "u_stone_tiles": [float(v) for v in tiles], "u_viewport": [height*16./9., height],
                "u_axis": [float(v) for v in axis], "u_wide": GRADES[grade][0]*size, "groups": float(SET[0]*SET[1]),
                "draws": float(SET[0]*SET[1]*TILE_CELLS**2)}

    def read(self, *asked, **more) -> dict[str, np.ndarray]:
        """Each picture's dots, rows by z: (count, the fineness drawn at and the one the stone's own size asks for, both
        from 1, its width in pixels)."""
        got = self._run.read(self.settings(*asked, **more))
        return {name: got[f"{name}.colour"]["array"][::APART, ::APART].astype(float)
                for name in ("each", "sent", "order")}
