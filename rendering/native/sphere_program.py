"""Sphere's native program (Current_Plan.md N5.3, "Sphere's port"): the Python renderer's frame
(``rendering/quick/visualizer/implementations/sphere_voxel.py``, ``QuickSphereVoxelRenderer.render`` with
``_draw_scene_shadow``) as one declared program of the generic mode, drawn from its packs (``sphere_shaders``).

Into one scene target (colour and depth, cleared to 0 and 1 as ``SceneTarget.scope`` clears them; the 3D Detail tier's
samples), the voxel cube mesh drawn instanced once per shell voxel (``build_voxel_shell_instances``' 278, the mesh's
own instance stream), in the renderer's order and with its state:

1. **The shadow's soft layer** (the shadow shown and Shadow Softness above 0.001: ``sphere_values.soft_shown``), then
   its outtake draw (``soft_out``: the record's ``outtake``), then the depth cleared (``DepthClearStep``, Python's
   ``glClear(GL_DEPTH_BUFFER_BIT)``) so the expanded silhouette cannot occlude the core's.
2. **The shadow** (on, its colour's alpha and Opacity above 0: ``sphere_values.shadow_shown``), its outtake draw
   (``shadow_out``), then the depth cleared again so the silhouette cannot occlude the hero.
3. **The hero** (the lit voxels and Mirror Cubes), its outtake draw (``hero_out``, depth not written: Python's
   ``glDepthMask(GL_FALSE)`` before it).
4. **The composite** (the overlay at a fade of 1: Python's scope composites at ``overlay=1.0``, the content fade
   already per fragment: the packs read the core's ``u_fade``, the card's content fade, for ``uFade``).

Every draw is the record's ``drawn`` (the content fade above 0: the renderer draws nothing at 0) or, an outtake draw,
its ``outtake`` (0 while nothing is drawn). Every draw is depth tested ``less``, writes depth (but ``hero_out``), culls back faces with the renderer's front face
(``front_face``) and blends straight alpha over (SRC_ALPHA, ONE_MINUS_SRC_ALPHA; alpha ONE, ONE_MINUS_SRC_ALPHA: the
core's ``alpha``). The soft layer's outtake draw writes depth, as Python's does (its depth mask is still on there).

Mirror Cubes reads the wallpaper from two item textures (``backdrop``, ``backdrop_previous``: ``BackdropEnvironment``'s
two slots, the units Python binds), mipmapped, linear, clamped; both hold a 1x1 placeholder until the first wallpaper
(the fragment reads them only while ``sphere_u_mirror`` is above 0). Their sender (``resources_held``) follows the
drawn item's ``extruded_spectrum_values.Reflection``, as Extruded Spectrum's does.
"""
from __future__ import annotations

import contextlib
from typing import Any

#: The scene target and the item's mesh (the cube with the shell's instances).
SCENE, VOXEL_MESH = "scene", "voxels"
#: The item's textures by sampler (Python's units 1 and 2).
TEXTURES = {"uBackdrop": "backdrop", "uBackdropPrevious": "backdrop_previous"}
#: The placeholder both textures hold before a first wallpaper (one transparent texel).
PLACEHOLDER = (bytes(4), (1, 1))
_VARIANT_FIELDS = ("samples", "shadow", "soft", "outtake", "front_face")
#: The samples ``single_sampled`` holds (None: the tier's).
_SAMPLES_HELD: int | None = None


@contextlib.contextmanager
def single_sampled():
    """The scene target declared single-sampled for the block, whatever the 3D Detail tier asks for: rule (a) judges a
    multisampled scene by its single-sampled form (D8 point 1; the proof guide, section 3), as the Python scene target
    then takes (``owner_render_parity.single_sample_scene_targets``). The harness enters it around the native run
    alone (``owner_render_parity.native_single_sampled``); the product never does."""
    global _SAMPLES_HELD
    before = _SAMPLES_HELD
    _SAMPLES_HELD = 1
    try:
        yield
    finally:
        _SAMPLES_HELD = before


def front_face(api: str | None = None) -> str:
    """The culled passes' front face on the core's backend (decision F3, ``Native_Core_P3_Decisions.md``): Python's
    rule (``front_face_clockwise`` of the matrix as uploaded) gives counter-clockwise for Quick's item matrix on
    Vulkan and Direct3D, and clockwise on the core's OpenGL (its target's Y flip, F1, turns the winding). ``api``: the
    process's Qt Quick graphics API (``QQuickWindow.graphicsApi``) when None; the core draws on the window's."""
    if api is None:
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

        api = "opengl" if QQuickWindow.graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL else "other"
    return "cw" if api == "opengl" else "ccw"


def variant_of_values(parameters, presentation: Any, *, api: str | None = None) -> tuple:
    """The program variant of the Settings and the card: (samples, the shadow drawn, its soft layer drawn, Fade
    Incoming Blocks on (the outtake draws can happen), the front face). The samples are one while ``single_sampled``
    holds."""
    from rendering.native.sphere_values import shadow_shown, soft_shown
    from rendering.quick.visualizer.implementations.sphere_voxel import sphere_samples

    samples = sphere_samples(parameters) if _SAMPLES_HELD is None else _SAMPLES_HELD
    return (int(samples), bool(shadow_shown(presentation, parameters)), bool(soft_shown(presentation, parameters)),
            bool(parameters["sphere_fade_incoming_blocks"]), front_face(api))


def variant_of(snapshot: Any) -> tuple:
    """The program variant of the drawn snapshot (``variant_of_values``)."""
    return variant_of_values(snapshot.logical.mode_state.parameters, snapshot.presentation)


def _named(variant: tuple) -> dict[str, Any]:
    return dict(zip(_VARIANT_FIELDS, variant))


def layers(variant: tuple) -> list[str]:
    """The layers the variant draws, in the renderer's order."""
    v = _named(variant)
    return [layer for layer, drawn in (("soft", v["soft"]), ("shadow", v["shadow"]), ("hero", True)) if drawn]


def pass_names(variant: tuple) -> list[str]:
    """The variant's steps in the renderer's order (``sphere_shaders.VERTEX_PACKS``' names, the depth clears
    ``clear_<layer>``; the composite apart)."""
    v = _named(variant)
    names: list[str] = []
    for layer in layers(variant):
        names.append(layer)
        if v["outtake"]:
            names.append(f"{layer}_out")
        if layer != "hero":
            names.append(f"clear_{layer}")
    return names


def reads(variant: tuple) -> frozenset:
    """Every record field and setting the variant's passes read: the program's members, each drawn layer's own, and
    the outtake switch where its draws are declared."""
    from rendering.native.sphere_values import LAYERED_MEMBERS, block_members, layer_member_name, member_name

    read = {member_name(member) for member in block_members() if member not in LAYERED_MEMBERS}
    read |= {layer_member_name(layer, member) for layer in layers(variant) for member in LAYERED_MEMBERS}
    read.add("drawn")
    if _named(variant)["outtake"]:
        read.add("outtake")
    return frozenset(read)


def unread(variant: tuple) -> list[str]:
    """The record's fields no pass of the variant reads (the core refuses a record field nothing reads otherwise)."""
    from core.visualizer_engine.sphere_native_schema import FIELD_NAMES

    read = reads(variant)
    return [name for name in FIELD_NAMES if name not in read]


def program(variant: tuple) -> dict:
    """The program for ``variant`` (``variant_of``)."""
    from rendering.native.mode import (
        CompositeStep, DepthClearStep, ModePass, ModeTarget, PassGeometry, PassSampler, TargetAttachment)
    from rendering.native.sphere_shaders import VERTEX_PACKS, fragment_pack_name, pack, vertex_pack_name

    v = _named(variant)
    samplers = tuple(PassSampler(sampler, texture, filter="linear", wrap="clamp", mips="linear")
                     for sampler, texture in TEXTURES.items())
    passes: list = []
    for name in pass_names(variant):
        if name.startswith("clear_"):
            passes.append(DepthClearStep(name, SCENE))
            continue
        layer, render_pass = VERTEX_PACKS[name]
        geometry = PassGeometry(pack(vertex_pack_name(name)), mesh=VOXEL_MESH, vertices="mesh",
                                instance_from=VOXEL_MESH, cull="back", front_face=v["front_face"])
        passes.append(ModePass(name, pack(fragment_pack_name(layer)), "alpha",
                               samplers=samplers if layer == "hero" else (), target=SCENE, depth_test="less",
                               depth_write=name != "hero_out", geometry=geometry,
                               when="outtake" if render_pass else "drawn"))
    passes.append(CompositeStep("composite", "overlay", f"{SCENE}.colour", fade="none"))
    targets = [ModeTarget(SCENE, (TargetAttachment("colour", "rgba8"),), depth=True, samples=int(v["samples"]))]
    return {"passes": passes, "targets": targets, "streams": [], "buffers": [], "unread": unread(variant)}


# ------------------------------------------------------------------------------------------- the overflow

def overflow_frame(frame: Any) -> Any:
    """Allow Overflow (the route's ``GENERIC_MODE_OVERFLOW``): the Python renderer's scene target frame for the render
    node's ``frame`` (``QuickSphereVoxelRenderer._target_frame``: everything Sphere can draw, up to the window), or
    None where Sphere is kept to the card: the setting off (the render node's reading,
    ``requests_unclipped_renderer_overflow``), or a card that is not 3D and frameless (the descriptor's)."""
    from core.settings.visualizer_mode_registry import VisualizerShellPolicy, get_visualizer_mode_descriptor
    from rendering.quick.visualizer.implementations.sphere_voxel import QuickSphereVoxelRenderer
    from widgets.spotify_visualizer.mode_capabilities import requests_unclipped_renderer_overflow

    descriptor = get_visualizer_mode_descriptor("sphere")
    if (descriptor.presentation_policy.shell_policy != VisualizerShellPolicy.FRAMELESS
            or descriptor.geometry_kind != "freeform_3d" or not requests_unclipped_renderer_overflow(frame.snapshot)):
        return None
    return QuickSphereVoxelRenderer._target_frame(None, frame, frame.snapshot.logical.mode_state.parameters)


# ------------------------------------------------------------------------------------------- the resources

def voxel_mesh() -> tuple[bytes, Any, bytes, Any]:
    """The voxel cube (``build_voxel_cube_mesh``: 36 vertices of position and normal) with the shell's instances
    (``build_voxel_shell_instances``: centre, seed, radial polarity), and their layouts."""
    from rendering.native.mode import MeshAttribute, RecordLayout
    from rendering.quick.visualizer.implementations.sphere_voxel_geometry import (
        build_voxel_cube_mesh, build_voxel_shell_instances)

    vertices = RecordLayout(24, (MeshAttribute("aPosition", 3, 0), MeshAttribute("aNormal", 3, 12)))
    instances = RecordLayout(20, (MeshAttribute("aInstanceCenter", 3, 0), MeshAttribute("aInstanceSeed", 1, 12),
                                  MeshAttribute("aRadialPolarity", 1, 16)))
    return build_voxel_cube_mesh().tobytes(), vertices, build_voxel_shell_instances().tobytes(), instances


def resources_held(snapshot: Any, reflection: Any) -> tuple[Any, Any]:
    """The route's mesh and textures of the drawn item (``GENERIC_MODE_RESOURCES`` with the item's held history):
    (key, sender), as Extruded Spectrum's (``extruded_spectrum_program.resources_held``): the key the shown
    wallpapers' identities, the mesh sent with them (it never changes)."""
    from rendering.native.extruded_spectrum_values import backdrop_identity

    shown = reflection.shown() if reflection is not None else (None, None)
    key = tuple(None if backdrop is None else backdrop_identity(backdrop) for backdrop in shown)

    def send(item: Any) -> None:
        from rendering.native.extruded_spectrum_values import backdrop_pixels

        vertices, layout, instances, instance_layout = voxel_mesh()
        item.mesh(VOXEL_MESH, vertices, layout, instances=instances, instance_layout=instance_layout)
        for name, backdrop in zip(TEXTURES.values(), shown):
            pixels, size = PLACEHOLDER if backdrop is None else backdrop_pixels(backdrop)
            item.texture(name, pixels, size, mips=True)

    return key, send


def resources(snapshot: Any) -> tuple[Any, Any]:
    """``resources_held`` with no history (the placeholder in both textures)."""
    return resources_held(snapshot, None)


__all__ = ["PLACEHOLDER", "SCENE", "TEXTURES", "VOXEL_MESH", "front_face", "layers", "overflow_frame", "pass_names",
           "program", "reads", "resources", "resources_held", "single_sampled", "unread", "variant_of",
           "variant_of_values", "voxel_mesh"]
