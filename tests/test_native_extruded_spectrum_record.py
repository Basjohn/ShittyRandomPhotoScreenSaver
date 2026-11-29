"""Extruded Spectrum's native record and settings (Current_Plan.md N5.3, "The port, Extruded Spectrum first": worker
record and settings).

The record (``extruded_spectrum_native_schema``) carries what follows the frame and the settings
(``extruded_spectrum_values.settings_values``) what the Settings and the card decide; between them they fill every
member of the bar program's block exactly once (``uPass`` is each native pass's constant, ``uTargetSize`` the core's
``u_target_px``), and together they are the Python renderer's own blocks: the producer to match is
``QuickExtrudedSpectrumRenderer.render``, whose packed block is captured at each draw (each pass) and compared byte for
byte, with the bars' rows it binds. Mirror Faces' wallpaper history (the first wallpaper's fade-in, a crossfade, a
transition's longer one, Mirror Faces off and on again) is stepped through the same frames on both sides.

Negative controls: a member neither side fills is seen; a member the frame moves, taken as a setting, is seen; a record
that drops a frame term, or a history that forgets the previous wallpaper, differs from the renderer's blocks; a record
outside its checks is refused.
"""
from __future__ import annotations

import dataclasses

import pytest

from core.visualizer_engine import extruded_spectrum_native_schema as schema
from rendering.native import extruded_spectrum_values as values
from tests.test_qtquick_extruded_spectrum import _snapshot, _wallpaper, _with_bar_alpha

pytestmark = pytest.mark.qt

#: Python's members the native block fills otherwise: the core's own (``uMatrix``), the passes' constant (``uPass``),
#: the core's ``u_target_px`` (``uTargetSize``) and the wallpaper map in the window's pixels (``uBackdropMap``: its
#: own check below).
_NOT_COMPARED = ("uMatrix", "uPass", "uTargetSize", "uBackdropMap")


def _every_setting(snapshot) -> dict:
    logical = snapshot.logical
    fill, border = values.style_colours(logical)
    return values.settings_values(logical.mode_state.parameters, values.card_geometry(snapshot.presentation),
                                  values._count(logical), fill, border)


def _state_names() -> set[str]:
    return {name for name, _kind, _count in schema.MEMBER_ENTRIES}


def _check_filled(state_names, settings) -> None:
    sides = {}
    for member in values.block_members():
        name = values.member_name(member)
        sides[name] = [side for side, names in (("record", state_names), ("settings", settings)) if name in names]
    unfilled = sorted(name for name, filled in sides.items() if not filled)
    twice = sorted(name for name, filled in sides.items() if len(filled) > 1)
    assert not unfilled, f"no side fills {unfilled}"
    assert not twice, f"both sides fill {twice}"


def test_the_record_and_the_settings_fill_every_member_once():
    _check_filled(_state_names(), _every_setting(_snapshot()))


def test_control_a_member_no_side_fills_is_seen():
    settings = dict(_every_setting(_snapshot()))
    settings.pop(values.member_name("uGloss"))
    with pytest.raises(AssertionError, match="no side fills"):
        _check_filled(_state_names(), settings)


def test_the_schema_is_a_runtime_schema_of_its_mode_and_round_trips():
    from core.visualizer_engine.native_schema import runtime_schemas, schema_for_mode

    assert schema_for_mode(schema.MODE_ID) is schema.SCHEMA
    assert schema.SCHEMA in runtime_schemas().values() or schema.MODE_ID in runtime_schemas()
    snapshot = _snapshot()
    decoded = schema.decode(schema.encode_drawn(snapshot))
    projected = schema.project(snapshot.logical, snapshot.presentation, values.card_geometry(snapshot.presentation))
    count = min(values.max_bars(), snapshot.logical.common.bar_count)
    assert decoded["bars"][:len(projected["bars"])] == projected["bars"]
    assert decoded["bars_floats"] == 3 * count and decoded["bars_u_bar_count"] == count
    assert decoded["drawn"] == 1 and decoded["bar_instances"] == count
    with pytest.raises(Exception):
        schema.encode(snapshot.logical)            # the bar field is the card's


def test_every_whole_number_field_is_bounded_for_the_core():
    bounded = {name for name, _rule, _limit in schema.FIELD_CHECKS}
    whole = {name for name, kind, _count in (*schema.MEMBER_ENTRIES, *schema.RECORD_ENTRIES) if kind == "u32"}
    assert whole <= bounded, f"unbounded u32 fields: {sorted(whole - bounded)}"


def test_control_a_non_finite_term_is_refused(monkeypatch):
    from core.visualizer_engine.native_schema import NativeSchemaError

    real = values.state_values

    def poisoned(*args):
        members, fields = real(*args)
        members["uHueShift"] = float("inf")
        return members, fields

    monkeypatch.setattr(values, "state_values", poisoned)
    with pytest.raises(NativeSchemaError, match="bars_u_hue_shift is not 1 finite"):
        schema.encode_drawn(_snapshot())


def test_nothing_is_drawn_when_the_content_has_faded_out_or_there_are_no_bars():
    snapshot = _snapshot()
    faded = dataclasses.replace(snapshot, presentation=dataclasses.replace(snapshot.presentation, content_fade=0.0))
    assert schema.decode(schema.encode_drawn(faded))["drawn"] == 0
    common = dataclasses.replace(snapshot.logical.common, bar_count=0)
    none = dataclasses.replace(snapshot, logical=dataclasses.replace(snapshot.logical, common=common))
    assert schema.decode(schema.encode_drawn(none))["drawn"] == 0


def test_nothing_is_drawn_and_no_instance_counted_when_nothing_of_a_bar_shows():
    """Python's frame reaches its draws but makes none (no fill, no edges, no reflection, no ghost): the record skips
    every pass and counts no instance; the wallpaper is still stepped there, as Python's is."""
    from tests.test_qtquick_extruded_spectrum import _with_bar_alpha

    invisible = _with_bar_alpha(_snapshot(extruded_spectrum_colouring="Bar Colours", extruded_spectrum_reflection=0.0,
                                          spectrum_ghosting_enabled=False), fill_alpha=0, border_alpha=0)
    decoded = schema.decode(schema.encode_drawn(invisible))
    assert (decoded["drawn"], decoded["bar_instances"]) == (0, 0)
    # Control: the same bars with an opaque fill are drawn, every bar an instance.
    shown = _with_bar_alpha(_snapshot(extruded_spectrum_colouring="Bar Colours", extruded_spectrum_reflection=0.0,
                                      spectrum_ghosting_enabled=False), fill_alpha=255, border_alpha=0)
    decoded = schema.decode(schema.encode_drawn(shown))
    assert decoded["drawn"] == 1 and decoded["bar_instances"] == decoded["bars_u_bar_count"] > 0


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


def _python_frame(capture, host, snapshot, monkeypatch) -> tuple[dict[int, dict], bytes | None]:
    """The renderer's values at each draw of one frame, by pass (``uPass``), and the bars' rows it bound."""
    from rendering.quick.visualizer.implementations import extruded_spectrum as es

    packed: dict[int, dict] = {}
    rows: list[bytes] = []
    pack, records = es.pack_block, es.extruded_bar_records

    def recording_pack(layout, block_values):
        packed[int(block_values["uPass"])] = dict(block_values)
        return pack(layout, block_values)

    def recording_records(*args, **kwargs):
        rows.append(records(*args, **kwargs))
        return rows[-1]

    with monkeypatch.context() as patch:
        patch.setattr(es, "pack_block", recording_pack)
        patch.setattr(es, "extruded_bar_records", recording_records)
        capture.render(host, snapshot)
    return packed, (rows[-1] if rows else None)


def _settled(capture, host, snapshot, monkeypatch):
    for _ in range(3):
        capture.render(host, snapshot)
    return _python_frame(capture, host, snapshot, monkeypatch)


def _native(snapshot, reflection=None) -> tuple[dict, dict]:
    """The bar block's members by unprefixed name from the decoded record and the settings, and the record."""
    payload = schema.encode_drawn(snapshot) if reflection is None else schema.encode_held(snapshot, reflection)
    decoded = schema.decode(payload)
    settings = _every_setting(snapshot)
    filled = {}
    for member in values.block_members():
        name = values.member_name(member)
        filled[member] = decoded[name] if name in decoded else settings[name]
    return filled, decoded


def _mirrored(snapshot) -> bool:
    from rendering.quick.visualizer.implementations.extruded_spectrum import extruded_quality

    return extruded_quality(snapshot.logical.mode_state.parameters)[1] > 0.0


def _check_blocks(python: dict[int, dict], native: dict, *, blend_bound: bool) -> None:
    from rendering.gl_programs.portable import pack_block

    layout = values.block_layout()
    fields = dict(layout.fields)
    differing = {}
    for index, recorded in python.items():
        theirs = {m: v for m, v in recorded.items() if m in fields}
        ours = dict(native)
        copied = _NOT_COMPARED if blend_bound else (*_NOT_COMPARED, "uBackdropBlend")
        for member in copied:
            if member in theirs:
                ours[member] = theirs[member]
            else:
                ours.pop(member, None)             # never set: both pack its initial value
        if pack_block(layout, ours) != pack_block(layout, theirs):
            differing[index] = [m for m in fields
                                if pack_block(layout, {**theirs, m: ours.get(m)}) != pack_block(layout, theirs)]
    assert not differing, f"the native values differ from the renderer's blocks (by pass): {differing}"


def _check_rows(python_rows: bytes | None, decoded: dict) -> None:
    assert python_rows is not None, "the renderer bound no bars"
    used = 4 * int(decoded["bars_floats"])
    assert decoded["bars"][:used] == python_rows, "the bars' rows differ from the renderer's"


def _turned(snapshot, quarters: int):
    """The card turned by ``quarters`` (its content's aspect turned with it)."""
    presentation = snapshot.presentation
    width, height = presentation.viewport_extent
    aspect = height / width if quarters & 1 else width / height
    return dataclasses.replace(snapshot, presentation=dataclasses.replace(
        presentation, content_rotation_quarters=quarters, current_aspect_ratio=aspect))


_SPECTRAL = dict(extruded_spectrum_colouring="Spectral Edges", extruded_spectrum_tilt=0.9,
                 extruded_spectrum_turn=-0.65, extruded_spectrum_depth=2.5, extruded_spectrum_hue_drift=0.7)
_SCENES = {
    "opaque bars, reflection and ghosts": (lambda: _snapshot(at=3.25), {0, 1, 2}),
    "translucent bars": (lambda: _with_bar_alpha(_snapshot(at=1.5), fill_alpha=128, border_alpha=255), {1, 2, 3}),
    "edges only": (lambda: _with_bar_alpha(_snapshot(), fill_alpha=0, border_alpha=200), {1, 2, 3}),
    "bars alone": (lambda: _snapshot(extruded_spectrum_reflection=0.0, spectrum_ghosting_enabled=False), {0}),
    "spectral edges, turned and tilted": (lambda: _snapshot(at=9.0, **_SPECTRAL), {0, 1, 2}),
    "bar colours, smooth edges off": (lambda: _snapshot(extruded_spectrum_colouring="Bar Colours",
                                                        extruded_spectrum_smooth_edges=False,
                                                        extruded_spectrum_rainbow_ghost=False), {0, 1, 2}),
    "a quarter-turned card": (lambda: _turned(_snapshot(**_SPECTRAL), 1), {0, 1, 2}),
    "a half-turned card": (lambda: _turned(_snapshot(), 2), {0, 1, 2}),
}


@pytest.mark.parametrize("scene", sorted(_SCENES))
def test_the_record_and_the_settings_are_the_python_renderers_blocks(target, monkeypatch, scene):
    capture, host = target
    make, passes = _SCENES[scene]
    snapshot = make()
    python, rows = _settled(capture, host, snapshot, monkeypatch)
    assert set(python) == passes
    native, decoded = _native(snapshot)
    _check_blocks(python, native, blend_bound=_mirrored(snapshot))
    _check_rows(rows, decoded)


def test_a_faded_card_is_neither_drawn_by_python_nor_by_the_record(target, monkeypatch):
    capture, host = target
    snapshot = _snapshot()
    faded = dataclasses.replace(snapshot, presentation=dataclasses.replace(snapshot.presentation, content_fade=0.0))
    python, _rows = _python_frame(capture, host, faded, monkeypatch)
    assert not python and _native(faded)[1]["drawn"] == 0


def test_control_a_record_that_drops_a_frame_term_differs_from_the_renderer(target, monkeypatch):
    capture, host = target
    snapshot = _snapshot(at=3.25)
    python, _rows = _settled(capture, host, snapshot, monkeypatch)
    native, _decoded = _native(snapshot)
    native["uHueShift"] = 0.0
    with pytest.raises(AssertionError, match="uHueShift"):
        _check_blocks(python, native, blend_bound=False)


def _moved(snapshot):
    """The same Settings later in the music: other bars and peaks, and time."""
    logical, state = snapshot.logical, snapshot.logical.mode_state
    count = len(logical.common.bars)
    state = dataclasses.replace(state, animation_time=float(state.animation_time) + 7.25,
                                peaks=tuple(0.95 - 0.01 * i for i in range(len(state.peaks))))
    common = dataclasses.replace(logical.common, bars=tuple(0.9 - 0.02 * (i % 30) for i in range(count)))
    return dataclasses.replace(snapshot, logical=dataclasses.replace(
        logical, mode_state=state, logical_timestamp=logical.logical_timestamp + 7.25, common=common))


def _check_settings_frame_free(early: dict[int, dict], late: dict[int, dict], state_members) -> None:
    """Every member outside the state is the same in the renderer's blocks of two frames of one Settings and card:
    no frame state reaches the settings."""
    moved = sorted({m for index, block in early.items() for m in values.block_members()
                    if m not in state_members and block.get(m) != late[index].get(m)})
    assert not moved, f"frame state reaches the settings through {moved}"


def test_no_frame_state_reaches_the_settings(target, monkeypatch):
    capture, host = target
    snapshot = _snapshot(**_SPECTRAL)
    early, _rows = _settled(capture, host, snapshot, monkeypatch)
    late, _rows = _settled(capture, host, _moved(snapshot), monkeypatch)
    assert early[0]["uHueShift"] != late[0]["uHueShift"]          # the frame did move a state member
    _check_settings_frame_free(early, late, values.STATE_MEMBERS)


def test_control_a_state_member_taken_as_a_setting_is_seen(target, monkeypatch):
    capture, host = target
    snapshot = _snapshot(**_SPECTRAL)
    early, _rows = _settled(capture, host, snapshot, monkeypatch)
    late, _rows = _settled(capture, host, _moved(snapshot), monkeypatch)
    with pytest.raises(AssertionError, match="uHueShift"):
        _check_settings_frame_free(early, late, values.STATE_MEMBERS - {"uHueShift"})


def _map_cases(capture, host, monkeypatch) -> list[tuple[tuple, tuple, tuple]]:
    """(Python's ``uBackdropMap``, the native map, the renderer's oriented viewport) for an unturned and a
    quarter-turned card, and the scene target's origin in it."""
    from rendering.quick.scene3d.frame import item_pixel_rect, orient_visualizer_scene_frame
    from rendering.quick.visualizer.render_contract import QuickVisualizerRenderFrame
    from tests.test_qtquick_extruded_spectrum import H, W

    first = _wallpaper("first", (255, 128, 0))
    cases = []
    for quarters in (0, 1):
        snapshot = _turned(_snapshot(at=5.0, extruded_spectrum_face_mirror=1.0, backdrop=first), quarters)
        python, _rows = _settled(capture, host, snapshot, monkeypatch)
        native, _decoded = _native(snapshot)
        frame = orient_visualizer_scene_frame(QuickVisualizerRenderFrame(
            snapshot, (0, 0, W, H), (float(W), float(H)), (2 / W, 0, 0, 0, 0, -2 / H, 0, 0, 0, 0, 1, 0, -1, 1, 0, 1), 1))
        cases.append((tuple(python[0]["uBackdropMap"]), tuple(native["uBackdropMap"]),
                      tuple(float(v) for v in frame.viewport) + tuple(item_pixel_rect(frame)[:2])))
    return cases


def _check_map(theirs: tuple, ours: tuple, frame: tuple) -> None:
    vx, vy, vw, vh, origin_x, origin_y = frame
    assert ours == (vx, vy, vw, vh), f"the native map {ours} is not the renderer's viewport {frame[:4]}"
    assert theirs == (origin_x - vx, origin_y - vy, vw, vh), f"the renderer's map {theirs} is not its viewport's"


def test_the_wallpaper_map_is_the_renderers_viewport_less_the_target_origin(target, monkeypatch):
    """Python maps the target's pixel to the wallpaper by the target's origin in the viewport and the viewport's
    size (``uBackdropMap``); natively the fragment reaches the window's pixel through the core's window-from-target
    rows, so the map is the viewport itself: its size the renderer's, its origin the renderer's less the origin."""
    capture, host = target
    for theirs, ours, frame in _map_cases(capture, host, monkeypatch):
        _check_map(theirs, ours, frame)


def test_control_a_map_of_the_unturned_viewport_is_seen(target, monkeypatch):
    capture, host = target
    (_t0, unturned, _f0), (theirs, _ours, frame) = _map_cases(capture, host, monkeypatch)
    assert unturned != frame[:4]                                  # the turned card's viewport is another
    with pytest.raises(AssertionError, match="not the renderer's viewport"):
        _check_map(theirs, unturned, frame)


def _window_cases(window_pixels: tuple[int, int]) -> list[tuple[dict, dict, tuple]]:
    """(the route's settings in a window of ``window_pixels``, the settings of the card's smallest viewport, the
    renderer's oriented viewport in that window) for an unturned and a quarter-turned card: the route's own card
    (``NativeVisualizerRoute.card``) handed to the mode's settings function, as ``_sync`` hands it."""
    from types import SimpleNamespace

    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.scene3d.frame import orient_visualizer_scene_frame
    from rendering.quick.visualizer.framed_view import drawn_card_frame
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    window = tuple(float(v) for v in window_pixels)
    cases = []
    for quarters in (0, 1):
        snapshot = _turned(_snapshot(at=5.0, extruded_spectrum_face_mirror=1.0), quarters)
        presentation = snapshot.presentation
        geometry = composite_geometry(presentation, quad_aligned=True,
                                      pixel_ratio=window_pixel_ratio(window, window_pixels))
        route = NativeVisualizerRoute(None, SimpleNamespace())
        card = route.card(presentation, SimpleNamespace(presentation=presentation), geometry, (window, window_pixels))
        logical = snapshot.logical
        fill, border = values.style_colours(logical)
        smallest = values.settings_values(logical.mode_state.parameters, values.drawn_geometry(presentation),
                                          values._count(logical), fill, border)
        frame = orient_visualizer_scene_frame(drawn_card_frame(presentation, viewport=(0, 0, *window_pixels)))
        cases.append((values.settings(snapshot, card), smallest, tuple(float(v) for v in frame.viewport)))
    return cases


def _check_window_map(settings: dict, viewport: tuple) -> None:
    ours = tuple(settings[values.member_name("uBackdropMap")])
    assert ours == viewport, f"the native map {ours} is not the renderer's window viewport {viewport}"


def test_the_wallpaper_map_spans_the_window_not_the_card():
    """The Python renderer's frame is the window's (``frame.viewport``, Quick's framebuffer): Mirror Faces' wallpaper
    spans the window. The route's settings read the window from its card (``window_pixels``), so a card smaller than
    its window maps the wallpaper as Python does; every other setting is the card's alone."""
    from tests.test_qtquick_extruded_spectrum import H, W

    for settings, smallest, viewport in _window_cases((W + 412, H + 306)):
        _check_window_map(settings, viewport)
        name = values.member_name("uBackdropMap")
        assert {k: v for k, v in settings.items() if k != name} == {
            k: v for k, v in smallest.items() if k != name and k in settings}


def test_control_the_cards_smallest_viewport_is_not_the_windows_map():
    """The defect's control: the smallest viewport holding the card (the map before the window was read) maps the
    wallpaper across the faces several times faster than Python's, and is seen."""
    from tests.test_qtquick_extruded_spectrum import H, W

    for _settings, smallest, viewport in _window_cases((W + 412, H + 306)):
        with pytest.raises(AssertionError, match="not the renderer's window viewport"):
            _check_window_map(smallest, viewport)


def test_control_bars_out_of_the_painters_order_are_seen(target, monkeypatch):
    capture, host = target
    snapshot = _with_bar_alpha(_snapshot(at=1.5), fill_alpha=128, border_alpha=255)
    _python, rows = _settled(capture, host, snapshot, monkeypatch)
    _native_values, decoded = _native(snapshot)
    used = 4 * int(decoded["bars_floats"])
    from rendering.quick.visualizer.implementations.extruded_spectrum import extruded_bar_records
    from rendering.quick.visualizer.implementations.spectrum import prepare_spectrum_shader_levels

    count = int(decoded["bars_u_bar_count"])
    levels, peaks = prepare_spectrum_shader_levels(snapshot.logical.common.bars, snapshot.logical.mode_state.peaks,
                                                   bar_count=count)
    unordered = dict(decoded, bars=extruded_bar_records(levels, peaks, count) + decoded["bars"][used:])
    with pytest.raises(AssertionError, match="rows differ"):
        _check_rows(rows, unordered)


def _history(first, second, third):
    """Frames of one item through Mirror Faces' wallpaper history: (seconds after the preview's time, parameters)."""
    mirrored = dict(extruded_spectrum_face_mirror=1.0, extruded_spectrum_colouring="Spectral Edges")
    return (
        (0.0, dict(mirrored)),                                       # no wallpaper yet: Mirror Faces is off
        (0.5, dict(mirrored, backdrop=first)),                       # the first fades in from no reflection
        (1.5, dict(mirrored, backdrop=first)),
        (3.0, dict(mirrored, backdrop=first)),                       # settled
        (4.0, dict(mirrored, backdrop=second)),                      # a crossfade from the first
        (4.0, dict(mirrored, backdrop=second)),                      # the same frame again
        (5.25, dict(mirrored, backdrop=second)),
        (5.5, dict(mirrored, backdrop=third, backdrop_blend_s=6.0)),  # mid-crossfade, a transition's longer one
        (8.0, dict(mirrored, backdrop=third, backdrop_blend_s=6.0)),
        (20.0, dict(mirrored, backdrop=third, backdrop_blend_s=6.0)),
        (21.0, dict(mirrored, extruded_spectrum_face_mirror=0.0, backdrop=third)),   # off: nothing held
        (22.0, dict(mirrored, backdrop=third)),                      # on again: fades in again
        (23.0, dict(mirrored, backdrop=third)),
    )


def _run_history(capture, host, monkeypatch, reflection) -> list[tuple[dict, dict, bool]]:
    frames = []
    walls = (_wallpaper("first", (255, 128, 0)), _wallpaper("second", (0, 64, 255)),
             _wallpaper("third", (40, 200, 90)))
    for at, parameters in _history(*walls):
        snapshot = _snapshot(at=at, **parameters)
        python, _rows = _python_frame(capture, host, snapshot, monkeypatch)
        native, _decoded = _native(snapshot, reflection)
        frames.append((python, native, _mirrored(snapshot)))
    return frames


def test_mirror_faces_history_is_the_renderers_frame_by_frame(target, monkeypatch):
    capture, host = target
    frames = _run_history(capture, host, monkeypatch, values.Reflection())
    seen = set()
    for step, (python, native, mirrored) in enumerate(frames):
        try:
            _check_blocks(python, native, blend_bound=mirrored)
        except AssertionError as exc:
            raise AssertionError(f"frame {step}: {exc}") from None
        seen.add((round(native["uMirror"], 3), round(native["uBackdropBlend"], 3)))
    # The history went through the fade-in (mirror below full) and a crossfade (blend below 1).
    assert any(0.0 < mirror < 1.0 for mirror, _blend in seen)
    assert any(0.0 <= blend < 1.0 and mirror == 1.0 for mirror, blend in seen)


def test_control_a_history_that_forgets_the_previous_wallpaper_differs(target, monkeypatch):
    capture, host = target

    class Forgetful(values.Reflection):
        __slots__ = ()

        def step(self, backdrop, now, blend_s=None):
            blend, _previous = super().step(backdrop, now, blend_s)
            return blend, None

    frames = _run_history(capture, host, monkeypatch, Forgetful())
    failures = []
    for python, native, mirrored in frames:
        try:
            _check_blocks(python, native, blend_bound=mirrored)
        except AssertionError as exc:
            failures.append(str(exc))
    assert failures and all("uMirror" in failure or "uBackdropBlend" in failure for failure in failures)
