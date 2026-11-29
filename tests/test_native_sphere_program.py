"""Sphere's native program (Current_Plan.md N5.3, "Sphere's port": the program; ``sphere_program``): its passes
against the Python renderer's frame (which layers a scene draws, in its order, each with its outtake draw and its
depth clear, its depth, cull and blend state), the front face by the core's backend, its record fields read and unread
within the core's limit, its packs' block as the core packs it (the cohorts' int arrays as float arrays, read through
``int()``), the voxel mesh and wallpaper textures the route sends, Allow Overflow's frame, and the built core's
admission of each variant with its record and settings (skipped where the core is not built).

Negative controls: a pass out of the renderer's order is seen; one more unread field is past the core's limit; a block
layout that keeps ``uTargetSize`` or the cohorts' int arrays is not the packs'; the core refuses a setting the packs
read that is not delivered; with Allow Overflow off the card stays clipped.
"""
from __future__ import annotations

import itertools
import json
import os
import re
from pathlib import Path

import pytest

from rendering.native import loader
from rendering.native import sphere_program as sphere
from tests.test_native_sphere_record import _SCENES, _SHADOW, _cohorts, _passes, _snapshot

ROOT = Path(__file__).resolve().parents[1]
MODULE_DIR = ROOT / "release" / "native_module"
BUILT = os.name == "nt" and (MODULE_DIR / f"{loader.MODULE_NAME}.pyd").is_file()

pytestmark = pytest.mark.qt


def _variants():
    """Every variant: the samples, the shadow (and its soft layer only with it), the outtake draws, the front face."""
    return [(samples, shadow, soft, outtake, face)
            for samples, (shadow, soft), outtake, face in itertools.product(
                (1, 4), ((False, False), (True, False), (True, True)), (False, True), ("ccw", "cw"))]


# ------------------------------------------------------------------------------------------- the structure

@pytest.mark.parametrize("scene", sorted(_SCENES))
def test_each_scene_draws_the_renderers_layers(scene):
    # The layers each scene draws are the Python renderer's (``test_native_sphere_record`` captures them from its
    # packs and patches; ``_passes`` is what it found).
    snapshot = _SCENES[scene][0]()
    variant = sphere.variant_of_values(snapshot.logical.mode_state.parameters, snapshot.presentation, api="vulkan")
    assert set(sphere.layers(variant)) == _passes(snapshot)


_ORDER = ("soft", "soft_out", "clear_soft", "shadow", "shadow_out", "clear_shadow", "hero", "hero_out", "composite")


def _check_order(names) -> None:
    ranks = [_ORDER.index(name) for name in names]
    assert ranks == sorted(ranks), f"{names} is out of the renderer's order"


@pytest.mark.parametrize("variant", _variants())
def test_the_passes_are_the_renderers_in_its_order_with_its_state(variant):
    from rendering.native.mode import CompositeStep, DepthClearStep, ModePass

    samples, shadow, soft, outtake, face = variant
    program = sphere.program(variant)
    names = [p.name for p in program["passes"]]
    _check_order(names)
    layers = [layer for layer, drawn in (("soft", soft), ("shadow", shadow), ("hero", True)) if drawn]
    expected = []
    for layer in layers:
        expected += [layer] + ([f"{layer}_out"] if outtake else []) + ([f"clear_{layer}"] if layer != "hero" else [])
    assert names == expected + ["composite"]
    for step in program["passes"]:
        if isinstance(step, DepthClearStep):
            assert step.target == sphere.SCENE
        elif isinstance(step, CompositeStep):
            assert step.fade == "none" and step.scene_frame is None
        else:
            assert isinstance(step, ModePass)
            assert step.blend == "alpha" and step.target == sphere.SCENE and step.depth_test == "less"
            assert step.depth_write == (step.name != "hero_out")        # Python's depth mask off for the hero's
            # The renderer draws nothing at a content fade of 0 (its host prepares): the record's drawn decides.
            assert step.when == ("outtake" if step.name.endswith("_out") else "drawn")
            assert step.geometry.cull == "back" and step.geometry.front_face == face
            assert step.geometry.mesh == sphere.VOXEL_MESH and step.geometry.instance_from == sphere.VOXEL_MESH
            assert bool(step.samplers) == step.name.startswith("hero")
    (target,) = program["targets"]
    assert target.name == sphere.SCENE and target.depth and target.samples == samples


def test_control_a_pass_out_of_order_is_seen():
    with pytest.raises(AssertionError, match="out of the renderer's order"):
        _check_order(["hero", "shadow", "composite"])


def test_the_front_face_is_the_backends():
    # Decision F3: counter-clockwise on Vulkan and Direct3D, clockwise on the core's OpenGL (its target's Y flip).
    assert sphere.front_face("opengl") == "cw"
    assert sphere.front_face("vulkan") == sphere.front_face("d3d11") == "ccw"
    snapshot = _snapshot()
    parameters, presentation = snapshot.logical.mode_state.parameters, snapshot.presentation
    assert sphere.variant_of_values(parameters, presentation, api="opengl")[-1] == "cw"
    assert sphere.variant_of_values(parameters, presentation, api="vulkan")[-1] == "ccw"


def test_rule_a_single_samples_the_native_scene_on_the_native_side():
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_TIERS
    from tools.visualizer_replay import owner_render_parity as parity

    tier = next(name for name, detail in SCENE3D_DETAIL_TIERS.items() if detail.overlay_samples > 1)
    snapshot = _snapshot(scene3d_detail=tier)
    parameters, presentation = snapshot.logical.mode_state.parameters, snapshot.presentation
    product = sphere.variant_of_values(parameters, presentation, api="vulkan")
    assert product[0] > 1
    with parity.native_single_sampled("sphere"):
        single = sphere.variant_of_values(parameters, presentation, api="vulkan")
        assert single == (1,) + tuple(product[1:])
    assert sphere.variant_of_values(parameters, presentation, api="vulkan") == product
    with parity.single_sample_scene_targets():
        assert sphere.variant_of_values(parameters, presentation, api="vulkan") == product


def _max_unread() -> int:
    """The core's limit (``kMaxModeUnread`` in ``mode_content.h``), read from its header."""
    text = (ROOT / "native" / "core" / "src" / "mode_content.h").read_text(encoding="utf-8")
    return int(re.search(r"constexpr int kMaxModeUnread = (\d+);", text).group(1))


def _check_unread_fit(unread) -> None:
    widest = max(len(unread(variant)) for variant in _variants())
    assert widest <= _max_unread(), f"a variant leaves {widest} record fields unread, past the core's limit"


def test_the_unread_fields_are_the_undrawn_layers_and_fit_the_cores_limit():
    from core.visualizer_engine.sphere_native_schema import FIELD_NAMES

    for variant in _variants():
        unread = set(sphere.unread(variant))
        layers = sphere.layers(variant)
        expected = {name for name in FIELD_NAMES if name.split("_u_")[0] in ("soft", "shadow")
                    and name.split("_u_")[0] not in layers}
        if not variant[3]:
            expected.add("outtake")
        assert unread == expected, variant
    _check_unread_fit(sphere.unread)


def test_control_one_more_unread_field_is_past_the_limit():
    widest = max(len(sphere.unread(variant)) for variant in _variants())
    with pytest.raises(AssertionError, match="past the core's limit"):
        _check_unread_fit(lambda variant: sphere.unread(variant) + ["more"] * (_max_unread() + 1 - widest))


# ---------------------------------------------------------------------------------------- the packs' block

_BLOCK_TEXT = re.compile(r"uniform\s+SphereFrameBlock\s*\{([^{}]*)\}")
_MEMBER = re.compile(r"^\s*(\w+)\s+(\w+)\s*(\[\d+\])?\s*;", re.M)


def _check_block(layout) -> None:
    from rendering.native.sphere_shaders import shader_files

    for name, text in shader_files().items():
        (body,) = _BLOCK_TEXT.findall(text)
        declared = tuple((member, kind + (count or "")) for kind, member, count in _MEMBER.findall(body))
        assert declared == tuple(layout.fields), f"{name}: its block is not the layout's"


def test_the_native_block_layout_is_the_packs_block():
    from rendering.native.sphere_shaders import native_block_layout

    _check_block(native_block_layout())


def test_control_a_layout_that_keeps_the_target_size_or_the_int_arrays_is_not_the_packs():
    from rendering.gl_programs.scene3d import Scene3DBlockLayout
    from rendering.native.sphere_shaders import native_block_layout

    layout = native_block_layout()
    kept = Scene3DBlockLayout.of(layout.name, (*layout.fields[:-3], ("uTargetSize", "vec2"), *layout.fields[-3:]))
    with pytest.raises(AssertionError, match="not the layout's"):
        _check_block(kept)
    ints = Scene3DBlockLayout.of(layout.name, tuple((m, k.replace("float[", "int[") if m == "uCohortLane" else k)
                                                    for m, k in layout.fields))
    with pytest.raises(AssertionError, match="not the layout's"):
        _check_block(ints)


def test_the_packs_read_the_cohorts_arrays_through_int_alone():
    from rendering.native.sphere_shaders import shader_files
    from rendering.native.sphere_values import FLOAT_ARRAYS, member_name

    for name, text in shader_files().items():
        body_end = _BLOCK_TEXT.search(text).end()
        for member in FLOAT_ARRAYS:
            reads = re.findall(r"(int\()?\b" + re.escape(member) + r"\[", text[body_end:])
            assert all(reads_int for reads_int in reads), f"{name}: {member} read without int()"
            assert f"#define {member} {member_name(member)}" in text


def test_the_packs_take_the_content_fade_from_the_cores_card_fade():
    # The card's content fade has the scene's opacity folded in (the route's drawn snapshot), as Python's uFade; the
    # published record does not (the reveal's fade-in drew at 1 before). Control: no pack's block keeps uFade.
    from rendering.native.sphere_shaders import shader_files

    for name, text in shader_files().items():
        (body,) = _BLOCK_TEXT.findall(text)
        assert "#define uFade u_fade" in text and re.search(r"\bfloat\s+u_fade\s*;", body), name
        assert not re.search(r"\buFade\s*;", body), name


# ------------------------------------------------------------------------------------ the route's resources

class _Item:
    """The native item's resource calls, recorded."""

    def __init__(self) -> None:
        self.meshes: dict = {}
        self.textures: dict = {}

    def mesh(self, name, vertices, layout, *, instances=None, instance_layout=None):
        self.meshes[name] = (len(vertices) // layout.stride, tuple(a.name for a in layout.attributes),
                             len(instances) // instance_layout.stride, tuple(a.name for a in instance_layout.attributes))

    def texture(self, name, pixels, size, *, mips=False, in_frame=False, format="rgba8"):
        self.textures[name] = (tuple(size), len(pixels), bool(mips))


def test_the_resources_are_the_voxel_mesh_and_the_placeholders_before_a_wallpaper():
    from rendering.quick.visualizer.implementations.sphere_voxel_geometry import (
        build_voxel_cube_mesh, build_voxel_shell_instances)

    key, send = sphere.resources(_snapshot())
    assert key == (None, None)
    item = _Item()
    send(item)
    vertices, attributes, instances, instance_attributes = item.meshes[sphere.VOXEL_MESH]
    assert vertices == build_voxel_cube_mesh().size // 6 and instances == build_voxel_shell_instances().size // 5
    assert attributes == ("aPosition", "aNormal")
    assert instance_attributes == ("aInstanceCenter", "aInstanceSeed", "aRadialPolarity")
    assert item.textures == {name: ((1, 1), 4, True) for name in sphere.TEXTURES.values()}


# ------------------------------------------------------------------------------------------- the overflow

def _node_frame(snapshot):
    from rendering.native.spectrum import _ortho_item_matrix
    from rendering.quick.visualizer.render_contract import QuickVisualizerRenderFrame

    outer = snapshot.presentation.outer_rect
    return QuickVisualizerRenderFrame(snapshot=snapshot, viewport=(0, 0, 1920, 1080),
                                      logical_size=(float(outer[2]), float(outer[3])),
                                      matrix_values=_ortho_item_matrix((1920.0, 1080.0), (600.0, 300.0), single=True),
                                      quad_vao=1)


def test_allow_overflow_is_the_python_renderers_scene_target_frame():
    from rendering.quick.scene3d.frame import item_pixel_rect
    from rendering.quick.visualizer.implementations.sphere_voxel import QuickSphereVoxelRenderer

    snapshot = _snapshot(sphere_allow_overflow=True, **_SHADOW)
    frame = _node_frame(snapshot)
    reach = sphere.overflow_frame(frame)
    assert reach is not None
    python = QuickSphereVoxelRenderer._target_frame(None, frame, snapshot.logical.mode_state.parameters)
    assert item_pixel_rect(reach) == item_pixel_rect(python)


def test_control_overflow_off_keeps_the_clipped_card():
    snapshot = _snapshot(sphere_allow_overflow=False)
    assert sphere.overflow_frame(_node_frame(snapshot)) is None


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


#: The admission's scenes: every layer drawn with the outtake draws, the shadow alone, the hero alone.
_ADMITTED = {
    "every layer, outtake": lambda: _snapshot(at=6.0, cohorts=_cohorts(True), sphere_fade_incoming_blocks=True,
                                              sphere_shadow_softness=0.45, **_SHADOW),
    "shadow, hard": lambda: _snapshot(at=4.0, sphere_shadow_softness=0.0, **_SHADOW),
    "hero alone": lambda: _snapshot(sphere_shadow_enabled=False, sphere_fade_incoming_blocks=False),
}


def _admit(scene: str, mutate=None, module=None):
    """The built core's admission of the scene's program with its record and settings (``mode_blocks``)."""
    from core.visualizer_engine import sphere_native_schema as schema
    from rendering.native.mode import _card as card_json, _settings as settings_json, program_json, schema_table_entry
    from rendering.native.sphere_values import settings
    from rendering.quick.visualizer.native_route import _ModeContent

    core = module or _core()
    snapshot = _ADMITTED[scene]()
    card = _card(snapshot.presentation)
    values = settings(snapshot, card)
    program = sphere.program(sphere.variant_of(snapshot))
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
@pytest.mark.parametrize("scene", sorted(_ADMITTED))
def test_the_built_core_admits_each_variant_with_its_record_and_settings(qt_app, scene):
    program, blocks, _facts = _admit(scene)
    assert len(blocks) == len(program["passes"])


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout")
def test_control_a_setting_the_packs_read_and_not_delivered_is_refused(qt_app):
    def dropped(program, values):
        values.pop("soft_u_voxel_scale")
        return program, values
    with pytest.raises(ValueError, match="soft_u_voxel_scale"):
        _admit("every layer, outtake", dropped)


def test_the_committed_packs_are_what_the_texts_bake_to(monkeypatch):
    # The packs are baked from the Python programs' texts (tools/sphere_native_shaders.py --write): an edit to a text
    # without its bake is a stale pack (audit F1: the hero's derivative hoist shipped unbaked).
    pytest.importorskip("PySide6")
    from rendering.native import sphere_shaders
    from tools.sphere_native_shaders import statuses

    found = statuses(bake=False)
    assert found and all(current for _name, current, _reason in found), [f for f in found if not f[1]]
    # Control: a text whose arithmetic changed after its bake is a stale pack.
    files = sphere_shaders.shader_files()
    name = "sphere_hero.frag"
    changed = files[name].replace("max(fwidth(edgeCoordinate), 0.006)", "max(fwidth(edgeCoordinate), 0.007)")
    assert changed != files[name]
    monkeypatch.setattr(sphere_shaders, "shader_files", lambda: {**files, name: changed})
    assert statuses(bake=False, only=(name,)) == [(name, False, "stale")]
