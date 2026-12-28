"""Shader source loader for the 2D Visualizer modes' fragment shaders.

The native core bakes and draws them (``tools/regen_qrc.py --shaders``); their pass blocks' layouts are read from the
declarations here (``rendering.quick.visualizer.implementation_values.shader_block``).
"""
from __future__ import annotations

from pathlib import Path

#: The flat modes' own fragment shaders.
_ALL_SHADER_FILES: dict[str, str] = {
    "spectrum": "spectrum.frag",
    "oscilloscope": "oscilloscope.frag",
    "bubble": "bubble.frag",
    "devcurve": "devcurve.frag",
}

#: The line a shader file writes where the conventions include goes (N1.4; ``rendering.gl_programs.conventions``). The
#: native core's bake splices the same text at the same line (``native/core/cmake/compose_shader.cmake``), so a file
#: both renderers draw is one source.
CONVENTIONS_MARKER = "//@srpss_conventions"
#: The geometry include's line (D15: ``rendering.gl_programs.conventions.SRPSS_GEOMETRY_GLSL``), after the
#: conventions marker.
GEOMETRY_MARKER = "//@srpss_geometry"


def compose_shader_source(path: Path, *, include_stack: tuple[Path, ...] = ()) -> str:
    """The text a shader compiles as: ``path`` with its local ``#include`` lines and its marker lines expanded.

    An include is a file of its own folder; a cycle is refused. A line ``//@srpss_conventions`` becomes the
    conventions include's text (``SRPSS_CONVENTIONS_GLSL``; the file defines ``SRPSS_CONVENTIONS_FRAGMENT`` before it
    for ``fragPixel``), exactly as the native core's bake splices it.
    """
    path = Path(path)
    folder = path.resolve().parent
    resolved = path.resolve()
    if resolved in include_stack:
        chain = " -> ".join(item.name for item in (*include_stack, resolved))
        raise RuntimeError(f"Shader include cycle: {chain}")
    source = resolved.read_text(encoding="utf-8")
    expanded: list[str] = []
    for line in source.splitlines(keepends=True):
        stripped = line.strip()
        if stripped == CONVENTIONS_MARKER:
            from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_GLSL

            expanded.append(SRPSS_CONVENTIONS_GLSL)
            continue
        if stripped == GEOMETRY_MARKER:
            from rendering.gl_programs.conventions import SRPSS_GEOMETRY_GLSL

            expanded.append(SRPSS_GEOMETRY_GLSL)  # D15: sprites and the batch index
            continue
        if not stripped.startswith("#include "):
            expanded.append(line)
            continue
        token = stripped[len("#include "):].strip()
        if len(token) < 3 or token[0] != '"' or token[-1] != '"':
            raise RuntimeError(f"Invalid shader include in {resolved.name}: {line.strip()}")
        include_name = token[1:-1]
        include_path = (resolved.parent / include_name).resolve()
        if include_path.parent != folder:
            raise RuntimeError(f"Shader include escapes source directory: {include_name}")
        expanded.append(
            compose_shader_source(include_path, include_stack=(*include_stack, resolved))
        )
    return "".join(expanded)
