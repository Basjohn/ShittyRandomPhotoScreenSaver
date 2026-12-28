# Rendering primitives and shared services (catalogue)

The catalogue of what can be built on: what each primitive is for, who uses it and what one must know. [Scene3D
Resources](Scene3D_Resources.md) keeps the resource detail (allocation, limits, what binds a pass); the rules of a
native part, and the traps and proof of each, are the [Native Port Playbook](../Guides/Native_Port_Playbook.md).
"Lessons" means [3D foundation lessons](Transitions.md#3d-foundation-lessons-binding) and [What binds a pass and its
resources](Scene3D_Resources.md#what-binds-a-pass-and-its-resources); "Decisions" means [Native Core P3
Decisions](../Future_Work/Native_Core_P3_Decisions.md); "item 8b" is the closed native-core item of the plan, whose open
parts are in [NativeCore](../Tasks/NativeCore.md) and the [design sheets](../Tasks/Design/README.md). Anything not
checked against code or a document is marked **unverified**. Operator-authored presets are not catalogued.

## 1. What counts as a primitive, and the rules that bind them

A **primitive** here is a reusable GPU building block or service that has its own proof harness (an off-screen scene,
a test with a CPU mirror, or a lab) and that more than one mode or transition can take, or could. A **mode's own
code** is what a single Visualizer mode or transition draws with its own shaders and state: its program sources
(`rendering/gl_programs/<mode>_program.py`), its renderer (`rendering/quick/visualizer/implementations/`,
`rendering/quick/transitions/implementations/`) and anything in `scene3d/` that only one mode imports. The
borderline cases are listed in section 3, entry E26.

Rules (owned here; item 8b's standing rules link to them):

1. **Proved on its own off-screen harness** (item 8b, standing rules): GPU time median and p90, lazy creation, no work
   when dormant, clean retirement. A primitive never becomes a second renderer, clock or camera. Read the Lessons before
   a 3D slice and append after it.
2. **High potential is built without a consumer; low potential only when a consumer is admitted** (item 8b, standing
   rules; operator, 12 Nov: "High potential primitives should be built regardless, low potential only when a consumer.
   We can always improve."). The lead classifies and writes the class at each item. The class is given below where the
   plan gives it; where it gives none the entry says "no class stated".
3. **New work is native and Vulkan only** ([native core first](../Guardrails.md#non-negotiable-boundaries)): a new mode
   is its logical tick in the engine worker, its shader and compute packs and its spec, with no C++ and no build round
   while it is iterated. Whatever is grown, scattered, placed or moved is a compute entry from the start, never a Python
   loop to port later. Hand-written C++ for a mode's tick is admitted only after its goals are met and a measurement
   shows the hot path; a new GPU technique is a primitive, built and proved once in C++ (lead, 14 Nov). A new
   experimental mode stands on this shared substrate from its first day: it may be default-off and private in behaviour,
   never a GPU engine of its own.
4. **The principal artistic delivery is an optional real visualizer integration, not a mandatory
   standalone showcase WebP** (operator, 23 Nov). The primitive's own independent harness, median/p90 GPU
   cost, validation, resource/dormancy and retirement evidence remain absolute. When an existing accepted
   mode is suitable, integrate the primitive as a separately enabled and meaningfully MUSIC-REACTIVE
   feature with full canonical Studio appearance and response controls, then author a **new mutable
   demonstration preset** through the real Studio save path ([which ones](../Tasks/Design/ProofPresets.md), [what each
   must meet](#approved-demonstrations-admission-contract-and-art-direction)). A standalone WebP is optional
   *supplementary human-viewable* evidence; it proves neither music response nor production admission.
   **NEVER TEST AGAINST A PRESET:** no shipped/operator-authored preset may be read, loaded, pinned,
   hashed, compared, snapshot-tested or treated as a schema/parity/artistic oracle in automated tests.
   Use entirely synthetic, test-owned configuration and ephemeral preset-shaped files for schema/IO
   cases. Actual presets are demonstration art with no frozen values, slot numbers or test fixtures.
   This applies equally to brand-new demonstration presets.
5. **Dormancy at rest**: nothing allocates before a consumer warms it, nothing costs per frame at rest, everything is
   released with the run or at retirement (`Scene3D_Resources.md`). Diagnostic instrumentation is opt-in (memory: no
   recurring work at rest).
6. **The ports are done:** the Python renderers and their OpenGL parity gates are gone; a change is proved as
   [Visualizer Proofs](../Guides/Visualizer_Proofs.md) says.
7. **Everything new here is Vulkan only** ([Vulkan first](../Guardrails.md#non-negotiable-boundaries); operator, 17
   Dec). A new feature on an older mode is off on OpenGL, and that mode's original look stays intact there.
8. **Ids**: the old `S3D-n` ids map to N-ids as in section 5's table (item 8b, standing rules).

### What keeps a primitive cheap and rich

From the [waste audit](../Historical_Work/Vulkan_Waste_Audit.md) of 21 Dec 2026: ten takes at native 4K, two samples, on
an RTX 4090 near 2,700 MHz. A whole mode costs 1.7 to 4.1 ms there. Read it before a primitive's sheet is written.

**What things cost**

| Work | Cost a frame |
| --- | --- |
| A full-screen copy or clear, a composite, the whole bloom chain | 0.03-0.09 ms each |
| One more render run on the two-sample scene | about 0.10 ms, nearly all of it the images it merges for a reader (0.05 each) |
| A full-screen resolve read per sample (any glass or ribbon over the scene) | 0.15-0.21 ms, whatever the glass covers |
| Half-resolution light shafts shaded in 2x2 blocks, their two blurs included | 0.23-0.30 ms |
| 20,000-55,000 instanced sprites | 0.03-0.20 ms |
| A full-screen layer of stacked noise | 0.4-1.7 ms |
| A 64-tap blur over the whole frame | 1.1 ms |
| Traced glass over a tenth of the frame | 0.8-1.7 ms; up to 8 ms where bubbles come close |
| One 4K half-float image held | 67 MB, 134 MB at two samples |

**What looks rich for its price**, by how much of the picture it changes: soft shafts at half resolution, bloom, tens of
thousands of small additive sprites, thin bright lines, a sky drawn only where it is seen. **What costs most for what it
changes:** glass traced along several paths, noise stacked octave on octave at every pixel, a scene mirrored in full for
a faint reflection, leaves and stones of a few pixels a triangle.

**First: draw it as what it is** (operator, 26 Dec: every card that matters has mesh shaders, and avoiding them went
against their orders). A thing with edges, steps, overhangs or pieces that stand in one another is a body: it is drawn
as geometry, dense or many of them by [mesh shaders](../Tasks/Design/N6_7_Mesh.md), and the brief of a new shape names
the primitive that draws it before the first round. A height map holds one height a place, so it is for soft ground
alone. The ice ceiling went eight rounds on one and came out as folded rock beside lumps that were bodies and read as
ice.

**Rules**

1. **An empty effect costs nothing.** Its switch says "something is drawn this frame", never "the feature is on" or "a
   bubble exists". Extruded Bubble's near blur ran empty for more than half of a 12 s take, at 1.1 ms a frame. The core
   does not open a run whose passes all draw nothing, but only what a pass declares can tell it: a count of 0, or
   `when`.
2. **Bound a full-screen step to the pixels it changes**: tiles that hold something, a rectangle round the shapes, the
   depth test. A step that reads and rewrites the frame for a twelfth of it pays for all of it. The near blur's list of
   lit tiles (`defocus_tiles.comp`) is the pattern to copy for a fog, frost or heat layer.
3. **The background is drawn last**, at the far plane under the depth test, by a shader that writes no depth. Waveform's
   sky after its floor saved 8 %, Neon Lake's after its land up to a third.
4. **One look a pixel.** A blend between two looks shades both over its whole range. Ember Drift's glass was nine tenths
   one look, and the other tenth cost it 1.1-5.5 ms. Make it a choice, or keep the blend to a narrow band.
5. **Bake what does not move.** Relief, grain, a mirrored sky or a shoreline goes into a tile or map made when its key
   changes (a compute entry's `trigger`, a target's `persistent` key), read at a pixel for a few fetches. Per-pixel
   noise is for what must move.
6. **Soft things are drawn small.** Shafts, fog and glows at half resolution or less; `shading_rate` on broad smooth
   surfaces (it took two fifths off Extruded Bubble's water and three quarters off its shafts). Edges, lines and
   highlights stay at full rate.
7. **Triangles are several pixels across, and drawn front to back.** The card shades four pixels at a time, so a
   two-pixel triangle pays double. Choose the mesh's spacing for that before the look is judged: thinning it later
   changes the picture (Kelp's rock). Send a mesh whose triangles share corners with `weld`. Before a corner is worked
   out, ask whether anything there could be in view, at any height and from this frame's camera, which users orbit by
   hand and by Auto Rotate (Neon Lake's `basinUnseen`: eleven of twelve triangles stand out of view).
8. **Declare only what is read**: mip levels, extra attachments. Each is an image of the frame's size and a pass that
   fills it. A capture's depth and a run's merged samples are made by themselves for the pass that names them, and a
   prefilter step takes the `deepest` level its cube is read at.
9. **Few passes.** A pass costs a few microseconds before its first pixel. Forty-eight tiny ones for a reflection cube
   cost 0.28 ms for 131,000 pixels in all.
10. **Reflections and transparency share the scene's.** Read the frame behind, the probe or the light grid that is
    already there. A second mirrored scene, or another transparent layer, is a run and a resolve more. A bent or
    mirrored
   view leaves the frame: read the frame's own edge light there (Extruded Bubble's `frame_edge`, a 72 x 22 image made
   once a frame), never the pixel straight behind, which draws a cut.
    Transparency covers the glow behind it too: added alone, its bloom shines through (Extruded Bubble's `_glow_files`).
11. **Keep the frame record small.** Each field a pass reads is copied into its block every frame. That is cheap (16 us
    for Extruded Bubble's 164) because names are settled when the program is built: never look one up in a frame.

12. **Two passes never land on the same depth by themselves.** A driver works one sum out differently in two pipelines,
    even from one vertex stage, so a pass that must meet another's depth fails in specks and holes, on this card or on
    the next one (Neon Lake's land, Kelp's leaves, 21 Dec). Set the first pass behind by more than that differs, with a
    stage of its own (`PREPASS_BEHIND`), and test the second with less-or-equal. Depth first pays only where what it
    hides is dear to shade: it saved Neon Lake's surface and its sky, and nothing for Kelp's leaves.

**The check, before the first look goes to the operator:** `tools/visualizer_replay/native_pass_waste.py` on a take with
the primitive on. Every new pass states its milliseconds beside the share of the picture it changes, at a quiet and at a
busy input. A pass that shades more than twice what it keeps, or runs with nothing to show, is fixed or explained in the
sheet.

## 2. When primitive work happens

`Current_Plan.md` schedules it. New primitives are
[deferred](../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026) after the ice; corrections of what stands
go on. A primitive's capability is brought up in its own native harness before any artistic integration, and no mode is
its foundation. The native core provides host, composite, targets, mesh and buffer, compute and post stages
([its services](../../native/core/README.md)); each consumer proves its own parity, lifecycle and measured cost.

## 3. Existing primitives

The native core draws whatever is built of these; each entry's status says what is not. A module under `rendering/` or
`core/` holds the shader texts, layouts and values the core's packs are baked from. A module under `tools/gl_reference/`
is the OpenGL reference the labs, checks and tests draw with; the product loads none of it
(`tests/test_product_imports_no_pyopengl.py`).

Every entry: module; what it does; consumers (modes and transitions by display name, never by preset); harness or test;
native-ladder id and potential class; notes. All are lazy and released with their run or mode. Constructing one costs
nothing; the first use allocates.

<a id="e1"></a>
### E1. Scene frame and item quad
`rendering/quick/scene3d/frame.py` (pure, no GL). The frame protocol a render node supplies (viewport, logical size,
Qt's item matrix, unit quad), `item_pixel_rect` and the quarter-turn orientation helpers
(`orient_visualizer_scene_frame`, `scene_output_frame`). The item-quad vertex stage is
`rendering/gl_programs/item_quad.py` (`item_quad_vertex_source(block)`, `item_quad_program`; each program declares the
quad's values in its own pass block). Consumers: nearly every transition and Visualizer scene
(`transitions/fullscreen_pass.py`, `visualizer/framed_view.py`, Beam, Blinds, Cube Turn, Disintegrate, Edge Bloom,
Capillary Bloom, Chromatic Shear, Liquid Lens, Oscilloscope, Neon Lake, Extruded Bubble, Extruded Spectrum, Sphere,
Waveform Ribbon, Page Curl, Surface Tension, VHS, Volumetric Dissolve and others). Tests:
`test_scene3d_item_pixel_rect.py`, `test_scene3d_content_orientation.py`. Native: replaced by D5.2's texture-node
composite and N3.7's orientation contract (N3.7's box). Notes: the item quad keeps "the bottom-up convention the
transition fragments were authored in" (`gl_programs/item_quad.py`); the N0.3 rule 2 (core targets top-left, Y down)
puts one flip at the substrate boundary (Decisions). Native status: built for the composite (D5.2, N2.4); the
orientation contract N3.7 is open. Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e1).

<a id="e2"></a>
### E2. Program, mesh and image-binding resources
`rendering/quick/scene3d/resources.py` (the image underlay's program, `pack_floats`) and, for the reference,
`tools/gl_reference/resources.py` (`MeshResources`, `warm_programs`, `bind_frame`, `ProgramUnavailable`). A mode or
transition gives its meshes as bytes and attribute names; the core uploads each once and owns it. Consumers: every
scene. Test: `test_scene3d_resources.py`. Native: N3.2 (D15, `native/core/src/mesh_buffers.*`: meshes as program data
uploaded once and content-owned, instance, storage and indirect streams from record `f32` fields, every block in one
arena at dynamic offsets, a pass's own vertex stage with per-record front face, instanced quads in place of point
sprites, indirect and batched draws; `mesh_buffer_check.py`) and N3.6 (lifetime, warm-up). Native status: built (D15,
N3.2). Port rules and proof:
[playbook](../Guides/Native_Port_Playbook.md#pb-e2).

<a id="e3"></a>
### E3. Scene target (colour, depth, post-process attachments)
`native/core/src/scene_targets.*` (targets as program data, sampled D32F depth, the capture step, several attachments
with their own blends, one owner of the sample request, `scene3d.scene_samples`) and `post_stages.*` (the transparency
target and its per-sample resolve, the composite step with the HDR tone map and dither); the reference is
`tools/gl_reference/target.py` (`SceneTarget`). A multisampled colour and depth target for any pixel rect, composited
back through the item quad. Opt-in: velocity (motion blur), an overlay with emission for bloom, a mid-scene background
capture, weighted-blended transparency, HDR with an ACES tone map, a shaft source. Consumers: Blinds, Block Spins,
Crumble, Cube Turn, Depth Cascade, Disintegrate, Exploding Tiles, Glass Shatter, Jigsaw, Membrane, Page Curl, Pixel
Accretion, Volumetric Dissolve (transitions); Bubble (its ambient target, held at the smallest bucket while the ambience
is off), Oscilloscope, Neon Lake, Extruded Bubble, Extruded Spectrum, Sphere, Waveform Ribbon, Concrete Rain (modes).
Tests: `scene_target_check.py`, `post_stage_check.py`; `test_scene3d_target.py`, `test_scene3d_dsa_targets.py`. Native:
N3.1 (D14), N3.4 (D17). Notes: allocation rounds to 64 px; no `glBlitFramebuffer` resolves (about 0.5 ms at 1440p;
Lessons); per-sample reads (`sampler2DMS`, `gl_SampleID`) are the N1.8 resolve-first set; QRhi's own depth resolve is
wrong on both backends, so the core's nearest pass reads every sample, and `texelFetch` on a multisampled D32F works on
both (D14 point 10); the velocity is one RGBA16F attachment (its .xy; two R16F ones cost 0.42 ms a 4K frame at four
samples); Waveform's 4 samples and the Oscilloscope's 1 are declared fixed requests of `scene3d.scene_samples` (D14
point 7); a 1-sample multisampled renderbuffer does not rasterise like a direct draw (Lessons). Native status: targets
are built (D14, N3.1); OIT, bloom and HDR are built and audited (N3.4, D17). The remaining defocus investigation is
non-blocking; consumer-specific proof remains required. Port rules and proof:
[playbook](../Guides/Native_Port_Playbook.md#pb-e3).

<a id="e4"></a>
### E4. Bloom chain
The core's bloom step (`native/core/src/post_stages.*`: four RGBA16F textures, one a level, its 13-tap and tent shaders
held to the reference by `tests/test_native_post_stages.py`, its source sampled linear and clamped); the reference is
`tools/gl_reference/post.py` (`BloomChain`). Four halvings of emitted light then tent upsamples, about a third of a
full-screen pass; only emitted light glows (alpha in a scene with bloom, or an overlay's emission image). Consumers:
every bloom-enabled consumer in E3. `rendering/quick/scene3d/post.py` holds the full-screen vertex stage the passes
over a whole target share. Native: N3.4. Notes: photographs write 0
investigation non-blocking, with consumer-specific proof required. Port rules and proof:
[playbook](../Guides/Native_Port_Playbook.md#pb-e4).

<a id="e5"></a>
### E5. Motion blur (velocity plus tile max)
`rendering/quick/scene3d/motion.py` (the texts, `motion_blur_tile`; reference `tools/gl_reference/motion.py`). Analytic
screen velocity over a shutter, a compute tile max (one workgroup per K x K tile, K = target height / 40) and a bounded
3 x 3 neighbourhood gather; Off compiles and dispatches nothing. Consumers: Block Spins, Crumble, Exploding Tiles, Glass
Shatter, Pixel Accretion. Tests: `test_scene3d_compute.py`, `test_scene3d_target.py`. Native: **N4.i** ("five
transitions", N4.i's box), N5.2d. Notes: a target needing tiles over about 10,000 px high is a loud error. Native
status: built (N5.2d). Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e5).

<a id="e6"></a>
### E6. Motion trails
`rendering/quick/scene3d/trails.py` (the edge pass's text, `trail_line`). Ghost silhouettes at earlier moments,
edge filtered into fading light lines laid under the pieces. Consumers: Block Spins, Crumble, Exploding Tiles, Glass
Shatter, Pixel Accretion. Test: `test_scene3d_trails.py`. Native: **N4.i**. Notes: a ghost decides from its own motion
whether to draw (Lessons). Native status: built (N5.2d). Port rules and proof:
[playbook](../Guides/Native_Port_Playbook.md#pb-e5).

<a id="e7"></a>
### E7. Photo and backdrop environments
`rendering/quick/scene3d/environment.py` (`environment_size`, `BACKDROP_BLEND_S`). A mipmapped copy of a photograph,
one a run, for blurred reflections via `sceneEnvironment` at `sceneReflectionUv`; for a Visualizer the displayed
photograph, once per image change, crossfaded (`rendering.native.extruded_spectrum_values.Reflection`). Consumers:
Blinds, Block Spins, Cube Turn, Depth Cascade, Exploding Tiles, Glass Shatter, Jigsaw, Membrane, Page Curl, Volumetric
Dissolve; Extruded Spectrum, Sphere. Native: **N4.j**; N5.2c, N5.3.
Notes: look up a reflection by the reflected ray, never by screen position (Lessons).
Native status: built for the transitions, Extruded Spectrum and Sphere (N5.2f, N5.3).

<a id="e8"></a>
### E8. Stream ring (persistently mapped)
`tools/gl_reference/stream.py` (`StreamRing`), reference only: one immutable persistently mapped, fenced buffer. The
core has none: one of D5.3's services, built **only if** it beats QRhi's dynamic buffers by 0.05 ms at the product's
ring sizes, and every QRhi route from 4 KiB to 288 KiB is within that of the pair's floor (D5.3's row has the figures;
the core's streams are QRhi `Dynamic` and `Static` buffers, D15 point 4). Test: `test_scene3d_stream.py`. Notes: a new
transport earns its place by removed calls, not by being modern; never rewrite bytes a submitted draw may still read.
Native status: measured and not built (D15 point 7). Port rules and proof:
[playbook](../Guides/Native_Port_Playbook.md#pb-e8).

<a id="e9"></a>
### E9. Uniform blocks, pass blocks and layouts
`tools/gl_reference/uniforms.py` (`UniformBlock`, `PassBlocks`, `SCENE3D_UNIFORM_BINDING = 15`) with the pure
layouts in `rendering/gl_programs/scene3d.py` (`Scene3DBlockLayout` per Decisions, `Scene3DStorageLayout`).
std140 and std430 declarations plus packers (and numpy dtypes). Consumers: Spectrum, Sphere (the shared
`SphereFrameBlock`), Disintegrate, Exploding Tiles, Volumetric Dissolve, and every program converted in N1.6. Tests:
`test_scene3d_uniforms.py`, `test_scene3d_stream.py`, `tools/conventions_identity.py`. Native: the Python packer is the
oracle the C++ packer is first tested against (Decisions); N1.2 and N1.3, N1.6. Notes: block bindings 16
(compute), 17 (conventions), 18 (pass block) are reserved, 15 is the per-frame uniform block (section 7). Native status:
built as the block arena (D15 point 3). Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e9).

<a id="e10"></a>
### E10. Compute seam and blend scopes
`tools/gl_reference/compute.py` (`dispatch(groups, barriers)`, `bound_image`, `DispatchBlocks`,
`COMPUTE_BLOCK_BINDING = 16`) and `tools/gl_reference/passes.py` (`blend_scope`). The reference's seam; no queue,
scheduler, worker, readback or polling. Tests: `test_scene3d_compute.py`. Native: **N3.3** (D16,
`native/core/src/compute_passes.*`, ABI 19: compute entries in a program's pass list, each its own QRhi compute pass
under a `frame` or record-field trigger; storage buffers and 2D/3D images shared with draws; barriers from the bindings'
declared access, checked against `qsb`'s reflection; no product readback but D4's pair self-check) and D9 where a job is
admitted. Notes: compute earns a stage only where it removes passes, targets or calls (Lessons); storage-image formats
are the shipped backends' (SPIR-V, GLSL 430, HLSL 5.0, MSL 1.2: a scalar half-float image is `r16f`). Native status:
built (D16, N3.3, ABI 19). Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e10).

<a id="e11"></a>
### E11. Compacted populations
`rendering/quick/scene3d/population.py` (the three texts; `NativeScenePopulation` in
`rendering/quick/transitions/native_scene.py` runs them). Three dispatches (count, scan, scatter) and one indirect draw;
no readback; slots follow id order (prefix sum, not atomic append), so blending order is stable; fixed capacity, five
immutable buffers. Consumers: **Disintegrate and Volumetric Dissolve only**. Test: `test_scene3d_population.py` (exact
against a CPU reference from 1 to 300,000 members). Native: built (N4.c), and both transitions draw through it on QRhi's
own `drawIndirect` (Qt 6.12); [what its harness still misses](../Tasks/Design/N4_Ports.md); "draw the maximum, cull in
the vertex shader" only for a backend without `QRhi::DrawIndirect`; the harness runs at one million sprites (Decisions
D8 row 7). Notes: measured against per-vertex evaluation, compaction saved 29 to 49 percent GPU at a fixed cost of about
0.1 ms CPU submit; compact only when the pool is large (`Scene3D_Resources.md`, "Compacted GPU populations"); a
population's state is one `vec4` . Native status: built (N4.c, ABI 41: indirect draw on QRhi's `drawIndirect`,
`compute_pass_check.py --rounds indirect`). Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e11).

<a id="e12"></a>
### E12. Ribbon, strip and event sparks
`tools/gl_reference/ribbon.py` (`RibbonPrimitive`, `ribbon_grade`), `ribbon_bursts.py` (`RibbonBurstRenderer`), with
`core/ribbon_geometry.py`, `core/ribbon_frames.py`, `core/ribbon_packet.py` (a sample's bounds, camera-facing
width, the packet) and the GLSL in `rendering/gl_programs/ribbon.py`. An oriented SSBO
strip with a body pass (inside `transparent_writes`) and a light pass (inside `emission_writes`), strays, cohorts and
sparks. Consumer: Waveform Ribbon (through `tools/gl_reference/waveform.py`). Tests: `test_ribbon_gpu.py`,
`test_ribbon_material.py`, `test_ribbon_bursts.py`, `test_ribbon_continuation*.py`. Native: **N4.b** (S3D-1; N4.b's
box), ported with Waveform Ribbon (N5.4). No class stated. Notes: history carried shape needs band-limiting and
monotone-cubic knot interpolation (Lessons); thin emissive sheets scale light by path length and widen
sub-pixel stretches; clamp interpolants before `exp`; hash per-object constants only
through `flat` varyings. Path reference: `Docs/Reference/Ribbon_Path.md`. Native status: built as
program data in Waveform Ribbon's port (N5.4), with no stage of its own. Port rules and proof:
[playbook](../Guides/Native_Port_Playbook.md#pb-e12).

<a id="e13"></a>
### E13. Planar reflection and rough receivers
`tools/gl_reference/reflection.py` (`PlanarReflection`) with `rendering/gl_programs/reflection.py` (`mirror_view`, the
receiver's declarations). One lazily allocated mipmapped RGBA16F target and depth renderbuffer; the receiver samples it
itself (Waveform's floor with its own column taps); emitters opt in to contact hardening by writing luminance times
world height into alpha. Consumer: Waveform Ribbon (floor). Test: `test_scene3d_reflection.py`. Native:
[N4.d](../Tasks/Design/N4_d_Receivers.md), planar reflections, rough receivers and wet ground. Notes: the primitive does
**not** yet clip geometry crossing the plane; what makes a wet floor read is in `Scene3D_Resources.md`. Neon Lake's
water reflection is analytic in its own basin shader and needs none of this. Native status: partly built: wet ground
with puddles for Waveform's floor (`rendering/gl_programs/wet_ground.py`), the planar reflection as program data for
Waveform's floor (N5.4, ABI 33), and a mirror image of its cloth (21 Dec:
`rendering/gl_programs/waveform_cloth_mirror.py`, dark things as well as light); clipping, resize and the failure paths
are not proved (N4.d). Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e13).

<a id="e14"></a>
### E14. Scene probe
`tools/gl_reference/probe.py` (`SceneProbe`). One RGBA16F cube with a full mip chain, rendered in six faces and
pre-filtered over a Gaussian cone (32 taps, across face edges); GLSL `sceneProbe(probe, direction, blur, levels)`.
Consumer: Extruded Bubble. Test: `test_scene3d_probe.py`. Native: **N4.d** ("the scene probe (Extruded Bubble)");
the core draws six faces a level (Decisions D5.6 row 18; a layered draw is experimental in QRhi).
Native status: built (N5.6 box 1, ABI 42). Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e13).

<a id="e15"></a>
### E15. Fog volume and fog march
`tools/gl_reference/fog_volume.py` (`FogVolume`, `FogMarch`) with `rendering/gl_programs/fog_volume.py` and `mist.py`.
`FogVolume`: a camera's coarse froxel grid evaluated from a consumer's `fogMedium` compute source into an RGBA16F 3D
texture (plus an R16F steady share) that the mist functions sample. `FogMarch`: a reduced-resolution detail march that
erodes the non-steady coverage with a baked 3D noise. Consumers: `FogVolume`: Waveform Ribbon; **`FogMarch` has no
production consumer** (only `tests/test_scene3d_fog_volume.py` uses it), as the plan says (N4.f2's box). Test:
`test_scene3d_fog_volume.py`. Native: **N4.f1** (the fog volume port, before N5.4) and **N4.f2** (reduced-resolution
volumes and mixed-resolution soft layers, "after N5.6, before Expanded Visualizer M6"; N4.f1 and N4.f2's boxes) and the
base of **N6.3**. Notes: the march is too costly at full size (`Scene3D_Resources.md`, with what makes mist read); the
steady share must never be eroded. Native status: partly built: the fog volume in Waveform (N4.f1, ABI 33 and 40) and
Extruded Bubble's shafts (N5.6); the fog march and N4.f2 not built. Port rules and proof:
[playbook](../Guides/Native_Port_Playbook.md#pb-e15).

<a id="e16"></a>
### E16. Edge field
`rendering/quick/scene3d/edge_field.py` (the texts; `edge_field_recipe` in `native_fields.py` runs them). Per run and
photograph: luma copy, binomial blurs, Sobel ridges with non-maximum suppression, jump flooding, resolve; a
distance-and-strength field; seven dispatches plus one per flood step; six textures at 768 px on the longer side (about
14.6 MiB at 16:9). Consumer: Edge Bloom only (`edge_bloom.py`). Test: `test_qtquick_edge_bloom.py`. Native: **N4.g**
(Edge Bloom and Capillary Bloom only), N5.2g, and the heavy job of D9's proof (the 4K build is 20 to 31 ms on Qt's queue
in the frame, 0 late frames as a job; Decisions). No class stated. Notes: seeded differently it could serve organic
fills. Native status: built (N5.2g): a field recipe the core runs as an async job on Vulkan and in the frame on OpenGL
(`native_fields.py` `edge_field_recipe`; playbook [E16 and E17](../Guides/Native_Port_Playbook.md#pb-e16)).

<a id="e17"></a>
### E17. Propagation field
`rendering/quick/scene3d/propagation_field.py` (the texts; `propagation_recipe` in `native_fields.py`
runs them; the CPU mirror is in the test). Cheapest cost-weighted
arrival from a few sources over a consumer's `propagationCost`; 192 ping-pong relaxation passes on a 16-neighbour
stencil and a reduction; four R32F textures, three at 256 px. Consumer: Capillary Bloom only. Test:
`test_propagation_field.py`. Native: **N4.g**, N5.2g (the first transition preparation run as an async job, D9
consumer class a, N5.2g's box). No class stated. Notes: fingering needs the true cheapest way, a geodesic arrival map,
not a point or line average (Lessons).
Native status: built (N5.2g): the same field recipe form, two R32F item textures (the arrival and its
extent), no input picture (`native_fields.py` `propagation_recipe`; playbook
[E16 and E17](../Guides/Native_Port_Playbook.md#pb-e16)).

<a id="e18"></a>
### E18. Sphere impostors, optics and water
`rendering/gl_programs/scene3d_spheres.py`, `scene3d_optics.py`, `scene3d_water.py`, `scene3d_sky.py` (import-safe GLSL,
no resources; its CPU reference stands in `tests/_scene3d_maths.py`). Exact sphere silhouettes from one quad per
instance with true surface depth; exact Fresnel, thin film, sphere refraction and hollow-sphere light-path tracing (up
to eight paths); deep-water waves, caustics, Snell's window and medium absorption. Consumers: Extruded Bubble
(`extruded_bubble_glass_glsl.py`, `extruded_bubble_populations_glsl.py`, `extruded_bubble_scene.py`); the sky functions
by Neon Lake (`neon_celestial.py`). Whatever moves in them, and in any mode, asks a clock for a pace and never gets the
time as a float (`rendering/gl_programs/steady_clock.py`, which says what to know). What the engine's steps share with
them is in `core/steady_clock.py`, `core/sky_lattice.py` and `core/water_sun.py`, without shader text. Tests:
`test_scene3d_spheres.py`, `test_scene3d_spheres_mirrors.py`, `test_scene3d_optics_water.py`, `test_scene3d_sky.py`,
`test_scene3d_glsl_mirrors.py`. Native: **N4.g** ("sphere impostors, shared optics and underwater light (Extruded
Bubble)"). No class stated. Notes: rough transmission and dispersion were evaluated and recorded unnecessary for the
target (`Scene3D_Resources.md`); `scene3d_spheres.py` assumes OpenGL's -1..1 depth and is an open side defect (plan item
8b, N1.4's remainder); the vertex-stage variant compiles out the `fwidth` coverage overload because strict compilers
reject derivatives in a vertex shader. Native status: built with Extruded Bubble (N5.6).

<a id="e19"></a>
### E19. Defocus layer
`tools/gl_reference/defocus.py` (`DefocusLayer`). Depth of field for objects near the lens: an RGBA16F colour plus
alpha-weighted circle of confusion, a 64-tap golden-angle gather (light conserved) and an optional highlight split into
instanced discs. Consumer: Extruded Bubble. Test: `test_scene3d_defocus.py`. Native: N3.4 ("the defocus layer": a mipped
target and a defocus step, mips by QRhi's `generateMips`, every level equal to Python's on OpenGL, the read level capped
where levels come from odd sizes; D17) and N5.6. No class stated. Notes: the EB abyss near defocus measured 3.3 ms of
its GPU budget (largely the near shells drawn into the layer; `Scene3D_Resources.md`); masks are per draw-buffer
index (a masked emission index once dropped every circle); the RG16F circle storage was widened by N1.7. Native status:
built and audited (N3.4, D17); remaining investigation non-blocking, with consumer-specific proof required. Port rules
and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e4).

<a id="e20"></a>
### E20. Light shafts
`tools/gl_reference/shafts.py` (`LightShafts`, `ShaftLight`) through `SceneTarget(shafts=True)`: a half-size R16F
downsample and two 16-tap radial gathers (256 effective taps, geometrically spaced; `uThrow` below 1 carries the rays
farther). Consumer: Neon Lake. Test: `test_scene3d_target.py` (shafts). Native: **N4.k, high potential, "ported with
Extruded Bubble, then used by Neon Lake"** (N4.k's box): Extruded Bubble has its **own second implementation** of shafts
that the item merges onto one owner. Notes: the shaft source downsample reads `sampler2DMS` (an N1.8 resolve-first use,
plan item 8b, N1.8's box). Native status: built in Extruded Bubble and Neon Lake, one pass each; a shared
owner and an occluder input are not (N4.k). Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e15).

<a id="e21"></a>
### E21. Shadows (planar and directional silhouettes)
The photograph-darkening MIN-blended planar shadow of the 3D transitions; consumer Exploding Tiles
(`implementations/exploding_tiles.py`'s native scene). Sphere has its own projected-shadow pass in its program and
renderer, and Extruded Spectrum its own strips of shadow on the floor (`extruded_shadow_corners`, pass `shadow`;
`test_extruded_cast_shadow.py`). Native: **N4.l** (silhouette shadows as one shared primitive, distinct from N4.h) and
**N4.h** (a light's fitted view, for solid casters a depth map and for see-through ones a light map; Vulkan only; [as
built](../Tasks/Design/N4_h_Shadows.md#what-is-built)). The view is `rendering/native/light_fit.py` (`fit_light`,
`light_block`): laid round what casts, face-on to the light or on the floor it shadows, and held still in whole texels.
Waveform's key light (Shadow Theatre) uses the light map and Extruded Bubble's Canopy Cut the depth map (22 Dec, both
candidates). It is not a revival of the rejected Extruded cast shadows, and no mode turns it on without its own review.
Notes: the E8-era Extruded cast shadow receiver is rejected and stays disabled (R-119 to R-128:
`Docs/Historical_Bugs/R-125_to_R-128_Extruded_Cast_Shadow_Failure.md`; `Scene3D_Resources.md`). Native status: partly
built: Exploding Tiles' planar shadows as program data (N5.2e); N4.h's light view and maps (ABI 83), proved in their
harness and each used by a mode (above); the directional silhouette not built. Port rules and proof:
[playbook](../Guides/Native_Port_Playbook.md#pb-e21).

<a id="e22"></a>
### E22. Bendable grid
`scene3d_grid_vertex_source` and `scene3d_grid_vertices` in `gl_programs/scene3d.py`. A bendable grid surface drawn
around an effect's displacement. Consumers: Membrane, Page Curl; Neon Lake draws its own lattice from
`scene3d_grid_vertices`. Test: `test_scene3d_grid.py`. Native: **N4.l** ("the bendable grid (Membrane, Page Curl)");
N4.e's heightfield mesh is "the grid a dynamic surface field will share". Native status: built (N5.2e): Membrane and
Page Curl.

<a id="e23"></a>
### E23. Shared particle pass
`rendering/quick/scene3d/particles.py` (`particle_budget`; `draw_particles` in `tools/gl_reference/`). One instanced
camera-facing streak or soft-sprite pass added as light, depth untouched, with the per-tier budget. Consumers: Exploding
Tiles' sparks; `RibbonBurstRenderer` (E12) draws Waveform's event sparks through it. Native: part of N4.l (Exploding
Tiles' particles) and of N3.2 (instanced quads in place of `gl_PointSize`). Notes: point sprites are a restructured
draw, not a missing feature (Decisions D5.6 row 11). Native status: built as instanced quads (D15 point 5); no separate
shared pass exists (N4.l). First product consumer of the instanced quads: Bubble (N5.1), its ambient points and
hero-circle mask as two instance streams from its record (`native_route.bubble_program`); the second: the Oscilloscope's
beam, one instanced quad a segment over a storage stream of the traces' points (`native_route.oscilloscope_program`; D12
"Rules the first product modes set"). Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e2).

<a id="e24"></a>
### E24. Heightfields and terrain sampling
`tools/gl_reference/heightfield.py` (`HeightfieldTexture`: one lazy immutable R32F or two-component texture, upload
on change) with `rendering/gl_programs/heightfield.py`, `heightfield_glsl.py`, `heightfield_volume_glsl.py` (cubic
B-spline surface sampling, curved wire coordinates, bounded single-scattering volume over the same sampler: 12, 8, 6 or
4 world-ray steps). Consumer: Neon Lake (`shockwave_grid.py`; the volume in `neon_lake_basin_program.py`).
Test: `test_scene3d_heightfield.py`. Native: **N4.e** (the authored heightfield resource; Neon Lake's tile-refined
basin; the grid a dynamic surface field shares). No class stated. Notes: no shared simulation, clock or global texture
cache; the volume is "not a shadow map or a fluid simulation" and may miss thin ridges between taps
(`Scene3D_Resources.md`); Neon Lake's driver memory at its first draw (about +280 MB committed) is unattributed
(plan item 8b, P2 remainders, a P2 remainder). Native status: partly built: the R32F/RGBA32F float item
texture (ABI 48, N5.5); vertex-stage sampling and the basin mesh ship with Neon Lake; sharing the grid is N4.e. Port
rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e24).

<a id="e25"></a>
### E25. Soft-light array
Bounded unshadowed soft-source irradiance from positions, radii and flux (squared soft radius, integrated flux): "a
low-frequency lighting approximation, not area-light visibility or specular reflection". Its one form is Extruded
Bubble's Abyssal Lanterns (22 Dec, `rendering/gl_programs/extruded_bubble_lanterns.py`, `IRRADIANCE_GLSL`): 18 lights in
one storage buffer a compute entry writes, on specks, rock and kelp, and a reflection on glass. Native: **N4.m** (N4.m's
box), status `[~]`.

<a id="e26"></a>
### E26. Waveform's own fields (borderline: mode code in a shared folder)
`tools/gl_reference/waveform.py` (`WaveformScene`), `waveform_field.py` (`WaveformField`), `floor_give.py`
(`FloorGiveField`), `pulse_rim.py` (`PulseRimField`). Each is imported only by the Waveform scene, with fixed-world
compute fields reduced once per frame without readback. They are Waveform Ribbon's own code (N5.4's "its five compute
passes and three rings, floor and pulse-rim textures"), not primitives for other modes. Listed so nobody mistakes them
for shared ones. What they taught of wet floors and mist is in `Scene3D_Resources.md`.
Native status: mode code, not a primitive.

<a id="e27"></a>
### E27. The one link function
`tools/gl_reference/gl_resources.py` (`_link`, `compile_program`, `compile_compute_program`, `delete_program`). Every
Python OpenGL program (tools, labs and tests) links through it and is deleted through it. The product links nothing in
Python: Qt's pipeline cache and `qsb` bakes serve the core (D5.6 row 5), and N3.6 owns warm-up. Notes: the conventions
buffer registry here is keyed by the native context pointer (R-198). Native status: replaced by Qt's pipeline cache; the
warm-up class is built (N3.6). Port rules and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e1).

<a id="e28"></a>
### E28. Backdrop pyramid (card surface materials)
`rendering/quick/render/native_surface_backdrop.py` over the core's background layer. One shared blurred backdrop per
display, built by a blit of the window target into half, quarter, eighth, sixteenth and thirty-second levels with up
passes into a two-mip RGBA8 output; armed one-shot or continuously during a transition; absent while every surface is
Normal. Design: `Docs/Architecture/Card_Surface_Materials.md`. Native: **N5.7b** (D7: built from the core's own
background layer texture, only when changed and only while demand is above zero; budgets 0.3 ms at 2560 x 1440 and 0.6
ms at 4K, Decisions D5.6 row 10); glass over the Visualizer was rejected (D7 point 7). Notes: the protected clip and
background commits (ce07b991, 07486d83, 985b9d53) are not retuned. Native status: built (D7, N5.7b, 14 Nov). Port rules
and proof: [playbook](../Guides/Native_Port_Playbook.md#pb-e28).

<a id="e29"></a>
### E29. Presentation textures and the wrapped-texture bridge
`rendering/quick/render/native_background.py` over the core's background layer, which owns images as QRhi textures (D9's
job form is the async upload). Native status: built (**N5.7a**). Port rules and proof:
[playbook](../Guides/Native_Port_Playbook.md#pb-e28).

<a id="e30"></a>
### E30. Liquid body (drops that join)
`rendering/gl_programs/liquid_body.py` (import-safe GLSL plus CPU mirrors, no resources). A thick, see-through liquid
from drops: each piece adds a soft ball, or a ball drawn out along its way, into one screen field (`rgba16f`, additive),
and the surface is where the field is deep enough. A lone piece is an exact ball; pieces near one another join, a body
pulled apart necks and lets beads go. Three helpers: `liquidQuad` (vertex), `liquidPiece` (the field pass's fragment)
and `liquidAt` (cover, distance, thickness, air and normal at a pixel). The mode owns the pieces' flights and the look;
it draws the lit scene into a target of its own first, so its surface pass bends the finished picture, reflections
included. A piece's depth reach may be less than its reach on the screen, which makes a skin instead of a rope.
Consumers: Concrete Rain (`concrete_liquid.py`: the pipe's pour, its mound, the kerb's runnels, the hits' crowns; 16,000
pieces at most); [Melt Pool](../Future_Work/Melt_Pool.md) (deferred) would take it for its droplets and necks. Test:
`test_liquid_body.py`. Cost: Concrete Rain went from 1.38 ms to 1.44 ms at 2560 x 1440 with it, field, surface and one
more full-screen target included (22 Dec; 4K owed). High potential. Notes: bodies one behind the other on the same
pixels read as one, at a distance between them, so a body that must stand clear gets its own field; the field's distance
is counted from `ref`, set it near the liquid, because half floats round; the body's lean is read seven pixels apart for
the same reason (one pixel apart it glittered).
<a id="e31"></a>
### E31. Dynamic surface field
`core/surface_field.py` (numbers and CPU reference) with `rendering/gl_programs/surface_field.py` (the compute entries
any mode with water can use): a bounded height-and-velocity grid with impulses and damping, whose slope bends real
reflections. High potential: "water, ripples, pools, melt, any reactive surface". Consumer: Neon Lake (Rainfall Echo).
Test: `test_surface_field.py`, `surface_field_check.py`. [N6.1](../Tasks/Design/N6_1_Surface.md) says what is open.

<a id="e32"></a>
### E32. Static scene geometry
`core/scene_geometry.py` (its harness: `static_scene_check.py`) and the Kelp Habitat's compute entries: geometry built
once and kept, with roughness, bevel and contact shading; "what turns a mode into a place". High potential. Consumer:
Extruded Bubble's habitat. [N6.2](../Tasks/Design/N6_2_Geometry.md) lists what each piece can be taken for.

<a id="e33"></a>
### E33. Smoke sheets
`core/smoke_sheets.py` with `rendering/gl_programs/smoke_sheets.py`: smoke as moving sheets, never a volume; "atmosphere
for every 3D scene". High potential. Consumer: Waveform Ribbon (Smoke Signals).
[N6.3](../Tasks/Design/N6_3_Smoke.md).

<a id="e34"></a>
### E34. Mesh shaders
`native/core/src/mesh_shader_pass.*`: dense or many bodies as mesh and task stages (`VK_EXT_mesh_shader`, Vulkan only).
Consumers: Waveform's floor stones, Extruded Bubble's ice. [N6.7](../Tasks/Design/N6_7_Mesh.md) says how the core draws
one and which proofs a new use owes.

## 4. Shared services of the native core

"Decided" means the decisions document fixes the design, "proved" means a harness round
(`native/core/python/*_check.py`) verified it; `native/core/README.md` lists what the module holds today.

| Service | Source | Status | What it enables |
|---|---|---|---|
| **Host adapter** (D5.1) | Decisions | built and proved in N2.2 (`native/core/src/host_adapter.*`, `host_check.py`) | the core never names Qt Quick's frame; a second window kind or a Qt upgrade changes one small file. Hosts: the Qt Quick window, the hidden host, a reserved swapchain-owning host |
| **Frame driver** (D5.2) | Decisions | built and proved in N2.2 (`frame_driver.*`) | all core work recorded in dependency order on `beforeRendering` through a C++ connection (no Python slot) |
| **Texture-node composite** (D5.2) | N2.4 | built and proved 13 Nov (`composite.*`, `composite_check.py`: texels one to one, the 1C.4 clip contract) | each surface reaches the window as a texture provider a `ShaderEffect` can sample at no cost; Qt applies clip, opacity, batching |
| **Packet reader** (D1, D2, transport rule) | Decisions "D1, D2, D3 and the transport rule"; N2.3 | built and proved 14 Nov (`packet_reader.*`, `frame_abi_generated.h`, `packet_reader_check.py`; module ABI 5); its first user is N2.5 | the core reads a Visualizer stream on its own view of the mapping, refuses an unknown payload at the slot head, and is its one consumer |
| **No Python on the core's threads** (D5.4) | Decisions | decided; rechecked at every port | frame pacing independent of the GIL (D8 plus 1) |
| **Module location** (D5.7) | Decisions | built: `native/core/`, module `_srpss_native_core` (N2.1) | exact-Qt import guard, one Python importer (`rendering/native/`) |
| **GPU timer per pass** (D5.3 row 1) | N2.6 | built and proved 13 Nov (`native/core/src/gpu_timer.*`, `rendering/native/gpu_timing.py`, `timer_check.py`) | per-pass figures in the frame trace; off means no query objects; every later port measured per pass |
| **Stream ring service** (D5.3 row 2) | N3.2 | **measured 15 Nov, not built**: QRhi's routes within 0.05 ms of the pair's floor at 4 KiB to 288 KiB on both backends (`mesh_buffer_check.py --rounds stream_ring`; D5.3's row) | larger histories and denser strands at one copy per frame, through QRhi's own buffers |
| **Meshes, streams and the block arena** (D15, N3.2) | Decisions D15; `native/core/src/mesh_buffers.*` | built and proved 15 Nov (ABI 18; `mesh_buffer_check.py`: rules (a) and (b) within the shared pixel tolerance (D12), nothing at rest, no allocation per record, retirement, validation) | a mode's geometry as data with no per-mode C++: meshes, instanced and vertex-pulled draws, per-record front face, full blend declarations (`max`, `min`), instanced quads for point sprites (`srpss_geometry.glsl`), indirect draws from record commands, batched draws (one multi-draw with `gl_DrawID` where reported, else one draw a batch). Class: high potential (the lead, choice G: built with no consumer) |
| **Compute passes and storage** (D16, N3.3) | Decisions D16; `native/core/src/compute_passes.*` | built and proved 15 Nov (ABI 19; `compute_pass_check.py`: rules (a) and (b) exact on every resource, dispatch only on new work, nothing at rest, retirement, synchronisation validation with shader-access checks and two negative controls) | a mode's compute as data with no per-mode C++: compute entries under triggers with `fresh`, storage buffers and 2D/3D storage images read by draws (storage, vertex input, `drawIndirect`, `sampler3D`), prefix-keeping resizes. Consumers: Waveform Ribbon's five passes, Extruded Bubble's drift, the compacted populations (N5) |
| **Indirect and count draws** (D5.3 row 3) | Decisions | **retired 12 Nov**: QRhi 6.12 has `drawIndirect` and `DrawIndirectMulti`; N4.c queries support at runtime (N4.c's box) | GPU-driven populations of 10^5 to 10^6 without a raw service |
| **Per-sample reads** (D5.3 row 4) | N1.8; D14 point 10 | **decided 15 Nov** (the lead, after N3.1's build round 2: QRhi's depth resolve gave wrong values on both backends): the scene target's nearest resolve, a QRhi pass reading every sample (`scene_nearest.frag`), built and proved in N3.1's round 3 on both backends (the multisampled D32F sampled directly; an R32F attachment declared "nearest" beside it) | Extruded Bubble's nearest-depth `background()` (N1.8's A/B settled: the nearest depth, as Python) |
| **Formats service** (D5.3 row 5) | N1.7 widened first | not built, and not needed: the velocity is one RGBA16F attachment | RG16F, RG32F, R11G11B10F without doubling memory |
| **Async GPU jobs** (D9, row 6) | N3.8 (N3.8's box) | **proved N0.7** (second QRhi on our VkDevice, queue index 1 of family 0; latched publication; in-frame form always exists); built in N3.8; ABI 43 (N5.2g, consumer class a): field recipes as jobs, a core-owned deadline falling back to the in-frame form, and the `on_textures_ready` edge (`field_check.py`) | no late frame at an image change or a transition's preparation while a Visualizer runs (4K edge-field build in frame: 40 late of 1200, as a job: 0 late) |
| **Vulkan device ownership** (D6) | + | **proved N0.6** (our instance and device host Qt Quick pixel-identical; teardown, resize, second queue) | one device per window; Vulkan by default at NF |
| **Backdrop pyramid** (D7) | +; N5.7b | built 14 Nov (N5.7b; D7 "as built"; `backdrop_pyramid_check.py`) | materials that follow a transition frame |
| **Conventions include** `srpss_conventions.glsl` (N0.3) | `rendering/gl_programs/conventions.py`; Decisions | built; proved on Vulkan, OpenGL, D3D11 and D3D12 | the only place a shader learns a backend convention: `fragPixel/fragTexel/fragUv`, `ndcToUv/uvToNdc`, `viewDepthFromDepthTexture`; `SrpssConventions` block at binding 17, written once per context |
| **Portable programs / pass blocks** (N1.6) | `rendering/gl_programs/portable.py`; `tools/gl_reference/uniforms.py` `PassBlocks` | built | loose uniforms become one std140 block at binding 18, samplers get `binding = unit`, varyings get locations; arithmetic untouched (`tools/conventions_identity.py`) |
| **Shader readiness ratchet** | `tests/test_vulkan_shader_readiness.py`; `qsb` bakes | active; "discovers compute sources and bakes every target" (N1.6's box) | no non-bakeable shader can be added silently |
| **Pipeline and warm-up policy** (N3.6) | `pipeline_prime.cpp`, `gl_warm.cpp` | the warm-up class is built (ABI 59) | every state combination is a pre-built pipeline warmed gradually; `VK_EXT_device_fault` logged once |
| **Framed camera** (D5.5, N0.4) | `core/settings/framed_camera.py`; Decisions | built: the worker publishes the finished camera | one camera for every framed 3D mode (section 7) |

The background item (`background_item.py`) owns the core's background layer (`native_background.py`) and the degraded
display's image (`degraded_background.py`).

## 5. What is not built, and what a demonstration must meet

### The old id map (plan item 8b, standing rules)

| Old | New | Meaning |
|---|---|---|
| S3D-1 | N4.b | ribbon and strip |
| S3D-2 | N4.c | compacted populations (sprites, streaks) |
| S3D-3 | N6.2 | static scene geometry and materials (photo shells: N6.4) |
| S3D-4 | N6.1 | dynamic surface field |
| S3D-5 | N4.d | planar reflections, rough receivers, scene probe, wet-surface masks |
| S3D-6 | N4.h | shared shadows |
| S3D-7 | N4.f1, N4.f2 | reduced-resolution volumes; smoke is N6.3 (moving sheets, not a volume), its lightning N6.6 |

### Not built

| Id | What it is | Class | Depends on |
|---|---|---|---|
| **N4.d** | Clipping, resize and failure paths of the planar reflection | High | E13 |
| **N4.f2** | Mixed-resolution soft layers with depth-aware upsampling, and the fog march (E15): bloom, reflection blur, wide glows and fog at reduced resolution; "lines, dots, rims, particles and UI stay at full resolution". Gate: stills reviewed by the lead and GPU time before and after; halos at depth edges are the risk | High | E15 |
| **N4.k** | One owner for light shafts, with an occluder input | High | E20 |
| **N4.l** | The directional silhouette | none stated | E21 |
| **N6.4** | Photo-textured shells and planes with real depth: "a transition or a mode built round the user's photos" | **Low until a consumer** | N3.1 targets, E7 |
| **N6.5** | The opt-in deformable sheet | **Low until a consumer** | E22, E24 |
| **N6.6** | Lightning: procedural bolt geometry and its light: "one effect" | **Low until a consumer** | N4.f2, E4 |

Not built or admitted either (D8 rows 9, 10, 10a): HDR output, descriptor indexing, ray tracing. QRhi's
`VertexShaderPointSize` is not portable (D3D has none): sprites are instanced quads. A mode's small batches use one draw
with `gl_DrawID` where the device reports it, else one draw a batch (D15). Temporal upscaling is of a whole scene, the
Render Method ([guide](../Guides/Upscalers_DLSS_FSR.md)), never per pass.

New modes are built on the native core only: Usu Moonscape and Melt Pool are deferred ([Future
Work](../../Future_Work.md)). No SMP consumer of a primitive is admitted.
### Approved demonstrations: admission contract and art direction

Which demonstrations there are, and their state: [ProofPresets](../Tasks/Design/ProofPresets.md); what each must look
like: [Mockups](../Tasks/Design/Mockups.md) and its sheet. This is what every one must meet as a feature of its mode.

- **Independent and dormant.** It is enabled on its own, through canonical typed settings and the production renderer
  and logical owner. Off, it causes no simulation, draw pass, analysis, recurring work or GPU resource. Existing
  presets, Custom, selection and the base mode's picture stay as they are; no hidden extra clock and no second renderer.
- **Studio is part of "done".** Enable plus independent controls for appearance, geometry, colour and material,
  placement and density, dynamics and music response, in the mode's existing Studio. One toggle or one overall strength
  slider is not enough. Every setting visibly changes the picture within its range and round-trips through Studio
  preview, Save and Cancel, undo and redo, Custom, Settings, preset authoring and restart. Groups and labels let the
  operator art-direct the feature.
- **Music response is authored, never generic noise.** It uses the mode's own audio snapshot and sole logical clock and
  tells sustained motion, transients, phrasing and recovery from silence apart, with its own mapping for each visible
  reaction: not everything follows the bass or one shared number. Continuous motion has inertia: no pops, strobe,
  clipping or reset on the next beat. Quality is no Studio control: caps and detail steps come from [3D
  Quality](../Future_Work/Scene3D_Quality_Architecture.md#3-architecture-tier-authority-and-feature-registry).
- **Fidelity bar.** No static substitute for a reactive element, no geometry of conspicuous camera-facing cards, no
  identical repeated pattern, broken attachment or contact, sort flicker, shimmering edges, disconnected reflection or
  shadow, uniform noise, uncontrolled bloom, or a fullscreen effect passed off as 3D structure. Judge one quiet and one
  loud take, in the card and fullscreen, over one light and one dark wallpaper, close and distant, orbiting and panning.
  The original composition stays readable.
- **Proof uses no preset, ever** (rule 4): synthetic parameter sets with extremes, fixture-owned audio, the base mode
  with the feature off, each control's visible effect, continuity, retirement, device loss and cost off and on. WebPs,
  live sessions and the demonstration preset are human evidence only, never goldens.
- **Vulkan only** (rule 7): on OpenGL its controls are greyed with the reason, presets that turn it on are stepped over,
  and the base mode draws as it did. A feature that needs mesh shaders says so and is off the same way on a Vulkan card
  without them.
- The operator signs off the live music response and the editable look; a capture proves neither.

What each demonstration may never do (the rest is in its sheet):

- **Kelp Cathedral** ([darker goal](Extruded_Bubble/Targets/Originals/Kelp_Cathedral_DarkerGoal.png), with 2 or 3 big
  and 7 or 8 small bubbles close to us: operator, 17 Dec): never detach leaves, tunnel stalks through bubbles without
  depth, billboard them to the camera, reset old stalks on a hit, or move all stalks in one sine wave.
- **Smoke Signals:** no sprite balls, repeated plumes, banding or a cloud that hides the lattice; old smoke keeps its
  history when the music stops; a music-controlled recolour of fog does not count.
- **Rainfall Echo:** no land-crossing rings, moving shoreline or replacement water; impacts interfere and decay; off is
  exactly the original lake.
- **Shadow Theatre:** no grey blob, detached double image, crawling texels, peter-panning or acne, and no shadow
  standing still while its ribbon moves.
- **Abyssal Lanterns:** real light on nearby bubbles, never a glow laid on top; no neon fog or strobing; identities stay
  stable across camera moves.
- **Rain-Slick Floor:** the wet patches are fixed in the place, never a beat-synchronised mask; no sliding puddles, no
  uniform polished mirror, no circles pasted over the frame.
- **Ice Chunks:** under the surface dissolving, uneven lumps that turn slowly, never piercing shards ([operator, 25
  Dec](../Tasks/Design/N6_8_Frost.md#lumps-not-shards)).

### N6.8 Frost and ice and N6.7 dense procedural geometry: design and operator wording

**N6.8 Frost and ice** is built in Extruded Bubble and closed (operator, 27 Dec; [the
sheet](../Tasks/Design/N6_8_Frost.md) holds how it works and what is deferred). The words that bind a correction:

- Parity+ (operator, 8 Dec): the mock is the bar, uplift always welcome, and the fidelity check is harsh: crystal detail
  in the rime, refraction in the lumps, the wakes, the sheet's broken underside, caustics and shafts each at least as
  fine as the mock's. The [ice mock](../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png) is local,
  outside Git.
- The ice preset is a whole scene (operator, 8 Dec; `Extruded_Bubble/Target.md` section 8): from every orbitable and
  travelable direction it feels like a true scene without gaps, never lighting or bands hyper-focused on the default
  view.
- Every effect is customizable (operator, 8 Dec), declared in `visualizer_mode_settings.py` like Extruded Bubble's other
  controls: freeze speed and amount (always on the side turned from the light: operator, 23 Dec), lump count, size,
  reactivity and speed in the form of Stream Speed.

**N6.7 Dense procedural geometry** (operator, 13 and 23 Nov: `VK_EXT_mesh_shader` for fidelity, not merely speed;
[the sheet](../Tasks/Design/N6_7_Mesh.md) owns how the core draws one and what remains).

- Where mesh shaders redraw an existing picture, that picture is the bar, and OpenGL keeps the route it draws today; no
  twin is built (operator, 17 and 26 Dec). A new mode or effect may require them outright: no OpenGL or non-mesh twin
  and no parity owed to a version that never existed. Higher fidelity is reason enough, without proving that ordinary
  drawing was too slow.
- What needs a capability the card lacks is visibly unavailable with the true reason, never silently replaced, degraded
  or allowed to fail device creation. No raw pipeline is created on a device without support.
- The pass lives in the core's own graph and device (D6): pipelines are made outside visible frames, and there is no
  separate frame loop, window, compositor, resource owner or per-mode renderer.
- `.mesh` and `.task` stages are SPIR-V only and are never cross-compiled; the `qsb` checks of the other stages stay.

## 6. How to read an entry's numbers

Costs in section 3 are RTX 4090 figures at the sizes stated. GPU cost is the median and p90 of many frames; before and
after are drawn side by side in one process, never across sessions: tens of microseconds between processes are GPU clock
state ([Proofs](../Guides/Visualizer_Proofs.md), 7).

## 7. Important to note

### Cross-cutting lessons (binding; Lessons section onward)
- **Measure the right thing**: a tool that draws OpenGL from Python and measures turns PyOpenGL's error checking off
  before `OpenGL.GL` is imported (`tools/gl_error_policy.py`); it is 45-60% of the thread's time.
  Its `GL_TIME_ELAPSED` queries must not nest, and it flushes after every frame, or a query counts the GPU waiting on
  the CPU: multi-millisecond spikes that are no rendering cost.
- **No blit resolves**; render into attachments and resolve in the reading shader.
- **A missing barrier shows in no picture** on some cards: prove the declared access (Lessons).
- **Determinism**: GLSL randomness is the integer hash with a CPU mirror checked on the GPU (**R-94**; float
  `fract(sin())` hashes seam).
- **64-bit**: no shader uses a 64-bit float (D4; Vulkan's `shaderFloat64` is optional): decisions of record are made
  once on the logical side in fp64 and published; ever-growing per-member quotients are rebuilt from float pairs with an
  exact two-product (Veltkamp halves, `precise`, never `fma` because `qsb`'s HLSL turns it into `mad`); check every
  target's baked source. A seed or phase offset that feeds such a decision is a pair too, and the wrap compares the
  pair-exact fraction. Prove it first in a NumPy float32 model in the shader's operation order against the float64
  reference at hours of travel (`tests/test_extruded_bubble_drift_precision.py`): plain float32 spans recycled 31,524
  motes on other ticks in 240 ticks at eight hours, the pairs none.
- **Look-first**: judge at native-pixel zoom beside the reference; stochastic jitter needs real photos; a population
  sized by a continuous count fades its edge across a band of members and is a rate-capped follower, never a beat
  follower (Lessons).
- **Reality vs lab**: offline speed is not live speed; the logical tick's GIL-held Python stalled the render thread.
  Judge a mode under `tools/visualizer_live_check.py --load game60` (lead only, ten minutes at most, only after the
  operator's yes). Viz hitches come from single GIL-holding C calls (memory "Viz hitch = GIL-held C calls").
- **Directions**: a direction label names where motion starts and the way it travels;
  `test_transition_direction_labels.py` renders every labelled direction (Lessons).
- **Shadows**: the rejected Extruded cast shadows stay rejected; do not reuse a translated top cap as a cast
  (`Scene3D_Resources.md`; R-125 to R-128).

### Portability (what a primitive must satisfy to bake)
- **Bake targets**: SPIR-V, GLSL 430, HLSL 5.0, MSL 1.2 for what OpenGL draws today; GLSL ES is **not** a target. A
  scalar half-float storage image is `r16f`. These targets bind what OpenGL draws today and never shrink a new
  primitive: one that needs more takes a Vulkan-only pack, as N6.7's mesh stages do.
- **No 64-bit types** in any shader on any backend (D4).
- **Reserved block bindings**: 16 `SCENE3D_COMPUTE_BLOCK_BINDING`, 17 `SCENE3D_CONVENTIONS_BLOCK_BINDING`, 18
  `SCENE3D_PASS_BLOCK_BINDING` (`rendering/gl_programs/scene3d.py`); the per-frame uniform block sits on
  15 (`tools/gl_reference/uniforms.py`). Samplers, images, storage and blocks share one binding namespace on Vulkan;
  in OpenGL a texture or image unit is that number (`Scene3D_Resources.md`).
- **No loose uniforms** in a portable program: one std140 block per program (N1.6); C++ packs from reflected offsets,
  never hand-computed ones (N0.3 rule 5); `vec3` aligns to 16, scalar arrays have a 16-byte stride.
- **Conventions**: core-owned targets are top-left, Y down on every backend; matrices stay in OpenGL form from one
  owner (`core/settings/framed_camera.py`) and are corrected once at upload with `clipSpaceCorrMatrix()` (N0.3
  rule 1); front face is one function of handedness and `isYUpInNDC()`; no hand-written `gl_FragCoord` arithmetic, no
  `ndc * 0.5 + 0.5`; `gl_VertexID` and `gl_InstanceID` read `srpssVertexIndex` and `srpssInstanceIndex`
  (`rendering/gl_programs/conventions.py`).
- **Formats**: no `RG16F`, `RG32F`, `R11G11B10F` in QRhi's list; widen to RGBA16F/RGBA32F (twice the bytes a texel).
  RGB10A2 is unorm and never a substitute.
- **Point sprites and geometry shaders**: use instanced quads and per-face draws (E14, E23).
- **Pipeline state is data**: no state setters in a mode; each state combination is a pre-built pipeline (D5.6 row 16).
- **Depth**: window depth in [0, 1] after the correction; reverse-Z is not proposed (Decisions).

### The framed camera standard
`core/settings/framed_camera.py` is **the standard physical camera for framed 3D Visualizer modes** (its docstring:
operator 2026-10-24; Extruded Bubble's camera is the standard). A mode declares a `FramedCameraSpec` (pivot, orbit
distance, pitch and yaw mapping, admitted eye box, optional floor or ceiling) and shares everything else: orbit axes,
the orbit, pan and dolly baseline, bounds, flight, reset, and the GLSL projection. Specs live in
`core/settings/neon_lake_camera.py`, `core/settings/extruded_bubble_camera.py`, `core/waveform_ribbon_scene.py` and
`core/settings/concrete_rain_camera.py`, registered as `framed_camera` in `core/settings/visualizer_mode_registry.py`.
Perspective is the only projection (Orthographic removed 5 Nov 2026). The horizontal view is capped at 90 degrees by
reducing the vertical view, never stretching edge content (`framed_camera.py`). No per-mode cameras and no copied
controllers (memory "Framed camera standard"; `Scene3D_Resources.md`). The native core takes one camera owner: the
worker publishes the finished camera and the renderer builds none (D5.5; test "no perspective or
tangent construction in the native sources").
