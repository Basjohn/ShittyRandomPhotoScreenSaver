"""Layer L of the fast long-clip proof (``tools/visualizer_replay/native_record_identity.py``): per frame, the record,
settings and blocks the native route delivers against what the Python renderer uses, CPU only, on a short slice (the
shipped Studio clip's 5.5 s, the parity script's shortest). Needs the built native module for the block level (the
core's GPU-free packer); where it is not in this checkout the tests skip and say so.

Controls (run and seen failing): the record's field one ulp up at one input, and one frame that never reaches the core;
each is caught at that input and nowhere else.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from rendering.native import loader
from tools.visualizer_replay.native_record_identity import MODES

ROOT = Path(__file__).resolve().parents[1]
MODULE_DIR = ROOT / "release" / "native_module"
BUILT = (MODULE_DIR / f"{loader.MODULE_NAME}.pyd").is_file()
SECONDS = 5.5
#: Declared in layer L but not yet held to this test's bar (every delivered setting classified, every frame drawn):
#: Waveform Ribbon's declaration leaves at least 31 delivered settings unclassified and 63 of a half's 168 frames undrawn
#: (Current_Plan, "Milestone reds of 29 Nov", side defect). Every other declared mode is parametrized from ``MODES``.
UNPROVEN_HERE = frozenset({"waveform_ribbon"})
#: A mode whose passes split across the rig's two Settings variants runs both (Neon Lake: the sky, sun and rays in
#: ``a``; the marks in ``b``); its declared passes are judged over their union.
VARIANTS = {"shockwave_grid": ("a", "b")}
AT = 100

needs_module = pytest.mark.skipif(
    not BUILT, reason=f"the native core is not built in this checkout: no release/native_module/{loader.MODULE_NAME}.pyd")


def _run(mode: str, controls=(), variant: str = "a"):
    from tools.visualizer_replay import native_record_identity as layer_l

    return layer_l.run(mode, seconds=SECONDS, module_dir=MODULE_DIR, controls=tuple(controls), variant=variant)


def test_every_native_mode_is_declared():
    # A port registered on the route without its layer L declaration is caught here.
    from rendering.quick.visualizer.native_route import NATIVE_MODE_IDS
    from tools.visualizer_replay.native_record_identity import MODES

    assert set(NATIVE_MODE_IDS) <= set(MODES), sorted(set(NATIVE_MODE_IDS) - set(MODES))
    for mode, declaration in MODES.items():
        assert declaration.mode_id == mode and declaration.passes and declaration.ulp_field


def _pass_names(declaration) -> set:
    names = set()
    for value in declaration.passes.values():
        names.update((value,) if isinstance(value, str) else value)
    return names


@needs_module
@pytest.mark.parametrize("mode", sorted(set(MODES) - UNPROVEN_HERE))
def test_the_native_path_receives_what_the_python_renderer_uses(qt_app, mode):
    passes, streams = set(), set()
    for variant in VARIANTS.get(mode, ("a",)):
        report = _run(mode, variant=variant)
        halves = report["halves"]
        for name in ("first", "second"):
            assert halves[name]["expected"] > 0
            assert halves[name]["judged"] == halves[name]["expected"]
            assert halves[name]["compared"] == halves[name]["expected"]
        assert report["identical"], (variant, report["mismatches"][:3])
        # Not vacuous: every level compared every drawn frame, every declared pass and stream was compared.
        coverage = report["coverage"]
        compared = halves["first"]["compared"] + halves["second"]["compared"] + halves["switch"]["compared"]
        assert coverage["record_frames"] == coverage["settings_frames"] == compared
        assert coverage["settings_names"]
        assert coverage["settings_skipped"] == []           # every delivered setting compared (audit 9 L4)
        assert all(count > 0 for count in coverage["stream_bytes"].values())
        passes |= set(coverage["pass_frames"])
        streams |= set(coverage["stream_frames"])
    from tools.visualizer_replay.native_record_identity import MODES

    declared = MODES[mode]
    assert passes == _pass_names(declared)
    assert streams == set(declared.streams)


@needs_module
def test_a_run_of_the_widened_set_is_judged_under_its_own_settings(qt_app):
    # The Choice offers' runs (``--run``): every offer of the Oscilloscope's set, drawn under its own settings, and an
    # unknown key refused.
    from tools import conventions_identity
    from tools.visualizer_replay import native_record_identity as layer_l

    offers = [key for key, _settings in conventions_identity.mode_runs("oscilloscope", True) if key not in ("", ":b")]
    assert offers
    for key in offers:
        report = layer_l.run("oscilloscope", seconds=SECONDS, module_dir=MODULE_DIR, run_key=key)
        assert report["run"] == key and report["identical"], (key, report["mismatches"][:2])
    with pytest.raises(ValueError):
        layer_l.run("oscilloscope", seconds=SECONDS, module_dir=MODULE_DIR, run_key=":no_such_offer=1")


@needs_module
@pytest.mark.parametrize("mode", ["bubble", "oscilloscope", "extruded_bubble", "shockwave_grid"])
@pytest.mark.parametrize("kind,level", [("setting", "settings"), ("block", "block")])
def test_a_perturbed_setting_and_a_perturbed_block_member_are_caught_at_their_input(qt_app, mode, kind, level):
    # Audit 9 L4: the settings and block levels are standing controls, as the record level's are.
    report = _run(mode, controls=[(kind, AT)])
    applied = report["controls_applied"][kind]
    assert applied >= AT and not report["identical"]
    assert [entry["input"] for entry in report["mismatches"]] == [applied]
    assert report["mismatches"][0]["first"]["level"] == level
    assert report["mismatches"][0]["first"]["native"] != report["mismatches"][0]["first"]["python"]


@needs_module
@pytest.mark.parametrize("kind", ["ulp", "drop"])
def test_a_one_ulp_record_change_and_a_dropped_frame_are_caught_at_their_input(qt_app, kind):
    report = _run("bubble", controls=[(kind, AT)])
    applied = report["controls_applied"][kind]
    assert applied >= AT
    assert not report["identical"]
    assert [entry["input"] for entry in report["mismatches"]] == [applied]
    first = report["mismatches"][0]["first"]
    assert first["level"] == "record" and first["field"] == "u_bubbles_pos" and first["element"] == 0
    assert first["native"] != first["python"]


@needs_module
@pytest.mark.parametrize("kind", ["ulp", "drop"])
def test_the_oscilloscope_catches_a_one_ulp_record_change_and_a_dropped_frame_at_their_input(qt_app, kind):
    # The Oscilloscope's ulp field is a scalar (no element); a dropped frame leaves the core the previous record, whose
    # first differing field is the record's own business, so only its level is pinned.
    from tools.visualizer_replay.native_record_identity import MODES

    report = _run("oscilloscope", controls=[(kind, AT)])
    applied = report["controls_applied"][kind]
    assert applied >= AT
    assert not report["identical"]
    assert [entry["input"] for entry in report["mismatches"]] == [applied]
    first = report["mismatches"][0]["first"]
    assert first["level"] == "record" and first["native"] != first["python"]
    if kind == "ulp":
        assert first["field"] == MODES["oscilloscope"].ulp_field and first["element"] is None


@needs_module
@pytest.mark.parametrize("mode", ["extruded_bubble", "shockwave_grid"])
@pytest.mark.parametrize("kind", ["ulp", "drop"])
def test_extruded_bubble_catches_a_one_ulp_record_change_and_a_dropped_frame_at_their_input(qt_app, mode, kind):
    # Extruded Bubble's and Neon Lake's records change every frame (their clocks), so a dropped frame shows at the
    # record level too.
    from tools.visualizer_replay.native_record_identity import MODES

    report = _run(mode, controls=[(kind, AT)])
    applied = report["controls_applied"][kind]
    assert applied >= AT
    assert not report["identical"]
    assert [entry["input"] for entry in report["mismatches"]] == [applied]
    first = report["mismatches"][0]["first"]
    assert first["level"] == "record" and first["native"] != first["python"]
    if kind == "ulp":
        assert first["field"] == MODES[mode].ulp_field


# ------------------------------------------------------------------- the cached Python reference (run(cache=...))

@pytest.fixture(scope="module")
def bubble_cache(qt_app, tmp_path_factory):
    """Bubble's cold cached run of the shipped slice: (its report, the cache folder)."""
    from tools.visualizer_replay import native_record_identity as layer_l

    folder = tmp_path_factory.mktemp("l_cache")
    report = layer_l.run("bubble", seconds=SECONDS, module_dir=MODULE_DIR, cache="cold", cache_dir=folder)
    return report, folder


@needs_module
def test_a_warm_run_judges_from_the_cache_what_the_cold_run_judged_without_drawing_python(bubble_cache):
    from tools.visualizer_replay import native_record_identity as layer_l

    cold, folder = bubble_cache
    assert cold["identical"] and cold["cache"]["state"] == "cold" and cold["cache"]["stored_bytes"]
    assert cold["cache"]["python_draws"] == cold["inputs"]
    warm = layer_l.run("bubble", seconds=SECONDS, module_dir=MODULE_DIR, cache="auto", cache_dir=folder)
    assert warm["cache"]["state"] == "warm" and warm["identical"]
    assert warm["cache"]["python_draws"] == 0 and warm["cache"]["redrawn"] == 0
    assert warm["halves"] == cold["halves"]
    assert warm["coverage"] == cold["coverage"]          # every level counted as the live compare counts it


@needs_module
@pytest.mark.parametrize("kind,level", [("ulp", "record"), ("drop", "record"), ("setting", "settings"),
                                        ("block", "block")])
def test_the_standing_controls_are_caught_at_their_input_from_the_cache(bubble_cache, kind, level):
    # A warm run draws Python only at the control's input, where the compare names the field, and stops there.
    from tools.visualizer_replay import native_record_identity as layer_l

    _cold, folder = bubble_cache
    report = layer_l.run("bubble", seconds=SECONDS, module_dir=MODULE_DIR, controls=((kind, AT),), cache="warm",
                         cache_dir=folder)
    applied = report["controls_applied"][kind]
    assert applied >= AT and not report["identical"]
    assert report["cache"]["redrawn_inputs"] == [applied] and report["cache"]["python_draws"] == 1
    assert report["cache"]["stopped_at"]["input"] == applied
    assert [entry["input"] for entry in report["mismatches"]] == [applied]
    first = report["mismatches"][0]["first"]
    assert first["level"] == level and first["native"] != first["python"]


@needs_module
def test_a_cache_whose_recorded_python_sources_changed_is_refused(bubble_cache, tmp_path, monkeypatch):
    # The recorded drawing files copied to a tree of their own: unchanged they key the cache, one byte changed in one
    # of them refuses it (a native-only edit never enters the set, so it keeps the cache).
    import shutil

    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import python_references
    from tools.visualizer_replay import reactivity_store as rs

    _cold, folder = bubble_cache
    document = rs.load(rs.path("bubble", "L", store=folder))
    files = document["drawing"]["files"]
    assert any(name.endswith("implementations/bubble.py") for name in files)
    assert not any(name.startswith("tools/") or "native_route" in name for name in files)
    tree = tmp_path / "tree"
    for name in files:
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(python_references.ROOT / name, tree / name)
    monkeypatch.setattr(python_references, "ROOT", tree)
    common = dict(mode="bubble", seconds=SECONDS, module_dir=MODULE_DIR, cache_dir=folder)
    # Unchanged: the key holds (the run is not started; the open alone is checked).
    assert rs.check(document, side="python", source_key=layer_l.l_source_key(files, "bubble")) is document
    changed = tree / next(name for name in files if name.endswith("implementations/bubble.py"))
    changed.write_bytes(changed.read_bytes() + b"\n# changed\n")
    with pytest.raises(rs.StaleStore):
        layer_l.run(cache="warm", **common)


#: A repository file the Python draws read (the key's drawing set; any present file serves).
_NEON_FILES = ("rendering/quick/visualizer/implementations/shockwave_grid.py",)


def _neon_key(layer_l) -> str:
    return layer_l.l_source_key(_NEON_FILES, "shockwave_grid")


def test_the_l_cache_key_holds_the_read_spans(monkeypatch):
    # The read spans decide which bytes of each block a cached digest holds, so a span edit (``_NEON_COUNTED`` here,
    # which ``_neon_spans`` reads) makes the cache stale (a warm run is refused, auto goes cold) instead of stopping at
    # its first frame; data the harness's drawing names (``_NEON_DRAW_SCOPED``) likewise. A module value no digest is
    # made of keeps it.
    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import reactivity_store as rs

    base = _neon_key(layer_l)
    assert base is not None and base == _neon_key(layer_l)
    document = {"side": "python", "source_key": base}
    assert rs.check(document, side="python", source_key=base) is document
    monkeypatch.setattr(layer_l, "_NEON_COUNTED", {**layer_l._NEON_COUNTED, "uBars": "uBeatStarCount"})
    with pytest.raises(rs.StaleStore):
        rs.check(document, side="python", source_key=_neon_key(layer_l))
    monkeypatch.undo()
    assert _neon_key(layer_l) == base
    monkeypatch.setattr(layer_l, "_NEON_DRAW_SCOPED", {("sky", "uShaftSpread"): ("sky_body",)})
    assert _neon_key(layer_l) != base
    monkeypatch.undo()
    monkeypatch.setattr(layer_l, "PROGRESS_EVERY", layer_l.PROGRESS_EVERY + 1)
    assert _neon_key(layer_l) == base
    # Per mode: Neon's spans are not another mode's key.
    monkeypatch.undo()
    bubble = layer_l.l_source_key(_NEON_FILES, "bubble")
    monkeypatch.setattr(layer_l, "_NEON_COUNTED", {})
    assert layer_l.l_source_key(_NEON_FILES, "bubble") == bubble


def test_control_a_key_without_the_digest_view_misses_a_span_edit(monkeypatch):
    # The defect as it was: the key left the mode's digest view out, so the span edit kept it (a warm run would have
    # read the old digests and stopped at its first frame).
    from tools.visualizer_replay import native_record_identity as layer_l

    monkeypatch.setattr(layer_l, "_digest_view", lambda mode: [])
    base = _neon_key(layer_l)
    monkeypatch.setattr(layer_l, "_NEON_COUNTED", {**layer_l._NEON_COUNTED, "uBars": "uBeatStarCount"})
    assert _neon_key(layer_l) == base


# ------------------------------------------------------------------------------------------- scripted runs
#: The coverage edits moved into the shipped clip's 5.5 s (after the park, before the 4.2 s switch).
SHORT_COVERAGE_AT = {"orbit": 3.6, "orbit_end": 3.75, "tier": 3.85, "stroke": 3.95, "reflection": 4.05}


@pytest.fixture(scope="module")
def coverage_clip(qt_app):
    import tools.expanded_visualizer_evidence as evidence

    return evidence.shipped_clip(SECONDS)


def _edits(script) -> list:
    return [(kind, value) for kind, value in script if kind not in ("input", "display", "mode")]


def test_neon_lakes_coverage_run_is_a_named_script_on_the_parity_scripts_inputs(coverage_clip, monkeypatch):
    # The coverage run (``:coverage``) is the parity script's inputs with its live edits in order (a full-circle orbit,
    # High to Balanced, a stroke that grows the grid, Water Reflection 0); the parity script itself, hashed into every
    # P key, carries none of them.
    from rendering.gl_programs.heightfield import heightfield_basin
    from rendering.gl_programs.neon_terrain_extent import overlay_fields
    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import owner_render_parity as parity

    monkeypatch.setattr(layer_l, "NEON_COVERAGE_AT", SHORT_COVERAGE_AT)
    mode = "shockwave_grid"
    settings = parity.section_settings(mode, "a")
    script = layer_l.SCRIPTED_RUNS[mode][":coverage"](coverage_clip.frames, mode, settings)
    base = parity.parity_script(coverage_clip.frames, mode)
    assert [v for k, v in script if k == "input"] == [v for k, v in base if k == "input"]
    assert not any(kind == "present" for kind, _v in base)
    added = _edits(script)[len(_edits(base)):]
    assert _edits(script)[:len(_edits(base))] == _edits(base)
    assert [kind for kind, _v in added] == ["orbit", "orbit", "present", "present", "present"]
    assert added[0][1] == (1.0, 0.0) and added[1][1] is None
    assert added[2][1] == {"scene3d_detail": "Balanced"} and added[4][1] == {"shockwave_grid_water_reflection": 0.0}
    terrain = added[3][1]["shockwave_grid_terrain"]
    _x0, _y0, cells = heightfield_basin(terrain)
    assert int(terrain["size"]) > cells + 1 and overlay_fields(terrain).get("painted")      # grown and painted
    # Each edit sits before the first input at or past its time.
    start = next(v for k, v in script if k == "input").timestamp_us
    times = sorted(layer_l.NEON_COVERAGE_AT.values())
    positions = [i for i, (kind, _v) in enumerate(script) if kind in ("orbit", "present", "reflect", "preset")]
    for at, index in zip(times, positions[len(_edits(base)):]):
        after = [(v.timestamp_us - start) / 1e6 for k, v in script[index:] if k == "input"]
        before = [(v.timestamp_us - start) / 1e6 for k, v in script[:index] if k == "input"]
        assert after[0] >= at > before[-1]


def test_control_a_run_name_no_script_declares_is_refused_and_the_coverage_run_keys_its_own_cache():
    # A run name neither the Settings offers nor SCRIPTED_RUNS declare is refused; the coverage run's cache entry is
    # its own (its key and its script's digest), so it never reads the base run's digests.
    import types

    from tools.visualizer_replay import native_record_identity as layer_l

    with pytest.raises(ValueError, match=":coverage"):
        layer_l.run("shockwave_grid", seconds=SECONDS, run_key=":no_such_run")
    clip = types.SimpleNamespace(name="take", frames=[])
    common = dict(clip=clip, settings={}, seconds=30.0, switch_input=1, placement="display", cache_dir=Path("_none_"))
    import tools.visualizer_replay.python_references as python_references

    digest = python_references.clip_digest
    try:
        python_references.clip_digest = lambda frames: "clip"
        base = layer_l._open_cache("auto", "shockwave_grid", run="", **common)
        coverage = layer_l._open_cache("auto", "shockwave_grid", run=":coverage", **common)
        original = dict(layer_l.NEON_COVERAGE_AT)
        layer_l.NEON_COVERAGE_AT["tier"] += 1.0
        moved = layer_l._open_cache("auto", "shockwave_grid", run=":coverage", **common)
    finally:
        python_references.clip_digest = digest
        layer_l.NEON_COVERAGE_AT.clear()
        layer_l.NEON_COVERAGE_AT.update(original)
    assert base["key"] != coverage["key"] and "script" not in base["made_of"]
    assert coverage["made_of"]["script"] != moved["made_of"]["script"]


def test_a_present_step_reaches_the_frames_the_owner_publishes(coverage_clip):
    # ``identity_run``'s ``("present", kwargs)`` is a live Settings edit: the published frames match the plain run's
    # up to it and differ after it. Control: the same step with no kwargs changes no frame.
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate

    mode = "shockwave_grid"
    frames = list(coverage_clip.frames)
    base = parity.parity_script(frames, mode)
    at = next(i for i, (k, v) in enumerate(base) if k == "input" and (v.timestamp_us - frames[0].timestamp_us) >= 4.0e6)
    settings = parity.section_settings(mode, "a")

    def digests(step):
        script = base[:at] + ([step] if step else []) + base[at:]
        return gate.identity_run(mode, script, worker=False, settings=settings)["digests"]

    plain = digests(None)
    edited = digests(("present", {"shockwave_grid_water_reflection": 0.0}))
    control = digests(("present", {}))
    assert len(plain) == len(edited) == len(control)
    first = next(i for i, (a, b) in enumerate(zip(plain, edited)) if a != b)
    assert first > 0 and all(a != b for a, b in zip(plain[first:first + 5], edited[first:first + 5]))
    assert control == plain
