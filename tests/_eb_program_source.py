"""The text of Extruded Bubble's shader program: the assembler and the GLSL modules beside it.

Source-contract tests assert on the program's text; it lives in ``extruded_bubble_program.py`` (the assembler) and the
``extruded_bubble_*_glsl.py`` modules its bodies moved to, so they read all of them as one.
"""
from __future__ import annotations

from pathlib import Path

_DIRECTORY = Path(__file__).resolve().parents[1] / 'rendering' / 'gl_programs'


def program_paths() -> list[Path]:
    """The assembler first, then each GLSL module, in a stable order."""
    return [_DIRECTORY / 'extruded_bubble_program.py', *sorted(_DIRECTORY.glob('extruded_bubble_*_glsl.py'))]


def program_source() -> str:
    return '\n'.join(path.read_text(encoding='utf-8') for path in program_paths())
