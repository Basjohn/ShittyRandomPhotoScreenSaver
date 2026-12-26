"""Extruded Bubble's native shader texts (Current_Plan.md N5.6, "Native record and route"; Native_Port_Playbook.md
checklist 16: the native core draws the Python renderer's own texts).

The Python renderer (``rendering.quick.visualizer.implementations.extruded_bubble``) draws twelve programs from four
portable families (``rendering.gl_programs.extruded_bubble_program``: one std140 pass block a family), each program
holding its own values of its family's block. The core fills a block member by name from one source for every pass
that declares it (``native/core/src/mode_content.cpp``), so each program's texts here name its members for it
(``uTime`` -> ``shells_u_time``, the core's own members kept: ``member_name``), as Waveform's pass files do
(``rendering.gl_programs.waveform_shader_files``): the arithmetic is the Python text's, only the names differ, and the
Python renderer packs by its layouts' offsets, which the renames leave as they are.

The texts are made here in memory and baked by ``tools/eb_native_shaders.py`` into
``widgets/spotify_visualizer/shaders/extruded_bubble`` (a subfolder: the Python references' key hashes the shader
folder's own files, which these never are). Variants the core needs and OpenGL does not:

- ``sorted``: a transparent program's pack for a device the order-independent gate refuses (D17 choice D):
  ``SCENE_OIT_GLSL`` replaced by ``SORTED_GLSL``, its emission moved to the owner's location 1;
- the glint proxies draw into the probe's cube (one attachment), so their emission is a plain variable (OpenGL drops
  an unattached output; the core requires a program to write exactly its target's attachments);
- an input or output without a location gets the location its stage pairs it with (SPIR-V requires one);
- every anonymous block gets an instance name, the same in every stage (``_instanced``: OpenGL links the translated
  uniforms by name across stages);
- a program drawn into a bucketed scene target (``PLACED``) places its clip position in the bucket's first scene
  pixels and draws nothing in its slack (``placed_vertex``, ``placed_fragment``), as Python's viewport does.
"""
from __future__ import annotations

import functools
import re

_VERSION = "#version 460 core\n"


def _texts() -> dict[str, tuple[str, str, object]]:
    """Each Python program key -> (vertex text, fragment text, its family's block layout), in the renderer's order."""
    from rendering.gl_programs import extruded_bubble_program as p

    return {
        "backdrop": (p.FULL_VERTEX, p.BACKDROP_FRAGMENT, p.FULLSCREEN_BLOCK),
        "probe_backdrop": (p.FULL_VERTEX, p.PROBE_BACKDROP_FRAGMENT, p.FULLSCREEN_BLOCK),
        "shafts": (p.FULL_VERTEX, p.SHAFT_FRAGMENT, p.FULLSCREEN_BLOCK),
        "blur": (p.FULL_VERTEX, p.BLUR_FRAGMENT, p.FULLSCREEN_BLOCK),
        "shells": (p.BUBBLE_VERTEX, p.BUBBLE_FRAGMENT, p.GLASS_BLOCK),
        "clusters": (p.CLUSTER_VERTEX, p.CLUSTER_FRAGMENT, p.GLASS_BLOCK),
        "beads": (p.BEAD_VERTEX, p.BUBBLE_FRAGMENT, p.GLASS_BLOCK),
        "near": (p.BUBBLE_VERTEX, p.NEAR_FRAGMENT, p.GLASS_BLOCK),
        "near_clusters": (p.CLUSTER_VERTEX, p.NEAR_CLUSTER_FRAGMENT, p.GLASS_BLOCK),
        "proxies": (p.PARTICLE_VERTEX, p.PARTICLE_FRAGMENT, p.PARTICLE_BLOCK),
        "specks": (p.SPECK_VERTEX, p.PARTICLE_FRAGMENT, p.PARTICLE_BLOCK),
        "trails": (p.TRAIL_VERTEX, p.TRAIL_FRAGMENT, p.TRAIL_BLOCK),
    }


#: The Python program keys, in the renderer's order (``extruded_bubble._PROGRAMS``).
PROGRAMS = ("backdrop", "probe_backdrop", "shafts", "blur", "shells", "clusters", "beads", "near", "near_clusters",
            "proxies", "specks", "trails")
#: The programs drawn into the transparency target (each ships a sorted pack).
TRANSPARENT = ("shells", "clusters", "beads", "trails")
#: The programs a scene with Atmosphere draws from packs of their own (``eb_<program>_clear``: ``EB_CLEAR_GLASS`` set in
#: the Python text, which without it is the text every other scene runs).
CLEAR = ("shells", "clusters", "beads")
#: Those of them drawn round at the picture's edge over the sunlit shelf (``eb_<program>_clear_ledge.frag``, ``EB_LEDGE`` set;
#: their vertex stage is the clear glass's). Packs of their own: a branch in the shared text, though no other scene takes
#: it, changed how its sums round, and so a few pixels of every scene with clear glass (23 Dec).
LEDGE = ("shells", "clusters")
#: The programs that trace glass, every look of it: they read ``eb_frame_edge``'s small image.
EDGED = (*CLEAR, "near", "near_clusters")
#: The programs that take Abyssal Lanterns' light (``extruded_bubble_lanterns``), each from packs of its own
#: (``eb_<program>[_clear]_lanterns``): a scene without them runs the packs it always ran.
LANTERN_LIT = (*EDGED, "specks")
#: The clear glass that takes frost (``extruded_bubble_frost``), from packs of its own (``eb_<program>_clear_frost``): frosted
#: glass is always clear glass, so there is one look of it.
FROSTED = ("shells", "clusters")
#: The Kelp Habitat's draws (``extruded_bubble_habitat``), in the order they are drawn. They are the core's alone (no
#: Python program draws them), and their three packs share one block's members under this one name, so the record holds
#: each member once.
HABITAT = "habitat"
HABITAT_DRAWS = ("rock", "stem", "leaf", "near")
#: The one of them drawn into the transparency target: what stands nearer than the lens is focused (it ships a sorted
#: pack too).
HABITAT_TRANSPARENT = "near"
#: The programs drawn into the probe's cube (one attachment: no emission output).
CUBE = ("probe_backdrop", "proxies")
#: The setting naming the deepest level of that cube any pass reads (its prefilter step makes no deeper one again).
PROBE_DEEPEST = "probe_deepest"


#: The near layer draws the glass's own texts in the same frame, so its frame state is the glass's: the record holds it
#: once, under the glass's names.
SAME_STATE = {"near": "shells", "near_clusters": "clusters"}


@functools.cache          # N5.6: the route's settings name ~900 members a frame under Auto Rotate
def member_name(program: str, member: str) -> str:
    """A block member's name in a program's native text, the record or settings field that fills it: its program's
    prefix in the core's field-name form, lower case words joined by ``_`` (``member_name("shells", "uTime")`` ->
    ``shells_u_time``, Waveform's rule: ``waveform_native_names.member_name``), a core member keeping its own
    (``rendering.native.mode.MODE_CORE_MEMBERS``: the core fills it per pass)."""
    from rendering.native.mode import MODE_CORE_MEMBERS

    if member in MODE_CORE_MEMBERS:
        return member
    if program in SAME_STATE:
        from rendering.native.extruded_bubble_values import STATE_MEMBERS

        program = SAME_STATE[program] if member in STATE_MEMBERS[program] else program
    return f"{program}_{re.sub(r'(?<!^)(?=[A-Z])', '_', member).lower()}"


def block_layout(program: str):
    """The program's family block layout (``portable_family``'s)."""
    if program == HABITAT:
        from rendering.gl_programs.extruded_bubble_habitat import HABITAT_BLOCK

        return HABITAT_BLOCK
    return _texts()[program][2]


def block_members(program: str) -> tuple[str, ...]:
    """The program's block members (unprefixed), in block order."""
    return tuple(name for name, _kind in block_layout(program).fields)


#: A bubble at the eye has faded nearly away, yet the shared weight counts it a thousand times what stands behind it, so a
#: solid bubble seen through it took its dark: a flat black disc. Each counts by how much of it there is instead.
_WEIGHT = "    weight *= clamp(alpha * 10.0, 0.0, 1.0) + 0.01;\n"
_OWN_WEIGHT = "    weight = min(weight, 60.0) * (alpha * alpha + 0.001);\n"


def _own_weight(fragment: str) -> str:
    """A transparent fragment whose light counts by how much of it there is (``_OWN_WEIGHT``)."""
    if fragment.count(_WEIGHT) != 1:
        raise ValueError("a transparent program's fragment weighs its light once, as SCENE_OIT_GLSL does")
    return fragment.replace(_WEIGHT, _OWN_WEIGHT)


def _covering(fragment: str) -> str:
    """A transparent fragment (either form) whose glow's alpha is what it covers of the scene behind it, for the one
    blend that dims the glow behind by it (``extruded_bubble_program``, ``glass``; ``_glow_files``). Light it only adds
    (``sceneTransparent``'s colour past its alpha) covers nothing."""
    if fragment.count(_MAIN) != 1:
        raise ValueError("a transparent fragment stage has one main")
    cover = "SceneColour.a" if "out vec4 SceneColour;" in fragment else "SceneReveal.r"
    head = _MAIN + _ITEM_ONLY if _MAIN + _ITEM_ONLY in fragment else _MAIN + "\n"
    return (fragment.replace(head, "void ebTransparentMain() {\n")
            + f"{head}    ebTransparentMain();\n    Emission.a = {cover};\n}}\n")


_SORTED_GLSL = """
layout(location = 0) out vec4 SceneColour;
void sceneTransparent(vec3 premultiplied, float alpha, float viewDepth) {
    SceneColour = vec4(premultiplied, alpha);
}
"""
_IN_OUT = re.compile(r"^((?:flat\s+|smooth\s+|noperspective\s+)?)(in|out)(\s+\w+\s+\w+(?:\s*\[\s*\d+\s*\])?\s*;)", re.M)


def _varyings(text: str, direction: str) -> list[str]:
    """The names of a stage's ``direction`` (``in``/``out``) variables in declaration order (attributes and
    fragment outputs included), with or without a location."""
    found = []
    for line in text.splitlines():
        match = re.match(r"^\s*(?:layout\s*\([^)]*\)\s*)?(?:flat\s+|smooth\s+|noperspective\s+)?(in|out)\s+\w+\s+(\w+)",
                         line)
        if match and match.group(1) == direction:
            found.append(match.group(2))
    return found


def _active_text(text: str) -> str:
    """``text`` with its ``#ifdef`` / ``#ifndef`` blocks resolved by its own ``#define`` lines (``#else`` and nesting
    kept; any other ``#if`` counts both branches as live). For reading which varyings a stage declares, never baked."""
    defined = set(re.findall(r"^\s*#\s*define\s+(\w+)", text, re.M))
    stack: list[tuple[bool, bool | None]] = []     # (the enclosing block live, this block's condition; None unknown)
    live, kept = True, []
    for line in text.splitlines():
        directive = re.match(r"^\s*#\s*(ifdef|ifndef|if|else|elif|endif)\b\s*(\w*)", line)
        if directive is None:
            if live:
                kept.append(line)
            continue
        word, name = directive.groups()
        if word in ("ifdef", "ifndef", "if"):
            condition = None if word == "if" else ((name in defined) == (word == "ifdef"))
            stack.append((live, condition))
            live = live and condition is not False
        elif word in ("else", "elif"):
            enclosing, condition = stack[-1]
            live = enclosing and (condition is None or word == "elif" or not condition)
        else:
            live = stack.pop()[0]
    return "\n".join(kept)


def _unread_removed(vertex: str, fragment: str) -> str:
    """The vertex stage without the outputs its fragment stage never reads.

    A vertex text shared by several programs writes what the most demanding fragment reads: the bubble vertex the near
    layer's lens circle (``vLensCircle``, read under ``NEAR_LAYER`` only), the fullscreen vertex ``vNdc`` (the blur reads
    its pixel instead). Written for a fragment that does not read it, each was an output nobody consumes (Vulkan
    validation's ``Shader-OutputNotConsumed``, found by N3.9's proof). An output used beyond its declaration and plain
    writes is refused rather than cut."""
    declared = re.compile(r"^[ \t]*(?:layout\s*\([^)]*\)\s*)?(?:flat\s+|smooth\s+|noperspective\s+)?(in|out)\s+\w+\s+"
                          r"(\w+)\s*(?:\[\s*\d+\s*\])?\s*;", re.M)
    reads = {name for kind, name in declared.findall(_active_text(fragment)) if kind == "in"}
    for name in [name for kind, name in declared.findall(vertex) if kind == "out"]:
        if name in reads:
            continue
        stripped = re.sub(rf"^[ \t]*(?:layout\s*\([^)]*\)\s*)?(?:flat\s+|smooth\s+|noperspective\s+)?out\s+\w+\s+{name}"
                          r"\s*;[^\n]*\n", "", vertex, count=1, flags=re.M)
        stripped = re.sub(rf"^[ \t]*{name}\s*=\s*[^;\n]*;[^\n]*\n", "", stripped, flags=re.M)
        if re.search(rf"\b{name}\b", stripped):
            raise ValueError(f"the vertex stage uses {name!r} beyond its declaration and plain writes")
        vertex = stripped
    return vertex


def _located(vertex: str, fragment: str) -> tuple[str, str]:
    """Both stages with every varying located: a vertex output keeps its location or takes the next free one, and
    the fragment input of that name takes the same; a fragment output without one is location 0 (each program here
    writes one such output)."""
    taken: dict[str, int] = {}
    for match in re.finditer(r"layout\s*\(\s*location\s*=\s*(\d+)\s*\)\s*(?:flat\s+|smooth\s+|noperspective\s+)?out"
                             r"\s+\w+\s+(\w+)", vertex):
        taken[match.group(2)] = int(match.group(1))
    following = max(taken.values(), default=-1) + 1

    def locate_out(match: re.Match) -> str:
        nonlocal following
        name = re.search(r"(\w+)\s*(?:\[\s*\d+\s*\])?\s*;", match.group(3)).group(1)
        if name not in taken:
            taken[name] = following
            following += 1 + (int(re.search(r"\[\s*(\d+)\s*\]", match.group(3)).group(1)) - 1
                              if "[" in match.group(3) else 0)
        return f"layout(location={taken[name]}) {match.group(1)}out{match.group(3)}"

    def located_vertex() -> str:
        return _IN_OUT.sub(lambda m: locate_out(m) if m.group(2) == "out" else m.group(0), vertex)

    vertex = located_vertex()

    def locate_in(match: re.Match) -> str:
        if match.group(2) == "out":
            return f"layout(location=0) {match.group(1)}out{match.group(3)}"
        name = re.search(r"(\w+)\s*(?:\[\s*\d+\s*\])?\s*;", match.group(3)).group(1)
        if name not in taken:
            raise ValueError(f"the fragment reads {name!r}, which its vertex stage does not write")
        return f"layout(location={taken[name]}) {match.group(1)}in{match.group(3)}"

    return vertex, _IN_OUT.sub(locate_in, fragment)


def _renamed(text: str, program: str) -> str:
    """The text with its program's member names: the version line, a ``#define`` per renamed member, the rest."""
    if not text.startswith(_VERSION):
        raise ValueError("an Extruded Bubble program's text starts with its version line")
    lines = [f"// Extruded Bubble (rendering/native/extruded_bubble_shaders.py): the {program} program, its block's "
             "members named for it (the arithmetic the Python text's)"]
    lines += [f"#define {member} {member_name(program, member)}" for member in block_members(program)
              if member_name(program, member) != member]
    return _VERSION + "\n".join(lines) + "\n" + text[len(_VERSION):]


#: An anonymous uniform or storage block (its declaration up to the members; the members; the closing brace).
_ANONYMOUS_BLOCK = re.compile(r"(layout\s*\([^)]*\)\s*(?:(?:readonly|writeonly|coherent|restrict)\s+)*"
                              r"(?:uniform|buffer)\s+(\w+)\s*\{)([^{}]*)\}\s*;")
_BLOCK_MEMBER = re.compile(r"(\w+)\s*(?:\[[^\]]*\])?\s*;")


def instance_name(block: str) -> str:
    """The instance name every native text gives ``block`` (the same in every stage)."""
    return f"blk_{block}"


def _instanced(text: str, program: str) -> str:
    """Every anonymous block of a native text given an instance name (``instance_name``), each member read through it.

    Qt's OpenGL translation flattens a uniform block to one uniform of the block's struct type and names an anonymous
    block's uniform by its SPIR-V id (``_449``). OpenGL links uniforms by name across the stages, so a vertex block and
    a fragment block of different types that happen to share an id fail to link: the trails program's pipeline could
    not be created (its vertex ``EbTrails`` and its fragment's ``SrpssConventions`` were both ``_449``, 28 Nov). A
    named instance is translated under its own name, the same in both stages. The core reads blocks by their block and
    member names, never the instance's (``mode_content.cpp``), and SPIR-V's arithmetic is unchanged.

    Each member is defined to its instance's member after the declaration (``#define trails_u_time
    blk_EbTrails.trails_u_time``): the declaration itself keeps the plain name, and ``_renamed``'s own define (``uTime``
    to ``trails_u_time``) still applies first, the preprocessor expanding the result once more."""
    own = set(block_members(program))

    def named(match: re.Match) -> str:
        head, block, body = match.group(1), match.group(2), match.group(3)
        instance = instance_name(block)
        defines = []
        for member in _BLOCK_MEMBER.findall(body):
            final = member_name(program, member) if member in own else member
            defines.append(f"#define {final} {instance}.{final}")
        return f"{head}{body}}} {instance};\n" + "\n".join(defines)

    return _ANONYMOUS_BLOCK.sub(named, text)


def sorted_text(fragment: str) -> str:
    """A transparent fragment's sorted pack text: ``SCENE_OIT_GLSL`` replaced by ``_SORTED_GLSL``, its emission moved
    to location 1 and its sphere depth (``gl_FragDepth``) left out, nothing else changed. The core's sorted pass never
    writes depth; the depth test it keeps sees the quad's own depth, its sphere's nearest (``sceneSphereQuadDepth``).
    Only the Kelp Habitat writes depth before the glass: a bubble wholly behind rock or kelp is hidden there, one partly
    behind it is drawn whole."""
    from rendering.gl_programs.scene3d import SCENE_OIT_GLSL

    emission = "layout(location=2) out vec4 Emission;"
    if fragment.count(SCENE_OIT_GLSL) != 1 or fragment.count(emission) != 1:
        raise ValueError("a transparent program's fragment holds SCENE_OIT_GLSL once and its emission at location 2")
    text = fragment.replace(SCENE_OIT_GLSL, _SORTED_GLSL).replace(emission, "layout(location=1) out vec4 Emission;")
    return _FRAG_DEPTH.sub("", text).replace(_DEPTH_DECLARED, "")


#: A sphere depth write (one statement on its own line), left out of the sorted packs.
_FRAG_DEPTH = re.compile(r"^[ \t]*gl_FragDepth = [^;\n]*;[ \t]*\n", re.M)
#: The glass's promise about the depth it writes (early depth rejection), without meaning where it writes none.
_DEPTH_DECLARED = "layout(depth_greater) out float gl_FragDepth;\n"


def unemitted_text(fragment: str) -> str:
    """A fragment drawn into one attachment: its emission output a plain variable (written, never stored)."""
    emission = "layout(location=1) out vec4 Emission;"
    if fragment.count(emission) != 1:
        raise ValueError("the fragment declares its emission at location 1 once")
    return fragment.replace(emission, "vec4 Emission;")


#: The programs drawn into the core's surface-sized scene targets (the scene, its transparency target and the near
#: layer), each its 64-pixel bucket (``mode_content.cpp`` sceneAnchor), where Python's SceneTarget draws them through a
#: viewport of the scene's own pixels (``SceneTarget.scope``). The shafts, their blur and the probe draw into exact
#: targets (the viewport is the target) and stay as they are.
PLACED = ("backdrop", "specks", "shells", "clusters", "beads", "trails", "near", "near_clusters")
#: The core's members a placed program reads (``MODE_CORE_MEMBERS``): the scene's cover in the target (its width and
#: height are the scene's pixels) and the target's pixels.
PLACEMENT_MEMBERS = ("vec4 u_scene_item;", "vec2 u_target_px;")
_OWN_BLOCK = re.compile(r"(uniform\s+Eb\w+\s*\{)([^{}]*)(\}\s*;)")
_MAIN = "void main() {"
#: The first thing a placed fragment's main does: nothing is drawn past the scene.
_ITEM_ONLY = "\n    srpssItemOnly(u_scene_item.zw, u_target_px);\n"


def _with_placement_members(text: str) -> str:
    """The text with ``PLACEMENT_MEMBERS`` (the fullscreen family's block already holds ``u_target_px``)."""
    return _with_members(text, PLACEMENT_MEMBERS)


def _with_members(text: str, members: tuple[str, ...]) -> str:
    """The text with those of ``members`` its program's own block lacks at the block's end (each stage declares it alike)."""
    if len(_OWN_BLOCK.findall(text)) != 1:
        raise ValueError("a placed program's stage declares its own Eb block once")

    def appended(m: re.Match) -> str:
        held = set(_BLOCK_MEMBER.findall(m.group(2)))
        missing = [member for member in members if _BLOCK_MEMBER.findall(member)[0] not in held]
        return m.group(1) + m.group(2).rstrip() + "\n" + "".join(f"    {member}\n" for member in missing) + m.group(3)

    return _OWN_BLOCK.sub(appended, text)


def placed_vertex(text: str) -> str:
    """A placed program's vertex stage: its own ``main`` run as written, then its clip position placed in the bucket
    (``conventions.srpssTargetClip``: the scene's pixels ``u_scene_item.zw`` at the target's first columns and its
    last memory rows, turned top row first, the core's row order since ABI 51; and the clip depth into 0 to 1 where the
    target's runs so), as Python's viewport places it, at the bucket's bottom left. Drawn over the whole bucket, every pass was the bucket's size: the scene magnified by the bucket over the
    scene's pixels about its first texel (N5.6 P, 28 Nov: 640/630 by 448/420 on a 630 x 420 card)."""
    from rendering.gl_programs.conventions import SRPSS_TARGET_CLIP_VERTEX_GLSL

    if text.count(_MAIN) != 1:
        raise ValueError("a placed vertex stage has one main")
    text = _with_placement_members(text).replace(_MAIN, SRPSS_TARGET_CLIP_VERTEX_GLSL + "void ebPlacedMain() {")
    return text + (f"{_MAIN}\n    ebPlacedMain();\n"
                   "    gl_Position = srpssTargetClip(gl_Position, u_scene_item.zw, u_target_px);\n}\n")


#: A placed program's own reads of its pixel (``fragPixel`` and ``fragUv`` of a named size; never the conventions
#: text's own ``targetSize`` and ``targetPx``) and of the background capture (the scene its earlier passes drew).
_FRAG_PIXEL = re.compile(r"\bfragPixel\((?!targetSize\)|targetPx\))(\w+)\)")
_FRAG_UV = re.compile(r"\bfragUv\((\w+)\)")
_BACKGROUND_READ = "textureLod(uBackground,"


def placed_fragment(text: str) -> str:
    """A placed program's fragment stage in the core's row order (ABI 51): the scene drawn top row first at the bucket's
    bottom left (``placed_vertex``), the Python text's OpenGL-form arithmetic kept. Its pixel is read in OpenGL's form,
    rows up from the bucket's bottom (``fragPixel``/``fragUv`` -> ``conventions.srpssGlFragPixel`` over
    ``u_target_px``: the camera's rays, the shafts' and the trails' offsets as Python's), the background capture at that
    form's uv through ``srpssSceneLod`` (turned to the capture's top-first memory), and nothing drawn in the bucket's
    slack beyond the scene's pixels (``conventions.srpssItemOnly``; Python's viewport clips there, and the bloom and the
    background capture read the slack). Each helper is declared right after the conventions include, before the
    program's own functions that call it."""
    from rendering.gl_programs.conventions import (SRPSS_CONVENTIONS_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_FRAGMENT_GLSL,
                                                   SRPSS_TARGET_CLIP_GLSL)

    if text.count(_MAIN) != 1:
        raise ValueError("a placed fragment stage has one main")
    text = _with_placement_members(text)
    text = _FRAG_PIXEL.sub("srpssGlFragPixel(u_target_px)", text)
    text = _FRAG_UV.sub(r"(srpssGlFragPixel(u_target_px) / \1)", text)
    text = text.replace(_BACKGROUND_READ, "srpssSceneLod(uBackground,")
    head = "#define SRPSS_SCENE_ITEM_ONLY\n"
    if SRPSS_CONVENTIONS_FRAGMENT_GLSL in text:
        at = text.index(SRPSS_CONVENTIONS_FRAGMENT_GLSL) + len(SRPSS_CONVENTIONS_FRAGMENT_GLSL)
        text = text[:at] + head + SRPSS_TARGET_CLIP_GLSL + text[at:]
    elif "srpssGlFragPixel" in text or "srpssSceneLod" in text or "SRPSS_CONVENTIONS_MAPPING" in text:
        raise ValueError("a placed fragment stage reading its pixel includes the fragment conventions")
    else:
        text = text.replace(_MAIN, head + SRPSS_TARGET_CLIP_FRAGMENT_GLSL + _MAIN)
    return text.replace(_MAIN, _MAIN + _ITEM_ONLY)


def shader_files() -> dict[str, str]:
    """Every native pack's source name (``eb_<program>.vert`` / ``.frag``, ``eb_<program>_sorted.frag``) and text."""
    files: dict[str, str] = {}
    texts = [(program, program, vertex, fragment) for program, (vertex, fragment, _layout) in _texts().items()]
    # The core's glass reads the frame's broad light where a bent view leaves the frame (``eb_frame_edge``).
    edged = _VERSION + "#define EB_FRAME_EDGE\n"
    texts = [(program, name, vertex, fragment.replace(_VERSION, edged, 1) if program in EDGED else fragment)
             for program, name, vertex, fragment in texts]
    defined = _VERSION + "#define EB_CLEAR_GLASS\n"
    texts += [(program, f"{program}_clear", vertex.replace(_VERSION, defined, 1), fragment.replace(_VERSION, defined, 1))
              for program, _name, vertex, fragment in texts if program in CLEAR]
    texts += [(program, f"{name}_ledge", vertex, fragment.replace(_VERSION, _VERSION + "#define EB_LEDGE\n", 1))
              for program, name, vertex, fragment in texts if program in LEDGE and name == f"{program}_clear"]
    texts += [(program, f"{name}_frost", *_frosted(vertex, fragment))
              for program, name, vertex, fragment in texts if program in FROSTED and name == f"{program}_clear"]
    texts += [(program, f"{name}_lanterns", *_lantern_lit(program, vertex, fragment))
              for program, name, vertex, fragment in texts if program in LANTERN_LIT]
    for program, name, vertex, fragment in texts:
        if program in PLACED:
            vertex, fragment = placed_vertex(vertex), placed_fragment(fragment)
        if program in CUBE and "layout(location=1) out vec4 Emission;" in fragment:
            fragment = unemitted_text(fragment)
        vertex = _unread_removed(vertex, fragment)
        vertex, located = _located(vertex, fragment)
        files[f"eb_{name}.vert"] = _instanced(_renamed(vertex, program), program)
        if program in TRANSPARENT:          # what overlaps counts by how much of it there is (``_OWN_WEIGHT``)
            located = _covering(_own_weight(located))
        files[f"eb_{name}.frag"] = _instanced(_renamed(located, program), program)
        if program == "shafts":             # the same rays, stopped by what stands in the Kelp Habitat's light grid
            files["eb_shafts_kelp.frag"] = files["eb_shafts.frag"].replace(_VERSION, _VERSION + "#define KELP_LIGHT_GRID\n", 1)
        if program in TRANSPARENT:
            files[f"eb_{name}_sorted.frag"] = _instanced(
                _renamed(_covering(_located(vertex, sorted_text(fragment))[1]), program), program)
    del files["eb_specks_lanterns.frag"]    # the specks take the light in their vertex stage: the same fragment
    for name in [name for name in files if "_ledge" in name and name.endswith(".vert")]:
        del files[name]                     # the clear glass's own, to the byte
    from rendering.native.extruded_bubble_drift import compute_texts

    files.update(compute_texts())       # the drift entries (eb_drift_*.comp)
    files.update(_habitat_files())
    files.update(_frame_edge_files())
    files.update(_glow_files())
    files.update(_shelf_files())
    files.update(_motion_files())
    files.update(_lantern_files())
    files.update(_ice_files())
    from rendering.native.extruded_bubble_upscale import shader_files as upscale_files

    files.update(upscale_files())       # the whole-scene upscale's lift (native only)
    return files


def _lantern_lit(program: str, vertex: str, fragment: str) -> tuple[str, str]:
    from rendering.gl_programs import extruded_bubble_lanterns as lanterns

    if program == "specks":
        return lanterns.lit_specks_vertex(vertex), fragment
    cluster = "clusters" in program
    return lanterns.lit_glass_vertex(vertex, cluster), lanterns.lit_glass_fragment(fragment, cluster)


def _frosted(vertex: str, fragment: str) -> tuple[str, str]:
    from rendering.gl_programs.extruded_bubble_frost import FROST_MEMBERS, frosted_glass, frosted_vertex

    fragment = frosted_glass(_with_members(fragment, FROST_MEMBERS))
    return frosted_vertex(_with_members(vertex, FROST_MEMBERS)), fragment.replace(_VERSION, _VERSION + "#define EB_LEDGE\n", 1)


def _ice_files() -> dict[str, str]:
    """The ice's own packs (N6.8): the frost's growth, its maps and their smaller copies, the light the ice throws, the sheet on
    the water, the lumps that drift in it, the water they move and the dust they and the bubbles leave behind."""
    from rendering.gl_programs import extruded_bubble_frost as frost
    from rendering.gl_programs.extruded_bubble_ice_lumps import DUST_FRAGMENT, DUST_VERTEX, LUMP_FRAGMENT, LUMP_VERTEX, TROUGH_FRAGMENT, TROUGH_VERTEX, WAKE_VERTEX

    return {**{f"eb_frost_grow_{level}.comp": text for level, text in enumerate(frost.FROST_GROW)}, "eb_frost_map.comp": frost.FROST_COMPUTE,
            "eb_frost_copies.comp": frost.FROST_COPY_COMPUTE, "eb_frost_plates.comp": frost.FROST_PLATES_COMPUTE, "eb_frost_photons.comp": frost.FROST_PHOTONS,
            "eb_frost_light.comp": frost.FROST_LIGHT_COMPUTE, "eb_frost_light_copy.comp": frost.FROST_LIGHT_COPY_COMPUTE, **_sheet_files(),
            "eb_lumps.vert": _instanced(placed_vertex(LUMP_VERTEX), HABITAT), "eb_lumps.frag": _instanced(placed_fragment(LUMP_FRAGMENT), HABITAT),
            "eb_lump_trough.vert": _instanced(placed_vertex(TROUGH_VERTEX), HABITAT), "eb_lump_trough.frag": _instanced(placed_fragment(TROUGH_FRAGMENT), HABITAT),
            "eb_lump_dust.vert": _instanced(placed_vertex(DUST_VERTEX), HABITAT), "eb_ice_wakes.vert": _instanced(placed_vertex(WAKE_VERTEX), HABITAT),
            "eb_ice_dust.frag": _instanced(placed_fragment(DUST_FRAGMENT), HABITAT)}


def _sheet_files() -> dict[str, str]:
    """The ice sheet's packs: its map and the light under it, and the water in the picture, in the bubbles' cube and in the light shafts with the
    sheet over it, over open water and over the kelp's. Their blocks have more members, so their vertex stages are their own."""
    from rendering.gl_programs import extruded_bubble_ice_sheet as sheet
    from rendering.gl_programs.extruded_bubble_water_glsl import current_surface

    files = {"eb_sheet_map.comp": sheet.SHEET_COMPUTE, "eb_sheet_light.comp": sheet.SHEET_LIGHT_COMPUTE, "eb_sheet_skin.comp": sheet.SKIN_COMPUTE}
    files.update(_plate_files(files))
    for program, iced in (("backdrop", sheet.iced_water), ("probe_backdrop", sheet.iced_water), ("shafts", sheet.iced_shafts)):
        vertex, water, _layout = _texts()[program]
        vertex = _with_members(vertex, sheet.SHEET_MEMBERS)
        for ground in ("", "kelp_"):
            fragment = water
            if ground:
                fragment = _VERSION + "#define KELP_LIGHT_GRID\n" + water[len(_VERSION):] if program == "shafts" else current_surface(water)
            fragment, stage = iced(_with_members(fragment, sheet.SHEET_MEMBERS)), vertex
            if program in PLACED:
                stage, fragment = placed_vertex(vertex), placed_fragment(fragment)
            stage, fragment = _located(_unread_removed(stage, fragment), fragment)
            files[f"eb_sheet_{program}.vert"] = _instanced(_renamed(stage, program), program)
            files[f"eb_sheet_{ground}{program}.frag"] = _instanced(_renamed(fragment, program), program)
    return files


def _plate_files(files: dict[str, str]) -> dict[str, str]:
    """The bodies of the ice ceiling, drawn with mesh shaders, and the sheet's map that lies behind them."""
    from rendering.gl_programs import extruded_bubble_ice_masses as masses, extruded_bubble_ice_plates as plates

    text = files["eb_sheet_map.comp"]
    for old, new in (("// All of it goes round with the square", masses.MASS_GLSL + "// All of it goes round with the square"),
                     ("    float clouds = 0.55 * sway", "    lead = 6.9; thick = max(massesHang(at), 0.06);\n    float clouds = 0.55 * sway")):
        if text.count(old) != 1:
            raise ValueError(old)
        text = text.replace(old, new)
    return {"eb_ice_masses.vert": _instanced(placed_vertex(masses.MASSES_VERTEX), HABITAT), "eb_ice_masses.frag": _instanced(placed_fragment(masses.MASSES_FRAGMENT), HABITAT),
            "eb_ice_masses.task": _instanced(masses.MASSES_TASK, HABITAT), "eb_ice_masses.mesh": _instanced(masses.MASSES_MESH, HABITAT),
            "eb_ice_bodies.comp": plates.BODIES_COMPUTE.replace("const float CELL =", masses.MASS_GLSL + "const float CELL =", 1), "eb_sheet_map.comp": text,
            "eb_ice_plates.vert": _instanced(placed_vertex(plates.PLATES_VERTEX), HABITAT), "eb_ice_plates.frag": _instanced(placed_fragment(plates.PLATES_FRAGMENT), HABITAT),
            "eb_ice_plates.task": _instanced(plates.PLATES_TASK, HABITAT), "eb_ice_plates.mesh": _instanced(plates.PLATES_MESH, HABITAT)}


def _lantern_files() -> dict[str, str]:
    """Abyssal Lanterns' own packs: the entry that places them, their draw, and the habitat's solid draws lit by them."""
    from rendering.gl_programs import extruded_bubble_habitat as kelp, extruded_bubble_shelf as shelf
    from rendering.gl_programs.extruded_bubble_lanterns import DRAW_FRAGMENT, DRAW_VERTEX, compute_texts, lit_solid

    files = {**compute_texts(),
             "eb_lanterns.vert": _instanced(placed_vertex(DRAW_VERTEX), HABITAT),
             "eb_lanterns.frag": _instanced(placed_fragment(DRAW_FRAGMENT), HABITAT)}

    def solid(ground: str, name: str, kind: str, vertex: str, fragment: str, suffix: str = "") -> None:
        vertex, fragment = lit_solid(vertex, fragment, kind)
        vertex, fragment = placed_vertex(vertex), placed_fragment(fragment)
        vertex, fragment = _located(_unread_removed(vertex, fragment), fragment)
        files[f"eb_{ground}_{name}_lanterns.vert"] = _instanced(_renamed(vertex, HABITAT), HABITAT)
        files[f"eb_{ground}_{kind}{suffix}_lanterns.frag"] = _instanced(_renamed(fragment, HABITAT), HABITAT)

    drawn, _layout = shelf.draw_family()
    for name in ("rock", "stem", "leaf"):
        solid("kelp", name, name, *kelp.HABITAT_DRAWS[name])
        for shadow in shelf.SHADOWS:
            solid("shelf", name, name, drawn[f"{name}_vertex"], drawn[f"{name}_{shadow}"], f"_{shadow}")
    solid("shelf", "slab", "rock", drawn["slab_vertex"], drawn["rock_map"], "_map")
    return files


def _frame_edge_files() -> dict[str, str]:
    """The frame's broad light at each point of a lattice over it (``EB_FRAME_EDGE_SIZE``), from the scene captured before
    the glass: what a bubble's bent view sees where it leaves the frame. Drawn once a frame, where each such pixel read
    its 45 points itself. The lattice stands in the glass's pixels, rows up; its image is read by index alone, so its own
    rows need no turn. The frame's size and the capture's are the glass's own members."""
    from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_GLSL
    from rendering.gl_programs.extruded_bubble_program import EB_SAMPLERS
    from rendering.gl_programs.extruded_bubble_shade_glsl import EB_FRAME_EDGE_STEP_GLSL

    vertex = _VERSION + """
void main() { gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0); }
"""
    fragment = _VERSION + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SRPSS_TARGET_CLIP_GLSL + EB_FRAME_EDGE_STEP_GLSL + f"""
layout(std140, binding = 18) uniform EbFrameEdge {{
    vec2 {member_name("shells", "uFrameSize")};
    vec2 {member_name("shells", "uTargetSize")};
}} blk_EbFrameEdge;
layout(binding = {EB_SAMPLERS["uBackground"]}) uniform sampler2D uBackground;
layout(location = 0) out vec4 FragColor;
void main() {{
    vec2 frame = blk_EbFrameEdge.{member_name("shells", "uFrameSize")}, held = blk_EbFrameEdge.{member_name("shells", "uTargetSize")};
    float stepPx = frameEdgeStep(frame);
    vec2 cell = floor(gl_FragCoord.xy);
    vec4 sum = vec4(0.0);
    for (int i = 0; i < 5; i++) {{
        float a = float(i) * 2.39996323;
        vec2 at = (cell + vec2(cos(a), sin(a)) * sqrt((float(i) + 0.5) * 0.12)) * stepPx;
        vec3 c = srpssSceneLod(uBackground, clamp(at, vec2(0.5), frame - 0.5) / held, 0.0).rgb;
        sum += vec4(c, 1.0) / (1.0 + 2.0 * dot(c, vec3(0.3333)));          // the bright ones held back, as the glass's looks
    }}
    FragColor = vec4(sum.rgb / sum.w, 1.0);
}}
"""
    return {"eb_frame_edge.vert": vertex, "eb_frame_edge.frag": fragment}


def _glow_files() -> dict[str, str]:
    """The glow the bloom spreads, seen through the glass as the scene is. A bubble shows what stands behind it bent, in
    its own light; the glow of the same glint, straight behind and added over the glass, showed it a second time as a
    soft patch where the glass shows something else (Night Water's top bubble, 22 Dec).

    The glass's passes come in no order, so none may dim the glow itself: a farther bubble drawn after a nearer one
    would take the nearer one's highlights. They add their own glow to its light and multiply its alpha, 1 until then, by
    what they let through. ``eb_glow_behind`` copies the glow from before them; onto that copy ``eb_glow_shown`` draws
    all of it less the copy by the share covered, which leaves what stood behind by the share let through and the glass's
    own whole. The near layer's bubbles, in front of them all, then dim it by their own cover (``eb_glow_near``). The
    bloom holds a glow back to its alpha's brightness, so the copy's is one nothing reaches; what it holds back of a glow
    too faint to see (its ``1e-3``) is held back here. Texel for texel: every image is the size of the card's own."""
    head = _VERSION + "layout(location = 0) out vec4 FragColor;\nlayout(binding = 1) uniform sampler2D "
    glow = head + """uGlow;
void main() {
    vec4 glow = texelFetch(uGlow, ivec2(gl_FragCoord.xy), 0);
    glow.rgb *= clamp(dot(glow.rgb, vec3(0.2126, 0.7152, 0.0722)) / 1e-3, 0.0, 1.0);
    FragColor = """
    return {"eb_glow_behind.frag": glow + "vec4(glow.rgb, 60000.0);\n}\n", "eb_glow_shown.frag": glow + "glow;\n}\n",
            "eb_glow_near.frag": head + "uNear;\nvoid main() { FragColor = vec4(0.0, 0.0, 0.0, clamp("
                                 "texelFetch(uNear, ivec2(gl_FragCoord.xy), 0).a, 0.0, 1.0)); }\n"}


def _habitat_files() -> dict[str, str]:
    """The Kelp Habitat's packs: its two compute entries (``eb_kelp_<entry>.comp``, their texts whole) and its draws
    (``eb_kelp_<draw>.vert`` / ``.frag``), placed in the scene's bucket as every scene program is."""
    from rendering.gl_programs import extruded_bubble_habitat as kelp

    files = {f"eb_kelp_{entry}.comp": text for entry, text in kelp.HABITAT_COMPUTE.items()}
    # Drawn over the whole target from its own copy; it keeps itself inside the scene (``u_scene_item``).
    files |= {"eb_kelp_edges.vert": kelp.EDGES_VERTEX, "eb_kelp_edges.frag": kelp.EDGES_FRAGMENT}
    for draw in HABITAT_DRAWS:
        vertex, fragment = kelp.HABITAT_DRAWS[draw]
        vertex, fragment = placed_vertex(vertex), placed_fragment(fragment)
        vertex, located = _located(_unread_removed(vertex, fragment), fragment)
        files[f"eb_kelp_{draw}.vert"] = _instanced(_renamed(vertex, HABITAT), HABITAT)
        if draw == HABITAT_TRANSPARENT:
            files[f"eb_kelp_{draw}_sorted.frag"] = _instanced(
                _renamed(_covering(_located(vertex, sorted_text(fragment))[1]), HABITAT), HABITAT)
            located = _covering(_own_weight(located))
        files[f"eb_kelp_{draw}.frag"] = _instanced(_renamed(located, HABITAT), HABITAT)
    from rendering.gl_programs.extruded_bubble_water_glsl import current_surface

    return files | _current_water("kelp", current_surface)


def _shelf_files() -> dict[str, str]:
    """The sunlit shelf's packs (``extruded_bubble_shelf``, N4.h): its ground and stand entries, its draws, each built
    with and without the fronds' shadow, the two draws that cast it into the depth map (an exact target: not placed),
    the water behind it and that water in the bubbles' cube. Its members carry the habitat's and the backdrop's names, so the record's and the settings'
    values serve both."""
    from rendering.gl_programs import extruded_bubble_shelf as shelf
    from rendering.gl_programs.extruded_bubble_shelf_net import net_family

    files = {f"eb_shelf_{entry}.comp": text for entry, text in shelf.SHELF_COMPUTE.items()}
    drawn, _layout = shelf.draw_family()
    for name in ("rock", "stem", "leaf"):
        for shadow in shelf.SHADOWS:
            own = placed_fragment(drawn[f"{name}_{shadow}"])
            placed, own = _located(_unread_removed(placed_vertex(drawn[f"{name}_vertex"]), own), own)
            files[f"eb_shelf_{name}.vert"] = _instanced(_renamed(placed, HABITAT), HABITAT)      # one for both
            files[f"eb_shelf_{name}_{shadow}.frag"] = _instanced(_renamed(own, HABITAT), HABITAT)
    slab, _own = _located(_unread_removed(placed_vertex(drawn["slab_vertex"]), drawn["rock_map"]), placed_fragment(drawn["rock_map"]))
    files["eb_shelf_slab.vert"] = _instanced(_renamed(slab, HABITAT), HABITAT)
    net, _layout = net_family()
    files["eb_shelf_net.vert"], files["eb_shelf_net.frag"] = (_instanced(_renamed(net[key], HABITAT), HABITAT) for key in ("net_vertex", "net"))
    cast, _layout = shelf.cast_family()
    for name in ("stem", "leaf", "slab"):
        files[f"eb_shelf_cast_{name}.vert"] = _instanced(_renamed(cast[f"{name}_vertex"], HABITAT), HABITAT)
    files["eb_shelf_cast.frag"] = shelf.CAST_FRAGMENT
    # The surface's own numbers are one member more, so this water has a vertex stage with the same block.
    vertex, picture = (_texts()["backdrop"][0], shelf.shelf_backdrop(_texts()["backdrop"][1]))
    vertex, _own = _located(_unread_removed(placed_vertex(shelf.with_surface(vertex)), placed_fragment(picture)), placed_fragment(picture))
    files["eb_shelf_backdrop.vert"] = _instanced(_renamed(vertex, "backdrop"), "backdrop")
    return files | _current_water("shelf", shelf.shelf_backdrop)


def _current_water(ground: str, backdrop) -> dict[str, str]:
    """The water over a ground where kelp stands, in the picture (``backdrop``: its text's own) and as the bubbles' cube
    mirrors it: its surface goes down the current the kelp leans with."""
    from rendering.gl_programs.extruded_bubble_water_glsl import current_surface

    vertex, picture, _layout = _texts()["backdrop"]
    picture = placed_fragment(backdrop(picture))
    _vertex, picture = _located(_unread_removed(placed_vertex(vertex), picture), picture)
    vertex, cube, _layout = _texts()["probe_backdrop"]
    cube = current_surface(cube)
    _vertex, cube = _located(_unread_removed(vertex, cube), cube)
    return {f"eb_{ground}_backdrop.frag": _instanced(_renamed(picture, "backdrop"), "backdrop"),
            f"eb_{ground}_probe_backdrop.frag": _instanced(_renamed(cube, "probe_backdrop"), "probe_backdrop")}


def _motion_files() -> dict[str, str]:
    """What an upscaler is told of the kelp's own motion (``extruded_bubble_motion``), over the camera's."""
    from rendering.gl_programs import extruded_bubble_motion as motion

    files: dict[str, str] = {}
    for ground in motion.GROUNDS:
        texts, _layout = motion.move_family(ground)
        moved = placed_fragment(texts["move"])
        for name in ("stem", "leaf"):
            vertex, located = _located(placed_vertex(texts[f"{name}_vertex"]), moved)
            files[f"eb_{ground}_move_{name}.vert"] = _instanced(_renamed(vertex, HABITAT), HABITAT)
        files[f"eb_{ground}_move.frag"] = _instanced(_renamed(located, HABITAT), HABITAT)
    return files


#: Where the packs are committed (beside nothing: baked from ``shader_files``' texts).
PACK_FOLDER = ("widgets", "spotify_visualizer", "shaders", "extruded_bubble")


def pack(name: str) -> bytes:
    """A baked pack (``<source name>.qsb``) of ``PACK_FOLDER``; ``tools/eb_native_shaders.py --write`` bakes them."""
    from rendering.native.shader_packs import folder_pack

    return folder_pack(PACK_FOLDER, name, "run tools/eb_native_shaders.py --write")


def stage(name: str) -> bytes:
    """A mesh or task stage's SPIR-V beside the packs."""
    from rendering.native.shader_packs import ROOT, read_pack

    return read_pack(ROOT.joinpath(*PACK_FOLDER, f"{name}.spv"), "run tools/eb_native_shaders.py --write")


__all__ = ["CUBE", "HABITAT", "HABITAT_DRAWS", "LANTERN_LIT", "PACK_FOLDER", "PLACED", "PLACEMENT_MEMBERS", "PROBE_DEEPEST",
           "PROGRAMS", "TRANSPARENT", "block_layout", "block_members", "instance_name", "member_name", "pack", "placed_fragment", "placed_vertex", "shader_files",
           "sorted_text", "unemitted_text"]
