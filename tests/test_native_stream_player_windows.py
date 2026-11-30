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
        return {"runtime": {"abi": 53}, "drawn": 1, "seconds": .1, "wall_s": .1}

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


def test_target_mismatch_is_refused_before_any_render(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    args = _args(tmp_path)
    calls = _children(monkeypatch, out)
    assert player.store_play(args, out, "bubble", [{"input": 0, "drawn": True}]) == 0
    assert calls == ["vulkan", "vulkan_repeat"]
    args.store = "compare"
    args.scale = "card"
    calls.clear()
    with pytest.raises(rs.Refused, match="render scale/window"):
        player.store_play(args, out, "bubble", [{"input": 0, "drawn": True}])
    assert calls == []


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
