"""A window edge's owner is freed when the owner lets go (about 35 MB of RSS per Settings round trip, 5 Dec 2026).

``_WindowEdge`` (``rendering/quick/visualizer/native_route.py``) queues one window signal to the GUI thread through a
QObject receiver. The receiver's class used to be made inside ``_edge_receiver`` with the callback in its closure, a new
Shiboken type per edge: Shiboken keeps every such type for the process's life, and the type's closure kept the edge, the
edge's callback, and through it the retired display generation's items (the Background item holds the 4K image it
presented). A collection could never free them. The receiver's class is now one module-level class and the callback
lives on the instance, so the whole graph is ordinary cyclic garbage.

Structural only: weakrefs on the owners, never a size.
"""
from __future__ import annotations

import gc
import weakref

from PySide6.QtCore import QObject, Signal

from rendering.quick.visualizer.native_route import _WindowEdge

GENERATIONS = 3


class _Window(QObject):
    afterRendering = Signal()


class _Owner:
    """What a display generation's item is to its edge: a bound method of it is the edge's callback."""

    def __init__(self) -> None:
        self.payload = bytes(1 << 20)
        self.edge = _WindowEdge("afterRendering", self.fired)
        self.calls = 0

    def fired(self) -> None:
        self.calls += 1


def test_edge_owner_is_collectable_once_the_owner_lets_go():
    gc.collect()
    gc.disable()
    try:
        window = _Window()
        refs = []
        for _ in range(GENERATIONS):
            owner = _Owner()
            owner.edge.arm(window)           # armed, then fired or disarmed as the item's retirement leaves it
            owner.edge.disarm()
            owner.edge.arm(window)
            refs.append(weakref.ref(owner))
            del owner
        gc.collect()
        alive = sum(1 for ref in refs if ref() is not None)
        assert alive == 0, f"{alive} of {GENERATIONS} retired edge owners are still alive after a full collection"
    finally:
        gc.enable()
