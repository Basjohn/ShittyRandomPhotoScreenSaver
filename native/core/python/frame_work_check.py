"""What the core says it recorded in a frame (``Host.work_counts``, ABI 94), against what is known by hand and against the
same item alone. The wiring is ``tests/test_native_frame_work.py``'s; this is a driver's side, a few seconds an API.

Rounds (each API, one hidden child process each; Vulkan under the validation layer):
  known     a cube of six faces, its filtered levels and the surface: every pass, draw and copy of a record is the number
            worked out here, nothing else is named, and at rest no frame is counted.
  alone     one item's share alone, beside a heavier one that draws in the same frames, and alone again: the same work a
            frame each time, the window's the sum of the shares, each under its own label. The control: the item with one
            more pass is another number.
  kept      records that keep the picture they hold: no frame, no total and no share holds one, alone and beside an item
            that draws in the same frames, and the last frame is still the one that drew. How many there were is asked
            of the item itself.

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/frame_work_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\SRPSS_Keep\\vulkan_validation_layers [--apis vulkan opengl]
Evidence: .artifacts/evidence/native_core/frame_work/<date>_<label>/summary.json. The verdict is the last line.
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import round_harness  # noqa: E402
from round_harness import APIS, Bench, Run  # noqa: E402
import scene_target_check as stc  # noqa: E402
from spared_work_check import FACE_FRAG, LOOK_FRAG  # noqa: E402

SIDE, FACES = 32, 6
LEVELS = SIDE.bit_length()
#: Counts of how the work was handed over, not of what it is: named, never foretold here.
CARRIED = {"update_batches", "upload_bytes", "barriers"}
RECORDS = 6


def cube_work(bench: Bench) -> dict:
    """One record of :func:`cube_program`: its faces, every level below them face by face, the surface; a level's faces
    are drawn beside the cube and copied into it. A cleared target costs a draw of its own: each face, and the surface on
    Vulkan (OpenGL's pass clears it as it begins; mode_content.cpp's passClears)."""
    filtered = FACES * (LEVELS - 1)
    passes = FACES + filtered + 1
    return {"render_passes": passes, "draws": passes + FACES + (1 if bench.vulkan else 0), "copies": filtered}


def bake(folder: Path, _rounds: tuple[str, ...]) -> dict:
    import probe_rings

    texts = {"look": LOOK_FRAG, **{f"face{f}": FACE_FRAG % {"face": f} for f in range(FACES)}}
    return {name: probe_rings.bake(text, f"work_{name}.frag", folder) for name, text in texts.items()}


def cube_program(bench: Bench):
    from rendering.native.mode import ModePass, ModeTarget, PrefilterStep, TargetAttachment

    cube = ModeTarget("probe", (TargetAttachment("colour", "rgba16f"),), size=(SIDE, SIDE), cube=True,
                      allocation="exact")
    faces = [ModePass(f"face{f}", bench.packs[f"face{f}"], "replace", target="probe", face=f) for f in range(FACES)]
    return (*faces, PrefilterStep("filter", "probe"), ModePass("show", bench.packs["face0"], "replace")), (cube,)


def flat_program(bench: Bench, *, fills: int = 1):
    """``fills`` passes over one target, then the surface that shows it."""
    from rendering.native.mode import ModePass, ModeTarget, PassSampler, TargetAttachment

    scene = ModeTarget("scene", (TargetAttachment("colour", "rgba16f"),))
    passes = [ModePass(f"fill{k}", bench.packs[f"face{k}"], "replace", target="scene") for k in range(fills)]
    show = ModePass("show", bench.packs["look"], "replace", samplers=(
        PassSampler("u_scene", "scene.colour", "nearest"),))
    return (*passes, show), (scene,)


_turns = itertools.count(1)


def _turned() -> dict:
    return {"u_turn": 0.01 * next(_turns)}


def _until_drawn(run: Run, mode) -> None:
    """Its pipelines are made and its whole program was recorded: a readback of its targets has come."""
    mode.read_targets()
    mode.update()
    for _frame in range(600):
        run.host.frames(1)
        if mode.target_pixels() is not None:
            return
    raise RuntimeError("the item did not draw")


def _driven(run: Run, modes) -> dict:
    """Every mode's settings turned ``RECORDS`` times: label -> its share's work over that stretch, "" the window's."""
    run.host.frames(3)
    before = run.host.work_counts()
    for _record in range(RECORDS):
        for mode in modes:
            mode.settings(_turned())
        run.host.frames(1)
    run.host.frames(3)
    after = run.host.work_counts()
    was = {share.label: share for share in before.shares}
    return {"": after.since(before), **{share.label: share.since(was[share.label]) for share in after.shares}}


def _kept(run: Run, mode, settings: dict, beside=None) -> tuple:
    """``RECORDS`` records of ``mode`` that keep its picture (its ``settings`` changed and given back before the frame),
    ``beside`` drawing in the same frames: how many it kept, and the readings before and after."""
    run.host.frames(3)
    held, before = mode.state()["still_kept"], run.host.work_counts()
    for _record in range(RECORDS):
        mode.settings(_turned())
        mode.settings(settings)
        if beside is not None:
            beside.settings(_turned())
        run.host.frames(1)
    run.host.frames(3)
    return int(mode.state()["still_kept"] - held), before, run.host.work_counts()


def _named(work: dict) -> dict:
    return {name: value for name, value in work.items() if value and name not in CARRIED}


def round_known(bench: Bench) -> dict:
    passes, targets = cube_program(bench)
    with Run(bench, passes, targets, _turned()) as run:
        run.scene.mode.composite.label("cube")
        _until_drawn(run, run.scene.mode)
        work = _driven(run, (run.scene.mode,))
        rested = run.host.work_counts().frames
        run.host.frames(5)
        still = run.host.work_counts()
    a_frame, expected = work["cube"].per_frame(), cube_work(bench)
    checks = {"every_record_was_counted": work["cube"].frames == work[""].frames == RECORDS,
              "its_work_is_what_was_worked_out_by_hand": _named(a_frame) == expected,
              "its_uploads_are_counted": a_frame.get("upload_bytes", 0) > 0,
              "at_rest_no_frame_is_counted": still.frames == rested and _named(still.last) == expected}
    return round_harness.verdict(checks, {"expected": expected, "a_frame": a_frame, "last": still.last})


def round_alone(bench: Bench) -> dict:
    passes, targets = flat_program(bench)
    with Run(bench, passes, targets, _turned()) as run:
        first = run.scene.mode
        first.composite.label("first")
        _until_drawn(run, first)
        alone = _driven(run, (first,))
        beside = bench.core.mode(run.scene.content)
        beside.composite.set(rect=[0.0, 0.0, 64.0, 64.0], coverage=None, quarters=0, visible=True)
        beside.still()
        beside.composite.label("beside")
        heavier, its_targets = cube_program(bench)
        beside.program(heavier, _turned(), targets=its_targets)
        beside.card(stc._card((64, 64), 1.0))
        _until_drawn(run, beside)
        together = _driven(run, (first, beside))
        beside.composite.destroy()
        run.host.frames(3)
        again = _driven(run, (first,))
        more, its_targets = flat_program(bench, fills=2)
        first.program(more, _turned(), targets=its_targets)
        _until_drawn(run, first)
        control = _driven(run, (first,))
    facts = {name: {label: work.per_frame() for label, work in got.items()} for name, got in
             (("alone", alone), ("together", together), ("again", again), ("control", control))}
    mine = facts["alone"]["first"]
    shares = [work for label, work in together.items() if label]
    checks = {"an_items_work_is_its_own_whatever_draws_beside_it": bool(mine) and facts["together"]["first"] == mine,
              "and_after_the_other_left": facts["again"]["first"] == mine and "beside" not in again,
              "the_window_is_the_sum_of_its_shares": together[""].total == {
                  name: sum(share.total[name] for share in shares) for name in together[""].total},
              "the_other_is_counted_under_its_own_name": _named(facts["together"].get("beside", {}))
              == cube_work(bench),
              "control_one_more_pass_is_another_number": facts["control"]["first"]["draws"] == mine["draws"] + 1}
    return round_harness.verdict(checks, facts)


def round_kept(bench: Bench) -> dict:
    passes, targets = flat_program(bench)
    settings = _turned()
    with Run(bench, passes, targets, settings) as run:
        first = run.scene.mode
        first.composite.label("first")
        _until_drawn(run, first)
        alone, before, after = _kept(run, first, settings)
        beside = bench.core.mode(run.scene.content)
        beside.composite.set(rect=[0.0, 0.0, 64.0, 64.0], coverage=None, quarters=0, visible=True)
        beside.still()
        beside.composite.label("beside")
        beside.program(passes, _turned(), targets=targets)
        beside.card(stc._card((64, 64), 1.0))
        _until_drawn(run, beside)
        together, was, now = _kept(run, first, settings, beside)
        drawn = _driven(run, (first,))
    shares = [{share.label: share for share in reading.shares} for reading in (was, now)]
    window, drew = now.since(was), shares[1]["beside"].since(shares[0]["beside"])
    facts = {"kept": {"alone": alone, "beside_another": together}, "frames": {"before": before.frames, "after": after.frames},
             "last": after.last, "window": window.per_frame(), "beside": drew.per_frame()}
    checks = {"it_kept_its_picture_at_every_record": alone == together == RECORDS,
              "a_kept_record_is_no_frame": after == before and after.last["draws"] > 0,
              "nor_part_of_the_frame_another_drew": window.frames == drew.frames == RECORDS and window.total == drew.total
              and shares[1]["first"] == shares[0]["first"],
              "control_a_changed_picture_is_a_frame": drawn["first"].frames == RECORDS}
    return round_harness.verdict(checks, facts)


HARNESS = round_harness.Harness(
    script=Path(__file__).resolve(), doc=__doc__, title="FRAME WORK", evidence="frame_work", bake=bake,
    rounds={"known": (round_known, APIS), "alone": (round_alone, APIS), "kept": (round_kept, APIS)})


def main(argv: list[str] | None = None) -> int:
    return round_harness.main(HARNESS, argv)


if __name__ == "__main__":
    raise SystemExit(main())
