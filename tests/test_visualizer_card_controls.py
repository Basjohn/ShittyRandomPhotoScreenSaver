"""What a display lays over the Visualizer's card (``VisualizerCardControls.qml``) is the display's and not the card's
(``Docs/Architecture/Compositor_Architecture.md``, 7.0): one for a card, made and ended with it, and a card in any other
place has none of it. The production scene and card in the core's hidden host; nothing is shown."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent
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

    _ordinary(display)
    card, controls = scene.visualizer_surface.shell, scene._visualizer_controls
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
def test_what_stood_before_there_was_a_card_is_told_to_its_controls(display):
    """A glyph nobody told of stays missing until its next change. What the full screen overlays are told is looked at
    by their own tests."""
    scene = display.scene
    scene.set_hover_edit_held(True)
    scene.set_visualizer_camera_reset_available(True)
    scene.set_visualizer_studio_rotate_glyphs(True, True)
    scene.set_visualizer_display_transfer_available(True, True)
    scene.set_visualizer_expand_glyph(True, True, sides=(True, True))
    scene.set_visualizer_control_hints_available(True)
    scene._set_visualizer_overlay_editing(True)
    scene._perf_hud_enabled = True
    scene.apply_input_state(QuickInputState(
        screen_index=0, runtime_generation=1, interaction_mode_enabled=True, widget_glow_on_hover=True,
        widget_glow_on_click=True, widget_glow_intensity=0.5, widget_glow_distance=9.0,
        widget_glow_color=(10, 20, 30, 40), widget_glow_jedi_mode=True, always_show_glyphs=False,
        show_3d_control_hints=False))
    scene.scene_root.setProperty("pausedDimOpacity", 0.25)
    told = {
        "hoverEditHeld": True, "cameraResetAvailable": True, "studioGlyphAvailable": True,
        "contentRotateGlyphAvailable": True, "displayTransferLeftAvailable": True,
        "displayTransferRightAvailable": True, "expandGlyphAvailable": True, "expandedDisplay": True,
        "expandLeftAvailable": True, "expandRightAvailable": True, "controlHintsAvailable": True,
        "expandedOverlayEditing": True, "perfHudEnabled": True, "widgetGlowAdmitted": True, "widgetGlowOnHover": True,
        "widgetGlowOnClick": True, "widgetGlowIntensity": 0.5, "widgetGlowDistance": 9.0,
        "widgetGlowColor": QColor(10, 20, 30, 40), "widgetGlowJediMode": True, "alwaysShowGlyphs": False,
        "show3DControlHints": False}
    assert scene._visualizer_controls is None
    _ordinary(display)
    card, controls = scene.visualizer_surface.shell, scene._visualizer_controls
    assert {name: controls.property(name) for name in told} == told
    assert card.property("quietDim") == 0.25                                  # the card's own, laid on by the display

    with pytest.raises(RuntimeError, match="noSuchFact"):                     # not kept as a loose property
        scene._tell_visualizer_controls(noSuchFact=True)


@pytest.mark.qt
def test_every_signal_of_the_controls_reaches_the_display(display):
    """Each glyph's own click is pressed by the tests of its feature, some of them only as far as its signal."""
    scene = display.scene
    _ordinary(display)
    controls = scene._visualizer_controls
    scene.apply_input_state(QuickInputState(screen_index=0, runtime_generation=1, interaction_mode_enabled=True,
                                            widget_glow_on_hover=True, widget_glow_jedi_mode=True))
    heard = []
    ways = (
        ("presetStepRequested", (-1,), scene.visualizer_preset_step_requested, (-1,)),
        ("cameraResetRequested", (), scene.visualizer_camera_reset_requested, ()),
        ("expandGlyphRequested", (True,), scene.visualizer_expand_requested, (True,)),
        ("expandToSideRequested", (1,), scene.visualizer_expand_to_side_requested, (1,)),
        ("expandedOverlayTransportRequested", ("next",), scene.visualizer_overlay_transport_requested, ("next",)),
        ("expandedOverlaySeekRequested", (0.5,), scene.visualizer_overlay_seek_requested, (0.5,)),
        ("displayTransferHoverChanged", ("transfer_left", True), scene.visualizer_transfer_hover_changed,
         ("transfer_left", True)),
        ("hoverEditGlyphRequested", ("studio",), scene.hover_edit_glyph_requested, ("studio", "spotify_visualizer")),
        ("jediModeRequested", ("hover",), scene.jedi_mode_requested, ("hover", "visualizer")),
    )
    for name, _said, product, _told in ways:
        product.connect(lambda *told, name=name: heard.append((name, told)))
    for name, said, _product, told in ways:
        heard.clear()
        getattr(controls, name).emit(*said)
        assert heard == [(name, told)], name

    scene._overlay_edit_geometry_listener = lambda: heard.append("edit")
    scene._visualizer_control_hint_mode = "spectrum"
    heard.clear()
    controls.expandedOverlayEditGeometryChanged.emit()
    controls.controlHintRevealed.emit()
    assert heard == ["edit"] and controls.property("controlHintShown") is True
    signals = {line.split("signal ", 1)[1].split("(")[0] for line in _code("VisualizerCardControls.qml").splitlines()
               if line.startswith("    signal ")}
    assert signals == {name for name, *_rest in ways} | {"expandedOverlayEditGeometryChanged", "controlHintRevealed"}


@pytest.mark.qt
def test_the_controls_lie_over_all_of_the_card_and_the_glow_under_its_frame(display):
    scene = display.scene
    _ordinary(display)
    card, controls = scene.visualizer_surface.shell, scene._visualizer_controls
    layer = controls.parentItem()
    glow = next(item for item in layer.childItems() if item.objectName() == "visualizerInteractionGlowLoader")
    others = [item for item in layer.childItems() if item not in (controls, glow)]
    assert len(others) >= 3 and controls.z() > max(item.z() for item in others)
    frame = next(item for item in layer.childItems() if item.objectName() == "visualizerCardFrame")
    assert glow.z() < frame.z()

    controls.setProperty("widgetGlowClicked", True)
    card.setProperty("cardShellEnabled", False)                               # a card that loses its frame: no click's glow
    assert controls.property("widgetGlowClicked") is False

    _offer(display, reset=False, expand=False)
    edits = controls.findChild(QQuickItem, "visualizerHoverGlyphLoader")
    assert edits.property("active") is True
    card.setProperty("prepareOnly", True)                                     # nobody sees it yet
    assert edits.property("active") is False


@pytest.mark.qt
def test_an_open_edit_is_told_when_the_card_goes(display):
    from types import SimpleNamespace

    scene, told = display.scene, []
    _ordinary(display)
    before = scene._custom_layout_overlay, scene._custom_layout_session
    scene._custom_layout_overlay = SimpleNamespace(
        refresh_content_envelope=lambda: told.append(scene._visualizer_controls))
    scene._custom_layout_session = object()
    try:
        scene.visualizer_surface.detach()
    finally:
        scene._custom_layout_overlay, scene._custom_layout_session = before
    assert told == [None]                                                     # and by then there are no controls to read


@pytest.mark.qt
def test_a_card_that_cannot_be_dressed_leaves_nothing_half_made(display):
    surface = display.scene.visualizer_surface
    dresses = surface._shell_changed

    def refuses(shell):
        dresses(shell)
        if shell is not None:
            raise RuntimeError("the controls did not load")

    surface._shell_changed = refuses
    with pytest.raises(RuntimeError, match="did not load"):
        surface.attach()
    assert surface.shell is None and display.scene._visualizer_controls is None
    surface._shell_changed = dresses
    surface.attach()
    assert surface.shell is not None and display.scene._visualizer_controls is not None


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
