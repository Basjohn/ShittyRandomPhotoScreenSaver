"""``tools/expanded_visualizer_evidence.render_views`` draws Extruded Bubble through the native core (found 19 Dec).

With no engine worker nothing opens the drift arena, the route names no drift family and the native item drew near
black (lit 0.005-0.014). The tool runs Extruded Bubble inside ``owner_render_parity.in_process_drift_arena`` (one per
pass). This reads the stills the tool already renders through the core's hidden host (no extra grab of what the core
holds) from the frozen Extruded Bubble settings, never a preset.
"""
from __future__ import annotations

import logging

import pytest

REFUSALS = ("has no geometry arena", "owns the geometry arena", "drift serial went backwards", "native item fades out")

pytestmark = pytest.mark.qt

MODE = "extruded_bubble"
DISPLAY = (640, 360)
CAPTURE_AT = 150
#: The still's share of pixels over a dark threshold; the failed route's stills were near black (0.005-0.014).
LIT_AT_LEAST = 0.2


def test_an_extruded_bubble_still_from_render_views_is_lit(qt_app, native_core, caplog):
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from tools.expanded_visualizer_evidence import render_views, shipped_clip

    caplog.set_level(logging.INFO)
    result = render_views(shipped_clip(CAPTURE_AT / 60.0 + 2.0), logical=DISPLAY, dpr=1.0, capture_at=CAPTURE_AT,
                          mode=MODE, settings=frozen_visualizer_settings(MODE))
    for view in ("ordinary", "expanded"):
        assert result[view]["lit_fraction"] > LIT_AT_LEAST, (view, result[view]["lit_fraction"])
        assert result[view]["image"].size == tuple(result["device"])
    # Without the arena the route logged 72 of these in two passes: no arena, a second stream refused, the item faded out.
    refused = [m for m in caplog.messages if any(text in m for text in REFUSALS)]
    assert refused == []
