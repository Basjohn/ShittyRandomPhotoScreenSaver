"""The shared cost consumer refuses non-draws and retires its Vulkan owners on success and failure; CPU only."""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest


def _cost(monkeypatch, tmp_path, advance, *, close_failure=False):
    from tools.visualizer_replay import native_stream_cost as cost
    from tools.visualizer_replay import native_stream_player as player
    from rendering import native
    from rendering.quick import bootstrap
    import PySide6.QtGui as gui
    import PySide6.QtQuick as quick
    import PySide6.QtQml as qml

    calls, state = [], {"draws": 0}
    monkeypatch.setattr(gui, "QGuiApplication", lambda args: object())
    monkeypatch.setattr(qml, "QQmlEngine", lambda: object())
    monkeypatch.setattr(quick, "QQuickWindow", SimpleNamespace(setGraphicsApi=lambda api: None))
    monkeypatch.setitem(sys.modules, "bubble_check", SimpleNamespace(_gpu_state=lambda: {}))
    monkeypatch.setattr(cost, "_screens", lambda app: [])
    monkeypatch.setattr(cost, "COST_SAMPLES", 1)
    class Host:
        def set_device_pixel_ratio(self, dpr):
            pass
        def frames(self, count):
            calls.append(("frames", count))
            state["draws"] += advance * count
        def set_gpu_timer(self, enabled):
            pass
        def gpu_samples(self):
            return [SimpleNamespace(kind=2, nanoseconds=1000)]
        def state(self):
            return {"driver": {"gpu_timer": {"over_capacity": 0}}}
    host = Host()
    monkeypatch.setattr(bootstrap, "native_hidden_host", lambda *args: host)
    monkeypatch.setattr(bootstrap, "close_native_hidden_host", lambda: calls.append("host_closed"))
    composite = SimpleNamespace(content_status=lambda: SimpleNamespace(draws=state["draws"]))
    item = SimpleNamespace(composite=composite, update=lambda: None, diagnostic_warm_all=lambda value: None,
                           state=lambda: {})
    class Scene:
        mode = item
        def __init__(self, *args):
            pass
        def place(self, entry, dpr, stream):
            return entry["card"]
        def close(self, app):
            calls.append("scene_closed")
            if close_failure:
                raise RuntimeError("scene close refused")
    class Stream:
        def publish(self, record, timestamp):
            calls.append("published")
        def close(self):
            calls.append("stream_closed")
    base = SimpleNamespace(Scene=Scene, Stream=Stream, MARGIN=0, HOST_PIXELS=(100, 100))
    monkeypatch.setattr(player, "_harness", lambda mode: (SimpleNamespace(), base))
    card = {"dpr": 1, "item_size": [20, 10]}
    records = tmp_path / "records.bin"
    records.write_bytes(b"data")
    monkeypatch.setattr(player, "read_deliveries", lambda folder: (
        {"mode": "spectrum"}, [{"input": 0, "drawn": True, "card": card, "settings": {}, "record": [0, 4]}], records))
    core = SimpleNamespace(info={}, vulkan_instance=lambda **kwargs: {"ok": True},
                           module=SimpleNamespace(stage_control=lambda *args: True),
                           pipeline_cache_directory=lambda directory: str(directory),
                           destroy_vulkan_instance=lambda: calls.append("instance_destroyed") or {"ok": True})
    monkeypatch.setattr(native, "load", lambda path: core)
    # Vulkan starts through the backend owner with this module (native_stream_cost, 19 Dec): the owner's started
    # backend and its core are this fake's.
    monkeypatch.setattr(bootstrap, "start_quick_backend", lambda load_core=None: SimpleNamespace(api="vulkan"))
    monkeypatch.setattr(bootstrap, "native_core", lambda: core)
    args = SimpleNamespace(api="vulkan", deliveries=tmp_path, scale="card", start=0, warm=0)
    return cost, args, calls


@pytest.mark.parametrize("advance", [0, 2])
def test_cost_refuses_warming_or_extra_draw_and_always_tears_down(monkeypatch, tmp_path, advance):
    cost, args, calls = _cost(monkeypatch, tmp_path, advance)
    with pytest.raises(RuntimeError, match="exactly once"):
        cost.run(args)
    assert calls[-2:] == ["host_closed", "instance_destroyed"]
    assert "scene_closed" in calls and "stream_closed" in calls


def test_spectrum_whole_record_cost_names_unavailable_units_and_preserves_teardown_result(monkeypatch, tmp_path):
    cost, args, calls = _cost(monkeypatch, tmp_path, 1)
    result = cost.run(args)
    assert result["pass"] and result["teardown"] == {"ok": True}
    assert not result["scene_units_available"] and result["scene_units_unavailable_reason"]
    assert "units_timed" not in result["checks"] and result["whole_record"]["n"] > 0
    assert calls.count("published") == 1 and calls[-2:] == ["host_closed", "instance_destroyed"]


def test_cost_cleanup_continues_after_scene_close_exception(monkeypatch, tmp_path):
    cost, args, calls = _cost(monkeypatch, tmp_path, 1, close_failure=True)
    with pytest.raises(RuntimeError, match="scene close refused"):
        cost.run(args)
    assert "stream_closed" in calls and calls[-2:] == ["host_closed", "instance_destroyed"]


def test_cost_retires_acquired_arena_when_records_open_fails(monkeypatch, tmp_path):
    from tools.visualizer_replay import native_stream_player as player

    cost, args, calls = _cost(monkeypatch, tmp_path, 1)
    read = player.read_deliveries
    header, rows, _ = read(tmp_path)
    header["arena"] = {"recorded": True}
    monkeypatch.setattr(player, "read_deliveries", lambda folder: (header, rows, tmp_path / "missing-records.bin"))
    module, base = player._harness("spectrum")
    module.Arena = lambda *args: SimpleNamespace(close=lambda: calls.append("arena_closed"))
    monkeypatch.setattr(player, "_harness", lambda mode: (module, base))
    with pytest.raises(FileNotFoundError):
        cost.run(args)
    assert calls[-3:] == ["arena_closed", "host_closed", "instance_destroyed"]
