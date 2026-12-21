"""Shadows in the native core (N4.h, Docs/Tasks/Design/N4_h_Shadows.md; ABI 83, Vulkan): the depth-only target, the
comparing sampler and the depth bias, then the light's view and both ways of reading it
(``rendering.native.light_fit``, ``rendering.gl_programs.light_view_glsl``). The wiring is
``tests/test_native_core_shadow_maps.py``'s; this is the GPU's side, about a minute.

Rounds:
  compare     eight columns drawn at known depths, one of them never drawn, read by all four comparisons at eight
              references: each texel exactly "reference <compare> stored"; a linear sampler between two columns gives
              the lit half.
  runs        a map drawn in two runs with another target between: both are in it; the next frame starts from a clear
              map, with nothing drawn too.
  persistent  a map keyed by the record: kept whole at one key, drawn again at a new one.
  bias        the constant and the slope each move the stored depth by the number worked out by hand.
  refusals    everything the core must not draw, by its own reason; a device that does not filter a depth refuses the
              linear comparison and draws the nearest one.
  solid       boxes, a leaning plate, a ball and a floor under suns high and low: the map's answer against rays cast at
              the same shapes, nothing speckled with its own shadow and no light let in at a contact, one tap and wide;
              the bounds breathing leave every pixel as it was, and a view that is not snapped does not.
  through     see-through sheets over a floor: the light left under one and under two by how much the second adds, an edge that widens with the
              sheet's height, and the same stillness.
  refused     (OpenGL) a depth-only target and a comparing sampler, each refused by its reason.

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/shadow_map_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\Temp\\Scratch\\SRPSS\\native_spike\\validation_layers\\extracted [--rounds solid through]
Evidence: .artifacts/evidence/native_core/shadow_maps/<date>_<label>/summary.json, and the pictures of the last two
rounds beside it. The verdict is the last line.
"""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import round_harness  # noqa: E402
from round_harness import APIS, Bench, Run  # noqa: E402
import host_check  # noqa: E402

from rendering.gl_programs.light_view_glsl import (HIGH_LIGHTER, NEAR_LAYERS, LIGHT_DEPTH_GLSL, LIGHT_THROUGH_BLEND, LIGHT_THROUGH_CLEAR,  # noqa: E402
                                                   LIGHT_THROUGH_FORMAT, LIGHT_THROUGH_GLSL, LIGHT_VIEW_GLSL)

COLUMNS = 8
#: The depths of the columns; the last is left undrawn (the clear's 1).
DEPTHS = (0.0, 0.125, 0.25, 0.375, 0.5, 0.75, 1.0, None)
REFERENCES = (0.0, 0.125, 0.1875, 0.25, 0.5, 0.625, 0.75, 1.0)
COMPARES = ("less", "less_equal", "greater", "greater_equal")

# ------------------------------------------------------------------------------------------------- the harness's shaders

NOTHING_FRAG = "#version 440\nvoid main() {}\n"
#: %(u)s: the member names' suffix (a member holds one value in every pass that declares it).
COLUMNS_VERT = """#version 440
layout(std140, binding = 18) uniform Columns%(u)s { vec4 u_depths%(u)s[2]; float u_first%(u)s; float u_lean%(u)s; };
void main()
{
    int column = gl_InstanceIndex + int(u_first%(u)s);
    vec2 corner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1));
    float depth = u_depths%(u)s[column >> 2][column & 3] + u_lean%(u)s * corner.x;
    gl_Position = vec4((float(column) + corner.x) / 8.0 * 2.0 - 1.0, corner.y * 2.0 - 1.0, depth, 1.0);
}
"""
STORED_FRAG = """#version 440
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D u_map;
void main() { colour = vec4(texelFetch(u_map, ivec2(gl_FragCoord.xy), 0).r, 0.0, 0.0, 1.0); }
"""
COMPARE_FRAG = """#version 440
// A row a reference, a column the map's; u_offset moves the read between two columns.
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2DShadow u_map;
layout(std140, binding = 18) uniform Compare { vec4 u_references[2]; };
const float OFFSET = %(offset)s;
void main()
{
    int row = int(gl_FragCoord.y);
    vec2 uv = vec2((floor(gl_FragCoord.x) + 0.5 + OFFSET) / 8.0, 0.5);
    colour = vec4(textureLod(u_map, vec3(uv, u_references[row >> 2][row & 3]), 0.0), 0.0, 0.0, 1.0);
}
"""
SHOW_FRAG = """#version 440
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
void main() { colour = vec4(vUv, 0.5, 1.0); }
"""
WRITES_FRAG = """#version 440
layout(location = 0) out vec4 colour;
void main() { colour = vec4(1.0); }
"""

SOLIDS_BLOCK = """
layout(std140, binding = 18) uniform Solids {
    mat4 u_light;       // world to the map
    mat4 u_camera;      // world to clip (Vulkan's)
    vec4 u_sun;         // the way the light travels; w: the sun's width (its angle's tangent; 0: one radius everywhere)
    vec4 u_filter;      // a texel in the world, the disc's radius in texels, its taps, the map's reach
    vec4 u_look;        // 0 the picture, 1 the map's answer beside the rays'; the first solid that casts; its bias off
};
"""
SOLIDS_GLSL = """
// Five solids: 0 the floor, 1 a post, 2 a plate leaning over, 3 a slab lifted off the floor, 4 a ball.
const vec3 BOX_AT[3] = vec3[3](vec3(-1.6, 0.6, -0.2), vec3(0.1, 0.55, -0.7), vec3(1.7, 0.9, 0.5));
const vec3 BOX_HALF[3] = vec3[3](vec3(0.12, 0.6, 0.12), vec3(0.7, 0.03, 0.5), vec3(0.6, 0.05, 0.4));
const vec4 BALL = vec4(0.35, 0.42, 0.75, 0.42);
mat3 boxTurn(int box)
{
    float tilt = box == 1 ? 0.7 : 0.0, yaw = box == 0 ? 0.4 : box == 2 ? 0.3 : 0.15;
    mat3 lean = mat3(cos(tilt), sin(tilt), 0.0, -sin(tilt), cos(tilt), 0.0, 0.0, 0.0, 1.0);
    return mat3(cos(yaw), 0.0, -sin(yaw), 0.0, 1.0, 0.0, sin(yaw), 0.0, cos(yaw)) * lean;
}
"""
SOLIDS_VERT = """#version 440
layout(location = 0) out vec3 vWorld;
layout(location = 1) out vec3 vNormal;
""" + SOLIDS_BLOCK + SOLIDS_GLSL + LIGHT_VIEW_GLSL + """
const int RINGS = 48, SIDES = 96;
void main()
{
    int solid = gl_InstanceIndex + int(CASTS ? u_look.y : 0.0), vertex = gl_VertexIndex;
    int corner = vertex % 6;
    vec2 at = vec2(corner == 1 || corner == 2 || corner == 4 ? 1.0 : 0.0, corner == 2 || corner == 4 || corner == 5 ? 1.0 : 0.0);
    vWorld = vec3(0.0); vNormal = vec3(0.0, 1.0, 0.0);
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    if (solid == 0) {
        if (vertex >= 6) return;
        vWorld = vec3(at.x * 12.0 - 6.0, 0.0, at.y * 12.0 - 6.0);
    } else if (solid <= 3) {
        if (vertex >= 36) return;
        int face = vertex / 6, axis = face >> 1;
        float side = (face & 1) == 0 ? -1.0 : 1.0;
        vec3 local = vec3(0.0), normal = vec3(0.0);
        local[axis] = side; normal[axis] = side;
        local[(axis + 1) % 3] = at.x * 2.0 - 1.0; local[(axis + 2) % 3] = at.y * 2.0 - 1.0;
        mat3 turn = boxTurn(solid - 1);
        vWorld = BOX_AT[solid - 1] + turn * (local * BOX_HALF[solid - 1]);
        vNormal = turn * normal;
    } else {
        int quad = vertex / 6;
        if (quad >= RINGS * SIDES) return;
        float around = (float(quad % SIDES) + at.x) / float(SIDES) * 6.28318530718;
        float up = (float(quad / SIDES) + at.y) / float(RINGS) * 3.14159265359;
        vNormal = vec3(sin(up) * cos(around), cos(up), sin(up) * sin(around));
        vWorld = BALL.xyz + BALL.w * vNormal;
    }
    gl_Position = CASTS ? lightClip(lightPlace(u_light, vWorld)) : u_camera * vec4(vWorld, 1.0);
}
"""
SOLIDS_VERTICES = 48 * 96 * 6
SOLIDS_FRAG = """#version 440
layout(location = 0) in vec3 vWorld;
layout(location = 1) in vec3 vNormal;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2DShadow u_map;
layout(binding = 2) uniform sampler2D u_plain;
""" + SOLIDS_BLOCK + SOLIDS_GLSL + LIGHT_VIEW_GLSL + LIGHT_DEPTH_GLSL + """
bool blocked(vec3 from, vec3 toward)
{
    for (int box = 0; box < 3; ++box) {
        mat3 back = transpose(boxTurn(box));
        vec3 o = back * (from - BOX_AT[box]), d = back * toward;
        d = mix(d, vec3(1e-7), lessThan(abs(d), vec3(1e-7)));
        vec3 a = (-BOX_HALF[box] - o) / d, b = (BOX_HALF[box] - o) / d;
        vec3 low = min(a, b), high = max(a, b);
        if (max(max(low.x, low.y), max(low.z, 0.0)) < min(high.x, min(high.y, high.z))) return true;
    }
    vec3 o = from - BALL.xyz;
    float b = dot(o, toward), c = dot(o, o) - BALL.w * BALL.w;
    return b * b - c > 0.0 && -b + sqrt(b * b - c) > 0.0;
}
// 1 where every ray over the disc the map is read through reaches the sun, 0 where none does, 0.5 between.
float certain(vec3 world, vec3 normal, vec3 sun, float radius)
{
    vec3 across = normalize(cross(sun, abs(sun.y) < 0.9 ? vec3(0, 1, 0) : vec3(1, 0, 0))), down = cross(sun, across);
    float lit = 0.0;
    for (int i = 0; i < 25; ++i) {
        float ring = i == 0 ? 0.0 : float((i - 1) / 8 + 1) / 3.0, angle = float(i - 1) * 0.78539816339;
        vec3 off = (across * cos(angle) + down * sin(angle)) * ring * radius;
        off -= sun * dot(off, normal) / dot(sun, normal);       // onto the surface, along the light
        lit += blocked(world + off + normal * 2e-3, -sun) ? 0.0 : 1.0;
    }
    return lit == 0.0 ? 0.0 : lit == 25.0 ? 1.0 : 0.5;
}
void main()
{
    vec3 normal = normalize(vNormal), sun = u_sun.xyz;
    float facing = dot(normal, -sun);
    vec2 texels = vec2(textureSize(u_plain, 0));
    vec3 place = lightPlace(u_light, vWorld);
    vec2 slope = lightSlope(u_light, normal, texels);
    float turn = u_look.x > 0.5 ? 0.0 : 6.2831853 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    float radius = u_filter.y;
    if (u_sun.w > 0.0) {
        float gap = lightDepthGap(u_plain, place, slope, vec2(u_filter.y) / texels, 12, turn);
        radius = clamp(gap * u_filter.w * u_sun.w / u_filter.x, 0.7, u_filter.y);
    }
    if (u_look.z > 0.5) slope = vec2(0.0);
    float lit = lightDepthLit(u_map, place, slope, vec2(radius) / texels, int(u_filter.z), turn);
    if (u_look.x > 0.5) {
        // The disc, the 2x2 at its edge, and the texel the caster's own edge is drawn to.
        float reach = (radius + 2.5) * u_filter.x;
        float known = facing < 0.12 ? 0.5 : certain(vWorld, normal, sun, reach);
        colour = vec4(lit, known, facing, 1.0);
        return;
    }
    vec3 base = vWorld.y < 1e-4 ? vec3(0.62) : vec3(0.75, 0.62, 0.45);
    colour = vec4(base * (0.10 + 0.9 * max(facing, 0.0) * lit), 1.0);
}
"""
SHEETS_BLOCK = """
layout(std140, binding = 18) uniform Sheets {
    mat4 u_light;
    vec4 u_sun;         // the way the light travels
    vec4 u_sheet[3];    // centre x, height, centre z, half side
    vec4 u_stops;       // how much of a sheet each is; w: the light one stops
    vec4 u_read;        // texels an edge widens a unit of height, the widest, taps, the floor's half side
};
"""
SHEETS_VERT = """#version 440
layout(location = 0) flat out vec2 vSheet;
""" + SHEETS_BLOCK + LIGHT_VIEW_GLSL + """
void main()
{
    vec4 sheet = u_sheet[gl_InstanceIndex];
    vec2 corner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1)) * 2.0 - 1.0;
    vSheet = vec2(u_stops[gl_InstanceIndex], sheet.y);
    gl_Position = lightClip(lightPlace(u_light, vec3(sheet.x + corner.x * sheet.w, sheet.y, sheet.z + corner.y * sheet.w)));
}
"""
SHEETS_FRAG = """#version 440
layout(location = 0) flat in vec2 vSheet;
layout(location = 0) out vec4 colour;
""" + LIGHT_VIEW_GLSL + LIGHT_THROUGH_GLSL + """
void main() { colour = lightSheet(vSheet.x, vSheet.y, 0.0); }
"""
SHEETS_READ_FRAG = """#version 440
// The floor from above, a pixel a fixed place in the world.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D u_map;
""" + SHEETS_BLOCK + LIGHT_VIEW_GLSL + LIGHT_THROUGH_GLSL + """
void main()
{
    vec3 world = vec3((vUv.x * 2.0 - 1.0) * u_read.w, 0.0, (vUv.y * 2.0 - 1.0) * u_read.w);
    float blur;
    float left = lightSheetsLeft(u_map, lightPlace(u_light, world).xy, u_read.x, u_read.y, u_stops.w, u_sun.w,
                                 int(u_read.z), blur);
    colour = vec4(left, blur, 0.0, 1.0);
}
"""


def bake(folder: Path, rounds: tuple[str, ...]) -> dict:
    import probe_rings

    texts = {"nothing.frag": NOTHING_FRAG, "columns.vert": COLUMNS_VERT % {"u": ""},
             "columns_late.vert": COLUMNS_VERT % {"u": "_late"}, "stored.frag": STORED_FRAG,
             "compare.frag": COMPARE_FRAG % {"offset": "0.0"}, "between.frag": COMPARE_FRAG % {"offset": "0.5"},
             "show.frag": SHOW_FRAG, "writes.frag": WRITES_FRAG}
    if "solid" in rounds:
        texts |= {"solids_cast.vert": SOLIDS_VERT.replace("CASTS", "true"),
                  "solids.vert": SOLIDS_VERT.replace("CASTS", "false"), "solids.frag": SOLIDS_FRAG}
    if "through" in rounds:
        texts |= {"sheets.vert": SHEETS_VERT, "sheets.frag": SHEETS_FRAG, "sheets_read.frag": SHEETS_READ_FRAG}
    return {name: probe_rings.bake(text, f"shadow_{name}", folder) for name, text in texts.items()}


# ---------------------------------------------------------------------------------------------------------- the pieces

def _map(size=(COLUMNS, 4), **fields):
    from rendering.native.mode import ModeTarget

    return ModeTarget("map", (), size=size, depth=True, allocation="exact", **fields)


def _numbers(name: str, size, fmt: str = "r32f"):
    from rendering.native.mode import ModeTarget, TargetAttachment

    return ModeTarget(name, (TargetAttachment("colour", fmt),), size=size, allocation="exact")


def _columns(bench: Bench, name: str = "columns", *, count="u_count", vertex: str = "columns.vert", **fields):
    from rendering.native.mode import ModePass, PassGeometry

    return ModePass(name, bench.packs["nothing.frag"], "replace", target="map", depth_test="less_equal",
                    depth_write=True, geometry=PassGeometry(bench.packs[vertex], topology="triangle_strip", vertices=4,
                                                            instances=count), **fields)


def _stored(bench: Bench):
    from rendering.native.mode import ModePass, PassSampler

    return ModePass("stored", bench.packs["stored.frag"], "replace", target="stored",
                    samplers=(PassSampler("u_map", "map.depth", "nearest"),))


def _show(bench: Bench):
    from rendering.native.mode import ModePass

    return ModePass("show", bench.packs["show.frag"], "replace")


def _depths(suffix: str = "", *, first: int = 0, lean: float = 0.0, depths=DEPTHS) -> dict:
    return {f"u_depths{suffix}": [d or 0.0 for d in depths], f"u_first{suffix}": float(first),
            f"u_lean{suffix}": float(lean)}


def _verdict(checks: dict, facts: dict) -> dict:
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


# ---------------------------------------------------------------------------------------------------------- the rounds

def round_compare(bench: Bench) -> dict:
    import numpy as np
    from rendering.native.mode import ModePass, PassSampler

    checks, facts = {}, {}
    grid = (COLUMNS, len(REFERENCES))
    passes = [_columns(bench), _stored(bench)]
    targets = [_map(), _numbers("stored", (COLUMNS, 4))]
    for compare in COMPARES:
        passes.append(ModePass(compare, bench.packs["compare.frag"], "replace", target=compare,
                               samplers=(PassSampler("u_map", "map.depth", "nearest", compare=compare),)))
        targets.append(_numbers(compare, grid))
    passes += [ModePass("between", bench.packs["between.frag"], "replace", target="between",
                        samplers=(PassSampler("u_map", "map.depth", "linear", compare="less_equal"),)), _show(bench)]
    targets.append(_numbers("between", grid))
    settings = {**_depths(), "u_count": COLUMNS - 1, "u_references": list(REFERENCES)}
    with Run(bench, passes, targets, settings) as run:
        got = run.read()
        facts["state"] = {k: run.state.get(k) for k in ("content_failing", "content_failure")}
    stored = np.array([1.0 if d is None else d for d in DEPTHS], np.float32)
    checks["the_map_holds_each_columns_depth_and_the_clears"] = bool(
        (got["stored.colour"]["array"] == stored[None, :]).all())
    asked = np.array(REFERENCES, np.float32)[:, None]
    expected = {"less": asked < stored, "less_equal": asked <= stored, "greater": asked > stored,
                "greater_equal": asked >= stored}
    for compare in COMPARES:
        found = got[f"{compare}.colour"]["array"]
        facts[compare] = found.astype(int).tolist()
        checks[f"{compare}_is_reference_{compare}_stored"] = bool((found == expected[compare]).all())
    whole = expected["less_equal"].astype(np.float32)
    beside = np.concatenate([whole[:, 1:], whole[:, -1:]], axis=1)          # past the last column: the clamp's own
    checks["between_two_columns_the_lit_half"] = bool(
        np.abs(got["between.colour"]["array"] - 0.5 * (whole + beside)).max() < 1e-6)
    checks["the_halves_are_there"] = bool((got["between.colour"]["array"] == 0.5).any())
    return _verdict(checks, facts)


def round_runs(bench: Bench) -> dict:
    import numpy as np
    from rendering.native.mode import ModePass

    checks, facts = {}, {}
    between = ModePass("other", bench.packs["show.frag"], "replace", target="other")
    passes = (_columns(bench), between, _columns(bench, "late", count="u_count_late", vertex="columns_late.vert"),
              _stored(bench), _show(bench))
    targets = (_map(), _numbers("other", (16, 16), "rgba8"), _numbers("stored", (COLUMNS, 4)))
    settings = {**_depths(), **_depths("_late", first=4), "u_count": 4, "u_count_late": 3}
    drawn = np.array([1.0 if d is None else d for d in DEPTHS], np.float32)
    with Run(bench, passes, targets, settings) as run:
        def row(**counts):
            values = run.read(dict(settings, **counts))["stored.colour"]["array"]
            assert (values == values[:1]).all()
            return values[0]

        both, late, none, again = row(), row(u_count=0), row(u_count=0, u_count_late=0), row()
        facts["state"] = {k: run.state.get(k) for k in ("content_failing", "content_failure")}
    facts["rows"] = {"both": both.tolist(), "late": late.tolist(), "none": none.tolist()}
    checks["both_runs_are_in_the_map"] = bool((both == drawn).all() and (again == drawn).all())
    checks["a_frame_starts_from_a_clear_map"] = bool((late[:4] == 1.0).all() and (late[4:] == drawn[4:]).all())
    checks["cleared_with_nothing_drawn_too"] = bool((none == 1.0).all())
    return _verdict(checks, facts)


def round_persistent(bench: Bench) -> dict:
    import numpy as np
    import eb_core_check as ebc

    checks, facts = {}, {}
    settings = {**_depths(), "u_count": COLUMNS - 1}
    first = np.array([1.0 if d is None else d for d in DEPTHS], np.float32)
    other_depths = tuple(None if d is None else 0.5 * d + 0.25 for d in DEPTHS)
    other = np.array([1.0 if d is None else d for d in other_depths], np.float32)
    host = ebc._host(bench.core, ebc.CARD)
    try:
        scene = ebc._streamed(bench.core, bench.engine, host, "persistent_depth", (_columns(bench), _stored(bench)),
                              (_map(persistent="k"), _numbers("stored", (COLUMNS, 4))), settings, (("k", "u32", 1),),
                              {"k": 1})
        try:
            def row(key: int):
                return ebc._targets(scene, publish={"k": key})["stored.colour"][0]

            drawn = row(1)
            before = ebc._live(bench.core)
            for _ in range(5):
                scene.draw(1, k=1)
            scene.mode.settings(dict(settings, **_depths(depths=other_depths)))
            held = row(1)
            after = ebc._live(bench.core)
            new = row(2)
            facts["kept"] = ebc._delta(after, before, "mode_persistent_runs_kept")
            facts["redrawn"] = ebc._delta(after, before, "mode_persistent_runs_redrawn")
            facts["rows"] = {"drawn": drawn.tolist(), "held": held.tolist(), "new": new.tolist()}
            checks["drawn_at_its_first_key"] = bool((drawn == first).all())
            checks["kept_whole_at_one_key"] = bool((held == first).all()) and facts["kept"] >= 5 \
                and facts["redrawn"] == 0
            checks["drawn_again_at_a_new_key"] = bool((new == other).all())
            checks["no_failure"] = not scene.mode.state().get("content_failing")
        finally:
            ebc._close(scene, host, bench.app)
    finally:
        host.close()
        host_check._flush_deletes(bench.app)
    return _verdict(checks, facts)


def round_bias(bench: Bench) -> dict:
    import numpy as np

    checks, facts = {}, {}
    flat = (0.5,) * 7 + (None,)
    lean = 0.125                              # over a column 32 texels wide: the triangle's slope, 1/256 a texel
    size = (COLUMNS * 32, 4)
    # A D32F's step at 0.5 is 2^-24 (its exponent's own unit in the last place); a slope counts the larger of its two.
    cases = {"none": (None, 0.0, 0.0), "constant": ((1 << 20, 0.0), 0.0, 2.0 ** -4),
             "negative": ((-(1 << 20), 0.0), 0.0, -(2.0 ** -4)), "slope_on_flat": ((0, 4.0), 0.0, 0.0),
             "slope": ((0, 4.0), lean, 4.0 * lean / 32.0)}
    for name, (bias, leaning, moved) in cases.items():
        fields = {} if bias is None else {"depth_bias": bias}
        with Run(bench, (_columns(bench, **fields), _stored(bench), _show(bench)), (_map(size), _numbers("stored", size)),
                 {**_depths(depths=flat, lean=leaning), "u_count": 1}) as run:
            row = run.read()["stored.colour"]["array"][1, :32].astype(np.float64)
        centre = 0.5 + leaning * (np.arange(32) + 0.5) / 32.0
        off = np.abs(row - (centre + moved)).max()
        facts[name] = {"stored": [float(row[0]), float(row[-1])], "off": float(off)}
        checks[f"{name}_moves_the_depth_by_{moved:g}"] = bool(off < 2e-6)
    return _verdict(checks, facts)


def _forced(declared, **fields):
    """A declaration the Python side would not make, for the core's own answer."""
    made = copy.copy(declared)
    for name, value in fields.items():
        object.__setattr__(made, name, value)
    return made


def _drawn_reason(bench: Bench, passes, targets, settings) -> str:
    """Why a program that parses is not drawn ("" when it is)."""
    with Run(bench, passes, targets, settings) as run:
        try:
            run.read()
        except RuntimeError:
            run.host.frames(3)
        state = run.state
    return "" if not state.get("content_failing") else str(state.get("content_failure") or "failing")


def round_refusals(bench: Bench) -> dict:
    from rendering.native.mode import ModePass, PassSampler

    checks, facts = {}, {}
    shadow = PassSampler("u_map", "map.depth", "nearest", compare="less_equal")
    plain = PassSampler("u_map", "map.depth", "nearest")
    reader = ModePass("read", bench.packs["compare.frag"], "replace", target="numbers", samplers=(shadow,))
    ordinary = ModePass("read", bench.packs["stored.frag"], "replace", target="numbers", samplers=(plain,))
    draw, show, numbers = _columns(bench), _show(bench), _numbers("numbers", (8, 8))
    scene = _numbers("map", (8, 4), "rgba8")
    good = _map()

    def parse(passes, targets) -> str:
        try:
            bench.core.mode_program_layout(tuple(passes), tuple(targets))
        except ValueError as exc:
            return str(exc)
        return ""

    colour_draw = _forced(draw, pack=bench.packs["writes.frag"])
    cases = {
        "nothing_wrong": ((draw, reader, show), (good, numbers), ""),
        "compares_a_colour": ((colour_draw, _forced(reader, samplers=(_forced(shadow, texture="map.colour"),)), show),
                              (_forced(scene, depth=True), numbers), "which is no scene target's depth"),
        "an_unknown_compare": ((draw, _forced(reader, samplers=(_forced(shadow, compare="equal"),)), show),
                               (good, numbers), "less, less_equal, greater or greater_equal"),
        "a_shadow_sampler_undeclared": ((draw, _forced(reader, samplers=(plain,)), show), (good, numbers),
                                        "declared without \"compare\""),
        "an_ordinary_sampler_declared": ((draw, _forced(ordinary, samplers=(shadow,)), show), (good, numbers),
                                         "does not read it as a sampler2DShadow"),
        "compares_a_multisampled_depth": ((_forced(colour_draw, outputs=()), reader, show),
                                          (_forced(scene, depth=True, samples=4), numbers),
                                          "not a single-sampled 2D target"),
        "a_colour_written_into_a_depth": ((colour_draw, reader, show), (good, numbers), "holds a depth alone"),
        "a_pass_that_writes_no_depth": ((_forced(draw, depth_write=False), reader, show), (good, numbers),
                                        "writes none"),
        "a_bias_without_a_depth_written": ((_forced(draw, depth_write=False, depth_bias=(1, 1.0)), reader, show),
                                           (_forced(good), numbers), "\"bias\"?: [a whole number"),
        "a_slope_past_64": ((_forced(draw, depth_bias=(0, 65.0)), reader, show), (good, numbers), "a slope within 64"),
        **{f"a_depth_alone_with_{name}": ((draw, reader, show), (_forced(good, **{name: value}), numbers),
                                          "a depth-only target has an explicit size")
           for name, value in (("samples", 4), ("previous_frame", True), ("mips", True), ("size", None))},
        "neither_colour_nor_depth": ((show,), (_forced(good, depth=False),), "or none and a depth"),
    }
    for name, (passes, targets, reason) in cases.items():
        found = parse(passes, targets)
        facts[name] = found
        checks[name] = (found == "") if not reason else reason in found
    # A device that does not filter a depth: the nearest comparison draws, the linear one is refused by name.
    values = {**_depths(), "u_count": 7, "u_references": list(REFERENCES)}
    linear = _forced(reader, samplers=(_forced(shadow, filter="linear"),))
    facts["device"] = {"linear": _drawn_reason(bench, (draw, linear, show), (good, numbers), values)}
    checks["this_device_filters_a_depth"] = facts["device"]["linear"] == ""
    bench.core.module.compute_control(json.dumps({"no_float32_linear": True}))
    try:
        faked = {"linear": _drawn_reason(bench, (draw, linear, show), (good, numbers), values),
                 "nearest": _drawn_reason(bench, (draw, reader, show), (good, numbers), values)}
    finally:
        bench.core.module.compute_control(json.dumps({"no_float32_linear": False}))
    facts["faked_device"] = faked
    checks["one_that_does_not_refuses_the_linear_compare"] = "does not filter a D32F" in faked["linear"]
    checks["and_draws_the_nearest_one"] = faked["nearest"] == ""
    return _verdict(checks, facts)


def round_refused(bench: Bench) -> dict:
    from rendering.native.mode import ModePass, PassSampler

    checks, facts = {}, {}
    values = {**_depths(), "u_count": 7}
    facts["depth_alone"] = _drawn_reason(bench, (_columns(bench), _stored(bench), _show(bench)),
                                         (_map(), _numbers("stored", (COLUMNS, 4))), values)
    checks["a_depth_alone_is_refused_by_name"] = "only the core's Vulkan path draws" in facts["depth_alone"]
    scene = _forced(_numbers("map", (8, 4), "rgba8"), depth=True)
    draw = _forced(_columns(bench), pack=bench.packs["writes.frag"])
    reader = ModePass("read", bench.packs["compare.frag"], "replace", target="numbers",
                      samplers=(PassSampler("u_map", "map.depth", "nearest", compare="less_equal"),))
    facts["compare"] = _drawn_reason(bench, (draw, reader, _show(bench)), (scene, _numbers("numbers", (8, 8))),
                                     dict(values, u_references=list(REFERENCES)))
    checks["a_comparing_sampler_is_refused_by_name"] = "only the core's Vulkan path compares" in facts["compare"]
    return _verdict(checks, facts)


# ------------------------------------------------------------------------------------------------------- the light's view

def _camera(yaw: float, pitch: float, distance: float, aspect: float, fov: float = 34.0):
    """World to Vulkan's clip space (y down, depth 0 to 1), looking at the middle of the solids."""
    import numpy as np

    yaw, pitch = math.radians(yaw), math.radians(pitch)
    back = np.array((math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)))
    right = np.cross((0.0, 1.0, 0.0), back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)
    at = np.array((0.1, 0.45, 0.0))
    view = np.identity(4)
    view[:3, :3] = (right, up, back)
    view[:3, 3] = -view[:3, :3] @ (at + distance * back)
    near, far, t = 0.5, 40.0, math.tan(math.radians(fov) / 2.0)
    lens = np.array(((1.0 / (t * aspect), 0, 0, 0), (0, -1.0 / t, 0, 0),
                     (0, 0, far / (near - far), near * far / (near - far)), (0, 0, -1.0, 0)))
    return lens @ view


def _above(half: float):
    """The floor from straight above, a pixel a fixed place in the world."""
    import numpy as np

    return np.array(((1.0 / half, 0, 0, 0), (0, 0, 1.0 / half, 0), (0, -0.2, 0, 0.6), (0, 0, 0, 1.0)))


def _flat(matrix) -> list[float]:
    return [float(v) for v in matrix.flatten(order="F")]


#: Everything the solids fill, and the floor their shadows may land on.
SOLIDS_LOW, SOLIDS_HIGH = (-1.8, 0.0, -1.3), (2.4, 1.25, 1.25)
FLOOR_LOW, FLOOR_HIGH = (-6.0, 0.0, -6.0), (6.0, 1.25, 6.0)
SUNS = {"high": (0.25, -1.0, -0.2), "slant": (0.7, -0.8, -0.5), "low": (0.9, -0.36, 0.25), "behind": (-0.5, -0.6, 0.8)}
VIEWS = {"front": (12.0, 24.0, 7.0), "left": (-55.0, 16.0, 7.0), "high": (40.0, 60.0, 8.0)}


def _solid_values(sun, size, camera, *, radius: float, taps: int, look: int, width: float = 0.0, breathe: float = 0.0,
                  snapped: bool = True, plain_bias: bool = False) -> dict:
    import numpy as np
    from rendering.native.light_fit import box_corners, fit_light

    sun = np.asarray(sun, float) / np.linalg.norm(sun)
    low, high = np.array(SOLIDS_LOW), np.array(SOLIDS_HIGH)
    middle, half = 0.5 * (low + high), 0.5 * (high - low)
    casters = box_corners(middle - half * (1.0 + breathe), middle + half * (1.0 + 0.7 * breathe))
    fit = fit_light(sun, casters, size, receivers=box_corners(FLOOR_LOW, FLOOR_HIGH))
    place = np.array(fit.place).reshape(4, 4, order="F")
    texel = fit.texel
    if not snapped:                           # the control: laid by its bounds alone
        place[0, 3] += 3.7 * breathe
        place[1, 3] -= 2.9 * breathe
    return {"u_light": _flat(place), "u_camera": _flat(camera), "u_sun": [*sun.tolist(), float(width)],
            "u_filter": [texel, float(radius), float(taps), fit.reach], "u_look": [float(look), 1.0, float(plain_bias), 0.0]}


def _solid_program(bench: Bench, size, out_size):
    from rendering.native.mode import ModePass, ModeTarget, PassGeometry, PassSampler, TargetAttachment

    cast = ModePass("cast", bench.packs["nothing.frag"], "replace", target="map", depth_test="less_equal",
                    depth_write=True, geometry=PassGeometry(bench.packs["solids_cast.vert"], vertices=SOLIDS_VERTICES,
                                                            instances=4))
    draw = ModePass("solids", bench.packs["solids.frag"], "replace", target="look", depth_test="less_equal",
                    depth_write=True, geometry=PassGeometry(bench.packs["solids.vert"], vertices=SOLIDS_VERTICES,
                                                            instances=5),
                    samplers=(PassSampler("u_map", "map.depth", "linear", compare="less_equal"),
                              PassSampler("u_plain", "map.depth", "nearest")))
    look = ModeTarget("look", (TargetAttachment("colour", "rgba16f"),), size=out_size, depth=True, allocation="exact")
    return (cast, draw, _show(bench)), (_map(size), look)


def _judge(array) -> dict:
    """The map's answer (red) against the rays' (green): the pixels known lit that are not, and known dark that are lit."""
    lit, known = array[..., 0].astype(float), array[..., 1].astype(float)
    drawn = array[..., 3] > 0.5
    bright, dark = drawn & (known == 1.0), drawn & (known == 0.0)
    return {"lit": int(bright.sum()), "dark": int(dark.sum()), "speckled": int((lit[bright] < 0.999).sum()),
            "leaked": int((lit[dark] > 0.001).sum())}


def _picture(path: Path, rows) -> None:
    """Rows of linear pictures (H x W x 3), encoded and saved as one sheet."""
    import numpy as np
    from PIL import Image

    sheet = np.concatenate([np.concatenate(row, axis=1) for row in rows], axis=0)
    encoded = np.clip(sheet.astype(np.float32), 0.0, 1.0) ** (1.0 / 2.2)
    Image.fromarray((encoded * 255.0 + 0.5).astype(np.uint8)).save(path)


def round_solid(bench: Bench) -> dict:
    import numpy as np

    checks, facts = {}, {}
    out_size = (960, 540)
    cameras = {name: _camera(*view, out_size[0] / out_size[1]) for name, view in VIEWS.items()}
    wrong = {"speckled": 0, "leaked": 0}
    known = {"lit": 0, "dark": 0}
    for size in ((1024, 1024), (2048, 1024)):
        passes, targets = _solid_program(bench, size, out_size)
        first = _solid_values(SUNS["high"], size, cameras["front"], radius=0.0, taps=1, look=1)
        with Run(bench, passes, targets, first) as run:
            for sun_name, sun in SUNS.items():
                for view, camera in cameras.items():
                    for label, radius, taps in (("one", 0.0, 1), ("wide", 5.0, 16)):
                        values = _solid_values(sun, size, camera, radius=radius, taps=taps, look=1)
                        found = _judge(run.read(values)["look.colour"]["array"])
                        facts[f"{size[0]}_{sun_name}_{view}_{label}"] = found
                        for key in wrong:
                            wrong[key] += found[key]
                        for key in known:
                            known[key] += found[key]
            if size[0] == 1024:
                bare = _solid_values(SUNS["low"], size, cameras["front"], radius=5.0, taps=16, look=1, plain_bias=True)
                facts["without_the_receivers_slope"] = _judge(run.read(bare)["look.colour"]["array"])
                # The floor from above, its pixels fixed in the world, as the bounds breathe.
                above, still, moved, sizes = _above(3.2), [], [], set()
                for snapped, kept in ((True, still), (False, moved)):
                    for step in range(6):
                        values = _solid_values(SUNS["slant"], size, above, radius=2.0, taps=16, look=1,
                                               breathe=0.004 * step, snapped=snapped)
                        if snapped:
                            sizes.add(values["u_filter"][0])
                        kept.append(run.read(values)["look.colour"]["array"][..., 0].astype(np.float32))
                worst = {name: float(max(np.abs(a - kept[0]).max() for a in kept)) for name, kept in
                         (("snapped", still), ("not_snapped", moved))}
                facts["breathing"] = {"worst": worst, "texels": sorted(sizes),
                                      "pixels": {name: int(max((np.abs(a - kept[0]) > 1 / 255).sum() for a in kept))
                                                 for name, kept in (("snapped", still), ("not_snapped", moved))}}
                rows = []
                for sun_name in ("slant", "low"):
                    row = []
                    for radius, taps, width in ((0.0, 1, 0.0), (6.0, 16, 0.0), (14.0, 24, 0.09)):
                        values = _solid_values(SUNS[sun_name], size, cameras["front"], radius=radius, taps=taps, look=0,
                                               width=width)
                        row.append(run.read(values)["look.colour"]["array"][..., :3])
                    rows.append(row)
                _picture(bench.out / "solid.png", rows)
            facts[f"state_{size[0]}"] = {k: run.state.get(k) for k in ("content_failing", "content_failure")}
    facts["total"] = {**known, **wrong}
    checks["enough_is_known"] = known["lit"] > 1_000_000 and known["dark"] > 100_000
    checks["no_surface_shades_itself"] = wrong["speckled"] <= 1e-5 * known["lit"]
    checks["no_light_under_a_caster"] = wrong["leaked"] <= 1e-5 * known["dark"]
    checks["the_receivers_slope_is_what_does_it"] = facts["without_the_receivers_slope"]["speckled"] > 1000
    checks["still_as_the_bounds_breathe"] = facts["breathing"]["worst"]["snapped"] <= 1 / 255
    checks["a_view_not_snapped_is_seen_to_crawl"] = facts["breathing"]["worst"]["not_snapped"] > 0.05
    return _verdict(checks, facts)


def _edge(line, dark: float) -> float:
    """How many pixels a shadow's edge takes, from a tenth to nine tenths of the way."""
    import numpy as np

    part = (np.asarray(line, float) - dark) / (1.0 - dark)
    return float(((part > 0.1) & (part < 0.9)).sum())


def round_through(bench: Bench) -> dict:
    import numpy as np
    from rendering.native.light_fit import box_corners, fit_light, light_block
    from rendering.native.mode import BlendState, ModePass, ModeTarget, PassGeometry, PassSampler, TargetAttachment

    checks, facts = {}, {}
    size, side, half, softest = (1024, 512), 768, 4.0, 48.0
    #: The first stands low, the second high; the third lies over a part of the first.
    sheets = [-2.0, 0.05, 0.0, 0.9, 1.6, 1.6, 0.0, 0.9, -2.6, 0.06, 0.3, 0.7]
    stops = [1.0, 1.0, 1.0, 0.5]
    sun = np.array((0.3, -1.0, 0.15)) / np.linalg.norm((0.3, -1.0, 0.15))
    cast = ModePass("sheets", bench.packs["sheets.frag"], BlendState(*LIGHT_THROUGH_BLEND), target="map",
                    geometry=PassGeometry(bench.packs["sheets.vert"], topology="triangle_strip", vertices=4, instances=3))
    read = ModePass("floor", bench.packs["sheets_read.frag"], "replace", target="floor",
                    samplers=(PassSampler("u_map", "map.light", "linear", mips="linear"),))
    targets = (ModeTarget("map", (TargetAttachment("light", LIGHT_THROUGH_FORMAT, LIGHT_THROUGH_CLEAR),), size=size,
                          mips=True, allocation="exact"), _numbers("floor", (side, side), "rgba16f"))

    def values(breathe: float = 0.0, *, spread: float = 12.0, snapped: bool = True, whole_blocks: bool = True,
               layers: float = 1.0) -> dict:
        corners = box_corners((-3.4 * (1 + breathe), 0.0, -1.0), (2.6 * (1 + 0.5 * breathe), 1.7, 1.1))
        fit = fit_light(sun, corners, size, receivers=box_corners((-4, 0, -4), (4, 0, 4)),
                        block=light_block(softest) if whole_blocks else 1)
        place = np.array(fit.place).reshape(4, 4, order="F")
        if not snapped:
            place[0, 3] += 0.31 * breathe
        facts.setdefault("texel", fit.texel)
        return {"u_light": _flat(place), "u_sun": [*sun.tolist(), layers], "u_sheet": sheets, "u_stops": stops,
                "u_read": [spread, softest, 16.0, half]}

    def line(array, z: float):
        # vUv is y up; the readback's rows come top first.
        return array[int((0.5 - z / half / 2) * side), :, 0]

    def at(array, x: float, z: float) -> float:
        return float(line(array, z)[int((x / half / 2 + 0.5) * side)])

    with Run(bench, (cast, read, _show(bench)), targets, values()) as run:
        got = run.read()["floor.colour"]["array"].astype(np.float32)
        hard = run.read(values(spread=0.0))["floor.colour"]["array"].astype(np.float32)
        shades = {share: run.read(values(layers=share))["floor.colour"]["array"].astype(np.float32)
                  for share in (0.0, 0.2)}
        still = [run.read(values(0.004 * i))["floor.colour"]["array"][..., 0].astype(np.float32) for i in range(6)]
        moved = [run.read(values(0.004 * i, snapped=False))["floor.colour"]["array"][..., 0].astype(np.float32)
                 for i in range(6)]
        loose = [run.read(values(0.004 * i, whole_blocks=False))["floor.colour"]["array"][..., 0].astype(np.float32)
                 for i in range(6)]
        facts["state"] = {k: run.state.get(k) for k in ("content_failing", "content_failure")}
    drop = lambda y: (sun[0] / -sun[1] * y, sun[2] / -sun[1] * y)  # noqa: E731
    low, high = drop(0.05), drop(1.6)
    found = {"open": at(got, 0.0, -3.0), "one": at(got, -1.45 + low[0], -0.6 + low[1]),
             "two": at(got, -2.4 + low[0], 0.3 + low[1]), "raised": at(got, 1.6 + high[0], high[1])}
    facts["light_left"] = found
    # The higher a caster stands the softer and the lighter its shade: 12 texels a unit, 1.6 units up.
    raised = 1.0 - 0.5 * (1.0 - HIGH_LIGHTER * (1.0 - float(np.exp(-12.0 * 1.6 / softest))))
    for name, expected in (("open", 1.0), ("one", 0.5), ("two", 0.25), ("raised", raised)):
        checks[f"{name}_leaves_{expected:g}"] = abs(found[name] - expected) < 0.01
    # What a sheet behind another adds: nothing at 0 (they shade as one), and this near the receiver
    # NEAR_LAYERS times its share.
    for share, array in shades.items():
        for name, expected in (("one", 0.5), ("two", 0.5 ** (1 + min(NEAR_LAYERS * share, 1.0)))):
            x, z = {"one": (-1.45, -0.6), "two": (-2.4, 0.3)}[name]
            left = at(array, x + low[0], z + low[1])
            facts["light_left"][f"{name}_layers_{share:g}"] = left
            checks[f"{name}_leaves_{expected:.2g}_at_layers_{share:g}"] = abs(left - expected) < 0.01
    checks["a_raised_one_shades_less"] = found["raised"] > found["one"] + 0.03
    row_low, row_high = line(got, -0.6 + low[1]), line(got, high[1])
    middle = side // 2
    edges = {"low": _edge(row_low[:middle], 0.5), "raised": _edge(row_high[middle:], 0.5),
             "raised_kept_hard": _edge(line(hard, high[1])[middle:], 0.5)}
    facts["edge_pixels"] = edges
    checks["an_edge_widens_with_its_height"] = edges["raised"] > 4.0 * max(edges["low"], 1.0)
    checks["and_only_with_its_height"] = edges["raised_kept_hard"] <= edges["low"] + 4.0
    checks["no_step_in_the_soft_edge"] = float(np.abs(np.diff(row_high[middle:])).max()) < 0.06
    facts["soft_step"] = float(np.abs(np.diff(row_high[middle:])).max())
    worst = {"snapped": float(max(np.abs(a - still[0]).max() for a in still)),
             "by_single_texels": float(max(np.abs(a - loose[0]).max() for a in loose)),
             "not_snapped": float(max(np.abs(a - moved[0]).max() for a in moved))}
    facts["breathing"] = worst
    checks["laid_by_single_texels_its_soft_edges_creep"] = worst["by_single_texels"] > 1 / 255
    checks["still_as_the_bounds_breathe"] = worst["snapped"] <= 1 / 255
    checks["a_view_not_snapped_is_seen_to_crawl"] = worst["not_snapped"] > 0.02
    grey = lambda a: np.repeat(a[..., :1], 3, axis=2)  # noqa: E731
    _picture(bench.out / "through.png", [[grey(hard), grey(got)]])
    return _verdict(checks, facts)


# ------------------------------------------------------------------------------------------------------------- the run

VULKAN = ("vulkan",)
HARNESS = round_harness.Harness(
    script=Path(__file__).resolve(), doc=__doc__, title="SHADOW MAPS", evidence="shadow_maps", bake=bake,
    rounds={"compare": (round_compare, VULKAN), "runs": (round_runs, VULKAN), "persistent": (round_persistent, VULKAN),
            "bias": (round_bias, VULKAN), "refusals": (round_refusals, VULKAN), "solid": (round_solid, VULKAN),
            "through": (round_through, VULKAN), "refused": (round_refused, ("opengl",))})
assert set(APIS) == {"vulkan", "opengl"}


def main(argv: list[str] | None = None) -> int:
    return round_harness.main(HARNESS, argv)


if __name__ == "__main__":
    raise SystemExit(main())
