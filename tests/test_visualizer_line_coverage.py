"""Real-GL coverage checks for tiny-scale Qt Quick line visualizers."""

from __future__ import annotations




def test_line_shaders_keep_style_scale_separate_from_derivative_coverage() -> None:
    root = __import__("pathlib").Path(__file__).resolve().parent.parent
    devcurve = (root / "widgets/spotify_visualizer/shaders/devcurve.frag").read_text(encoding="utf-8")

    assert "float edgeAA = max(aa, fwidth(y - yCurve));" in devcurve
    assert "float fgAA = max(aa, fwidth(uv.y - yFg));" in devcurve
