"""Neon Lake's native shader texts (Current_Plan.md N5.5, "The port": the mode program; persisted id
``shockwave_grid``; Native_Port_Playbook.md checklist 16: the native core draws the Python renderer's own texts).

The Python renderer (``rendering.quick.visualizer.implementations.shockwave_grid``) draws three programs
(``rendering.gl_programs.neon_lake_basin_program``: the basin, the skyline and the sky, each one std140 pass block)
in a grown and an ungrown build (``neon_program``), and its scene target's light shafts
(``rendering.gl_programs.scene3d_shafts``: a downsample and two gathers). Each native pack here is one of those texts with
what the native core needs and OpenGL does not:

- each block member named for its program (``uEye`` -> ``basin_u_eye``, the record or settings field that fills it:
  ``shockwave_grid_values.member_name``), as Extruded Bubble's packs do, every block given an instance name
  (``extruded_bubble_shaders.instance_name``: OpenGL links translated uniforms by name across the stages, R-255);
- the members the renderer flips between draws of one program (``uPass``, ``uMarks``, ``uDepthOnly``, ``uSkyPass``)
  a constant of the pass's own pack (``PASSES``), taken out of the block;
- the scene target's attachments (colour, the emission while Glow is above 0, the shafts while the rays are admitted)
  at their locations, an output the target lacks or the pass leaves unwritten a plain variable (the core requires a
  fragment's outputs to be its target's attachments, location n attachment n);
- the land marks as instanced quads (``SRPSS_GEOMETRY_GLSL``'s sprite corners; Python draws OpenGL points, which
  Vulkan's pipelines here do not size), the corner in place of ``gl_PointCoord``;
- the clip position the core's: ``uMatrix`` is the core's (the item to the drawn target's clip, its top row at clip
  -Y), so the skyline's upward lift is taken in OpenGL's form and turned back (``neonGlForm``), and the basin's and
  the skyline's hand-written OpenGL clip depth (-w to w) runs 0 to w where the target's does (Vulkan; the sky's depth
  goes through ``uMatrix``, which the core corrects, and its fragments write their own).

The arithmetic is the Python text's. The texts are made here in memory and baked by ``tools/neon_native_shaders.py``
into ``widgets/spotify_visualizer/shaders/shockwave_grid`` (a subfolder: the Python references' key hashes the shader
folder's own files, which these never are).
"""
from __future__ import annotations

import functools
import re

_VERSION = "#version 460 core\n"

#: Each program's passes: the pack's constants for the members the renderer flips between its draws
#: (``QuickShockwaveGridRenderer.render`` and ``_draw_scene``), in the renderer's order of a frame.
PASSES: dict[str, dict[str, dict[str, int]]] = {
    "sky": {"background": {"uSkyPass": 0}, "body": {"uSkyPass": 2}, "shaft_source": {"uSkyPass": 3}},
    "basin": {"prepass": {"uPass": 1, "uMarks": 0, "uDepthOnly": 1},
              "mirror_lines": {"uPass": 0, "uMarks": 0, "uDepthOnly": 0},
              "mirror_marks": {"uPass": 0, "uMarks": 1, "uDepthOnly": 0},
              "surface": {"uPass": 1, "uMarks": 0, "uDepthOnly": 0},
              "marks": {"uPass": 1, "uMarks": 1, "uDepthOnly": 0}},
    "skyline": {"skyline": {}},
}
#: The surface's builds: (rained on, still).
SURFACES = ((False, False), (True, False), (False, True), (True, True))
#: The basin passes that draw the land marks (instanced quads).
MARKS = ("mirror_marks", "marks")
#: The shafts' passes (``LightShafts.apply``): the half-size downsample, the gather over the reach and the gather
#: over a sixteenth of it.
RAYS = ("rays_down", "rays_wide", "rays_fine")
#: The program name of the gathers' block members (``rays_u_light``, ``rays_u_reach``).
RAYS_PROGRAM = "rays"
#: The fragment outputs as the Python texts declare them.
_COLOUR = "layout(location=0) out vec4 FragColor;"
_EMISSION = "layout(location=1) out vec4 Emission;"
_SHAFT_SOURCE = "layout(location=2) out vec4 ShaftSource;"


def pass_name(program: str, variant: str) -> str:
    """A pass's name (``basin_surface``; the skyline's one pass is ``skyline``)."""
    return program if variant == program else f"{program}_{variant}"


#: How far behind the land its depth prepass lies (in clip depth, times w): far under the marks' and the skyline's own
#: offsets, over what two compilations of one sum differ by. The surface is drawn where its depth is no farther than the
#: prepass's, so it must never land a bit behind it: at steep ridge tops it did (N5.5), and with both passes on one
#: vertex stage a driver may still work the two out apart, its passes reading different outputs (21 Dec, on this very
#: card: holes all over the land).
PREPASS_BEHIND = "0.000004"


def vertex_pack_name(program: str, variant: str, *, grown: bool, still: bool = False) -> str:
    """The source name of a pass's vertex pack. The sky's vertex stage reads no terrain and no flip, so its passes
    share one; the skyline's one pass has its grown and ungrown builds; each basin pass its own, and each of those one
    for a lake that is ``still`` (``still_source``)."""
    if program == "sky":
        return "neon_sky.vert"
    return f"neon_{pass_name(program, variant)}{'_still' if still and program == 'basin' else ''}{'' if grown else '_ungrown'}.vert"


def fragment_pack_name(program: str, variant: str, *, grown: bool, emission: bool, rained: bool = False, still: bool = False) -> str:
    """The source name of a pass's fragment pack: per build and whether the target holds the emission (the shafts
    attachment is written by the shaft source alone, whose location it moves). ``rained``: the surface that reads the
    struck water (``neon_struck_water``). ``still``: the one for a lake without Water Swell under no eclipse
    (``still_source``)."""
    built = f"{'_rained' if rained else ''}{'_still' if still else ''}{'_glow' if emission else ''}{'' if grown else '_ungrown'}"
    return f"neon_{pass_name(program, variant)}{built}.frag"


def growth_pack_name(entry: str, *, grown: bool) -> str:
    """The source name of a pack that settles Growth's sites (``neon_growth_sites``: ``climb`` reads the land, so it
    has its grown and ungrown builds; ``settle`` reads none)."""
    return f"neon_growth_{entry}{'' if grown or entry == 'settle' else '_ungrown'}.comp"


def shore_pack_name(entry: str, *, grown: bool) -> str:
    """The source name of a pack that works out the smooth shoreline (``neon_shore``: ``level`` alone reads the land,
    so it alone has its grown and ungrown builds)."""
    return f"neon_shore_{entry}{'' if grown or entry != 'level' else '_ungrown'}.comp"


def sky_map_pack_name(*, grown: bool) -> str:
    """The source name of the pack that draws the mirrored sky's map (``neon_sky_map``)."""
    return f"neon_sky_map{'' if grown else '_ungrown'}.comp"


def field_pack_name(entry: str) -> str:
    """The source name of a pack that steps the struck water (``neon_rain.field_sources``)."""
    return f"neon_field_{entry}.comp"


def rain_pack_names(draw: str, *, emission: bool) -> tuple[str, str]:
    """The source names of the packs that draw what stands or falls over the struck water (``neon_rain.DRAWS``)."""
    return f"neon_rain_{draw}.vert", f"neon_rain_{draw}{'_glow' if emission else ''}.frag"


def rays_pack_name(name: str) -> str:
    """A shafts pass's fragment pack (``neon_rays_down.frag``); their vertex pack is ``neon_rays.vert``."""
    return f"neon_{name}.frag"


@functools.cache
def _block_names(program: str) -> frozenset:
    """A program's block members as the Python layout declares them."""
    return frozenset(name for name, _kind in _layout(program).fields)


def _layout(program: str):
    if program == RAYS_PROGRAM:
        from rendering.gl_programs.neon_rays import NEON_RAYS_BLOCK

        return NEON_RAYS_BLOCK          # the last gather's: the first's members are among them
    from rendering.native.shockwave_grid_values import block_layout

    return block_layout(program)


def _member(program: str, member: str) -> str:
    from rendering.native.shockwave_grid_values import member_name

    return member_name(program, member)


_VARIANT_LINE = re.compile(r"^[ \t]*int[ \t]+(uPass|uMarks|uDepthOnly|uSkyPass)[ \t]*;[ \t]*\n", re.M)


def _constants(text: str, constants: dict[str, int]) -> str:
    """The text with the flipped members out of its block and ``constants`` declared after the version line, each a
    ``const int`` (not a ``#define``: a branch on a constant is uniform control flow, so the derivatives a pass takes
    under its own constant stay legal, R-210, and the compiler folds it as it did the macro). A member the stage
    still reads without its constant fails its bake (an undeclared name)."""
    from rendering.native.shockwave_grid_values import VARIANT_MEMBERS

    if not text.startswith(_VERSION):
        raise ValueError("a Neon Lake text starts with its version line")
    if set(constants) - VARIANT_MEMBERS:
        raise ValueError(f"only the flipped members are constants: {sorted(set(constants) - VARIANT_MEMBERS)}")
    text = _VARIANT_LINE.sub("", text)
    lines = [f"const int {member} = {int(value)};" for member, value in sorted(constants.items())]
    return _VERSION + "".join(line + "\n" for line in lines) + text[len(_VERSION):]


def _renamed(text: str, program: str, comment: str) -> str:
    """The text with its program's member names: the version line, a comment, a ``#define`` per renamed member (the
    flipped members are the pack's constants)."""
    from rendering.native.shockwave_grid_values import VARIANT_MEMBERS

    if not text.startswith(_VERSION):
        raise ValueError("a Neon Lake text starts with its version line")
    lines = [f"// Neon Lake (rendering/native/shockwave_grid_shaders.py): {comment}, its block's members named for "
             "it (the arithmetic the Python text's)"]
    lines += [f"#define {member} {_member(program, member)}" for member, _kind in _layout(program).fields
              if _member(program, member) != member and member not in VARIANT_MEMBERS]
    return _VERSION + "\n".join(lines) + "\n" + text[len(_VERSION):]


def _instanced(text: str, program: str) -> str:
    """Every anonymous block of the text given its instance name (``extruded_bubble_shaders._instanced``' rule, R-255),
    each member read through it: a member of the program's own block by its native name."""
    from rendering.native.extruded_bubble_shaders import _ANONYMOUS_BLOCK, _BLOCK_MEMBER, instance_name

    own = _block_names(program)

    def named(match: re.Match) -> str:
        head, block, body = match.group(1), match.group(2), match.group(3)
        instance = instance_name(block)
        defines = []
        for member in _BLOCK_MEMBER.findall(body):
            final = _member(program, member) if member in own else member
            defines.append(f"#define {final} {instance}.{final}")
        return f"{head}{body}}} {instance};\n" + "\n".join(defines)

    return _ANONYMOUS_BLOCK.sub(named, text)


def _replaced(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"expected once in the Python text: {old!r}")
    return text.replace(old, new)


#: The core's members a marks pass reads beyond the Python block (``MODE_CORE_MEMBERS``): the target's pixels.
_MARKS_MEMBERS = "    vec2 u_target_px;\n"
_BASIN_BLOCK_END = re.compile(r"(uniform\s+NeonBasin\s*\{[^{}]*?)(\}\s*;)")
_MAIN = "void main() {"
_GL_FORM = """
// The core's clip (its top row at clip -Y where conventions.z is 1) in OpenGL's form (up at +Y) and back: the
// skyline lifts its ridge up the screen by its NDC height.
vec4 neonGlForm(vec4 clip) { return srpssConventions.z > 0.5 ? vec4(clip.x, -clip.y, clip.z, clip.w) : clip; }
"""
_DEPTH_MAIN = """void main() {
    neonMain();
    // The Python text's OpenGL clip depth (-w to w) into the target's 0 to w where its clip depth runs so (Vulkan).
    if (srpssConventions.w > 0.5) gl_Position.z = 0.5 * (gl_Position.z + gl_Position.w);
}
"""


def _with_marks_members(text: str) -> str:
    if len(_BASIN_BLOCK_END.findall(text)) != 1:
        raise ValueError("a basin stage declares its NeonBasin block once")
    return _BASIN_BLOCK_END.sub(lambda m: m.group(1) + _MARKS_MEMBERS + m.group(2), text, count=1)


def _depth_wrapped(text: str, head: str) -> str:
    """The vertex stage's own ``main`` run as written (``neonMain``), then its clip depth taken to the target's."""
    from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_GLSL

    return _replaced(text, _MAIN, SRPSS_CONVENTIONS_GLSL + head + "void neonMain() {") + _DEPTH_MAIN


def basin_vertex(text: str, variant: str) -> str:
    """A basin pass's vertex stage: a marks pass places an instanced quad's corner (``srpssSpriteClip``, the
    diameter the point size was), the others the vertex; no point size; the clip depth the target's."""
    from rendering.gl_programs.conventions import SRPSS_GEOMETRY_GLSL

    point = "    gl_PointSize=vPointPx;\n    gl_Position = clip;\n"
    if variant in MARKS:
        text = _with_marks_members(text)
        text = _replaced(text, "layout(location=0) in vec2 aUv;\n",
                         "layout(location=0) in vec2 aUv;\nlayout(location=1) in vec2 aCorner;\n")
        text = _replaced(text, "layout(location = 5) out float vPointPx;\n",
                         "layout(location = 5) out float vPointPx;\nlayout(location = 8) out vec2 vCorner;\n")
        text = _replaced(text, point, "    gl_Position = srpssSpriteClip(clip, aCorner, vPointPx, u_target_px);\n"
                                      "    vCorner = aCorner;\n")
        return _depth_wrapped(text, SRPSS_GEOMETRY_GLSL)
    behind = f"    clip.z += {PREPASS_BEHIND}*clip.w;\n" if variant == "prepass" else ""
    return _depth_wrapped(_replaced(text, point, behind + "    gl_Position = clip;\n"), "")


#: A named fidelity gain over the Python text (N5.5): the skyline's lifted copy pushed this much farther in OpenGL's
#: clip depth (times w), after the text's own push. The copy decides on near ties against a near dune's face where it
#: paints the "solid lobe" the text's comments name; native drew those lobes farther along the face than Python and
#: their edges moved more frame to frame. Swept on g0 (skyline on, 4 s, OpenGL 1x; 0, 1e-5, 3e-5, 5e-5, 1e-4):
#: 5e-5 gave the least lobe cluster (380 -> 214 px), the least flicker cluster (613 -> 360) and the fewest one-sided
#: pixels (93,216 -> 74,239); 1e-4 overshot (Python then the brighter side, clusters 647). The horizon is unchanged.
SKYLINE_DEPTH_BIAS = "0.00005"


def skyline_vertex(text: str) -> str:
    """The skyline's vertex stage: its lift and rise taken in OpenGL's clip form, its copy pushed back by
    ``SKYLINE_DEPTH_BIAS``, the clip depth the target's."""
    text = _replaced(text, "    clip=basinClip(world);\n", "    clip=neonGlForm(basinClip(world));\n")
    text = _replaced(text, "vec4 next=basinClip(basinSkylinePoint(aUv+toward*walked));\n",
                     "vec4 next=neonGlForm(basinClip(basinSkylinePoint(aUv+toward*walked)));\n")
    text = _replaced(text, "    gl_Position=clip;\n",
                     f"    clip.z+={SKYLINE_DEPTH_BIAS}*clip.w;\n    gl_Position=neonGlForm(clip);\n")
    return _depth_wrapped(text, _GL_FORM)


def scene_fragment(text: str, program: str, variant: str, *, emission: bool) -> str:
    """A scene pass's fragment stage with its target's outputs: the emission at location 1 while the target holds it;
    the shafts written by the shaft source alone (at location 2 after the emission, else 1), which writes nothing
    else; ``gl_PointCoord`` the marks' quad corner (a pass drawing no marks never reads it)."""
    if not emission:
        text = _replaced(text, _EMISSION, "vec4 Emission;")
    if program == "sky":
        if variant == "shaft_source":
            text = _replaced(text, _COLOUR, "vec4 FragColor;")
            if emission:
                text = _replaced(text, _EMISSION, "vec4 Emission;")
            text = _replaced(text, _SHAFT_SOURCE, f"layout(location={2 if emission else 1}) out vec4 ShaftSource;")
        else:
            text = _replaced(text, _SHAFT_SOURCE, "vec4 ShaftSource;")
    if program == "basin":
        if variant in MARKS:
            text = _with_marks_members(text)
            text = _replaced(text, "layout(location = 5) in float vPointPx;\n",
                             "layout(location = 5) in float vPointPx;\nlayout(location = 8) in vec2 vCorner;\n")
            text = text.replace("gl_PointCoord", "vCorner")
        else:
            text = text.replace("gl_PointCoord", "vec2(0.5)")
    return text


def _native(text: str, program: str, constants: dict[str, int], comment: str) -> str:
    return _instanced(_renamed(_constants(text, constants), program, comment), program)


def _rays_files() -> dict[str, str]:
    from rendering.quick.scene3d.post import FULLSCREEN_VERTEX_SOURCE
    from rendering.gl_programs.scene3d_shafts import DOWNSAMPLE_FRAGMENT as _DOWNSAMPLE_FRAGMENT
    from rendering.gl_programs.scene3d_shafts import GATHER_FRAGMENT as _GATHER_FRAGMENT
    from rendering.gl_programs.neon_rays import NEON_RAYS_FRAGMENT

    return {"neon_rays.vert": FULLSCREEN_VERTEX_SOURCE,
            # A dark body before the light is below -1 there, by the light behind it (``basinShaftSource``): its rays
            # start behind it, and none falls on its face.
            rays_pack_name("rays_down"): _replaced(_DOWNSAMPLE_FRAGMENT, "texture(uSource, vUv).r",
                                                   "max(max(texture(uSource, vUv).r, -1.0 - texture(uSource, vUv).r), 0.0)"),
            rays_pack_name("rays_wide"): _instanced(_renamed(_GATHER_FRAGMENT, RAYS_PROGRAM, "the shafts' gather"),
                                                    RAYS_PROGRAM),
            rays_pack_name("rays_fine"): _instanced(_renamed(NEON_RAYS_FRAGMENT, RAYS_PROGRAM, "the shafts' fine gather "
                                                             "(one step of the first) and their beams"), RAYS_PROGRAM)}


def _rain_files() -> dict[str, str]:
    from rendering.gl_programs.neon_rain import DRAWS, draw_sources, field_sources

    files = {field_pack_name(entry): _instanced(text, "basin") for entry, text in field_sources().items()}
    for draw in DRAWS:
        vertex, fragment = draw_sources(draw)
        name, _own = rain_pack_names(draw, emission=False)
        files[name] = _native(_depth_wrapped(vertex, ""), "basin", {}, f"the rain's {draw}")
        for emission in (False, True):
            text = fragment if emission else _replaced(fragment, _EMISSION, "vec4 Emission;")
            files[rain_pack_names(draw, emission=emission)[1]] = _native(text, "basin", {}, f"the rain's {draw}")
    return files


def shader_files() -> dict[str, str]:
    """Every native pack's source name and text."""
    from rendering.gl_programs.neon_growth_sites import growth_sources
    from rendering.gl_programs.neon_lake_basin_program import neon_program, rained_source, still_source
    from rendering.gl_programs.neon_shore import shore_sources
    from rendering.gl_programs.neon_sky_map import sky_map_source

    files: dict[str, str] = {}
    for grown in (True, False):
        build = "grown" if grown else "ungrown"
        for program, variants in PASSES.items():
            _key, vertex, fragment = neon_program(program, grown)
            for variant, constants in variants.items():
                comment = f"the {pass_name(program, variant)} pass ({build})"
                name = vertex_pack_name(program, variant, grown=grown)
                if program == "sky":
                    # One vertex stage for the sky's passes (it reads none of their constants: its bake says so).
                    if grown:
                        files[name] = _native(vertex, program, {}, "the sky passes")
                else:
                    text = basin_vertex(vertex, variant) if program == "basin" else skyline_vertex(vertex)
                    files[name] = _native(text, program, constants, comment)
                    if program == "basin":
                        files[vertex_pack_name(program, variant, grown=grown, still=True)] = _native(
                            still_source(text), program, constants, f"{comment}, still")
                for emission in (False, True):
                    for rained, still in SURFACES if (program, variant) == ("basin", "surface") else SURFACES[:1]:
                        text = rained_source(fragment) if rained else fragment
                        files[fragment_pack_name(program, variant, grown=grown, emission=emission, rained=rained, still=still)] = _native(
                            scene_fragment(still_source(text) if still else text, program, variant, emission=emission), program, constants,
                            f"{comment}{', rained on' if rained else ''}{', still' if still else ''}")
        for entry, text in growth_sources(grown).items():
            files[growth_pack_name(entry, grown=grown)] = _native(text, "basin", {}, f"Growth's {entry} entry")
        for entry, text in shore_sources(grown).items():
            files[shore_pack_name(entry, grown=grown)] = _native(text, "basin", {}, f"the shoreline's {entry} entry")
        files[sky_map_pack_name(grown=grown)] = _native(sky_map_source(grown), "basin", {}, "the mirrored sky's map")
    files.update(_rays_files())
    files.update(_rain_files())
    return files


#: Where the packs are committed (beside nothing: baked from ``shader_files``' texts).
PACK_FOLDER = ("widgets", "spotify_visualizer", "shaders", "shockwave_grid")


def pack(name: str) -> bytes:
    """A baked pack (``<source name>.qsb``) of ``PACK_FOLDER``; ``tools/neon_native_shaders.py --write`` bakes them."""
    from rendering.native.shader_packs import folder_pack

    return folder_pack(PACK_FOLDER, name, "run tools/neon_native_shaders.py --write")


__all__ = ["MARKS", "PACK_FOLDER", "PASSES", "RAYS", "RAYS_PROGRAM", "PREPASS_BEHIND", "basin_vertex", "field_pack_name", "fragment_pack_name", "growth_pack_name",
           "shore_pack_name", "sky_map_pack_name", "pack",
           "pass_name", "rain_pack_names", "rays_pack_name", "scene_fragment", "shader_files", "skyline_vertex", "vertex_pack_name"]
