"""The stored reactivity baselines (``tools/visualizer_replay/reactivity_store.py``; the proof guide's section 6): the
store's format and its two judgments, and layer L's native-only digests (``native_record_identity.run``:
no Python renderer) on the shipped Studio clip's 5.5 s. The module-backed tests need the built native core (its GPU-free
block packer) and skip without it.

Controls (run and seen failing): one input's digest changed, a frame count changed, a frame outside the OpenGL noise
floor's margin, and a dropped frame at one input of a native-only run, each caught by the compare.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from rendering.native import loader
from tools.visualizer_replay import reactivity_store as rs

ROOT = Path(__file__).resolve().parents[1]
MODULE_DIR = ROOT / "release" / "native_module"
BUILT = (MODULE_DIR / f"{loader.MODULE_NAME}.pyd").is_file()
AT = 100

needs_module = pytest.mark.skipif(
    not BUILT, reason=f"the native core is not built in this checkout: no release/native_module/{loader.MODULE_NAME}.pyd")


def _column(count: int, seed: str) -> list[str]:
    return [rs.digest(seed, str(i)) for i in range(count)]


def _l_entry(columns: dict[str, list[str]]) -> dict:
    return {"inputs": len(next(iter(columns.values()))),
            "columns": {name: "".join(values) for name, values in columns.items()}}


def test_a_stored_run_survives_the_file_and_keys_by_take_variant_and_placement(tmp_path):
    file = rs.path("bubble", "L", store=tmp_path)
    columns = {"record": _column(40, "r"), "settings": [rs.digest("s")] * 40}
    size = rs.store_run(file, mode="bubble", layer="L", api=None, key=rs.run_key("take", ":b"),
                        entry=_l_entry(columns), reason="first baseline")
    assert size == file.stat().st_size and file.name == "bubble_L.json.xz"
    stored = rs.load(file)
    assert stored["mode"] == "bubble" and stored["digest_bytes"] == rs.DIGEST_BYTES
    run = stored["runs"]["take|b|display"]
    assert run["reason"] == "first baseline" and rs.split(run["columns"]["record"]) == columns["record"]
    # A file holds one mode, layer and backend.
    with pytest.raises(ValueError):
        rs.store_run(file, mode="extruded_bubble", layer="L", api=None, key="k", entry=_l_entry(columns))
    assert rs.path("bubble", "P", "vulkan", tmp_path).name == "bubble_P_vulkan.json.xz"


def test_layer_l_is_byte_identity_with_the_first_differing_input_and_a_count():
    columns = {"record": _column(50, "r"), "blocks": _column(50, "b")}
    stored = _l_entry(columns)
    assert rs.compare_l(stored, columns)["identical"]
    # Control: one input's block digest changed is caught there and nowhere else.
    changed = {**columns, "blocks": list(columns["blocks"])}
    changed["blocks"][17] = rs.digest("other")
    result = rs.compare_l(stored, changed)
    assert not result["identical"] and result["first_differing_input"] == 17 and result["differing_inputs"] == 1
    assert result["columns"]["blocks"] == {"first": 17, "count": 1} and result["columns"]["record"]["count"] == 0
    # Control: a run with an input fewer fails even where every digest it has is equal.
    shorter = {name: values[:-1] for name, values in columns.items()}
    result = rs.compare_l(stored, shorter)
    assert not result["identical"] and result["first_differing_input"] == 49


def test_layer_p_is_byte_identity_unless_a_noise_floor_is_stored():
    hashes = _column(30, "p")
    stored = {"hashes": "".join(hashes)}
    assert rs.compare_p(stored, hashes)["pass"]
    moved = list(hashes)
    moved[5] = rs.digest("x")
    result = rs.compare_p(stored, moved)
    assert not result["pass"] and result["first_differing_frame"] == 5 and result["differing_frames"] == 1
    # Full sha256 hashes (the player's) are judged by their stored prefix.
    assert rs.compare_p(stored, [h + "ff" * 24 for h in hashes])["pass"]


def test_an_opengl_multisampled_run_is_judged_against_twice_its_two_run_floor():
    hashes = _column(40, "p")
    repeat = list(hashes)
    repeat[3] = rs.digest("noise", "3")                     # the floor: one frame differs between the two before runs
    stored = {"hashes": "".join(hashes), "repeat": "".join(repeat)}
    # A frame equal to either stored run passes; two frames matching neither are within twice the floor.
    after = list(repeat)
    after[10], after[20] = rs.digest("noise", "10"), rs.digest("noise", "20")
    result = rs.compare_p(stored, after)
    assert result["pass"] and result["floor_frames"] == 1 and result["outside_floor"] == 2 and result["allowed"] == 2
    assert not result["vacuous"]
    # A floor whose margin covers every frame cannot fail, and says so.
    noisy = {"hashes": "".join(hashes), "repeat": "".join(_column(40, "q"))}
    assert rs.compare_p(noisy, _column(40, "z"))["vacuous"]
    # Control: a third frame outside both stored runs passes the margin.
    after[30] = rs.digest("noise", "30")
    result = rs.compare_p(stored, after)
    assert not result["pass"] and result["first_outside_frame"] == 10 and result["outside_floor"] == 3
    # A floor of zero admits nothing.
    assert not rs.compare_p({"hashes": "".join(hashes), "repeat": "".join(hashes)}, moved_one(hashes))["pass"]


def moved_one(hashes: list[str]) -> list[str]:
    out = list(hashes)
    out[0] = rs.digest("moved")
    return out


def test_one_record_serves_either_side_and_a_stale_or_other_side_store_is_refused(tmp_path):
    columns = {"record": _column(12, "r"), "blocks_read": _column(12, "b")}       # a producer's own column name
    native = rs.path("bubble", "L", store=tmp_path)
    rs.store_run(native, mode="bubble", layer="L", api=None, key="k", entry=_l_entry(columns))
    assert rs.check(rs.load(native))["side"] == "native"
    cache = rs.path("bubble", "L", store=tmp_path / "python")
    rs.store_run(cache, mode="bubble", layer="L", api=None, key="k", entry=_l_entry(columns), side="python",
                 source_key="sources-1")
    stored = rs.check(rs.load(cache), side="python", source_key="sources-1")["runs"]["k"]
    assert rs.compare_l(stored, columns)["identical"]
    # Controls: changed Python sources (a stale cache) and the other side's file are refused, never judged against.
    with pytest.raises(rs.StaleStore):
        rs.check(rs.load(cache), side="python", source_key="sources-2")
    with pytest.raises(rs.StaleStore):
        rs.check(rs.load(cache))
    with pytest.raises(rs.StaleStore):
        rs.store_run(cache, mode="bubble", layer="L", api=None, key="k2", entry=_l_entry(columns), side="python",
                     source_key="sources-2")
    with pytest.raises(ValueError):
        rs.store_run(native, mode="bubble", layer="L", api=None, key="k", entry=_l_entry(columns), side="python")
    # A column only one side names differs at every input.
    result = rs.compare_l(stored, {"record": columns["record"]})
    assert not result["identical"] and result["columns"]["blocks_read"]["count"] == 12


def test_every_accepted_run_has_a_distinct_key():
    for mode, runs in rs.ACCEPTED.items():
        keys = [rs.run_key(take, run) for take, run, _seconds in runs]
        assert runs and len(set(keys)) == len(keys), mode


def test_every_native_mode_has_a_tier_and_a_new_mode_starts_tier_1(monkeypatch):
    from tools.visualizer_replay.owner_worker_gate import modes

    assert rs.tier_problems(modes()) == []
    assert rs.tier("a_mode_added_tomorrow") == 1 == rs.DEFAULT_TIER
    # Control: a demotion without its recorded decision, and a native mode with no explicit tier, are reported.
    monkeypatch.setitem(rs.TIERS, "bubble", 2)
    assert any(p.startswith("bubble:") for p in rs.tier_problems())
    monkeypatch.setitem(rs.TIERS, "bubble", 1)
    monkeypatch.delitem(rs.TIERS, "spectrum")
    assert "spectrum: no explicit tier" in rs.tier_problems(modes())


def test_material_is_admitted_and_each_mode_has_its_tiers_canonical_take():
    from tools import recording_corpus as corpus

    manifest = corpus.load_manifest()
    names = set(corpus.admitted(manifest))
    for mode in rs.TIERS:
        items = rs.material(mode, manifest)
        assert {item["recording"] for item in items} <= names, mode
        full = {item["recording"] for item in items if item["role"] == "canonical"}
        assert full == {take for takes in rs.canonical(mode).values() for take in takes}, mode
        # Every problem is a declared window still to be selected or a run the tools cannot make yet (17 C), never a
        # missing recording, an undeclared window or layer.
        assert all("not yet selected" in p or "section 17 C" in p for p in rs.material_problems(mode, manifest)), mode
    assert all(rs.fixture(mode) is not None for mode, level in rs.TIERS.items() if level == 1)


def test_a_challenge_window_is_fixed_and_reaches_only_the_modes_it_names():
    from tools import recording_corpus as corpus

    manifest = corpus.load_manifest()
    challenges = [(name, window, spec) for name, entry in corpus.admitted(manifest).items()
                  if any(str(r).endswith("challenge") for r in entry["roles"])
                  for window, spec in entry["windows"].items()]
    assert challenges
    for name, window, spec in challenges:
        assert spec["start_input"] is not None, (name, window)          # a challenge is never re-selected
        for mode in rs.TIERS:
            judged = [i for i in rs.material(mode, manifest) if i["recording"] == name and i["window"] == window]
            assert bool(judged) == (mode in spec["modes"]), (mode, name)
            assert all(i["role"] == f"challenge:{window}" and i["layers"] == spec["modes"][mode] for i in judged)
    # Control: a moved window is caught (past the recording's end).
    moved = json.loads(json.dumps(manifest))
    name, window, spec = challenges[0]
    mode = next(iter(spec["modes"]))
    moved["recordings"][name]["windows"][window]["start_input"] = moved["recordings"][name]["inputs"]
    assert any("outside" in p for p in rs.material_problems(mode, moved))


def test_the_old_extruded_bubble_alternate_runs_became_sentinels():
    """Every non-default run the old Extruded Bubble store holds (variant b and the Choice offers) has a sentinel."""
    stored = rs.load(rs.path("extruded_bubble", "L"))["runs"]
    old = {key.split("|")[1] for key in stored} - {"a"}
    assert old
    runs = {rs.variant_label(s.run) for s in rs.SENTINELS["extruded_bubble"]}
    assert old <= runs
    for sentinel in rs.SENTINELS["extruded_bubble"]:
        assert 1 <= len(sentinel.layers) and set(sentinel.layers) <= {"L", "P"}


def test_every_native_program_variant_is_covered_or_fails_closed(monkeypatch):
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS

    assert rs.uncovered_variants("extruded_bubble") == []
    assert rs.uncovered_variants("bubble") == []                             # one program
    # Control: a tier sentinel removed leaves its variant uncovered.
    kept = tuple(s for s in rs.SENTINELS["extruded_bubble"] if s.name != "detail_balanced")
    monkeypatch.setitem(rs.SENTINELS, "extruded_bubble", kept)
    assert len(rs.uncovered_variants("extruded_bubble")) == 1
    # A multi-program mode nobody enumerated fails closed.
    other = next(m for m in GENERIC_MODE_PROGRAM_VARIANTS if m not in rs.VARIANT_ENUMERATORS)
    assert rs.uncovered_variants(other) == [f"{other}: program variants not enumerated"]


def test_each_acceptance_fixture_names_its_mode_and_tier():
    for mode in rs.FIXTURES:
        document = json.loads(rs.fixture(mode).read_text(encoding="utf-8"))
        assert document["mode"] == mode and document["acceptance_fixture"]["tier"] == rs.tier(mode)
        identity = rs.fixture_identity(mode)
        assert identity["fixture"] == rs.fixture(mode).name and len(identity["sha256"]) == 64
    assert rs.fixture_identity("devcurve") == {"code_variant": rs.CODE_VARIANT}


def _timed_store(folder: Path, mode: str, runs, wall_s: float) -> None:
    """``runs`` stored in ``folder`` on L and on every judged P backend, each measured at ``wall_s``."""
    columns = {"record": _column(4, "r")}
    for take, run, seconds in runs:
        key = rs.run_key(take, run)
        rs.store_run(rs.path(mode, "L", store=folder), mode=mode, layer="L", api=None, key=key,
                     entry={**_l_entry(columns), "seconds": seconds, "wall_s": wall_s})
        for api in rs.P_APIS[mode]:
            rs.store_run(rs.path(mode, "P", api, folder), mode=mode, layer="P", api=api, key=key,
                         entry={"hashes": "".join(_column(4, "p")), "seconds": seconds, "wall_s": wall_s})


def test_an_invocation_past_the_limit_is_refused_with_the_scoped_command_unless_full(tmp_path):
    mode = "bubble"
    runs = rs.ACCEPTED[mode]
    each = rs.FULL_LIMIT_S / (len(runs) * (1 + len(rs.P_APIS[mode]))) * 1.5     # the whole set over the limit
    _timed_store(tmp_path, mode, runs, each)
    one = runs[:1]
    plan = rs.guard(mode, "compare", one, ["L"], rs.P_APIS[mode], store=tmp_path)
    assert plan["total_s"] == pytest.approx(each, abs=0.1) and plan["total_s"] <= rs.FULL_LIMIT_S
    assert one[0][0] in rs.describe(plan)
    # The whole set with P: refused, the message naming the plan and the one-take L command.
    with pytest.raises(rs.TooCostly) as refused:
        rs.guard(mode, "compare", runs, ["L", "P"], rs.P_APIS[mode], store=tmp_path)
    message = str(refused.value)
    assert "--full" in message and "--layers L" in message and f"--recording {runs[0][0]}" in message
    assert rs.guard(mode, "compare", runs, ["L", "P"], rs.P_APIS[mode], store=tmp_path, full=True)["total_s"] > \
        rs.FULL_LIMIT_S
    # A capture draws OpenGL twice, and a run not stored is estimated at the mode's measured rate.
    capture = rs.estimate(mode, "capture", one, ["L", "P"], ("opengl",), store=tmp_path)
    assert capture["runs"][0]["parts_s"]["opengl"] == pytest.approx(2 * each, abs=0.1)
    new = rs.estimate(mode, "capture", (("another_take", "", 30.0),), ["L"], (), store=tmp_path)
    rate = each * len(runs) / sum(seconds for _take, _run, seconds in runs)        # wall time per take second
    assert new["total_s"] == pytest.approx(rate * 30.0, abs=0.1)
    # Nothing measured to go by: the cost is unknown, which needs --full too.
    with pytest.raises(rs.TooCostly):
        rs.guard(mode, "capture", one, ["L"], (), store=tmp_path / "empty")


def test_a_run_that_cannot_judge_is_refused_before_anything_runs(tmp_path):
    from tools.visualizer_replay import native_record_identity as layer_l

    unjudged = next(api for api in ("opengl", "vulkan") if api not in rs.P_APIS["extruded_bubble"])
    runs = rs.ACCEPTED["extruded_bubble"][:1]
    for action in ("capture", "compare"):
        with pytest.raises(rs.NoJudge):
            rs.guard("extruded_bubble", action, runs, ["L", "P"], (unjudged,), store=tmp_path, full=True)
    # The tool refuses before it starts a run (no module is even looked for) or makes its evidence folder.
    out = tmp_path / "out"
    with pytest.raises(rs.NoJudge):
        layer_l.baseline_runs("extruded_bubble", "compare", runs, out=out, module_dir=tmp_path / "no_module",
                              store=tmp_path, layers=("L", "P"), apis=(unjudged,), full=True)
    assert not out.exists()
    # A stored floor run whose margin covers every frame is refused on compare; one with a real floor is judged.
    take, run, seconds = rs.ACCEPTED["bubble"][0]
    key = rs.run_key(take, run)
    file = rs.path("bubble", "P", "opengl", tmp_path)
    hashes = _column(10, "p")
    rs.store_run(file, mode="bubble", layer="P", api="opengl", key=key,
                 entry={"hashes": "".join(hashes), "repeat": "".join(hashes[:5] + _column(5, "q")), "seconds": seconds})
    assert rs.vacuous(rs.load(file)["runs"][key])
    with pytest.raises(rs.NoJudge):
        rs.refuse_unjudged("bubble", "compare", [key], ("opengl",), tmp_path)
    rs.store_run(file, mode="bubble", layer="P", api="opengl", key=key,
                 entry={"hashes": "".join(hashes), "repeat": "".join(hashes[:9] + _column(1, "q")), "seconds": seconds})
    assert not rs.vacuous(rs.load(file)["runs"][key])
    rs.refuse_unjudged("bubble", "compare", [key], ("opengl",), tmp_path)


@needs_module
@pytest.mark.parametrize("mode", ["bubble", "extruded_bubble"])
def test_a_native_only_run_is_repeatable_and_a_dropped_frame_is_caught_at_its_input(qt_app, mode):
    from tools.visualizer_replay import native_record_identity as layer_l

    def native(controls=(), expect=None):
        return layer_l.run(mode, seconds=5.5, module_dir=MODULE_DIR, controls=tuple(controls), expect=expect)

    first = native()
    assert first["complete"] and first["stopped_at"] is None          # nothing compared in the run itself
    digests = first["digests"]
    assert set(digests["columns"]) == set(rs.L_COLUMNS) - ({"geometry"} if mode == "bubble" else set())
    drawn = sum(1 for value in rs.split(digests["columns"]["record"]) if value != rs.ZERO)
    halves = first["halves"]
    assert drawn == sum(halves[name]["compared"] for name in halves) > 0
    again = native()
    result = rs.compare_l(digests, {name: rs.split(value) for name, value in again["digests"]["columns"].items()})
    assert result["identical"], result
    dropped = native([("drop", AT)])
    applied = dropped["controls_applied"]["drop"]
    result = rs.compare_l(digests, {name: rs.split(value) for name, value in dropped["digests"]["columns"].items()})
    assert not result["identical"] and result["first_differing_input"] == applied >= AT
    assert result["columns"]["record"]["first"] == applied
    # Compared as it goes: a pass still runs every input; a fail stops at its first differing input.
    expect = {name: rs.split(value) for name, value in digests["columns"].items()}
    matched = native(expect=expect)
    assert matched["stopped_at"] is None and matched["complete"] and matched["digests"]["inputs"] == digests["inputs"]
    stopped = native([("drop", AT)], expect=expect)
    at = stopped["controls_applied"]["drop"]
    assert stopped["stopped_at"]["input"] == at and stopped["digests"]["inputs"] == at + 1 < digests["inputs"]
    assert not stopped["complete"]
