"""Neon Lake's native program (Current_Plan.md N5.5, "The port"; persisted id ``shockwave_grid``): the Python
renderer's frame (``rendering/quick/visualizer/implementations/shockwave_grid.py``,
``QuickShockwaveGridRenderer.render`` and ``_draw_scene``) as one declared program of the generic mode, drawn from its
packs (``shockwave_grid_shaders``).

In the renderer's order, into one scene target (colour; the emission while Glow is above 0; the shafts' source while
the rays are admitted), every pass skipped where the record's ``drawn`` is 0 (Python's early return):

1. **Depth prepass** (Sky or Sun on): the basin's depth, a hair behind the land
   (``shockwave_grid_shaders.PREPASS_BEHIND``), so the surface's LESS_EQUAL always passes where it is the nearest, and
   under the water its dark bed: the lake shows that through itself, never the desktop behind the card.
2. **Sky** (Sky on): the background at the far plane, LESS_EQUAL, so only where no land stands. The land covers
   whatever it stands before entirely (``basinDistanceFade`` is 1), so this is the picture of the sky drawn first and
   taken out again under the land, which cost 0.75 to 1.7 ms at 4K for a half that was never seen (21 Dec 2026).
3. **Mirrored lines** (Water Lines above 0) and **mirrored marks** (a marks style), while the record's
   ``reflections``: under the later surface (ALWAYS after a prepass), never writing depth.
4. **Surface**, writing depth, and the **marks** over it (a marks style; Python's points as instanced quads).
5. **Skyline**, then the Sun or Moon's **body** (Sun on).
6. **Shaft source** (rays admitted), while the record's ``shaft_on``: the shafts attachment alone, replaced.
7. **Rays** (``LightShafts.apply``): the half-size downsample, the gather over the reach, the gather over a sixteenth
   of it, back into the first level.
8. The emission's **bloom** and the **composite** (the overlay, with the glow and the rays when either is drawn), in
   the content's orientation.

The scene target takes Python's 64 px bucketed allocation (``SceneTarget.allocation``; the content at its bottom
rows), as the bloom chain's levels (half the allocation, then halved again) and the shaft levels (half the allocation:
``target_sizes``) are sized from it, and the rays' light (``rays_u_light``) is in the allocation's uv, its rows
top-down. At the content's exact size the glow's levels fell on another grid than Python's: every glowing pixel a
few percent off (P's first run, N5.5).
"""
from __future__ import annotations

import contextlib
from array import array
from typing import Any

from core.surface_field import SLOTS

#: The targets: the scene, and the shafts' two half-size levels.
SCENE, SHAFTS_A, SHAFTS_B = "scene", "shafts_a", "shafts_b"
#: The item's meshes: the basin's triangles, the marks' corners with their lattice, the sky's two triangles.
BASIN_MESH, MARKS_MESH, SKY_MESH = "basin", "marks", "sky"
#: The item's textures by sampler: the heightfield and, for a grown grid, its overlay.
TEXTURES = {"uTerrain": "terrain", "uTerrainDelta": "terrain_delta"}
#: The image the core settles Growth's sites in, and what its first entry hands the second (``neon_growth_sites``).
GROWTH_SITES, GROWTH_CLIMBED = "growth_sites", "growth_climbed"
#: The image the core works the smooth shoreline out in, and what its entries hand on (``neon_shore``).
SHORE, SHORE_LEVEL, SHORE_EDGE = "shore", "shore_level", "shore_edge"
#: The image the core draws the mirrored sky in (``neon_sky_map``).
SKY_MAP = "sky_map_image"
#: The marks' quad corners, in triangle-strip order (``srpssSpriteClip``'s corner, ``gl_PointCoord``'s orientation).
MARK_CORNERS = (0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 1.0, 1.0)
#: The events' storage block in the packs and the record's stream that fills it.
EVENTS = (("ShockwaveEvents", "events"),)
#: What the struck water and the rain over it read (``neon_rain``): of the record, and of the settings.
FIELD_FIELDS = ("field_steps", *(f"field_slot_{slot}" for slot in range(SLOTS)), "u_field_rain", "u_field_hits")
FIELD_SETTINGS = ("u_field_grid", "u_field_wave", "u_field_seed", "rain_look")
_VARIANT_FIELDS = ("samples", "glow", "sky", "sun", "rays", "marks", "lines", "reflection", "grown", "rain", "eclipse", "swell")
#: The scene's samples whatever the tier asks for, while ``single_sampled`` holds (None: the tier's).
_SAMPLES_HELD: int | None = None


@contextlib.contextmanager
def single_sampled():
    """The scene target declared single-sampled for the block, whatever the 3D Detail tier asks for: rule (a) judges a
    multisampled scene by its single-sampled form (D8 point 1; the proof guide, section 3), as the Python scene target
    then takes (``owner_render_parity.single_sample_scene_targets``). The harness enters it around the native run
    alone; the product never does."""
    global _SAMPLES_HELD
    before = _SAMPLES_HELD
    _SAMPLES_HELD = 1
    try:
        yield
    finally:
        _SAMPLES_HELD = before


def variant_of_parameters(parameters) -> tuple:
    """The program variant of the Settings: (samples, Glow above 0, Sky on, Sun on, the rays admitted, a marks style,
    Water Lines above 0, Reflection above 0, a grown grid, Rain above 0, an eclipsed Moon's rays, Water Swell above 0). The samples
    are one while ``single_sampled`` holds."""
    from rendering.native.shockwave_grid_values import eclipsed
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations import shockwave_grid as ng

    samples, glow, _cells = ng.shockwave_quality(parameters)
    if _SAMPLES_HELD is not None:
        samples = _SAMPLES_HELD
    rays = bool(ng._rays_admitted(parameters))
    return (int(samples), bool(glow > 0.0), bool(parameter(parameters, "shockwave_grid_sky_enabled")),
            bool(parameter(parameters, "shockwave_grid_sun_enabled")), rays,
            bool(ng._wire_display(parameters) & 2), bool(ng.water_lines_amount(parameters) > 0.0),
            bool(float(parameter(parameters, "shockwave_grid_water_reflection")) > 0.0),
            parameter(parameters, "shockwave_grid_terrain").get("delta") is not None,
            bool(float(parameter(parameters, "shockwave_grid_rain")) > 0.0), rays and eclipsed(parameters),
            bool(float(parameter(parameters, "shockwave_grid_water_swell")) > 0.0))


def variant_of(snapshot: Any) -> tuple:
    """The program variant of the drawn snapshot (``variant_of_parameters``)."""
    return variant_of_parameters(snapshot.logical.mode_state.parameters)


def _named(variant: tuple) -> dict[str, Any]:
    return dict(zip(_VARIANT_FIELDS, variant))


def _mirrored(v: dict) -> bool:
    return v["reflection"] and (v["lines"] or v["marks"])


def reads(variant: tuple) -> frozenset:
    """Every record field and setting the variant's passes and steps read: the members of each program it draws, the
    rays' and the composite's, and the record's skips and stream."""
    from rendering.native.shockwave_grid_shaders import RAYS_PROGRAM
    from rendering.native.shockwave_grid_values import block_members, member_name

    v = _named(variant)
    programs = ["basin", "skyline"] + (["sky"] if v["sky"] or v["sun"] else [])
    names = {member_name(program, member) for program in programs for member in block_members(program)}
    names |= {"events", "events_floats", "drawn", "growth_ground", "shore_ground"}
    if _mirrored(v):
        names.add("reflections")
    if v["rays"]:
        names |= {"shaft_on", *(member_name(RAYS_PROGRAM, member) for member in ("uLight", "uReach", "uThrow", "uFan", "uBeams")),
                  "u_shaft_colour"}
    names.add("sky_map")
    if v["rain"]:
        names |= {*FIELD_FIELDS, *FIELD_SETTINGS}
    if v["glow"]:
        names.add("u_bloom_strength")
    if v["glow"] or v["rays"]:
        names.add("u_hdr_exposure")
    return frozenset(names)


def unread(variant: tuple) -> list[str]:
    """The record's fields no pass of the variant reads (the core refuses a record field nothing reads otherwise)."""
    from core.visualizer_engine.shockwave_grid_native_schema import FIELD_NAMES

    read = reads(variant)
    return [name for name in FIELD_NAMES if name not in read]


def program(variant: tuple) -> dict:
    """The program for ``variant`` (``variant_of``)."""
    from rendering.native.mode import (
        BlendState, BloomStep, CompositeStep, ComputeBinding, ComputePass, ModePass, ModeStream, ModeTarget,
        PassGeometry, PassOutput, PassSampler, StorageImage, TargetAttachment,
    )
    from rendering.native.shockwave_grid_shaders import (
        field_pack_name, fragment_pack_name, growth_pack_name, pack, pass_name, rain_pack_names, rays_pack_name, shore_pack_name, sky_map_pack_name,
        vertex_pack_name)
    from rendering.gl_programs.neon_celestial import NEON_SKY_MAP_SIZE
    from rendering.gl_programs.neon_shore import NEON_SHORE_SIZE, shore_groups
    from rendering.gl_programs.neon_sky_map import sky_map_groups
    from rendering.gl_programs.neon_growth_sites import growth_groups, growth_image_size
    from rendering.gl_programs.neon_terrain_reaction import GROWTH_BLOCK

    v = _named(variant)
    glow, rays, grown = v["glow"], v["rays"], v["grown"]
    prepared = v["sky"] or v["sun"]          # Python's depth_prepared: the prepass ran
    linear = dict(filter="linear", wrap="clamp")
    # Replace declared as an enabled blend (ONE, ZERO): R-256 (blending off beside a blended attachment drew with the
    # funcs another pipeline left, on OpenGL).
    replace = BlendState(("add", "one", "zero"), ("add", "one", "zero"))
    ground = tuple(PassSampler(sampler, TEXTURES[sampler], **linear)
                   for sampler in (("uTerrain", "uTerrainDelta") if grown else ("uTerrain",)))
    terrain = ground + (PassSampler("uGrowthSites", GROWTH_SITES, filter="nearest", wrap="clamp"),
                        PassSampler("uShoreMap", SHORE, **linear))
    mirrored = (PassSampler("uSkyMap", SKY_MAP, **linear),)          # the basin alone mirrors the sky

    def outputs(colour, emission, shafts=PassOutput(False)):
        return (colour,) + ((emission,) if glow else ()) + ((shafts,) if rays else ())

    drawn = outputs(PassOutput(True, "alpha"), PassOutput(True, "additive"))

    def scene(program_key, variant_key, geometry, *, attachments=drawn, depth=None, write=False, when="drawn", rained=False,
              still=False):
        return ModePass(pass_name(program_key, variant_key),
                        pack(fragment_pack_name(program_key, variant_key, grown=grown, emission=glow, rained=rained, still=still)), "alpha",
                        samplers=terrain + (mirrored if program_key == "basin" else ()) + (struck if rained else ()), target=SCENE,
                        outputs=attachments, depth_test=depth, depth_write=write, geometry=geometry, when=when)

    # A lake without Water Swell under no eclipse draws the builds that hold neither: only skipped, their code cost it 3 to 9 %.
    still = not (v["swell"] or v["eclipse"])

    def vertex(program_key, variant_key):
        return pack(vertex_pack_name(program_key, variant_key, grown=grown, still=still))

    def basin(variant_key):
        return PassGeometry(vertex("basin", variant_key), mesh=BASIN_MESH, vertices="mesh", storage=EVENTS)

    def marks(variant_key):
        return PassGeometry(vertex("basin", variant_key), topology="triangle_strip", mesh=MARKS_MESH,
                            vertices="mesh", instance_from=MARKS_MESH, storage=EVENTS)

    sky = PassGeometry(vertex("sky", "background"), mesh=SKY_MESH, vertices="mesh", storage=EVENTS)
    # Growth's sites settle only when the land they stand on changes (``growth_ground``), before anything reads them.
    climbed = GROWTH_CLIMBED
    passes: list = [
        ComputePass("growth_climb", pack(growth_pack_name("climb", grown=grown)), over=climbed,
                    trigger="growth_ground", samplers=ground,
                    bindings=(ComputeBinding("uClimbed", climbed, "image", "write"),)),
        ComputePass("growth_settle", pack(growth_pack_name("settle", grown=grown)), groups=growth_groups(),
                    trigger="growth_ground",
                    bindings=(ComputeBinding("uClimbed", climbed, "image", "read"),
                              ComputeBinding("uSites", GROWTH_SITES, "image", "write")))]
    # The shoreline as one smooth curve, worked out again only when the land does (``shore_ground``).
    stored = (PassSampler("uTerrain", TEXTURES["uTerrain"], **linear),)
    for entry, samplers, bindings in (
            ("level", ground, (ComputeBinding("uLevel", SHORE_LEVEL, "image", "write"),)),
            ("edge", (), (ComputeBinding("uLevel", SHORE_LEVEL, "image", "read"),
                          ComputeBinding("uEdge", SHORE_EDGE, "image", "write"))),
            ("smooth", stored, (ComputeBinding("uEdge", SHORE_EDGE, "image", "read"),
                                ComputeBinding("uShore", SHORE, "image", "write")))):
        passes.append(ComputePass(f"shore_{entry}", pack(shore_pack_name(entry, grown=grown)), groups=shore_groups(),
                                  trigger="shore_ground", samplers=samplers, bindings=bindings))
    # The sky the lake mirrors, drawn again only when something in it changed (``sky_map``: one number while Sky is off).
    passes.append(ComputePass("sky_map", pack(sky_map_pack_name(grown=grown)), groups=sky_map_groups(),
                              trigger="sky_map", bindings=(ComputeBinding("uMap", SKY_MAP, "image", "write"),)))
    # The water the rain strikes (``neon_rain``), stepped by what the record says is due.
    buffers, images, struck = [], [], ()
    if v["rain"]:
        from rendering.gl_programs.neon_struck_water import FIELD
        from rendering.gl_programs.surface_field import field_entries, field_storage

        passes += field_entries(pack(field_pack_name("strike")), [pack(field_pack_name(f"first_{k}")) for k in range(SLOTS)],
                                pack(field_pack_name("second")), pack(field_pack_name("shape")),
                                (PassSampler("uShoreMap", SHORE, **linear),))
        buffers, images = field_storage(FIELD)
        struck = (PassSampler("uFieldShape", "field_shape", **linear),)
    if prepared:
        passes.append(scene("basin", "prepass", basin("prepass"),
                            attachments=outputs(PassOutput(True, replace), PassOutput(False)), depth="less", write=True))
    if v["sky"]:
        passes.append(scene("sky", "background", sky, depth="less_equal"))
    if v["reflection"]:
        if v["lines"]:
            passes.append(scene("basin", "mirror_lines", basin("mirror_lines"),
                                depth="always" if prepared else "less", when="reflections"))
        if v["marks"]:
            passes.append(scene("basin", "mirror_marks", marks("mirror_marks"),
                                depth="always" if prepared else "less_equal", when="reflections"))
    # After the prepass the surface writes no depth: LESS_EQUAL passes only for the land the prepass left nearest, whose
    # depth stands there already but for PREPASS_BEHIND. A write there would be no pixel's, and beside the surface
    # shader's discard it can hold the depth test back past that heavy shader (box 8.3).
    passes.append(scene("basin", "surface", basin("surface"), depth="less_equal" if prepared else "less",
                        write=not prepared, rained=v["rain"], still=still))
    if v["marks"]:
        passes.append(scene("basin", "marks", marks("marks"), depth="less_equal"))
    passes.append(scene("skyline", "skyline",
                        PassGeometry(vertex("skyline", "skyline"), mesh=BASIN_MESH, vertices="mesh", storage=EVENTS),
                        depth="less_equal"))
    if v["sun"]:
        passes.append(scene("sky", "body", sky, depth="less_equal"))
    if v["rain"]:
        from rendering.gl_programs.neon_rain import DRAWS, OF_FIELD, ON_LAKE

        for name, (vertices, instances, topology) in DRAWS.items():
            stage, own = rain_pack_names(name, emission=glow)
            passes.append(ModePass(
                f"rain_{name}", pack(own), "alpha", target=SCENE, outputs=drawn, depth_test="less_equal", when="drawn",
                samplers=mirrored if name in OF_FIELD else (),
                geometry=PassGeometry(pack(stage), topology=topology, vertices=vertices, instances=instances,
                                      storage=((("FieldStrikes", "field_strikes"),) if name in OF_FIELD else ())
                                      + (EVENTS if name in ON_LAKE else ()))))
    if rays:
        passes.append(scene("sky", "shaft_source", sky, depth="less_equal", when="shaft_on",
                            attachments=outputs(PassOutput(False), PassOutput(False), PassOutput(True, replace))))
        full = PassGeometry(pack("neon_rays.vert"), vertices=3)
        for name, target, source in (("rays_down", SHAFTS_A, f"{SCENE}.shafts"),
                                     ("rays_wide", SHAFTS_B, f"{SHAFTS_A}.colour"),
                                     ("rays_fine", SHAFTS_A, f"{SHAFTS_B}.colour")):
            passes.append(ModePass(name, pack(rays_pack_name(name)), "replace", target=target, geometry=full,
                                   samplers=(PassSampler("uSource", source, **linear),)
                                   + ((PassSampler("uStanding", f"{SCENE}.shafts", **linear),) if name == "rays_fine" else ()),
                                   when="shaft_on"))
    if glow:
        passes.append(BloomStep("bloom", f"{SCENE}.emission"))
    if glow or rays:
        passes.append(CompositeStep("composite", "overlay_glow", f"{SCENE}.colour",
                                    glow="bloom.glow" if glow else None, scene_frame="oriented",
                                    shafts=f"{SHAFTS_A}.colour" if rays else None))
    else:
        passes.append(CompositeStep("composite", "overlay", f"{SCENE}.colour", scene_frame="oriented"))

    colour = (TargetAttachment("colour", "rgba8"),)
    if glow:
        colour += (TargetAttachment("emission", "rgba16f"),)
    if rays:
        # An eclipse's ground draws what falls on it itself (``basinMoonlight``): under it the last gather gives nothing.
        colour += (TargetAttachment("shafts", "r16f", clear=(-1.0 if v["eclipse"] else 0.0, 0.0, 0.0, 0.0)),)
    targets = [ModeTarget(SCENE, colour, depth=True, samples=int(v["samples"]))]
    if rays:
        targets += [ModeTarget(name, (TargetAttachment("colour", "r16f"),), size=(1, 1), allocation="exact")
                    for name in (SHAFTS_A, SHAFTS_B)]
    return {"passes": passes, "targets": targets,
            "streams": [ModeStream("events", "events", "storage", used="events_floats")], "buffers": list(buffers),
            "images": [StorageImage(GROWTH_CLIMBED, GROWTH_BLOCK, "rgba32f"),
                       StorageImage(GROWTH_SITES, growth_image_size(), "rgba32f"),
                       *(StorageImage(name, (NEON_SHORE_SIZE, NEON_SHORE_SIZE), "r32f")
                         for name in (SHORE_LEVEL, SHORE_EDGE, SHORE)),
                       StorageImage(SKY_MAP, (NEON_SKY_MAP_SIZE, NEON_SKY_MAP_SIZE), "rgba16f"), *images],
            "unread": unread(variant)}


def target_sizes(snapshot: Any, settings: dict | None = None) -> dict:
    """The explicit sizes: the shaft levels at half the scene target's bucketed allocation (``LightShafts.warm``
    halves the allocation), while the variant draws rays."""
    from rendering.native.shockwave_grid_values import drawn_geometry

    if not _named(variant_of(snapshot))["rays"]:
        return {}
    width, height = drawn_geometry(snapshot.presentation)["allocation"]
    half = (max(1, int(width) // 2), max(1, int(height) // 2))
    return {SHAFTS_A: half, SHAFTS_B: half}


def meshes(parameters) -> dict[str, tuple]:
    """The meshes the Settings' variant draws, by name: (key, maker); ``maker()`` -> (vertices, layout, instances,
    instance layout). The basin is sent welded (six triangles share a corner of its lattice). A mesh is made only when
    its key changes (the renderer's ``_mesh``, ``_points`` and the sky's grid), so the keys cost nothing to compare."""
    from rendering.gl_programs.neon_lake_basin_mesh import (
        BASIN_MESH_FINE_ROWS, BASIN_MESH_SUBDIVISION, NO_EXTENT, basin_mesh_points, basin_mesh_vertices, upload_bytes)
    from rendering.gl_programs.scene3d import scene3d_grid_vertices
    from rendering.native.mode import MeshAttribute, RecordLayout
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations import shockwave_grid as ng

    _samples, _glow, cells = ng.shockwave_quality(parameters)
    terrain = parameter(parameters, "shockwave_grid_terrain")
    extent = tuple(float(v) for v in terrain.get("extent", NO_EXTENT))
    painted = terrain.get("painted")
    reach = None if not painted else tuple(tuple(float(v) for v in tile) for tile in painted)
    uv = RecordLayout(8, (MeshAttribute("aUv", 2, 0),))
    lattice = (tuple(cells), extent, reach)
    v = _named(variant_of_parameters(parameters))
    out = {BASIN_MESH: (ng._mesh_key(lattice), lambda: (
        upload_bytes(basin_mesh_vertices(*lattice[:2], BASIN_MESH_SUBDIVISION, BASIN_MESH_FINE_ROWS, reach)),
        uv, None, None))}
    if v["sky"] or v["sun"]:
        out[SKY_MESH] = ("sky 1x1", lambda: (upload_bytes(scene3d_grid_vertices(1, 1)), uv, None, None))
    if v["marks"]:
        points = (tuple(cells), extent)
        out[MARKS_MESH] = (ng._point_key(points), lambda: (
            array("f", MARK_CORNERS).tobytes(), RecordLayout(8, (MeshAttribute("aCorner", 2, 0),)),
            upload_bytes(basin_mesh_points(*points)), uv))
    return out


def resources(snapshot: Any) -> tuple[Any, Any]:
    """The route's meshes and textures of the drawn snapshot (``GENERIC_MODE_RESOURCES``): (key, sender), kept while
    the Settings are the same (the route asks every frame). The key is the meshes' keys and the terrain's own bytes
    (compared by identity first, as ``HeightfieldTexture.ensure`` does), so a tier change, a painted tile or a brush
    stroke (the grown overlay) sends them again and nothing else does. A texture or mesh the variant stops reading
    (the overlay of a grid no longer grown, the marks of a style without them) stays on the item unread until it is
    sent again; all of them go when another mode's program is drawn (the route's ``_release_resources``)."""
    return _resources(snapshot.logical.mode_state.parameters)


def _resources_of(parameters) -> tuple[Any, Any]:
    from rendering.native.shockwave_grid_values import terrain_textures
    from rendering.quick.visualizer.implementation_values import parameter

    made = meshes(parameters)
    terrain = parameter(parameters, "shockwave_grid_terrain")
    key = (tuple(sorted((name, entry[0]) for name, entry in made.items())), int(terrain["size"]), terrain["data"],
           terrain.get("delta"))

    def send(item: Any) -> None:
        for name, (_key, maker) in made.items():
            vertices, layout, instances, instance_layout = maker()
            item.mesh(name, vertices, layout, instances=instances, instance_layout=instance_layout,
                      weld=name == BASIN_MESH)
        for sampler, texture in terrain_textures(parameters).items():
            if texture is not None:
                pixels, size, fmt = texture
                item.texture(TEXTURES[sampler], pixels, size, format=fmt)

    return key, send



def _memo():
    from rendering.native.extruded_bubble_values import _ByIdentity

    return _ByIdentity(_resources_of)


_resources = _memo()

__all__ = ["BASIN_MESH", "EVENTS", "GROWTH_CLIMBED", "GROWTH_SITES", "MARKS_MESH", "MARK_CORNERS", "SCENE", "SHAFTS_A",
           "SHAFTS_B", "SHORE", "SKY_MAP", "SKY_MESH", "TEXTURES", "meshes", "program", "reads", "resources", "target_sizes", "unread", "variant_of",
           "variant_of_parameters"]
