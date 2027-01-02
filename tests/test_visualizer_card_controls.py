"""What a display lays over the Visualizer's card (``VisualizerCardControls.qml``) is the display's and not the card's
(``Docs/Architecture/Compositor_Architecture.md``, 7.0): one for a card, made and ended with it, and a card in any other
place has none of it. The production scene and card in the core's hidden host; nothing is shown."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QGuiApplication, QMouseEvent
from PySide6.QtQuick import QQuickItem
from shiboken6 import isValid

from rendering.quick.state import QuickInputState
from tests.test_visualizer_expansion_overlays import HEIGHT, WIDTH, _run, _settle, _visual
from tests.test_visualizer_glyph_row import _offer, _ordinary

QML = Path(__file__).resolve().parents[1] / "rendering/quick/qml"
# The words of what only a display has over the card.
A_DISPLAYS = re.compile(r"glyph|tooltip|hint|glow|jedi|hover|perfhud|preset|expand|osd|mousearea", re.IGNORECASE)


def _code(name: str) -> str:
    return re.sub(r"//.*$", "", (QML / name).read_text(encoding="utf-8"), flags=re.MULTILINE)


def test_the_card_holds_no_word_of_what_a_display_lays_over_it():
    assert A_DISPLAYS.findall(_code("VisualizerPresentation.qml")) == []
    assert A_DISPLAYS.search(_code("VisualizerCardControls.qml"))             # the words are those it uses


@pytest.fixture
def display(qt_app, native_core):
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    host = HiddenDisplayHost(WIDTH, HEIGHT, dpr=1.0)
    try:
        yield host
    finally:
        host.close()


def _pointer(display, x: float, y: float) -> None:
    at = QPointF(x, y)
    QGuiApplication.sendEvent(display.window, QMouseEvent(
        QEvent.Type.MouseMove, at, at, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier))


def _over(display, card) -> None:
    middle = card.mapToScene(QPointF(card.width() / 2.0, card.height() / 3.0))
    _pointer(display, middle.x(), middle.y())


def _laid_over(display) -> list[QQuickItem]:
    """Everything of the whole window that one of a display's words names."""
    return [item for item in _visual(display.window.contentItem())
            if item.objectName().startswith("visualizer") and A_DISPLAYS.search(item.objectName())]


@pytest.mark.qt
def test_a_card_has_one_set_of_controls_made_and_ended_with_it(display):
    scene, root = display.scene, display.scene.scene_root
    # A display without a Visualizer pays for none.
    assert scene._visualizer_controls is None and root.property("visualizerControls") is None
    assert _laid_over(display) == []

    told = {"hoverEditHeld": True, "cameraResetAvailable": True, "expandedDisplay": True}
    scene.set_hover_edit_held(True)
    scene.set_visualizer_camera_reset_available(True)
    scene.set_visualizer_expand_glyph(True, True)
    _ordinary(display)
    card, controls = scene.visualizer_surface.shell, scene._visualizer_controls
    assert {name: controls.property(name) for name in told} == told           # what stood before there was a card
    assert controls.property("shell") is card
    made = len(root.findChildren(QQuickItem, "visualizerCardControls"))
    _ordinary(display, extent=(300.0, 200.0))
    assert scene._visualizer_controls is controls and made == 1 == len(
        root.findChildren(QQuickItem, "visualizerCardControls"))
    assert (controls.width(), controls.height()) == (card.width(), card.height())

    # Each fact went to the one that declares it: a name neither has would have stayed a loose one.
    scene.apply_input_state(QuickInputState(screen_index=0, runtime_generation=1, interaction_mode_enabled=True))
    assert controls.property("widgetGlowAdmitted") is True
    loose = {bytes(name).decode() for item in (controls, card) for name in item.dynamicPropertyNames()}
    assert not {name for name in loose if not name.startswith("_PySide")}

    _offer(display, reset=True, expand=True)
    _over(display, card)
    _settle(display, lambda: controls.findChild(QQuickItem, "visualizerCameraResetGlyph").isEnabled())
    scene.visualizer_surface.detach()                                         # with the pointer on its glyphs' card
    assert scene._visualizer_controls is None and root.property("visualizerControls") is None
    assert _laid_over(display) == []                                          # at once, in the same turn
    scene.set_visualizer_camera_reset_available(False)                        # a fact without a card is only kept
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(controls) and not isValid(card)
    _run(display, 30)


@pytest.mark.qt
@pytest.mark.parametrize("leaves", ["moved", "not shown"])
def test_a_card_that_leaves_the_resting_pointer_takes_its_hover_along(display, leaves):
    scene = display.scene
    record = _ordinary(display)
    _offer(display, reset=True, expand=True)
    card, controls = scene.visualizer_surface.shell, scene._visualizer_controls
    glyph = controls.findChild(QQuickItem, "visualizerCameraResetGlyph")
    reveal = controls.findChild(QQuickItem, "visualizerHoverGlyphReveal")
    _over(display, card)
    _settle(display, lambda: glyph.isEnabled())
    assert reveal.property("cardHovered") is True

    if leaves == "moved":
        from dataclasses import replace

        x, y, width, height = record.outer_rect
        away = replace(record, outer_rect=(x + width + 20.0, y, width, height),
                       content_rect=(record.content_rect[0] + width + 20.0, *record.content_rect[1:]))
        scene.visualizer_surface.apply_presentation(away, active=True)
    else:
        scene.visualizer_surface.apply_presentation(record, active=False)
    _settle(display, lambda: reveal.property("cardHovered") is False)
    _settle(display, lambda: not glyph.isEnabled())                           # it fades and takes no click meanwhile


@pytest.mark.qt
def test_the_same_card_in_a_bare_window_answers_no_pointer(qt_app, native_core):
    """The card in a plain item of a plain window: the pointer changes nothing it draws, and there is nothing to press.
    The control is the display's layer laid over that very card."""
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent

    from tests.test_visualizer_surface import _BareHost, _record

    bare = _BareHost()
    try:
        surface = bare.surface
        surface.apply_presentation(_record(390.0, 270.0))
        card = surface.shell
        assert not [item for item in _visual(bare.place) if A_DISPLAYS.search(item.objectName())]

        def hovered():
            """The picture once the pointer has rested on the card for longer than a glyph takes to come."""
            _pointer(bare, 400.0, 290.0)
            _rest(bare, 0.2)
            _over(bare, card)
            _rest(bare, 1.2)
            return bare.picture()

        _rest(bare, 0.2)
        alone = bare.picture()
        assert (hovered() == alone).all()

        component = QQmlComponent(bare.engine, QUrl.fromLocalFile(str(QML / "VisualizerCardControls.qml")), bare.engine)
        controls = component.createWithInitialProperties({"shell": card})
        controls.setParent(card)
        controls.setProperty("widgetGlowAdmitted", True)
        controls.setProperty("alwaysShowGlyphs", True)
        assert (hovered() != alone).any()
    finally:
        bare.close()


def _rest(bare, seconds: float) -> None:
    import time

    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        bare.frames()
