"""A generic mode's Python face (Current_Plan.md item 8b, N2.9; ``native/core/src/mode_program.h``).

A Visualizer mode drawn by the native core from data alone, so a new mode, or a port of a 2D mode, needs no per-mode
C++ and no module build; the Python renderer and the core draw the same shader file:

- its **simulation** runs in Python (the engine worker in the product), publishing one fixed-layout frame record per
  frame through the frame mapping (``core.visualizer_engine.packet_abi``);
- its **schema** is the record's table (``core.visualizer_engine.native_schema.NativeSchema``), handed to the core when
  the stream is bound (:func:`schema_table_entry`): the core's reader admits the mode's slots by it, and the record's
  fields are packed by name;
- its **program** is one or more passes (:class:`ModePass`): a fragment pack each (the product's ``.qsb``, baked by
  ``tools/regen_qrc.py``'s baker, handed over as bytes) and a blend (``PASS_BLENDS``), drawn in order over the card;
- its **settings** are every Settings- and mode-derived value, resolved here from the spec, by name; its **card**
  (:func:`mode_card`) is the item as shown.

The product fullscreen shaders' shape: a pass declares one std140 block of its own (any name, any binding but 17),
optionally the conventions block, a vec2 at location 0 named ``v_uv`` (the Visualizer quad's uv, y down) or ``vUv``
(the item quad's, y up; the fullscreen transitions), and ``sampler2D`` s, each bound by name to one of the item's
textures (:class:`PassSampler`, N4.a). One rule fills the block by member name from exactly one of three sources:
the core's conventions (``MODE_CORE_MEMBERS``: what the Python renderers compute per frame from the card and the
target), the settings, and the record's fields. The core refuses an unknown name (a setting or a field no pass
declares), a name with two owners (a setting or field naming a core member, a setting naming a field), an unfilled
member, and an unbound, unknown or doubly bound sampler, each with its reason. A shader, spec or simulation change is a
new pack, new settings or a new record: never C++.

The textures (N4.a, :meth:`NativeMode.texture`): pixels Python holds (RGBA8, rows top first, tight) are read where they
are (ABI 98: the core holds the ``bytes`` until its upload has read them; under 256 KB they are copied) and uploaded
once (ABI 35: with mips, their chain made by the core's box kernel,
``rendering.gl_programs.mip_chain``, the text the Python renderer runs), never again at rest; a removed texture is
released on the render thread. N3.8 (D9): on a Vulkan device with a job service the upload is a job on the job queue,
and the item's changed textures are drawn together once their jobs are published; elsewhere it is recorded in the
frame. A texture whose node was made again is lost: the owner's :meth:`NativeMode.on_textures_lost` is called with its
name (the edge; ``state()["textures_lost"]`` keeps the list), and it sends the image again.

Scene targets (N3.1, decision D14; ``native/core/src/scene_targets.h``): a program may declare up to four targets
(:class:`ModeTarget`) its passes draw into before what reaches the card: colour attachments (``TARGET_FORMATS``; the HDR
intermediate is ``rgba16f``), an optional D32F depth, a requested sample count (``rendering.gl_programs.scene3d``'s
``scene_samples`` is its one owner; the core clamps it to the device). A pass names its ``target``, writes one output per
attachment (:class:`PassOutput`: its write mask and blend) and may test and write the depth (``depth_test``,
``depth_write``); a :class:`CapturePass` copies what a target's passes drew so far (Python's ``SceneTarget.background()``);
a sampler reads ``"<target>.<attachment>"``, ``"<target>.depth"``, ``"<target>.capture_colour"`` or
``"<target>.capture_depth"``. Allocation is the core's: 64 px buckets, grown at once, shrunk two buckets below.
Meshes and buffers (N3.2, decision D15; ``native/core/src/mesh_buffers.h``): a pass may bring its own vertex stage
(:class:`PassGeometry`: its vertex pack, topology, counts, its mesh and instance source, storage, cull and front face, an
indirect or batched draw); an item holds meshes (:meth:`NativeMode.mesh`: interleaved f32 records with their
:class:`RecordLayout`, uploaded once; the built-in ``quad`` is the item quad's four vertices, ``aPosition``); a program
declares streams (:class:`ModeStream`: a record field each, read as per-instance attributes, storage or indirect
commands); a blend may be a full declaration (:class:`BlendState`). Every block lives in one arena at aligned offsets
(``tests/_native_arena_layout.py`` mirrors the core's plan); ``firstInstance`` is always 0.
Compute passes (N3.3, decision D16; ``native/core/src/compute_passes.h``): a program may declare storage buffers
(:class:`StorageBuffer`) and images (:class:`StorageImage`, 2D or 3D) and compute entries in its pass list
(:class:`ComputePass`: one compute pack, its trigger, groups and bindings, each with its access); each entry is its own
QRhi compute pass and dispatches only when its trigger has new work (``u_srpss_compute`` tells the shader the trigger,
its last value, whether the storage is fresh, and the dispatches since). Draws read a storage buffer as storage, per
instance or as indirect commands, and an image through a sampler. Nothing is read back in the product; a content made
again finds its storage gone and the owner's :meth:`NativeMode.on_state_lost` is told once.
Stages (N3.4, decision D17; ``native/core/src/post_stages.h``), each data in the program and absent unless declared:
depth-aware order-independent transparency (:class:`TransparencyTarget`, its passes with their sorted packs, and a
:class:`TransparencyResolve`), bloom (:class:`BloomStep`), the composite onto the card with the HDR tone map
(:class:`CompositeStep`) and the defocus layer (a ``mips`` :class:`ModeTarget` and a :class:`DefocusStep`). The core's
shaders draw them (the Python oracles: ``tools/gl_reference/target.py``, ``post.py``, ``defocus.py``); their
strengths, exposure, radius and level are block members the settings or the record fill.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from types import ModuleType
from typing import Any, Callable, Mapping, Sequence

from rendering.native.composite import CompositeItem
from rendering.native.packet_reader import reader_config

#: How a pass's colour meets the target (``PassBlend`` in ``mode_program.h``).
PASS_BLENDS = ("replace", "alpha", "premultiplied", "add", "additive")  # N3.1: "additive" is ONE, ONE
#: N3.1: a scene target's attachment formats (``TargetFormat`` in ``scene_targets.h``) and a pass's depth tests.
#: ABI 37 (N4.i): "r8", the motion trails' ghost buffer (Python's GL_R8).
TARGET_FORMATS = ("rgba8", "rgba16f", "r16f", "r32f", "r8")
#: D14 points 8 and 10: a multisampled attachment's single-sampled copy (QRhi's average, or the core's nearest).
TARGET_RESOLVES = ("average", "nearest")
DEPTH_TESTS = ("none", "never", "less", "equal", "less_equal", "greater", "not_equal", "greater_equal", "always")
#: N3.1: the most targets a program declares, attachments a target holds, samples a target requests.
MAX_TARGETS = 12    # ABI 65: room for the planned primitives (ABI 42: 6, Extruded Bubble's with its probe cube)
MAX_TARGET_COLOUR = 4
MAX_TARGET_SAMPLES = 8
#: ABI 33 (N5.4): a scene target's allocation rule (D14 point 2's 64 px buckets, or the content's exact size).
TARGET_ALLOCATIONS = ("bucket", "exact")
#: ABI 33 (N5.4): the most passes a program declares (``kMaxModePasses``; Waveform's 28, ABI 42 Extruded Bubble's
#: with its cube faces, prefilter and check: 48; ABI 65: 128, room for the planned primitives).
MAX_PASSES = 128
#: ABI 26, 87: the most record fields a program leaves unread (``program_json``'s ``unread``).
MAX_UNREAD = 64
#: ABI 33 (N5.4): an item texture's formats (``ModeTextureFormat``: RGBA8, or RGBA16F half floats).
TEXTURE_FORMATS = ("rgba8", "rgba16f", "rgba32f", "r32f")
#: ABI 37 (N5.2d): "rgba32f" (floats, 16 bytes a texel, never with mips: Crumble's motion table).
#: ABI 48 (N5.5): "r32f" (one float, 4 bytes a texel, never with mips: Neon Lake's one-channel heightfield).
#: The core's conventions (``kModeCoreMembers`` in ``mode_program.cpp``; a test holds the two equal): name ->
#: (components, read from the card). Every other member of a pass's block is a setting or a record field.
MODE_CORE_MEMBERS = {
    "uMatrix": (16, False),
    "uItemSize": (2, True),
    "uContentRotationQuarters": (1, True),
    "u_resolution": (2, True),
    "u_dpr": (1, True),
    "u_viewport_origin_px": (2, False),
    "u_quick_item_coords": (1, False),
    "u_fade": (1, True),
    "u_border_width": (1, True),
    "u_item_from_frag": (1, False),
    "u_item_from_frag_x": (3, True),
    "u_item_from_frag_y": (3, True),
    "u_window_from_target_x": (3, True),
    "u_window_from_target_y": (3, True),
    "u_target_px": (2, False),
    "u_scene_item": (4, True),     # ABI 27: the item's cover in the target's pixels (left, top, width, height)
    "u_scene_from_target_x": (3, True),  # ABI 29: the target's pixel to the scene's texel (the composite's), rows x
    "u_scene_from_target_y": (3, True),  # and y: the surface's own unturned, the window's frame under a turned card
    "uOriented": (2, True),
    "uQuarters": (1, True),
    "u_srpss_batch": (1, False),   # N3.2 (D15 point 6): a batched pass's batch
    "u_srpss_compute": (4, False), # N3.3 (D16 point 7): a compute entry's (trigger, last trigger, fresh, dispatches)
    "u_upscale_jitter": (2, False),  # ABI 70/73: the frame's NDC jitter on every pass of a program with an upscale step
}
#: The card's keys (``ModeCard::fromJson``).
MODE_CARD_KEYS = ("quarters", "item_size", "oriented_size", "dpr", "content_fade", "border_width", "window_from_target",
                  "item_from_window", "scene_item")
#: The card's optional keys (ABI 28: ``scene_item``, Python's SceneTarget rect; without it the item covers its target).
MODE_CARD_OPTIONAL_KEYS = ("scene_item",)
#: ABI 35: the card's keys under a turned card only, both or neither: Python's oriented scene frame
#: (``rendering.native.spectrum.oriented_scene_card``; ``ModeCard::fromJson``'s ``scene_oriented`` and
#: ``scene_from_window``), read by a program whose composite declares ``scene_frame="oriented"``.
MODE_CARD_ORIENTED_KEYS = ("scene_oriented", "scene_from_window")


def schema_table_entry(schema: Any) -> dict:
    """``schema`` (a ``NativeSchema``) as the core reads a table: the compiled header's and a runtime schema's one
    shape (rows ``[name, kind, count, offset, check, limit]`` in the reference decoder's order, the check order as
    indexes, the layout's fingerprint)."""
    checks = {name: (kind, limit) for name, kind, limit in schema.checks}
    rows = []
    for name in schema.fields:
        entry = schema.layout.field(name)
        kind, limit = checks.get(name, ("", 0))
        rows.append([name, entry.kind, entry.count, entry.offset, kind, limit])
    return {
        "schema_id": schema.schema_id, "mode_id": schema.mode_id, "mode_code": schema.mode_code,
        "version": schema.version, "record_bytes": schema.layout.size,
        "fingerprint": schema.layout.fingerprint(), "fields": rows,
        "check_order": [schema.fields.index(name) for name, _kind, _limit in schema.checks],
    }


def mode_card(presentation: Any, geometry: Any, *, window_size: tuple[float, float],
              window_pixels: tuple[int, int]) -> dict:
    """The card a generic mode's core members read: ``presentation`` (a ``ResolvedVisualizerPresentation``) through
    its composite ``geometry`` in a window of ``window_size`` (logical) and ``window_pixels`` (its framebuffer, Qt's
    own: ``CompositeItem.window_pixels``). The maps are the native Spectrum's (``spectrum_presentation``): the Python
    renderers' own arithmetic."""
    from rendering.native.spectrum import spectrum_presentation

    card = spectrum_presentation(presentation, geometry, window_size=window_size, window_pixels=window_pixels,
                                 scene_item=True)
    values = {key: card[key] for key in MODE_CARD_KEYS + MODE_CARD_ORIENTED_KEYS if key in card}
    values["border_width"] = float(getattr(presentation, "border_width", 0.0) or 0.0)
    return values


#: A sampler's state (``PassSampler`` in ``mode_program.h``): its filter, its wrap and its mip filter.
SAMPLER_FILTERS = ("nearest", "linear")
SAMPLER_WRAPS = ("clamp", "repeat", "mirror")
SAMPLER_MIPS = ("none", "nearest", "linear")
#: ABI 83 (N4.h): what a comparing sampler asks of each texel: "reference <compare> stored".
SAMPLER_COMPARES = ("less", "less_equal", "greater", "greater_equal")


@dataclass(frozen=True)
class PassSampler:
    """One ``sampler2D`` of a pass (by its name in the shader) bound to one of the item's textures (by its name), with
    its sampler state declared beside it (N4.a). ``compare`` (ABI 83, Vulkan only): a ``sampler2DShadow`` over a
    single-sampled scene target's ``"<target>.depth"``: how much of the texels under it hold "reference <compare>
    stored", filtered over 2x2 with ``linear``."""

    name: str
    texture: str
    filter: str = "linear"
    wrap: str = "clamp"
    mips: str = "none"
    compare: str | None = None

    def __post_init__(self) -> None:
        if self.compare is not None and (self.compare not in SAMPLER_COMPARES or not self.texture.endswith(".depth")):
            raise ValueError(f"a comparing sampler ({', '.join(SAMPLER_COMPARES)}) reads a scene target's depth, not "
                             f"{self.texture!r} with {self.compare!r}")
        for value, allowed, what in ((self.filter, SAMPLER_FILTERS, "filter"), (self.wrap, SAMPLER_WRAPS, "wrap"),
                                     (self.mips, SAMPLER_MIPS, "mips")):
            if value not in allowed:
                raise ValueError(f"unknown {what} {value!r} (the {what} values are {', '.join(allowed)})")

    def declaration(self) -> dict:
        entry = {"name": self.name, "texture": self.texture, "filter": self.filter, "wrap": self.wrap,
                 "mips": self.mips}
        if self.compare is not None:
            entry["compare"] = self.compare
        return entry


def _one_state_per_texture(samplers: tuple[PassSampler, ...], what: str) -> None:
    """A pass (or compute entry) binds each texture with one sampler state. OpenGL keeps sampler state on the texture
    (Qt applies a combined sampler's state with glTexParameteri), so two samplers of one texture with different states
    both read with whichever was applied last: Waveform's floor pre-pass read its mipped reflection without mips on
    OpenGL (8 Dec). An unread placeholder takes the bound texture's own state. A depth may be read plainly beside its
    comparing sampler (ABI 83: a shadow's blocker search): such a program is Vulkan's, where each sampler keeps its
    own."""
    seen: dict[tuple[str, bool], PassSampler] = {}
    for sampler in samplers:
        first = seen.setdefault((sampler.texture, sampler.compare is not None), sampler)
        if ((first.filter, first.wrap, first.mips, first.compare)
                != (sampler.filter, sampler.wrap, sampler.mips, sampler.compare)):
            raise ValueError(f"{what}: {first.name} and {sampler.name} bind texture {sampler.texture!r} with different "
                             f"sampler states (OpenGL keeps one state per texture)")


@dataclass(frozen=True)
class TargetAttachment:
    """N3.1: one colour attachment of a scene target: its name, its format, the value it is cleared to and,
    when the target is multisampled, how a sampler's single-sampled copy is made (D14 points 8 and 10): ``average``
    (QRhi's resolve) or ``nearest`` (the core's minimum over the samples; an ``r32f`` attachment past the first, e.g. a
    linear depth written beside the colour)."""

    name: str
    format: str = "rgba8"
    clear: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    resolve: str = "average"

    def __post_init__(self) -> None:
        if self.format not in TARGET_FORMATS:
            raise ValueError(f"unknown format {self.format!r} (the formats are {', '.join(TARGET_FORMATS)})")
        if len(self.clear) != 4:
            raise ValueError("a clear value is four numbers")
        if self.resolve not in TARGET_RESOLVES:
            raise ValueError(f"unknown resolve {self.resolve!r} (the resolves are {', '.join(TARGET_RESOLVES)})")
        if self.resolve == "nearest" and self.format != "r32f":
            raise ValueError("a nearest resolve takes an r32f attachment")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"name": self.name, "format": self.format}
        if tuple(self.clear) != (0.0, 0.0, 0.0, 0.0):
            entry["clear"] = [float(v) for v in self.clear]
        if self.resolve != "average":
            entry["resolve"] = self.resolve
        return entry


@dataclass(frozen=True)
class ModeTarget:
    """N3.1 (D14): a scene target a program's passes draw into: its name, its size (None: the surface's device pixels;
    else explicit pixels, changed later with :meth:`NativeMode.target_size`), its colour attachments, whether it has a
    depth (one D32F texture) and its requested samples (``rendering.gl_programs.scene3d.scene_samples``).
    ``previous_frame``: a pass may sample it before any pass of the frame drew it, reading the frame before
    (single-sampled only; the core refuses such a read otherwise, audit 2 M4). ABI 83 (N4.h, Vulkan only): no colour
    attachment and ``depth`` is a depth-only target (a light's view of what casts): an explicit size, one sample, the
    exact allocation; its first run of a frame clears it, its passes write no colour and always the depth."""

    name: str
    colour: tuple[TargetAttachment, ...]
    size: tuple[int, int] | None = None
    depth: bool = False
    samples: int = 1
    previous_frame: bool = False
    #: N3.4 (D17 point 6): a mipped target (the defocus layer): single-sampled, surface-sized, without depth; its mips
    #: are QRhi's generateMips when a :class:`DefocusStep` reads it (D17 choice G). ABI 33 (N5.4): a mipped target no
    #: defocus step reads is drawn like any target (a depth and an explicit size allowed); a :class:`PassSampler` with
    #: ``mips`` reads the levels of its RGBA16F attachments, whose chain the core's box kernel makes after each run
    #: (``rendering.gl_programs.mip_chain``, the text the Python renderer runs; never the driver's generateMips).
    mips: bool = False
    #: ABI 33 (N5.4): ``"exact"``: allocated at the content's exact size (no bucket: the coarse levels and the 1x1 mean
    #: hold the content alone, Python's reflection target's), ``"bucket"``: D14 point 2's 64 px buckets.
    allocation: str = "bucket"
    #: ABI 42 (N5.6, the scene probe): a cube target (an explicit square size, one RGBA16F attachment, one sample, the
    #: exact allocation, a D32F depth its faces share when ``depth``): each face drawn by passes declaring their
    #: ``face``, then one :class:`PrefilterStep` makes its levels before any pass samples it.
    cube: bool = False
    #: ABI 60 (8.W, the Waveform floor cache): a record u32 field keying the target's content, which it keeps across
    #: records. Its passes are draw passes without ``when``, consecutive; the core keeps their run whole (nothing
    #: recorded) while the target holds its last drawn run (the same build, allocation and content size) and the key
    #: equals the value it was drawn at, and draws it whole otherwise, so a reallocation or a rebuild the program cannot
    #: see never leaves it empty or stale. The key is a pure function (a crc32 of the exact record values) of everything
    #: its passes read that the core does not track itself (the size, the allocation and the build it does).
    #: Single-sampled, without mips or ``previous_frame``, not a cube.
    persistent: str | None = None
    #: ABI 69 (Docs/Guides/Upscalers_DLSS_FSR.md): (n, d), a surface-sized target drawn under the scene's card
    #: at n/d (``scene_targets.scaled_scene_pixels``; the core's ``scaledSceneCard``), 1 <= n < d <= 8; one scale a
    #: program. ABI 85: always allocated at its exact size (an upscaler's input starts at its image's first row), so it
    #: names no ``allocation``. None: the scene's card, as before (the declaration then has no ``scale``).
    scale: tuple[int, int] | None = None

    def __post_init__(self) -> None:
        if self.scale is not None and (len(self.scale) != 2 or not 1 <= int(self.scale[0]) < int(self.scale[1]) <= 8
                                       or self.size is not None or self.allocation != "bucket"):
            raise ValueError("a scale is (n, d), 1 <= n < d <= 8, of a surface-sized target that names no allocation")
        if self.cube and (self.size is None or int(self.size[0]) != int(self.size[1]) or len(self.colour) != 1
                          or self.colour[0].format != "rgba16f" or int(self.samples) != 1 or self.mips
                          or self.previous_frame or self.allocation != "exact"):
            raise ValueError("a cube target is square, one rgba16f attachment, one sample, exact, without mips")
        if not self.colour:
            if (not self.depth or self.size is None or int(self.samples) != 1 or self.previous_frame or self.mips
                    or self.cube or self.scale is not None or self.allocation != "exact"):
                raise ValueError("a target without colour holds a depth alone: an explicit size, one sample, the exact "
                                 "allocation, no previous_frame, mips, cube or scale")
        elif len(self.colour) > MAX_TARGET_COLOUR:
            raise ValueError(f"a target has at most {MAX_TARGET_COLOUR} colour attachments")
        if not 1 <= int(self.samples) <= MAX_TARGET_SAMPLES:
            raise ValueError(f"a target requests 1 to {MAX_TARGET_SAMPLES} samples")
        if self.mips and (int(self.samples) != 1 or self.previous_frame):
            raise ValueError("a mipped target is single-sampled, without previous_frame")
        if self.allocation not in TARGET_ALLOCATIONS:
            raise ValueError(f"unknown allocation {self.allocation!r} (the rules are {', '.join(TARGET_ALLOCATIONS)})")
        if self.persistent and (int(self.samples) != 1 or self.mips or self.previous_frame or self.cube):
            raise ValueError("a persistent target is single-sampled, without mips or previous_frame, not a cube")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"name": self.name,
                                 "size": "surface" if self.size is None else [int(self.size[0]), int(self.size[1])],
                                 "colour": [a.declaration() for a in self.colour]}
        if self.depth:
            entry["depth"] = True
        if int(self.samples) != 1:
            entry["samples"] = int(self.samples)
        if self.previous_frame:
            entry["previous_frame"] = True
        if self.mips:
            entry["mips"] = True
        if self.allocation != "bucket":
            entry["allocation"] = self.allocation
        if self.cube:
            entry["cube"] = True
        if self.persistent:
            entry["persistent"] = str(self.persistent)
        if self.scale is not None:
            entry["scale"] = [int(self.scale[0]), int(self.scale[1])]
        return entry


@dataclass(frozen=True)
class TransparencyTarget:
    """N3.4 (D17 point 2): a transparency target of the scene target ``of`` (declared before it, surface-sized, with
    depth): its own accumulation (``accum``, RGBA16F) and coverage (``coverage``, R16F: the revealage stored inverted,
    choice B), both cleared to 0, then the owner's attachments it ``borrow`` s (never the owner's colour 0), at the
    owner's size and samples, over the owner's depth (loaded, tested, never written). Its passes write
    ``SCENE_OIT_GLSL``'s outputs at locations 0 and 1 and a borrowed attachment at 2 on; the core fixes the first two
    blends. A :class:`TransparencyResolve` composites it onto the owner."""

    name: str
    of: str
    borrow: tuple[str, ...] = ()

    def declaration(self) -> dict:
        transparency: dict[str, Any] = {"of": self.of}
        if self.borrow:
            transparency["borrow"] = list(self.borrow)
        return {"name": self.name, "transparency": transparency}


#: ABI 37 (N4.i): where a pass on a scene target draws (its content viewport, or the whole allocation).
PASS_VIEWPORTS = ("content", "allocation")
#: N3.2 (D15): a pass's topology (points are refused: instanced quads, D5.6 row 11), cull, stream kinds, blend operations
#: and factors; the most batches a batched pass draws, attributes a mesh's layout holds and vertex inputs a pass reads.
TOPOLOGIES = ("triangles", "triangle_strip")
CULL_MODES = ("none", "back", "front")
STREAM_KINDS = ("instance", "storage", "indirect")
BLEND_OPS = ("add", "subtract", "reverse_subtract", "min", "max")
BLEND_FACTORS = ("zero", "one", "src_color", "one_minus_src_color", "dst_color", "one_minus_dst_color", "src_alpha",
                 "one_minus_src_alpha", "dst_alpha", "one_minus_dst_alpha")
MAX_BATCHES = 64
MAX_MESH_ATTRIBUTES = 16
MAX_PASS_INPUTS = 16      # GL_MAX_VERTEX_ATTRIBS' guaranteed floor
#: The built-in mesh (the item quad's vertices as the Python host's VAO holds them; attribute ``aPosition``).
BUILTIN_QUAD_MESH = "quad"


@dataclass(frozen=True)
class BlendState:
    """N3.2: a full blend declaration, ``(op, src, dst)`` for the colour and the alpha (``BLEND_OPS``, ``BLEND_FACTORS``)."""

    color: tuple[str, str, str]
    alpha: tuple[str, str, str]

    def __post_init__(self) -> None:
        for op, src, dst in (self.color, self.alpha):
            if op not in BLEND_OPS or src not in BLEND_FACTORS or dst not in BLEND_FACTORS:
                raise ValueError(f"unknown blend ({op}, {src}, {dst})")

    def declaration(self) -> dict:
        return {"color": list(self.color), "alpha": list(self.alpha)}


def _blend_declaration(blend: "str | BlendState") -> Any:
    if isinstance(blend, BlendState):
        return blend.declaration()
    if blend not in PASS_BLENDS:
        raise ValueError(f"unknown blend {blend!r} (the blends are {', '.join(PASS_BLENDS)}, or a BlendState)")
    return blend


@dataclass(frozen=True)
class MeshAttribute:
    """N3.2: one attribute of interleaved f32 records: its name (the vertex input it fills), floats and byte offset."""

    name: str
    components: int
    offset: int

    def declaration(self) -> dict:
        return {"name": self.name, "components": int(self.components), "offset": int(self.offset)}


@dataclass(frozen=True)
class RecordLayout:
    """N3.2: the interleaved f32 records of a mesh's vertices, its instance stream, or an instance stream."""

    stride: int
    attributes: tuple[MeshAttribute, ...]

    def __post_init__(self) -> None:
        if int(self.stride) <= 0 or int(self.stride) % 4 or not self.attributes:
            raise ValueError("a layout has a positive stride (a multiple of 4) and attributes")
        for a in self.attributes:
            if not 1 <= int(a.components) <= 4 or int(a.offset) % 4 or int(a.offset) + 4 * int(a.components) > self.stride:
                raise ValueError(f"attribute {a.name!r} does not fit its {self.stride}-byte record")

    def declaration(self) -> dict:
        return {"stride": int(self.stride), "attributes": [a.declaration() for a in self.attributes]}


@dataclass(frozen=True)
class ModeStream:
    """N3.2 (D15 point 4): a record's array field bound by name as a stream: ``instance`` (f32 records of ``layout`` read
    per instance), ``storage`` (read in a buffer block) or ``indirect`` (u32 commands of four: vertices, instances,
    first vertex, 0). An f32 field names its ``used`` length: a u32 field counting the elements in use, under an
    ``at_most`` rule no larger than the field's count; only those bytes are written each record (the core refuses an
    f32 stream without one, and a u32 stream with one). Only a storage stream keeps the bytes past its used length
    from an earlier record; an instance stream is drawn exactly its used records (its pass's instance count is the
    used records, and any other count refuses the draw: checkpoint audit 4, H2)."""

    name: str
    field: str
    kind: str = "storage"
    layout: RecordLayout | None = None
    used: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in STREAM_KINDS:
            raise ValueError(f"unknown stream kind {self.kind!r} (the kinds are {', '.join(STREAM_KINDS)})")
        if (self.kind == "instance") != (self.layout is not None):
            raise ValueError("an instance stream has a layout; the others have none")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"name": self.name, "field": self.field, "kind": self.kind}
        if self.layout is not None:
            entry["layout"] = self.layout.declaration()
        if self.used is not None:
            entry["used"] = self.used
        return entry


@dataclass(frozen=True)
class MeshShader:
    """ABI 86 (N6.7): a mesh stage (and a task stage) as SPIR-V (``tools/mesh_shader_bake.py``), drawing ``groups``
    workgroups (each a number or a name, as a compute entry's). Beside a vertex pack it draws in that one's place where
    the device has mesh shaders; without one it is the pass (ABI 95), and a device without them refuses the program. Its
    stages read the uniform blocks, storage and textures the pass's packs declare.

    ``depth_first`` (ABI 95): the pass's depth is drawn alone first, by the same stages, and its colour then where that
    depth stood, so nothing it hides is shaded. ``per_triangle`` (ABI 95): the fragment's inputs that hold one value for
    each triangle (``perprimitiveEXT``). Docs/Tasks/Design/N6_7_Mesh.md says how a shader is written for each."""

    mesh: bytes
    groups: tuple[int | str, int | str, int | str]
    task: bytes = b""
    depth_first: bool = False
    per_triangle: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.mesh or len(self.groups) != 3:
            raise ValueError("a mesh shader is its mesh stage's SPIR-V and three workgroup counts")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"groups": [g if isinstance(g, str) else int(g) for g in self.groups]}
        if self.task:
            entry["task"] = True
        if self.depth_first:
            entry["depth_first"] = True
        if self.per_triangle:
            entry["per_triangle"] = [str(name) for name in self.per_triangle]
        return entry

    def packs(self) -> list[bytes]:
        return [bytes(self.mesh), *([bytes(self.task)] if self.task else [])]


@dataclass(frozen=True)
class PassGeometry:
    """N3.2 (D15 point 1): a pass's own vertex stage and geometry. Counts are a number or a name the record (a u32
    field) or the settings fill; ``vertices`` may be ``"mesh"`` (the mesh's), ``instances`` ``"mesh"`` (the instance
    source's; the default with one: an instance stream's used records this record). ``front_face`` is ``ccw``, ``cw`` or a name choosing per record (0 ccw, 1 cw). An
    indirect draw names an indirect stream and its ``draw_count``; a batched draw (D15 point 6) names the record's u32
    {first, count} pairs and its ``batch_count``, and may give a ``draw_parameters_pack`` (one multi-draw where the
    device reports the features; the plain ``vertex_pack`` draws one draw a batch with ``u_srpss_batch`` set). ABI 95: a
    pass that is its ``mesh_shader`` alone has no ``vertex_pack`` and declares its ``storage``, ``cull`` and
    ``front_face`` only."""

    vertex_pack: bytes = b""
    topology: str = "triangles"
    vertices: int | str | None = None
    instances: int | str | None = None
    first_vertex: int = 0
    mesh: str | None = None
    instance_from: str | None = None
    storage: tuple[tuple[str, str], ...] = ()          # (buffer block, storage stream)
    cull: str = "none"
    front_face: str = "ccw"
    indirect: str | None = None
    draw_count: int | str | None = None
    batches: str | None = None
    batch_count: str | None = None
    draw_parameters_pack: bytes = b""
    mesh_shader: MeshShader | None = None              # ABI 86: drawn in the vertex stage's place where it can be

    def __post_init__(self) -> None:
        if self.topology not in TOPOLOGIES:
            raise ValueError(f"unknown topology {self.topology!r} (the topologies are {', '.join(TOPOLOGIES)})")
        if self.cull not in CULL_MODES:
            raise ValueError(f"unknown cull {self.cull!r} (the modes are {', '.join(CULL_MODES)})")
        if (self.indirect is None) != (self.draw_count is None) or (self.batches is None) != (self.batch_count is None):
            raise ValueError("an indirect draw names its draw_count, a batched draw its batch_count")
        if self.draw_parameters_pack and self.batches is None:
            raise ValueError("a draw-parameters pack belongs to a batched draw")
        if self.mesh_shader is not None and (self.batches or self.indirect or self.front_face not in ("ccw", "cw")):
            raise ValueError("a mesh shader replaces a plain draw with one front face")
        if not self.vertex_pack:
            if self.mesh_shader is None:
                raise ValueError("a pass's geometry comes from its vertex pack or its mesh shader")
            if (self.vertices, self.instances, self.mesh, self.instance_from, self.first_vertex) != (None,) * 4 + (0,):
                raise ValueError("a mesh shader that stands alone has its triangles from its own stages")
        elif self.mesh_shader is not None and self.mesh_shader.per_triangle:
            raise ValueError("a vertex pack has no value for a triangle: per_triangle is a mesh shader's that stands "
                             "alone")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"vertex": True, "topology": self.topology} if self.vertex_pack else {}
        for key, value in (("vertices", self.vertices), ("instances", self.instances), ("mesh", self.mesh),
                           ("instance_from", self.instance_from), ("indirect", self.indirect),
                           ("draw_count", self.draw_count), ("batches", self.batches),
                           ("batch_count", self.batch_count)):
            if value is not None:
                entry[key] = value
        if int(self.first_vertex):
            entry["first_vertex"] = int(self.first_vertex)
        if self.storage:
            entry["storage"] = [{"name": block, "stream": stream} for block, stream in self.storage]
        if self.cull != "none":
            entry["cull"] = self.cull
        if self.front_face != "ccw":
            entry["front_face"] = self.front_face
        if self.mesh_shader is not None:
            entry["mesh_shader"] = self.mesh_shader.declaration()
        return entry

    def packs(self) -> list[bytes]:
        """The packs after the fragment's: the vertex pack where there is one, a batched draw's draw-parameters pack
        (empty: none), and a mesh shader's stages (the mesh stage, then the task stage it has)."""
        packs = [bytes(self.vertex_pack)] if self.vertex_pack else []
        if self.batches is not None:
            packs.append(bytes(self.draw_parameters_pack))
        if self.mesh_shader is not None:
            packs.extend(self.mesh_shader.packs())
        return packs


@dataclass(frozen=True)
class PassOutput:
    """N3.1: one attachment's write mask and blend in a pass on a scene target (None: the pass's blend)."""

    write: bool = True
    blend: "str | BlendState | None" = None

    def __post_init__(self) -> None:
        if self.blend is not None:
            _blend_declaration(self.blend)

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"write": bool(self.write)}
        if self.blend is not None:
            entry["blend"] = _blend_declaration(self.blend)
        return entry


#: ABI 66: the coarse per-draw shading rates a pass may ask for (width x height in pixels per fragment invocation), QRhi's.
SHADING_RATES = ("1x2", "2x1", "2x2", "2x4", "4x2", "4x4")


@dataclass(frozen=True)
class ModePass:
    """One full-card pass: its name, its fragment pack (bytes of a ``.qsb``), its blend and its samplers. N3.1: the
    scene target it draws into (None: the card's surface), its attachments' masks and blends (empty: every attachment
    with ``blend``), and its depth test and write (on a target with depth)."""

    name: str
    pack: bytes
    blend: "str | BlendState" = "alpha"
    samplers: tuple[PassSampler, ...] = ()
    target: str | None = None
    outputs: tuple[PassOutput, ...] = ()
    depth_test: str | None = None
    depth_write: bool = False
    geometry: PassGeometry | None = None   # N3.2: its own vertex stage (None: the core's triangle)
    #: N3.4 (D17 choice D): a pass on a :class:`TransparencyTarget` ships its sorted pack, what a device the gate does not
    #: admit draws into the owner (premultiplied over); it binds what ``pack`` binds and writes the owner's attachments.
    sorted_pack: bytes | None = None
    #: ABI 37 (N4.i): ``"allocation"`` draws the core's triangle over the scene target's whole allocation (Python's
    #: post passes over its SceneTarget's allocation: the trails' edges); ``"content"`` (the default) its content.
    viewport: str = "content"
    #: ABI 42 (N5.6): the cube face (0..5, OpenGL's order) a pass into a cube target draws (None for any other pass);
    #: such a pass draws unculled over its content viewport.
    face: int | None = None
    #: ABI 42 (N5.6): a record u32 scalar; at a record where it is 0 the pass draws nothing (Python's ``if count:``).
    when: str | None = None
    #: ABI 66 (Native_Core_Vulkan_Performance_Research 6.2): a coarse fragment shading rate for this pass's draws (one of SHADING_RATES), applied
    #: only where the device supports it at the pass target's sample count (Vulkan's per-draw VRS); every other draw is
    #: 1x1. None: 1x1.
    shading_rate: str | None = None
    #: ABI 83 (N4.h): (constant, slope), the pipeline's depth bias where the pass writes its depth: a whole number of the
    #: depth format's own steps (a D32F's are tiny near 0) and a factor of the triangle's depth slope.
    depth_bias: tuple[int, float] | None = None

    def __post_init__(self) -> None:
        _blend_declaration(self.blend)
        if self.depth_bias is not None and not (self.depth_write and self.depth_test is not None
                                                and len(self.depth_bias) == 2
                                                and abs(float(self.depth_bias[1])) <= 64.0):
            raise ValueError("a depth bias is (a whole constant, a slope within 64) of a pass that writes its depth")
        _one_state_per_texture(self.samplers, f"pass {self.name!r}")
        if self.shading_rate is not None and self.shading_rate not in SHADING_RATES:
            raise ValueError(f"unknown shading rate {self.shading_rate!r} (the rates are {', '.join(SHADING_RATES)})")
        if self.face is not None and not (0 <= int(self.face) < CUBE_FACES and self.viewport == "content"
                                          and (self.geometry is None or self.geometry.cull == "none")):
            raise ValueError(f"a cube face is 0 to {CUBE_FACES - 1}, drawn unculled over the content viewport")
        if self.depth_test is not None and self.depth_test not in DEPTH_TESTS:
            raise ValueError(f"unknown depth test {self.depth_test!r} (the tests are {', '.join(DEPTH_TESTS)})")
        if self.viewport not in PASS_VIEWPORTS:
            raise ValueError(f"unknown viewport {self.viewport!r} (the viewports are {', '.join(PASS_VIEWPORTS)})")
        if self.viewport == "allocation" and (self.target is None or self.geometry is not None):
            raise ValueError("the allocation viewport is for a pass on the core's triangle into a scene target")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"name": self.name, "blend": _blend_declaration(self.blend)}
        if self.geometry is not None:
            entry.update(self.geometry.declaration())
        if self.sorted_pack is not None:
            entry["sorted"] = True
        if self.samplers:
            entry["samplers"] = [s.declaration() for s in self.samplers]
        if self.target is not None:
            entry["target"] = self.target
        if self.outputs:
            entry["attachments"] = [o.declaration() for o in self.outputs]
            if self.sorted_pack is not None:
                # A transparent pass: the accumulation's and the coverage's blends are the core's (D17 point 2), so
                # their entries are {}; a borrowed attachment (location 2 on) keeps its declaration.
                entry["attachments"][:2] = [{} for _ in entry["attachments"][:2]]
        if self.depth_test is not None:
            entry["depth"] = {"test": self.depth_test, "write": bool(self.depth_write)}
            if self.depth_bias is not None:
                entry["depth"]["bias"] = [int(self.depth_bias[0]), float(self.depth_bias[1])]
        if self.viewport != "content":
            entry["viewport"] = self.viewport
        if self.face is not None:
            entry["face"] = int(self.face)
        if self.when is not None:
            entry["when"] = self.when
        if self.shading_rate is not None:
            entry["shading_rate"] = self.shading_rate
        return entry


#: ABI 42 (N5.6): a cube target's faces.
CUBE_FACES = 6


@dataclass(frozen=True)
class PrefilterStep:
    """ABI 42 (N5.6): the cube target ``cube``'s levels made from what its faces hold (``probe.py``'s 32-tap cone filter
    per level and face); it follows every pass drawing a face and precedes every pass sampling the cube. No pack.
    ``deepest`` (ABI 82): the deepest level any pass reads, a number or the setting (or record u32) naming it: the levels
    past it are made once an allocation and not again. None: every level, every record."""

    name: str
    cube: str
    deepest: int | str | None = None

    def declaration(self) -> dict:
        entry: dict = {"name": self.name, "prefilter": self.cube}
        if self.deepest is not None:
            entry["deepest"] = self.deepest
        return entry


#: The model DLSS draws with, by NVIDIA's letter: the light one of the generation before the transformers. It takes half as long,
#: which is what makes DLSS lighter than Native at all in most scenes, and under a moving camera it left fewer traces than the
#: transformer and stood nearer to Native (Docs/Guides/Upscalers_DLSS_FSR.md, "DLSS's models"). A library that no longer has it
#: draws with its own choice; the core's ``upscale_state`` says which one runs, and the log does.
DLSS_MODEL = "e"


@dataclass(frozen=True)
class UpscaleStep:
    """ABI 70 (the whole-scene upscale, P2.1; Docs/Guides/Upscalers_DLSS_FSR.md): DLSS Quality from a scaled target's
    ``colour`` (RGBA16F) and its depth (``depth``, "<target>.depth"), and ``motion`` (a scaled target's RGBA16F
    attachment, its .rg in render pixels), into ``out`` (an unscaled surface-sized target's RGBA16F attachment, which
    the core makes with load/store); after the passes that drew them. ``jitter``: (member, x float, y float, sign)
    entries, the frame's jitter (NDC) times sign added to those floats of every pass drawing a scaled target;
    ``jitter_sign``: the signs the jitter reaches the method with (render pixels). ``quality`` (ABI 75): DLSS's,
    "quality" or "balanced" (the scaled target's scale is the program's: 2/3 for Quality, 4/7 the nearest to Balanced's
    0.58). ``method`` (ABI 79): "dlss" or "fsr"; FSR's ``camera`` ("<pass>.<member>": an earlier pass's mat4
    projection, the core reading the camera's near, far and field from it each frame). ``model`` (ABI 97): the letter of
    DLSS's model, ``DLSS_MODEL`` unless a tool names another ("": the library's own choice). One a program; Vulkan only. No pack."""

    name: str
    colour: str
    depth: str
    motion: str
    out: str
    jitter: tuple[tuple[str, int, int, int], ...] = ()
    jitter_sign: tuple[int, int] = (1, 1)
    quality: str = "quality"
    method: str = "dlss"
    camera: str = ""
    model: str | None = None

    def declaration(self) -> dict:
        out = {"name": self.name, "upscale": str(self.method), "colour": self.colour, "depth": self.depth,
               "motion": self.motion, "out": self.out,
               "jitter": [[str(m), int(x), int(y), int(sign)] for m, x, y, sign in self.jitter]}
        if tuple(self.jitter_sign) != (1, 1):
            out["jitter_sign"] = [int(v) for v in self.jitter_sign]
        if self.quality != "quality":
            out["quality"] = str(self.quality)
        if self.camera:
            out["camera"] = str(self.camera)
        model = DLSS_MODEL if self.model is None else self.model
        if model and self.method == "dlss":
            out["model"] = str(model)
        return out


@dataclass(frozen=True)
class DepthClearStep:
    """ABI 49 (N5.3): the scene target ``target``'s depth cleared to the far value (every sample, the whole texture)
    with its colour kept, as Python's ``glClear(GL_DEPTH_BUFFER_BIT)`` between layers (Sphere's silhouette masks). It
    follows a pass that drew into the target and precedes a draw pass on it; never a cube or transparency target, never
    ``when``. No pack."""

    name: str
    target: str

    def declaration(self) -> dict:
        return {"name": self.name, "clear_depth": self.target}


#: N3.3 (D16): a compute binding's access and resource kinds, a storage image's formats and dimensions.
STORAGE_ACCESS = ("read", "write", "read_write")
#: A compute entry's named triggers (any other trigger is a record u32 field's name). ABI 37 (N4.i): ``"draw"``,
#: every record that draws the program's passes (a derived kernel of what the record drew: the motion blur's tile
#: max); the one trigger a still (the background layer's scene transitions) admits.
#: ABI 42 (N5.6): ``"once"``, the entry's first record with its storage and never again (a check, with ``readback``).
COMPUTE_TRIGGERS = ("frame", "draw", "once")
COMPUTE_RESOURCES = ("buffer", "image", "stream", "mesh")
STORAGE_IMAGE_FORMATS = ("rgba8", "rgba16f", "rgba32f", "r16f", "r32f")
MAX_STORAGE_BUFFERS = 32              # ABI 65 (ABI 44: 16): declarations across the program
MAX_STORAGE_IMAGES = 16                # ABI 65 (ABI 33: 9, Waveform with Floor Give on)
MAX_COMPUTE_BINDINGS = 8              # storage bindings in one compute entry
#: The lost edge's prefix for storage a content made again found gone (``mode_content.h``).
_STATE_LOST = "state:"
#: N5.2c: and "mesh:<name>" for a mesh it has nothing to upload from.
_MESH_LOST = "mesh:"


@dataclass(frozen=True)
class StorageBuffer:
    """N3.3 (D16 point 2): a storage buffer the program's compute entries write and its draws read: its name, its bytes
    (a multiple of 4, or a setting's name: a record field never sizes it), and whether a draw also reads it per instance
    (``layout``: its records) or as indirect commands. Created zeroed; a size change keeps its prefix."""

    name: str
    bytes: int | str
    layout: RecordLayout | None = None
    indirect: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.bytes, int) and (self.bytes <= 0 or self.bytes % 4):
            raise ValueError("a storage buffer's bytes are a positive multiple of 4 (or a setting's name)")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"name": self.name, "bytes": self.bytes}
        usage = (["vertex"] if self.layout is not None else []) + (["indirect"] if self.indirect else [])
        if usage:
            entry["usage"] = usage
        if self.layout is not None:
            entry["layout"] = self.layout.declaration()
        return entry


#: ABI 42 (D3): the geometry families a program's geometry buffers name.
GEOMETRY_FAMILIES = 8


@dataclass(frozen=True)
class GeometryBuffer:
    """ABI 42 (D3, ``geometry_arena.h``): a read-only storage buffer holding the bytes the activation's geometry arena
    holds under the key in the record's u32 array field ``key`` (8 words) for family ``family``, uploaded once per key;
    a compute entry may bind ``"<name>@previous"`` (the key the current one replaces). ABI 46: an entry whose key is
    not resident is held, its trigger kept."""

    name: str
    family: int
    key: str

    def __post_init__(self) -> None:
        if not 0 <= int(self.family) < GEOMETRY_FAMILIES:
            raise ValueError(f"a geometry family is 0 to {GEOMETRY_FAMILIES - 1}")

    def declaration(self) -> dict:
        return {"name": self.name, "geometry": {"family": int(self.family), "key": self.key}}


@dataclass(frozen=True)
class StorageImage:
    """N3.3 (D16 point 2, choice L): a storage image: its name, its size ``(w, h)`` or ``(w, h, d)`` (a 3D image; changed
    later with :meth:`NativeMode.image_size`) and its format (``STORAGE_IMAGE_FORMATS``). Created zeroed."""

    name: str
    size: tuple[int, ...]
    format: str = "rgba16f"

    def __post_init__(self) -> None:
        if len(self.size) not in (2, 3) or min(int(v) for v in self.size) < 1:
            raise ValueError("a storage image's size is (w, h) or (w, h, d), each at least 1")
        if self.format not in STORAGE_IMAGE_FORMATS:
            raise ValueError(f"unknown format {self.format!r} (the formats are {', '.join(STORAGE_IMAGE_FORMATS)})")

    def declaration(self) -> dict:
        return {"name": self.name, "dimensions": len(self.size), "format": self.format,
                "size": [int(v) for v in self.size]}


@dataclass(frozen=True)
class ComputeBinding:
    """N3.3: one binding of a compute entry: the shader's buffer block or image (``name``) bound to a resource of
    ``kind`` (``COMPUTE_RESOURCES``: a storage buffer, a storage image, a storage stream or a mesh held with
    ``storage=True``, the last two read only), with its ``access`` (``STORAGE_ACCESS``), from which QRhi derives the
    barriers. The core refuses an access the shader's qualifiers contradict (a block it can write declared ``read``)."""

    name: str
    resource: str
    kind: str = "buffer"
    access: str = "read"

    def __post_init__(self) -> None:
        if self.kind not in COMPUTE_RESOURCES:
            raise ValueError(f"unknown resource kind {self.kind!r} (the kinds are {', '.join(COMPUTE_RESOURCES)})")
        if self.access not in STORAGE_ACCESS:
            raise ValueError(f"unknown access {self.access!r} (the accesses are {', '.join(STORAGE_ACCESS)})")
        if self.kind in ("stream", "mesh") and self.access != "read":
            raise ValueError("a stream or a mesh is read only")

    def declaration(self) -> dict:
        return {"name": self.name, self.kind: self.resource, "access": self.access}


@dataclass(frozen=True)
class ComputePass:
    """N3.3 (D16 point 1): a compute entry: its name, its compute pack (bytes of a ``.qsb``), its trigger (``"frame"``: a
    newly accepted record; ABI 37 ``"draw"``: every record that draws the passes; or the name of a record u32 field:
    dispatched when it changes), its groups (three counts,
    each a number or a name the record (a u32 under an at_most rule) or the settings fill; or ``over``: a resource's
    extent over the pack's local size), its bindings and its samplers."""

    name: str
    pack: bytes
    bindings: tuple[ComputeBinding, ...] = ()
    groups: tuple[int | str, int | str, int | str] | None = None
    over: str | None = None
    trigger: str = "frame"
    samplers: tuple[PassSampler, ...] = ()
    #: ABI 42 (N5.6): a ``"once"`` entry's results buffer (one a program, at most 4096 bytes), read once after its
    #: dispatch and reported once (the content's state ``"check"``).
    readback: str | None = None

    def __post_init__(self) -> None:
        _one_state_per_texture(self.samplers, f"compute entry {self.name!r}")
        if self.readback is not None and self.trigger != "once":
            raise ValueError("a readback is a \"once\" entry's (a check)")
        if (self.groups is None) == (self.over is None):
            raise ValueError("a compute entry's groups are three counts or `over` a resource, one of the two")
        if self.groups is not None and len(self.groups) != 3:
            raise ValueError("a compute entry's groups are three counts")
        if len(self.bindings) > MAX_COMPUTE_BINDINGS:
            raise ValueError(f"a compute entry binds at most {MAX_COMPUTE_BINDINGS} storage resources")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"name": self.name, "compute": True,
                                 "trigger": self.trigger if self.trigger in COMPUTE_TRIGGERS
                                 else {"field": self.trigger},
                                 "groups": {"over": self.over} if self.over is not None else list(self.groups),
                                 "bindings": [b.declaration() for b in self.bindings]}
        if self.samplers:
            entry["samplers"] = [s.declaration() for s in self.samplers]
        if self.readback is not None:
            entry["readback"] = self.readback
        return entry


@dataclass(frozen=True)
class CapturePass:
    """N3.1 (D14 point 5): a capture step of ``target``: what its passes drew so far, copied (colour, nearest window
    depth) into ``"<target>.capture_colour"`` and ``"<target>.capture_depth"``; the next pass on the target goes on
    drawing where it was. No fragment of its own."""

    name: str
    target: str

    def declaration(self) -> dict:
        return {"name": self.name, "capture": self.target}


#: N3.4 (D17 point 5): the composite step's forms (N5.2c: ``opaque``, the 3D transitions' scenes without bloom), and the
#: alpha a transparency resolve writes.
COMPOSITE_FORMS = ("overlay", "overlay_glow", "opaque_glow", "opaque")
#: The forms that add a bloom step's glow.
GLOW_FORMS = ("overlay_glow", "opaque_glow")
#: A composite step's scene frames (ABI 29: the window's; ABI 35: the content's orientation; None: the surface's).
SCENE_FRAMES = (None, "window", "oriented")
RESOLVE_ALPHAS = ("coverage", "keep")
#: N3.4: the bloom chain's levels (``post.py`` ``BLOOM_LEVELS``), and the most bloom and defocus steps a program takes.
BLOOM_LEVELS = 4
MAX_BLOOM_STEPS = 2
MAX_DEFOCUS_STEPS = 2


@dataclass(frozen=True)
class TransparencyResolve:
    """N3.4 (D17 point 2): the step compositing the :class:`TransparencyTarget` ``target`` onto its owner's colour 0,
    premultiplied, per sample when multisampled (choice C); ``alpha`` ``coverage`` adds the layer's coverage to the
    owner's alpha (an overlay's, Python's ONE), ``keep`` keeps it (ZERO). It follows every pass on the target."""

    name: str
    target: str
    alpha: str = "coverage"

    def __post_init__(self) -> None:
        if self.alpha not in RESOLVE_ALPHAS:
            raise ValueError(f"unknown resolve alpha {self.alpha!r} (they are {', '.join(RESOLVE_ALPHAS)})")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"name": self.name, "transparency_resolve": self.target}
        if self.alpha != "coverage":
            entry["alpha"] = self.alpha
        return entry


@dataclass(frozen=True)
class BloomStep:
    """N3.4 (D17 point 4): the bloom chain of ``source`` (``"<target>.<attachment>"``, its resolve when multisampled):
    ``BLOOM_LEVELS`` RGBA16F textures, one a level, the first downsample with the bright pass; its glow is read by a
    later sampler as ``"<name>.glow"`` (half the source's allocation, linear)."""

    name: str
    source: str

    def declaration(self) -> dict:
        return {"name": self.name, "bloom": self.source}


@dataclass(frozen=True)
class CompositeStep:
    """N3.4 (D17 point 5): the scene ``scene`` (``"<target>.<attachment>"``) onto the card's surface with the core's
    composite (``COMPOSITE_FORMS``): ``overlay`` (straight colour times the fade), ``overlay_glow`` (premultiplied, the
    glow at ``u_bloom_strength``, tone mapped at ``u_hdr_exposure`` when above 0 and then dithered wherever it has light, else where glow is added) or
    ``opaque_glow``. ``glow`` is a :class:`BloomStep`'s ``"<name>.glow"`` (the glow forms only). Its block's
    ``u_bloom_strength`` and ``u_hdr_exposure`` are settings or record fields, by the one rule. ABI 27: every form
    reads the core's ``u_scene_item`` (the item's cover in the surface) as Python's ``SceneTarget`` reads its own rect:
    its texel, glow and dither from the item's own pixel, nothing drawn outside the item; a :class:`BloomStep` from a
    surface-sized target pairs its first downsample's pixels from there too. ABI 29: ``scene_frame="window"`` says the
    mode's Python scene is drawn through Quick's window, unturned (its ``SceneTarget`` given the physical frame, the
    content turned at the vertex: the Oscilloscope); under a turned card the core then keeps the scene in the window's
    frame and the composite reads it at Python's texel (``u_scene_from_target``). ABI 35: ``scene_frame="oriented"``
    says the scene is drawn in the content's orientation (Python's ``orient_visualizer_scene_frame``: Waveform): under a
    turned card the scene target is Python's SceneTarget of the oriented frame and the composite turns its texels into
    the window (the card's ``scene_oriented`` and ``scene_from_window``). Without either a turned card's bloom or
    composite is refused. Every program's scene holds the core's one row order, top row first (ABI 51: the composite
    declares no other). ABI 48 (N5.5): ``shafts`` (overlay_glow only) is a shaft level
    (``"<target>.<attachment>"``, its red the rays' light, covering the allocation like the glow), read at the glow's
    uv, times the block's ``u_shaft_colour`` (vec3, a setting or record field by the one rule) and the scene's
    coverage, added into the glow before the discard, tone map and dither test (``target.py`` ``_with_shafts``); with
    it ``glow`` may be None: the shafts alone (Python's composite where Glow is 0). ABI 49 (N5.3): ``fade="none"``
    (overlay and overlay_glow only, the forms that apply the fade) draws the composite at a constant ``u_fade`` of 1,
    for a program whose own passes already carry the content fade (Sphere's per-fragment fade over its translucent
    shells); without it the composite applies the content fade as before."""

    name: str
    form: str
    scene: str
    glow: str | None = None
    scene_frame: str | None = None
    shafts: str | None = None
    fade: str | None = None

    def __post_init__(self) -> None:
        if self.form not in COMPOSITE_FORMS:
            raise ValueError(f"unknown composite {self.form!r} (the forms are {', '.join(COMPOSITE_FORMS)})")
        if self.shafts is not None and (self.form != "overlay_glow" or self.shafts.count(".") != 1):
            raise ValueError("shafts is an overlay_glow composite's \"<target>.<attachment>\" shaft level")
        if self.glow is not None and self.form not in GLOW_FORMS:
            raise ValueError("the overlay and the opaque form read no bloom step's glow")
        if self.glow is None and self.form in GLOW_FORMS and self.shafts is None:
            raise ValueError("the glow forms read a bloom step's glow (overlay_glow with shafts may read none)")
        if self.scene_frame not in SCENE_FRAMES:
            raise ValueError(f"unknown scene frame {self.scene_frame!r} (\"window\", \"oriented\", or none)")
        if self.fade not in (None, "none") or (self.fade is not None and self.form not in ("overlay", "overlay_glow")):
            raise ValueError("fade is \"none\" (an overlay or overlay_glow composite drawn at u_fade 1) or None")

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"name": self.name, "composite": self.form, "scene": self.scene}
        if self.glow is not None:
            entry["glow"] = self.glow
        if self.scene_frame is not None:
            entry["scene_frame"] = self.scene_frame
        if self.shafts is not None:
            entry["shafts"] = self.shafts
        if self.fade is not None:
            entry["fade"] = self.fade
        return entry


@dataclass(frozen=True)
class DefocusStep:
    """N3.4 (D17 point 6): the defocus layer ``layer`` (a mipped target: premultiplied light, then the circle of
    confusion, both RGBA16F) spread onto the scene target ``onto``: its mips (QRhi's generateMips), the clip at the read
    level, the gather and the highlight sprites. Its block's ``u_defocus_radius``, ``u_defocus_highlight`` and
    ``u_defocus_level`` (``defocus.py`` ``_read_size``: the read level for the radius) are settings or record fields;
    the read level's texture and the sprite count are the core's."""

    name: str
    layer: str
    onto: str
    #: ABI 42 (N5.6): a record u32 scalar; at 0 the step makes none of its passes (Python's layer left undrawn).
    when: str | None = None

    def declaration(self) -> dict:
        entry: dict[str, Any] = {"name": self.name, "defocus": self.layer, "onto": self.onto}
        if self.when is not None:
            entry["when"] = self.when
        return entry


#: N5.2c (N4.j): the most environment steps a program takes, and the most texels a side.
MAX_ENVIRONMENT_STEPS = 2
MAX_ENVIRONMENT_SIDE = 4096


@dataclass(frozen=True)
class EnvironmentStep:
    """N5.2c (N4.j's photo environment, ``rendering/quick/scene3d/environment.py``): the item texture ``source``
    box-filtered into an RGBA8 copy of ``size`` with a full mip chain (the core's ``shaders/environment.frag``, Python's
    16-tap ``_COPY_FRAGMENT``; its levels by the core's RGBA8 box kernel, the text the Python stage's photo copy
    dispatches, ``rendering.gl_programs.mip_chain``), drawn once per photo; a
    later sampler reads ``"<name>.environment"`` with mips. ``size`` is ``environment_size``'s (its one owner)."""

    name: str
    source: str
    size: tuple[int, int]

    def __post_init__(self) -> None:
        if len(self.size) != 2 or not all(1 <= int(v) <= MAX_ENVIRONMENT_SIDE for v in self.size):
            raise ValueError(f"an environment's size is (w, h), each 1 to {MAX_ENVIRONMENT_SIDE}")

    def declaration(self) -> dict:
        return {"name": self.name, "environment": self.source, "size": [int(self.size[0]), int(self.size[1])]}


_STEPS = (CapturePass, TransparencyResolve, BloomStep, CompositeStep, DefocusStep, EnvironmentStep, PrefilterStep,
          DepthClearStep, UpscaleStep)


def program_json(passes: Sequence[Any], targets: Sequence[ModeTarget | TransparencyTarget] = (),
                 streams: Sequence[ModeStream] = (), buffers: Sequence[StorageBuffer | GeometryBuffer] = (),
                 images: Sequence[StorageImage] = (), *, unread: Sequence[str] = ()) -> tuple[str, list[bytes]]:
    """The program's declaration and its packs, in pass order (a pass with samplers declares them; one without has no
    ``samplers`` key, N2.9's declaration as it was; N3.1: ``targets`` when there are any, a capture's pack empty; N3.2:
    ``streams`` when there are any, and after a geometry pass's fragment pack its vertex pack, then a batched one's
    draw-parameters pack; N3.3: ``buffers`` and ``images`` when there are any, a compute entry's pack its compute
    shader; N3.4: a stage step's pack empty (its shaders are the core's), and a transparent pass's sorted pack last;
    ABI 26: ``unread`` when there are any, the record's fields the program reads nowhere: a stage it leaves out reads
    them, as the Oscilloscope's Glow 0 program leaves the bloom strength)."""
    declared = [p.declaration() for p in passes]
    program: dict[str, Any] = {"passes": declared}
    if unread:
        program["unread"] = [str(name) for name in unread]
    if targets:
        program["targets"] = [t.declaration() for t in targets]
    if streams:
        program["streams"] = [s.declaration() for s in streams]
    if buffers:
        program["buffers"] = [b.declaration() for b in buffers]
    if images:
        program["images"] = [i.declaration() for i in images]
    packs: list[bytes] = []
    for p in passes:
        packs.append(b"" if isinstance(p, _STEPS) else bytes(p.pack))
        if isinstance(p, ModePass) and p.geometry is not None:
            packs.extend(p.geometry.packs())
        if isinstance(p, ModePass) and p.sorted_pack is not None:
            packs.append(bytes(p.sorted_pack))
    return json.dumps(program), packs


def _settings(values: Mapping[str, Any]) -> str:
    from rendering.native.program_values import settings_json

    return settings_json(values)


def _card(card: Mapping[str, Any]) -> str:
    missing = [key for key in MODE_CARD_KEYS if key not in card and key not in MODE_CARD_OPTIONAL_KEYS]
    if missing:
        raise ValueError(f"the mode's card misses {', '.join(missing)}")
    # ABI 35: a turned card's oriented scene frame goes with it (without it the core refuses an oriented program's
    # turned card: every frame, and the mode fades out).
    return json.dumps({key: card[key] for key in MODE_CARD_KEYS + MODE_CARD_ORIENTED_KEYS if key in card})


class NativeMode:
    """A generic mode on one composite item (``NativeCore.mode``): bound to a stream with its schema, given its
    program, settings and card, destroyed with its composite. Every call is the GUI thread's and returns at once."""

    def __init__(self, module: ModuleType, composite: CompositeItem) -> None:
        self._module = module
        self.composite = composite
        self._held: Any = None                # the settings as the core holds them (program_values.HeldSettings)
        # The core's one lost edge carries textures' names and (N3.3) "state:<resource>" names: split here.
        self._textures_lost: Callable[[list[str]], None] | None = None
        self._state_lost: Callable[[list[str]], None] | None = None
        self._meshes_lost: Callable[[list[str]], None] | None = None   # N5.2c

    def _lost(self, names: list[str]) -> None:
        state = [name[len(_STATE_LOST):] for name in names if name.startswith(_STATE_LOST)]
        meshes = [name[len(_MESH_LOST):] for name in names if name.startswith(_MESH_LOST)]
        textures = [name for name in names if not name.startswith((_STATE_LOST, _MESH_LOST))]
        if textures and self._textures_lost is not None:
            self._textures_lost(textures)
        if state and self._state_lost is not None:
            self._state_lost(state)
        if meshes and self._meshes_lost is not None:
            self._meshes_lost(meshes)

    def _listen(self) -> None:
        listening = (self._textures_lost is not None or self._state_lost is not None
                     or self._meshes_lost is not None)
        self._module.composite_mode_on_lost(self._handle(), self._lost if listening else None)

    def _handle(self) -> int:
        return self.composite._live()

    def bind(self, mapping_name: str, schema: Any, *, expect: Mapping[str, int] | None = None,
             controls: tuple[str, ...] = ()) -> None:
        """Draw from this frame stream, read by ``schema`` (a ``NativeSchema``, or its table entry); refused
        (ValueError) for a schema the core does not admit or one the program cannot draw."""
        table = schema if isinstance(schema, Mapping) else schema_table_entry(schema)
        self._module.composite_mode_bind(self._handle(), str(mapping_name), json.dumps(dict(table)),
                                         reader_config(expect, tuple(controls)))
        # N5.6 (D3): a schema whose stream carries side mappings (Extruded Bubble's geometry arena) is told which item
        # draws which stream, so it can name the stream's arena to the core (``geometry_arena``).
        bound = getattr(schema, "bound", None)
        if callable(bound):
            bound(self, dict(expect or {}))

    def geometry_arena(self, name: str) -> None:
        """ABI 42 (D3): the stream's geometry arena by mapping name (the main process's ``GeometryArenaOwner``), opened
        read-only by the core once per name; "" closes it."""
        self._module.composite_mode_geometry_arena(self._handle(), str(name))

    def unbind(self) -> None:
        self._module.composite_mode_unbind(self._handle())

    def still(self, still: bool = True) -> None:
        """N5.7a: the item draws as a still, with no stream (``mode_content.h``, "Stills"): its textures, settings and
        card are its frame, and it records only when what it draws changed (a new image handed to its upload job keeps
        the frame until the commit). Refused (ValueError) while a stream is bound, or when the program cannot be drawn
        without a record (a member the core and the settings do not fill)."""
        self._module.composite_mode_still(self._handle(), bool(still))

    def retire(self) -> None:
        """The stream retires (D1); the owner's lost-texture listener goes with it (audit N38 L4)."""
        self._module.composite_mode_retire(self._handle())

    def program(self, passes: Sequence[ModePass | CapturePass | ComputePass], settings: Mapping[str, Any] | None = None,
                *, targets: Sequence[ModeTarget] = (), streams: Sequence[ModeStream] = (),
                buffers: Sequence[StorageBuffer] = (), images: Sequence[StorageImage] = (),
                unread: Sequence[str] = ()) -> None:
        """The passes (N3.1: and the scene targets they draw into; N3.2: and the streams they read; N3.3: and the
        storage buffers and images its compute entries write; ABI 26: and the record's fields it reads nowhere,
        ``unread``); ``settings`` with them (a shader that adds a member comes with its value), else the ones given
        before. Refused (ValueError), the drawn program kept, when they do not fit."""
        declared, packs = program_json(passes, targets, streams, buffers, images, unread=unread)
        if settings is None:
            self._module.composite_mode_program(self._handle(), declared, packs)
        else:
            self._hold(self._module.composite_mode_program(self._handle(), declared, packs, _settings(settings)),
                       settings)

    def settings(self, values: Mapping[str, Any]) -> None:
        """The settings by name; unchanged settings record nothing. Under the names and shapes the core holds, their
        numbers go over alone (a transition gives new ones every frame); any others are checked against the program."""
        held = self._held
        numbers = None if held is None else held.numbers(values)
        if numbers is not None and self._module.composite_mode_numbers(self._handle(), held.shape, numbers):
            return
        self._hold(self._module.composite_mode_settings(self._handle(), _settings(values)), values)

    def _hold(self, shape: int, values: Mapping[str, Any]) -> None:
        from rendering.native.program_values import HeldSettings

        self._held = HeldSettings(shape, values)

    def card(self, card: Mapping[str, Any]) -> None:
        """The item as shown (``MODE_CARD_KEYS``; :func:`mode_card`); an unchanged card records nothing."""
        self._module.composite_mode_card(self._handle(), _card(card))

    def texture(self, name: str, pixels: bytes, size: tuple[int, int], *, mips: bool = False,
                in_frame: bool = False, format: str = "rgba8") -> None:
        """The item's texture ``name`` (N4.a): ``pixels`` RGBA8, rows top first, tight, of ``size`` (width, height);
        held (never copied, from 256 KB on: ABI 98) until uploaded, from the next record on, so a ``bytes`` object handed
        to two textures or to a field too costs nothing more; ``mips``: generated on the GPU. On a Vulkan device
        with a job service the upload is a job (N3.8, D9): the item draws the textures it held until the job is
        published, then every changed texture of the item at once. ``in_frame`` is the harness control of D9's in-frame
        form (the measurement both ways). ABI 33 (N5.4): ``format`` ``"rgba16f"`` takes half floats (8 bytes a texel,
        e.g. ``numpy.float16`` rows), uploaded as given and its chain generated on the GPU alike (Waveform's slope map).
        ABI 37: ``"rgba32f"`` and ABI 48 (N5.5) ``"r32f"`` take 32-bit floats (16 and 4 bytes a texel, e.g.
        ``numpy.float32`` rows, top first), never with mips; a sampler filtering either linearly is refused where the
        device does not filter 32-bit floats (the program's reason, never an undefined filter).
        Refused (ValueError) for a bad name, size or byte count, too many textures, or mips a sampler reads that it
        lacks."""
        if format not in TEXTURE_FORMATS:
            raise ValueError(f"unknown texture format {format!r} (the formats are {', '.join(TEXTURE_FORMATS)})")
        if format in ("rgba32f", "r32f") and mips:
            raise ValueError(f"an {format} texture has no mips (the box kernel is RGBA8 and RGBA16F)")
        arguments = [self._handle(), str(name), (int(size[0]), int(size[1])), bytes(pixels), bool(mips)]
        if in_frame or format != "rgba8":
            arguments.append(bool(in_frame))
        if format != "rgba8":
            arguments.append(format == "rgba16f")         # half_float (ABI 33)
        if format in ("rgba32f", "r32f"):
            arguments.append(format == "rgba32f")         # full_float (ABI 37)
        if format == "r32f":
            arguments.append(True)                        # red_float (ABI 48)
        self._module.composite_mode_texture(*arguments)

    def on_textures_lost(self, callback: Callable[[list[str]], None] | None) -> None:
        """The owner's lost-texture edge (N3.8, N4.a's leftover): ``callback`` is called on the GUI thread with the
        names of textures found lost (a node made again, a texture that could not be created), once per loss; the
        owner sends them again. None removes it."""
        self._textures_lost = callback
        self._listen()

    def field(self, recipe: Mapping[str, Any], packs: Sequence[bytes], blocks: Sequence[bytes], *,
              pixels: bytes | None = None, size: tuple[int, int] = (0, 0), in_frame: bool = False,
              deadline_ms: int = 0) -> None:
        """ABI 43 (N5.2g): the item's field outputs (each an item texture the recipe names) made from ``recipe``
        (``native/core/src/field_recipe.h``: images, a flat list of compute dispatches over ``packs`` with ``blocks``,
        outputs), by the device's job service where it has one (the recipe's input photo uploaded by the job from
        ``pixels``, RGBA8 of ``size``, held and not copied as a texture's) or in the frame over the input's front; past
        ``deadline_ms`` (0: none) the job
        gives way to the in-frame form. The outputs commit with the item's other textures; remove them by name
        (:meth:`remove_texture`). ValueError for a refused recipe."""
        self._module.composite_mode_field(self._handle(), json.dumps(dict(recipe)), [bytes(p) for p in packs],
                                          [bytes(b) for b in blocks], None if pixels is None else bytes(pixels),
                                          (int(size[0]), int(size[1])), bool(in_frame), int(deadline_ms))

    def on_textures_ready(self, callback: Callable[[list[str]], None] | None) -> None:
        """ABI 43: the owner's ready edge: ``callback`` is called on the GUI thread with the textures a record committed
        (their new images drawn from it on), once per committing record (a transition starts on it). None removes it."""
        self._module.composite_mode_on_ready(self._handle(), callback)

    def on_state_lost(self, callback: Callable[[list[str]], None] | None) -> None:
        """N3.3 (D16 choice I): the owner's lost-state edge: ``callback`` is called on the GUI thread, once, with the
        storage buffers and images a content made again found gone (they are made zeroed and the compute entries
        dispatch fresh: a history restarts as at its first frame). None removes it."""
        self._state_lost = callback
        self._listen()

    def on_meshes_lost(self, callback: Callable[[list[str]], None] | None) -> None:
        """N5.2c (playbook checklist 13): the owner's lost-mesh edge: ``callback`` is called on the GUI thread, once per
        loss, with the meshes a content made again has nothing to upload from; the owner sends them again
        (:meth:`mesh`) and the drawing goes on. None removes it."""
        self._meshes_lost = callback
        self._listen()

    def image_size(self, name: str, size: tuple[int, ...]) -> None:
        """N3.3: a storage image's size ``(w, h)`` or ``(w, h, d)`` with no new program (Waveform's fog grid follows its
        surface); the image is made again, zeroed, at the next record. ValueError for an image the program does not
        declare or a size outside its bounds."""
        self._module.composite_mode_image_size(self._handle(), str(name), tuple(int(v) for v in size))

    def read_storage(self) -> None:
        """N3.3, harness only: every storage buffer and image read back at the next record (which dispatches nothing)."""
        self._module.composite_mode_storage_read(self._handle())

    def storage_data(self) -> list[dict] | None:
        """N3.3, harness only: the last storage readback once complete (None before), each ``{"name", "kind", "format",
        "size", "data"}``: a buffer's bytes, or an image's texels as stored (rows top first, slices in order)."""
        return self._module.composite_mode_storage_data(self._handle())

    def capture_storage(self) -> None:
        """N3.9 (ABI 58), a display move's source: every storage buffer captured at the next record (its own slot, never
        the harness readback's); asynchronous on Vulkan, read when its batch runs on OpenGL."""
        self._module.composite_mode_storage_capture(self._handle())

    def storage_capture_state(self) -> str:
        """N3.9: the capture's state: ``"none"`` (none asked, carried away, or no storage held), ``"pending"`` or
        ``"landed"``."""
        return str(self._module.composite_mode_storage_capture_state(self._handle()))

    def carry_storage_from(self, source: "NativeMode | None") -> int:
        """N3.9, a display move's target: ``source``'s landed capture becomes this item's seed, put over its buffers of
        the same name and size at its next storage sync before any pass, their compute entries keeping it; the bytes
        stay in the core. None (or nothing landed) withdraws a seed. Returns the buffers handed over."""
        handle = None if source is None else source._handle()
        return int(self._module.composite_mode_storage_carry(handle, self._handle()))

    def remove_texture(self, name: str) -> None:
        """The texture goes; the render thread releases it at the next record (KeyError: no such texture)."""
        self._module.composite_mode_texture_remove(self._handle(), str(name))

    def mesh(self, name: str, vertices: bytes, layout: RecordLayout, *, instances: bytes | None = None,
             instance_layout: RecordLayout | None = None, storage: bool = False, weld: bool = False) -> None:
        """N3.2 (D15 point 2): the item's mesh ``name``: interleaved f32 ``vertices`` of ``layout`` and optionally an
        instance stream; copied once into the core and uploaded once at the next record, never again at rest. Refused
        (ValueError) for a bad name (or ``quad``, the built-in), layout or byte count, or too many meshes. N3.3:
        ``storage`` also lets a compute entry read the vertices (D3's geometry, once per revision). ABI 82: ``weld``
        keeps each different vertex once and draws the triangles by their places, in the order sent: the same picture,
        a shared corner worked on once or twice instead of once a triangle. For a mesh whose triangles share corners;
        not with ``storage``, indirect commands, batches or a shader reading its vertex index."""
        declaration: dict[str, Any] = {"vertices": layout.declaration()}
        if (instances is None) != (instance_layout is None):
            raise ValueError("a mesh's instance stream comes with its layout")
        if instance_layout is not None:
            declaration["instances"] = instance_layout.declaration()
        if storage:
            declaration["storage"] = True
        if weld:
            declaration["weld"] = True
        self._module.composite_mode_mesh(self._handle(), str(name), json.dumps(declaration), bytes(vertices),
                                         None if instances is None else bytes(instances))

    def remove_mesh(self, name: str) -> None:
        """N3.2: the mesh goes; the render thread releases it at the next record (KeyError: no such mesh)."""
        self._module.composite_mode_mesh_remove(self._handle(), str(name))

    def target_size(self, name: str, size: tuple[int, int]) -> None:
        """N3.1: an explicit-size scene target's size (Bubble's ambient target follows its card) with no new program;
        the core's allocation follows at the next record, until the next :meth:`program`, whose declarations size its
        targets again (``state()["target_sizes"]`` holds the sizes set since the program). ValueError for a target the
        program does not declare with an explicit size."""
        self._module.composite_mode_target_size(self._handle(), str(name), (int(size[0]), int(size[1])))

    def read_targets(self) -> None:
        """N3.1, harness: a readback of every scene target's readable texture at the next record."""
        self._module.composite_mode_target_read(self._handle())

    def diagnostic_warm_all(self, enabled: bool) -> None:
        """Set this mode's diagnostic preparation policy (default off; retained only for its source's lifetime).

        ABI 57: queued pipelines complete and newly consumed texture/field generations use their canonical in-frame
        preparation in the next existing record, which may draw immediately. Bytes and explicit upload flags remain
        intact. This requests no frame, target-texture readback or material advancement; existing jobs keep their
        lifecycle. Call before playback; disabling restores ordinary scheduling for later new resources and warm work.
        ``state()['diagnostic_warm_all']`` reports the selected policy.
        """
        self._module.composite_mode_diagnostic_warm_all(self._handle(), bool(enabled))

    def target_pixels(self) -> list[dict] | None:
        """N3.1, harness: the last readback once complete (None before), each ``{"name", "size", "content", "format",
        "samples", "level", "data"}``, rows top first on every backend; the content sits at rows ``[H-h, H)``, columns
        ``[0, w)``. At nonzero mip levels, ``content`` is the base normalized rectangle projected into that level,
        rounded outward to texels. It describes nominal coverage; filtering may blend beyond that rectangle."""
        return self._module.composite_mode_target_pixels(self._handle())

    def update(self) -> None:
        self._module.composite_update(self._handle())

    def drop_retained_frame(self) -> None:
        self._module.composite_mode_drop(self._handle())

    def head(self) -> dict | None:
        return self._module.composite_mode_head(self._handle())

    def state(self) -> dict:
        return json.loads(self._module.composite_mode_state(self._handle()))


def mode_blocks(module: ModuleType, schema: Any, passes: Sequence[ModePass], settings: Mapping[str, Any],
                record: bytes, card: Mapping[str, Any] | None, target: tuple[int, int], *,
                streams: Sequence[ModeStream] = (),
                correction: Sequence[float] | None = None) -> tuple[list[bytes], dict]:
    """Each pass's block bytes the core uploads for ``record`` under ``card`` into a ``target`` of these pixels
    (GPU-free), and the facts (each pass's members by source, the program's reflected blocks, the schema as the core
    holds it). ValueError with the reason when refused. N3.2: the program's ``streams``, and ``correction`` (16 floats,
    column-major): a target's clip correction of a vertex stage's ``uMatrix`` (None: none)."""
    table = schema if isinstance(schema, Mapping) else schema_table_entry(schema)
    declared, packs = program_json(passes, (), streams)
    arguments = [json.dumps(dict(table)), declared, packs, _settings(settings), bytes(record),
                 None if card is None else _card(card), (int(target[0]), int(target[1]))]
    if correction is not None:
        arguments.append([float(v) for v in correction])
    blocks, facts = module.mode_blocks(*arguments)
    return [bytes(block) for block in blocks], json.loads(facts)


__all__ = ["BLEND_FACTORS", "BLEND_OPS", "BUILTIN_QUAD_MESH", "BlendState", "COMPUTE_RESOURCES", "CULL_MODES",
           "CapturePass", "ComputeBinding", "ComputePass", "DEPTH_TESTS", "EnvironmentStep", "GLOW_FORMS",
           "COMPUTE_TRIGGERS", "MAX_ENVIRONMENT_SIDE", "MAX_ENVIRONMENT_STEPS", "PASS_VIEWPORTS", "MAX_COMPUTE_BINDINGS", "MAX_STORAGE_BUFFERS",
           "MAX_STORAGE_IMAGES", "STORAGE_ACCESS", "STORAGE_IMAGE_FORMATS", "StorageBuffer", "StorageImage",
           "MAX_BATCHES", "MAX_MESH_ATTRIBUTES", "MAX_PASSES", "MAX_PASS_INPUTS", "MAX_TARGETS", "MAX_TARGET_COLOUR",
           "MAX_TARGET_SAMPLES", "MAX_UNREAD", "MODE_CARD_KEYS", "MODE_CORE_MEMBERS",
           "MeshAttribute", "MeshShader", "ModePass", "ModeStream", "ModeTarget", "NativeMode", "PASS_BLENDS", "PassGeometry",
           "PassOutput", "PassSampler", "RecordLayout", "STREAM_KINDS", "TOPOLOGIES",
           "SAMPLER_COMPARES", "SAMPLER_FILTERS", "SAMPLER_MIPS", "SAMPLER_WRAPS", "TARGET_FORMATS", "TARGET_RESOLVES", "TargetAttachment", "UpscaleStep", "mode_blocks",
           "mode_card", "program_json", "schema_table_entry"]
