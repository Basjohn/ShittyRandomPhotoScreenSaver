"""N5.6 "Native record and route", sub-box 3: Extruded Bubble's worker record, its route settings and its program as
the native core admits them (``extruded_bubble_native_schema``, ``rendering.native.extruded_bubble_values``,
``rendering.native.extruded_bubble_program``). Each check has a negative control seen failing."""
from __future__ import annotations

import dataclasses
import json
import os
import re
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from rendering.native import loader

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import BUILT as MODULE_BUILT, MODULE_DIR  # noqa: E402
BUILT = MODULE_BUILT
WINDOW = (1920.0, 1080.0)
#: The core's field-name rule (``mode_schema.cpp`` ``identifier``): lower case, digits and ``_``, 1 to 64 long.
_FIELD_NAME = re.compile(r"[a-z0-9_]{1,64}")


def _mutated(module, *edits):
    """A copy of ``module`` with each (old, new) applied once: a negative control's broken rule."""
    source = Path(module.__file__).read_text(encoding="utf-8")
    for old, new in edits:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    copy = types.ModuleType(module.__name__ + "_control")
    copy.__file__ = module.__file__
    sys.modules[copy.__name__] = copy
    try:
        exec(compile(source, module.__file__, "exec"), copy.__dict__)
    finally:
        sys.modules.pop(copy.__name__, None)
    return copy


def _presentation(extent=(640.0, 360.0)):
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from tests._visualizer_presentation import resolve_presentation

    return resolve_presentation(policy=get_visualizer_presentation_policy("extruded_bubble"), display_size=WINDOW,
                                viewport_extent=extent, outer_origin=(803.0, 517.0), dpr=1.5, border_width=2.0,
                                corner_radius=8.0)


def _card(presentation) -> dict:
    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    pixels = (int(round(WINDOW[0] * 1.5)), int(round(WINDOW[1] * 1.5)))
    geometry = composite_geometry(presentation, quad_aligned=True, pixel_ratio=window_pixel_ratio(WINDOW, pixels))
    route = NativeVisualizerRoute(None, SimpleNamespace())
    return route.card(presentation, SimpleNamespace(presentation=presentation), geometry, (WINDOW, pixels))


def _snapshot(extent=(640.0, 360.0), **state):
    from tests.test_extruded_bubble_renderer import _snapshot as preview

    snapshot = preview()
    logical = snapshot.logical
    if state:
        logical = dataclasses.replace(logical, mode_state=dataclasses.replace(logical.mode_state, **state))
    return dataclasses.replace(snapshot, logical=logical, presentation=_presentation(extent))


def _programs():
    from rendering.native.extruded_bubble_shaders import PROGRAMS
    from rendering.native.extruded_bubble_values import block_members

    return {program: block_members(program) for program in PROGRAMS}


# ------------------------------------------------------------------------------------------------ the names

def _check_names(member_name):
    for program, members in _programs().items():
        for member in members:
            assert _FIELD_NAME.fullmatch(member_name(program, member)), (program, member)


def test_every_member_is_named_by_the_cores_field_name_rule():
    from core.visualizer_engine import extruded_bubble_native_schema as schema
    from rendering.native import extruded_bubble_shaders as shaders

    _check_names(shaders.member_name)
    assert all(_FIELD_NAME.fullmatch(name) for name in schema.FIELD_NAMES)


def test_control_the_programs_own_member_spelling_is_refused_by_the_rule():
    from rendering.native import extruded_bubble_shaders as shaders

    camel = _mutated(shaders, ("    return f\"{program}_{re.sub(r'(?<!^)(?=[A-Z])', '_', member).lower()}\"",
                               "    return f\"{program}_{member}\""))
    with pytest.raises(AssertionError):
        _check_names(camel.member_name)


def test_the_schema_is_a_runtime_schema_of_its_mode():
    from core.visualizer_engine import extruded_bubble_native_schema as schema
    from core.visualizer_engine.native_schema import runtime_schemas, schema_for_mode

    assert runtime_schemas()[schema.SCHEMA_ID] is schema.SCHEMA is schema_for_mode("extruded_bubble")


# ------------------------------------------------------------------------- the record and the settings, split

def _check_filled(settings: dict, record_names: set):
    """Every non-core member of every program is filled exactly once: by the record, by an unscoped setting, or by a
    setting scoped to each of the program's passes; nothing is both a record field and a setting."""
    from rendering.native.extruded_bubble_shaders import member_name
    from rendering.native.extruded_bubble_values import BLUR_PASSES, FACE_PASSES, PROXY_PASSES

    passes = {"probe_backdrop": FACE_PASSES, "proxies": PROXY_PASSES, "blur": BLUR_PASSES}
    plain = {name for name in settings if "@" not in name}
    scoped: dict[str, set] = {}
    for name in settings:
        if "@" in name:
            member, step = name.split("@")
            scoped.setdefault(member, set()).add(step)
    assert not plain & record_names
    for program, members in _programs().items():
        for member in members:
            name = member_name(program, member)
            sources = (name in record_names) + (name in plain) + (scoped.get(name) == set(passes.get(program, ())))
            assert sources == 1, (program, member, sources)


@pytest.mark.qt
def test_the_record_and_the_settings_fill_every_member_once(qt_app):
    from core.visualizer_engine import extruded_bubble_native_schema as schema
    from rendering.native.extruded_bubble_values import settings

    snapshot = _snapshot()
    names = {name for name, _kind, _count in schema.MEMBER_ENTRIES}
    _check_filled(settings(snapshot, _card(snapshot.presentation)), names)


@pytest.mark.qt
def test_control_a_member_no_side_fills_is_seen(qt_app):
    from core.visualizer_engine import extruded_bubble_native_schema as schema
    from rendering.native.extruded_bubble_values import settings

    snapshot = _snapshot()
    values = dict(settings(snapshot, _card(snapshot.presentation)))
    values.pop("shells_u_projection")
    with pytest.raises(AssertionError):
        _check_filled(values, {name for name, _kind, _count in schema.MEMBER_ENTRIES})


def _check_moves(state_values):
    """The frame's phase moves the record's members and nothing of the settings; the card's size moves the settings
    and, of the record, only the light's pixel on screen."""
    from rendering.native.extruded_bubble_values import settings_values, card_geometry

    a, b = _snapshot(motion_phase=1.25), _snapshot(motion_phase=2.5)
    geometry = card_geometry(a.presentation)
    members_a, members_b = state_values(a.logical.mode_state, geometry)[0], state_values(b.logical.mode_state,
                                                                                         geometry)[0]
    assert members_a["backdrop"]["uTime"] != members_b["backdrop"]["uTime"]
    assert members_a["trails"]["uTrailTime"] != members_b["trails"]["uTrailTime"]
    parameters = a.logical.mode_state.parameters
    assert settings_values(parameters, card_geometry(a.presentation)) == settings_values(
        b.logical.mode_state.parameters, card_geometry(b.presentation))
    wide = _snapshot((800.0, 360.0), motion_phase=1.25)
    moved = settings_values(parameters, card_geometry(wide.presentation))
    assert moved["backdrop_u_frame_size"] != settings_values(parameters, card_geometry(a.presentation))[
        "backdrop_u_frame_size"]

    def off_screen(members):
        return {program: {m: v for m, v in held.items() if m != "uSunScreen"} for program, held in members.items()}

    assert off_screen(state_values(wide.logical.mode_state, card_geometry(wide.presentation))[0]) == off_screen(
        members_a)


def _turned(snapshot, by=0.25):
    """``snapshot`` with its camera turned and tilted (what an orbit, a flight or Auto Rotate does every frame)."""
    state = snapshot.logical.mode_state
    parameters = dict(state.parameters)
    parameters["extruded_bubble_turn"] = float(parameters["extruded_bubble_turn"]) + by
    parameters["extruded_bubble_tilt"] = float(parameters["extruded_bubble_tilt"]) + by / 4.0
    logical = dataclasses.replace(snapshot.logical, mode_state=dataclasses.replace(state, parameters=parameters))
    return dataclasses.replace(snapshot, logical=logical)


def _check_pose(values):
    """N5.6 (28 Nov): the camera's pose moves the record's members and nothing of the settings (Auto Rotate re-packed
    every setting every frame, 9 ms in the core under the GIL)."""
    snapshot = _snapshot()
    turned = _turned(snapshot)
    geometry = values.card_geometry(snapshot.presentation)
    assert values.settings_values(snapshot.logical.mode_state.parameters, geometry) == values.settings_values(
        turned.logical.mode_state.parameters, geometry)
    still, moved = (values.state_values(s.logical.mode_state, geometry)[0] for s in (snapshot, turned))
    for program, member in (("shells", "uViewToWorld"), ("shells", "uWorldToView"), ("backdrop", "uEye"),
                            ("specks", "uWorldToView"), ("trails", "uEye")):
        assert still[program][member] != moved[program][member], (program, member)


@pytest.mark.qt
def test_the_cameras_pose_moves_the_record_and_never_the_settings(qt_app):
    from rendering.native import extruded_bubble_values as values

    _check_pose(values)


@pytest.mark.qt
def test_control_settings_carrying_the_pose_are_seen(qt_app):
    from rendering.native import extruded_bubble_values as values

    carried = _mutated(values, ('_POSE = frozenset({"uViewToWorld", "uEye", "uSunBelow"})', '_POSE = frozenset()'),
                       ('_VIEW_POSE = _POSE | {"uWorldToView", "uSunScreen"}', '_VIEW_POSE = _POSE'),
                       ('        0.0, 0.0, card_w / card_h,',
                        '        float(parameter(parameters, "extruded_bubble_turn")), 0.0, card_w / card_h,'))
    with pytest.raises(AssertionError):
        _check_pose(carried)


def _check_memo(values):
    """The route's settings are computed again only when a parameter they read changes: a turned camera (read by
    none) keeps the very same settings, a changed light strength (read) gives new ones."""
    snapshot = _snapshot(motion_phase=0.5)
    card = _card(snapshot.presentation)
    first = values.settings(snapshot, card)
    assert values.settings(_turned(snapshot, 0.125), card) is first
    state = snapshot.logical.mode_state
    parameters = dict(state.parameters)
    parameters["extruded_bubble_light_strength"] = float(parameters["extruded_bubble_light_strength"]) * 0.5 + 0.1
    brighter = dataclasses.replace(snapshot, logical=dataclasses.replace(
        snapshot.logical, mode_state=dataclasses.replace(state, parameters=parameters)))
    assert values.settings(brighter, card) != first
    assert values.settings(brighter, card) == values.settings_values(parameters,
                                                                     values.card_geometry(snapshot.presentation))


@pytest.mark.qt
def test_the_settings_are_kept_until_a_parameter_they_read_changes(qt_app):
    from rendering.native import extruded_bubble_values as values

    _check_memo(values)


@pytest.mark.qt
def test_control_a_memo_keyed_by_every_parameter_misses_a_turned_camera(qt_app):
    from rendering.native import extruded_bubble_values as values

    whole = _mutated(values, ("        entries.insert(0, (tuple(reads.read.items()), rest, value))",
                              "        entries.insert(0, (tuple((n, parameters[n]) for n in parameters), rest, value))"))
    with pytest.raises(AssertionError):
        _check_memo(whole)


@pytest.mark.qt
def test_control_a_memo_blind_to_the_parameters_keeps_stale_settings(qt_app):
    from rendering.native import extruded_bubble_values as values

    blind = _mutated(values, ("                if lookup.get(name, _ABSENT) != value:", "                if False:"))
    with pytest.raises(AssertionError):
        _check_memo(blind)


def _check_two_cards(values, monkeypatch):
    """Two displays drawing Extruded Bubble at once on cards of different sizes, their frames alternating with the
    camera turning: each card's settings and geometry are computed once, never again every frame (a single kept entry
    each evicted the other, which brought R-261's per-frame cost back)."""
    computed = {"settings": 0, "geometry": 0}
    settings_values, card_geometry = values.settings_values, values.card_geometry

    def counted_settings(*args):
        computed["settings"] += 1
        return settings_values(*args)

    def counted_geometry(*args):
        computed["geometry"] += 1
        return card_geometry(*args)

    monkeypatch.setattr(values, "settings_values", counted_settings)
    monkeypatch.setattr(values, "card_geometry", counted_geometry)
    cards = [_snapshot((640.0, 360.0), motion_phase=0.5), _snapshot((800.0, 450.0), motion_phase=0.5)]
    first = [values.settings(s, None) for s in cards]
    assert first[0] != first[1]
    computed.update(settings=0, geometry=0)  # the first frame of each card may compute (or find an earlier test's)
    for frame in range(1, 7):
        for i, snapshot in enumerate(cards):
            assert values.settings(_turned(snapshot, frame / 8.0), None) is first[i], (frame, i)
    assert computed == {"settings": 0, "geometry": 0}, computed


@pytest.mark.qt
def test_two_cards_drawing_at_once_keep_their_own_settings(qt_app, monkeypatch):
    from rendering.native import extruded_bubble_values as values

    _check_two_cards(values, monkeypatch)


@pytest.mark.qt
def test_control_a_single_kept_entry_recomputes_every_frame_of_two_cards(qt_app, monkeypatch):
    from rendering.native import extruded_bubble_values as values

    single = _mutated(values, ("_KEPT = 8", "_KEPT = 1"))
    with pytest.raises(AssertionError, match=r"\(1, 0\)"):
        _check_two_cards(single, monkeypatch)


def lens_shift_reaches(settings, snapshot, card_geometry, owner, monkeypatch) -> set:
    """The settings members a lens shift set on the Python owner moves (the native route's reading of its one owner)."""
    zero = settings(snapshot, card_geometry)
    monkeypatch.setattr(owner, "LENS_SHIFT", (0.25, -0.125))
    shifted = settings(snapshot, card_geometry)
    monkeypatch.setattr(owner, "LENS_SHIFT", (0.0, 0.0))
    assert settings(snapshot, card_geometry) == zero
    moved = {name for name in zero if shifted[name] != zero[name]}
    assert all(tuple(shifted[name]) == (0.25, -0.125) for name in moved)
    return moved


@pytest.mark.qt
def test_the_native_settings_read_the_python_owners_lens_shift(qt_app, monkeypatch):
    """N5.6: the lens shift is settable for the odd-target bullet, from one owner both routes read (zero in the
    product); the cached settings see a set shift."""
    from rendering.native import extruded_bubble_values as values
    from rendering.quick.visualizer.implementations import extruded_bubble as owner

    snapshot = _snapshot()
    moved = lens_shift_reaches(values.settings, snapshot, _card(snapshot.presentation), owner, monkeypatch)
    assert {"shafts_u_lens_shift", "backdrop_u_lens_shift"} <= moved
    assert all("lens_shift" in name for name in moved)
    # Negative control: a settings function holding its own zero (the pre-N5.6 route) moves nothing.
    held = values.settings(snapshot, _card(snapshot.presentation))
    assert lens_shift_reaches(lambda *_a: held, snapshot, None, owner, monkeypatch) == set()


@pytest.mark.qt
def test_the_frame_moves_the_record_and_the_card_the_settings(qt_app):
    from rendering.native.extruded_bubble_values import state_values

    _check_moves(state_values)


@pytest.mark.qt
def test_control_a_record_that_ignores_the_phase_is_seen(qt_app):
    from rendering.native import extruded_bubble_values as values

    frozen = _mutated(values, ('    common = {"uTime": steady(state.motion_phase),', '    common = {"uTime": steady(0.0),'),
                      ('"trails": {"uTrailTime": steady(state.motion_phase)}', '"trails": {"uTrailTime": steady(0.0)}'))
    with pytest.raises(AssertionError):
        _check_moves(frozen.state_values)


# ------------------------------------------------------------------------------------- the core's admission

def _core():
    if not BUILT:
        pytest.skip("the native core is not built in this checkout")
    from rendering import native

    try:
        core = native.load(MODULE_DIR)
    except native.NativeCoreUnavailable as exc:
        pytest.skip(f"the built module is not this commit's ABI ({exc.reason})")
    if int(core.abi) < 47:
        pytest.skip("the module predates ABI 47 (a capture read between transparent passes): its build is pending")
    return core


def _admit(core, mutate=None, snapshot=None):
    """The built core's admission of the program with a frame's record and its settings (``mode_blocks``)."""
    from core.visualizer_engine import extruded_bubble_native_schema as schema
    from rendering.native import extruded_bubble_program as program_module
    from rendering.native.extruded_bubble_values import settings
    from rendering.native.mode import _card as card_json, _settings as settings_json, program_json, schema_table_entry
    from rendering.quick.visualizer.native_route import _ModeContent

    snapshot = _snapshot() if snapshot is None else snapshot
    card = _card(snapshot.presentation)
    values = settings(snapshot, card)
    program = program_module.program(program_module.variant_of(snapshot))
    if mutate is not None:
        program, values = mutate(program, dict(values))
    declared, packs = program_json(program["passes"], program["targets"], program["streams"], program["buffers"],
                                   program["images"], unread=program["unread"])
    shown = card_json(_ModeContent.shown_card(None, card, snapshot))
    blocks, facts = core.module.mode_blocks(json.dumps(dict(schema_table_entry(schema.SCHEMA))), declared, packs,
                                            settings_json(values), schema.SCHEMA.encode_drawn(snapshot), shown,
                                            tuple(int(v) for v in card["target_size"]))
    return blocks, json.loads(facts)


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
def test_the_built_core_admits_the_program_with_its_record_and_settings(qt_app):
    from rendering.native import extruded_bubble_program as program_module

    blocks, _facts = _admit(_core())
    assert len(blocks) == len(program_module.program((4, False, False))["passes"])


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
def test_the_built_core_admits_the_program_with_the_kelp_habitat(qt_app):
    plain = _snapshot()
    parameters = {**dict(plain.logical.mode_state.parameters), "extruded_bubble_kelp": True}
    blocks, _facts = _admit(_core(), snapshot=_snapshot(parameters=parameters))
    without, _facts = _admit(_core(), snapshot=plain)
    assert len(blocks) > len(without)
    # Its bubbles clear: they soften by themselves, so the near layer's passes are gone.
    clear, _facts = _admit(_core(), snapshot=_snapshot(parameters={**parameters, "extruded_bubble_atmosphere": 0.5}))
    assert len(clear) < len(blocks)


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
@pytest.mark.parametrize("ground", ["Valley", "Shelf"])
@pytest.mark.parametrize("method", ["Native", "DLSS", "FSR"])
@pytest.mark.parametrize("shadow", [0.0, 1.0])
def test_the_built_core_admits_either_ground_at_every_render_method(qt_app, ground, method, shadow):
    """The scene drawn at the card's size or scaled below it: every setting filled, and none for a pass that is not there."""
    parameters = {**dict(_snapshot().logical.mode_state.parameters), "extruded_bubble_kelp": True,
                  "extruded_bubble_light_type": "Sunlit Surface", "extruded_bubble_kelp_ground": ground,
                  "extruded_bubble_shelf_shadow": shadow, "scene3d_render_method": method}
    blocks, _facts = _admit(_core(), snapshot=_snapshot(parameters=parameters))
    assert blocks


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
@pytest.mark.parametrize("ground", [None, "Valley", "Shelf"])
@pytest.mark.parametrize("method", ["Native", "DLSS", "FSR"])
def test_the_built_core_admits_the_scene_with_all_its_parts_on(qt_app, ground, method):
    """Whatever the Studio can switch on together is drawn together: Lanterns in the ice scene once asked for a ninth stream."""
    parameters = {**dict(_snapshot().logical.mode_state.parameters), "scene3d_render_method": method,
                  "extruded_bubble_light_type": "Sunlit Surface", "extruded_bubble_atmosphere": 0.5,
                  "extruded_bubble_kelp": ground is not None, "extruded_bubble_kelp_ground": ground or "Valley",
                  "extruded_bubble_shelf_shadow": 1.0, "extruded_bubble_lanterns": True, "extruded_bubble_soft_tails": 0.5,
                  "extruded_bubble_wake_trails": 0.5, "extruded_bubble_dissolve": True, "extruded_bubble_ice": True,
                  "extruded_bubble_frost": (0.5, 1.0), "extruded_bubble_ice_sheet": 1.0,
                  "extruded_bubble_ice_chunks": (0.5, 1.0), "extruded_bubble_ice_dust": 0.5}
    blocks, _facts = _admit(_core(), snapshot=_snapshot(parameters=parameters))
    assert blocks


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
def test_control_a_setting_left_out_is_refused_unfilled(qt_app):
    def drop(program, values):
        values.pop("shells_u_projection")
        return program, values
    with pytest.raises(ValueError, match="unfilled"):
        _admit(_core(), drop)


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
def test_control_a_glass_pass_sampling_the_live_scene_is_still_refused(qt_app):
    """ABI 47 lets the glass passes after the first read the scene's capture; the scene's own colour stays refused."""
    def live(program, values):
        passes = []
        for p in program["passes"]:
            if p.name == "clusters":
                p = dataclasses.replace(p, samplers=tuple(
                    dataclasses.replace(s, texture="scene.colour") if s.texture == "scene.capture_colour" else s
                    for s in p.samplers))
            passes.append(p)
        return {**program, "passes": passes}, values
    with pytest.raises(ValueError, match="reads 'scene' between its transparency target's first pass"):
        _admit(_core(), live)


def _oriented_aperture(presentation) -> float:
    """The aperture the Python renderer draws with: ``framed_aperture_scale`` of ``orient_visualizer_scene_frame``'s
    presentation (``ExtrudedBubbleRenderer.render``)."""
    from dataclasses import dataclass

    from rendering.quick.scene3d.frame import orient_visualizer_scene_frame
    from widgets.spotify_visualizer.presentation_geometry import framed_aperture_scale

    @dataclass(frozen=True)
    class Snapshot:
        presentation: object

    @dataclass(frozen=True)
    class Frame:
        snapshot: Snapshot
        viewport: tuple
        logical_size: tuple
        matrix_values: tuple
        content_rotation_quarters: int
        oriented_logical_size: tuple
        logical_content_rect: tuple
        scene_output_rotation: int = 0
        scene_output_viewport: tuple | None = None

    from rendering.native.spectrum import _ortho_item_matrix

    quarters = presentation.content_rotation_quarters
    size = tuple(presentation.outer_rect[2:])
    oriented = size[::-1] if quarters & 1 else size
    frame = Frame(Snapshot(presentation), (0, 0, 2880, 1620), size,
                  _ortho_item_matrix(WINDOW, tuple(presentation.outer_rect[:2]), single=True), quarters, oriented,
                  (0.0, 0.0, *oriented))
    return framed_aperture_scale(orient_visualizer_scene_frame(frame).snapshot.presentation)


@pytest.mark.parametrize("quarters", (0, 1, 2, 3))
def test_a_turned_cards_aperture_is_the_python_renderers_oriented_one(quarters):
    """N5.6 turned-card run (28 Nov): the native settings took the framed aperture of the physical viewport extent,
    the Python renderer of the oriented frame's (the logical extent); under an odd quarter turn the native scene drew
    zoomed by the card's aspect. Negative control: the physical extent's aperture differs at odd quarters."""
    from rendering.native import extruded_bubble_values as values
    from tests._visualizer_presentation import resolve_presentation
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy

    presentation = resolve_presentation(
        policy=get_visualizer_presentation_policy("extruded_bubble"), display_size=WINDOW,
        viewport_extent=(422.0, 282.0), outer_origin=(30.0, 30.0), dpr=1.5, border_width=4.0, content_inset=3.0,
        content_rotation_quarters=quarters)
    assert presentation.content_rotation_quarters == quarters
    expected = _oriented_aperture(presentation)
    assert values.card_geometry(presentation)["aperture"] == pytest.approx(expected, rel=1e-12)
    control = _mutated(values, ("    if presentation.content_rotation_quarters & 1:\n",
                                "    if False:\n"))
    physical = control.card_geometry(presentation)["aperture"]
    assert (physical == pytest.approx(expected, rel=1e-12)) == (not quarters & 1)
