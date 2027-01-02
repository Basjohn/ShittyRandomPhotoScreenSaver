"""A real ``VisualizerSurface`` over stand-ins for its card and item, for tests of its rules without a window."""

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


def surface_over(shell: Any = None, item: Any = None, *, window: Any = None, **listeners: Any):
    """The surface as it is once ``attach`` has made ``shell`` and ``item``; ``listeners`` by their names."""

    from rendering.quick.visualizer.surface import VisualizerSurface

    names = ("shell_changed", "placed", "presented", "material_wanted")
    surface = VisualizerSurface(window=window or SimpleNamespace(devicePixelRatio=lambda: 1.0), parent_item=None,
                                engine=None, **{name: listeners.get(name, lambda *_told: None) for name in names})
    surface._shell, surface._item = shell, item
    return surface
