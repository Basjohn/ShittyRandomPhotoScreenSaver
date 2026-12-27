"""The display's background layer on the native core (Current_Plan.md N5.7a, D7 point 1; D10 point 3).

On the Vulkan rehearsal path (the backend owner's choice, ``rendering.quick.bootstrap``) the display's wallpaper comes
from the native core: ``BackgroundRenderItem`` keeps everything it owns (the presentation image, its identity rule, the
transition run, the timing of every change) and hands each new image to this layer, a native composite item in it that
draws the photo with N4.a's fullscreen pass as a still (``native/core/src/mode_content.h``, "Stills") into a target it
keeps. On OpenGL nothing here is created: production keeps the Python presenter (the retained ``QSGImageNode``,
07486d83) until the background family switches as one unit (N5.2h).

- The photo's textures are the core's: it reads the pixels where they are (the item's ``PresentationImage``, which it
  keeps; ABI 98) and uploads them by N3.8's job service on a Vulkan device with a second queue (in the frame
  elsewhere); the photo drawn changes at the frame edge its job is published at, and until then the previous photo
  stays (never a blank between two photos). The wrapped-texture bridge of the Python presenter (PR-04) is OpenGL only
  and is not used.
- The fit and crop is the presenter's one owner, ``rendering.quick.background_placement`` (the Python presenter's
  ``QSGImageNode`` reads it too): the pass's ``u_source_uv``, over the item's own rect.
- At rest nothing is drawn again: the layer's target is retained and the core records only when the photo, the placement
  or the item's size changed; Qt composites the retained texture, opaque, in its opaque pass as it does the retained
  image node (``opaque``), and the frame driver records the layer before every other surface (``layer``, D5.2).
- Fade, never vanish: the layer fades in with its first photo and out when the item's image goes or the core's content
  fails; a failure first puts the item's degraded display under it (``on_failure``), so the layer fades to the photo
  and never stays faded out; a lost texture (a node made again) is sent again from the image the item keeps.
- Transitions (N5.2a): the item's run is drawn by the core from the transition's own product fragment (its pack baked
  from the Python renderer's text, ``transition_pack_path``), as data: the two photos are the item's two texture slots
  (the destination uploaded into the other one by its job), every value is the Python renderer's own
  (``FullscreenPassRenderer.block_values``) less the core's members, and the run's clock is the window's
  ``afterAnimating`` while the run lasts (the frame Qt Quick is preparing, as the Python renderer samples the run at its
  render): nothing is connected and nothing is drawn again at rest. Beam's sparks (N5.2b's leftover) follow its
  fragment as instanced quads of their own vertex stage (``transition_program``'s ``instanced``), in the run's program
  only while its Sparks switch is on. N5.2c: a 3D transition (``NativeScenePasses``: Blinds, Cube Turn, Depth Card
  Cascade, Jigsaw) is drawn as its scene (``scene_program``: N4.j's photo environment, its passes and meshes into one
  scene target, the opaque composite), its values the Python renderer's ``scene_values``; the frames its Python
  renderer draws as one photograph exactly are the background's own program on that slot, switched only when what is
  shown changes. A transition with no pass on the core is drawn as
  Crossfade. At the run's end the slots swap and the background's pass draws the destination (the run's last frame is
  the destination itself: no pop).

GUI thread only. Events, never timers: the item's size changes, the window's ``afterSynchronizing`` (once, while the
layer waits for its window's framebuffer), ``afterRendering`` (once after a change, to read the core's verdict) and
``afterAnimating`` (every frame of a run only).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Callable

from core.logging.logger import get_logger
from core.shader_preparation.labels import PHOTO, transition_label
from rendering.quick import shader_notes

logger = get_logger(__name__)

#: The layer's texture and its pass (``background_layer.frag``'s sampler and block).
TEXTURE = "photo"
PASS_NAME = "background_layer"
SAMPLER = "uPhoto"
#: N5.2a: the photo a transition reveals is held in the other slot; at the run's end the slots swap (the destination
#: becomes the photo drawn, with no second upload). A transition's fragment samples the two by its own names.
NEXT_TEXTURE = "photo_next"
OLD_SAMPLER = "uOldTex"
NEW_SAMPLER = "uNewTex"
#: Drawn where a run's transition has no pass on the core (the backend's fallback, ``transition_registry``).
FALLBACK_TRANSITION = "crossfade"
#: N5.2c: a scene's target (its passes draw into it; the opaque composite lays it onto the layer) and its photo
#: environment step (its mipped copy is "<step>.environment").
SCENE_TARGET = "scene"
SCENE_ENVIRONMENT = "environment"
#: N5.2d (N4.i): the trails' ghost buffer, the motion blur's gathered scene, its tile image, and a run's motion table
#: (Crumble's, an item texture sent with the run's meshes).
SCENE_GHOSTS = "ghosts"
SCENE_BLURRED = "blurred"
SCENE_MOTION_TILES = "motion_tiles"
SCENE_MOTION_TABLE = "motion_table"
SCENE_BLOOM = "scene_bloom"                 # N5.2e: the bloom step (its glow "scene_bloom.glow")
SCENE_SOURCE_ENVIRONMENT = "environment_source"   # N5.2f: the old picture's environment step
#: The frame trace's records of a run on the layer (``FrameTraceEvent.NATIVE_TRANSITION_TICK`` / ``_END``; a test holds
#: them equal).
_TRACE_TICK, _TRACE_END = 81, 82
_TRACE_WAITING_KEPT = 83                 # FrameTraceEvent.NATIVE_TRANSITION_WAITING_KEPT (ABI 39's waiting_kept)
_TRACE_DRAW, _TRACE_OUTCOME = 89, 90


def _other_slot(slot: str) -> str:
    return NEXT_TEXTURE if slot == TEXTURE else TEXTURE


def _fade_ms() -> int:
    """The layer fades in with its first photo and out when it goes (fade, never vanish): the Visualizer's activation
    fade, the product's fade for a surface that appears (read lazily, so importing this module stays light)."""
    from widgets.spotify_visualizer.quick_display_visualizer_owner import ACTIVATION_SCENE_FADE_DURATION_S

    return round(ACTIVATION_SCENE_FADE_DURATION_S * 1000.0)


def _read(*paths: Path) -> tuple[bytes, ...]:
    """The packs' bytes, from memory after their first read while their files stay the same (``shader_packs``): a run's
    start and end read no file on the GUI thread."""
    from rendering.native.shader_packs import read_pack

    return tuple(read_pack(path, "run tools/regen_qrc.py --shaders") for path in paths)


def background_layer_pack_path() -> Path:
    """The pass's fragment pack, baked beside its source by ``tools/regen_qrc.py --shaders`` (the frozen build ships the
    folder with the QML)."""
    from rendering.quick.bootstrap import quick_qml_root

    return quick_qml_root() / "shaders" / "background_layer.frag.qsb"


def background_layer_program(pack: bytes | None = None, texture: str = TEXTURE) -> list:
    """The layer's one pass: the photo (the item's texture ``texture``) over the whole target, replacing it (the photo
    is opaque), sampled linearly with no mips and clamped, as the retained image node samples it."""
    from rendering.native.mode import ModePass, PassSampler

    data = _read(background_layer_pack_path())[0] if pack is None else bytes(pack)
    return [ModePass(PASS_NAME, data, "replace", (PassSampler(SAMPLER, texture, "linear", "clamp", "none"),))]


def transition_pack_path(transition_id: str) -> Path:
    """A fullscreen transition's fragment pack, baked from its Python renderer's own fragment by ``tools/regen_qrc.py
    --shaders`` (shipped with the QML folder)."""
    from rendering.quick.bootstrap import quick_qml_root

    return quick_qml_root() / "shaders" / "transitions" / f"{transition_id}.frag.qsb"


def instanced_pack_paths(name: str) -> tuple[Path, Path]:
    """An instanced pass's vertex and fragment packs (N5.2b's leftover, ``NativeQuadInstances``), baked from its Python
    renderer's own texts beside the transitions' fragment packs."""
    folder = transition_pack_path(name).parent
    return folder / f"{name}.vert.qsb", folder / f"{name}.frag.qsb"


def scene_pack_paths(transition_id: str, pass_name: str) -> tuple[Path, Path]:
    """N5.2c: a scene pass's vertex and fragment packs (``NativeScenePasses``), baked from its Python renderer's own
    texts beside the transitions' fragment packs as ``<transition>_<pass>``."""
    folder = transition_pack_path(transition_id).parent
    stem = f"{transition_id}_{pass_name}"
    return folder / f"{stem}.vert.qsb", folder / f"{stem}.frag.qsb"


def native_transition_renderer(transition_id: str) -> Any:
    """The Python renderer whose values the core's passes read, when the core draws ``transition_id`` (a fragment
    pass, ``NativeFragmentPass``, with its pack shipped, and the packs of every instanced pass it may draw; N5.2c: a
    scene, ``NativeScenePasses``, with the packs of every pass it may draw); None otherwise."""
    from rendering.quick.transitions.fullscreen_pass import NativeFragmentPass
    from rendering.quick.transitions.implementation_registry import resolve_quick_transition_renderer
    from rendering.quick.transitions.native_scene import NativeScenePasses

    try:
        renderer = resolve_quick_transition_renderer(transition_id, enabled_transition_ids=frozenset({transition_id}))
    except ValueError:
        return None                                               # not a transition the product knows
    if isinstance(renderer, NativeScenePasses):
        shipped = all(path.is_file() for p in renderer.native_scene_passes() if not p.core_triangle
                      for path in scene_pack_paths(transition_id, p.name))
        shipped = shipped and all(path.is_file() for population in renderer.native_scene_populations()
                                  for path in population_pack_paths(transition_id, population))
        shared = all(shared_pack_path(name.rsplit(".", 1)[0], "." + name.rsplit(".", 1)[1]).is_file()
                     for name in _motion_post_names())
        return renderer if shipped and shared else None
    if not transition_pack_path(transition_id).is_file() or not isinstance(renderer, NativeFragmentPass):
        return None
    shipped = all(path.is_file() for p in renderer.instanced_passes for path in instanced_pack_paths(p.name))
    # N5.2g: and every compute pack its field recipes name (``native_field_sources``).
    field_sources = getattr(renderer, "native_field_sources", None)
    if field_sources is not None:
        folder = transition_pack_path(transition_id).parent
        shipped = shipped and all((folder / f"{name}.qsb").is_file() for name in field_sources())
    return renderer if shipped else None


def run_pack_sets(renderer: Any) -> list[tuple[Path, ...]]:
    """Every pack a run of ``renderer`` (``native_transition_renderer``'s) may read, a program a set: a fragment pass
    drawn by the core's triangle as its fragment pack alone, a pass with its own vertex stage as (vertex, fragment), a
    compute entry as its pack alone. From the renderer's run-free pass lists (every scene variant's passes, populations
    and the shared post passes; a fragment renderer's own pack, its instanced passes and its fields' compute packs), so
    no run is needed."""
    from rendering.quick.transitions.native_scene import NativeScenePasses

    sets: list[tuple[Path, ...]] = []
    if isinstance(renderer, NativeScenePasses):
        transition_id = renderer.transition_id
        for p in renderer.native_scene_passes():
            if getattr(p, "core_triangle", False):
                sets.append((shared_pack_path(p.name, ".frag"),))
            else:
                sets.append(scene_pack_paths(transition_id, p.name))
        for population in renderer.native_scene_populations():
            sets.extend((path,) for path in population_pack_paths(transition_id, population))
        for name in _motion_post_names():
            stem, suffix = name.rsplit(".", 1)
            sets.append((shared_pack_path(stem, "." + suffix),))
        return sets
    transition_id = renderer.transition_id
    sets.append((transition_pack_path(transition_id),))
    sets.extend(instanced_pack_paths(p.name) for p in renderer.instanced_passes)
    field_sources = getattr(renderer, "native_field_sources", None)
    if field_sources is not None:
        folder = transition_pack_path(transition_id).parent
        sets.extend((folder / f"{name}.qsb",) for name in field_sources())
    return sets


def gl_warm_sets(renderer: Any) -> list[tuple[bytes, ...]]:
    """N5.2h Fix 7: every program a run of ``renderer`` may link on OpenGL (``run_pack_sets``), as the core's warmer takes
    them (``NativeCore.gl_shader_warm``). The core's own built-ins (clear, capture, resolves, bloom, composite,
    environment) are shared by every program and linked once."""
    return [_read(*paths) for paths in run_pack_sets(renderer)]


def scene_program(renderer: Any, scene: Any, old: str, new: str, destination_size: tuple[int, int],
                  pixels: tuple[int, int] | None = None, source_size: tuple[int, int] | None = None) -> tuple:
    """N5.2c: the program of a run's scene (``NativeScene``): N4.j's photo environment of the new picture (when a pass
    reads it), each pass into the scene target (colour RGBA8 cleared to opaque black and D32F depth, the run's
    samples: the Python renderer's ``SceneTarget`` scope, or Quick's framebuffer, which a one-sample target copies
    exactly), then the opaque composite onto the layer. Returns (passes, targets, images).

    N5.2d (N4.i; ``Current_Plan.md`` N5.2d's design): with motion blur the scene target also holds the velocity, one
    RGBA16F attachment (``velocity``: QRhi has no RG16F; its .xy the half floats of Python's RG16F, cleared to no
    motion), written by the passes that move (the others mask it, Python's ``velocity_writes``); then the tile max (a
    compute entry triggered by every drawn record, into the ``motion_tiles`` image of Python's tile counts for the item's ``pixels``), the gather into ``blurred`` and
    the composite of that. With trails each ghost pass (target ``ghosts``) is drawn once a ghost into an R8 buffer,
    MAX-blended, and the edges are a pass of the scene's list."""
    from rendering.gl_programs.scene3d import SCENE3D_TRAIL_GHOSTS
    from rendering.native.mode import (BUILTIN_QUAD_MESH, BlendState, BloomStep, ComputeBinding, ComputePass,
                                       CompositeStep,
                                       EnvironmentStep, ModePass, ModeTarget, PassGeometry, PassOutput, PassSampler,
                                       StorageImage, TargetAttachment)
    from rendering.quick.scene3d.environment import environment_size
    from rendering.quick.transitions.native_scene import (MOTION_GATHER, MOTION_TILE_MAX, QUAD_MESH, ghost_pass_name,
                                                          motion_geometry)

    environment = f"{SCENE_ENVIRONMENT}.environment"
    textures = {"old": old, "new": new, "environment": environment, "motion": SCENE_MOTION_TABLE,
                "ghosts": f"{SCENE_GHOSTS}.ghost", "source_environment": f"{SCENE_SOURCE_ENVIRONMENT}.environment"}
    nearest = {"motion", "ghosts"}            # texelFetch reads, never filtered (Python's GL_NEAREST)
    mipped = {"environment", "source_environment"}
    motion = bool(getattr(scene, "motion", False))
    trails = bool(getattr(scene, "trails", False))
    passes: list = []
    if scene.environment:
        passes.append(EnvironmentStep(SCENE_ENVIRONMENT, new, environment_size(destination_size)))
    if getattr(scene, "source_environment", False):
        # N5.2f: the old picture's environment (of the source's own pixels).
        passes.append(EnvironmentStep(SCENE_SOURCE_ENVIRONMENT, old,
                                      environment_size(source_size if source_size is not None else destination_size)))
    populations = {population.draw: population for population in getattr(scene, "populations", ())}
    for population in populations.values():
        passes.extend(population_compute(renderer, population))
    # N5.2h: the ghost passes (their own R8 target, reading only the pictures and the environment) go before every
    # scene pass, so the scene target is drawn in one run: drawn between its passes, they split it into two runs, each
    # paying the multisampled attachments' resolves at its end (0.43 ms at 4K on OpenGL, 0.13 on Vulkan, for
    # crumble_both_4x), work Python never does (its framebuffer switch keeps the samples). Same pixels: nothing the
    # ghosts read is written by a scene pass.
    ghost_at = len(passes)
    for p in scene.passes:
        samplers = tuple(PassSampler(name, textures[kind], "nearest" if kind in nearest else "linear", "clamp",
                                     "linear" if kind in mipped else "none") for name, kind in p.samplers)
        blend = p.blend if isinstance(p.blend, str) else BlendState(tuple(p.blend[0]), tuple(p.blend[1]))
        target = getattr(p, "target", "scene")
        # With motion blur every pass on the scene writes its colour; only a moving one writes the velocity.
        outputs = ()
        if motion and target == "scene":
            outputs = (PassOutput(True), PassOutput(bool(getattr(p, "moves", False))))
        if getattr(p, "core_triangle", False):
            (fragment,) = _read(shared_pack_path(p.name, ".frag"))
            passes.append(ModePass(p.name, fragment, blend, samplers, target=SCENE_TARGET, outputs=outputs,
                                   viewport=getattr(p, "viewport", "content")))
            continue
        vertex, fragment = _read(*scene_pack_paths(renderer.transition_id, p.name))
        mesh = BUILTIN_QUAD_MESH if p.mesh == QUAD_MESH else p.mesh
        if p.name in populations:
            # N5.2f (N4.c): the live members, from the command the scan wrote, each reading its id and state.
            population = populations[p.name]
            # The core admits a pass with its vertex count (the command's own, uVertices, is what draws).
            geometry = PassGeometry(vertex, topology=p.topology, vertices=p.vertices,
                                    indirect=population.resource("command"), draw_count=1,
                                    storage=(("PopulationIds", population.resource("ids")),
                                             ("PopulationStates", population.resource("states"))))
        else:
            geometry = PassGeometry(vertex, topology=p.topology, vertices=p.vertices, instances=p.instances, mesh=mesh,
                                    instance_from=mesh if p.instances == "mesh" else None)
        if target == "ghosts":
            # One pass a ghost, each with its own values (<member>@<pass>): MAX-blended, no depth (trails.py).
            for age in range(SCENE3D_TRAIL_GHOSTS):
                passes.insert(ghost_at, ModePass(ghost_pass_name(p.name, age), fragment,
                                                 BlendState(("max", "one", "one"), ("max", "one", "one")), samplers,
                                                 target=SCENE_GHOSTS, geometry=geometry))
                ghost_at += 1
            continue
        passes.append(ModePass(p.name, fragment, blend, samplers, target=SCENE_TARGET, outputs=outputs,
                               depth_test="less" if p.depth else None,
                               depth_write=bool(getattr(p, "writes_depth", p.depth)), geometry=geometry))
    # N5.2e: with bloom the colour's alpha is the light each pass emits, so nothing drawn is no light (Python clears
    # to 0).
    bloom = float(getattr(scene, "bloom", 0.0) or 0.0)
    colour = [TargetAttachment("colour", "rgba8", clear=(0.0, 0.0, 0.0, 0.0 if bloom > 0.0 else 1.0))]
    targets: list = []
    images: list = []
    scene_texture = f"{SCENE_TARGET}.colour"
    if motion:
        # N5.2h: one RGBA16F, not two R16F attachments (x and y, as before): on OpenGL the pair cost 0.42 ms a 4K frame
        # at 4x for crumble_both_4x (their clearing draw, the pieces' writes and QRhi's resolve blits; a raw-GL probe of
        # the same shape: two R16F 0.86 ms, one RGBA16F 0.51, Python's RG16F 0.38). Only .xy is read (cleared to 0 as
        # Python clears its RG16F); its alpha is the colour's, so both share the one clear colour that lets OpenGL clear
        # the multisampled target by its pass (scene_targets.cpp scenePassClearColour: 0.022 ms at 4K, 0.058 by draw).
        colour += [TargetAttachment("velocity", "rgba16f", clear=(0.0, 0.0, 0.0, colour[0].clear[3]))]
        geometry = motion_geometry(pixels if pixels is not None else destination_size)
        images.append(StorageImage(SCENE_MOTION_TILES, geometry.tiles, "rgba16f"))
        velocity = (PassSampler("uVelocity", f"{SCENE_TARGET}.velocity", "nearest"),)
        passes.append(ComputePass(MOTION_TILE_MAX, *_read(shared_pack_path(MOTION_TILE_MAX, ".comp")),
                                  (ComputeBinding("uTiles", SCENE_MOTION_TILES, "image", "write"),),
                                  groups=(geometry.tiles[0], geometry.tiles[1], 1), trigger="draw", samplers=velocity))
        # N5.2e: with bloom the gather covers the allocation (Python's), whose margin the bloom chain reads.
        passes.append(ModePass(MOTION_GATHER, *_read(shared_pack_path(MOTION_GATHER, ".frag")), "replace",
                               (PassSampler("uScene", scene_texture, "nearest"), *velocity,
                                PassSampler("uTiles", SCENE_MOTION_TILES, "nearest")), target=SCENE_BLURRED,
                               viewport="allocation" if bloom > 0.0 else "content"))
        scene_texture = f"{SCENE_BLURRED}.colour"
    if bloom > 0.0:
        # N5.2e: Python's bloom chain of the (gathered) scene, its glow added by the opaque composite.
        passes.append(BloomStep(SCENE_BLOOM, scene_texture))
        passes.append(CompositeStep("scene_composite", "opaque_glow", scene_texture, f"{SCENE_BLOOM}.glow"))
    else:
        passes.append(CompositeStep("scene_composite", "opaque", scene_texture))
    targets.append(ModeTarget(SCENE_TARGET, tuple(colour), depth=True, samples=max(1, int(scene.samples))))
    if trails:
        targets.append(ModeTarget(SCENE_GHOSTS, (TargetAttachment("ghost", "r8"),)))
    if motion:
        targets.append(ModeTarget(SCENE_BLURRED, (TargetAttachment(
            "colour", "rgba8", clear=(0.0, 0.0, 0.0, 0.0 if bloom > 0.0 else 1.0)),)))
    return passes, tuple(targets), tuple(images)


def population_pack_paths(transition_id: str, population: Any) -> tuple[Path, Path]:
    """N5.2f: a population's count and scatter packs (``<transition>_<population>_count.comp.qsb`` / ``_scatter``),
    baked from its hooks with the frame block merged (``NativeScenePopulation``)."""
    folder = transition_pack_path(transition_id).parent
    stem = f"{transition_id}_{population.name}"
    return folder / f"{stem}_count.comp.qsb", folder / f"{stem}_scatter.comp.qsb"


def population_compute(renderer: Any, population: Any) -> list:
    """N5.2f (N4.c): a population's three compute entries (``population.py``'s count, scan and scatter), each triggered
    by every record that draws (the one trigger a still admits), every one of its five storage buffers bound
    read_write as N3.3's harness binds them (the packs declare all five), placed before the scene's passes: the hooks
    read no draw, so no run of passes on the scene target is split."""
    from rendering.native.mode import ComputeBinding, ComputePass
    from rendering.quick.transitions.native_scene import POPULATION_BLOCKS, POPULATION_SCAN

    bindings = tuple(ComputeBinding(block, population.resource(suffix), "buffer", "read_write")
                     for block, suffix in POPULATION_BLOCKS)
    count, scatter = _read(*population_pack_paths(renderer.transition_id, population))
    groups = (population.resource("groups"), 1, 1)
    return [ComputePass(population.resource("count"), count, bindings, groups=groups, trigger="draw"),
            ComputePass(population.resource("scan"), *_read(shared_pack_path(POPULATION_SCAN, ".comp")), bindings,
                        groups=(1, 1, 1), trigger="draw"),
            ComputePass(population.resource("scatter"), scatter, bindings, groups=groups, trigger="draw")]


def scene_storage(scene: Any) -> tuple:
    """N5.2f: the storage buffers of a scene's populations (each its five, sized by its settings; the command read as
    indirect commands), created zeroed by the core and released with the program that declares them."""
    from rendering.native.mode import StorageBuffer

    buffers: list = []
    for population in getattr(scene, "populations", ()):
        buffers += [StorageBuffer(population.resource("counts"), population.resource("group_bytes")),
                    StorageBuffer(population.resource("offsets"), population.resource("group_bytes")),
                    StorageBuffer(population.resource("command"), 16, indirect=True),
                    StorageBuffer(population.resource("ids"), population.resource("id_bytes")),
                    StorageBuffer(population.resource("states"), population.resource("state_bytes"))]
    return tuple(buffers)


def _motion_post_names() -> tuple[str, ...]:
    from rendering.quick.transitions.native_scene import motion_post_sources, population_scan_sources

    return tuple(motion_post_sources()) + tuple(population_scan_sources())


def shared_pack_path(name: str, suffix: str) -> Path:
    """N5.2d: a shared post pass's pack (``native_scene.motion_post_sources``), beside the transitions' packs."""
    return transition_pack_path(name).parent / f"{name}{suffix}.qsb"


def scene_mesh(mesh: Any) -> tuple:
    """N5.2c: a run's mesh (``NativeSceneMesh``) as ``NativeMode.mesh`` takes it: (vertices, layout, instances,
    instance layout)."""
    from rendering.native.mode import MeshAttribute, RecordLayout

    def layout(attributes) -> Any:
        if not attributes:
            return None
        found, offset = [], 0
        for name, components in attributes:
            found.append(MeshAttribute(name, int(components), offset))
            offset += 4 * int(components)
        return RecordLayout(offset, tuple(found))

    return bytes(mesh.vertices), layout(mesh.attributes), (None if mesh.instances is None else bytes(mesh.instances)), \
        layout(mesh.instance_attributes)


def scene_settings(renderer: Any, run: Any, sample: Any, logical_size: tuple[float, float],
                   pixels: tuple[int, int] | None = None, scene: Any = None) -> dict:
    """N5.2c: the scene program's settings for this frame: the renderer's own values (``scene_values``, its one owner)
    less the core's members, an array given flat. N5.2d: a renderer that reads the item's device ``pixels``
    (``scene_pixels``: the motion's ``uViewport``, Pixel Accretion's grid) is given them, and a scene with motion blur
    or trails adds its post passes' values (``motion_post_values``, Python's own)."""
    from rendering.native.mode import MODE_CORE_MEMBERS
    from rendering.quick.transitions.native_scene import flat_values, motion_post_values

    if getattr(renderer, "scene_pixels", False):
        values = renderer.scene_values(run, sample, logical_size, pixels=pixels)
    else:
        values = renderer.scene_values(run, sample, logical_size)
    values = flat_values(values)
    if scene is not None and (getattr(scene, "motion", False) or getattr(scene, "trails", False)):
        values.update(motion_post_values(scene, pixels))
    if scene is not None and float(getattr(scene, "bloom", 0.0) or 0.0) > 0.0:
        values["u_bloom_strength"] = float(scene.bloom)          # N5.2e: Python's uBloomStrength (the request's bloom)
    return {name: _flat(value) for name, value in values.items() if name not in MODE_CORE_MEMBERS}


def transition_program(transition_id: str, old: str, new: str, pack: bytes | None = None,
                       instanced: tuple = (), samplers: tuple = ()) -> list:
    """The transition's fragment pass over the whole target (replace): its two pictures bound to the item's textures
    ``old`` and ``new``, in the Python renderer's sampler state (linear, clamped, no mips); then each of ``instanced``
    (``NativeQuadInstances``, the run's ``native_instanced_passes``): the built-in quad drawn its instances from its own
    vertex stage, blended over the picture as the Python renderer blends it. N5.2g: ``samplers`` (the renderer's
    ``native_samplers``: (shader name, item texture, filter)), its fields' outputs, clamped, no mips."""
    from rendering.native.mode import BUILTIN_QUAD_MESH, ModePass, PassGeometry, PassSampler

    data = _read(transition_pack_path(transition_id))[0] if pack is None else bytes(pack)
    extra = tuple(PassSampler(name, texture, filter_, "clamp", "none") for name, texture, filter_ in samplers)
    passes = [ModePass(transition_id, data, "replace",
                       (PassSampler(OLD_SAMPLER, old, "linear", "clamp", "none"),
                        PassSampler(NEW_SAMPLER, new, "linear", "clamp", "none"), *extra))]
    for extra in instanced:
        vertex, fragment = _read(*instanced_pack_paths(extra.name))
        passes.append(ModePass(extra.name, fragment, extra.blend,
                               geometry=PassGeometry(vertex, topology="triangle_strip", mesh=BUILTIN_QUAD_MESH,
                                                     vertices="mesh", instances=int(extra.instances))))
    return passes


def transition_settings(renderer: Any, run: Any, sample: Any, logical_size: tuple[float, float],
                        device_pixel_ratio: float) -> dict:
    """The pass's settings for this frame of ``run``: the Python renderer's own block values (its one owner,
    ``NativeFragmentPass.block_values``), less the members the core fills from the item (its conventions). An array
    member's elements (Surface Tension's pools, N5.2b) are given flat: the core packs them at the reflected stride."""
    from rendering.native.mode import MODE_CORE_MEMBERS

    values = renderer.run_values(run, sample, logical_size, device_pixel_ratio)
    return {name: _flat(value) for name, value in values.items() if name not in MODE_CORE_MEMBERS}


def _flat(value: Any) -> Any:
    """A value of nested sequences as one flat list of its numbers (an array of vectors); anything else as it is."""
    if not isinstance(value, (tuple, list)) or not any(isinstance(item, (tuple, list)) for item in value):
        return value
    return [number for item in value for number in (_flat(item) if isinstance(item, (tuple, list)) else (item,))]


#: N5.2g (D9 point 2): how long a run's field jobs may take before the core makes them in the frame. The run waits for
#: its first frame, so a slow job costs none of its course; the bound is for a job that never comes.
FIELD_DEADLINE_MS = 1000


#: The modules a run's start and first scene frames import lazily (``native_transition_renderer``, ``scene_program``,
#: ``scene_settings``, ``population_compute``, ``scene_storage``, ``_start_scene`` / ``_scene_frame``), so importing
#: this module stays light; the warm-up imports each at its own unit ahead of a run (the hitch rows, 22 Nov: the first
#: scene frame paid them).
_RUN_MODULES = ("rendering.gl_programs.scene3d", "rendering.native.mode", "rendering.native.composite",
                "rendering.gl_programs.mip_chain", "rendering.quick.scene3d.environment", "rendering.quick.transitions.native_scene",
                "rendering.quick.transitions.fullscreen_pass", "rendering.quick.scene3d.motion",
                "rendering.quick.scene3d.trails")
#: How many programs' packs one unit of the warm-up reads (up to eight packs, 0.3 to 0.5 ms each):
#: Crumble's fourteen take four units, not fourteen spaced frames.
_PACK_SETS_A_UNIT = 4


def _gl_warm_wanted(core: Any) -> bool:
    """N5.2h Fix 7: whether the layer's warm-up queues a run's programs to the core's OpenGL warmer: on OpenGL (Vulkan
    has its job QRhi and pipeline cache file), with a core built with the warmer (an earlier ABI 45 build has none)."""
    module = getattr(core, "module", None)
    if module is None or getattr(module, "gl_shader_warm", None) is None:
        return False
    from rendering.quick.bootstrap import quick_backend_api

    return quick_backend_api() == "opengl"


def background_layer_settings(pixel_size: tuple[int, int], logical_size: tuple[float, float]) -> dict:
    """The pass's settings for a photo of ``pixel_size`` over an item of ``logical_size``: the presenter's placement."""
    from rendering.quick.background_placement import background_placement

    return {"u_source_uv": list(background_placement(pixel_size, logical_size).source_uv)}


def background_card(logical_size: tuple[float, float], ratio: float) -> dict:
    """The layer's card (``rendering.native.mode.MODE_CARD_KEYS``): the display's background, upright, at ``ratio``,
    its own rect as its target. A transition's pass reads ``uItemSize`` from it (N5.2a; the background's own pass reads
    no card member); the maps are the item's own target's."""
    width, height = (float(v) for v in logical_size)
    ratio = float(ratio) if ratio > 0.0 else 1.0
    return {"quarters": 0, "item_size": [width, height], "oriented_size": [width, height], "dpr": ratio,
            "content_fade": 1.0, "border_width": 0.0, "window_from_target": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0],
            "item_from_window": [1.0 / ratio, 0.0, 0.0, 0.0, 1.0 / ratio, 0.0]}


def native_background_wanted(backend: str | None = None) -> bool:
    """Whether the display's background comes from the native core on ``backend`` (the process's when None): every
    backend (N5.2h: OpenGL and Vulkan, one route each, no Python presenter)."""
    if backend is None:
        from rendering.quick.bootstrap import quick_backend_api

        backend = quick_backend_api()
    return str(backend) in ("opengl", "vulkan")


class NativeBackgroundLayer:
    """One display's background layer: a native composite item in ``item`` (the ``BackgroundRenderItem``) drawing the
    photo the item hands it."""

    #: The frame driver's order for the item (``layer``): the display's background, recorded before every other surface.
    LAYER = "background"
    #: Whether it fades in and out (``transition_rehearsal`` has a layer nobody sees).
    FADES = True

    def __init__(self, core: Any, item: Any, clock_ns: Callable[[], int] = time.monotonic_ns) -> None:
        self._core = core
        self._item = item
        self._mode: Any = None
        self._image: Any = None          # the PresentationImage drawn (the item keeps it; the core's copy goes)
        self._slot = TEXTURE             # the item's texture that holds it
        # N5.2a: the run drawn (its destination in the other slot) and the per-frame clock's edge.
        self._run: Any = None
        self._renderer: Any = None
        self._next_image: Any = None
        self._clock_ns = clock_ns
        self._clock_window: Any = None
        self._fallback_logged = False
        # N5.2c: a scene run's scene (``NativeScene``), what the layer shows of it (the program drawn: the effect, or
        # one photograph by the background's own program) and the meshes it sent.
        self._scene: Any = None
        self._show: int | None = None
        self._meshes: list[str] = []
        self._run_textures: list[str] = []   # N5.2d: a scene run's own textures (Crumble's motion table)
        # N5.2g: a fragment run's fields (field recipes, ABI 43): their outputs, those not yet committed (the effect
        # waits for the ready edge naming them) and its program once the fields are in.
        self._field_textures: list[str] = []
        self._fields_pending: set[str] = set()
        self._field_program: Any = None
        # A waiting run (``TransitionRun.waiting``): the clock's nanoseconds its newest frame was given at, who is told
        # when its first frame was drawn, and the run that could not be drawn (its owner still ends it).
        self._given_ns = 0
        self._on_first_frame: Callable[[Any, int], None] | None = None
        self._undrawn_run: int | None = None
        # The hitch rows (22 Nov): the transitions the warm-up resolved, each with the packs of its run still to be read.
        self._resolved: dict[str, list[tuple[Path, ...]]] = {}
        self._gl_warmed: set[str] = set()    # N5.2h Fix 7: transition ids whose programs went to the OpenGL warmer
        self.runs = 0                    # runs the core drew
        self._waiting_kept_seen = 0      # the core's waiting_kept at the last traced run's end (--frame-trace only)
        self.ticks = 0                   # frames of a run given their progress
        self._given_progress = -1.0      # the eased progress of the run's last frame given (its frame_step's gate)
        self._settings: dict | None = None
        self._placed: tuple | None = None
        self._shown = False
        self._failure: str | None = None
        self._on_failure: Callable[[], None] | None = None   # N5.2h: the item's degraded display (on_failure)
        # After a failure the layer fades back in over the degraded photo: the clock time its fade ends (None: not
        # fading back in) and the item's callback for that edge (on_recovered).
        self._opaque_at_ns: int | None = None
        self._on_recovered: Callable[[], None] | None = None
        self._edges: dict[str, Any] = {}
        self.closed = False
        self.sent = 0                    # images handed to the core
        self.resent = 0                  # images sent again after a lost edge
        # The frame trace (``--frame-trace`` only; None otherwise: nothing recorded): a run's window for the live check's
        # transition session (NATIVE_TRANSITION_TICK at its start and each tick, NATIVE_TRANSITION_END at its end).
        from core.performance.frame_trace import current_frame_trace

        self._trace = current_frame_trace()
        screen = getattr(item, "_screen_index", -1)
        self._trace_screen = int(screen) if isinstance(screen, int) else -1
        self._trace_draws_seen = 0

    # ---------------------------------------------------------------------------------------------------- the layer

    @property
    def core(self) -> Any:
        return self._core

    @property
    def mode(self) -> Any:
        return self._mode

    def _ensure(self) -> Any:
        if self._mode is None:
            mode = self._core.mode(self._item)
            # Hidden until its first photo, then faded in; a background layer, opaque, never clipped (it is the display).
            mode.composite.set(rect=[0.0, 0.0, 0.0, 0.0], coverage=None, quarters=0, visible=False, opacity=1.0,
                               layer=self.LAYER, opaque=True)
            mode.still(True)
            mode.composite.label(PHOTO)
            mode.program(background_layer_program())
            mode.on_textures_lost(self._textures_lost)
            mode.on_meshes_lost(self._meshes_lost)                # N5.2c: a scene run's meshes after a remake
            mode.on_textures_ready(self._textures_ready)          # N5.2g: a run's fields committed (its effect starts)
            self._mode = mode
        return self._mode

    def present(self, image: Any) -> None:
        """The item's presentation image changed (``None``: it has none). Never raises: a failure fades the layer out
        and is logged once until the layer draws again."""
        if self.closed:
            return
        try:
            self._present(image)
        except Exception as exc:
            self._fail(f"the background layer could not take the image: {exc}", exc)

    def _present(self, image: Any) -> None:
        if self._run is not None:
            if image is not None and self._next_image is not None and image.identity == self._next_image.identity:
                return                                            # the run's destination: drawn at its end
            self._end_run()                                       # another picture: the run gives way to it
        if image is None:
            self._image = None
            self._hide()
            return
        mode = self._ensure()
        if self._image is None or image.identity != self._image.identity:   # the item's identity rule: one content
            mode.texture(self._slot, image.rgba8, image.pixel_size)
            self.sent += 1
        self._image = image
        self._sync(force=True)

    # ---------------------------------------------------------------------------------------------- the transition

    def rehearses(self) -> bool:
        """Whether a run's pipelines may be made ahead in this window (``transition_rehearsal``): it draws its photo and
        no run, on Vulkan (OpenGL links ahead on its warmer: ``next_warm_unit``)."""
        return not self.closed and self._run is None and self.opaque and not _gl_warm_wanted(self._core)

    def next_warm_unit(self, transition_id: str) -> Callable[[], None] | None:
        """The layer's next warm-up unit for ``transition_id`` after its renderer module's (None: nothing left, or the
        layer is closed or drawing a run, which prepares whatever is left itself): one of ``_RUN_MODULES`` not yet
        imported, else the run's first resolve (``native_transition_renderer``: the registry, the fragment and scene
        owners, the shared post passes' sources, the packs shipped), else the packs of a few of its programs not yet in
        memory (``shader_packs``: the process's, so a second display reads none again). The caller runs it at a rendered
        frame; the resolve and each read count as done once run, even if they raised (a failed optional preparation never
        strands the warm-up)."""
        if self.closed or self._run is not None:
            return None
        name = next((name for name in _RUN_MODULES if name not in sys.modules), None)
        if name is not None:
            # As an import statement runs it: PySide's import hook reads a module's source at the first statement that
            # names it, and ``importlib.import_module`` would leave that read to the run.
            return lambda: __import__(name, fromlist=("__name__",))
        key = str(transition_id)
        if key not in self._resolved:
            def unit() -> None:
                self._resolved[key] = []
                renderer = native_transition_renderer(key)
                if renderer is not None:
                    self._resolved[key] = run_pack_sets(renderer)

            return unit
        from rendering.native.shader_packs import kept

        unread = self._resolved[key] = [paths for paths in self._resolved[key] if not all(map(kept, paths))]
        if unread:
            def read() -> None:
                self._resolved[key] = unread[_PACK_SETS_A_UNIT:]
                _read(*(path for paths in unread[:_PACK_SETS_A_UNIT] for path in paths))

            return read
        if key in self._gl_warmed or not _gl_warm_wanted(self._core):
            return None

        def gl_unit() -> None:
            # N5.2h Fix 7: on OpenGL the run's programs, linked on the core's warmer thread (the first frame's stall
            # was their link on the render thread); this unit only queues the packs read before it.
            self._gl_warmed.add(key)
            renderer = native_transition_renderer(key)
            if renderer is not None:
                self._core.gl_shader_warm(gl_warm_sets(renderer))

        return gl_unit

    def transition(self, run: Any) -> None:
        """The item's transition run changed (N5.2a; ``None``: it ended). A run is drawn by the core from its own
        fragment over the photo drawn, its destination in the other slot, its progress given every frame by the
        window's ``afterAnimating`` (the run's clock, ``tick``). At its end the destination is the photo drawn (the
        slots swap; nothing is uploaded again). The same run once it has begun (``TransitionRun.begin``) only moves its
        clock. Never raises: a failure ends the run at once (the photo stays, then the destination follows as the item
        hands it over)."""
        if self.closed:
            return
        try:
            if run is None:
                self._undrawn_run = None
                self._end_run()
            elif self._run is not None and run.run_id == self._run.run_id:
                self._run = run
            elif run.run_id != self._undrawn_run:
                self._undrawn_run = None
                self._start_run(run)
        except Exception as exc:
            self._give_up(run, "The transition could not be drawn natively", exc)

    def _give_up(self, run: Any, message: str, exc: BaseException) -> None:
        """``run`` cannot be drawn: here it ends as a cut, and its owner's clock goes on without it. Never raises."""
        logger.error("[BACKGROUND][NATIVE] %s; it ends as a cut", message, exc_info=exc)
        try:
            self._end_run(failed=True)
        except Exception:
            logger.debug("[BACKGROUND][NATIVE] ending the failed transition failed", exc_info=True)
        if run is None:
            return
        self._undrawn_run = run.run_id
        if run.waiting:
            self._begin(run, int(self._clock_ns()))

    def on_first_frame(self, callback: Callable[[Any, int], None] | None) -> None:
        """Called once a waiting run's first frame was drawn, with the run and the clock's nanoseconds that frame was
        given at, or when the run can no longer be drawn: whoever owns the run lets it begin and hands it over again
        (``transition``). Without one the layer lets it begin itself."""
        self._on_first_frame = callback

    def _begin(self, run: Any, first_frame_ns: int) -> None:
        if self._on_first_frame is not None:
            self._on_first_frame(run, first_frame_ns)
        elif self._run is run:
            self._run = run.begin(first_frame_ns)

    def _begin_once_drawn(self, now: int) -> None:
        """A waiting run begins with the frame that first drew its program, given at the tick before this one: until its
        pictures are in and its pipelines stand the core keeps the old photo's frame. One whose program the core cannot
        build waits for nothing."""
        status = self._mode.composite.content_status()
        if status is None:
            return
        if status.failing or self._failure is not None:
            self._begin(self._run, now)
        elif status.program_drawn and not self._fields_pending:
            self._begin(self._run, self._given_ns)

    def _start_run(self, run: Any) -> None:
        if self._run is not None:
            self._end_run()
        from rendering.quick.transitions.native_scene import NativeScenePasses

        request = run.request
        renderer = native_transition_renderer(request.transition_id)
        transition_id = request.transition_id
        scene_run = isinstance(renderer, NativeScenePasses)          # N5.2c
        instanced = () if renderer is None or scene_run else renderer.native_instanced_passes(request.parameter_dict())
        if renderer is None:
            if not self._fallback_logged:
                logger.warning("[BACKGROUND][NATIVE] %s has no pass on the core; drawn as %s", transition_id,
                               FALLBACK_TRANSITION)
                self._fallback_logged = True
            transition_id, renderer = FALLBACK_TRANSITION, native_transition_renderer(FALLBACK_TRANSITION)
        mode = self._ensure()
        if self._image is None or request.source_image.identity != self._image.identity:
            mode.texture(self._slot, request.source_image.rgba8, request.source_image.pixel_size)
            self._image = request.source_image
            self.sent += 1
        other = _other_slot(self._slot)
        destination = request.destination_image
        mode.texture(other, destination.rgba8, destination.pixel_size)
        self.sent += 1
        self._run, self._renderer, self._next_image = run, renderer, destination
        self._given_ns = int(self._clock_ns())
        mode.composite.label(transition_label(transition_id))    # before its fields, which go before its program
        self._trace_draws_seen = 0
        if scene_run:
            self._start_scene(mode, run, renderer)
        else:
            samplers = tuple(getattr(renderer, "native_samplers", ()))
            fields = renderer.native_fields(run, self._item_pixels()) if hasattr(renderer, "native_fields") else ()
            if fields:
                # N5.2g: the fields first (by their job, or in the frame past its deadline); the old picture stays
                # drawn and the effect is given at their commit (the ready edge, D9 point 2).
                self._field_program = (transition_id, other, instanced, samplers)
                self._start_fields(mode, run, renderer, fields, other)
            else:
                mode.program(transition_program(transition_id, self._slot, other, instanced=instanced,
                                                samplers=samplers), self._frame_settings())
        self._settings = None                                     # the background's settings are given again at the end
        self.runs += 1
        self._trace_run(_TRACE_TICK, run)                         # the run's window opens before its first frame
        self._connect_clock()
        mode.update()

    def _logical(self) -> tuple[float, float]:
        return float(self._item.width()), float(self._item.height())

    def _start_fields(self, mode: Any, run: Any, renderer: Any, fields: tuple, other: str) -> None:
        """N5.2g: each of the run's fields (``NativeFieldRequest``) sent as a field recipe over its picture's slot, the
        picture's pixels for its job (the job owns its input, D9 as built point 2)."""
        folder = transition_pack_path(renderer.transition_id).parent
        held = {"old": (self._slot, self._image), "new": (other, self._next_image)}
        names: list[str] = []
        for request in fields:
            slot, image = held.get(request.role, (None, None))
            recipe = request.recipe.with_input(slot)
            mode.field(recipe.recipe, recipe.pack_bytes(folder), list(recipe.blocks),
                       pixels=None if image is None else bytes(image.rgba8),
                       size=(0, 0) if image is None else tuple(image.pixel_size), deadline_ms=FIELD_DEADLINE_MS)
            names += list(recipe.outputs)
        self._field_textures = names
        self._fields_pending = set(names)

    def _textures_ready(self, names: list[str]) -> None:
        """N5.2g: the core committed textures (the ready edge, GUI thread). Once every field of the run is in, the
        effect's program is given. Never raises."""
        if self.closed or self._run is None or not self._fields_pending or self._mode is None:
            return
        self._fields_pending.difference_update(names)
        if self._fields_pending:
            return
        try:
            self._given_ns = int(self._clock_ns())
            transition_id, other, instanced, samplers = self._field_program
            self._mode.program(transition_program(transition_id, self._slot, other, instanced=instanced,
                                                  samplers=samplers), self._frame_settings())
            self._mode.update()
        except Exception as exc:
            self._give_up(self._run, "The transition's effect could not start", exc)

    def _start_scene(self, mode: Any, run: Any, renderer: Any) -> None:
        """N5.2c: a scene run (``NativeScenePasses``): its meshes sent once, then its first frame. The layer draws the
        old picture until the effect starts (the background's program on its slot, as it draws it now)."""
        from rendering.quick.transitions.native_scene import SHOW_OLD

        scene = renderer.native_scene(run, self._logical())
        for mesh in scene.meshes:
            vertices, layout, instances, instance_layout = scene_mesh(mesh)
            mode.mesh(mesh.name, vertices, layout, instances=instances, instance_layout=instance_layout)
            self._meshes.append(mesh.name)
        for texture in getattr(scene, "textures", ()):           # N5.2d: Crumble's motion table
            mode.texture(SCENE_MOTION_TABLE, texture.pixels, texture.size, format=texture.format)
            self._run_textures.append(SCENE_MOTION_TABLE)
        self._scene = scene
        self._show = SHOW_OLD
        self._scene_frame(self._sample())

    def _scene_frame(self, sample: Any) -> None:
        """N5.2c: this frame of a scene run: the effect's program with this frame's values (only its settings once it
        is drawn), or one of the two photographs exactly by the background's own program (the frames the Python
        renderer draws as the plain picture), switched only when what is shown changes."""
        from rendering.quick.transitions.native_scene import SHOW_EFFECT, SHOW_OLD

        run, renderer, mode = self._run, self._renderer, self._mode
        show = renderer.scene_show(run, sample)
        logical = self._logical()
        if show == SHOW_EFFECT:
            pixels = self._item_pixels()
            settings = scene_settings(renderer, run, sample, logical, pixels, self._scene)
            if self._show != SHOW_EFFECT:
                passes, targets, images = scene_program(renderer, self._scene, self._slot, _other_slot(self._slot),
                                                        self._next_image.pixel_size, pixels,
                                                        source_size=self._image.pixel_size)
                mode.program(passes, settings, targets=targets, images=images, buffers=scene_storage(self._scene))
            else:
                mode.settings(settings)
        elif show != self._show:
            slot, image = ((self._slot, self._image) if show == SHOW_OLD
                           else (_other_slot(self._slot), self._next_image))
            mode.program(background_layer_program(texture=slot), background_layer_settings(image.pixel_size, logical))
        self._show = show

    def _item_pixels(self) -> tuple[int, int]:
        """N5.2d: the item's device pixels (Python's frame viewport: the motion's ``uViewport`` and the scene's
        allocation), from the window's own ratio once read, else its device pixel ratio."""
        width, height = self._logical()
        ratio = self._pixel_ratio() if self._mode is not None else None
        if ratio is None:
            window = self._item.window()
            dpr = float(window.effectiveDevicePixelRatio()) if window is not None else 1.0
            ratio = (dpr, dpr)
        return max(1, round(width * ratio[0])), max(1, round(height * ratio[1]))

    def _sample(self) -> Any:
        return self._run.sample(self._clock_ns())

    def _frame_settings(self, sample: Any = None) -> dict:
        if sample is None:
            sample = self._sample()
        self._given_progress = float(sample.eased_progress)
        logical = (float(self._item.width()), float(self._item.height()))
        window = self._item.window()
        ratio = float(window.effectiveDevicePixelRatio()) if window is not None else 1.0
        return transition_settings(self._renderer, self._run, sample, logical, ratio)

    def tick(self) -> None:
        """The run's clock (the window's ``afterAnimating``, GUI thread, once per frame while a run is drawn): this
        frame's progress and time, as the Python renderer samples the run at its render. A waiting run begins at the
        first frame after the one that drew it: that one was given a frame before, so the course goes on from it by one
        frame's step. Never raises."""
        if self.closed or self._run is None or self._mode is None:
            return
        try:
            now = int(self._clock_ns())
            if self._run.waiting:
                self._begin_once_drawn(now)
                if self._run is None:
                    return
            self._given_ns = now
            if self._scene is not None:
                self._scene_frame(self._run.sample(now))          # N5.2c
            elif not self._fields_pending:
                sample = self._run.sample(now)
                step = self._run.request.frame_step
                if (step > 0.0 and not sample.complete and not self._run.waiting
                        and abs(float(sample.eased_progress) - self._given_progress) < step):
                    return    # the imposed Crossfade moved under half a level: this frame would look the same
                self._mode.settings(self._frame_settings(sample))
            # N5.2g: while the fields are pending the old picture stays; the frame asked below lets the core see their
            # job's deadline.
            self._mode.update()
            self.ticks += 1
            self._trace_run(_TRACE_TICK, self._run)
            if self._trace is not None:
                try:
                    # Observe the previous render's counter on this existing GUI
                    # clock edge. Do not create another queued Qt receiver lifetime.
                    self._trace_transition_draw(self._mode.composite.content_status())
                except Exception:
                    pass
        except Exception as exc:
            self._give_up(self._run, "The transition's frame could not be given", exc)

    def _trace_run(self, event: int, run: Any) -> None:
        """One record of the run's window in the frame trace (``--frame-trace`` only); never raises."""
        if self._trace is None or run is None:
            return
        try:
            self._trace.record(event, screen_index=self._trace_screen, revision=self.ticks, auxiliary=int(run.run_id))
        except Exception:
            pass                                                  # a diagnostic record never stops the run

    def _waiting_kept(self) -> int | None:
        """The core's ``waiting_kept`` (ABI 39), read only with a frame trace sink (a diagnostic: nothing at rest)."""
        if self._trace is None or self._mode is None:
            return None
        try:
            value = self._mode.state().get("waiting_kept")
        except Exception:
            return None
        return int(value) if isinstance(value, (int, float)) else None

    def _trace_waiting_kept(self, run: Any) -> None:
        """The run's records kept while it waited for its textures (``NATIVE_TRANSITION_WAITING_KEPT``), read once at
        its end, after its END record (outside its window: the core's state read at a run's start stalled the run, A/B
        22 Nov, max gap 136 ms with it against 43 without), against the last traced run's end; never raises."""
        end = self._waiting_kept() if run is not None else None
        if end is None:
            return
        start, self._waiting_kept_seen = self._waiting_kept_seen, end
        try:
            self._trace.record(_TRACE_WAITING_KEPT, screen_index=self._trace_screen, revision=end - start,
                               auxiliary=int(run.run_id))
        except Exception:
            pass

    def _end_run(self, *, failed: bool = False) -> None:
        run, self._run = self._run, None
        self._trace_run(_TRACE_END, run)
        if self._trace is not None and run is not None:
            try:
                complete = not failed and self._failure is None and run.sample(self._clock_ns()).complete
                self._trace.record(_TRACE_OUTCOME, screen_index=self._trace_screen,
                                   revision=int(complete), auxiliary=int(run.run_id))
            except Exception:
                pass
        self._trace_waiting_kept(run)
        self._disconnect_clock()
        self._renderer = None
        meshes, self._meshes = self._meshes, []                   # N5.2c: a scene run's, removed once not drawn
        run_textures, self._run_textures = self._run_textures, []  # N5.2d: likewise
        run_textures += self._field_textures                       # N5.2g: the run's fields, likewise
        self._field_textures, self._fields_pending, self._field_program = [], set(), None
        self._scene = self._show = None
        if run is None or self._mode is None:
            self._next_image = None
            return
        destination, self._next_image = self._next_image, None
        previous = self._slot
        if destination is not None:
            self._slot, self._image = _other_slot(previous), destination
        if self._image is None:
            return
        settings = background_layer_settings(self._image.pixel_size,
                                             (float(self._item.width()), float(self._item.height())))
        self._mode.composite.label(PHOTO)
        self._mode.program(background_layer_program(texture=self._slot), settings)
        self._settings = settings
        shader_notes.quiet_moment()                               # the transition is over, and its photo stands
        if destination is not None:
            self._mode.remove_texture(previous)                   # the source goes once the destination is drawn
        for name in meshes:
            self._mode.remove_mesh(name)                          # N5.2c: after the program that drew them went
        for name in run_textures:
            self._mode.remove_texture(name)                       # N5.2d: likewise
        self._sync(force=True)

    def _connect_clock(self) -> None:
        window = self._item.window()
        if window is None or self._clock_window is window:
            return
        self._disconnect_clock()
        window.afterAnimating.connect(self.tick)
        self._clock_window = window

    def _disconnect_clock(self) -> None:
        window, self._clock_window = self._clock_window, None
        if window is None:
            return
        try:
            window.afterAnimating.disconnect(self.tick)
        except (RuntimeError, TypeError):
            pass

    def geometry_changed(self) -> None:
        """The item's size changed (or its window's pixels): the layer is placed again. Never raises."""
        if self.closed or self._mode is None:
            return
        try:
            self._sync(force=False)
        except Exception as exc:
            self._fail(f"the background layer could not be placed: {exc}", exc)

    def _sync(self, *, force: bool) -> None:
        mode = self._mode
        image = self._image
        if mode is None or image is None:
            return
        width, height = float(self._item.width()), float(self._item.height())
        changed = force
        settings = background_layer_settings(image.pixel_size, (width, height))
        if self._run is None and settings != self._settings:      # a run's pass takes its own settings (tick)
            mode.settings(settings)
            self._settings = settings
            changed = True
        placed = (width, height, self._pixel_ratio())
        if placed != self._placed or force:
            changed = True
            if width > 0.0 and height > 0.0:
                window = self._item.window()
                ratio = placed[2][0] if placed[2] is not None else (
                    float(window.effectiveDevicePixelRatio()) if window is not None else 1.0)
                mode.card(background_card((width, height), ratio))       # unchanged: records nothing
            config: dict = {"rect": [0.0, 0.0, width, height]}
            if placed[2] is not None:
                config["pixel_ratio"] = list(placed[2])
            if not self._shown and self._failure is None and width > 0.0 and height > 0.0:
                config.update(visible=True, fade_ms=self._fade())   # fade, never vanish: in with its first photo
                self._shown = True
            mode.composite.set(**config)
            self._placed = placed
        if not changed:
            return                                                # nothing new: no frame asked for (never a loop)
        mode.update()
        self._arm("afterRendering")                               # the core's verdict, once this change has rendered

    def _pixel_ratio(self) -> tuple[float, float] | None:
        """The window's own logical-to-framebuffer ratio (audit 14 Nov, H1: not the dpr where the window's logical
        size is rounded), from the framebuffer the native item read at its last sync; None until it has read it (the
        window's device pixel ratio is used meanwhile, and the window's next synchronisation places the layer again)."""
        from rendering.native.composite import window_pixel_ratio

        window = self._item.window()
        pixels = self._mode.composite.window_pixels() if self._mode is not None else None
        if window is None or pixels is None:
            self._arm("afterSynchronizing")
            return None
        size = window.size()
        return window_pixel_ratio((float(size.width()), float(size.height())), pixels)

    def _fade(self) -> int:
        return _fade_ms() if self.FADES else 0

    def _hide(self) -> None:
        if self._mode is not None and self._shown:
            self._mode.composite.set(visible=False, fade_ms=self._fade())   # fade, never vanish
            self._shown = False

    def on_failure(self, callback: Callable[[], None] | None) -> None:
        """N5.2h: called once per failure (the core's verdict or a step that raised), before the layer fades out: the
        item shows the degraded display under it, so the layer fades to the photo, never to nothing."""
        self._on_failure = callback

    def on_recovered(self, callback: Callable[[], None] | None) -> None:
        """N5.2h: called once when a layer that failed has faded back in over the degraded photo (fully opaque, on the
        frame edge after its fade ended): the item's degraded node goes then, with nothing visible changing."""
        self._on_recovered = callback

    @property
    def failed(self) -> bool:
        return self._failure is not None

    @property
    def drawing(self) -> bool:
        """Shown and not failed (it draws the photo)."""
        return self._shown and self._failure is None

    @property
    def opaque(self) -> bool:
        """Drawing and, after a failure, faded fully back in (the degraded photo under it is covered)."""
        return self.drawing and (self._opaque_at_ns is None or self._clock_ns() >= self._opaque_at_ns)

    def photo_drawn(self) -> bool:
        """Whether the layer, shown with a photo and not failed, has had a frame recorded with its passes: the core
        counts a draw only once every texture the program reads is in (``ModeContent::record``: ``m_draw &&
        withPasses``), so a layer still waiting for its first photo's upload has drawn nothing. The reveal's input
        (N5.2h audit item 1), read at frame swaps until it is true: one C call, nothing at rest."""
        if self.closed or self._mode is None or self._image is None or not self.drawing:
            return False
        try:
            status = self._mode.composite.content_status()
        except Exception:
            return False
        return status is not None and int(status.draws) > 0 and not status.failing

    def _fail(self, message: str, exc: BaseException | None = None) -> None:
        first = self._failure is None
        if first:
            logger.error("[BACKGROUND][NATIVE] %s; the layer fades out to the degraded display until it draws again",
                         message, exc_info=exc)
        self._failure = message
        self._opaque_at_ns = None                  # a fade back in that was running is over
        callback = self._on_failure
        if first and callback is not None:
            try:
                callback()
            except Exception:
                logger.debug("[BACKGROUND][NATIVE] the failure's degraded display failed", exc_info=True)
        try:
            self._hide()
        except Exception:
            logger.debug("[BACKGROUND][NATIVE] fading the layer out failed", exc_info=True)

    def _verdict(self) -> None:
        """After a change rendered: a content that failed to build fades the layer out; one that draws again (after a
        failure) fades it back in."""
        if self._mode is None:
            return
        status = self._mode.composite.content_status()
        if status is not None:
            if status.failing:
                self._fail(f"the background layer's content failed to build ({status.failures} failure(s))")
            elif self._failure is not None and status.draws > 0 and self._image is not None:
                logger.info("[BACKGROUND][NATIVE] The background layer draws again; it fades back in")
                self._failure = None
                self._opaque_at_ns = self._clock_ns() + self._fade() * 1_000_000
                self._sync(force=True)
        self._settle_recovery()

    def _trace_transition_draw(self, status: Any) -> None:
        """Observe existing native counters only with a trace; missing evidence cannot alter rendering."""
        if self._trace is None or self._run is None:
            return
        try:
            if (status.failing or self._fields_pending
                    or int(status.draws) <= self._trace_draws_seen):
                return
            self._trace_draws_seen = int(status.draws)
            sample = self._sample()
            from rendering.quick.transitions.native_scene import SHOW_EFFECT
            if (0.05 < sample.linear_progress < 0.95
                    and (self._scene is None or self._show == SHOW_EFFECT)):
                self._trace.record(_TRACE_DRAW, screen_index=self._trace_screen,
                                   revision=int(status.draws), auxiliary=int(self._run.run_id))
        except Exception:
            pass

    def _settle_recovery(self) -> None:
        """A layer fading back in over the degraded photo: the frame edge repeats (the fade renders frames, so it fires)
        until the fade has ended, then the item is told once that the layer is opaque."""
        if self._opaque_at_ns is None or self._failure is not None:
            return
        if self._clock_ns() < self._opaque_at_ns:
            self._arm("afterRendering")
            return
        self._opaque_at_ns = None
        callback = self._on_recovered
        if callback is not None:
            try:
                callback()
            except Exception:
                logger.debug("[BACKGROUND][NATIVE] the recovery's degraded display step failed", exc_info=True)

    def _textures_lost(self, names: list[str]) -> None:
        """The core lost the photo's texture (a node made again): it is sent again from the image the item keeps."""
        if self.closed or self._mode is None:
            return
        held = {self._slot: self._image, _other_slot(self._slot): self._next_image}
        lost = [(name, held[name]) for name in names if held.get(name) is not None]
        # N5.2d: a scene run's own texture (Crumble's motion table), sent again from the run's scene.
        tables = [t for t in getattr(self._scene, "textures", ()) if SCENE_MOTION_TABLE in names
                  and SCENE_MOTION_TABLE in self._run_textures]
        if not lost and not tables:
            return
        try:
            for name, image in lost:
                self._mode.texture(name, image.rgba8, image.pixel_size)
                self.resent += 1
            for table in tables:
                self._mode.texture(SCENE_MOTION_TABLE, table.pixels, table.size, format=table.format)
                self.resent += 1
            self._mode.update()
        except Exception as exc:
            self._fail(f"the background layer could not send its photo again: {exc}", exc)

    def _meshes_lost(self, names: list[str]) -> None:
        """N5.2c (playbook checklist 13): a content made again mid-run has nothing to upload the scene's meshes from:
        they are sent again from the run's scene and the run goes on (the photographs come back by ``_textures_lost``,
        the photo environment is the core's own and is drawn again once its photograph is). Never raises."""
        if self.closed or self._mode is None or self._scene is None:
            return
        held = {mesh.name: mesh for mesh in self._scene.meshes}
        lost = [held[name] for name in names if name in held and name in self._meshes]
        if not lost:
            return
        try:
            for mesh in lost:
                vertices, layout, instances, instance_layout = scene_mesh(mesh)
                self._mode.mesh(mesh.name, vertices, layout, instances=instances, instance_layout=instance_layout)
                self.resent += 1
            self._mode.update()
        except Exception as exc:
            self._give_up(self._run, "The transition's meshes could not be sent again", exc)

    # ---------------------------------------------------------------------------------------------------- the edges

    def _arm(self, signal: str) -> None:
        from rendering.quick.visualizer.native_route import _WindowEdge

        window = self._item.window()
        if window is None:
            return
        edge = self._edges.get(signal)
        if edge is None:
            edge = self._edges[signal] = _WindowEdge(signal, lambda s=signal: self._edge_fired(s))
        edge.arm(window)

    def _edge_fired(self, signal: str) -> None:
        if self.closed:
            return
        try:
            if signal == "afterRendering":
                self._verdict()
            else:
                self._sync(force=False)
        except Exception as exc:
            self._fail(f"the background layer's {signal} edge failed: {exc}", exc)

    def close(self) -> None:
        """The layer goes with its display generation (before the scene root is deleted). Idempotent."""
        if self.closed:
            return
        self.closed = True
        self._disconnect_clock()
        self._run = self._renderer = self._next_image = None
        self._scene = self._show = None                           # N5.2c: its meshes go with the mode
        self._meshes = []
        self._field_textures, self._fields_pending, self._field_program = [], set(), None   # N5.2g
        for edge in self._edges.values():
            try:
                edge.close()
            except Exception:
                pass
        mode, self._mode = self._mode, None
        self._image = None
        if mode is not None:
            try:
                mode.retire()                     # the lost listener goes with it (audit N38 L4)
            except Exception:
                logger.debug("[BACKGROUND][NATIVE] retiring the layer failed", exc_info=True)
            mode.composite.destroy()

    def state(self) -> dict:
        """The layer's composite and content (the harness's and the rehearsal's reading)."""
        if self._mode is None:
            return {"made": False, "closed": self.closed}
        return {"made": True, "closed": self.closed, "shown": self._shown, "failure": self._failure,
                "sent": self.sent, "resent": self.resent, "slot": self._slot,
                "run": None if self._run is None else self._run.run_id, "runs": self.runs, "ticks": self.ticks,
                "clock_connected": self._clock_window is not None, "composite": self._mode.composite.state(),
                "mode": self._mode.state()}


def attach_native_background(item: Any, backend: str | None = None) -> NativeBackgroundLayer | None:
    """On the native background's backend: the layer of ``item`` (a ``BackgroundRenderItem``) from the process's native
    core (``rendering.quick.bootstrap.native_core``). Elsewhere None, and nothing is created."""
    if not native_background_wanted(backend):
        return None
    from rendering.quick.bootstrap import native_core

    from rendering.quick.bootstrap import window_hosted

    core = native_core()
    if core is None:
        raise RuntimeError("the native background layer needs the native core (start_quick_backend)")
    if not window_hosted(item.window()):
        raise RuntimeError("the item's window is not hosted on the native core (its degraded display)")
    return NativeBackgroundLayer(core, item)


__all__ = ["FALLBACK_TRANSITION", "NEW_SAMPLER", "NEXT_TEXTURE", "NativeBackgroundLayer", "OLD_SAMPLER", "PASS_NAME",
           "SAMPLER", "TEXTURE", "attach_native_background", "background_card", "background_layer_pack_path",
           "background_layer_program",
           "background_layer_settings", "instanced_pack_paths", "native_background_wanted", "native_transition_renderer",
           "SCENE_ENVIRONMENT", "SCENE_TARGET", "scene_mesh", "scene_pack_paths", "scene_program", "scene_settings",
           "transition_pack_path", "transition_program", "transition_settings"]
