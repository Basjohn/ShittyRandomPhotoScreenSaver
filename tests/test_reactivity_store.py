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
from tests._native_module import BUILT as MODULE_BUILT, MODULE_DIR, NOT_BUILT  # noqa: E402
BUILT = MODULE_BUILT
AT = 100

needs_module = pytest.mark.skipif(
    not BUILT, reason=NOT_BUILT)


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
    for repository in (None, rs.STORE):                     # pixels are compared before against after, never stored
        with pytest.raises(rs.Refused, match="--against"):
            rs.path("bubble", "P", "vulkan", repository)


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


def test_accepted_speckle_passes_isolated_frames_of_a_named_mode_only():
    assert rs.speckle_frames("waveform_ribbon") == 2 and rs.speckle_frames("extruded_spectrum") == 0
    hashes = _column(30, "p")
    stored = {"hashes": "".join(hashes)}
    one = list(hashes)
    one[12] = rs.digest("speckle", "12")
    result = rs.compare_p(stored, one, speckle=2)
    assert result["pass"] and result["accepted_speckle_frames"] == [12]
    assert result["rule"] == "byte identity, accepted speckle" and result["differing_frames"] == 1
    two = list(one)
    two[20] = rs.digest("speckle", "20")
    assert rs.compare_p(stored, two, speckle=2)["accepted_speckle_frames"] == [12, 20]
    assert rs.compare_p(stored, hashes, speckle=2)["accepted_speckle_frames"] == []
    # Controls: without the allowance it is byte identity; neighbouring frames (a change carrying on) fail; a third
    # isolated frame fails; a frame fewer fails.
    assert not rs.compare_p(stored, one)["pass"]
    carried = list(hashes)
    carried[12], carried[13] = rs.digest("change", "12"), rs.digest("change", "13")
    result = rs.compare_p(stored, carried, speckle=2)
    assert not result["pass"] and result["first_differing_frame"] == 12 and result["accepted_speckle_frames"] == []
    three = list(two)
    three[25] = rs.digest("speckle", "25")
    assert not rs.compare_p(stored, three, speckle=2)["pass"]
    assert not rs.compare_p(stored, one[:-1], speckle=2)["pass"]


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


def test_every_material_has_a_distinct_key():
    for mode in rs.TIERS:
        runs = rs.material(mode)
        keys = [rs.material_key(item) for item in runs]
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
    # A deferred mode has no baseline and is refused one (``scoped_material``): it has no settings to be judged on yet.
    assert all(rs.fixture(mode) is not None for mode, level in rs.TIERS.items()
               if level == 1 and mode not in rs.DEFERRED_MODES)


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


def test_extruded_bubble_sentinels_cover_production_choice_offers():
    from core.settings.visualizer_mode_settings import Choice, require_mode_settings
    from tools.visualizer_replay.reactivity_settings import projected_presentation, resolved_configuration
    from widgets.spotify_visualizer.config_applier import extruded_bubble_parameters

    mode = 'extruded_bubble'
    sentinels = rs.SENTINELS[mode]
    assert len({s.name for s in sentinels}) == len(sentinels)
    assert len({s.run for s in sentinels}) == len(sentinels)
    assert all(s.layers and set(s.layers) <= {'L', 'P'} for s in sentinels)
    keys = ('extruded_bubble_light_type', 'extruded_bubble_lighting_coverage',
            'extruded_bubble_emission_geometry')
    controls = {c.key: c for c in require_mode_settings(mode).controls if isinstance(c, Choice)}
    actual = [extruded_bubble_parameters(projected_presentation(resolved_configuration(mode, run)))
              for run in ('', *(s.run for s in sentinels))]
    for key in keys:
        assert {values[key] for values in actual} == set(controls[key].choices)


def test_every_native_program_variant_is_covered_or_fails_closed(monkeypatch):
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS

    for mode in set(GENERIC_MODE_PROGRAM_VARIANTS) - set(rs.DEFERRED_MODES):
        assert mode in rs.VARIANT_ENUMERATORS, f"{mode} has several programs; list them"
    assert rs.uncovered_variants("extruded_bubble") == []
    assert rs.uncovered_variants("bubble") == []
    with monkeypatch.context() as bare:                                        # control: Glow Brightness has its case
        bare.setitem(rs.SENTINELS, "bubble", ())
        assert len(rs.uncovered_variants("bubble")) == 1
    # High-only coverage must inspect the production variant, not infer it solely from a tier label.
    from rendering.quick.visualizer import native_route
    original, build = native_route.GENERIC_MODE_PROGRAM_VARIANTS['extruded_bubble']
    monkeypatch.setitem(native_route.GENERIC_MODE_PROGRAM_VARIANTS, 'extruded_bubble', (lambda _s: ('wrong',), build))
    assert rs.uncovered_variants('extruded_bubble')
    monkeypatch.setitem(native_route.GENERIC_MODE_PROGRAM_VARIANTS, 'extruded_bubble', (original, build))
    # A multi-program mode nobody enumerated fails closed.
    monkeypatch.delitem(rs.VARIANT_ENUMERATORS, "bubble")
    assert rs.uncovered_variants("bubble") == ["bubble: program variants not enumerated"]


def test_each_acceptance_fixture_names_its_mode_and_tier():
    for mode in rs.FIXTURES:
        document = json.loads(rs.fixture(mode).read_text(encoding="utf-8"))
        assert document["mode"] == mode and document["acceptance_fixture"]["tier"] == rs.tier(mode)
        identity = rs.fixture_identity(mode)
        assert identity["fixture"] == rs.fixture(mode).name and len(identity["sha256"]) == 64


def test_oscilloscope_coverage_resolves_fixture_and_declared_edge(tmp_path, monkeypatch):
    """A tier label cannot hide a changed Slider-selected native program."""
    from rendering.quick.visualizer import native_route
    from tools.visualizer_replay.reactivity_settings import resolved_configuration

    fixture = tmp_path / 'scope.json'

    def save(glow):
        fixture.write_text(json.dumps({
            'mode': 'oscilloscope', 'acceptance_fixture': {'tier': rs.tier('oscilloscope')},
            'snapshot': {'widgets': {'spotify_visualizer': {'mode': 'oscilloscope', 'osc_glow': glow}}},
        }), encoding='utf-8')

    monkeypatch.setattr(rs, 'fixture', lambda _mode: fixture)
    monkeypatch.setitem(rs.SENTINELS, 'oscilloscope', ())
    save(.7)
    missing_off = ['oscilloscope: variant False (Glow off) has no sentinel']
    assert rs.uncovered_variants('oscilloscope') == missing_off
    sentinel = rs.Sentinel('glow_off', ':osc_glow=0', ('test_take', 'test_branch'), ('L', 'P'))
    monkeypatch.setitem(rs.SENTINELS, 'oscilloscope', (sentinel,))
    assert rs.uncovered_variants('oscilloscope') == []
    # Control: miswiring the actual production predicate leaves off uncovered.
    predicate, build = native_route.GENERIC_MODE_PROGRAM_VARIANTS['oscilloscope']
    monkeypatch.setitem(native_route.GENERIC_MODE_PROGRAM_VARIANTS, 'oscilloscope', (lambda _s: True, build))
    assert rs.uncovered_variants('oscilloscope') == missing_off
    monkeypatch.setitem(native_route.GENERIC_MODE_PROGRAM_VARIANTS, 'oscilloscope', (predicate, build))
    # Control: the actual fixture, rather than CANONICAL_DETAIL, selects on/off.
    save(0.)
    assert rs.uncovered_variants('oscilloscope') == ['oscilloscope: variant True (Glow on) has no sentinel']
    assert resolved_configuration('oscilloscope').visualizer['osc_glow'] == 0.


def test_oscilloscope_reachability_refuses_a_dropped_presentation_setting(monkeypatch):
    from widgets.spotify_visualizer import config_applier
    from tools.visualizer_replay.reactivity_settings import resolved_configuration

    original = config_applier.apply_presentation_vis_mode_kwargs

    def drop_glow(state, values):
        original(state, {key: value for key, value in values.items() if key != 'osc_glow'})

    monkeypatch.setattr(config_applier, 'apply_presentation_vis_mode_kwargs', drop_glow)
    with pytest.raises(rs.Refused, match='presentation parameter projection'):
        rs._osc_variant_of_configuration(resolved_configuration('oscilloscope', ':osc_glow=0'))


def test_oscilloscope_resolved_branches_keep_draw_and_attachment_dependencies():
    from rendering.native.mode import BloomStep, CompositeStep, ModePass
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS
    from tools.visualizer_replay.reactivity_settings import resolved_configuration

    _predicate, build = GENERIC_MODE_PROGRAM_VARIANTS['oscilloscope']
    # The committed fixture is resolved, never replaced by a mutable preset.
    canonical = resolved_configuration('oscilloscope')
    for run in ('', ':osc_glow=0'):
        variant = rs._osc_variant_of_configuration(resolved_configuration('oscilloscope', run))
        program = build(variant)
        beam = next(p for p in program['passes'] if isinstance(p, ModePass) and p.name == 'oscilloscope_beam')
        assert beam.geometry.instances == 'osc_segments'
        assert {a.name for a in program['targets'][0].colour} == ({'colour', 'emission'} if variant else {'colour'})
        assert any(isinstance(p, BloomStep) for p in program['passes']) == variant
        assert {p.form for p in program['passes'] if isinstance(p, CompositeStep)} == ({'overlay_glow'} if variant else {'overlay'})
    assert rs._osc_variant_of_configuration(canonical) == (canonical.visualizer['osc_glow'] > 0)


def _timed_store(folder: Path, mode: str, runs, wall_s: float) -> None:
    """``runs`` stored in ``folder`` on L and on every judged P backend, each measured at ``wall_s``."""
    columns = {"record": _column(4, "r")}
    for item in runs:
        if isinstance(item, dict):
            key, seconds = rs.material_key(item), item['_seconds']
        else:
            take, run, seconds = item
            key = rs.run_key(take, run)
        rs.store_run(rs.path(mode, "L", store=folder), mode=mode, layer="L", api=None, key=key,
                     entry={**_l_entry(columns), "seconds": seconds, "wall_s": wall_s})
        for api in rs.P_APIS[mode]:
            rs.store_run(rs.path(mode, "P", api, folder), mode=mode, layer="P", api=api, key=key,
                         entry={"hashes": "".join(_column(4, "p")), "seconds": seconds, "wall_s": wall_s,
                                "delivery_wall_s": wall_s * 0.1,
                                "render": {"presentation": rs.P_PRESENTATIONS.get(mode)}})


def test_an_invocation_past_the_limit_is_refused_with_the_scoped_command_unless_full(tmp_path):
    mode = "bubble"
    runs = [{**item, 'layers': ['L', 'P'], '_seconds': rs.CANONICAL_SECONDS}
            for item in rs.material(mode) if item['role'] == 'canonical']
    each = rs.FULL_LIMIT_S / (len(runs) * (1 + len(rs.P_APIS[mode]))) * 1.2     # over full, below milestone limit
    _timed_store(tmp_path, mode, runs, each)
    one = runs[:1]
    plan = rs.guard(mode, "compare", one, ["L"], rs.P_APIS[mode], store=tmp_path)
    assert plan["total_s"] == pytest.approx(each, abs=0.1) and plan["total_s"] <= rs.FULL_LIMIT_S
    assert one[0]['recording'] in rs.describe(plan)
    # The whole set with P: refused, the message naming the plan and the one-take L command.
    with pytest.raises(rs.TooCostly) as refused:
        rs.guard(mode, "compare", runs, ["L", "P"], rs.P_APIS[mode], store=tmp_path)
    message = str(refused.value)
    assert "--full" in message and "--layers L" in message and f"--recording {runs[0]['recording']}" in message
    assert rs.guard(mode, "compare", runs, ["L", "P"], rs.P_APIS[mode], store=tmp_path, full=True,
                    milestone_reason='test selected full milestone')["total_s"] > \
        rs.FULL_LIMIT_S
    # A capture draws Vulkan twice, and a run not stored is estimated at the mode's measured rate.
    capture = rs.estimate(mode, "capture", one, ["L", "P"], ("vulkan",), store=tmp_path)
    assert capture["runs"][0]["parts_s"]["vulkan"] == pytest.approx(2 * each, abs=0.1)
    new = rs.estimate(mode, "capture", (("another_take", "", 30.0),), ["L"], (), store=tmp_path)
    rate = each * len(runs) / sum(item['_seconds'] for item in runs)        # wall time per take second
    assert new["total_s"] == pytest.approx(rate * 30.0, abs=0.1)
    # Nothing measured to go by: the cost is unknown, which needs --full too.
    with pytest.raises(rs.TooCostly):
        rs.guard(mode, "capture", one, ["L"], (), store=tmp_path / "empty")


def test_a_run_that_cannot_judge_is_refused_before_anything_runs(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as layer_l

    unjudged = next(api for api in ("opengl", "vulkan") if api not in rs.P_APIS["extruded_bubble"])
    runs = [{**rs.material('extruded_bubble')[0], '_seconds': 60.0}]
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
    monkeypatch.setitem(rs.P_APIS, "bubble", ("opengl",))
    item = rs.material('bubble')[0]
    seconds = 60.0
    key = rs.material_key(item)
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


def test_window_digest_compares_absolute_input_after_warmup():
    from tools.visualizer_replay import native_record_identity as identity
    mirror = identity.IdentityMirror(identity.MODES['bubble'], None, switch_input=10, out=None, window=(2, 4))
    mirror._native = lambda **_kwargs: {'drawn': False}
    mirror.expect = {'record': [rs.ZERO, rs.ZERO]}
    for index in range(5):
        mirror.frame(index)
    assert mirror.digests.entry()['inputs'] == 2
    mirror = identity.IdentityMirror(identity.MODES['bubble'], None, switch_input=10, out=None, window=(2, 4))
    mirror._native = lambda **_kwargs: {'drawn': False}
    mirror.expect = {'record': [rs.ZERO, rs.digest('changed')]}
    mirror.frame(0)
    mirror.frame(1)
    mirror.frame(2)
    with pytest.raises(identity.FirstDifference) as error:
        mirror.frame(3)
    assert error.value.index == 3


def test_acceptance_fixture_is_loaded_and_validated(tmp_path):
    from tools.visualizer_replay import native_record_identity as identity
    file = tmp_path / 'fixture.json'
    file.write_text(json.dumps({'mode': 'bubble', 'acceptance_fixture': {'tier': rs.tier('bubble')}, 'snapshot': {'widgets': {'spotify_visualizer': {'a_setting': 42}}}}), encoding='utf-8')
    # A fixture is loaded input: the loader is its load seam, so it returns the section as migrated at load
    # (proposal 5), its own values kept.
    from core.settings.visualizer_migrations import migrate_visualizer_section
    loaded = identity.load_settings_fixture(file, 'bubble')
    assert loaded['a_setting'] == 42
    assert loaded == migrate_visualizer_section({'a_setting': 42})
    with pytest.raises(ValueError):
        identity.load_settings_fixture(file, 'sphere')


def test_store_preflight_refuses_unproven_old_references_before_replay(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity
    monkeypatch.setattr(rs, 'guard', lambda *a, **kw: {'total_s': 0, 'runs': []})
    monkeypatch.setattr(rs, 'describe', lambda plan: 'plan')
    monkeypatch.setattr(identity, 'run', lambda *a, **kw: pytest.fail('replay started'))
    out = tmp_path / 'out'
    with pytest.raises(rs.Refused, match='provenance'):
        identity.baseline_runs('bubble', 'compare', [('take', '', 1)], out=out, module_dir=tmp_path, store=tmp_path)
    assert not out.exists()


def test_acceptance_fixture_survives_activation_and_sentinel_uses_canonical_detail():
    from tools.visualizer_replay import native_record_identity as identity
    from tools.visualizer_replay.owner_worker_gate import activation_inputs
    mode = 'extruded_bubble'
    fixture = identity.load_settings_fixture(rs.fixture(mode), mode)
    settings = identity.acceptance_settings(mode, '', fixture)
    resolved = activation_inputs({'spotify_visualizer': settings}, mode)['resolved_activation'].resolved_config
    key = 'extruded_bubble_light_strength'
    assert resolved[key] == fixture[key]
    detail = identity.acceptance_configuration(mode, ':scene3d_detail=High', fixture)
    assert detail.presentation.scene3d_detail == rs.CANONICAL_DETAIL
    assert 'scene3d_detail' not in detail.visualizer
    assert detail.visualizer[key] == settings[key]
    with pytest.raises(ValueError):
        identity.acceptance_settings(mode, ':scene3d_detail=unknown', fixture)
    with pytest.raises(ValueError, match='outside the proof scope'):
        identity.acceptance_configuration(mode, ':scene3d_detail=Balanced', fixture)


def test_material_selection_rejects_unselected_and_distinguishes_windows():
    from tools import recording_corpus as corpus
    manifest = corpus.load_manifest()
    canonical = rs.select_material('bubble', recording='human_heavy1', manifest=manifest)[0]
    challenge = rs.select_material('bubble', recording='samesea_sustainedchallenge', window='sustained_smoothing', manifest=manifest)[0]
    assert rs.material_key(canonical) != rs.material_key(challenge)
    manifest['recordings']['anything_mixed2']['windows']['bubble_radius_excursion']['start_input'] = None
    with pytest.raises(rs.Refused):
        rs.select_material('bubble', all_material=True, manifest=manifest)
    with pytest.raises(rs.Refused):
        rs.select_material('bubble', recording='anything_mixed2', window='bubble_radius_excursion', manifest=manifest)


def test_changed_module_artifact_fails_provenance(tmp_path):
    module = tmp_path / '_srpss_native_core.pyd'
    module.write_bytes(b'one')
    manifest = {'commit': 'abc', 'files': {module.name: {'sha256': __import__('hashlib').sha256(b'one').hexdigest()}}}
    (tmp_path / 'remote_build_manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    assert rs.module_identity({}, tmp_path)['sha256'] == manifest['files'][module.name]['sha256']
    module.write_bytes(b'two')
    with pytest.raises(ValueError, match='SHA-256'):
        rs.module_identity({}, tmp_path)


def test_structured_cost_uses_window_identity_and_independent_p_only_delivery_cost(tmp_path):
    item = {'role': 'branch:x', 'recording': 'take', 'window': 'w', 'run': ':x', 'layers': ['P'], '_seconds': 40.0}
    key = rs.material_key(item)
    rs.store_run(rs.path('bubble', 'P', 'vulkan', tmp_path), mode='bubble', layer='P', api='vulkan', key=key,
                 entry={'hashes': ''.join(_column(4, 'p')), 'wall_s': 12.0, 'delivery_wall_s': 8.0, 'seconds': 40.0,
                        'render': {'presentation': rs.P_PRESENTATIONS['bubble']}})
    plan = rs.estimate('bubble', 'compare', [item], ['P'], ('vulkan',), store=tmp_path)
    assert plan['runs'][0]['key'] == key
    assert plan['runs'][0]['parts_s'] == {'delivery_cpu': 8.0, 'vulkan': 12.0}
    assert plan['total_s'] == 20.0
    another = {**item, 'window': 'other'}
    assert rs.material_key(another) != key


def test_milestone_reason_required_above_fifteen_minutes(tmp_path):
    runs = [('take', '', 60.0)]
    _timed_store(tmp_path, 'bubble', runs, 901.0)
    with pytest.raises(rs.TooCostly, match='milestone'):
        rs.guard('bubble', 'compare', runs, ['L'], (), store=tmp_path, full=True)
    assert rs.guard('bubble', 'compare', runs, ['L'], (), store=tmp_path, full=True,
                    milestone_reason='documented milestone decision')['total_s'] == 901.0


def test_capture_is_staged_and_controls_cannot_poison_reference(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity
    target = rs.path('bubble', 'L', store=tmp_path)
    target.write_bytes(b'old-reference')
    def fake(mode, action, runs, *, store, **kwargs):
        rs.path(mode, 'L', store=store).write_bytes(b'new-reference')
        return {'pass': False}
    monkeypatch.setattr(identity, '_baseline_runs', fake)
    kwargs = dict(out=tmp_path / 'out', module_dir=tmp_path, store=tmp_path, reason='test')
    runs = [{'layers': ['L']}]
    assert not identity.baseline_runs('bubble', 'capture', runs, **kwargs)['pass']
    assert target.read_bytes() == b'old-reference'
    with pytest.raises(rs.Refused, match='controls'):
        identity.baseline_runs('bubble', 'capture', [], controls=(('drop', 1),), **kwargs)
    with pytest.raises(rs.Refused, match='reason'):
        identity.baseline_runs('bubble', 'capture', [], out=tmp_path, module_dir=tmp_path, store=tmp_path)
    assert target.read_bytes() == b'old-reference'
    def succeeded(mode, action, runs, *, store, out, **kwargs):
        rs.save(rs.path(mode, 'L', store=store),
                {'format': rs.FORMAT, 'mode': mode, 'layer': 'L', 'api': None, 'runs': {}})
        out.mkdir()
        return {'pass': True}
    monkeypatch.setattr(identity, '_baseline_runs', succeeded)
    assert identity.baseline_runs('bubble', 'capture', runs, **kwargs)['pass']
    assert rs.load(target)['layer'] == 'L'


def test_runtime_probe_fails_closed_on_bad_or_missing_identity(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity
    from types import SimpleNamespace
    import subprocess
    device = {'device_name': 'gpu', 'driver_version': 1, 'vendor_id': 2, 'device_id': 3,
              'api_version': 4, 'pipeline_cache_uuid': 'a' * 32}
    runtime = {'backend': 'vulkan', 'qt_runtime': 'qt', 'module_abi': 53, 'device': device}
    report = {'material_frames': 0, 'runtime_identity': runtime, 'teardown': {'ok': True}}
    def probe(command, **kwargs):
        output = Path(command[command.index('--out') + 1])
        (output / 'native_stream_player.json').write_text(json.dumps(report), encoding='utf-8')
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    monkeypatch.setattr(subprocess, 'run', probe)
    assert identity._probe_runtime(tmp_path, tmp_path / 'out', 53) == runtime
    report['teardown']['ok'] = False
    with pytest.raises(rs.Refused, match='runtime probe'):
        identity._probe_runtime(tmp_path, tmp_path / 'out', 53)
    report['teardown']['ok'] = True
    report['material_frames'] = 1
    with pytest.raises(rs.Refused, match='runtime probe'):
        identity._probe_runtime(tmp_path, tmp_path / 'out', 53)
    report['material_frames'] = 0
    device.pop('driver_version')
    with pytest.raises(rs.Refused, match='runtime probe'):
        identity._probe_runtime(tmp_path, tmp_path / 'out', 53)
    device['driver_version'] = 1
    monkeypatch.setattr(subprocess, 'run', lambda *a, **kw: SimpleNamespace(returncode=1, stdout='', stderr='failed'))
    with pytest.raises(rs.Refused, match='runtime probe'):
        identity._probe_runtime(tmp_path, tmp_path / 'out', 53)
    def timed_out(*args, **kwargs):
        assert kwargs['timeout'] == 30
        raise subprocess.TimeoutExpired(args[0], kwargs['timeout'])
    monkeypatch.setattr(subprocess, 'run', timed_out)
    with pytest.raises(rs.Refused, match='runtime probe'):
        identity._probe_runtime(tmp_path, tmp_path / 'out', 53)


def test_window_skips_packing_only_when_nothing_consumes_warmup():
    from tools.visualizer_replay import native_record_identity as identity
    calls = []
    mirror = identity.IdentityMirror(identity.MODES['bubble'], None, switch_input=10, out=None, window=(2, 4))
    mirror._native = lambda **kwargs: calls.append(kwargs.get('pack_blocks', True)) or {'drawn': False}
    mirror.frame(0)
    mirror.frame(2)
    assert calls == [False, True]
    calls.clear()
    mirror.controls = {'drop': 999}
    mirror.frame(1)
    assert calls == [True]
    calls.clear()
    mirror.controls = {}
    class Sink:
        def add(self, *_args):
            pass
    mirror.deliveries = Sink()
    mirror.frame(1)
    assert calls == [True]


def test_scoped_command_keeps_window_role_and_never_invents_l_for_p_only(tmp_path):
    item = {'role': 'branch:tier', 'recording': 'take', 'window': 'warm', 'run': ':scene3d_detail=Balanced',
            'layers': ['L', 'P'], '_seconds': 40.0}
    plan = rs.estimate('bubble', 'compare', [item], ['L'], (), store=tmp_path)
    command = rs.scoped_command(plan)
    assert '--window warm' in command and '--role branch:tier' in command and '--run' in command
    item['layers'] = ['P']
    plan = rs.estimate('bubble', 'compare', [item], ['P'], ('vulkan',), store=tmp_path)
    assert 'No selected material admits L' in rs.scoped_command(plan)


def test_warm_drawn_inputs_do_not_make_an_undrawn_window_judgeable():
    from tools.visualizer_replay import native_record_identity as identity
    mirror = identity.IdentityMirror(identity.MODES['bubble'], None, switch_input=10, out=None, window=(2, 4))
    records = iter([{'drawn': True, 'record': b'warm', 'settings': {}, 'card': {}, 'blocks': {}},
                    {'drawn': True, 'record': b'warm', 'settings': {}, 'card': {}, 'blocks': {}},
                    {'drawn': False}, {'drawn': False}])
    mirror._native = lambda **_kwargs: next(records)
    for index in range(4):
        mirror.frame(index)
    assert mirror.counts['first']['compared'] == 2
    assert mirror.selected_drawn == 0
    assert not mirror.selected_judgeable()


def test_acceptance_run_rejects_an_undrawn_window_after_drawn_warmup(monkeypatch):
    from types import SimpleNamespace
    from tools.visualizer_replay import native_record_identity as identity
    from tools.visualizer_replay import owner_worker_gate as gate
    import tools.expanded_visualizer_evidence as evidence
    monkeypatch.setattr(evidence, 'shipped_clip', lambda seconds: SimpleNamespace(name='test', frames=[0, 1, 2, 3]))
    def native(mirror, **kwargs):
        return ({'drawn': True, 'record': b'warm', 'settings': {}, 'card': {}, 'blocks': {}}
                if mirror.index < 2 else {'drawn': False})
    monkeypatch.setattr(identity.IdentityMirror, '_native', native)
    def replay(mode, script, *, scene_mirror, **kwargs):
        for index, _item in enumerate(script):
            scene_mirror.frame(index)
        return {'inputs': len(script), 'final_mode': mode}
    monkeypatch.setattr(gate, 'identity_run', replay)
    report = identity.run('bubble', seconds=1, acceptance=True, window=(2, 4))
    assert report['inputs'] == 4 and report['digests']['inputs'] == 2
    assert report['selected_drawn'] == 0 and not report['complete']


def test_multifile_publication_marker_blocks_after_interruption(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity
    l_file = rs.path('bubble', 'L', store=tmp_path)
    p_file = rs.path('bubble', 'P', 'vulkan', tmp_path)
    l_file.write_bytes(b'old-l')
    p_file.write_bytes(b'old-p')
    def stage(mode, action, runs, *, store, **kwargs):
        for layer, api in (('L', None), ('P', 'vulkan')):
            rs.save(rs.path(mode, layer, api, store),
                    {'format': rs.FORMAT, 'mode': mode, 'layer': layer, 'api': api, 'runs': {}})
        return {'pass': True}
    monkeypatch.setattr(identity, '_baseline_runs', stage)
    original_replace = Path.replace
    def broken_replace(path, target):
        if path.name == p_file.name:
            raise OSError('simulated interrupted publication')
        return original_replace(path, target)
    monkeypatch.setattr(Path, 'replace', broken_replace)
    kwargs = dict(out=tmp_path / 'out', module_dir=tmp_path, store=tmp_path, reason='test', layers=('L', 'P'), apis=('vulkan',))
    runs = [{'layers': ['L', 'P']}]
    with pytest.raises(OSError, match='interrupted'):
        identity.baseline_runs('bubble', 'capture', runs, **kwargs)
    assert rs.load(l_file)['layer'] == 'L' and p_file.read_bytes() == b'old-p'
    marker = tmp_path / '.bubble.publication-incomplete.json'
    assert marker.is_file()
    with pytest.raises(rs.Refused, match='recover'):
        identity.baseline_runs('bubble', 'compare', runs, **kwargs)
    with pytest.raises(rs.Refused, match='recover'):
        identity.baseline_runs('bubble', 'capture', runs, **kwargs)


def test_multifile_capture_failure_does_not_publish(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity
    files = [rs.path('bubble', 'L', store=tmp_path), rs.path('bubble', 'P', 'vulkan', tmp_path)]
    for file in files:
        file.write_bytes(b'old')
    def stage(mode, action, runs, *, store, **kwargs):
        for file in files:
            (store / file.name).write_bytes(b'new')
        return {'pass': False}
    monkeypatch.setattr(identity, '_baseline_runs', stage)
    result = identity.baseline_runs('bubble', 'capture', [{'layers': ['L', 'P']}], out=tmp_path / 'out',
        module_dir=tmp_path, store=tmp_path, reason='test', layers=('L', 'P'), apis=('vulkan',))
    assert not result['pass'] and all(file.read_bytes() == b'old' for file in files)
    assert not (tmp_path / '.bubble.publication-incomplete.json').exists()


def test_reference_runtime_allows_driver_and_qt_patch_changes():
    from tools.visualizer_replay.native_record_identity import _reference_runtime_compatible

    device = {'device_name': 'GPU', 'vendor_id': 1, 'device_id': 2, 'driver_version': 3,
              'api_version': 4, 'pipeline_cache_uuid': 'a' * 32, 'extra': 'preserved'}
    old = {'backend': 'vulkan', 'qt_runtime': '6.12.0', 'module_abi': 57, 'device': device}
    assert _reference_runtime_compatible(old, {**old, 'qt_runtime': '6.12.1'})
    assert _reference_runtime_compatible(old, {**old, 'module_abi': 58})
    assert _reference_runtime_compatible(old, {**old, 'device': {**device, 'driver_version': 6,
                                          'api_version': 7, 'pipeline_cache_uuid': 'b' * 32}})
    for changed in ({'qt_runtime': '6.13.0'}, {'qt_runtime': '7.12.0'}, {'qt_runtime': 'invalid'},
                    {'backend': 'opengl'}, {'new_field': 1},
                    *({'device': {**device, name: value}} for name, value in
                      [('device_id', 8), ('vendor_id', 8), ('device_name', 'other'), ('extra', 'changed')]),
                    {'device': {k: v for k, v in device.items() if k != 'driver_version'}}):
        assert not _reference_runtime_compatible(old, {**old, **changed})


def test_p_runtime_mismatch_is_refused_before_l_replay(tmp_path, monkeypatch, run_on):
    run_on('opengl')       # the store below records no drawn_on: OpenGL-made, so this run is OpenGL's
    import hashlib
    from types import SimpleNamespace
    from tools import recording_corpus as corpus
    from tools.visualizer_replay import native_record_identity as identity
    import rendering.native as native
    from tools.visualizer_replay import native_stream_player as player
    mode = 'oscilloscope'
    item = rs.select_material(mode, recording='nightsolong_acousticsoft1', layers=('P',))[0]
    key = rs.material_key(item)
    fixture = identity.load_settings_fixture(rs.fixture(mode), mode)
    settings_sha = identity.settings_sha256(mode, identity.acceptance_configuration(mode, item['run'], fixture))
    manifest = corpus.load_manifest()
    provenance = {'material_manifest_sha256': identity._material_manifest_sha256(mode, item, manifest),
                  'recording_sha256': corpus.admitted(manifest)[item['recording']]['sha256'],
                  'fixture': rs.fixture_identity(mode), 'settings_sha256': settings_sha, 'material': item}
    rs.store_run(rs.path(mode, 'P', 'vulkan', tmp_path), mode=mode, layer='P', api='vulkan', key=key,
                 entry={'hashes': ''.join(_column(4, 'p')), 'module': {'abi': 53, 'sha256': 'old'},
                        'provenance': provenance, 'runtime_identity': {'old': True, 'module_abi': 53},
                        'render': player.render_definition('card', None, {'mode': mode,
                            'presentation': identity.normalize_delivery_presentation(mode, rs.P_PRESENTATIONS[mode])})})
    monkeypatch.setattr(native, 'load', lambda *_: SimpleNamespace(info={'abi': 53}))
    monkeypatch.setattr(rs, 'module_identity', lambda *_: {'abi': 53, 'sha256': 'new', 'commit': 'new'})
    calls = []
    monkeypatch.setattr(corpus, 'require_verified', lambda *args: calls.append('corpus'))
    monkeypatch.setattr(corpus, 'manifest_digest', lambda: 'manifest')
    monkeypatch.setattr(rs, 'guard', lambda *a, **kw: {'total_s': 1})
    monkeypatch.setattr(identity, '_probe_runtime', lambda *a: calls.append('probe') or {'new': True})
    monkeypatch.setattr(identity, 'run', lambda *a, **kw: pytest.fail('L replay started'))
    with pytest.raises(rs.Refused, match='runtime identity'):
        identity.baseline_runs(mode, 'compare', [item], out=tmp_path / 'out', module_dir=tmp_path,
                               store=tmp_path, layers=('P',), apis=('vulkan',), full=True)
    assert calls == ['corpus', 'probe']
    old = rs.load(rs.path(mode, 'P', 'vulkan', tmp_path))['runs'][key]
    old['runtime_identity']['module_abi'] = 52
    rs.store_run(rs.path(mode, 'P', 'vulkan', tmp_path), mode=mode, layer='P', api='vulkan', key=key, entry=old)
    with pytest.raises(rs.Refused, match='inconsistent stored module ABI'):
        identity.baseline_runs(mode, 'compare', [item], out=tmp_path / 'out', module_dir=tmp_path,
                               store=tmp_path, layers=('P',), apis=('vulkan',), full=True)
    calls.clear()
    def bad_corpus(*args):
        calls.append('corpus')
        raise corpus.CorpusError('changed recording')
    monkeypatch.setattr(corpus, 'require_verified', bad_corpus)
    with pytest.raises(rs.Refused, match='changed recording'):
        identity.baseline_runs(mode, 'compare', [item], out=tmp_path / 'out', module_dir=tmp_path,
                               store=tmp_path, layers=('P',), apis=('vulkan',), full=True)
    assert calls == ['corpus']


def test_p_only_capture_passes_runtime_and_publishes_after_player_success(tmp_path, monkeypatch, run_on):
    run_on('opengl')       # the stores it reads record no drawn_on: OpenGL-made, so this run is OpenGL's
    from types import SimpleNamespace
    import subprocess
    import rendering.native as native
    from tools import recording_corpus as corpus
    from tools.visualizer_replay import native_record_identity as identity
    mode = 'oscilloscope'
    item = rs.select_material(mode, layers=('P',), recording='nightsolong_acousticsoft1')[0]
    runtime = {'backend': 'vulkan', 'device': {'device_name': 'GPU', 'vendor_id': 1, 'device_id': 2,
               'driver_version': 3, 'api_version': 4, 'pipeline_cache_uuid': 'a' * 32},
               'module_abi': 53, 'qt_runtime': '6.12.0'}
    monkeypatch.setattr(native, 'load', lambda *_: SimpleNamespace(info={'abi': 53}))
    monkeypatch.setattr(rs, 'module_identity', lambda *_: {'abi': 53, 'sha256': 'hash', 'commit': 'commit'})
    monkeypatch.setattr(corpus, 'require_verified', lambda *args: None)
    monkeypatch.setattr(corpus, 'manifest_digest', lambda: 'manifest')
    monkeypatch.setattr(corpus, 'input_seconds', lambda path, indices: {index: 30.0 for index in indices})
    monkeypatch.setattr(rs, 'guard', lambda *a, **kw: {'total_s': 1})
    monkeypatch.setattr(rs, 'describe', lambda plan: 'plan')
    monkeypatch.setattr(identity, '_probe_runtime', lambda *a: runtime)
    observed = {}
    def replay(mode, **kwargs):
        observed['delivery_only'] = kwargs['delivery_only']
        assert kwargs['module_dir'] is None and 'window' not in kwargs and 'expect' not in kwargs
        observed['presentation'] = kwargs['delivery_presentation']
        count = kwargs['capture_end_input'] or 3
        stream = identity.DeliveryStream(kwargs['deliveries'], mode, presentation=kwargs['delivery_presentation'])
        for index in range(count):
            stream.add(index, {'drawn': False})
        stream.close()
        path = kwargs['deliveries'] / 'deliveries.jsonl'
        rows = path.read_text().splitlines()
        rows[-1] = json.dumps({'input': count - 1, 'drawn': True})
        path.write_text('\n'.join(rows) + '\n')
        return {'complete': True, 'inputs': count, 'captured_inputs': count, 'clip_frames': count,
                'drawn_inputs': 1, 'undrawn_inputs': count - 1, 'route_failures': 0, 'resource_failures': 0,
                'presentation': kwargs['delivery_presentation']}
    monkeypatch.setattr(identity, 'run', replay)
    real_subprocess_run = subprocess.run
    def player(command, **kwargs):
        if '--meta' not in command:
            # Not the player: the standard library's own child (Linux's platform.processor() asks ``uname -p``).
            return real_subprocess_run(command, **kwargs)
        output = Path(command[command.index('--out') + 1])
        meta = json.loads(Path(command[command.index('--meta') + 1]).read_text(encoding='utf-8'))
        observed['meta'] = meta
        observed['command'] = command
        folder = Path(command[command.index('--store-dir') + 1])
        key = command[command.index('--key') + 1]
        rs.store_run(rs.path(mode, 'P', 'vulkan', folder), mode=mode, layer='P',
                     api='vulkan', key=key, entry={**meta, 'hashes': ''.join(_column(1, 'p'))})
        (output / 'native_stream_player.json').write_text(json.dumps({'results': {'vulkan': {'frames': 1,
            'pass': True, 'stored_bytes': 1,
            'file': str(rs.path(mode, 'P', 'vulkan', folder))}}, 'children': {}}), encoding='utf-8')
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    monkeypatch.setattr(subprocess, 'run', player)
    report = identity.baseline_runs(mode, 'capture', [item], out=tmp_path / 'out', module_dir=tmp_path,
             store=tmp_path / 'store', scratch=tmp_path / 'scratch', layers=('P',), apis=('vulkan',), reason='test', full=True)
    assert report['pass'] and observed['delivery_only']
    assert 'L' not in report['runs'][rs.material_key(item)]
    assert 'delivery_wall_s' in observed['meta'] and 'l_wall_s' not in observed['meta']
    assert observed['meta']['runtime_identity'] == runtime
    assert observed['presentation'] == rs.P_PRESENTATIONS.get(mode)
    assert observed['command'][observed['command'].index('--scale') + 1] == ('card' if observed['presentation'] else '4k')
    if item['window'] is not None:
        assert int(observed['command'][observed['command'].index('--readback-start-input') + 1]) == item['start_input']
    stored = rs.load(rs.path(mode, 'P', 'vulkan', tmp_path / 'store'))['runs'][rs.material_key(item)]
    assert stored['runtime_identity'] == runtime
    assert stored['os_context'] == observed['meta']['os_context']
    reported = report['runs'][rs.material_key(item)]['P']['results']['vulkan']['file']
    assert Path(reported) == rs.path(mode, 'P', 'vulkan', tmp_path / 'store') and Path(reported).is_file()
    assert not (tmp_path / 'store' / f'.{mode}.publication-incomplete.json').exists()

    # A new driver reaches the player, but an actual pixel difference still fails the comparison.
    from tools.visualizer_replay import native_stream_player
    stored['render'] = native_stream_player.render_definition('card', None, {
        'mode': mode, 'presentation': identity.normalize_delivery_presentation(mode, rs.P_PRESENTATIONS[mode])})
    rs.store_run(rs.path(mode, 'P', 'vulkan', tmp_path / 'store'), mode=mode, layer='P',
                 api='vulkan', key=rs.material_key(item), entry=stored)
    original = rs.path(mode, 'P', 'vulkan', tmp_path / 'store').read_bytes()
    changed = {**runtime, 'module_abi': 54, 'device': {**runtime['device'], 'driver_version': 9,
                                     'pipeline_cache_uuid': 'b' * 32}}
    monkeypatch.setattr(identity, '_probe_runtime', lambda *a: changed)
    import platform
    monkeypatch.setattr(platform, 'platform', lambda: 'Windows-new-test-version')
    monkeypatch.setattr(native, 'load', lambda *_: SimpleNamespace(info={'abi': 54}))
    monkeypatch.setattr(rs, 'module_identity', lambda *_: {'abi': 54, 'sha256': 'new', 'commit': 'new'})
    def different_pixels(command, **kwargs):
        output = Path(command[command.index('--out') + 1])
        (output / 'native_stream_player.json').write_text(json.dumps({'results': {'vulkan': {
            'frames': 1, 'pass': False, 'differing_frames': 1}}, 'children': {}}), encoding='utf-8')
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    monkeypatch.setattr(subprocess, 'run', different_pixels)
    compared = identity.baseline_runs(mode, 'compare', [item], out=tmp_path / 'compare', module_dir=tmp_path,
        store=tmp_path / 'store', scratch=tmp_path / 'scratch', layers=('P',), apis=('vulkan',), full=True)
    assert not compared['pass']
    context = compared['runtime_context']
    assert context['references'][0]['runtime_identity'] == runtime and context['references'][0]['os'] == stored['os_context']
    assert context['current']['runtime_identity'] == changed and context['current']['os'] == 'Windows-new-test-version'
    assert context['references'][0]['os'] != context['current']['os']
    assert compared['module_context']['references'][0]['module']['abi'] == 53
    assert compared['module_context']['current']['abi'] == 54
    assert rs.path(mode, 'P', 'vulkan', tmp_path / 'store').read_bytes() == original


def test_acceptance_p_refuses_target_allocation_only_modes_before_native_work(tmp_path, monkeypatch):
    import rendering.native as native
    from tools.visualizer_replay import native_record_identity as identity
    item = rs.select_material('bubble', recording='human_heavy1', layers=('P',))[0]
    monkeypatch.delitem(rs.P_PRESENTATIONS, 'bubble')
    monkeypatch.setattr(native, 'load', lambda *_: pytest.fail('native work started'))
    with pytest.raises(rs.Refused, match='expanded presentation policy'):
        identity.baseline_runs('bubble', 'capture', [item], out=tmp_path / 'out', module_dir=tmp_path,
                               store=tmp_path / 'store', layers=('P',), reason='test', full=True)


def test_compare_refuses_if_reference_changes_during_replay(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity
    file = rs.path('bubble', 'L', store=tmp_path)
    file.write_bytes(b'old')
    def compare(*args, **kwargs):
        file.write_bytes(b'new')
        return {'pass': True}
    monkeypatch.setattr(identity, '_baseline_runs', compare)
    with pytest.raises(rs.Refused, match='changed during comparison'):
        identity.baseline_runs('bubble', 'compare', [{'layers': ['L']}], out=tmp_path / 'out',
                               module_dir=tmp_path, store=tmp_path, layers=('L',))


def test_unimplemented_p_mode_refuses_before_probe_or_replay(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity
    from tools.visualizer_replay import native_stream_player as player
    mode = next(iter(rs.TIERS))
    # Adapter coverage can be complete. Deliberately remove one to exercise the refusal contract.
    monkeypatch.delitem(player.MODES, mode)
    monkeypatch.setattr(identity, '_probe_runtime', lambda *a: pytest.fail('probe started'))
    monkeypatch.setattr(identity, '_baseline_runs', lambda *a, **kw: pytest.fail('replay started'))
    with pytest.raises(rs.Refused, match='no native stream player adapter'):
        identity.baseline_runs(mode, 'capture', [{'layers': ['P']}], out=tmp_path / 'out', module_dir=tmp_path,
                               store=tmp_path, layers=('P',), apis=('vulkan',), reason='test')


def test_capture_refuses_competing_writer_before_publishing(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity
    target = rs.path('bubble', 'L', store=tmp_path)
    target.write_bytes(b'original')
    output = tmp_path / 'out'
    def competing_writer(mode, action, runs, *, store, out, **kwargs):
        rs.save(rs.path(mode, 'L', store=store),
                {'format': rs.FORMAT, 'mode': mode, 'layer': 'L', 'api': None, 'runs': {}})
        target.write_bytes(b'competing-result')
        out.mkdir()
        (out / 'reactivity_baselines.json').write_text(json.dumps({'pass': True}), encoding='utf-8')
        return {'pass': True}
    monkeypatch.setattr(identity, '_baseline_runs', competing_writer)
    with pytest.raises(rs.Refused, match='changed during capture'):
        identity.baseline_runs('bubble', 'capture', [{'layers': ['L']}], out=output,
                               module_dir=tmp_path, store=tmp_path, reason='test')
    assert target.read_bytes() == b'competing-result'
    assert not (tmp_path / '.bubble.publication-incomplete.json').exists()
    report = json.loads((output / 'reactivity_baselines.json').read_text(encoding='utf-8'))
    assert not report['pass'] and 'changed during capture' in report['error']

def test_waveform_fixed_material_has_distinct_windows_and_stage_sentinel():
    from tools.visualizer_replay.reactivity_settings import resolved_configuration

    mode = 'waveform_ribbon'
    items = rs.material(mode)
    assert rs.material_problems(mode) == []
    assert rs.uncovered_variants(mode) == []
    assert {item['run'] for item in items if item['window'] == 'waveform_stages'} == {'', ':waveform_key_shadow'}
    windows = {item['window']: item for item in items if item['window'] is not None}
    assert set(windows) == {'waveform_pulse_excursion', 'waveform_sustained_width',
                            'waveform_emission_rise', 'waveform_stages'}
    assert all(windows[name]['layers'] == ['L'] for name in windows if name != 'waveform_stages')
    assert windows['waveform_stages']['layers'] == ['L', 'P']
    assert len({rs.material_key(item) for item in items}) == len(items)
    assert rs.fixture(mode).is_file()
    assert resolved_configuration(mode).presentation.scene3d_detail == rs.CANONICAL_DETAIL
    assert rs.P_PRESENTATIONS[mode]['display_pixels'] == [3840, 2160]
    assert rs.P_PRESENTATIONS[mode]['dpr'] == 1.5


def test_capture_retires_only_obsolete_material_per_layer_after_success(tmp_path, monkeypatch, capsys):
    from tools.visualizer_replay import native_record_identity as identity

    mode = 'bubble'
    items = rs.material(mode)
    canonical = next(item for item in items if item['role'] == 'canonical' and 'P' in item['layers'])
    l_only = next(item for item in items if item['role'].startswith('window:') and item['layers'] == ['L'])
    selected_key, retained_key = rs.material_key(canonical), rs.material_key(l_only)
    files = {'L': rs.path(mode, 'L', store=tmp_path), 'P': rs.path(mode, 'P', 'vulkan', tmp_path)}
    for layer, file in files.items():
        api = None if layer == 'L' else 'vulkan'
        rs.store_run(file, mode=mode, layer=layer, api=api, key='old|a|display', entry={'payload': 'obsolete'})
        rs.store_run(file, mode=mode, layer=layer, api=api, key=selected_key, entry={'payload': 'before'})
        rs.store_run(file, mode=mode, layer=layer, api=api, key=retained_key, entry={'payload': 'other'})
    original_l_entry = rs.load(files['L'])['runs'][retained_key]
    def stage(mode, action, runs, *, store, out, **kwargs):
        from tools import recording_corpus as corpus
        out.mkdir(exist_ok=True)
        provenance = {'material': canonical, 'material_manifest_sha256':
                      identity._material_manifest_sha256(mode, canonical, corpus.load_manifest())}
        for layer in ('L', 'P'):
            api = None if layer == 'L' else 'vulkan'
            rs.store_run(rs.path(mode, layer, api, store), mode=mode, layer=layer, api=api,
                         key=selected_key, entry={'payload': 'captured', 'provenance': provenance})
        return {'pass': True, 'runs': {}}
    monkeypatch.setattr(identity, '_baseline_runs', stage)
    report = identity.baseline_runs(mode, 'capture', [canonical], out=tmp_path / 'out', module_dir=tmp_path,
                                    store=tmp_path, reason='test', layers=('L', 'P'), apis=('vulkan',))
    assert rs.load(files['L'])['runs'][retained_key] == original_l_entry
    assert set(rs.load(files['L'])['runs']) == {selected_key, retained_key}
    assert set(rs.load(files['P'])['runs']) == {selected_key}
    assert report['retired_material_keys'] == {files['L'].name: ['old|a|display'],
                                               files['P'].name: sorted(['old|a|display', retained_key])}
    assert json.loads((tmp_path / 'out' / 'reactivity_baselines.json').read_text())['retired_material_keys'] == report['retired_material_keys']
    assert 'retired' in capsys.readouterr().out


def test_comparison_never_retires_obsolete_material(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity

    item = next(item for item in rs.material('bubble') if 'L' in item['layers'])
    file = rs.path('bubble', 'L', store=tmp_path)
    rs.store_run(file, mode='bubble', layer='L', api=None, key='old|a|display', entry={'payload': 'old'})
    before = file.read_bytes()
    monkeypatch.setattr(identity, '_baseline_runs', lambda *a, **kw: {'pass': True})
    result = identity.baseline_runs('bubble', 'compare', [item], out=tmp_path / 'out', module_dir=tmp_path,
                                    store=tmp_path, layers=('L',))
    assert result['pass'] and file.read_bytes() == before


@pytest.mark.parametrize('relevant', [True, False])
def test_capture_refuses_only_mode_relevant_manifest_changes(tmp_path, monkeypatch, relevant):
    from tools import recording_corpus as corpus
    from tools.visualizer_replay import native_record_identity as identity

    mode = 'bubble'
    item = next(item for item in rs.material(mode) if item['role'] == 'canonical' and 'L' in item['layers'])
    key = rs.material_key(item)
    manifest = json.loads(json.dumps(corpus.load_manifest()))
    monkeypatch.setattr(corpus, 'load_manifest', lambda: json.loads(json.dumps(manifest)))
    file = rs.path(mode, 'L', store=tmp_path)
    rs.store_run(file, mode=mode, layer='L', api=None, key='obsolete|a|display', entry={'payload': 'old'})
    before = file.read_bytes()
    output = tmp_path / 'out'
    def stage(mode, action, runs, *, store, out, **kwargs):
        out.mkdir()
        provenance = {'material': item, 'material_manifest_sha256':
                      identity._material_manifest_sha256(mode, item, corpus.load_manifest())}
        rs.store_run(rs.path(mode, 'L', store=store), mode=mode, layer='L', api=None,
                     key=key, entry={'payload': 'new', 'provenance': provenance})
        (out / 'reactivity_baselines.json').write_text(json.dumps({'pass': True}), encoding='utf-8')
        if relevant:
            manifest['recordings'][item['recording']]['sha256'] = 'changed'
        else:
            manifest['recordings'][item['recording']]['windows']['other_mode_only'] = {
                'start_input': 0, 'length': 1, 'modes': {'devcurve': ['L']}, 'selection': 'test'}
        return {'pass': True, 'runs': {}}
    monkeypatch.setattr(identity, '_baseline_runs', stage)
    kwargs = dict(out=output, module_dir=tmp_path, store=tmp_path, reason='test', layers=('L',))
    if relevant:
        with pytest.raises(rs.Refused, match='mode material changed'):
            identity.baseline_runs(mode, 'capture', [item], **kwargs)
        assert file.read_bytes() == before
        assert not json.loads((output / 'reactivity_baselines.json').read_text())['pass']
    else:
        assert identity.baseline_runs(mode, 'capture', [item], **kwargs)['pass']
        assert set(rs.load(file)['runs']) == {key}
    assert not (tmp_path / f'.{mode}.publication-incomplete.json').exists()


def test_capture_refuses_staged_selected_provenance_from_another_manifest(tmp_path, monkeypatch):
    from tools.visualizer_replay import native_record_identity as identity

    mode = 'bubble'
    item = next(item for item in rs.material(mode) if item['role'] == 'canonical' and 'L' in item['layers'])
    file = rs.path(mode, 'L', store=tmp_path)
    file.write_bytes(b'original')
    def stage(mode, action, runs, *, store, **kwargs):
        rs.save(rs.path(mode, 'L', store=store), {'format': rs.FORMAT, 'mode': mode, 'layer': 'L', 'api': None,
                'runs': {rs.material_key(item): {'provenance': {'material': item, 'material_manifest_sha256': 'stale'}}}})
        return {'pass': True}
    monkeypatch.setattr(identity, '_baseline_runs', stage)
    with pytest.raises(rs.Refused, match='selected capture provenance'):
        identity.baseline_runs(mode, 'capture', [item], out=tmp_path / 'out', module_dir=tmp_path,
                               store=tmp_path, reason='test', layers=('L',))
    assert file.read_bytes() == b'original'
    assert not (tmp_path / f'.{mode}.publication-incomplete.json').exists()


def _unnamed_capture(columns: dict[str, list[str]], mode: str, *, layout_moved: bool = False) -> dict:
    from core.visualizer_engine.native_schema import schema_for_mode

    schema = schema_for_mode(mode)
    fingerprint = schema.layout.fingerprint() + ("x" if layout_moved else "")
    return {**_l_entry(columns), "response_view": {"layout_fingerprint": fingerprint, "schema_id": schema.schema_id}}


def test_a_capture_stored_before_names_judges_the_music_driven_state_and_reports_the_rest():
    # 11.2: a feature added after a format 1 capture moves its settings, card and blocks from the first input even
    # when off, so those are reported, never judged; the record is judged while its layout is the captured one.
    columns = {name: _column(40, name[0]) for name in ("record", "settings", "card", "blocks")}
    stored = _unnamed_capture(columns, "oscilloscope")
    newer = {**columns, **{name: _column(40, name[0] + "+") for name in ("settings", "card", "blocks")}}
    result = rs.compare_l(stored, newer, "oscilloscope")
    assert result["identical"] and set(result["not_judged"]) == {"settings", "card", "blocks"}
    assert result["not_judged"]["blocks"]["first"] == 0 and set(result["columns"]) == {"record"}
    # Control: the music-driven state moved at one input is caught there.
    moved = {**newer, "record": list(columns["record"])}
    moved["record"][23] = rs.digest("other")
    result = rs.compare_l(stored, moved, "oscilloscope")
    assert not result["identical"] and result["first_differing_input"] == 23 and result["differing_inputs"] == 1


def test_a_record_whose_layout_changed_since_the_capture_is_not_judged_and_nothing_left_is_never_identical():
    columns = {name: _column(30, name[0]) for name in ("record", "settings", "card", "blocks")}
    stored = _unnamed_capture(columns, "oscilloscope", layout_moved=True)
    result = rs.compare_l(stored, columns, "oscilloscope")
    assert "record" in result["not_judged"] and "layout" in result["not_judged"]["record"]["why"]
    assert result["nothing_judged"] and not result["identical"]
    # The geometry column (the drift's arena writes) is still judged where a mode has one.
    with_geometry = {**columns, "geometry": _column(30, "g")}
    result = rs.compare_l(_unnamed_capture(with_geometry, "oscilloscope", layout_moved=True), with_geometry,
                          "oscilloscope")
    assert set(result["columns"]) == {"geometry"} and result["identical"]
    # Control: a run against a run of today's code (no mode) judges every column.
    changed = {**columns, "blocks": _column(30, "z")}
    assert not rs.compare_l(_l_entry(columns), changed)["identical"]


# --- the store names the graphics API its settings were drawn under (19 Dec) ----------------------------------------
def _stored_under(tmp_path, drawn_on):
    file = rs.path("bubble", "L", store=tmp_path)
    rs.store_run(file, mode="bubble", layer="L", api=None, key="k", entry=_l_entry({"record": _column(4, "r")}),
                 reason="first", drawn_on=drawn_on)
    return file


def test_a_capture_records_the_backend_and_a_compare_on_it_reads_the_store(tmp_path):
    file = _stored_under(tmp_path, "vulkan")
    assert rs.load(file)["drawn_on"] == "vulkan"
    assert rs.check(rs.load(file), drawn_on="vulkan")["runs"]["k"]["inputs"] == 4


def test_a_compare_under_the_other_backend_is_refused_with_the_recapture_named(tmp_path):
    file = _stored_under(tmp_path, "vulkan")
    with pytest.raises(rs.BackendMismatch, match="drawn under vulkan.*re-capture it under opengl"):
        rs.check(rs.load(file), drawn_on="opengl")


def test_a_store_without_the_field_is_the_opengl_routes_and_compares_only_there(tmp_path):
    file = _stored_under(tmp_path, None)                        # made before the field existed
    assert "drawn_on" not in rs.load(file)
    assert rs.check(rs.load(file), drawn_on="opengl")["runs"]["k"]
    with pytest.raises(rs.BackendMismatch, match="OpenGL-made"):
        rs.check(rs.load(file), drawn_on="vulkan")


def test_a_capture_cannot_add_a_run_to_a_store_drawn_under_the_other_backend(tmp_path):
    file = _stored_under(tmp_path, None)
    with pytest.raises(rs.BackendMismatch):
        rs.store_run(file, mode="bubble", layer="L", api=None, key="other",
                     entry=_l_entry({"record": _column(4, "r")}), drawn_on="vulkan")
    assert set(rs.load(file)["runs"]) == {"k"}
