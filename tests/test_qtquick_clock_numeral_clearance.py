"""Analogue clock numerals keep one clearance from the ring (geometry only, no window, no grab).

Every Roman numeral is placed so its painted glyph box keeps the same gap from the ring that XII has; a wide numeral
(VIII, III, VII) must not reach back onto the ring. The face's ink radius must also cover the farthest painted
corner of every numeral and its drop shadow. All gates are relations between the numerals of one face.
"""
from __future__ import annotations

import math
from datetime import datetime

import pytest
from PySide6.QtCore import QObject, QPointF
from PySide6.QtGui import QFontMetricsF
from PySide6.QtQml import QQmlProperty
from PySide6.QtQuick import QQuickItem

from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.widgets.clock import RetainedClockPresentation
from rendering.quick.widgets.host import OverlayWidgetGeometry
from tests.test_qtquick_clock_presentation import (
    _FakeTicker, _clock_config, _create_host, _find_visual_item, _model)

pytestmark = pytest.mark.usefixtures("qt_app")

TOLERANCE = 1.0  # device-independent px: XII and VI differ by the glyph's own asymmetry inside its line box


def numeral_geometry(item: QQuickItem) -> dict:
    """Ring and every numeral's painted box, in scene coordinates (shared with the capture scratch scripts)."""
    ring = _find_visual_item(item, "clockAnalogueRing")
    face = _find_visual_item(item, "clockAnalogueFace")
    centre = ring.mapToScene(QPointF(ring.width() / 2.0, ring.height() / 2.0))
    boxes = []
    for index in range(12):
        text = _find_visual_item(item, f"clockAnalogueNumeralVisible{index}")
        metrics = QFontMetricsF(text.property("font"))
        tight = metrics.tightBoundingRect(text.property("text"))
        top_left = text.mapToScene(QPointF(tight.x(), metrics.ascent() + tight.y()))
        boxes.append((top_left.x(), top_left.y(), top_left.x() + tight.width(), top_left.y() + tight.height()))
    shadow = _find_visual_item(item, "clockAnalogueNumeralMainShadow0")
    return {
        "centre": (centre.x(), centre.y()),
        "ring_outer": ring.width() / 2.0 + float(QQmlProperty(ring, "border.width").read()) / 2.0,
        "boxes": boxes,
        "ink_radius": float(face.property("faceInkRadius")),
        "shadow": (float(shadow.x()), float(shadow.y())),
    }


def box_gap(box, centre, ring_outer: float) -> float:
    """Distance from the ring's outer edge to the nearest point of a painted box (negative: overlap)."""
    x0, y0, x1, y1 = box
    dx = max(x0 - centre[0], 0.0, centre[0] - x1)
    dy = max(y0 - centre[1], 0.0, centre[1] - y1)
    return math.hypot(dx, dy) - ring_outer


def far_corner(box, centre) -> float:
    x0, y0, x1, y1 = box
    return math.hypot(max(abs(x0 - centre[0]), abs(x1 - centre[0])), max(abs(y0 - centre[1]), abs(y1 - centre[1])))


def build(font_size: int, show_background: bool, x: float = 100.0, y: float = 80.0):
    owner = QObject()
    factory = QuickSceneFactory()
    context, root, host = _create_host(factory, owner)
    ticker = _FakeTicker()
    now_box = [datetime(2026, 8, 25, 10, 10, 0)]
    config = _clock_config(display_mode="analog", font_size=font_size, show_background=show_background)
    model = _model(now_box, ticker, config=config)
    width = max(160.0, font_size * 4.5)
    presentation = RetainedClockPresentation(
        host=host, model=model, geometry=OverlayWidgetGeometry(x, y, width, width * 1.3),
        display_bounds=OverlayWidgetGeometry(0.0, 0.0, 1920.0, 1080.0), display_identity="screen:a")
    return presentation, (owner, factory, context, root, host)


@pytest.mark.parametrize("font_size", [24, 48, 120])
@pytest.mark.parametrize("show_background", [False, True])
def test_every_numeral_keeps_xiis_gap_from_the_ring_and_none_touches_it(qt_app, font_size, show_background):
    presentation, (owner, factory, context, root, host) = build(font_size, show_background)
    try:
        qt_app.processEvents()
        geo = numeral_geometry(presentation.item)
        gaps = [box_gap(box, geo["centre"], geo["ring_outer"]) for box in geo["boxes"]]
        for index, gap in enumerate(gaps):
            assert gap > 0.0, f"numeral {index} touches the ring (gap {gap:.2f})"
            assert abs(gap - gaps[0]) <= TOLERANCE, f"numeral {index} gap {gap:.2f} vs XII {gaps[0]:.2f}: {gaps}"
    finally:
        host.retire_all()
        root.setParentItem(None)
        root.setParent(None)
        root.deleteLater()
        context.deleteLater()
        factory.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()


@pytest.mark.parametrize("font_size", [24, 48, 120])
def test_face_ink_radius_covers_every_numeral_and_its_shadow(qt_app, font_size):
    presentation, (owner, factory, context, root, host) = build(font_size, True)
    try:
        qt_app.processEvents()
        geo = numeral_geometry(presentation.item)
        sx, sy = geo["shadow"]
        for index, (x0, y0, x1, y1) in enumerate(geo["boxes"]):
            for box in ((x0, y0, x1, y1), (x0 + sx, y0 + sy, x1 + sx, y1 + sy)):  # the glyph and its drop shadow
                reach = far_corner(box, geo["centre"])
                assert geo["ink_radius"] + 0.5 >= reach, (
                    f"numeral {index} reaches {reach:.2f} past the ink radius {geo['ink_radius']:.2f}")
    finally:
        host.retire_all()
        root.setParentItem(None)
        root.setParent(None)
        root.deleteLater()
        context.deleteLater()
        factory.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()


def _scene_rect(item: QQuickItem):
    a = item.mapToScene(QPointF(0.0, 0.0))
    b = item.mapToScene(QPointF(item.width(), item.height()))
    return min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y())


def _overflow(box, rect) -> float:
    return max(rect[0] - box[0], rect[1] - box[1], box[2] - rect[2], box[3] - rect[3], 0.0)


@pytest.mark.parametrize("font_size", [8, 24, 36, 48, 120])
@pytest.mark.parametrize("show_background", [False, True])
def test_numeral_ink_is_never_clipped_and_stays_inside_the_faces_containment(qt_app, font_size, show_background):
    """The clock Edit-box concern, measured (7 Dec): at small sizes the face's Edit target is clamped to the face side,
    so numeral ink (with its shadow) reaches up to about 8 px past that selection box. That is not clipping: every
    glyph and shadow stays inside the clipping ancestor, the card and the role's containment item (``analogueFace``,
    which Arrange contains). The selection box is not a clipping item."""
    presentation, (owner, factory, context, root, host) = build(font_size, show_background)
    try:
        qt_app.processEvents()
        geo = numeral_geometry(presentation.item)
        sx, sy = geo["shadow"]
        ink = [box for (x0, y0, x1, y1) in geo["boxes"]
               for box in ((x0, y0, x1, y1), (x0 + sx, y0 + sy, x1 + sx, y1 + sy))]
        bounds = [_scene_rect(presentation.item), _scene_rect(_find_visual_item(presentation.item, "clockAnalogueFace"))]
        for index in range(12):
            node = _find_visual_item(presentation.item, f"clockAnalogueNumeralVisible{index}").parentItem()
            while node is not None:
                if node.clip():
                    bounds.append(_scene_rect(node))
                node = node.parentItem()
        assert len(bounds) > 2                                      # a clipping ancestor exists and was measured
        assert max(_overflow(box, rect) for box in ink for rect in bounds) <= 0.5
    finally:
        host.retire_all()
        root.setParentItem(None)
        root.setParent(None)
        root.deleteLater()
        context.deleteLater()
        factory.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()
