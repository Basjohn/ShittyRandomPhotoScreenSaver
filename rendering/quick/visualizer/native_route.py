"""The Visualizer's native route (N2.5 box 7; D10 point 4; NF): on either API the Visualizer
item draws nothing itself; every mode's frames are drawn by the native core's item in its content host.

Route (N2.5 box 1): ``VisualizerRenderItem`` keeps everything the scene and its owner read from it (the bound
identity, the committed presentation record, the prewarm and drop edges); with a route attached it never creates a
render node, and each of its GUI-thread update requests becomes the route's ``sync``: the same take the Python item
makes at its sync (``admit_at_sync``, ``take_for_render`` under the committed record), published as the mode's
fixed-layout record (``spectrum_native_schema``) into a frame stream the route owns, which the native item's packet
reader reads at its own sync on the render thread (N2.3: one consuming reader at the accept edge, D2). The owner's
engine worker path reaches the same bridge, so both paths draw through one stream (the worker's own native stream,
read with no Python copy, is a later step: the owner's presentation and reveal decisions would then read the slot
head instead of the bridge).

Two kinds of native item (N5.1): Spectrum's hand-written one (N2.5) and one generic item (D12) on which every generic
mode (Spline Curve first) is drawn from its own fragment pack, its settings function (``GENERIC_MODE_SETTINGS``) and
its runtime schema's record; the route makes both at attach and retargets the generic item's program between modes.

The route's stream is created at bind (the identity's mapping), retired at unbind (the reader stores Retiring at once
and is released on the render thread at the item's next sync, D1; the name is unlinked at once, the reader's own
view stays mapped until then) and the composite goes with the route's close (before the content host retires).
GUI thread only; nothing runs at rest (a frame is published only when the bridge hands a new one).

Fade, never vanish (audit N29 M1, round 2 M2 to M5): the native item fades out on any failure (the route's own, or
the core's: a content build that failed or a run of refused frames, read from the item's status) and fades back in
when it draws again; an activation whose first frame comes late (after a failure or a wait for the window) fades in.
An activation's end is the owner's to fade (its scene and content fades): the unbind hides the item at that edge, as
the Python item stops drawing there (rule (a)). The route waits on the window's own edges, never a
timer: ``afterSynchronizing`` once the native item has read the window's framebuffer (before the first frame),
``afterRendering`` once the core has recorded what the route just changed (so a failed build is seen with no new
frame). Each is armed for one firing and re-runs the item's update, which asks for a frame only if it finds
something new.

A window that changed its size is carded for the new one in the first frame that has it: at that frame's own edge
(``frame_edge``) the size is known although nothing has been drawn at it yet, and everything a host moves in several
calls stands. What the native item reads in that frame is compared and wins.
"""
from __future__ import annotations

import dataclasses
import functools
import importlib
import struct
import sys
import threading
import uuid
import weakref
from collections.abc import Iterable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, NamedTuple

from PySide6.QtCore import QCoreApplication, QObject

from core.logging.logger import get_logger, is_viz_diagnostics_enabled
from core.performance.frame_trace import FrameTraceEvent, current_frame_trace, logical_timestamp_ns
from core.settings.scene3d_quality_features import QUALITY_FEATURES
from rendering.quick import shader_notes
from widgets.spotify_visualizer.quick_display_visualizer_owner import ACTIVATION_SCENE_FADE_DURATION_S

logger = get_logger(__name__)


class NativeHudReading(NamedTuple):
    """What the ``--perf`` HUD reads of the native route once a HUD second (``NativeVisualizerRoute.hud_reading``)."""

    mode_id: str
    composite: Any           # the bound composite: its draw count is its own (a new composite starts a new count)
    draws: int               # the core's records of it that drew a frame
    revision: int            # the last published frame's logical revision (0: none published yet)
    logical_timestamp: float


class CarriedHistory(NamedTuple):
    """A display move's held history (``NativeVisualizerRoute.take_history`` on the source, ``carry_history`` on the
    target): drawn on only by a bind of the same activation."""

    identity: Any            # the activation it belongs to (``VisualizerRenderIdentity``)
    mode_id: str
    state: Any               # the mode's held state (``GENERIC_MODE_HELD``; None: none)
    # N3.9: the source's native item whose landed storage capture the target's item takes inside the core (the GPU-held
    # history: Extruded Bubble's drift); None: none.
    storage: Any = None
    # The storage's hand-back (19 Dec): called once the target carried it or dropped it, so the source's route may let
    # its item go (``_release_history``); None with no storage lent.
    release: Callable[[], None] | None = None


def _return_history(carried: CarriedHistory) -> None:
    """A carried history that will not be drawn on: its lent item goes back to the source's route."""
    if carried.release is not None:
        carried.release()


class NativeTracePublication(NamedTuple):
    revision: int
    logical_timestamp_ns: int
    runtime_generation: int
    engine_generation: int
    activation_id: int
    mode_code: int
    bind: int
    sequence: int


class _NativeTracePublications:
    """Bounded explicit-trace provenance. Missing, conflicting or evicted entries never borrow a newer snapshot."""

    CAPACITY = 4096

    def __init__(self) -> None:
        self.composite = None
        self.binding: tuple | None = None
        self.entries: dict[tuple, NativeTracePublication | None] = {}

    def prepare(self, composite: Any, identity: Any, code: int) -> None:
        packet_identity = tuple(int(value) & 0xffffffff for value in
                                (identity.runtime_generation, identity.engine_generation, identity.activation_id, code))
        if self.composite is composite and self.binding is not None and self.binding[1:] == packet_identity:
            return
        self.reset()
        composite.enable_trace_identity(True)
        try:
            status = composite.content_status()
            if status is None or status.binds <= 0:
                raise RuntimeError("native frame trace requires a bound stream source before publication")
        except BaseException:
            composite.enable_trace_identity(False)
            raise
        self.composite = composite
        self.binding = (int(status.binds), *packet_identity)

    def remember(self, sequence: int, snapshot: Any) -> None:
        if self.binding is None:
            raise RuntimeError("native frame trace publication has no prepared stream binding")
        bind, runtime, engine, activation, code = self.binding
        key = (bind, int(sequence), runtime, engine, activation, code)
        publication = NativeTracePublication(int(snapshot.logical_revision),
                                            logical_timestamp_ns(snapshot.logical.logical_timestamp),
                                            runtime, engine, activation, code, bind, int(sequence))
        if publication.revision <= 0:
            return
        if key in self.entries and self.entries[key] != publication:
            self.entries[key] = None  # conflicting provenance remains ambiguous, even if a later value matches
        else:
            self.entries[key] = publication
        while len(self.entries) > self.CAPACITY:
            del self.entries[next(iter(self.entries))]

    def resolve(self, composite: Any, stamp: Any) -> NativeTracePublication | None:
        if composite is not self.composite or self.binding is None or stamp is None or not stamp.valid:
            return None
        key = (stamp.bind, stamp.sequence, stamp.runtime_generation, stamp.engine_generation,
               stamp.activation_id, stamp.mode_code)
        if (key[0], *key[2:]) != self.binding:
            return None
        return self.entries.get(key)

    def reset(self) -> None:
        try:
            if self.composite is not None:
                self.composite.enable_trace_identity(False)
        finally:
            self.composite = None
            self.binding = None
            self.entries.clear()


def _devcurve_settings(snapshot: Any, card: dict) -> dict:
    """Spline Curve's Settings- and card-derived members of the drawn frame (N5.1): the Python renderer's own
    ``devcurve_settings_values`` under the card's content rect (its ``frame.logical_content_rect``)."""
    from rendering.quick.visualizer.implementations.devcurve import (
        devcurve_presentation_layout,
        devcurve_settings_values,
    )

    layout = devcurve_presentation_layout(snapshot.presentation, card["content_rect"])
    return devcurve_settings_values(snapshot.logical, layout)


def _bubble_settings(snapshot: Any, card: dict) -> dict:
    """Bubble's Settings- and card-derived members of every pass (N5.1): the Python renderer's own
    ``bubble_settings_values`` (BubbleDraw) and ``bubble_ambient_settings_values`` (the ambient points' block) under the
    card's content rect, the drawn dpr and the frame's capacity zoom."""
    from rendering.quick.visualizer.implementations.bubble import (
        bubble_ambient_settings_values,
        bubble_presentation_layout,
        bubble_settings_values,
    )

    presentation = snapshot.presentation
    layout = bubble_presentation_layout(presentation, card["content_rect"], snapshot.logical.mode_state.world_scale)
    values = bubble_settings_values(snapshot.logical, layout, presentation.dpr)
    values.update(bubble_ambient_settings_values(snapshot.logical, layout, presentation.dpr))
    return values


def _oscilloscope_settings(snapshot: Any, card: dict) -> dict:
    """The Oscilloscope's Settings- and card-derived members of both its passes (N5.1): the Python renderer's own
    ``oscilloscope_settings_values`` under the card's content rect and oriented size, the drawn dpr and visual scale."""
    from rendering.quick.visualizer.implementations.oscilloscope import oscilloscope_settings_values

    presentation = snapshot.presentation
    return oscilloscope_settings_values(snapshot.logical, card["content_rect"], card["oriented_size"],
                                        presentation.dpr, presentation.uniform_visual_scale)


#: The Oscilloscope's settings function by name (its harness and tests call it directly).
OSCILLOSCOPE_SETTINGS = _oscilloscope_settings


_SHADER_PACKS: dict[str, bytes] = {}
_SHADER_PACKS_LOCK = threading.Lock()


def _mesh_stage(filename: str) -> bytes:
    """A mesh or task stage's SPIR-V beside the packs (``tools/mesh_shader_bake.py``), kept as they are."""
    return _shader_pack(filename, ".spv")


def _shader_pack(filename: str, suffix: str = ".qsb") -> bytes:
    """A pack of the Visualizer modes' shader folder (``tools/regen_qrc.py --shaders`` bakes it beside its source).
    Read from disk once per process and kept (plan 13.2t: Waveform's ~35 packs were 0.39 s of file reads on the GUI
    thread at its first draw); ``_prepare_waveform`` reads them on the pool, so the program's build takes them from
    memory. The cache's size is the packs' bytes: Waveform's come to 592 KB (measured 12 Dec), about 1 MB with the
    other modes' packs; it holds no pixels."""
    with _SHADER_PACKS_LOCK:
        kept = _SHADER_PACKS.get(filename)
    if kept is not None:
        return kept
    from widgets.spotify_visualizer import shaders

    path = Path(shaders.__file__).resolve().parent / f"{filename}{suffix}"
    if not path.is_file():
        raise FileNotFoundError(f"{path.name} is missing: run tools/regen_qrc.py --shaders")
    data = path.read_bytes()
    with _SHADER_PACKS_LOCK:
        _SHADER_PACKS[filename] = data
    return data


#: Bubble's ambient target (D14 point 6): coverage premultiplied over, light added, at the size of its content.
BUBBLE_AMBIENT_TARGET = "ambient"
#: The size the ambient target holds while the ambience's Settings are off: the smallest (one 64-pixel bucket); its two
#: passes then draw no instance (one program, never an ambience-off variant: lead, 15 Nov; D12, "Rules the first product modes set").
_AMBIENT_IDLE_SIZE = (1, 1)
#: Bubble's tile target: which bubbles can reach each 16 x 16 tile of the card's surface
#: (``bubble_tiles.frag``), six RGBA8 texels a tile (32 bubbles a texel, a bit each), read by the card's pass.
BUBBLE_TILES_TARGET = "bubble_tiles"
BUBBLE_TILE_PX = 16
BUBBLE_TILE_WORDS = 6


def bubble_tile_target_size(card_pixels: tuple[int, int]) -> tuple[int, int]:
    """The tile target's size for a card surface of ``card_pixels`` device pixels: a square grid of tiles over the
    larger side (either orientation of a turned card), two pixels past it for the surface's outward snapping, in
    64-pixel steps so it changes only at a bucket's edge. A pixel past the grid loops over every bubble (exact, as
    before), so the size is a cost alone, never a pixel."""
    from rendering.native.scene_targets import bucket_pixels

    tiles = -(-bucket_pixels(max(int(card_pixels[0]), int(card_pixels[1])) + 2) // BUBBLE_TILE_PX)
    return BUBBLE_TILE_WORDS * tiles, tiles


def _bubble_target_sizes(snapshot: Any, settings: dict) -> dict:
    """The ambient target's size: its content's (``u_ambient_px``) while the drawn frame carries ambient points (the
    simulation publishes them only while the ambience's Settings are on; its enable switches are read from the runtime's
    own settings, whose keys the frame's parameters do not share); the tile target's from the drawn card's device
    pixels (``bubble_tile_target_size``)."""
    tiles = bubble_tile_target_size(waveform_card_size(snapshot.presentation))
    if not snapshot.logical.mode_state.ambient_points:
        return {BUBBLE_AMBIENT_TARGET: _AMBIENT_IDLE_SIZE, BUBBLE_TILES_TARGET: tiles}
    width, height = settings["u_ambient_px"]
    return {BUBBLE_AMBIENT_TARGET: (int(width), int(height)), BUBBLE_TILES_TARGET: tiles}


def bubble_program(pack: bytes, sizes: dict, *, bright: bool = False) -> dict:
    """Bubble's program (N5.1): the tile pass (``bubble_tiles.frag``: which bubbles can reach each tile of the card's
    surface), the ambient points and the hero-circle mask as instanced quads into the ambient
    target (two attachments), then the card's pass sampling all three (``bubble.frag``, straight alpha over as the
    Python render host blends; its wake, ghost and hero loops visit only its tile's bubbles). ``pack``:
    ``bubble.frag``'s; ``sizes``: ``_bubble_target_sizes``."""
    from rendering.native.mode import (
        BlendState,
        MeshAttribute,
        ModePass,
        ModeStream,
        ModeTarget,
        PassGeometry,
        PassOutput,
        PassSampler,
        RecordLayout,
        TargetAttachment,
    )

    ambient = ModeTarget(BUBBLE_AMBIENT_TARGET, (TargetAttachment("coverage", "rgba8"),
                                                 TargetAttachment("light", "rgba16f")),
                         size=tuple(sizes[BUBBLE_AMBIENT_TARGET]))
    tile_size = sizes.get(BUBBLE_TILES_TARGET, (BUBBLE_TILE_WORDS, 1))
    tiles = ModeTarget(BUBBLE_TILES_TARGET, (TargetAttachment("mask", "rgba8"),), size=tuple(tile_size),
                       allocation="exact")
    points = RecordLayout(24, (MeshAttribute("aPoint", 4, 0), MeshAttribute("aOther", 2, 16)))
    occluders = RecordLayout(16, (MeshAttribute("aOccluder", 4, 0),))
    erase = BlendState(("add", "zero", "one_minus_src_alpha"), ("add", "zero", "one_minus_src_alpha"))
    passes = [
        ModePass("bubble_tiles", _shader_pack("bubble_tiles.frag"), "replace", target=BUBBLE_TILES_TARGET),
        ModePass("bubble_ambient_points", _shader_pack("bubble_ambient_points_bright.frag" if bright else "bubble_ambient_points.frag"), "premultiplied",
                 target=BUBBLE_AMBIENT_TARGET,
                 outputs=(PassOutput(True, "premultiplied"), PassOutput(True, "additive")),
                 geometry=PassGeometry(_shader_pack("bubble_ambient_points_bright.vert" if bright else "bubble_ambient_points.vert"), topology="triangle_strip",
                                       vertices=4, instance_from="ambient_points")),
        ModePass("bubble_ambient_mask", _shader_pack("bubble_ambient_mask.frag"), erase,
                 target=BUBBLE_AMBIENT_TARGET, outputs=(PassOutput(True, erase), PassOutput(True, erase)),
                 geometry=PassGeometry(_shader_pack("bubble_ambient_mask.vert"), topology="triangle_strip",
                                       vertices=4, instance_from="ambient_occluders")),
        ModePass("bubble", pack, "alpha", samplers=(
            PassSampler("u_ambient_texture", f"{BUBBLE_AMBIENT_TARGET}.coverage", "linear"),
            PassSampler("u_ambient_light", f"{BUBBLE_AMBIENT_TARGET}.light", "linear"),
            PassSampler("u_bubble_tiles", f"{BUBBLE_TILES_TARGET}.mask", "nearest"))),
    ]
    streams = [ModeStream("ambient_points", "ambient_points", "instance", points, used="ambient_point_floats"),
               ModeStream("ambient_occluders", "ambient_occluders", "instance", occluders,
                          used="ambient_occluder_floats")]
    return {"passes": passes, "targets": [tiles, ambient], "streams": streams}


def bubble_brightness_variant(snapshot: Any) -> Any:
    from rendering.quick.visualizer.implementations.bubble import bubble_brightness_enabled

    return True if bubble_brightness_enabled(snapshot.logical) else None


def bubble_brightness_program(variant: Any) -> dict:
    from rendering.native.program_values import mode_fragment_pack

    # Existing generic feature variants declare idle targets; _ModeContent sends the actual sizes immediately.
    return bubble_program(mode_fragment_pack("bubble"),
                          {BUBBLE_AMBIENT_TARGET: _AMBIENT_IDLE_SIZE, BUBBLE_TILES_TARGET: (BUBBLE_TILE_WORDS, 1)},
                          bright=variant is True)


#: The Oscilloscope's overlay target (D14, D17): the beam's colour (RGBA8, its alpha coverage) and, under Glow, its light
#: (RGBA16F) that the bloom spreads; single-sampled, the surface's size.
OSCILLOSCOPE_TARGET = "scope"


def oscilloscope_glow(snapshot: Any) -> bool:
    """Whether the Oscilloscope's program carries the glow (its Glow Setting above 0): the program the route draws,
    chosen at the Settings edge (D17 choice E), never per frame."""
    from rendering.quick.visualizer.implementation_values import parameter

    return float(parameter(snapshot.logical.mode_state.parameters, "osc_glow")) > 0.0


def oscilloscope_program(glow: bool) -> dict:
    """The Oscilloscope's program (N5.1): the graticule (one quad, its vertex count the record's: 0 when its style draws
    none) and the beam (one instanced quad a segment, its endpoints read from the record's points as a storage stream)
    into the overlay target, both blended MAX on every attachment as the Python renderer blends them; with ``glow`` the
    target's emission spread by the bloom and the overlay composite with the glow (``u_bloom_strength`` the record's,
    ``u_hdr_exposure`` 0), else the target's colour alone and the plain overlay composite (no emission, no bloom: D17
    point 1), whose program leaves the record's bloom strength unread."""
    from rendering.native.mode import (
        BlendState,
        BloomStep,
        CompositeStep,
        ModePass,
        ModeStream,
        ModeTarget,
        PassGeometry,
        PassOutput,
        TargetAttachment,
    )

    maximum = BlendState(("max", "one", "one"), ("max", "one", "one"))
    attachments = (TargetAttachment("colour", "rgba8"),) + ((TargetAttachment("emission", "rgba16f"),) if glow else ())
    outputs = tuple(PassOutput(True, maximum) for _ in attachments)
    plain = "" if glow else "_plain"
    passes: list = [
        ModePass("oscilloscope_graticule", _shader_pack(f"oscilloscope_graticule{plain}.frag"), maximum,
                 target=OSCILLOSCOPE_TARGET, outputs=outputs,
                 geometry=PassGeometry(_shader_pack("oscilloscope_graticule.vert"), topology="triangle_strip",
                                       vertices="osc_graticule_vertices")),
        ModePass("oscilloscope_beam", _shader_pack(f"oscilloscope_beam{plain}.frag"), maximum,
                 target=OSCILLOSCOPE_TARGET, outputs=outputs,
                 geometry=PassGeometry(_shader_pack("oscilloscope_beam.vert"), topology="triangle_strip", vertices=4,
                                       instances="osc_segments", storage=(("OscPoints", "osc_points"),))),
    ]
    # ABI 29: the Python renderer's SceneTarget is drawn through Quick's window, unturned (the beam turns at the vertex),
    # so a turned card keeps the scene in the window's frame (D12, "Rules the first product modes set": turned cards).
    if glow:
        passes += [BloomStep("oscilloscope_bloom", f"{OSCILLOSCOPE_TARGET}.emission"),
                   CompositeStep("oscilloscope_show", "overlay_glow", f"{OSCILLOSCOPE_TARGET}.colour",
                                 "oscilloscope_bloom.glow", scene_frame="window")]
    else:
        passes.append(CompositeStep("oscilloscope_show", "overlay", f"{OSCILLOSCOPE_TARGET}.colour",
                                    scene_frame="window"))
    streams = [ModeStream("osc_points", "osc_points", "storage", used="osc_point_floats")]
    program = {"passes": passes, "targets": [ModeTarget(OSCILLOSCOPE_TARGET, attachments)], "streams": streams}
    if not glow:
        program["unread"] = ["u_bloom_strength"]
    return program


def waveform_card_size(presentation: Any) -> tuple[int, int]:
    """The device pixels Waveform's scene is drawn at for ``presentation``: the oriented card's ``item_pixel_rect``,
    as the Python renderer reads it (``QuickWaveformRibbonRenderer._draw``)."""
    from rendering.quick.scene3d.frame import item_pixel_rect, orient_visualizer_scene_frame
    from rendering.quick.visualizer.framed_view import drawn_card_frame

    _x, _y, width, height = item_pixel_rect(orient_visualizer_scene_frame(drawn_card_frame(presentation)))
    return max(1, int(width)), max(1, int(height))


#: Waveform's scene targets (N5.4): the HDR scene (colour, emission, depth; ``SCENE_SAMPLES``), its transparency (the ribbon
#: body), the planar reflection (exact size, its box chain read by the floor) and the floor's reduced pre-pass.
WAVEFORM_SCENE, WAVEFORM_OIT, WAVEFORM_REFLECTION, WAVEFORM_PREPASS = "scene", "scene_oit", "reflection", "prepass"
WAVEFORM_CLOTH = "cloth_front"             # how far forward the nearest sheet of cloth stands (one texel without cloth)
WAVEFORM_CLOTH_SHEETS = "cloth_sheets"     # the ribbons through the mirrored camera, their layers added
WAVEFORM_CLOTH_MIRROR = "cloth_picture"    # and as one picture for the floor (one texel in Streaks or without reflection)
WAVEFORM_SHADOW = "key_shadow"             # the key light's map of the ribbons (N4.h), only in a program that casts
WAVEFORM_BEHIND = "ribbon_behind"          # the Bead's picture of the ribbons (``waveform_plan.bead_view_size``)
#: 8.W: the floor's view-fixed terms (``waveform_ribbon.FLOOR_FRAGMENT``'s albedo grain and rise), one r32f attachment
#: each, kept across frames while its key holds (ABI 60, ``waveform_native_schema.floor_cache_key``).
WAVEFORM_FLOOR_CACHE, FLOOR_CACHE_ATTACHMENTS = "floor_cache", (("uCacheGrainR", "grain_r"), ("uCacheGrainG", "grain_g"),
                                                                ("uCacheGrainB", "grain_b"), ("uCacheRise", "rise"))
#: What the floor's pre-pass reads of the floor's maps (its roughness and the slope of its broad relief), kept the same way
#: on the pre-pass's own pixels: while the camera holds, its many reads of them are made once.
WAVEFORM_PREPASS_CACHE, PREPASS_CACHE_ATTACHMENTS = "prepass_cache", (("uKeptRoughness", "roughness"),
                                                                      ("uKeptSlopeX", "slope_x"), ("uKeptSlopeY", "slope_y"))
#: A pass the variant draws nothing into keeps its targets and images at one texel (bound, never read).
_WAVEFORM_IDLE = (1, 1)


def waveform_stages(snapshot: Any, size: tuple[int, int] | None = None) -> tuple:
    """The stages the drawn snapshot draws: (mist, strays, sparks, the yielding floor, the floor's pre-pass), from its
    recipe and its scene's device pixels (``size``, or ``waveform_card_size``)."""
    from rendering.quick.scene3d.waveform_plan import floor_light_pass

    state = snapshot.logical.mode_state
    recipe = state.scene
    size = waveform_card_size(snapshot.presentation) if size is None else (int(size[0]), int(size[1]))
    return (recipe.fog is not None, recipe.strays is not None, recipe.sparks is not None, recipe.floor.give > 0.,
            floor_light_pass(size, recipe, state.beads)[1] is not None)


#: The floor's coarse shading rate where VRS is on (Native_Core_Vulkan_Performance_Research 6.2; rules: Native_Core_Vulkan_Performance_Research
#: 6.2): its detail runs along the rows, so every row is shaded and pairs of columns share a shade.
WAVEFORM_FLOOR_SHADING_RATE = "2x1"


def waveform_variant(snapshot: Any) -> tuple:
    """Waveform's program variant for the drawn snapshot: its clear backdrop (a constant in production; a change is a
    new program, D17 choice E). Every stage's passes are in the one program, each drawing nothing while its stage is
    off (its count 0: ``waveform_settings_values``, the record's counts), so a Setting turning a stage on or off builds
    nothing. Whether its floor shades at a coarse rate (``scene3d_vrs``, the 3D Quality toggle
    resolved at the activation: Native_Core_Vulkan_Performance_Research 6.2), a new program at that Settings edge. And
    whether the ribbons cast a shadow (N4.h): a program without one holds no pass, target or sampler of it."""
    from rendering.quick.visualizer.implementation_values import parameter

    return (tuple(float(c) for c in snapshot.logical.mode_state.scene.environment.backdrop),
            bool(parameter(snapshot.logical.mode_state.parameters, "scene3d_vrs")),
            snapshot.logical.mode_state.scene.key.casts)


def waveform_program(variant: tuple) -> dict:
    """Waveform's program (N5.4) for ``variant`` (``waveform_variant``, its backdrop): the yielding floor's and the
    fog's compute entries, the planar reflection (the mirrored sky, ribbon light, strays and sparks, added), then the
    scene: the sky, the floor (its pre-pass first), the beads' glass, the ribbon body through the transparency target
    (resolved), its light, strays, sparks and the beads' halo added, the emission's bloom and the overlay composite with
    the glow in the content's orientation. Each pass draws its pass file
    (``rendering.gl_programs.waveform_shader_files``), its members named for it; the scene clears to the backdrop x .35
    (declared once: the lead's decision of 21 Nov)."""
    from core.visualizer_engine.waveform_native_names import member_name
    from rendering.gl_programs.light_view_glsl import LIGHT_THROUGH_BLEND, LIGHT_THROUGH_CLEAR, LIGHT_THROUGH_FORMAT
    from rendering.gl_programs.ribbon import CLOTH_FRONT_FORMAT, CLOTH_NOWHERE
    from rendering.gl_programs.smoke_sheets import smoke_storage
    from rendering.gl_programs.stones import PLAIN_VERTICES
    from rendering.gl_programs.waveform_floor_give import GIVE_TILES
    from rendering.gl_programs.waveform_shader_files import PASS_FILES
    from rendering.native.mode import (
        BlendState,
        BloomStep,
        ComputeBinding,
        ComputePass,
        CompositeStep,
        MeshShader,
        ModePass,
        ModeStream,
        ModeTarget,
        PassGeometry,
        PassOutput,
        PassSampler,
        StorageBuffer,
        StorageImage,
        TargetAttachment,
        TransparencyResolve,
        TransparencyTarget,
    )
    from rendering.quick.scene3d.waveform_plan import SCENE_SAMPLES

    backdrop, vrs, casts = variant
    pack = _shader_pack
    add = BlendState(("add", "one", "one"), ("add", "one", "one"))
    light = BlendState(("add", "one", "one"), ("add", "zero", "one"))
    replace = BlendState(("add", "one", "zero"), ("add", "one", "zero"))
    fog = {"": "fog_volume", "_mirror": "fog_volume_mirror"}
    linear = dict(filter="linear", wrap="clamp")

    def fog_sampler(camera):
        return PassSampler("uFogVolume", fog[camera], **linear)

    give_sampler = PassSampler("uFloorGiveField", "give_field", **linear)
    images = [StorageImage("field", _WAVEFORM_IDLE, "rgba32f"), StorageImage("give_sections", _WAVEFORM_IDLE, "rgba32f"),
              StorageImage("give_field", _WAVEFORM_IDLE, "rgba32f")]
    for camera in ("", "_mirror"):
        images += [StorageImage("fog_inject" + camera, (1, 1, 1), "rgba16f"),
                   StorageImage("fog_steady" + camera, (1, 1, 1), "r16f"),
                   StorageImage("fog_volume" + camera, (1, 1, 1), "rgba16f")]
    # Each stage draws nothing while it is off: the yielding floor's and the world field's groups (the record's), the
    # media's and volumes' groups and the skies' and pre-pass's draws (the settings'), the strays' vertices and the
    # sparks' instances (the record's).
    passes: list = [
            ComputePass("give_section", pack("waveform_give_section.comp"), groups=("give_groups", 4, 1),
                        bindings=(ComputeBinding("Paths", "ribbon_knots", "stream"),
                                  ComputeBinding("uSections", "give_sections", "image", "write"))),
            ComputePass("give_blur", pack("waveform_give_blur.comp"), groups=("give_groups", 1, 1),
                        bindings=(ComputeBinding("uSections", "give_sections", "image", "read"),
                                  ComputeBinding("uOutput", "give_field", "image", "write"))),
            # How far its dents reach: what the floor and its pre-pass ask before they search for the surface.
            ComputePass("give_reach", pack("waveform_give_reach.comp"), groups=("give_groups", 1, 1),
                        bindings=(ComputeBinding("uField", "give_field", "image", "read"),
                                  ComputeBinding("FloorGiveReach", "give_reach", access="write"))),
            ComputePass("field", pack("waveform_field.comp"), groups=("field_groups", 1, 1),
                        bindings=(ComputeBinding("Paths", "ribbon_knots", "stream"),
                                  ComputeBinding("uOutput", "field", "image", "write"))),
            # The smoke (N6.3), when a step of its clock is due: where its wicks are now, then every line of it on.
            ComputePass("smoke_source", pack("waveform_smoke_source.comp"), groups=(1, "smoke_wicks", 1), trigger="smoke_step",
                        bindings=(ComputeBinding("Paths", "ribbon_knots", "stream"),
                                  ComputeBinding("SmokeSources", "smoke_sources", access="read_write"))),
            ComputePass("smoke_carry", pack("waveform_smoke_carry.comp"), groups=(1, "smoke_rows", "smoke_wicks"),
                        trigger="smoke_step",
                        bindings=(ComputeBinding("SmokePoints", "smoke_points", access="read_write"),
                                  ComputeBinding("SmokeSources", "smoke_sources")))]
    for camera in ("", "_mirror"):
        passes += [
                ComputePass("medium" + camera, pack(f"waveform_medium{camera}.comp"),
                            groups=tuple(f"medium{camera}_groups_{axis}" for axis in "xyz"),
                            bindings=(ComputeBinding("Paths", "ribbon_knots", "stream"),
                                      ComputeBinding("uFogInject", "fog_inject" + camera, "image", "write"),
                                      ComputeBinding("uFogSteady", "fog_steady" + camera, "image", "write")),
                            samplers=(PassSampler("uBodyField", "field", **linear),)),
                ComputePass("integrate" + camera, pack(f"waveform_fog_integrate{camera}.comp"),
                            groups=(f"integrate{camera}_groups_x", f"integrate{camera}_groups_y", 1),
                            bindings=(ComputeBinding("uFogInject", "fog_inject" + camera, "image", "read"),
                                      ComputeBinding("uFogIntegrated", fog[camera], "image", "write")))]

    def ribbon(name, fragment, camera, target, blend, outputs, *, sorted_pack=None, storage_pulse=True, files="",
               vertices="ribbon_vertices", instances="ribbon_instances", samplers=()):
        storage = (("Paths", "ribbon_knots"),) + ((("PulseRimField", "ribbon_pulse"),) if storage_pulse else ())
        return ModePass(name, pack(fragment), blend, target=target, outputs=outputs, depth_test="less",
                        samplers=(fog_sampler(camera), give_sampler, *samplers), sorted_pack=sorted_pack,
                        geometry=PassGeometry(pack(f"waveform_ribbon{files or camera}.vert"), vertices=vertices,
                                              instances=instances,
                                              storage=storage))

    def stray(camera, target, blend, outputs):
        return ModePass("strays" + camera, pack(f"waveform_strays{camera}.frag"), blend, target=target,
                        outputs=outputs, depth_test="less", samplers=(fog_sampler(camera), give_sampler),
                        geometry=PassGeometry(pack(f"waveform_strays{camera}.vert"), vertices="strays_vertices",
                                              instances="ribbon_instances",
                                              storage=(("Paths", "ribbon_knots"), ("StrandBirths", "ribbon_cohorts"))))

    def burst(camera, target, blend, outputs):
        return ModePass("bursts" + camera, pack(f"waveform_bursts{camera}.frag"), blend, target=target,
                        outputs=outputs, depth_test="less", samplers=(fog_sampler(camera),),
                        geometry=PassGeometry(pack(f"waveform_bursts{camera}.vert"), topology="triangle_strip",
                                              vertices=4, mesh="burst_quad", instances="bursts_instances",
                                              storage=(("Bursts", "ribbon_bursts"),)))

    def smoke(camera, target, blend, outputs):
        return ModePass("smoke" + camera, pack(f"waveform_smoke{camera}.frag"), blend, target=target, outputs=outputs,
                        depth_test="less", samplers=(fog_sampler(camera),),
                        geometry=PassGeometry(pack(f"waveform_smoke{camera}.vert"), vertices="smoke_vertices",
                                              instances=f"smoke{camera}_wicks", storage=(("SmokePoints", "smoke_points"),)))

    def bead(name, camera, target, blend, outputs, samplers=(), **depth):
        return ModePass(name, pack(f"waveform_{name}.frag"), blend, target=target, outputs=outputs,
                        samplers=(fog_sampler(camera), *samplers), **depth,
                        geometry=PassGeometry(pack(f"waveform_{name}.vert"), topology="triangle_strip", vertices=4,
                                              mesh="burst_quad", instances="beads_instances",
                                              storage=(("Beads", "ribbon_beads"),)))

    # The planar reflection: everything above the plane through the mirrored camera, added (alpha: the emitters'
    # weighted height), depth tested, never written.
    mirrored = (PassOutput(True, add),)
    passes += [ModePass("sky_mirror", pack("waveform_sky_mirror.frag"), add, target=WAVEFORM_REFLECTION,
                        outputs=mirrored, depth_test="less", samplers=(fog_sampler("_mirror"),),
                        geometry=PassGeometry(pack("waveform_sky_mirror.vert"), vertices=3,
                                              instances="sky_mirror_draws")),
               ribbon("ribbon_mirror", "waveform_ribbon_light_mirror.frag", "_mirror", WAVEFORM_REFLECTION, add,
                      mirrored, instances="ribbon_mirror_draws"),
               smoke("_mirror", WAVEFORM_REFLECTION, add, mirrored),
               stray("_mirror", WAVEFORM_REFLECTION, add, mirrored),
               burst("_mirror", WAVEFORM_REFLECTION, add, mirrored),
               bead("bead_glow_mirror", "_mirror", WAVEFORM_REFLECTION, add, mirrored),
               # The ribbons as a picture, not light: their paint, and what is left behind it, in any order.
               ModePass("cloth_sheets", pack("waveform_ribbon_mirror.frag"), add, target=WAVEFORM_CLOTH_SHEETS,
                        outputs=(PassOutput(True, add), PassOutput(True, BlendState(*LIGHT_THROUGH_BLEND))),
                        samplers=(fog_sampler("_mirror"), give_sampler),
                        geometry=PassGeometry(pack("waveform_ribbon_mirror.vert"), vertices="ribbon_vertices",
                                              instances="cloth_mirror_draws",
                                              storage=(("Paths", "ribbon_knots"), ("PulseRimField", "ribbon_pulse")))),
               ModePass("cloth_mirror", pack("waveform_cloth_mirror.frag"), replace, target=WAVEFORM_CLOTH_MIRROR,
                        outputs=(PassOutput(True, replace),),
                        samplers=tuple(PassSampler(name, f"{WAVEFORM_CLOTH_SHEETS}.{kept}", "nearest", "clamp")
                                       for name, kept in (("uPaint", "paint"), ("uLeft", "left"))),
                        geometry=PassGeometry(pack("waveform_cloth_mirror.vert"), vertices=3,
                                              instances="cloth_picture_draws"))]
    # The scene: what is opaque hides the glow of what it hides; light over it adds its own (``SceneTarget.emission_writes``).
    opaque = (PassOutput(True, replace),) * 2
    lit = (PassOutput(True, light), PassOutput(True, add))
    reflection = PassSampler("uReflection", f"{WAVEFORM_REFLECTION}.colour", "linear", "clamp", "linear")
    # A cache's attachments, each read by texelFetch at the reader's own pixel (no filtering applies).
    kept_samplers = lambda target, attachments: tuple(  # noqa: E731
        PassSampler(name, f"{target}.{attachment}", "nearest", "clamp") for name, attachment in attachments)
    cache_samplers = kept_samplers(WAVEFORM_FLOOR_CACHE, FLOOR_CACHE_ATTACHMENTS)
    floor_samplers = lambda specular, cache=cache_samplers: (  # noqa: E731
        PassSampler("uAlbedo", "albedo", "linear", "repeat", "linear"),
        PassSampler("uSlope", "slope", "linear", "repeat", "linear"),
        reflection,
        PassSampler("uRoughness", "roughness", "linear", "repeat", "linear"),
        specular,
        fog_sampler(""), give_sampler, PassSampler("uBodyField", "field", **linear), *cache)
    floor_storage = (("Paths", "ribbon_knots"), ("FloorGiveReach", "give_reach"))
    if casts:
        # The ribbons as the key light sees them: what is left of its light behind them, in any order, and how high they
        # stand; the floor reads it as wide as that height blurs it.
        passes.append(ModePass(
            "ribbon_shadow", pack("waveform_ribbon_shadow.frag"), BlendState(*LIGHT_THROUGH_BLEND),
            target=WAVEFORM_SHADOW, outputs=(PassOutput(True, BlendState(*LIGHT_THROUGH_BLEND)),),
            samplers=(fog_sampler(""), give_sampler),
            geometry=PassGeometry(pack("waveform_ribbon_shadow.vert"), vertices="ribbon_vertices",
                                  instances="ribbon_instances", storage=(("Paths", "ribbon_knots"),))))
    passes += [
        # The nearest sheet of cloth at each of the card's pixels: the sheets behind it know they are hidden.
        ModePass("ribbon_front", pack("waveform_ribbon_front.frag"), replace, target=WAVEFORM_CLOTH,
                 outputs=(PassOutput(True, replace),), depth_test="less", depth_write=True,
                 samplers=(fog_sampler(""), give_sampler),
                 geometry=PassGeometry(pack("waveform_ribbon_front.vert"), vertices="ribbon_vertices",
                                       instances="cloth_draws", storage=(("Paths", "ribbon_knots"),))),
        # 8.W: the floor's view-fixed terms into the floor cache, drawn only when its key changes (ABI 60: the core
        # keeps the target whole otherwise); the floor reads them at its own pixel (uFloorCache). Its uSpecular, never
        # read, is the reflection with the reflection's own sampler state (as the pre-pass's: drawn before this pass).
        ModePass("floor_cache", pack("waveform_floor_cache.frag"), replace, target=WAVEFORM_FLOOR_CACHE,
                 outputs=(PassOutput(True, replace),) * len(FLOOR_CACHE_ATTACHMENTS),
                 samplers=floor_samplers(dataclasses.replace(reflection, name="uSpecular"), cache=()),
                 geometry=PassGeometry(pack("waveform_floor_cache.vert"), vertices="mesh", mesh="floor",
                                       storage=(("Paths", "ribbon_knots"),))),
        # And what the pre-pass reads of the maps, on its own pixels, by the same key.
        ModePass("floor_prepass_cache", pack("waveform_floor_prepass_cache.frag"), replace, target=WAVEFORM_PREPASS_CACHE,
                 outputs=(PassOutput(True, replace),) * len(PREPASS_CACHE_ATTACHMENTS),
                 samplers=floor_samplers(dataclasses.replace(reflection, name="uSpecular"), cache=()),
                 geometry=PassGeometry(pack("waveform_floor_prepass_cache.vert"), vertices="mesh", mesh="floor",
                                       storage=(("Paths", "ribbon_knots"),))),
        # The reflection term alone into its own target (it never reads the target it draws: its uSpecular is the
        # reflection, unread in this mode, with the reflection's own sampler state: OpenGL keeps one state per texture,
        # and an unmipped uSpecular there read uReflection without mips, 8 Dec); drawn only for a scene past the
        # pre-pass height.
        ModePass("floor_prepass", pack("waveform_floor_prepass.frag"), replace, target=WAVEFORM_PREPASS,
                 outputs=(PassOutput(True, replace),),
                 samplers=floor_samplers(dataclasses.replace(reflection, name="uSpecular"),
                                         cache=kept_samplers(WAVEFORM_PREPASS_CACHE, PREPASS_CACHE_ATTACHMENTS)),
                 geometry=PassGeometry(pack("waveform_floor_prepass.vert"), vertices="mesh", mesh="floor",
                                       instances="floor_prepass_draws", storage=floor_storage)),
        # The stones between the puddles (N6.7): real rock standing on the floor's ground, a tile of them a task
        # workgroup; without mesh shaders the larger ones, one an instance. Before the floor: it shades nothing under them.
        ModePass("stones", pack("waveform_stones.frag"), replace, target=WAVEFORM_SCENE, outputs=opaque,
                 depth_test="less", depth_write=True,
                 samplers=(PassSampler("uBodyField", "field", **linear), fog_sampler(""), reflection,
                           PassSampler("uClothPicture", f"{WAVEFORM_CLOTH_MIRROR}.colour", "linear", "clamp", "linear")),
                 geometry=PassGeometry(pack("waveform_stones.vert"), vertices=PLAIN_VERTICES, instances="stone_draws",
                                       storage=(("Paths", "ribbon_knots"),), cull="back",
                                       mesh_shader=MeshShader(_mesh_stage("waveform_stones.mesh"), ("stone_groups", 1, 1),
                                                              _mesh_stage("waveform_stones.task")))),
        # The floor reads its pre-pass (uSpecMode 2) or evaluates the reflection term itself (0, the pre-pass target
        # one texel, bound and never read).
        ModePass("floor", pack("waveform_floor_shadowed.frag" if casts else "waveform_floor.frag"), replace,
                 target=WAVEFORM_SCENE, outputs=opaque, depth_test="less", depth_write=True,
                 samplers=(*floor_samplers(PassSampler("uSpecular", f"{WAVEFORM_PREPASS}.colour", **linear)),
                           PassSampler("uClothPicture", f"{WAVEFORM_CLOTH_MIRROR}.colour", "linear", "clamp", "linear"),
                           *((PassSampler("uShadowMap", f"{WAVEFORM_SHADOW}.light", "linear", "clamp", "linear"),)
                             if casts else ())),
                 geometry=PassGeometry(pack("waveform_floor.vert"), vertices="mesh", mesh="floor", storage=floor_storage),
                 # VRS (3D Quality, ``scene3d.waveform_ribbon_vrs``): two pixels wide, one tall, since its ripples and
                 # reflections run along the rows (2x2 coarsened the streaks at 3x, 18 Dec).
                 shading_rate=WAVEFORM_FLOOR_SHADING_RATE if vrs else None),
        # The sky after the floor, in the same run of the scene: at the far plane (``SRPSS_SKY_FAR``) under
        # less_equal, so early depth rejects it wherever the floor wrote (D32F keeps the floor's clamp below 1.0)
        # and it shades only the open sky; drawn first, it filled the whole 4K scene, ended the run and the floor's
        # run reloaded it. Its emission, always zero, is not written (the clear is kept, as zero added kept it).
        ModePass("sky", pack("waveform_sky.frag"), replace, target=WAVEFORM_SCENE,
                 outputs=(PassOutput(True, replace), PassOutput(False)), depth_test="less_equal",
                 samplers=(fog_sampler(""),),
                 geometry=PassGeometry(pack("waveform_sky.vert"), vertices=3, instances="fog_draws"))]
    # The Bead: glass over the opaque scene with its own depth, so the ribbons are hidden behind it and cross in front
    # of it. Its glass bends a small picture of the ribbons' light, drawn first and only while a bead is on screen. Its
    # halo hangs in the air: no depth test.
    glass = BlendState(("add", "one", "one_minus_src_alpha"), ("add", "zero", "one"))
    behind = PassSampler("uBehind", f"{WAVEFORM_BEHIND}.colour", "linear", "clamp", "linear")
    passes += [ribbon("ribbon_behind", "waveform_ribbon_behind.frag", "", WAVEFORM_BEHIND, add, mirrored,
                      files="_behind", vertices="ribbon_behind_vertices"),
               bead("beads", "", WAVEFORM_SCENE, glass, (PassOutput(True, glass), PassOutput(True, add)), (behind,),
                    depth_test="less", depth_write=True)]
    passes += [ribbon("ribbon_body", "waveform_ribbon_body.frag", "", WAVEFORM_OIT, add,
                      (PassOutput(True), PassOutput(True), PassOutput(True, add)),
                      sorted_pack=pack("waveform_ribbon_body_sorted.frag"),
                      samplers=(PassSampler("uClothFront", f"{WAVEFORM_CLOTH}.front", "nearest", "clamp"),)),
               TransparencyResolve("ribbon_resolve", WAVEFORM_OIT),
               # Sheets that are all cloth have painted their light on themselves and given their bloom with it.
               ribbon("ribbon_light", "waveform_ribbon_light.frag", "", WAVEFORM_SCENE, light, lit, instances="light_draws"),
               smoke("", WAVEFORM_SCENE, glass, (PassOutput(True, glass), PassOutput(True, add))),
               stray("", WAVEFORM_SCENE, light, lit), burst("", WAVEFORM_SCENE, light, lit),
               bead("bead_glow", "", WAVEFORM_SCENE, light, lit)]
    passes += [BloomStep("waveform_bloom", f"{WAVEFORM_SCENE}.emission"),
               CompositeStep("waveform_show", "overlay_glow", f"{WAVEFORM_SCENE}.colour", "waveform_bloom.glow",
                             scene_frame="oriented")]
    targets = [
        ModeTarget(WAVEFORM_SCENE, (TargetAttachment("colour", "rgba16f", clear=(*(c * .35 for c in backdrop), 1.)),
                                    TargetAttachment("emission", "rgba16f")), depth=True, samples=SCENE_SAMPLES),
        TransparencyTarget(WAVEFORM_OIT, WAVEFORM_SCENE, borrow=("emission",)),
        ModeTarget(WAVEFORM_REFLECTION, (TargetAttachment("colour", "rgba16f"),), size=_WAVEFORM_IDLE, depth=True,
                   mips=True, allocation="exact"),
        ModeTarget(WAVEFORM_BEHIND, (TargetAttachment("colour", "rgba16f"),), size=_WAVEFORM_IDLE, depth=True,
                   mips=True, allocation="exact"),
        ModeTarget(WAVEFORM_PREPASS, (TargetAttachment("colour", "rgba16f"),), size=_WAVEFORM_IDLE, allocation="exact"),
        ModeTarget(WAVEFORM_CLOTH, (TargetAttachment("front", CLOTH_FRONT_FORMAT, clear=(CLOTH_NOWHERE, 0., 0., 1.)),),
                   size=_WAVEFORM_IDLE, depth=True, allocation="exact"),
        ModeTarget(WAVEFORM_CLOTH_SHEETS, (TargetAttachment("paint", "rgba16f"),
                                           TargetAttachment("left", LIGHT_THROUGH_FORMAT, clear=LIGHT_THROUGH_CLEAR)),
                   size=_WAVEFORM_IDLE, allocation="exact"),
        ModeTarget(WAVEFORM_CLOTH_MIRROR, (TargetAttachment("colour", "rgba16f"),),
                   size=_WAVEFORM_IDLE, mips=True, allocation="exact"),
        # Surface-sized and bucketed beside the scene, so both allocate in lockstep: the same content origin, so the
        # cache's pass shades the floor's own 2x2 quads (its derivatives, so its values, exactly the floor's).
        ModeTarget(WAVEFORM_FLOOR_CACHE, tuple(TargetAttachment(attachment, "r32f")
                                               for _name, attachment in FLOOR_CACHE_ATTACHMENTS),
                   persistent="floor_cache_key"),
        ModeTarget(WAVEFORM_PREPASS_CACHE, tuple(TargetAttachment(attachment, "r32f")
                                                 for _name, attachment in PREPASS_CACHE_ATTACHMENTS),
                   size=_WAVEFORM_IDLE, allocation="exact", persistent="floor_cache_key"),
    ]
    if casts:
        targets.append(ModeTarget(WAVEFORM_SHADOW,
                                  (TargetAttachment("light", LIGHT_THROUGH_FORMAT, clear=LIGHT_THROUGH_CLEAR),),
                                  size=_WAVEFORM_IDLE, mips=True, allocation="exact"))
    streams = [ModeStream("ribbon_knots", "ribbon_knots", "storage", used="ribbon_knot_floats"),
               ModeStream("ribbon_cohorts", "ribbon_cohorts", "storage", used="ribbon_cohort_floats"),
               ModeStream("ribbon_bursts", "ribbon_bursts", "storage", used="ribbon_burst_floats"),
               ModeStream("ribbon_pulse", "ribbon_pulse", "storage", used="ribbon_pulse_floats"),
               ModeStream("ribbon_beads", "ribbon_beads", "storage", used="ribbon_bead_floats")]
    drawn = {p.name for p in passes} | {"ribbon"} | (set() if casts else {"ribbon_shadow"})
    assert {pass_id for _name, _body, pass_id in PASS_FILES} <= drawn
    return {"passes": passes, "targets": targets, "streams": streams, "images": images,
            "buffers": [*smoke_storage(), StorageBuffer("give_reach", GIVE_TILES * 16)],
            "unread": [] if casts else [member_name("ribbon_shadow", "uShadow")]}


def waveform_behind_size(snapshot: Any, size: tuple[int, int]) -> tuple[int, int]:
    """The size of the Bead's picture of the ribbons: one texel while the Bead is off and none is fading out."""
    from rendering.quick.scene3d.waveform_plan import bead_view_size

    state = snapshot.logical.mode_state
    return bead_view_size(size) if state.scene.bead.enabled or state.beads else _WAVEFORM_IDLE


def waveform_settings_values(snapshot: Any, size: tuple[int, int] | None = None) -> dict:
    """Waveform's card-decided members (N5.4; ``waveform_native_schema.SETTINGS_MEMBERS``) at the card's device pixels
    (``size``, or the snapshot's ``waveform_card_size``): every pass's viewport and the floor's pre-pass mode; the fog
    media's and volumes' compute groups, and the skies' and the pre-pass's draws (``fog_draws``,
    ``floor_prepass_draws``: 0 while the stage is off, its passes then drawing nothing)."""
    from rendering.quick.scene3d.waveform_plan import (cloth_mirror_size, floor_light_pass, fog_grid, light_mirrored,
                                                       reflection_size, ribbons_drawn_out, ribbons_mirrored)

    recipe = snapshot.logical.mode_state.scene
    size = waveform_card_size(snapshot.presentation) if size is None else (int(size[0]), int(size[1]))
    # The plan's own sizes (``waveform_pass_values`` draws at them): the scene, the reflection, the pre-pass.
    mirrored = reflection_size(size, recipe.floor)
    beads = snapshot.logical.mode_state.beads
    light_mode, prepass = floor_light_pass(size, recipe, beads)
    viewports = {"ribbon": size, "ribbon_mirror": mirrored, "ribbon_behind": waveform_behind_size(snapshot, size),
                 "floor": size, "strays": size, "strays_mirror": mirrored,
                 "bursts": size, "bursts_mirror": mirrored, "floor_prepass": prepass or _WAVEFORM_IDLE, "sky": size,
                 "sky_mirror": mirrored,
                 "cloth_mirror": cloth_mirror_size(size) if ribbons_mirrored(recipe) else _WAVEFORM_IDLE}
    from core.visualizer_engine.waveform_native_schema import member_name

    values: dict = {member_name(pass_id, "uViewport"): [float(v) for v in viewport]
                    for pass_id, viewport in viewports.items()}
    values[member_name("floor", "uSpecMode")] = float(light_mode)
    values[member_name("floor_prepass", "uSpecMode")] = 1.0
    values["floor_prepass_draws"] = 0.0 if prepass is None else 1.0
    sheets = float(snapshot.logical.mode_state.packet.instances)
    values["cloth_draws"] = sheets if recipe.cloth else 0.0
    # All cloth, as the shaders see it (32 bits), gives its light and its bloom with its body.
    values["light_draws"] = sheets if struct.unpack("f", struct.pack("f", recipe.material.strand_body))[0] < 1.0 else 0.0
    # The ribbons in the floor: their light drawn out into columns, their mirror image, or pools of light over columns.
    pictured = ribbons_mirrored(recipe)
    values["ribbon_mirror_draws"] = sheets if ribbons_drawn_out(recipe) else 0.0
    values["cloth_mirror_draws"] = sheets if pictured else 0.0
    values["cloth_picture_draws"] = 1.0 if pictured else 0.0
    values.update(_stone_values(snapshot.logical.mode_state, size))
    values.update(_smoke_values(recipe))
    fog = recipe.fog
    values["fog_draws"] = 0.0 if fog is None else 1.0
    values["sky_mirror_draws"] = 1.0 if fog is not None and recipe.floor.reflects else 0.0
    for camera, cell, slices in (("", getattr(fog, "cell", 1), getattr(fog, "slices", 1)),
                                 ("_mirror", getattr(fog, "reflection_cell", 1), getattr(fog, "reflection_slices", 1))):
        seen = fog is not None and (not camera or recipe.floor.reflects)
        grid = fog_grid(size, cell, slices) if seen else (0, 0, 0)
        for axis, cells in zip("xyz", grid):
            values[f"medium{camera}_groups_{axis}"] = float(-(-int(cells) // 4))
        values[f"integrate{camera}_groups_x"] = float(-(-int(grid[0]) // 8))
        values[f"integrate{camera}_groups_y"] = float(-(-int(grid[1]) // 8))
    return values


def _smoke_values(recipe: Any) -> dict:
    """What the smoke draws and its buffers' size (N6.3): nothing, and the least a buffer may hold, without smoke."""
    from core.smoke_sheets import POINT_BYTES, COLUMNS, ROWS, WICKS
    from rendering.gl_programs.smoke_sheets import VERTICES

    on = recipe.smoke is not None
    return {"smoke_wicks": float(WICKS if on else 0), "smoke_rows": float(ROWS if on else 0),
            "smoke_mirror_wicks": float(WICKS if on and recipe.floor.reflects else 0),
            "smoke_vertices": float(VERTICES if on else 0),
            "smoke_bytes": float(POINT_BYTES * (WICKS * ROWS * COLUMNS if on else 1))}


def _stone_values(state: Any, size: tuple[int, int]) -> dict:
    """The stones' members and draws (N6.7): the tiles of ground the camera sees at ``size``, none without stones."""
    from core.visualizer_engine.waveform_native_schema import member_name
    from rendering.gl_programs.stones import TILE_CELLS, stone_tiles

    floor, look, tiles = state.scene.floor, (1.0, 0.0, 0.0, 0.0), [(0.0,) * 4] * 3
    if floor.stones > 0.0 and state.framed_view:
        from rendering.quick.visualizer.implementations.waveform_ribbon import waveform_camera

        view, projection, eye, _lens = waveform_camera(state)
        look = (float(floor.stone_size), 0.3 * floor.stones, 0.6 * floor.stones, 1.0)
        tiles = stone_tiles((projection @ view).flatten(order="F"), eye, size[1], look[0], look[1:])
    counts = [int(tile[2] * tile[3]) for tile in tiles]
    return {member_name("floor", "uStones"): list(look),
            member_name("stones", "uStoneTiles"): [number for tile in tiles for number in tile],
            "stone_groups": float(sum(counts)), "stone_draws": float(sum(counts[:2]) * TILE_CELLS ** 2)}


def waveform_sizes(snapshot: Any, size: tuple[int, int] | None = None) -> dict:
    """Waveform's explicit sizes at the card's device pixels: the reflection and pre-pass targets, the world field,
    the yielding floor's images and both fog volumes (one texel where the stage is off), sent when they change."""
    from rendering.quick.scene3d.waveform_plan import (cloth_mirror_size, ribbons_mirrored, floor_light_pass, fog_grid,
                                                       light_mirrored, reflection_size)

    recipe = snapshot.logical.mode_state.scene
    size = waveform_card_size(snapshot.presentation) if size is None else (int(size[0]), int(size[1]))
    fog = recipe.fog
    beads = snapshot.logical.mode_state.beads
    counts = {"reflection_size": reflection_size(size, recipe.floor),
              "prepass_size": floor_light_pass(size, recipe, beads)[1]}
    if fog is not None:
        counts["fog_grid"] = fog_grid(size, fog.cell, fog.slices)
        if recipe.floor.reflects:
            counts["fog_grid_mirror"] = fog_grid(size, fog.reflection_cell, fog.reflection_slices)
    field = int(recipe.fog.field_span[2]) if recipe.fog is not None else 1
    give = int(recipe.floor.give_span[2]) if recipe.floor.give > 0. else 1
    from rendering.gl_programs.waveform_atmosphere import FIELD_ROWS
    from rendering.gl_programs.waveform_floor_give import FLOOR_GIVE_ROWS
    from rendering.gl_programs.waveform_atmosphere import FIELD_RIBBONS

    sizes = {WAVEFORM_REFLECTION: tuple(counts["reflection_size"]) if light_mirrored(recipe, beads) else _WAVEFORM_IDLE,
             WAVEFORM_PREPASS: tuple(counts["prepass_size"] or _WAVEFORM_IDLE),
             WAVEFORM_PREPASS_CACHE: tuple(counts["prepass_size"] or _WAVEFORM_IDLE),
             WAVEFORM_BEHIND: waveform_behind_size(snapshot, size),
             WAVEFORM_CLOTH: size if recipe.cloth else _WAVEFORM_IDLE,
             **dict.fromkeys((WAVEFORM_CLOTH_SHEETS, WAVEFORM_CLOTH_MIRROR),
                             cloth_mirror_size(size) if ribbons_mirrored(recipe) else _WAVEFORM_IDLE),
             "field": (field, FIELD_ROWS if recipe.fog is not None else 1),
             "give_sections": (give, FIELD_RIBBONS if give > 1 else 1),
             "give_field": (give, FLOOR_GIVE_ROWS if give > 1 else 1)}
    if recipe.key.casts:
        sizes[WAVEFORM_SHADOW] = tuple(recipe.key.map_size)
    for camera in ("", "_mirror"):
        grid = tuple(counts.get("fog_grid" + camera, (1, 1, 1)))
        for image in ("fog_inject", "fog_steady", "fog_volume"):
            sizes[image + camera] = grid
    return sizes


def _waveform_settings(snapshot: Any, card: dict) -> dict:
    """Waveform's settings at its scene's device pixels (``waveform_card_size``, the Python renderer's own)."""
    return waveform_settings_values(snapshot)


def _waveform_target_sizes(snapshot: Any, settings: dict) -> dict:
    return waveform_sizes(snapshot)


def _prepare_waveform() -> Callable[[], None]:
    """Waveform's first-entry work off the GUI thread (step 6, D1 8 Dec: its entry's longest swap gap 945 ms). Here, on
    the GUI thread, only the floor decode's reservation (``waveform_prefetch``, standard library only). Returned, for
    the pool: the modules its program, settings and record read, then the reserved decode of the shipped maps
    (``Floor``'s; a recipe naming others decodes its own at the send, as before)."""
    from rendering.quick.scene3d import waveform_prefetch

    reservation = waveform_prefetch.reserve()

    def work() -> None:
        import rendering.quick.visualizer.implementations.waveform_ribbon  # noqa: F401

        if reservation is not None:
            from core.waveform_ribbon_scene import Floor
            from rendering.quick.scene3d.waveform_plan import prefetched_floor_images

            waveform_prefetch.fill(reservation, lambda: prefetched_floor_images(Floor()))
        # The shader packs its program reads (plan 13.2t): the build here fills ``_shader_pack``'s memory, so the GUI
        # thread's own build reads none of them from disk, and the core unpacks them here.
        _unpack_ahead(waveform_program(((0.0, 0.0, 0.0), True, False)))

    return work


#: Step 6: a mode's first-entry work its program would otherwise do on the GUI thread (module imports, resource
#: decodes), run on the app's IO pool when the mode's activation is requested (``prepare_mode``: the outgoing mode's
#: fade-out, ~0.3 s, covers it). Each entry reserves on the GUI thread what its program will take and returns the
#: pool's work. Each guesses nothing it cannot check: a miss costs only the work done as before.
MODE_PREPARE: dict[str, Callable[[], Callable[[], None]]] = {"waveform_ribbon": _prepare_waveform}


def _discard_waveform() -> None:
    prefetch = sys.modules.get("rendering.quick.scene3d.waveform_prefetch")     # never loaded: nothing prepared
    if prefetch is not None:
        prefetch.discard()


#: The modules a mode's first drawn record loads inside its functions: the ones of every mode, then the mode's own. The
#: GUI thread otherwise imports them at the Visualizer's first presentation, which falls into the start's own transition
#: (about 40 of that presentation's 65 ms with Extruded Bubble, one frame of 80 to
#: 150). A mode without a list of its own has the first ones alone.
FIRST_DRAW_MODULES: tuple[str, ...] = (
    "widgets.spotify_visualizer.mode_capabilities", "rendering.quick.visualizer.render_contract",
    "widgets.spotify_visualizer.shaders", "rendering.quick.visualizer.implementations.spectrum",
    "rendering.native.scene_targets", "rendering.quick.visualizer.framed_view")
MODE_FIRST_DRAW_MODULES: dict[str, tuple[str, ...]] = {
    "extruded_bubble": (
        "rendering.native.extruded_bubble_upscale", "rendering.quick.visualizer.implementations.extruded_bubble",
        "rendering.gl_programs.extruded_bubble_shelf_net", "rendering.gl_programs.extruded_bubble_shelf_slabs",
        "rendering.gl_programs.extruded_bubble_shelf", "rendering.gl_programs.extruded_bubble_ice_sheet",
        "rendering.gl_programs.extruded_bubble_ice_lumps",
        "rendering.quick.visualizer.implementations.extruded_bubble_drift_solver"),
    "shockwave_grid": (
        "rendering.native.shockwave_grid_program", "rendering.quick.visualizer.implementations.shockwave_grid",
        "rendering.native.shockwave_grid_shaders"),
}


def parameters_snapshot(parameters: Any) -> Any:
    """What a mode's ``variant_of`` reads of a drawn snapshot, where only its parameters are known yet."""
    return SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=parameters)))


def _unpack_ahead(program: dict) -> None:
    """The pool's part of a program: its shaders unpacked in the core, which the GUI thread otherwise does as it gives the
    program (some 30 ms of one frame, in the start's own transition). Nothing before the core is loaded."""
    from rendering.quick.bootstrap import native_core

    core = native_core()
    if core is not None:
        core.shaders_ahead(program)


#: The modes whose passes depend on what only a frame brings: the bars' colours, the scene, the card it is drawn in.
VARIANT_NEEDS_A_FRAME = frozenset({"bubble", "extruded_spectrum", "sphere", "waveform_ribbon"})


def _prepare_first_draw(mode_id: str, parameters: Any) -> None:
    """The pool's work for any mode: its record's schema (the bind asks for it first, and it alone is loaded), the modules
    above, then the shader packs of the program ``parameters`` ask for (the
    mode's drawn parameters where the caller has them, else None): built here, so the GUI thread's own build takes its
    packs from memory, and unpacked (:func:`_unpack_ahead`). A mode whose variant asks for more than its parameters
    (``VARIANT_NEEDS_A_FRAME``) reads and unpacks its packs itself."""
    from core.visualizer_engine.native_schema import schema_for_mode

    schema_for_mode(mode_id)
    for name in (*FIRST_DRAW_MODULES, *MODE_FIRST_DRAW_MODULES.get(mode_id, ())):
        importlib.import_module(name)
    entry = GENERIC_MODE_PROGRAM_VARIANTS.get(mode_id)
    if entry is None or parameters is None or mode_id in VARIANT_NEEDS_A_FRAME:
        return
    variant_of, program = entry
    try:
        variant = variant_of(parameters_snapshot(parameters))
    except (AttributeError, KeyError):
        logger.debug("[NATIVE_ROUTE] %s's program is not known from its parameters alone", mode_id, exc_info=True)
        return
    _unpack_ahead(program(variant))


#: What a mode's preparation holds until its program takes it: dropped when another mode's activation is requested,
#: and by ``release_preparations`` once the requesting owner's transition settles (committed or abandoned) or it
#: retires (audit 8 Dec, M1: an abandoned request held ~25 MB of floor maps).
MODE_DISCARD: dict[str, Callable[[], None]] = {"waveform_ribbon": _discard_waveform}


def _preparation_present(mode_id: str) -> bool:
    """Whether ``mode_id``'s first-entry preparation is already requested or held (nothing more to ask for): Waveform's
    reservation is pending, or an item holds its maps."""
    if mode_id != "waveform_ribbon":
        return False
    from rendering.quick.scene3d import waveform_prefetch

    return waveform_prefetch.pending() or waveform_prefetch.consumers() > 0


def _discard_untaken_preparations() -> None:
    """A closing route's own request that no item took: dropped unless an item holds the maps (then it is taken)."""
    prefetch = sys.modules.get("rendering.quick.scene3d.waveform_prefetch")
    if prefetch is not None and prefetch.consumers() == 0:
        prefetch.discard()


def release_preparations() -> None:
    """Drop every mode's untaken preparation (``MODE_DISCARD``)."""
    for discard in MODE_DISCARD.values():
        discard()


def prepare_mode(mode_id: str, thread_manager: Any | None, parameters: Any = None) -> bool:
    """Start ``mode_id``'s preparation on ``thread_manager``'s IO pool: what its first draw loads and reads
    (``_prepare_first_draw``) and its own first-entry work (``MODE_PREPARE``). Nothing without a manager (the first draw
    then does that work itself, as before). Its failure is logged and changes nothing in the same way. Every other mode's
    untaken preparation is dropped first (``MODE_DISCARD``). True when a preparation that holds something started (its
    owner releases it once its transition settles: ``release_preparations``)."""
    for other, discard in MODE_DISCARD.items():
        if other != str(mode_id):
            discard()
    if thread_manager is None:
        return False
    prepare = MODE_PREPARE.get(str(mode_id))
    own = None if prepare is None else prepare()

    first_draw = functools.partial(_prepare_first_draw, str(mode_id), parameters)
    thread_manager.submit_io_task(functools.partial(_run_preparation, str(mode_id), first_draw, own))
    return own is not None


def _run_preparation(mode_id: str, *works: Callable[[], None] | None) -> None:
    for work in works:
        try:
            if work is not None:
                work()
        except Exception:
            logger.exception("[NATIVE_ROUTE] %s's preparation failed (its first draw does that work itself)", mode_id)


_loaded_ahead: set[str] = set()                 # the modes asked for: each once a process, a broken one too


def load_ahead(mode_ids: Iterable[str], thread_manager: Any | None) -> None:
    """What the first draw of each mode loads, in one job on the pool, in this order: its schema and its modules alone, so
    nothing is held and nothing has to be given back. The hosts ask once their first Visualizer is on screen, for the modes
    a click may bring next, so no switch imports on the interface's thread. Nothing without a manager."""
    coming = [mode_id for mode_id in dict.fromkeys(map(str, mode_ids)) if mode_id not in _loaded_ahead]
    if thread_manager is None or not coming:
        return

    def load() -> None:
        for mode_id in coming:
            _run_preparation(mode_id, functools.partial(_prepare_first_draw, mode_id, None))

    thread_manager.submit_io_task(load)
    _loaded_ahead.update(coming)                            # a pool that refuses the job raises: they may be asked for again


def waveform_resources(snapshot: Any) -> tuple[Any, Callable[[Any], None]]:
    """Waveform's meshes and floor maps (N5.4): (their key, a sender onto a ``NativeMode``). The floor's footprint
    (``waveform_plan.floor_vertices``, six vec3 corners) and the sparks' quad (``waveform_plan.BURST_QUAD``), and the floor's
    albedo, roughness (RGBA8) and slope (RGBA16F) maps with their chains (``waveform_plan.floor_images``, the Python
    renderer's same bytes), sent once per floor: the item keeps them across programs."""
    floor = snapshot.logical.mode_state.scene.floor
    key = (str(floor.albedo), str(floor.roughness), str(floor.height))

    def send(item: Any) -> None:
        from rendering.native.mode import MeshAttribute, RecordLayout
        from rendering.quick.scene3d.waveform_plan import BURST_QUAD, floor_images, floor_vertices

        item.mesh("floor", floor_vertices(), RecordLayout(12, (MeshAttribute("aPosition", 3, 0),)))
        item.mesh("burst_quad", struct.pack("8f", *BURST_QUAD), RecordLayout(8, (MeshAttribute("aPosition", 2, 0),)))
        for name, (pixels, size, fmt) in floor_images(floor).items():
            item.texture(name, pixels.tobytes(), size, mips=True, format=fmt)

    return key, send


#: The generic modes the core draws from data alone (D12, ``rendering.native.mode``): mode id -> its settings function
#: ``(snapshot, card) -> members by name``. Its program is its own fragment pack (one pass, straight alpha over, as the
#: Python render host blends), its record its runtime schema (``native_schema.schema_for_mode``).
GENERIC_MODE_SETTINGS: dict[str, Callable[[Any, dict], dict]] = {
    "devcurve": _devcurve_settings,
    "bubble": _bubble_settings,
    "oscilloscope": _oscilloscope_settings,
}
_QUALITY_KEYS = tuple(f"scene3d_{feature}" for feature in QUALITY_FEATURES)


def quality_choices(snapshot: Any) -> tuple:
    """The 3D quality features the drawn snapshot carries (None: off): VRS and the Render Method each choose a program."""
    parameters = snapshot.logical.mode_state.parameters
    return tuple(parameters.get(key) for key in _QUALITY_KEYS)


#: The modes whose variant may change while none of their settings members does -> what of the snapshot changes it. The route
#: compares that at each update, so it is a few values and not the whole variant (Extruded Bubble's takes 49 us): Waveform's
#: Key Light is the scene's, and turning it on or off is another program; so is a 3D quality feature in the modes that carry it.
GENERIC_MODE_SCENE_VARIANTS: dict[str, Callable[[Any], Any]] = {
    "waveform_ribbon": lambda snapshot: GENERIC_MODE_PROGRAM_VARIANTS["waveform_ribbon"][0](snapshot),
    "extruded_bubble": quality_choices,
    "concrete_rain": quality_choices,
}
#: Bubble's settings function by name (its diagnostics and tests call it directly).
BUBBLE_SETTINGS = _bubble_settings
#: A generic mode's explicit-size targets' sizes: mode id -> ``(snapshot, settings) -> {target: size}``, sent when they
#: change (``NativeMode.target_size``) and again after a new program.
GENERIC_MODE_TARGET_SIZES: dict[str, Callable[[Any, dict], dict]] = {
    "bubble": _bubble_target_sizes,
}
#: A generic mode with more than its one fragment pass: mode id -> ``(variant of the drawn snapshot, the variant's
#: program builder)``. What a Setting turns on or off (the Oscilloscope's Glow) is the variant, never a test per frame
#: (N5.1, D17 choice E): the route builds its program at the bind and again only when the variant changes.
GENERIC_MODE_PROGRAM_VARIANTS: dict[str, tuple[Callable[[Any], Any], Callable[[Any], dict]]] = {
    "oscilloscope": (oscilloscope_glow, oscilloscope_program),
    "bubble": (bubble_brightness_variant, bubble_brightness_program),
}
#: A generic mode with meshes and item textures of its own (N5.4, Waveform): mode id -> ``snapshot -> (key, sender)``;
#: the sender puts them on the item when the key changes (and again when the core finds a texture lost).
GENERIC_MODE_RESOURCES: dict[str, Callable[[Any], tuple[Any, Callable[[Any], None]]]] = {}
#: A generic mode whose record is drawn from the card's own camera (N5.4, Waveform): mode id -> ``snapshot -> bool``,
#: whether the frame may be published for the card it is drawn on; a frame that may not is held (the previous one
#: stays drawn), never encoded.
GENERIC_MODE_FRAME_GATES: dict[str, Callable[[Any], bool]] = {}
#: A generic mode whose record and resources follow a state its drawn item holds between frames (N5.3, Extruded
#: Spectrum's Mirror Faces wallpaper history, per drawn item: two displays may show two wallpapers): mode id -> its
#: factory. The item holds one, made afresh at each new activation and when it draws another mode, and a display move
#: carries it to the target's item (``take_history`` / ``carry_history``), but not a state that says what its own item's
#: images hold (``moves_with_display`` False: Concrete Rain's kept street); the mode's schema encodes with it (``encode_held(snapshot, held)``) and its resources function takes it (``(snapshot, held) -> (key,
#: sender)``).
GENERIC_MODE_HELD: dict[str, Callable[[], Any]] = {}
#: A generic mode whose drawn content may reach past its card (N5.3, Extruded Spectrum's Allow Overflow): mode id ->
#: ``render node frame -> the renderer's reached scene target frame, or None`` (kept to the card). The composite then
#: covers the reach (``composite.composite_geometry``'s admitted overflow) and the card's scene_item is the reach's.
GENERIC_MODE_OVERFLOW: dict[str, Callable[[Any], Any]] = {}


def waveform_frame_ready(snapshot: Any) -> bool:
    """Whether a Waveform frame's framed view (the camera its record is built from, ``core.framed_view``) is the
    drawn card's (``framed_view.resolve_framed_view``): before the scene first sends its view, and on a resize
    edge until the worker's frames catch up, it is not, and the frame is held (Item 2's design, D5.5). A frame whose
    ribbon is not ready yet (its history still priming, the first second of a model) is held too: the Python renderer
    draws nothing for it (``QuickWaveformRibbonRenderer._draw``), and a model is new only with a new runtime
    generation, whose route shows nothing until its first published frame (layer L's first run)."""
    from rendering.quick.visualizer.framed_view import resolve_framed_view

    state = snapshot.logical.mode_state
    if not bool(getattr(state, "ready", False)):
        return False
    view = tuple(getattr(state, "framed_view", ()) or ())
    drawn = resolve_framed_view(snapshot.presentation)
    return bool(view) and drawn is not None and view == tuple(drawn)
#: Waveform's route entries (N5.4; registered at the port's acceptance, playbook checklist 18): each table above's entry.
GENERIC_MODE_SETTINGS["waveform_ribbon"] = _waveform_settings
GENERIC_MODE_PROGRAM_VARIANTS["waveform_ribbon"] = (waveform_variant, waveform_program)
GENERIC_MODE_TARGET_SIZES["waveform_ribbon"] = _waveform_target_sizes
GENERIC_MODE_RESOURCES["waveform_ribbon"] = waveform_resources
GENERIC_MODE_FRAME_GATES["waveform_ribbon"] = waveform_frame_ready


def _extruded_bubble_settings(snapshot: Any, card: dict) -> dict:
    from rendering.native.extruded_bubble_values import settings

    return settings(snapshot, card)


def _extruded_bubble_variant(snapshot: Any) -> tuple:
    from rendering.native.extruded_bubble_program import variant_of

    return variant_of(snapshot)


def _extruded_bubble_program(variant: tuple) -> dict:
    from rendering.native.extruded_bubble_program import program

    return program(variant)


def _extruded_bubble_target_sizes(snapshot: Any, settings: dict | None = None) -> dict:
    from rendering.native.extruded_bubble_program import target_sizes

    return target_sizes(snapshot, settings)


#: Extruded Bubble's route entries (N5.6; registered at the port's acceptance, playbook checklist 18): its settings,
#: its program by the scene's samples (``extruded_bubble_program.variant_of``) and its explicit target sizes. Its
#: drift geometry reaches the core through the stream's D3 arena (``extruded_bubble_native_schema.DRIFT``).
GENERIC_MODE_SETTINGS["extruded_bubble"] = _extruded_bubble_settings
GENERIC_MODE_PROGRAM_VARIANTS["extruded_bubble"] = (_extruded_bubble_variant, _extruded_bubble_program)
GENERIC_MODE_TARGET_SIZES["extruded_bubble"] = _extruded_bubble_target_sizes


def _neon_lake_settings(snapshot: Any, card: dict) -> dict:
    from rendering.native.shockwave_grid_values import settings

    return settings(snapshot, card)


def _neon_lake_variant(snapshot: Any) -> tuple:
    from rendering.native.shockwave_grid_program import variant_of

    return variant_of(snapshot)


def _neon_lake_program(variant: tuple) -> dict:
    from rendering.native.shockwave_grid_program import program

    return program(variant)


def _neon_lake_target_sizes(snapshot: Any, settings: dict | None = None) -> dict:
    from rendering.native.shockwave_grid_program import target_sizes

    return target_sizes(snapshot, settings)


def _neon_lake_resources(snapshot: Any) -> tuple[Any, Callable[[Any], None]]:
    from rendering.native.shockwave_grid_program import resources

    return resources(snapshot)


#: Neon Lake's route entries (N5.5; registered at the port's last step, playbook checklist 18): its settings, its
#: program by Settings variant (``shockwave_grid_program.variant_of``), its exact target sizes (the scene and the two
#: shaft levels) and its meshes and terrain textures (``shockwave_grid_program.resources``).
GENERIC_MODE_SETTINGS["shockwave_grid"] = _neon_lake_settings
GENERIC_MODE_PROGRAM_VARIANTS["shockwave_grid"] = (_neon_lake_variant, _neon_lake_program)
GENERIC_MODE_TARGET_SIZES["shockwave_grid"] = _neon_lake_target_sizes
GENERIC_MODE_RESOURCES["shockwave_grid"] = _neon_lake_resources


def _extruded_spectrum_settings(snapshot: Any, card: dict) -> dict:
    from rendering.native.extruded_spectrum_values import settings

    return settings(snapshot, card)


def _extruded_spectrum_variant(snapshot: Any) -> tuple:
    from rendering.native.extruded_spectrum_program import variant_of

    return variant_of(snapshot)


def _extruded_spectrum_program(variant: tuple) -> dict:
    from rendering.native.extruded_spectrum_program import program

    return program(variant)


def _extruded_spectrum_resources(snapshot: Any, held: Any) -> tuple[Any, Callable[[Any], None]]:
    from rendering.native.extruded_spectrum_program import resources_held

    return resources_held(snapshot, held)


def _extruded_spectrum_held() -> Any:
    from rendering.native.extruded_spectrum_values import Reflection

    return Reflection()


def _extruded_spectrum_overflow(frame: Any) -> Any:
    from rendering.native.extruded_spectrum_program import overflow_frame

    return overflow_frame(frame)


#: Extruded Spectrum's route entries (N5.3; registered at the port's last step, playbook checklist 18): its settings,
#: its program by Settings variant (``extruded_spectrum_program.variant_of``), its box and wallpaper textures by the
#: drawn item's Mirror Faces history (``resources_held`` of ``extruded_spectrum_values.Reflection``), and its reach
#: past the card (Allow Overflow, ``extruded_spectrum_program.overflow_frame``).
GENERIC_MODE_SETTINGS["extruded_spectrum"] = _extruded_spectrum_settings
GENERIC_MODE_PROGRAM_VARIANTS["extruded_spectrum"] = (_extruded_spectrum_variant, _extruded_spectrum_program)
GENERIC_MODE_RESOURCES["extruded_spectrum"] = _extruded_spectrum_resources
GENERIC_MODE_HELD["extruded_spectrum"] = _extruded_spectrum_held
GENERIC_MODE_OVERFLOW["extruded_spectrum"] = _extruded_spectrum_overflow


def _sphere_settings(snapshot: Any, card: dict) -> dict:
    from rendering.native.sphere_values import settings

    return settings(snapshot, card)


def _sphere_variant(snapshot: Any) -> tuple:
    from rendering.native.sphere_program import variant_of

    return variant_of(snapshot)


def _sphere_program(variant: tuple) -> dict:
    from rendering.native.sphere_program import program

    return program(variant)


def _sphere_resources(snapshot: Any, held: Any) -> tuple[Any, Callable[[Any], None]]:
    from rendering.native.sphere_program import resources_held

    return resources_held(snapshot, held)


def _sphere_overflow(frame: Any) -> Any:
    from rendering.native.sphere_program import overflow_frame

    return overflow_frame(frame)


#: Sphere's route entries (N5.3; registered at the port's last step, playbook checklist 18): its settings, its program
#: by Settings variant (``sphere_program.variant_of``: the shadow's layers, the outtake draws, the front face), its
#: voxel mesh and wallpaper textures by the drawn item's Mirror Cubes history (``resources_held`` of Extruded Spectrum's
#: ``Reflection``), and its reach past the card (Scene Overflow, ``sphere_program.overflow_frame``).
GENERIC_MODE_SETTINGS["sphere"] = _sphere_settings
GENERIC_MODE_PROGRAM_VARIANTS["sphere"] = (_sphere_variant, _sphere_program)
GENERIC_MODE_RESOURCES["sphere"] = _sphere_resources
GENERIC_MODE_HELD["sphere"] = _extruded_spectrum_held
GENERIC_MODE_OVERFLOW["sphere"] = _sphere_overflow


def _concrete_rain_settings(snapshot: Any, card: dict) -> dict:
    from rendering.native.concrete_rain_values import settings

    return settings(snapshot, card)


def _concrete_rain_variant(snapshot: Any) -> tuple:
    from rendering.native.concrete_rain_values import variant_of

    return variant_of(snapshot)


def _concrete_rain_program(variant: tuple) -> dict:
    from rendering.native.concrete_rain_values import program

    return program(variant)


def _concrete_rain_target_sizes(snapshot: Any, settings: dict | None = None) -> dict:
    from rendering.native.concrete_rain_values import target_sizes

    return target_sizes(snapshot, settings)


def _concrete_rain_held() -> Any:
    from core.kept_street import KeptStreet

    return KeptStreet()


#: Concrete Rain's route entries (step 3c, ``Docs/Tasks/Design/Concrete_Rain.md``): one program over its baked packs, its
#: kept images at the drawn card's size, and how far the drawn item's street is marched (``core.kept_street``).
GENERIC_MODE_SETTINGS["concrete_rain"] = _concrete_rain_settings
GENERIC_MODE_PROGRAM_VARIANTS["concrete_rain"] = (_concrete_rain_variant, _concrete_rain_program)
GENERIC_MODE_TARGET_SIZES["concrete_rain"] = _concrete_rain_target_sizes
GENERIC_MODE_HELD["concrete_rain"] = _concrete_rain_held
#: The modes the native core draws (D10: a mode offers ``vulkan`` once its port passes; see
#: ``visualizer_mode_registry`` ``renderer_backends``): Spectrum's hand-written item (N2.5) and the generic modes.
NATIVE_MODE_IDS = frozenset({"spectrum", *GENERIC_MODE_SETTINGS})

#: One slot of a native mode's stream (Spectrum's record is 1488 bytes, Spline Curve's 3200; the slot shape rounds it);
#: a larger record (Bubble's) takes whole multiples of it (``_slot_bytes``).
_SLOT_BYTES = 4096


def _slot_bytes(mode_id: str) -> int:
    """The slot size of ``mode_id``'s stream: its record and the slot's own words, in whole 4096-byte steps."""
    from core.visualizer_engine.native_schema import schema_for_mode
    from core.visualizer_engine.packet_abi import SLOT_OVERHEAD

    needed = schema_for_mode(mode_id).layout.size + SLOT_OVERHEAD
    return max(_SLOT_BYTES, -(-needed // _SLOT_BYTES) * _SLOT_BYTES)
#: How long the native item fades in and out (fade, never vanish: audit N29 M1): the Visualizer's own activation fade,
#: read from its owner (round 2, L5).
FAILURE_FADE_MS = round(ACTIVATION_SCENE_FADE_DURATION_S * 1000.0)
#: Frames the core may refuse in a row (each keeps the last drawn one) before the native item fades out (round 2, M5):
#: half a second at 60 frames, so a lasting refusal never stands as a frozen card.
REFUSED_RUN_FADE = 30


def _log_warm_up(identity: Any, status: Any) -> None:
    """``--viz`` only, once per activation at its first drawn frame: its build's warm-up (step 6, ABI 53 and 59): the
    units, the render thread's creates (all, fast, longest) and the records spent warming, then the units primed on the
    job thread, their compile time there, the waits, the in-frame fallbacks after the wait's bound and the skipped."""
    logger.info(
        "[VISUALIZER][NATIVE] Warm-up of mode=%s activation=%s: build %d, %d unit(s), %d record(s) warming; created "
        "%d (%d fast) in %.1f ms, longest %.1f ms; primed %d in %.1f ms on the job thread, waits %d, fallbacks %d, "
        "skipped %d", getattr(identity, "mode_id", "?"), getattr(identity, "activation_id", "?"), status.warm_build,
        status.build_units, status.warm_records, status.pipelines_created, status.fast_creates, status.create_ns / 1e6,
        status.max_create_ns / 1e6, status.primed, status.prime_ns / 1e6, status.prime_waits, status.prime_fallbacks,
        status.prime_skipped)


class NativeVisualizerRoute:
    """One Visualizer item's native drawing: a native item in ``content_host`` and the frame stream it reads."""

    #: The item's surface texels: RGBA8 (lead's decision, N2.5 round 5). RGBA16F gave rule (a) nothing (52,238 steady
    #: pixels over one level against RGBA8's 52,213 before the quad alignment that fixed it) at twice the memory; the
    #: composite keeps ``surface_format`` as a harness switch only (``spectrum_check`` / ``owner_render_parity``
    #: ``--surface-format``).
    surface_format = "rgba8"
    #: The held state each drawn item keeps per mode (None: ``GENERIC_MODE_HELD``). A host that draws one instant of a
    #: scene rather than a running show (the Studio, N5.8) gives its own factories here.
    held_factories: dict[str, Callable[[], Any]] | None = None
    #: Whether an activation whose first frame comes late (a wait for the window's framebuffer, a failure) fades in
    #: (M2). A host whose every frame is one instant shown as it is (the Studio's preview and snapshots) shows it at
    #: once; a failure's fade-out and its fade back in stay.
    late_first_frame_fades = True
    #: A display move's history waiting for this route's bind of its activation (``carry_history``).
    _carried: CarriedHistory | None = None
    #: The activation a display move asked its storage capture for (``capture_history``).
    _capture_identity: Any = None
    #: This route asked the pool for its mode's first-entry preparation (``_prepare_for_bind``); dropped at close if
    #: no item took it.
    _requested_preparation = False

    def __init__(self, core: Any, content_host: Any) -> None:
        self._core = core
        self._content_host = content_host
        # One native item per kind (``_content_kind``): Spectrum's own, and one generic item every generic mode is
        # drawn on (its program retargeted between them; made anew once Spectrum took over from one, ``bind``).
        # ``_content`` is the bound identity's.
        self._contents: dict[str, Any] = {}
        self._lent: list = []                         # contents lent to a move's target (``take_history``)
        self._content: Any = None
        self._memory: Any = None
        self._writer: Any = None
        self._identity: Any = None
        self._code = 0
        self._card: dict | None = None
        self._settings: dict | None = None
        self._placed: tuple | None = None
        self._snapshot: Any = None
        self._faded_out = False       # faded out within an activation: its next showing fades back in
        self._prepared_reported = False   # --viz: the bound activation's warm-up line was written
        self._late: Any = None        # the identity whose first frame comes late (a failure, a wait): it fades in (M2)
        self._failure: tuple | None = None   # the inputs a failed sync had (nothing is retried until they change)
        self._core_failure: str | None = None   # the core's content failing (M4, M5): the item faded out until it draws
        self._core_draws = 0          # the core's draws when it failed: recovered once they move
        self._recheck = False         # an edge fired: the next sync reads the core's status even at rest
        self._reach_held: tuple | None = None    # the sync's overflow answer, for its card (``_overflow``)
        self._request_update: Callable[[], Any] | None = None
        self._edges: dict[str, _WindowEdge] = {}
        self._frame_edge: Any = None  # made at the first resize: a window that never changes has none
        self._at_frame = False        # inside that edge: the coming frame's pixels may be asked for
        self._told: Any = None        # the composite that has read its window's framebuffer before
        self._frame_trace = current_frame_trace()   # --frame-trace only (None otherwise): the route's update requests
        self._trace_publications = _NativeTracePublications() if self._frame_trace is not None else None
        self.failures = 0
        self.waits = 0
        self.published = 0
        self.closed = False

    # ------------------------------------------------------------------------------------------------ binding

    @property
    def identity(self) -> Any:
        return self._identity

    @property
    def spectrum(self) -> Any:
        """The native Spectrum item (None until made)."""
        content = self._contents.get("spectrum")
        return None if content is None else content.item

    @property
    def native_item(self) -> Any:
        """The bound identity's native item (None while nothing is bound)."""
        return None if self._content is None else self._content.item

    @property
    def trace_composite(self) -> Any:
        """The bound composite's actual native draw counter, read only by the window trace."""
        return None if self._content is None else self._content.composite

    def trace_draw_identity(self, composite: Any, stamp: Any) -> NativeTracePublication | None:
        """Resolve only the exact successful-draw packet stamp; never the route's latest GUI snapshot."""
        provenance = self._trace_publications
        return provenance.resolve(composite, stamp) if provenance is not None else None

    def hud_reading(self) -> NativeHudReading | None:
        """``--perf`` HUD only, read once a HUD second on the GUI thread (never per frame): the bound mode, its
        composite and the core's own draw count of it (``content_status``: a counter the native item keeps), and the
        last published frame's logical revision and timestamp. None while nothing is bound or the item draws no mode."""
        identity, content = self._identity, self._content
        if identity is None or content is None:
            return None
        status = content.composite.content_status()
        if status is None:
            return None
        logical = getattr(self._snapshot, "logical", None)
        return NativeHudReading(
            mode_id=str(identity.mode_id), composite=content.composite, draws=int(status.draws),
            revision=int(getattr(self._snapshot, "logical_revision", 0) or 0),
            logical_timestamp=float(getattr(logical, "logical_timestamp", 0.0) or 0.0))

    def renderer_prepared(self, identity: Any) -> bool:
        """GUI thread, the prepared reveal's edge (step 6, the 3D swap fade): whether the core has drawn a frame of
        ``identity``'s stream, its build's pipelines all made (ABI 53: a record that still makes one draws nothing). The
        owner reads it at its presents while it holds the target's fade at zero, so the fade starts on the first drawn
        frame, never at the swap. False while another identity (or none) is bound; True once the content fails (the
        route fades its card itself) or reports nothing."""
        content = self._content
        if self.closed or content is None or identity != self._identity:
            return False
        status = content.composite.content_status()
        if status is None or status.failing:
            return True
        prepared = status.binds > 0 and status.drawn_bind == status.binds
        if prepared and not self._prepared_reported:
            self._prepared_reported = True
            shader_notes.quiet_moment()
            if is_viz_diagnostics_enabled():
                _log_warm_up(identity, status)
        return prepared

    @property
    def records_short(self) -> int:
        """How many more drawn records of the frame it shows the bound mode's kept picture wants before it is whole
        (Concrete Rain's street, marched over many records: ``core.kept_street``); 0 for every other mode. A live stream
        brings them by itself; whoever shows one still frame (a capture, a paused Studio) offers it again until then."""
        content = self._content
        held = getattr(content, "_held", None)
        if self._identity is None or held is None or held[0] != str(self._identity.mode_id):
            return 0
        return int(getattr(held[1], "records_short", 0))

    def renderer_preparation_progress(self, identity: Any) -> int:
        """The warm units the bound content has run (ABI 53) and its prime edges (ABI 59: each take and each end of a
        unit primed on the job thread): the prepared reveal's bound runs from the last one, so a warm-up that keeps
        going is never cut short by the deadline. 0 while ``identity`` is not the bound one."""
        content = self._content
        if self.closed or content is None or identity != self._identity:
            return 0
        status = content.composite.content_status()
        return 0 if status is None else int(status.warm_done) + int(status.prime_edges)

    def renderer_preparation_running(self, identity: Any) -> bool:
        """True while a warm unit of the bound content is queued or priming on the job thread (ABI 59): one cold compile
        there runs for seconds with no edge, the GUI live meanwhile, and a unit may wait behind another display's, so
        the owner counts it as progress (its liveness and its reveal's bound). False while ``identity`` is not the
        bound one."""
        content = self._content
        if self.closed or content is None or identity != self._identity:
            return False
        status = content.composite.content_status()
        return status is not None and int(status.prime_unfinished) > 0

    def renderer_units_left(self, identity: Any) -> tuple[int, int]:
        """How many of the bound content's pipelines are still to be made, and of how many: ``(0, 0)`` while nothing is
        (not begun, all made, or ``identity`` is not the bound one)."""
        content = self._content
        if self.closed or content is None or identity != self._identity:
            return 0, 0
        status = content.composite.content_status()
        if status is None or status.warm_pending <= 0:
            return 0, 0
        return int(status.warm_pending), max(int(status.build_units), int(status.warm_pending))

    def bound_content_status(self) -> tuple[str, Any] | None:
        """GUI thread, a reading (the live check's per-switch warm report): (the bound mode's id, its content's
        ``ContentStatus`` from ``rendering.native.composite``, None when the core reports none), or None with nothing
        bound. Nothing is changed."""
        content = self._content
        if self.closed or content is None or self._identity is None:
            return None
        return str(self._identity.mode_id), content.composite.content_status()

    def prepare(self) -> None:
        """At attach (long before an activation): each kind's native item made and its synchronisation asked for, so it
        has read its window's framebuffer by the first activation of any native mode (round 2, L1: only its own
        synchronisation reads it). Never raises; a failure is retried at the first sync."""
        if self.closed:
            return
        for kind in _CONTENT_KINDS:
            def make(kind=kind) -> None:
                self._content_of(kind).composite.update()

            self._guarded(make)

    def set_update_request(self, request: Callable[[], Any] | None) -> None:
        """The item's update (a bound method, held weakly): what a window edge re-runs (round 2, M3, M4)."""
        if request is None:
            self._request_update = None
        elif hasattr(request, "__self__"):
            method = weakref.WeakMethod(request)
            self._request_update = lambda: (method() or (lambda: None))()
        else:
            self._request_update = request

    def bind(self, identity: Any) -> None:
        """Draw ``identity``'s frames (a native mode's activation); the previous stream retires."""
        if self.closed:
            raise RuntimeError("the native Visualizer route is closed")
        mode_id = str(identity.mode_id)
        if mode_id not in NATIVE_MODE_IDS:
            raise ValueError(f"the native Visualizer route draws {sorted(NATIVE_MODE_IDS)}, not {mode_id!r} "
                             "(D10: a mode without a renderer on this backend is never offered)")
        if identity == self._identity:
            return
        self.unbind()
        from core.visualizer_engine.packet_abi import FramePacketWriter, create_frame_mapping, mode_code

        # The native item and its program first: a failure there leaves no mapping behind (audit 14 Nov, M1), and a
        # program that did not load is loaded again at the next bind rather than drawn without.
        self._prepare_for_bind(mode_id)
        content = self._content_of(_content_kind(mode_id))
        for other in self._contents.values():
            if other is not content:
                getattr(other, "release_hold", lambda: None)()    # a mode of another content kind: Waveform left
        content.load(mode_id)
        code = mode_code(mode_id)
        values = {"runtime_generation": int(identity.runtime_generation),
                  "engine_generation": int(identity.engine_generation),
                  "activation_id": int(identity.activation_id)}
        memory = create_frame_mapping(generation=values["runtime_generation"], slot_bytes=_slot_bytes(mode_id),
                                      engine_generation=values["engine_generation"],
                                      activation_id=values["activation_id"], mode_code=code,
                                      token=f"route{uuid.uuid4().hex[:10]}")
        writer = None
        try:
            writer = FramePacketWriter(memory.buf)
            content.bind(mode_id, memory.name, {**values, "mode_code": code})
        except BaseException:
            # Nothing of the failed bind stays: the mapping is released, closed and unlinked here.
            if writer is not None:
                writer.release()
            _close_mapping(memory)
            raise
        carried, self._carried = self._carried, None
        adopted = False
        if carried is not None and carried.identity == identity:
            # A display move landed here (``carry_history``): the same activation draws on the source's history.
            adopt = getattr(content, "adopt_history", None)
            if adopt is not None:
                adopt(carried.mode_id, carried.state, carried.storage, release=carried.release)
                adopted = True
        if carried is not None and not adopted:
            _return_history(carried)                       # dropped: the source's item is let go
        self._memory, self._writer = memory, writer
        self._identity = identity
        self._content = content
        self._code = code
        self._card = self._placed = self._settings = None
        self._snapshot = None
        self._resume_mix = 1.0
        self._faded_out = False       # a new activation: its card's content fade brings it in
        self._prepared_reported = False
        for kind, other in tuple(self._contents.items()):
            if other is not content and getattr(other, "holds_mode", False):
                self._guarded(lambda kind=kind: self._renew_content(kind))

    def _renew_content(self, kind: str) -> None:
        """``kind``'s native item, hidden since another kind's mode was bound, made anew. Hidden it is never recorded,
        so nothing releases what its last mode drew with until another generic mode replaces its program: a saver on
        Spectrum kept a 3D mode's targets, maps and meshes for the rest of its run (36 MB after Waveform Ribbon, 16
        Dec). The new item asks for its synchronisation at once, as at attach (``prepare``)."""
        content = self._contents.pop(kind, None)
        if content is not None:
            content.composite.destroy()
        self._content_of(kind).composite.update()

    def _prepare_for_bind(self, mode_id: str) -> None:
        """Plan 13.2t: a route that binds a mode with first-entry work (``MODE_PREPARE``: Waveform's floor maps and shader
        packs) while nothing is prepared or held requests the pool preparation itself, so every host (the saver, the
        Studio's preview, capture tiles) gets it, not only the owner's activation request. Needs the app's shared pool
        (``ThreadManager.get_app_shared``); without one the program does that work itself, as before. A request this
        route made and no item took is dropped when the route closes (``close``)."""
        if mode_id not in MODE_PREPARE or _preparation_present(mode_id):
            return
        try:
            from core.threading.manager import ThreadManager

            if prepare_mode(mode_id, ThreadManager.get_app_shared()):
                self._requested_preparation = True
        except Exception:
            logger.exception("[NATIVE_ROUTE] could not request %s's preparation", mode_id)

    def take_history(self) -> CarriedHistory | None:
        """A display move's source, before its source is cleared (the scene's transfer): the bound activation's held
        history (``GENERIC_MODE_HELD``: Mirror Faces', Mirror Cubes'), moved out of its item for the target's
        ``carry_history``. None with nothing bound or nothing held. A new activation (a preset cycle, a Settings
        generation) never takes one: only a move of the same activation carries it (7 Dec, the operator)."""
        identity, content = self._identity, self._content
        captured, self._capture_identity = self._capture_identity, None
        take = getattr(content, "take_history", None)
        if self.closed or identity is None or take is None:
            return None
        state = take(str(identity.mode_id))
        storage = None
        if captured == identity and content.storage_capture_state() == "landed":
            storage = content.item                    # N3.9: its landed capture, taken by the target inside the core
        if state is None and storage is None:
            return None
        release = None
        if storage is not None:
            # Lent to the target's first settings: this route keeps the item (and all it holds) until the target hands
            # it back, then renews it (``sync(identity=None)`` renews every content that is not lent).
            self._lent.append(content)
            route, lent = weakref.ref(self), weakref.ref(content)

            def release() -> None:
                owner, item = route(), lent()
                if owner is not None and item is not None:
                    owner._release_history(item)
        return CarriedHistory(identity, str(identity.mode_id), state, storage, release)

    def capture_history(self) -> bool:
        """N3.9, a display move's source as its fade-out begins: the bound mode's GPU-held history (its storage buffers:
        Extruded Bubble's drift) captured at the item's next record, so it has landed by the hop. False (nothing asked)
        for a mode holding no storage or with nothing bound."""
        identity, content = self._identity, self._content
        capture = getattr(content, "capture_storage", None)
        if self.closed or identity is None or capture is None:
            return False
        try:
            asked = bool(capture())
        except Exception:                                 # the core refused: the move goes on, the target fresh
            logger.debug("[VISUALIZER][NATIVE] A display move's storage capture was refused", exc_info=True)
            return False
        if asked:
            self._capture_identity = identity
        return asked

    def history_captured(self) -> bool:
        """N3.9: whether the capture ``capture_history`` asked for is no longer pending (landed, or nothing to land).
        True when none was asked for the bound activation."""
        identity, content = self._identity, self._content
        if self._capture_identity is None or self._capture_identity != identity or content is None:
            return True
        return content.storage_capture_state() != "pending"

    def carry_history(self, carried: CarriedHistory | None) -> None:
        """A display move's target, before its bind: ``carried`` is drawn on when this route binds its activation
        (``bind``); a bind of any other activation drops it. None withdraws one."""
        previous, self._carried = self._carried, carried
        if previous is not None and previous is not carried:
            _return_history(previous)

    def _release_history(self, content: Any) -> None:
        """A lent item handed back (``take_history``): renewed unless this route draws with it again (a move back)."""
        if content in self._lent:
            self._lent.remove(content)
        if self.closed or content is self._content or not getattr(content, "holds_mode", False):
            return
        for kind, held in tuple(self._contents.items()):
            if held is content and content not in self._lent:
                self._guarded(lambda kind=kind: self._renew_content(kind))

    def unbind(self) -> None:
        """The bound stream retires (never waits, D1) and the native item is hidden at this edge, as the Python item
        stops drawing the activation at it: the owner's own fades (the scene's, the card's content fade) have run
        before an activation ends, so a fade of the route's own on top would draw the last frame on past the
        Python renderer's (rule (a), ABI 12 build round: 1.3 s of the last frame after a mode switch, up to 9 levels).
        The hide is its own guarded step before the stream retires (round 2, L3): a stream that cannot retire never
        leaves the card shown. The core keeps the frame while no stream is bound."""
        if self._identity is None:
            return
        self._identity = None
        self._capture_identity = None
        self._snapshot = None
        self._card = self._placed = self._settings = None
        self._core_failure = None
        self._disarm_edges()
        content, self._content = self._content, None
        writer, self._writer = self._writer, None
        memory, self._memory = self._memory, None
        try:
            if content is not None:
                # The hide first, on its own (L3); at once, as the Python item (rule (a)).
                self._guarded(lambda: content.composite.set(visible=False, fade_ms=0, resume_mix=1.0))
                try:
                    content.unbind()
                finally:
                    if self._trace_publications is not None:
                        self._trace_publications.reset()
        finally:
            # The route's own mapping goes whatever the native item said (N29 L2): nothing of it outlives the unbind.
            try:
                if writer is not None:
                    writer.release()
            finally:
                if memory is not None:
                    _close_mapping(memory)

    def close(self) -> None:
        """Unbind and destroy the native item (before its content host retires). Idempotent."""
        if self.closed:
            return
        self._guarded(self.unbind)       # an item that went with its window refuses: the rest still goes (R-318)
        self.closed = True
        if self._requested_preparation:
            self._requested_preparation = False
            _discard_untaken_preparations()
        carried, self._carried = self._carried, None
        if carried is not None:
            _return_history(carried)
        self._lent = []
        for edge in self._edges.values():
            self._guarded(edge.close)
        frame_edge, self._frame_edge, self._told = self._frame_edge, None, None
        if frame_edge is not None:
            self._guarded(frame_edge.deleteLater)
        contents, self._contents = list(self._contents.values()), {}
        for content in contents:
            getattr(content, "release_hold", lambda: None)()
            content.composite.destroy()

    # ---------------------------------------------------------------------------------------------- the edges

    def drop(self) -> None:
        """The retained frame is no longer drawn; the stream stays bound (the item's drop edge)."""
        self._snapshot = None
        if self._content is not None and self._identity is not None:
            self._content.drop()

    def retained_snapshot(self, identity: Any) -> Any:
        """The snapshot last published for ``identity`` (the Python node's ``retained_snapshot``)."""
        return self._snapshot if identity is not None and identity == self._identity else None

    def sync(self, *, bridge: Any, identity: Any, presentation: Any, authority: bool,
             scene_opacity: float = 1.0) -> bool:
        """GUI thread, at an update request of the item: the take the Python item makes at its sync, published into
        the stream, and the native item asked for a frame. Returns whether a frame was published.

        ``scene_opacity``: the Visualizer scene's (the item's, ``VisualizerRenderItem.set_scene_opacity``). The native
        item lies in the card's content host, which carries no scene opacity: the drawn frame's content fade takes it
        here (``render_contract.scene_faded_snapshot``, as the Python node folds it), so the shader applies it once and
        Qt's composite never fades the surface for it (two roundings, and another formula where a shader mixes with
        u_fade).

        Never raises (audit 14 Nov, M1; N29 L2). A failure is logged once per run of failures and the native item fades
        out (never vanishes: N29 M1). What is tried again (N29 M1): a failure of the setup (the bind, the program, the
        window's map) when one of its inputs changes (the identity, the window's size or framebuffer, the record's
        placement); a failure of a frame (the admission, the take, its card, settings or publish: round 2, M1) at the
        next update. A window that is not there yet is an ordinary state, logged at debug; a window whose framebuffer
        the native item has not read yet (before its first frame, after a resize) is waited for on its own edges (M3).
        The core's own failures (round 2, M4, M5) fade the item out too, and it fades back in once the core draws."""
        if self.closed:
            return False
        if identity is None:
            self._failure = None
            self._guarded(self.unbind)
            # The Visualizer's source is cleared (a display move away, the owner's retirement): nothing this item held
            # is drawn again. A move took its history first (``take_history``) and the target draws on it; a return
            # carries it back the same way. Every content forgets here, and sends its textures again when it next
            # draws; a new activation forgets its own content's at its bind (``_ModeContent.bind``).
            for content in self._contents.values():
                forget = getattr(content, "forget_history", None)
                if forget is not None:
                    forget()
            # Nothing it held is drawn here again, so every item that holds a mode is renewed now: a display the
            # Visualizer moved away from kept Extruded Bubble's targets, maps and meshes (1.1-1.4 GB at 4K, D1 19 Dec).
            # An item lent to a move's target is renewed when the target hands it back (``_release_history``).
            for kind, content in tuple(self._contents.items()):
                if getattr(content, "holds_mode", False) and content not in self._lent:
                    self._guarded(lambda kind=kind: self._renew_content(kind))
            return False
        if presentation is None:
            # The owner hides the Visualizer (and fades it back in itself): no composite fade on its return (L5).
            self._guarded(lambda: self._hide(fade_back_in=False))
            return False
        from rendering.native.spectrum import FramebufferNotReady

        try:
            metrics = self._window_metrics(presentation, str(identity.mode_id))
        except FramebufferNotReady as exc:
            return self._wait_for_framebuffer(identity, exc)
        except Exception as exc:  # no window yet, or none any more
            return self._fail((identity, None, None), exc, stage="setup")
        if self._at_frame:
            self._arm("afterRendering")                 # these pixels were foreseen: compared with what it then read
        inputs = (identity, metrics, _placement_key(presentation))
        if self._failure is not None:
            failed_inputs, stage = self._failure
            if stage == "setup" and inputs == failed_inputs:
                return False                              # failed closed: nothing per update until an input changes
        try:
            published = self._sync(bridge=bridge, identity=identity, presentation=presentation, authority=authority,
                                   metrics=metrics, scene_opacity=scene_opacity)
        except _FrameFailure as failure:
            return self._fail(inputs, failure.cause, stage="frame")
        except Exception as exc:
            return self._fail(inputs, exc, stage="setup")
        if published and self._failure is not None:
            self._failure = None                          # recovered: the next failure is logged again
        return published

    def _window_metrics(self, presentation: Any, mode_id: str = "spectrum") -> tuple:
        """The window's metrics as ``mode_id``'s native item read them at its own synchronisation; at the edge of a
        resized window's frame, those that frame will have (only for an item that has read its window before: one
        whose size Qt never told rightly is not drawn on a guess)."""
        from rendering.native.spectrum import window_metrics

        composite = self._content_of(_content_kind(mode_id)).composite
        metrics = window_metrics(self._content_host, composite, coming=self._at_frame and composite is self._told)
        self._told = composite
        return metrics

    def _content_of(self, kind: str) -> Any:
        """``kind``'s native item, made on first use, hidden until its first frame is placed: a placement that fades in
        (a late first frame, M2) then fades from nothing (an item made shown would pop in, its fade a no-op: ABI 12
        build round, --unprimed)."""
        content = self._contents.get(kind)
        if content is None:
            content = _SpectrumContent(self._core, self._content_host) if kind == "spectrum" else \
                _ModeContent(self._core, self._content_host, self.held_factories)
            self._contents[kind] = content
            content.composite.set(surface_format=self.surface_format, visible=False)
        return content

    def _guarded(self, step) -> None:
        """A teardown step that must not raise into the item's update (N29 L2): logged instead."""
        try:
            step()
        except Exception:
            logger.debug("[VISUALIZER][NATIVE] A native route teardown step failed", exc_info=True)

    def _fail(self, inputs: tuple, exc: BaseException, *, stage: str) -> bool:
        """The fail-closed state: logged once per run of failures (a window not there yet at debug), the native item
        faded out, the frame not drawn. The identity's next first showing fades in (M2)."""
        from rendering.native.spectrum import WindowNotReady

        if self._failure is None or self._failure[0] != inputs:
            self.failures += 1
            if isinstance(exc, WindowNotReady):
                logger.debug("[VISUALIZER][NATIVE] The native route waits for its window: %s", exc)
            elif self._failure is None:
                logger.error("[VISUALIZER][NATIVE] The native route failed (%s); the native item fades out until it "
                             "draws again", exc, exc_info=exc)
        self._failure = (inputs, stage)
        self._late = inputs[0]
        self._guarded(self._hide)
        return False

    def _wait_for_framebuffer(self, identity: Any, exc: BaseException) -> bool:
        """The native item has not read its window's framebuffer as it is now (M3): the item keeps what it shows (a
        resize does not fade it) and the update runs again, which then cards the frame (the retained one when no new
        one comes). After a resize that is at the edge of the very next frame (``_frame_begins``), so none shows the
        card at its old size. Before the window's first frame, and where the coming size cannot be known (minimised),
        Qt is asked for the item's synchronisation and the window's ``afterSynchronizing`` re-runs it; an unshown
        identity's first frame then fades in (M2)."""
        content = self._contents.get(_content_kind(str(identity.mode_id)))
        composite = None if content is None else content.composite
        if composite is not None and composite is self._told and not self._at_frame and self._request_update is not None:
            self._guarded(self._ask_at_next_frame)
        else:
            if not self._edges.get("afterSynchronizing"):
                self.waits += 1
                logger.debug("[VISUALIZER][NATIVE] The native route waits for its window's framebuffer: %s", exc)
            if self._placed is None:
                self._late = identity
            self._arm("afterSynchronizing")
        if composite is not None:
            self._guarded(composite.update)
        return False

    def _ask_at_next_frame(self) -> None:
        if self._frame_edge is None:
            from rendering.quick.visualizer.frame_edge import FrameEdge

            self._frame_edge = FrameEdge(self._content_host, self._frame_begins)
        self._frame_edge.polish()

    def _frame_begins(self) -> None:
        """GUI thread, right before a frame of a window that was resized: the update, for the pixels it will have."""
        self._at_frame = True
        try:
            self._edge_fired()
        finally:
            self._at_frame = False

    @property
    def failed(self) -> bool:
        """Whether the route is in its fail-closed state (its own failure, or the core's)."""
        return self._failure is not None or self._core_failure is not None

    # ---------------------------------------------------------------------------------------- the window's edges

    def _arm(self, signal: str) -> None:
        """One firing of the window's ``signal`` (queued to the GUI thread) re-runs the item's update."""
        window = self._content_host.window() if self._content_host is not None else None
        if window is None or self._request_update is None:
            return
        edge = self._edges.get(signal)
        if edge is None:
            edge = self._edges[signal] = _WindowEdge(signal, self._edge_fired)
        edge.arm(window)

    def _disarm_edges(self) -> None:
        for edge in self._edges.values():
            self._guarded(edge.disarm)

    def _edge_fired(self) -> None:
        if self.closed:
            return
        self._recheck = True
        request = self._request_update
        if request is not None:
            try:
                request()
            except Exception:
                logger.debug("[VISUALIZER][NATIVE] The native route's update after a window edge failed", exc_info=True)

    # ------------------------------------------------------------------------------------------ the core's health

    def _core_verdict(self, status: Any) -> bool:
        """The core's content health at this sync (M4, M5): a failing build, or a run of refused frames past
        ``REFUSED_RUN_FADE``, fades the item out (logged once per run); it is healthy again once the core draws."""
        if status is None:
            return self._core_failure is None
        problem = None
        if status.failing:
            problem = f"the native content's build failed ({status.failures} failure(s))"
        elif status.refused_run >= REFUSED_RUN_FADE:
            problem = f"the native content refused {status.refused_run} frames in a row"
        if problem is not None:
            if self._core_failure is None:
                self.failures += 1
                self._core_draws = status.draws
                logger.error("[VISUALIZER][NATIVE] %s; the native item fades out until it draws again", problem)
            self._core_failure = problem
            self._late = self._identity
            self._guarded(self._hide)
            return False
        if self._core_failure is not None and status.draws > self._core_draws:
            logger.info("[VISUALIZER][NATIVE] The native content draws again; the native item fades back in")
            self._core_failure = None
        return self._core_failure is None

    def _sync(self, *, bridge: Any, identity: Any, presentation: Any, authority: bool, metrics: tuple,
              scene_opacity: float = 1.0) -> bool:
        if identity != self._identity:
            self.bind(identity)
        if bridge is None:
            return False
        from rendering.native.composite import composite_geometry, window_pixel_ratio
        from rendering.quick.visualizer.render_contract import scene_faded_snapshot

        # On the window's own 2x2 quads (every edge on an even device pixel): the shader's fine derivatives then pair
        # the pixels the Python renderer's did (N2.5 rule (a): an odd target origin moved them at the cap arcs). The
        # device pixels are the window's own (its framebuffer over its logical size, audit 14 Nov H1), never dpr's.
        window_size, window_pixels = metrics
        geometry = composite_geometry(presentation, quad_aligned=True,
                                      pixel_ratio=window_pixel_ratio(window_size, window_pixels))
        # The native item is placed in its content host, which lies where the scene draws the card (R-217: never the
        # record's exact outer origin, half a device pixel away from it at most).
        origin = content_host_origin(presentation)
        placed = (geometry, origin)
        content = self._content
        recheck, self._recheck = self._recheck, False
        sent = False
        sent_bits = 0                                     # --frame-trace only: what this sync sent (see the record)
        published_now = False                             # a frame published this sync (a frame gate may hold it)
        try:
            # The frame's own stage (N29 M1; round 2 M1: the admission and the take too): a failure here is tried
            # again at the next update, never latched for the activation.
            if not authority:
                bridge.admit_at_sync()
            snapshot = bridge.take_for_render(
                runtime_generation=identity.runtime_generation, engine_generation=identity.engine_generation,
                activation_id=identity.activation_id, mode_id=identity.mode_id, required_presentation=presentation,
                allow_presentation_rebase=authority)
            # With no new frame the retained one is carded again when the window or the placement moved (M3: a resize
            # is corrected at rest), and nothing is sent at rest.
            drawn = snapshot if snapshot is not None else self._snapshot
            if drawn is None:
                return False
            # The scene's opacity folded into the drawn content fade, as the Python node folds it (one rounding).
            drawn = scene_faded_snapshot(drawn, scene_opacity)
            overflow = self._overflow(presentation, drawn, metrics)
            if overflow is not None:                      # the drawn content's reach (GENERIC_MODE_OVERFLOW)
                geometry = overflow[0]
                placed = (geometry, origin)
            full = self.card(presentation, drawn, geometry, metrics)
            card = content.shown_card(full, drawn)
            mix = drawn.presentation.resume_mix
            if mix != self._resume_mix:
                content.composite.set(resume_mix=mix)
                self._resume_mix = mix
            if snapshot is None and card == self._card and placed == self._placed and not recheck:
                return False
            if card != self._card:
                content.present(card)
                self._card = card
                sent = True
                sent_bits |= 1
            settings = self.settings(drawn, full)
            if settings != self._settings or content.program_changed(drawn):
                if self._settings is None:
                    # An activation's first: what the core draws with from here on is noted under it, and that is a
                    # program that stands, too.
                    content.composite.label(bridge.label)
                content.settings(settings, drawn)    # by name; re-packed by the core only when they change
                self._settings = settings
                sent = True
                sent_bits |= 2
            if content.target_sizes(drawn, settings):
                sent = True
                sent_bits |= 4
            if content.resources(drawn):
                sent = True
                sent_bits |= 16
            gate = GENERIC_MODE_FRAME_GATES.get(identity.mode_id)
            published_now = snapshot is not None and (gate is None or gate(snapshot))
            if published_now:
                logical = snapshot.logical
                # Encoded from the scene-folded snapshot, as the Python node folds it before its host gates the draw
                # (render_host: prepare, not render, at a folded content fade of 0): a record's drawn frame and its
                # held history (Sphere's drawn, Extruded Spectrum's reached) follow the fade Python draws at.
                payload, payload_schema = content.encode(scene_faded_snapshot(snapshot, scene_opacity))
                provenance = self._trace_publications
                if provenance is not None:
                    provenance.prepare(content.composite, identity, self._code)
                sequence = self._writer.publish(payload, payload_schema=payload_schema,
                                     logical_timestamp=float(logical.logical_timestamp or 0.0),
                                     flags=self.admission_flags(logical), mode_code=self._code,
                                     runtime_generation=int(identity.runtime_generation),
                                     engine_generation=int(identity.engine_generation),
                                     activation_id=int(identity.activation_id))
                if provenance is not None:
                    provenance.remember(sequence, snapshot)
                if identity.mode_id in GENERIC_MODE_HELD and content.resources(drawn):
                    # The record just stepped the held history (a wallpaper change mid-crossfade: checkpoint audit
                    # 14 F2), so its textures follow in this sync, before the core draws the record.
                    sent = True
                    sent_bits |= 16
            healthy =self._core_verdict(content.composite.content_status())
        except _ProgramRefused as refused:
            raise refused.cause from None             # the setup stage's: latched until an input changes
        except Exception as exc:
            raise _FrameFailure(exc) from exc
        if healthy and placed != self._placed and (published_now or self._snapshot is not None):
            # Shown once a frame of its own is published for it, never before. After a fade-out (a failure, a hide) it
            # fades back in, and so does an activation whose first frame came late (M2); a new activation's first
            # frame shows at once, its fade-in the card's own content fade (the Python renderer's: rule (a) holds
            # from the first frame).
            fade = FAILURE_FADE_MS if self._faded_out or (self._late == identity and self.late_first_frame_fades) \
                else 0
            content.composite.place(geometry, origin, visible=True, fade_ms=fade)
            self._placed = placed
            self._faded_out = False
            self._late = None
            self._failure = None                          # shown again: the next failure is logged again
            sent = True
            sent_bits |= 8
        if snapshot is None and not sent:
            return False                                  # an edge's second look that found nothing: no frame for it
        if published_now:
            self._snapshot = snapshot
            self.published += 1
        if sent:
            # What the core builds from (the card, the settings, a new target) is recorded at the next frame: its
            # verdict is read once that frame has rendered, with no new frame needed (M4).
            self._arm("afterRendering")
        content.update()
        trace = self._frame_trace
        if trace is not None:
            trace.record(FrameTraceEvent.NATIVE_ROUTE_UPDATE_REQUEST, revision=sent_bits,
                         auxiliary=0 if snapshot is not None else (1 if recheck else 2))
        return snapshot is not None

    def card(self, presentation: Any, snapshot: Any, geometry: Any, metrics: tuple | None = None) -> dict:
        """The card handed to the native item: the item's own size from the committed record, the drawn inputs from
        the snapshot's (the Python node's split: its item is the record's outer rect, its renderer draws the
        snapshot's presentation). ``metrics``: the window's (logical size, framebuffer pixels)."""
        from rendering.native.spectrum import spectrum_presentation

        window_size, window_pixels = metrics if metrics is not None else self._window_metrics(presentation)
        # The Python renderer's item lies in the content host (R-217): at the drawn card on the display, and wherever
        # the display lies in the window (an R-63 overscan above it).
        placement = {"host_origin": content_host_origin(presentation), "item_origin": self._host_window_origin()}
        overflow = self._overflow(presentation, snapshot, (window_size, window_pixels)) \
            if geometry.overflow_admitted else None
        # ABI 28: the card carries Python's SceneTarget rect (scene_item; the generic item reads it, Spectrum's ignores
        # it): an admitted overflow's reach (GENERIC_MODE_OVERFLOW), else the item's.
        return spectrum_presentation(presentation, geometry, window_size=window_size, window_pixels=window_pixels,
                                     scene_item=True, reach=None if overflow is None else overflow[1],
                                     drawn_presentation=snapshot.presentation, **placement)

    def _overflow(self, presentation: Any, snapshot: Any, metrics: tuple) -> tuple | None:
        """(composite geometry, reach covers or None) of ``snapshot`` drawn on ``presentation``'s card for a mode of
        ``GENERIC_MODE_OVERFLOW`` (``spectrum.overflow_geometry``); None for another mode. The sync's answer is kept for
        its card (one slot, the same snapshot object)."""
        reach = None if self._identity is None else GENERIC_MODE_OVERFLOW.get(str(self._identity.mode_id))
        if reach is None:
            return None
        key = (presentation, tuple(metrics[0]), tuple(metrics[1]), self._host_window_origin())
        held = self._reach_held
        if held is not None and held[0] is snapshot and held[1] == key:
            return held[2]
        from rendering.native.spectrum import overflow_geometry

        result = overflow_geometry(presentation, snapshot, reach, window_size=metrics[0], window_pixels=metrics[1],
                                   host_origin=content_host_origin(presentation), item_origin=key[3])
        self._reach_held = (snapshot, key, result)
        return result

    def _host_window_origin(self) -> tuple[float, float] | None:
        """The content host's top-left in its window, logical (Qt's own scene mapping); None for a host that is not a
        Qt Quick item (the card then takes the display at the window's origin)."""
        map_to_scene = getattr(self._content_host, "mapToScene", None)
        if map_to_scene is None:
            return None
        from PySide6.QtCore import QPointF

        point = map_to_scene(QPointF(0.0, 0.0))
        return (float(point.x()), float(point.y()))

    def settings(self, snapshot: Any, card: dict) -> dict:
        """The Settings- and card-derived members of the drawn frame, by name (the Python renderer's own arithmetic:
        ``spectrum_settings_values``, or the generic mode's ``GENERIC_MODE_SETTINGS`` function). ``card``: the route's
        whole card (``card``)."""
        generic = None if self._identity is None else GENERIC_MODE_SETTINGS.get(str(self._identity.mode_id))
        if generic is not None:
            return generic(snapshot, card)
        from rendering.quick.visualizer.implementations.spectrum import spectrum_settings_values

        return spectrum_settings_values(snapshot.logical, snapshot.presentation,
                                        oriented_size=card["oriented_size"],
                                        content_rect=card["content_rect"], item_from_window=card["item_from_window"],
                                        window_from_target=card["window_from_target"],
                                        target_px=card["target_size"])

    def admission_flags(self, logical: Any) -> int:
        """The slot flags a published frame carries (``_admission_flags``: the core admits by them)."""
        return _admission_flags(logical)

    def _hide(self, *, fade_back_in: bool = True) -> None:
        if self._content is not None and self._placed is not None:
            self._placed = None
            if fade_back_in:
                self._faded_out = True
            self._content.composite.set(visible=False, fade_ms=FAILURE_FADE_MS)   # fade, never vanish (N29 M1)


#: The native items a route holds, one per kind: Spectrum's hand-written item and the generic modes' item.
_CONTENT_KINDS = ("spectrum", "mode")


def _admission_flags(logical: Any) -> int:
    """The slot flags of ``logical``'s publication (``publication_flags``), as the core's admission reads them. The
    core admits a playing frame only with ``FLAG_SOURCE_CURRENT`` (``stream_source.cpp``): the Python node's rule
    (``render_contract.snapshot_is_render_admissible``) for a mode whose first reactive output must come from its
    tracked source. A mode that animates by itself (Spline Curve) is admitted by the Python node without a current
    source, so its frames carry the bit as admitted: the native item then draws every frame the Python renderer draws
    (rule (a); without it the first frames of an activation were refused, N5.1)."""
    from core.visualizer_engine.packet_abi import FLAG_SOURCE_CURRENT
    from core.visualizer_engine.packet_mailbox import publication_flags
    from widgets.spotify_visualizer import mode_capabilities

    flags = publication_flags(logical)
    if not mode_capabilities.requires_authoritative_first_source(getattr(logical, "mode_id", "")):
        flags |= FLAG_SOURCE_CURRENT
    return flags


def _content_kind(mode_id: str) -> str:
    """The kind of native item that draws ``mode_id``; a mode the route does not draw is refused (ValueError)."""
    if mode_id == "spectrum":
        return "spectrum"
    if mode_id in GENERIC_MODE_SETTINGS:
        return "mode"
    raise ValueError(f"the native Visualizer route draws {sorted(NATIVE_MODE_IDS)}, not {mode_id!r} "
                     "(D10: a mode without a renderer on this backend is never offered)")


class _SpectrumContent:
    """The native Spectrum (N2.5, ``rendering.native.spectrum.NativeSpectrum``): its program loaded once, its stream
    bound at the route's bind, the route's whole card handed over."""

    def __init__(self, core: Any, host: Any) -> None:
        self.item = core.spectrum(host)
        self.composite = self.item.composite
        self._programmed = False      # the mode's pack is loaded into the native item

    def load(self, mode_id: str) -> None:
        if not self._programmed:
            from rendering.native.program_values import mode_fragment_pack

            # The product's own pack (tools/regen_qrc.py --shaders), loaded at run time: no module build for a shader
            # change (N2.5's standing port rule).
            self.item.program(mode_fragment_pack(mode_id))
            self._programmed = True

    def bind(self, mode_id: str, mapping_name: str, expect: dict) -> None:
        self.item.bind(mapping_name, expect=expect)

    def unbind(self) -> None:
        self.item.unbind()

    def shown_card(self, card: dict, snapshot: Any) -> dict:
        return card

    def present(self, card: dict) -> None:
        self.item.present_raw(card)

    def settings(self, values: dict, snapshot: Any = None) -> None:
        self.item.settings(values)

    def program_changed(self, snapshot: Any) -> bool:
        return False

    def target_sizes(self, snapshot: Any, settings: dict) -> bool:
        return False

    def resources(self, snapshot: Any) -> bool:
        return False

    def encode(self, snapshot: Any) -> tuple[bytes, int]:
        from core.visualizer_engine import spectrum_native_schema

        return spectrum_native_schema.encode(snapshot.logical), spectrum_native_schema.SCHEMA_ID

    def drop(self) -> None:
        self.item.drop_retained_frame()

    def update(self) -> None:
        self.item.update()


class _SentResources:
    """The item as a mode's resources sender sees it (``GENERIC_MODE_RESOURCES``): each mesh and texture goes onto
    ``item`` and its name into ``names`` (``("mesh" | "texture", name)``), so the route can remove what a mode left
    once another mode's program is drawn (checkpoint audit 13 F3). Anything else is the item's own."""

    def __init__(self, item: Any, names: set) -> None:
        self.item, self._names = item, names

    def mesh(self, name: str, *args: Any, **kwargs: Any) -> None:
        self.item.mesh(name, *args, **kwargs)
        self._names.add(("mesh", str(name)))

    def texture(self, name: str, *args: Any, **kwargs: Any) -> None:
        self.item.texture(name, *args, **kwargs)
        self._names.add(("texture", str(name)))

    def __getattr__(self, name: str) -> Any:
        return getattr(self.item, name)


#: A forgotten resources key (``_ModeContent.forget_history``): equal to no key a resources function returns.
_FORGOTTEN_KEY = object()


class _ModeContent:
    """The generic modes' native item (D12, ``rendering.native.mode.NativeMode``), retargeted between them by its
    program. Its program is the mode's own fragment pack, one pass blended as the Python render host blends (straight
    alpha over the transparent target). A program is admitted against its settings, so the stream is bound with the
    first settings of an activation: the program first when the item draws another mode (with those settings), else
    the settings; then the stream with its runtime schema (``native_schema.schema_for_mode``)."""

    _held_carried = False       # the instance's ``_held`` came with a display move (``adopt_history``)
    _holding = False            # counted as a Waveform consumer (``waveform_prefetch``)
    _hold_finalizer: Any = None
    _program_storage = False    # N3.9: the program on the item declares storage buffers (a GPU-held history)
    _storage_source: Any = None  # N3.9: a display move's source item, carried from once this item holds the program
    _storage_release: Any = None  # its hand-back to the source's route (``CarriedHistory.release``), called once

    def __init__(self, core: Any, host: Any, held_factories: dict[str, Callable[[], Any]] | None = None) -> None:
        self.item = core.mode(host)
        self.composite = self.item.composite
        self._held_factories = held_factories           # None: GENERIC_MODE_HELD (read at each use)
        self._pack: tuple[str, bytes] | None = None       # the bound mode's fragment pack, read at its bind
        self._program_mode: str | None = None             # the mode whose program the item holds
        self._program_variant: Any = None                   # and its variant (GENERIC_MODE_PROGRAM_VARIANTS)
        self._program_scene: Any = None                     # what the scene chose of it (GENERIC_MODE_SCENE_VARIANTS)
        self._pending: tuple[str, str, dict] | None = None   # (mode, mapping name, expect): bound at its first settings
        self._bound = False
        self._sizes: dict | None = None                     # the explicit targets' sizes sent since the program
        self._images: frozenset = frozenset()               # the program's storage images (sized as its targets are)
        self._resources: tuple | None = None                # (mode, key, sender) of the meshes and textures sent
        self._held: tuple[str, Any] | None = None            # (mode, its held state: GENERIC_MODE_HELD)

    @property
    def holds_mode(self) -> bool:
        """A mode's program or what was sent for one (a refused program's maps and meshes stay) is on the item."""
        return self._program_mode is not None or self._resources is not None

    def _hold_maps(self, mode_id: str) -> None:
        """Plan 13.2t: this item draws Waveform, so the floor maps are kept for it (``waveform_prefetch.acquire``). The
        finalizer is the backstop for an item dropped without ``close``."""
        if mode_id != "waveform_ribbon" or self._holding:
            return
        from rendering.quick.scene3d import waveform_prefetch

        waveform_prefetch.acquire()
        self._holding = True
        self._hold_finalizer = weakref.finalize(self, waveform_prefetch.release)

    def release_hold(self) -> None:
        """This item no longer draws Waveform (its program changed, its route bound another content, it closes): the
        last consumer's release drops the kept floor maps. Idempotent."""
        if not self._holding:
            return
        self._holding = False
        finalizer, self._hold_finalizer = self._hold_finalizer, None
        if finalizer is not None:
            finalizer()                   # runs ``waveform_prefetch.release`` once

    def load(self, mode_id: str) -> None:
        if self._pack is None or self._pack[0] != mode_id:
            if mode_id in GENERIC_MODE_PROGRAM_VARIANTS:
                # A variant program builds every pass from its own packs (Waveform has no single fragment).
                self._pack = (mode_id, b"")
                return
            from rendering.native.program_values import mode_fragment_pack

            self._pack = (mode_id, mode_fragment_pack(mode_id))

    def bind(self, mode_id: str, mapping_name: str, expect: dict) -> None:
        # The route binds only at a new activation, and a new activation holds no history (7 Dec, the operator): a
        # same-mode re-activation (a preset cycle, a Settings generation's) starts its held history from nothing and
        # sends its resources again, as a fresh start and a mode change do. A display move binds the same activation on
        # the target's item and hands it the source's history (``adopt_history``) after this.
        self.forget_history()
        self._pending = (mode_id, mapping_name, dict(expect))
        self._return_storage()
        if self._program_mode is not None:
            # N3.9: a seed left from a move that did not bind here is never drawn on (an item that never held a
            # program has no mode source in the core, so it holds no seed either).
            self._carry_storage(None)

    def unbind(self) -> None:
        self._pending = None
        self._return_storage()
        if self._bound:
            self._bound = False
            self.item.unbind()

    def shown_card(self, card: dict, snapshot: Any) -> dict:
        """The core members' card (``MODE_CARD_KEYS``, and under a turned card ``MODE_CARD_ORIENTED_KEYS``, ABI 35):
        of the route's card."""
        from rendering.native.mode import MODE_CARD_KEYS, MODE_CARD_ORIENTED_KEYS

        return {key: card[key] for key in MODE_CARD_KEYS + MODE_CARD_ORIENTED_KEYS if key in card}

    def present(self, card: dict) -> None:
        self.item.card(card)

    def _variant(self, mode_id: str, snapshot: Any) -> Any:
        """The drawn snapshot's program variant of ``mode_id`` (None: a mode with one program)."""
        variants = GENERIC_MODE_PROGRAM_VARIANTS.get(mode_id)
        return None if variants is None or snapshot is None else variants[0](snapshot)

    def _scene(self, mode_id: str, snapshot: Any) -> Any:
        """What of the drawn snapshot chooses ``mode_id``'s program beside its settings (None: nothing does)."""
        choice = GENERIC_MODE_SCENE_VARIANTS.get(mode_id)
        return None if choice is None or snapshot is None else choice(snapshot)

    def _program(self, mode_id: str, values: dict, snapshot: Any, variant: Any) -> None:
        """``mode_id``'s program with ``values`` (its variant's when it has variants)."""
        from rendering.native.mode import ModePass

        if self._program_mode != mode_id and not self._held_carried:
            # A mode drawn again starts its held history from nothing, as the Python renderer's released resources do,
            # even when the modes drawn between kept none (checkpoint audit 14 F1). A history a display move carried in
            # is this activation's own, drawn on: the target item's first program of the mode keeps it.
            self._held = None
        self._held_carried = False
        if self._pack is None or self._pack[0] != mode_id:
            self.load(mode_id)
        try:
            variants = GENERIC_MODE_PROGRAM_VARIANTS.get(mode_id)
            if variants is None:
                self.item.program([ModePass(mode_id, self._pack[1], "alpha")], values)
                self._program_storage = False
            else:
                sizer = GENERIC_MODE_TARGET_SIZES.get(mode_id)
                sizes = sizer(snapshot, values) if sizer is not None else {}
                program = variants[1](variant)
                unread = {"unread": program["unread"]} if program.get("unread") else {}
                images = program.get("images", ())
                if images:
                    unread["images"] = images
                if program.get("buffers"):
                    # The storage and geometry buffers its compute entries write (N5.6, Extruded Bubble's drift).
                    unread["buffers"] = program["buffers"]
                self._program_storage = bool(program.get("buffers"))
                self._resources_for(mode_id, snapshot)
                self.item.program(program["passes"], values, targets=program["targets"],
                                  streams=program["streams"], **unread)
                self._images = frozenset(image.name for image in images)
                # The program declares its idle sizes: the drawn ones follow at once.
                self._sizes = {}
                self._send_sizes(sizes)
        except Exception as exc:
            # A setup input (checkpoint audit 3 L2): latched by the route until one of its inputs changes, as
            # Spectrum's program at its bind, never tried again at every update.
            raise _ProgramRefused(exc) from exc
        self._release_resources(mode_id)
        self._program_mode, self._program_variant, self._program_scene = mode_id, variant, self._scene(mode_id, snapshot)

    def _resources_for(self, mode_id: str, snapshot: Any) -> bool:
        """The mode's meshes and textures (``GENERIC_MODE_RESOURCES``) when their key changed; a texture the core finds
        lost is sent again (its lost edge). True when they were sent. Each name sent is kept with them (the item holds
        it until it is removed), and at a mode change the previous modes' names are carried as ``left`` until
        ``_release_resources`` removes them."""
        resources = GENERIC_MODE_RESOURCES.get(mode_id)
        if resources is None or snapshot is None:
            return False
        self._hold_maps(mode_id)          # before the send: its decode is kept for this consumer
        mode_held = self._held_for(mode_id)
        key, send = resources(snapshot) if mode_held is None else resources(snapshot, mode_held)
        held = self._resources
        if held is not None and held[:2] == (mode_id, key):
            return False
        if held is not None and held[0] == mode_id:
            names, left = held[3], held[4]
        else:
            names, left = set(), (set() if held is None else held[3] | held[4])
        send(_SentResources(self.item, names))
        self._resources = (mode_id, key, send, names, left)
        self.item.on_textures_lost(self._textures_lost)
        return True

    def _release_resources(self, mode_id: str) -> None:
        """Checkpoint audit 13 F3: once ``mode_id``'s program is on the item, the meshes and textures another mode sent
        go (``remove_mesh``, ``remove_texture``; released at the next record), except a name ``mode_id`` sent itself.
        A mode returned to sends its own again (its held key is gone). Only at a program change, never per frame."""
        if mode_id != "waveform_ribbon":
            self.release_hold()           # another mode's program is on the item: Waveform's maps are no longer needed
        held = self._resources
        if held is None:
            return
        if held[0] == mode_id:
            stale, self._resources = held[4] - held[3], held[:4] + (set(),)
        else:
            stale, self._resources = held[3] | held[4], None
        for kind, name in sorted(stale):
            try:
                (self.item.remove_mesh if kind == "mesh" else self.item.remove_texture)(name)
            except KeyError:
                pass                                      # already gone from the item: nothing to remove

    def resources(self, snapshot: Any) -> bool:
        """The bound program's meshes and textures follow the drawn snapshot between programs too (Neon Lake's terrain:
        a tier change, a painted tile, a brush stroke, none of which changes its program): sent when their key changes
        (the mode's resources function keeps its key cheap, never rebuilt per frame). True when they were sent."""
        if self._pending is not None or self._program_mode is None:
            return False
        return self._resources_for(str(self._program_mode), snapshot)

    def _held_for(self, mode_id: str) -> Any:
        """The drawn item's held state of ``mode_id`` (``GENERIC_MODE_HELD``; None for a mode without one): one slot,
        made afresh at each new activation (``bind``) and when the item draws another mode, so an activation never
        draws on a previous one's history; a display move's target draws on its own activation's (``adopt_history``)."""
        factories = getattr(self, "_held_factories", None)
        factory = (GENERIC_MODE_HELD if factories is None else factories).get(mode_id)
        if factory is None:
            return None
        if self._held is None or self._held[0] != mode_id:
            self._held = (mode_id, factory())
        return self._held[1]

    def forget_history(self) -> None:
        """The held state goes and the resources' key is forgotten, so the mode drawn next sends them again from a
        fresh history (a new activation's bind, the route's cleared source). The names sent stay known, so a later
        mode change still removes them (``_release_resources``)."""
        self._held = None
        self._held_carried = False
        self._return_storage()
        held = self._resources
        if held is not None:
            self._resources = (held[0], _FORGOTTEN_KEY, held[2], held[3], held[4])

    def take_history(self, mode_id: str) -> Any:
        """A display move's source, before its source is cleared: ``mode_id``'s held state, moved out of this item
        (None when it holds none of that mode). Plain CPU state (``GENERIC_MODE_HELD``), so the move costs no frame."""
        held, self._held = self._held, None
        self._held_carried = False
        if held is None or held[0] != mode_id or not getattr(held[1], "moves_with_display", True):
            return None                   # none of that mode, or one that counts what this item alone holds
        return held[1]

    def adopt_history(self, mode_id: str, state: Any, storage: Any = None, *, release: Any = None) -> None:
        """A display move's target, after its bind of the same activation: the source's held state, drawn on from its
        next record. The resources' key stays forgotten, so this item is sent the textures that history shows. N3.9:
        ``storage``, the source's native item, hands its landed storage capture to this item inside the core; it goes
        over this item's buffers before its first dispatch, so the drift goes on from the step the source applied."""
        if state is not None:
            self._held = (mode_id, state)
            self._held_carried = True
        if storage is None:
            if release is not None:
                release()
            return
        self._return_storage()                            # one lent source at a time
        self._storage_release = release
        if self._pending is not None:
            # The core keeps a seed on an item's mode source, which its first program or bind makes: the carry waits
            # for the pending bind (``settings``), in the same GUI-thread call, so before the record that dispatches.
            self._storage_source = storage
        else:
            self._storage_source = storage
            self._carry_storage(storage)
            self._return_storage()

    def _return_storage(self) -> None:
        """The move's lent source item goes back to its route, carried or dropped (19 Dec): its route renews it."""
        self._storage_source = None
        release, self._storage_release = self._storage_release, None
        if release is not None:
            release()

    def capture_storage(self) -> bool:
        """N3.9, a display move's source: the program's storage buffers captured at the next record. False (nothing
        asked) for a program without storage."""
        if not self._program_storage:
            return False
        self.item.capture_storage()
        return True

    def storage_capture_state(self) -> str:
        state = getattr(self.item, "storage_capture_state", None)
        return "none" if state is None else str(state())

    def _carry_storage(self, source: Any) -> None:
        """The core's carry (``NativeMode.carry_storage_from``); a source item that is gone carries nothing (logged)."""
        carry = getattr(self.item, "carry_storage_from", None)
        if carry is None:
            return
        try:
            buffers = carry(source)
        except Exception as exc:                          # a destroyed source item, a refused carry: start fresh
            logger.warning("[NATIVE_ROUTE] A display move's storage history was not carried: %s", exc)
            return
        if source is not None:
            logger.info("[NATIVE_ROUTE] A display move carried %d storage buffers of its history", buffers)

    def _textures_lost(self, _names: list[str]) -> None:
        if self._resources is not None:
            self._resources[2](_SentResources(self.item, self._resources[3]))

    def _send_sizes(self, sizes: dict) -> None:
        """Every size that changed: a storage image's (``image_size``) or an explicit-size target's."""
        for name, size in sizes.items():
            if (self._sizes or {}).get(name) == size:
                continue
            if name in self._images:
                self.item.image_size(name, size)
            else:
                self.item.target_size(name, size)
        self._sizes = dict(sizes)

    def settings(self, values: dict, snapshot: Any = None) -> None:
        pending = self._pending
        if pending is None:
            variant = self._variant(str(self._program_mode), snapshot)
            if variant != self._program_variant:
                # A Setting chose the mode's other program (a stage on or off): built at this Settings edge only.
                self._program(str(self._program_mode), values, snapshot, variant)
            else:
                self.item.settings(values)
                self._program_scene = self._scene(str(self._program_mode), snapshot)
            return
        mode_id, mapping_name, expect = pending
        variant = self._variant(mode_id, snapshot)
        if self._program_mode != mode_id or variant != self._program_variant:
            self._program(mode_id, values, snapshot, variant)
        else:
            self.item.settings(values)
            self._program_scene = self._scene(mode_id, snapshot)
        from core.visualizer_engine.native_schema import schema_for_mode

        self.item.bind(mapping_name, schema_for_mode(mode_id), expect=expect)
        self._bound = True
        self._pending = None
        source = self._storage_source
        if source is not None:
            self._carry_storage(source)       # N3.9: the move's history, now that this item holds the program
        self._return_storage()

    def program_changed(self, snapshot: Any) -> bool:
        """The drawn snapshot needs the mode's other program though no settings member says so
        (``GENERIC_MODE_SCENE_VARIANTS``): ``settings`` builds it, before anything is sized for it."""
        mode_id = str(self._program_mode)
        return (mode_id in GENERIC_MODE_SCENE_VARIANTS and self._pending is None
                and self._scene(mode_id, snapshot) != self._program_scene)

    def target_sizes(self, snapshot: Any, settings: dict) -> bool:
        """The bound mode's explicit-size targets follow its card and Settings (Bubble's ambient target, N5.1): sent
        when they change, never per frame. True when something was sent."""
        sizer = GENERIC_MODE_TARGET_SIZES.get(str(self._program_mode))
        if sizer is None or self._pending is not None:
            return False
        sizes = sizer(snapshot, settings)
        if sizes == self._sizes:
            return False
        self._send_sizes(sizes)
        return True

    def encode(self, snapshot: Any) -> tuple[bytes, int]:
        from core.visualizer_engine.native_schema import schema_for_mode

        mode_id = getattr(snapshot.logical, "mode_id", None)
        schema = schema_for_mode(mode_id)
        held = self._held_for(str(mode_id))
        if held is not None:
            # A mode whose record follows its drawn item's history (GENERIC_MODE_HELD), stepped by this record.
            follow = getattr(held, "follow_build", None)
            if follow is not None:
                # What the core's images hold is its build's: a new one (a lost device) begins them again. And only what
                # it has drawn is in them.
                status = self.composite.content_status()
                follow(*((None, 0) if status is None else (int(status.warm_build), int(status.draws))))
            return schema.encode_held(snapshot, held), schema.schema_id
        return schema.encode_drawn(snapshot), schema.schema_id

    def drop(self) -> None:
        self.item.drop_retained_frame()

    def update(self) -> None:
        self.item.update()


class _WindowEdge:
    """One firing of a window signal, queued to the GUI thread (round 2, M3, M4): connected when armed, disconnected
    when it fires or is disarmed. An event edge, never a timer or a poll."""

    def __init__(self, signal: str, fired: Callable[[], None]) -> None:
        self._signal = signal
        self._fired = fired
        self._window: Any = None
        self._receiver: Any = None

    def __bool__(self) -> bool:
        return self._window is not None

    def arm(self, window: Any) -> None:
        if self._window is window:
            return
        self.disarm()
        from PySide6.QtCore import Qt

        if self._receiver is None:
            self._receiver = _edge_receiver(weakref.WeakMethod(self._fire))
        getattr(window, self._signal).connect(self._receiver.fired, Qt.ConnectionType.QueuedConnection)
        self._window = window

    def disarm(self) -> None:
        window, self._window = self._window, None
        if window is not None:
            try:
                getattr(window, self._signal).disconnect(self._receiver.fired)
            except (RuntimeError, TypeError):
                pass                                # the window went first

    def close(self) -> None:
        """Disarm for good: the receiver ends at its thread's next turn. Idempotent."""
        self.disarm()
        receiver, self._receiver = self._receiver, None
        if receiver is not None:
            receiver.deleteLater()

    def _fire(self) -> None:
        if self._window is None:
            return
        self.disarm()
        self._fired()


def _edge_receiver(fire: weakref.WeakMethod) -> Any:
    """A GUI-thread QObject whose plain method takes the queued signal (a QML-free C++ signal: no @Slot with a result,
    memory note on PySide's slot crash). One class for every edge, the callback on the instance: a class made per edge
    (the callback in its closure) is a Shiboken type the process keeps for good, and it kept the edge and the display
    generation behind its callback (about 35 MB of RSS per Settings round trip). ``fire`` is weak and the application is
    the receiver's parent, so an edge that hangs in a cycle never has its receiver destroyed on the collecting thread
    (R-318); ``_WindowEdge.close`` ends it."""
    return _EdgeReceiver(fire, QCoreApplication.instance())


class _EdgeReceiver(QObject):
    def __init__(self, fire: weakref.WeakMethod, parent: QObject | None) -> None:
        super().__init__(parent)
        self._fire = fire

    def fired(self) -> None:
        fire = self._fire()
        if fire is not None:
            fire()


class _FrameFailure(Exception):
    """A failure of one frame's own inputs (its card, settings or publish): tried again at the next new snapshot."""

    def __init__(self, cause: BaseException) -> None:
        super().__init__(str(cause))
        self.cause = cause


class _ProgramRefused(Exception):
    """The core refused a generic mode's program (its settings do not fit, D12 point 4): a setup failure, latched until
    an input of the setup changes (checkpoint audit 3 L2), raised past the frame stage."""

    def __init__(self, cause: BaseException) -> None:
        super().__init__(str(cause))
        self.cause = cause


def _close_mapping(memory: Any) -> None:
    memory.close()
    try:
        memory.unlink()
    except FileNotFoundError:
        pass


def content_host_origin(presentation: Any) -> tuple[float, float]:
    """The content host's top-left, display-logical: where the scene places the Visualizer's loader, the drawn card
    (``resolve_card_drawn_rect``, 1C.4: the record's outer rect on whole device pixels; a frameless shell's is its outer
    rect). The composite's rect is on whole device pixels in display coordinates, so relative to this origin the native
    item lies on whole device pixels too. Relative to the record's exact outer origin instead (R-217) the item sat up
    to half a device pixel off them, and at a half pixel the composite's pixel lookup fell on its texel thresholds: the
    two triangles of the item's quad rounded apart and the bars broke along its diagonal (Vulkan, Display 1)."""
    from widgets.spotify_visualizer.presentation_geometry import resolve_card_drawn_rect

    x, y, _width, _height = resolve_card_drawn_rect(presentation)
    return (float(x), float(y))


def _placement_key(presentation: Any) -> tuple:
    """What places the card in its window (a failure is retried once any of it changes)."""
    return tuple(getattr(presentation, name, None) for name in (
        "outer_rect", "content_rect", "content_rotation_quarters", "dpr"))


def attach_native_route(item: Any, content_host: Any) -> NativeVisualizerRoute | None:
    """The route of ``item`` (a ``VisualizerRenderItem``) in ``content_host``, from the process's native core
    (``rendering.quick.bootstrap.native_core``), on either API. None, and nothing created, when no core is loaded or the
    core did not host the window (the degraded display: no Visualizer is drawn there)."""
    from rendering.quick.bootstrap import native_core, window_hosted

    core = native_core()
    if core is None or not window_hosted(content_host.window()):
        return None
    route = NativeVisualizerRoute(core, content_host)
    item.attach_native_route(route)                # the item hands the route its update (round 2, M3, M4)
    route.prepare()
    return route


__all__ = ["GENERIC_MODE_SETTINGS", "NATIVE_MODE_IDS", "NativeVisualizerRoute", "attach_native_route",
           "content_host_origin"]
