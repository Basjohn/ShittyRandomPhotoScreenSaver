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
#: (Current_Plan, "Milestone reds of 29 Nov", side defect). Extruded Spectrum's two bar passes are each other's
#: alternative (an opaque fill or not: ``extruded_spectrum_program.pass_names``), so no one run draws every declared
#: pass; its port's L set runs each under its own Settings (N5.3). Every other declared mode is parametrized from
#: ``MODES``.
UNPROVEN_HERE = frozenset({"waveform_ribbon", "extruded_spectrum"})
AT = 100

needs_module = pytest.mark.skipif(
    not BUILT, reason=f"the native core is not built in this checkout: no release/native_module/{loader.MODULE_NAME}.pyd")


def _run(mode: str, controls=()):
    from tools.visualizer_replay import native_record_identity as layer_l

    return layer_l.run(mode, seconds=SECONDS, module_dir=MODULE_DIR, controls=tuple(controls))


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
    report = _run(mode)
    halves = report["halves"]
    for name in ("first", "second"):
        assert halves[name]["expected"] > 0
        assert halves[name]["judged"] == halves[name]["expected"]
        assert halves[name]["compared"] == halves[name]["expected"]
    assert report["identical"], report["mismatches"][:3]
    # Not vacuous: every level compared every drawn frame, every declared pass and stream was compared.
    coverage = report["coverage"]
    compared = halves["first"]["compared"] + halves["second"]["compared"] + halves["switch"]["compared"]
    assert coverage["record_frames"] == coverage["settings_frames"] == compared
    assert coverage["settings_names"]
    assert coverage["settings_skipped"] == []           # every delivered setting compared (audit 9 L4)
    from tools.visualizer_replay.native_record_identity import MODES

    declared = MODES[mode]
    assert set(coverage["pass_frames"]) == _pass_names(declared)
    assert set(coverage["stream_frames"]) == set(declared.streams)
    assert all(count > 0 for count in coverage["stream_bytes"].values())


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
@pytest.mark.parametrize("mode", ["bubble", "oscilloscope", "extruded_bubble"])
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
@pytest.mark.parametrize("kind", ["ulp", "drop"])
def test_extruded_bubble_catches_a_one_ulp_record_change_and_a_dropped_frame_at_their_input(qt_app, kind):
    # Extruded Bubble's record changes every frame (its clock), so a dropped frame shows at the record level too.
    from tools.visualizer_replay.native_record_identity import MODES

    report = _run("extruded_bubble", controls=[(kind, AT)])
    applied = report["controls_applied"][kind]
    assert applied >= AT
    assert not report["identical"]
    assert [entry["input"] for entry in report["mismatches"]] == [applied]
    first = report["mismatches"][0]["first"]
    assert first["level"] == "record" and first["native"] != first["python"]
    if kind == "ulp":
        assert first["field"] == MODES["extruded_bubble"].ulp_field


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
    assert rs.check(document, side="python", source_key=layer_l.l_source_key(files)) is document
    changed = tree / next(name for name in files if name.endswith("implementations/bubble.py"))
    changed.write_bytes(changed.read_bytes() + b"\n# changed\n")
    with pytest.raises(rs.StaleStore):
        layer_l.run(cache="warm", **common)
