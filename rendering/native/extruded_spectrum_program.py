"""Extruded Spectrum's native program (Current_Plan.md N5.3, "The port, Extruded Spectrum first"): the Python
renderer's frame (``rendering/quick/visualizer/implementations/extruded_spectrum.py``,
``QuickExtrudedSpectrumRenderer.render``) as one declared program of the generic mode, drawn from its packs
(``extruded_spectrum_shaders``).

Into one multisampled scene target (colour and depth, cleared to 0 and 1 as ``SceneTarget.scope`` clears them), the
box mesh drawn instanced once per bar (the record's ``bar_instances``, each reading its std430 row of the record's
``bars`` stream by its draw-order index), every pass skipped where the record's ``drawn`` is 0 (Python's early returns
and a frame where nothing of a bar shows), in the renderer's order and with its state:

1. **The cast shadow** (its option on, a strength above 0), each bar's strip of the floor behind it, and before it the
   reflection: the eye never goes under the floor, so what lies in it, on it and stands on it is drawn in that order and
   needs no depth. (Without a shadow the reflection keeps its place after the bars.)
2. **The bars**, one of two passes by the bar colours: ``bars_opaque`` (an opaque fill: depth tested and written) or
   ``bars_translucent`` (a translucent fill, or a transparent one with visible edges: no depth, the records'
   far-to-near order resolving overlaps); where nothing of a bar shows, a stand-in ``bars_translucent`` the record
   always skips (``declared_passes``: its run clears the target, so the composite shows nothing, as Python's does).
3. **The reflection** (Reflection above 0) and **the ghost** (Ghosting on with an alpha above 0), never writing depth,
   tested against the bars' depth after an opaque pass (``GL_LESS``: Python enables the test and never sets the
   function, so OpenGL's default holds) and untested otherwise (nothing wrote depth: every test would pass).
4. **The composite** (the overlay, the content fade applied), in the content's orientation.

Every pass blends straight alpha over (SRC_ALPHA, ONE_MINUS_SRC_ALPHA; alpha ONE, ONE_MINUS_SRC_ALPHA: the Python
render host's state, the core's ``alpha``), unculled (the host's).

Mirror Faces reads the wallpaper from two item textures (``backdrop``, ``backdrop_previous``: ``BackdropEnvironment``'s
two slots, the units Python binds), mipmapped, linear, clamped, the rows as Python uploads them; both hold a 1x1
placeholder until the first wallpaper (the fragment reads them only while ``bars_u_mirror`` is above 0). Their
sender (``resources_held``) follows the drawn item's ``extruded_spectrum_values.Reflection``.
"""
from __future__ import annotations

import contextlib
from typing import Any

#: The scene target and the item's mesh.
SCENE, BOX_MESH = "scene", "box"
#: The item's textures by sampler (Python's units 1 and 2).
TEXTURES = {"uBackdrop": "backdrop", "uBackdropPrevious": "backdrop_previous"}
#: The bars' storage block in the packs and the record's stream that fills it.
BARS = (("ExtrudedBars", "bars"),)
#: The placeholder both textures hold before a first wallpaper (one transparent texel).
PLACEHOLDER = (bytes(4), (1, 1))
_VARIANT_FIELDS = ("samples", "bars", "reflection", "ghost", "shadow")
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


def variant_of_values(parameters, count: int, fill: tuple, border: tuple) -> tuple:
    """The program variant of the Settings, the bar count and the style's colours: (samples, the bar pass
    ``"opaque"``, ``"translucent"`` or None, Reflection above 0, the ghost drawn, the cast shadow drawn). No bars: no
    pass. The samples are one while ``single_sampled`` holds."""
    from rendering.gl_programs.extruded_spectrum_options import EXTRUDED_COLOURINGS
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations.extruded_spectrum import extruded_quality, extruded_shadow

    samples, _mirror = extruded_quality(parameters)
    if _SAMPLES_HELD is not None:
        samples = _SAMPLES_HELD
    if int(count) <= 0:
        return int(samples), None, False, False, False
    colouring = EXTRUDED_COLOURINGS.index(str(parameter(parameters, "extruded_spectrum_colouring")))
    edges_visible = colouring == 1 or float(border[3]) > 0.0
    bars = "opaque" if float(fill[3]) >= 1.0 else "translucent" if float(fill[3]) > 0.0 or edges_visible else None
    ghost = (bool(parameter(parameters, "spectrum_ghosting_enabled"))
             and max(0.0, min(1.0, float(parameter(parameters, "spectrum_ghost_alpha")))) > 0.0)
    reflection = float(parameter(parameters, "extruded_spectrum_reflection")) > 0.0
    shadow = bars is not None and extruded_shadow(parameters)[1] > 0.0          # what does not show casts none
    return int(samples), bars, bool(reflection), bool(ghost), bool(shadow)


def variant_of(snapshot: Any) -> tuple:
    """The program variant of the drawn snapshot (``variant_of_values``)."""
    from rendering.native.extruded_spectrum_values import _count, style_colours

    logical = snapshot.logical
    fill, border = style_colours(logical)
    return variant_of_values(logical.mode_state.parameters, _count(logical), fill, border)


def _named(variant: tuple) -> dict[str, Any]:
    return dict(zip(_VARIANT_FIELDS, variant))


def pass_names(variant: tuple) -> list[str]:
    """The variant's passes in the renderer's order (``extruded_spectrum_shaders.PASSES``' names)."""
    v = _named(variant)
    names = [f"bars_{v['bars']}"] if v["bars"] else []
    if v["shadow"]:
        names = (["reflection"] if v["reflection"] else []) + ["shadow"] + names
    elif v["reflection"]:
        names.append("reflection")
    if v["ghost"]:
        names.append("ghost")
    return names


def declared_passes(variant: tuple) -> list[str]:
    """The passes the variant's program declares: ``pass_names``, or where nothing of a bar shows a stand-in
    ``bars_translucent`` the record always skips (``drawn`` is 0 there). A skipped draw still begins its run, so the
    scene target is cleared and the composite shows it transparent, as Python's empty scope does (the core refuses a
    composite of a target no pass of the frame drew)."""
    return pass_names(variant) or ["bars_translucent"]


def reads(variant: tuple) -> frozenset:
    """Every record field and setting the variant's passes read: the block's members (one block for every pass), the
    bars' stream, the instances and the skip."""
    from rendering.native.extruded_spectrum_values import block_members, member_name

    return frozenset({member_name(member) for member in block_members()}
                     | {"bars", "bars_floats", "bar_instances", "drawn"})


def unread(variant: tuple) -> list[str]:
    """The record's fields no pass of the variant reads (the core refuses a record field nothing reads otherwise)."""
    from core.visualizer_engine.extruded_spectrum_native_schema import FIELD_NAMES

    read = reads(variant)
    return [name for name in FIELD_NAMES if name not in read]


def program(variant: tuple) -> dict:
    """The program for ``variant`` (``variant_of``)."""
    from rendering.native.extruded_spectrum_shaders import fragment_pack_name, pack, vertex_pack_name
    from rendering.native.mode import (
        CompositeStep, ModePass, ModeStream, ModeTarget, PassGeometry, PassSampler, TargetAttachment)

    names = declared_passes(variant)
    opaque = "bars_opaque" in names
    samplers = tuple(PassSampler(sampler, texture, filter="linear", wrap="clamp", mips="linear")
                     for sampler, texture in TEXTURES.items())

    def drawn(name: str) -> ModePass:
        if name == "bars_opaque":
            depth, write = "less", True
        elif name in ("bars_translucent", "shadow") or name == "reflection" and "shadow" in names:
            depth, write = None, False           # the floor, and what is seen in it, lie under all that stands on it
        else:                                    # after the bars: tested against an opaque pass's depth, never written
            depth, write = ("less" if opaque else None), False
        geometry = PassGeometry(pack(vertex_pack_name(name)), mesh=BOX_MESH, vertices="mesh",
                                instances="bar_instances", storage=BARS)
        return ModePass(name, pack(fragment_pack_name(name)), "alpha",
                        samplers=samplers, target=SCENE,
                        depth_test=depth, depth_write=write, geometry=geometry, when="drawn")

    passes: list = [drawn(name) for name in names]
    passes.append(CompositeStep("composite", "overlay", f"{SCENE}.colour", scene_frame="oriented"))
    targets = [ModeTarget(SCENE, (TargetAttachment("colour", "rgba8"),), depth=True,
                          samples=int(_named(variant)["samples"]))]
    streams = [ModeStream("bars", "bars", "storage", used="bars_floats")]
    return {"passes": passes, "targets": targets, "streams": streams, "buffers": [], "unread": unread(variant)}


# ------------------------------------------------------------------------------------------- the overflow

#: The route's fit memo (``extruded_fit_memo``): recomputed only when the view or the card's shape changes.
_REACH_FIT = None


def overflow_frame(frame: Any) -> Any:
    """Allow Overflow (the route's ``GENERIC_MODE_OVERFLOW``): the scene target frame for the route's ``frame``
    (``extruded_target_frame`` of the oriented frame: everything the bars can draw for the view, up to the window, in
    ``REACH_STEP`` steps), or None where the bars are kept to the card: the setting off
    (``requests_unclipped_renderer_overflow``), or a card that is not 3D and frameless (the descriptor's)."""
    from core.settings.visualizer_mode_registry import VisualizerShellPolicy, get_visualizer_mode_descriptor
    from rendering.quick.scene3d.frame import orient_visualizer_scene_frame
    from rendering.quick.visualizer.implementations.extruded_spectrum import (
        extruded_fit_memo, extruded_scene, extruded_target_frame)
    from widgets.spotify_visualizer.mode_capabilities import requests_unclipped_renderer_overflow

    global _REACH_FIT
    descriptor = get_visualizer_mode_descriptor("extruded_spectrum")
    if (descriptor.presentation_policy.shell_policy != VisualizerShellPolicy.FRAMELESS
            or descriptor.geometry_kind != "freeform_3d" or not requests_unclipped_renderer_overflow(frame.snapshot)):
        return None
    if _REACH_FIT is None:
        _REACH_FIT = extruded_fit_memo()
    oriented = orient_visualizer_scene_frame(frame)
    return extruded_target_frame(oriented, extruded_scene(oriented, _REACH_FIT))


# ------------------------------------------------------------------------------------------- the resources

def box_mesh() -> tuple[bytes, Any]:
    """The unit box (``SCENE3D_BOX_VERTICES``: 36 vertices of position and outward normal) and its layout."""
    from array import array

    from rendering.gl_programs.scene3d import SCENE3D_BOX_VERTICES
    from rendering.native.mode import MeshAttribute, RecordLayout

    return (array("f", SCENE3D_BOX_VERTICES).tobytes(),
            RecordLayout(24, (MeshAttribute("aPosition", 3, 0), MeshAttribute("aNormal", 3, 12))))


def resources_held(snapshot: Any, reflection: Any) -> tuple[Any, Any]:
    """The route's mesh and textures of the drawn item (``GENERIC_MODE_RESOURCES`` with the item's held history):
    (key, sender). The key is the shown wallpapers' identities, so a new wallpaper (or its crossfade's end) sends the
    textures again and nothing else does; the box goes with them (36 vertices). The key is cheap (the route asks for it
    every update): the pixels are read only when the sender runs, from the wallpapers shown when the key was taken.

    The route asks again after it encodes the record that steps ``reflection``, in the same sync, so the textures always
    hold the wallpapers that record shows (a wallpaper change mid-crossfade included: checkpoint audit 14 F2)."""
    from rendering.native.extruded_spectrum_values import backdrop_identity

    shown = reflection.shown() if reflection is not None else (None, None)
    key = tuple(None if backdrop is None else backdrop_identity(backdrop) for backdrop in shown)

    def send(item: Any) -> None:
        from rendering.native.extruded_spectrum_values import backdrop_pixels

        vertices, layout = box_mesh()
        item.mesh(BOX_MESH, vertices, layout)
        for name, backdrop in zip(TEXTURES.values(), shown):
            pixels, size = PLACEHOLDER if backdrop is None else backdrop_pixels(backdrop)
            item.texture(name, pixels, size, mips=True)

    return key, send


def resources(snapshot: Any) -> tuple[Any, Any]:
    """``resources_held`` with no history (the placeholder in both textures)."""
    return resources_held(snapshot, None)


__all__ = ["BARS", "BOX_MESH", "PLACEHOLDER", "SCENE", "TEXTURES", "box_mesh", "declared_passes", "overflow_frame",
           "pass_names", "program", "reads",
           "resources", "resources_held", "unread", "variant_of", "variant_of_values"]
