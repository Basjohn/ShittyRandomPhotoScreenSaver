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
#: A mode whose passes split across runs runs each (variant, run key); its declared passes are judged over their union.
#: Neon Lake's split across the rig's two Settings variants (the sky, sun and rays in ``a``; the marks in ``b``).
#: Extruded Spectrum's two bar passes are each other's alternative (an opaque fill or not:
#: ``extruded_spectrum_program.pass_names``): its coverage run (``:coverage``, its edits moved into the shipped clip,
#: ``SHORT_ES_COVERAGE_AT``) draws both, the translucent one once its fill alpha is below 1.
#: Sphere's three programs (``sphere_program.layers``): every layer (``a``), the hero alone (``b``: the shadow off) and
#: the hard shadow (``:hard_shadow``, Shadow Softness 0 from the first input).
VARIANTS = {"shockwave_grid": (("a", None), ("b", None)), "extruded_spectrum": (("a", ":coverage"),),
            "sphere": (("a", None), ("b", None), ("a", ":hard_shadow"))}
#: Declared passes the shipped clip never reaches: Sphere's outtake draws need a departing cohort, which the clip's
#: 5.5 s never makes (layer L on human_heavy1 draws them: N5.3's coverage evidence).
UNREACHED_HERE = {"sphere": {"soft_out", "shadow_out", "hero_out"}}
#: The frames a run's start re-activation hides on both sides at most (its reveal from a content fade of 0): Sphere's
#: ``:hard_shadow`` sets Shadow Softness 0 by a Settings edit before its first input.
REACTIVATED_FRAMES = {":hard_shadow": 8}
AT = 100

needs_module = pytest.mark.skipif(
    not BUILT, reason=f"the native core is not built in this checkout: no release/native_module/{loader.MODULE_NAME}.pyd")


def _run(mode: str, controls=(), variant: str = "a", run_key: str | None = None):
    from tools.visualizer_replay import native_record_identity as layer_l

    return layer_l.run(mode, seconds=SECONDS, module_dir=MODULE_DIR, controls=tuple(controls), variant=variant,
                       run_key=run_key)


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
def test_the_native_path_receives_what_the_python_renderer_uses(qt_app, mode, monkeypatch):
    from tools.visualizer_replay import native_record_identity as layer_l

    monkeypatch.setattr(layer_l, "ES_COVERAGE_AT", SHORT_ES_COVERAGE_AT)
    passes, streams = set(), set()
    for variant, run_key in VARIANTS.get(mode, (("a", None),)):
        report = _run(mode, variant=variant, run_key=run_key)
        halves = report["halves"]
        for name in ("first", "second"):
            assert halves[name]["expected"] > 0
            assert halves[name]["judged"] == halves[name]["expected"]
            # A run that re-activates its mode at its start shows nothing on both sides for the reveal's first frames.
            hidden = REACTIVATED_FRAMES.get(run_key, 0) if name == "first" else 0
            assert halves[name]["expected"] - hidden <= halves[name]["compared"] <= halves[name]["expected"]
            assert halves[name]["compared"] + halves[name]["both_undrawn"] == halves[name]["expected"]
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
    assert passes == _pass_names(declared) - UNREACHED_HERE.get(mode, set())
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


# --------------------------------------------------------- Mirror Faces' wallpaper (the parity script's photograph)

def test_a_wallpaper_change_is_a_reflect_step_of_the_rigs_second_photograph_while_the_mode_shows():
    # The change goes where the take reaches its time, along the rig's own path (``OwnerRig.reflect``); the script's
    # first photograph (the parity script's) is kept, and the scripted run is that script. Controls: a mode that
    # reflects no photograph, a change at or past the mode switch and one past the take's end are refused.
    import tools.expanded_visualizer_evidence as evidence
    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import owner_render_parity as parity

    WALLPAPER_AT = layer_l.WALLPAPER_AT
    frames = evidence.shipped_clip(SECONDS).frames
    scripted = layer_l.SCRIPTED_RUNS["extruded_spectrum"][":wallpaper"]
    assert scripted(frames, "extruded_spectrum", {}) == layer_l.with_wallpaper_change(
        parity.parity_script(frames, "extruded_spectrum"), "extruded_spectrum", WALLPAPER_AT)
    script = parity.parity_script(frames, "extruded_spectrum")
    changed = layer_l.with_wallpaper_change(script, "extruded_spectrum", WALLPAPER_AT)
    steps = [(i, value) for i, (kind, value) in enumerate(changed) if kind == "reflect"]
    assert [value for _i, value in steps] == [True, 2]
    at = steps[1][0]
    inputs = [value for kind, value in changed if kind == "input"]
    following = changed[at + 1][1]
    assert changed[at + 1][0] == "input"
    assert (following.timestamp_us - inputs[0].timestamp_us) / 1e6 >= WALLPAPER_AT
    earlier = [value for kind, value in changed[:at] if kind == "input"]
    assert earlier and (earlier[-1].timestamp_us - inputs[0].timestamp_us) / 1e6 < WALLPAPER_AT
    assert at < next(i for i, (kind, _v) in enumerate(changed) if kind == "mode")
    assert [step for step in changed if step != ("reflect", 2)] == script
    with pytest.raises(ValueError, match="reflects no photograph"):
        layer_l.with_wallpaper_change(parity.parity_script(frames, "bubble"), "bubble", WALLPAPER_AT)
    with pytest.raises(ValueError, match="mode switch"):
        layer_l.with_wallpaper_change(script, "extruded_spectrum", SECONDS - 0.1)
    with pytest.raises(ValueError, match="mode switch"):
        layer_l.with_wallpaper_change(script, "extruded_spectrum", 60.0)


def test_a_scripted_runs_cached_reference_is_made_of_its_script(tmp_path, monkeypatch):
    # A change of the scripted run's script (here when the change lands) is a different cached entry, not a warm one.
    # Control: a run of the parity script keeps its inputs as they were (no script among them).
    import tools.expanded_visualizer_evidence as evidence
    from tools.visualizer_replay import native_record_identity as layer_l

    clip = evidence.shipped_clip(SECONDS)

    def made_of(run: str) -> dict:
        return layer_l._open_cache("cold", "extruded_spectrum", clip, {}, SECONDS, 0, run, "display",
                                   tmp_path)["made_of"]

    first = made_of(":wallpaper")
    assert "script" in first and "script" not in made_of("")
    monkeypatch.setattr(layer_l, "WALLPAPER_AT", layer_l.WALLPAPER_AT + 0.1)
    assert made_of(":wallpaper")["script"] != first["script"]


def test_the_rigs_second_photograph_is_another_picture_of_its_own_identity(monkeypatch):
    # Control: photograph 1 is the rig's own picture, unchanged (the stored references were drawn from it).
    from types import SimpleNamespace

    import widgets.spotify_visualizer.config_applier as applier
    from tools.visualizer_replay import owner_worker_gate as gate

    images = []

    class Scene:
        def set_presentation_image(self, image):
            images.append(image)

    state = SimpleNamespace(_backdrop=object())
    owner = SimpleNamespace(controller=SimpleNamespace(mode_id="extruded_spectrum", presentation_state=state),
                            presentation_runtime=SimpleNamespace(scene_controller=Scene()))
    rig = SimpleNamespace(owner=owner)
    monkeypatch.setattr(applier, "apply_presentation_vis_mode_kwargs", lambda *_a, **_k: None)
    for photo in (1, 2, 3):
        gate.OwnerRig.reflect(rig, photo)
    with pytest.raises(ValueError):
        gate.OwnerRig.reflect(rig, 0)
    first, second, third = images
    assert first.identity == "owner-rig-photo" and first.rgba8[:8] == bytes((0, 0, 0, 255, 4, 0, 1, 255))
    assert len({first.identity, second.identity, third.identity}) == 3
    assert len({first.rgba8, second.rgba8, third.rgba8}) == 3
    assert {len(image.rgba8) for image in images} == {64 * 40 * 4}


def test_extruded_spectrums_wallpaper_map_is_compared_by_its_size():
    # The map's size (.zw, bytes 8..16: the window's viewport) is in L; its origin (.xy) is placement. Control: the
    # card's viewport (the face-colour defect) differs inside the read span, an origin-only difference outside it.
    import struct

    from tools.visualizer_replay import native_record_identity as layer_l

    declaration = layer_l.MODES["extruded_spectrum"]
    assert "uBackdropMap" not in declaration.positional and "bars_u_backdrop_map" in declaration.positional
    spans = declaration.read_spans("bars_opaque", "uBackdropMap", 16, {"bars_u_mirror": 1.0}, None)
    assert spans == [(8, 16)]
    window = struct.pack("<4f", 0.0, 0.0, 2560.0, 1440.0)
    card = struct.pack("<4f", 0.0, 0.0, 640.0, 360.0)
    moved = struct.pack("<4f", 40.0, 12.0, 2560.0, 1440.0)

    def differs(a, b):
        return any(a[lo:hi] != b[lo:hi] for lo, hi in spans)

    assert differs(window, card) and not differs(window, moved)


def _reflected_strength(monkeypatch, mode: str, state) -> dict:
    from types import SimpleNamespace

    import widgets.spotify_visualizer.config_applier as applier
    from tools.visualizer_replay import owner_worker_gate as gate

    written: dict = {}

    class Scene:
        def set_presentation_image(self, image):
            pass

    owner = SimpleNamespace(controller=SimpleNamespace(mode_id=mode, presentation_state=state),
                            presentation_runtime=SimpleNamespace(scene_controller=Scene()))
    monkeypatch.setattr(applier, "apply_presentation_vis_mode_kwargs", lambda _s, kwargs: written.update(kwargs))
    gate.OwnerRig.reflect(SimpleNamespace(owner=owner), 1)
    return written


def test_the_rig_reflects_at_the_runs_own_mirror_strength(monkeypatch):
    # A run's Settings that give the mirror a strength keep it (the colour still's swept Reflection, the rig's
    # non-default 0.37); the rig's 0.6 is only for a mirror its Settings leave off. 3D Detail is High either way.
    from types import SimpleNamespace

    for mode, setting in (("extruded_spectrum", "extruded_spectrum_face_mirror"), ("sphere", "sphere_mirror")):
        state = SimpleNamespace(_backdrop=object(), **{f"_{setting}": 0.37})
        assert _reflected_strength(monkeypatch, mode, state) == {setting: 0.37, "scene3d_detail": "High"}


def test_control_a_mirror_left_off_reflects_at_the_rigs_strength_and_reflecting_caches_key_on_it(monkeypatch):
    # Off (0, its default) or unset, the rig turns the mirror on at 0.6, as before. A reflecting mode's stored
    # references (P's folder, L's entry) are keyed on how the rig reflects; any other mode's are not.
    import types
    from types import SimpleNamespace

    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import python_references as refs

    off = SimpleNamespace(_backdrop=object(), _extruded_spectrum_face_mirror=0.0)
    assert _reflected_strength(monkeypatch, "extruded_spectrum", off)["extruded_spectrum_face_mirror"] == 0.6
    unset = SimpleNamespace(_backdrop=object())
    assert _reflected_strength(monkeypatch, "sphere", unset)["sphere_mirror"] == 0.6
    frames = [types.SimpleNamespace(timestamp_us=0)]
    assert "rig_reflect" in refs.reference_key("extruded_spectrum", "", {}, "take", frames, "display", 1.0)[1]
    assert "rig_reflect" not in refs.reference_key("bubble", "", {}, "take", frames, "display", 1.0)[1]
    clip = types.SimpleNamespace(name="take", frames=[])
    common = dict(clip=clip, settings={}, seconds=30.0, switch_input=1, run="", placement="display",
                  cache_dir=Path("_none_"))
    monkeypatch.setattr(refs, "clip_digest", lambda frames: "clip")
    assert "rig_reflect" in layer_l._open_cache("auto", "extruded_spectrum", **common)["made_of"]
    assert "rig_reflect" not in layer_l._open_cache("auto", "shockwave_grid", **common)["made_of"]


@needs_module
def test_extruded_spectrum_crossfades_its_mirror_faces_at_a_wallpaper_change_identically(qt_app, monkeypatch):
    # The route's records while Mirror Faces crossfades: a blend strictly between 0 and 1 (the previous wallpaper
    # still showing), every frame identical to the Python renderer's. Control: the same slice without the change
    # never crossfades (the first photograph fades in with blend 1).
    from core.visualizer_engine import extruded_spectrum_native_schema as ess
    from tools.visualizer_replay import native_record_identity as layer_l

    real = ess.encode_held

    def crossfading(**change) -> tuple[dict, list]:
        blends: list = []

        def spied(snapshot, reflection):
            payload = real(snapshot, reflection)
            if reflection is not None:            # the route's held record (``encode_drawn`` holds no history)
                decoded = ess.decode(payload)
                blends.append((float(decoded["bars_u_mirror"]), float(decoded["bars_u_backdrop_blend"])))
            return payload

        monkeypatch.setattr(ess, "encode_held", spied)
        report = layer_l.run("extruded_spectrum", seconds=SECONDS, module_dir=MODULE_DIR, **change)
        assert any(mirror > 0.0 for mirror, _blend in blends), "Mirror Faces never showed"
        return report, [i for i, (mirror, blend) in enumerate(blends) if mirror > 0.0 and 0.0 < blend < 1.0]

    report, fading = crossfading(run_key=":wallpaper")
    assert report["identical"], report["mismatches"][:3]
    assert report["run"] == ":wallpaper"
    assert len(fading) > 10 and fading == list(range(fading[0], fading[-1] + 1)), fading[:20]
    control, none = crossfading()
    assert control["identical"] and none == []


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


#: Extruded Spectrum's coverage edits moved into the shipped clip's 5.5 s (before the 4.2 s switch).
SHORT_ES_COVERAGE_AT = {"wallpaper": 3.6, "translucent": 3.68, "edges": 3.76, "nothing": 3.84, "back": 3.92,
                        "extreme": 4.0, "other_extreme": 4.08}


def test_extruded_spectrums_coverage_run_is_a_named_script_on_the_parity_scripts_inputs(coverage_clip, monkeypatch):
    # ``:coverage``: the parity script's inputs (Mirror Faces on from the first) with, in order, a wallpaper change,
    # translucent bars (the run's fill at alpha 128), edges only (alpha 0), nothing showing (no border either), the
    # bars back as the Settings give them, then the turn and tilt at one extreme and the other.
    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate

    monkeypatch.setattr(layer_l, "ES_COVERAGE_AT", SHORT_ES_COVERAGE_AT)
    mode = "extruded_spectrum"
    settings = parity.section_settings(mode, "a")
    script = layer_l.SCRIPTED_RUNS[mode][":coverage"](coverage_clip.frames, mode, settings)
    base = parity.parity_script(coverage_clip.frames, mode)
    assert [v for k, v in script if k == "input"] == [v for k, v in base if k == "input"]
    assert _edits(script)[:len(_edits(base))] == _edits(base) and ("reflect", True) in base
    added = _edits(script)[len(_edits(base)):]
    kwargs = gate.activation_inputs(gate.OwnerRig(mode, worker=False, settings=settings).widgets,
                                    mode)["presentation_kwargs"]
    fill = [int(v) for v in kwargs["bar_fill_color"]][:3]
    assert added == [("reflect", 2),
                     ("present", {"bar_fill_color": [*fill, 128]}),
                     ("present", {"bar_fill_color": [*fill, 0]}),
                     ("present", {"bar_border_opacity": 0.0}),
                     ("present", {"bar_fill_color": [*fill, 255],
                                  "bar_border_opacity": float(kwargs["bar_border_opacity"])}),
                     ("present", {"extruded_spectrum_turn": -1.0, "extruded_spectrum_tilt": 1.0}),
                     ("present", {"extruded_spectrum_turn": 1.0, "extruded_spectrum_tilt": 0.0})]
    start = next(v for k, v in script if k == "input").timestamp_us
    positions = [i for i, (kind, _v) in enumerate(script) if kind in ("orbit", "present", "reflect")]
    for at, index in zip(sorted(SHORT_ES_COVERAGE_AT.values()), positions[len(_edits(base)):]):
        after = [(v.timestamp_us - start) / 1e6 for k, v in script[index:] if k == "input"]
        before = [(v.timestamp_us - start) / 1e6 for k, v in script[:index] if k == "input"]
        assert after[0] >= at > before[-1]


def test_control_an_es_coverage_edit_past_the_take_is_refused_and_moving_one_rekeys_its_cache(coverage_clip,
                                                                                               monkeypatch):
    # An edit the take never reaches is refused, not dropped; moving one changes the coverage run's script digest
    # (its own cache entry), as Neon's does.
    import types

    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import python_references

    mode = "extruded_spectrum"
    monkeypatch.setattr(layer_l, "ES_COVERAGE_AT", {**SHORT_ES_COVERAGE_AT, "other_extreme": 60.0})
    with pytest.raises(ValueError, match="too short"):
        layer_l.SCRIPTED_RUNS[mode][":coverage"](coverage_clip.frames, mode, parity.section_settings(mode, "a"))
    clip = types.SimpleNamespace(name="take", frames=[])
    common = dict(clip=clip, settings={}, seconds=30.0, switch_input=1, run=":coverage", placement="display",
                  cache_dir=Path("_none_"))
    monkeypatch.setattr(python_references, "clip_digest", lambda frames: "clip")
    moved = layer_l._open_cache("auto", mode, **common)["made_of"]["script"]
    monkeypatch.setattr(layer_l, "ES_COVERAGE_AT", dict(SHORT_ES_COVERAGE_AT))
    assert layer_l._open_cache("auto", mode, **common)["made_of"]["script"] != moved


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


#: Sphere's coverage edits moved into the shipped clip's 5.5 s (before the 4.2 s switch).
SHORT_SPHERE_COVERAGE_AT = {"wallpaper": 3.6, "hard": 3.68, "shadow_off": 3.76, "back": 3.84, "extreme": 3.92,
                            "other_extreme": 4.0, "overflow_off": 4.08}


def test_spheres_coverage_run_is_a_named_script_on_the_parity_scripts_inputs(coverage_clip, monkeypatch):
    # ``:coverage``: the parity script's inputs (Mirror Cubes on from the first) with, in order, a wallpaper change, the
    # hard shadow, the shadow off, the shadow back at the run's own softness, the turn and tilt at one extreme and the
    # other, then Scene Overflow off; the logical controls as Settings edits, the view as presentation edits.
    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import owner_render_parity as parity

    monkeypatch.setattr(layer_l, "SPHERE_COVERAGE_AT", SHORT_SPHERE_COVERAGE_AT)
    mode = "sphere"
    settings = parity.section_settings(mode, "a")
    script = layer_l.SCRIPTED_RUNS[mode][":coverage"](coverage_clip.frames, mode, settings)
    base = parity.parity_script(coverage_clip.frames, mode)
    assert [v for k, v in script if k == "input"] == [v for k, v in base if k == "input"]
    assert _edits(script)[:len(_edits(base))] == _edits(base) and ("reflect", True) in base
    added = _edits(script)[len(_edits(base)):]
    softness = float(settings["sphere_shadow_softness"])
    assert softness > 0.0 and settings["sphere_shadow_enabled"] and settings["sphere_allow_overflow"]
    assert added == [("reflect", 2),
                     ("settings", {"sphere_shadow_softness": 0.0}),
                     ("settings", {"sphere_shadow_enabled": False}),
                     ("settings", {"sphere_shadow_enabled": True, "sphere_shadow_softness": softness}),
                     ("present", {"sphere_turn": -1.0, "sphere_tilt": 1.0}),
                     ("present", {"sphere_turn": 1.0, "sphere_tilt": 0.0}),
                     ("settings", {"sphere_allow_overflow": False})]
    start = next(v for k, v in script if k == "input").timestamp_us
    positions = [i for i, (kind, _v) in enumerate(script) if kind in ("orbit", "present", "reflect", "settings")]
    for at, index in zip(sorted(SHORT_SPHERE_COVERAGE_AT.values()), positions[len(_edits(base)):]):
        after = [(v.timestamp_us - start) / 1e6 for k, v in script[index:] if k == "input"]
        before = [(v.timestamp_us - start) / 1e6 for k, v in script[:index] if k == "input"]
        assert after[0] >= at > before[-1]


def test_a_settings_step_carries_a_logical_control_a_present_step_cannot(coverage_clip):
    # ``identity_run``'s ``("settings", values)`` lays the values over the rig's section and re-activates the mode with
    # them: the frames after it differ from a re-activation with the section unchanged. Control: the same key as a
    # ``present`` edit (presentation controls only) changes no frame.
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate

    mode = "sphere"
    frames = list(coverage_clip.frames)
    base = parity.parity_script(frames, mode)
    # Early: the re-activation's reveal is over before the script's mode switch at 4.2 s.
    at = next(i for i, (k, v) in enumerate(base) if k == "input" and (v.timestamp_us - frames[0].timestamp_us) >= 0.3e6)
    settings = parity.section_settings(mode, "a")
    softness = float(settings["sphere_shadow_softness"])

    def digests(step):
        script = base[:at] + ([step] if step else []) + base[at:]
        return gate.identity_run(mode, script, worker=False, settings=settings)["digests"]

    plain = digests(None)
    unchanged = digests(("settings", {"sphere_shadow_softness": softness}))
    edited = digests(("settings", {"sphere_shadow_softness": 0.0}))
    control = digests(("present", {"sphere_shadow_softness": 0.0}))
    assert len(unchanged) == len(edited)
    first = next(i for i, (a, b) in enumerate(zip(unchanged, edited)) if a != b)
    assert first > 0 and unchanged[:first] == edited[:first]
    assert control == plain


def test_control_a_settings_edit_a_preset_holds_is_refused(coverage_clip, monkeypatch):
    # Sphere audit F4: an edit the resolved config does not carry (a curated preset holding the key) would draw nothing
    # new, so the step refuses it. The preset is stood in by a resolution that drops the edited key (presets are
    # mutable: their values are never read here).
    import dataclasses

    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate

    mode = "sphere"
    frames = list(coverage_clip.frames)
    base = parity.parity_script(frames, mode)
    at = next(i for i, (k, v) in enumerate(base) if k == "input" and (v.timestamp_us - frames[0].timestamp_us) >= 0.3e6)
    real = gate.activation_inputs

    def held_by_a_preset(widgets, target):
        found = real(widgets, target)
        activation = found["resolved_activation"]
        config = {k: v for k, v in activation.resolved_config.items() if k != "sphere_shadow_softness"}
        return {**found, "resolved_activation": dataclasses.replace(activation, resolved_config=config)}

    monkeypatch.setattr(gate, "activation_inputs", held_by_a_preset)
    script = base[:at] + [("settings", {"sphere_shadow_softness": 0.0})] + base[at:at + 4]
    with pytest.raises(RuntimeError, match="does not reach the resolved config"):
        gate.identity_run(mode, script, worker=False, settings=parity.section_settings(mode, "a"))
