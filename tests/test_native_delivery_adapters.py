"""Canonical all-mode adapters and Spectrum's distinct item API; CPU seams only."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from tools.visualizer_replay import native_stream_player as player
from tools.visualizer_replay import native_stream_adapters as adapters


@pytest.mark.parametrize("mode", ["extruded_spectrum", "sphere", "shockwave_grid", "waveform_ribbon"])
def test_generic_adapter_binds_the_canonical_schema_and_installs_no_resource_factory(mode):
    from core.visualizer_engine.native_schema import schema_for_mode
    from rendering.quick.visualizer.native_route import _slot_bytes

    _module, base = player._harness(mode)
    assert base._schema() is schema_for_mode(mode)
    assert base.SLOT_BYTES == _slot_bytes(mode)
    # Waveform must use the ordinary one-render read method, rather than its texture-wait scene.
    assert base.Scene.__module__ == f"_delivery_{mode}"


def test_program_adapter_uses_delivered_variant_canonical_program_and_image_sizes_without_rebuilding(monkeypatch):
    from rendering.quick.visualizer import native_route

    builds, calls = [], []
    def build(variant):
        builds.append(variant)
        return {"passes": ["pass"], "targets": ["target"], "streams": ["stream"],
                "images": [SimpleNamespace(name="fog")], "unread": ["unused"]}
    monkeypatch.setitem(native_route.GENERIC_MODE_PROGRAM_VARIANTS, "waveform_ribbon", (None, build))
    item = SimpleNamespace(program=lambda *a, **k: calls.append(("program", a, k)),
                           settings=lambda v: calls.append(("settings", v)),
                           image_size=lambda *a: calls.append(("image", a)),
                           target_size=lambda *a: calls.append(("target", a)))
    base = adapters._generic("waveform_ribbon")
    entry = {"variant": [[0.2, 0.4, 0.7]], "settings": {"delivered": 12}, "sizes": {"fog": [3, 4, 5], "scene": [9, 7]}}
    base.program_item(item, entry, 1.0, True)
    base.program_item(item, dict(entry, settings={"delivered": 15}), 1.0, False)
    # (backdrop, VRS, whether the ribbons cast a shadow)
    assert builds == [((0.2, 0.4, 0.7), False, False)]   # a delivery from before the VRS toggle: full rate, no shadow
    base.program_item(item, dict(entry, variant=[[0.2, 0.4, 0.7], True]), 1.0, True)
    assert builds[-1] == ((0.2, 0.4, 0.7), True, False)  # one from before the key light keeps its toggle
    base.program_item(item, dict(entry, variant=[[0.2, 0.4, 0.7], False, True]), 1.0, True)
    assert builds[-1] == ((0.2, 0.4, 0.7), False, True)  # a current delivery keeps its shadow
    assert calls[0] == ("program", (["pass"], {"delivered": 12}),
                        {"targets": ["target"], "streams": ["stream"], "images": [SimpleNamespace(name="fog")],
                         "unread": ["unused"]})
    assert ("image", ("fog", (3, 4, 5))) in calls
    assert ("target", ("scene", (9, 7))) in calls
    assert ("settings", {"delivered": 15}) in calls


def test_spectrum_adapter_uses_real_present_raw_settings_and_compiled_stream_bind_without_generic_warm(monkeypatch):
    import spectrum_check as source

    calls = []
    composite = SimpleNamespace(set=lambda **v: calls.append(("composite", v)))
    item = SimpleNamespace(composite=composite, present_raw=lambda v: calls.append(("present_raw", v)),
                           settings=lambda v: calls.append(("settings", v)),
                           bind=lambda name, *, expect: calls.append(("bind", name, expect)))
    real_place = source.Scene.place
    class Scene:
        def __init__(self, core, engine, host):
            self.spectrum = item
        def place(self, card):
            return real_place(self, card)
        def read(self, card):
            calls.append(("read", card))
            return b"pixels"
        def close(self, app):
            calls.append(("close", app))
    namespace = SimpleNamespace(Scene=Scene, _card_for_item=source._card_for_item)
    scene = adapters.SpectrumScene(namespace, None, None, None)
    card = {"item_size": [22.0, 16.0], "oriented_size": [22.0, 16.0], "dpr": 1.5, "quarters": 0,
            "content_fade": 0.7, "item_from_window": [1, 0, 0, 0, 1, 0],
            "window_from_target": [1, 0, 0, 0, 1, 0], "target_size": [33, 24]}
    entry = {"card": card, "settings": {"actual": 29}}
    stream = SimpleNamespace(name="mapping", expect={"activation_id": 7})
    placed = scene.place(entry, 1.5, stream)
    scene.place(entry, 1.5, stream)
    adapters.prepare(scene)  # Must never attempt NativeMode's diagnostic setter on Spectrum.
    assert adapters.native_item(scene) is item
    assert [v[0] for v in calls].count("bind") == 1
    assert next(v for k, v, *tail in calls if k == "settings")["actual"] == 29
    assert next(v for k, v, *tail in calls if k == "settings")["uItemSize"] == (22.0, 16.0)
    assert all("settings" not in v[1] for v in calls if v[0] == "present_raw")
    assert scene.read(placed) == b"pixels"
    scene.close("app")
    assert calls[-1] == ("close", "app")
    assert adapters.warm_policy("spectrum") != adapters.warm_policy("oscilloscope")


def test_sphere_winding_uses_canonical_backend_owner_preserving_other_variant_values(monkeypatch):
    from rendering.native import sphere_program
    from rendering.quick.visualizer import native_route

    variants = []
    monkeypatch.setattr(sphere_program, "front_face", lambda: "ccw")
    monkeypatch.setitem(native_route.GENERIC_MODE_PROGRAM_VARIANTS, "sphere",
                        (None, lambda variant: variants.append(variant) or {"passes": [], "targets": [], "streams": []}))
    item = SimpleNamespace(program=lambda *a, **k: None)
    adapters.program_item("sphere", item, {"variant": [4, True, False, True, "cw"], "settings": {}}, True)
    assert variants == [(4, True, False, True, "ccw")]


@pytest.mark.parametrize("advance", [0, 1])
def test_draw_refusal_queries_resource_state_only_on_failure(advance):
    state = {"draws": 0, "queries": 0}
    def status():
        return SimpleNamespace(draws=state["draws"])
    def facts():
        state["queries"] += 1
        return {"waiting_kept": 1, "texture_jobs": {"pending": 2}, "error": "", "schema": "large irrelevant data"}
    class Scene:
        mode = SimpleNamespace(composite=SimpleNamespace(content_status=status), state=facts)
        def read(self, card):
            state["draws"] += advance
            return b"pixels"
    if advance:
        assert player.render_verified_input(Scene(), {}, None, 0, None) == b"pixels"
        assert state["queries"] == 0
    else:
        with pytest.raises(RuntimeError, match='native_state=.*"pending": 2') as refusal:
            player.render_verified_input(Scene(), {}, None, 0, None)
        assert state["queries"] == 1 and "large irrelevant data" not in str(refusal.value)
