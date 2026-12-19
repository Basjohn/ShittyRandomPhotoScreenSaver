"""Native retained glyph actions, placement and delayed tooltip admission."""
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRect, QSizeF, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickRenderControl, QQuickWindow

from rendering.custom_layout_session import CustomLayoutSession
from rendering.quick.custom_layout_overlay import CustomLayoutOverlayModel
from tests.test_qtquick_custom_layout_overlay import _item, _quick_items_named
from tests.test_visualizer_control_hints import _click, _frame, _move
from ui.resources.registration import ensure_core_resources

ROOT = Path(__file__).resolve().parents[1]


def _load(engine, name):
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(ROOT / "rendering/quick/qml" / name)))
    assert component.isReady(), "\n".join(map(str, component.errors()))
    root = component.create()
    assert isinstance(root, QQuickItem)
    return component, root


def _hidden_window(width, height):
    """A scene container bound to a render control and never shown (the route ``test_visualizer_control_hints`` takes):
    Qt Quick's own input delivery reaches its items, no native window exists and nothing renders until asked."""
    ensure_core_resources()
    control = QQuickRenderControl()
    window = QQuickWindow(control)
    window._render_control = control
    window.resize(width, height)
    window.contentItem().setSize(QSizeF(width, height))
    return window


def _settle(window, qtbot, condition, timeout=3000):
    """Wait for ``condition`` while giving the window the frame a shown one gets (hover re-delivery, polish)."""
    def ready():
        _frame(window)
        return bool(condition())
    qtbot.waitUntil(ready, timeout=timeout)


def _retire(window, qt_app):
    assert not window.isVisible()          # never shown
    window.deleteLater()
    window._render_control.deleteLater()
    qt_app.processEvents()


@pytest.mark.parametrize("editing", [False, True])
@pytest.mark.parametrize("camera", [False, True])
def test_preset_glyphs_click_both_directions_and_delay_tooltips(qt_app, qtbot, editing, camera):
    engine = QQmlEngine()
    component, root = _load(engine, "VisualizerPresentation.qml")
    root.setWidth(600)
    root.setHeight(360)
    for key, value in dict(presentationActive=True, widgetGlowAdmitted=True,
                           cameraResetAvailable=camera, volumeWheelEnabled=not editing).items():
        root.setProperty(key, value)
    window = _hidden_window(700, 460)
    root.setParentItem(window.contentItem())
    directions = []
    root.presetStepRequested.connect(directions.append)
    overlay = None
    if editing:
        edit_component, overlay = _load(engine, "CustomLayoutOverlay.qml")
        overlay.setParentItem(window.contentItem())
        overlay.setWidth(700)
        overlay.setHeight(460)
        overlay.setZ(50)
        session = CustomLayoutSession()
        session.add_item(_item("spotify_visualizer", "display:test", QRect(0, 0, 600, 360),
                               resizable=True, size_reset_capable=True, content_rotation_capable=not camera))
        model = CustomLayoutOverlayModel(session=session, display_identity="display:test",
                                        content_envelope_item_resolver=lambda _: root)
        overlay.setProperty("sessionModel", model)
        overlay.setProperty("editActive", True)
    _frame(window)
    def button(direction):
        name = (("customLayoutPreviousPreset-" if direction < 0 else "customLayoutNextPreset-") + "spotify_visualizer"
                if editing else ("visualizerPreviousPresetGlyph" if direction < 0 else "visualizerNextPresetGlyph"))
        return _quick_items_named(overlay if editing else root, name)[0]
    try:
        _move(window, QPoint(300, 200))
        previous, following = button(-1), button(1)
        _settle(window, qtbot, lambda: previous.isEnabled() and previous.isVisible(), 2500)
        # Edit's steps continue the card's bottom-right glyph row: the card's glyph size in both.
        assert previous.width() == following.width() == root.property("glyphSize")
        assert previous.mapToScene(previous.boundingRect().center()).x() < following.mapToScene(following.boundingRect().center()).x()
        for direction in (-1, 1):
            control = button(direction)
            point = control.mapToScene(control.boundingRect().center()).toPoint()
            _move(window, point)
            _frame(window)
            _click(window, point)
            assert directions[-1] == direction
        tip = (_quick_items_named(overlay, "customLayoutGlyphTooltip-spotify_visualizer")[0] if editing
               else root.findChild(QQuickItem, "visualizerPresetTooltip"))
        assert tip is not None
        assert tip.opacity() == 0
        _settle(window, qtbot, lambda: tip.opacity() > 0.5)
        _move(window, QPoint(680, 440))
        _settle(window, qtbot, lambda: not tip.isVisible(), 2000)
        assert directions == [-1, 1]
    finally:
        if overlay:
            overlay.setProperty("sessionModel", None)
            overlay.setParentItem(None)
            overlay.deleteLater()
        root.setParentItem(None)
        root.deleteLater()
        _retire(window, qt_app)


def test_studio_and_rotate_glyph_clicks_use_one_shared_qml_signal(qt_app, qtbot):
    engine = QQmlEngine()
    component, root = _load(engine, "VisualizerPresentation.qml")
    root.setWidth(660)
    root.setHeight(380)
    for key, value in dict(presentationActive=True, widgetGlowAdmitted=True, volumeWheelEnabled=True,
                           cameraResetAvailable=True, expandGlyphAvailable=True,
                           studioGlyphAvailable=True, contentRotateGlyphAvailable=True).items():
        root.setProperty(key, value)
    window = _hidden_window(750, 490)
    root.setParentItem(window.contentItem())
    actions = []
    root.hoverEditGlyphRequested.connect(actions.append)
    _frame(window)
    try:
        # Native QQuickWindow pointer delivery, not an isolated Python payload test.
        _move(window, QPoint(330, 230))
        for name, action in (("visualizerStudioGlyph", "studio"),
                             ("visualizerRotateGlyph", "rotate")):
            glyph = _quick_items_named(root, name)[0]
            _settle(window, qtbot, lambda: glyph.isEnabled() and glyph.isVisible(), 2500)
            point = glyph.mapToScene(glyph.boundingRect().center()).toPoint()
            _move(window, point)
            _frame(window)
            _click(window, point)
            assert actions[-1] == action
        assert actions == ["studio", "rotate"]
        root.setProperty("expandedDisplay", True)
        _move(window, QPoint(330, 230))
        _frame(window)
        for name, action in (("visualizerStudioGlyph", "studio"),
                             ("visualizerRotateGlyph", "rotate")):
            glyph = _quick_items_named(root, name)[0]
            assert glyph.isVisible()
            point = glyph.mapToScene(glyph.boundingRect().center()).toPoint()
            _move(window, point)
            _frame(window)
            _click(window, point)
            assert actions[-1] == action
        assert actions == ["studio", "rotate", "studio", "rotate"]
    finally:
        root.setParentItem(None)
        root.deleteLater()
        _retire(window, qt_app)


def test_default_visualizer_model_resolves_default_mode_and_first_preset():
    from core.settings.default_contract import require_canonical_default
    from core.settings.models import VisualizerSettings
    from core.settings.visualizer_mode_registry import get_preset_key
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload

    section = require_canonical_default("widgets.spotify_visualizer")
    bare = VisualizerSettings.from_mapping({}, apply_preset_overlay=False)
    model = VisualizerSettings.from_mapping(section)
    assert bare.mode == model.mode == section["mode"]
    key = get_preset_key(model.mode)
    assert getattr(model, key) == section[key]
    activation = resolve_visualizer_activation_payload(section, mode=model.mode)
    assert activation.mode == model.mode
