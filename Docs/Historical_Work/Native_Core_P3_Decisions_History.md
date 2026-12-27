# HISTORICAL WORK: native core P3 decisions, the evidence behind them (November 2026)

## Summary

The evidence, measured rounds, rejected alternatives and the lead's answers behind the native core's decisions, moved
out of `Docs/Future_Work/Native_Core_P3_Decisions.md` when that file was cut to the current rules. Nothing here binds:
where the two disagree, that file wins. It is kept to show why a route was chosen and what was tried instead.

## Index

- [How to read it](#how-to-read-it)
- [From D4: the problem, what the doubles were for, the alternatives, the first
  numeric…](#from-d4-the-problem-what-the-doubles-were-for-the-alternatives-the-first-numeric-check-the-consequences)
- [From D6: the N0.6 rounds, as recorded](#from-d6-the-n06-rounds-as-recorded)
- [From D7: the first form of point 8 (superseded by the operator) and the
  lead-position…](#from-d7-the-first-form-of-point-8-superseded-by-the-operator-and-the-lead-position-differences)
- [From D7 (N5.7a): the Python presenter read-first, in full](#from-d7-n57a-the-python-presenter-read-first-in-full)
- [From D9: the proof plan's first form, the lead-position difference, and the N0.7
  proof…](#from-d9-the-proof-plans-first-form-the-lead-position-difference-and-the-n07-proof-detail)
- [From D11: the research facts and the recommendation](#from-d11-the-research-facts-and-the-recommendation)
- [From D12: the problem](#from-d12-the-problem)
- [From D13: what the product fullscreen fragments read](#from-d13-what-the-product-fullscreen-fragments-read)
- [From N0.3: run 1's figures and the findings' evidence](#from-n03-run-1s-figures-and-the-findings-evidence)
- [Lead decisions on the N0 drafts (12 Nov 2026), as given](#lead-decisions-on-the-n0-drafts-12-nov-2026-as-given)
  - [Lead decisions on the N0 drafts (12 Nov 2026)](#lead-decisions-on-the-n0-drafts-12-nov-2026)
- [Where the audit of 12 Nov disagreed, in one place](#where-the-audit-of-12-nov-disagreed-in-one-place)
  - [Where the audit of 12 Nov disagreed, in one place](#where-the-audit-of-12-nov-disagreed-in-one-place-1)
- [Measured figures and records the decisions page no longer
  carries](#measured-figures-and-records-the-decisions-page-no-longer-carries)

## How to read it

- Each section names the decision it came from. "Proposed" and "nothing here is decided" describe the draft of that day.
- The drafts, source inventories and questions for D1 to D3, D5, D5.6, N0.3 and N0.4 are no longer here. They are at
  `git show 5aef6ee6d:Docs/Future_Work/Native_Core_P3_Decisions_History.md`; the decided text is in the decisions file.

## From D4: the problem, what the doubles were for, the alternatives, the first numeric check, the consequences

##### The problem

The drift solver (`rendering/quick/visualizer/implementations/extruded_bubble_drift_solver.py`) is two compute
programs that use `double`. On OpenGL 4.6 Core that is guaranteed. On Vulkan it is the optional device feature
`shaderFloat64` (absent on Intel Arc, most mobile GPUs and Apple's), and QRhi cannot even ask. A second, lesser
path for devices without it would make Vulkan the weaker face on exactly those devices.

##### What the doubles are actually for

From the inventory of 11 Nov (`D:\Temp\Scratch\SRPSS\research\20261111\eb_fp64_drift_inventory.md`; the facts are
repeated in the plan). Everything the draws read is already 32-bit: displacement, shift, phase offset and progress
leave the solver as `vec4` of floats, and displacement is 32-bit state between steps. The doubles serve three
things only, with add, multiply, divide, `floor` and `mod` and no double transcendental:

1. **A discrete decision per chain per step:** how many knots the chain's history moves,
   `floor(shifted / stepSize + 1e-10)`, with the remainder `shift` carried to the next step. A float32 span or
   carry once moved this one tick early against the CPU reference. At most 240 chains.
2. **Three growing phase arguments,** `sin(wrapped(t * k + c * p))` for k = 0.37, 0.83, 0.29: the music phase `t`
   grows without limit and must be reduced mod 2 pi before `sin`. These are per step, not per point.
3. **One growing quotient per mote,** `progress = mod(seed + travel * carry / span + phaseOffset, 1)`: `travel`
   grows without limit (about 5,000 after an hour at the default, 32,000 at the fastest), and there are up to
   218,500 motes, so this one must stay on the GPU.
**Why not the alternatives.** Keeping `double` where `shaderFloat64` exists and a second path elsewhere gives two
solvers to test and makes the feature-less Vulkan devices the lesser face. Integrating all drift in the worker
would ship about 4 MB a revision at full population and brings back the cost the GPU solver was built to remove
(152 ms a tick at 216,000 specks in the old CPU path). A camera-relative or periodically rebased quotient in plain
float32 accumulates rounding at every rebase and loses the closed form the reference is compared against.

##### First numeric check of (3) (lead, 12 Nov 2026; not yet the D4.1 test)

A NumPy model of the pair arithmetic for 218,500 motes (float32 span 2 to 54, the two carries, random seed and
phase offset), against the float64 value, beside a shader that would simply use float32. Error in fractions of a
span, largest over all motes:

| Horizon | Largest quotient | Plain float32 | Float pairs |
|---|---|---|---|
| 1 hour at the default speed (travel 5,200) | 2,305 | 2.2e-4 | 2.4e-7 |
| 1 hour at the fastest speed (32,400) | 14,364 | 1.3e-3 | 2.4e-7 |
| 8 hours at the fastest speed (259,200) | 114,909 | 8.6e-3 | 2.1e-7 |
| 24 hours at the fastest speed (777,600) | 344,728 | 3.2e-2 | 2.1e-7 |

The pairs hold a constant error of a few float32 steps (the result itself resolves 6e-8) however long the saver
runs, where plain float32 degrades with time to a visible 3 % of a span after a day. 2.4e-7 of the longest span
is about 1.3e-5 world units, far inside the 1e-4 the solver's tests allow, and it comes from the last three
float32 additions, not from the product; D4.1 models the whole solver and may tighten the final sum. The check
used an exact two-product (what `fma` returns); it says nothing yet about real shader compilers, which is what
D4.7's self-check is for.

##### Consequences

- The solver stops being a Vulkan blocker and can be ported by the native core like any other compute pass.
- This can be built **now, in the existing OpenGL renderer**, before any C++ exists: it is a change to two shader
  programs, the step record, the mote geometry record and the worker's drift log, all behind the existing
  reference tests.
- The step record grows by three floats and the travel pair; chains gain their per-step decision stream; mote geometry
  does not grow. D3 (geometry once per revision) is unaffected (written and accepted on 12 Nov, section "D1, D2, D3"
  below).

## From D6: the N0.6 rounds, as recorded

**As proved (N0.6 harness, `native/spike_p1`, 12 Nov 2026; each round built on GitHub and run by the lead; evidence
`.artifacts/evidence/native_core/n06/`).** The rounds' record, moved from the plan:

- Round 1, facts (29bdd8f1, built on GitHub first time; `run_n06.py --round facts`, PASS, evidence
  `.artifacts/evidence/native_core/n06/20261112_n06_facts/summary.json`): loader 1.4.341
  (`C:\WINDOWS\SYSTEM32\vulkan-1.dll`); RTX 4090, API 1.4.351, NVIDIA 617.42; queue families 0 graphics+compute+
  transfer x16 (presents), 1 transfer x2, 2 compute+transfer x8 (presents), 3 video decode x1, 4 video encode x2, 5
  optical flow x1: a second queue in the graphics family exists (15 spare) and a compute-only family too. Qt's own
  device (API 1.2) takes family 0 queue 0; all five `preferredExtensionsForImportedDevice()` names are available;
  by Qt's rule it enables 109 features (1.0, 1.1, 1.2 structures; only `robustBufferAccess` of the supported ones is
  left out; unsupported: ETC2, ASTC LDR/HDR, protectedMemory, storageInputOutput16); its QRhi reports every feature
  flag except RenderBufferImport. Qt's route-(i) instance also enables `VK_KHR_portability_enumeration`,
  `VK_EXT_debug_utils` and the two surface extensions beside the preferred two. No validation layer installed
  (implicit layers present: NV optimus, NV present, WEOBS hook, Steam overlay and fossilize); no Qt or loader
  environment variable set.
- Round 2, our instance and device (731faf28, built first time; `run_n06.py --round device`, PASS, 16 of 16
  checks, evidence `.artifacts/evidence/native_core/n06/20261112_n06_device/`): our VkInstance at API 1.2 (surface,
  win32 surface, the two preferred instance extensions, debug utils) adopted by a QVulkanInstance with the same
  lists; our VkDevice on family 0, one queue, the five imported-device extensions plus `VK_EXT_device_fault`, the
  1.0/1.1/1.2 features equal to Qt's rule name for name (plus the shading-rate, divisor and fault structures);
  the hidden Qt Quick host (the spike's QuadField, 120 frames) ran on our device (QRhi's native handle = ours,
  family 0 queue 0) and is pixel-identical to the same host on Qt's own device (max difference 0; negative control,
  the next frame: max 186, 108,748 pixels); QRhi feature flags equal. Teardown (device idle, destroy,
  `resetDeviceFunctions`, both QVulkanInstances, messenger, instance) clean. Messenger: 0 errors and 0 warnings in
  render and teardown; one loader warning at create ("Registry lookup failed to get layer manifest files", no
  layers installed). Validation still owed.
- Rounds 3 and 4, lifecycle and the second queue (347e7d62, built first time; `run_n06.py --round lifecycle`,
  FAIL on two of 18 checks, evidence `.artifacts/evidence/native_core/n06/20261112_n06_lifecycle/`): 10 cycles of
  create, render, resize (960x540 to 1280x720), render, teardown on our device all clean, teardown order exact,
  pixel-identical to Qt's own device before and after the resize; the second queue is found every cycle in family
  0 at index 1 (D9's same-family rule) and executes (distinct handle, empty submit, fence signalled); the forced
  absence (negative control) reports none and the device still renders. Threads and GPU heap usage return to
  baseline (delta 0). Failed: handles grow exactly +3 per cycle (444 after the warm-up, 471 after cycle 10), and
  private bytes swing 295 to 399 MiB with no trend (the last-minus-first metric read 2.3 MiB per cycle). Round 5
  (`--round owners`) attributes the growth.
- Round 5, whose growth (94426903, built first time; `run_n06.py --round owners --cycles 12`, evidence
  `.artifacts/evidence/native_core/n06/20261112_n06_owners/summary.json`): the driver's, not ours. Handles per
  cycle by kind: our raw VkInstance 0, Qt's adoption 0, our device with one queue 3, plus the second queue and its
  fence 3 (0 added), plus the reference instance 3 (0 added), our host without readback 3 (0 added), the full
  cycle 3 (readback and resize 0 added; 40 cycles, linear at 3.0 in the second half), Qt's own device under the
  same host 3. So NVIDIA 617.42 keeps 3 process handles per VkDevice create and destroy, whoever creates it; our
  code adds none. Threads, GPU heaps and Python gc objects 0 per cycle everywhere; private bytes plateau (lowest
  of the first third 304.3 MiB, of the last third 295.8). The lifecycle round now checks handles as the baseline
  plus 3 per device the run created (counted from the run) and private bytes as that plateau: rerun on the round-5
  module, 16 of 16 PASS (9 devices after the baseline, expected and measured +27;
  `.artifacts/evidence/native_core/n06/20261112_n06_lifecycle_rerun/`).
  For the decisions document's long-term risk table, driver variance row (the lead moves it): on NVIDIA 617.42 a
  device rebuild costs 3 process handles that are never returned, so the product never rebuilds a device except
  on device loss or window replacement (D6 point 4 already says so).
- Round 6, translucent Vulkan window, hidden (a32e18cd, built first time; `run_n06.py --round translucent`,
  evidence `.artifacts/evidence/native_core/n06/20261112_n06_translucent/`): real Qt Quick windows kept invisible
  by `tests/_invisible_windows.py`'s pattern presented continuously on our device and on Qt's own (30 frames
  each). The finding that keeps D7 point 8's first route in play: NVIDIA 617.42 on Windows reports
  `supportedCompositeAlpha` OPAQUE and PRE_MULTIPLIED for an alpha window (OPAQUE only for an opaque one), so Qt's
  rule picks PRE_MULTIPLIED (Qt's source comment says NVIDIA reports OPAQUE only); `SurfaceHasPreMulAlpha` is set
  exactly on the alpha windows; Qt's grab reads alpha 0 in the empty region, 128 in the half-red one, 255 in the
  opaque one, identical to the OpenGL comparison window, and 255 everywhere on the opaque window (negative
  control). The DWM system backdrop (with the frame extended) and the project's AccentPolicy glass both applied
  and the window kept presenting (30 frames after each). Every hidden window is WS_EX_LAYERED (the pattern's
  opacity 0), none uses WS_EX_NOREDIRECTIONBITMAP, and PrintWindow reads opaque black (alpha 255) from Vulkan and
  OpenGL alike: the composed alpha cannot be read hidden, so see-through to the desktop is the lead's visible run
  on Display 1. The run's one FAIL (`qt_scene_alpha_translucent`) was the driver's check reading `0.0 or 255`;
  fixed in Python (missing readings now fail, 0.0 passes; checked on the same summary, old expression False, new
  True); a rerun needs no build.

Long-term risk (driver variance): on NVIDIA 617.42 a device rebuild costs 3 process handles that are never returned,
so the product never rebuilds a device except on device loss or window replacement (point 4 already says so).

## From D7: the first form of point 8 (superseded by the operator) and the lead-position differences

8. **SMP.** In the compositor host (saver and MC builds) the backdrop is this one. In the desktop-window host
   (the SMP build has no compositor) the window's backdrop is also the core's own: a background layer made from
   the current artwork, with the Visualizer layer where a section overlaps it, through the same pyramid and the
   same card shader. That is document 04 section 5's "one backdrop capture shared by all panes" with no
   dependency on the desktop.
   *Superseded for the dedicated SMP build by the operator, 12 Nov 2026:* "Artwork Backdrop if running MC or
   Screensaver Profile/Builds. Desktop when running dedicated SMP builds. Material is meant to show what is
   behind, and that is the consistent way to it." So: in the compositor host (saver and MC builds) the backdrop
   stays the core's background layer as above; in the SMP build's desktop window the material shows the desktop
   behind the window. The artwork-and-Visualizer layer above remains only as the fallback for a device or backend
   on which the window cannot be made see-through, never the chosen look. Routes, in order, proved in N0.6 before
   SMP depends on them: (1) the Qt Quick Vulkan window with a per-pixel alpha swapchain (composite alpha other
   than opaque) and the DWM system backdrop behind it; (2) if the swapchain is opaque on Windows, presenting
   through DirectComposition (the frame shared to a D3D11 swapchain for composition by external memory); (3) the
   OpenGL backend for that one window. The desktop pixels are never captured by us: the window is see-through
   and the system composes, so the cost is the system's.
*Where this differs from the lead's position:* (a) no saturation or luminosity in the build pass (rule 5); (b) fragment
passes, not a compute pass, by default (rule 4); (c) dimming at sample time; (d) (superseded 12 Nov by the operator, see
point 8: the SMP build's window shows the desktop; this reasoning now only explains the fallback) the SMP desktop window
does not use the system backdrop: a Vulkan swapchain window on Windows cannot be relied on to be per-pixel translucent
over the desktop (*unverified*; composite alpha is commonly opaque only), so the look must not depend on it. Whether
such a window can be see-through at all is a proof step (N0.6), and it matters before SMP: the Studio's window is
translucent today (`ui/studio/surface.py:181,242`) and changes backend with everything else at the flip.

## From D7 (N5.7a): the Python presenter read-first, in full

**Read first (box 1), the Python presenter as it is at 899c4475.**
- *Image ownership.* The pixels a display shows are one immutable `PresentationImage` (`rendering/quick/image_state.py`:
  RGBA8, rows top first, tight, its pixel size, logical size and dpr), detached from the image worker's processed
  `QImage` by `display_image_route.presentation_image_from_processed_qimage` through `image_boundary.capture_qimage`
  (one deep copy). Its owner in a display generation is the scene's `BackgroundRenderItem.presentation_image`
  (`rendering/quick/render/background_item.py`): one identity, one content (an identity reused for other pixels is
  refused). The retained node keeps the image for as long as its texture exists (`background_image_node.py`, PR-04
  Stage B: the `QImage` wraps its bytes without a copy).
- *The fit and crop.* The fit and crop to the display (FILL, FIT, SHRINK) is done before the presenter, in the image
  worker process, at the display's device pixels (`display.get_target_size()`): `rendering/image_processor_async.py`
  `AsyncImageProcessor.process_qimage` (Smooth) or `rendering/image_quality.process_image` (the Pillow filters); the
  scaled cache keys it by size, mode, filter and dpr. The presenter's own part is one rule: the processed image's whole
  pixel rect over the item's whole logical rect (`QSGImageNode.setSourceRect(0, 0, w, h)`, `setRect(0, 0, lw, lh)`,
  linear, no mips, `TextureIsOpaque`, the opaque pixels labelled premultiplied); a size that does not match the item's
  device pixels (a stale image after a resolution change) is stretched by that same rule. The item covers the scene
  root, which lies at the monitor's exact rect inside the R-63 overscanned window, on whole device pixels
  (`scene_controller._sync_root_*`, `device_geometry.py`).
- *Covered-display admission.* Upstream of the presenter: `image_pipeline._leave_out_covered_destinations` reads
  `DisplayManager.covered_image_destination_screens()` inside the batch admission; a covered display that shows an image
  is left out of the batch through its omission receipt and keeps its image (history keeps its meta). The presenter is
  simply not called for it. (Replaced 30 Nov: the covered display stays a destination and runs the batch as
  Crossfade, plan 01 E0 option C.)
- *The timing and its edges.* `QuickDisplayRuntime.set_presentation_image` (refused during a run) publishes a new base;
  a run starts against the current base (`start_transition` refuses another source) and announces the incoming image at
  its start (`announce_incoming_image`); its finalization publishes the destination as the base, then
  `transition_finalized`. The scene controller tells the backdrop owner (`note_background_changed`) and its one listener
  on an identity change. The item's `update()` reaches the render thread at the next sync; the retained node uploads in
  that frame (`createTextureFromImage`), or adopts the finished run's resident texture (PR-04, the wrapped-texture
  bridge, OpenGL only).
- *The protected retained-background path* (07486d83, in the lineage of ce07b991 and 985b9d53, which own the frame
  pacer and the Visualizer's clip host and are not on this path): at rest a `QSGImageNode` under an opacity node,
  retained by Qt's scene graph, with no Python per frame; the custom `BackgroundRenderNode` lives behind an opacity-0
  node, drawn only for a run, a proof or a pixel oracle. On Vulkan (D10 point 2) neither exists: no background node
  is created, the window shows black where the wallpaper will be.


## From D9: the proof plan's first form, the lead-position difference, and the N0.7 proof detail

**How it is proved (plan item 8b, N0.7), before the substrate depends on it:** on the P1 harness with a fixed
scene rendering at the display's rate in a hidden host: (i) a heavy job (the edge field at 4K, repeated) run
in-frame and as a job, with frame GPU time median, p90 and p99 and late frames for both, system conditions
recorded; (ii) the job's outputs hashed, identical between the two forms; (iii) no Python thread state on the job
thread; (iv) validation layers with synchronisation validation clean; (v) retirement and device destruction in
the middle of a job, without a crash or a leak; (vi) at rest, zero wake-ups of the job thread over a minute.
If (i) shows no gain on the development GPU, compute jobs stay in-frame on that vendor and the job thread is kept
for uploads, whose CPU half (the staging copy) leaves the render thread whatever the GPU does.
*Where this differs from the lead's position:* the lead framed async compute as simulation on a second queue,
synchronised through Qt's frame submit, with ownership of the submit as the open risk. Here the first consumers
are uploads and transition preparation, the default route needs no GPU-side wait, and the open risk is closed by
the header (D6 point 6).

*Accepted by the lead, 12 Nov 2026 (N0.7 rounds 1 to 4).* *Proposed (draft for the lead), 12 Nov 2026, from N0.7
(`native/spike_p1`, build rounds 1 to 3: 5475b04d, 71cac383, 3bd851cd; evidence `.artifacts/evidence/native_core/n07/`;
Qt findings in `Native_Core_N06_N07_Qt_Facts.md` section I).* **Verdict: jobs for compute on this vendor (NVIDIA RTX
4090, driver 617.42, Qt 6.12.0), and uploads.** The job service as built: one job thread per device with its own QRhi on
our VkDevice and the second queue of Qt's graphics family (family 0, index 1); the probe found that second QRhi working
(created in under 1 ms, its own queue, an upload read back exactly), so the job bodies are QRhi, not raw Vulkan. Three
slots per job kind; the job waits on its own `QRhi::finish()` and publishes one atomic generation; the frame driver
reads it at frame start and Qt's QRhi imports the slot with `createFrom`, layouts handed over both ways with
`setNativeLayout`.
- (i) A hidden Qt Quick host on our device at the display's 164.8 Hz (6.07 ms), every frame completed with
  `finish()`; the heavy job is the edge field's five stages ported 1:1 at 3840x2160, four builds per job, every 30
  frames; 600 frames x 2 passes per form. Round 1: no jobs 0 late of 1200, Qt frame GPU p99 0.032 ms, completion p99
  3.78 ms; in-frame 40 late (every job frame), 214 periods missed, frame GPU p99 32.7 ms (job frames median 31.2 ms),
  completion p99 34.0 ms; as a job 0 late, 0 missed, frame GPU p99 0.036 ms, completion p99 2.94 ms, the job's GPU
  wait median 19.8 ms (p99 216.7), published a median 26.6 ms after its trigger and swapped in 5 frames later
  (median; p99 36). Round 3 (a new photo): no jobs 0 late, p99 0.024 / 2.20 ms; in-frame 40 late, 185 missed, p99
  31.2 / 32.2 ms (job frames median 20.2 ms); as a job 0 late, p99 0.022 / 2.06 ms, GPU wait median 33.3 ms (p99
  76.2), swap 6 frames later (median; p99 13). Conditions: other GPU users dwm, Firefox, Spotify, Ld9BoxHeadless
  and System (round 1), Ld9BoxHeadless, System and another python.exe (round 3); GPU in P0 at 2595 MHz; two
  third-party hooks injected into the process (`we-graphics-hook64.dll`, in the `vkCmdBeginRenderPass` chain, and
  `windhawk.dll`).
- (ii) Hash-identical outputs: the upload's mip 0 equals the photo's own hash and mip 0 and mip 4 equal the in-frame
  upload; the edge field equals the in-frame field; other seeds and thresholds differ (negative controls).
- (iii) No Python thread state on the job thread (9 of 9 calls) or in the frame driver.
- (iv) Synchronisation validation: the job rounds show only Qt 6.12.0's finding A (every QRhi texture's creation);
  nothing names the second QRhi, the job queue or the latch path, so a second QRhi on one device (U1) and the latch's
  visibility after a host-side completion edge (U3) are clean on this vendor. Qt's other findings (B, C, D) are on
  other paths and are recorded with their routes.
- (v) Twelve retirements with the job's GPU work in flight, by both routes (render side, quiesce with abandon; or the
  context's teardown quiescing first): no crash, the job dropped unpublished, handles exactly the baseline plus the
  driver's 3 per device (+30 for +30), threads, GPU heaps and private bytes back; the job service, jobs and both
  abandon routes add no handle (owners round).
- (vi) 60 s at rest while the host read the latch 9,890 times: 0 wake-ups and 0 CPU cycles on the job thread; one job
  afterwards woke it once (negative control).

Why compute and not uploads only: the 4K build is 20 to 31 ms on Qt's queue, so the in-frame form makes every frame
that carries it late at 165 Hz, while the same work on the second queue leaves every frame on time and Qt's own frame
GPU time unchanged (p99 0.02 to 0.04 ms either way). The cost moves to the job's latency, which is long and uneven
(GPU wait median 20 to 33 ms, p99 217 ms in round 1, when dwm, Firefox and Spotify were also on the GPU, 76 ms in
round 3; the cause of the tail is not attributed): consumers of class (a) and (b)
wait for the completion edge with point 2's deadline and in-frame fallback, and simulations stay in the frame
(point 2c) unless their own measurement moves one. Limits of the proof: the host's scene is light (frame GPU 0.02
ms), so contention under a heavy Visualizer frame is not yet measured (N3.8 re-measures it as D8 row 3 states:
image changes with a Visualizer running); AMD and Intel are unmeasured; a device with no second queue in the graphics
family runs the in-frame form (D6 point 5).


## From D11: the research facts and the recommendation

*Decided by the lead, 12 Nov 2026: take 6.12 (its newest patch release at the checkpoint) before N2.1, as the plan's
N0.8 checkpoint lists; the venv is bumped only while no agent is running tests; fallback 6.11.3.* *Proposed (draft for
the lead), 12 Nov 2026 (N0.8, researched from pypi.org and doc.qt.io only).* **Facts.** PyPI lists PySide6 6.12.0
(uploaded 8 Oct 2026, `Requires-Python >=3.10,<3.16`, classifier "Python :: 3.14", wheel
`pyside6-6.12.0-cp310-abi3-win_amd64.whl`, so CPython 3.14 x64 Windows is covered) as the newest minor and 6.11.3 (26
Oct 2026) as the newest 6.11; 6.11.2 was 18 Aug 2026. The Qt 6.12.0 class reference and "What's New in Qt 6.12" give
QRhi: `QRhiCommandBuffer::drawIndirect(QRhiBuffer *indirectBuffer, quint32 indirectBufferOffset, quint32 drawCount,
quint32 stride = sizeof(QRhiIndirectDrawCommand))` and `drawIndexedIndirect(...)` (both "since 6.12"), the buffer usage
`IndirectDrawBuffer`, and the features `QRhi::DrawIndirect`, `QRhi::DrawIndirectMulti` (drawCount > 1 natively supported
by the backend) and `QRhi::ShaderDrawParameters` (`gl_BaseInstance`, `gl_BaseVertex`, `gl_DrawID`). The Vulkan backend
also uses `VK_EXT_device_fault` for device-lost detail. Nothing else D5.3 or D5.6 lists is gained: `QRhiTexture::Format`
in 6.12 still has no RG16F, RG32F or R11G11B10F; sampling a resolved multisample colour texture is still not offered
(`ResolveDepthStencil` is since 6.8, so it is already in 6.11.2); `VertexShaderPointSize` and `Timestamps` (whole
command buffer) are unchanged. So the one D5.3 row that disappears is "Indirect and count draws", and D5.6 row 14 (the
dead-tail cull) could use `drawIndirect` instead of the restructured pass. Compatibility: the class reference still says
QRhi has "no source or binary compatibility guarantees" (Qt GuiPrivate). Every QRhi call `native/spike_p1/src/` makes
(`QRhi::create`, `beginOffscreenFrame`/`endOffscreenFrame`, `nextResourceUpdateBatch`, `newBuffer`, `newTexture`,
`newTextureRenderTarget`, `newShaderResourceBindings`, `newGraphicsPipeline`, `driverInfo`, `isYUpInFramebuffer`,
`nativeHandles`, `QRhiVulkanInitParams::preferredInstanceExtensions`, `QRhiGles2InitParams::newFallbackSurface`, and on
the command buffer `beginPass`, `endPass`, `setGraphicsPipeline`, `setViewport`, `setShaderResources`, `setVertexInput`,
`draw`, `resourceUpdate`) is still documented in 6.12.0 with no obsolete or removed marker.

**Recommendation: take 6.12.0 first, before N2.1.** One paragraph of reason: the core is compiled against the
exact Qt, so every later upgrade reruns both backends' parity gates against native code; today nothing native
exists, so the move costs only what D11 already names (the suite and a GitHub frozen build, which the lead runs)
and the first C++ slice starts on the final API. Waiting pays the same cost later with C++ in the way, and the
version we would then adopt has `drawIndirect`, which lets the dead-tail cull and the population harness's
"draw the maximum" comparison in D5.3 be decided on the API that will ship. The gain is modest (one service row,
and "indirect" is a measured admission anyway), so the recommendation rests on the timing, not on the feature. If
the suite or the frozen build shows a regression that is not ours, the fallback is 6.11.3 or 6.11.2 with D5.3's
row kept, and nothing native has been lost. **Risks:** 6.12.0 is a `.0` five weeks old (a 6.12.1 is likely
soon); a Qt Quick scene-graph or clip behaviour change could touch the protected optimisations (ce07b991, 07486d83,
985b9d53), which the suite and the clip oracles must show unchanged; PySide6 6.12 behaviour on Python 3.14 is
unverified here; `DrawIndirectMulti` backend coverage (D3D11 in particular) is not stated in what I read, so the
count-draw form may need a per-backend feature check or a fallback loop. **Not confirmed:** the exact Qt 6.12.0
release date (taken from the PyPI upload date), that the 6.12.0 wheel bundles Qt 6.12.0 (assumed from the version
match), whether PySide6 exposes any of the new names (the core is C++ against the SDK, so it does not need to),
the fields of `QRhiIndirectDrawCommand`/`QRhiIndexedIndirectDrawCommand`, `QRhi::create` and
`beginOffscreenFrame`/`clipSpaceCorrMatrix`/`backendName` signatures (the pages' text I read did not define them),
and any 6.12 changelog entry beyond "What's New".

## From D12: the problem

**The problem.** Port rule (g) (N2.5 round 4) made Settings and Studio work rebuild-free for a ported mode, but its
per-frame values were still hand-written C++ (Spectrum's `spectrumBlock`), and the reader knew only the schemas compiled
into `frame_abi_generated.h`. A new mode, or a new field in a mode's record, therefore still meant a module build, which
the lead's rule of 14 Nov forbids while a mode is iterated ("new modes are built on the native core only, through its
generic mode content").

## From D13: what the product fullscreen fragments read

Supersedes D12 point 3's refusal of samplers and its "v_uv only" input; the rest of D12 stands.

**The problem.** The first consumers of the background layer (N5.7a's presenter, N5.2a's seven transitions: Crossfade,
Burn, Particle, Ripple, Slide, Warp Dissolve, Wipe) each draw one fragment between two pictures through
`rendering/quick/transitions/fullscreen_pass.py`, and Bubble samples two textures from its ambient render. N2.9's pass
refused every sampler and gave only `v_uv`, so none of them could be drawn without a second pass layer. What the
product fullscreen fragments read (the root cause of the shape, from their baked packs' reflection):
- the transitions: `layout(location = 0) in vec2 vUv` (the item quad's uv, `rendering/gl_programs/item_quad.py`: y up,
  1 at the item's top; each fragment samples at `(vUv.x, 1 - vUv.y)`), `uOldTex` at binding 0 and `uNewTex` at binding
  1 (linear, clamp to edge, no mips: `tools/transition_contact_sheet.py` and the presenter's textures), one pass block
  at binding 18 opening with `uMatrix`, `uItemSize` (only the Python vertex stage reads them), `u_progress`, then the
  transition's own values; Particle, Ripple and Warp Dissolve also `u_resolution`, meaning the viewport's pixels;
- the 2D modes: `v_uv` (the Visualizer quad's uv, `render_contract.py`: y down) and one block; Bubble also
  `u_ambient_texture` (binding 0) and `u_ambient_light` (binding 1).


## From N0.3: run 1's figures and the findings' evidence

##### As proved (N0.3 harness, `native/spike_p1`, run 1, 12 Nov 2026)

Harness 63f0e75e (`src/n03_scenes.*`, `shaders/n03_*` with the production include baked in, `python/run_n03.py`),
built on GitHub and run by the lead with the Khronos layer and `--require-validation`
(`.artifacts/evidence/native_core/n0_3/20261112_n03_scenes/`); the same module rerun with the corrected analysis
(`20261112_n03_scenes_reanalysed/`, no rebuild). One process, four backends: Vulkan on our N0.6 device, OpenGL 4.6,
D3D11, D3D12 (RTX 4090, NVIDIA 617.42). Validation clean: 10 errors, all Qt defect A by ID, 0 unexplained.

- **Scene 2, the known-depth plane: proved on all four.** Through `framed_camera.perspective_matrix` corrected at
  upload, `viewDepthFromDepthTexture` equals the analytical window depth within 1.6e-7 (tolerance 2e-6), the backends
  within 1.2e-7 of OpenGL; the nearer plane wins whichever is drawn first, LESS rejects an equal depth, the cleared
  depth reads 1.0 exactly, the near and far planes clip at the same depths. Negative controls fail where they change
  anything: the depth part skipped (Vulkan, D3D11, D3D12; it changes nothing on OpenGL), no correction (all four).
- **Scene 3, the culled triangle: proved on all four.** Rule 4 evaluated on the uploaded matrix keeps the authored-front
  triangle with Quick's Y-down matrix and an up-facing one, `gl_FrontFacing` agrees, the up-facing image mirrored back
  equals Quick's, and the C++ rule equals `front_face_clockwise` on the same matrix. Negative controls: the front face
  fixed counter-clockwise culls the wrong triangle (up-facing on Vulkan, D3D11, D3D12; Quick's on OpenGL); rule 4 fed
  the uncorrected matrix culls the wrong one on Vulkan and OpenGL (finding F3).
- **Scene 1, the checkerboard: proved on all four except two findings that waited for the lead (F2, F4; decided 12
  Nov, below; run 2 on the decided include and harness is owed, build round 2).** Texel (0,0)
  top-left in memory, the upload row order, `fragTexel`, `fragUv` and `fragPixel` against the writing pass, the std140
  probe from reflected offsets (equal to `Scene3DBlockLayout`'s offsets), the double correction refused: all four,
  the backends identical to OpenGL (max 0). Negative controls fail: the include's flip inverted (all four), no
  correction (Vulkan, OpenGL; it changes nothing in 2D on D3D), the probe packed by hand (all four).
- Two errors of the first analysis, corrected without a rebuild: the sRGB check compared with the exact IEC curve at
  1e-3, but the hardware decode carries 8 significant bits (below); and it compared the other backends with OpenGL's
  decode, which does not exist (F4).

##### Run 1's findings (decided by the lead 12 Nov 2026; drafted as proposals, kept below with their evidence)

All four accepted. Each decision follows its finding; the proposal's text stays as drafted.

**F1. OpenGL keeps texel (0,0) top-left only if the upload correction flips Y for core-owned targets.** Evidence
(scene 1, OpenGL): with the correction `clipSpaceCorrMatrix() x flipY` (the harness's "target" route) every scene-1
check holds and the image is byte-identical to Vulkan's, D3D11's and D3D12's; flipping the readback by
`isYUpInFramebuffer()` (the draft's harness rule) would then show it upside down. With `clipSpaceCorrMatrix()` alone and
the include's flip at 1 (what `rendering/gl_programs/conventions.py:19-21` says the core does), the content is upside
down in memory (`content_upside_down_in_memory`), and `fragTexel`, `fragUv`, the upload fetch and `ndcToUv` all
disagree with the writing pass. `gl_FragCoord` is the memory texel's centre on every backend (all four, exact).
*Recommended rule:* for a target the core owns, the upload correction is `clipSpaceCorrMatrix()` times a Y flip where
`isYUpInFramebuffer()`; the include's flip is 0 for every core-owned target on every backend (it would be 1 only for a
core shader drawing into a bottom-up target it does not own, which D5.2's texture-node composite removes); readbacks
of core targets are never flipped. Correct `conventions.py`'s docstring when this is accepted.
**Decided by the lead 12 Nov:** for the core's offscreen targets the upload correction flips Y on OpenGL; the
include's flip is 0 for those targets on every backend; the core's readbacks are never flipped. Guard: the shipping
Python OpenGL renderer does not change; its targets keep their value until it retires, so the block's values belong to
the target and are set by its host (that renderer writes `OPENGL_CONVENTIONS`, 0, for every target; the core writes 0
for its own), not one global constant. *Rejected alternative:* `clipSpaceCorrMatrix()` alone with the include's flip at
1 on OpenGL (bottom-up rows in memory, a per-pass flip for every sampled texture). *As built:* `conventions.py`'s
docstring says both (3a2e2e51); the harness's "target" correction is this rule. Proof that product pixels did not
move, recorded before and compared after with `tools/conventions_identity.py` (one change for F1 and F2): every mode
(9) and every catalogue transition case (32) IDENTICAL frame for frame, and `pairs` against the parent revision 28 of 28
changed fragment sources IDENTICAL, the multisample-only programs among them (`n0_3/20261112_identity_before*`,
`_after_f1f2*`, `_pairs_f1f2`); `tests/test_conventions_include.py` passes (16).

**F2. `ndcToUv` and `uvToNdc` of the clip NDC are wrong on D3D11 and D3D12 (predicted, confirmed).** Evidence (scene 1,
"target" route, texel (0,0) = the top-left): `fragUv` (0.005208, 0.008929); the clip NDC the rasterizer used (-0.989583,
+0.982143) on D3D11 and D3D12 but (-0.989583, -0.982143) on Vulkan and OpenGL; the production `ndcToUv` gives (0.005208,
**0.991071**) on D3D, the mirrored row; `uvToNdc(fragUv)` gives y -0.982143 against the clip +0.982143. Worst error over
the target: 0.982 in uv y, 1.964 in NDC y, on both D3D backends; 1.5e-7 or less on Vulkan and OpenGL. With the NDC's Y
negated first, the D3D error is 1.5e-7 (`candidate_ndc_to_uv_agrees`, `candidate_uv_to_ndc_agrees`: true on all four).
The cause: D3D's clip Y points up (`isYUpInNDC()`) while its rows are top-down (`isYUpInFramebuffer()` false), and the
correction leaves D3D's Y alone; no matrix can move D3D's NDC +1 off row 0. *Recommended rule:* the conventions block's
reserved `y` carries `ndcYFlip = isYUpInNDC() && !isYUpInFramebuffer()` (1 on D3D11, D3D12 and Metal; 0 on Vulkan, on
OpenGL with F1's correction, and in today's OpenGL renderer), and `ndcToUv`/`uvToNdc` negate Y when it is set.
Consequence: the mapping functions read the block, so any stage that maps (vertex, compute) declares it too;
`tests/test_conventions_include.py`'s "only a program that reads the block holds it" then covers mapping-only programs,
and N1.4's identity runs prove the OpenGL renderer bit-identical with `y` 0. *Alternative:* define `ndc` in the include
as the view NDC (OpenGL form, Y up) and compute it from the uncorrected matrix; rejected here because rule 1 gives
shaders only corrected matrices. **Decided by the lead 12 Nov:** the block carries the "Y up in clip space, rows
top-down" flip in `y`, read by `ndcToUv` and `uvToNdc`; stages that use the mapping functions declare the block; on
OpenGL and Vulkan the value makes them compute what they compute today. *Rejected alternative:* the view NDC (above).
*As built (3a2e2e51), one departure to note:* the block is declared by every stage that includes the conventions (the
fog march and composite now hold it), but the Python renderer's text keeps the authored arithmetic, `ndc * 0.5 + 0.5`
and `uv * 2.0 - 1.0`, and only the native core's text (`#define SRPSS_NATIVE_CORE`, set by the core's bake and the
harness) reads `y`. Reason, measured: with `y` read at run time (0 bound), the composed `ndcToUv(uvToNdc(fragUv))` of
the include test changed its last bits on NVIDIA 617.42 OpenGL (0x3c5d67c8 became 0x3c5d67c0 at the first texel: the
driver no longer folds the arithmetic around a select on a uniform), so a value alone does not keep the renderer
bit-identical. The renderer's `y` is 0 for good, so its text and the value say the same thing; the identity proof under
F1 covers it. `tests/test_conventions_include.py` proves the core's text negates Y when `y` is 1 and is the plain
arithmetic at 0, and that the renderer's text never reads it.

**F3. Rule 4's input is the uploaded matrix, never the OpenGL-form one.** Evidence (scene 3): `front_face_clockwise` on
the uploaded (corrected) matrix keeps the authored-front triangle on all four backends with both matrices; the same
function on the uncorrected matrix culls the wrong triangle on Vulkan (the correction flips Y there) and OpenGL (F1's
flip), with both matrices, and changes nothing on D3D. *Recommended rule:* the core evaluates rule 4 once per pipeline
choice on the matrix after the upload correction, with `ndc_y_up = isYUpInNDC()`; the two prebuilt variants stay.
Today's OpenGL renderer is unchanged (it uploads uncorrected matrices on an identity correction). **Decided by the lead
12 Nov:** the front-face rule is evaluated on the matrix after the upload correction (also recorded in D6, below its
amendments, and in the C++ copy's comment, `native/spike_p1/src/n03_scenes.cpp` `frontFaceClockwise`, and
`front_face_clockwise`'s docstring). *Rejected alternative:* the OpenGL-form matrix (wrong faces on Vulkan and on the
core's OpenGL).

**F4 (new). Qt 6.12.0's OpenGL backend ignores `QRhiTexture::sRGB` for uncompressed formats.** Evidence: on OpenGL the
sRGB-flagged strip samples as byte/255 exactly (max 3e-8; worst 0.287 from the curve at byte 136), identical to the
unflagged strip; on Vulkan, D3D11 and D3D12 it decodes, bit-identical across the three. A hidden probe through
PySide6's QRhi read `GL_TEXTURE_INTERNAL_FORMAT` = `GL_RGBA` for the flagged and the unflagged RGBA8 texture alike, and
qtbase v6.12.0 `src/gui/rhi/qrhigles2.cpp` reads the flag only in `toGlCompressedTextureFormat` (`toGlTextureFormat`
takes no flags). So the cause is Qt's, not the harness's target creation; no rebuild fixes it. Rule 6 ("the `sRGB`
texture flag on every backend") does not hold on OpenGL. Also measured: the hardware decode where it exists carries 8
significant bits (7 fraction bits), worst 0.00375 at byte 251 (1.3 steps of that mantissa, 0.86 of half the gap to the
neighbouring byte), monotonic, every byte kept.
*Recommended rule:* the one sRGB asset (the floor albedo, `scene3d/waveform.py:114`) is uploaded as plain RGBA8 and
decoded in its shader with the exact IEC formula on every backend: one route, bit-identical across backends, no reliance
on a flag one backend ignores. Its parity bar against today's OpenGL renderer (hardware `GL_SRGB8_ALPHA8`) is the
hardware's own precision, at most 0.00375 linear, recorded at the port. *Alternatives:* decode in the shader on OpenGL
only (a block value; the backends then differ by up to 0.00375); or a native `GL_SRGB8_ALPHA8` texture adopted with
`QRhiTexture::createFrom` on OpenGL (a D5.3 service, raw GL, to win a measurement first).
**Decided by the lead 12 Nov:** the floor albedo is decoded in its shader with the exact sRGB formula on every
backend. Filtering consequence, stated: the GPU filters (bilinear, trilinear, anisotropic) and mips the *encoded*
values, and the decode follows, so a filtered sample is `decode(average(encoded))` instead of the hardware's
`average(decode(encoded))`; that is accepted for this one asset (a dark, low-contrast concrete) and is not a general
rule for sRGB assets: another sRGB asset gets its own decision. Qt's behaviour is defect E in
`Native_Core_N06_N07_Qt_Facts.md` section I. *Rejected alternatives:* the two above. *As built (25688bbf):*
`srgbToLinear` in the include (IEC 61966-2-1, exactly); `load_floor_textures` stores the albedo as plain `GL_RGBA8`;
the floor fragment decodes its three albedo reads (the grain pair, the 1x1 mean level, the wet-film ratio). Before and
after on Waveform Ribbon, the mode that owns the floor (every frame of its identity run, 549 frames at 739 x 529):
pixels move, by exactly one 8-bit step (1/255) at most, on 0.513 % of pixels in 296 of 549 frames (the worst frame's
difference image shows the floor band only); no pixel moves by more. Every other mode IDENTICAL (Sphere's last 52
frames differ only because its script switches to Waveform Ribbon at frame 497). Evidence
`n0_3/20261112_f4_floor/` (before, after, difference scaled) and `20261112_identity_after_f4/`. The harness gates the
shader's decode against the exact curve (`srgb_shader_decode_matches_analytic`) and across backends; the sampler's
decode of a flagged copy stays a record.

## Lead decisions on the N0 drafts (12 Nov 2026), as given

#### Lead decisions on the N0 drafts (12 Nov 2026)

The four drafted sections above (D1 to D3 and the transport rule; the rest of D5; N0.3; N0.4) are accepted as
written, with these answers to their questions. "Nothing here is decided" in their headers is history.

**D1 to D3 and the transport rule.**
1. D1: the core maps its own view by name and retires asynchronously on the render thread; the GUI never waits.
   The bounded GUI wait is rejected (it can deadlock against Qt's synchronisation of the two threads).
2. D2: the core acknowledges at the accept edge (parity with today's `take`), not at the swap.
3. D3: geometry moves into the parent-owned arena, two banks per family; the slot shrinks to the base envelope.
   The OpenGL solver's delete-before-allocate order and its leak on a failed dispatch are fixed now, in the
   OpenGL renderer (plan N1), not only in the native path: they are today's defects. The revision-only identity is
   proved or disproved now by the D3 identity test against the Python solver.
4. Transport: the numbering stands (`payload_schema` 1 the tagged Python codec; native `0x100 | mode_code`, the
   version in bits 16 to 23; 2 to 0xFF reserved).

**The rest of D5.**
1. After a device loss the drift solver's GPU-only per-mote state restarts, hidden by the mode's reveal fade (fade,
   never vanish). It is not rebuilt from the log (128 steps cannot rebuild it), and a device loss is rare.
2. The bound: a second device loss on a window before 3,600 presented frames since its rebuild is a backend
   failure: the Visualizer on that window fades out and parks, and D6 point 5's remembered failed start applies.
   Counted in frames at the frame edge, never by a timer.
3. Admission is accounting only (the ownership table and today's capacity envelope); a per-window GPU-memory
   budget is added only if a measurement shows a surface exceeding what the device can hold.
4. Pipelines are device-scoped and survive a mode release: the set is finite and a return to a mode then costs no
   warm-up.

**N0.3.**
1. Core-owned offscreen targets are top-left, Y-down on every backend (Vulkan is the front face; OpenGL is the
   backend that flips).
2. No reverse-Z now; it is decided separately only if the near-plane bead check (plan N1) calls for depth precision.
3. The conventions block has one fixed, reserved binding in every shader; N2 chooses the index once.

**N0.4.**
1. The camera is built in the worker's tick by `core/settings/framed_camera.py` and published in the packet; the
   GUI-thread build is rejected.
2. The two new view floats (exact pixel aspect, exact aperture scale) change an internal message, not a persisted
   shape: no bridge; the message's version is raised.
   *Amended 12 Nov (as built):* three numbers, not two: Extruded Bubble's renderer draws with the aperture scale of the
   whole extent (`framed_aperture_scale(presentation)`, content=False) and Waveform Ribbon with the content's, so
   `FramedView(pixel_aspect, aperture_scale, extent_aperture_scale)` (`core/framed_view.py`, `VIS_SET_VIEW` version 2).
3. Neon Lake's camera axes move into the packet at its port (N5.5), not in N0.

**D5.6, the dependency table (N0.2).** Accepted as written, every row to its chosen route, with these answers:
1. Overflow modes (Sphere, Extruded Spectrum) keep today's look: their target covers the painted overflow footprint
   the stencil allows today, and the composite's coverage term clips to that footprint, not to the item rectangle.
2. The anti-aliased coverage edge replaces the hard `discard` edge, provided the card-clip contract of R-191 holds on
   the native composite (no content under a straight-edge frame pixel; in the corners only under pixels the frame
   covers by at most half): `tests/test_visualizer_card_clip_contract.py`'s rules are the native port's parity bar.
3. A multisampled `background()` stays resolve-first; the per-sample service (D5.3) is admitted for Extruded Bubble
   only if the A/B at its port shows a visible or cost loss (N1.8's rule).
4. The per-pass timer service's form is provisional until the N0.7 harness shows a timestamp around a whole pass from
   where the core records it; until then only the whole-frame time is relied on. *Settled from where the core records a
   pass (N2.6, built 13 Nov 2026; proved when `timer_check.py` passes in its build round):* the core records every pass
   in one place, the frame driver's `beforeRendering` edge, before Qt Quick's pass and outside any render pass (D5.2).
   There the timer brackets each whole pass through `QRhiCommandBuffer::beginExternal()` on the frame's own command
   buffer: outside a pass QRhi first records what it holds into the primary command buffer, so the bracket sits exactly
   between the passes in submission order and no secondary command buffer exists (the research's A.1 worry concerns only
   a timestamp inside a pass, which the core never takes). Vulkan: `vkCmdWriteTimestamp` TOP_OF_PIPE before and
   BOTTOM_OF_PIPE after, in a query pool of the timer's own, reset in the frame before its first write. OpenGL:
   `GL_TIME_ELAPSED` begun before and ended after (QRhi's OpenGL backend issues its recorded commands at
   `beginExternal`, so the query encloses the pass's own GL commands). D3D11 and D3D12: QRhi offers no per-pass time and
   D5.3 gives the service no third form, so what QRhi provides is used there, as on the other two: the whole frame,
   `QRhiCommandBuffer::lastCompletedGpuTime()` of a QRhi created with `EnableTimestamps` (a host opts in at creation).
   No compute-pass external block is needed. Results are latched in a ring of eight frame slots and read only when
   available (no wait bit; OpenGL's availability first); a frame whose slot still holds unread results goes untimed and
   is counted, never waits (a hidden host's unpaced OpenGL frames run ahead of their results; a real window times every
   frame); a switched-off timer's objects go once every result was read; off, the driver holds no timer and no query
   object. The figures reach the frame trace as events 77 and 78 (GPU nanoseconds), read by
   `tools/frame_trace_report.py`; admitted by `--gpu-pass-timing` with `--frame-trace`.
The `glMultiDrawArraysIndirect` start-up requirement is removed (nothing calls it; the only indirect draw is
`glDrawArraysIndirect` in `scene3d/population.py`, which row 14 routes).

## Where the audit of 12 Nov disagreed, in one place

#### Where the audit of 12 Nov disagreed, in one place

With the lead's position of 12 Nov: the composite is a scene-graph texture node, not a render node with our own
stencil (D5.2); native routes are measured services with an OpenGL twin, not five decided raw-Vulkan routes
(D5.3); the device is owned for its second queue and for determinism, not for feature bits, and there is one per
window (D6); Qt's frame submit can wait on our semaphore, so the frame submit does not need to move (D6 point 6);
async work starts with uploads and transition preparation and publishes by latch (D9); the backdrop keeps
saturation, luminosity and dimming at sample time, is built by fragment passes, and SMP's desktop window does not
rely on the system backdrop (D7); the presenter is built early so that Vulkan is rehearsed from the first port,
and Waveform Ribbon and Extruded Bubble are ported before Neon Lake, Extruded Spectrum and Sphere because they
are the measured need and Expanded Visualizer M6 waits on Extruded Bubble (D10 and the plan); multi-threaded
recording is not a plus (D8).

With the decision of 8 Nov: three sentences are superseded and recorded as such in the addendum of 12 Nov in
`Graphics_Backend_Decision_2026-11-05.md` (a raw pass being Vulkan-only; Qt Quick owning the device; async compute
as "not our bottleneck" and only a trigger). Everything else in it stands.

## Measured figures and records the decisions page no longer carries

The full dated records (rounds, ABI numbers, controls, evidence folders) are in git:
`git show 65476be36:Docs/Future_Work/Native_Core_P3_Decisions.md`. Figures kept here because no other page has them
(RTX 4090 unless said):

- **D4.** Against the old `double` programs on the same logs, which recycled 4,431 to 31,524 motes on the wrong tick
  (their spans were float32), the pairs stay within 3.6e-6 at one and eight hours. Worker cost 15 to 17 microseconds a
  tick. Evidence `.artifacts/evidence/native_core/20261112_d4/`.
- **D7.** Pyramid build p90: Vulkan 0.033 ms at 1440p, 0.050 at 4K; OpenGL 0.038 and 0.059.
- **D9.** Cold switch with no cache: 19 units primed in 12.1 s off the render thread; the carried creates 168 ms in all,
  the longest 43.5 ms; a warm switch primed 17 units in 2.1 ms. Before, one unit held the render thread 8.2 s (R-281).
- **D12, Spline Curve.** Its pass was 1.97 ms on Vulkan against 0.030 on OpenGL until its curves were read in place.
- **D12, Bubble** (`n5_1_bubble/20261117_cost_4k/`). The surface with its ambience on: 0.18 ms (Vulkan) and 0.24
  (OpenGL) at 840 x 560; 2.6 and 3.1 ms at 3360 x 2240. The points and mask passes are under 0.02 ms.
- **D12, Oscilloscope.** The bloom grid anchored at the target's origin differed from the Python renderer by up to 5
  levels, and light past the item by 8 on the Trace display; anchoring the scene as the item fixed both (audit 10).
- **D14.** Four samples minus one at 4K: OpenGL 0.45 ms, Vulkan 0.58 (the Python renderer 0.41). Of it, the first write
  of every sample was the largest part. QRhi's depth resolve gave wrong values on both backends.
- **D16.** A display move's storage capture cost the source's record 4 to 7 ms; the seed adds nothing measurable.
  Carried: ten buffers, 11,681,760 bytes, for Extruded Bubble at its maximum.
- **D10.** Vulkan became the default on the operator's word (29 Nov); the two gate rows then open (a frozen build, a
  load session) are moot.

**The comparison with the Python renderers is over.** They are deleted. One verdict was left open then: the Bubble
masked tie at mode-switch input 337 (offer directions 2 and 6, adjacent two-level ties on the mask, after R-242). It can
never be replayed now; no bound was changed for it.

