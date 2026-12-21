"""The waste audit's tool (``tools/visualizer_replay/native_pass_waste.py``): what it reports, without a device."""
from __future__ import annotations

from types import SimpleNamespace

from tools.visualizer_replay import native_pass_waste as waste


def _measured(**checks) -> dict:
    row = {"fragments": 200, "samples_passed": 100, "primitives": 2, "pixels_changed": 25, "changed_over_1": 10,
           "largest_change": 7, "ms_saved": 0.5}
    return {"surface_ms": 1.0, "same_twice": True, "split_is_the_same_picture": True, "same_after": True,
            "card_while_drawing": "50 %, 2700 MHz, 100 W", "pixels": 100, "units": {"0:sky:unit": 0.5},
            "passes": {"0:sky": row, "1:copy": {"fragments": 100, "samples_passed": 100}}, **checks}


def test_the_table_sets_the_work_beside_what_reached_the_picture():
    lines = waste.table(_measured()).splitlines()
    sky = next(line for line in lines if line.startswith("0:sky"))
    assert sky.split()[1:4] == ["2.000", "1.000", "25.00"]
    assert "(step)" in next(line for line in lines if line.startswith("1:copy"))   # never skipped: no pixels claimed
    assert "2700 MHz" in lines[0]                                                  # a time never without its clock


def test_a_control_that_changes_the_picture_fails_the_run(monkeypatch, tmp_path):
    for broken in (None, "same_twice", "split_is_the_same_picture", "same_after"):
        report = {"seconds": 1.0, "at": {"700": _measured(**({broken: False} if broken else {}))}}
        monkeypatch.setattr(waste, "run", lambda _args, _report=report: _report)
        assert waste.main(["--deliveries", str(tmp_path)]) == (1 if broken else 0)


def test_tiny_shrinks_every_card_and_leaves_the_shared_scales_alone(monkeypatch):
    from tools.visualizer_replay import native_stream_cost as cost

    seen = []
    monkeypatch.setattr(cost, "rescale", lambda card, sizes, scale: (
        seen.append((card["n"], dict(sizes), cost.SCALES[scale])) or {"n": card["n"], "tiny": True}, {"tiny": 1}))
    monkeypatch.setattr(cost, "rescale_settings", lambda settings, delivered, shown: {**settings, "for": delivered["n"]})
    before = dict(cost.SCALES)
    inputs = [{"card": {"n": 1}, "sizes": {"ambient": 9}, "settings": {"a": 1}}, {"record": [0, 1]},
              {"card": {"n": 2}}, {"settings": {"a": 2}}]
    waste.shrink(inputs)
    # A line names only what changed: the others are the last delivered ones, never an already shrunk one.
    assert seen == [(n, {"ambient": 9}, waste.TINY) for n in (1, 2, 2)] and cost.SCALES == before
    assert [line.get("settings") for line in inputs] == [{"a": 1, "for": 1}, None, {"a": 1, "for": 2}, {"a": 2, "for": 2}]
    assert inputs[1] == {"record": [0, 1]} and all(inputs[i]["card"]["tiny"] for i in (0, 2, 3))


def test_a_frame_that_recorded_nothing_is_not_counted():
    counters = {key: 1000 for key in waste.CPU_COUNTERS.values()}
    assert waste.frame_costs(counters, dict(counters)) is None
    later = {**counters, waste.CPU_COUNTERS["record"]: 251000, waste.CPU_COUNTERS["pack"]: 901000}
    assert waste.frame_costs(counters, later) == {"pack": 900.0, "pack_values": 0.0, "record": 250.0,
                                                  "stream_writes": 0.0}


def test_controls_are_let_go_whatever_happened():
    calls = []
    take = SimpleNamespace(core=SimpleNamespace(module=SimpleNamespace(
        stage_control=lambda name, value: calls.append((name, value)))))
    waste.Take.controls_off(take)
    assert dict(calls) == {**{name: False for name in waste.CONTROLS}, "skip_scene_passes": []}
