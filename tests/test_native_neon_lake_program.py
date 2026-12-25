"""Neon Lake's native program (Current_Plan.md N5.5, "The port": the mode program; ``shockwave_grid_program``) as the
built native core admits it with a frame's record and the route's settings (``mode_blocks``), in the variants the
Settings choose between, and the program's own structure against the Python renderer's frame.

Negative controls: a setting left out is refused unfilled; a setting of a program the variant does not draw is
refused (so the route's settings are the variant's); a record field the variant reads nowhere, not declared unread, is
refused; a pass order other than the renderer's is seen.
"""
from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from rendering.native import loader

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import BUILT as MODULE_BUILT, MODULE_DIR  # noqa: E402
BUILT = MODULE_BUILT
WINDOW = (1920.0, 1080.0)

_MINIMAL = {"shockwave_grid_sky_enabled": False, "shockwave_grid_sun_enabled": False, "shockwave_grid_glow": 0.0,
            "shockwave_grid_wire_display": "Glass", "shockwave_grid_water_lines": 0.0,
            "shockwave_grid_water_reflection": 0.0, "shockwave_grid_rain": 0.0}
#: Scenes by name: their parameters over the preview's and whether the grid is grown.
_SCENES = {
    "minimal": (_MINIMAL, False),
    "everything": ({"shockwave_grid_sky_enabled": True, "shockwave_grid_sun_enabled": True,
                    "shockwave_grid_sun_rays_enabled": True, "shockwave_grid_sun_rays_strength": 0.8,
                    "shockwave_grid_glow": 0.8, "shockwave_grid_wire_display": "Glass + Vertices",
                    "shockwave_grid_water_lines": 0.5, "shockwave_grid_water_reflection": 0.5,
                    "shockwave_grid_rain": 0.6}, True),
    "rays without glow": ({**_MINIMAL, "shockwave_grid_sun_enabled": True, "shockwave_grid_sun_rays_enabled": True,
                           "shockwave_grid_sun_rays_strength": 0.8, "shockwave_grid_wire_display": "Vertices",
                           "shockwave_grid_water_reflection": 0.5}, False),
    "glow without rays": ({**_MINIMAL, "shockwave_grid_sky_enabled": True, "shockwave_grid_glow": 0.8,
                           "shockwave_grid_water_lines": 0.5, "shockwave_grid_water_reflection": 0.5}, True),
    "rain alone": ({**_MINIMAL, "shockwave_grid_rain": 0.6}, False),
    "an eclipse's rays": ({**_MINIMAL, "shockwave_grid_sun_enabled": True, "shockwave_grid_sun_mode": "Moon",
                           "shockwave_grid_moon_style": "Eclipse", "shockwave_grid_sun_rays_enabled": True,
                           "shockwave_grid_sun_rays_strength": 0.8, "shockwave_grid_water_swell": 0.8}, False),
    "water swell alone": ({**_MINIMAL, "shockwave_grid_water_swell": 0.05}, False),
    "an eclipse without rays": ({**_MINIMAL, "shockwave_grid_sun_enabled": True, "shockwave_grid_sun_mode": "Moon",
                                 "shockwave_grid_moon_style": "Eclipse", "shockwave_grid_sun_rays_enabled": False}, False),
}
#: What each scene is meant to draw (``variant_of``'s fields), so a scene that stops drawing it is seen.
_MEANT = {"minimal": set(),"everything": {"glow", "sky", "sun", "rays", "marks", "lines", "reflection", "grown", "rain"},
          "rays without glow": {"sun", "rays", "marks", "reflection"},
          "glow without rays": {"glow", "sky", "lines", "reflection", "grown"},
          "rain alone": {"rain"}, "an eclipse's rays": {"sun", "rays", "eclipse", "swell"}, "an eclipse without rays": {"sun"},
          "water swell alone": {"swell"}}


def _presentation(extent=(640.0, 360.0)):
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from tests._visualizer_presentation import resolve_presentation

    return resolve_presentation(policy=get_visualizer_presentation_policy("shockwave_grid"), display_size=WINDOW,
                                viewport_extent=extent, outer_origin=(803.0, 517.0), dpr=1.5, border_width=2.0,
                                corner_radius=8.0)


def _snapshot(scene: str):
    from dataclasses import replace

    from tests.test_neon_lake_renderer import _snapshot as preview

    parameters, grown = _SCENES[scene]
    snapshot = preview(**parameters)
    state = snapshot.logical.mode_state
    if grown:
        terrain = dict(state.parameters["shockwave_grid_terrain"])
        size = int(terrain["size"])
        terrain.update(origin_rect=[0.2, 0.2, 0.8, 0.8], painted=None,
                       delta=np.zeros(size * size, dtype="<f4").tobytes())
        state = replace(state, parameters={**dict(state.parameters), "shockwave_grid_terrain": terrain})
    return replace(snapshot, logical=replace(snapshot.logical, mode_state=state), presentation=_presentation())


def _card(presentation) -> dict:
    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    pixels = (int(round(WINDOW[0] * 1.5)), int(round(WINDOW[1] * 1.5)))
    geometry = composite_geometry(presentation, quad_aligned=True, pixel_ratio=window_pixel_ratio(WINDOW, pixels))
    route = NativeVisualizerRoute(None, SimpleNamespace())
    return route.card(presentation, SimpleNamespace(presentation=presentation), geometry, (WINDOW, pixels))


def _drawn(variant) -> set[str]:
    from rendering.native.shockwave_grid_program import _VARIANT_FIELDS

    return {name for name, value in zip(_VARIANT_FIELDS[1:], variant[1:]) if value}


# ------------------------------------------------------------------------------------------- the structure

@pytest.mark.parametrize("scene", sorted(_SCENES))
def test_each_scene_draws_its_variant(scene):
    from rendering.native.shockwave_grid_program import variant_of

    assert _drawn(variant_of(_snapshot(scene))) == _MEANT[scene]


_FIELD_ENTRIES = ("field_strike", *(f"field_{half}_{slot}" for slot in (3, 2, 1, 0) for half in ("first", "second")),
                  "field_shape")
#: The renderer's order of a frame's passes (``render`` and ``_draw_scene``) and its post steps, after the entries that
#: settle Growth's sites, trace the shoreline and draw the sky the lake mirrors (compute: they run only when the land or
#: that sky changes), and those that step the struck water (what the record says is due).
_ORDER = ("growth_climb", "growth_settle", "shore_level", "shore_edge", "shore_smooth", "sky_map",
          *_FIELD_ENTRIES,
          "basin_prepass", "sky_background", "basin_mirror_lines", "basin_mirror_marks", "basin_surface",
          "basin_marks", "skyline", "sky_body", "rain_crown", "rain_drops", "rain_falling", "rain_far",
          "sky_shaft_source", "rays_down", "rays_wide", "rays_fine", "bloom",
          "composite")


def _check_order(names) -> None:
    positions = [_ORDER.index(name) for name in names]
    assert positions == sorted(positions), f"the passes are out of the renderer's order: {names}"


@pytest.mark.parametrize("scene", sorted(_SCENES))
def test_the_passes_are_the_renderers_in_its_order(scene):
    from rendering.native.shockwave_grid_program import program, variant_of

    variant = variant_of(_snapshot(scene))
    names = [p.name for p in program(variant)["passes"]]
    _check_order(names)
    drawn = _drawn(variant)
    assert ("sky_background" in names) == ("sky" in drawn)
    assert ("basin_prepass" in names) == bool({"sky", "sun"} & drawn)
    assert ("rays_fine" in names) == ("rays" in drawn) == ("sky_shaft_source" in names)
    assert ("bloom" in names) == ("glow" in drawn)
    assert ({*_FIELD_ENTRIES, "rain_crown", "rain_far"} <= set(names)) == ("rain" in drawn) == ("field_strike" in names)
    assert {"growth_climb", "growth_settle", "shore_smooth", "sky_map", "basin_surface", "skyline", "composite"} <= set(names)


def test_control_a_pass_out_of_order_is_seen():
    with pytest.raises(AssertionError, match="out of the renderer's order"):
        _check_order(["basin_surface", "basin_prepass", "composite"])


def _check_prepass_depth(passes) -> None:
    """The depth prepass draws the surface's own triangles from a stage of its own, which stands a hair behind
    (``PREPASS_BEHIND``): the surface's LESS_EQUAL then passes wherever it is the nearest land. On one shared stage it
    met the very depth the prepass wrote only as long as the driver worked both passes out alike (21 Dec); on two with
    nothing between them the surface failed at steep ridge tops: holes of erased sky (N5.5)."""
    by_name = {p.name: p for p in passes}
    prepass, surface = by_name.get("basin_prepass"), by_name["basin_surface"]
    if prepass is None:
        return
    from rendering.native.shockwave_grid_shaders import pack

    build = next(b for b in ("", "_ungrown", "_still", "_still_ungrown") if surface.geometry.vertex_pack == pack(f"neon_basin_surface{b}.vert"))
    assert prepass.geometry.vertex_pack == pack(f"neon_basin_prepass{build}.vert"), "the prepass is not set behind"
    assert dataclasses.replace(prepass.geometry, vertex_pack=surface.geometry.vertex_pack) == surface.geometry
    assert (prepass.depth_test, prepass.depth_write, surface.depth_test) == ("less", True, "less_equal")


@pytest.mark.parametrize("scene", sorted(_SCENES))
def test_the_prepass_writes_the_depth_the_surface_draws_at(scene):
    from rendering.native.shockwave_grid_program import program, variant_of

    _check_prepass_depth(program(variant_of(_snapshot(scene)))["passes"])


def test_control_a_prepass_on_another_passes_vertex_stage_is_seen():
    """Control: the prepass on the surface's own stage (the program before 21 Dec), or on a third one, is refused."""
    from rendering.native.shockwave_grid_program import program, variant_of
    from rendering.native.shockwave_grid_shaders import pack

    passes = program(variant_of(_snapshot("everything")))["passes"]
    surface = next(p for p in passes if p.name == "basin_surface").geometry.vertex_pack
    for stage in (surface, pack("neon_basin_mirror_lines.vert")):
        other = [dataclasses.replace(p, geometry=dataclasses.replace(p.geometry, vertex_pack=stage))
                 if p.name == "basin_prepass" else p for p in passes]
        with pytest.raises(AssertionError, match="not set behind"):
            _check_prepass_depth(other)


def _max_unread() -> int:
    """The core's limit (``kMaxModeUnread`` in ``mode_content.h``), read from its header."""
    import re

    text = (ROOT / "native" / "core" / "src" / "mode_content.h").read_text(encoding="utf-8")
    return int(re.search(r"constexpr int kMaxModeUnread = (\d+);", text).group(1))


def _check_unread_fit(unread) -> None:
    import itertools

    from rendering.native.shockwave_grid_program import _VARIANT_FIELDS

    widest = max(len(unread((4, *flags))) for flags in itertools.product((False, True), repeat=len(_VARIANT_FIELDS) - 1))
    assert widest <= _max_unread(), f"a variant leaves {widest} record fields unread, past the core's limit"


def test_the_unread_fields_fit_the_cores_limit_in_every_variant():
    """The record's fields a variant reads nowhere fit the core's limit, the widest case being no sky, no rays and no
    mirrors (the sky's state, the shaft light and the reflections' skip)."""
    from rendering.native.shockwave_grid_program import unread

    _check_unread_fit(unread)


def test_control_one_more_unread_field_is_past_the_limit():
    import itertools

    from rendering.native.shockwave_grid_program import unread

    widest = max(len(unread(variant)) for variant in ((4, *flags) for flags in itertools.product((False, True), repeat=10)))
    with pytest.raises(AssertionError, match="past the core's limit"):
        _check_unread_fit(lambda variant: unread(variant) + ["more"] * (_max_unread() + 1 - widest))


# ------------------------------------------------------------------------------------ the route's resources

class _Item:
    """The native item's resource calls, recorded."""

    def __init__(self) -> None:
        self.meshes: dict = {}
        self.textures: dict = {}

    def mesh(self, name, vertices, layout, *, instances=None, instance_layout=None, weld=False):
        assert weld == (name == "basin")         # its lattice's corners are shared; the marks and the sky's are not
        self.meshes[name] = (len(vertices) // layout.stride, None if instances is None
                             else len(instances) // instance_layout.stride)

    def texture(self, name, pixels, size, *, format):
        self.textures[name] = (tuple(size), format, len(pixels))

    def on_textures_lost(self, callback):
        self.lost = callback


def _with_terrain(snapshot, **changes):
    from dataclasses import replace

    state = snapshot.logical.mode_state
    terrain = {**dict(state.parameters["shockwave_grid_terrain"]), **changes}
    return replace(snapshot, logical=replace(snapshot.logical, mode_state=replace(
        state, parameters={**dict(state.parameters), "shockwave_grid_terrain": terrain})))


def _with(snapshot, **parameters):
    from dataclasses import replace

    state = snapshot.logical.mode_state
    return replace(snapshot, logical=replace(snapshot.logical, mode_state=replace(
        state, parameters={**dict(state.parameters), **parameters})))


def test_the_resources_are_the_variants_meshes_and_terrain_textures():
    from rendering.native.shockwave_grid_program import (
        BASIN_MESH, MARKS_MESH, SKY_MESH, TEXTURES, program, resources, variant_of)

    for scene in ("minimal", "everything"):
        snapshot = _snapshot(scene)
        item = _Item()
        resources(snapshot)[1](item)
        passes = program(variant_of(snapshot))["passes"]
        read_meshes = {p.geometry.mesh for p in passes if getattr(p, "geometry", None) is not None} - {None}
        read_textures = {s.texture for p in passes for s in getattr(p, "samplers", ()) if s.texture in
                         TEXTURES.values()}
        assert set(item.meshes) == read_meshes, scene        # every mesh a pass draws, no other
        assert set(item.textures) == read_textures, scene
        size = int(snapshot.logical.mode_state.parameters["shockwave_grid_terrain"]["size"])
        assert item.textures["terrain"] == ((size, size), "rgba32f", size * size * 16)
        assert item.meshes[BASIN_MESH][0] > 0
    assert item.meshes[SKY_MESH] == (6, None)
    assert item.meshes[MARKS_MESH][0] == 4 and item.meshes[MARKS_MESH][1] > 0     # instanced quads
    assert item.textures["terrain_delta"][1] == "r32f"


@pytest.mark.parametrize("scene", sorted(_SCENES))
@pytest.mark.parametrize("tier", ["High", "Balanced", "Performance", "KAK"])
def test_every_3d_quality_builds_the_program_of_every_scene(tier, scene):
    """A tier without multisampling asked for a target of no samples, which is refused: the mode drew nothing there."""
    from rendering.native.shockwave_grid_program import program, variant_of

    assert program(variant_of(_with(_snapshot(scene), scene3d_detail=tier)))["passes"]


def test_the_resources_key_follows_a_tier_a_painted_tile_and_a_stroke_and_nothing_else():
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_TIERS
    from rendering.native.shockwave_grid_program import resources

    snapshot = _snapshot("everything")
    key = resources(snapshot)[0]
    assert resources(snapshot)[0] is key                        # kept while the Settings are the same
    terrain = snapshot.logical.mode_state.parameters["shockwave_grid_terrain"]
    # The same terrain in new objects (another Settings revision) is the same key: nothing is sent again.
    assert resources(_with_terrain(snapshot, data=bytes(bytearray(terrain["data"]))))[0] == key
    assert resources(_with(snapshot, shockwave_grid_glow=0.3))[0] == key
    # Controls: a stroke (the overlay grows), a painted tile and another tier's lattice each change it.
    stroke = bytearray(terrain["delta"])
    stroke[:4] = b"\x00\x00\x80\x3f"
    assert resources(_with_terrain(snapshot, delta=bytes(stroke)))[0] != key
    assert resources(_with_terrain(snapshot, painted=[[0.0, 0.0, 0.25, 0.25]]))[0] != key
    tiers = {}
    for name, detail in SCENE3D_DETAIL_TIERS.items():
        tiers.setdefault(detail.grid_cells, name)
    assert len(tiers) > 1
    keys = {resources(_with(snapshot, scene3d_detail=name))[0][0] for name in tiers.values()}
    assert len(keys) == len(tiers)


def test_the_route_sends_the_resources_between_programs_when_their_key_changes(monkeypatch):
    import rendering.quick.visualizer.native_route as route
    from rendering.native.shockwave_grid_program import resources

    monkeypatch.setattr(route, "GENERIC_MODE_RESOURCES", {"shockwave_grid": resources})
    content = route._ModeContent.__new__(route._ModeContent)
    content.item = _Item()
    content._resources, content._pending, content._program_mode = None, None, "shockwave_grid"
    snapshot = _snapshot("everything")
    assert content.resources(snapshot) and not content.resources(snapshot)      # once per key
    terrain = snapshot.logical.mode_state.parameters["shockwave_grid_terrain"]
    content.item.textures.clear()
    stroke = bytearray(terrain["delta"])
    stroke[:4] = b"\x00\x00\x80\x3f"
    assert content.resources(_with_terrain(snapshot, delta=bytes(stroke)))      # a stroke, its program unchanged
    assert set(content.item.textures) == {"terrain", "terrain_delta"}
    # Control: while the route waits for its bind (its program not built), nothing is sent.
    content._pending = ("shockwave_grid", "mapping", {})
    assert not content.resources(_with_terrain(snapshot, delta=bytes(terrain["delta"][:-4] + b"\x00\x00\x00\x40")))


class _HeldItem(_Item):
    """The native item as the core holds its resources: sent, removed (KeyError for a name it lacks), and the calls
    in order."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list = []

    def mesh(self, name, *args, **kwargs):
        super().mesh(name, *args, **kwargs)
        self.calls.append(("mesh", name))

    def texture(self, name, *args, **kwargs):
        super().texture(name, *args, **kwargs)
        self.calls.append(("texture", name))

    def remove_mesh(self, name):
        del self.meshes[name]
        self.calls.append(("remove_mesh", name))

    def remove_texture(self, name):
        del self.textures[name]
        self.calls.append(("remove_texture", name))

    def program(self, *_args, **_kwargs):
        self.calls.append(("program",))

    def target_size(self, *_args):
        pass


def test_a_mode_change_removes_what_the_previous_mode_sent_and_a_mode_returned_to_sends_its_own(monkeypatch):
    """Checkpoint audit 13 F3: leaving Neon Lake for another generic mode removes its meshes and terrain textures from
    the shared item once the new program is on it; a mode with resources of its own (Waveform's floor) keeps only
    them; a mode without (Extruded Bubble, the one-pass modes) holds none; a mode returned to sends its own again.
    Negative control (run on the pre-fix route): Neon's resources stayed on the item after Waveform's program."""
    from rendering.native.mode import MeshAttribute, RecordLayout
    import rendering.native.program_values as program_values
    import rendering.quick.visualizer.native_route as route
    from rendering.native.shockwave_grid_program import resources

    def waveform(_snapshot):
        def send(item):
            item.mesh("floor", bytes(72), RecordLayout(12, (MeshAttribute("aPosition", 3, 0),)))
            item.texture("albedo", bytes(16), (2, 2), format="rgba8")
        return ("floor",), send

    built = lambda _variant: {"passes": [], "targets": [], "streams": []}      # noqa: E731
    monkeypatch.setattr(route, "GENERIC_MODE_RESOURCES", {"shockwave_grid": resources, "waveform_ribbon": waveform})
    monkeypatch.setattr(route, "GENERIC_MODE_PROGRAM_VARIANTS", {
        mode: (lambda _s: 0, built) for mode in ("shockwave_grid", "waveform_ribbon", "extruded_bubble")})
    monkeypatch.setattr(route, "GENERIC_MODE_PROGRAMS", {})
    monkeypatch.setattr(route, "GENERIC_MODE_TARGET_SIZES", {})
    monkeypatch.setattr(program_values, "mode_fragment_pack", lambda _mode: b"pack")
    content = route._ModeContent.__new__(route._ModeContent)
    content.item = item = _HeldItem()
    content._pack = content._resources = content._program_mode = content._program_variant = content._pending = None
    content._sizes, content._images = None, frozenset()
    snapshot = _snapshot("everything")
    alone = _Item()
    resources(snapshot)[1](alone)                  # what Neon's sender puts on an item of its own
    neon = (set(alone.meshes), set(alone.textures))
    assert neon[0] and neon[1] and not ({"floor"} & neon[0] or {"albedo"} & neon[1])

    def program(mode):
        item.calls.clear()
        content._program(mode, {}, snapshot, 0)

    def held():
        return set(item.meshes), set(item.textures)

    program("shockwave_grid")
    assert held() == neon
    program("shockwave_grid")                      # the same mode's program again: kept, nothing sent or removed
    assert held() == neon and not [c for c in item.calls if c[0] != "program"]
    program("waveform_ribbon")
    assert held() == ({"floor"}, {"albedo"})
    removed = [i for i, c in enumerate(item.calls) if c[0].startswith("remove_")]
    assert len(removed) == len(neon[0]) + len(neon[1]) and min(removed) > item.calls.index(("program",))
    program("extruded_bubble")                     # no resources of its own: none held
    assert held() == (set(), set())
    item.lost(["terrain"])                         # a lost texture now sends nobody's again
    assert held() == (set(), set())
    program("shockwave_grid")                      # returned to: its own sent again
    assert held() == neon
    program("devcurve")                            # a one-pass mode (its fragment pack alone)
    assert held() == (set(), set())
    program("waveform_ribbon")
    assert held() == ({"floor"}, {"albedo"})
    program("shockwave_grid")
    assert held() == neon


# ------------------------------------------------------------------------------------ the core's admission

def _core():
    if not BUILT:
        pytest.skip("the native core is not built in this checkout")
    from rendering import native

    try:
        core = native.load(MODULE_DIR)
    except native.NativeCoreUnavailable as exc:
        pytest.skip(f"the built module is not this commit's ABI ({exc.reason})")
    if int(core.abi) < 48:
        pytest.skip("the module predates ABI 48 (Neon Lake's float textures and shafts composite)")
    return core


def _admit(scene: str, mutate=None):
    """The built core's admission of the scene's program with its record and settings (``mode_blocks``)."""
    from core.visualizer_engine import shockwave_grid_native_schema as schema
    from rendering.native import shockwave_grid_program as program_module
    from rendering.native.mode import _card as card_json, _settings as settings_json, program_json, schema_table_entry
    from rendering.native.shockwave_grid_values import settings
    from rendering.quick.visualizer.native_route import _ModeContent

    core = _core()
    snapshot = _snapshot(scene)
    card = _card(snapshot.presentation)
    values = settings(snapshot, card)
    program = program_module.program(program_module.variant_of(snapshot))
    if mutate is not None:
        program, values = mutate(program, dict(values))
    declared, packs = program_json(program["passes"], program["targets"], program["streams"], program["buffers"],
                                   images=program["images"], unread=program["unread"])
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
def test_control_a_setting_left_out_is_refused_unfilled(qt_app):
    def drop(program, values):
        values.pop("basin_u_water_shine")
        return program, values
    with pytest.raises(ValueError, match="unfilled"):
        _admit("minimal", drop)


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
def test_control_a_setting_of_an_undrawn_program_is_refused(qt_app):
    from rendering.native.shockwave_grid_values import drawn_geometry, settings_values

    def every(program, values):
        snapshot = _snapshot("minimal")
        full = settings_values(snapshot.logical.mode_state.parameters, drawn_geometry(snapshot.presentation))
        return program, {**values, "sky_u_star_glow": full["sky_u_star_glow"]}
    with pytest.raises(ValueError, match="'sky_u_star_glow' is no pass's member"):
        _admit("minimal", every)


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
def test_control_a_field_read_nowhere_and_not_declared_unread_is_refused(qt_app):
    def undeclared(program, values):
        return {**program, "unread": [name for name in program["unread"] if name != "reflections"]}, values
    with pytest.raises(ValueError, match="reflections"):
        _admit("minimal", undeclared)


# ------------------------------------------------------------------------------- layer L's pass skips (ModePass.when)

def _judged_passes(shaft_on: int) -> dict:
    """Layer L's view of the built core's blocks for the "everything" scene, its record's shaft flag set to
    ``shaft_on``: pass name -> drawn (``NativeBlocks.native_blocks``, which honours each pass's ``when``)."""
    import struct

    from core.visualizer_engine import shockwave_grid_native_schema as schema
    from rendering.native import shockwave_grid_program as program_module
    from rendering.native.shockwave_grid_values import settings
    from rendering.quick.visualizer.native_route import _ModeContent
    from tools.visualizer_replay import native_record_identity as layer_l

    core = _core()
    snapshot = _snapshot("everything")
    card = _card(snapshot.presentation)
    values = settings(snapshot, card)
    record = bytearray(schema.SCHEMA.encode_drawn(snapshot))
    field = schema.SCHEMA.layout.field("shaft_on")
    struct.pack_into("<I", record, field.offset, shaft_on)
    packer = layer_l.NativeBlocks(layer_l.MODES["shockwave_grid"], core)
    blocks, _sources = packer.native_blocks(
        bytes(record), values, _ModeContent.shown_card(None, card, snapshot),
        program_module.target_sizes(snapshot, values), program_module.variant_of(snapshot))
    return {name: block is not None for name, block in blocks.items()}


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
@pytest.mark.qt
def test_layer_l_skips_the_passes_a_record_flag_turns_off(qt_app):
    shafts = {"sky_shaft_source", "rays_down", "rays_wide", "rays_fine"}
    off = _judged_passes(0)
    assert shafts <= set(off) and not any(off[name] for name in shafts)
    assert [name for name, drawn in off.items() if name not in shafts and not drawn] == []
    # Control: the same record with the flag on draws them.
    on = _judged_passes(1)
    assert all(on.values()), on


def test_the_scene_takes_pythons_bucketed_allocation_and_the_rays_are_sized_from_it():
    # SceneTarget allocates 64 px buckets (_bucket) with the content at the allocation's bottom rows; its bloom levels
    # and the shafts' (LightShafts.warm: half the allocation) and the light's uv (_apply_shafts: over the allocation)
    # follow it. P's first smoke drew the scene at the content's exact size: every glow on another grid.
    from rendering.native.shockwave_grid_program import SCENE, SHAFTS_A, program, target_sizes, variant_of
    from rendering.native.shockwave_grid_values import drawn_geometry
    from tools.gl_reference.target import _bucket

    snapshot = _snapshot("everything")
    geometry = drawn_geometry(snapshot.presentation)
    (width, height), allocation = geometry["size"], geometry["allocation"]
    assert allocation == (_bucket(width), _bucket(height))
    scene = next(t for t in program(variant_of(snapshot))["targets"] if t.name == SCENE)
    assert scene.size is None and scene.allocation == "bucket"
    assert target_sizes(snapshot)[SHAFTS_A] == (allocation[0] // 2, allocation[1] // 2)
    # Control: the case where it matters, a content size off the bucket grid.
    assert allocation != (width, height)


# ------------------------------------------------------------------------------------- a lake that has no swell of its own

@pytest.mark.parametrize("scene, still", [("minimal", True), ("rain alone", True), ("an eclipse without rays", True),
                                          ("an eclipse's rays", False), ("water swell alone", False)])
def test_a_lake_without_water_swell_under_no_eclipse_draws_the_build_without_them(scene, still):
    """Only skipped, their code cost every other lake a share of its picture."""
    from rendering.native.shockwave_grid_program import program, variant_of
    from rendering.native.shockwave_grid_shaders import fragment_pack_name, pack, vertex_pack_name

    variant = variant_of(_snapshot(scene))
    surface = next(p for p in program(variant)["passes"] if p.name == "basin_surface")
    grown = "grown" in _drawn(variant)
    builds = {told: (pack(vertex_pack_name("basin", "surface", grown=grown, still=told)),
                     pack(fragment_pack_name("basin", "surface", grown=grown, emission="glow" in _drawn(variant),
                                             rained="rain" in _drawn(variant), still=told))) for told in (True, False)}
    assert (surface.geometry.vertex_pack, surface.pack) == builds[still]
    assert not set(builds[True]) & set(builds[False])
