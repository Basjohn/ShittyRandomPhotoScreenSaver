# Native port playbook

The rules and traps of the native core's primitives, for a builder of a new mode, effect or primitive. It decides
nothing: what it cites wins when the two differ. "Decisions" means `Docs/Future_Work/Native_Core_P3_Decisions.md` (D12
to D17), "Audit n" one of the checkpoint audits (closed reports in git history), "Research Qn / section n"
`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` (facts about Qt 6.12), "Lessons" [3D foundation
lessons](../Reference/Transitions.md#3d-foundation-lessons-binding) and [What binds a pass and its
resources](../Reference/Scene3D_Resources.md#what-binds-a-pass-and-its-resources).

## How to use it

A brief names the sections it uses ("the port checklist, E3 and E10") and does not restate them. New work is Vulkan
only and has no older picture to match: it takes the checklist (section 1), its primitive's section (3) and, for
targets, programs and the ABI, section 4. Its proof is [Proving a Visualizer Change](Visualizer_Proofs.md) and, for a
new primitive, the [shared proof for primitive sheets](../Tasks/Design/README.md#shared-proof-for-primitive-sheets).

The catalogue entry of each primitive (what it is for, who uses it, today's numbers) is `Docs/Reference/Primitives.md`;
each section below links to its entry. A trap is a defect class an audit found in this kind of code: a new use proves it
absent, with the negative control that fails without the fix.

## 1. The port checklist (every native part obeys these)

1. **A limited Python API in `module.cpp`.** The core's Python face is small; no Python slot on the core's threads, no
   call with a Python thread state (D5.4, `Primitives.md` section 4; the thread probe, handbook section 8).
2. **Nothing per record on the render thread**: no allocation, no JSON, no list built. Every QRhi object is made at a
   build or warm-up unit; a state copy is made only when it changes (D15 point 8; D14 audit 2 M5; audit 4 L3; audit 5
   L1; audit 2 L5).
3. **Every count is checked against the resource it indexes**, at the record, because `robustBufferAccess` is off:
   vertices, instances, indirect commands, batches, storage instances, dispatch groups (D15 "draw counts are bounded";
   D16 audit 5 "as built"; audit 4 M1). A count past its buffer refuses that pass's draw with its reason, made once at
   the edge.
4. **One QRhi pass per hazard boundary.** Every compute entry is its own QRhi compute pass; a read-then-write in one
   pass is not covered by QRhi's tracker (D16 point 4, choice A; Research Q7).
5. **Never sample and render one texture's levels, layers or faces in one pass.** QRhi tracks usage per texture, not
   per subresource: one texture per mip level, six passes for a cube (Research sections 9 and 15).
6. **Validation reports a message id at most 10 times per process.** A negative control uses up its id's ten, so each
   control runs in its own process; a clean phase proves a hazard absent only before any control of its process
   (D16 audit 5 M4; audit 5 "as built").
7. **No by-value array arguments in shaders**: SPIR-V copies the array whole per call (Spline Curve 1.97 ms against
   0.030 ms). `tests/test_native_devcurve.py` scans for it; the scan must cover every product shader, including the
   transition fragments baked from Python strings and non-literal sizes (D12 "Rules the first product modes set"; audit
   3 L1).
8. **Integer hashes and uv from the pixel.** Float `fract(sin())` hashes seam and flip by backend; take uv from
   `floor(vUv * u_target_px)` and a row or column key through integers (D13; Lessons; R-94). **Half floats
   overflow**: an additive write stack (lights, a reflection's summed alpha) that passes 65504 goes infinite in
   OpenGL's 4x resolve, and a bloom spreads it into squares; cap each write (hue kept) in the shared shader. **Hard cuts
   flip by compiler rounding** (a fog ground plane flipped whole cell rows): a short continuous fade, never a tolerance.
9. **Where two pictures are meant to differ by rounding, judge them only through the shared tolerance**,
   `tools/pixel_tolerance.py`: exact everywhere, the one-level class only through a mask derived from the reference,
   scatter and ties with measured caps, flips named by a decision. Never a histogram ("within 1 level") (D12 "The pixel
   tolerance"). A scene whose edges run along rows of pixel centres (ribbons) flips whole rows, so pixel counts cannot
   bound it: `pixel_tolerance.FrameStatistics` (mean, signed mean, share 2-3 levels, share past 3) with bounds 1.5x the
   clean worst, every control failing.
10. **The hidden-host owner list in `tests/test_quick_backend_owner.py`**: a new hidden host or a changed Quick
    graphics configuration is entered there, and a hidden host calls the product's Quick graphics configuration
    (`Docs/Guardrails/Agent_Worktree_Rules.md`, Environment; the test is the list).
11. **Cost by absolute times**, GPU median and p90 per pass over at least 90 frames on the GPU timer, the GPU state
    recorded. How and when: [the proof guide, section 7](Visualizer_Proofs.md) (D14 point 13; D16 "Cost").
12. **Declared data, one owner per name.** Every member, count and selector is filled by name from exactly one of the
    core's conventions, the settings or a record field; unknown, unfilled and doubly owned names are refused with a
    reason (D12 point 2; D15 point 1). A record field fills a block member or a stream, never both.
13. **Nothing at rest, retirement to zero, lost-state edge.** Nothing is recorded or dispatched for a re-record of the
    same frame; everything is released with the content on the render thread; a content made again tells its owner once
    (D14 point 3; D15 point 2; D16 point 7 and choice I).
14. **Anything that appears or disappears fades**; a refused frame keeps the last drawn one (D12 point 5).
15. **A native route beside QRhi needs the lead's line first**; agents stop and report the measurement (handbook section
    8; D15 point 7; D16 point 5).
16. **Shaders have one owner**: the core draws shader files and texts from it.
17. **Formats and conventions**: no RG16F, RG32F or R11G11B10F in QRhi (widen, or two R16F, Research section 14); no
    64-bit shader types (D4); no restart index, wide lines or point sprites (Research section 18; D15 point 5); one
    clear value for every attachment (Research section 8); no clamp-to-border (Research section 13); core targets
    top-left, Y down, one correction at upload (`Primitives.md` section 7, Portability). Every program draws in that one
    row order (`tests/test_native_row_order.py`); under multisampling a whole-frame flip mirrors the sample pattern, so
    check row order first.
18. **Registration comes last**: offer a mode (`GENERIC_MODE_SETTINGS`, the descriptor's `renderer_backends`) only when
    its proof has passed.

## 2. The standard proof (named "standard" in each section)

The method is [Proving a Visualizer Change](Visualizer_Proofs.md). On the primitive's own harness
(`native/core/python/*_check.py`, a hidden host, `Docs/Guardrails/Agent_Worktree_Rules.md`) it also owes:

- A negative control for every rule, seen failing on the broken form, each in its own process (checklist 6).
- Vulkan validation with synchronisation checks and the shader-access opt-in: `syncval_shader_accesses_heuristic` is off
  by default in the layer and enabled for the harness through `VK_EXT_layer_settings`; without it a control reports
  nothing and a clean run proves nothing (D16 audit 5). No readback between consecutive records: it hides a missing
  barrier (audit 2 H1).
- Nothing at rest, no object or allocation over a steady minute (a remade-streams control must fail), retirement to zero
  with a skipped-release control (D15, D16 "proof").
- Cost once, without the validation layer (it distorts GPU times), with the GPU state recorded (checklist 11).

### 2.1 Which windows of a take to draw

What a change owes is [the proof guide](Visualizer_Proofs.md), sections 1 to 8. The windows of a take come from
`tools/visualizer_replay/coverage_windows.py`: chosen by the record's extremes, one from the last 15 s of each take,
each starting early enough to fill what the card remembers.

### 2.2 A transition

Fidelity and performance, no takes and no response tools. For a transition that OpenGL draws too,
`native/core/python/transition_route_check.py` draws the whole duration and judges Vulkan against the core's OpenGL
picture. A new one is Vulkan only and gets no such picture. What a transition looks like is held by its keys
(`tools/visualizer_replay/transition_keys.py`: a new transition or style adds its row and takes its key). Its tolerances
have names, each with its reason and measured worst (`N52C_*`, `N52D_EDGE_FLIPS_B`, `BEAM_RULE_B`): they admit the flips
two rasterisers make on moving edges, never a shifted piece, a patch, a colour shift or a streak across the motion.

- A pose that is degenerate in itself (a slat exactly edge-on) is checked beside it, never excused by a wider bound.
- A vertex stage that writes its own clip depth ends with `native_clip_depth`'s line: Vulkan's depth is 0 to w, OpenGL's
  -w to w. Without it half of every slab was cut away.
- A live transition has no gap over 33 ms inside a run; its frame rate is not the figure
  (`tools/live_check_transition_session.py`). Cost per record at 2560 x 1440 and 4K is `--cost`, Crossfade the control.

## 3. Sections by primitive

<a id="pb-fullscreen"></a>
### N4.a Fullscreen pass, samplers and textures (D12, D13; catalogue: [E4](../Reference/Primitives.md#e4), [E29](../Reference/Primitives.md#e29))
- Contract: a mode's pass is a fragment over the core's triangle, filled by name; samplers and up to 8 RGBA8 textures
  are data, uploaded once on the render thread (D13 points 1, 3 and 4); the input `v_uv` or `vUv` is named by the
  fragment.
- Traps: a core member meaning two things (`u_resolution` against `u_target_px`, D13 point 2); a placeholder texture
  drawing a wrong picture (D13 "Rejected"); a refused program retried every update (audit 3 L2); a stream bound again
  keeps its schema (D13 point 6; audit 4 H1). One texture bound through two samplers of one pass (or compute entry)
  with different states: OpenGL keeps sampler state on the texture, so both read with whichever Qt applied last
  (Waveform's floor pre-pass bound one reflection mipped and unmipped, so OpenGL read it without mips: sharp stacked
  copies of the ribbons). A
  pass declaration refuses it (`rendering/native/mode.py`); an unread placeholder takes the bound texture's own state.
  The core's sampler parse (`mode_program.cpp`) does not repeat the refusal: Python declarations are its only
  producer, and the core builds one `QRhiSampler` per declared sampler (audit: no core-built binding pairs one
  texture with two states).
- Proof: standard; `fullscreen_pass_check.py`, `transition_route_check.py` (scatter caps per D12), textures' lifetime
  counts (`composite_live`).

<a id="pb-e2"></a>
### E2 Meshes, vertex stages and streams (D15, N3.2; catalogue: [E2](../Reference/Primitives.md#e2), [E23](../Reference/Primitives.md#e23))
- Contract: a pass may bring its own vertex stage; meshes are content-scoped data uploaded once; streams are `Dynamic`
  instance buffers or `Static` storage buffers from record `f32` fields; sprites are instanced quads; `firstInstance`
  is always 0 (D15 points 1, 2, 4, 5 and 6).
- Traps: a stream bound again under a new schema keeps pointers into the old one, a use-after-free (audit 4 H1); an
  instance stream drawn past its used length reads another frame slot (audit 4 H2: only a storage stream keeps bytes
  past `used`); counts unbounded (audit 4 M1); list built per record (audit 4 L3); a failed upload leaves the old mesh
  drawn (audit 4 L5); a batched pass's draw-parameters pack unchecked (audit 4 L1); `gl_BaseVertex` is 0 on OpenGL and
  HLSL refuses the draw parameters (D15 "draw parameters' values"); a mesh replaced by one of the same layout rebuilds
  the content (audit 4 L2); a vertex text shared by several programs writes outputs one fragment never reads (Vulkan's
  `Shader-OutputNotConsumed`; Extruded Bubble's generator trims each program's vertex stage to what its fragment reads,
  `_unread_removed`, guarded on the packs' SPIR-V by `test_native_eb_shaders.py`).
- Proof: standard; `mesh_buffer_check.py` (rounds parity, forms, used, rest, steady, retire; controls: out-of-step
  stream, first offset, wrong front face, `instances_past_used`, `firstInstance`, remade streams, skipped release);
  sprites judged against their own quad conversion, never `gl_PointSize` (D15 "decided from the first proofs").

- Static scene geometry uses `core/scene_geometry.py`. Key the immutable triangle stream on `CornerShape.key`,
  independent of camera, lighting and surface response. The Y-up corner has a continuous metre grid across
  its curved join, tangents along +X and interpolated material weight. Reject collapsed float32 seams.
  `mesh_buffer_check.py --rounds static_scene` uses the shared camera projection and target clip. Compare
  the unfolded receiver, normals, roughness, contact darkening and reversed winding/normal controls.
  Orbit must upload no mesh. Retarget on
  detail or shape change and resend after loss. Cast shadows belong to E21's proof.

<a id="pb-e9"></a>
### E9 The block arena and pass blocks (D15 point 3; catalogue: [E9](../Reference/Primitives.md#e9))
- Contract: every block of a content lives in one `Dynamic` uniform buffer at `ubufAligned` offsets, written once per
  record by the fast path only; a pass binds at most 4 dynamic-offset blocks; C++ packs from reflected offsets (D15
  point 3 and choice D; N0.3 rule 5).
- Traps: mixing the fast path with batch updates on one buffer (D15 point 3); a block past `MaxUniformBufferRange`;
  Vulkan's dynamic-descriptor limit unchecked by QRhi (D15 point 3, `vulkan_device_facts`).
- Proof: standard; `mesh_buffer_check.py --rounds forms` (sixteen draws at sixteen offsets equal sixteen passes bit
  for bit); `tools/conventions_identity.py` records and compares what the Python packer packs.
- `mat3` and `mat3[]` are packed column-major from settings and f64 records.

<a id="pb-e3"></a>
### E3 Scene targets (D14, N3.1; catalogue: [E3](../Reference/Primitives.md#e3))
- Contract: targets are data (at most 4 colour attachments, one D32F depth, a sample request through
  `scene3d.scene_samples`); 64 px buckets, grow at once, shrink with two-bucket hysteresis, decided at the size edge;
  multisampled targets resolve first and depth through the core's nearest pass (D14 points 1, 2, 7, 8 and 10).
- Traps: unsynchronised colour resolve in every steady multisampled frame on Vulkan, hidden because the gate read
  back between records (audit 2 H1; `primeResolvesForPass`, `prime_control`); a cost round that cannot pass on OpenGL
  (audit 2 M1); an earlier `target_size` overriding a new program's (audit 2 M3); sampling a target before any pass
  drew it (audit 2 M4: only with `"previous_frame"`, never multisampled); per-axis re-bucketing (audit 2 L1); QRhi's
  depth resolve gives wrong values on both backends, so never `setDepthResolveTexture` (D14 point 10); a fast clear
  through the load op (D14 point 12, rejected: NaN after a capture on Vulkan); a one-sample multisampled object
  (Lessons).

- Limits: at most 128 passes, 32 storage buffers, 12 targets and 16 storage images a program (the missing-mesh mask is
  a bit set of the pass limit). A cube target (`"cube": true`, explicit square, one RGBA16F, exact) is E14's; every
  colour prime takes every layer.
- Proof: standard; `scene_target_check.py` (analytic nearest depth within 8.7e-8 against the sample-0 control, the
  clamp, the drag across bucket edges against the no-hysteresis control, `--rounds prime_control` on Vulkan alone,
  `cost_parts` at 4K; multisampled output judged repeat-relative, D14 point 8).
- Native OpenGL's odd-width `r16f` harness readback temporarily sets tight pixel packing while Qt executes
  the reads and restores the context's previous alignment. `scene_target_check.py --rounds r16f_readback`
  checks every pixel on odd and aligned widths.

<a id="pb-e10"></a>
### E10 Compute passes and storage (D16, N3.3; catalogue: [E10](../Reference/Primitives.md#e10), [E5](../Reference/Primitives.md#e5), [E11](../Reference/Primitives.md#e11))
- Contract: a compute entry is its own QRhi compute pass in the pass list, under a `frame` or a record `u32` trigger,
  with `fresh`; storage buffers and 2D or 3D images are `Static`, content-scoped, shared with draws; barriers come
  from each binding's declared access, checked against the pack's reflection; no readback but D4's pair self-check
  (D16 points 1 to 8; choices A, C, E, G).
- Traps: a program without storage keeps the earlier program's buffers (audit 5 M1); `fresh` per content restarts a
  stateful entry while its buffer is kept (audit 5 M2); one resource bound twice with two accesses in one entry (audit 5
  M3; QRhi keeps one access a pass); a trigger consumed by a record that dispatches nothing (audit 5 L2); work keyed on
  a field done before the texture it reads had arrived (R-302: a field entry also reruns when an item texture its
  field's entries sample changes); no byte bound on image storage (audit 5 L4); a resize's replaced buffer released
  inside the record that copied it (D16 "as built"); no indirect dispatch in QRhi 6.12 (D16 point 5); NVIDIA hid a
  missing barrier (Lessons).
- Proof: standard; `compute_pass_check.py` (every resource exact; the triggers: a re-record dispatches nothing and the
  `trigger_every_record` control integrates twice; two controls: `write_as_read` reports read-after-write, the
  single-pass pair write-after-read, each in its own Vulkan child; the pair-check kernel with its `precise`-dropping
  control; OpenGL judged by GPU time because barrier calls cannot be counted).
- Geometry is made once per key (D3: a geometry buffer from the activation's arena, uploaded once a key,
  `"<name>@previous"` for a rebase entry); a `"once"` entry's `"readback"` is reported in the state's `"check"`. Trap: a
  field only the core reads (a key, a `"when"`) is the program's read, never `unread`. Proof:
  `eb_core_check.py --rounds geometry readback` (both backends, each with its control).
- Buffer declarations are program-wide, including geometry buffers. Each compute entry binds only
  its own storage buffers, images, streams and meshes. The caps are in `compute_passes.h`. Proof:
  `eb_core_check.py --rounds compute_bindings` admits the Extruded Bubble drift graph, exercises the limits and
  counts clears and prefix copies during a resize.
- A compute entry whose bound geometry buffer does not hold the record's key resident is held. Its trigger is kept, so
  the steps it missed are applied once the key lands (`compute_geometry_holds`). The writer, owner and projection: D3,
  "Native record and route". Trap: a drift stream that carries only the steps since the route's last record loses steps
  the core never saw, so the stream is the whole window. Proof: `tests/test_native_eb_record_route.py`.

<a id="pb-e8"></a>

### E8 Stream ring (D15 point 7; catalogue: [E8](../Reference/Primitives.md#e8))
- Contract: not built; QRhi stays pending a materially measured case and lead admission. The stream-ring harness
  brackets each route with same-run resident floors, retaining raw milliseconds and the unchanged 0.05 ms admission
  signal. The floor-median drift sensitivity distinguishes a resolved result from a repeat-required one; p10/p90 tails
  and ratios remain descriptive (`mesh_buffer_check.py --rounds stream_ring`; [D15 point
  7](../Future_Work/Native_Core_P3_Decisions.md#stream-ring-floor-protocol)).
- Traps: building a native pair beside QRhi without the lead's line (checklist 15); `QRhiBuffer` has no `createFrom`
  in 6.12 (D15 point 2).
- Proof: both CPU and GPU median excesses must resolve below 0.05 ms against both bracketing floor medians for every
  route. A material median excess is actionable lead evidence; floor-median drift crossing the margin is
  inconclusive and requires a repeat under stated conditions. Tail spread alone does not gate median admission.
  Neither outcome admits a native pair. Missing native record counters fail; GUI wall time cannot substitute.

<a id="pb-e4"></a>
### E4 and E19 Bloom, HDR, OIT and the defocus layer (N3.4; catalogue: [E4](../Reference/Primitives.md#e4), [E19](../Reference/Primitives.md#e19))
- Built (D17; `native/core/src/post_stages.*`, `native/core/python/post_stage_check.py`; failed avenues: R-232).
  Declaring a stage: `native/core/README.md`. The defocus layer's mips use QRhi's `generateMips` (D17 choice G, this
  layer only); bloom and HDR chains never do.
- Contract: each stage is opt-in and absent from a mode that does not use it; OIT only where
  `PerRenderTargetBlending` is true, else the mode's sorted path, recorded once; revealage stored inverted as coverage
  (one clear value); bloom and HDR chains are one texture per level, our own downsample with `textureLod(..., 0)`,
  never `generateMips` (Research sections 8 and 9).
- Traps: levels of one texture rendered and sampled in one pass (checklist 5); blendability of RGBA16F and R16F is
  unchecked by QRhi, so the core checks `COLOR_ATTACHMENT_BLEND` at device creation; `independentBlend` is not enabled
  by Qt on an imported device; the transparent pass needs `primeDepthForLoad` (Research section 8); post
  effects work only from emitted light (Lessons); masks are per draw-buffer index (`Primitives.md` E19).
- Proof: standard; the harness proves the inverted coverage equal to the textbook revealage form on a known stack of
  layers; bloom cost per pass on the GPU timer.

<a id="pb-e21"></a>
### E21 Shadows (N4.h, N4.l; catalogue: [E21](../Reference/Primitives.md#e21))
- Built: Exploding Tiles' planar shadows (program data; `transition_route_check.py`) and the fitted light's view with
  its two maps (Vulkan only): Waveform's key light uses the light map, Extruded Bubble's Canopy Cut the depth map
  (`extruded_bubble_shelf.py`). The directional silhouette is decided, not built.
- Contract: solid casters draw into a depth-only target (`ModeTarget` without colour) read by a comparing `PassSampler`
  (`less_equal` is lit); see-through casters into a mipped RGBA16F light map (`light_view_glsl.LIGHT_THROUGH_BLEND`).
  Both are laid by `light_fit.fit_light` (`on_floor=True` for a map that shadows a level floor alone: under a low light
  its texels stay square there; `receivers` cuts it to what can be shadowed), and read by `LIGHT_DEPTH_GLSL` or
  `LIGHT_THROUGH_GLSL`. Details: [the sheet](../Tasks/Design/N4_h_Shadows.md#what-is-built).
- Traps: lay a map that is read through its levels by whole blocks (`light_block`), or its soft edges creep; compare
  each tap at the receiver's own depth there (`lightSlope`) and no pipeline bias is needed, which is baked per pipeline
  and counts the depth format's own steps; no clamp-to-border, so the shader fades the map out at its edge; the swept
  screen-space Extruded cast stays rejected (`Primitives.md` E21; R-125 to R-128; Extruded Spectrum's optional flat
  floor strip is another thing: `Spec.md`, "Voxel Sphere orbit, authored alpha and Extruded shadow"); what stands
  outside the frame may throw into it, so a mode widens what it draws to cover the casters (Waveform:
  `waveform_plan.shadow_reach`).
- Proof: `shadow_map_check.py` for the pieces; no mode turns it on without its own review.
- A change to silhouettes, the bendable grid or Exploding Tiles owes: `n53_core_check.py` for soft, opaque and disabled
  shadow variants and foreground occlusion; for Membrane and Page Curl, wide and tall, finest and coarsest, edge-on,
  both orientations, progress 0 and 1, no seams and no per-frame mesh rebuild; for Exploding Tiles, overlapping shadows,
  zero particles and a budget-limited blast through `transition_route_check.py`. A new caster needs its own admission;
  no shared shadow pass without a second real use.

<a id="pb-e13"></a>

### E13 and E14 Planar reflection and the scene probe (N4.d; catalogue: [E13](../Reference/Primitives.md#e13), [E14](../Reference/Primitives.md#e14))
- Built: the scene probe, and the planar reflection as program data for Waveform's floor (an exact, mipped RGBA16F
  target with its own passes). Not built: wet-surface masks and the planar clipping, resize and failure-path boxes
  that `Primitives.md` E13 lists as open.
- Contract: a cube is six passes, one render target per face (`setLayer`); rough-receiver prefiltering is the core's own
  shader, never `generateMips`; the reflection lookup takes its uv from the main camera's clip position (Research
  section 15). A cube target (`"cube": true`), a pass's `"face"`, one prefilter step (`{"name", "prefilter": <cube>}`:
  probe.py's 32-tap cone per level and face into a stage cube, copied into the cube's level), a `samplerCube` with mips.
  A face holds OpenGL's cube-map rows on both backends: drawn through `uMatrix` from item pixels, or with `v_uv` (y
  down: OpenGL's NDC y is 1 - 2 v_uv.y).
- Traps: face orientation may be mirrored between OpenGL and Vulkan (read every face back on both first); a mirrored
  view reverses winding (set the cull face); `gl_FragCoord / resolution` has a different origin per backend;
  looking up a reflection by screen position instead of the reflected ray (Lessons).
- Proof: standard; the per-face colour readback on both backends; the planar clipping, resize and failure-path boxes
  that `Primitives.md` E13 lists as open. The probe's: `eb_core_check.py --rounds probe` (every face and level
  against a CPU twin of probe.py's chain; lookups at levels 0, 2 and 3 and across face edges; controls: swapped
  faces, a per-face box chain, a clamped read). Traps found there: a cube's layers left out of a layout prime
  (Vulkan VUID-vkCmdDraw-None-09600), a cube's mipped sampler refused as a defocus layer's.
- Extruded Bubble's cube backdrop writes colour and uses the face size for Ember Grain; its screen backdrop samples the
  shafts and writes colour and emission; both share the `EbFullscreen` layout.

<a id="pb-e24"></a>
### E24 Heightfields (N4.e; catalogue: [E24](../Reference/Primitives.md#e24))
- Built: the R32F float item texture, refused where the device does not filter 32-bit floats linearly; Neon Lake's
  basin reads its heightfield in the vertex stage (its mesh is the mode's own, not a primitive).
- Contract: vertex-stage sampling through the binding's `VertexStage` flag with `textureLod` or `texelFetch`; the
  heightfield is R16F or R32F read with `texelFetch`, so 32-bit float filtering is never required (Research
  section 16).
- Traps: a bare `texture()` in a vertex shader is not valid on Vulkan; no feature flag exists to gate on, so gate
  the format on the facts probe; a heightfield the host updates per frame counts in the per-frame budget.
- Proof: standard; the compute-write to vertex-read barrier is the same mechanism proved in N3.3 (Research section 16).

<a id="pb-e15"></a>
### E15 and E20 Volumes, fog and light shafts (N4.f, N4.k; catalogue: [E15](../Reference/Primitives.md#e15), [E20](../Reference/Primitives.md#e20))
- Built: the fog volume (a 3D storage image written by compute, read with `sampler3D`) in Waveform, and Extruded
  Bubble's light shafts. The fog march and reduced-resolution volumes are decided, not built.
- Contract: volumes are written by compute as a 3D storage image in one pass (D16), never per-slice rendering; sampled
  with `sampler3D`, `ClampToEdge` on all axes, `RGBA16F` or `R16F` with a linear sampler (Research section 17).
- Traps: `RenderTo3DTextureSlice` on Vulkan needs a 1.1 instance (the facts probe reads the adopted instance's
  `apiVersion`); a 3D texture cannot be multisampled; the fog's steady share must never be eroded (`Primitives.md`
  E15); the shaft source downsample reads a multisampled texture (resolve it first).
- Extruded Bubble's shaft blur uses two targets with matching content and allocation sizes. Each blur tap and the
  backdrop's final read clamp to content texel centres.
- Proof: standard plus the 3D slice-by-slice readback proved in N3.3 (D16 "3D storage images").

<a id="pb-e5"></a>
### E5 and E6 Motion blur and trails (N4.i; catalogue: [E5](../Reference/Primitives.md#e5), [E6](../Reference/Primitives.md#e6))
- Built as data on the core, no stage of its own.
- Contract: the velocity is two R16F attachments (QRhi has no RG16F), RGBA16F only if measurement shows two cost more;
  multisampled, it resolves through QRhi's average; the tile max is compute (trigger "draw") over a storage image in a
  format both backends list as load-store (Research section 14; D14 point 10). The post passes carry an
  `SRPSS_NATIVE_CORE` frame helper (`rendering/quick/scene3d/motion.py`: the core's target is flipped whole and its
  velocity y negated). A vertex stage
  writing its own clip depth after `uMatrix` ends with `native_clip_depth`'s line (Vulkan's depth is 0..w).
- Traps: a biased RG16 cannot encode zero velocity under one clear value; velocity averaged across an edge is wrong
  on Vulkan and arbitrary on OpenGL; a tile loop in one fragment pass starves the GPU (Lessons); a missing barrier
  hidden by the vendor (Lessons).
- Proof: standard; the D5.6 row 13 control: unused widened channels filled with non-zero values in a test.
- A change to velocity, trail draws or tile particles owes, in `transition_route_check.py`: stationary and moving
  neighbours going opposite ways and a fast object near an edge (a flipped vertical velocity must be caught); stationary
  pixels, ghost order and endpoints; motion on and off at card size and 4K; unused widened channels poisoned; old trails
  never survive the run.

<a id="pb-e11"></a>

### E11 Compacted populations (N4.c; catalogue: [E11](../Reference/Primitives.md#e11))
- Built (`compute_pass_check.py --rounds indirect`); high potential.
- Contract: QRhi's `drawIndirect` over a compute-written command; "draw the maximum, cull in the vertex shader" only
  for a backend without `QRhi::DrawIndirect` (D15 point 6; D16 point 2). The storage state's device facts
  (`draw_indirect`, `draw_indirect_multi`) answer the admission and the draw forms alike; the harness control
  `hide_draw_indirect` refuses the indirect population with its reason while the direct one draws.
- Traps: the compute-written commands are the mode's own trusted output, unchecked by the core (D16 "as built"); a
  `firstInstance` in a command is legal on Vulkan only with `drawIndirectFirstInstance` (D15 point 6); compact only
  when the pool is large (Lessons).
- Proof: standard; the indirect population equal to the direct one (`compute_pass_check.py`); the harness at one
  million sprites, the indirect draw against the cull path, same pixels, cost recorded.

<a id="pb-e12"></a>
### E12 Ribbons and strips (N4.b; catalogue: [E12](../Reference/Primitives.md#e12))
- Built as program data in Waveform Ribbon (mode id `waveform_ribbon`, `waveform_check.py`): the body, light and strays
  through the topology rule, no stage of its own.
- Contract: triangle lists or degenerate strips, never a restart index; no wide lines; lines and points are instanced
  quads (Research section 18; D15 point 5).
- Traps: OpenGL restarts every topology, Vulkan only strips; interpolants clamped before `exp` and history shape
  band-limited (Lessons).
- Proof: standard; sprites against their own quad conversion.

<a id="pb-e16"></a>
### E16 and E17 Per-run fields: the edge field and the propagation field (N4.g, N5.2g; catalogue: [E16](../Reference/Primitives.md#e16), [E17](../Reference/Primitives.md#e17))
- Built; used by Edge Bloom and Capillary Bloom. A transition's preparation run as an async job (D9, class (a)).
- Contract: a field is an item texture the core makes from a recipe (`mode.field(recipe, packs, blocks, pixels=,
  size=, deadline_ms=)`): a flat list of compute dispatches over named recipe images (r16f, r32f, rgba16f, rgba32f),
  in the Python owner's order exactly, each dispatch a baked compute pack and an std140 block Python packs
  (`rendering/quick/scene3d/native_fields.py` holds the builders: `edge_field_recipe`, `propagation_recipe`). The core
  admits a recipe by the packs' reflection (compute stage, set 0, at most one uniform block, a block's bytes the
  reflected size up to its 16-byte rounding, an image bound by name with its format and an access its qualifiers
  allow, samplers only on the input, unknown or unbound names refused) and refuses past its limits (8 packs, 64
  blocks of 4 KiB, 8 images, 512 dispatches, 4 outputs, 8192 texels a side, 256 MB); outputs are rgba16f, rgba32f or
  r32f, distinct and never the input (`field_recipe_check` is the admission alone).
- One recorder, two forms: on Vulkan the job service records the recipe on its own QRhi (the job uploads its input
  photo from `pixels`, so it never waits on the frame's upload) and publishes the outputs together; OpenGL, a failed
  job service, or a job past its deadline records the same dispatches in the frame at the input's commit. The
  deadline is the core's (`deadline_ms`; the layer passes `FIELD_DEADLINE_MS`, one second); while a
  deadline job is in flight the source records every frame. A generation that fails is not retried.
- The ready edge: `NativeMode.on_textures_ready(callback)` (GUI thread) names the textures each commit made ready. The
  layer keeps the old picture until every field of the run is in; the run waits at its first place and begins with its
  first drawn frame, as every run does (`TransitionRun.waiting`); the layer removes the fields at the run's end. R32F is
  an item-texture format (no mips).
- Traps: the core's rows run top first, so a fragment that differentiates a field with `dFdy` takes the measured sign
  under `SRPSS_NATIVE_CORE` (Capillary: +1; -1 put up to 140 levels on its front); the two APIs' compute round r16f
  stages apart by a hair, which a threshold or hysteresis turns into a few texels (Edge Bloom's contours at fine
  detail), so judge such a fragment's rule (b) with a guarded class, never by retuning the field; QRhi has no RG
  formats (the flood is rgba32f, N1.7); a run's first effect frame on a cold driver cache creates its graphics
  pipeline on the render thread (31 ms at 4K, once per install and driver: N3.6's warm-up policy owns it).
- Proof: standard; `native/core/python/field_check.py` (the job form equal to the in-frame form on Vulkan, OpenGL
  in-frame, the deadline's fallback at 1 ms, the ready edge once and nothing recorded at rest, retirement to zero,
  synchronisation validation with shader accesses clean), then `transition_route_check.py`'s field variants, and
  `--cost`, which also times a run's start frames and its fields' ready time.
- A change for a demonstrated consumer defect owes: `edge_field_recipe` / `propagation_recipe` traced through
  `field_recipe.cpp` and `job_service.cpp`; blank, asymmetric and thin diagonal images with border seeds; a source
  changed mid-build must not publish the earlier job; resize and cancellation; `tests/test_native_field_recipe.py`,
  `field_check.py`, one build per valid input and the worst frame at 4K.

<a id="pb-e28"></a>

### E28 and E29 Backdrop pyramid and the background layer (D7, D13, N5.7; catalogue: [E28](../Reference/Primitives.md#e28), [E29](../Reference/Primitives.md#e29))
- Contract: the pyramid is built from the core's background layer texture only when changed and only while demand is
  above zero, within 0.3 ms at 2560 x 1440 and 0.6 ms at 4K; the photo upload is an async job (D7; D13 point 4; D9).
- Traps: the protected clip and background commits are never retuned.
- Proof: standard; `backdrop_pyramid_check.py` and `background_layer_check.py` (one build per photo or dimming
  change, demand 0 builds nothing); the levels' pictures: `tools/visualizer_replay/backdrop_keys.py`.

<a id="pb-e1"></a>
### E1 and E27 The item quad, the composite and the program cache (D5.2; catalogue: [E1](../Reference/Primitives.md#e1), [E27](../Reference/Primitives.md#e27))
- Contract: each surface reaches the window as a texture provider the composite samples; Qt applies clip, opacity and
  batching; every state combination is a pre-built pipeline warmed gradually (`Primitives.md` section 4).
- Traps: release timing (`QRhi::finish()` only outside a frame); a hidden host not calling the product's
  Quick configuration (checklist 10).
- Proof: standard; `composite_check.py` (texels one to one, the clip contract).

<a id="pb-abi"></a>
## 4. Targets, programs and ABI contracts

- **A record's `"when"`** (a u32) skips a draw or a defocus step at 0 (never a bloom or an environment step: what they
  make is read later); the program puts it on every entry of the absent work (`eb_core_check.py --rounds skip`).
- **Persistent targets.** A target declaring `"persistent": "<record u32 field>"` keeps its content across records,
  keyed by that field. Its passes are consecutive draw passes without `"when"`. The record keeps that run whole (nothing
  cleared, nothing recorded) while the target holds its last drawn run (same build, allocation generation and content
  size) and the key equals the value that run was drawn at; otherwise it draws it whole. The key is a pure function of
  everything its passes read that the core does not track itself (a record is a stateless projection of one frame, so no
  counter: a crc32 of the inputs' exact values). Keyed by value, never by a change flag: the render thread draws the
  latest record, so a flag on a replaced one would be lost. Single-sampled, no mips, no `previous_frame`, not a cube, no
  transparency target. Counted: `mode_persistent_runs_kept`, `mode_persistent_runs_redrawn`; a run with a refused draw
  holds nothing. Limit: the hold is noted when the run is recorded, so a submit Qt drops without a device loss would
  leave it claiming content (none seen). Equal to the bit only for a reader that meets the same pixels, one sample and
  shading rate: kept for a scene of several samples, Rain Slick's stones moved one pixel at an odd size and none at 4K,
  so prove it at both. Proof: `eb_core_check.py --rounds persistent`.
- A pass takes at most 16 samplers (`kMaxPassSamplers`); 17 are refused at the parse.
- A hidden host's Qt Quick target is cleared each frame to a transparent window colour, as a window's swapchain image
  is. Preserved, a pixel an item left below alpha 1 summed its light frame after frame (a white band and a colour
  fringe); stores taken from a transparent root before ABI 62 hold that sum. The host primes it before each Qt Quick
  pass, or synchronisation validation reports a write-after-write (`primeColorForClear`).
- **Clears.** On Vulkan a one-sample scene target, and the surface, is cleared as its first run's pass begins, on a
  render target that does not preserve, with a barrier before it (`clearingRenderTarget`, `primeForClear`; `targets.h`
  states the rule): .09 to .20 ms a frame at 4K. Nothing is ever left uncleared, so a pass that discards, blends, masks
  or draws nothing declares nothing. A draw still clears a cube, a transparency target, several samples and attachments
  whose clear colours differ or are not 0 or 1 (`scenePassClearColour`): give a target's attachments one clear colour
  where the picture allows. Controls `scene_clear_draw`, `surface_clear_draw`; proof `spared_work_check.py --rounds
  clears`. An upscale step may be the first to write its out where that has one attachment, no depth and no levels.
- An upscale step may name DLSS's `model` by NVIDIA's letter ([DLSS's models](Upscalers_DLSS_FSR.md#dlsss-models)). A
  storage image two stages of one run sample needs the core's own barrier into both (`takeSharedReads`), because Qt's
  names the earlier stage only. The device asks for `VK_KHR_compute_shader_derivatives` where offered (FSR uses it).
- `composite_mode_texture` and a field's `pixels` hold a `bytes` object of 256 KB or more instead of copying it and give
  it back on the GUI thread: never change it in place. `content_status()`'s `program_drawn` says whether the content's
  own program was drawn; until then the core keeps the last picture and the owner of a clock waits.
- A mesh draw is counted (`count_scene_passes`) by queries inside its own commands, fragments only: Vulkan forbids
  vertex or primitive counts there. Controls `device_without_upscaler_extensions` and `skip_mesh_reads_ready` take a
  rule away so that a check can fail. A texture an ordinary pass samples too costs a mesh pass a barrier every record;
  it does not show in timing, so it stays.
- `mode_shaders_ahead(packs)` unpacks the shaders of a program about to be given, on the caller's thread without
  Python's lock (`ShadersAhead`, `mode_program.h`); `native_route.prepare_mode` asks on the pool, the item's program
  takes what is there. The process holds one set.
- **The interface thread's time counts like the card's**: Qt delivers the next frame's request on it, so a record that
  takes most of a picture's time loses pictures with card and processor far from full (R-320). Keep what holds while the
  camera holds, and count a picture's calls in a test (`tests/test_native_waveform_route.py`).
- An upscaler writes the card's pixels only. Its out is allocated in steps of 64 and what lies beyond the card is the
  clear colour: a program whose bloom reads there lays the picture's edge itself (Concrete Rain's `open`), or the first
  rows' glow is short.
- A pass under VRS that keeps to the scene's own pixels (`srpssItemOnly`) is asked by a block's middle, which on a card
  of odd size lies on the edge: the rule is `>`, not `>=` (`spared_work_check.py --rounds rates`). Test a mode with VRS
  at an odd width.
- Extruded Bubble uses depthless near shell and cluster fragments with the same hit and discard rules (the depth-backed
  variants still write fragment depth). Its five traced-glass passes share the `EbGlass` block: binding 8 is the probe
  sampler, 6 and 7 the bead state and wakes. The layered probe geometry shader stays on the HLSL readiness ratchet.
