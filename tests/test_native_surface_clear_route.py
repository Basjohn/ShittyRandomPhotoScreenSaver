"""N5.2h, the native route's cost at its owner (N5.2h), GPU-free.

- The mode surface's first run is cleared by its render pass's own clear (``targets.h`` ``clearingRenderTarget``: the same
  texture's render target without PreserveColorContents) instead of the full-triangle clearing draw, the draw's share of
  every record; on Vulkan since ABI 96, behind a barrier of its own (rule B). ``stage_control``'s ``surface_clear_draw``
  takes the draw again (the negative control); the clears are counted by route in ``composite_live``. A multisampled scene
  target is still drawn clear on Vulkan.
- ``transition_route_check.py --cost``: Crossfade's clear-route control judges pixels and counts.

Each negative control is the pre-change form, seen failing. The drawn proof is the cost round on the built module.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "native" / "core" / "python"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))


# ------------------------------------------------------------------------------------ the harness's control


class _Stand:
    """A stand-in core, scene and host for ``_clear_control``: counts per route and a frame that is the progress."""

    def __init__(self, *, known=True, by_pass=1, by_draw=0, same_pixels=True, share_returns=True, route="surface"):
        import transition_route_check as trc

        self.control = False
        self.known = known
        # How many targets a record clears on the default route by their pass and by the draw.
        self.by_pass, self.by_draw = by_pass, by_draw
        self.same = same_pixels
        self.share = share_returns
        self.name, self.prefix = trc.CLEAR_ROUTES[route]
        self.live = {f"{self.prefix}_pass_clears": 0, f"{self.prefix}_draw_clears": 0}
        self.progress = 0.0
        self.module = SimpleNamespace(stage_control=self._stage_control)
        self.layer = SimpleNamespace(tick=self._record)

    def _stage_control(self, name, on):
        if not self.known or name != self.name:
            return False
        self.control = bool(on)
        return True

    def _record(self):
        by_pass = 0 if self.control else self.by_pass
        self.live[f"{self.prefix}_pass_clears"] += by_pass
        self.live[f"{self.prefix}_draw_clears"] += self.by_pass + self.by_draw - by_pass

    def composite_live(self):
        return dict(self.live)

    def frames(self, n=1):
        pass

    def read(self):
        level = int(self.progress * 200) + (0 if self.same or not self.control else 1)
        return np.full((4, 4, 4), level, dtype=np.uint8)

    def set_gpu_timer(self, on):
        pass

    def gpu_samples(self):
        # The record's time with the draw back (the control on) carries the draw's share when it returns.
        record = 50_000 + (16_000 if self.control and self.share else 0)
        return [SimpleNamespace(kind=2, nanoseconds=record), SimpleNamespace(kind=0, nanoseconds=80_000)]


def _run(stand, clears=(("one",), ()), route="surface"):
    import transition_route_check as trc

    clock = SimpleNamespace(at=lambda run, progress: setattr(stand, "progress", progress))
    scene = SimpleNamespace(layer=stand.layer, frames=stand.frames, read=stand.read)
    return trc._clear_control(stand, clears, scene, stand, clock, object(), route=route)


def test_the_scene_clear_control_judges_the_scene_route_by_its_own_control_and_counts():
    record, checks = _run(_Stand(route="scene"), route="scene")
    assert record["available"] and all(checks.values()), checks
    # The scene route asks for its own control and reads its own counts: a module with only the surface's control
    # judges nothing for scenes, and a scene still cleared by the draw, or a share that did not return, fails.
    assert _run(_Stand(route="surface"), route="scene") == ({"available": False}, {})
    assert not _run(_Stand(route="scene", by_pass=0, by_draw=1), route="scene")[1]["clear_route_counted"]
    assert not _run(_Stand(route="scene", share_returns=False), route="scene")[1]["clear_route_share_returns"]


def test_every_named_target_is_cleared_by_its_own_route_and_none_beside_them():
    """A 4x scene with its ghosts and blurred picture: the scene is drawn clear, the two of one sample clear by their
    pass (Vulkan, ABI 96). One more draw, one pass fewer, or a clear by the pass under the control is told."""
    import transition_route_check as trc

    clears = trc.SCENE_CLEARS["crumble_both_4x"]
    assert [len(names) for names in clears] == [2, 1]
    record, checks = _run(_Stand(route="scene", by_pass=2, by_draw=1), clears, route="scene")
    assert all(checks.values()), (checks, record)
    for by_pass, by_draw in ((3, 0), (0, 3), (1, 2), (1, 1), (2, 2), (3, 1)):
        stand = _Stand(route="scene", by_pass=by_pass, by_draw=by_draw)
        assert not _run(stand, clears, route="scene")[1]["clear_route_counted"], (by_pass, by_draw)
    stand = _Stand(route="scene", by_pass=2, by_draw=1)
    stand._stage_control = stand.module.stage_control = lambda name, on: name == stand.name    # the control does nothing
    assert not _run(stand, clears, route="scene")[1]["clear_route_counted"]
    # A target of one sample still cleared by the draw beside the pass's.
    assert not _run(_Stand(by_draw=1))[1]["clear_route_counted"]


def test_the_clear_control_passes_on_the_pass_route_and_fails_on_its_negatives():
    record, checks = _run(_Stand())
    assert record["available"] and all(checks.values()), checks
    assert record["pass_clears"][1] == 0 and record["draw_clears"][0] == 0
    # What the pass cannot clear: the draw in both phases is the expected route there.
    record, checks = _run(_Stand(by_pass=0, by_draw=1), ((), ("one",)))
    assert all(checks.values()), checks
    # Negative controls: the pre-change module (no control: nothing judged), a module still clearing by the draw, and a
    # pass clear that changed the pixels.
    assert _run(_Stand(known=False)) == ({"available": False}, {})
    assert not _run(_Stand(by_pass=0, by_draw=1))[1]["clear_route_counted"]
    assert not _run(_Stand(same_pixels=False))[1]["clear_route_pixels_equal"]
    # Both routes are timed in the control's own alternating blocks, and the draw's share must come back with the
    # draw (a control that timed the same route twice, or a share that did not return, fails).
    record, _checks = _run(_Stand())
    assert record["core_record_gpu_clear_draw"]["median_ms"] > record["core_record_gpu_clear_pass"]["median_ms"]
    assert not _run(_Stand(share_returns=False))[1]["clear_route_share_returns"]
    assert _run(_Stand(share_returns=False, by_pass=0, by_draw=1), ((), ("one",)))[1]["clear_route_share_returns"]


# ------------------------------------------------------------------------------------ the scene-pass round


class _UnitStand:
    """A stand-in for ``_scene_passes``: a record of three units (two passes, one with its nearest copies) while the
    switch is on, the whole Surface figure while it is off. ``nested``: a module that kept the whole bracket beside the
    units; ``always``: one whose units ignore the switch."""

    def __init__(self, *, known=True, nested=False, always=False, parts_known=False, parts_leak=False,
                 parts_silent=False, resolve_ns=30_000, draw_ns=50_000):
        self.known, self.nested, self.always = known, nested, always
        # N5.2h successor: a module with time_scene_run_parts, whose run (pass 0) is then timed in three parts summing
        # to its unit (``resolve_ns`` above 30_000: the brackets' overhead; ``draw_ns`` 0: the run's draw left
        # untimed); ``parts_leak``: parts in the units block; ``parts_silent``: a module that takes the control and
        # times the run whole (as Vulkan's did until ABI 95).
        self.parts_silent = parts_silent
        self.parts_known, self.parts_leak, self.resolve_ns, self.draw_ns = parts_known, parts_leak, resolve_ns, draw_ns
        self.units = False
        self.parts = False
        self.edge = 0
        self.pending = []
        self.module = SimpleNamespace(stage_control=self._stage_control)
        self.layer = SimpleNamespace(tick=self._record, state=lambda: {"mode": {"program": {"passes": [
            {"name": "underlay"}, {"name": "chunks"}]}}})

    def _stage_control(self, name, on):
        if self.known and self.parts_known and name == "time_scene_run_parts":
            self.parts = bool(on) and not self.parts_silent
            return True
        if not self.known or name != "time_scene_passes":
            return False
        self.units = bool(on)
        return True

    def _record(self):
        from rendering.native.gpu_timing import GpuSample

        self.edge += 1
        e = self.edge
        if (self.units or self.always) and (self.parts or (self.parts_leak and self.units)):
            self.pending += [GpuSample(5, e, e + 1, 20_000, 0, 5), GpuSample(5, e, e + 1, self.draw_ns, 0, 6),
                             GpuSample(5, e, e + 1, self.resolve_ns, 0, 7), GpuSample(5, e, e + 1, 300_000, 1, 0),
                             GpuSample(5, e, e + 1, 50_000, 1, 1)]
        elif self.units or self.always:
            self.pending += [GpuSample(5, e, e + 1, 100_000, 0, 0), GpuSample(5, e, e + 1, 300_000, 1, 0),
                             GpuSample(5, e, e + 1, 50_000, 1, 1)]
        if not self.units or self.nested:
            self.pending.append(GpuSample(2, e, e + 1, 460_000))
        self.pending.append(GpuSample(0, -1, e + 1, 600_000))

    def frames(self, n=1):
        pass

    def set_gpu_timer(self, on):
        pass

    def gpu_samples(self):
        taken, self.pending = self.pending, []
        return taken


def _units(stand):
    import transition_route_check as trc

    scene = SimpleNamespace(layer=stand.layer, frames=stand.frames)
    return trc._scene_passes(stand, scene, stand, SimpleNamespace(at=lambda run, progress: None), object())


def test_the_scene_pass_round_names_each_unit_and_fails_on_its_negatives():
    record, checks = _units(_UnitStand())
    assert record["available"] and all(checks.values()), checks
    assert set(record["units"]) == {"0:underlay:unit", "1:chunks:unit", "1:chunks:nearest"}
    assert abs(record["units_sum_per_frame"]["median_ms"] - 0.45) < 1e-9
    assert abs(record["core_record_gpu_units_off"]["median_ms"] - 0.46) < 1e-9
    # Negatives: a module without the switch judges nothing; one that kept the whole bracket beside the units (nested
    # GL_TIME_ELAPSED), and one whose units ignore the switch (the control blocks timed too), each fail.
    assert _units(_UnitStand(known=False)) == ({"available": False}, {})
    assert not _units(_UnitStand(nested=True))[1]["scene_passes_replace_the_record"]
    assert not _units(_UnitStand(always=True))[1]["scene_passes_control_has_none"]


def test_the_run_parts_block_names_each_part_and_fails_on_its_negatives():
    """N5.2h successor: under ``time_scene_run_parts`` a scene run is timed as its opening, each pass and its
    end-of-pass resolves; the parts cover the run timed whole (their overhead reported, not judged), and none appears
    in the units block."""
    record, checks = _units(_UnitStand(parts_known=True))
    assert record["available"] and all(checks.values()), checks
    assert {"0:underlay:run_open", "0:underlay:run_draw", "0:underlay:run_resolve"} <= set(record["run_parts"])
    assert abs(record["run_parts_sum_per_frame"]["median_ms"] - 0.45) < 1e-9
    assert record["run_parts_sum_against_units"] == 1.0 and record["run_parts_overhead_ms"] == 0.0
    # The brackets' own overhead (the parts above the units) is a figure, not a failure.
    over, over_checks = _units(_UnitStand(parts_known=True, resolve_ns=130_000))
    assert over_checks["run_parts_cover_the_units"] and abs(over["run_parts_overhead_ms"] - 0.1) < 1e-9
    # A module without the control runs the two blocks of before and judges no part.
    assert "run_parts" not in _units(_UnitStand())[0]
    # Negatives: parts in the units block; parts that leave part of the run untimed; the run still timed whole.
    assert not _units(_UnitStand(parts_known=True, parts_leak=True))[1]["run_parts_control_has_none"]
    assert not _units(_UnitStand(parts_known=True, draw_ns=0))[1]["run_parts_cover_the_units"]
    assert not _units(_UnitStand(parts_known=True, parts_silent=True))[1]["run_parts_timed"]


def test_the_vulkan_route_is_judged_only_for_a_selection_holding_a_route_variant():
    """A ``--variants`` selection without a route variant judges no route (it passes); one holding a route variant
    the round did not draw fails ``route_variant_drawn``; drawn, the variant's own checks run."""
    import transition_route_check as trc

    facts: dict = {}
    assert trc._route_on_vulkan(None, None, None, {}, facts, ("crumble_both_4x", "crossfade")) == {}
    assert facts["route_variants"] == []
    route = trc.ROUTE_VARIANTS[0]
    assert trc._route_on_vulkan(None, None, None, {}, {}, ("crossfade", route)) == {"route_variant_drawn": False}
    assert trc._route_on_vulkan(None, None, None, {}, {}, trc.ROUTE_VARIANTS) == {"route_variant_drawn": False}
