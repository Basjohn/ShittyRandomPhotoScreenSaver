"""The glyphs, Now Playing and the neighbour display under each display style (box 5).

On the production ``DisplayScene.qml`` in the native core's hidden host (``HiddenDisplayHost``; no window is ever
shown):

* The glyph row's inset is relative to the card: ``max(12, border + 6)`` of the frame each style draws (Hide
  Borders: its floor). The overlays' safe area is the card inset by its frame's border plus ``max(24, 2.5 %)``.
* One stored placement, three renderings: a placed overlay sits at the same fractions of the safe area in every style
  (placements are never rewritten by a style).
* The overlays' own optional cards keep the widget cards' chrome (border width, corner radius, shadow), whatever frame
  the expanded card is handed.
* The neighbour display draws exactly the same pixels whatever style the expanded display took before it (the
  process's one hidden host holds one display at a time, so the two displays take turns on it).
"""
from __future__ import annotations

import pytest

from core.settings.fullscreen_overlays import DISPLAY_STYLES, canonical_fullscreen_overlays

pytestmark = pytest.mark.qt

DISPLAY = (960, 600)
CARD = {"border_width": 5.0, "corner_radius": 8.0, "content_inset": 0.0, "background_color": (20, 22, 26, 200),
        "border_color": (230, 234, 240, 255), "shadow_enabled": True, "shadow_color": (0, 0, 0, 150),
        "shadow_blur": 12.0, "shadow_offset": (0.0, 4.0), "shadow_spread": 0.0,
        "shadow_extensions": (0.0, 0.0, 0.0, 2.0)}
OFFSET = (0.125, 0.0625)


def _display():
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    return HiddenDisplayHost(*DISPLAY, dpr=1.25)


@pytest.fixture
def host(qt_app, native_core):
    display = _display()
    try:
        yield display
    finally:
        display.close()


def _records(style: str, dpr: float = 1.25, card: dict | None = None, mode: str = "devcurve"):
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from widgets.spotify_visualizer.presentation_geometry import (
        resolve_expanded_visualizer_presentation,
        resolve_visualizer_presentation,
    )

    ordinary = resolve_visualizer_presentation(policy=get_visualizer_presentation_policy(mode),
                                               display_size=DISPLAY, outer_origin=(24.0, 300.0), dpr=dpr,
                                               **(CARD if card is None else card))
    return ordinary, resolve_expanded_visualizer_presentation(ordinary, display_size=DISPLAY, dpr=dpr,
                                                              display_style=style)


def _show(host, record) -> None:
    from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config

    value = canonical_fullscreen_overlays()
    value["preset"].update(offset_x=OFFSET[0], offset_y=OFFSET[1], corner="top_left", card=True, always_show=True)
    scene = host.scene
    scene.visualizer_surface.apply_presentation(record, active=True)
    scene.set_visualizer_expanded_overlay_config(resolve_expanded_overlay_config({"fullscreen_overlays": value}))
    scene.announce_visualizer_preset("Test Preset", reveal=True)
    scene.set_visualizer_expanded_overlays_drawn(True)
    for _ in range(4):
        host.render()


def _facts(host) -> dict:
    from PySide6.QtQuick import QQuickItem

    scene = host.scene
    root = scene._visualizer_controls
    stage = scene._expanded_overlay_stage()
    assert stage is not None, "the overlays did not load"
    slot = stage.findChild(QQuickItem, "expandedOverlayPreset")
    return {
        "glyph_inset": float(root.property("glyphRowInset")),
        "safe_inset": float(stage.property("safeInset")),
        "safe": (float(stage.property("safeWidth")), float(stage.property("safeHeight"))),
        "stage": (stage.width(), stage.height()),
        "slot": (slot.x(), slot.y()),
        "card_chrome": (float(stage.property("cardBorderWidth")), float(stage.property("cornerRadius")),
                        bool(stage.property("cardShadowEnabled"))),
        "slot_padding": float(slot.property("padding")),
        "font": float(slot.property("fontSize")),
    }


@pytest.mark.parametrize("style", DISPLAY_STYLES)
def test_glyphs_and_overlays_are_placed_by_the_note(host, style):
    ordinary, record = _records(style)
    _show(host, record)
    facts = _facts(host)
    frame_border = record.border_width
    # The glyph row: relative to the card, inset by the frame's border plus 6, never under 12.
    assert facts["glyph_inset"] == max(12.0, frame_border + 6.0)
    # The safe area: the card inset by its frame's border plus max(24, 2.5 % of the shorter side).
    width, height = facts["stage"]
    from widgets.spotify_visualizer.presentation_geometry import resolve_card_drawn_rect

    assert (width, height) == pytest.approx(resolve_card_drawn_rect(record)[2:], abs=1e-4)   # the card as drawn
    assert facts["safe_inset"] == round(max(24.0, min(width, height) * 0.025)) + frame_border
    # One stored placement: the same fractions of the safe area from its corner, in every style.
    safe_width, safe_height = facts["safe"]
    assert facts["slot"] == pytest.approx((facts["safe_inset"] + OFFSET[0] * safe_width,
                                           facts["safe_inset"] + OFFSET[1] * safe_height), abs=1e-6)
    # The overlay's own card: the widget cards' chrome, never the style's frame.
    assert facts["card_chrome"] == (ordinary.border_width, float(ordinary.shell_style["corner_radius"]),
                                    bool(ordinary.shell_style["shadow_enabled"]))
    assert facts["slot_padding"] == round(facts["font"] * 0.5) + ordinary.border_width


def test_negative_control_overlay_cards_following_the_frame_lose_the_widget_chrome(host, monkeypatch):
    """Without ``overlay_chrome`` (the record as the frame alone would give it), Hide Borders' overlay card would draw
    no border, square corners and no shadow: the bar above sees it."""
    from dataclasses import replace

    from widgets.spotify_visualizer.render_state import FrozenFields

    ordinary, record = _records("hide_borders")
    _show(host, replace(record, overlay_chrome=FrozenFields()))
    facts = _facts(host)
    assert facts["card_chrome"] == (0.0, 0.0, False)
    assert facts["card_chrome"] != (ordinary.border_width, float(ordinary.shell_style["corner_radius"]), True)


@pytest.mark.parametrize("style", DISPLAY_STYLES)
@pytest.mark.parametrize("borderless_by", ["no width", "no border colour"])
def test_an_overlay_card_that_draws_no_border_is_rounder(host, style, borderless_by):
    """Widget Themes' Borderless hands the card no border. The overlays' own card (Now Playing, the preset name) is
    then ``BORDERLESS_RADIUS_SCALE`` times rounder, as Settings is under Borderless Settings; the frame the style
    draws keeps its corner. Read from the card the slot draws. Control: the same card with its border keeps the
    widget chrome's corner (the bar of the test above)."""
    from PySide6.QtQuick import QQuickItem

    from core.settings.surface_borders import BORDERLESS_RADIUS_SCALE

    shut = dict(CARD, border_width=0.0) if borderless_by == "no width" else dict(CARD, border_color=(230, 234, 240, 0))
    ordinary, record = _records(style, card=shut)
    _show(host, record)
    stage = host.scene._expanded_overlay_stage()
    card = stage.findChild(QQuickItem, "expandedOverlayPreset").findChild(QQuickItem, "expandedOverlayCard").property("item")
    widget_corner = float(ordinary.shell_style["corner_radius"])
    assert widget_corner > 0.0
    assert float(card.property("cornerRadius")) == pytest.approx(widget_corner * BORDERLESS_RADIUS_SCALE)
    corner = float(host.scene.visualizer_surface.shell.property("cardCornerRadius"))
    assert corner == float(record.shell_style["corner_radius"])


def test_a_style_leaves_nothing_that_changes_another_displays_pixels(qt_app, native_core):
    """The neighbour (an ordinary card on a second display) draws exactly the same pixels before and after the expanded
    display took each style in turn: nothing a style leaves in the process reaches another display's scene. The
    process's one hidden host holds one display at a time (facts J1), so the two take turns on it."""
    import numpy

    ordinary, _record = _records("default")

    def neighbour_frame():
        neighbour = _display()
        try:
            neighbour.scene.visualizer_surface.apply_presentation(ordinary, active=True)
            neighbour.render()
            return neighbour.read()
        finally:
            neighbour.close()

    before = neighbour_frame()
    frames = []
    for style in DISPLAY_STYLES:
        expanded = _display()
        try:
            _show(expanded, _records(style)[1])
            frames.append(expanded.read())
        finally:
            expanded.close()
        assert numpy.array_equal(neighbour_frame(), before), style
    # The check is not vacuous: the expanded display itself does change with the style.
    assert not numpy.array_equal(frames[0], frames[1]) and not numpy.array_equal(frames[1], frames[2])


@pytest.mark.parametrize("overlay,borderless,transparent_border,blurred", [
    ("NowPlaying", True, False, False),
    ("NowPlaying", False, False, True),
    ("NowPlaying", False, True, True),
    ("Preset", True, False, True),
])
def test_now_playing_borderless_has_no_feather_but_other_shadows_remain(
        host, overlay, borderless, transparent_border, blurred):
    """Actual DPR 1.25 pixels match zero blur only for the borderless Now Playing.

    Positive width with an authored transparent border, the bordered card and
    the separate Preset Name are negative controls for overbroad suppression.
    """
    import numpy

    from rendering.quick.widgets.theme_projection import drawn_card_border_width_px
    from engine.runtime_destruction import qobject_descendants
    from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config

    width = drawn_card_border_width_px({"global": {"borders": "borderless" if borderless else "bordered", "card_border_width_px": 3}})
    chrome = dict(CARD, border_width=width)
    if transparent_border:
        chrome["border_color"] = (230, 234, 240, 0)
    _ordinary, record = _records("default", card=chrome)
    scene = host.scene
    scene.visualizer_surface.apply_presentation(record, active=True)
    value = canonical_fullscreen_overlays()
    key = "now_playing" if overlay == "NowPlaying" else "preset"
    value[key].update(card=True, always_show=True, corner="top_left", scale=1.13)
    scene.set_visualizer_expanded_overlay_config(resolve_expanded_overlay_config({"fullscreen_overlays": value}))
    scene.set_visualizer_expanded_overlays_drawn(True)
    stage = scene._expanded_overlay_stage()
    stage.setProperty("editing", True)
    slot = next(node for node in qobject_descendants(stage)
                if node.objectName() == "expandedOverlay" + overlay)
    # Finish the finite reveal before comparing pixels; changing presence directly
    # leaves its running animation able to overwrite it on a later render. Hide the
    # other overlay so its independent reveal cannot contaminate the comparison.
    for node in qobject_descendants(stage):
        if node.objectName() in {"expandedOverlayNowPlaying", "expandedOverlayPreset"} and node != slot:
            node.setProperty("visible", False)
    from PySide6.QtCore import QElapsedTimer
    from PySide6.QtTest import QTest

    timer = QElapsedTimer()
    timer.start()
    while float(slot.property("presence")) < 1.0 or float(slot.property("contentOpacity")) < 1.0:
        assert timer.elapsed() < 5000, "the overlay reveal did not settle"
        QTest.qWait(10)
    for _ in range(4):
        host.render()
    loader = next(node for node in qobject_descendants(slot) if node.objectName() == "expandedOverlayCard")
    shell = loader.property("item")
    assert shell.property("shadowEnabled") is True
    assert float(shell.property("shadowBlur")) == (CARD["shadow_blur"] if blurred else 0.0)
    before = host.read()
    stage.setProperty("cardShadowBlur", 0.0)
    for _ in range(4):
        host.render()
    zero_blur = host.read()
    assert numpy.array_equal(before, zero_blur) is not blurred
    # Zero blur must preserve the authored directional cast, not remove shadow.
    stage.setProperty("cardShadowEnabled", False)
    for _ in range(4):
        host.render()
    assert not numpy.array_equal(zero_blur, host.read())


@pytest.mark.parametrize("style", DISPLAY_STYLES)
@pytest.mark.parametrize("mode", ["sphere", "extruded_spectrum", "devcurve"])
def test_now_playing_keeps_the_bordered_widget_chrome_over_a_frameless_mode(host, mode, style):
    """Side defect 19 Dec: over a frameless mode (Sphere, Extruded Spectrum) the expanded Now Playing card lost its
    border under a bordered Widget Theme (the frameless frame's zero border was handed to the overlays' cards). Its
    card draws the widget cards' chrome whatever the mode's shell; the mode's own frame stays as it was (a frameless
    shell draws none). A carded mode is the control. Read from the card the Now Playing slot draws."""
    from PySide6.QtQuick import QQuickItem

    from rendering.quick.widgets.theme_projection import drawn_card_border_width_px
    from core.settings.visualizer_mode_registry import VisualizerShellPolicy, get_visualizer_presentation_policy
    from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config

    theme_width = drawn_card_border_width_px({"global": {"borders": "bordered", "card_border_width_px": 3}})
    assert theme_width > 0.0                                                      # the bordered theme
    _ordinary, record = _records(style, card=dict(CARD, border_width=theme_width), mode=mode)
    scene = host.scene
    scene.visualizer_surface.apply_presentation(record, active=True)
    value = canonical_fullscreen_overlays()
    value["now_playing"].update(card=True, always_show=True, corner="bottom_left")
    scene.set_visualizer_expanded_overlay_config(resolve_expanded_overlay_config({"fullscreen_overlays": value}))
    scene.set_visualizer_expanded_overlays_drawn(True)
    stage = scene._expanded_overlay_stage()
    assert stage is not None, "the overlays did not load"
    stage.setProperty("editing", True)                                            # Now Playing shows (a placeholder)
    for _ in range(4):
        host.render()
    slot = stage.findChild(QQuickItem, "expandedOverlayNowPlaying")
    card = slot.findChild(QQuickItem, "expandedOverlayCard").property("item")
    assert card is not None, "Now Playing drew no card"
    assert float(card.property("borderWidth")) == theme_width
    assert float(card.property("cornerRadius")) > 0.0 and card.property("shadowEnabled") is True
    # The mode's own frame is untouched: a frameless shell draws no border, a card its own.
    frameless = get_visualizer_presentation_policy(mode).shell_policy is VisualizerShellPolicy.FRAMELESS
    root_border = float(scene.visualizer_surface.shell.property("cardBorderWidth"))
    assert root_border == record.border_width
    assert (root_border == 0.0) is (frameless or style == "hide_borders")


@pytest.mark.parametrize("frame_open,chrome_open", [(False, True), (True, False)])
def test_the_overlay_card_is_borderless_by_the_widget_themes_colour_not_the_frames(host, frame_open, chrome_open):
    """Side defect 19 Dec: whether the overlays' card draws a border follows the colour the record carries as the widget
    chrome, never the frame's own (the frame under Hide Borders is not that card). The two differ only here, in a
    hand-built record."""
    from dataclasses import replace

    from PySide6.QtQuick import QQuickItem

    from core.settings.surface_borders import BORDERLESS_RADIUS_SCALE
    from widgets.spotify_visualizer.render_state import freeze_render_fields

    def colour(opened):
        return (230, 234, 240, 255 if opened else 0)

    ordinary, record = _records("hide_borders")
    record = replace(record, shell_style=freeze_render_fields({**record.shell_style, "border_color": colour(frame_open)}),
                     overlay_chrome=freeze_render_fields({**record.overlay_chrome, "border_color": colour(chrome_open)}))
    _show(host, record)
    stage = host.scene._expanded_overlay_stage()
    card = stage.findChild(QQuickItem, "expandedOverlayPreset").findChild(QQuickItem, "expandedOverlayCard").property("item")
    widget_corner = float(ordinary.shell_style["corner_radius"])
    expected = widget_corner if chrome_open else widget_corner * BORDERLESS_RADIUS_SCALE
    assert float(card.property("cornerRadius")) == pytest.approx(expected)
    # And it is drawn with the colour it is judged by: the chrome's, never the frame's.
    assert card.property("borderColor").alpha() == (255 if chrome_open else 0)
