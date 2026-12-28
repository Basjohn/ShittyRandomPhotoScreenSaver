"""Warm GPU history and capture-oracle guards, without a GPU or product settings mutation."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from tools.visualizer_replay import native_stream_player as player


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
    args = SimpleNamespace(module_dir="release/native_module", deliveries=tmp_path / "deliveries", scale="card",
                           control=None, shader_control=None, windows=None)
    record = player._run_child(args, tmp_path, "vulkan", tmp_path / "frames")
    assert record["exit_code"] == 9 and "unsuccessfully" in record["error"]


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
