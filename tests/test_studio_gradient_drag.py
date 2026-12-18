"""A gradient node in the Studio follows the pointer both ways through real drags on the strip (operator, 18 Dec: a
block moved right but not left)."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtQuick import QQuickItem

from tests.test_studio_content_rotation import studio  # noqa: F401  (the shared hidden Studio)

pytestmark = pytest.mark.usefixtures("native_core")


def _send(surface, kind, point, buttons):
    QCoreApplication.sendEvent(surface.window, QMouseEvent(kind, point, point, Qt.MouseButton.LeftButton, buttons,
                                                           Qt.KeyboardModifier.NoModifier))
    QCoreApplication.processEvents()
    surface.pump()


def _drag(surface, item, dx, steps=8):
    start = item.mapToScene(QPointF(item.width() / 2., item.height() / 2.))
    _send(surface, QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton)
    for k in range(1, steps + 1):
        _send(surface, QEvent.Type.MouseMove, start + QPointF(dx * k / steps, 0.), Qt.MouseButton.LeftButton)
    end = start + QPointF(dx, 0.)
    _send(surface, QEvent.Type.MouseButtonRelease, end, Qt.MouseButton.NoButton)
    return end


def _items(item):
    """Every item under ``item`` in the visual tree (list views parent their delegates there, not as QObjects)."""
    for child in item.childItems():
        yield child
        yield from _items(child)


def _named(surface, name):
    return [i for i in _items(surface.host.root) if i.objectName() == name and i.isVisible()]


def _gradient_row(controller, surface):
    for workspace in controller.bridge.workspaces:
        controller.bridge.setWorkspace(workspace["id"])
        surface.pump(2)
        for group in _named(surface, "inspectorGroup"):
            if not group.property("open"):
                group.setProperty("open", True)                      # as its header's click does
        surface.pump(2)
        rows = _named(surface, "gradientRow")
        if rows:
            return rows[0]
    pytest.skip("no gradient row in this mode's workspaces")


def _middle_node(row):
    nodes = sorted((n for n in _items(row) if n.property("activeFocusOnTab") and n.width() == 14),
                   key=lambda n: n.x())
    assert len(nodes) >= 3, "a gradient with a node between two others"
    return nodes, len(nodes) // 2


@pytest.mark.parametrize("dx", [-30.0, 30.0])
def test_a_gradient_node_follows_the_pointer_both_ways(studio, dx):  # noqa: F811
    controller, surface, _draws = studio("waveform_ribbon")
    controller.session.subscribe(controller._on_session_changed)          # as the production open() wires it
    row = _gradient_row(controller, surface)
    nodes, middle = _middle_node(row)
    before = nodes[middle].mapToScene(QPointF(7., 15.)).x()
    end = _drag(surface, nodes[middle], dx)
    nodes, _ = _middle_node(row)
    after = sorted(n.mapToScene(QPointF(7., 15.)).x() for n in nodes)[middle]
    assert after == pytest.approx(end.x(), abs=1.5), (before, after, end.x())
