"""Concrete Rain's native program (step 3b, ``Docs/Tasks/Design/Concrete_Rain.md``): the street marched once into kept images,
a band of rows a step, and its water drawn over them every frame.

The compute entries, in order: the two volumes (once), the progress, the band of the street and of the picture under the
road, all three on the record's ``street_step`` (it stands still once the street is done, and then nothing is marched). Then
the water into ``under`` (HDR) and the leaves on it and in the air, the thick water (its pieces into a field, then its body
over the street, into ``light``), the fine drops thrown, the splashes and the falling streaks, its glow, the picture into ``scene``, and the composite with the content's fade."""
from __future__ import annotations

from typing import Any

SCENE, LIGHT = "scene", "light"
#: The lit street before its thick water, and that water's field.
UNDER, FIELD = "under", "liquid"
#: The record's u32 fields: one more step; the groups of a band, the street's and the picture's under the road.
STEP, STREET_GROUPS, MIRROR_GROUPS = "street_step", "street_groups", "mirror_groups"
#: The packs' names, in the order of ``texts``.
PACKS = ("near.comp", "far.comp", "progress.comp", "street.comp", "mirror.comp", "water.frag", "show.frag", "streaks.vert", "splashes.vert", "falling.frag",
         "pour.vert", "hits.vert", "leaves.vert", "leaves.frag", "liquid.vert", "liquid.frag", "body.frag")
#: Samples a place gets.
SAMPLES = 96


def texts() -> dict[str, str]:
    """Every pack's source by its name."""
    from rendering.gl_programs import (
        concrete_leaves as leaves, concrete_liquid as liquid, concrete_rain as rain, concrete_street as street, concrete_thrown as thrown, concrete_water as water)

    return dict(zip(PACKS, (street.volume_text(True), street.volume_text(False), street.progress_text(), street.street_text(),
                            street.mirror_text(), water.water_text(), water.show_text(), rain.vertex_text("streaks"),
                            rain.vertex_text("splashes"), rain.light_text(), thrown.vertex_text("pour"), thrown.vertex_text("hits"),
                            leaves.vertex_text(), leaves.fragment_text(), liquid.vertex_text(), liquid.piece_text(), liquid.surface_text())))


def image_sizes(size: tuple[int, int]) -> dict[str, tuple[int, int]]:
    """The kept images' sizes for a surface of ``size`` pixels."""
    width, height = (max(16, int(v)) for v in size)
    return {**{name: (width, height) for name in ("street", "skin", "reach_a", "reach_b")},
            "mirror": (max(8, width // 2), max(8, height // 2))}


def band_rows(size: tuple[int, int], megapixels: float) -> int:
    """How many rows of a view of ``size`` one step marches: a whole number of sixteens (a group of the half-size picture is
    eight rows of its own), at least one, about ``megapixels`` of the view."""
    return max(16, min(int(size[1]) + 15, int(megapixels * 1e6 / max(1, int(size[0]))) + 8) // 16 * 16)


def plan_values(size: tuple[int, int], rows: int, view: int, samples: int = SAMPLES) -> dict[str, Any]:
    """The record's members that say what is marched: ``view`` a number that changes when the street must start over."""
    return {"u_street_size": [float(size[0]), float(size[1]), 0.0, 0.0],
            "u_street_plan": [float(int(view) & 0xFFFFF), float(rows), float(samples), 0.0],
            STREET_GROUPS: rows // 8, MIRROR_GROUPS: rows // 16}


def steps_wanted(size: tuple[int, int], rows: int, samples: int = SAMPLES) -> int:
    """How far ``street_step`` runs for one view: every band's samples, and half as many again for records that were never
    drawn (a step past the end marches nothing)."""
    return (-(-int(size[1]) // rows) * samples * 3 + 1) // 2


def program(packs: dict[str, bytes], size: tuple[int, int]) -> dict:
    """The program over ``packs`` (``PACKS``) for a surface of ``size`` pixels (later sizes: ``NativeMode.image_size``)."""
    from rendering.gl_programs import concrete_leaves as leaves, concrete_liquid as liquid, concrete_rain as rain, concrete_thrown as thrown
    from rendering.gl_programs import liquid_body
    from rendering.gl_programs.concrete_street import FAR, NEAR
    from rendering.gl_programs.concrete_water import SAMPLERS
    from rendering.native.mode import (
        BloomStep, CompositeStep, ComputeBinding, ComputePass, ModePass, ModeTarget, PassGeometry, PassSampler, StorageImage, TargetAttachment)

    sizes = image_sizes(size)
    images = (StorageImage("near", NEAR[2], "r16f"), StorageImage("far", FAR[2], "r16f"), StorageImage("progress", (1, 1), "rgba32f"),
              *(StorageImage(name, sizes[name], "rgba16f") for name in sizes))
    volumes = (PassSampler("uNear", "near"), PassSampler("uFar", "far"))

    def kept(shader: str, image: str, access: str = "read_write") -> ComputeBinding:
        return ComputeBinding(shader, image, "image", access)

    falling = tuple(PassSampler(sampler, image) for sampler, image in zip(rain.SAMPLERS, ("skin", "street", "reach_a", "reach_b")))
    whole = f"{STREET_GROUPS}_x"
    passes = [
        *(ComputePass(name, packs[f"{name}.comp"], over=name, trigger="once", bindings=(kept("uVolume", name, "write"),)) for name in ("near", "far")),
        ComputePass("progress", packs["progress.comp"], groups=(1, 1, 1), trigger=STEP, bindings=(kept("uProgress", "progress"),)),
        ComputePass("street", packs["street.comp"], groups=(whole, STREET_GROUPS, 1), trigger=STEP, samplers=volumes,
                    bindings=(kept("uStreet", "street"), kept("uSkin", "skin"), kept("uReachA", "reach_a"), kept("uReachB", "reach_b"),
                              kept("uProgress", "progress", "read"))),
        ComputePass("mirror", packs["mirror.comp"], groups=(f"{MIRROR_GROUPS}_x", MIRROR_GROUPS, 1), trigger=STEP, samplers=volumes,
                    bindings=(kept("uMirror", "mirror"), kept("uProgress", "progress", "read"))),
        ModePass("water", packs["water.frag"], "replace", target=UNDER,
                 samplers=tuple(PassSampler(name, image) for name, image in zip(SAMPLERS, ("street", "skin", "reach_a", "reach_b", "mirror", "progress")))),
        ModePass("leaves", packs["leaves.frag"], "premultiplied", target=UNDER, samplers=falling,
                 geometry=PassGeometry(packs["leaves.vert"], vertices=leaves.VERTICES, instances=leaves.LEAVES)),
        ModePass("liquid", packs["liquid.frag"], "additive", target=FIELD, samplers=falling,
                 geometry=PassGeometry(packs["liquid.vert"], topology="triangle_strip", vertices=4, instances=liquid.PIECES)),
        ModePass("body", packs["body.frag"], "replace", target=LIGHT,
                 samplers=tuple(PassSampler(name, image) for name, image in zip(liquid.SURFACE_SAMPLERS, (f"{UNDER}.colour", f"{FIELD}.field")))),
        *(ModePass(name, packs["falling.frag"], "premultiplied", target=LIGHT, samplers=falling,
                   geometry=PassGeometry(packs[f"{name}.vert"], topology="triangle_strip", vertices=4, instances=thrown.DRAWS[name]))
          for name in ("pour", "hits")),
        *(ModePass(name, packs["falling.frag"], "additive", target=LIGHT,
                   samplers=falling,
                   geometry=PassGeometry(packs[f"{name}.vert"], topology="triangle_strip", vertices=4, instances=rain.DRAWS[name]))
          for name in ("splashes", "streaks")),
        BloomStep("bloom", f"{LIGHT}.colour"),
        ModePass("show", packs["show.frag"], "replace", target=SCENE,
                 samplers=(PassSampler("uLight", f"{LIGHT}.colour"), PassSampler("uGlow", "bloom.glow"))),
        CompositeStep("composite", "overlay", f"{SCENE}.colour", scene_frame="oriented")]
    targets = [ModeTarget(UNDER, (TargetAttachment("colour", "rgba16f"),)), ModeTarget(FIELD, (TargetAttachment("field", liquid_body.FORMAT),)),
               ModeTarget(LIGHT, (TargetAttachment("colour", "rgba16f"),)), ModeTarget(SCENE, (TargetAttachment("colour", "rgba8"),))]
    return {"passes": passes, "targets": targets, "images": images}


__all__ = ["LIGHT", "MIRROR_GROUPS", "PACKS", "SAMPLES", "SCENE", "STEP", "STREET_GROUPS", "band_rows", "image_sizes",
           "plan_values", "program", "steps_wanted", "texts"]
