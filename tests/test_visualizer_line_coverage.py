"""Real-GL coverage checks for tiny-scale Qt Quick line visualizers."""

from __future__ import annotations




def test_line_shaders_keep_style_scale_separate_from_derivative_coverage() -> None:
    root = __import__("pathlib").Path(__file__).resolve().parent.parent
    osc = (root / "widgets/spotify_visualizer/shaders/oscilloscope.frag").read_text(encoding="utf-8")
    devcurve = (root / "widgets/spotify_visualizer/shaders/devcurve.frag").read_text(encoding="utf-8")

    for source in (osc,):
        # Coverage differentiates signed distance. ``abs`` can cancel inside
        # a quad straddling a steep pulse crest and reopen the old tiny-scale
        # line gaps even though an fwidth call remains present.
        assert "float signed_dist_px = (ny - wave_y) * inner_height;" in source
        assert "float line_footprint_px = max(fwidth(signed_dist_px), 1e-4);" in source
        assert "line_width + line_footprint_px" in source
        assert "authored_visual_scale()" in source
        assert "float glow_dist_px = dist_px / curve_normal_scale;" in source
        assert "(inner_width * inner_height) / (420.0 * 280.0)" in source
    assert "float edgeAA = max(aa, fwidth(y - yCurve));" in devcurve
    assert "float fgAA = max(aa, fwidth(uv.y - yFg));" in devcurve
