"""Waveform Ribbon's shader files, one text for both renderers (Current_Plan.md N5.4; Native_Port_Playbook.md checklist
16: the Python renderer draws these texts, the native core draws the same files).

Why it exists: the Python renderer composes its programs from Python texts (``rendering.gl_programs.ribbon``,
``waveform_ribbon``, ``waveform_atmosphere``, ``ribbon_bursts``, ``fog_volume``, ``waveform_floor_give``), converted
portable (N1.6: one std140 pass block a program); the native core loads ``.qsb`` packs baked from the shader folder
(``widgets/spotify_visualizer/shaders``, ``tools/regen_qrc.py --shaders``). Each program's converted text is written
there as a body (``waveform_*.glsl``, its version line left to the pass file) and a test holds every file equal to its
text (``tests/test_waveform_shader_files.py``), so the two renderers draw one source.

The pass files: the core fills a block member by its name, from one source for every pass that declares it
(``native/core/src/mode_program.cpp``), while Waveform's programs share member names that hold other values in other
passes (``uMvp`` is the ribbons' rebased clip matrix, the floor's world one and the sparks' history one; the mirrored
camera's passes and the floor's reduced pre-pass draw a program with other values again). So each pass file is
``#version``, a ``#define`` per member of its block giving it its pass's prefix (``uMvp`` -> ``ribbon_uMvp``), and
the body's ``#include``: the arithmetic is the body's, only the names differ, and each pass's values reach its own
members (``member_name``). The Python renderer packs by its layout's offsets, which the renames leave as they are.

Every block of a file has an instance name, the same in every stage (``instanced``), as every other mode's packs have:
OpenGL links the translated stages by name, and an anonymous block's is a number two different blocks may share (R-255).

``waveform_shader_files()`` gives every file's name and text; ``tools/waveform_shader_files.py`` writes them.
"""
from __future__ import annotations

import re

_VERSION = "#version 460 core\n"


def member_name(pass_id: str, member: str) -> str:
    """A block member's name in a pass file: its pass's prefix (``member_name("ribbon", "uMvp")`` -> ``ribbon_uMvp``),
    the name the native record or settings fill; a pass drawing another's values names them as that pass does (the
    floor's pre-pass: ``waveform_native_names.member_name``, the rule's owner)."""
    from core.visualizer_engine.waveform_native_names import member_name as named

    return named(pass_id, member)


#: The sorted pack's transparent write (D17 choice D: on a device the order-independent gate does not admit, the core
#: draws a transparent pass premultiplied over its owner): ``SCENE_OIT_GLSL``'s function, writing the owner's colour.
SORTED_GLSL = """
layout(location = 0) out vec4 SceneColour;
void sceneTransparent(vec3 premultiplied, float alpha, float viewDepth) {
    SceneColour = vec4(premultiplied, alpha);
}
"""


def sorted_body(body: str) -> str:
    """The ribbon body's sorted pack text: its order-independent outputs replaced by ``SORTED_GLSL`` and its emission
    moved to location 1 (the owner's emission attachment), nothing else changed. The Python renderer always draws the
    order-independent form; the native core draws this only where its gate refuses order independence."""
    from rendering.gl_programs.ribbon import CLOTH_OIT_GLSL, CLOTH_SORTED_GLSL
    from rendering.gl_programs.scene3d import SCENE_OIT_GLSL

    if body.count(SCENE_OIT_GLSL) != 1 or body.count(CLOTH_OIT_GLSL) != 1 or body.count("layout(location=2) out vec4 Emission;") != 1:
        raise ValueError("the ribbon body holds SCENE_OIT_GLSL once and its emission at location 2")
    return body.replace(SCENE_OIT_GLSL, SORTED_GLSL).replace(CLOTH_OIT_GLSL, CLOTH_SORTED_GLSL).replace("layout(location=2) out vec4 Emission;",
                                                             "layout(location=1) out vec4 Emission;")


def _bodies() -> dict[str, str]:
    """Body name -> the converted text the Python renderer compiles (its version line first)."""
    from rendering.gl_programs import (ribbon, ribbon_bursts, waveform_atmosphere, waveform_beads, waveform_cloth_mirror,
                                       waveform_floor_give, waveform_ribbon, waveform_smoke, waveform_stones)
    from rendering.gl_programs.fog_volume import FOG_INTEGRATE_COMPUTE

    return {
        "waveform_ribbon_vertex": ribbon.RIBBON_CONTINUOUS_VERTEX,
        "waveform_ribbon_body": ribbon.RIBBON_BODY_FRAGMENT,
        "waveform_ribbon_body_sorted": sorted_body(ribbon.RIBBON_BODY_FRAGMENT),
        "waveform_ribbon_light": ribbon.RIBBON_LIGHT_FRAGMENT,
        "waveform_ribbon_front": ribbon.RIBBON_FRONT_FRAGMENT,
        "waveform_ribbon_mirror": ribbon.RIBBON_MIRROR_FRAGMENT,
        "waveform_cloth_mirror_vertex": waveform_cloth_mirror.VERTEX,
        "waveform_cloth_mirror_fragment": waveform_cloth_mirror.FRAGMENT,
        "waveform_ribbon_shadow_vertex": ribbon.RIBBON_SHADOW_VERTEX,
        "waveform_ribbon_shadow_fragment": ribbon.RIBBON_SHADOW_FRAGMENT,
        "waveform_strays_vertex": ribbon.RIBBON_COHORT_STRAY_VERTEX,
        "waveform_strays_fragment": ribbon.RIBBON_COHORT_STRAY_FRAGMENT,
        "waveform_bursts_vertex": ribbon_bursts.VERTEX,
        "waveform_bursts_fragment": ribbon_bursts.FRAGMENT,
        "waveform_beads_vertex": waveform_beads.GLASS_VERTEX,
        "waveform_beads_fragment": waveform_beads.GLASS_FRAGMENT,
        "waveform_bead_glow_vertex": waveform_beads.HALO_VERTEX,
        "waveform_bead_glow_fragment": waveform_beads.HALO_FRAGMENT,
        "waveform_bead_glow_mirror_fragment": waveform_beads.HALO_MIRROR_FRAGMENT,
        "waveform_floor_vertex": waveform_ribbon.FLOOR_VERTEX,
        "waveform_floor_fragment": waveform_ribbon.FLOOR_FRAGMENT,
        "waveform_stones_vertex": waveform_stones.VERTEX,
        "waveform_stones_mesh": waveform_stones.MESH,
        "waveform_stones_task": waveform_stones.TASK,
        "waveform_stones_fragment": waveform_stones.FRAGMENT,
        "waveform_sky_vertex": waveform_atmosphere.SKY_VERTEX,
        "waveform_sky_fragment": waveform_atmosphere.SKY_FRAGMENT,
        "waveform_field": waveform_atmosphere.FIELD_COMPUTE,
        "waveform_medium": waveform_atmosphere.MEDIUM_INJECT_SOURCE,
        "waveform_fog_integrate": FOG_INTEGRATE_COMPUTE,
        "waveform_give_section": waveform_floor_give.FLOOR_GIVE_SECTION_COMPUTE,
        "waveform_give_blur": waveform_floor_give.FLOOR_GIVE_BLUR_COMPUTE,
        "waveform_give_reach": waveform_floor_give.FLOOR_GIVE_REACH_COMPUTE,
        "waveform_smoke_source": waveform_smoke.SOURCE,
        "waveform_smoke_carry": waveform_smoke.CARRY,
        "waveform_smoke_vertex": waveform_smoke.VERTEX,
        "waveform_smoke_fragment": waveform_smoke.FRAGMENT,
    }


#: Each pass file: (file, body, pass id). The ribbon's body and both continuation extensions are one draw (its vertex
#: stage decodes the part); its body and light passes share their values (one prefix).
PASS_FILES = (
    ("waveform_ribbon.vert", "waveform_ribbon_vertex", "ribbon"),
    ("waveform_ribbon_mirror.vert", "waveform_ribbon_vertex", "ribbon_mirror"),
    ("waveform_ribbon_front.vert", "waveform_ribbon_vertex", "ribbon"),
    ("waveform_ribbon_front.frag", "waveform_ribbon_front", "ribbon"),
    ("waveform_ribbon_body.frag", "waveform_ribbon_body", "ribbon"),
    ("waveform_ribbon_body_sorted.frag", "waveform_ribbon_body_sorted", "ribbon"),
    ("waveform_ribbon_light.frag", "waveform_ribbon_light", "ribbon"),
    ("waveform_ribbon_light_mirror.frag", "waveform_ribbon_light", "ribbon_mirror"),
    ("waveform_ribbon_mirror.frag", "waveform_ribbon_mirror", "ribbon_mirror"),
    ("waveform_cloth_mirror.vert", "waveform_cloth_mirror_vertex", "cloth_mirror"),
    ("waveform_cloth_mirror.frag", "waveform_cloth_mirror_fragment", "cloth_mirror"),
    ("waveform_ribbon_behind.vert", "waveform_ribbon_vertex", "ribbon_behind"),
    ("waveform_ribbon_behind.frag", "waveform_ribbon_light", "ribbon_behind"),
    ("waveform_ribbon_shadow.vert", "waveform_ribbon_shadow_vertex", "ribbon_shadow"),
    ("waveform_ribbon_shadow.frag", "waveform_ribbon_shadow_fragment", "ribbon_shadow"),
    ("waveform_strays.vert", "waveform_strays_vertex", "strays"),
    ("waveform_strays_mirror.vert", "waveform_strays_vertex", "strays_mirror"),
    ("waveform_strays.frag", "waveform_strays_fragment", "strays"),
    ("waveform_strays_mirror.frag", "waveform_strays_fragment", "strays_mirror"),
    ("waveform_bursts.vert", "waveform_bursts_vertex", "bursts"),
    ("waveform_bursts_mirror.vert", "waveform_bursts_vertex", "bursts_mirror"),
    ("waveform_bursts.frag", "waveform_bursts_fragment", "bursts"),
    ("waveform_bursts_mirror.frag", "waveform_bursts_fragment", "bursts_mirror"),
    ("waveform_beads.vert", "waveform_beads_vertex", "beads"),
    ("waveform_beads.frag", "waveform_beads_fragment", "beads"),
    ("waveform_bead_glow.vert", "waveform_bead_glow_vertex", "bead_glow"),
    ("waveform_bead_glow_mirror.vert", "waveform_bead_glow_vertex", "bead_glow_mirror"),
    ("waveform_bead_glow.frag", "waveform_bead_glow_fragment", "bead_glow"),
    ("waveform_bead_glow_mirror.frag", "waveform_bead_glow_mirror_fragment", "bead_glow_mirror"),
    ("waveform_floor.vert", "waveform_floor_vertex", "floor"),
    ("waveform_floor_prepass.vert", "waveform_floor_vertex", "floor_prepass"),
    ("waveform_floor.frag", "waveform_floor_fragment", "floor"),
    ("waveform_floor_shadowed.frag", "waveform_floor_fragment", "floor"),
    ("waveform_floor_prepass.frag", "waveform_floor_fragment", "floor_prepass"),
    ("waveform_floor_prepass_cache.vert", "waveform_floor_vertex", "floor_prepass_cache"),
    ("waveform_floor_prepass_cache.frag", "waveform_floor_fragment", "floor_prepass_cache"),
    ("waveform_floor_cache.vert", "waveform_floor_vertex", "floor_cache"),
    ("waveform_floor_cache.frag", "waveform_floor_fragment", "floor_cache"),
    ("waveform_stones.vert", "waveform_stones_vertex", "stones"),
    ("waveform_stones.mesh", "waveform_stones_mesh", "stones"),
    ("waveform_stones.task", "waveform_stones_task", "stones"),
    ("waveform_stones.frag", "waveform_stones_fragment", "stones"),
    ("waveform_sky.vert", "waveform_sky_vertex", "sky"),
    ("waveform_sky_mirror.vert", "waveform_sky_vertex", "sky_mirror"),
    ("waveform_sky.frag", "waveform_sky_fragment", "sky"),
    ("waveform_sky_mirror.frag", "waveform_sky_fragment", "sky_mirror"),
    ("waveform_field.comp", "waveform_field", "field"),
    ("waveform_medium.comp", "waveform_medium", "medium"),
    ("waveform_medium_mirror.comp", "waveform_medium", "medium_mirror"),
    ("waveform_fog_integrate.comp", "waveform_fog_integrate", "integrate"),
    ("waveform_fog_integrate_mirror.comp", "waveform_fog_integrate", "integrate_mirror"),
    ("waveform_give_section.comp", "waveform_give_section", "give_section"),
    ("waveform_give_blur.comp", "waveform_give_blur", "give_blur"),
    ("waveform_give_reach.comp", "waveform_give_reach", "give_reach"),
    ("waveform_smoke_source.comp", "waveform_smoke_source", "smoke_source"),
    ("waveform_smoke_carry.comp", "waveform_smoke_carry", "smoke_carry"),
    ("waveform_smoke.vert", "waveform_smoke_vertex", "smoke"),
    ("waveform_smoke_mirror.vert", "waveform_smoke_vertex", "smoke_mirror"),
    ("waveform_smoke.frag", "waveform_smoke_fragment", "smoke"),
    ("waveform_smoke_mirror.frag", "waveform_smoke_fragment", "smoke_mirror"),
)

_BLOCK = re.compile(r"layout\s*\(\s*std140\s*,\s*binding\s*=\s*\d+\s*\)\s*uniform\s+(\w+)\s*\{(.*?)\}\s*;", re.S)
_MEMBER = re.compile(r"^\s*(\w+)\s+(\w+)\s*(?:\[\s*(\d+)\s*\])?\s*;", re.M)
#: Numbers a member type takes (a std140 block's scalar, vector and matrix types the Waveform programs declare).
_COMPONENTS = {"float": 1, "int": 1, "uint": 1, "bool": 1, "vec2": 2, "ivec2": 2, "vec3": 3, "ivec3": 3, "vec4": 4,
               "ivec4": 4, "mat3": 9, "mat4": 16, "uvec4": 4}


def _own_block(text: str) -> str:
    stripped = re.sub(r"//[^\n]*", "", text)
    blocks = [block for block in _BLOCK.findall(stripped) if block[0] != "SrpssConventions"]
    if len(blocks) != 1:
        raise ValueError(f"a Waveform program declares one block of its own, not {len(blocks)}")
    return blocks[0][1]


def block_members(text: str) -> tuple[str, ...]:
    """The members of the one std140 block a body declares as its own, in order (comments ignored; the conventions
    block, ``SrpssConventions``, is the core's)."""
    return tuple(name for _kind, name, _size in _MEMBER.findall(_own_block(text)))


def block_numbers(text: str) -> dict[str, int]:
    """Each member of the body's own block and how many numbers it takes (its components times its elements)."""
    return {name: _COMPONENTS[kind] * (int(size) if size else 1) for kind, name, size in _MEMBER.findall(_own_block(text))}


def block_types(text: str) -> dict[str, str]:
    """Each member of the body's own block and its GLSL type (``vec4[6]`` for an array)."""
    return {name: kind + (f"[{size}]" if size else "") for kind, name, size in _MEMBER.findall(_own_block(text))}


def pass_types() -> dict[str, dict[str, str]]:
    """Each pass id's members (unprefixed) and their GLSL types, in block order."""
    bodies = _bodies()
    return {pass_id: block_types(bodies[body]) for _name, body, pass_id in PASS_FILES}


def pass_numbers() -> dict[str, dict[str, int]]:
    """Each pass id's members (unprefixed) and their numbers, in block order."""
    bodies = _bodies()
    return {pass_id: block_numbers(bodies[body]) for _name, body, pass_id in PASS_FILES}


def instanced(text: str) -> str:
    """The text with every anonymous block named (``extruded_bubble_shaders.instance_name``, R-255) and each member read
    through it (``uMvp`` -> ``blk_RibbonDraw.uMvp``). Written where it is read, not as a define after the block as the
    other modes' texts do: a pass file already defines the same member to its pass's name, and that define then renames
    the member behind the instance too."""
    from rendering.native.extruded_bubble_shaders import _ANONYMOUS_BLOCK, _BLOCK_MEMBER, instance_name

    owner: dict[str, str] = {}
    declared: list[str] = []

    def named(match: re.Match) -> str:
        head, block, body = match.groups()
        owner.update({member: instance_name(block) for member in _BLOCK_MEMBER.findall(re.sub(r"//[^\n]*", "", body))})
        declared.append(f"{head}{body}}} {instance_name(block)};")
        return f"\0{len(declared) - 1}\0"

    text = _ANONYMOUS_BLOCK.sub(named, text)
    read = re.compile(r"(?<![\w.])(" + "|".join(map(re.escape, sorted(owner, key=len, reverse=True))) + r")\b")
    lines = []
    for line in text.split("\n"):
        code, comment, rest = line.partition("//")
        lines.append(read.sub(lambda m: f"{owner[m[1]]}.{m[1]}", code) + comment + rest)
    return re.sub("\0(\\d+)\0", lambda m: declared[int(m[1])], "\n".join(lines))


def body_text(text: str) -> str:
    """A converted text as its body file holds it: without its version line (the pass file's first line), its blocks
    named (``instanced``)."""
    if not text.startswith(_VERSION):
        raise ValueError("a Waveform program's text starts with its version line")
    return instanced(text[len(_VERSION):])


#: The defines of the pass files drawn into a target with fewer attachments than the scene's (the native core requires a
#: program to write exactly its target's attachments; OpenGL drops the rest, so the Python renderer draws either form
#: alike): ``SRPSS_NO_EMISSION`` for one without emission (the planar reflection, the floor's pre-pass: the write
#: lands in a plain variable, ``target.SCENE_EMISSION_OUTPUT_GLSL``), ``SRPSS_NO_DEPTH`` for one without depth (the
#: pre-pass: the floor leaves ``gl_FragDepth`` unwritten).
FILE_DEFINES = {name: ("SRPSS_NO_EMISSION", "SRPSS_GL_FORM_TARGET") for name in (
    "waveform_ribbon_light_mirror.frag", "waveform_strays_mirror.frag", "waveform_bursts_mirror.frag",
    "waveform_bead_glow_mirror.frag", "waveform_sky_mirror.frag", "waveform_ribbon_behind.frag",
    "waveform_smoke_mirror.frag")}
#: ``SRPSS_NO_WATER``: what a pass draws of the floor knows nothing of the water on it (the pre-pass, both caches).
FILE_DEFINES["waveform_floor_prepass.frag"] = ("SRPSS_NO_EMISSION", "SRPSS_NO_DEPTH", "SRPSS_GL_FORM_TARGET", "SRPSS_NO_WATER",
                                               "SRPSS_PREPASS", "SRPSS_GIVE_REACH")
#: What it reads of the maps, kept on its own pixels: its own text up to there, its three r32f outputs; like the floor's
#: cache its mesh is clipped away while nothing reads it.
FILE_DEFINES["waveform_floor_prepass_cache.vert"] = ("SRPSS_GL_FORM_TARGET", "SRPSS_FLOOR_CACHE")
FILE_DEFINES["waveform_floor_prepass_cache.frag"] = (*FILE_DEFINES["waveform_floor_prepass.frag"][:-1], "SRPSS_PREPASS_CACHE")
#: The floor cache (8.W): its four r32f outputs (``SRPSS_FLOOR_CACHE``), no emission, no depth, on the scene's own pixel
#: grid (the core's row order and the item's clip, as the floor's: its texelFetch reads the texel the cache wrote).
FILE_DEFINES["waveform_floor_cache.vert"] = ("SRPSS_FLOOR_CACHE",)
FILE_DEFINES["waveform_floor_cache.frag"] = ("SRPSS_NO_EMISSION", "SRPSS_NO_DEPTH", "SRPSS_NO_WATER", "SRPSS_FLOOR_CACHE",
                                             "SRPSS_SCENE_ITEM_ONLY")
#: The passes into the targets only the floor samples (the planar reflection, the pre-pass: explicit-size, never read
#: by the core) keep OpenGL's memory rows on the core too (``SRPSS_GL_FORM_TARGET``: no row turn,
#: ``conventions.SRPSS_TARGET_CLIP_GLSL``): every backend puts clip -Y at memory row 0, so the floor samples them at
#: its OpenGL-form uv as written. Every pass into the scene draws in the core's row order, top row first (ABI 51).
FILE_DEFINES.update({name: ("SRPSS_GL_FORM_TARGET",) for name in (
    "waveform_ribbon_mirror.vert", "waveform_strays_mirror.vert", "waveform_bursts_mirror.vert",
    "waveform_bead_glow_mirror.vert", "waveform_sky_mirror.vert", "waveform_floor_prepass.vert",
    "waveform_ribbon_behind.vert", "waveform_smoke_mirror.vert")})
#: The pass files drawn into the native core's bucketed scene target: their fragments draw nothing past the scene
#: (``conventions.SRPSS_TARGET_CLIP_FRAGMENT_GLSL``'s ``srpssItemOnly``; the Python renderer's viewport clips there).
FILE_DEFINES.update({name: ("SRPSS_SCENE_ITEM_ONLY",) for name in (
    "waveform_ribbon_body.frag", "waveform_ribbon_body_sorted.frag", "waveform_ribbon_light.frag",
    "waveform_strays.frag", "waveform_bursts.frag", "waveform_beads.frag", "waveform_bead_glow.frag",
    "waveform_sky.frag", "waveform_stones.frag", "waveform_smoke.frag")})
#: The scene's floor: it mirrors the cloth, and under a casting key light (N4.h) it reads the light map as well. It and its
#: pre-pass ask how far a yielding floor's dents reach (``SRPSS_GIVE_REACH``) before they search for its surface.
FILE_DEFINES["waveform_floor.frag"] = ("SRPSS_SCENE_ITEM_ONLY", "SRPSS_CLOTH_MIRROR", "SRPSS_GIVE_REACH")
FILE_DEFINES["waveform_floor_shadowed.frag"] = ("SRPSS_SCENE_ITEM_ONLY", "SRPSS_CLOTH_MIRROR", "SRPSS_GIVE_REACH",
                                                "SRPSS_FLOOR_SHADOW")
FILE_DEFINES.update({name: ("SRPSS_GL_FORM_TARGET",) for name in (
    "waveform_ribbon_mirror.frag", "waveform_cloth_mirror.vert", "waveform_cloth_mirror.frag")})
#: The sheets of cloth against the nearest one's picture (rows up, the card's own pixels: an explicit-size target).
FILE_DEFINES["waveform_ribbon_front.vert"] = ("SRPSS_GL_FORM_TARGET",)
FILE_DEFINES.update({name: ("SRPSS_SCENE_ITEM_ONLY", "SRPSS_CLOTH_FRONT") for name in (
    "waveform_ribbon_body.frag", "waveform_ribbon_body_sorted.frag")})
#: The scene's sky, drawn after the floor at the far plane (``SRPSS_SKY_FAR``), so early depth keeps it off every
#: pixel the floor drew (``native_route.waveform_program``); its mirror keeps its own depth.
FILE_DEFINES["waveform_sky.vert"] = ("SRPSS_SKY_FAR",)


def wrapper_text(body: str, pass_id: str, members: tuple[str, ...], *, defines: tuple[str, ...] = ()) -> str:
    """A pass file: the version line, its target's ``defines`` (``FILE_DEFINES``), the pass's member names and the
    body's include."""
    lines = [_VERSION.rstrip("\n"),
             f"// Waveform Ribbon (rendering/gl_programs/waveform_shader_files.py): {body} for the {pass_id} pass, its "
             "block's members named for it (the arithmetic the body's)"]
    lines += [f"#define {name}" for name in defines]
    lines += [f"#define {member} {member_name(pass_id, member)}" for member in members
              if member_name(pass_id, member) != member]          # a core member keeps its name
    lines.append(f'#include "{body}.glsl"')
    return "\n".join(lines) + "\n"


def pass_members() -> dict[str, tuple[str, ...]]:
    """Each pass id's block members (unprefixed), in order."""
    bodies = _bodies()
    found: dict[str, tuple[str, ...]] = {}
    for _name, body, pass_id in PASS_FILES:
        members = block_members(bodies[body])
        if found.setdefault(pass_id, members) != members:
            raise ValueError(f"the {pass_id} pass's stages declare different blocks")
    return found


#: The native schema's table of the pass files' members (``core/visualizer_engine/waveform_native_members.py``):
#: written from ``pass_numbers`` so the schema needs no renderer import (the engine worker loads every runtime schema).
MEMBERS_MODULE = "core/visualizer_engine/waveform_native_members.py"


def members_module_text() -> str:
    """The text of ``MEMBERS_MODULE``: every pass's block members and their numbers, in pass and block order."""
    lines = ['"""Waveform Ribbon\'s pass members for its native schema (``core.visualizer_engine.waveform_native_schema``):',
             "each pass file's block members (unprefixed), how many numbers each takes and its GLSL type, in pass and",
             "block order.",
             "",
             "Written by ``tools/waveform_shader_files.py --write`` from ``rendering.gl_programs.waveform_shader_files``",
             '(``pass_numbers``); ``tests/test_waveform_shader_files.py`` holds it equal. Never edit by hand."""',
             "",
             "PASS_MEMBERS = ("]
    types = pass_types()
    for pass_id, members in pass_numbers().items():
        lines.append(f"    ({pass_id!r}, (")
        lines += [f"        ({member!r}, {numbers}, {types[pass_id][member]!r}),"for member, numbers in members.items()]
        lines.append("    )),")
    lines.append(")")
    return "\n".join(lines) + "\n"


def waveform_shader_files() -> dict[str, str]:
    """Every Waveform shader file's name and text: the bodies (``.glsl``) and the pass files."""
    bodies = _bodies()
    files = {f"{name}.glsl": body_text(text) for name, text in bodies.items()}
    files.update({name: wrapper_text(body, pass_id, block_members(bodies[body]), defines=FILE_DEFINES.get(name, ()))
                  for name, body, pass_id in PASS_FILES})
    return files


__all__ = ["PASS_FILES", "block_members", "body_text", "instanced", "member_name", "pass_members",
           "waveform_shader_files", "wrapper_text"]
