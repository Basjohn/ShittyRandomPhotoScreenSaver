"""``owner_render_parity --api vulkan``: the worker comparison is drawn on Vulkan too (the process's default API, the
core's hidden host); what the native compare on Vulkan refuses, how the native-only compare
reads a baseline's hashes, and how the Vulkan host's frame wait ends (a draw, warm-up, rejection or retirement)."""
from __future__ import annotations

import argparse
import contextlib
import json
from types import SimpleNamespace

import numpy
import pytest

from tools.visualizer_replay import owner_render_parity as parity


def _args(**over) -> argparse.Namespace:
    values = {"api": "vulkan", "native": True, "native_only": True, "placements": ["display"]}
    values.update(over)
    return argparse.Namespace(**values)


# ------------------------------------------------------------------------------------------------- the refusals

@pytest.mark.parametrize("over", [{}, {"native_only": False}, {"native": False}])
def test_vulkan_native_compare_is_not_refused(over) -> None:
    # ``--native-only`` is an alias of ``--native`` (one renderer: every native run is the native-only compare).
    assert parity.vulkan_refusal(_args(**over)) is None


def test_opengl_is_never_refused_here() -> None:
    assert parity.vulkan_refusal(_args(api="opengl", native=False, native_only=False,
                                       placements=["display", "odd"])) is None


def test_the_worker_comparison_is_not_refused_on_vulkan() -> None:
    assert parity.vulkan_refusal(_args(native=False, native_only=False, placements=["display", "overscan"])) is None


@pytest.mark.parametrize("over", [{"placements": ["display", "overscan"]}, {"native_only": False,
                                                                           "placements": ["odd"]}])
def test_vulkan_refuses_what_the_native_compare_does_not_draw(over) -> None:
    assert parity.vulkan_refusal(_args(**over)) is not None


# --------------------------------------------------------------------------------------------- the compare

def _compare(monkeypatch, tmp_path, hashes: list[str], against: list[str] | None) -> dict:
    """``native_only`` over a fake drawn run that hashes ``hashes`` (no module, no window)."""
    script = [("input", None), ("input", None), ("mode", "partner"), ("input", None)]
    monkeypatch.setattr(parity, "run_script", lambda *a, **k: script)
    monkeypatch.setattr(parity, "NATIVE_API", "vulkan")
    monkeypatch.setattr(parity, "card_placement", lambda name: contextlib.nullcontext())
    monkeypatch.setattr(parity, "native_shader_control", lambda *a, **k: contextlib.nullcontext())

    def drawn(mode, script, *, settings, core, on_frame, keep_frames, draw_inputs=None):
        assert draw_inputs is None                     # no --windows: every input drawn
        for index, digest in enumerate(hashes):
            on_frame(index, {"hash": digest}, None)
        return {"pixels": [{"hash": digest, "region": [0, 0, 4, 4]} for digest in hashes], "inputs": len(hashes),
                "native_frames": len(hashes), "native_published": len(hashes),
                "outer_origin": None}

    monkeypatch.setattr(parity, "native_drawn_run", drawn)
    entry = None if against is None else {"native_hashes": against}
    return parity.native_only(None, "shockwave_grid", "", {}, [], tmp_path, against=entry)


def test_compare_of_equal_hashes_is_identical(monkeypatch, tmp_path) -> None:
    verdict = _compare(monkeypatch, tmp_path, ["a", "b", "c"], ["a", "b", "c"])
    assert verdict["identical"] is True and verdict["pass"] is True
    assert verdict["against"]["changed"] == [] and verdict["against"]["changed_runs"] == []


def test_compare_lists_each_changed_frame_and_its_runs(monkeypatch, tmp_path) -> None:
    verdict = _compare(monkeypatch, tmp_path, ["a", "B", "C", "d", "E"], ["a", "b", "c", "d", "e"])
    assert verdict["identical"] is False and verdict["pass"] is False
    assert verdict["against"]["changed"] == [1, 2, 4]
    assert verdict["against"]["changed_runs"] == [[1, 2], [4, 4]]
    lines = [json.loads(line) for line in (tmp_path / "progress_shockwave_grid.jsonl").read_text().splitlines()]
    assert [line["input"] for line in lines if line.get("changed")] == [1, 2, 4]


def test_compare_of_another_frame_count_fails(monkeypatch, tmp_path) -> None:
    verdict = _compare(monkeypatch, tmp_path, ["a", "b", "c"], ["a", "b"])
    assert verdict["identical"] is False and verdict["against"]["changed"] == [2]


def test_without_a_baseline_nothing_is_compared(monkeypatch, tmp_path) -> None:
    verdict = _compare(monkeypatch, tmp_path, ["a", "b"], None)
    assert verdict["identical"] is None and verdict["pass"] is None and verdict["native_hashes"] == ["a", "b"]


# ------------------------------------------------------------------------------------------------ the host's wait

class _Frame:
    width, height, y_up_in_framebuffer = 4, 4, False
    rgba = bytes(4 * 4 * 4)


class _Route:
    def __init__(self) -> None:
        self.published, self.identity, self.failed = 1, "stream-a", False
        self.trace_composite = None


class _Watch:
    def __init__(self, draws_after: int | None) -> None:
        self.draws_after, self.calls = draws_after, 0
        self.armed, self._composite, self._rejected = True, None, 0

    def drew(self, route) -> bool:
        self.calls += 1
        return self.draws_after is not None and self.calls >= self.draws_after


def _host(*, draws_after: int | None, rejected_after: int | None = None, stream: str = "stream-a"):
    host = parity._VulkanHost.__new__(parity._VulkanHost)
    host.route, host.watch = _Route(), _Watch(draws_after)
    host.published_for, host.seen, host.rejected, host.retired, host.armed = stream, 0, 0, 0, True
    host.warming = 0
    host.pixels = (4, 4)
    host.core = SimpleNamespace(wait_jobs_idle=lambda ms: None)
    host.host = SimpleNamespace(frames=lambda count: None, read=lambda: _Frame())
    host._rejected = lambda route: rejected_after is not None and host.watch.calls >= rejected_after
    return host


def test_a_drawn_record_ends_the_wait() -> None:
    host = _host(draws_after=3)
    host.render()
    assert host.watch.calls == 3 and (host.rejected, host.retired) == (0, 0)
    assert host.seen == 1 and host.rows.shape == (4, 4, 4) and isinstance(host.rows, numpy.ndarray)


def test_a_rejected_frame_ends_the_wait_and_is_counted() -> None:
    host = _host(draws_after=None, rejected_after=2)
    host.render()
    assert host.rejected == 1 and host.retired == 0 and host.seen == 1


def test_a_retired_stream_ends_the_wait_and_is_counted() -> None:
    host = _host(draws_after=None, stream="stream-b")
    host.render()
    assert host.retired == 1 and host.rejected == 0 and host.seen == 1


def test_a_record_that_never_draws_raises() -> None:
    host = _host(draws_after=None)
    with pytest.raises(RuntimeError, match="did not draw"):
        host.render()


def _warming_host(*, pending=3, playing=True, accepted=True, progress=True, failing=False):
    from rendering.quick.visualizer.native_capture import DrawWatch

    host = _host(draws_after=None)
    host.route._snapshot = SimpleNamespace(logical=SimpleNamespace(playing=playing))
    source = {"accepted": 7}
    status = SimpleNamespace(draws=0, warm_done=5, warm_pending=pending + 1, failing=False)
    host.route.trace_composite = SimpleNamespace(content_status=lambda: status, state=lambda: {"mode": source})
    host.watch = DrawWatch()
    host.watch.arm(host.route)

    def record(count):
        nonlocal status
        source["accepted"] = 7 + accepted
        status = SimpleNamespace(draws=0, warm_done=5 + progress, warm_pending=pending, failing=failing)

    host.host.frames = record
    return host


@pytest.mark.parametrize("pending", [3, 0])
def test_a_playing_record_that_builds_pipelines_holds_until_the_next_input(pending):
    host = _warming_host(pending=pending)
    host.render()
    assert host.warming == 1 and host.seen == 1 and not host.watch.armed
    assert host.rows.shape == (4, 4, 4)


@pytest.mark.parametrize("change", [{"accepted": False}, {"playing": False}, {"progress": False}, {"failing": True}])
def test_warmup_alone_cannot_excuse_a_missing_draw(change):
    host = _warming_host(**change)
    with pytest.raises(RuntimeError, match="did not draw"):
        host.render()
