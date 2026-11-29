"""Sphere's native shader texts (Current_Plan.md N5.3, "Sphere's port"; Native_Port_Playbook.md checklist 16: the
native core draws the Python renderer's own texts).

The Python renderer (``rendering.quick.visualizer.implementations.sphere_voxel``) draws two programs over one std140
frame block (``SphereFrameBlock``): the hero (the lit voxels) and the shadow (the same vertex stage, one flat colour),
the shadow up to twice a frame (its soft layer, then its core), each layer once more with ``uRenderPass`` 1 while a
cohort departs; it patches five members between the layers (``sphere_values.LAYERED_MEMBERS``). Each native pack here
is that text with what the native core needs and OpenGL does not:

- each block member named for the record or settings field that fills it: a layered member for its layer
  (``uVoxelScale`` -> ``soft_u_voxel_scale`` in the soft layer's packs), every other for the program
  (``uFillColor`` -> ``sphere_u_fill_color``), and every block given an instance name
  (``extruded_bubble_shaders.instance_name``: OpenGL links translated uniforms by name across the stages, R-255), as
  Extruded Spectrum's packs do;
- ``uRenderPass`` a constant of the pass's own pack (``VERTEX_PACKS``), taken out of the block (a ``const int``, so
  the outtake branch reads as uniform control flow, as it is); the fragments never read it, so one fragment pack
  serves a layer's two draws;
- the cohorts' section, lane and outtake arrays (``int[4]``) declared ``float[4]`` and read through ``int()``
  (``sphere_values.FLOAT_ARRAYS``): the core fills an int member from a u32 only under a range rule, which an array
  cannot take (``mode_schema.cpp``), and refuses a uint array (Qt's OpenGL uploads one element of it); an f64 sequence
  fills a float array. The values are 0 to 3 (``SphereParticleCohort``' validation), exact in a float, and std140 lays
  both arrays out alike (a 16-byte stride);
- the content fade (``uFade``) the core's ``u_fade`` in its place (``sphere_values.CORE_FILLED``): the card's content
  fade with the scene's opacity folded in, the value Python draws with (its node folds it), which the published record
  does not hold;
- the hero fragment's wallpaper uv from the core's members: Python's ``fragPixel(uTargetSize) + uBackdropMap.xy`` is
  the window's pixel (its scene target lies at ``uBackdropMap.xy`` past the viewport's origin), which the core's
  ``u_window_from_target_x/y`` give exactly from its own target's pixel (``fragPixel(u_target_px)``); ``uBackdropMap``
  is then the viewport itself (``sphere_values.settings_values``) and ``uTargetSize`` leaves the block.

Sphere's clip depth (``sceneClipDepth``: OpenGL's -w..w over the camera's near and far planes) needs no edit, unlike
Extruded Spectrum's: ``sceneProjectSphere``'s camera rests at 4.8 and the farthest travel (``sphere_reach``'s extent,
under 2.6 radii) keeps w within 2.2 to 7.4, where the depth runs 0.84 to 0.99 of w: inside both backends' clip range
(Vulkan's 0..w as OpenGL's -w..w), its order the same on both.

The arithmetic is the Python text's. The texts are made here in memory and baked by ``tools/sphere_native_shaders.py``
into ``widgets/spotify_visualizer/shaders/sphere``.
"""
from __future__ import annotations

import re

_VERSION = "#version 460 core\n"
#: The layers' vertex packs and their ``uRenderPass``: ``<layer>`` the base draw, ``<layer>_out`` the outtake draw.
VERTEX_PACKS: dict[str, tuple[str, int]] = {
    f"{layer}{suffix}": (layer, render_pass)
    for layer in ("soft", "shadow", "hero") for suffix, render_pass in (("", 0), ("_out", 1))}
#: The frame block both Python programs declare, and the core's members the native stages read in it.
_BLOCK = "SphereFrameBlock"
_CORE_MEMBERS = ("vec3 u_window_from_target_x;", "vec3 u_window_from_target_y;", "vec2 u_target_px;")
_OWN_BLOCK = re.compile(r"(uniform\s+" + _BLOCK + r"\s*\{)([^{}]*)(\}\s*;)")
_PASS_LINE = re.compile(r"^[ \t]*int[ \t]+uRenderPass[ \t]*;[^\n]*\n", re.M)
_FADE_LINE = re.compile(r"^([ \t]*float[ \t]+)uFade([ \t]*;)", re.M)
_TARGET_LINE = re.compile(r"^[ \t]*vec2[ \t]+uTargetSize[ \t]*;[^\n]*\n", re.M)

def _float_arrays() -> tuple[str, ...]:
    from rendering.native.sphere_values import FLOAT_ARRAYS

    return tuple(FLOAT_ARRAYS)


#: The block's int arrays the native packs declare float (see the module's text), and their reads.
_INT_ARRAY = re.compile(r"^([ \t]*)int([ \t]+(?:" + "|".join(_float_arrays()) + r")[ \t]*\[)", re.M)
_INT_READ = re.compile(r"(?<![\w.])(" + "|".join(_float_arrays()) + r")\[([^\[\]]+)\]")
_PYTHON_UV = ("        vec2 uv = (fragPixel(uTargetSize) + uBackdropMap.xy) / uBackdropMap.zw"
              " + reflected.xy * 0.16;\n")
_NATIVE_UV = (
    "        // The window's pixel of this fragment (Python's fragPixel(uTargetSize) + uBackdropMap.xy), from the\n"
    "        // core's target pixel through its exact window map (sphere_shaders.py).\n"
    "        vec3 svTarget = vec3(fragPixel(u_target_px), 1.0);\n"
    "        vec2 svWindow = vec2(dot(u_window_from_target_x, svTarget), dot(u_window_from_target_y, svTarget));\n"
    "        vec2 uv = (svWindow - uBackdropMap.xy) / uBackdropMap.zw + reflected.xy * 0.16;\n")


def native_block_layout():
    """The packs' ``SphereFrameBlock`` as the core packs it (by the Python members' names): the Python block without
    ``uRenderPass`` and ``uTargetSize``, the core's members at its end."""
    from rendering.gl_programs.scene3d import Scene3DBlockLayout
    from rendering.native.sphere_values import block_layout

    from rendering.native.sphere_values import native_type

    from rendering.native.sphere_values import CORE_FILLED

    fields = tuple((CORE_FILLED.get(name, name), native_type(name, kind)) for name, kind in block_layout().fields
                   if name not in ("uRenderPass", "uTargetSize"))
    core = tuple((member.split()[1].rstrip(";"), member.split()[0]) for member in _CORE_MEMBERS)
    return Scene3DBlockLayout.of(_BLOCK, fields + core)


def vertex_pack_name(pass_name: str) -> str:
    """A pass's vertex pack's source name (``sphere_<pass>.vert``)."""
    return f"sphere_{pass_name}.vert"


def fragment_pack_name(layer: str) -> str:
    """A layer's fragment pack's source name (``sphere_<layer>.frag``): both of its passes draw it."""
    return f"sphere_{layer}.frag"


def _replaced(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"expected once in the Python text: {old!r}")
    return text.replace(old, new)


def _block(text: str) -> str:
    """The stage's frame block without ``uRenderPass`` (the pack's constant) and ``uTargetSize`` (the core's target
    pixels stand for it), with the core's members at its end; every stage declares it alike."""
    if len(_OWN_BLOCK.findall(text)) != 1:
        raise ValueError("a Sphere stage declares its SphereFrameBlock once")

    def edited(match: re.Match) -> str:
        body = match.group(2)
        if len(_PASS_LINE.findall(body)) != 1 or len(_TARGET_LINE.findall(body)) != 1:
            raise ValueError("the SphereFrameBlock holds uRenderPass and uTargetSize once each")
        body = _TARGET_LINE.sub("", _PASS_LINE.sub("", body))
        body, faded = _FADE_LINE.subn(r"\1u_fade\2", body)
        if faded != 1:
            raise ValueError("the SphereFrameBlock holds uFade once")
        body, arrays = _INT_ARRAY.subn(r"\1float\2", body)
        if arrays != len(_float_arrays()):
            raise ValueError("the SphereFrameBlock holds the cohorts' int arrays once each")
        return match.group(1) + body.rstrip() + "\n" + "".join(f"    {m}\n" for m in _CORE_MEMBERS) + match.group(3)

    block = _OWN_BLOCK.search(text)
    # The arrays' reads, after the block (its declarations keep their names).
    return text[:block.start()] + edited(block) + _INT_READ.sub(r"int(\1[\2])", text[block.end():])


def _final(layer: str, member: str) -> str:
    from rendering.native.sphere_values import pass_member_name

    return pass_member_name(layer, member)


def _constants(text: str, layer: str, render_pass: int, comment: str) -> str:
    """The version line, a comment, the pass's ``uRenderPass`` constant and a ``#define`` per renamed member."""
    from rendering.native.sphere_values import DROPPED_MEMBERS, VARIANT_MEMBERS, block_layout

    if not text.startswith(_VERSION):
        raise ValueError("a Sphere text starts with its version line")
    lines = [f"// Sphere (rendering/native/sphere_shaders.py): {comment}, its block's members named for it (the "
             "arithmetic the Python text's)",
             f"const int uRenderPass = {int(render_pass)};"]
    lines += [f"#define {member} {_final(layer, member)}" for member, _kind in block_layout().fields
              if member not in VARIANT_MEMBERS and member not in DROPPED_MEMBERS and _final(layer, member) != member]
    return _VERSION + "\n".join(lines) + "\n" + text[len(_VERSION):]


def _instanced(text: str, layer: str) -> str:
    """Every anonymous block of the text given its instance name (``extruded_bubble_shaders._instanced``' rule,
    R-255), each member read through it: a member of the frame block by its native name in ``layer``."""
    from rendering.native.extruded_bubble_shaders import _ANONYMOUS_BLOCK, _BLOCK_MEMBER, instance_name
    from rendering.native.sphere_values import block_layout

    own = {member for member, _kind in block_layout().fields}

    def named(match: re.Match) -> str:
        head, block, body = match.group(1), match.group(2), match.group(3)
        instance = instance_name(block)
        defines = []
        for member in _BLOCK_MEMBER.findall(body):
            final = _final(layer, member) if member in own else member
            defines.append(f"#define {final} {instance}.{final}")
        return f"{head}{body}}} {instance};\n" + "\n".join(defines)

    return _ANONYMOUS_BLOCK.sub(named, text)


def native_vertex(text: str) -> str:
    """The vertex stage with the core's block."""
    return _block(text)


def native_fragment(text: str) -> str:
    """The hero fragment with the core's block and its wallpaper uv from the core's window map."""
    return _replaced(_block(text), _PYTHON_UV, _NATIVE_UV)


def _native(text: str, layer: str, render_pass: int, comment: str) -> str:
    return _instanced(_constants(text, layer, render_pass, comment), layer)


def shader_files() -> dict[str, str]:
    """Every native pack's source name and text: a vertex pack a pass, a fragment pack a layer."""
    from rendering.quick.visualizer.implementations.sphere_voxel import (
        _FRAGMENT_SOURCE, _SHADOW_FRAGMENT_SOURCE, _SHADOW_VERTEX_SOURCE, _VERTEX_SOURCE)

    if _SHADOW_VERTEX_SOURCE != _VERTEX_SOURCE:
        raise ValueError("Sphere's shadow vertex stage is no longer the hero's: its packs need their own text")
    vertex = native_vertex(_VERTEX_SOURCE)
    fragments = {"hero": native_fragment(_FRAGMENT_SOURCE), "soft": _block(_SHADOW_FRAGMENT_SOURCE),
                 "shadow": _block(_SHADOW_FRAGMENT_SOURCE)}
    files: dict[str, str] = {}
    for pass_name, (layer, render_pass) in VERTEX_PACKS.items():
        files[vertex_pack_name(pass_name)] = _native(vertex, layer, render_pass,
                                                     f"the {pass_name} pass (uRenderPass {render_pass})")
    for layer, text in fragments.items():
        files[fragment_pack_name(layer)] = _native(text, layer, 0, f"the {layer} layer's fragment")
    return files


#: Where the packs are committed (beside nothing: baked from ``shader_files``' texts).
PACK_FOLDER = ("widgets", "spotify_visualizer", "shaders", "sphere")


def pack(name: str) -> bytes:
    """A baked pack (``<source name>.qsb``) of ``PACK_FOLDER``; ``tools/sphere_native_shaders.py --write`` bakes
    them."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[2].joinpath(*PACK_FOLDER, f"{name}.qsb")
    if not path.is_file():
        raise FileNotFoundError(f"{path.name} is missing: run tools/sphere_native_shaders.py --write")
    return path.read_bytes()


__all__ = ["PACK_FOLDER", "VERTEX_PACKS", "fragment_pack_name", "native_block_layout", "native_fragment",
           "native_vertex", "pack", "shader_files", "vertex_pack_name"]
