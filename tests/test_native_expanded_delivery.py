"""CPU-only expanded-owner diagnostics: real production world edge and bounded recorder/selection controls."""
from __future__ import annotations

import contextlib
import itertools
import json
import math
from types import SimpleNamespace

import pytest

from tools.visualizer_replay import native_record_identity as capture
from tools.visualizer_replay.virtual_display import METHOD, VirtualDisplay, normalize


def descriptor(**changes):
    return normalize({"display_pixels": [1200, 750], "dpr": 1.5, "style": "hide_borders", **changes})


@pytest.mark.parametrize("changes", [
    {"display_pixels": [True, 100]}, {"display_pixels": [0, 100]}, {"display_pixels": [100.5, 100]},
    {"dpr": True}, {"dpr": float("nan")}, {"dpr": float("inf")}, {"dpr": 0}, {"dpr": 1e-320},
    {"dpr": 10 ** 1000}, {"style": "unknown"},
    {"display_pixels": [101, 100], "dpr": 2},
])
def test_virtual_display_refuses_malformed_or_non_roundtripping_facts(changes):
    with pytest.raises(ValueError):
        descriptor(**changes)


def test_descriptor_records_requested_and_exact_normalized_geometry_without_admitting_modes():
    value = descriptor(display_pixels=[2560, 1440])
    assert value["method"] == METHOD
    assert value["display_logical"] == [1707, 960]
    assert value["visible_logical"] == [2560 / 1.5, 960]
    assert normalize(value) == value
    from tools.visualizer_replay.reactivity_store import P_PRESENTATIONS

    admitted = dict(P_PRESENTATIONS)
    for mode in ("bubble", "spectrum", "extruded_bubble"):
        assert capture.normalize_delivery_presentation(mode, value) == value
    assert P_PRESENTATIONS == admitted
    with pytest.raises(ValueError, match="not canonical"):
        normalize({**value, "display_logical": [1706, 960]})
    with pytest.raises(ValueError):
        capture.normalize_delivery_presentation("bubble", {**value, "method": "unknown"})


def test_virtual_display_install_uses_one_scene_rect_and_refuses_later_hardware_identity(qt_app):
    from PySide6.QtCore import QSize
    from rendering.quick.scene_controller import QuickSceneController
    from rendering.quick.state import QuickDisplayIdentity
    from tools.visualizer_replay.owner_production_replay import _Host

    identity = QuickDisplayIdentity(0, 7, "operator", "operator", "", "", "", (99, 8, 640, 480),
                                    (99, 8, 640, 480), 2.75, 60.0)
    scene = SimpleNamespace(_published_scene_rect=lambda: None, _sync_root_geometry=lambda: None)
    scene.visible_display_size = lambda: QuickSceneController.visible_display_size(scene)
    runtime = SimpleNamespace(display_identity=identity, scene_controller=scene,
                              window=SimpleNamespace(resize=lambda *args: None))
    runtime._on_display_identity_changed = lambda value: setattr(runtime, "display_identity", value)
    runtime.get_target_size = lambda: QSize(*(round(v * runtime.display_identity.device_pixel_ratio)
                                              for v in runtime.display_identity.geometry[2:]))
    display = VirtualDisplay.from_descriptor(descriptor(display_pixels=[2560, 1440]))
    with contextlib.ExitStack() as stack:
        display.install(runtime, stack)
        assert scene.visible_display_size() == display.visible
        bounds = _Host(runtime, display_bounds=display.visible).display_bounds()
        assert (bounds.width, bounds.height) == display.visible
        display.check(runtime)
        runtime.display_identity = identity
        with pytest.raises(RuntimeError, match="facts changed"):
            display.check(runtime)
    assert scene._published_scene_rect() is None


def test_delivery_only_preserves_undrawn_prefix_resource_order_epochs_and_arena_without_l(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("delivery-only invoked an L packer/digest")

    monkeypatch.setattr(capture, "NativeBlocks", forbidden)
    monkeypatch.setattr(capture, "NativeDigests", forbidden)
    mirror = capture.IdentityMirror(capture.MODES["extruded_bubble"], None, switch_input=4, out=None,
                                    delivery_only=True, virtual_display=SimpleNamespace(check=lambda _r: None))
    mirror.deliveries = capture.DeliveryStream(tmp_path, "extruded_bubble", arena={"test": "layout"})
    item = capture._Item(mirror._record_resource)
    item.program()
    item.remove_mesh("gone-before-first-draw")
    mirror.deliveries.write(0, 0, (1, 2), b"undrawn-arena")
    natives = iter([{"drawn": False, "programs": {"1": 1}},
                    {"drawn": False, "programs": {"1": 2}},
                    {"drawn": True, "programs": {"1": 2}, "resource_owner": 1, "record": b"actual",
                     "settings": {"x": 3}, "card": {"target_size": [2, 2]}}])
    monkeypatch.setattr(mirror, "_native", lambda **kwargs: next(natives))
    for index in range(3):
        mirror.frame(index)
    with pytest.raises(RuntimeError, match="contiguous"):
        mirror.frame(4)
    mirror.deliveries.close()
    header, *rows = [json.loads(line) for line in (tmp_path / "deliveries.jsonl").read_text().splitlines()]
    assert header["keep"] is None
    assert [(r["input"], r["drawn"]) for r in rows] == [(0, False), (1, False), (2, True)]
    assert rows[0]["resources"][0]["op"] == "remove_mesh"
    assert rows[0]["programs"] == {"1": 1} and rows[1]["programs"] == {"1": 2}
    assert rows[0]["geometry"][0][3:] == [0, len(b"undrawn-arena")]
    assert (tmp_path / "geometry.bin").read_bytes() == b"undrawn-arena"
    assert (tmp_path / "records.bin").read_bytes() == b"actual"
    assert mirror.summary()["captured_inputs"] == 3
    assert mirror.summary()["drawn_inputs"] == 1


@pytest.mark.qt
@pytest.mark.parametrize('end_input', [None, 5])
def test_bubble_real_owner_expands_before_seed_and_first_tick_without_l_work_and_preserves_ordinary(
        qt_app, tmp_path, monkeypatch, end_input):
    import tools.expanded_visualizer_evidence as evidence
    import rendering.native.mode as mode_api
    from rendering.quick.window import QuickDisplayWindow
    from tools.visualizer_replay import owner_production_replay, owner_worker_gate as gate
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController

    clip = evidence.shipped_clip(0.2)
    monkeypatch.setattr(evidence, "load_recording", lambda name, seconds: clip)
    ordinary_before = capture.run("bubble", recording="test_owned", seconds=0.2, acceptance=True)
    seen = {"ticks": 0}
    real_tick = gate.OwnerRig.tick_in_process
    real_seed = VisualizerRuntimeController.seed_mode_generators
    real_host = owner_production_replay._Host
    real_attach = capture.IdentityMirror.attach
    requested = descriptor(display_pixels=[1200, 600])

    def host(runtime, **kwargs):
        unit = real_host(runtime, **kwargs)
        bounds = unit.display_bounds()
        seen["host"] = (bounds.width, bounds.height)
        return unit

    def seed(controller, value):
        assert controller.logical_world_is_display_wide
        seen["seed_world"] = controller.logical_world_extent
        seen["ordinary_world"] = controller.presentation_viewport_extent
        return real_seed(controller, value)

    def tick(rig, feature, stream):
        assert rig.owner.controller.logical_world_is_display_wide
        assert rig.owner.controller.logical_world_extent == seen["seed_world"]
        seen["ticks"] += 1
        return real_tick(rig, feature, stream)

    def attach(mirror, runtime):
        real_attach(mirror, runtime)
        seen["metrics"] = mirror.route.metrics
        seen["identity"] = runtime.display_identity
        seen["scene"] = runtime.scene_controller.visible_display_size()

    def forbidden(*args, **kwargs):
        raise AssertionError("P delivery invoked an L serializer/packer/digest")

    with monkeypatch.context() as patch:
        patch.setattr(owner_production_replay, "_Host", host)
        patch.setattr(QuickDisplayWindow, "devicePixelRatio", lambda _window: 2.75)
        patch.setattr(VisualizerRuntimeController, "seed_mode_generators", seed)
        patch.setattr(gate.OwnerRig, "tick_in_process", tick)
        patch.setattr(capture.IdentityMirror, "attach", attach)
        for name in ("NativeBlocks", "NativeDigests"):
            patch.setattr(capture, name, forbidden)
        patch.setattr(mode_api, "_card", forbidden)
        patch.setattr(mode_api, "_settings", forbidden)
        patch.setattr(evidence, "frame_digest", forbidden)
        expanded = capture.run("bubble", recording="test_owned", seconds=0.2, delivery_only=True,
                               deliveries=tmp_path / "delivery", delivery_presentation=requested,
                               capture_end_input=end_input)
    ordinary_after = capture.run("bubble", recording="test_owned", seconds=0.2, acceptance=True)
    assert ordinary_before["digests"] == ordinary_after["digests"]
    assert expanded["complete"] and "digests" not in expanded and "L" not in expanded
    expected_count = len(clip.frames) if end_input is None else end_input
    assert seen["ticks"] == expanded["captured_inputs"] == expected_count
    assert seen["metrics"] == ((800.0, 400.0), (1200, 600))
    assert seen["host"] == seen["scene"] == seen["metrics"][0]
    assert seen["identity"].geometry == (0, 0, 800, 400)
    assert seen["identity"].device_pixel_ratio == 1.5
    # Production grows the world's long axis, preserving its short axis; pixel dimensions are a separate scale.
    world, ordinary = seen["seed_world"], seen["ordinary_world"]
    assert world[0] > ordinary[0] and world[1] == ordinary[1]
    assert math.isclose(world[0] / world[1], seen["scene"][0] / seen["scene"][1])
    header, *rows = [json.loads(line) for line in (tmp_path / "delivery/deliveries.jsonl").read_text().splitlines()]
    assert [r["input"] for r in rows] == list(range(expected_count))
    from dataclasses import replace
    assert header["presentation"] == requested
    assert header["capture"]["input_clip_sha256"] == replace(clip, frames=clip.frames[:expected_count]).sha256()


@pytest.mark.parametrize("outcome", ["success", "refusal", "close_failure"])
def test_expanded_run_restores_global_eb_revision_owner_on_success_and_failure(monkeypatch, outcome):
    from tools.visualizer_replay import owner_worker_gate as gate
    from widgets.spotify_visualizer import extruded_bubble_drift_log as drift

    saved = itertools.count(200)
    monkeypatch.setattr(drift, "_REVISIONS", saved)
    seen = []

    class Rig:
        worker = False

        def __init__(self, *args, **kwargs):
            pass

        def build(self):
            seen.append(next(drift._REVISIONS))
            return SimpleNamespace(
                controller=SimpleNamespace(seed_mode_generators=lambda _seed: None, playing=True,
                                           mode_id="extruded_bubble"),
                set_expanded_display_style=lambda _style: None, _mode_transition_phase="idle",
                sync_present=lambda: None, set_expanded_display=lambda *args, **kwargs: outcome != "refusal")

        def tick_in_process(self, feature, stream):
            seen.append(next(drift._REVISIONS))

        def settle(self):
            pass

        def close(self):
            if outcome == "close_failure":
                raise RuntimeError("test close failure")

    monkeypatch.setattr(gate, "OwnerRig", Rig)
    monkeypatch.setattr(gate, "watch_transition_deadlines", lambda _owner: [])
    monkeypatch.setattr(gate, "record_failure", lambda _rig: None)
    for _ in range(2):
        with (contextlib.nullcontext() if outcome == "success" else pytest.raises(RuntimeError)):
            gate.identity_run("extruded_bubble", [("input", SimpleNamespace(playing=True, timestamp_us=0))], worker=False,
                              virtual_display=SimpleNamespace(style="default"), collect_logical=False)
        assert drift._REVISIONS is saved
    assert seen == ([1, 1] if outcome == "refusal" else [1, 2, 1, 2]) and next(saved) == 200


@pytest.mark.parametrize("extra", [
    [], ["--store", "capture"], ["--control", "drop@1"], ["--variant", "b"], ["--placement", "odd"],
    ["--start-input", "2", "--end-input", "3"], ["--no-blocks"], ["--layers", "P"], ["--apis", "opengl"],
    ["--capture-end-input", "0"],
])
def test_delivery_only_refuses_missing_or_contradictory_selection_before_replay(tmp_path, monkeypatch, extra):
    monkeypatch.setattr(capture, "run", lambda *args, **kwargs: pytest.fail("invalid selection reached replay"))
    args = ["--mode", "bubble", "--out", str(capture.ROOT / '.artifacts/scratch/packer_design/cli'), "--delivery-only"]
    if extra:
        args += ["--recording", "test_owned", "--deliveries", str(tmp_path / "delivery"), "--presentation", "expanded",
                 "--display-pixels", "1200", "750", "--dpr", "1.5", "--display-style", "hide_borders", *extra]
    with pytest.raises(SystemExit) as error:
        capture.main(args)
    assert error.value.code == 2


def test_display_options_cannot_be_silently_ignored_in_l(tmp_path):
    with pytest.raises(SystemExit) as error:
        capture.main(["--mode", "bubble", "--out", str(capture.ROOT / '.artifacts/scratch/packer_design/cli'),
                      "--dpr", "1.5"])
    assert error.value.code == 2


def test_capture_end_requires_enough_original_inputs_before_owner_is_built(tmp_path, monkeypatch):
    import tools.expanded_visualizer_evidence as evidence
    from tools.visualizer_replay import owner_worker_gate as gate

    clip = evidence.shipped_clip(0.05)
    monkeypatch.setattr(evidence, 'load_recording', lambda *args: clip)
    monkeypatch.setattr(gate, 'identity_run', lambda *a, **k: pytest.fail('short prefix reached owner'))
    with pytest.raises(ValueError, match='shorter'):
        capture.run('bubble', recording='test_owned', delivery_only=True, deliveries=tmp_path,
                    delivery_presentation=descriptor(), capture_end_input=len(clip.frames) + 1)


def test_cli_passes_explicit_capture_end_without_hash_window(qt_app, tmp_path, monkeypatch):
    def run(mode, **kwargs):
        assert mode == 'bubble' and kwargs['delivery_only'] and kwargs['capture_end_input'] == 5
        assert kwargs['window'] is None and kwargs['module_dir'] is None
        return {'captured_inputs': 5, 'drawn_inputs': 1, 'undrawn_inputs': 4, 'route_failures': 0,
                'resource_failures': 0, 'complete': True, 'elapsed_s': 0.1}

    monkeypatch.setattr(capture, 'run', run)
    assert capture.main(['--mode', 'bubble', '--out', str(capture.ROOT / '.artifacts/scratch/packer_design/cli'),
        '--recording', 'test_owned',
        '--deliveries', str(tmp_path / 'delivery'), '--delivery-only', '--presentation', 'expanded',
        '--display-pixels', '1200', '750', '--dpr', '1.5', '--display-style', 'hide_borders',
        '--capture-end-input', '5']) == 0
