"""N1.7: no texture, render target or storage image in the renderer uses a format QRhi lacks (RG16F, RG32F,
R11G11B10F; ``QRhiTexture::Format`` in Qt 6.12 has none of them).

The scan reads every source file under ``rendering/`` and ``widgets/`` (never a fixed module list), both the GL enums the Python
allocates with and the image formats GLSL declares, so a new two-channel float target fails here until it is widened
to RGBA16F/RGBA32F.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# A format QRhi has no member for, as the GL enum or as a GLSL image layout qualifier.
_MISSING = re.compile(r"\bGL_(RG16F|RG32F|R11F_G11F_B10F)\b|layout\s*\([^)]*\b(rg16f|rg32f|r11f_g11f_b10f)\b")


def missing_format_lines(text: str) -> list[tuple[int, str]]:
    """(line number, line) of every use of a format QRhi lacks in ``text``."""
    return [(number, line.strip()) for number, line in enumerate(text.splitlines(), 1) if _MISSING.search(line)]


def _uses(root=ROOT):
    for folder in ("rendering", "widgets"):
        for path in sorted((root / folder).rglob("*")):
            if path.suffix not in (".py", ".glsl", ".frag", ".vert", ".comp"):
                continue
            relative = path.relative_to(root).as_posix()
            for number, line in missing_format_lines(path.read_text(encoding="utf-8", errors="ignore")):
                yield relative, number, line


def test_no_renderer_texture_uses_a_format_qrhi_lacks():
    uses = list(_uses())
    assert not uses, f"formats QRhi lacks (widen to RGBA16F/RGBA32F, N1.7): {uses}"


def test_the_scan_sees_each_missing_format_in_both_spellings():
    # The scan cannot pass vacuously: each format is found as a GL enum and as a GLSL image layout, and the widened
    # forms are not.
    for enum, glsl in (("GL_RG16F", "rg16f"), ("GL_RG32F", "rg32f"), ("GL_R11F_G11F_B10F", "r11f_g11f_b10f")):
        assert missing_format_lines(f"texture = allocate(gl.{enum}, width, height)")
        assert missing_format_lines(f"layout({glsl}, binding = 1) writeonly uniform image2D uOut;")
    assert not missing_format_lines("allocate(gl.GL_RGBA16F); allocate(gl.GL_RGBA32F); allocate(gl.GL_R16F)")
    assert not missing_format_lines("layout(rgba16f, binding = 1) writeonly uniform image2D uOut;\n"
                                    "layout(r16f, binding = 2) readonly uniform image2D uIn;")


@pytest.mark.parametrize("place", ["rendering/quick/planted.py", "widgets/spotify_visualizer/shaders/planted.frag"])
def test_the_scan_reads_both_folders(tmp_path, place):
    planted = tmp_path / place
    planted.parent.mkdir(parents=True)
    planted.write_text("layout(rg16f, binding = 1) writeonly uniform image2D uOut;", encoding="utf-8")
    assert [use[0] for use in _uses(tmp_path)] == [place]
