"""Extruded Spectrum's native program (Current_Plan.md N5.3, "The port, Extruded Spectrum first": the program;
``extruded_spectrum_program``): its passes against the Python renderer's frame (which of its draws a scene makes, in its
order, with its depth state), its record fields read and unread within the core's limit, its packs' block as the core
packs it, the box and wallpaper textures the route sends, the route's held Mirror Faces history, and the built core's
admission of each variant with its record and settings (skipped where the core is not built).

Negative controls: a pass out of the renderer's order is seen; one more unread field is past the core's limit; a block
layout that keeps ``uTargetSize`` is not the packs'; the resources are not sent again while their key holds, nor while
the route waits for its bind; a fresh history in place of the held one differs mid-crossfade; the core refuses the draw
count on a block member and a setting the packs read that is not delivered. Allow Overflow: the composite and the
card's scene_item cover the Python renderer's own scene target; with the setting off, a card that holds the overflow,
or a mode the route does not register, the card stays clipped.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from rendering.native import extruded_spectrum_program as es
from rendering.native import loader
from tests.test_qtquick_extruded_spectrum import _snapshot, _wallpaper, _with_bar_alpha

ROOT = Path(__file__).resolve().parents[1]
MODULE_DIR = ROOT / "release" / "native_module"
BUILT = os.name == "nt" and (MODULE_DIR / f"{loader.MODULE_NAME}.pyd").is_file()

_INVISIBLE = dict(extruded_spectrum_colouring="Bar Colours", extruded_spectrum_reflection=0.0,
                  spectrum_ghosting_enabled=False)
#: Scenes by name: (snapshot, the Python renderer's draws: ``uPass`` values, as
#: ``test_native_extruded_spectrum_record._SCENES`` captures them from its packed blocks).
_SCENES = {
    "opaque bars, reflection and ghosts": (lambda: _snapshot(at=3.25), {0, 1, 2}),
    "translucent bars": (lambda: _with_bar_alpha(_snapshot(at=1.5), fill_alpha=128, border_alpha=255), {1, 2, 3}),
    "edges only": (lambda: _with_bar_alpha(_snapshot(), fill_alpha=0, border_alpha=200), {1, 2, 3}),
    "bars alone": (lambda: _snapshot(extruded_spectrum_reflection=0.0, spectrum_ghosting_enabled=False), {0}),
    "nothing of a bar shows": (lambda: _with_bar_alpha(_snapshot(**_INVISIBLE), fill_alpha=0, border_alpha=0), set()),
}


def _variants():
    import itertools

    return [(4, bars, reflection, ghost) for bars, reflection, ghost
            in itertools.product(("opaque", "translucent", None), (False, True), (False, True))]


# ------------------------------------------------------------------------------------------- the structure

@pytest.mark.parametrize("scene", sorted(_SCENES))
def test_each_scene_draws_the_renderers_passes(scene):
    from rendering.native.extruded_spectrum_shaders import PASSES

    make, drawn = _SCENES[scene]
    names = es.pass_names(es.variant_of(make()))
    assert {PASSES[name] for name in names} == drawn


#: The renderer's order of a frame's draws (``QuickExtrudedSpectrumRenderer.render``) and the composite.
_ORDER = ("bars_opaque", "bars_translucent", "reflection", "ghost", "composite")


def _check_order(names) -> None:
    positions = [_ORDER.index(name) for name in names]
    assert positions == sorted(positions), f"the passes are out of the renderer's order: {names}"


@pytest.mark.parametrize("variant", _variants())
def test_the_passes_are_the_renderers_in_its_order_with_its_depth_state(variant):
    passes = es.program(variant)["passes"]
    names = [p.name for p in passes]
    _check_order(names)
    assert names[-1] == "composite" and names[:-1] == es.declared_passes(variant)
    # One bar pass where a bar shows; where no pass draws at all, only the stand-in the record always skips.
    nothing = not es.pass_names(variant)
    assert sum(name.startswith("bars_") for name in names) == int(variant[1] is not None or nothing)
    if nothing:
        assert names == ["bars_translucent", "composite"]
    opaque = variant[1] == "opaque"
    for drawn in passes[:-1]:
        # An opaque body is depth tested and written; a translucent one neither; the reflection and the ghost are
        # tested against an opaque body's depth (Python's GL_LESS left enabled) and never write it.
        expected = {"bars_opaque": ("less", True), "bars_translucent": (None, False)}.get(
            drawn.name, ("less" if opaque else None, False))
        assert (drawn.depth_test, drawn.depth_write) == expected, drawn.name
        assert drawn.blend == "alpha" and drawn.when == "drawn" and drawn.target == es.SCENE
        assert drawn.geometry.mesh == es.BOX_MESH and drawn.geometry.instances == "bar_instances"
        assert tuple(drawn.geometry.storage) == es.BARS and drawn.geometry.cull in (None, "none")
        assert {s.name: s.texture for s in drawn.samplers} == es.TEXTURES
    assert program_samples(variant) == variant[0]


def program_samples(variant) -> int:
    (target,) = es.program(variant)["targets"]
    assert target.name == es.SCENE and target.depth
    return int(target.samples)


def test_rule_a_single_samples_the_native_scene_on_the_native_side():
    # P judges the multisampled scene by its single-sampled form (the proof guide, section 3): the owner's
    # ``native_single_sampled`` holds the native variant at one sample around the native run alone. Control: after
    # the block, and inside the Python side's ``single_sample_scene_targets`` alone, the tier's samples hold.
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_TIERS
    from tools.visualizer_replay import owner_render_parity as parity

    tier = next(name for name, detail in SCENE3D_DETAIL_TIERS.items() if detail.overlay_samples > 1)
    snapshot = _snapshot(scene3d_detail=tier)
    product = es.variant_of(snapshot)
    assert product[0] > 1
    with parity.native_single_sampled("extruded_spectrum"):
        single = es.variant_of(snapshot)
        assert single == (1,) + tuple(product[1:]) and program_samples(single) == 1
    assert es.variant_of(snapshot) == product
    with parity.single_sample_scene_targets():
        assert es.variant_of(snapshot) == product


def test_control_a_pass_out_of_order_is_seen():
    with pytest.raises(AssertionError, match="out of the renderer's order"):
        _check_order(["reflection", "bars_opaque", "composite"])


def _max_unread() -> int:
    """The core's limit (``kMaxModeUnread`` in ``mode_content.h``), read from its header."""
    text = (ROOT / "native" / "core" / "src" / "mode_content.h").read_text(encoding="utf-8")
    return int(re.search(r"constexpr int kMaxModeUnread = (\d+);", text).group(1))


def _check_unread_fit(unread) -> None:
    widest = max(len(unread(variant)) for variant in _variants())
    assert widest <= _max_unread(), f"a variant leaves {widest} record fields unread, past the core's limit"


def test_the_unread_fields_fit_the_cores_limit_in_every_variant():
    """Every variant reads every record field (one block for every pass; where nothing shows, the stand-in pass
    reads them), so none is unread, within the core's limit."""
    assert all(es.unread(variant) == [] for variant in _variants())
    _check_unread_fit(es.unread)


def test_control_one_more_unread_field_is_past_the_limit():
    widest = len(es.unread((4, None, False, False)))
    with pytest.raises(AssertionError, match="past the core's limit"):
        _check_unread_fit(lambda variant: es.unread(variant) + ["more"] * (_max_unread() + 1 - widest))


# ---------------------------------------------------------------------------------------- the packs' block

_BLOCK_TEXT = re.compile(r"uniform\s+ExtrudedSpectrum\s*\{([^{}]*)\}")
_MEMBER = re.compile(r"^\s*(\w+)\s+(\w+)\s*;", re.M)


def _check_block(layout) -> None:
    from rendering.native.extruded_spectrum_shaders import shader_files

    for name, text in shader_files().items():
        (body,) = _BLOCK_TEXT.findall(text)
        declared = tuple((member, kind) for kind, member in _MEMBER.findall(body))
        assert declared == tuple(layout.fields), f"{name}: its block is not the layout's"


def test_the_native_block_layout_is_the_packs_block():
    from rendering.native.extruded_spectrum_shaders import native_block_layout

    _check_block(native_block_layout())


def test_control_a_layout_that_keeps_the_target_size_is_not_the_packs():
    from rendering.gl_programs.scene3d import Scene3DBlockLayout
    from rendering.native.extruded_spectrum_shaders import native_block_layout

    layout = native_block_layout()
    kept = Scene3DBlockLayout.of(layout.name, (*layout.fields[:-3], ("uTargetSize", "vec2"), *layout.fields[-3:]))
    with pytest.raises(AssertionError, match="not the layout's"):
        _check_block(kept)


# ------------------------------------------------------------------------------------ the route's resources

class _Item:
    """The native item's resource calls, recorded."""

    def __init__(self) -> None:
        self.meshes: dict = {}
        self.textures: dict = {}

    def mesh(self, name, vertices, layout, *, instances=None, instance_layout=None):
        self.meshes[name] = (len(vertices) // layout.stride, tuple(a.name for a in layout.attributes))

    def texture(self, name, pixels, size, *, mips=False, in_frame=False, format="rgba8"):
        self.textures[name] = (tuple(size), len(pixels), bool(mips), format)

    def on_textures_lost(self, callback):
        self.lost = callback


_MIRRORED = dict(extruded_spectrum_face_mirror=1.0, extruded_spectrum_colouring="Spectral Edges")


def _stepped(reflection, at, backdrop):
    from core.visualizer_engine import extruded_spectrum_native_schema as schema

    snapshot = _snapshot(at=at, **_MIRRORED, backdrop=backdrop)
    return snapshot, schema.decode(schema.encode_held(snapshot, reflection))


def test_the_resources_are_the_box_and_the_shown_wallpapers():
    from rendering.native.extruded_spectrum_values import Reflection

    first, second = _wallpaper("first", (255, 128, 0)), _wallpaper("second", (0, 64, 255))
    reflection = Reflection()
    item = _Item()
    es.resources_held(_snapshot(), reflection)[1](item)
    passes = es.program((4, "opaque", True, True))["passes"]
    assert set(item.meshes) == {p.geometry.mesh for p in passes if getattr(p, "geometry", None) is not None}
    assert item.meshes[es.BOX_MESH] == (36, ("aPosition", "aNormal"))
    assert set(item.textures) == {s.texture for p in passes for s in getattr(p, "samplers", ())}
    # No wallpaper yet: the placeholder in both.
    assert set(item.textures.values()) == {((1, 1), 4, True, "rgba8")}
    snapshot, _decoded = _stepped(reflection, 0.5, first)
    es.resources_held(snapshot, reflection)[1](item)
    width, height = (int(v) for v in first.size)            # the owner's reflected size, not the photograph's
    assert item.textures["backdrop"] == ((width, height), width * height * 4, True, "rgba8")
    assert item.textures["backdrop_previous"] == item.textures["backdrop"]      # the current in both units
    snapshot, _decoded = _stepped(reflection, 4.0, second)
    assert es.resources_held(snapshot, reflection)[0] == ("second", "first")    # the crossfade's two


def test_the_resources_key_follows_the_shown_wallpapers_and_nothing_else():
    from rendering.native.extruded_spectrum_values import Reflection

    first, second = _wallpaper("first", (255, 128, 0)), _wallpaper("second", (0, 64, 255))
    reflection = Reflection()
    snapshot, _decoded = _stepped(reflection, 0.5, first)
    key = es.resources_held(snapshot, reflection)[0]
    snapshot, _decoded = _stepped(reflection, 1.5, first)
    assert es.resources_held(snapshot, reflection)[0] == key                    # the same wallpaper: kept
    assert es.resources_held(_snapshot(at=9.0, extruded_spectrum_gloss=0.1), reflection)[0] == key
    # Controls: a new wallpaper changes it, and its crossfade's end changes it again.
    snapshot, _decoded = _stepped(reflection, 4.0, second)
    crossfade = es.resources_held(snapshot, reflection)[0]
    assert crossfade != key
    snapshot, _decoded = _stepped(reflection, 30.0, second)
    assert es.resources_held(snapshot, reflection)[0] not in (key, crossfade)


def _content(monkeypatch):
    import rendering.quick.visualizer.native_route as route
    from rendering.native.extruded_spectrum_values import Reflection

    monkeypatch.setattr(route, "GENERIC_MODE_RESOURCES", {"extruded_spectrum": es.resources_held})
    monkeypatch.setattr(route, "GENERIC_MODE_HELD", {"extruded_spectrum": Reflection})
    content = route._ModeContent.__new__(route._ModeContent)
    content.item = _Item()
    content._resources, content._pending, content._program_mode, content._held = None, None, "extruded_spectrum", None
    return content


def test_the_route_holds_the_items_history_and_sends_the_textures_it_shows(monkeypatch):
    from core.visualizer_engine import extruded_spectrum_native_schema as schema

    content = _content(monkeypatch)
    first, second = _wallpaper("first", (255, 128, 0)), _wallpaper("second", (0, 64, 255))
    assert content.resources(_snapshot()) and not content.resources(_snapshot())    # once per key
    blends = []
    for at, backdrop in ((0.5, first), (1.5, first), (3.0, first), (4.0, second), (5.0, second)):
        snapshot = _snapshot(at=at, **_MIRRORED, backdrop=backdrop)
        content.resources(snapshot)
        payload, schema_id = content.encode(snapshot)
        assert schema_id == schema.SCHEMA_ID
        decoded = schema.decode(payload)
        blends.append((round(decoded["bars_u_mirror"], 3), round(decoded["bars_u_backdrop_blend"], 3)))
        # Control: a fresh history (the schema's encode_drawn) differs once the item's own has a past.
        if at == 5.0:
            assert schema.decode(schema.encode_drawn(snapshot))["bars_u_backdrop_blend"] != \
                decoded["bars_u_backdrop_blend"]
    assert blends[0] == (0.0, 1.0) and 0.0 < blends[1][0] < 1.0       # the first wallpaper fading in from none
    assert blends[2] == (1.0, 1.0) and blends[3] == (1.0, 0.0)          # settled, then a crossfade from it
    assert blends[4][0] == 1.0 and 0.0 < blends[4][1] < 1.0
    content.item.textures.clear()
    content.resources(_snapshot(at=5.0, **_MIRRORED, backdrop=second))
    assert content.item.textures == {}               # the crossfade's textures already sent
    # Control: while the route waits for its bind, nothing is sent.
    content._pending = ("extruded_spectrum", "mapping", {})
    assert not content.resources(_snapshot(at=40.0, **_MIRRORED, backdrop=first))


def test_a_mode_without_held_state_encodes_from_a_fresh_history(monkeypatch):
    import rendering.quick.visualizer.native_route as route
    from core.visualizer_engine import extruded_spectrum_native_schema as schema

    content = _content(monkeypatch)
    monkeypatch.setattr(route, "GENERIC_MODE_HELD", {})
    snapshot = _snapshot(at=0.5, **_MIRRORED, backdrop=_wallpaper("first", (255, 128, 0)))
    assert content.encode(snapshot)[0] == schema.encode_drawn(snapshot) and content._held is None


# ------------------------------------------------------------------------------------ the core's admission

def _core():
    if not BUILT:
        pytest.skip("the native core is not built in this checkout")
    from rendering import native

    try:
        core = native.load(MODULE_DIR)
    except native.NativeCoreUnavailable as exc:
        pytest.skip(f"the built module is not this commit's ABI ({exc.reason})")
    if int(core.abi) < 49:
        pytest.skip("the module predates ABI 49 (the overlay composite's declared fade, the depth clear)")
    return core


def _card(presentation) -> dict:
    from types import SimpleNamespace

    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    window = (1920.0, 1080.0)
    geometry = composite_geometry(presentation, quad_aligned=True, pixel_ratio=window_pixel_ratio(window, window))
    route = NativeVisualizerRoute(None, SimpleNamespace())
    return route.card(presentation, SimpleNamespace(presentation=presentation), geometry, (window, window))


def _admit(scene: str, mutate=None):
    """The built core's admission of the scene's program with its record and settings (``mode_blocks``)."""
    from core.visualizer_engine import extruded_spectrum_native_schema as schema
    from rendering.native.extruded_spectrum_values import settings
    from rendering.native.mode import _card as card_json, _settings as settings_json, program_json, schema_table_entry
    from rendering.quick.visualizer.native_route import _ModeContent

    core = _core()
    snapshot = _SCENES[scene][0]()
    card = _card(snapshot.presentation)
    values = settings(snapshot, card)
    program = es.program(es.variant_of(snapshot))
    if mutate is not None:
        program, values = mutate(program, dict(values))
    declared, packs = program_json(program["passes"], program["targets"], program["streams"], program["buffers"],
                                   unread=program["unread"])
    shown = card_json(_ModeContent.shown_card(None, card, snapshot))
    blocks, facts = core.module.mode_blocks(json.dumps(dict(schema_table_entry(schema.SCHEMA))), declared, packs,
                                            settings_json(values), schema.SCHEMA.encode_drawn(snapshot), shown,
                                            tuple(int(v) for v in card["target_size"]))
    return program, blocks, json.loads(facts)


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
@pytest.mark.parametrize("scene", sorted(_SCENES))
def test_the_built_core_admits_each_variant_with_its_record_and_settings(qt_app, scene):
    program, blocks, _facts = _admit(scene)
    assert len(blocks) == len(program["passes"])


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
def test_control_the_draw_count_on_a_block_member_is_refused(qt_app):
    """The core gives a record field one owner: the bar count as both a block member and the draw count is refused
    (hence the record's own ``bar_instances``)."""
    import dataclasses

    def shared(program, values):
        passes = [dataclasses.replace(p, geometry=dataclasses.replace(p.geometry, instances="bars_u_bar_count"))
                  if getattr(p, "geometry", None) is not None else p for p in program["passes"]]
        return {**program, "passes": passes}, values
    with pytest.raises(ValueError, match="bars_u_bar_count"):
        _admit("bars alone", shared)


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
def test_control_a_setting_the_packs_read_and_not_delivered_is_refused(qt_app):
    def unread_dropped(program, values):
        values.pop("bars_u_gloss")
        return program, values
    with pytest.raises(ValueError, match="bars_u_gloss"):
        _admit("bars alone", unread_dropped)


# ------------------------------------------------------------------------------------------- the overflow
#
# Allow Overflow (the route's ``GENERIC_MODE_OVERFLOW``): the composite covers what the Python renderer's scene target
# covers (``_target_frame``: everything the bars can draw, up to the window), and the card's ``scene_item`` is that
# rect in the target's pixels. Controls: the setting off, and a card that holds the overflow, keep the clipped card.

_WINDOW, _PIXELS = (1920.0, 1080.0), (1920, 1080)
#: Where the display (and so the card's content host) lies in the window: room on every side for the reach.
_ITEM_ORIGIN = (600.0, 300.0)
_PAST_THE_EDGE = dict(extruded_spectrum_turn=1.0, extruded_spectrum_tilt=1.0, extruded_spectrum_depth=1.0)


def _node_frame(snapshot):
    """The Python render node's frame of the card in the window (Qt's float32 item matrix)."""
    from rendering.native.spectrum import _ortho_item_matrix
    from rendering.quick.visualizer.render_contract import QuickVisualizerRenderFrame

    outer = snapshot.presentation.outer_rect
    return QuickVisualizerRenderFrame(snapshot=snapshot, viewport=(0, 0, *_PIXELS),
                                      logical_size=(float(outer[2]), float(outer[3])),
                                      matrix_values=_ortho_item_matrix(_WINDOW, _ITEM_ORIGIN, single=True), quad_vao=1)


def _python_scene_target(snapshot):
    """The Python renderer's own SceneTarget rect for the node's frame (whole window pixels, y up)."""
    from rendering.quick.scene3d.frame import item_pixel_rect, orient_visualizer_scene_frame
    from rendering.quick.visualizer.implementations.extruded_spectrum import QuickExtrudedSpectrumRenderer

    renderer = QuickExtrudedSpectrumRenderer()
    frame = orient_visualizer_scene_frame(_node_frame(snapshot))
    return tuple(float(v) for v in item_pixel_rect(renderer._target_frame(frame, renderer._scene(frame))))


def _overflow_card(snapshot):
    from rendering.native.spectrum import overflow_geometry, spectrum_presentation

    presentation = snapshot.presentation
    geometry, covers = overflow_geometry(presentation, snapshot, es.overflow_frame, window_size=_WINDOW,
                                         window_pixels=_PIXELS, host_origin=(0.0, 0.0), item_origin=_ITEM_ORIGIN)
    card = spectrum_presentation(presentation, geometry, window_size=_WINDOW, window_pixels=_PIXELS,
                                 host_origin=(0.0, 0.0), item_origin=_ITEM_ORIGIN, scene_item=True, reach=covers)
    return geometry, covers, card


def _window_rect(card, rect):
    """A target rect (left, top, width, height) back in window pixels (left, bottom, width, height; y up)."""
    a, b, c, d, e, f = card["window_from_target"]
    xs, ys = [], []
    for x, y in ((rect[0], rect[1]), (rect[0] + rect[2], rect[1] + rect[3])):
        xs.append(a * x + b * y + c)
        ys.append(d * x + e * y + f)
    return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def _card_window_rect(presentation):
    x, y, width, height = presentation.outer_rect
    left, top = _ITEM_ORIGIN[0] + x, _ITEM_ORIGIN[1] + y
    return (left, _PIXELS[1] - top - height, width, height)


@pytest.mark.parametrize("parameters", [{}, _PAST_THE_EDGE], ids=["default view", "turned, tilted, deep"])
def test_allow_overflow_covers_the_python_renderers_scene_target(parameters):
    snapshot = _snapshot(**parameters)
    python = _python_scene_target(snapshot)
    geometry, covers, card = _overflow_card(snapshot)
    assert geometry.overflow_admitted and geometry.coverage is None
    assert covers["window"] == python
    # The card's scene_item is Python's SceneTarget rect, read back through the card's own window map.
    assert _window_rect(card, card["scene_item"]) == python
    # The reach goes past the card's edge, and the composite's rect (display-logical) covers all of it.
    card_rect = _card_window_rect(snapshot.presentation)
    assert python[2] * python[3] > card_rect[2] * card_rect[3]
    left = geometry.rect[0] + _ITEM_ORIGIN[0]
    bottom = _PIXELS[1] - (geometry.rect[1] + _ITEM_ORIGIN[1]) - geometry.rect[3]
    assert left <= python[0] and python[0] + python[2] <= left + geometry.rect[2]
    assert bottom <= python[1] and python[1] + python[3] <= bottom + geometry.rect[3]
    # The card's target follows the rect.
    assert tuple(card["target_size"]) == tuple(geometry.pixel_size)


def test_control_overflow_off_keeps_the_clipped_card():
    from rendering.native.composite import composite_geometry, window_pixel_ratio

    snapshot = _snapshot(extruded_spectrum_allow_overflow=False)
    assert es.overflow_frame(_node_frame(snapshot)) is None
    geometry, covers, card = _overflow_card(snapshot)
    plain = composite_geometry(snapshot.presentation, quad_aligned=True,
                               pixel_ratio=window_pixel_ratio(_WINDOW, _PIXELS))
    assert covers is None and geometry == plain and geometry.coverage is not None
    assert tuple(card["target_size"]) == tuple(plain.pixel_size)
    # The Python renderer's target is the item then, and so is the card's scene_item.
    assert _window_rect(card, card["scene_item"]) == _python_scene_target(snapshot)


def test_control_a_card_that_holds_the_overflow_keeps_the_clipped_card(monkeypatch):
    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from widgets.spotify_visualizer import presentation_geometry

    snapshot = _snapshot()
    monkeypatch.setattr(presentation_geometry, "renderer_overflow_held", lambda presentation: True)
    geometry, covers, _card = _overflow_card(snapshot)
    assert covers is None and not geometry.overflow_admitted
    assert geometry == composite_geometry(snapshot.presentation, quad_aligned=True,
                                          pixel_ratio=window_pixel_ratio(_WINDOW, _PIXELS))


@pytest.mark.parametrize("quarters", [1, 2, 3])
def test_a_turned_reachs_oriented_cover_is_its_window_cover_turned(quarters):
    """Under a turned card the reach is the oriented frame's; its window cover is that rect through the exact
    inverse of ``scene_from_window``, so turning it forward again gives Python's oriented rect back."""
    from types import SimpleNamespace

    from rendering.native.spectrum import _ortho_item_matrix, reach_covers
    from rendering.quick.scene3d.frame import item_pixel_rect, scene_from_window

    oriented = (_PIXELS[1], _PIXELS[0]) if quarters & 1 else _PIXELS
    reached = SimpleNamespace(matrix_values=_ortho_item_matrix(tuple(map(float, oriented)), (90.0, 130.0), single=True),
                              logical_size=(410.0, 700.0), viewport=(0, 0, *oriented))
    covers = reach_covers(reached, quarters, _PIXELS)
    assert covers["oriented"] == tuple(float(v) for v in item_pixel_rect(reached))
    s0, s1, s2, s3, s4, s5 = scene_from_window(quarters, (0, 0, *_PIXELS))
    left, bottom, width, height = covers["window"]
    xs, ys = [], []
    for x, y in ((left, bottom), (left + width, bottom + height)):
        xs.append(s0 * x + s1 * y + s2)
        ys.append(s3 * x + s4 * y + s5)
    assert (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)) == covers["oriented"]


def _route(monkeypatch, registered: bool):
    from types import SimpleNamespace

    from PySide6.QtCore import QPointF

    from rendering.quick.visualizer import native_route as route

    monkeypatch.setattr(route, "GENERIC_MODE_OVERFLOW",
                        {"extruded_spectrum": es.overflow_frame} if registered else {})
    host = SimpleNamespace(mapToScene=lambda point: QPointF(*_ITEM_ORIGIN))
    made = route.NativeVisualizerRoute(None, host)
    made._identity = SimpleNamespace(mode_id="extruded_spectrum")
    return made


def test_the_route_cards_the_reach_for_a_registered_mode(monkeypatch):
    snapshot = _snapshot()
    made = _route(monkeypatch, True)
    geometry, covers = made._overflow(snapshot.presentation, snapshot, (_WINDOW, _PIXELS))
    assert geometry.overflow_admitted and covers["window"] == _python_scene_target(snapshot)
    assert made._overflow(snapshot.presentation, snapshot, (_WINDOW, _PIXELS))[0] is geometry   # the sync's, held
    card = made.card(snapshot.presentation, snapshot, geometry, (_WINDOW, _PIXELS))
    assert tuple(card["target_size"]) == tuple(geometry.pixel_size)
    assert _window_rect(card, card["scene_item"]) == covers["window"]


def test_control_the_route_keeps_an_unregistered_mode_to_its_card(monkeypatch):
    """The product's route (no mode registered yet: the port registers Extruded Spectrum at its last step)."""
    from rendering.native.composite import composite_geometry, window_pixel_ratio

    snapshot = _snapshot()
    made = _route(monkeypatch, False)
    assert made._overflow(snapshot.presentation, snapshot, (_WINDOW, _PIXELS)) is None
    plain = composite_geometry(snapshot.presentation, quad_aligned=True,
                               pixel_ratio=window_pixel_ratio(_WINDOW, _PIXELS))
    card = made.card(snapshot.presentation, snapshot, plain, (_WINDOW, _PIXELS))
    assert tuple(card["target_size"]) == tuple(plain.pixel_size)
    assert _window_rect(card, card["scene_item"]) != _python_scene_target(snapshot)
