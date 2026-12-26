"""Concrete Rain's native program (step 3b, ``Docs/Tasks/Design/Concrete_Rain.md``): the street marched once into kept images,
a band of rows a step, and its water drawn over them every frame.

The compute entries, in order: the two volumes and the noise's two tables (once), the progress, the copy a moving view is
carried over from (``concrete_past``), the band of the street and of the picture under the road, or the small pictures of
both (the eye's rays of each, what is there for both at once, the light of each; ``concrete_street.HITS_GLSL``), and what is carried
over by them, all but the first four on the record's ``street_step`` (it stands still once the street is done, and then nothing is
marched). Then the water into ``wet`` (HDR; brought to the card's size by an upscaler where one is asked for) and the lamps' sparks on it, the leaves on it and in the
air, the thick water (its pieces into a field, then its body and the falling rain over the street, into ``light``), the fine drops thrown, the splashes and the falling streaks, its glow, the picture into ``scene``, and the composite with the content's fade."""
from __future__ import annotations

from typing import Any

SCENE, LIGHT = "scene", "light"
#: The lit street before its thick water, and that water's field.
UNDER, FIELD = "under", "liquid"
#: The street with its water before anything falls or lies in it, and beside it what falling rain shows. Under an upscaler
#: (Render Method, ``variant``) it is drawn at ``SCALE`` of the card, ``UNDER`` is made of it, and ``MOTION`` is all that the
#: upscaler reads of it, written pixel by pixel whatever rate the water is shaded at: its light, its depth and how it moved.
WET, MOTION, SCALE = "wet", "motion", (2, 3)
#: The record's u32 fields: one more step; the groups of a band, the street's and the picture's under the road (``_x``: across;
#: ``_whole``: down the whole of it), and of both.
STEP, STREET_GROUPS, MIRROR_GROUPS, BOTH_GROUPS = "street_step", "street_groups", "mirror_groups", "both_groups"
#: The packs' names, in the order of ``texts``.
PACKS = ("near.comp", "far.comp", "noise.comp", "noise_deep.comp", "progress.comp", "keep.comp", "rays.comp", "rays_mirror.comp", "stuff.comp", "street.comp", "mirror.comp", "carry_mirror.comp", "carry.comp", "water.frag", "show.frag", "streaks.vert", "splashes.vert", "falling.frag", "splashes.frag",
         "pour.vert", "leaves.vert", "leaves.frag", "liquid.vert", "liquid.frag", "body.frag",
         "small.frag", "motion.frag", "lift.frag", "open.frag", "sparks.vert", "sparks.frag")
#: The packs that know no street: every street draws with the same ones.
SHARED = ("noise.comp", "noise_deep.comp", "progress.comp", "keep.comp", "carry_mirror.comp", "show.frag", "falling.frag", "splashes.frag", "motion.frag", "lift.frag", "open.frag", "sparks.frag")
#: The packs of thick water, which a street without a pipe has not.
POURING = ("pour.vert", "liquid.vert", "liquid.frag")
#: Samples a place gets.
SAMPLES = 96


def pack_names(street: str) -> tuple[str, ...]:
    """The packs ``street`` is drawn with."""
    from core.settings.concrete_rain_streets import STREETS

    return PACKS if STREETS[street].pours else tuple(name for name in PACKS if name not in POURING)


def texts(street: str = "Corner") -> dict[str, str]:
    """Every pack's source by its name, for one of the mode's streets (``core.settings.concrete_rain_streets``)."""
    from rendering.gl_programs import (
        concrete_leaves as leaves, concrete_liquid as liquid, concrete_past as past, concrete_rain as rain, concrete_sparks as sparks, concrete_splash as splash, concrete_street as corner, concrete_thrown as thrown, concrete_water as water)

    made = dict(zip(PACKS, (corner.volume_text(True), corner.volume_text(False), corner.noise_text(False), corner.noise_text(True), past.progress_text(), past.keep_text(),
                            corner.rays_text(), corner.rays_mirror_text(), corner.stuff_text(), corner.street_text(),
                            corner.mirror_text(), past.carry_mirror_text(), past.carry_text(corner.LAMPS_GLSL + corner.HUNG_GLSL), water.water_text(), water.show_text(), rain.vertex_text("streaks"),
                            rain.vertex_text("splashes"), rain.light_text(), splash.fragment_text(), thrown.vertex_text("pour"),
                            leaves.vertex_text(), leaves.fragment_text(), liquid.vertex_text(), liquid.piece_text(), liquid.surface_text(),
                            water.water_text(small=True), water.motion_text(), water.lift_text(), water.open_text(),
                            sparks.vertex_text(), sparks.fragment_text())))
    if street == "Corner":
        return made
    from rendering.gl_programs.concrete_alley import of_alley

    names = pack_names(street)
    if names != PACKS:
        made["body.frag"] = liquid.surface_text(pours=False)
    return {name: of_alley(made[name]) for name in names}


def image_sizes(size: tuple[int, int], rows: int) -> dict[str, tuple[int, int]]:
    """The kept images' sizes for a surface of ``size`` pixels, and that of one step's rays (whole groups; the street's
    ``rows`` and under them those of the picture under the road)."""
    from rendering.gl_programs.concrete_street import HITS, HITS_LAYERS

    width, height = (max(16, int(v)) for v in size)
    half = max(8, width // 2), max(8, height // 2)
    return {**{name: (width, height) for name in ("street", "skin", "reach_a", "reach_b", "left")}, "mirror": half, "left_mirror": half, HITS: (-(-width // 8) * 8, rows * 3 // 2 * HITS_LAYERS)}


#: The street and its water where VRS is on (3D Quality, ``scene3d.concrete_rain_vrs``): two pixels wide and one tall. The
#: water's glints and the rings lie along the rows, so nothing of them is lost; a rate two rows tall breaks them into steps.
WATER_SHADING_RATE = "2x1"


def band_rows(size: tuple[int, int], megapixels: float) -> int:
    """How many rows of a view of ``size`` one step marches: a whole number of sixteens (a group of the half-size picture is
    eight rows of its own), at least one, about ``megapixels`` of the view, and no more than an image holds nine times over
    (``image_sizes``)."""
    return max(16, min(int(size[1]) + 15, int(megapixels * 1e6 / max(1, int(size[0]))) + 8, 1024) // 16 * 16)


def plan_values(size: tuple[int, int], rows: int, view: int, samples: int = SAMPLES) -> dict[str, Any]:
    """The record's members that say what is marched: ``view`` a number that changes when the street must start over."""
    return {"u_street_size": [float(size[0]), float(size[1]), 0.0, 0.0],
            "u_street_plan": [float(int(view) & 0xFFFFF), float(rows), float(samples), 0.0],
            STREET_GROUPS: rows // 8, f"{STREET_GROUPS}_x": -(-size[0] // 8), f"{STREET_GROUPS}_whole": -(-size[1] // 8),
            MIRROR_GROUPS: rows // 16, f"{MIRROR_GROUPS}_x": -(-size[0] // 16), f"{MIRROR_GROUPS}_whole": -(-size[1] // 16), BOTH_GROUPS: rows // 8 + rows // 16}


def steps_wanted(size: tuple[int, int], rows: int, samples: int = SAMPLES) -> int:
    """How far ``street_step`` runs for one view: its small pictures, every band's samples, and half as many again: for the rounds
    in which late places catch up (``concrete_past.LATE``) and for records that were never drawn (a step past the end marches
    nothing)."""
    from rendering.gl_programs.concrete_past import FIRST

    return ((-(-int(size[1]) // rows) * samples + FIRST) * 3 + 1) // 2


def program(packs: dict[str, bytes], size: tuple[int, int], rows: int, upscaler: str | None = None, vrs: bool = False) -> dict:
    """The program over ``packs`` (a street's ``pack_names``: without the thick water's there is no pour and no image for it) for a surface of ``size`` pixels (later sizes: ``NativeMode.image_size``)
    that marches ``rows`` of them a step.
    ``upscaler``: "dlss" or "fsr", what brings the street and its water to the card's size (None: drawn at it). What moves by
    itself, the leaves and all that falls or is thrown, is drawn after it at the card's size either way.
    ``vrs``: the street and its water shaded ``WATER_SHADING_RATE``, at the card's size and in an upscaler's picture alike."""
    from rendering.gl_programs import concrete_leaves as leaves, concrete_liquid as liquid, concrete_past as past, concrete_rain as rain, concrete_sparks as sparks, concrete_thrown as thrown
    from rendering.gl_programs import liquid_body
    from rendering.gl_programs.concrete_street import FAR, HITS, NEAR, NOISE_DEEP, NOISE_FLAT
    from rendering.gl_programs.concrete_water import SAMPLERS
    from rendering.native.mode import (
        BloomStep, CompositeStep, ComputeBinding, ComputePass, ModePass, ModeTarget, PassGeometry, PassOutput, PassSampler,
        StorageImage, TargetAttachment, UpscaleStep)

    sizes = image_sizes(size, rows)
    images = (*(StorageImage(name, (cells[0], cells[1], 2 * cells[2]), "r16f") for name, (_at, _size, cells) in (("near", NEAR), ("far", FAR))), StorageImage("progress", (past.ROW, 1), "rgba32f"),
              StorageImage("past", (*past.PAST, 4), "rgba16f"), StorageImage("past_mirror", past.PAST_MIRROR, "rgba16f"), StorageImage("small", past.SMALL, "rgba16f"),
              StorageImage("noise", (NOISE_FLAT,) * 2, "rgba8"), StorageImage("noise_deep", (NOISE_DEEP,) * 3, "rgba8"),
              *(StorageImage(name, sizes[name], "rgba32f" if name == HITS else "r32f" if name.startswith("left") else "rgba16f") for name in sizes))
    volumes = (PassSampler("uNear", "near"), PassSampler("uFar", "far"))

    def kept(shader: str, image: str, access: str = "read_write") -> ComputeBinding:
        return ComputeBinding(shader, image, "image", access)

    falling = tuple(PassSampler(sampler, image) for sampler, image in zip(rain.SAMPLERS, ("skin", "street", "reach_a", "reach_b")))
    full = (("uStreet", "street"), ("uSkin", "skin"), ("uReachA", "reach_a"), ("uReachB", "reach_b"))
    whole = f"{STREET_GROUPS}_x"
    wet = f"{WET}.colour"
    pours = "liquid.vert" in packs
    raised, lit = [], WET            # where the leaves lie: the water's own picture, or what an upscaler made of it
    if upscaler:
        lit, own = UNDER, f"{MOTION}.colour"
        raised = [ModePass("motion", packs["motion.frag"], "replace", target=MOTION, depth_test="always", depth_write=True,
                           samplers=(PassSampler("uSkin", "skin"), PassSampler("uWet", wet), PassSampler("uStreet", "street"), PassSampler("uRain", f"{WET}.rain"))),
                  ModePass("lift", packs["lift.frag"], "replace", target=UNDER, samplers=(PassSampler("uWet", own),)),
                  UpscaleStep("upscale", own, f"{MOTION}.depth", f"{MOTION}.motion", f"{UNDER}.colour", method=upscaler, camera="motion.u_street_lens"),
                  ModePass("open", packs["open.frag"], "replace", target=UNDER, samplers=(PassSampler("uWet", own), PassSampler("uMotion", f"{MOTION}.motion")))]
    read = {"uUnder": f"{lit}.colour", "uLiquid": f"{FIELD}.field", "uRain": f"{WET}.rain", "uSkin": "skin", "uStreet": "street"}
    passes = [
        *(ComputePass(name, packs[f"{name}.comp"], over=name, trigger="once", bindings=(kept("uVolume", name, "write"),)) for name in ("near", "far", "noise", "noise_deep")),
        ComputePass("progress", packs["progress.comp"], groups=(1, 1, 1), trigger=STEP, bindings=(kept("uProgress", "progress"),)),
        ComputePass("keep", packs["keep.comp"], groups=tuple(-(-n // 8) for n in past.PAST) + (1,), trigger=STEP,
                    samplers=tuple(PassSampler(f"{name}Now", image) for name, image in (*full, ("uMirror", "mirror"))),
                    bindings=(kept("uPastKept", "past", "write"), kept("uPastMirrorKept", "past_mirror", "write"), kept("uProgress", "progress", "read"))),
        ComputePass("rays", packs["rays.comp"], groups=(whole, STREET_GROUPS, 1), trigger=STEP, samplers=(*volumes, PassSampler("uPast", "past")),
                    bindings=(kept("uHits", HITS, "write"), kept("uSkin", "skin", "read"), kept("uProgress", "progress", "read"), kept("uSmall", "small"), kept("uLeft", "left"))),
        ComputePass("rays_mirror", packs["rays_mirror.comp"], groups=(f"{MIRROR_GROUPS}_x", MIRROR_GROUPS, 1), trigger=STEP, samplers=(*volumes, PassSampler("uPastMirror", "past_mirror")),
                    bindings=(kept("uHits", HITS, "write"), kept("uProgress", "progress", "read"), kept("uLeft", "left_mirror"))),
        ComputePass("stuff", packs["stuff.comp"], groups=(whole, BOTH_GROUPS, 1), trigger=STEP, samplers=volumes, bindings=(kept("uHits", HITS),)),
        ComputePass("street", packs["street.comp"], groups=(whole, STREET_GROUPS, 1), trigger=STEP, samplers=(*volumes, PassSampler("uPast", "past")),
                    bindings=(*(kept(name, image) for name, image in full), kept("uProgress", "progress", "read"), kept("uSmall", "small"), kept("uHits", HITS, "read"))),
        ComputePass("mirror", packs["mirror.comp"], groups=(f"{MIRROR_GROUPS}_x", MIRROR_GROUPS, 1), trigger=STEP, samplers=(*volumes, PassSampler("uPastMirror", "past_mirror")),
                    bindings=(kept("uMirror", "mirror"), kept("uProgress", "progress", "read"), kept("uSmall", "small"), kept("uHits", HITS, "read"))),
        ComputePass("carry_mirror", packs["carry_mirror.comp"], groups=(f"{MIRROR_GROUPS}_x", f"{MIRROR_GROUPS}_whole", 1), trigger=STEP,
                    samplers=(PassSampler("uPastMirror", "past_mirror"), PassSampler("uSmall", "small")),
                    bindings=(kept("uMirror", "mirror", "write"), kept("uProgress", "progress", "read"))),
        ComputePass("carry", packs["carry.comp"], groups=(whole, f"{STREET_GROUPS}_whole", 1), trigger=STEP,
                    samplers=(PassSampler("uPast", "past"), PassSampler("uSmall", "small")),
                    bindings=(*(kept(name, image, "write") for name, image in full), kept("uProgress", "progress", "read"))),
        ModePass("water", packs["small.frag" if upscaler else "water.frag"], "replace", target=WET, shading_rate=WATER_SHADING_RATE if vrs else None,
                 samplers=tuple(PassSampler(name, image) for name, image in zip(SAMPLERS, ("street", "skin", "reach_a", "reach_b", "mirror", "progress", "noise", "noise_deep")))),
        ModePass("sparks", packs["sparks.frag"], "additive", target=WET, samplers=tuple(PassSampler(name, image) for name, image in zip(sparks.SAMPLERS, ("skin", "progress"))),
                 geometry=PassGeometry(packs["sparks.vert"], topology="triangle_strip", vertices=4, instances=sparks.LAMPS)),
        *raised,
        ModePass("leaves", packs["leaves.frag"], "premultiplied", target=lit, samplers=falling, outputs=() if upscaler else (PassOutput(), PassOutput(False)),
                 geometry=PassGeometry(packs["leaves.vert"], vertices=leaves.VERTICES, instances=leaves.LEAVES)),
        *((ModePass("liquid", packs["liquid.frag"], "additive", target=FIELD, samplers=falling,
                    geometry=PassGeometry(packs["liquid.vert"], topology="triangle_strip", vertices=4, instances=liquid.PIECES)),) if pours else ()),
        ModePass("body", packs["body.frag"], "replace", target=LIGHT,
                 samplers=tuple(PassSampler(name, read[name]) for name in (liquid.SURFACE_SAMPLERS if pours else liquid.DRY_SAMPLERS))),
        *(ModePass(name, packs["falling.frag"], "premultiplied", target=LIGHT, samplers=falling,
                   geometry=PassGeometry(packs[f"{name}.vert"], topology="triangle_strip", vertices=4, instances=thrown.DRAWS[name]))
          for name in thrown.DRAWS if pours),
        # clear water: it covers what is behind it and bends it, so it reads the lit street it stands before
        ModePass("splashes", packs["splashes.frag"], "premultiplied", target=LIGHT, samplers=(*falling, PassSampler("uUnder", read["uUnder"])),
                 geometry=PassGeometry(packs["splashes.vert"], topology="triangle_strip", vertices=4, instances=rain.DRAWS["splashes"])),
        ModePass("streaks", packs["falling.frag"], "additive", target=LIGHT, samplers=falling,
                 geometry=PassGeometry(packs["streaks.vert"], topology="triangle_strip", vertices=4, instances=rain.DRAWS["streaks"])),
        BloomStep("bloom", f"{LIGHT}.colour"),
        ModePass("show", packs["show.frag"], "replace", target=SCENE,
                 samplers=(PassSampler("uLight", f"{LIGHT}.colour"), PassSampler("uGlow", "bloom.glow"))),
        CompositeStep("composite", "overlay", f"{SCENE}.colour", scene_frame="oriented")]
    targets = [ModeTarget(WET, (TargetAttachment("colour", "rgba16f"), TargetAttachment("rain", "rgba16f")), scale=SCALE if upscaler else None),
               *((ModeTarget(MOTION, (TargetAttachment("motion", "rgba16f"), TargetAttachment("colour", "rgba16f")), scale=SCALE, depth=True), ModeTarget(UNDER, (TargetAttachment("colour", "rgba16f"),)))
                 if upscaler else ()),
               *((ModeTarget(FIELD, (TargetAttachment("field", liquid_body.FORMAT),)),) if pours else ()),
               ModeTarget(LIGHT, (TargetAttachment("colour", "rgba16f"),)), ModeTarget(SCENE, (TargetAttachment("colour", "rgba8"),))]
    return {"passes": passes, "targets": targets, "images": images}


__all__ = ["BOTH_GROUPS", "LIGHT", "MIRROR_GROUPS", "PACKS", "POURING", "SAMPLES", "SCENE", "SHARED", "STEP", "STREET_GROUPS", "WATER_SHADING_RATE", "band_rows", "image_sizes", "pack_names",
           "plan_values", "program", "steps_wanted", "texts"]
