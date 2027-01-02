"""Minimal Qt-free guards for one edit-glyph owner and deferred Lock handoff.

The glyph's vector strokes and fade durations are subjective, not contracts.
"""
from pathlib import Path

QML = Path(__file__).resolve().parents[1] / "rendering/quick/qml"


def test_ordinary_and_visualizer_glyph_rows_use_one_component():
    for root in ("OverlayWidget.qml", "VisualizerCardControls.qml"):
        assert 'sourceComponent: WidgetHoverEditGlyphs {' in (QML / root).read_text(encoding="utf-8")
    shared = (QML / "WidgetHoverEditGlyphs.qml").read_text(encoding="utf-8")
    assert 'visible: actionKind === "close"' in shared
