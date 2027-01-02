"""A real ``VisualizerSurface`` over stand-ins for its card and item, for tests of its rules without a window; and the
real card with a display's controls over it, for tests of these without a display."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any


class RecordingShell:
    """A card that keeps what it is told and where it stands."""

    def __init__(self, **values: Any) -> None:
        self.values: dict[str, Any] = {"cardBackgroundColor": "#4c232323", **values}
        self.place = {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0}

    def property(self, name: str) -> Any:
        if name == "sceneOpacity":
            return float(self.values.get("authoredSceneOpacity", 1.0))
        return self.values.get(name)

    def setProperty(self, name: str, value: Any) -> bool:
        self.values[name] = value
        return True

    def x(self) -> float: return self.place["x"]
    def y(self) -> float: return self.place["y"]
    def width(self) -> float: return self.place["width"]
    def height(self) -> float: return self.place["height"]
    def setX(self, value: float) -> None: self.place["x"] = value
    def setY(self, value: float) -> None: self.place["y"] = value
    def setWidth(self, value: float) -> None: self.place["width"] = value
    def setHeight(self, value: float) -> None: self.place["height"] = value


def card_with_controls(engine: Any, parent_item: Any = None, **values: Any):
    """The card in ``parent_item`` and the controls a display lays over it, as DisplayScene.qml makes them, without the
    display. Each of ``values`` goes to the card if it has that property, else to the controls. These are the card's:
    they go with it."""

    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent
    from PySide6.QtQuick import QQuickItem

    from rendering.quick.bootstrap import quick_qml_root

    made = []
    for name, first in (("VisualizerPresentation.qml", {}), ("VisualizerCardControls.qml", None)):
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(quick_qml_root() / name)), engine)
        item = component.createWithInitialProperties({"shell": made[0]} if first is None else first)
        assert isinstance(item, QQuickItem), "\n".join(map(str, component.errors()))
        made.append(item)
    card, controls = made
    controls.setParent(card)
    if parent_item is not None:
        card.setParentItem(parent_item)
    for name, value in values.items():
        owner = card if card.metaObject().indexOfProperty(name) >= 0 else controls
        assert owner.setProperty(name, value), name
    return card, controls


def surface_over(shell: Any = None, item: Any = None, *, window: Any = None, **listeners: Any):
    """The surface as it is once ``attach`` has made ``shell`` and ``item``; ``listeners`` by their names."""

    from rendering.quick.visualizer.surface import VisualizerSurface

    names = ("shell_changed", "placed", "presented", "material_wanted", "left")
    surface = VisualizerSurface(window=window or SimpleNamespace(devicePixelRatio=lambda: 1.0), parent_item=None,
                                engine=None, **{name: listeners.get(name, lambda *_told: None) for name in names})
    surface._shell, surface._item = shell, item
    return surface
