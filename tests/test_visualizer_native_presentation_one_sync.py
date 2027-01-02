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
from tests._visualizer_surface_doubles import RecordingShell, surface_over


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
    surface = surface_over(RecordingShell(), item)
    surface.apply_presentation(steady)
    route.syncs.clear()

    # A fade-through publication: the snapshot is published for the faded record, then the record is committed.
    bridge.pending = faded
    surface.apply_presentation(faded)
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
