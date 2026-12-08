"""Warm GPU history and capture-oracle guards, without a GPU or product settings mutation."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from tools.visualizer_replay import native_stream_player as player
from tools.visualizer_replay import reactivity_store as rs


def test_window_readback_preserves_continuous_gpu_history_and_detects_a_cold_start():
    class HistoryHost:
        def __init__(self):
            self.history = 0
            self.renders = 0
            self.transfers = 0

        def frames(self, count):
            for _ in range(count):
                self.history = self.history * 2 + 1
                self.renders += 1

        def read(self, _card):
            self.frames(1)
            self.transfers += 1
            return np.array([self.history])

    continuous = HistoryHost()
    full = [player.render_input(continuous, {}, continuous, index, None) for index in range(6)]
    warm = HistoryHost()
    sampled = [player.render_input(warm, {}, warm, index, (3, 6)) for index in range(6)]
    assert sampled[:3] == [None] * 3
    assert np.array_equal(sampled[3:], full[3:])
    assert warm.renders == continuous.renders == 6 and warm.transfers == 3 and continuous.transfers == 6
    # Negative control: cutting the deliveries at the challenge loses renderer history.
    cold = HistoryHost()
    cold_frames = [player.render_input(cold, {}, cold, index, (3, 6)) for index in range(3, 6)]
    assert not np.array_equal(cold_frames, full[3:])


@pytest.mark.parametrize("advance", [0, 1, 2])
def test_verified_render_requires_one_native_draw_without_extra_frames(advance):
    state = {"draws": 4, "renders": 0}
    composite = SimpleNamespace(content_status=lambda: SimpleNamespace(draws=state["draws"]))
    class Scene:
        mode = SimpleNamespace(composite=composite)
        def read(self, _card):
            state["renders"] += 1
            state["draws"] += advance
            return b"pixels"
    if advance == 1:
        assert player.render_verified_input(Scene(), {}, None, 7, None) == b"pixels"
    else:
        with pytest.raises(RuntimeError, match="exactly once at input 7"):
            player.render_verified_input(Scene(), {}, None, 7, None)
    assert state["renders"] == 1


def test_expanded_descriptor_rejects_rescaling_and_malformed_values():
    from tools.visualizer_replay.virtual_display import normalize
    descriptor = normalize({"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"})
    header = {"mode": "oscilloscope", "presentation": descriptor}
    assert player.delivery_presentation(header, "card") == descriptor
    with pytest.raises(ValueError, match="scale card"):
        player.delivery_presentation(header, "4k")
    with pytest.raises(ValueError, match="regenerate"):
        player.delivery_presentation({"mode": "oscilloscope", "presentation": {"display_pixels": [1, 2],
                                     "dpr": 1.0, "style": "default"}}, "card")
    with pytest.raises(ValueError, match="regenerate"):
        player.delivery_presentation({"mode": "oscilloscope", "presentation": {
            "kind": "expanded", "method": "oscilloscope_owner_v1", "display_pixels": [3840, 2160],
            "dpr": 1.5, "style": "default"}}, "card")


def test_cost_rejects_double_scale_before_native_work(monkeypatch, tmp_path):
    from tools.visualizer_replay import native_stream_cost

    from tools.visualizer_replay.virtual_display import normalize
    descriptor = normalize({"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"})
    monkeypatch.setattr(player, "read_deliveries", lambda _: (
        {"mode": "oscilloscope", "presentation": descriptor}, [], tmp_path / "records.bin"))
    args = SimpleNamespace(deliveries=tmp_path, api="vulkan", scale="4k")
    with pytest.raises(ValueError, match="scale card"):
        native_stream_cost.run(args)


def test_readback_requires_the_complete_prefix_and_a_drawn_window():
    args = SimpleNamespace(readback_start_input=2, readback_end_input=4, windows=None)
    rows = [{"input": i, "drawn": True} for i in range(4)]
    assert player.readback_window(args, rows) == (2, 4)
    for broken in (rows[1:], rows[:3], [*rows[:2], rows[3], rows[2]]):
        with pytest.raises(ValueError, match="every delivery"):
            player.readback_window(args, broken)
    with pytest.raises(ValueError, match="no drawn"):
        player.readback_window(args, [dict(row, drawn=False) for row in rows])
    with pytest.raises(ValueError, match="combined"):
        player.readback_window(SimpleNamespace(**{**vars(args), "windows": "old.json"}), rows)


def _args(tmp_path, **overrides):
    return SimpleNamespace(store="capture", key="fixture|a|display", apis=["vulkan"], store_dir=tmp_path / "store",
                           reason="test-owned acceptance fixture", meta=None, scale="4k", readback_start_input=None,
                           readback_end_input=None, windows=None, deliveries=tmp_path / "deliveries",
                           module_dir="release/native_module", **overrides)


def _children(monkeypatch, out, *, changed_repeat=False):
    calls = []

    def run(args, folder, api, _frames, **kwargs):
        tag = api + kwargs.get("tag", "")
        calls.append(tag)
        work = folder / "work"
        work.mkdir(parents=True, exist_ok=True)
        rows = [{"input": 0, "drawn": True, "hash": ("12" if changed_repeat and kwargs.get("tag") else "34") * 32}]
        (work / f"index_{tag}.json").write_text(json.dumps(rows), encoding="utf-8")
        result = {"runtime": {"abi": 53}, "drawn": 1, "seconds": .1, "wall_s": .1}
        if changed_repeat and kwargs.get("tag"):
            assert json.loads(kwargs["expect"].read_text(encoding="utf-8")) == [rs.short("34" * 32)]
            result.update(stopped_at=0, stopped_at_input=0, first_difference_image="failing_frames/input0_vulkan.png")
        return result

    monkeypatch.setattr(player, "_run_child", run)
    monkeypatch.setattr(player, "multisampled", lambda *_args: False)
    return calls


def test_vulkan_capture_requires_a_repeat_and_refuses_changed_pixels(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    args = _args(tmp_path)
    calls = _children(monkeypatch, out, changed_repeat=True)
    assert player.store_play(args, out, "bubble", [{"input": 0, "drawn": True}]) == 1
    assert calls == ["vulkan", "vulkan_repeat"]
    assert not rs.path("bubble", "P", "vulkan", args.store_dir).exists()
    report = json.loads((out / player.REPORT_NAME).read_text(encoding="utf-8"))
    assert "not deterministic" in report["results"]["vulkan"]["error"]
    assert report["results"]["vulkan"]["first_difference_input"] == 0
    assert report["results"]["vulkan"]["first_difference_image"].endswith("input0_vulkan.png")
    assert "floor_frames" not in report["results"]["vulkan"]
    assert (out / "work" / "index_vulkan_repeat.json").exists()


def test_vulkan_repeat_stops_at_first_absolute_input_without_overwriting(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    args = _args(tmp_path)
    args.readback_start_input, args.readback_end_input = 2, 5
    inputs = [{"input": i, "drawn": True} for i in range(5)]
    path = rs.path("bubble", "P", "vulkan", args.store_dir)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"existing")
    monkeypatch.setattr(player, "multisampled", lambda *_: False)

    def run(_args, folder, api, _frames, **kwargs):
        repeat = bool(kwargs.get("tag"))
        rows = [{"input": i, "drawn": True, "hash": ("12" if repeat and i == 3 else "34") * 32}
                for i in range(2, 4 if repeat else 5)]
        work = folder / "work"
        work.mkdir(exist_ok=True)
        (work / f"index_{api}{'_repeat' if repeat else ''}.json").write_text(json.dumps(rows), encoding="utf-8")
        if repeat:
            assert len(json.loads(kwargs["expect"].read_text(encoding="utf-8"))) == 3
            return {"stopped_at": 1, "stopped_at_input": 3, "first_difference_image": "failing_frames/input3_vulkan.png"}
        return {"runtime": {"abi": 53}}

    monkeypatch.setattr(player, "_run_child", run)
    assert player.store_play(args, out, "bubble", inputs) == 1
    result = json.loads((out / player.REPORT_NAME).read_text(encoding="utf-8"))["results"]["vulkan"]
    assert result["first_difference_input"] == 3 and result["first_difference_image"].endswith("input3_vulkan.png")
    assert path.read_bytes() == b"existing"


@pytest.mark.parametrize("repeat_differs, stored", [({3}, True), ({3, 4}, False), ({1, 3, 5}, False)])
def test_accepted_speckle_mode_plays_whole_and_stores_only_isolated_repeat_differences(
        tmp_path, monkeypatch, repeat_differs, stored):
    out = tmp_path / "out"
    out.mkdir()
    args = _args(tmp_path)
    inputs = [{"input": i, "drawn": True} for i in range(7)]
    monkeypatch.setattr(player, "multisampled", lambda *_: True)
    compare_differs: set[int] = set()

    def run(_args, folder, api, _frames, **kwargs):
        assert kwargs.get("expect") is None                  # an accepted-speckle take plays whole, never stops early
        repeat = bool(kwargs.get("tag"))
        differs = repeat_differs if repeat else compare_differs
        rows = [{"input": i, "drawn": True, "hash": ("12" if i in differs else "34") * 32} for i in range(7)]
        work = folder / "work"
        work.mkdir(exist_ok=True)
        (work / f"index_{api}{'_repeat' if repeat else ''}.json").write_text(json.dumps(rows), encoding="utf-8")
        return {"runtime": {"abi": 53}, "drawn": 7}

    monkeypatch.setattr(player, "_run_child", run)
    path = rs.path("waveform_ribbon", "P", "vulkan", args.store_dir)
    assert player.store_play(args, out, "waveform_ribbon", inputs) == (0 if stored else 1)
    result = json.loads((out / player.REPORT_NAME).read_text(encoding="utf-8"))["results"]["vulkan"]
    if not stored:                                           # controls: a difference that carries on, or a third one
        assert "not deterministic" in result["error"] and not path.exists()
        assert result["first_difference_input"] == min(repeat_differs)
        return
    assert result["repeat_accepted_speckle_frames"] == [3] and path.exists()
    # The compare: one isolated frame passes as accepted speckle; two neighbouring frames fail.
    args.store = "compare"
    compare_differs = {5}
    assert player.store_play(args, out, "waveform_ribbon", inputs) == 0
    result = json.loads((out / player.REPORT_NAME).read_text(encoding="utf-8"))["results"]["vulkan"]
    assert result["pass"] and result["accepted_speckle_frames"] == [5]
    compare_differs = {5, 6}
    assert player.store_play(args, out, "waveform_ribbon", inputs) == 1


def test_target_mismatch_is_refused_before_any_render(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    args = _args(tmp_path)
    calls = _children(monkeypatch, out)
    assert player.store_play(args, out, "bubble", [{"input": 0, "drawn": True}]) == 0
    assert calls == ["vulkan", "vulkan_repeat"]
    assert not (out / "work" / "index_vulkan_repeat.json").exists()
    args.store = "compare"
    args.scale = "card"
    calls.clear()
    with pytest.raises(rs.Refused, match="render scale/window"):
        player.store_play(args, out, "bubble", [{"input": 0, "drawn": True}])
    assert calls == []


@pytest.mark.parametrize("render", [
    {"scale": "4k", "readback_window": None},
    {"scale": "4k", "readback_window": None, "presentation": None, "warm_policy": "old"},
    {"scale": "4k", "readback_window": None, "presentation": None, "warm_policy": "diagnostic_warm_all_v1"},
])
def test_old_render_policy_refused_before_child(tmp_path, monkeypatch, render):
    args = _args(tmp_path)
    args.store = "compare"
    file = rs.path("bubble", "P", "vulkan", args.store_dir)
    file.parent.mkdir(parents=True)
    file.write_bytes(b"fixture")
    monkeypatch.setattr(rs, "refuse_unjudged", lambda *_: None)
    monkeypatch.setattr(rs, "load", lambda _: {"runs": {args.key: {"render": render}}})
    monkeypatch.setattr(rs, "check", lambda value: value)
    monkeypatch.setattr(player, "_run_child", lambda *_a, **_k: pytest.fail("child started"))
    with pytest.raises(rs.Refused, match="incompatible render"):
        player.store_play(args, tmp_path, "bubble", [{"input": 0, "drawn": True}])


def test_capture_records_expanded_presentation_and_warm_policy(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    args = _args(tmp_path)
    args.scale = "card"
    from tools.visualizer_replay.virtual_display import normalize
    descriptor = normalize({"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"})
    _children(monkeypatch, out)
    assert player.store_play(args, out, "oscilloscope", [{"input": 0, "drawn": True}],
                             header={"mode": "oscilloscope", "presentation": descriptor}) == 0
    entry = rs.check(rs.load(rs.path("oscilloscope", "P", "vulkan", args.store_dir)))["runs"][args.key]
    assert entry["render"]["presentation"] == descriptor
    from tools.visualizer_replay.native_stream_adapters import warm_policy
    assert entry["render"]["warm_policy"] == warm_policy("oscilloscope")


@pytest.mark.parametrize("failure", ["incomplete", "child_error"])
def test_failed_repeat_retains_original_store_and_evidence(tmp_path, monkeypatch, failure):
    out = tmp_path / "out"
    out.mkdir()
    args = _args(tmp_path)
    _children(monkeypatch, out)
    inputs = [{"input": 0, "drawn": True}, {"input": 1, "drawn": True}]
    path = rs.path("bubble", "P", "vulkan", args.store_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"original")

    def run(_args, folder, api, _frames, **kwargs):
        tag = api + kwargs.get("tag", "")
        work = folder / "work"
        work.mkdir(exist_ok=True)
        rows = [{"input": i, "drawn": True, "hash": "34" * 32} for i in range(2)]
        if kwargs.get("tag"):
            rows = rows[:1]
        (work / f"index_{tag}.json").write_text(json.dumps(rows), encoding="utf-8")
        (folder / f"progress_{tag}.jsonl").write_text("progress", encoding="utf-8")
        return {"runtime": {"abi": 53}, "error": "child failed" if kwargs.get("tag") and failure == "child_error" else None}

    monkeypatch.setattr(player, "_run_child", run)
    assert player.store_play(args, out, "bubble", inputs) == 1
    assert path.read_bytes() == b"original"
    result = json.loads((out / player.REPORT_NAME).read_text(encoding="utf-8"))["results"]["vulkan"]
    assert result["pass"] is False and result["error"]
    assert (out / "work" / "index_vulkan_repeat.json").exists()
    assert (out / "progress_vulkan_repeat.jsonl").exists()


def test_capture_without_a_reason_is_refused_before_any_render(tmp_path, monkeypatch):
    args = _args(tmp_path)
    args.reason = " "
    calls = _children(monkeypatch, tmp_path)
    with pytest.raises(rs.Refused, match="explicit --reason"):
        player.store_play(args, tmp_path, "bubble", [{"input": 0, "drawn": True}])
    assert calls == []


def test_window_against_a_full_take_uses_absolute_input_indices(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    rows = [{"input": 3, "drawn": True, "hash": "d"}, {"input": 4, "drawn": True, "hash": "e"}]
    (work / "index_vulkan.json").write_text(json.dumps(rows), encoding="utf-8")
    baseline = {"hashes": {"vulkan": list("abcde")}}
    assert player.against(tmp_path, "vulkan", baseline, (3, 5))["identical"]
    baseline["hashes"]["vulkan"][4] = "changed"
    result = player.against(tmp_path, "vulkan", baseline, (3, 5))
    assert result["changed"] == [4] and not result["identical"]
    baseline = {"hashes": {"vulkan": ["d", "e"]}, "input_indices": [3, 4]}
    assert player.against(tmp_path, "vulkan", baseline, (3, 5))["identical"]


def test_store_compare_reports_absolute_difference_and_saved_image(tmp_path, monkeypatch):
    args = _args(tmp_path)
    args.readback_start_input, args.readback_end_input = 3, 4
    inputs = [{"input": i, "drawn": True} for i in range(4)]
    _children(monkeypatch, tmp_path)
    work = tmp_path / 'work'

    def run(_args, folder, api, _frames, **kwargs):
        tag = api + kwargs.get('tag', '')
        work.mkdir(exist_ok=True)
        changed = _args.store == 'compare'
        (work / f'index_{tag}.json').write_text(json.dumps([
            {'input': 3, 'drawn': True, 'hash': ('12' if changed else '34') * 32}]), encoding='utf-8')
        return {'drawn': 4, 'stopped_at': 0 if changed else None,
                'first_difference_image': 'failing_frames/input3_vulkan.png' if changed else None}

    monkeypatch.setattr(player, '_run_child', run)
    assert player.store_play(args, tmp_path, 'bubble', inputs) == 0
    args.store = 'compare'
    assert player.store_play(args, tmp_path, 'bubble', inputs) == 1
    result = json.loads((tmp_path / player.REPORT_NAME).read_text())['results']['vulkan']
    assert result['first_difference_input'] == 3
    assert result['first_difference_image'] == 'failing_frames/input3_vulkan.png'


def test_window_against_rejects_a_matching_but_incomplete_tail(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "index_vulkan.json").write_text(json.dumps([
        {"input": 3, "drawn": True, "hash": "d"}]), encoding="utf-8")
    result = player.against(tmp_path, "vulkan", {"hashes": {"vulkan": list("abcde")}}, (3, 5))
    assert result["changed"] == [] and not result["complete"] and not result["identical"]


@pytest.mark.parametrize("rows", [[], [{"input": 0, "drawn": True, "hash": "12"}],
                                   [{"input": 0, "drawn": True}, {"input": 1, "drawn": True}]])
def test_capture_refuses_incomplete_or_unhashed_draws(tmp_path, rows):
    work = tmp_path / "work"
    work.mkdir()
    (work / "index_vulkan.json").write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match="complete|every drawn"):
        player.capture_rows(tmp_path, "vulkan", [{"input": i, "drawn": True} for i in range(2)], None)


def test_failed_child_exit_cannot_use_an_existing_success_record(tmp_path, monkeypatch):
    def run(command, **_kwargs):
        record = command[command.index("--child-json") + 1]
        from pathlib import Path
        Path(record).write_text(json.dumps({"api": "vulkan", "drawn": 1, "error": None}), encoding="utf-8")
        return SimpleNamespace(returncode=9, stderr="crashed after writing")

    monkeypatch.setattr(player.subprocess, "run", run)
    args = _args(tmp_path)
    args.control = args.shader_control = None
    record = player._run_child(args, tmp_path, "vulkan", None)
    assert record["exit_code"] == 9 and "unsuccessfully" in record["error"]


def test_compare_cannot_pass_with_duplicated_input_ids_even_when_pixels_repeat(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    args = _args(tmp_path)
    calls = _children(monkeypatch, out)
    inputs = [{"input": 0, "drawn": True}]
    assert player.store_play(args, out, "bubble", inputs) == 0
    args.store = "compare"
    monkeypatch.setattr(player, "_run_child", lambda *_a, **_kw: {"drawn": 1})
    work = out / "work"
    (work / "index_vulkan.json").write_text(json.dumps([
        {"input": 9, "drawn": True, "hash": "34" * 32}]), encoding="utf-8")
    assert player.store_play(args, out, "bubble", inputs) == 1


def test_first_difference_must_return_the_correct_prefix(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    rows = [{"input": 3, "drawn": True, "hash": "changed"}]
    (work / "index_vulkan.json").write_text(json.dumps(rows), encoding="utf-8")
    inputs = [{"input": i, "drawn": True} for i in range(5)]
    assert player.capture_rows(tmp_path, "vulkan", inputs, (3, 5), stopped_at=0) == rows
    with pytest.raises(ValueError, match="complete"):
        player.capture_rows(tmp_path, "vulkan", inputs, (3, 5), stopped_at=1)


def test_runtime_provenance_uses_the_selected_device_and_refuses_missing_driver():
    facts = {"device_name": "test GPU", "driver_version": 42.0, "vendor_id": 7,
             "device_id": 8, "api_version": 9, "pipeline_cache_uuid": "ab" * 16}
    handles = []
    def selected(handle):
        handles.append(handle)
        return json.dumps(facts)
    core = SimpleNamespace(info={"abi": 53}, module=SimpleNamespace(vulkan_device_facts=selected))
    host = SimpleNamespace(state=lambda: {"backend": "Vulkan", "device": {"vk_device": "123"}})
    identity = player.runtime_identity(core, host)
    assert handles == [123] and identity["device"]["device_name"] == "test GPU"
    assert identity["device"]["driver_version"] == 42 and identity["qt_runtime"]
    facts.pop("driver_version")
    with pytest.raises(ValueError, match="lacks selected-device"):
        player.runtime_identity(core, host)
    facts["driver_version"] = 42
    facts["pipeline_cache_uuid"] = "bad"
    with pytest.raises(ValueError, match="UUID"):
        player.runtime_identity(core, host)


def test_runtime_probe_needs_no_delivery_stream(tmp_path, monkeypatch):
    from tools import artifact_paths
    monkeypatch.setattr(player, "_run_child", lambda *_args, **_kw: {
        "runtime_identity": {"device": {"device_name": "test GPU"}}, "material_frames": 0})
    with artifact_paths.use_root(tmp_path / ".artifacts") as root:
        out = root / "evidence" / "native_core" / "runtime_probe" / "20261130_test"
        assert player.main(["--probe-runtime", "--out", str(out)]) == 0
        report = json.loads((out / player.REPORT_NAME).read_text(encoding="utf-8"))
        assert report["material_frames"] == 0 and report["runtime_identity"]["device"]["device_name"] == "test GPU"


def test_probe_launcher_reaps_its_child_before_the_callers_deadline(tmp_path, monkeypatch):
    def timeout(command, **kwargs):
        assert kwargs["timeout"] == player.PROBE_TIMEOUT_S < 30
        raise player.subprocess.TimeoutExpired(command, kwargs["timeout"])
    monkeypatch.setattr(player.subprocess, "run", timeout)
    args = _args(tmp_path)
    args.probe_runtime = True
    args.control = args.shader_control = None
    result = player._run_child(args, tmp_path, "vulkan", None)
    assert result["exit_code"] == "timeout" and result["error"]


def test_delivery_transport_preserves_boolean_and_sequence_program_variants(tmp_path):
    from tools.visualizer_replay.native_record_identity import DeliveryStream
    stream = DeliveryStream(tmp_path, "oscilloscope")
    try:
        for index, variant in enumerate((False, True, [4])):
            stream.add(index, {"drawn": True, "record": b"record", "settings": {}, "card": {}, "variant": variant})
    finally:
        stream.close()
    _, rows, _ = player.read_deliveries(tmp_path)
    assert [row["variant"] for row in rows] == [False, True, [4]]
