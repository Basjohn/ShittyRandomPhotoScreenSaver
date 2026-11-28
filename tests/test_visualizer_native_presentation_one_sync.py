"""A scene-fade publication reaches the native route as one sync: the record with the scene opacity it comes with.

On the native route an item update is the route's take, at once on the GUI thread. The scene used to hand the item the
new scene opacity first and the record after it, so the route took once in between: the new opacity against the old
record while the bridge held the snapshot published for the new one. The bridge refused it as a presentation mismatch,
so every publication of a fade-through (the expanded display's, a mode switch's) counted one false ``geom!``
(``viz_geometry_mismatches`` rose 0, 39, 75, 115 ... at each expanded-display toggle of the operator's Vulkan run).
"""
from __future__ import annotations

import pytest

from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
from tests._visualizer_presentation import resolve_presentation


class _Bridge:
    """The render bridge's take rule reduced to its presentation check: one slot, refused when the record differs."""

    def __init__(self) -> None:
        self.pending = None
        self.mismatches = 0

    def admit_at_sync(self) -> None:
        pass

    def take_for_render(self, *, required_presentation, **_identity):
        if self.pending is None:
            return None
        if self.pending != required_presentation:
            self.mismatches += 1
            return None
        taken, self.pending = self.pending, None
        return taken


class _Route:
    """A stand-in native route: each sync takes from the bridge under the item's record, as the real one does."""

    def __init__(self) -> None:
        self.syncs = []

    def sync(self, *, bridge, identity, presentation, authority, scene_opacity):
        self.syncs.append((presentation, scene_opacity))
        if bridge is not None:
            bridge.take_for_render(required_presentation=presentation)
        return False

    def unbind(self) -> None:
        pass


class _Shell:
    """The presentation root / loader: plain properties, ``sceneOpacity`` the QML binding (scene fade x reveal gate)."""

    def __init__(self) -> None:
        self.props = {"authoredSceneOpacity": 1.0}
        self.geometry = [0.0, 0.0, 0.0, 0.0]

    def property(self, name):
        if name == "sceneOpacity":
            return float(self.props["authoredSceneOpacity"])
        return self.props.get(name)

    def setProperty(self, name, value) -> None:
        self.props[name] = value

    def x(self):
        return self.geometry[0]

    def y(self):
        return self.geometry[1]

    def width(self):
        return self.geometry[2]

    def height(self):
        return self.geometry[3]

    def setX(self, v):
        self.geometry[0] = v

    def setY(self, v):
        self.geometry[1] = v

    def setWidth(self, v):
        self.geometry[2] = v

    def setHeight(self, v):
        self.geometry[3] = v


def _scene(item):
    from rendering.quick.scene_controller import QuickSceneController

    class _Scene:
        pass

    scene = _Scene()
    scene._visualizer_item = item
    scene._visualizer_loader = _Shell()
    scene._visualizer_root = _Shell()
    scene._scene_root = None
    scene._ensure_visualizer_items = lambda: item
    scene._project_visualizer_scene_opacity = (
        lambda: QuickSceneController._project_visualizer_scene_opacity(scene))
    scene._resolve_visualizer_framed_view = lambda presentation: None
    scene._color_from_style = lambda value: value
    scene._project_visualizer_normal_surface = lambda: None
    scene._on_surface_demand_changed = lambda: None
    scene.apply = lambda presentation: QuickSceneController._apply_visualizer_presentation_items(
        scene, presentation, active=True)
    return scene


@pytest.mark.qt
def test_a_scene_fade_publication_is_one_native_sync_and_no_geometry_mismatch(qt_app):
    from rendering.quick.visualizer.item import VisualizerRenderItem

    policy = get_visualizer_presentation_policy("spectrum")
    steady = resolve_presentation(policy=policy, display_size=(1920.0, 1080.0), scene_fade=1.0)
    faded = resolve_presentation(policy=policy, display_size=(1920.0, 1080.0), scene_fade=0.5)
    assert steady != faded

    item = VisualizerRenderItem()
    route = _Route()
    bridge = _Bridge()
    item.attach_native_route(route)
    item._bridge = bridge
    scene = _scene(item)
    scene.apply(steady)
    route.syncs.clear()

    # A fade-through publication: the snapshot is published for the faded record, then the record is committed.
    bridge.pending = faded
    scene.apply(faded)
    assert route.syncs == [(faded, 0.5)]
    assert bridge.mismatches == 0
    assert bridge.pending is None                      # taken at once, not held to a later sync

    # An opacity edge on an equal record (the startup reveal gate) still syncs once.
    route.syncs.clear()
    item.set_presentation(faded, scene_opacity=0.25)
    assert route.syncs == [(faded, 0.25)]
    route.syncs.clear()
    item.set_presentation(faded, scene_opacity=0.25)   # at rest nothing
    assert route.syncs == []
