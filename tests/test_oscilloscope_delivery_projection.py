"""Expanded P projection uses the production presentation owners without changing L."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from tests.test_native_oscilloscope import _logical, _presentation
from tools.visualizer_replay import native_record_identity as identity


@pytest.mark.parametrize("display,quarters,dpr,style", [
    ("Trace", 0, 1.0, "default"), ("Ring", 1, 1.5, "borders_to_edge"),
    ("Phase", 2, 1.25, "hide_borders"),
])
def test_expanded_projection_uses_canonical_geometry_and_settings(display, quarters, dpr, style):
    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute, _ModeContent
    from rendering.quick.visualizer.implementations.oscilloscope import oscilloscope_settings_values
    from widgets.spotify_visualizer.presentation_geometry import resolve_expanded_visualizer_presentation
    from widgets.spotify_visualizer.render_state import compose_visualizer_render_snapshot

    ordinary = _presentation(dpr, content_rotation_quarters=quarters, border_width=4.0)
    logical = _logical(osc_display=display)
    drawn = compose_visualizer_render_snapshot(logical, replace(ordinary, content_fade=0.37), logical_revision=1)
    route = identity._route_class()(None, SimpleNamespace())
    route._identity = SimpleNamespace(mode_id="oscilloscope")
    route._content = SimpleNamespace(shown_card=lambda card, snapshot: _ModeContent.shown_card(None, card, snapshot))
    route.projection_context = (ordinary, drawn, None)
    mirror = identity.IdentityMirror(identity.MODES["oscilloscope"], None, switch_input=1, out=None)
    mirror.route = route
    mirror.delivery_presentation = {"display_pixels": [3840, 2160], "dpr": dpr, "style": style}
    canonical = {"drawn": True, "record": b"same", "card": {"original": True},
                 "settings": {"original": True}, "sizes": {}}
    projected = mirror._expanded_delivery(canonical)

    size = (3840 / dpr, 2160 / dpr)
    options = dict(display_size=size, dpr=dpr, display_style=style)
    committed = resolve_expanded_visualizer_presentation(ordinary, **options)
    expanded = replace(drawn, presentation=resolve_expanded_visualizer_presentation(drawn.presentation, **options))
    metrics = (size, (3840, 2160))
    geometry = composite_geometry(committed, quad_aligned=True, pixel_ratio=window_pixel_ratio(*metrics))
    full = NativeVisualizerRoute.card(route, committed, expanded, geometry, metrics)
    assert projected["card"] == _ModeContent.shown_card(None, full, expanded)
    assert projected["settings"] == oscilloscope_settings_values(logical, full["content_rect"], full["oriented_size"],
                                                                 dpr, expanded.presentation.uniform_visual_scale)
    assert projected["settings"]["uField"][2] > 640
    assert projected["record"] == canonical["record"] and canonical["card"] == {"original": True}
    assert canonical["settings"] == {"original": True}


def test_projection_refuses_missing_sync_context():
    mirror = identity.IdentityMirror(identity.MODES["oscilloscope"], None, switch_input=1, out=None)
    mirror.route = SimpleNamespace()
    mirror.delivery_presentation = {"display_pixels": [3840, 2160], "dpr": 1.0, "style": "default"}
    with pytest.raises(ValueError, match="sync context"):
        mirror._expanded_delivery({"drawn": True})


def test_expanded_projection_rebases_window_origin_with_faded_snapshot():
    from PySide6.QtCore import QPointF
    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute, _ModeContent, content_host_origin
    from widgets.spotify_visualizer.presentation_geometry import resolve_expanded_visualizer_presentation
    from widgets.spotify_visualizer.render_state import compose_visualizer_render_snapshot

    class Host:
        def __init__(self, origin):
            self.origin = origin

        def mapToScene(self, _point):
            return QPointF(*self.origin)

    dpr = 1.5
    ordinary = _presentation(dpr, content_rotation_quarters=1, border_width=4.0)
    drawn = compose_visualizer_render_snapshot(_logical(osc_display="Ring"),
                                               replace(ordinary, content_fade=0.37), logical_revision=7)
    offset = (32.0, 20.0)  # whole device pixels at this DPR
    ordinary_origin = content_host_origin(ordinary)
    route = identity._route_class()(None, Host(tuple(a + b for a, b in zip(ordinary_origin, offset))))
    route._identity = SimpleNamespace(mode_id="oscilloscope")
    route._content = SimpleNamespace(shown_card=lambda card, snapshot: _ModeContent.shown_card(None, card, snapshot))
    route.projection_context = (ordinary, drawn, None)
    mirror = identity.IdentityMirror(identity.MODES["oscilloscope"], None, switch_input=1, out=None)
    mirror.route = route
    mirror.delivery_presentation = {"display_pixels": [3840, 2160], "dpr": dpr, "style": "default"}
    projected = mirror._expanded_delivery({"drawn": True, "record": b"record"})

    size = (3840 / dpr, 2160 / dpr)
    options = dict(display_size=size, dpr=dpr, display_style="default")
    expanded = resolve_expanded_visualizer_presentation(ordinary, **options)
    expanded_drawn = replace(drawn, presentation=resolve_expanded_visualizer_presentation(drawn.presentation, **options))
    expanded_origin = content_host_origin(expanded)
    assert all(ordinary_origin) and all(expanded_origin) and ordinary_origin != expanded_origin
    expected_route = NativeVisualizerRoute(None, Host(tuple(a + b for a, b in zip(expanded_origin, offset))))
    metrics = (size, (3840, 2160))
    geometry = composite_geometry(expanded, quad_aligned=True, pixel_ratio=window_pixel_ratio(*metrics))
    expected = expected_route.card(expanded, expanded_drawn, geometry, metrics)
    assert projected["card"] == _ModeContent.shown_card(None, expected, expanded_drawn)
    wrong_route = NativeVisualizerRoute(None, Host(tuple(a + b for a, b in zip(ordinary_origin, offset))))
    wrong = wrong_route.card(expanded, expanded_drawn, geometry, metrics)
    assert projected["card"]["window_from_target"] != wrong["window_from_target"]
    assert route.projection_context[1] is drawn and drawn.presentation.content_fade == 0.37


def test_frame_hashes_canonical_values_and_delivers_only_projection(monkeypatch):
    mirror = identity.IdentityMirror(identity.MODES["oscilloscope"], None, switch_input=1, out=None)
    canonical = {"drawn": True, "record": b"canonical", "settings": {"field": "canonical"}}
    projected = {**canonical, "settings": {"field": "expanded"}}
    recorded, delivered = [], []
    mirror.delivery_presentation = {"kind": "expanded"}
    mirror.deliveries = SimpleNamespace(add=lambda index, value: delivered.append((index, value)))
    monkeypatch.setattr(mirror, "_native", lambda **kwargs: canonical)
    monkeypatch.setattr(mirror, "_expanded_delivery", lambda value: projected)
    monkeypatch.setattr(mirror.digests, "add", recorded.append)
    mirror.frame(0)
    assert recorded == [canonical] and delivered == [(0, projected)]


def test_expanded_delivery_header_and_unsupported_mode(tmp_path):
    import json
    spec = {"kind": "expanded", "display_pixels": [3840, 2160], "dpr": 1.0,
            "style": "default", "method": "oscilloscope_owner_v1"}
    stream = identity.DeliveryStream(tmp_path, "oscilloscope", presentation=spec)
    stream.close()
    assert json.loads((tmp_path / "deliveries.jsonl").read_text().splitlines()[0])["presentation"] == spec
    with pytest.raises(ValueError, match="requires Oscilloscope"):
        identity.run("bubble", deliveries=tmp_path, delivery_presentation={})
    with pytest.raises(ValueError, match="positive dpr"):
        identity.run("oscilloscope", deliveries=tmp_path,
                     delivery_presentation={"display_pixels": [3840, 2160], "dpr": True, "style": "default"})
