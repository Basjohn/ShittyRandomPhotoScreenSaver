"""Extruded Spectrum's native shader texts (Current_Plan.md N5.3, "The port, Extruded Spectrum first";
Native_Port_Playbook.md checklist 16: the native core draws the Python renderer's own texts).

The Python renderer (``rendering.quick.visualizer.implementations.extruded_spectrum``) draws one program
(``rendering.gl_programs.extruded_spectrum_program``: the bars, one std140 pass block) up to three times a frame, its
``uPass`` flipped between the draws. Each native pack here is that text with what the native core needs and OpenGL
does not:

- each block member named for the program (``uFill`` -> ``bars_u_fill``, the record or settings field that fills it:
  ``extruded_spectrum_values.member_name``), every block given an instance name
  (``extruded_bubble_shaders.instance_name``: OpenGL links translated uniforms by name across the stages, R-255), as
  Extruded Bubble's and Neon Lake's packs do;
- ``uPass`` a constant of the pass's own pack (``PASSES``), taken out of the block: a ``const int`` (not a
  ``#define``), so the derivative rule (R-210, ``tests/test_shader_derivatives.py``) reads the cast-shadow branch's
  early return as uniform, as it is;
- the fragment's wallpaper uv from the core's members: Python's ``fragPixel(uTargetSize) + uBackdropMap.xy`` is the
  window's pixel (its scene target lies at ``uBackdropMap.xy`` past the viewport's origin), which the core's
  ``u_window_from_target_x/y`` give exactly from its own target's pixel (``fragPixel(u_target_px)``, rows top first on
  every backend); ``uBackdropMap`` is then the viewport itself (``extruded_spectrum_values.settings_values``) and
  ``uTargetSize`` leaves the block;
- the vertex stage's hand-written OpenGL clip depth (``clamp(-screen.z / camera, -1, 1) * w``) runs 0 to w where the
  target's does (Vulkan), as Neon Lake's does: the view depth spans both signs, so Vulkan would clip everything nearer
  than the pivot otherwise.

The arithmetic is the Python text's. The texts are made here in memory and baked by ``tools/es_native_shaders.py``
into ``widgets/spotify_visualizer/shaders/extruded_spectrum`` (a subfolder: the Python references' key hashes the
shader folder's own files, which these never are). The cast shadow (pass 4) has no pack: it is never drawn
(``EXTRUDED_CAST_SHADOW_AVAILABLE`` is False, R-128).
"""
from __future__ import annotations

import re

_VERSION = "#version 460 core\n"

#: The passes a frame draws, by the native pass name: the pack's ``uPass`` (``QuickExtrudedSpectrumRenderer.render``'s
#: ``draw(n)``), in the renderer's order of a frame (one of the two bar passes, then the reflection, then the ghost).
PASSES: dict[str, int] = {"bars_opaque": 0, "bars_translucent": 3, "reflection": 2, "ghost": 1}
#: The program's block (``ExtrudedSpectrum``) and the core's members its native stages read in it.
_BLOCK = "ExtrudedSpectrum"
_CORE_MEMBERS = ("vec3 u_window_from_target_x;", "vec3 u_window_from_target_y;", "vec2 u_target_px;")
_OWN_BLOCK = re.compile(r"(uniform\s+" + _BLOCK + r"\s*\{)([^{}]*)(\}\s*;)")
_PASS_LINE = re.compile(r"^[ \t]*int[ \t]+uPass[ \t]*;[^\n]*\n", re.M)
_TARGET_LINE = re.compile(r"^[ \t]*vec2[ \t]+uTargetSize[ \t]*;[^\n]*\n", re.M)
_MAIN = "void main() {"
_PYTHON_UV = ("        vec2 uv = (fragPixel(uTargetSize) + uBackdropMap.xy) / uBackdropMap.zw"
              " + vec2(r.x, r.y) * 0.35;\n")
_NATIVE_UV = (
    "        // The window's pixel of this fragment (Python's fragPixel(uTargetSize) + uBackdropMap.xy), from the\n"
    "        // core's target pixel through its exact window map (extruded_spectrum_shaders.py).\n"
    "        vec3 esTarget = vec3(fragPixel(u_target_px), 1.0);\n"
    "        vec2 esWindow = vec2(dot(u_window_from_target_x, esTarget), dot(u_window_from_target_y, esTarget));\n"
    "        vec2 uv = (esWindow - uBackdropMap.xy) / uBackdropMap.zw + vec2(r.x, r.y) * 0.35;\n")
_DEPTH_MAIN = """void main() {
    esMain();
    // The Python text's OpenGL clip depth (-w to w) into the target's 0 to w where its clip depth runs so (Vulkan).
    if (srpssConventions.w > 0.5) gl_Position.z = 0.5 * (gl_Position.z + gl_Position.w);
}
"""


def native_block_layout():
    """The packs' ``ExtrudedSpectrum`` block as the core packs it (``_block``' edit of the Python block, by the Python
    members' names): the Python block without ``uPass`` and ``uTargetSize``, the core's members at its end."""
    from rendering.gl_programs.scene3d import Scene3DBlockLayout
    from rendering.native.extruded_spectrum_values import block_layout

    fields = tuple((name, kind) for name, kind in block_layout().fields if name not in ("uPass", "uTargetSize"))
    core = tuple((member.split()[1].rstrip(";"), member.split()[0]) for member in _CORE_MEMBERS)
    return Scene3DBlockLayout.of(_BLOCK, fields + core)


def vertex_pack_name(pass_name: str) -> str:
    """A pass's vertex pack's source name (``es_<pass>.vert``)."""
    return f"es_{pass_name}.vert"


def fragment_pack_name(pass_name: str) -> str:
    """A pass's fragment pack's source name (``es_<pass>.frag``)."""
    return f"es_{pass_name}.frag"


def _replaced(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"expected once in the Python text: {old!r}")
    return text.replace(old, new)


def _block(text: str) -> str:
    """The stage's own block without ``uPass`` (the pack's constant) and ``uTargetSize`` (the core's target pixels
    stand for it), with the core's members it reads at its end; each stage declares it alike."""
    if len(_OWN_BLOCK.findall(text)) != 1:
        raise ValueError("an Extruded Spectrum stage declares its ExtrudedSpectrum block once")

    def edited(match: re.Match) -> str:
        body = match.group(2)
        if len(_PASS_LINE.findall(body)) != 1 or len(_TARGET_LINE.findall(body)) != 1:
            raise ValueError("the ExtrudedSpectrum block holds uPass and uTargetSize once each")
        body = _TARGET_LINE.sub("", _PASS_LINE.sub("", body))
        return match.group(1) + body.rstrip() + "\n" + "".join(f"    {m}\n" for m in _CORE_MEMBERS) + match.group(3)

    return _OWN_BLOCK.sub(edited, text)


def _constants(text: str, pass_index: int, comment: str) -> str:
    """The version line, a comment, the pass's ``uPass`` constant and a ``#define`` per renamed member, the rest."""
    from rendering.native.extruded_spectrum_values import VARIANT_MEMBERS, block_layout, member_name

    if not text.startswith(_VERSION):
        raise ValueError("an Extruded Spectrum text starts with its version line")
    lines = [f"// Extruded Spectrum (rendering/native/extruded_spectrum_shaders.py): {comment}, its block's members "
             "named for it (the arithmetic the Python text's)",
             f"const int uPass = {int(pass_index)};"]
    lines += [f"#define {member} {member_name(member)}" for member, _kind in block_layout().fields
              if member not in VARIANT_MEMBERS and member != "uTargetSize" and member_name(member) != member]
    return _VERSION + "\n".join(lines) + "\n" + text[len(_VERSION):]


def _instanced(text: str) -> str:
    """Every anonymous block of the text given its instance name (``extruded_bubble_shaders._instanced``' rule,
    R-255), each member read through it: a member of the program's own block by its native name."""
    from rendering.native.extruded_bubble_shaders import _ANONYMOUS_BLOCK, _BLOCK_MEMBER, instance_name
    from rendering.native.extruded_spectrum_values import block_layout, member_name

    own = {member for member, _kind in block_layout().fields}

    def named(match: re.Match) -> str:
        head, block, body = match.group(1), match.group(2), match.group(3)
        instance = instance_name(block)
        defines = []
        for member in _BLOCK_MEMBER.findall(body):
            final = member_name(member) if member in own else member
            defines.append(f"#define {final} {instance}.{final}")
        return f"{head}{body}}} {instance};\n" + "\n".join(defines)

    return _ANONYMOUS_BLOCK.sub(named, text)


def native_vertex(text: str) -> str:
    """The vertex stage with the core's block and its clip depth the target's (its own ``main`` run as ``esMain``)."""
    from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_GLSL

    text = _block(text)
    return _replaced(text, _MAIN, SRPSS_CONVENTIONS_GLSL + "void esMain() {") + _DEPTH_MAIN


def native_fragment(text: str) -> str:
    """The fragment stage with the core's block and its wallpaper uv from the core's window map."""
    return _replaced(_block(text), _PYTHON_UV, _NATIVE_UV)


def _native(text: str, pass_name: str) -> str:
    return _instanced(_constants(text, PASSES[pass_name], f"the {pass_name} pass (uPass {PASSES[pass_name]})"))


def shader_files() -> dict[str, str]:
    """Every native pack's source name and text: a vertex and a fragment pack a pass."""
    from rendering.gl_programs.extruded_spectrum_program import EXTRUDED_FRAGMENT_SOURCE, EXTRUDED_VERTEX_SOURCE

    vertex, fragment = native_vertex(EXTRUDED_VERTEX_SOURCE), native_fragment(EXTRUDED_FRAGMENT_SOURCE)
    files: dict[str, str] = {}
    for pass_name in PASSES:
        files[vertex_pack_name(pass_name)] = _native(vertex, pass_name)
        files[fragment_pack_name(pass_name)] = _native(fragment, pass_name)
    return files


#: Where the packs are committed (beside nothing: baked from ``shader_files``' texts).
PACK_FOLDER = ("widgets", "spotify_visualizer", "shaders", "extruded_spectrum")


def pack(name: str) -> bytes:
    """A baked pack (``<source name>.qsb``) of ``PACK_FOLDER``; ``tools/es_native_shaders.py --write`` bakes them."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[2].joinpath(*PACK_FOLDER, f"{name}.qsb")
    if not path.is_file():
        raise FileNotFoundError(f"{path.name} is missing: run tools/es_native_shaders.py --write")
    return path.read_bytes()


__all__ = ["PACK_FOLDER", "PASSES", "fragment_pack_name", "native_block_layout", "native_fragment", "native_vertex",
           "pack", "shader_files", "vertex_pack_name"]
