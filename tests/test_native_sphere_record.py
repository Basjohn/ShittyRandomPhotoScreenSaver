"""Sphere's native record and settings (Current_Plan.md N5.3, "Sphere's port": worker record and settings).

The record (``sphere_native_schema``) carries what follows the frame and the settings (``sphere_values.settings_values``)
what the Settings and the card decide; between them they fill every native member of the frame block exactly once
(the five members Python patches between its layers once per layer: ``sphere_values.LAYERED_MEMBERS``; ``uRenderPass``
each native pass's constant, ``uTargetSize`` the core's ``u_target_px``), and together they are the Python renderer's
own blocks: the producer to match is ``QuickSphereVoxelRenderer.render`` with ``_draw_scene_shadow``, whose packed
block (the hero's) and each layer's patch of it (the soft layer's, the shadow's) are captured at each frame and
compared byte for byte, layer by layer. Mirror Cubes' wallpaper history (the first wallpaper's fade-in, a crossfade, a
transition's longer one, Mirror Cubes off and on again) is stepped through the same frames on both sides.

Negative controls: a member neither side fills is seen; a member the frame moves, taken as a setting, is seen; a record
that drops a frame term, a shadow layer given the hero's colour, or a history that forgets the previous wallpaper,
differs from the renderer's blocks; a non-finite term is refused.
"""
from __future__ import annotations

import dataclasses

import pytest

from core.visualizer_engine import sphere_native_schema as schema
from rendering.native import sphere_values as values
from tests.test_qtquick_extruded_spectrum import H, W, _wallpaper
from tests.test_qtquick_extruded_spectrum import _snapshot as _any_snapshot

pytestmark = pytest.mark.qt

#: Python's members the native block fills otherwise: the core's own (``uMatrix``, ``uItemSize``), the passes'
#: constant (``uRenderPass``), the core's ``u_target_px`` (``uTargetSize``) and the wallpaper map in the window's
#: pixels (``uBackdropMap``: its own check below), and the content fade (``uFade``: the core's ``u_fade``, the card's
#: scene-faded content fade; layer L compares it).
_NOT_COMPARED = ("uMatrix", "uItemSize", "uRenderPass", "uTargetSize", "uBackdropMap", "uFade")


def _snapshot(at: float | None = None, cohorts=None, **parameters):
    snapshot = _any_snapshot(mode="sphere", at=at, **parameters)
    if cohorts is not None:
        state = dataclasses.replace(snapshot.logical.mode_state, particle_cohorts=tuple(cohorts))
        snapshot = dataclasses.replace(snapshot, logical=dataclasses.replace(snapshot.logical, mode_state=state))
    return snapshot


def _cohorts(outtake: bool):
    from widgets.spotify_visualizer.render_state import SphereParticleCohort

    return [SphereParticleCohort(progress=0.2 + 0.15 * i, strength=0.8, density=0.9 - 0.1 * i, section=i, lane=3 - i,
                                 velocity_accent=0.3, vocal_bounce=0.25 * i, outtake=outtake and i % 2 == 0)
            for i in range(4)]


def _every_setting(snapshot) -> dict:
    frame = values.card_frame(snapshot.presentation, viewport=(0, 0, W, H))
    return values.settings_values(snapshot.logical.mode_state.parameters, snapshot.presentation, frame)


def _state_names() -> set[str]:
    return {name for name, _kind, _count in schema.MEMBER_ENTRIES}


def _check_filled(state_names, settings) -> None:
    sides = {}
    for name in values.native_fields():
        sides[name] = [side for side, names in (("record", state_names), ("settings", settings)) if name in names]
    unfilled = sorted(name for name, filled in sides.items() if not filled)
    twice = sorted(name for name, filled in sides.items() if len(filled) > 1)
    assert not unfilled, f"no side fills {unfilled}"
    assert not twice, f"both sides fill {twice}"


def test_the_record_and_the_settings_fill_every_member_once():
    _check_filled(_state_names(), _every_setting(_snapshot()))


def test_control_a_member_no_side_fills_is_seen():
    settings = dict(_every_setting(_snapshot()))
    settings.pop(values.layer_member_name("soft", "uVoxelScale"))
    with pytest.raises(AssertionError, match="no side fills"):
        _check_filled(_state_names(), settings)


def test_the_schema_is_a_runtime_schema_of_its_mode_and_round_trips():
    from core.visualizer_engine.native_schema import runtime_schemas, schema_for_mode

    assert schema_for_mode(schema.MODE_ID) is schema.SCHEMA
    assert schema.SCHEMA in runtime_schemas().values() or schema.MODE_ID in runtime_schemas()
    snapshot = _snapshot(cohorts=_cohorts(True), sphere_fade_incoming_blocks=True)
    decoded = schema.decode(schema.encode_drawn(snapshot))
    projected = schema.project(snapshot.logical, snapshot.presentation)
    assert decoded.keys() == projected.keys()
    for name, value in projected.items():
        assert decoded[name] == pytest.approx(value), name
    assert decoded["outtake"] == 1 and decoded["sphere_u_cohort_count"] == 4
    with pytest.raises(Exception):
        schema.encode(snapshot.logical)            # the shadow's offset is the card's


def test_the_outtake_draws_follow_fade_incoming_and_a_departing_cohort():
    for fade, outtake, expected in ((True, True, 1), (False, True, 0), (True, False, 0)):
        snapshot = _snapshot(cohorts=_cohorts(outtake), sphere_fade_incoming_blocks=fade)
        assert schema.decode(schema.encode_drawn(snapshot))["outtake"] == expected, (fade, outtake)


def test_every_whole_number_field_is_bounded_for_the_core():
    bounded = {name for name, _rule, _limit in schema.FIELD_CHECKS}
    whole = {name for name, kind, _count in (*schema.MEMBER_ENTRIES, *schema.RECORD_ENTRIES) if kind == "u32"}
    assert whole <= bounded, f"unbounded u32 fields: {sorted(whole - bounded)}"


def test_control_a_non_finite_term_is_refused(monkeypatch):
    from core.visualizer_engine.native_schema import NativeSchemaError

    real = values.state_values

    def poisoned(*args):
        members, fields = real(*args)
        members["uSizePulse"] = float("inf")
        return members, fields

    monkeypatch.setattr(values, "state_values", poisoned)
    with pytest.raises(NativeSchemaError, match="sphere_u_size_pulse is not 1 finite"):
        schema.encode_drawn(_snapshot())


# ------------------------------------------------------------------------------- against the Python renderer

@pytest.fixture
def target(qt_app):
    from rendering.quick.visualizer.render_host import QuickVisualizerRenderHost
    from tests.test_qtquick_extruded_spectrum import _Target

    capture, host = _Target(), QuickVisualizerRenderHost()
    try:
        yield capture, host
    finally:
        assert capture.capture.context.makeCurrent(capture.capture.surface)
        host.release_resources()
        capture.close()


class _Layers(dict):
    """The renderer's values by layer, and how many layers it drew a second time (the outtake draws)."""

    outtake_draws = 0


def _python_frame(capture, host, snapshot, monkeypatch) -> dict[str, dict]:
    """The renderer's values of one frame by layer: the hero's packed block and each shadow layer's patch of it (the
    soft layer's first when there are two), with the outtake draws' flip (``uRenderPass``) seen."""
    from rendering.gl_programs.scene3d import Scene3DBlockLayout
    from rendering.quick.visualizer.implementations import sphere_voxel as sv

    hero: list[dict] = []
    patches: list[dict] = []
    pack, patch_ = Scene3DBlockLayout.pack, Scene3DBlockLayout.patch

    def recording_pack(self, block_values):
        if self is sv._SPHERE_FRAME_BLOCK:
            hero.append(dict(block_values))
        return pack(self, block_values)

    def recording_patch(self, data, block_values):
        if self is sv._SPHERE_FRAME_BLOCK:
            patches.append(dict(block_values))
        return patch_(self, data, block_values)

    with monkeypatch.context() as patch:
        patch.setattr(Scene3DBlockLayout, "pack", recording_pack)
        patch.setattr(Scene3DBlockLayout, "patch", recording_patch)
        capture.render(host, snapshot)
    if not hero:
        return {}
    flips = [p for p in patches if set(p) == {"uRenderPass"}]       # the outtake draws' (``update_fields``)
    patches = [p for p in patches if set(p) != {"uRenderPass"}]
    assert len(hero) == 1 and len(patches) <= 2, (len(hero), len(patches))
    assert all(p == {"uRenderPass": 1} for p in flips) and len(flips) in (0, 1 + len(patches)), flips
    layers = _Layers(hero=hero[0])
    layers.outtake_draws = len(flips)
    for layer, overlay in zip(("soft", "shadow")[2 - len(patches):], patches):
        layers[layer] = {**hero[0], **overlay}
    return layers


def _settled(capture, host, snapshot, monkeypatch):
    for _ in range(3):
        capture.render(host, snapshot)
    return _python_frame(capture, host, snapshot, monkeypatch)


def _native(snapshot, reflection=None) -> tuple[dict[str, dict], dict]:
    """The block's members by unprefixed name for each layer, from the decoded record and the settings; and the
    record."""
    payload = schema.encode_drawn(snapshot) if reflection is None else schema.encode_held(snapshot, reflection)
    decoded = schema.decode(payload)
    settings = _every_setting(snapshot)
    layers = {}
    for layer in values.LAYERS:
        filled = {}
        for member in values.block_members():
            name = values.pass_member_name(layer, member)
            filled[member] = decoded[name] if name in decoded else settings[name]
            if member in values.FLOAT_ARRAYS:            # f64 in the record, the Python block's ints: exact
                assert all(float(v).is_integer() for v in filled[member]), (member, filled[member])
                filled[member] = tuple(int(v) for v in filled[member])
        layers[layer] = filled
    return layers, decoded


def _mirrored(snapshot) -> bool:
    from rendering.quick.visualizer.implementations.sphere_voxel import sphere_mirror

    return sphere_mirror(snapshot.logical.mode_state.parameters) > 0.0


def _check_blocks(python: dict[str, dict], native: dict[str, dict]) -> None:
    from rendering.gl_programs.portable import pack_block

    layout = values.block_layout()
    fields = dict(layout.fields)
    differing = {}
    for layer, recorded in python.items():
        theirs = {m: v for m, v in recorded.items() if m in fields}
        ours = dict(native[layer])
        for member in _NOT_COMPARED:
            if member in theirs:
                ours[member] = theirs[member]
        if pack_block(layout, ours) != pack_block(layout, theirs):
            differing[layer] = [m for m in fields
                                if pack_block(layout, {**theirs, m: ours.get(m)}) != pack_block(layout, theirs)]
    assert not differing, f"the native values differ from the renderer's blocks (by layer): {differing}"


def _passes(snapshot) -> set[str]:
    parameters, presentation = snapshot.logical.mode_state.parameters, snapshot.presentation
    layers = {"hero"}
    if values.shadow_shown(presentation, parameters):
        layers.add("shadow")
    if values.soft_shown(presentation, parameters):
        layers.add("soft")
    return layers


_SHADOW = dict(sphere_shadow_enabled=True, sphere_shadow_opacity=0.8, sphere_shadow_distance=1.2,
               sphere_shadow_size=1.15, sphere_light_direction="NW")
_SCENES = {
    "default": (lambda: _snapshot(at=2.5), None),
    "shadow, soft": (lambda: _snapshot(at=4.0, sphere_shadow_softness=0.3, **_SHADOW), {"hero", "soft", "shadow"}),
    "shadow, hard": (lambda: _snapshot(at=4.0, sphere_shadow_softness=0.0, **_SHADOW), {"hero", "shadow"}),
    "shadow off": (lambda: _snapshot(sphere_shadow_enabled=False), {"hero"}),
    "outtake cohorts, soft shadow": (lambda: _snapshot(at=6.0, cohorts=_cohorts(True), sphere_fade_incoming_blocks=True,
                                                       sphere_shadow_softness=0.45, **_SHADOW),
                                     {"hero", "soft", "shadow"}),
    "intake cohorts": (lambda: _snapshot(at=6.0, cohorts=_cohorts(False), sphere_fade_incoming_blocks=False),
                       None),
    "rainbow, cel, depth, reverse spin": (lambda: _snapshot(
        at=11.0, sphere_taste_the_rainbow_enabled=True, sphere_taste_the_rainbow_surfaces=True,
        sphere_taste_the_rainbow_edges=True, sphere_taste_the_rainbow_speed=0.4, sphere_cel_shading=True,
        sphere_depth_shading_enabled=True, sphere_depth_shading_strength=0.7, sphere_spin_direction="Reverse",
        sphere_shadow_enabled=False), {"hero"}),
    "rainbow off with its sub-switches on, Y clockwise": (lambda: _snapshot(
        at=3.0, sphere_taste_the_rainbow_enabled=False, sphere_taste_the_rainbow_surfaces=True,
        sphere_taste_the_rainbow_edges=True, sphere_depth_shading_enabled=False, sphere_spin_direction="Y Clockwise",
        sphere_shadow_enabled=False), {"hero"}),
    "turned and tilted, light right": (lambda: _snapshot(
        at=7.0, sphere_turn=0.4, sphere_tilt=-0.3, sphere_spin_direction="Y Counterclockwise",
        sphere_light_direction="SE", sphere_shadow_softness=0.2,
        **{k: v for k, v in _SHADOW.items() if k != "sphere_light_direction"}), {"hero", "soft", "shadow"}),
}


@pytest.mark.parametrize("scene", sorted(_SCENES))
def test_the_record_and_the_settings_are_the_python_renderers_blocks(target, monkeypatch, scene):
    capture, host = target
    make, layers = _SCENES[scene]
    snapshot = make()
    python = _settled(capture, host, snapshot, monkeypatch)
    assert set(python) == _passes(snapshot)
    if layers is not None:
        assert set(python) == layers
    native, decoded = _native(snapshot)
    _check_blocks(python, native)
    # The record's switch is the renderer's: every drawn layer a second time, or none.
    assert python.outtake_draws == (len(python) if decoded["outtake"] else 0)


def test_control_a_record_that_drops_a_frame_term_differs_from_the_renderer(target, monkeypatch):
    capture, host = target
    snapshot = _snapshot(at=3.25, cohorts=_cohorts(False))
    python = _settled(capture, host, snapshot, monkeypatch)
    native, _decoded = _native(snapshot)
    native["hero"]["uCohortDensity"] = (0.0,) * 4
    with pytest.raises(AssertionError, match="uCohortDensity"):
        _check_blocks(python, native)


def test_control_a_shadow_layer_given_the_heros_colour_differs(target, monkeypatch):
    capture, host = target
    snapshot = _snapshot(at=4.0, sphere_shadow_softness=0.3, **_SHADOW)
    python = _settled(capture, host, snapshot, monkeypatch)
    native, _decoded = _native(snapshot)
    native["shadow"]["uShadowColor"] = native["hero"]["uShadowColor"]
    with pytest.raises(AssertionError, match="uShadowColor"):
        _check_blocks(python, native)


def _moved(snapshot):
    """The same Settings later in the music: another pulse, rotation, tracer, drives and time."""
    logical, state = snapshot.logical, snapshot.logical.mode_state
    state = dataclasses.replace(state, size_pulse=float(state.size_pulse) + 0.21,
                                rotation_phase=float(state.rotation_phase) + 1.3,
                                tracer_phase=float(state.tracer_phase) + 0.4, tracer_drive=0.6,
                                section_drives=tuple(0.9 - 0.1 * i for i in range(8)), incoming_drive=0.5)
    return dataclasses.replace(snapshot, logical=dataclasses.replace(
        logical, mode_state=state, logical_timestamp=logical.logical_timestamp + 7.25))


def _check_settings_frame_free(early: dict[str, dict], late: dict[str, dict], state_members, state_layered) -> None:
    """Every member outside the state is the same in the renderer's blocks of two frames of one Settings and card:
    no frame state reaches the settings."""
    moved = sorted({(layer, m) for layer, block in early.items() for m in values.block_members()
                    if m not in state_members and (layer, m) not in state_layered
                    and block.get(m) != late[layer].get(m)})
    assert not moved, f"frame state reaches the settings through {moved}"


def _early_late(capture, host, monkeypatch):
    snapshot = _snapshot(sphere_shadow_softness=0.3, sphere_taste_the_rainbow_enabled=True, **_SHADOW)
    early = _settled(capture, host, snapshot, monkeypatch)
    late = _settled(capture, host, _moved(snapshot), monkeypatch)
    assert early["hero"]["uSizePulse"] != late["hero"]["uSizePulse"]          # the frame did move a state member
    return early, late


def test_no_frame_state_reaches_the_settings(target, monkeypatch):
    capture, host = target
    early, late = _early_late(capture, host, monkeypatch)
    assert set(early) == {"hero", "soft", "shadow"}
    _check_settings_frame_free(early, late, values.STATE_MEMBERS, values.STATE_LAYERED)


def test_control_a_state_member_taken_as_a_setting_is_seen(target, monkeypatch):
    capture, host = target
    early, late = _early_late(capture, host, monkeypatch)
    with pytest.raises(AssertionError, match="uProjectionOffset"):
        _check_settings_frame_free(early, late, values.STATE_MEMBERS,
                                   values.STATE_LAYERED - {("shadow", "uProjectionOffset")})


def test_the_wallpaper_map_is_the_renderers_viewport_less_the_target_origin(target, monkeypatch):
    """Python maps the target's pixel to the wallpaper by the target's origin in the viewport and the viewport's size
    (``uBackdropMap``); natively the fragment reaches the window's pixel through the core's window-from-target rows,
    so the map is the viewport itself: its size the renderer's, its origin the renderer's less the target's origin
    (with Allow Overflow the target is larger than the item: its origin moves)."""
    from rendering.quick.scene3d.frame import item_pixel_rect, reach_item_frame
    from rendering.quick.visualizer.implementations.sphere_voxel import sphere_reach
    from rendering.quick.visualizer.render_contract import QuickVisualizerRenderFrame

    capture, host = target
    first = _wallpaper("first", (255, 128, 0))
    for overflow in (False, True):
        snapshot = _snapshot(at=5.0, sphere_mirror=1.0, backdrop=first, sphere_allow_overflow=overflow)
        python = _settled(capture, host, snapshot, monkeypatch)
        native, _decoded = _native(snapshot)
        ours = tuple(native["hero"]["uBackdropMap"])
        assert ours == (0.0, 0.0, float(W), float(H)), ours
        frame = QuickVisualizerRenderFrame(snapshot, (0, 0, W, H), (float(W), float(H)),
                                           (2 / W, 0, 0, 0, 0, -2 / H, 0, 0, 0, 0, 1, 0, -1, 1, 0, 1), 1)
        if overflow:
            frame = reach_item_frame(frame, sphere_reach(snapshot.presentation, snapshot.logical.mode_state.parameters))
        origin = item_pixel_rect(frame)
        assert tuple(python["hero"]["uBackdropMap"]) == (origin[0], origin[1], float(W), float(H))


def _window_settings(window_pixels: tuple[int, int]) -> dict:
    """The route's settings in a window of ``window_pixels``: the route's own card handed to the settings function."""
    from types import SimpleNamespace

    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    window = tuple(float(v) for v in window_pixels)
    snapshot = _snapshot(at=5.0, sphere_mirror=1.0)
    presentation = snapshot.presentation
    geometry = composite_geometry(presentation, quad_aligned=True, pixel_ratio=window_pixel_ratio(window, window_pixels))
    route = NativeVisualizerRoute(None, SimpleNamespace())
    card = route.card(presentation, SimpleNamespace(presentation=presentation), geometry, (window, window_pixels))
    return values.settings(snapshot, card)


def test_the_wallpaper_map_spans_the_window_not_the_card():
    """Python's frame is the window's (``frame.viewport``): Mirror Cubes' wallpaper spans the window. The route's
    settings read the window from its card (``window_pixels``), as Extruded Spectrum's do."""
    window = (W + 412, H + 306)
    settings = _window_settings(window)
    assert tuple(settings[values.member_name("uBackdropMap")]) == (0.0, 0.0, float(window[0]), float(window[1]))


def _history(first, second, third):
    """Frames of one item through Mirror Cubes' wallpaper history: (seconds after the preview's time, parameters)."""
    mirrored = dict(sphere_mirror=1.0, scene3d_detail="High")
    return (
        (0.0, dict(mirrored)),                                       # no wallpaper yet: Mirror Cubes is off
        (0.5, dict(mirrored, backdrop=first)),                       # the first fades in from no reflection
        (1.5, dict(mirrored, backdrop=first)),
        (3.0, dict(mirrored, backdrop=first)),                       # settled
        (4.0, dict(mirrored, backdrop=second)),                      # a crossfade from the first
        (4.0, dict(mirrored, backdrop=second)),                      # the same frame again
        (5.25, dict(mirrored, backdrop=second)),
        (5.5, dict(mirrored, backdrop=third, backdrop_blend_s=6.0)),  # mid-crossfade, a transition's longer one
        (8.0, dict(mirrored, backdrop=third, backdrop_blend_s=6.0)),
        (20.0, dict(mirrored, backdrop=third, backdrop_blend_s=6.0)),
        (21.0, dict(mirrored, sphere_mirror=0.0, backdrop=third)),   # off: nothing held
        (22.0, dict(mirrored, backdrop=third)),                      # on again: fades in again
        (23.0, dict(mirrored, backdrop=third)),
    )


def _run_history(capture, host, monkeypatch, reflection) -> list[tuple[dict, dict]]:
    frames = []
    walls = (_wallpaper("first", (255, 128, 0)), _wallpaper("second", (0, 64, 255)),
             _wallpaper("third", (40, 200, 90)))
    for at, parameters in _history(*walls):
        snapshot = _snapshot(at=at, **parameters)
        python = _python_frame(capture, host, snapshot, monkeypatch)
        native, _decoded = _native(snapshot, reflection)
        frames.append((python, native))
    return frames


def test_mirror_cubes_history_is_the_renderers_frame_by_frame(target, monkeypatch):
    capture, host = target
    frames = _run_history(capture, host, monkeypatch, values_reflection())
    seen = set()
    for step, (python, native) in enumerate(frames):
        try:
            _check_blocks(python, native)
        except AssertionError as exc:
            raise AssertionError(f"frame {step}: {exc}") from None
        seen.add((round(native["hero"]["uMirror"], 3), round(native["hero"]["uBackdropBlend"], 3)))
    assert any(0.0 < mirror < 1.0 for mirror, _blend in seen)                  # the fade-in
    assert any(0.0 <= blend < 1.0 and mirror == 1.0 for mirror, blend in seen)  # a crossfade


def values_reflection():
    from rendering.native.extruded_spectrum_values import Reflection

    return Reflection()


def test_control_a_history_that_forgets_the_previous_wallpaper_differs(target, monkeypatch):
    from rendering.native.extruded_spectrum_values import Reflection

    capture, host = target

    class Forgetful(Reflection):
        __slots__ = ()

        def step(self, backdrop, now, blend_s=None):
            blend, _previous = super().step(backdrop, now, blend_s)
            return blend, None

    failures = []
    for python, native in _run_history(capture, host, monkeypatch, Forgetful()):
        try:
            _check_blocks(python, native)
        except AssertionError as exc:
            failures.append(str(exc))
    assert failures and all("uMirror" in failure or "uBackdropBlend" in failure for failure in failures)


def _hidden(snapshot):
    """``snapshot`` with its content hidden (a content fade of 0: an activation's first frames)."""
    return dataclasses.replace(snapshot, presentation=dataclasses.replace(snapshot.presentation, content_fade=0.0))


def _run_hidden_start(capture, host, monkeypatch, reflection) -> list[tuple[dict, dict, dict]]:
    """A wallpaper that arrives while the content is hidden, then shows: the renderer's host prepares on the hidden
    frames (it does not draw), so the first wallpaper fades in from the first shown frame."""
    first = _wallpaper("first", (255, 128, 0))
    frames = []
    for at, hidden in ((0.5, True), (0.6, True), (0.7, True), (0.8, False), (1.3, False)):
        snapshot = _snapshot(at=at, sphere_mirror=1.0, scene3d_detail="High", backdrop=first,
                             cohorts=_cohorts(True), sphere_fade_incoming_blocks=True)
        snapshot = _hidden(snapshot) if hidden else snapshot
        python = _python_frame(capture, host, snapshot, monkeypatch)
        native, decoded = _native(snapshot, reflection)
        frames.append((python, native, decoded))
    return frames


def test_a_hidden_frame_draws_nothing_and_holds_the_wallpaper_history(target, monkeypatch):
    capture, host = target
    frames = _run_hidden_start(capture, host, monkeypatch, values_reflection())
    for step, (python, native, decoded) in enumerate(frames):
        hidden = step < 3
        assert bool(python) == (not hidden) and decoded["drawn"] == (0 if hidden else 1), step
        if hidden:
            assert decoded["outtake"] == 0                  # nothing drawn: no outtake draw either
            continue
        _check_blocks(python, native)
    # The fade-in starts on the first shown frame (0 there), not on the hidden ones.
    assert frames[3][1]["hero"]["uMirror"] == 0.0 < frames[4][1]["hero"]["uMirror"] < 1.0


def test_control_a_history_stepped_on_hidden_frames_differs(target, monkeypatch):
    from rendering.native.extruded_spectrum_values import Reflection

    capture, host = target
    # The defect: the history stepped on the activation's hidden frames, so the fade-in began before the content showed.
    reflection = Reflection()
    reflection.step(_wallpaper("first", (255, 128, 0)), _snapshot(at=0.5).logical.logical_timestamp)
    frames = _run_hidden_start(capture, host, monkeypatch, reflection)
    with pytest.raises(AssertionError, match="uMirror"):
        _check_blocks(frames[3][0], frames[3][1])
