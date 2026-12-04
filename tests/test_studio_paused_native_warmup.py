"""A paused Studio's native preview finishes its budgeted warm-up by itself (Voxel Sphere: 4 pipeline units, the core
builds them under a per-record budget and draws once they are whole).

A paused Studio publishes one frame; its logical frame says ``playing`` (the fixture's audio), so the core never asks for
another record itself. The viewport's after-rendering notice re-offers the held frame once per window frame that did
not draw it, and stops once it drew. Nothing shows a window.
"""
from __future__ import annotations

import pytest

from tests.test_studio_scene_theme_independence import _Presence, _Store

pytestmark = pytest.mark.usefixtures("native_core")

MODE = "sphere"


def _open(qt_app):
    from rendering.gl_error_policy import disable_per_call_gl_error_checking
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.studio.controller import StudioController
    from ui.studio.registry import create_adapter
    from ui.studio.surface import HiddenStudioSurface
    from ui.studio.theme import studio_theme
    disable_per_call_gl_error_checking()
    adapter = create_adapter(MODE)
    adapter.recorded_clips = lambda: ()
    surfaces = []

    def factory(controller):
        surfaces.append(HiddenStudioSurface(controller, size=(1600, 900), present_on_show=False))
        return surfaces[0]
    theme = get_active_settings_theme()
    controller = StudioController(adapter, _Store(MODE), _Presence(), factory,
                                  theme_provider=lambda: studio_theme(theme))
    assert controller.open()
    return controller, surfaces[0]


def test_a_paused_studio_becomes_live_without_a_seek_or_play_and_then_stops_asking(qt_app):
    controller, surface = _open(qt_app)
    try:
        viewport = surface.viewport
        pumps = 0
        for pumps in range(1, 400):
            surface.pump()
            if controller.bridge.viewportStatus == "live":
                break
        assert controller.bridge.viewportStatus == "live", controller.bridge.viewportError
        status = viewport.route.trace_composite.content_status()
        print(f"pumps_to_live={pumps} warm_pending={status.warm_pending} warm_records={status.warm_records} "
              f"reoffers={viewport.reoffers}")
        assert status.warm_pending == 0 and status.draws > 0
        assert viewport.reoffers > 0              # the warm-up needed records the core did not ask for
        asked = viewport.reoffers
        surface.pump(60)
        assert viewport.reoffers == asked         # once drawn, the viewport re-offers no more
    finally:
        controller.close()
