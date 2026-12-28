"""Extruded Bubble's native program (N5.6): the Python renderer's frame
(``rendering/quick/visualizer/implementations/extruded_bubble.py``, ``QuickExtrudedBubbleRenderer.render``) as one
declared program of the generic mode, drawn from its packs (``extruded_bubble_shaders``, ``extruded_bubble_drift``).

In the renderer's order:

1. **Drift.** Each family's three entries (``extruded_bubble_drift``: the rebase's old steps, the main dispatch, the
   header mark) on the record's trigger ``drift_last_step``, into the one output the beads and specks read
   (``drift_out``, every family at its own offset). The renderer's warm-up pair check is a diagnostic with no drawn
   effect (it only logs whether the device keeps the pair arithmetic exact) and stays out of the product program.
2. **Probe.** Each cube face: the water and light (``probe_backdrop``), then the glints added (``proxies``, while the
   record has any), then the core's prefilter (``probe.py``'s cone chain). The cube has no depth: the Python face's
   depth test only orders the glints against the backdrop's far plane (NDC 0.9999), which the glints always pass.
3. **Shafts.** The half-resolution march into ``shafts_a``, the separable blur through ``shafts_b`` back into it.
4. **Scene.** The backdrop (emission added) and the specks (light added, while the record has any), the background
   capture, the transparent glass (shells, clusters, beads with snow and fizz, the wake trails) resolved onto the
   scene, the near layer's bubbles defocused onto it (while the record has a shell or a cluster), the bloom of the
   emission, what the glass covers of it dimmed (``_glow_files``), and the overlay composite with the glow, tone mapped
   at the scene's exposure, in the content's orientation with OpenGL's rows (every pass draws the Python text's own clip
   space, as Waveform's).

Every count is the record's (a pass with no instances draws nothing, Python's ``if count:``); the explicit sizes
(the cube's face, the shafts' half resolution) are ``target_sizes``'.
"""
from __future__ import annotations

from typing import Any

#: The targets.
PROBE, SHAFTS_A, SHAFTS_B, SCENE, GLASS, NEAR = "probe", "shafts_a", "shafts_b", "scene", "glass", "near"
FRAME_EDGE = "frame_edge"                                    # the broad light a view that leaves the frame sees
GLOW = "glow"                                                # the scene's glow, as the glass before it leaves it
#: The storage the drift entries write and the draws read: its one output.
DRIFT_OUT = "drift_out"
#: The record's instance streams: (stream, its count field, its layout's attributes as (name, components)).
INSTANCE_STREAMS = {
    "shells": (("aSphere", 4), ("aExtra", 2), ("aOpacity", 1), ("aLensRadius", 1)),
    "clusters": (("aS0", 4), ("aS1", 4), ("aS2", 4), ("aInfo", 4), ("aAlphas", 3), ("aLensRadii", 3)),
    "proxies": (("aPoint", 4), ("aLook", 4)),
}
#: What their rows have at the end where frost is drawn (``extruded_bubble_scene.SHELL_ICE``, ``CLUSTER_ICE``).
ICE_COLUMNS = {"shells": (("aAway", 4),), "clusters": (("aAway0", 4), ("aAway1", 4), ("aAway2", 4), ("aJoins", 3))}
#: The record's storage streams (bound by block name).
STORAGE_STREAMS = ("wakes", "drift_steps")
#: Each drift family's geometry family id in the D3 key (``DriftRecordProjector``: ``FAMILIES``' order).
_CLOUD_GROUP = 256


def used_field(stream: str) -> str:
    """The record field holding a stream's used floats."""
    return f"{stream}_floats"


def _layout(stream: str, frosted: bool = False):
    from rendering.native.mode import MeshAttribute, RecordLayout

    attributes, offset = [], 0
    for name, components in INSTANCE_STREAMS[stream] + (ICE_COLUMNS.get(stream, ()) if frosted else ()):
        attributes.append(MeshAttribute(name, components, offset))
        offset += 4 * components
    return RecordLayout(offset, tuple(attributes))


def buffer_bytes() -> dict[str, int]:
    """Each drift storage buffer's bytes at its family's canonical maximum (``frame_capacity``: the arena's own
    maxima, which no capacity passes), so no buffer is resized under a dispatch: every family's state and auxiliary
    rows (``DriftSolver._allocate``) and the output at its largest layout (``DriftSolver._relayout``)."""
    from core.constants.extruded_bubble_world import SNOW_FULL, SPECKS_FULL
    from widgets.spotify_visualizer.extruded_bubble_material_paths import CHAIN_PATHS, PATH_NODES

    capacity = {"chains": CHAIN_PATHS, "snow": SNOW_FULL, "specks": SPECKS_FULL}
    sizes = {"chains_state": 16 * CHAIN_PATHS * PATH_NODES, "chains_aux": 16 * CHAIN_PATHS}
    for family in ("snow", "specks"):
        sizes[f"{family}_state"] = sizes[f"{family}_aux"] = 16 * capacity[family]
    total = CHAIN_PATHS * PATH_NODES + SNOW_FULL + SPECKS_FULL
    sizes[DRIFT_OUT] = 16 * max(256, 1 << (total - 1).bit_length())
    for family in ("chains", "snow", "specks"):
        sizes[f"{family}_header"] = 32
    return sizes


def _drift_passes(pack) -> tuple[list, list]:
    """The drift entries and their buffers (``extruded_bubble_drift``)."""
    from rendering.native.mode import ComputeBinding, ComputePass, GeometryBuffer, StorageBuffer
    from widgets.spotify_visualizer.extruded_bubble_drift_log import FAMILIES

    sizes = buffer_bytes()
    buffers = [StorageBuffer(name, size) for name, size in sizes.items()]
    passes = []
    for family_id, family in enumerate(FAMILIES):
        buffers.append(GeometryBuffer(f"{family}_geometry", family_id, f"{family}_geometry_key"))
        chains = family == "chains"
        state, aux = ("Knots", "Paths") if chains else ("Motes", "Bases")
        groups = (f"{family}_groups", 1, 1)

        def entry(suffix, geometry, old_geometry):
            return ComputePass(
                f"drift_{family}{suffix}", pack(f"eb_drift_{family}{suffix}.comp"), groups=groups,
                trigger="drift_last_step",
                bindings=(ComputeBinding("DriftSteps", "drift_steps", "stream"),
                          ComputeBinding("Geometry", geometry),
                          ComputeBinding("OldGeometry", old_geometry),
                          ComputeBinding(state, f"{family}_state", access="read_write"),
                          ComputeBinding(aux, f"{family}_aux", access="read_write"),
                          ComputeBinding("Out", DRIFT_OUT, access="write"),
                          ComputeBinding("DriftHeader", f"{family}_header")))

        current, previous = f"{family}_geometry", f"{family}_geometry@previous"
        # The rebase's old steps run on the old rows (the previous key's); its OldGeometry is unread there
        # (``uRebase`` 0), bound to the current rows so the entry is held while either key is not resident.
        passes += [entry("_before", previous, current), entry("", current, previous),
                   ComputePass(f"drift_{family}_mark", pack(f"eb_drift_{family}_mark.comp"), groups=(1, 1, 1),
                               trigger="drift_last_step",
                               bindings=(ComputeBinding("DriftSteps", "drift_steps", "stream"),
                                         ComputeBinding("Geometry", current),
                                         ComputeBinding("DriftHeader", f"{family}_header", access="read_write")))]
    return passes, buffers


def habitat_fields() -> list[str]:
    """The record's fields the Kelp Habitat alone reads: the program without it reads none of them."""
    from rendering.native.extruded_bubble_shaders import HABITAT
    from rendering.native.extruded_bubble_values import state_fields

    return [name for name, program, _member in state_fields() if program == HABITAT] + ["kelp_layout"]


def lantern_fields() -> list[str]:
    """The record's fields Abyssal Lanterns alone read: the program without them reads none of them."""
    from rendering.native.extruded_bubble_values import LANTERN_FIELDS

    return [*LANTERN_FIELDS, "lantern_glass", used_field("lantern_glass")]


def ice_fields() -> list[str]:
    """The record's fields the ice alone reads: the program without it reads none of them."""
    from rendering.native.extruded_bubble_values import ICE_FIELDS

    return [*ICE_FIELDS, "frost_step", "ice_wakes", used_field("ice_wakes"), "ice_wake_grains", "ice_course", used_field("ice_course")]


def _unread_ice(frost: bool, sheet: bool, lumps: bool, dust: bool) -> list[str]:
    """Those of them no part of the ice that is drawn reads."""
    read = ({"ice_now"} if frost or sheet or lumps or dust else set()) | ({"frost_step"} if frost or sheet else set())
    read |= ({"ice_drift"} if sheet or lumps or dust else set()) | ({"ice_wakes", used_field("ice_wakes"), "ice_wake_grains"} if dust else set())
    read |= {"ice_course", used_field("ice_course")} if lumps or dust else set()
    return [name for name in ice_fields() if name not in read]


def _frost(pack) -> tuple[list, list, list, tuple]:
    """Shell frost (``rendering.gl_programs.extruded_bubble_frost``): the entries that grow it and lay out its maps, in this
    order, each a part at the record's step (``FROST_WORK``) and none after the last; their buffers and images, and what the
    frosted glass reads the maps by."""
    from rendering.gl_programs import extruded_bubble_frost as frost
    from rendering.native.mode import ComputeBinding, ComputePass, PassSampler, StorageBuffer, StorageImage

    def entry(name, *bindings, over=None, groups=None):
        return ComputePass(name, pack(f"eb_{name}.comp"), over=over, groups=groups, trigger="frost_step",
                           bindings=tuple(ComputeBinding(*binding) for binding in bindings))

    def part(name, side):
        """The groups of one part of a square: a band of it."""
        return (side // 8, side // 8 // frost.FROST_WORK[name][1], 1)

    twigs, landed = ("FrostTwigs", "frost_twigs", "buffer"), ("FrostPhotons", "frost_photons", "buffer")
    entries = [entry(f"frost_grow_{level}", (*twigs, "read_write"), groups=(cells // 8, cells // 8, 1)) for level, cells in enumerate(frost.LEVELS)]
    entries += [entry("frost_map", (*twigs, "read"), ("uFrostMapOut", "frost_map", "image", "write"), ("uFrostGapsOut", "frost_gaps", "image", "write"),
                      groups=part("frost_map", frost.MAP_SIDE)),
                entry("frost_copies", ("uFrostMapIn", "frost_map", "image", "read"), ("uFrostSmallOut", "frost_small", "image", "write"),
                      ("uFrostGapsIn", "frost_gaps", "image", "read"), ("uFrostGapsSmallOut", "frost_gaps_small", "image", "write"), over="frost_small"),
                entry("frost_plates", ("uFrostPlatesOut", "frost_plates", "image", "write"), groups=part("frost_plates", frost.PLATES_SIDE)),
                entry("frost_photons", (*landed, "read_write"), groups=part("frost_photons", frost.PHOTONS)),
                entry("frost_light", (*landed, "read"), ("uFrostLightOut", "frost_light", "image", "write"), over="frost_light"),
                entry("frost_light_copy", ("uFrostLightIn", "frost_light", "image", "read"), ("uFrostLightMidOut", "frost_light_mid", "image", "write"), over="frost_light_mid")]
    return (entries, [StorageBuffer(name, size) for name, size in frost.FROST_BUFFERS.items()],
            [StorageImage(name, size, texels) for name, (size, texels) in frost.FROST_IMAGES.items()],
            tuple(PassSampler(sampler, name, filter="linear", wrap="repeat" if name in frost.FROST_REPEATS else "clamp")
                  for name, (sampler, _at) in frost.FROST_SAMPLERS.items()))


def _sheet(pack) -> tuple:
    """The ice sheet (``rendering.gl_programs.extruded_bubble_ice_sheet``): the entries that lay out its map and then the
    light that comes through it, a part a step with the frost's; their images; and what every water text with the sheet reads them by."""
    from rendering.gl_programs import extruded_bubble_ice_sheet as sheet
    from rendering.native.mode import ComputeBinding, ComputePass, PassSampler, StorageImage

    (name, size, texels), (light, light_size, light_texels) = sheet.SHEET_IMAGE, sheet.LIGHT_IMAGE
    entries = [ComputePass("sheet_map", pack("eb_sheet_map.comp"), groups=(size[0] // 8, size[1] // 8 // sheet.SHEET_PARTS, 1), trigger="frost_step",
                           bindings=(ComputeBinding("uSheetOut", name, "image", "write"),)),
               ComputePass("sheet_light", pack("eb_sheet_light.comp"), groups=(light_size[0] // 8, light_size[1] // 8 // sheet.LIGHT_PARTS, 1), trigger="frost_step",
                           bindings=(ComputeBinding("uSheetIn", name, "image", "read"), ComputeBinding("uSheetLightOut", light, "image", "write")))]
    return (entries, [StorageImage(name, size, texels), StorageImage(light, light_size, light_texels)],
            tuple(PassSampler(sampler, image, filter="linear", wrap="repeat") for sampler, image in ((sheet.SHEET_SAMPLER, name), (sheet.LIGHT_SAMPLER, light))))


#: What Drift has done to all that is never stored of the drifting ice, its trails and the finest bubbles (``DriftCourse``).
_COURSE = ("EbIceCourse", "ice_course")


def _lumps(pack, body, light, shafts):
    """The drifting ice (``rendering.gl_programs.extruded_bubble_ice_lumps``): the lumps, into the scene after the water."""
    from rendering.gl_programs.extruded_bubble_ice_lumps import LUMP_VERTICES
    from widgets.spotify_visualizer.extruded_bubble_ice_lumps import LUMPS
    from rendering.native.mode import ModePass, PassGeometry, PassOutput

    return ModePass("ice_lumps", pack("eb_lumps.frag"), "replace", target=SCENE, samplers=(shafts,),
                    outputs=(PassOutput(True, body), PassOutput(True, light)), depth_test="less", depth_write=True,
                    geometry=PassGeometry(pack("eb_lumps.vert"), vertices=LUMP_VERTICES, instances=LUMPS, storage=(_COURSE,)))


def _troughs(pack) -> tuple:
    """The water the lumps move: a trough behind each, that bends the water, its rays and its surface. It reads a copy of them
    alone, taken before any lump or dust is drawn, so it never shows either a second time."""
    from rendering.gl_programs.extruded_bubble_ice_lumps import TROUGH_PIECES
    from widgets.spotify_visualizer.extruded_bubble_ice_lumps import LUMPS
    from rendering.native.mode import CapturePass, ModePass, PassGeometry, PassOutput, PassSampler

    return (CapturePass("ice_water", SCENE),
            ModePass("ice_troughs", pack("eb_lump_trough.frag"), "premultiplied", target=SCENE, samplers=(PassSampler("uBackground", f"{SCENE}.capture_colour", filter="linear"),),
                     outputs=(PassOutput(True, "premultiplied"), PassOutput(False)), depth_test="less",
                     geometry=PassGeometry(pack("eb_lump_trough.vert"), topology="triangle_strip", vertices=2 * (TROUGH_PIECES + 1), instances=LUMPS, storage=(_COURSE,))))


def _ice_dust(pack, light, card: str, lumps: bool, solid: bool) -> tuple:
    """The trails of dust and tiny bubbles in the water behind each lump and each bubble, on the card with the other specks."""
    from rendering.gl_programs.extruded_bubble_ice_lumps import DUST_INSTANCES
    from rendering.native.mode import ModePass, PassGeometry, PassOutput

    def trail(name, vertex, instances, storage=()):
        return ModePass(name, pack("eb_ice_dust.frag"), light, target=card, outputs=(PassOutput(True, light), PassOutput(True, light)),
                        depth_test="less" if solid else None,
                        geometry=PassGeometry(pack(vertex), topology="triangle_strip", vertices=4, instances=instances, storage=(_COURSE, *storage)))

    return [*([trail("ice_dust", "eb_lump_dust.vert", DUST_INSTANCES)] if lumps else []),
             trail("ice_wakes", "eb_ice_wakes.vert", "ice_wake_grains", (("EbIceWakes", "ice_wakes"),))]


def _lanterns(pack, light, card: str, habitat: bool) -> tuple:
    """Abyssal Lanterns (``rendering.gl_programs.extruded_bubble_lanterns``): the entry that places every link from the
    clock, round the bubbles large enough to stand in their way; the two draws, what stands behind
    glass (before the glass takes its picture of the scene) and the rest (over it), both on the card, so an upscaler has
    no motion to be told; the buffer; the stream the entry reads; and the storage every lit program binds."""
    from rendering.gl_programs import extruded_bubble_habitat as kelp, extruded_bubble_lanterns as lanterns
    from rendering.native.mode import (
        ComputeBinding, ComputePass, ModePass, ModeStream, PassGeometry, PassOutput, StorageBuffer)

    storage = (("EbLanternRows", lanterns.BUFFER),)
    entry = ComputePass("lanterns_place", pack("eb_lanterns_ground.comp" if habitat else "eb_lanterns.comp"), groups=(lanterns.COLONIES, lanterns.LINKS // lanterns.GROUP, 1),
                        bindings=(ComputeBinding("EbLanternRows", lanterns.BUFFER, access="write"),
                                  ComputeBinding("EbLanternGlass", "lantern_glass", "stream"),
                                  *([ComputeBinding("EbKelpGround", kelp.GROUND)] if habitat else [])))

    def draw(name):
        return ModePass(name, pack("eb_lanterns.frag"), light, target=card, outputs=(PassOutput(True, light), PassOutput(True, light)),
                        depth_test="less" if habitat else None,
                        geometry=PassGeometry(pack("eb_lanterns.vert"), topology="triangle_strip", vertices=4,
                                              instances="lantern_links", storage=storage))

    streams = [ModeStream("lantern_glass", "lantern_glass", "storage", used=used_field("lantern_glass"))]
    return entry, draw("lanterns_behind"), draw("lanterns_front"), StorageBuffer(lanterns.BUFFER, lanterns.BUFFER_BYTES), streams, storage


def _habitat(pack, replace, shafts, rate, shelf=None, lit: tuple = ()) -> tuple:
    """The Kelp Habitat (``rendering.gl_programs.extruded_bubble_habitat``): its two compute entries on the record's
    ``kelp_layout``, its three draws into the scene (before the water, which is then drawn where they left room), what
    the lens blurs of it (its geometry and samplers), its buffers, the light grid's image and the sampler every reader
    of it takes. ``shelf`` (``core.extruded_shelf.shelf_shadow``): the ground a sunlit ledge, the draws from its
    packs, the fronds cast into the depth map first and read from it by the ledge and the kelp alike, so it has no
    light grid and, its stand withering near the eye, nothing the lens blurs. ``lit``: the lanterns' storage, while
    their light falls on the rock and the kelp (packs of their own)."""
    from dataclasses import replace as replace_geometry

    from rendering.gl_programs import extruded_bubble_habitat as kelp, extruded_bubble_relief as relief
    from rendering.native.mode import (
        BlendState, ComputeBinding, ComputePass, ModePass, PassGeometry, PassOutput, PassSampler, StorageBuffer,
        StorageImage,
    )

    nodes = tuple(-(-count // 8) for count in kelp.GROUND_NODES)
    kind, grid = ("kelp", True) if shelf is None else ("shelf", False)
    entries = [ComputePass("kelp_ground", pack(f"eb_{kind}_ground.comp"), groups=(*nodes, 1), trigger="kelp_layout",
                           bindings=(ComputeBinding("EbKelpGround", kelp.GROUND, access="write"),)),
               ComputePass("kelp_plants", pack(f"eb_{kind}_plants.comp"),
                           groups=(-(-(kelp.STEMS + kelp.TUFTS) // 64), 1, 1), trigger="kelp_layout",
                           bindings=(ComputeBinding("EbKelpPlants", kelp.PLANTS, access="write"),))]
    if grid:
        # The light grid, made again with each record from the plants as they bend; and the order they are drawn in.
        entries += [
               ComputePass("kelp_shade_count", pack("eb_kelp_shade_count.comp"), groups=kelp.shade_groups()["count"],
                           bindings=(ComputeBinding("EbKelpPlants", kelp.PLANTS, access="read_write"),
                                     ComputeBinding("EbKelpShadeCount", kelp.SHADE_COUNT, access="read_write"))),
               ComputePass("kelp_shade_sweep", pack("eb_kelp_shade_sweep.comp"), groups=kelp.shade_groups()["sweep"],
                           bindings=(ComputeBinding("EbKelpShadeCount", kelp.SHADE_COUNT, access="read_write"),
                                     ComputeBinding("EbKelpGround", kelp.GROUND),
                                     ComputeBinding("uKelpShadeOut", kelp.SHADE, "image", "write")))]
    # The stone's and the blade's fine relief, each tile and its smaller copies, worked out when the habitat settles.
    entries.append(ComputePass("kelp_relief", pack(f"eb_{kind}_relief.comp"), over=relief.RELIEF_COPIES[0][0], trigger="kelp_layout",
                               bindings=tuple(ComputeBinding(f"uReliefOut{i}", copy[0], "image", "write")
                                              for i, copy in enumerate(relief.RELIEF_COPIES))))
    shade = (PassSampler("uKelpShade", kelp.SHADE, filter="linear", wrap="clamp"),) if grid else ()
    tiles = {tile: tuple(PassSampler(sampler, name, filter="linear", wrap=wrap) for name, sampler, *_size in copies)
             for tile, copies, wrap in (("stone", relief.STONE, "repeat"), ("blade", relief.BLADE, "clamp"))}
    read = {"leaf": tiles["blade"], "stem": tiles["stone"], "rock": tiles["stone"]}
    packs = {name: f"eb_{kind}_{name}" for name in read}
    cast: list = []
    own_buffers: dict[str, int] = {}
    leaf_vertices = kelp.leaf_vertices()
    glow = "_lanterns" if lit else ""
    own = ("" if shelf is None else f"_{shelf}") + glow      # the shelf's draws, with its shadow or without
    if shelf is not None:
        from rendering.gl_programs.extruded_bubble_shelf import blade_vertices
        from rendering.native.extruded_bubble_shelf import (
            cast_passes, map_samplers, net_passes, slab_buffers, slab_entry, slab_geometry)

        entries.append(slab_entry(pack))
        cast = [*cast_passes(pack, shelf), *net_passes(pack)]
        own_buffers = slab_buffers()
        leaf_vertices = blade_vertices()
        read = {name: (*tiles_, *map_samplers(shelf, name)) for name, tiles_ in read.items()}

    dark = BlendState(("add", "zero", "zero"), ("add", "zero", "one"))     # none of it glows; the glow's alpha kept at 1

    def draw(name, geometry, as_=None):
        return ModePass(f"kelp_{as_ or name}", pack(f"{packs[name]}{own}.frag"), "replace", target=SCENE, samplers=(shafts, *shade, *read[name]),
                        outputs=(PassOutput(True, replace), PassOutput(True, dark)), depth_test="less",
                        depth_write=True, geometry=geometry, shading_rate=rate(f"kelp_{name}") if shelf is None else None)

    def strip(name, vertices, instances, block, buffer, cull="none"):
        return PassGeometry(pack(f"{packs[name]}{glow}.vert"), topology="triangle_strip", vertices=vertices,
                            instances=instances, storage=((block, buffer), *lit), cull=cull)

    # Front to back, as near as whole kinds can be: what a leaf covers is never shaded.
    draws = [*cast,
             draw("leaf", strip("leaf", leaf_vertices, "kelp_leaves", "EbKelpPlants", kelp.PLANTS)),
             draw("stem", strip("stem", kelp.stem_vertices(), "kelp_stems", "EbKelpPlants", kelp.PLANTS)),
             draw("rock", strip("rock", kelp.ground_vertices(), kelp.ground_rows(), "EbKelpGround", kelp.GROUND,
                               cull="back"))]
    if shelf is not None:                                    # the broken front, before the ground it stands before
        slab = slab_geometry(pack, f"eb_shelf_slab{glow}.vert")
        draws.insert(-1, draw("rock", replace_geometry(slab, storage=(*slab.storage, *lit)), "slab"))
    # What the lens blurs, for the glass's own target: it reads what the leaves and the stalks read.
    near = (PassGeometry(pack("eb_kelp_near.vert"), topology="triangle_strip", vertices=kelp.near_vertices(),
                         instances="kelp_near_strips", storage=(("EbKelpPlants", kelp.PLANTS),)),
            (shafts, *shade, *tiles["stone"], *tiles["blade"])) if shelf is None else None
    buffers = [StorageBuffer(name, size) for name, size in {**kelp.buffer_bytes(), **own_buffers}.items() if grid or name != kelp.SHADE_COUNT]
    return (entries, draws, near, buffers,
            [*((StorageImage(kelp.SHADE, kelp.SHADE_SIZE, "r16f"),) if grid else ()),
             *(StorageImage(name, size, relief.RELIEF_FORMAT) for name, size in relief.RELIEF_IMAGES.items())], shade)


#: Box 2.3: the passes the 3D Quality VRS toggle shades coarsely (``scene3d.extruded_bubble_vrs``): the light shafts
#: (blurred after) in 2x2 blocks, the backdrop (its surface ripples run along the rows) and the rock two pixels wide.
#: The glass stays at full rate: at 2x1 its rims, drawn by the shell shader, stepped at 3x (18 Dec). So does the sunlit
#: shelf's rock, whose shadows have edges a pixel wide.
SHADING_RATES = {"shafts": "2x2", "backdrop": "2x1", "kelp_rock": "2x1"}


def program(variant: tuple) -> dict:
    """The program for ``variant`` (``variant_of``: the scene's samples, the Kelp Habitat drawn, the bubbles clear;
    "lanterns" while Abyssal Lanterns swim there, "soft_tails" while bubbles have those, a trailing True while VRS is on, a trailing "upscale" while the
    whole-scene upscale is on, and "fsr" after it while FSR draws it, not DLSS)."""
    from rendering.gl_programs.extruded_bubble_program import TRAIL_SEGMENTS
    from rendering.gl_programs.extruded_bubble_shade_glsl import EB_FRAME_EDGE_SIZE
    from rendering.native.extruded_bubble_shaders import PROBE_DEEPEST, pack
    from rendering.native.mode import (
        BlendState, BloomStep, CapturePass, CompositeStep, DefocusStep, ModePass, ModeStream, ModeTarget,
        PassGeometry, PassOutput, PassSampler, PrefilterStep, TargetAttachment, TransparencyResolve,
        TransparencyTarget,
    )

    samples, habitat, clear, *flags = variant
    # The sunlit shelf (N4.h): its shadow ("map" or "none"), None on any other ground.
    shelf = next((flag.partition(":")[2] for flag in flags if isinstance(flag, str) and flag.startswith("shelf:")), None)
    grid = habitat and shelf is None
    water = "" if not habitat else "kelp_" if shelf is None else "shelf_"      # whose way its surface goes
    vrs = any(flag is True for flag in flags)
    # The whole-scene upscale (extruded_bubble_upscale): the opaque scene under the core's scaled card, one sample (the
    # upscale antialiases), DLSS bringing it to the card's size; then the specks, the glass and the near layer draw on
    # the card itself as they draw on the scene without it (P2.3), and the bloom and composite read the card.
    upscale = "upscale" in flags
    if upscale:
        from rendering.native.extruded_bubble_upscale import MOTION, SCALE, UPSCALED

        samples = 1

    def rate(name):
        return SHADING_RATES.get(name) if vrs else None

    def qsb(name):
        return pack(name)

    light = BlendState(("add", "one", "one"), ("add", "zero", "one"))      # rgb ONE, ONE; alpha ZERO, ONE
    maximum = BlendState(("max", "one", "one"), ("max", "one", "one"))
    # Replace declared as an enabled blend (ONE, ZERO): on OpenGL an attachment with blending off beside a blended one
    # drew blended with the funcs the previous pipeline left (the light blend's alpha ZERO, ONE), so the backdrop's
    # alpha stayed the cleared 0 and the scene composed as glass over nothing (28 Nov, R-256).
    replace = BlendState(("add", "one", "zero"), ("add", "one", "zero"))
    linear = dict(filter="linear", wrap="clamp")
    glow = "_lanterns" if "lanterns" in flags else ""        # the packs that take the lanterns' light
    card = UPSCALED if upscale else SCENE                    # where the specks, the glass and the near layer draw
    background = PassSampler("uBackground", f"{card}.capture_colour", **linear)
    shafts = PassSampler("uShafts", f"{SHAFTS_A}.colour", **linear)
    probe = PassSampler("uProbe", f"{PROBE}.colour", "linear", "clamp", "linear")

    def full(program_key):
        return PassGeometry(qsb(f"eb_{program_key}.vert"), vertices=3)

    def quads(program_key, **counts):
        return PassGeometry(qsb(f"eb_{program_key}.vert"), topology="triangle_strip", vertices=4, **counts)

    passes, buffers = _drift_passes(qsb)
    kelp_draws: list = []
    images: list = []
    lit: tuple = ()                                          # what the lanterns' light needs of a program's geometry
    lanterns_behind, lanterns_front, lantern_streams = [], [], []
    if "lanterns" in flags:
        entry, behind, front, rows, lantern_streams, lit = _lanterns(qsb, light, card, habitat)
        buffers = buffers + [rows]
        lanterns_behind, lanterns_front = [behind], [front]
    if habitat:
        entries, kelp_draws, kelp_near, kelp_buffers, images, shade = _habitat(qsb, replace, shafts, rate, shelf, lit)
        passes, buffers = passes + entries, buffers + kelp_buffers
    if lit:
        passes = passes + [entry]                            # after the ground it swims over
    frosted: tuple = ()
    if "frost" in flags:
        entries, own_buffers, own_images, frosted = _frost(qsb)
        passes, buffers, images = passes + entries, buffers + own_buffers, images + own_images
    sheeted: tuple = ()
    bodies: list = []
    ice = ""                                                 # the packs that have the ice sheet over their water
    if "sheet" in flags:
        entries, own_images, sheeted = _sheet(qsb)
        from rendering.gl_programs import extruded_bubble_ice_masses as masses
        from rendering.native.extruded_bubble_shaders import stage
        from rendering.native.mode import MeshShader

        passes, images, ice = passes + entries, images + own_images, "sheet_"
        bodies = [ModePass("ice_masses", qsb("eb_ice_masses.frag"), "replace", target=SCENE, samplers=(shafts, *sheeted),
                           outputs=(PassOutput(True, replace), PassOutput(True, light)), depth_test="less", depth_write=True,
                           geometry=PassGeometry(qsb("eb_ice_masses.vert"), vertices=3, instances=1,
                                                 mesh_shader=MeshShader(stage("eb_ice_masses.mesh"), (masses.GROUPS, 1, 1), stage("eb_ice_masses.task"))))]
    for face in range(6):
        passes += [ModePass(f"probe_backdrop_f{face}", qsb(f"eb_{ice}{water}probe_backdrop.frag"),
                            "replace", target=PROBE, samplers=sheeted,
                            face=face, geometry=full(f"{ice}probe_backdrop")),
                   ModePass(f"proxies_f{face}", qsb("eb_proxies.frag"), light, target=PROBE, face=face,
                            geometry=quads("proxies", instance_from="proxies"))]
    passes.append(PrefilterStep("probe_prefilter", PROBE, deepest=PROBE_DEEPEST))
    # With the habitat drawn the rays stop at what stands in its light grid (the shelf, under the far sun, has none).
    rays = f"eb_sheet_{water}shafts.frag" if ice else "eb_shafts_kelp.frag" if grid else "eb_shafts.frag"
    passes += [ModePass("shafts", qsb(rays), "replace",
                        target=SHAFTS_A, geometry=full(f"{ice}shafts"), samplers=(*(shade if grid else ()), *sheeted),
                        shading_rate=rate("shafts")),
               ModePass("blur_x", qsb("eb_blur.frag"), "replace", target=SHAFTS_B, geometry=full("blur"),
                        samplers=(PassSampler("uSource", f"{SHAFTS_A}.colour", **linear),)),
               ModePass("blur_y", qsb("eb_blur.frag"), "replace", target=SHAFTS_A, geometry=full("blur"),
                        samplers=(PassSampler("uSource", f"{SHAFTS_B}.colour", **linear),))]
    lumps = [*_troughs(qsb), _lumps(qsb, replace, light, shafts)] if "lumps" in flags else []
    solid = habitat or bool(lumps) or bool(bodies)           # what is drawn after it is tested against what stands there
    dust = _ice_dust(qsb, light, card, bool(lumps), solid) if "dust" in flags else []
    dust_streams = [ModeStream(name, name, "storage", used=used_field(name)) for name, read in (("ice_wakes", dust), ("ice_course", dust or lumps)) if read]
    # The scene: colour replaced and emission added (``SceneTarget.emission_writes``); the scope leaves the depth test
    # off, so neither the backdrop nor the specks write depth. The Kelp Habitat alone does: with it drawn the backdrop
    # and the specks are tested against it, as the glass always is.
    # The glow's light alone is added: its alpha is the share the glass lets through (``_glow_files``), 1 until then.
    passes += [*kelp_draws, *bodies,
               ModePass("backdrop", qsb(f"eb_{ice}{water}backdrop.frag"), "replace", target=SCENE,
                        outputs=(PassOutput(True, replace), PassOutput(True, light)),
                        geometry=full(f"{ice}backdrop" if shelf is None else "shelf_backdrop"),
                        samplers=(shafts, *sheeted), depth_test="less" if habitat or bodies else None, shading_rate=rate("backdrop")),
               *lumps,
               *(_upscale_passes(qsb, replace, linear, "fsr" if "fsr" in flags else "dlss",
                                 None if not habitat else "kelp" if shelf is None else "shelf",
                                 floes=bool(bodies), lumps=bool(lumps)) if upscale else ()),
               ModePass("specks", qsb("eb_specks.frag"), light, target=card,
                        outputs=(PassOutput(True, light), PassOutput(True, light)),
                        depth_test="less" if solid else None,
                        geometry=PassGeometry(qsb(f"eb_specks{glow}.vert"), topology="triangle_strip", vertices=4,
                                              instances="speck_count",
                                              storage=(("EbMaterialDrift", DRIFT_OUT), *lit))),
               *dust,
               *lanterns_behind,
               CapturePass("background", card),
               # What the glass sees where its bent view leaves the frame (``_frame_edge_files``).
               ModePass("frame_edge", qsb("eb_frame_edge.frag"), "replace", target=FRAME_EDGE,
                        geometry=full("frame_edge"), samplers=(background,)),
               ModePass("glow_behind", qsb("eb_glow_behind.frag"), "replace", target=GLOW, viewport="allocation",
                        samplers=(PassSampler("uGlow", f"{card}.emission", filter="nearest"),))]
    if (habitat or sheeted or lumps) and not upscale:        # the kelp's and the ice's outlines smoothed, from the copy
        # just taken (a floe is drawn in the water's own pass, so no sample count smooths it; DLSS does under the upscale)
        passes.append(ModePass("kelp_edges", qsb("eb_kelp_edges.frag"), "replace", target=SCENE, geometry=full("kelp_edges"),
                               outputs=(PassOutput(True, replace), PassOutput(False)), samplers=(background,)))
    # Its own glow is added. What it covers of the scene it covers of the glow behind it too: the glow's alpha is
    # multiplied by what it lets through, the same in whatever order the bubbles are drawn (``_glow_files``).
    lets_through = BlendState(("add", "one", "one"), ("add", "zero", "one_minus_src_alpha"))
    glass = (PassOutput(True), PassOutput(True), PassOutput(True, lets_through))
    seen = (background, probe, PassSampler("uFrameEdge", f"{FRAME_EDGE}.colour", filter="nearest"))

    own = ("_clear" if clear else "") + glow                 # Atmosphere's bubbles, from their own packs
    ball = own if not clear or shelf is None else "_clear_ledge" + glow      # over the ledge round wherever they stand
    shaped = own                                             # their vertex stage: the clear glass's, or with the frost's members
    if frosted:
        shaped = ball = "_clear_frost" + glow

    def transparent(name, geometry, samplers, look=own):
        return ModePass(name, qsb(f"eb_{name}{look}.frag"), "additive", target=GLASS, outputs=glass, depth_test="less",
                        samplers=samplers, geometry=geometry, sorted_pack=qsb(f"eb_{name}{look}_sorted.frag"),
                        shading_rate=rate(name))

    passes += [transparent("shells", quads(f"shells{shaped}", instance_from="shells", storage=lit), (*seen, *frosted), look=ball),
               transparent("clusters", quads(f"clusters{shaped}", instance_from="clusters", storage=lit), (*seen, *frosted), look=ball),
               transparent("beads", PassGeometry(qsb(f"eb_beads{own}.vert"), topology="triangle_strip", vertices=4,
                                                 instances="bead_instances",
                                                 storage=(("EbMaterialDrift", DRIFT_OUT), ("EbWakes", "wakes"), *lit)),
                           seen),
               transparent("trails", PassGeometry(qsb("eb_trails.vert"), topology="triangle_strip",
                                                  vertices=2 * (TRAIL_SEGMENTS + 1), instances="trail_instances",
                                                  storage=(("EbWakes", "wakes"),)), (background,), look="")]
    tailed = "soft_tails" in flags
    if tailed:
        passes.append(transparent("soft_tails", PassGeometry(qsb("eb_soft_tails.vert"), topology="triangle_strip",
                                                             vertices=2 * (TRAIL_SEGMENTS + 1), instances="soft_tail_instances",
                                                             storage=(("EbWakes", "soft_tails"),)), (background,), look=""))
    if grid:                                                 # last, the nearest, where nothing sorts them
        passes.append(transparent("kelp_near", *kelp_near, look=""))
    passes += [TransparencyResolve("glass_resolve", GLASS),
               *lanterns_front,
               # The glow from before the glass, less what it covers of it, and the glass's own.
               ModePass("glow_shown", qsb("eb_glow_shown.frag"),
                        BlendState(("subtract", "one", "one_minus_src_alpha"), ("add", "zero", "one")), target=GLOW,
                        viewport="allocation", samplers=(PassSampler("uGlow", f"{card}.emission", filter="nearest"),))]
    near = (PassOutput(True, "premultiplied"), PassOutput(True, maximum))
    # Clear bubbles soften by themselves (``EB_CLEAR_GLASS``): no near layer, no gather over the whole frame. Nor in a frame
    # in which no body stands in it (the record's ``near_layer``: ``near_layer_holds``).
    passes += [] if clear else [
               ModePass("near", qsb(f"eb_near{glow}.frag"), "premultiplied", target=NEAR, outputs=near, when="near_layer",
                        samplers=seen, geometry=quads(f"near{glow}", instance_from="shells", storage=lit)),
               ModePass("near_clusters", qsb(f"eb_near_clusters{glow}.frag"), "premultiplied", target=NEAR, outputs=near, when="near_layer",
                        samplers=seen, geometry=quads(f"near_clusters{glow}", instance_from="clusters", storage=lit)),
               DefocusStep("near_defocus", NEAR, card, when="near_layer"),
               # They stand in front of everything, so they dim all of the glow (``_glow_files``).
               ModePass("glow_near", qsb("eb_glow_near.frag"),
                        BlendState(("add", "zero", "one_minus_src_alpha"), ("add", "zero", "one")), target=GLOW,
                        viewport="allocation", when="near_layer",
                        samplers=(PassSampler("uNear", f"{NEAR}.colour", filter="nearest"),))]
    passes += [BloomStep("scene_bloom", f"{GLOW}.colour"),
               CompositeStep("scene_show", "overlay_glow", f"{card}.colour", "scene_bloom.glow",
                             scene_frame="oriented")]
    one = (1, 1)
    targets = [
        ModeTarget(PROBE, (TargetAttachment("colour", "rgba16f", clear=(0.0, 0.0, 0.0, 1.0)),), size=one,
                   allocation="exact", cube=True),
        ModeTarget(SHAFTS_A, (TargetAttachment("colour", "r16f"),), size=one, allocation="exact"),
        ModeTarget(SHAFTS_B, (TargetAttachment("colour", "r16f"),), size=one, allocation="exact"),
        ModeTarget(FRAME_EDGE, (TargetAttachment("colour", "rgba16f"),), size=EB_FRAME_EDGE_SIZE, allocation="exact"),
        ModeTarget(GLOW, (TargetAttachment("colour", "rgba16f"),)),
        # One clear colour for both, so that one pass can clear them (``scenePassClearColour``): the backdrop writes every
        # pixel of the colour that nothing solid stands before.
        ModeTarget(SCENE, (TargetAttachment("colour", "rgba16f", clear=(0.0, 0.0, 0.0, 1.0)),
                           TargetAttachment("emission", "rgba16f", clear=(0.0, 0.0, 0.0, 1.0))),
                   depth=True, samples=int(samples), scale=SCALE if upscale else None),
    ]
    if upscale:                                              # the card: its depth the lift's, for the glass's test
        targets += [ModeTarget(MOTION, (TargetAttachment("colour", "rgba16f"),), scale=SCALE),
                    ModeTarget(UPSCALED, (TargetAttachment("colour", "rgba16f"),
                                          TargetAttachment("emission", "rgba16f")), depth=True)]
    from rendering.native.extruded_bubble_shelf import SURFACE_FIELD

    if shelf is not None:
        from rendering.native.extruded_bubble_shelf import map_targets

        targets += map_targets(shelf)
    targets.append(TransparencyTarget(GLASS, card, borrow=("emission",)))
    if not clear:
        targets.append(ModeTarget(NEAR, (TargetAttachment("colour", "rgba16f"), TargetAttachment("circle", "rgba16f")),
                                  mips=True))
    streams = [ModeStream(name, name, "instance", _layout(name, bool(frosted)), used=used_field(name)) for name in INSTANCE_STREAMS]
    streams += [ModeStream("wakes", "wakes", "storage", used=used_field("wakes")),
                # The drift window (``pack_drift_stream``), the record's ``drift_stream`` field.
                ModeStream("drift_steps", "drift_stream", "storage", used="drift_stream_used")]
    streams += lantern_streams + dust_streams
    if tailed:
        streams.append(ModeStream("soft_tails", "soft_tails", "storage", used=used_field("soft_tails")))
    # The window's first serial travels for the route's own checks (``DriftRecordProjector``); no pass reads it.
    return {"passes": passes, "targets": targets, "streams": streams, "buffers": buffers, "images": images,
            "unread": ["drift_first_step"] + ([] if habitat else habitat_fields()) + ([] if lit else lantern_fields()) + _unread_ice(bool(frosted), bool(sheeted), bool(lumps), bool(dust))
            + ([] if tailed else ["soft_tails", used_field("soft_tails"), "soft_tail_instances"]) + (["near_layer"] if clear else []) + ([] if shelf is not None else [SURFACE_FIELD])}


def variant_of(snapshot: Any) -> tuple:
    """The program variant of the drawn snapshot: its scene's samples (the tier's, ``_scene_samples``), whether it draws
    the Kelp Habitat (off: the program without it, to the pass) and whether its bubbles belong to their water
    (Atmosphere; 0: the packs every scene without it runs)."""
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations.extruded_bubble import _scene_samples

    parameters = snapshot.logical.mode_state.parameters
    from core.extruded_ice import ice_parts
    from core.extruded_shelf import shelf_shadow
    from rendering.native.extruded_bubble_values import glass_atmosphere

    base = (int(_scene_samples(parameters)), bool(parameter(parameters, "extruded_bubble_kelp")),
            glass_atmosphere(parameters) > 0.0)
    shelf = shelf_shadow(parameters)
    if shelf is not None:
        base = (*base, f"shelf:{shelf}")
    if bool(parameter(parameters, "extruded_bubble_lanterns")):
        base = (*base, "lanterns")
    if float(parameter(parameters, "extruded_bubble_soft_tails")) > 0.0:
        base = (*base, "soft_tails")
    base = (*base, *ice_parts(parameters))
    # Box 2.3: the 3D Quality VRS toggle appends True only while on, so the full-rate variant is today's exactly (L).
    variant = (*base, True) if bool(parameters.get("scene3d_vrs", False)) else base
    # The whole-scene upscale (extruded_bubble_upscale) appends "upscale" only while on, and "fsr" after it while FSR
    # draws it (DLSS's program is the one before FSR, to the byte): the same rule.
    from rendering.native.extruded_bubble_upscale import upscale_method

    method = upscale_method(parameters)
    if method is None:
        return variant
    return (*variant, "upscale", "fsr") if method == "fsr" else (*variant, "upscale")


def target_sizes(snapshot: Any, settings: dict | None = None) -> dict:
    """The explicit sizes: the cube's face (the tier's ``_PROBE_SIZE``) and the shafts' half resolution of the card's
    oriented content (``_ShaftTargets.warm``)."""
    from rendering.gl_programs.scene3d import scene3d_detail
    from rendering.native.extruded_bubble_values import scene_geometry
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations.extruded_bubble import _PROBE_SIZE

    side = int(_PROBE_SIZE[scene3d_detail(parameter(snapshot.logical.mode_state.parameters,
                                                    "scene3d_detail")).name])
    shafts = scene_geometry(snapshot)["shafts"]
    from rendering.native.extruded_bubble_shelf import map_sizes

    return {PROBE: (side, side), SHAFTS_A: shafts, SHAFTS_B: shafts, **map_sizes(snapshot.logical.mode_state.parameters)}


__all__ = ["DRIFT_OUT", "INSTANCE_STREAMS", "STORAGE_STREAMS", "buffer_bytes", "program", "target_sizes",
           "used_field", "variant_of"]


def _kelp_motion(qsb, replace, ground: str, target: str) -> tuple:
    """The stalks' and leaves' own motion over the camera's (``rendering.gl_programs.extruded_bubble_motion``)."""
    from rendering.gl_programs import extruded_bubble_habitat as kelp
    from rendering.gl_programs.extruded_bubble_shelf import blade_vertices
    from rendering.native.mode import ModePass, PassGeometry, PassOutput, PassSampler

    leaves = kelp.leaf_vertices() if ground == "kelp" else blade_vertices()
    return tuple(ModePass(f"kelp_move_{name}", qsb(f"eb_{ground}_move.frag"), "replace", target=target,
                          outputs=(PassOutput(True, replace),),
                          samplers=(PassSampler("uSceneDepth", f"{SCENE}.depth", filter="nearest"),),
                          geometry=PassGeometry(qsb(f"eb_{ground}_move_{name}.vert"), topology="triangle_strip", vertices=vertices,
                                                instances=instances, storage=(("EbKelpPlants", kelp.PLANTS),)))
                 for name, vertices, instances in (("leaf", leaves, "kelp_leaves"), ("stem", kelp.stem_vertices(), "kelp_stems")))


def _lump_motion(qsb, replace, target: str) -> ModePass:
    """The drifting lumps' own motion over the camera's (``rendering.gl_programs.extruded_bubble_motion.lump_texts``)."""
    from widgets.spotify_visualizer.extruded_bubble_ice_lumps import LUMPS
    from rendering.native.mode import ModePass, PassGeometry, PassOutput, PassSampler

    return ModePass("ice_lumps_move", qsb("eb_lumps_move.frag"), "replace", target=target, outputs=(PassOutput(True, replace),),
                    samplers=(PassSampler("uSceneDepth", f"{SCENE}.depth", filter="nearest"),),
                    geometry=PassGeometry(qsb("eb_lumps_move.vert"), topology="triangle_strip", vertices=4, instances=LUMPS, storage=(_COURSE,)))


def _upscale_passes(qsb, replace, linear, method: str, ground: str | None = None, *, floes: bool = False, lumps: bool = False) -> tuple:
    """The whole-scene upscale's steps after the opaque scene (P2.2, P2.3): the camera's motion from the scene's depth,
    the lift (the glow's emission bilinearly, it is soft, and the card's depth from the scene's at its unjittered
    places, so the specks and the glass test against the kelp), then DLSS Quality (or FSR Quality, P4: ``method``)
    writes the card's colour. ``ground``: the kelp that stands in the scene ("kelp", "shelf"), whose own motion goes over
    the camera's; None without it. ``floes``, ``lumps``: whether ice hangs under the surface and drifts in the water, each
    with a motion of its own."""
    from rendering.native.extruded_bubble_upscale import CAMERA, MOTION, UPSCALED, jitter_members
    from rendering.native.mode import ModePass, PassGeometry, PassOutput, PassSampler, UpscaleStep

    depth = PassSampler("uDepth", f"{SCENE}.depth", filter="nearest")
    camera = "eb_motion_floes" if floes else "eb_motion"
    return (ModePass("scene_motion", qsb(f"{camera}.frag"), "replace", target=MOTION,
                     outputs=(PassOutput(True, replace),), geometry=PassGeometry(qsb(f"{camera}.vert"), vertices=3),
                     samplers=(depth,)),
            *((_lump_motion(qsb, replace, MOTION),) if lumps else ()),
            *(_kelp_motion(qsb, replace, ground, MOTION) if ground else ()),
            ModePass("scene_lift", qsb("eb_lift.frag"), "replace", target=UPSCALED,
                     outputs=(PassOutput(False), PassOutput(True, replace)),
                     geometry=PassGeometry(qsb("eb_lift.vert"), vertices=3), depth_test="always", depth_write=True,
                     samplers=(PassSampler("uScene", f"{SCENE}.colour", **linear),
                               PassSampler("uEmission", f"{SCENE}.emission", **linear), depth)),
            UpscaleStep(f"scene_{method}", f"{SCENE}.colour", f"{SCENE}.depth", f"{MOTION}.colour",
                        f"{UPSCALED}.colour", jitter=jitter_members(), method=method,
                        camera=CAMERA if method == "fsr" else ""))
