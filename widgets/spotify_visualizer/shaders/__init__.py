"""Shader source loader for the 2D Visualizer modes' fragment shaders.

The native core bakes and draws them (``tools/regen_qrc.py --shaders``); their pass blocks' layouts are read from the
declarations here (``rendering.quick.visualizer.implementation_values.shader_block``).
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict

from core.logging.logger import get_logger

logger = get_logger(__name__)

_SHADER_DIR = Path(__file__).parent

# Registry of available fragment shader filenames keyed by vis_mode string.
_ALL_SHADER_FILES: Dict[str, str] = {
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


def compose_shader_source(path: Path) -> str:
    """The text a shader compiles as: ``path`` with its local ``#include`` lines (its own folder only) and its
    conventions marker expanded (``_load_shader_source``). The OpenGL path compiles it; ``tools/regen_qrc.py
    --shaders`` bakes it into the ``.qsb`` the native core loads at run time (N2.5's standing port rule)."""
    return _load_shader_source(Path(path), base_dir=Path(path).resolve().parent)


def _load_shader_source(path: Path, *, include_stack: tuple[Path, ...] = (), base_dir: Path | None = None) -> str:
    """Load a shader and expand local ``#include`` directives and the conventions marker.

    The include expander stays deliberately local-only and rejects cycles. A line ``//@srpss_conventions`` becomes the
    conventions include's text (``SRPSS_CONVENTIONS_GLSL``; the file defines ``SRPSS_CONVENTIONS_FRAGMENT`` before it
    for ``fragPixel``), exactly as the native core's bake splices it.
    """
    folder = (_SHADER_DIR if base_dir is None else Path(base_dir)).resolve()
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
            _load_shader_source(include_path, include_stack=(*include_stack, resolved), base_dir=folder)
        )
    return "".join(expanded)


def load_fragment_shader(vis_mode: str) -> str | None:
    """Load the fragment shader source for *vis_mode*.

    Returns ``None`` if the shader file does not exist or cannot be read,
    allowing the caller to skip compilation for that mode gracefully.
    """
    filename = _ALL_SHADER_FILES.get(vis_mode)
    if filename is None:
        logger.warning("[SHADER_LOADER] Unknown vis_mode: %s", vis_mode)
        return None

    path = _SHADER_DIR / filename
    if not path.is_file():
        logger.warning("[SHADER_LOADER] Shader file not found: %s", path)
        return None

    try:
        source = _load_shader_source(path)
        logger.debug("[SHADER_LOADER] Loaded %s (%d chars)", filename, len(source))
        return source
    except Exception:
        logger.exception("[SHADER_LOADER] Failed to read %s", path)
        return None
