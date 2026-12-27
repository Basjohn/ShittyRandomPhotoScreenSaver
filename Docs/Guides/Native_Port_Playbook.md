# Native port playbook

Consolidated 15 Nov 2026 from decisions D12 to D16 (`Docs/Future_Work/Native_Core_P3_Decisions.md`, "Decisions" below),
the five checkpoint audits of 15 Nov ("Audit n"; their fixes are in the decisions' "As built" records, and the closed
report is in git history, `git show 66e64a363:Docs/Future_Work/Checkpoint_Audits_Nov15.md`), the verified Qt 6.12 facts
(`Docs/Future_Work/Native_Core_QRhi_Research_N3.md`, "Research Qn / section n"), the "3D foundation lessons"
(`Docs/Reference/Transitions.md`, "Lessons"), `native/core/README.md` ("How a new mode is built") and `Current_Plan.md`
item 8b's N3.4 and N4 decisions of 15 Nov ("Plan"). It decides nothing: every rule here is cited, and the cited text
wins when the two differ. D17 describes the N3.4 stages; the live follow-ups are in Plan N3.4.

## How to use it

**This is for porting something that already has a picture.** New work has none to match and no OpenGL side: it uses the
port checklist (section 1) and its primitive's own section here, and its whole proof is the [shared proof for primitive
sheets](../Tasks/Design/README.md#shared-proof-for-primitive-sheets).

A port brief names the sections it uses ("follow Native Port Playbook: the port checklist, the standard proof, E3 and
E10") and does not restate them. The catalogue entry for each primitive (what it is for, who uses it, today's
numbers) is `Docs/Reference/Primitives.md`; each section below links to its entry. A trap is a defect class an audit
found in this kind of code: the port proves it absent, with the negative control that fails without the fix.

## 1. The port checklist (every native port obeys these)

1. **A limited Python API in `module.cpp`.** The core's Python face is small; no Python slot on the core's threads, no
   call with a Python thread state (D5.4, `Primitives.md` section 4; the thread probe, Handbook section 8).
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
   per subresource: one texture per mip level, six passes for a cube (Research sections 9 and 15; Plan N3.4).
6. **Validation reports a message id at most 10 times per process.** A negative control uses up its id's ten, so each
   control runs in its own process; a clean phase proves a hazard absent only before any control of its process
   (D16 audit 5 M4; audit 5 "as built").
7. **No by-value array arguments in shaders**: SPIR-V copies the array whole per call (Spline Curve 1.97 ms against
   0.030 ms). `tests/test_native_devcurve.py` scans for it; the scan must cover every product shader, including the
   transition fragments baked from Python strings and non-literal sizes (D12 "As built: Spline Curve"; audit 3 L1).
8. **Integer hashes and uv from the pixel.** Float `fract(sin())` hashes seam and flip by backend; take uv from
   `floor(vUv * u_target_px)` and a row or column key through integers (D13 "As built" N5.2a and N5.2b; Lessons;
   R-94). The same holds for any hash a mode already ships (N5.4: Waveform's glint cells lit differently per API).
   **Half floats overflow per API**: an additive write stack (lights, a reflection's summed alpha) that passes 65504
   goes infinite in OpenGL's 4x resolve where Vulkan's stays finite, and a bloom spreads it into squares; cap each
   write (hue kept) in the shared shader. **Hard cuts flip by compiler rounding** (a fog ground plane flipped whole
   cell rows): a short continuous fade, never a tolerance (N5.4, 22 Nov).
9. **Judge pixels only through the shared tolerance**, `tools/pixel_tolerance.py`: exact everywhere, the one-level
   class only through a mask derived from the reference, scatter and ties with measured caps, flips named by a
   decision. Never a histogram ("within 1 level") (D12 "The pixel tolerance"; audit 3 M1; audit 4 M2; audit 1 L1).
   A scene whose edges run along rows of pixel centres (ribbons) flips whole rows, so pixel counts cannot bound it:
   `pixel_tolerance.FrameStatistics` (mean, signed mean, share 2-3 levels, share past 3) with bounds 1.5x the clean
   worst, every control failing (N5.4).
10. **The hidden-host owner list in `tests/test_quick_backend_owner.py`**: a new hidden host or a changed Quick
    graphics configuration is entered there, and a hidden host calls the product's Quick graphics configuration
    (`Docs/Guardrails/Agent_Worktree_Rules.md`, Environment; the test is the list).
11. **Cost by absolute times**, GPU median and p90 per pass over at least 90 frames on the GPU timer, the GPU state
    recorded (`nvidia-smi`, other processes, the display state); timing and cost run as soon as they are due (run under
    the operator's own load; never wait for a "quiet machine"); rerun only a figure that fails and whose recorded
    conditions show load from another run (D14 point 13; D16 "Cost"; Lessons "Measuring"; memory notes on display
    state).
12. **Declared data, one owner per name.** Every member, count and selector is filled by name from exactly one of the
    core's conventions, the settings or a record field; unknown, unfilled and doubly owned names are refused with a
    reason (D12 point 2; D15 point 1). A record field fills a block member or a stream, never both.
13. **Nothing at rest, retirement to zero, lost-state edge.** Nothing is recorded or dispatched for a re-record of the
    same frame; everything is released with the content on the render thread; a content made again tells its owner
    once (D14 point 3; D15 point 2; D16 point 7 and choice I).
14. **Anything that appears or disappears fades**; a refused frame keeps the last drawn one (D12 point 5).
15. **A native route beside QRhi needs the lead's line first**; agents stop and report the measurement (Handbook section
    8; D15 point 7; D16 point 5). New work owes it no OpenGL twin; where it replaces something OpenGL draws today,
    today's route stays as OpenGL's.
16. **Convert the Python shader first**, in the Python renderer, with stills before and after; the core then draws the
    same file, and parity is judged against that conversion (D15 point 5, choice F).
17. **Formats and conventions**: no RG16F, RG32F or R11G11B10F in QRhi (widen, or two R16F, Plan formats box and
    Research section 14); no 64-bit shader types (D4); no restart index, wide lines or point sprites (Research section
    18; D15 point 5); one clear value for every attachment (Research section 8); no clamp-to-border (Research
    section 13); core targets top-left, Y down, one correction at upload (`Primitives.md` section 7, Portability).
    **Check row order before the first parity figure**: the core draws its targets top row first, Python bottom
    first. Under multisampling a whole-frame flip mirrors the sample pattern, so every slanted edge differs by a
    quarter of its contrast and bloom carries it further (N5.2c's and N5.2d's edge flips, N5.4's left-edge bloom,
    22 Nov). Every program draws in the core's one row order (ABI 51 removed N5.4's `scene_rows: "up"`, the
    Python-order exception, once the Python renderers retired; `tests/test_native_row_order.py`), so such flips are
    judged by rule (b) and the mode's own references; a transition may admit them as a guarded class.
18. **Registration comes last.** Offering a mode on a backend (`GENERIC_MODE_SETTINGS`, the descriptor's
    `renderer_backends`) is the port's last code step, after rule (a) and rule (b) pass
    (`Visualizer_Proofs.md`). Layer T needs the registration to time the native path, so the lead
    registers it in the main checkout uncommitted, runs layer T (its Vulkan live run is also the D10 rehearsal), and
    commits the registration once T passes. A commit that registers before rule (b) passes is held out (D10).

## 2. The standard proof (named "standard" in each section)

The full method across logic, pixels, timing and cost, and how much of each to run for a port or an optimisation,
is in `Visualizer_Proofs.md`.

Every port, on the primitive's own harness in `native/core/python/*_check.py`, on OpenGL and Vulkan in a hidden host
(`Docs/Guardrails/Agent_Worktree_Rules.md`; `Handbook` section 8):

- Rule (a): the native OpenGL result against the Python renderer. Rule (b): Vulkan against native OpenGL. Both through
  the shared tolerance (checklist 9) with the mask named: the translucent pixels found by drawing the reference over
  two backgrounds or from its own alpha, or the pixels a blended layer sums into; float textures judged by their own
  ulp (D12 "The pixel tolerance"). Bounds are the measured worst times 1.5, stated beside their measured reasons.
- A Visualizer mode: owner-level parity on recorded music, logic, timing and cost; `Visualizer_Proofs.md`
  owns the method. It is not repeated here. With the Python
  renderer gone, a mode's own harness (`spectrum_check.py`, `devcurve_check.py` and the modes built on it) proves the
  item's contract on the product route's delivered records (`delivered_records.py`); its blocks, pixels and Vulkan
  against OpenGL are the stored baselines' and `native_stream_player.py`'s. A transition:
  fidelity and performance only (that guide's section 3, "A transition port"), never the mode method.
- Negative controls for every rule, each seen failing on the broken form (a one-level shift on every pixel, a fixed
  artefact, the wrong order, the skipped release); `tests/test_pixel_tolerance.py` holds the tolerance's own.
- Vulkan validation with synchronisation checks and the shader-access opt-in: `syncval_shader_accesses_heuristic` is
  off by default in the layer and enabled for the harness through `VK_EXT_layer_settings`; without it a control
  reports nothing and a clean run proves nothing (D16 audit 5 "as built"). Consecutive records with no readback
  between them: a harness that reads back between records hides a missing barrier (audit 2 H1).
- Nothing at rest, no object or allocation over a steady minute (a remade-streams control must fail), retirement to
  zero with a skipped-release control (D15 "proof"; D16 "proof").
- Cost once, without the validation layer (it distorts GPU times), with the GPU state recorded (checklist 11).
- A port's core change is additive: a new path, key or flag that only the port's own content asks for, so every
  existing user (accepted modes, transitions) stays byte for byte on its current path and needs no re-proof.
  Changing what an existing shared path does for its current users is the lead's decision first, never a port's.
- The earlier harnesses rerun unchanged only where the port's change reaches them (D15 choice C, narrowed by the
  regression-guard rule, `Visualizer_Proofs.md` section 8): the harness of every primitive or core path
  the port's C++ touches, named with the reason in the report. A data-only port reruns none but its own; all of them
  only after a change to a path every mode shares (the generic content, the route, the packet ABI's layout).
- Run each negative control in its own process (checklist 6).

### 2.1 How much a port proves

The proofs themselves are in [Proving a Visualizer Change](Visualizer_Proofs.md). A port needs more than a later change:

- **All C++ first, then one build** and at most one fix build. No proof runs before the module that merges is built;
  until then its tests, the harness rounds of what was touched, and a 30 s look at the mode. The build count never bends
  the design: a defect is mended at its owner, never by a workaround in Python, and what a change replaces goes with it.
- **Material:** the three 60 s takes `ragdoll_quiet_intro_loud_end1`, `human_heavy1` and `nightsolong_acousticsoft1`,
  from a cold start, frozen settings, each reaction mode by itself, each half reported by itself: adaptive state drifts
  late. The 5.5 s Studio clip is a look during development, never a proof.
- **Reactions:** every input of every take, once. A fix is confirmed on the runs that showed the fault plus one other.
- **Pictures:** one whole take for each reaction mode, and from the other takes windows chosen by the record's extremes
  (`tools/visualizer_replay/coverage_windows.py`), at least one from the last 15 s of each. A window starts drawing
  early enough to fill what the card remembers (ribbons, rings, blur); its simulation always runs from the first input.
- **The mode's own response tool,** before against after, for each reaction mode; it runs beside the reactions.
- **Smoothness** once, at acceptance; **cost** per pass at 2560 x 1440 and 4K, on both backends.
- What places a draw in its window (the quad matrix, a target's size) is not in the record, so only pictures prove it.
- **Neon Lake, Extruded Spectrum and Sphere** (operator, 28 Nov) exist to prove primitives: a reasonable likeness is
  enough and a gain in the picture is welcome, named in the plan with a before and after. Extruded Spectrum's reaction
  keeps its full weight. Nothing half-built is excused by this.
- Before the long set the agent reports its runs and minutes, and the lead approves it in one message.

### 2.2 A transition port

Fidelity and performance, nothing else (operator, 21 Nov): no recorded takes, no reactions, no response tools.

- **Fidelity:** `native/core/python/transition_route_check.py`, the whole duration and several pairs of pictures. Rule
  (a) is judged against stored Python frames (`transition_references.py`; a missing or changed one is refused, never
  drawn in its place), rule (b) is Vulkan against OpenGL. The tolerances have names, each with its reason and its
  measured worst in the harness (`N52C_*`, `N52D_EDGE_FLIPS_*`, `JIGSAW_RULE_A`, `BLINDS_FLAT_RULE_A`, `BEAM_RULE_B`).
  They admit the flips two rasterisers make on moving edges. A shifted piece, a patch, a colour shift or a streak across
  the motion fails.
- A pose that is degenerate in itself (a slat exactly edge-on) is checked beside it, never excused by a wider bound.
- A vertex stage that writes its own clip depth ends with `native_clip_depth`'s line: Vulkan's depth is 0 to w, OpenGL's
  -w to w. Without it half of every slab was cut away.
- A transition need not match Python 1:1 (operator); exactness past the guarded bounds is not chased.
- **Performance:** cost per record at 2560 x 1440 and 4K (`--cost`, Crossfade the control), then one native Vulkan run
  (`tools/preflip_pack.py --rows "transition/<id>/*" --name POST --backend native-vulkan
  --app-arg=--graphics-backend=vulkan`). It passes with no gap over 33 ms inside a run; its frame rate is not the figure.
- A transition is offered on Vulkan when both hold.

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
  (8 Dec: Waveform's floor pre-pass bound its reflection mipped as `uReflection` and unmipped as the unread
  `uSpecular`, so OpenGL's Fullscreen floor read the reflection without mips: sharp stacked copies of the ribbons). A
  pass declaration refuses it (`rendering/native/mode.py`); an unread placeholder takes the bound texture's own state.
  The core's sampler parse (`mode_program.cpp`) does not repeat the refusal: Python declarations are its only
  producer, and the core builds one `QRhiSampler` per declared sampler (audit, 8 Dec: no core-built binding pairs one
  texture with two states).
- Proof: standard; `fullscreen_pass_check.py`, `transition_route_check.py` (rule (a) exact for the seven, scatter caps
  per D12), textures' lifetime counts (`composite_live`).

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

- N6.2 static geometry uses `core/scene_geometry.py`. Key the immutable triangle stream on `CornerShape.key`,
  independent of camera, lighting and surface response. The Y-up corner has a continuous metre grid across
  its curved join, tangents along +X and interpolated material weight. Reject collapsed float32 seams.
  `mesh_buffer_check.py --rounds static_scene` uses the shared camera projection and target clip. Compare
  the unfolded receiver, normals, roughness, contact darkening and reversed winding/normal controls.
  Orbit must upload no mesh. Retarget on detail or shape change and resend after loss. This analytic
  contact check leaves cast shadows to the directional-shadow proof.

<a id="pb-e9"></a>
### E9 The block arena and pass blocks (D15 point 3; catalogue: [E9](../Reference/Primitives.md#e9))
- Contract: every block of a content lives in one `Dynamic` uniform buffer at `ubufAligned` offsets, written once per
  record by the fast path only; a pass binds at most 4 dynamic-offset blocks; C++ packs from reflected offsets (D15
  point 3 and choice D; N0.3 rule 5).
- Traps: mixing the fast path with batch updates on one buffer (D15 point 3); a block past `MaxUniformBufferRange`;
  Vulkan's dynamic-descriptor limit unchecked by QRhi (D15 point 3, `vulkan_device_facts`).
- Proof: standard; `mesh_buffer_check.py --rounds forms` (sixteen draws at sixteen offsets equal sixteen passes bit
  for bit); the Python packer is the oracle (`tools/conventions_identity.py`).
- ABI 45 packs column-major `mat3` and `mat3[]` from settings and f64 records. The
  [matrix proof](../../.artifacts/evidence/native_core/n5_6/20261123_abi45_matrix_and_targets/report.md)
  checks reflected column stride, invalid-input refusal and shader readback on both APIs.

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
- ABI 42 (N5.6): at most 6 targets and 48 passes a program (the missing-mesh mask one bit a pass); a cube target
  (`"cube": true`, explicit square, one RGBA16F, exact) is E14's. Every colour prime takes every layer.
- ABI 65: at most 128 passes, 32 storage buffers, 12 targets and 16 storage images a program, sized for the planned
  primitives ([N4.h](../Tasks/Design/N4_h_Shadows.md)); the missing-mesh mask is a bit set of the pass limit.
- Proof: standard; `scene_target_check.py` (analytic nearest depth within 8.7e-8 against the sample-0 control, the
  clamp, the drag across bucket edges against the no-hysteresis control, `--rounds prime_control` on Vulkan alone,
  `python_cost` and `cost_parts` at 4K; multisampled output judged repeat-relative, D14 point 8).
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
  stateful entry while its buffer is kept (audit 5 M2); one resource bound twice with two accesses in one entry
  (audit 5 M3; QRhi keeps one access a pass); a trigger consumed by a record that dispatches nothing (audit 5 L2);
  work keyed on a field done before the texture it reads had arrived (R-302: since ABI 64 a field entry also reruns
  when an item texture its field's entries sample changes); no
  byte bound on image storage (audit 5 L4); a resize's replaced buffer released inside the record that copied it
  (D16 "as built"); no indirect dispatch in QRhi 6.12 (D16 point 5); NVIDIA hid a missing barrier (Lessons).
- Proof: standard; `compute_pass_check.py` (every resource exact; the triggers: a re-record dispatches nothing and the
  `trigger_every_record` control integrates twice; two controls: `write_as_read` reports read-after-write, the
  single-pass pair write-after-read, each in its own Vulkan child; the pair-check kernel with its `precise`-dropping
  control; OpenGL judged by GPU time because barrier calls cannot be counted).
- ABI 42 (N5.6): geometry once per key (D3 as built: a geometry buffer from the activation's arena, uploaded once a
  key, `"<name>@previous"` for a rebase entry); the check readback (a `"once"` entry's `"readback"`, reported
  in the state's `"check"`). Trap: a field only the core reads (a key, a `"when"`) is the program's read, never
  `unread`. Proof: `eb_core_check.py --rounds geometry readback` (both backends, each with its control).
- ABI 44 (N5.6): buffer declarations are program-wide, including geometry buffers. Each compute entry binds only
  its own storage buffers, images, streams and meshes. The caps are in `compute_passes.h`. Proof:
  `eb_core_check.py --rounds compute_bindings` admits the Extruded Bubble drift graph, exercises the limits and
  counts clears and prefix copies during a resize.
- ABI 46 (N5.6): a compute entry whose bound geometry buffer does not hold the record's key resident is held. Its
  trigger is kept, so the steps it missed are applied once the key lands (`compute_geometry_holds`). The worker
  writer, main-process owner and projection are in D3's "Native record and route" as-built note. Trap: a drift stream
  that carries only the steps since the route's last record loses steps the core never saw, so the stream is the
  whole window. Proof: `tests/test_native_eb_record_route.py`.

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
- Status: source audit and native repair proofs complete (D17; `native/core/src/post_stages.*`; harness
  `native/core/python/post_stage_check.py`). The remaining OpenGL defocus investigation is non-blocking
  (operator, 16 Nov 2026); each consumer still proves its own parity, lifecycle and measured cost. Detailed stats,
  controls and failed avenues remain in R-232. Declaring a stage: `native/core/README.md`.
- Note: as built, the defocus layer's mips DO use QRhi's `generateMips` (D17 choice G, this layer only); bloom and
  HDR chains never do.
- Contract: each stage is opt-in and absent from a mode that does not use it; OIT only where
  `PerRenderTargetBlending` is true, else the mode's sorted path, recorded once; revealage stored inverted as coverage
  (one clear value); bloom and HDR chains are one texture per level, our own downsample with `textureLod(..., 0)`,
  never `generateMips` (Plan N3.4; Research sections 8 and 9).
- Traps: levels of one texture rendered and sampled in one pass (checklist 5); blendability of RGBA16F and R16F is
  unchecked by QRhi, so the core checks `COLOR_ATTACHMENT_BLEND` at device creation; `independentBlend` is not enabled
  by Qt on an imported device; the transparent pass needs N3.1's `primeDepthForLoad` (Plan; Research section 8); post
  effects work only from emitted light (Lessons); masks are per draw-buffer index (`Primitives.md` E19).
- Proof: standard; the harness proves the inverted coverage equal to the textbook revealage form on a known stack of
  layers (Plan N3.4); bloom cost per pass on the GPU timer.
- ABI 42 (N5.6): a pass's `"when"` (a record u32) skips a draw or a defocus step at 0 (never a bloom or an
  environment step: what they make is read later); the program puts it on every entry of the absent work. Proof:
  `eb_core_check.py --rounds skip` (the frame equals the program without the layer; control: the program-only
  form still draws).
- ABI 60 (8.W, the Waveform floor cache): a target declaring `"persistent": "<record u32 field>"` keeps its
  content across records, keyed by that field. Its passes are draw passes without `"when"`, consecutive (one run a
  record); the record keeps that run whole (no begin, no clear, nothing recorded) while the target holds its last
  drawn run (the same build, allocation generation and content size) and the key equals the value that run was drawn
  at, and draws it whole otherwise (a new build, a device rebuild, a reallocation or a resize never leaves it empty or
  stale). The key is a pure function of everything its passes read that the core does not track itself (a record
  is a stateless projection of one frame, so no counter: a crc32 of the inputs' exact record values; the core
  tracks the size, the allocation and the build). Keyed by
  value, never by a change flag: the render thread draws the latest record, so a flag on a record a newer one replaced
  before any draw would be lost. Single-sampled, no mips, no `previous_frame`, not a cube, no transparency target of
  it; a still draws it every record. Counted: `mode_persistent_runs_kept` and `mode_persistent_runs_redrawn` (drawn
  for what it lost, its key unchanged). Proof: `eb_core_check.py --rounds persistent` (kept over records and across a
  settings change at one key, redrawn at a new key and at a resize within and past its bucket; control: undeclared,
  the target is cleared by its run). A run with a refused draw (or a source gone) holds nothing and is drawn whole
  again. Limit: the hold is noted when the run is recorded; a submit Qt drops without a device loss would leave it
  claiming content (none observed; a device loss rebuilds and holds nothing). Trap: before ABI 60 a `when`-skipped
  pass's target was still begun and cleared. Trap: to the bit it holds only for a reader that meets the same pixels, one
  sample and shading rate. Kept for a scene of several samples, Rain Slick's stones moved one pixel in 24 pictures at an
  odd size and none at 4K (27 Dec): prove it at both.
- ABI 61 (8.W): a pass takes at most 16 samplers (`kMaxPassSamplers`, was 8: every device's per-stage minimum), so
  the Waveform floor reads its cache's four attachments beside its eight maps; 17 are refused at the parse.
- ABI 62 (8.3): a hidden host's Qt Quick target is cleared at every frame to a transparent window colour, as a
  window's swapchain image is (`createColorTarget`'s `qtQuickTarget`). Trap: before 62 it was preserved, so under a
  transparent root a pixel an item left below alpha 1 summed its light frame after frame (Neon Lake's sky glow plus or
  minus the dither saturated to a white band and a binary colour fringe; alpha converged to 254 or 255). Stores and
  stills from a transparent root before 62 hold that sum. The core's own targets stay preserved (rule B, but for
  the run that clears them, ABI 96 below). Trap: a
  non-preserving target begins its pass from UNDEFINED with no external dependency (Qt's defect B), so 62's target
  raised a WRITE_AFTER_WRITE on every hidden-host frame under synchronisation validation until the host primed it
  before each Qt Quick pass (`primeColorForClear`, 19 Dec).
- ABI 96 (the upscalers' cuts, 26 Dec): on Vulkan too a scene target of one sample, and the surface, is cleared as
  its first run's pass begins, on a second render target that does not preserve, with a barrier before it against
  defect B (`clearingRenderTarget`, `primeForClear`; `targets.h` states the rule). No draw over the whole target and no
  load before it: .09 to .20 ms a frame at 4K in Extruded Bubble and Concrete Rain. Nothing is ever left uncleared,
  so a pass that discards, blends, masks or draws nothing needs no declaration. A draw still clears a cube, a
  transparency target, more than one sample (on Vulkan) and attachments whose clear colours differ or are not 0 or 1
  (`scenePassClearColour`): give a target's attachments one clear colour where the picture allows it. The controls
  `scene_clear_draw` and `surface_clear_draw` bring the draws back; the proof is `spared_work_check.py --rounds clears`.
  An upscale step may be the first to write its out where that has one attachment, no depth and no levels.
- ABI 97 (DLSS's model, 27 Dec): an upscale step may name DLSS's `model` by NVIDIA's letter; another model is another
  feature. One the library does not have draws with the library's own choice, and `upscale_state()` says what was asked
  for and what runs ([DLSS's models](Upscalers_DLSS_FSR.md#dlsss-models)). With it two breaches of Vulkan's rules are
  gone, proven with the validation layer on Concrete Rain and Ice Passage against ABI 96, which still shows both. A
  storage image that two stages of one run sample gets a barrier of the core's own into both, because Qt's names the
  earlier stage only (`takeSharedReads`; the water's fragments and the sparks' vertices both read `skin`). And the
  device asks for `VK_KHR_compute_shader_derivatives` where the driver offers it, which FSR's shaders use.
- ABI 98 (the start of a transition, 27 Dec): `composite_mode_texture` and a field's `pixels` hold a `bytes` object of
  256 KB or more instead of copying it, and give it back on the GUI thread; whoever hands one over must never change it
  in place. `content_status()` says whether the content's own program was drawn (`program_drawn`): until then the core
  keeps the last picture, and whoever owns a clock waits with it. A mesh draw is counted (`count_scene_passes`) by
  queries inside its own commands, and only its fragments: Vulkan forbids to count vertices or primitives there, so
  every run answers 0 for them. Two controls take a rule away so that a check can fail:
  `device_without_upscaler_extensions` (DLSS says what the driver lacks) and `skip_mesh_reads_ready` (the validation
  layer reports the missing barrier). A texture that an ordinary pass samples too costs a mesh pass its barrier in every
  record; timed in turns over 40 pairs it does not show (1,735 against 1,724 microseconds a scene, the dearer one 21
  times of 40), so it stays.
- ABI 99 (27 Dec): `mode_shaders_ahead(packs)` unpacks the shaders of a program that is about to be given, on the
  caller's thread and without Python's lock (`ShadersAhead` in `mode_program.h`). `native_route.prepare_mode` asks for
  it on the pool; the item's program takes what is there and unpacks the rest itself, so a wrong guess or a late pool
  costs what it did before. The process holds one set, until as many programs took from it as asked for it.
- What a picture asks of the interface's thread counts like the card's time: Qt delivers the next frame's request on
  that thread, so a mode whose record takes most of a picture's time loses pictures with card and processor far from
  full (R-320, Rain Slick: 8 ms a picture, 49 pictures a second). Keep what holds while the camera holds, and count the
  calls of a picture in a test (`tests/test_native_waveform_route.py`).
- An upscaler writes the card's pixels only. Its out is allocated in steps of 64, and what lies beyond the card is
  the clear colour: a program whose bloom reads there lays the picture's edge itself, as Concrete Rain's `open` does,
  or the glow of the first rows is short (up to 22 levels).
- A pass under VRS that keeps to the scene's own pixels (`srpssItemOnly`) is asked by the middle of a block, which on a
  card of odd size lies on the edge itself. By `>=` the last column went missing in Extruded Bubble until 26 Dec (a dark
  line of one to three pixels); the shared rule is `>` now, and `spared_work_check.py --rounds rates` holds it. Test a
  mode with VRS at an odd width.
- Extruded Bubble uses depthless near shell and cluster fragments with the original hit and discard rules. The
  depth-backed variants still write fragment depth. The [near-layer
  proof](../../.artifacts/evidence/visualizers/extruded_bubble/capture/20261123_raster_near_comparison_display/report.md)
  records the QSB interface check and byte-identical display and overscan comparisons.
- Extruded Bubble's five traced-glass passes share the `EbGlass` block. Binding 8 is the probe sampler and bindings 6
  and 7 hold bead state and wakes. The [glass conversion
  proof](../../.artifacts/evidence/visualizers/extruded_bubble/capture/20261123_glass_comparison/report.md) includes 539
  recorded frames, the one-level rounding differences, CPU route admission and the binding collision control. The
  layered probe geometry shader stays on the HLSL readiness ratchet.

<a id="pb-e21"></a>
### E21 Shadows (N4.h, N4.l; catalogue: [E21](../Reference/Primitives.md#e21))
- Status: partly built: Exploding Tiles' planar shadows run native as program data (N5.2e, N4.l;
  `transition_route_check.py`). The fitted light's view and its two maps are built (N4.h, ABI 83, Vulkan only):
  Waveform's key light uses the light map, Extruded Bubble's Canopy Cut the depth map (`extruded_bubble_shelf.py`); the
  directional silhouette is decided, not built.
- Contract: solid casters draw into a depth-only target (`ModeTarget` without colour) read by a comparing `PassSampler`
  (`less_equal` is lit); see-through casters into a mipped RGBA16F light map (`light_view_glsl.LIGHT_THROUGH_BLEND`).
  Both are laid by `light_fit.fit_light` (`on_floor=True` for a map that shadows a level floor alone: under a low light
  its texels stay square there; `receivers` cuts it to what can be shadowed), and read by `LIGHT_DEPTH_GLSL` or
  `LIGHT_THROUGH_GLSL`. As built: [the sheet](../Tasks/Design/N4_h_Shadows.md#what-is-built).
- Traps: lay a map that is read through its levels by whole blocks (`light_block`), or its soft edges creep; compare
  each tap at the receiver's own depth there (`lightSlope`) and no pipeline bias is needed, which is baked per pipeline
  and counts the depth format's own steps; no clamp-to-border, so the shader fades the map out at its edge; the rejected
  Extruded cast shadows stay rejected (`Primitives.md` E21; R-125 to R-128); what stands outside the frame may throw
  into it, so a mode widens what it draws to cover the casters (Waveform: `waveform_plan.shadow_reach`).
- Proof: `shadow_map_check.py` for the pieces; no mode turns it on without its own review (Plan N4.h).

<a id="pb-e13"></a>
### E13 and E14 Planar reflection and the scene probe (N4.d; catalogue: [E13](../Reference/Primitives.md#e13), [E14](../Reference/Primitives.md#e14))
- Status: the scene probe built (N5.6 box 1, ABI 42); the planar reflection built as program data for Waveform's floor
  (N5.4, ABI 33: an exact, mipped RGBA16F target with its own passes, no stage of its own); wet-surface masks and the
  planar clipping, resize and failure-path boxes that `Primitives.md` E13 lists as open are not built.
- Contract: a cube is six passes, one render target per face (`setLayer`); rough-receiver prefiltering is the core's
  own shader, never `generateMips`; the reflection lookup takes its uv from the main camera's clip position (Plan
  N4.d; Research section 15). As built: a cube target (`"cube": true`), a pass's `"face"`, one prefilter step
  (`{"name", "prefilter": <cube>}`: probe.py's 32-tap cone per level and face into a stage cube, copied into the
  cube's level), a `samplerCube` with mips. A face holds OpenGL's cube-map rows on both backends: drawn through
  `uMatrix` from item pixels, or with `v_uv` (y down: OpenGL's NDC y is 1 - 2 v_uv.y).
- Traps: face orientation may be mirrored between OpenGL and Vulkan (read every face back on both first); a mirrored
  view reverses winding (set the cull face); `gl_FragCoord / resolution` has a different origin per backend;
  looking up a reflection by screen position instead of the reflected ray (Lessons).
- Proof: standard; the per-face colour readback on both backends; the planar clipping, resize and failure-path boxes
  that `Primitives.md` E13 lists as open. The probe's: `eb_core_check.py --rounds probe` (every face and level
  against a CPU twin of probe.py's chain; lookups at levels 0, 2 and 3 and across face edges; controls: swapped
  faces, a per-face box chain, a clamped read). Traps found there: a cube's layers left out of a layout prime
  (Vulkan VUID-vkCmdDraw-None-09600), a cube's mipped sampler refused as a defocus layer's.
- Extruded Bubble reference: the cube backdrop writes colour and uses the face dimensions for Ember Grain. The screen
  backdrop samples shafts and writes colour and emission. Both variants share the `EbFullscreen` layout. The recorded
  replay matched all 24 frames across ordinary and active-grain runs. The zero-size grain control differed on all 12 of
  its frames. The [local
  proof](../../.artifacts/evidence/visualizers/extruded_bubble/capture/20261123_backdrop_grain_comparison/report.md)
  retains frame hashes, comparison media, timing samples and QSB reflection for this conversion.

<a id="pb-e24"></a>
### E24 Heightfields (N4.e; catalogue: [E24](../Reference/Primitives.md#e24))
- Status: partly built: the R32F float item texture, with its refusal where the device does not filter 32-bit floats
  linearly (ABI 48, N5.5, Neon Lake's heightfield). Vertex-stage sampling and the tile-refined basin mesh are Neon
  Lake's port, in progress, not built as a primitive.
- Contract: vertex-stage sampling through the binding's `VertexStage` flag with `textureLod` or `texelFetch`; the
  heightfield is R16F or R32F read with `texelFetch`, so 32-bit float filtering is never required (Plan N4.e;
  Research section 16).
- Traps: a bare `texture()` in a vertex shader is not valid on Vulkan; no feature flag exists to gate on, so gate
  the format on the facts probe; a heightfield the host updates per frame counts in the per-frame budget.
- Proof: standard; the compute-write to vertex-read barrier is the same mechanism proved in N3.3 (Research section 16).

<a id="pb-e15"></a>
### E15 and E20 Volumes, fog and light shafts (N4.f, N4.k; catalogue: [E15](../Reference/Primitives.md#e15), [E20](../Reference/Primitives.md#e20))
- Status: partly built: the fog volume (a 3D storage image written by compute and read with `sampler3D`, ABI 33 and 40,
  N4.f1) runs in Waveform, and Extruded Bubble's light shafts are native (N5.6). The fog march and N4.f2's
  reduced-resolution volumes are decided, not built.
- Contract: volumes are written by compute as a 3D storage image in one pass (D16), never per-slice rendering; sampled
  with `sampler3D`, `ClampToEdge` on all axes, `RGBA16F` or `R16F` with a linear sampler (Plan N4.k; Research section
  17).
- Traps: `RenderTo3DTextureSlice` on Vulkan needs a 1.1 instance (the facts probe reads the adopted instance's
  `apiVersion`); a 3D texture cannot be multisampled; the fog's steady share must never be eroded (`Primitives.md`
  E15); the shaft source downsample reads a multisampled texture (N1.8's resolve-first set).
- Extruded Bubble's shaft blur uses two targets with matching content and allocation sizes. Each blur tap and the
  backdrop's final read clamp to content texel centres. The [reference
  proof](../../.artifacts/evidence/visualizers/extruded_bubble/capture/20261123_raster_qa/report.md) includes asymmetric
  rows, poisoned padding, recorded display and overscan replays, timings and native shader bakes.
- Proof: standard plus the 3D slice-by-slice readback proved in N3.3 (D16 "3D storage images").

<a id="pb-e5"></a>
### E5 and E6 Motion blur and trails (N4.i; catalogue: [E5](../Reference/Primitives.md#e5), [E6](../Reference/Primitives.md#e6))
- Status: built (ABI 37, N5.2d: data on the core, no stage of its own).
- Contract: the velocity is two R16F attachments (QRhi has no RG16F), RGBA16F only if measurement shows two cost more;
  multisampled, it resolves through QRhi's average (the lead, 21 Nov: Python averages its samples too; a core "mean"
  resolve only if rule (b) shows the backends differ, and N5.2d's 4x frames showed none); the tile max is compute
  (trigger "draw") over a storage image in a format both backends list as load-store (Plan formats box and N4.i;
  Research section 14; D14 point 10). The post passes are Python's texts with an `SRPSS_NATIVE_CORE` frame helper (the
  core's target is Python's allocation flipped whole, its velocity y negated: read back on the build). A vertex stage
  writing its own clip depth after `uMatrix` ends with `native_clip_depth`'s line (Vulkan's depth is 0..w).
- Traps: a biased RG16 cannot encode zero velocity under one clear value; velocity averaged across an edge is wrong
  on Vulkan and arbitrary on OpenGL; a tile loop in one fragment pass starves the GPU (Lessons); a missing barrier
  hidden by the vendor (Lessons).
- Proof: standard; the D5.6 row 13 control: unused widened channels filled with non-zero values in a test (Plan).

<a id="pb-e11"></a>
### E11 Compacted populations (N4.c; catalogue: [E11](../Reference/Primitives.md#e11))
- Status: built (ABI 41, N4.c: the storage state's `draw_indirect` and `draw_indirect_multi` facts, the indirect draw,
  the `hide_draw_indirect` control and the cull-path fallback; `compute_pass_check.py --rounds indirect`); high
  potential.
- Contract: a 1:1 port on QRhi's `drawIndirect` over a compute-written command; "draw the maximum, cull in the vertex
  shader" only for a backend without `QRhi::DrawIndirect`; the port queries `DrawIndirect` and `DrawIndirectMulti` at
  runtime and records the answer (Plan N4.c; D15 point 6; D16 point 2). ABI 41 (22 Nov) reads them in the storage
  state's device facts (`draw_indirect`, `draw_indirect_multi`; one answer the admission, the facts and the
  draw-parameters forms take) with the harness control `hide_draw_indirect`. Recorded on this machine (RTX 4090,
  driver 621.01, Qt 6.12.0): OpenGL 4.6 and Vulkan both report both true; under the control both read false, the
  indirect population is refused with the DrawIndirect reason and the direct one draws, and off again the two are
  equal (`compute_pass_check.py --rounds indirect`; `native_core/n3_3/20261122_abi41_indirect`).
- Traps: the compute-written commands are the mode's own trusted output, unchecked by the core (D16 "as built"); a
  `firstInstance` in a command is legal on Vulkan only with `drawIndirectFirstInstance` (D15 point 6); compact only
  when the pool is large (Lessons).
- Proof: standard; the indirect population equal to the direct one (`compute_pass_check.py`); the harness at one
  million sprites, the indirect draw against the cull path, same pixels, cost recorded (Plan N4.c).

<a id="pb-e12"></a>
### E12 Ribbons and strips (N4.b; catalogue: [E12](../Reference/Primitives.md#e12))
- Status: built as program data in Waveform Ribbon's native port (N5.4, mode id `waveform_ribbon`, `waveform_check.py`):
  the body, light and strays through the topology rule, no stage of its own.
- Contract: triangle lists or degenerate strips, never a restart index; no wide lines; lines and points are instanced
  quads (Plan topology rule; Research section 18; D15 point 5).
- Traps: OpenGL restarts every topology, Vulkan only strips; interpolants clamped before `exp` and history shape
  band-limited (Lessons).
- Proof: standard; judged against the Python renderer's own quad conversion (checklist 16).

<a id="pb-e16"></a>
### E16 and E17 Per-run fields: the edge field and the propagation field (N4.g, N5.2g; catalogue: [E16](../Reference/Primitives.md#e16), [E17](../Reference/Primitives.md#e17))
- Status: built 22 Nov at ABI 43 (N5.2g; consumers Edge Bloom and Capillary Bloom). D9's consumer class (a): a
  transition's preparation run as an async job.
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
  first drawn frame, as every run does (`TransitionRun.waiting`, 27 Dec); the layer removes the fields at the run's end.
  R32F is an item-texture format (no mips) from ABI 43.
- Traps: the core's rows run top first, so a fragment that differentiates a field with `dFdy` takes the measured sign
  under `SRPSS_NATIVE_CORE` (Capillary: +1; -1 put up to 140 levels on its front); the two APIs' compute round r16f
  stages apart by a hair, which a threshold or hysteresis turns into a few texels (Edge Bloom's contours at fine
  detail), so judge such a fragment's rule (b) with a guarded class, never by retuning the field; QRhi has no RG
  formats (the flood is rgba32f, N1.7); a run's first effect frame on a cold driver cache creates its graphics
  pipeline on the render thread (31 ms at 4K, once per install and driver: N3.6's warm-up policy owns it).
- Proof: standard; `native/core/python/field_check.py` (the job form equal to the in-frame form on Vulkan, OpenGL
  in-frame, the deadline's fallback at 1 ms, the ready edge once and nothing recorded at rest, retirement to zero,
  synchronisation validation with shader accesses clean; `native_core/n5_2g/20261122_fields`), then the route check's
  N52G variants (`transition_route_check.py`) with the fields committed before each round, and `--cost`, which also
  times a run's start frames and its fields' ready time.

<a id="pb-e28"></a>
### E28 and E29 Backdrop pyramid and the background layer (D7, D13, N5.7; catalogue: [E28](../Reference/Primitives.md#e28), [E29](../Reference/Primitives.md#e29))
- Contract: the pyramid is built from the core's background layer texture only when changed and only while demand is
  above zero, within 0.3 ms at 2560 x 1440 and 0.6 ms at 4K; the photo upload is an async job (D7; D13 point 4;
  D9).
- Traps: the blit and its dirtied states exist only in the Python OpenGL path (`Primitives.md` E28); the protected
  clip and background commits are never retuned.
- Proof: standard; `backdrop_pyramid_check.py` and `background_layer_check.py` (the pyramid levels against Python,
  one build per photo or dimming change, demand 0 builds nothing).

<a id="pb-e1"></a>
### E1 and E27 The item quad, the composite and the program cache (D5.2, N3.6, N3.7; catalogue: [E1](../Reference/Primitives.md#e1), [E27](../Reference/Primitives.md#e27))
- Contract: each surface reaches the window as a texture provider the composite samples; Qt applies clip, opacity and
  batching; every state combination is a pre-built pipeline warmed gradually (`Primitives.md` section 4; Plan N3.6).
- Traps: release timing (`QRhi::finish()` only outside a frame, Plan N3.6); a hidden host not calling the product's
  Quick configuration (checklist 10).
- Proof: standard; `composite_check.py` (texels one to one, the clip contract).
