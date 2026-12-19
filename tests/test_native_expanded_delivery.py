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
    monkeypatch.setattr(capture, 'start_identity_backend', lambda *_a, **_k: 'vulkan')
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


def _reaches_identity_run(tmp_path, monkeypatch, **options):
    """``capture.run`` of an expanded delivery-only capture stopped at the owner: its script and the rig's options."""
    import tools.expanded_visualizer_evidence as evidence
    from tools.visualizer_replay import owner_worker_gate as gate

    clip = evidence.shipped_clip(1.0)
    seen: dict = {}

    class Reached(Exception):
        pass

    def identity_run(_mode, script, **kwargs):
        seen.update(script=script, options=kwargs)
        raise Reached

    monkeypatch.setattr(evidence, "load_recording", lambda *args: clip)
    monkeypatch.setattr(gate, "identity_run", identity_run)
    with pytest.raises(Reached):
        capture.run("bubble", recording="test_owned", delivery_only=True, deliveries=tmp_path / "d",
                    delivery_presentation=descriptor(), **options)
    return clip, seen


def test_an_expanded_capture_takes_a_preset_event_at_a_fixed_input_and_a_3d_section_and_a_fixture(tmp_path, monkeypatch):
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import reactivity_store as rs

    mode = "bubble"
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps({"mode": mode, "acceptance_fixture": {"tier": rs.tier(mode)},
                                   "snapshot": {"widgets": {"spotify_visualizer": parity.section_settings(mode, "a")}}}),
                       encoding="utf-8")
    clip, plain = _reaches_identity_run(tmp_path, monkeypatch)
    assert [kind for kind, _v in plain["script"]] == ["input"] * len(clip.frames)     # a store's inputs, untouched
    assert plain["options"].get("scene3d_section") is None
    start = clip.frames[0].timestamp_us
    at = next(i for i, f in enumerate(clip.frames) if f.timestamp_us - start >= 0.4e6)
    _clip, taken = _reaches_identity_run(tmp_path, monkeypatch, preset_at=0.4, scene3d={"some_feature": "On"},
                                         settings_file=fixture)
    script = taken["script"]
    assert [i for i, (kind, _v) in enumerate(script) if kind == "preset"] == [at]
    assert script[at] == ("preset", mode)
    assert [e for e in script if e[0] == "input"] == plain["script"]                  # nothing else moved
    assert taken["options"]["scene3d_section"] == {"some_feature": "On"}
    # the position follows the take's input times, not a count: a later time lands later, and past the end refuses
    _clip, later = _reaches_identity_run(tmp_path, monkeypatch, preset_at=0.8)
    assert [i for i, (kind, _v) in enumerate(later["script"]) if kind == "preset"][0] > at
    with pytest.raises(ValueError, match="past the end"):
        _reaches_identity_run(tmp_path, monkeypatch, preset_at=99.0)


@pytest.mark.parametrize("options", [
    {"acceptance": True}, {"response_only": True}, {"run_key": ":x"}, {"preset_at": float("nan")}, {"preset_at": -1.0},
])
def test_the_preset_event_and_the_3d_section_refuse_a_store_run_a_response_run_a_sentinel_and_a_bad_time(
        tmp_path, monkeypatch, options):
    from tools.visualizer_replay import owner_worker_gate as gate

    monkeypatch.setattr(gate, "identity_run", lambda *a, **k: pytest.fail("a refused run reached the owner"))
    call = dict(preset_at=0.4, scene3d={"some_feature": "On"})
    if options.get("response_only") or options.get("acceptance"):
        call.update(deliveries=None, delivery_only=False, delivery_presentation=None)
    else:
        call.update(deliveries=tmp_path / "d", delivery_only=True, delivery_presentation=descriptor())
    call.update(options)
    with pytest.raises(ValueError, match="--preset-at|--scene3d"):
        capture.run("bubble", recording="test_owned", **call)
    assert not (tmp_path / "d" / "deliveries.jsonl").exists()


def test_the_cli_takes_preset_at_with_an_expanded_delivery_only_capture(qt_app, tmp_path, monkeypatch):
    seen = {}
    started = []
    monkeypatch.setattr(capture, 'start_identity_backend', lambda *a, **k: started.append(a) or 'vulkan')

    def run(mode, **kwargs):
        seen.update(kwargs)
        return {'captured_inputs': 5, 'drawn_inputs': 1, 'undrawn_inputs': 4, 'route_failures': 0,
                'resource_failures': 0, 'complete': True, 'elapsed_s': 0.1}

    monkeypatch.setattr(capture, 'run', run)
    base = ['--mode', 'bubble', '--out', str(capture.ROOT / '.artifacts/scratch/packer_design/cli'),
            '--recording', 'test_owned', '--deliveries', str(tmp_path / 'delivery'), '--preset-at', '1.4',
            '--scene3d', 'some_feature=On']
    expanded = ['--delivery-only', '--presentation', 'expanded', '--display-pixels', '1200', '750', '--dpr', '1.5',
                '--display-style', 'hide_borders']
    assert capture.main(base + expanded) == 0
    assert seen['preset_at'] == 1.4 and seen['scene3d'] == {'some_feature': 'On'} and seen['delivery_only']
    assert len(started) == 1                     # the capture hosts the owner window: the core is up first, as in a plain run
    for refused in (["--store", "capture"], ["--response-only"]):
        with pytest.raises(SystemExit) as error:
            capture.main(base + refused)
        assert error.value.code == 2


def test_an_acceptance_presentation_still_carries_a_given_3d_sections_quality_features(monkeypatch):
    from types import SimpleNamespace as NS

    from core.settings import graphics_abilities
    from tools.visualizer_replay.owner_production_replay import _presentation_kwargs

    monkeypatch.setattr(graphics_abilities, "_run_abilities",            # a Vulkan run whose device has DLSS
                        lambda: frozenset((graphics_abilities.VULKAN, graphics_abilities.DLSS)))

    stub = NS(parameters=lambda model, mode: {"from_acceptance": mode})
    off = _presentation_kwargs(None, "extruded_bubble", acceptance_presentation=stub)
    on = _presentation_kwargs(None, "extruded_bubble", acceptance_presentation=stub,
                              scene3d={"extruded_bubble_render_method": "DLSS"})
    assert off == {"from_acceptance": "extruded_bubble"}                 # no section: a store's presentation, untouched
    assert on["from_acceptance"] == "extruded_bubble" and on.get("scene3d_render_method") == "DLSS"
