"""N5.6: Extruded Bubble's native packs are the Python renderer's texts, each program's members named for it
(``rendering/native/extruded_bubble_shaders.py``, ``tools/eb_native_shaders.py``).

Each check has its control: the Python text as it is (shared member names, unlocated varyings) fails it.
"""
from __future__ import annotations

import re

import pytest


def _defines(text: str) -> dict[str, str]:
    return dict(re.findall(r"^#define (\w+) (\w+)$", text, re.M))


def test_every_program_names_each_block_member_for_itself_and_keeps_the_core_members():
    from rendering.native.extruded_bubble_shaders import PROGRAMS, SAME_STATE, block_members, member_name, shader_files
    from rendering.native.extruded_bubble_values import STATE_MEMBERS
    from rendering.native.mode import MODE_CORE_MEMBERS

    files = shader_files()
    owners: dict[str, str] = {}
    for program in PROGRAMS:
        for stage in ("vert", "frag"):
            renamed = {k: v for k, v in _defines(files[f"eb_{program}.{stage}"]).items() if k in block_members(program)}
            expected = {m: member_name(program, m) for m in block_members(program) if m not in MODE_CORE_MEMBERS}
            assert renamed == expected
        for member in block_members(program):
            name = member_name(program, member)
            if member in MODE_CORE_MEMBERS:
                assert name == member
            else:                                       # no other program fills this name; the near layer's frame state
                owner = SAME_STATE.get(program, program) if member in STATE_MEMBERS[program] else program      # is the glass's
                assert owners.setdefault(name, owner) == owner
    # Control: without the prefixes two programs would share a name the core fills from one source.
    assert member_name("shells", "uTime") != member_name("beads", "uTime")
    assert member_name("shells", "uTime") == member_name("near", "uTime")
    assert member_name("shells", "uNearLayer") != member_name("near", "uNearLayer")
    from rendering.gl_programs.extruded_bubble_program import BUBBLE_FRAGMENT
    assert not set(_defines(BUBBLE_FRAGMENT)) & set(block_members("shells"))


def test_the_texts_are_the_python_texts_apart_from_the_names_and_the_core_variants():
    from rendering.gl_programs import extruded_bubble_program as p
    from rendering.native.extruded_bubble_shaders import placed_fragment, shader_files, sorted_text

    files = shader_files()
    body = files["eb_backdrop.frag"].split("\n", 1)[1]
    body = re.sub(r"\} blk_\w+;", "};", body)
    body = "\n".join(line for line in body.splitlines()
                     if not line.startswith(("#define u", "// Extruded Bubble")) and " blk_" not in line)
    # The backdrop draws into the bucketed scene: its placement variant (``placed_fragment``) is the core's.
    assert body.strip() == placed_fragment(p.BACKDROP_FRAGMENT).split("\n", 1)[1].strip()
    assert "SceneColour" in files["eb_shells_sorted.frag"] and "SceneAccum" not in files["eb_shells_sorted.frag"]
    assert "layout(location=1) out vec4 Emission;" in files["eb_shells_sorted.frag"]
    # The probe's proxies keep their emission as a plain variable (one cube attachment).
    assert "out vec4 Emission" not in files["eb_proxies.frag"] and "out vec4 Emission" in files["eb_specks.frag"]
    with pytest.raises(ValueError):
        sorted_text(p.PARTICLE_FRAGMENT)      # control: an opaque fragment has no order-independent outputs


def test_every_varying_is_located_and_paired_by_name():
    from rendering.gl_programs import extruded_bubble_program as p
    from rendering.native.extruded_bubble_shaders import PROGRAMS, shader_files

    unlocated = re.compile(r"^(?:flat\s+)?(?:in|out)\s+\w+\s+\w+", re.M)
    files = shader_files()
    for program in PROGRAMS:
        vertex, fragment = files[f"eb_{program}.vert"], files[f"eb_{program}.frag"]
        assert not unlocated.search(vertex) and not unlocated.search(fragment), program
        outs = dict((n, l) for l, n in re.findall(r"location=(\d+)\)\s*(?:flat\s+)?out\s+\w+\s+(\w+)", vertex))
        ins = dict((n, l) for l, n in re.findall(r"location=(\d+)\)\s*(?:flat\s+)?in\s+\w+\s+(\w+)", fragment))
        assert all(outs[name] == location for name, location in ins.items()), program
    # Controls: an unlocated declaration is found, and a fragment input its vertex stage never writes is refused.
    from rendering.native.extruded_bubble_shaders import _located

    assert unlocated.search("#version 460 core\nin vec2 vNdc;\n")
    with pytest.raises(ValueError):
        _located(p.FULL_VERTEX, "#version 460 core\nin vec2 vMissing;\n")


def _interface_locations(pack: bytes) -> tuple[set[int], set[int]]:
    """A pack's SPIR-V entry interface: the locations of its inputs and of its outputs (what the driver links)."""
    import struct

    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QShader

    shader = QShader.fromSerialized(QByteArray(pack))
    key = next(k for k in shader.availableShaders() if k.source() == QShader.Source.SpirvShader)
    code = bytes(shader.shader(key).shader())
    words = struct.unpack(f"<{len(code) // 4}I", code)
    locations: dict[int, int] = {}
    classes: dict[int, int] = {}
    at = 5
    while at < len(words):
        count, op = words[at] >> 16, words[at] & 0xFFFF
        args = words[at + 1:at + count]
        if op == 71 and len(args) >= 3 and args[1] == 30:     # OpDecorate <id> Location <n>
            locations[args[0]] = args[2]
        elif op == 59:                                          # OpVariable <type> <id> <storage class>
            classes[args[1]] = args[2]
        at += count
    inputs = {locations[v] for v, c in classes.items() if c == 1 and v in locations}
    outputs = {locations[v] for v, c in classes.items() if c == 3 and v in locations}
    return inputs, outputs


def test_every_vertex_output_is_read_by_each_fragment_it_feeds():
    # N3.9's proof under Vulkan validation found Shader-OutputNotConsumed: the bubble vertex text shared by the glass
    # layer and the near layer wrote the near layer's lens circle for shells and beads too, whose fragments never read
    # it (``_unlensed``). Judged on the committed packs' SPIR-V, the interface the driver links.
    pytest.importorskip("PySide6")
    from rendering.native.extruded_bubble_shaders import PROGRAMS, TRANSPARENT, pack

    unread = {}
    for program in PROGRAMS:
        _ins, outs = _interface_locations(pack(f"eb_{program}.vert"))
        fragments = [f"eb_{program}.frag"] + ([f"eb_{program}_sorted.frag"] if program in TRANSPARENT else [])
        for fragment in fragments:
            ins, _outs = _interface_locations(pack(fragment))
            if outs - ins:
                unread[f"eb_{program}.vert -> {fragment}"] = sorted(outs - ins)
    assert unread == {}
    # Control: the near layer's vertex stage (the shared text with its lens circle) feeding a glass fragment is the
    # defect, found at location 5; the near fragment reads it.
    near_ins, _ = _interface_locations(pack("eb_near.frag"))
    _, near_outs = _interface_locations(pack("eb_near.vert"))
    shells_ins, _ = _interface_locations(pack("eb_shells.frag"))
    assert near_outs - shells_ins == {5} and 5 in near_ins


_GL_UNIFORM = re.compile(r"^uniform\s+(\w+)\s+(\w+)\s*;", re.M)
_GL_BUFFER = re.compile(r"\bbuffer\s+(\w+)\s*\{[^{}]*\}\s*(\w+)\s*;")


def _gl_globals(pack: bytes) -> dict[str, str]:
    """Each OpenGL translation's global uniform and storage instance names and their types (every GLSL version)."""
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QShader

    shader = QShader.fromSerialized(QByteArray(pack))
    names: dict[str, str] = {}
    for key in shader.availableShaders():
        if key.source() == QShader.Source.GlslShader:
            text = bytes(shader.shader(key).shader()).decode()
            for kind, name in (*_GL_UNIFORM.findall(text), *_GL_BUFFER.findall(text)):
                names[f"{key.sourceVersion().version()}:{name}"] = kind
    return names


def _clashes(vertex: bytes, fragment: bytes) -> list[str]:
    """The names both stages' OpenGL texts declare with different types (OpenGL refuses to link them)."""
    a, b = _gl_globals(vertex), _gl_globals(fragment)
    return sorted(f"{name}: {a[name]} / {b[name]}" for name in set(a) & set(b) if a[name] != b[name])


def test_no_program_declares_one_opengl_uniform_name_with_two_types():
    # OpenGL links the stages' uniforms by name: the trails program's vertex EbTrails and its fragment's
    # SrpssConventions were both ``_449`` (28 Nov), so its pipeline could not be created.
    pytest.importorskip("PySide6")
    from rendering.native.extruded_bubble_shaders import PROGRAMS, TRANSPARENT, pack

    found = {}
    for program in PROGRAMS:
        fragments = [f"eb_{program}.frag"] + ([f"eb_{program}_sorted.frag"] if program in TRANSPARENT else [])
        for fragment in fragments:
            clashes = _clashes(pack(f"eb_{program}.vert"), pack(fragment))
            if clashes:
                found[fragment] = clashes
    assert not found
    # Control: a vertex block and a fragment block of different types under one name is a clash.
    assert _GL_UNIFORM.findall("uniform EbTrails _449;\n") == [("EbTrails", "_449")]


def test_every_anonymous_block_is_named_alike_in_every_stage():
    from rendering.native.extruded_bubble_shaders import PROGRAMS, _instanced, instance_name, shader_files

    anonymous = re.compile(r"(?:uniform|buffer)\s+\w+\s*\{[^{}]*\}\s*;")
    files = shader_files()
    for program in PROGRAMS:
        for name in (f"eb_{program}.vert", f"eb_{program}.frag"):
            assert not anonymous.search(files[name]), name
        block = f"uniform {'EbTrails'} {{"
        if program == "trails":
            for name in ("eb_trails.vert", "eb_trails.frag"):
                assert f"}} {instance_name('EbTrails')};" in files[name] and block in files[name]
    # Control: the composer's step is what names them (a block left as written stays anonymous).
    text = "layout(std140, binding = 1) uniform EbTrails {\n    float uTime;\n};\nvoid main() { uTime; }\n"
    assert anonymous.search(text) and not anonymous.search(_instanced(text, "trails"))
    assert "#define trails_u_time blk_EbTrails.trails_u_time" in _instanced(text, "trails")


def _main_body(text: str) -> str:
    """``main``'s body, preprocessed for the conditionals inside it (``#ifdef``/``#ifndef``/``#else``/``#endif``
    against the names the text defines before it), its comments dropped. A glass text's own main is the one its last
    line's wrapper calls (``_covering``)."""
    head, rest = text.split("void ebTransparentMain() {" if "void ebTransparentMain() {" in text else "void main() {", 1)
    defined = set(re.findall(r"^\s*#define (\w+)", head, re.M))
    depth, end = 1, 0
    for end, char in enumerate(rest):
        depth += {"{": 1, "}": -1}.get(char, 0)
        if depth == 0:
            break
    kept, live = [], [True]
    for line in rest[:end].splitlines():
        directive = line.strip()
        if directive.startswith(("#ifdef ", "#ifndef ")):
            name = directive.split()[1]
            live.append(live[-1] and ((name in defined) == directive.startswith("#ifdef ")))
        elif directive == "#else":
            live[-1] = not live[-1] and live[-2]
        elif directive == "#endif":
            live.pop()
        elif directive.startswith("#"):
            raise ValueError(f"an unhandled directive in main: {directive}")
        elif live[-1]:
            kept.append(line.split("//", 1)[0])
    return "\n".join(kept)


def _unwritten_depth_exits(body: str) -> int:
    """How many of ``main``'s exits (each ``return;`` and its end) leave ``gl_FragDepth`` unwritten. A write counts
    for its own block and the blocks it encloses (a write inside an ``if`` does not count after it); ``discard``
    is no exit (it writes nothing)."""
    unwritten, written = 0, [False]
    for token in re.findall(r"gl_FragDepth\s*=|return\s*;|[{}]", body):
        if token == "{":
            written.append(written[-1])
        elif token == "}":
            written.pop()
        elif token.startswith("gl_FragDepth"):
            written[-1] = True
        elif not written[-1]:
            unwritten += 1
    return unwritten + (not written[-1])


def test_every_exit_of_a_depth_writing_glass_fragment_writes_its_depth():
    """GLSL: a fragment shader that writes ``gl_FragDepth`` on one path leaves the depth undefined on any path that
    does not, and the depth test reads that. The marine snow's path of the bead fragment returned without its write
    and Vulkan drew different snow on two runs of the same delivery (N5.6, 28 Nov)."""
    from rendering.gl_programs import extruded_bubble_program as p
    from rendering.native.extruded_bubble_shaders import CLEAR, TRANSPARENT, shader_files

    files = shader_files()
    texts = {f"eb_{program}.frag": files[f"eb_{program}.frag"]
             for program in (*TRANSPARENT, *(f"{program}_clear" for program in CLEAR))}
    texts.update(BUBBLE_FRAGMENT=p.BUBBLE_FRAGMENT, CLUSTER_FRAGMENT=p.CLUSTER_FRAGMENT)
    writing = [name for name, text in texts.items() if "gl_FragDepth" in _main_body(text)]
    assert {"eb_shells.frag", "eb_beads.frag", "eb_clusters.frag", "BUBBLE_FRAGMENT"} <= set(writing)
    assert {name: _unwritten_depth_exits(_main_body(texts[name])) for name in writing} == {n: 0 for n in writing}
    # Control: the snow path as it was (its write left out) is an exit without the write.
    write = "        gl_FragDepth = sceneSphereDepth(front, uProjection);\n"
    snow = write + "#ifdef EB_CLEAR_GLASS\n        sceneTransparent("
    assert files["eb_beads.frag"].count(snow) == 1
    before = files["eb_beads.frag"].replace(snow, snow[len(write):])
    assert _unwritten_depth_exits(_main_body(before)) == 1


def test_only_a_scene_with_atmosphere_draws_the_clear_bubbles_and_the_rest_keep_their_own_text():
    """Atmosphere's bubbles are packs of their own: one shared text with a branch rounded every other scene anew."""
    from rendering.native.extruded_bubble_program import program
    from rendering.native.extruded_bubble_shaders import CLEAR, _active_text, pack, shader_files

    files = shader_files()
    for name in CLEAR:
        plain, clear = files[f"eb_{name}.frag"], files[f"eb_{name}_clear.frag"]
        assert "glassHaze(" in _active_text(clear) and "glassHaze(" not in _active_text(plain)
    plain, clear = program((4, False, False)), program((4, False, True))
    assert {p.name for p in plain["passes"]} - {p.name for p in clear["passes"]} == {
        "near", "near_clusters", "near_defocus", "glow_near"}
    drawn = {p.name: p for p in clear["passes"]}
    assert all(drawn[name].pack == pack(f"eb_{name}_clear.frag") for name in CLEAR)
    assert drawn["trails"].pack == pack("eb_trails.frag")


def test_the_clear_glass_rim_noise_meets_itself_across_the_angle_cut():
    """Kelp Cathedral, 18 Dec: the clear glass read its rim noise by atan's angle, which jumps a whole turn straight out
    left of a bubble's middle, and the noise stepped there into a hard line across the rim. Every read by angle goes
    through ``glassAround`` with its coordinate's own turn, and is blended halfway by the cut, so both sides read the
    same. Control: a coordinate whose turn is given wrong by any share (or a raw ``skyNoise2`` by angle) fails."""
    import math

    from rendering.native.extruded_bubble_shaders import shader_files

    body = shader_files()["eb_shells_clear.frag"].split("vec4 clearGlass(", 1)[1].split("\n}\n", 1)[0]
    assert not re.search(r"skyNoise2\(vec2\((atan|angle|way)\b", body)
    way = float(re.search(r"float way = angle \* ([0-9.]+)", body).group(1))
    reads = re.findall(r"glassAround\(vec2\(([^,]+),[^)]*\), angle, ([0-9.]+), \w+\)", body)
    assert len(reads) == 3
    for coordinate, turn in reads:
        def at(angle: float) -> float:
            return eval(coordinate, {}, {"angle": angle, "way": angle * way})

        assert abs(at(math.pi) - at(-math.pi) - float(turn)) < 1e-3, coordinate
    join = shader_files()["eb_shells_clear.frag"].split("float glassAround(", 1)[1].split("\n}\n", 1)[0]
    start, end = (float(v) for v in re.search(r"0\.5 \* smoothstep\(([0-9.]+), ([0-9.]+), abs\(angle\)\)", join).groups())
    assert start < end and abs(end - math.pi) < 1e-6


def test_what_overlaps_counts_by_how_solid_it_is():
    """R-305: a bubble fading out at the eye kept its weight in the averaged overlap, so the solid bubble behind it took
    its dark. The packs' own weight, worked out here for a layer with next to nothing left right at the eye."""
    from rendering.native.extruded_bubble_shaders import CLEAR, TRANSPARENT, shader_files

    files = shader_files()
    for name in (*TRANSPARENT, *(f"{program}_clear" for program in CLEAR)):
        body = files[f"eb_{name}.frag"].split("void sceneTransparent(", 1)[1].split("\n}\n", 1)[0]
        lines = [line.strip() for line in body.splitlines() if line.strip().startswith(("float z", "float weight", "weight"))]

        def weight(alpha: float, depth: float) -> float:
            scope = {"alpha": alpha, "viewDepth": depth, "clamp": lambda v, a, b: min(max(v, a), b)}
            for line in lines:
                if "premultiplied" not in line:                    # the half-float guard, not the rule
                    exec(line.split("//")[0].rstrip("; ").removeprefix("float "), {"abs": abs, "pow": pow, "min": min}, scope)
            return scope["weight"]

        faded, solid = 0.02 * weight(0.02, 0.4), 0.5 * weight(0.5, 10.0)
        assert faded < 0.1 * solid, name


def test_the_committed_packs_are_what_the_texts_bake_to():
    pytest.importorskip("PySide6")
    from tools.eb_native_shaders import statuses

    found = statuses(bake=False)
    assert found and all(current for _name, current, _reason in found), [f for f in found if not f[1]]


def test_the_drift_entries_run_the_python_solver_texts_unchanged_under_a_cursor():
    from rendering.native.extruded_bubble_drift import _globals, compute_texts
    from rendering.quick.visualizer.implementations.extruded_bubble_drift_solver import (
        CHAIN_COMPUTE, CLOUD_COMPUTE, PAIR_CHECK_COMPUTE)
    from widgets.spotify_visualizer.extruded_bubble_drift_log import FAMILIES

    files = compute_texts()
    assert files["eb_drift_pair_check.comp"] == PAIR_CHECK_COMPUTE
    for family in FAMILIES:
        python = CHAIN_COMPUTE if family == "chains" else CLOUD_COMPUTE
        body = python.split("void main() {", 1)[1]
        for entry in ("_before", ""):
            text = files[f"eb_drift_{family}{entry}.comp"]
            assert "uniform DriftDispatch" not in text and text.count("void main() {") == 1
            assert "void driftRun() {" + body.split("\n}\n", 1)[0] in text      # the arithmetic as it is
            assert f"uniform EbDrift_{family}" in text and "driftRun();" in text
        mark = files[f"eb_drift_{family}_mark.comp"]
        assert "driftRun" not in mark and "header[0] = uvec4(" in mark
    # Control: a text without its DriftDispatch block (or with two mains) is refused, not silently left as it is.
    with pytest.raises(ValueError):
        _globals(PAIR_CHECK_COMPUTE)
