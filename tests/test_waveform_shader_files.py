"""Waveform Ribbon's shader files are the Python renderer's texts (N5.4; ``rendering.gl_programs.waveform_shader_files``),
and each pass file renames only its block's members: it compiles, and every member sits at the Python text's offset
(the Python renderer packs by those). Every block of a file has an instance name (R-255), nothing else changed."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

#: Each pass program the native port draws: (vertex file, fragment file) or (compute file,).
PROGRAMS = (
    ("waveform_ribbon.vert", "waveform_ribbon_body.frag"),
    ("waveform_ribbon.vert", "waveform_ribbon_body_sorted.frag"),
    ("waveform_ribbon.vert", "waveform_ribbon_light.frag"),
    ("waveform_ribbon_mirror.vert", "waveform_ribbon_light_mirror.frag"),
    ("waveform_strays.vert", "waveform_strays.frag"),
    ("waveform_strays_mirror.vert", "waveform_strays_mirror.frag"),
    ("waveform_bursts.vert", "waveform_bursts.frag"),
    ("waveform_bursts_mirror.vert", "waveform_bursts_mirror.frag"),
    ("waveform_floor.vert", "waveform_floor.frag"),
    ("waveform_floor_prepass.vert", "waveform_floor_prepass.frag"),
    ("waveform_floor_prepass_cache.vert", "waveform_floor_prepass_cache.frag"),
    ("waveform_floor_cache.vert", "waveform_floor_cache.frag"),
    ("waveform_sky.vert", "waveform_sky.frag"),
    ("waveform_sky_mirror.vert", "waveform_sky_mirror.frag"),
    ("waveform_field.comp",),
    ("waveform_medium.comp",),
    ("waveform_medium_mirror.comp",),
    ("waveform_fog_integrate.comp",),
    ("waveform_fog_integrate_mirror.comp",),
    ("waveform_give_section.comp",),
    ("waveform_give_blur.comp",),
    ("waveform_give_reach.comp",),
)


def _folder() -> Path:
    from widgets.spotify_visualizer import shaders

    return Path(shaders.__file__).resolve().parent


def _unnamed(text: str) -> str:
    """A file's text with its blocks' instance names taken out again: the Python renderer's."""
    return re.sub(r"\bblk_\w+\.", "", re.sub(r"\} blk_\w+;", "};", text))


def test_every_block_of_every_file_is_named_and_the_members_are_read_through_it():
    from rendering.gl_programs import waveform_shader_files as files

    anonymous = re.compile(r"(?:uniform|buffer)\s+\w+\s*\{[^{}]*\}\s*;")
    assert not [name for name, text in files.waveform_shader_files().items() if anonymous.search(text)]
    # Control: the Python renderer's texts hold anonymous blocks.
    assert all(anonymous.search(text) for text in files._bodies().values())
    text = ("layout(std140, binding = 1) uniform One {\n    vec4 uA;   // uB's twin\n    float uB[2];\n};\n"
            "layout(std430, binding = 2) readonly buffer Two { P rows[]; };\n"
            "float f(vec4 p) { return uA.x + uB[1] + rows[0].uB + uAx; } // uA\n")
    assert files.instanced(text) == (
        "layout(std140, binding = 1) uniform One {\n    vec4 uA;   // uB's twin\n    float uB[2];\n} blk_One;\n"
        "layout(std430, binding = 2) readonly buffer Two { P rows[]; } blk_Two;\n"
        "float f(vec4 p) { return blk_One.uA.x + blk_One.uB[1] + blk_Two.rows[0].uB + uAx; } // uA\n")


def test_every_file_is_its_python_text(monkeypatch):
    import tools.waveform_shader_files as tool
    from rendering.gl_programs import waveform_shader_files as files

    assert tool.differences() == []
    names = set(files.waveform_shader_files())
    assert {name for program in PROGRAMS for name in program} <= names
    # Every pass file composes back to the Python renderer's own text once its member names are put back.
    from widgets.spotify_visualizer.shaders import compose_shader_source

    for wrapper, body, pass_id in files.PASS_FILES:
        lines = compose_shader_source(_folder() / wrapper).split("\n")
        from core.visualizer_engine.waveform_native_names import CORE_MEMBERS

        # A core member (the core fills it under its own name) has no define.
        members = tuple(m for m in files.block_members(files._bodies()[body]) if m not in CORE_MEMBERS)
        named = {files.member_name(pass_id, member) for member in members}
        defines = [line for line in lines if line.startswith("#define ") and line.split()[-1] in named
                   and len(line.split()) == 3]
        assert len(defines) == len(members), wrapper
        # Every pass file defines exactly its FILE_DEFINES (its target's attachments, rows and the sky's depth).
        own = [f"#define {name}" for name in files.FILE_DEFINES.get(wrapper, ())]
        # The wrapper's own bare ``#define SRPSS_<NAME>`` lines (a member's rename has a value; the body's own defines
        # are not the wrapper's).
        header = (_folder() / wrapper).read_text(encoding="utf-8").splitlines()
        assert [line for line in header if line.startswith("#define SRPSS_") and len(line.split()) == 2] == own, wrapper
        kept = [line for line in lines if line not in defines and not line.startswith("// Waveform Ribbon")
                and line not in own]
        assert _unnamed("\n".join(kept)) == files._bodies()[body], wrapper
    # Negative control: a text that moved is reported.
    original = files._bodies

    def moved():
        bodies = original()
        bodies["waveform_floor_fragment"] = bodies["waveform_floor_fragment"].replace("0.6,-0.8", "0.6,-0.7", 1)
        return bodies
    monkeypatch.setattr(files, "_bodies", moved)
    assert tool.differences() == ["waveform_floor_fragment.glsl"]


def test_every_pass_names_each_member_once_across_the_program():
    from core.visualizer_engine.waveform_native_names import CORE_MEMBERS, MEMBER_SOURCES
    from core.visualizer_engine.waveform_native_schema import SHARED_MEMBERS
    from rendering.gl_programs.waveform_shader_files import PASS_FILES, _bodies, block_members, member_name

    bodies, by_pass = _bodies(), {}
    for _name, body, pass_id in PASS_FILES:             # the stages of one pass declare the same block
        assert by_pass.setdefault(pass_id, block_members(bodies[body])) == block_members(bodies[body]), pass_id
    every = [(pass_id, member, member_name(pass_id, member)) for pass_id, members in by_pass.items()
             for member in members if member not in CORE_MEMBERS]
    # A core member keeps its own name in every pass (the core fills it: the drawn target's pixels).
    assert all(member_name(pass_id, member) == member for pass_id, members in by_pass.items()
               for member in members if member in CORE_MEMBERS)
    assert {member for members in by_pass.values() for member in members} & CORE_MEMBERS
    own = [name for pass_id, _member, name in every if name.startswith(f"{pass_id}_")]
    assert len(own) == len(set(own))
    # A shared pass (the floor's pre-pass, the Bead's) names exactly its shared pass's members, and keeps the rest its
    # own, or takes one from a third pass (``MEMBER_SOURCES``), as a pass sharing nothing else may.
    shared = [(pass_id, member, name) for pass_id, member, name in every if not name.startswith(f"{pass_id}_")]
    assert {pass_id for pass_id, _m, _n in shared} == set(SHARED_MEMBERS) | {pass_id for pass_id, _m in MEMBER_SOURCES}
    for pass_id, member, name in shared:
        owner, kept = SHARED_MEMBERS.get(pass_id, (None, {member}))
        source, source_member = MEMBER_SOURCES.get((pass_id, member), (owner, member))
        assert ((pass_id, member) in MEMBER_SOURCES) == (member in kept)
        assert name == member_name(source, source_member) and name in own and source_member in by_pass[source]
    assert all(member_name(pass_id, member) in own for pass_id, (_owner, kept) in SHARED_MEMBERS.items()
               for member in kept if (pass_id, member) not in MEMBER_SOURCES)
    # Every name is a field name the core admits: lower case words, at most 64 characters.
    assert all(re.fullmatch(r"[a-z0-9_]{1,64}", name) for _p, _m, name in every)
    # Negative control: without the prefix the passes' members collide (the reason for the pass files).
    bare = [member for members in by_pass.values() for member in members]
    assert len(bare) > len(set(bare))


def _offsets(program: int) -> dict[str, int]:
    """Every block member's byte offset in ``program`` by its name."""
    import ctypes

    from OpenGL import GL as gl

    count = int(gl.glGetProgramiv(program, gl.GL_ACTIVE_UNIFORMS))
    found = {}
    for index in range(count):
        name = gl.glGetActiveUniform(program, index)[0]
        name = name.decode() if isinstance(name, bytes) else str(name)
        indices = (gl.GLuint * 1)(index)
        block, offset = (gl.GLint * 1)(), (gl.GLint * 1)()
        gl.glGetActiveUniformsiv(program, 1, indices, gl.GL_UNIFORM_BLOCK_INDEX, ctypes.cast(block, ctypes.POINTER(gl.GLint)))
        gl.glGetActiveUniformsiv(program, 1, indices, gl.GL_UNIFORM_OFFSET, ctypes.cast(offset, ctypes.POINTER(gl.GLint)))
        if block[0] >= 0:
            # A named block's member is ``Block.member`` to OpenGL.
            found[name.rstrip("\x00").split("[")[0].rsplit(".", 1)[-1]] = int(offset[0])
    return found


@pytest.mark.qt
def test_every_pass_program_compiles_and_keeps_the_python_texts_offsets(qt_app):
    from tools.gl_error_policy import disable_per_call_gl_error_checking

    disable_per_call_gl_error_checking()
    from rendering.gl_programs.waveform_shader_files import PASS_FILES, _bodies
    from tools.gl_reference.gl_resources import compile_compute_program, compile_program, delete_program
    from tools.labs.render_target import OffscreenRenderTarget
    from widgets.spotify_visualizer.shaders import compose_shader_source

    passes = {name: (body, pass_id) for name, body, pass_id in PASS_FILES}
    bodies = _bodies()
    target = OffscreenRenderTarget(16, 16)

    def compiled(texts, label):
        return (compile_program(*texts, label=label) if len(texts) == 2
                else compile_compute_program(texts[0], label=label))
    checked = 0
    try:
        with target.current():
            for program_files in PROGRAMS:
                pass_id = passes[program_files[0]][1]
                program = compiled([compose_shader_source(_folder() / name) for name in program_files], program_files[0])
                python = compiled([bodies[passes[name][0]] for name in program_files], f"python {program_files[0]}")
                files, texts = _offsets(program), _offsets(python)
                delete_program(program)
                delete_program(python)
                from rendering.gl_programs.waveform_shader_files import member_name

                # Each Python member under its pass file's name (its own, or a shared pass's), at the same offset;
                # the conventions block's members as they are.
                renamed = {(member_name(pass_id, name) if member_name(pass_id, name) in files else name): offset
                           for name, offset in texts.items()}
                assert renamed == files, program_files
                assert set(renamed) != set(texts), program_files
                checked += 1
    finally:
        target.close()
    assert checked == len(PROGRAMS)


@pytest.mark.qt
def test_only_a_caches_mesh_clips_when_nothing_will_read_it(qt_app):
    """Draw a solid marker through each real vertex stage. Only an unused cache may disappear."""
    from tools.gl_error_policy import disable_per_call_gl_error_checking
    disable_per_call_gl_error_checking()
    from OpenGL import GL as gl
    from rendering.gl_programs.scene3d import SCENE3D_CONVENTIONS_BLOCK_BINDING, SCENE3D_PASS_BLOCK_BINDING
    from rendering.gl_programs.waveform_ribbon import FLOOR_BLOCK
    from tools.gl_reference.resources import MeshResources
    from tools.labs.render_target import OffscreenRenderTarget
    from widgets.spotify_visualizer.shaders import compose_shader_source

    target = OffscreenRenderTarget(16, 16)
    marker = "#version 460 core\nlayout(location=0) out vec4 c; void main(){c=vec4(1.0);}"
    try:
        with target.current():
            mesh = MeshResources("floor coverage")
            buffers = gl.glGenBuffers(2)
            try:
                vao, _ = mesh.mesh("floor", (0., 0., 0., 1., 0., 0., 0., 0., 1., 1., 0., 1.), (3,))
                gl.glBindVertexArray(vao)
                caches = ("waveform_floor_cache.vert", "waveform_floor_prepass_cache.vert")
                for name in (*caches, "waveform_floor.vert", "waveform_floor_prepass.vert"):
                    program = mesh.program(name, compose_shader_source(_folder() / name), marker)
                    gl.glUseProgram(program)
                    for enabled in (1, 0, 1):
                        block = FLOOR_BLOCK.patch(bytes(FLOOR_BLOCK.size), {
                            "uFloorCache": enabled, "uViewport": (16., 16.), "u_target_px": (16., 16.)})
                        for binding, data, buf in ((SCENE3D_CONVENTIONS_BLOCK_BINDING, bytes(16), buffers[0]),
                                                   (SCENE3D_PASS_BLOCK_BINDING, block, buffers[1])):
                            gl.glBindBuffer(gl.GL_UNIFORM_BUFFER, buf)
                            gl.glBufferData(gl.GL_UNIFORM_BUFFER, len(data), data, gl.GL_STREAM_DRAW)
                            gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, binding, buf)
                        target.bind()
                        gl.glDrawArrays(gl.GL_TRIANGLE_STRIP, 0, 4)
                        expected = 0 if not enabled and name in caches else 255
                        assert (target.read_rgba()[:, :, 0] == expected).all(), (name, enabled)
            finally:
                gl.glDeleteBuffers(2, buffers)
                mesh.release_resources()
    finally:
        target.close()
