"""Source contracts for the separate Visualizer frame and the shared Media ink.

This does not replace Windows Qt/QML compilation, pixel comparisons or the
Visualizer's 4K/90 Hz material-border GPU cost measurement.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_visualizer_uses_existing_border_material_without_covering_content() -> None:
    qml = read("rendering/quick/qml/VisualizerPresentation.qml")
    look = read("rendering/quick/display_look.py")

    assert 'property string cardBorderSurfaceMode: "inherit"' in qml
    assert 'property real cardBorderSurfaceOpacityAdjust: 0.0' in qml
    assert 'cardBorderSurfaceMode === "inherit"' in qml
    assert 'cardShellEnabled && cardBorderWidth > 0.0' in qml
    assert 'resolvedCardBorderMaterial !== "normal" && cardSurfaceBackdrop !== null' in qml
    assert 'objectName: "visualizerCardBorderMaterial"' in qml
    assert 'active: visualizerPresentationRoot.cardBorderMaterialActive' in qml
    assert 'visible: active' in qml
    assert 'sourceComponent: MaterialSurface {' in qml
    assert 'fillSurfaceEnabled: 0.0' in qml
    assert 'borderSurfaceEnabled: 1.0' in qml
    assert 'borderMaterial: visualizerPresentationRoot.resolvedCardBorderMaterial' in qml
    assert 'borderOpacityAdjust: visualizerPresentationRoot.cardBorderSurfaceOpacityAdjust' in qml
    assert 'border.width: visualizerPresentationRoot.cardBorderMaterialActive\n            ? 0.0 : visualizerPresentationRoot.cardBorderWidth' in qml
    # Unlike a normal card, this frame must paint *above* the Visualizer.
    assert qml.index('id: visualizerContentHost') < qml.index('id: visualizerBorderMaterialLoader')
    assert qml.index('id: visualizerBorderMaterialLoader') < qml.index('id: cardFrame')
    assert 'resolve_border_surface_mode(widgets)' in look
    assert 'drawn_opacity_adjust(widgets, "border_surface")' in look


def test_visualizer_border_demand_dormant_with_missing_shell_width_or_root() -> None:
    from tests._visualizer_surface_doubles import RecordingShell, surface_over

    def card(enabled: bool = True, width: float = 3.0) -> RecordingShell:
        return RecordingShell(cardShellEnabled=enabled, cardBorderWidth=width)

    surface = surface_over(card())
    surface.set_material("normal", 0.0, "glass", 0.25)
    assert surface.shell.values["cardBorderSurfaceMode"] == "glass"
    assert surface.shell.values["cardBorderSurfaceOpacityAdjust"] == 0.25
    assert surface.materials == frozenset({"glass"})
    surface._shell = card(False)
    assert surface.materials == frozenset()
    surface._shell = card(True, 0.0)
    assert surface.materials == frozenset()
    surface._shell = None
    assert surface.materials == frozenset()
    surface._shell = card()
    surface.set_material("normal", 0.0, "inherit", 0.0)
    assert surface.materials == frozenset()
    surface.set_material("frosted", 0.0, "inherit", 0.0)
    assert surface.materials == frozenset({"frosted"})


def test_media_dividers_and_outline_have_one_painter_above_material() -> None:
    qml = read("rendering/quick/qml/MediaTransportBar.qml")
    ordinary = read("rendering/quick/qml/MediaPresentation.qml")
    fullscreen = read("rendering/quick/qml/ExpandedVisualizerOverlays.qml")
    model = read("rendering/quick/widgets/media.py")

    assert 'property color outlineColor: "#66ffffff"' in qml
    assert 'property real outlineWidth: 1.5' in qml
    assert 'border.width: 0.0' in qml  # root is the flat/material fill, not the outline
    assert 'objectName: "mediaTransportOutline"' in qml
    assert 'border.color: bar.outlineColor' in qml
    assert 'border.width: bar.floatingGlyphs ? 0.0 : bar.outlineWidth' in qml
    assert qml.count('color: bar.floatingGlyphs ? "transparent" : bar.outlineColor') == 2
    assert 'z: 2' in qml and 'z: 1' in qml
    assert 'outlineColor: mediaRoot.mediaModel.controlsBorderColor' in ordinary
    assert 'outlineColor: overlays.mediaLook("borderColor", "#ffffffff")' in fullscreen
    assert 'outlineWidth: floatingGlyphs ? 0.0 : Math.max(1.0, 1.5 * drawnFactor) + 1.0' in fullscreen
    assert 'controls_separator_color=transport_outline' in model
    assert 'controls_border_color=transport_outline' in model


def test_media_artwork_both_resolve_single_3_25_logical_px_width() -> None:
    media = read("rendering/quick/widgets/media.py")
    ordinary = read("rendering/quick/qml/MediaPresentation.qml")
    fullscreen = read("rendering/quick/qml/ExpandedVisualizerOverlays.qml")
    assert 'return 3.25' in media.split('def artworkBorderWidth(', 1)[1].split('def headerFillColor(', 1)[0]
    assert 'mediaRoot.mediaModel.artworkBorderWidth' in ordinary
    assert '"borderWidth": float(self.artworkBorderWidth)' in media
    assert 'overlays.artLook("borderWidth", 3.25)' in fullscreen
    assert 'border.width: artFrame.strokeWidth' in fullscreen
    assert 'border.width: artworkFrame.artworkStrokeWidth' in ordinary
