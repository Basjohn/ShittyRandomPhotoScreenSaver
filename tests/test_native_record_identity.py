"""Layer L of the fast long-clip proof (``tools/visualizer_replay/native_record_identity.py``): per input, the native
route's deliveries digested (the record, settings, card and blocks the core holds), CPU only, on a short slice (the
shipped Studio clip's 5.5 s, the parity script's shortest). Needs the built native module for the block level (the
core's GPU-free packer); where it is not in this checkout the tests skip and say so.

Controls (run and seen failing): the record's field one ulp up at one input, one frame that never reaches the core, a
delivered setting and a packed block member raised; each is caught at that input by a compare against the unperturbed
run's digests (the stored baselines' judgment, ``reactivity_store``).
"""
from __future__ import annotations

from pathlib import Path

import json

import pytest

from rendering.native import loader
from tools.visualizer_replay.native_record_identity import MODES

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import BUILT as MODULE_BUILT, MODULE_DIR, NOT_BUILT  # noqa: E402
BUILT = MODULE_BUILT
SECONDS = 5.5
#: A mode whose passes split across runs runs each (variant, run key).
VARIANTS = {"shockwave_grid": (("a", None), ("b", None)), "extruded_spectrum": (("a", ":coverage"),),
            "sphere": (("a", None), ("b", None), ("a", ":hard_shadow"))}
AT = 100

needs_module = pytest.mark.skipif(
    not BUILT, reason=NOT_BUILT)


@pytest.fixture(scope="module")
def native_clip_cache():
    """The same immutable input for independent replays; decoding is not this module's subject."""
    from functools import lru_cache
    import tools.expanded_visualizer_evidence as evidence

    cached = lru_cache(maxsize=1)(evidence.shipped_clip)
    yield cached
    cached.cache_clear()


@pytest.fixture
def replay_clip(native_clip_cache, monkeypatch):
    """Install only for consumers of layer L; restore the real loader after every test."""
    monkeypatch.setattr("tools.expanded_visualizer_evidence.shipped_clip", native_clip_cache)


def _run(mode: str, controls=(), variant: str = "a", run_key: str | None = None, expect=None):
    from tools.visualizer_replay import native_record_identity as layer_l

    return layer_l.run(mode, seconds=SECONDS, module_dir=MODULE_DIR, controls=tuple(controls), variant=variant,
                       run_key=run_key, expect=expect)


#: Made once and only read after: a mode's unperturbed columns, and its second unperturbed run compared with them.
_CLEAN: dict = {}
_AGAIN: dict = {}


def _clean(mode: str) -> dict:
    """The unperturbed run's columns (name -> per-input digests), once per mode (the span test's own, where it ran)."""
    from tools.visualizer_replay import reactivity_store as rs

    if mode not in _CLEAN:
        report = _run(mode)
        assert report["complete"]
        _CLEAN[mode] = {name: rs.split(value) for name, value in report["digests"]["columns"].items()}
    return _CLEAN[mode]


def _again(mode: str) -> dict:
    """A second unperturbed run, compared with the first as it goes (the two must agree before a control means
    anything), once per mode."""
    if mode not in _AGAIN:
        _AGAIN[mode] = _run(mode, expect=_clean(mode))
    return _AGAIN[mode]


def test_every_native_mode_is_declared():
    # A port registered on the route without its layer L declaration is caught here.
    from rendering.quick.visualizer.native_route import NATIVE_MODE_IDS
    from tools.visualizer_replay.native_record_identity import MODES

    assert set(NATIVE_MODE_IDS) <= set(MODES), sorted(set(NATIVE_MODE_IDS) - set(MODES))
    for mode, declaration in MODES.items():
        assert declaration.mode_id == mode and declaration.layouts() and declaration.ulp_field


@needs_module
@pytest.mark.parametrize("mode", sorted(MODES))
def test_every_input_of_the_shown_span_is_digested(qt_app, mode, monkeypatch, replay_clip):
    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import reactivity_store as rs

    monkeypatch.setattr(layer_l, "ES_COVERAGE_AT", SHORT_ES_COVERAGE_AT)
    for variant, run_key in VARIANTS.get(mode, (("a", None),)):
        report = _run(mode, variant=variant, run_key=run_key)
        halves = report["halves"]
        for name in ("first", "second"):
            assert halves[name]["expected"] > 0
            assert halves[name]["judged"] == halves[name]["expected"]
            assert halves[name]["compared"] + halves[name]["both_undrawn"] == halves[name]["expected"]
        assert report["complete"] and report["stopped_at"] is None
        # Not vacuous: every drawn input digested a record and its blocks, every column one digest an input.
        columns = {name: rs.split(value) for name, value in report["digests"]["columns"].items()}
        assert {len(values) for values in columns.values()} == {report["digests"]["inputs"]}
        drawn = [i for i, value in enumerate(columns["record"]) if value != rs.ZERO]
        assert len(drawn) == sum(halves[name]["compared"] for name in halves) > 0
        assert all(columns["blocks"][i] != rs.ZERO for i in drawn)
        if (variant, run_key) == ("a", None) and mode != "extruded_spectrum":      # (its coverage point is short here)
            _CLEAN.setdefault(mode, columns)                                       # ``_clean``'s own run


@needs_module
def test_a_run_of_the_widened_set_is_digested_under_its_own_settings(qt_app, replay_clip):
    # The Choice offers' runs (``--run``): every offer of the Oscilloscope's set, run under its own settings, and an
    # unknown key refused. Control: the offers' runs are their own, not the base run again: their delivered settings
    # differ from the base run's (an analysis offer such as the audio block size reaches the engine, not the core,
    # and a replay's recorded features do not change with it, so not every offer moves a column).
    from tools import conventions_identity
    from tools.visualizer_replay import native_record_identity as layer_l

    offers = [key for key, _settings in conventions_identity.mode_runs("oscilloscope", True) if key not in ("", ":b")]
    assert offers
    base = layer_l.run("oscilloscope", seconds=SECONDS, module_dir=MODULE_DIR)["digests"]["columns"]["settings"]
    moved = []
    for key in offers:
        report = layer_l.run("oscilloscope", seconds=SECONDS, module_dir=MODULE_DIR, run_key=key)
        assert report["run"] == key and report["complete"], key
        if report["digests"]["columns"]["settings"] != base:
            moved.append(key)
    assert moved, offers
    with pytest.raises(ValueError):
        layer_l.run("oscilloscope", seconds=SECONDS, module_dir=MODULE_DIR, run_key=":no_such_offer=1")


@needs_module
@pytest.mark.parametrize("mode", ["bubble", "oscilloscope", "extruded_bubble", "shockwave_grid"])
@pytest.mark.parametrize("kind,column", [("setting", "settings"), ("block", "blocks")])
def test_a_perturbed_setting_and_a_perturbed_block_member_are_caught_at_their_input(qt_app, mode, kind, column, replay_clip):
    # Audit 9 L4: the settings and block levels are standing controls, as the record level's are.
    clean = _clean(mode)
    assert _again(mode)["stopped_at"] is None
    report = _run(mode, controls=[(kind, AT)], expect=clean)
    applied = report["controls_applied"][kind]
    assert applied >= AT and not report["complete"]
    assert report["stopped_at"] == {"input": applied, "column": column}


@needs_module
@pytest.mark.parametrize("mode", ["bubble", "oscilloscope", "extruded_bubble", "shockwave_grid"])
@pytest.mark.parametrize("kind", ["ulp", "drop"])
def test_a_one_ulp_record_change_and_a_dropped_frame_are_caught_at_their_input(qt_app, mode, kind, replay_clip):
    # Extruded Bubble's and Neon Lake's records change every frame (their clocks), so a dropped frame shows at the
    # record level; Bubble's and the Oscilloscope's from one input to the next too.
    report = _run(mode, controls=[(kind, AT)], expect=_clean(mode))
    applied = report["controls_applied"][kind]
    assert applied >= AT and not report["complete"]
    assert report["stopped_at"] == {"input": applied, "column": "record"}


# --------------------------------------------------------- Mirror Faces' wallpaper (the parity script's photograph)

def test_a_wallpaper_change_is_a_reflect_step_of_the_rigs_second_photograph_while_the_mode_shows(native_clip_cache):
    # The change goes where the take reaches its time, along the rig's own path (``OwnerRig.reflect``); the script's
    # first photograph (the parity script's) is kept, and the scripted run is that script. Controls: a mode that
    # reflects no photograph, a change at or past the mode switch and one past the take's end are refused.
    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import owner_render_parity as parity

    WALLPAPER_AT = layer_l.WALLPAPER_AT
    frames = native_clip_cache(SECONDS).frames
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
                            host=SimpleNamespace(scene_controller=Scene()))
    rig = SimpleNamespace(owner=owner, acceptance_presentation=None)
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


def _reflected_strength(monkeypatch, mode: str, state) -> dict:
    from types import SimpleNamespace

    import widgets.spotify_visualizer.config_applier as applier
    from tools.visualizer_replay import owner_worker_gate as gate

    written: dict = {}

    class Scene:
        def set_presentation_image(self, image):
            pass

    owner = SimpleNamespace(controller=SimpleNamespace(mode_id=mode, presentation_state=state),
                            host=SimpleNamespace(scene_controller=Scene()))
    monkeypatch.setattr(applier, "apply_presentation_vis_mode_kwargs", lambda _s, kwargs: written.update(kwargs))
    gate.OwnerRig.reflect(SimpleNamespace(owner=owner, acceptance_presentation=None), 1)
    return written


def test_the_rig_reflects_at_the_runs_own_mirror_strength(monkeypatch):
    # A run's Settings that give the mirror a strength keep it (the colour still's swept Reflection, the rig's
    # non-default 0.37); the rig's 0.6 is only for a mirror its Settings leave off. 3D Detail is High either way.
    from types import SimpleNamespace

    for mode, setting in (("extruded_spectrum", "extruded_spectrum_face_mirror"), ("sphere", "sphere_mirror")):
        state = SimpleNamespace(_backdrop=object(), **{f"_{setting}": 0.37})
        assert _reflected_strength(monkeypatch, mode, state) == {setting: 0.37, "scene3d_detail": "High"}


def test_control_a_mirror_left_off_reflects_at_the_rigs_strength(monkeypatch):
    # Off (0, its default) or unset, the rig turns the mirror on at 0.6, as before.
    from types import SimpleNamespace

    off = SimpleNamespace(_backdrop=object(), _extruded_spectrum_face_mirror=0.0)
    assert _reflected_strength(monkeypatch, "extruded_spectrum", off)["extruded_spectrum_face_mirror"] == 0.6
    unset = SimpleNamespace(_backdrop=object())
    assert _reflected_strength(monkeypatch, "sphere", unset)["sphere_mirror"] == 0.6


@needs_module
def test_extruded_spectrum_crossfades_its_mirror_faces_at_a_wallpaper_change_identically(qt_app, monkeypatch, replay_clip):
    # The route's records while Mirror Faces crossfades: a blend strictly between 0 and 1 (the previous wallpaper
    # still showing), every input digested. Control: the same slice without the change never crossfades (the first
    # photograph fades in with blend 1).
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
    assert report["complete"]
    assert report["run"] == ":wallpaper"
    assert len(fading) > 10 and fading == list(range(fading[0], fading[-1] + 1)), fading[:20]
    control, none = crossfading()
    assert control["complete"] and none == []


# ------------------------------------------------------------------------------------------- scripted runs
#: The coverage edits moved into the shipped clip's 5.5 s (after the park, before the 4.2 s switch).
SHORT_COVERAGE_AT = {"orbit": 3.6, "orbit_end": 3.75, "tier": 3.85, "stroke": 3.95, "reflection": 4.05}


@pytest.fixture(scope="module")
def coverage_clip(qt_app, native_clip_cache):
    return native_clip_cache(SECONDS)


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


def test_control_a_run_name_no_script_declares_is_refused(replay_clip):
    # A run name neither the Settings offers nor SCRIPTED_RUNS declare is refused.
    from tools.visualizer_replay import native_record_identity as layer_l

    with pytest.raises(ValueError, match=":coverage"):
        layer_l.run("shockwave_grid", seconds=SECONDS, run_key=":no_such_run")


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


def test_control_an_es_coverage_edit_past_the_take_is_refused(coverage_clip, monkeypatch):
    # An edit the take never reaches is refused, not dropped.
    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import owner_render_parity as parity

    mode = "extruded_spectrum"
    monkeypatch.setattr(layer_l, "ES_COVERAGE_AT", {**SHORT_ES_COVERAGE_AT, "other_extreme": 60.0})
    with pytest.raises(ValueError, match="too short"):
        layer_l.SCRIPTED_RUNS[mode][":coverage"](coverage_clip.frames, mode, parity.section_settings(mode, "a"))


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

    def held_by_a_preset(widgets, target, **kwargs):
        found = real(widgets, target, **kwargs)
        activation = found["resolved_activation"]
        config = {k: v for k, v in activation.resolved_config.items() if k != "sphere_shadow_softness"}
        return {**found, "resolved_activation": dataclasses.replace(activation, resolved_config=config)}

    monkeypatch.setattr(gate, "activation_inputs", held_by_a_preset)
    script = base[:at] + [("settings", {"sphere_shadow_softness": 0.0})] + base[at:at + 4]
    with pytest.raises(RuntimeError, match="does not reach the resolved config"):
        gate.identity_run(mode, script, worker=False, settings=parity.section_settings(mode, "a"))


def test_delivery_stream_retains_null_return_edge_and_leaves_legacy_none_stream_unchanged(tmp_path):
    import json
    from tools.visualizer_replay.native_record_identity import DeliveryStream
    from tools.visualizer_replay.native_stream_player import read_deliveries

    def write(folder, variants):
        stream = DeliveryStream(folder, "bubble")
        try:
            for index, variant in enumerate(variants):
                stream.add(index, {"drawn": True, "record": b"record", "variant": variant})
        finally:
            stream.close()
        return [json.loads(line) for line in (folder / "deliveries.jsonl").read_text().splitlines()][1:]

    legacy = write(tmp_path / "legacy", [None, None, None])
    assert all("variant" not in line for line in legacy)
    changed = write(tmp_path / "changed", [None, True, True, None])
    assert "variant" not in changed[0] and changed[1]["variant"] is True and "variant" not in changed[2]
    assert "variant" in changed[3] and changed[3]["variant"] is None
    _header, replay, _records = read_deliveries(tmp_path / "changed")
    variant = None
    states = []
    for line in replay:
        if "variant" in line:
            variant = line["variant"]
        states.append(variant)
    assert states == [None, True, True, None]


def _settings_fixture_file(tmp_path, mode, **edits):
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import reactivity_store as rs

    values = dict(parity.section_settings(mode, "a"), **edits)
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps({"mode": mode, "acceptance_fixture": {"tier": rs.tier(mode)},
                                "snapshot": {"widgets": {"spotify_visualizer": values}}}), encoding="utf-8")
    return path


def test_a_plain_delivery_run_honours_a_settings_fixture_and_a_plain_run_without_deliveries_refuses_it(tmp_path, monkeypatch, replay_clip):
    from tools.visualizer_replay import native_record_identity as layer_l
    from tools.visualizer_replay import owner_worker_gate as gate

    mode = "shockwave_grid"
    fixture = _settings_fixture_file(tmp_path, mode, shockwave_grid_marker_for_test=7)

    with pytest.raises(ValueError, match="would ignore it"):
        layer_l.run(mode, seconds=SECONDS, settings_file=fixture)

    class Reached(Exception):
        pass

    seen = {}

    def identity_run(_mode, _script, **options):
        seen.update(options["settings"])
        raise Reached

    monkeypatch.setattr(gate, "identity_run", identity_run)
    with pytest.raises(Reached):
        layer_l.run(mode, seconds=SECONDS, settings_file=fixture, deliveries=tmp_path / "deliveries")
    assert seen["shockwave_grid_marker_for_test"] == 7


def test_preset_at_lands_once_at_the_first_input_at_or_after_its_time_and_only_on_a_plain_delivery_run(tmp_path, replay_clip):
    from types import SimpleNamespace

    from tools.visualizer_replay import native_record_identity as layer_l

    frames = [SimpleNamespace(timestamp_us=i * 500_000) for i in range(6)]
    script = [("reflect", True)] + [("input", f) for f in frames]
    out = layer_l.with_preset_at(script, "extruded_bubble", 1.2)
    assert out.count(("preset", "extruded_bubble")) == 1
    at = out.index(("preset", "extruded_bubble"))
    assert out[at + 1] == ("input", frames[3]) and out[at - 1] == ("input", frames[2])
    assert [e for e in out if e != ("preset", "extruded_bubble")] == script
    with pytest.raises(ValueError, match="past the end"):
        layer_l.with_preset_at(script, "extruded_bubble", 99)
    mode = "extruded_bubble"
    for options in ({}, {"acceptance": True, "deliveries": tmp_path}, {"deliveries": tmp_path, "run_key": ":x"}):
        with pytest.raises(ValueError, match="--preset-at"):
            layer_l.run(mode, seconds=SECONDS, preset_at=1.4, **options)
