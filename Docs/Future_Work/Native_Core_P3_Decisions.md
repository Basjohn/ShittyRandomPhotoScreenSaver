# Native core P3: decisions before any C++ (P3.0)

## Summary

The current record of the native core decisions made before and during the C++ work, D1 to D17, covering the core's
shape, Vulkan device ownership, the card-material backdrop, what Parity+ means, async GPU jobs, the flip gate, the Qt
version, generic mode content, scene targets, meshes, compute and post-processing, plus the conventions and camera. Each
section states the decided rule with its as-built record. Superseded text and drafts live in the history file, and the
plan owns the order of work.

## Index

- [Scope and status](#scope-and-status)
- [Scope and progress assessment (16 Nov 2026)](#scope-and-progress-assessment-16-nov-2026)
- [D4. Extruded Bubble's drift solver without 64-bit shader
  floats](#d4-extruded-bubbles-drift-solver-without-64-bit-shader-floats)
  - [The problem](#the-problem)
  - [What the doubles are actually for](#what-the-doubles-are-actually-for)
  - [The decision: no double in any shader, on any backend; precision goes where it is free
    or…](#the-decision-no-double-in-any-shader-on-any-backend-precision-goes-where-it-is-free-or-is-rebuilt-exactly)
  - [What "equal quality" means here, and how it is proved](#what-equal-quality-means-here-and-how-it-is-proved)
  - [First numeric check of (3) (lead, 12 Nov 2026; not yet the D4.1
    test)](#first-numeric-check-of-3-lead-12-nov-2026-not-yet-the-d41-test)
  - [Consequences](#consequences)
  - [As built (D4.1 to D4.3, merged 12 Nov 2026; moved here from the plan when its boxes
    were…](#as-built-d41-to-d43-merged-12-nov-2026-moved-here-from-the-plan-when-its-boxes-were-deleted)
- [D5. The core's shape (decided 12 Nov 2026; the full resource and lifetime contract,
  N0.5…](#d5-the-cores-shape-decided-12-nov-2026-the-full-resource-and-lifetime-contract-n05-was-drafted-and-accepted-the-same-day-d5-the-rest-and-lead-decisions-on-the-n0-drafts)
- [D6. Real Vulkan, and who owns the Vulkan device (decided 12 Nov
  2026)](#d6-real-vulkan-and-who-owns-the-vulkan-device-decided-12-nov-2026)
- [D7. The card-material backdrop on the native core (decided 12 Nov
  2026)](#d7-the-card-material-backdrop-on-the-native-core-decided-12-nov-2026)
  - [Point 1 as built (N5.7a, 14 Nov 2026): the image presenter and background as the
    core's…](#point-1-as-built-n57a-14-nov-2026-the-image-presenter-and-background-as-the-cores-background-layer)
  - [Points 2 to 6 as built (N5.7b, 14 Nov 2026; written before its build round at ABI
    16)](#points-2-to-6-as-built-n57b-14-nov-2026-written-before-its-build-round-at-abi-16)
- [D8. What Parity+ means, and the ranked plus (decided 12 Nov
  2026)](#d8-what-parity-means-and-the-ranked-plus-decided-12-nov-2026)
- [D9. Async GPU jobs (decided 12 Nov 2026)](#d9-async-gpu-jobs-decided-12-nov-2026)
- [D10. The Vulkan rehearsal path and the flip gate (decided 12 Nov
  2026)](#d10-the-vulkan-rehearsal-path-and-the-flip-gate-decided-12-nov-2026)
- [D11. The Qt version the core is built against (decided 12 Nov
  2026)](#d11-the-qt-version-the-core-is-built-against-decided-12-nov-2026)
- [D12. Generic mode content: a mode drawn by the core from data alone (N2.9, 14 Nov
  2026…](#d12-generic-mode-content-a-mode-drawn-by-the-core-from-data-alone-n29-14-nov-2026-proposed-by-the-high-agent)
- [D13. The fullscreen pass and image sampling as a primitive (N4.a, 14 Nov 2026;
  proposed…](#d13-the-fullscreen-pass-and-image-sampling-as-a-primitive-n4a-14-nov-2026-proposed-by-the-high-agent)
- [D14. Scene targets (N3.1, decided 15 Nov 2026; proposed by the High agent, choices A to
  G…](#d14-scene-targets-n31-decided-15-nov-2026-proposed-by-the-high-agent-choices-a-to-g-answered-by-the-lead)
- [D15. Meshes and buffers (N3.2, decided 15 Nov 2026; proposed by the High agent, choices
  A…](#d15-meshes-and-buffers-n32-decided-15-nov-2026-proposed-by-the-high-agent-choices-a-to-j-answered-by-the-lead)
- [D16. Compute passes (N3.3, decided 15 Nov 2026; proposed by the High agent, choices A
  to…](#d16-compute-passes-n33-decided-15-nov-2026-proposed-by-the-high-agent-choices-a-to-l-answered-by-the-lead)
- [D17. Transparency and post-processing as shared stages (N3.4, decided 15 Nov
  2026…](#d17-transparency-and-post-processing-as-shared-stages-n34-decided-15-nov-2026-proposed-by-the-high-agent-choices-a-to-i-answered-by-the-lead)
- [D1, D2, D3 and the transport rule](#d1-d2-d3-and-the-transport-rule)
  - [What exists today (the ground the three contracts stand
    on)](#what-exists-today-the-ground-the-three-contracts-stand-on)
  - [D1. The native reader against the GUI thread closing the mapping (proposed; decided
    by…](#d1-the-native-reader-against-the-gui-thread-closing-the-mapping-proposed-decided-by-the-lead-12-nov)
  - [D2. One consuming reader, a non-consuming head read, and the drop edge (proposed;
    decided…](#d2-one-consuming-reader-a-non-consuming-head-read-and-the-drop-edge-proposed-decided-by-the-lead-12-nov)
  - [D3. Extruded Bubble geometry once per revision (proposed; decided by the lead 12
    Nov)](#d3-extruded-bubble-geometry-once-per-revision-proposed-decided-by-the-lead-12-nov)
  - [The transport rule (proposed)](#the-transport-rule-proposed)
  - [Questions for the lead (D1 to D3 and the transport rule)](#questions-for-the-lead-d1-to-d3-and-the-transport-rule)
- [D5, the rest: resources, lifetime, admission, device loss, and what a mode may not
  do…](#d5-the-rest-resources-lifetime-admission-device-loss-and-what-a-mode-may-not-do-n05)
  - [Today, in source](#today-in-source)
  - [Resource ownership and lifetime (proposed)](#resource-ownership-and-lifetime-proposed)
  - [Admission and dormancy (proposed)](#admission-and-dormancy-proposed)
  - [Device loss (proposed)](#device-loss-proposed)
  - [What a mode's native renderer may not do (proposed)](#what-a-modes-native-renderer-may-not-do-proposed)
  - [Questions for the lead (N0.5)](#questions-for-the-lead-n05)
  - [D5.6 The dependency table: what OpenGL gives that QRhi does not, and the route for
    each…](#d56-the-dependency-table-what-opengl-gives-that-qrhi-does-not-and-the-route-for-each-n02)
- [N0.3. Conventions, written once and tested per backend](#n03-conventions-written-once-and-tested-per-backend)
  - [The conventions, per backend](#the-conventions-per-backend)
  - [The rules (proposed)](#the-rules-proposed)
  - [What today assumes OpenGL conventions (inventory, `rendering/` and `core/settings/`,
    at…](#what-today-assumes-opengl-conventions-inventory-rendering-and-coresettings-at-7ac980d7)
  - [The three test scenes (hidden host, run on OpenGL, Vulkan, D3D11 and D3D12
    where…](#the-three-test-scenes-hidden-host-run-on-opengl-vulkan-d3d11-and-d3d12-where-available-metal-watchlist)
  - [Questions for the lead (N0.3)](#questions-for-the-lead-n03)
  - [As proved (N0.3 harness, `native/spike_p1`, run 1, 12 Nov
    2026)](#as-proved-n03-harness-nativespike_p1-run-1-12-nov-2026)
  - [As proved (run 2, 12 Nov 2026): all three scenes pass on all four
    backends](#as-proved-run-2-12-nov-2026-all-three-scenes-pass-on-all-four-backends)
  - [Run 1's findings (decided by the lead 12 Nov 2026; drafted as proposals, kept below
    with…](#run-1s-findings-decided-by-the-lead-12-nov-2026-drafted-as-proposals-kept-below-with-their-evidence)
- [N0.4. The camera (proposed D5.5; decided by the lead 12
  Nov)](#n04-the-camera-proposed-d55-decided-by-the-lead-12-nov)
  - [What is true in source](#what-is-true-in-source)
  - [Per-frame cost today (evidence)](#per-frame-cost-today-evidence)
  - [Proposed D5.5](#proposed-d55)
  - [Tests that fail without it](#tests-that-fail-without-it)
  - [Questions for the lead (N0.4)](#questions-for-the-lead-n04)
- [Lead decisions on the N0 drafts (12 Nov 2026)](#lead-decisions-on-the-n0-drafts-12-nov-2026)
- [Long-term risks of this direction, and what holds each (audit, 12 Nov
  2026)](#long-term-risks-of-this-direction-and-what-holds-each-audit-12-nov-2026)
- [Where the audit of 12 Nov disagreed, in one place](#where-the-audit-of-12-nov-disagreed-in-one-place)

## Scope and status

**Status (14 Nov 2026; consolidated).** D4 is decided and built. D5 (the core's shape), D6 (device ownership), D7 (the
card-material backdrop), D8 (what Parity+ means), D9 (async GPU jobs), D10 (the Vulkan rehearsal path and the flip gate)
and D11 (the Qt version) were decided by the one-off architectural audit of 12 Nov 2026 (at the lead's request,
answering the operator's direction of 11 and 12 Nov). D12 and D13 (14 Nov) were proposed by the High agent for N2.9 and
N4.a, and D14 (15 Nov, scene targets) for N3.1 with the lead's answers. They bind until the lead or the operator
supersedes one in writing here. D1 to D3 and the transport rule, the rest of D5 (N0.5), N0.3 and N0.4 (D5.5) were
drafted as proposals and accepted by the lead on 12 Nov; this file states each as decided, with the lead's answers
folded in. What each decision built is under its "As built" or "As proved" record. The ordered work is
`Current_Plan.md`, item 8b. **Operator supersession, 23 Nov 2026:** SMP does not immediately follow NF. After the flip,
the active new mode is Concrete Rain (Melt Pool is deferred: operator, 22 Dec), followed by substantial QoL and explicit
operator review. SMP was readmitted on 23 Dec 2026 and follows its plan 02; existing native/compositor/host-agnostic
contracts remain. Any pre-SMP progress percentages or references in dated native-port records are evidence, not
permission to start SMP.

**This file is the current record only.** Superseded text, drafts, round-by-round evidence and the questions the lead
answered are history, not instructions. Each section below names what moved to "the History file":
`Docs/Historical_Work/Native_Core_P3_Decisions_History.md` for the evidence and the rejected alternatives, and
`git show 5aef6ee6d:Docs/Future_Work/Native_Core_P3_Decisions_History.md` for the drafts, inventories and questions too.
A later decision that overrides an earlier one is stated once, in the earlier section as the current rule with a
pointer. The pre-consolidation file is in git at `05d3d079e`.

Inputs: the P2 closeout and its phase-boundary audit (both in git history), `Graphics_Backend_Decision_2026-11-05.md`
(with its addendum of 12 Nov), `Docs/Historical_Work/Native_Core_P1_Spike.md`, and the lead's research of 12 Nov outside
the repository (`D:\Temp\Scratch\SRPSS\research\20261112\`: `native_core_capability_matrix.md`,
`native_core_qrhi_gaps_and_conventions.md`). Qt facts marked *header* were read in the Qt 6.11.2 SDK headers the P1
spike uses (`D:\Temp\Scratch\SRPSS\native_spike\qt\include`); facts marked *unverified* are from knowledge of Qt's
source and are proved in the step named beside them before anything is built on them.

## Scope and progress assessment (16 Nov 2026)

These are rough effort-weighted estimates, not checkbox counts, measured completion or a schedule. Completed
items have been removed from the live plan, and a large mode port weighs more than a small validation repair.
The scopes overlap and must not be added.

| Scope | Estimated complete | Estimated remaining |
|---|---:|---:|
| Shared core substrate and foundation | 65–80% | 20–35% |
| Production migration through the Vulkan flip (NF) | 30–45% | 55–70% |
| Full admitted pre-SMP native/compositor/primitive programme | 20–35% | 65–80% |

The foundation already supplies hosts, frame/packet services, generic programs, compositing, targets, mesh/buffer,
compute, post stages and async jobs. Spectrum, Spline Curve, Bubble and the Oscilloscope use native routes (Bubble
registered and offered on Vulkan since 17 Nov, its live run and long-take proofs remain; the Oscilloscope since 21 Nov;
plan N5.1). Most mode/transition ports, lifetime/device-loss and orientation/display-history work, shared N4 primitives,
Studio/tools migration and installed acceptance remain. The full scope additionally includes admitted N6 high-potential
primitives and compositor/material work before SMP. Conditional mesh-shader work and low-potential primitives without a
consumer are not an indefinite blocker. `Current_Plan.md` owns admission and ordering; the actual routes are in
`rendering/quick/visualizer/native_route.py`.

Recent gains are correctness and reusable capability: partial-resource accounting, sample/capability admission,
complete and correctly bounded mip readbacks, finite parity checks, scissor controls and executable byte/matrix
oracles. These do not establish an overall product speedup. D17 and R-232 retain the defocus performance findings
and uncertainty. Alternate vertex, sorted-fragment and cross-stage shared-resource admission are proved;
the next bounded correctness/performance target is same-layout mesh retargeting. N3.4 compiled-shader research proceeds
independently without profiler repair as a prerequisite.

**The operator's direction these decisions answer to (11 and 12 Nov 2026, verbatim):**

- "Vulkan is not the fallback backend, it needs to be the front strong stable face." OpenGL stays selectable as
  the fallback. A limitation of Vulkan gets a solution of equal quality, not a degraded path.
- "We are a custom OpenGL and Vulkan Pipeline. Vulkan goes through QRhi from your suggestions but it should still
  be Vulkan. If we rely on QT then we run into other issues no?"
- "We want the best native core with Vulkan support we can muster, no shortcuts only smart low limitation direction
  with high potential ceilings. Async compute would be very useful for things like GIL contention, Transitions and
  Visualizers firing at the same time or other calculations but ultimately I leave it to you to get us to Parity+
  with an emphasis on the plus. You've already identified many areas of benefits with high data rings, indirect
  draws and so on but this needs to be your researched and rewarding decision."
- "You need to decide on the card-material backdrop but obviously we want it working and looking appealing."
- "Don't strictly build primitives when they have a consumer, we like to open potential. High potential primitives
  should be built regardless, low potential only when a consumer."

## D4. Extruded Bubble's drift solver without 64-bit shader floats

### The problem

The drift solver (`rendering/quick/visualizer/implementations/extruded_bubble_drift_solver.py`) used `double` in two
compute programs. That is the optional Vulkan feature `shaderFloat64` (absent on Intel Arc, most mobile GPUs and
Apple's; QRhi cannot ask for it), and a lesser second path for such devices would make Vulkan the weaker face there.

### What the doubles are actually for

Three things only: a discrete per-chain knot decision per step, growing phase arguments of `sin`, and one growing
quotient per mote (`progress`, up to 218,500 motes). Everything the draws read was already 32-bit. The inventory is in
the History file ("D4").

### The decision: no double in any shader, on any backend; precision goes where it is free or is rebuilt exactly


One path for OpenGL, Vulkan, Direct3D and Metal alike. No device feature is queried, so no device is second class.

- **(1) Chain decisions move to the engine worker, in float64, as the reference itself computes them.** The worker
  already produces the step record each tick; it also advances each chain's `shift` and takes the `floor`, in
  NumPy float64 with the reference's own arithmetic, and publishes per step and per chain the pair
  (`moved`, an integer; `shift`, a float32, always in [0, 0.008)). The chain program reads those and does only
  32-bit work (moving the knot row by `moved`, updating displacement). This is not an approximation of the
  64-bit decision: it *is* the 64-bit decision, made once, by the code the tests already treat as truth.
  Cost: 240 chains times a handful of float64 operations per tick in the worker (vectorised; microseconds), and
  8 bytes per chain per unapplied step on the transport (about 2 KB for a typical frame, 246 KB for a full
  128-step history).
- **(2) Phase reduction moves to the step record.** The worker reduces `t * k` mod 2 pi in float64 and publishes
  float32 angles per step (four, not three: the swish term grows too, see "As built"). The shader computes
  `sin(angle + c * p)` in 32-bit, both terms bounded. The rule "reduce mod 2 pi in 64-bit before `sin`" is kept; it
  simply runs where 64-bit is free.
  leaves the GPU: at geometry build the worker computes `r = carry / span` per mote in float64 and stores it as a
  high and a low float32 in the two unused floats of the mote's second `vec4` (the geometry record does not grow).
  Each step carries `travel` as a high and a low float32, split by the worker in float64. The shader forms
  `travel * r` as an error-free product of pairs (`fma`-based two-product, results marked `precise` so the
  compiler may not contract or reorder them) and takes its fractional part. That gives about 48 significant bits
  for the quotient; the output is a float32 with 24. At an hour's quotient of 800 the pair arithmetic is exact to
  about 3e-12 of a span, against 1e-13 for a double, and both are four or more orders of magnitude below the
  6e-8 of a span the float32 result can resolve. The geometry-edit rebase (`oldTravel / oldSpan`) uses the same
  pairs.


Rejected: a `double` path where `shaderFloat64` exists beside a second path elsewhere (two solvers, a lesser face);
integrating all drift in the worker (about 4 MB a revision, the cost the GPU solver removed); a camera-relative or
rebased float32 quotient (rounding at every rebase, no closed form to compare against).

### What "equal quality" means here, and how it is proved

The bar is the float64 CPU reference (`MaterialDriftReference`), the same judge the current solver has:

1. **Tick-exact chains:** `moved` for every chain on every tick equals the reference's, as integers, over a long
   recorded drive. Not a tolerance.
2. **Outputs within the current bound, at long horizon:** displacement, shift, phase offset and progress within
   the existing 1e-4 of the reference, on runs that start at an hour's and at eight hours' `travel` and `phase`
   (today's suite covers about four seconds). The current `double` shader is run on the same horizons, so the new
   path is compared with what it replaces as well as with the reference.
3. **No visible difference:** the largest displacement difference converted to pixels at 4K for the nearest bead
   the camera admits, stated as a number.
4. **It compiles for Vulkan:** both programs pass `qsb` (their loose uniforms move into a block) and leave the
   `LEGACY_GL_ONLY` list; the shader-readiness check discovers compute sources instead of using a fixed list.
5. **No cost at rest and no cost rise:** GPU time per dispatch at preset 1 and at 216,000 specks against today's,
   in one alternated session; the worker's tick cost for (1) and (2); a frame with no new step still dispatches
   nothing.

The pair arithmetic is first proved without a GPU: a NumPy float32 model of the shader's exact operation order
(with `math.fma`) against the reference over the long horizons. Only then is the shader changed.

### First numeric check of (3) (lead, 12 Nov 2026; not yet the D4.1 test)

Moved to the History file ("D4"). Result: float pairs hold a constant error of about 2.4e-7 of the longest span from
one hour to 24 hours, where plain float32 degrades to 3 % of a span after a day.

### Consequences

- The solver is not a Vulkan blocker and can be ported by the native core like any other compute pass.
- The step record grew by the reduced angles and the travel pair; chains gain a per-step decision stream; mote
  geometry does not grow. D3 (geometry once per revision) is unaffected.
- A device or driver whose compiler ignores `precise` would break (3). The readiness test therefore includes a
  runtime self-check of the two-product on a known pair at warm-up, on the edge, never per frame; a failure is
  logged and reported rather than silently producing drift.

### As built (D4.1 to D4.3, merged 12 Nov 2026; moved here from the plan when its boxes were deleted)

Evidence `.artifacts/evidence/native_core/20261112_d4/`. Both drift programs have no 64-bit type. Chain knot
decisions equal the reference as integers on every tick. Everything else is within 1e-4 at one and at eight hours
(worst 3.6e-6), where the `double` programs they replace, run on the same logs, recycled 4,431 to 31,524 motes on
the wrong tick (their spans were float32). Beyond the design above: there are four reduced angles, not three (the
swish term grows too); the chain phase offset is a third decision made on the logical side (12 bytes per chain
per step); the seed and the cloud phase offset are carried as pairs. The logical side's added work is 15 to 17
microseconds a tick. The stream ring grew from about 0.4 MB to 3.1 MB of mapped memory (240 chains times the full
history); sizing it is part of D4.6. D4.4 to D4.8 were merged the same day (the plan's N1 note; what is left of
them is two N1 boxes: the beads at the near plane and the drift programs on another driver).

## D5. The core's shape (decided 12 Nov 2026; the full resource and lifetime contract, N0.5, was drafted and accepted the same day: "D5, the rest" and "Lead decisions on the N0 drafts")

Four rules. They are what keeps the ceiling high. Spectrum alone needs none of them. What would be expensive is
adding the rules to the core itself after nine modes and twenty-eight transitions are built on a core without
them: every mode would then be reworked. Built in from the start, they make each new mode cheaper. A new mode
only declares its passes and resources and takes the host, the jobs, the targets and the lifetime from the core;
it never touches Qt Quick or another mode.

**D5.1 The core does not know Qt Quick's frame; a host adapter does.** The core is a C++ library that renders
into targets it owns and hands its results out as textures. A *host* gives it a device, a place to record this
frame's commands and the frame edge; nothing in a mode, a transition or a primitive names a `QQuickWindow`, a
scene-graph type or Qt Quick's render target. Hosts: the Qt Quick window (the saver, Dashboard and both SMP hosts, which
are all Qt Quick windows); the hidden host (parity, capture and release-media tools, the Studio's preview); and,
reserved and not built, a host where the core owns the swapchain and presents by itself (the escalation of
8 Nov). Because only the adapter touches Qt, that escalation, a second window kind for SMP and a Qt upgrade each
change one small file instead of the renderer. This is the answer to "if we rely on Qt we run into other issues":
we rely on Qt at one seam, and the seam is replaceable.

**D5.2 Everything the core draws is recorded before Qt Quick's own pass; what reaches the window is a texture.**
QRhi cannot open a pass inside Qt Quick's pass, so scenes, post-processing, compute and raw blocks must come first
in any case. Decided beyond that:

- One native *frame driver* per window records all of the core's work for that frame, in dependency order
  (background layer, backdrop pyramid, Visualizer scene, overlays), on the window's `beforeRendering` edge. It is
  connected in C++ with a direct connection; a Python slot there would put the GIL back on the render thread.
- Each surface reaches the window as an ordinary scene-graph texture node with a small material of ours (the card's
  alpha, the rounded-rectangle coverage, the quarter turn), not as a `QSGRenderNode` that draws inside Qt's pass (in
  the code a `QSGGeometryNode` with the core's `CompositeMaterial`, `native/core/src/composite.cpp`).
  Qt's renderer then applies clip, opacity, order and batching itself. This is Qt's own pattern: *header*,
  `QQuickRhiItemNode` is a `QSGSimpleTextureNode` and a texture provider driven from `beforeRendering`
  (`private/qquickrhiitem_p.h:27,49`), and `QQuickWindow::createTextureFromRhiTexture` wraps the core's texture
  (`qquickwindow.h:125`).
- The card clip (plan 1C.4: nothing outside the card, nothing under the border's anti-aliased edge) becomes the
  coverage term of that composite material plus Qt's own scissor and stencil. No inherited state is read or
  restored, and the hand-built stencil pipelines the P1 spike's risk 5 feared are not written.
- Because each layer is a texture provider, a QML `ShaderEffect` can sample it. That is what D7's backdrop and
  SMP's sections need, and it costs nothing when nobody samples.
- Exactness: the core renders at the item's device-pixel rectangle and the composite maps texels one to one. An
  overflow mode (Sphere, Extruded Spectrum) renders to a target that covers the painted overflow footprint the
  stencil allows today, and the coverage term clips to that footprint, not to the item rectangle (lead, 12 Nov).
  The first port proves this (Spectrum through the texture node equals the Python renderer's direct draw, also
  under pixel shift and a uniform CUSTOM scale). If it cannot be made exact, that surface falls back to a render
  node with one composite draw (the lead's N3.0 form); the rest of this decision stands either way.
- The coverage edge is anti-aliased and replaces the hard `discard` edge of `clip_host.py`, provided the card-clip
  contract of R-191 holds on the native composite (no content under a straight-edge frame pixel; in the corners only
  under pixels the frame covers by at most half): `tests/test_visualizer_card_clip_contract.py` is the native port's
  parity bar.

The lead's N3.0 form (one draw in a render node with our own stencil) is superseded by the texture node; the cost is
one extra card-sized target for the three modes that draw straight into the window today (Spectrum, Spline Curve,
Bubble).

**D5.3 One definition per pass; native routes come in pairs.** Every pass is defined once by what it computes.
Its default implementation is QRhi, one code path for both backends. Where QRhi lacks a capability or measurably
costs, the capability sits behind a *service* with exactly two native forms, raw Vulkan and raw OpenGL (both
entered through QRhi's external block or on objects the core owns), and the two forms are tested against each
other for identical output. OpenGL 4.6 has every one of these natively (persistent mapping, indirect draws,
per-sample reads, the two-channel float formats, timer queries: the Python renderer uses them all today), so the
fallback is never the lesser path, and the product is what the operator calls it: a custom OpenGL and Vulkan
pipeline with QRhi as the glue. The list of services is closed; adding one takes a line here:

| Service | Why QRhi is not enough (6.11.2) | Admitted when |
|---|---|---|
| GPU timer (per pass) | QRhi times the whole frame only | built with the substrate (D8 plus 2); opt-in, no objects when off |
| Stream ring (persistent mapped) | QRhi stages and copies dynamic buffers | measured against QRhi dynamic buffers at the product's ring sizes; QRhi stays if the difference is under 0.05 ms. **Measured 15 Nov 2026 (N3.2, `mesh_buffer_check.py --rounds stream_ring`, ABI 18 at 07764f4d; the GPU 46 to 49% busy before and 24% after with another SRPSS process drawing, display on): not built.** Against the pair's floor (CPU: the record with the data resident plus one copy of the payload into mapped memory; GPU: the same pass over the data resident in a mesh), the worst medians: 288 KiB on OpenGL, the instance stream +0.033 ms CPU (QRhi's GL fast path is itself a buffer update call) and the storage stream +0.023 ms GPU; 288 KiB on Vulkan, the storage stream +0.024 ms CPU and +0.016 ms GPU; everything at 48 KiB and below within +0.012 ms. Watch: OpenGL's storage route at 160 and 288 KiB shows p90 GPU times of 0.11 to 0.13 ms (medians 0.029 and 0.040) on that busy GPU; recheck on a quiet one before a Waveform port relies on it |
| Indirect and count draws | no indirect draw in 6.11 (*header*) | measured against "draw the maximum, cull in the vertex shader" on the population harness; gone if D11 moves to a Qt that has it. **Retired 12 Nov 2026:** the project is on Qt 6.12, whose QRhi has `QRhiCommandBuffer::drawIndirect`/`drawIndexedIndirect` (feature `QRhi::DrawIndirect`; several draws per call where `DrawIndirectMulti` is reported); the core uses QRhi's form, and "draw the maximum, cull in the vertex shader" remains only for a backend that does not report `DrawIndirect` |
| Per-sample multisample reads | QRhi forbids sampling a resolved multisample texture | only if resolve-first fails a mode's look or cost; parity is single-sampled |
| Formats (RG16F, RG32F, R11G11B10F) | not in QRhi's format list | only where widening to RGBA16F or RGBA32F measurably costs memory or time (N1.7 widens first) |
| Async GPU jobs | QRhi records on one queue | D9 |

A feature with no OpenGL form is allowed only as an opt-in extra that changes nothing by default (temporal
upscaling is the known example). This supersedes the 8 Nov sentence "Such a pass is Vulkan-only: on OpenGL it is
unavailable or takes its QRhi form" (see the addendum in `Graphics_Backend_Decision_2026-11-05.md`).

Each service for **port parity or an enhancement to an existing accepted mode** is a measured admission that must ship
its OpenGL twin; two (formats, per-sample reads) are expected not to be needed for parity.

**Operator supersession, 23 Nov 2026 (D5.3 / D8 / N6.7):** This paired-native-services rule is a parity rule for
existing modes and the pre-flip port, **not** a permanent ban on new Vulkan-native visualizers. Once Vulkan is the
default and the existing modes have passed their required parity gates, a newly authored mode may require Vulkan
and optional capabilities such as `VK_EXT_mesh_shader` for its intended fidelity. Such a mode needs no OpenGL
equivalent (nor a feature-disabled mesh-free copy) because no legacy implementation exists to preserve. Keep its
Vulkan-required capability contract visible and refuse its selection on unsupported backends/devices; preserve
OpenGL's selectable fallback for every already-portable mode. Existing modes remain pixel/behaviour/cost-parity
bound; their optional mesh paths must not silently replace accepted rendering. N6.7 records the feature-admission,
shader, lifetime and proof requirements; this exception adds no second rendering core or host.

**D5.4 No Python on any thread the core runs on.** The render thread and the job thread (D9) never hold a Python
thread state for a native surface: connections are made in C++, introspection lives in C++, and every port reruns
the P1 probe (calls made with a Python thread state: zero).

**D5.7 Where the product module lives (decided 12 Nov 2026, lead).** `native/core/` (C++ and CMake, beside the
harness `native/spike_p1/`), module `_srpss_native_core`; its only Python importer is `rendering/native/`, which checks
the module's Qt version and ABI and is the host adapter's Python face. The spike never ships.

## D6. Real Vulkan, and who owns the Vulkan device (decided 12 Nov 2026)

Operator, 12 Nov: "We are a custom OpenGL and Vulkan Pipeline. Vulkan goes through QRhi from your suggestions but it
should still be Vulkan. If we rely on QT then we run into other issues no?"

**What stands from the 8 Nov decision and the lead's proposal of 12 Nov.** On the Vulkan backend every command the
core records is a Vulkan command; QRhi is a thin C++ recording layer over it (no GIL, negligible overhead), used
where it tracks barriers, frames in flight and render-pass compatibility for us, and bypassed per pass with raw
Vulkan (`QRhiCommandBuffer::beginExternal()`/`endExternal()` and the native handles) wherever D5.3 admits a
service. The OpenGL fallback is the same core on Qt's OpenGL backend. QRhi's compatibility guarantees are limited,
so the core is built against PySide6's exact Qt and every upgrade reruns the parity gates (D11). Qt owns the
swapchain and the frame loop; the core keeps that path Python-free; a core that owns the swapchain stays the
escalation, taken only when a measurement demands it, and D5.1 keeps it cheap to take. D4 is unaffected.

**The decision.**

1. **The native module creates the Vulkan instance and the devices, and gives them to Qt Quick.** One
   `QVulkanInstance` for the process, set on every Vulkan window; for each window a `VkDevice` created by the
   module and handed over with `QQuickWindow::setGraphicsDevice(QQuickGraphicsDevice::fromDeviceObjects(physical
   device, device, queue family, queue index))` before the window is first shown (*header*,
   `qquickgraphicsdevice.h:51`). PySide6 6.11.2 exposes none of this, so it lives in the module, as the P1 spike
   already attaches the instance. Qt renders the UI on our device.
2. **From the first Vulkan host, not from the flip.** The hidden parity host and the rehearsal window (D10) use
   the module's device from their first run, so that every Vulkan hour is spent on the final device model and
   nothing is re-proved when the default changes. The product's OpenGL window is untouched by this.
3. **Why own it.** (a) A second queue: Qt creates its device with one queue, and async jobs (D9) need their own.
   That is the one capability Qt's own device cannot give. (b) Determinism: the API version, extensions, features
   and the choice of GPU are ours, written in one place, identical in the harness and the product and unchanged
   by a Qt upgrade. (c) The escalation and any future SDK that wants its own extensions start from an owned
   device. Feature bits are not a reason: the device enables what Qt's own would (see the amendment below).
4. **One device per window.** With the threaded render loop each window has its own render thread and its own
   QRhi. Two QRhi instances submitting to one `VkQueue` from two threads is undefined, and a queue per window from
   one family exists on some vendors only (many queues on NVIDIA, typically one on AMD and Intel). So each
   window gets its own device, as Qt does today; nothing is shared between displays on the GPU, as today. The
   Visualizer's move between displays (plan 1C.2) keeps its engine session and logical state and rebuilds GPU
   resources on the target device, warmed before the swap. A shared device is reconsidered only with the
   own-swapchain host, where the core serialises submission itself.
5. **Baseline and fallback.** Vulkan 1.2 with the features the D6 proof lists (timeline semaphores among them);
   a job queue is used where the hardware offers one and is otherwise absent (D9's in-frame form runs). A machine
   that cannot give the baseline starts on OpenGL, at start-up, before any window exists, with the reason logged
   and shown where the backend setting is shown. There is never a teardown from Vulkan to OpenGL in a running
   process. A Vulkan start that did not complete is remembered (a small state file beside the settings, no
   environment variable), and the next start uses OpenGL and says so: a driver that crashes at device creation
   must not strand the user.
6. **The lead's open question, answered.** Qt 6.11.2 can make its frame submit wait on, and signal, semaphores we
   supply: `QRhi::setQueueSubmitParams` with `QRhiVulkanQueueSubmitParams` (wait, signal and present-wait
   arrays; *header*, `rhi/qrhi.h:2073`, `rhi/qrhi_platform.h:107-115`). The struct carries no timeline values, so
   the semaphores are binary. Qt waits on them only at `COLOR_ATTACHMENT_OUTPUT` and clears the list after every
   submit, so the wait protects only a job output that is a colour attachment Qt's pass writes or blends into, never
   a job result that a shader samples (D9's amendment). Owning the frame submit is not needed for async work and does
   not move earlier. D9's default route needs no GPU-side wait at all.

**Proof before anything is built on it (plan item 8b, N0.6):** in the P1 harness, a hidden Qt Quick host on the
module's device renders the spike scene pixel-identical to the same host on Qt's own device; validation layers
are clean through create, render, resize and teardown (windows first, then devices, then the instance); the
second queue is found on the development GPU and its absence is forced as a negative control; then one bounded
run of a real window on Display 1 by the lead (swapchain, resize, DPI change, sleep and wake).

**Amended by the lead, 12 Nov 2026, from the Qt 6.12 source facts (`Native_Core_N06_N07_Qt_Facts.md`).**
- The device enables the same features Qt's own device would (every supported feature except `robustBufferAccess`
  and `robustImageAccess`): for an imported device QRhi derives its capability flags from what the physical device
  supports, not from what our device enabled, so a narrower device would make QRhi report capabilities it cannot
  use (`DrawIndirectMulti`, wide lines, shading rate). This settles point 3's "feature bits" question.
- The instance is ours too: created by the module with validation and synchronisation validation enabled in code
  (failing closed when the layer is missing in a harness run), adopted with `QVulkanInstance::setVkInstance` and
  `setApiVersion(1, 2)` (the default is 1.0, and QRhi would treat the device as 1.0).
  `QQuickGraphicsConfiguration::setDebugLayer` and its device extensions do nothing when the instance and device
  are supplied. The sole harness-only environment exception is `VK_ADD_LAYER_PATH`, admitted only by an explicit
  `--layer-path` argument for that process and its children; no registry or persistent setting is changed.
- Lifetime: the device outlives the `QQuickWindow` object, not only its visibility; after our `vkDestroyDevice`,
  `QVulkanInstance::resetDeviceFunctions(device)` (QRhi does not call it for an imported device).
- Translucent windows: Qt's Vulkan swapchain asks for `PRE_MULTIPLIED` composite alpha when the window has an alpha
  format; Qt's own source notes NVIDIA on Windows reports `OPAQUE` only and transparency still works, and the
  Windows plugin applies an empty-region `DwmEnableBlurBehindWindow` to accelerated alpha windows. N0.6 records what
  this machine reports and whether the window is see-through (D7 point 8's first route).

**Amended by the lead, 12 Nov 2026, from N0.3 run 1 (decision F3).** On our device the front face of a culling pass is
chosen by rule 4 (`front_face_clockwise`) on the matrix as uploaded, after `clipSpaceCorrMatrix()` (which flips Y on
Vulkan) and, for a core-owned target on OpenGL, after F1's Y flip; never on the OpenGL-form matrix, which culled the
wrong faces on Vulkan and OpenGL in run 1. For Quick's item matrix the rule then gives counter-clockwise on Vulkan,
D3D11 and D3D12 and clockwise on the core's OpenGL (F1's flip turns the winding); run 1 measured exactly that.


**As proved (N0.6 harness, `native/spike_p1`, 12 Nov 2026; each round built on GitHub and run by the lead; evidence
`.artifacts/evidence/native_core/n06/`).** Six rounds, all PASS after their fixes (the per-round record is in the
History file, "D6"):
- Facts: loader 1.4, RTX 4090, API 1.4.351, NVIDIA 617.42; queue family 0 (graphics, compute, transfer) has 16
  queues, so a second queue in Qt's own family exists; Qt's own device (API 1.2) takes family 0 queue 0 and enables
  109 features (every supported one except `robustBufferAccess`).
- Our instance (API 1.2) and device (the same features as Qt's rule, name for name): the hidden Qt Quick host on our
  device is pixel-identical to the same host on Qt's own device; QRhi feature flags equal; teardown clean.
- Lifecycle and second queue: ten create, render, resize, teardown cycles clean; the second queue is found every
  cycle (family 0, index 1) and executes; its forced absence reports none and the device still renders.
- Owners: the 3 process handles per device create and destroy are NVIDIA 617.42's own, whoever creates the device;
  our code adds none; threads, GPU heaps and Python objects return to baseline.
- Translucent Vulkan window, hidden: NVIDIA 617.42 reports OPAQUE and PRE_MULTIPLIED for an alpha window, Qt picks
  PRE_MULTIPLIED, the alpha in Qt's grab matches OpenGL's, the DWM system backdrop and the project's glass both apply
  and the window keeps presenting. Hidden windows cannot show the composed alpha, so see-through to the desktop is
  the lead's visible run on Display 1 (`Current_Plan.md`).
- Messenger: 0 errors and 0 warnings in render and teardown. Validation layer: owed in the harness round named in
  the plan.

Long-term risk (driver variance): on NVIDIA 617.42 a device rebuild costs 3 process handles that are never returned,
so the product never rebuilds a device except on device loss or window replacement (point 4 already says so).

**Current proof owner:** `native/core/python/host_check.py` and `composite_check.py` replace the P1 build path. Both
accept `--require-validation` and `--layer-path`; required validation aborts before any round if its layer did not load.
Their default rounds stay invisible. The explicit `--rounds translucent --display <exact Qt screen name>
--visible-seconds <seconds> --backdrop
none|system|glass` round (0 < seconds <= 60) refuses a missing or primary display and is bounded by the child watchdog.
It uses the module's own device, with a half-opacity native surface in `composite_check`. No Vulkan `grabWindow` is used
(defect D is avoided). The round requests an alpha buffer, resizes down and restores within the named screen, and
requires frames across both changes. The lead reviews desktop see-through and resize appearance; harness PASS does not
prove composed desktop alpha. DPI and sleep/wake are explicitly unexercised: the lead's separate 60-second named-display
rounds change that display's scale, then sleep and wake it, retaining the sampled size/DPR/exposure/frame records and
inspecting recovery before closing those plan steps. A timeout or failed child can never pass from a JSON record; stale
records are removed before launch. The P1 source remains evidence.

## D7. The card-material backdrop on the native core (decided 12 Nov 2026)

Operator, 12 Nov: "You need to decide on the card-material backdrop but obviously we want it working and looking
appealing."

Today (`Docs/Architecture/Card_Surface_Materials.md` section 3) one owner per display blits Qt Quick's window
target after the wallpaper and dimming are drawn, blurs it into a two-level texture, and every material surface
samples that texture in screen space, failing closed to Normal. No backend can read Qt Quick's own target inside
its pass, so on the native core the source must change. Everything a card sees stays as it is.

**The decision.**

1. **The source is the core's own background layer.** Wallpaper and transition are rendered by the core into a
   target it keeps (D5.2) and composited into the window as a texture node. At rest that texture is simply
   retained: nothing is drawn again, which is the intent of the protected retained-background work, and the
   native path must measure no worse than it. The pyramid is built from this texture. Nothing reads the window.
2. **Built only when the layer changed, only while someone wants it.** The pyramid is rebuilt in the frame in which
   the background layer was re-rendered (a transition frame, a new image, a resize) and never otherwise; it exists
   only while the existing owner counts demand above zero (section 3.2's dormancy is unchanged: with every surface
   Normal there is no pyramid, no pass and no item).
3. **Every transition frame, by budget.** The rate limit goes: the pyramid follows the transition frame by frame,
   provided its measured cost is at most 0.3 ms of GPU time at 2560 x 1440 and 0.6 ms at 4K on the development
   GPU. Where a device misses that, today's minimum-interval rule stays for that device. Measured, not assumed.
4. **A full chain of levels, one texture, one shader.** Dual-filter downsampling to about 1/32, so a material
   chooses its blur by level of detail (a continuous radius: better Mica and Frosted, and room for depth-dependent
   blur later). "One shader, one texture, one sampling path; materials differ only in uniforms" (section 3.5)
   stands. Fragment passes through QRhi are the default: at these sizes compute buys nothing and fragment passes
   run unchanged on the OpenGL fallback.
5. **Dimming, saturation and luminosity stay at sample time.** Dimming is a uniform blend, which commutes with a
   blur, so the material shader applies it to the sampled value and a dimming change refreshes nothing.
   Saturation and luminosity are per material and stay uniforms; baking them into the pyramid would make it
   per-material and break rule 4.
6. **Cards do not change.** The backdrop is a texture provider; `MaterialSurface` samples it in screen space and
   fails closed to Normal by its alpha exactly as today (transparent until the first build, after a resize, or
   when a build is refused).
7. **Rejected (operator, 29 Nov): no glass over the live Visualizer.** Surfaces that overlap it keep what they have: Now
   Playing draws the Normal material (theme RGBA translucency), and the Context Menu keeps its current material over the
   shared wallpaper backdrop, already cheap samples. Frosted glass that shows what is really behind a surface belongs to
   SMP only, where it samples the real desktop (D7 point 8). Invariant 6 of section 2 stands. The proposal was: A
   material surface that overlaps the Visualizer (overlays on the expanded Visualizer, the Context Menu, an SMP section)
   may blend in a blurred copy of the Visualizer layer, bounded to the overlap rectangle, refreshed per Visualizer frame
   only while such a surface is shown, and absent otherwise. This supersedes invariant 6 of section 2 ("the Visualizer's
   content is never read back; nothing runs per Visualizer frame") for the native core only: there the Visualizer is
   already a core texture, so nothing is read back. Gate: at most 0.3 ms at the overlap sizes that occur, and the lead's
   review of the look. The Visualizer card's *own* material keeps showing the wallpaper: its glass is behind its
   content, which is correct for a framed card.
8. **SMP.** In the compositor host (saver and Dashboard builds) the backdrop is this one: the core's own background
   layer through the same pyramid and card shader. In the SMP build's desktop window the material shows the desktop
   behind the window (operator, 12 Nov 2026: "Artwork Backdrop if running MC or Screensaver Profile/Builds. Desktop when
   running dedicated SMP builds. Material is meant to show what is behind, and that is the consistent way to it."). The
   artwork-and-Visualizer layer (a background layer made from the current artwork, with the Visualizer layer where a
   section overlaps it) remains only as the fallback for a device or backend on which the window cannot be made
   see-through, never the chosen look. Routes, in order, proved in N0.6 before SMP depends on them: (1) the Qt Quick
   Vulkan window with a per-pixel alpha swapchain (composite alpha other than opaque) and the DWM system backdrop behind
   it; (2) if the swapchain is opaque on Windows, presenting through DirectComposition (the frame shared to a D3D11
   swapchain for composition by external memory); (3) the OpenGL backend for that one window. The desktop pixels are
   never captured by us: the window is see-through and the system composes, so the cost is the system's. Whether such a
   window can be see-through at all is proved in N0.6 and matters before SMP: the Studio's window is translucent today
   (`ui/studio/surface.py:181,242`) and changes backend with everything else at the flip.

**During the migration.** The product's OpenGL window keeps today's blit until the whole background family is
native in that window (D10); the native backdrop is built with the native presenter and runs from the start on
the Vulkan rehearsal path, so the blit is never needed on Vulkan. At the switch on OpenGL the native backdrop is
compared with the blit on the same frames.

The lead's N0 position differed on saturation and luminosity in the build pass (kept at sample time, rule 5), compute
instead of fragment passes (fragment by default, rule 4) and dimming in the build (sample time). The SMP desktop
window shows the desktop (point 8); the earlier reasoning that it must not rely on the system backdrop is in the
History file ("D7").

### Point 1 as built (N5.7a, 14 Nov 2026): the image presenter and background as the core's background layer

**The Python presenter (read at 899c4475; still the OpenGL route until the background family switches).** One immutable
`PresentationImage` (`rendering/quick/image_state.py`: RGBA8, rows top first) per display generation, owned by the
scene's `BackgroundRenderItem.presentation_image` (one identity, one content). The fit and crop (FILL, FIT, SHRINK)
happen in the image worker at the display's device pixels; the presenter's own rule is the processed image's whole pixel
rect over the item's whole logical rect (linear, no mips, opaque). A display under the Expanded Visualizer stays a
destination and runs the batch as Crossfade (`DisplayManager._display_transition_spec`, plan 01 E0 option C, 30 Nov).
`QuickDisplayRuntime.set_presentation_image` publishes the base and a run's finalization publishes its destination. The
protected retained-background path (07486d83, in the lineage of ce07b991 and 985b9d53) at rest is a `QSGImageNode` under
an opacity node retained by Qt with no Python per frame; the custom `BackgroundRenderNode` sits behind an opacity-0
node, drawn only for a run, a proof or a pixel oracle. On Vulkan (D10 point 2) neither exists and the window shows black
where the wallpaper will be. The read-first detail is in the History file ("D7").

**As built (boxes 2 and 3, ABI 15, merged at 07433be2) and proved on the GitHub build at d7d2d0f9 (evidence
`.artifacts/evidence/native_core/n5_7a/`).** `background_layer_check.py`: N57A PASS (OpenGL native equals the Python
presenter on 12 photo, fit and dpr combinations under the overscan placement; Vulkan equal; nothing recorded at rest;
the GPU cost equal to the protected retained-background path's); N38 and N25 PASS; the fullscreen pass verdict
unchanged; 865 tests on the merge. Still owed: the lead's Display 1 and Display 0 rehearsal (`Current_Plan.md`).
1. *One owner of the fit and crop* (`rendering/quick/background_placement.py`): the worker's processed image's whole
   pixel rect over the background item's whole logical rect. The Python presenter's `QSGImageNode` reads its source rect
   and rect from it (the same values as before: the protected path is not retuned), and the native layer its pass's
   `u_source_uv`. A test moves the owner and sees both paths move.
2. *The layer is N4.a's fullscreen pass, as a still* (`mode_content.h`, "Stills"): a generic mode item with no stream,
   its frame its textures, settings and card; its program is checked against an empty schema. It records only when what
   it draws changed: the record that hands a new photo to its upload job keeps the target and records no pass (the
   previous photo stays, never a blank), and the commit's record (the frame edge the job's latch publishes at) draws the
   new one once. At rest nothing is recorded; Qt composites the retained target.
3. *Its pass* is the product file `rendering/quick/qml/shaders/background_layer.frag` (baked by `tools/regen_qrc.py
   --shaders`, shipped with the QML): the photo at `u_source_uv` over `vUv`, linear, clamped, no mips, as the retained
   node samples it; replace.
4. *The composite* takes two options: `layer` ("background": the frame driver records the window's background-layer
   surfaces before every other, D5.2's order, so N5.7b builds its pyramid from a layer drawn first in the frame) and
   `opaque` (the material without blending: Qt draws it in its opaque pass, as the retained image node it stands for,
   and blends it while its opacity is below one).
5. *The photo's textures are the core's*: the item's `PresentationImage` is copied once into the core (GUI thread) and
   uploaded by N3.8's job service on a Vulkan device with a second queue (in the frame elsewhere). The wrapped-texture
   bridge (PR-04) is OpenGL only and is not used; it retires with the Python presenter.
6. *The route* (`rendering/quick/render/native_background.py`): on the native background's backend (Vulkan)
   `BackgroundRenderItem` makes the layer, a composite item in itself, at its first image, and hands it every image at
   the same edge the Python presenter takes it, so image ownership, the identity rule, covered-display admission and the
   timing stay the item's and the runtime's. The layer fades in with its first photo and out when the image goes or the
   core's content fails; a lost texture is sent again from the item's image; the scene's retirement closes it before the
   root. On OpenGL nothing native is made. Known limit until N5.2a: on Vulkan a transition is not drawn (D10 point 2),
   so the base photo changes at the run's end as a cut from one photo to the next, never through a blank.
7. *What the build round must prove* (`native/core/python/background_layer_check.py`): rule (a) OpenGL native equal to
   the Python presenter's frames on real photos (landscape, a FILL crop, portrait and a 3:1 aspect, FILL and FIT) at dpr
   1 and 1.5 under the overscan placement; rule (b) Vulkan within 1 level; the route through `BackgroundRenderItem` on
   Vulkan; photo changes through jobs (the hand-over keeps the previous photo and records no pass, the commit draws the
   new one exactly, no fallback, the render thread's and the GUI thread's cost per change); nothing at rest; the cost at
   rest at 2560 x 1440 against the protected retained-background path; the lost edge and teardown in flight; validation
   clean. Then the lead's Display 1 and Display 0 rehearsal with the wallpaper and music.

### Points 2 to 6 as built (N5.7b, 14 Nov 2026; written before its build round at ABI 16)

`native/core/src/backdrop.{h,cpp}`, shaders `backdrop.vert`, `backdrop_seed.frag`, `backdrop_down.frag`,
`backdrop_up.frag`; the route `rendering/quick/render/native_surface_backdrop.py`; the proof
`native/core/python/backdrop_pyramid_check.py`.
1. *Level for level the Python pyramid* (point 4): 1/2 to 1/32, the heavy chain's one 1/16 scratch, the output's light
   (level 0, 1/4) and heavy (level 1, 1/8) levels, from the Python constants and its `_DOWN`/`_UP` term for term
   (`tests/test_native_backdrop.py` holds both). The output is one QRhi texture with mips; MaterialSurface's lod runs 0
   to 1, so the levels past 1 are never sampled. "The full chain" is the Python chain to 1/32; a continuous radius past
   level 1 would change the materials' look and is not built.
2. *The seed reads the layer where it lies in the window* (the blit's position, black outside the display, rows in the
   window framebuffer's order so the output is sampled in screen space as the Python texture is). Emulated on OpenGL
   before the build (the core's shader files against the Python blit, two PERSONALSET photos): at the exact halving the
   interior is equal and a few outermost texels differ by 1 level; at the product's R-63 placement (one pixel of
   overscan, an odd window) about 4 % of the first level's texels differ by 1 level (the blit's own coordinate
   arithmetic), at most 1 level on the outputs (single first-level texels on a sharp edge reach 2). Rule (a) is
   therefore proved on the outputs within 1 level and on every level within 2, exactness recorded as a fact.
3. *Dimming in the seed, not at sample time* (a deviation from point 5, the lead's call): point 6 and the plan keep
   MaterialSurface unchanged, so the pyramid carries the dimming as the Python one does (the layer times one minus the
   dimming, one rounding instead of the window's blend and the blit's); a dimming change is one build, as it is one
   refresh today. Moving it to sample time later is a change to `surface_material.frag` on both routes.
4. *When it builds* (points 2 and 3): at the frame edge right after the background layer (D5.2's order), only when the
   layer's surface drew a frame the pyramid has not built from (`Surface::drawnGeneration`, new per drawn content
   frame: a still's kept hand-over frame builds nothing), or once when made, woken, resized, the dimming changed or a
   harness asks; never otherwise (one atomic at rest). No minimum interval: every layer frame is followed (point 3's
   budget measured by the proof's cost round).
5. *Demand and failure* (points 2 and 6): the owner's demand 0 parks the item (every QRhi object released and the
   pyramid unregistered at the next sync); the provider hands out the output only once a record wrote it, and the output
   is transparent when made and whenever the window holds no layer frame, so cards show their Normal fill. A build whose
   QRhi object cannot be made leaves the output as it was (transparent until a first build).
6. *The route*: `SurfaceBackdropOwner` takes the core's item on the native background's backend with the core loaded
   (Vulkan); OpenGL keeps the Python pyramid. The owner's one-shot edges hand the core only the dimming; a photo, a
   resize and a transition frame reach the pyramid through the layer itself. Limits: the layer's own fade-in opacity is
   not in the backdrop (the cards see the full photo while the layer fades in with its first photo); point 7 was
   rejected.

*As proved (ABI 16 build, round 1; `.artifacts/evidence/native_core/n5_7b/20261114_n57b_round1*/`).* N57B PASS on OpenGL
and Vulkan with validation (Qt 6.12.0's excused defect A only). Levels: the OpenGL native levels equal the emulation
before the build (the outputs within 1 level of the Python pyramid; at the product's R-63 placement one first-level
texel at 2); Vulkan within 1 level of OpenGL. Cards: the five materials' cards on the dark and the bright wallpaper,
native on OpenGL equal to today's and Vulkan equal to OpenGL but for a handful of grain-hash pixels (the look-review
sheets `cards_review_{dark,bright}.png`). Cost per build (p90, the core's GPU timer): Vulkan 0.033 ms at 2560 x 1440 and
0.050 ms at 3840 x 2160, OpenGL 0.038 and 0.059 ms, against the 0.3 and 0.6 ms budgets; the render thread 0.04 ms
(Vulkan). Nothing at rest; one build per photo commit (none at the Vulkan hand-over) and per dimming change; cards
exactly Normal before the first photo; parked: no QRhi object and no build. A Crossfade drawn on the layer (N5.2a): one
build per layer frame (6 of 6), the glass card following every step, nothing after. The route, teardown and the
regression harnesses (N57A, N38, N25, N52A) pass on the same module. Found on the way, today's OpenGL path (not the
native one): after the Python backdrop's first publish its heavy level (level 1) is overwritten once before the next
refresh (consistent with Qt generating the wrapped texture's mips from level 0, `surface_backdrop.py`
`_publish_texture`), so Acrylic, Frosted, Mica and Smoked show a sharper blur than designed until the next refresh (up
to 19 levels on the bright photo); the proof's cards round records it (`todays_first_publish_against_steady`) and
compares against today's steady state.

## D8. What Parity+ means, and the ranked plus (decided 12 Nov 2026)

**Parity is four things, each a gate at every port and again at the flip:**

1. *Pixels.* On OpenGL, the native renderer equals the Python renderer it replaces on single-sampled targets
   through the existing gate (`tools/visualizer_replay/owner_render_parity.py`). On Vulkan, the same scene equals
   the native OpenGL result within a tolerance the port states and justifies (the P1 spike measured 0 to 3 of
   255 between backends on trivial content). Multisampled output is judged repeat-relative, never exact.
2. *Behaviour.* Settings, Studio and engine-worker parity; fades; lifecycle and retirement; nothing per frame at
   rest. Reactivity is unchanged by construction (the packets are the same) and is shown once per mode with the
   music-response trace.
3. *Cost, no worse on any axis.* GPU time per pass, render-thread CPU time, late frames, GPU memory, working set
   and first-reveal time, at the card and at display size, beside the Python path in one session.
4. *Stability on Vulkan.* Rehearsal hours (D10), sleep and wake, a display arrangement change, device loss
   recovered by rebuilding from the last packet, and the start-up fallback proved by a forced failure.

**The plus, ranked by reward against cost.** Each is built on the core, proved on its own harness and costs nothing
at rest. Existing-mode port/performance pluses have an OpenGL form under D5.3; explicitly post-flip Vulkan-native
new-mode capabilities follow D5.3's 23 Nov supersession instead. The gate is what admits it into the product.

| # | Plus | What the user or the project gains | Cost | Risk | Gate that admits it |
|---|---|---|---|---|---|
| 1 | Python-free render path | Frame pacing that no longer depends on the GIL, in every mode; this is the measured reason for P3 (Waveform Preset 4 renders 10.4 ms median under load against an 8 ms budget on the worker path; Extruded Bubble 8.2 ms at display size) | The port itself | The size of the port | Per port: zero render-thread calls with a Python thread state; the mode's render median and late frames beside the Python path; under load only in a lead-run session after the operator's yes |
| 2 | Per-pass GPU timing in the frame trace | Every later optimisation and every port is measured per pass in the real window instead of per frame in a lab | Small | Low | Off: no query objects exist and the trace has no cost; on: figures agree with the offline tools on one scene |
| 3 | Async GPU jobs: image upload, mips, derived maps and transition precompute off the frame (D9) | No hitch at an image change or a transition start while a Visualizer runs; the 14 ms image-change constraint goes | Moderate | Cross-queue synchronisation; devices with one queue | D9's proof: p99 frame time and late frames across image changes with a Visualizer running, async against in-frame |
| 4 | Mixed-resolution soft layers (P4, N4.f) | Display-size and 4K budgets for fog, bloom, reflection blur and glows; the base for smoke; lines, dots and rims stay at full resolution | Moderate | Halos at depth edges | Per mode: stills side by side reviewed by the lead and GPU time before and after; never whole-frame upscaling |
| 5 | The backdrop every transition frame with continuous blur levels | Visible: materials that follow a transition instead of stepping, | Small to moderate | Cost at 4K | D7's budgets and the lead's review |
| 6 | High-potential 3D primitives without a prerequisite consumer (N4.c, N4.d wet masks, N4.h, N4.k, N4.m, N6.1 to N6.3) | Reusable populations, shadows, soft light, water fields, believable geometry and smoke; six optional musical demonstration integrations now approved (23 Nov) | Moderate each | Empty showcases with no production utility, or art tasks blocking core migration | Each independently proved on harness, GPU median/p90, lazy use and retirement. Prefer **six real, Studio-adjustable, musically reactive integrations** in existing accepted modes, with new freely authored demonstration presets, over disposable WebPs; this artistic work is **after the host mode's parity, native N5.8 Studio migration and NF**, never an original-port/flip gate. All six detailed in Current Plan N4/N6 box; no automated test ever uses a preset. |
| 7 | GPU-driven populations with count draws | Populations of 10^5 to 10^6 with GPU culling and no readback, for droplets, debris, sprites | Moderate (smaller since Qt 6.12: the indirect draw is QRhi's own, no raw service) | No indirect draw in QRhi 6.11 (resolved by Qt 6.12, 12 Nov) | The population harness at one million sprites against "draw the maximum, cull in the vertex shader"; the two existing transitions port on the simple route |
| 8 | Persistent high-rate rings | Larger histories and denser strands and particles at one copy per frame | Small | Low | D5.3's measurement; not built if QRhi's dynamic buffers are within 0.05 ms |
| 9 | HDR output | Emissive scenes on an HDR display | Moderate | Window format and tone mapping per backend | Not admitted; reconsider after the flip |
| 10 | Per-pass temporal upscaling, descriptor indexing, ray tracing | None today | High | High | Not admitted: low potential until a consumer exists (the operator's rule); D6 keeps the door open |
| 10a | Mesh shaders (plan N6.7; operator, 13, 23 Nov and 4 Dec: for fidelity) | Procedural geometry, especially new real 3D environments | High | Moderate | Bring the reusable `VK_EXT_mesh_shader` service online first in a focused native harness: feature/limit discovery, shader admission, raw-pass integration, barriers, validation, bounds, teardown/device loss and measured cost. **Melt Pool is the preferred first production/artistic consumer**, then Concrete Rain, because new post-flip Vulkan-native modes carry no legacy OpenGL picture/parity debt and may require the feature without a fake twin. Kelp Cathedral remains an approved optional post-N5.8/NF Extruded Bubble consumer and may ship earlier only if independently scheduled; it is not the foundation, acceptance oracle or prerequisite for Melt/N6.7, because that would drag accepted-mode OpenGL gating, Studio controls and demonstration-preset work into primitive bring-up. Existing accepted-mode *rewrites* still require parity-preserving cross-backend alternatives; new optional art may simply be Vulkan-only and disabled elsewhere. |

Multi-threaded command recording, which the lead listed as a CPU-side plus, is **not** a plus worth building: a
frame here is a handful of passes and well under a millisecond of recording, and QRhi's command buffer is
single-threaded. It is reconsidered only if a trace shows the render thread recording for more than 2 ms.

**Where the plus sits in the order****23 Nov operator acceptance contract for D8 plus 6:** The six approved
demonstrations are Kelp Cathedral (Extruded Bubble: N6.7/N6.2/N4.h), Smoke Signals (Waveform: N6.3/N4.f2), Rainfall Echo
(Neon Lake: N6.1/N4.d), Shadow Theatre (Waveform: N4.h), Abyssal Lanterns (Extruded Bubble: N4.m/N4.c) and Rain-Slick
Floor (Waveform: N4.d). Each is an **additional optional production feature** with authorable visual properties and
independent musical response controls in its existing mode Studio, followed by a new freely editable example preset. The
core can prove a high-potential primitive independently before use; the six artistic integrations wait for that mode's
*accepted* native port, the **N5.8 Studio-native switch, and NF**. No old preset has to change; no consumer may be made
a native-flip gate. No automated test may use any real preset, including schema/read/save or demonstration acceptance:
test-owned synthetic inputs and ephemeral test preset shapes only. See Current Plan N4/N6 box.

 (the plan places each): 2 with the substrate, so every port is measured with
it; 3 proved on the harness before the substrate and used first by the presenter; 5 with the presenter; 4 after
Waveform Ribbon and Extruded Bubble are native, before Expanded Visualizer M6; 6, 7 and 8 on the primitives track,
never holding the flip; 1 is every port.

## D9. Async GPU jobs (decided 12 Nov 2026)

Operator, 12 Nov: "Async compute would be very useful for things like GIL contention, Transitions and Visualizers
firing at the same time or other calculations".

**What it is, plainly.** Async compute is scheduling on the GPU. It does not touch the GIL: the GIL is removed
from the logical tick by the engine worker (P2, the default) and from the render thread by the Python-free core
(D8 plus 1). What async work does solve is the other half of the operator's sentence: the GPU work of several
owners landing in one frame (a transition's preparation, the Visualizer's frame, an image upload, the backdrop)
and making that frame late. One caution, so that nobody expects more: on a single GPU a second queue does not
add throughput; the gain is that long work no longer lengthens one frame's command buffer and the driver can
interleave it. It is measured before it is trusted, per vendor.

**The decision.**

1. **Jobs, not only compute.** The core has one native job thread per device, with its own queue (compute and
   transfer), command pool and resources. A job is self-contained: it uploads its own inputs and writes its own
   outputs. The thread and its QRhi are created at the first job (a device that never runs one holds neither), then
   parked on a condition variable; it wakes only for a job (no polling, no timer).
2. **First consumers, in order of reward.** (a) An incoming photo: the texture upload, its mips, the reflection copy,
   the backdrop seed, and what the next transition needs prepared (edge field, propagation field, population scan). Two
   rules, both current. The photo upload (N3.8, built): a frame never waits for the job; the old picture stays drawn
   until the item's textures commit together. A transition's start (N5.2g, not yet built): the transition starts on the
   job's completion edge, with a deadline after which the in-frame form runs. (b) Warm-up: static meshes, heightfield
   builds, probe filtering, raw pipelines. (c) Simulation steps (the drift solver, Waveform's five passes, fog, later
   the surface field and smoke) stay in the frame by default: they are small and tied to the frame; one moves to a job
   only by its own measurement and a line here.
3. **Synchronisation route: latched publication.** Job outputs are raw resources of the core, shared between the
   graphics and job queue families. A job writes a back slot. The job thread waits for its own submission on its
   own thread and then publishes one atomic "generation N is complete" edge; the frame driver reads it at the
   start of a frame and swaps front and back. The graphics queue never waits for the job queue, Qt is not
   involved, and a frame is never held. A job never reads a resource Qt's queue wrote in the same frame.
4. **The exception, when a frame must contain this frame's job result:** the job signals a binary semaphore and
   Qt's frame submit waits on it (`QRhi::setQueueSubmitParams`, D6 point 6). Not used for parity; each use is a
   line here.
5. **The in-frame form always exists.** The same job body recorded on the graphics queue in the frame: on the
   OpenGL fallback, and on Vulkan devices without a second queue. It writes the same outputs, so async changes
   when work happens and never what is drawn. For class (a) and (b) the consumer waits for the completion edge,
   so there is no visible difference at all.
6. **Teardown and loss.** The job thread is quiesced by the same barrier as the packet reader (D1) before a device
   is destroyed; a job in flight at retirement is abandoned and its slot dropped (the drop edge of R-184).

**How it is proved (plan item 8b, N0.7), before the substrate depends on it:** a fixed scene at the display's rate
in a hidden host: a heavy job (the edge field at 4K, repeated) run in-frame and as a job with frame GPU time median,
p90 and p99 and late frames; the outputs hashed and identical between the two forms; no Python thread state on the
job thread; validation with synchronisation validation clean; retirement and device destruction in the middle of a
job without a crash or a leak; zero wake-ups of the job thread at rest over a minute. If no gain, compute jobs stay
in-frame on that vendor and the job thread is kept for uploads.

**Amended by the lead, 12 Nov 2026, from the Qt 6.12 source facts (`Native_Core_N06_N07_Qt_Facts.md`).**
- Point 4 does not protect a sampled job result: Qt's frame submit waits on the semaphores passed through
  `setQueueSubmitParams` only at `COLOR_ATTACHMENT_OUTPUT`, binary semaphores only, and the list is cleared after
  every submit. So a job result that the same frame's shaders sample is never consumed through point 4; it is
  published by the latch (point 3) and used from the next frame. Point 4 stays only for a job whose output is a
  colour attachment Qt's pass then writes or blends into, and each such use is still a line here.
- Point 3, the queue family: QRhi creates its images and buffers with exclusive ownership and never records a queue
  family ownership transfer. The first proof (N0.7) uses a job queue in the same family as Qt's graphics queue; a
  different family needs raw resources created with `VK_SHARING_MODE_CONCURRENT` and imported with `createFrom`,
  built only if the same-family measurement shows a reason.
- The completion edge is `QRhi::finish()` on the job's own QRhi (it waits for that QRhi's queue only), or a fence on
  raw submissions; `endOffscreenFrame` waits only when a readback is pending, so it is never relied on as one.
- Whether a second QRhi may drive the same `VkDevice` on its own queue is undocumented: N0.7 proves it under
  synchronisation validation, or the job thread records raw Vulkan on its queue (the job bodies are written so
  either form records them).
- Teardown: the job thread is quiesced first, then `vkDeviceWaitIdle` (Qt's `vkQueueWaitIdle` covers its own
  queue only), then the device.

*Accepted by the lead, 12 Nov 2026 (N0.7 rounds 1 to 4).* **Verdict: jobs for compute on this vendor (NVIDIA RTX
4090, driver 617.42, Qt 6.12.0), and uploads.** The job service as built: one job thread per device with its own QRhi
on our VkDevice and the second queue of Qt's graphics family (family 0, index 1); the job bodies are QRhi, not raw
Vulkan (a second QRhi on one device proved clean under synchronisation validation). Three slots per job kind; the job
waits on its own `QRhi::finish()` and publishes one atomic generation; the frame driver reads it at frame start and
Qt's QRhi imports the slot with `createFrom`, layouts handed over both ways with `setNativeLayout`.
- Measured (the 4K edge field, 165 Hz, hidden host, 600 frames per form): in-frame, every job frame is late (40 of
  1,200 late, frame GPU p99 about 32 ms); as a job, 0 late and Qt's frame GPU p99 unchanged at 0.02 to 0.04 ms. The
  cost moves to the job's latency, long and uneven (GPU wait median 20 to 33 ms, p99 up to 217 ms with other GPU
  users running; the tail is not attributed), so consumers of class (a) and (b) wait for the completion edge with
  point 2's deadline and in-frame fallback, and simulations stay in the frame (point 2c).
- Hash-identical outputs; no Python thread state on the job thread; synchronisation validation clean on the job path
  (only Qt 6.12.0's finding A, every QRhi texture's creation); twelve retirements with GPU work in flight by both
  routes without a crash, handle growth beyond the driver's 3 per device, or a leak; 60 s at rest: 0 wake-ups.
- Limits: the host's scene is light (frame GPU 0.02 ms), so contention under a heavy Visualizer frame is not yet
  measured (N3.8 re-measures it as D8 row 3 states); AMD and Intel are unmeasured; a device with no second queue in
  the graphics family runs the in-frame form (D6 point 5). The full measurements are in the History file ("D9").

Rules N0.7 gives N3.8 (the core): the job thread uses no other thread, so no QPainter and no QImage conversion on the
job thread or the render thread (QPainter's large antialiased fills into a non-premultiplied image start Qt GUI's
pooled threads, finding F of the facts document's section I); the core's render targets keep their contents
(`PreserveColorContents`) and are primed once at creation, and again before a loading pass after any readback or
sampling (findings B and C); the core never grabs the swapchain (finding D: Qt Quick's `grabWindow` on Vulkan); slots
are imported into Qt's QRhi with `createFrom` and their layouts handed over with `setNativeLayout` both ways;
retirement releases Qt's wrappers of the slots first, then quiesces the job thread, then the device waits idle; a
device's job QRhi takes debug markers when validation is on. Owed: the validated N0.6 device rerun with the
prime-after-readback fix (N0.7 build round 4); the A excuse goes with the next Qt 6.12 patch release.

**As built (N3.8, 14 Nov 2026; the service's shape, written before its code, `native/core/src/job_service.h`).** The
first job is a photo's upload and its GPU mips into one of N4.a's core-owned textures (D13 point 4).
1. *One job service per device.* The module's Vulkan device asks for two queues of Qt's graphics family when the family
   has them (index 0 Qt's, index 1 the job's, priority 1.0 and 0.5, N0.6's layout); a family with one queue gets no job
   thread, and every upload runs in its in-frame form (D6 point 5); since ABI 88 its pipelines still compile off the
   frame (point 2 (b), 3). The service object exists from the device's creation; its thread and its QRhi (on our
   `VkDevice`, the job queue, its own allocator: facts C1) are created at the first job, so a device that never uploads
   a photo holds neither. One `QThread` without an event loop, parked on a `QWaitCondition`: no polling, no timer, every
   return from the wait counted. A job QRhi that cannot be created fails the service closed: every job then runs in its
   in-frame form.
2. *Jobs own every input.* An upload job holds the image's pixels (N4.a's `TextureImage`, shared and immutable), its
   size and whether it has mips; it reads nothing of a live frame, of the item or of Qt's QRhi. It creates its output in
   the job QRhi, one new texture per image (never a slot a frame may be reading, so no queue writes what another reads),
   records the upload and the mips, submits, drops the pixels, then waits for its own queue with `QRhi::finish()` on its
   own thread.
3. *The latch.* Each job is a ticket with one atomic state (queued, running, done, failed, cancelled, abandoned).
   Publication is the job thread's compare-and-set from running to done, after the result (the native image and its
   layout) is written; the job thread then asks the item for a frame (a queued `update()` on the GUI thread through the
   item's notifier, never a call into the item from the job thread). The consumer reads its tickets at its record (the
   frame edge, render thread). An item's textures commit together: one record swaps every changed texture of the item,
   and only once every changed texture's job is done or failed (a transition never pairs a new picture with an old
   one). Until then the textures it holds are drawn (the old picture stays; an item's first picture draws nothing until
   its job is done, under the card's own fade). Qt's QRhi imports a done job's image with `createFrom` and the job's
   layout. A frame never waits for a job.
4. *The in-frame form always exists* (point 5): the same upload recorded into Qt's frame, N4.a's path. It runs on
   OpenGL (no second context), on a Vulkan device without a second queue, for a job that failed (fail closed: the
   ticket keeps the pixels until the job recorded them, and the commit uploads them in the frame), and under the
   harness control `in_frame` (the measurement both ways). Both forms write the same texture; only when differs.
5. *Cancellation.* A superseded image (a new one of the same name) or a removed texture cancels its ticket by
   compare-and-set: a queued job never runs; a running one drops its output on its own thread after its GPU wait (Qt
   never saw it); a job that published before the cancel landed hands its output to the consumer, which releases it at
   once (never sampled).
6. *Lifetime against Qt's frames.* A published image is released (on the job thread, by its own QRhi) only after the
   last Qt frame that sampled it completed: the consumer hands the replaced image to its window's retire list stamped
   with the frame edge of its last use, and the frame driver releases it at the edge `stamp + FramesInFlight` (Qt's
   `beginFrame` of that frame waited for the stamped one), or at once after `QRhi::finish()` outside a frame (the scene
   graph's invalidation, the driver's release). An entry no driver released stays held until the service stops, after
   Qt's QRhi is gone. Releases wake the job thread once per image change, never at rest.
7. *Teardown* (point 6, D1's barrier). The device's destruction quiesces the service first, on the thread that destroys
   the device and never in the GUI's close: the job in flight is abandoned (dropped unpublished after its own GPU wait),
   queued jobs are abandoned, every image the service still holds is destroyed, its QRhi is destroyed (its own queue
   idle) and the thread joined; then `vkDeviceWaitIdle` and the device. A content released with jobs in flight (its node
   deleted) cancels them; nothing waits on the render thread.
8. *The destruction barrier sees them* (the N2.5 audit's L8): process-wide counts of jobs queued and running, the
   services' images and bytes, images retiring and job threads, beside N4.a's texture counts, read by
   `RuntimeDestructionBarrier` as pending native work; all zero once a retired generation's items are gone.
9. *Lost textures are an edge.* When a content finds a sampled texture lost (a node made again, a texture that could
   not be created), its item's owner is called once on the GUI thread with the names (`NativeMode.on_textures_lost`),
   never left to a state read.
10. *Nothing at rest.* No job, no wake-up, no retire entry and no record at rest; the frame edge's only addition is one
    atomic read of the window's retire count.

*Amended by the N3.8 audit of 14 Nov (fixed in ABI 15 with N5.7a; the closed report is in git history,
`git show 66e64a363:Docs/Future_Work/Audit_2026-11-14_N38.md`).* Point 6: a window's frame edges are counted once per
rendered frame whatever number of drivers sees it (M1: the first driver's `beforeRendering` counts, the window's
`afterRendering` opens the next count), and the retire list asks its window for the frames its release waits for (M2: a
queued `update()` per frame while an entry is left; before, a window at rest after a photo change held the replaced 4K
output). Point 8: the barrier waits for work in flight only (M3: jobs queued or running, releases pending, outputs
retiring; textures and fronts that live items hold are process-wide and are proved released by each item's destruction).
Point 4 and 1: an upload's completion is fenced on the job queue and a lost device fails the service closed (L1); a
thread that does not start fails it closed too (L3). Point 3: a failed import switches none of the item's textures (L5,
two phases). The running job is read by its constant fields only (L2); the lost listener goes with the owner's retire
(L4).

**As built: point 2 (b), the warm-up class (ABI 59, 7 Dec 2026; `Current_Plan.md` step 6, "First pipeline creates
off the render thread"; `native/core/src/pipeline_prime.h` has the contract).** Raw pipelines first, because a cold
driver compile held Qt Quick's render thread for seconds (R-281: 8.2 s in one unit). Rung 1 proved that the driver's
own cache carries a compile across two QRhis of one device (3.8 s cold on the job QRhi, then 22 ms on the window's).
1. *The job.* A content's build submits its warm units as one batch of recipes, copied on the render thread (the
   stages, every state the pipeline's getters give, the binding layout with each uniform's dynamic offset, the render
   pass's serialized format). The job thread makes each unit's twin on the job QRhi: stand-in resources, a render pass
   built from the recipe's formats and load and store operations and refused unless its serialized format is equal, the
   same state. The twin is released at once; the job QRhi's pipeline cache keeps it and is saved in
   `srpss_core_vulkan`.
2. *The consumer waits for the completion edge* (point 5): the warm step creates a unit only once its prime ended,
   or in-frame after 15 s in which nothing at all compiled (ABI 88; before, 15 s of waiting, which a slow
   compile always met), seen at its records (a playing stream's; a still or paused content asks
   for none while it waits, so it waits for the prime's end); a unit no twin was made for, and explicit warm-all, are
   created in-frame as before. A record held on a priming unit draws nothing and asks for no frame; the prime's end
   asks for the next record through the item's notifier, and only when the content waits on that unit.
3. *Order and cost.* Uploads and field jobs go first: a unit is taken only on a turn that took no job, one unit a turn,
   from the batches in turn. The bound: a job queued while a unit compiles waits for that one compile (seconds when it
   is cold), never for the rest of the batch. **Since ABI 88 (23 Dec 2026,
   [R-312](../Historical_Bugs/R-312_A_Layout_Load_During_A_Heavy_Compile_Froze_Or_Ended_The_Saver.md)):** compiles run
   on prime threads of their own, a quarter of the processor's threads and at most three, each with its own QRhi and
   queue of Qt's family (nothing is submitted there) and its own cache file (`srpss_core_vulkan`, `_2`, `_3`; the job
   thread's `_jobs`, 32 MB each at most). No upload waits for a compile. A unit whose shaders another thread compiles
   now waits for that end and is never compiled twice at once. When no prime thread can be set up, the job thread
   compiles as before. A device whose graphics family has one queue (most AMD and Intel cards) gets the prime threads
   without a job thread: their QRhis sit on queues of the first other family that computes, else of the first that only
   transfers (`prime_queue_family`, `prime_queues`), and uploads stay in the frame. Only a device with one queue in all
   still compiles in the frame. `stage_control("device_with_one_graphics_queue", True)` shows a harness this machine's
   card as such a device.
4. *Liveness.* A source's prime edges (each take and each end) are preparation progress, and a unit of it not ended
   yet (queued or priming, so also one waiting behind another display's cold compile) keeps the activation's deadline
   and the prepared reveal's bound alive (`renderer_preparation_running`), within the deadline's extensions.
5. *Release and teardown.* A batch is released with its build (and once every unit was created): nothing pending
   runs, a unit in flight ends unheard. The service's stop abandons every pending unit (point 6) and waits for the
   units in flight, which a driver call cannot cancel (the audit of 7 Dec). Since ABI 88 a window's end does not stop
   the service: in the product its device rests for the next window (`keepWindowDevice`), whose units take over
   whatever still compiles.
6. *Measured (rung 3, 7 Dec, Display 1 at 90 Hz, recorded music, Neon Lake preset switches with every shader pack
   salted by `tools/d1_run.py`, `--salt` today, so no cache had seen the pipelines).*
   - The cold switch: 19 units primed in 12.1 s of job-thread compile, 0 fallbacks, 0 skipped. The old preset played
     on and the GUI stayed live (no stall sample), and the reveal came after the last prime, 13-16 s after the
     request. Before rung 2 the same compile held the render thread (8.2 s in one unit, R-281).
   - The render thread's cost is the carried create of each primed unit: 19 creates in 168 ms, 10 of them under 2 ms,
     the longest 43.5 ms. One runs a record, so the switch's longest native record was 63 ms at the reveal and 22 ms
     while the primes ran, over one 90 Hz frame (11.1 ms) for a few records. That is the driver's own cache hit on Qt
     Quick's QRhi (rung 1: 15-27 ms), not a compile; the two QRhis keep separate pipeline caches.
   - A warm switch is unchanged: 17 units primed in 2.1 ms, created in 7.2 ms; an unsalted run's longest native
     record after startup was 10.2 ms (the unsalted run before rung 2: 147 ms) and each switch landed in about 1 s.
   - Validation on the job path: clean (`generic_mode_check.py --apis vulkan --rounds draw framebuffer uv` with the
     layer: 0 errors, 0 warnings, its units primed with 0 fallbacks).
   - `--viz` writes each activation's warm-up at its first drawn frame (`[VISUALIZER][NATIVE] Warm-up of`: units,
     creates, the longest, the primed, their compile time, the waits, fallbacks and skipped).
7. *Since ABI 92* a recipe is bytes with a key that is the same in every process, every pipeline of the core goes
   through one door that notes it (`pipeline_door.h`), and a mesh pass's pipeline is primed like any other. A list of
   recipes from outside compiles on the prime threads too and gives way: only while no content's unit waits, and never
   on the last free thread ([the design](../Tasks/Design/Shader_Preparation.md#what-the-core-gives)).
OpenGL is unchanged (its program binary cache, R-180), and so is a device with one queue in all (no service).

## D10. The Vulkan rehearsal path and the flip gate (decided 12 Nov 2026)

**The problem this solves.** One window has one backend, and a Vulkan window cannot host a Python OpenGL node.
The product's window therefore stays on OpenGL until the last Python renderer retires, which is months of ports.
If Vulkan runs only in hidden hosts until then, the "front strong stable face" would get its first real-window
hours on the day it becomes the default. That is the largest risk in the whole direction, and it is avoidable.

**The decision.**

1. **One backend owner, from the first port.** `rendering/quick/bootstrap.py` chooses the backend once per
   process. Until the flip the choice comes from a diagnostic command-line switch (never an environment variable)
   and Vulkan is run by the lead only, bounded, on Display 1 (`tools/d1_run.py`). After the flip the same owner
   reads a setting, Vulkan by default.
2. **On Vulkan, a custom surface without a native renderer is not created.** A mode that is not ported is not
   offered there; a transition that is not ported falls back to Crossfade. There is never a Python OpenGL node in
   a Vulkan window. This small "available on this backend" answer in the capability registries is the only
   migration-time mechanism, and it goes when the last Python renderer goes.
3. **The background family is built early.** The shared fullscreen pass, the native presenter and the native
   backdrop (D7) come directly after Spectrum, so the rehearsal window shows the real product: wallpaper, a
   transition, cards on materials, one Visualizer. Each later port adds to it.
4. **How production on OpenGL switches.** Visualizer modes switch one at a time, each at its own parity (a native
   item beside the Python background in the OpenGL window is the mixed window P1 analysed). The background family
   (presenter, backdrop, all transitions) switches as one unit, when its last transition reaches parity: a native
   presenter under Python transitions would need a hybrid that is thrown away afterwards. Until that switch a
   ported transition's Python renderer stays in production on OpenGL and is deleted at the switch; it is never a
   second permanent renderer.
5. **Both backends at every port.** A port is done when it has its OpenGL parity record against the Python
   renderer *and* its Vulkan record against the native OpenGL result in the hidden host, and the lead has run the
   rehearsal once with it.

**The flip gate (P3.5).** Vulkan becomes the default when all of these hold: no Python OpenGL node is left in any
Qt Quick surface of the process (the Studio's preview and window, the hidden hosts of the tools included, since
the graphics API is process-wide); every port has both records; the rehearsal has run across the lead's checklist
(start, wallpaper, transition, material card, each Visualizer, a Settings round trip, a Studio session, exit,
resize and DPI change, display sleep and wake) with no Vulkan-only defect open; the start-up fallback is proved
by a forced device failure; translucent windows are settled (D7 point 8); a frozen GitHub build runs on
Vulkan on Display 1; and one load session after the operator's yes shows Vulkan no worse than OpenGL. OpenGL then
stays selectable in Settings as the fallback.

**The gate record (NF, 29 Nov 2026; the lead).** Item by item, at main 49b57cf55:

| Gate item | State | Receipt or what is left |
|---|---|---|
| No Python OpenGL node in any Qt Quick surface of the process on Vulkan | Met for the product | Every Visualizer mode and the whole background family draw natively on Vulkan; the Studio, release media and `NativeFrameCapture` draw through the native route on both APIs (N5.8). Three capture tools (`studio_drag_profile`, `studio_shape_capture`, `waveform_studio_capture`) still draw on a GL offscreen surface in their own processes; they run on OpenGL only and move before the Python renderers are deleted (N5.8 residuals). |
| Every port has both records | Met, one qualification | T and C pass on both APIs for every port (Sphere last, 29 Nov). Waveform Ribbon's layer-L declaration is held in `UNPROVEN_HERE` (the "Milestone reds of 29 Nov" side defect under N5.2h). |
| The rehearsal across the lead's checklist, no Vulkan-only defect open | Met | Exercised on Display 1 on Vulkan: start, wallpaper, all 28 transitions (step 4's hitch rows), material cards, each Visualizer at its port plus step 4's T and stills, a Studio session (N5.8), exit. DPI change and resize passed 29 Nov (`display/d1_run/20261129_rehearsal_dpi_sleep_vulkan/`). A Settings round trip passed in the operator's Vulkan session (twice, 29 Nov). Vulkan became the default on the operator's call (29 Nov) ahead of the frozen build and load session. A display sleep and wake passed 29 Nov (`tools/display_control.py` off then on, `d1_run`'s declared sleep window): the LG TV left the topology and rejoined, the saver rebuilt its window on Display 1 at the same geometry and DPR, the Visualizer's engine worker restarted cleanly, Vulkan throughout, no native fault (`display/d1_run/20261129_nf_sleep_wake_vulkan/`). No Vulkan-only defect is open (the reveal gate waits for the first wallpaper frame on Vulkan, 29 Nov log). Waveform's 52.6 fps and Neon Lake's 63 fps on Vulkan are performance items for the load session, not defects. |
| Start-up fallback proved by a forced device failure | Met | N2.7's controls (module that cannot load, device failure in the module, death before the first frame; `tests/test_quick_backend_owner.py`) and the 29 Nov start-up-only rule with its ERROR/CRITICAL logs (`bootstrap.py`, with a test). |
| Translucent windows settled (D7 point 8) | Met | 29 Nov, Display 1, Vulkan on the module's device (`composite_check.py --rounds translucent`, 20 s each, PASS): the window is see-through to the desktop with no backdrop, with the DWM system backdrop and with the project's glass (the desktop blurred behind), read from desktop captures against a baseline. D7's first route holds: the Studio's window stays translucent on Vulkan and DirectComposition is not needed. DPI change and sleep and wake of the swapchain stay with the rehearsal's gaps. Evidence `native_core/translucent_window/20261129_d1_vulkan/` (desktop captures) and `native_core/n2_4/20261129_translucent_{none,system,glass}/`. |
| A frozen GitHub build runs on Vulkan on Display 1 | Open | After the backend setting lands (NF). |
| One load session after the operator's yes, Vulkan no worse than OpenGL | Open | After the frozen build; reruns the pre-flip pack and reads the Vulkan path's CPU cost. |

**As built (N2.7, 13 Nov 2026; Python only, on the module of 2bec597a).**
- The owner is `rendering/quick/bootstrap.py`: `configure_quick_graphics` chooses once (the request, else
  `--graphics-backend=vulkan|opengl` from `core.diagnostics.experiment_flags`, else OpenGL; since 18 Dec 2026, else
  the Graphics Backend setting's canonical default, Vulkan: the operator's rule is that Vulkan is the default and
  OpenGL only its fallback) and every backend gets the same OpenGL surface format and attributes;
  `start_quick_backend` (after the application, before any window, called by
  `main.py`) loads the module and creates the process instance on Vulkan; `active_quick_backend()` and
  `quick_backend_api()` answer for the process. The lead runs it with
  `tools/d1_run.py --app-arg=--graphics-backend=vulkan`.
- D6 on the product window: `QuickDisplayWindow` hands itself to the module in its constructor
  (`host_or_quit_quick_window`; on OpenGL it connects the GL 4.6 validation instead, as before). A window that cannot
  be hosted quits through `request_application_quit`, as the OpenGL validation does. A destroyed window closes its
  host; the device goes with the window (facts A7).
- Fallback (D6 point 5): a module or instance failure sets OpenGL before any window exists and logs why. Each Vulkan
  start writes `<data root>/state/graphics_backend/vulkan_start_<pid>.json` ("pending") before the module loads; the
  first frame a hosted window presents, or a clean quit, removes it, and so does a module or instance failure: that
  process shows its pictures on OpenGL and the next start asks for Vulkan again (operator, 26 Dec: OpenGL is the last
  resort). A window that could not be hosted marks it "failed". The next Vulkan start reads every record that is failed,
  unreadable, or pending from a process no longer running (pid and creation time), removes them and runs OpenGL with the
  reason logged (`QuickBackend.reason`); the start after tries Vulkan again. Controls: a module that cannot load, a
  device that fails in the module itself (no instance), a process that dies before its first frame; the next start ran
  OpenGL after the last two (`tests/test_quick_backend_owner.py`). Only the product start (`main.py`'s RUN and CONFIG,
  `from_setting=True`; PREVIEW is not one) reads and writes those records; a caller naming `start_state_dir` keeps its
  own; every other Vulkan caller (tools, `*_check.py`, tests) keeps none and is never sent to OpenGL by one (29 Nov: a
  process wrote a pending record into the operator's folder). A normal interpreter exit before Qt's quit edge (an early
  return, `sys.exit`, an exception) forgets a still-pending record (`atexit`); a hard crash or a kill leaves it pending,
  the case the record exists for.
- "Available on this backend": `renderer_backends` on `VisualizerModeDescriptor` and `TransitionDescriptor` (every one
  `("opengl",)`; a port adds `"vulkan"`), `BACKGROUND_FAMILY_BACKENDS` in `rendering/transition_registry.py`. On a
  backend without a renderer: the Visualizer starts the next enabled mode with one or is not built
  (`resolve_backend_mode`, `VisualizerHostBinding.construct`); activation requests and the double-click cycle skip the
  mode; a transition resolves to Crossfade (`resolve_backend_transition_name` in `resolve_quick_transition_spec`); the
  background and backdrop items create no node. On OpenGL nothing changes: `tools/conventions_identity.py` recorded
  every transition and mode with and without N2.7, all identical, GL calls equal.
- Facts J1 in the owner: `native_hidden_host` creates the process's one hidden host at the first request, keeps it,
  refuses another size, and closes it at the application's quit (a process ending with it alive did not exit).
  The [Studio capture owner](../Reference/Visualizer_Studio.md) now has one explicit product exception.
  At idle it may retire that host when a request exceeds the retained extent and current screens support
  growth. Keep the maximum on both axes across replacements. J1 still rules out per-request recreation.
- Not yet on Vulkan, and so not in the rehearsal: the wallpaper, the card backdrop and every transition (the background
  family), every Visualizer mode but Spectrum, Spline Curve, Bubble and the Oscilloscope (Spectrum N2.5, 14 Nov:
  `renderer_backends` `("opengl", "vulkan")`, drawn by the native core's item through
  `rendering/quick/visualizer/native_route.py`), and every mode's Studio: its preview is the mode's Python renderer in
  an OpenGL render node, so `has_studio` answers False on a backend outside `STUDIO_PREVIEW_BACKENDS`
  (`ui/studio/registry.py`, OpenGL only) until a native preview exists. Settings' Visualizers page keeps every mode
  listed (a selection there is a persisted choice; the runtime resolves it as above) and, since 14 Nov, greys a mode
  with no renderer on the running backend (its pill and admission checkbox, each with a one-line reason, and one line on
  Setup); on OpenGL nothing is greyed. Qt Quick's own `.qsb` shaders (`surface_material`, `widget_glow`,
  `text_legibility`) carried SPIR-V from the first (qsb always bakes it) beside GLSL 460; since 14 Nov
  `tools/regen_qrc.py --shaders` bakes them for every shipped target (GLSL 460 kept first, so OpenGL draws with the same
  variant), and `tests/test_quick_shader_packs.py` proves they draw on Vulkan in the hidden host.
- The reveal (14 Nov, 41671a42): with no background renderer on the backend no wallpaper frame can draw, so a
  display reveals on its first presented frame (`DisplayManager._startup_reveal_admits`, the one rule for both
  backends; `QuickSceneReadiness.frame_presented` is published only there); on OpenGL the reveal still waits for the
  background renderer's intentional base frame and the first authored wallpaper.
- The exit (14 Nov, R-207): every exiting stop arms the terminal destruction barrier, whatever its reason, so
  `--exit-after` and a failed start wait for their Quick windows to retire before the quit (a Vulkan window alive at
  process end crashed it). The exits that bypass that stop (the barrier timeouts, the failed Settings, CUSTOM and
  monitor teardowns, a failed replacement) release their Quick windows first and end the loop from the last
  window's `destroyed` (`engine/runtime_destruction.release_quick_windows_then`), and a second exiting stop joins the
  terminal drain instead of cancelling it (14 Nov, R-209). That release is bounded: a deletion waits for the loop
  level it was posted at, so a modal loop entered after it holds every `destroyed` until it ends; after
  `_RELEASE_BOUND_MS` the exit runs anyway, logged critical (the one timer admitted there, since the process is ending
  on a failure; `tests/test_quick_release_bound.py`). The Studio's own window needs no release of its own: the quit
  edge closes it (`close_for_quit`) and the loop's end destroys it; on the core's device it would crash the exit if it
  were left alive (`tests/test_studio_exit_vulkan.py`, its negative control).

## D11. The Qt version the core is built against (decided 12 Nov 2026)

The core is compiled against the exact Qt of the shipped PySide6 (P1), and every upgrade reruns every parity gate
on both backends. So the version is chosen once, at the entry to the first C++ slice (plan N0.8), not drifted
into: if a PySide6 release newer than 6.11.2 is available whose QRhi has indirect draws (Qt's documentation lists
`DrawIndirect`, `DrawIndirectMulti` and `ShaderDrawParameters` for 6.12; they are absent from the 6.11.2 header),
the lead takes the upgrade first and one service of D5.3 disappears. After that, Qt is upgraded only between stages
of the ladder, through a scripted step: fetch the matching SDK, rebuild, both backends' parity gates, a frozen build.

*Current rule (lead, 12 Nov 2026, then the operator): take Qt 6.12 before N2.1; the venv is bumped only while no agent
is running tests. The operator made it a plain bump to 6.12: the checkpoint's whole-suite, GitHub frozen build and
Display 1 card-edge check was not taken, and no frozen product has yet been built on 6.12 (the plan's 1B.14 owns that).
The fallback if a regression is not ours is 6.11.3.* The project is on Qt 6.12 (PySide6 6.12.0, whose QRhi has
`drawIndirect`, `drawIndexedIndirect`, `DrawIndirect`, `DrawIndirectMulti` and `ShaderDrawParameters`), so D5.3's
indirect-draw service and D5.6 row 14's restructured pass are retired. Nothing else D5.3 or D5.6 lists is gained: 6.12
still has no RG16F, RG32F or R11G11B10F, still offers no sampling of a resolved multisample colour texture, and QRhi
still has "no source or binary compatibility guarantees". Open risks recorded with the research: a `.0` release; a Qt
Quick scene-graph or clip change could touch the protected optimisations (ce07b991, 07486d83, 985b9d53), which the suite
and clip oracles must show unchanged; `DrawIndirectMulti` backend coverage (D3D11 in particular) needs a per-backend
feature check. The research of the PyPI and Qt documentation facts and the recommendation text are in the History file
("D11").

## D12. Generic mode content: a mode drawn by the core from data alone (N2.9, 14 Nov 2026; proposed by the High agent)

Port rule (g) made Settings and Studio work rebuild-free for a ported mode, but its per-frame values were hand-written
C++ and the reader knew only the schemas compiled into `frame_abi_generated.h`, so a new mode or field meant a module
build, which the lead's rule of 14 Nov forbids while a mode is iterated ("new modes are built on the native core
only, through its generic mode content").

**The decision.**
1. *The schema is data.* A mode's `NativeSchema` is handed to the core when its stream is bound, in the compiled
   table's own row shape (`schema_table_entry`: `[name, kind, count, offset, check, limit]`, the check order, the
   fingerprint). The core (`mode_schema.h`, `RuntimeSchema`) validates it as the transport rule demands (a well-formed
   native id agreeing with its mode code and version; a record a multiple of 16; every field at its kind's alignment,
   after the header words, inside the record and overlapping none; range rules on u32 scalars only, each once in the
   check order), recomputes its fingerprint the way `NativeLayout.fingerprint` does, refuses a mode id or code that
   disagrees with the compiled mode table, and never replaces a compiled schema. The packet reader admits the runtime
   schema beside the compiled table by the same rules (its mode code is a known mode; head admission by id, version and
   size; the record's range rules after the copy). The compiled table keeps only the schemas a hand-written consumer
   reads (Spectrum). Mode codes stay append-only: the Python face tolerates codes appended after a module was built.
   *Round 2 (lead's decision on audit N29 M5.1):* the Python registry is split. `_SCHEMA_MODULES` holds the schemas the
   module compiles (the C++ header's table, compared with a built module's by `schema_table_differences`);
   `_RUNTIME_SCHEMA_MODULES` the runtime schemas, known to the transport (`native_schemas`) and handed over at bind, so
   a new one never raises `SchemaTableMismatch`. A mode is in one registry only. A runtime schema naming a compiled
   mode at any version is refused (audit N29 L6).
2. *One block of its own per pass, filled by name from three sources* (round 2, the lead's binding decision on audit
   N29 M5; it supersedes round 1's two blocks `ModeSettings` and `ModeFrame`, which no product shader has). A pass's
   block (any name, any binding but 17) is the product 2D shaders' own (`OscilloscopeDraw`, `DevcurveDraw`,
   `BubbleDraw`). Each member is filled from exactly one source, by its name: the core's conventions (`kModeCoreMembers`
   in `mode_program.cpp`, mirrored as `MODE_CORE_MEMBERS` in `rendering/native/mode.py` and held equal by a test: the
   minimum the Oscilloscope, Spline Curve and Bubble Python renderers take from the card per frame, `uMatrix` (zeros:
   the core draws its own triangle), `uItemSize`, `uContentRotationQuarters`, `u_resolution`, `u_dpr`,
   `u_viewport_origin_px` (0, 0), `u_quick_item_coords` (1), `u_fade`, `u_border_width`, plus Spectrum's target maps
   `u_item_from_frag*`, `u_window_from_target*` and `u_target_px`), read from the item's card (`NativeMode.card`) and
   the target; the settings (the spec's values and anything mode-derived, from Python, packed when they change); and
   the record's fields (packed per accepted frame by `packRecordField`: an f64 a float, an f64x4 a vec4, a u32 a uint,
   a bool, or an int or float under a range rule that fits it (L7), arrays the same length). A sequence of exactly
   two, three or four u32 elements also fills one matching unsigned vector, including a length-one vector array;
   it never fills a multi-element or multidimensional vector array. All uint32 bits survive the exact double
   intermediate; no float32 coercion or wire-schema change is involved. Refused with a reason: a
   setting or a record field no pass declares (unknown); a member no source fills (unfilled); a name with two owners (a
   setting or a field naming a core member, a setting naming a field); a pass declaring a core member at another size.
   Checked when the program meets the schema (at bind and at program) and when settings arrive, so a mode whose data
   does not match its shaders never draws zeros.
3. *Passes are data, and only what the 2D modes need.* One to eight full-target passes over the composite surface, in
   order, each with a blend (`replace`, `alpha` (Spectrum's straight-alpha over), `premultiplied`, `add` (light added,
   alpha kept)), after a clearing draw, with the core's own triangle (`shaders/mode.vert`, which gives `v_uv` at
   location 0, 0 to 1 over the target). A pass declares its own block, optionally the conventions block (bound at 17
   only to a pass that declares it) and `v_uv`, and nothing else: a texture, a sampler, storage, a push constant, a
   second block of its own, a block at binding 17 (M3) or another input is refused. Over the real `.qsb` packs,
   Oscilloscope's and Spline Curve's fragment shaders are admitted as they are; Bubble's is refused for its two samplers
   alone (`u_ambient_texture`, the water-decoration underlay, and `u_ambient_light`, the glowing particles' linear
   light, both from its offscreen ambient render). Reading an earlier pass or an image, depth, more targets, compute or
   a new resource is a primitive with its own C++ and harness, used by every mode as data afterwards: Bubble's two
   textures wait for the sampling primitive (plan N4.a; superseded for samplers and the `vUv` input by D13).
   Oscilloscope's Quick renderer no longer draws `oscilloscope.frag` (an instanced beam from a storage buffer, its own
   scene target and bloom): its port needs those primitives too, whatever this pass admits.
4. *A program keeps its settings.* A new program is packed against the settings given with it, else the current ones,
   and is refused (the drawn one kept) when they do not fit. Spectrum's program follows the same rule (audit 14 Nov,
   L4).
5. *The item.* `ModeSource`/`ModeContent` follow the Spectrum item's rules: bound by mapping name on the GUI thread,
   read at the item's sync on the render thread, retired without waiting and released by the render thread's retire
   job (D1), the same admission (a present frame, a current source while playing), nothing recorded at rest. One
   content per composite item. Round 2 (audit N29 M1, M2, M4, L1, L10): the two items share one implementation
   (`stream_source.h`: `StreamSource` for the stream, `ContentLatch` for a content that fails to build: recorded once,
   nothing created again for the same inputs, tried once more when the program, settings, card, stream or target
   changes). A refused frame (a value with no defined conversion) never blanks the card: the last drawn frame stays,
   the refusal counted with its reason. A composite item hides and shows by a fade (`fade_ms`; the product route fades
   out on failure over the Visualizer's activation fade and back in after it; a new activation's first frame shows at
   once under the card's own content fade, so rule (a) holds from it). The window's framebuffer is Qt's own swapchain
   or redirect target (`CompositeItem.window_pixels`), never the logical size times the scale nor a platform call.

**Rejected.** A per-mode C++ renderer (the rule it replaces). A mapping table from record fields to uniform names
(a second table to drift; the name is the contract). Letting a record field go unused or a member be left at zero
(silent: the very failure the refusals exist for). Moving Spectrum onto the generic path now: its per-frame arithmetic
(the bar layout, the resample, the clock) is C++ ported line for line and proved at parity; it moves only when that
arithmetic moves to its simulation, with its parity rerun, as one change.

**How a new mode is built:** `native/core/README.md`, "How a new mode is built". The worked example is the harness-only
mode `native/core/python/probe_rings/` (a simulation, two passes, a spec; never registered).

**As proved (round 2, ABI 10, merged at 9181aafc; N29 PASS).** `generic_mode_check.py` on the built module (the blocks
from the three sources against an independent packer with every refusal, the product packs' admission and Bubble's
sampler refusal, the reader by the runtime schema, the draw on OpenGL and Vulkan at dpr 1 and 1.5 with shader, spec,
shader-and-spec and simulation changes and no rebuild, a refused frame keeping the card, the latch, the fade, nothing at
rest, GPU time per pass, the framebuffer at 2560x1440 at 150 % on both backends, Vulkan within 1 level of OpenGL,
validation clean), with N2.3's, N2.5's and rule (a)'s harnesses unchanged.

**As built: Spline Curve (N5.1, ABI 16, no C++).** The first product mode on this content. Its record is a runtime
schema (`core/visualizer_engine/devcurve_native_schema.py`: the four curves, the three specular slots, the specular
alpha under the play/pause ramp and the rainbow hue, each named as its DevCurveDraw member); every other member is the
core's or a setting from `devcurve_settings_values` (the draw order and the foreground layer follow the layer Settings;
the foreground id can be -1, so it is a setting, never a u32 field; the three members the Python renderer never writes
are settings at 0). The Python renderer calls the same two functions (`devcurve_settings_values`,
`devcurve_frame_values`), so both renderers share one arithmetic. The route (`native_route.py`) draws every generic mode
on one generic item per Visualizer item beside Spectrum's, its program retargeted by mode and bound with the first
settings of an activation. **The admission rule for a self-animating mode** (`mode_capabilities
.requires_authoritative_first_source` false: Spline Curve, and Bubble and Oscilloscope when ported): the core admits a
playing frame only with `FLAG_SOURCE_CURRENT` (Spectrum's rule, `stream_source.cpp`), so the route's
`_admission_flags` sets that bit on such a mode's frames, as the Python node admits them before their source is current;
it stays in Python, no C++ (lead, N5.1 review). A shader passes no array to a function by value: SPIR-V copies it whole
per call (Spline Curve's pass was 1.97 ms on Vulkan against 0.030 ms on OpenGL until its curves were read in place;
`tests/test_native_devcurve.py` refuses the pattern in every product shader). Proved by
`native/core/python/devcurve_check.py` (blocks byte for byte over 1,795 frames of the widened run set; the item's
contract; Vulkan within 1 level of OpenGL at dpr 1 and 1.5) and `tools/visualizer_replay/owner_render_parity.py
--native --mode devcurve`. Rule (a) is not byte for byte, proved per pixel: the Python node's blend rounds once from
the fragment's 8-bit straight colour and alpha, `round(s8 a8 / 255 + d (1 - a8 / 255))`; the native item rounds the
premultiplied product into its surface first, `round(s8 a8 / 255)`, then the composite adds `d (1 - a8 / 255)` and
rounds again. Only a straight-alpha surface under a straight-alpha composite blend would reproduce it, exact for
single-pass content alone (overlapping translucent passes do not compose in straight alpha): refused (lead, 15 Nov);
the surface stays premultiplied.

**As built: Bubble (N5.1, ABI 25, no C++).** The first generic mode with more than one pass. Its record is a runtime
schema (`core/visualizer_engine/bubble_native_schema.py`, 24,048 bytes, version 1): BubbleDraw's per-frame members
(`BUBBLE_FRAME_MEMBERS`: positions, extras and trail samples as f64x4 arrays, the count, the four big-class words as one
canonical `uvec4` (R-238), the wake's strength and opacity, the rainbow hue, the ambience's two switches) and the
ambient layer's two instance streams with their used lengths; the route's slot is whole 4096-byte steps of it
(`_slot_bytes`). Its settings are the Python renderer's own `bubble_settings_values` and
`bubble_ambient_settings_values` (the six members the Python renderer never writes are settings at 0). Its program
(`native_route.bubble_program`, `GENERIC_MODE_PROGRAMS`) is three passes: the ambient points and the hero-circle mask as
instanced quads (D15 point 5) into the ambient target (RGBA8 coverage premultiplied over, RGBA16F light added; the mask
erases both), then the card's `bubble.frag` sampling both attachments. The ambient target's explicit size follows its
content (`GENERIC_MODE_TARGET_SIZES`, sent through `NativeMode.target_size` only when it changes); with the ambience off
it is held at the smallest bucket and its two passes draw no instance: one program, not an ambience-off variant (lead,
15 Nov: a program without the samplers is refused, and a second schema and shader variant would double what must be kept
equal for about 32 KB). Proved by `native/core/python/bubble_check.py` (the generic modes' rounds of `devcurve_check.py`
with Bubble's pieces): the `bubble` pass's block byte for byte over 13,642 frames of the widened run set (38 runs;
13,283 with the ambience on), comparing only what the shader reads; the item's contract on both APIs; on OpenGL rule (a)
against the Python renderer within the composite's tolerance; and rule (b): Vulkan against native OpenGL over 684
sampled frames (dpr 1 and 1.5), every differing pixel exactly one level, at most 21 a frame, the largest group of
touching ones 7, no tie; its bound, decided by the lead (17 Nov), is 32 scatter a frame in groups of at most 11 (the
measured worst times 1.5; the card is opaque: no mask), validation clean. Its negative controls each fail in their own
process: a position nudged, a big-class bit flipped, the sprite coordinate's y flipped, the whole-allocation sample, the
mask pass dropped, the skipped release. Owner rule (a): `owner_render_parity.py --native --mode bubble` (the 5.5 s
replay and the four 60 s recorded takes; the widened set ran on 17 Nov: 40 runs, variants a and b at both placements and
the Choice offers at the display placement only, 38 passing and 2 tracked exceptions, see the plan's N5.1 Bubble box).
Evidence `n5_1_bubble/20261117_rule_b/`. The Python renderer retires as Spline Curve's does.

*Cost (17 Nov, `bubble_check.py --rounds cost`, `n5_1_bubble/20261117_cost_4k/`; RTX 4090, no validation layer, the GPU
shared with the installed SRPSS and the desktop at 23 to 42 % utilisation before each child; each figure the
least-loaded of three rounds, median of at least 240 frames). "Ambience on" and "off" here are variant a's frame and
variant b's (`bubble_check.py` `COST_RUNS`); variant b differs from a in many settings besides the ambience, so the pair
is not a like-for-like ambience toggle (the plan's N5.1 Bubble box measures one).* The surface (all three passes) with
the ambience on and off: the rig's card on a 4K display (840 x 560 device pixels) 0.236 / 0.299 ms on OpenGL, 0.181 /
0.241 ms on Vulkan, the Python renderer 0.230 / 0.293 ms; the card at a 4K frame's pixel count (3360 x 2240, ratio 8,
the hidden host's largest) 3.10 / 4.23 ms on OpenGL, 2.59 / 3.66 ms on Vulkan, the Python renderer 2.94 / 4.08 ms. The
`bubble` pass is all of it: the points pass 0.002 ms and the mask pass 0.001 ms on OpenGL (0.017 and 0.011 ms at the 4K
frame), under a microsecond on Vulkan (at the 4K frame below the Vulkan figures' run-to-run spread, about 0.08 ms). The
ambience-off empty pair (two passes into the 64 x 64 target, no instance; its cost does not depend on the card) adds
0.000 ms on OpenGL and 0.0008 ms on Vulkan, under the 0.02 ms rule, so the core keeps beginning them. Nothing is timed
at rest. p90s in the evidence.

**As built: Oscilloscope (N5.1, ABI 29: Glow 0's unread field at 26, the item-anchored bloom at 27, the scene's Python
geometry at 28, the turned card's window-frame scene at 29; registered and offered on Vulkan, 21 Nov).** The first
consumer of N3.4's bloom and composite, and the first instanced pass over a storage stream in a product mode. Its record
is a runtime schema (`core/visualizer_engine/oscilloscope_native_schema.py`, 49,376 bytes, version 1; field names follow
the core's identifier rule, lowercase): what follows the music, from the logical frame alone
(`oscilloscope_frame_values`: each trace's alpha, the points per trace, the flare's widening `1 + 0.9 flare`, the
brightness, the white-hot centre, the beam colour under Spectral, the composite's `u_bloom_strength`), the traces'
points as a storage stream (`osc_points`, 16 x 384 float32 pairs, only the used floats written) and two draw counts
(`osc_segments`, the beam's instances; `osc_graticule_vertices`, 4 or 0). Everything that follows the Settings and the
card is a setting (`oscilloscope_settings_values`); the reach, the Trace's overrun past the item and the focus length
mix the two, so the converted beam shader derives them from the settings' base values and the record's widening
(checklist 16: both renderers draw the files `widgets/spotify_visualizer/shaders/oscilloscope_*`; against the shader as
it was, 65 pixels of 270 sampled frames moved by one level, `n5_1_oscilloscope/20261120_shader_conversion/`). Every read
of the points is clamped to the buffer's own length (no robust access). Its program
(`native_route.oscilloscope_program`) is the graticule (one quad) and the beam (an instanced quad a segment) into a
surface-sized single-sample overlay target, blended MAX on every attachment, then with Glow the bloom from the emission
and the `overlay_glow` composite, else the target's colour alone and the `overlay` composite: two variants of one
program, chosen at the Settings edge (`GENERIC_MODE_PROGRAM_VARIANTS`, D17 choice E), each fragment shipped with and
without the emission output. The Glow 0 variant names `u_bloom_strength` in its `"unread"` (ABI 26), so one record
serves both. Proved by `native/core/python/oscilloscope_check.py` (the generic modes' rounds of `devcurve_check.py`):
both passes' blocks byte for byte over the 2,513 frames of the widened run set (9 runs; 2,154 drawing the graticule);
the item's contract on both APIs; rule (a) on OpenGL against the Python renderer under the composite's tolerance (63
sampled frames at dpr 1 and 1.5: worst 71 one-level pixels on the mask, one tie at 2 levels); rule (b), Vulkan against
native OpenGL over the 126 sampled frames: every differing pixel on the mask, at most 103 a frame, one level but for
ties at two levels (the bloom's float16 chain, two compilers), at most 2 a frame, no scatter. Rule (b)'s bound (the
lead's decision, 21 Nov): 3 ties a frame at 2 levels, no scatter (the measured worst, 2, times 1.5;
`oscilloscope_check.VULKAN_RULE_B`). The mask is the reference's translucent pixels and, with Glow, every pixel it
lights (the glow is light the composite adds over the card with alpha untouched: D12 point 2's "pixels a blended layer
sums into"). Validation clean; its five negative controls each fail in their own process (the flare widening nudged, the
live trace's alpha dropped, the beam's edge narrowed, the bloom strength dropped, the skipped release). Evidence
`n5_1_oscilloscope/20261120_n51_oscilloscope/`. Owner rule (a) did not pass at ABI 26: the bloom grid was anchored at
the target's origin, and the route's quad-aligned surface puts the content one pixel into it where Python's
`SceneTarget` starts at the item's own pixel, so the glow differed by up to 5 levels (`20261121_owner_variant_a/`). *The
lead's decision (21 Nov): Python is the oracle and a systematic offset is not a tolerance class*, so the core anchors
the grid at the item's own pixel (ABI 27, every bloom consumer): the core member `u_scene_item` is the item's cover in
the drawn target's pixels from the card alone (`sceneItemRect`: Python's `item_pixel_rect`, outward to whole pixels);
every composite form reads its texel, its glow and its dither key from there and draws nothing outside the item (as
Python's `uOrigin`/`uExtent`); a bloom step from a surface-sized target draws its first downsample over a triangle whose
uv starts at the item's pixel (`bloomTriangle`), so level 0 pairs Python's pixels and rows (the levels are Python's
sizes while the surface stays in the item's 64-pixel bucket). An item that covers its target is drawn as before. Proof:
`oscilloscope_check.py --rounds ... offsets` (odd and even offsets in each axis against the item's own rect and the
Python renderer); negative control `old_origin` (stage_control `bloom_at_target_origin`). On the build (21 Nov,
`20261121_n51_oscilloscope_abi27/`): every placement within 2 levels of the item's own rect on both APIs, and rule (a)
against Python on all of them; the control fails at all 8 (3 to 6 levels). The owner's 5.5 s replay then passes rule (a)
over the Oscilloscope's shown inputs (at most 2 levels, at most 3 ties a frame; `20261121_owner_abi27/`). Owner rule
(a)'s fade input 360 (10 levels) was not a fade rule: at the switch to Bubble the generic item's new stream rejected its
first frame at admission, the core kept the Oscilloscope's record, packed it under Bubble's schema (refused) and showed
the Oscilloscope's last frame; ABI 27 clears the old stream's frame at a new stream's first sync whatever that read is
(the Python render host draws nothing for that frame: its content fade is 0). *Checkpoint audit 10 and the lead's
decisions (21 Nov), ABI 28.* ABI 27 anchored the grid's phase but not what the target holds past the item: Python's
`SceneTarget` draws through the window's viewport with no scissor, so a pass's light past the item's right and top edges
lands in its allocation's slack (the bucket of the item, less the item) and is bloomed back into the item, while the
native target (the quad-aligned surface) held a pixel or two of it on every side. The Trace display (its beam runs past
the item) failed owner rule (a) at 8 levels (H1). The parenthesis above was wrong: what moves the glow is that light,
not the bucket. Option (a): a surface-sized scene target of a program with a composite step takes Python's own geometry
(`sceneAnchor`): the item's pixel at its content's bottom left, the content the 64-pixel bucket of the item's cover, its
passes drawn under a card moved into its pixels, and the composite forms read the scene at the item's texel. So it holds
exactly the light Python's allocation holds. The allocation still follows D14's rule: Python's grows only, so after an
item shrinks by two buckets or more the native allocation is smaller than Python's (recorded, not matched). The item's
rect has one owner (M2): the card's `scene_item`, Python's `item_pixel_rect` of Qt's float32 item matrix mapped into the
target (`rendering/native/spectrum.py item_target_rect`). The core no longer re-derives it, because its own 1e-3 snap
disagreed near whole pixels. A bloom or composite step under a turned card is refused (M3): the native surface of a
turned card is itself turned against Python's physical `SceneTarget`, so the Oscilloscope on a turned display is refused
until its turned anchoring is built (the plan's box). `oscilloscope_check.py` now draws its Python reference in a window
72 pixels larger than the item on every side (an item-sized window had cut the overrun on every side) and places every
display (M1). On ABI 27 it fails as it should: rule (a) on OpenGL at both ratios, and the offsets round at every
placement (`20261121_n51_oscilloscope_m1_abi27/`). *Turned cards (ABI 29; the turned-card box, checkpoint audit 10 M3).*
The plan offered two designs: the scene target in physical pixels, or the composite and first downsample taking the turn
as Python's `sceneTexel` does (`_ORIENTED_COMPOSITES`). Python's turned path settles it. `_ORIENTED_COMPOSITES` serve
only scenes drawn in `orient_visualizer_scene_frame`'s turned virtual viewport (Waveform Ribbon, Extruded Bubble, Neon
Lake, Extruded Spectrum). The Oscilloscope hands its `SceneTarget` the physical frame (`scene_output_rotation` 0) and
turns its content at the vertex (`physicalPoint`), so its target, allocation slack, bloom pairs and levels, glow read
and dither key are all in the window's physical pixels. A native scene kept in the turned surface with only its reads
turned cannot match that: the target would hold the light past the turned item's right and top edges (other physical
sides than Python's) and the bloom would pair pixels from another corner whenever a side is odd. *The choice: the scene
stays in the frame Python draws it in, declared by the composite step.* A composite step may declare
`"scene_frame": "window"` (the Oscilloscope's two programs do). Under a turned card the core then builds Python's
physical `SceneTarget` (`sceneAnchor`): the item's window rect (the card's `scene_item` through its exact
`window_from_target`), its bottom-left pixel at the content's bottom left, the content the bucket of that rect. The beam
draws into it through `itemClipMatrix` unchanged, and the bloom runs on it unchanged. The composite forms read Python's
texel through the core members `u_scene_from_target_x`/`_y`: the surface pixel's centre to the scene's texel, which
under a turned card is the window pixel less the rect's origin (Python's `gl_FragCoord.xy - uOrigin`) and for an
unturned card ABI 28's own local texel, in exact integer arithmetic. This is Python's arithmetic in Python's frame, so
no tolerance class is added. Without the declaration a turned card's bloom or composite is still refused, fail closed. A
later turned Scene3D consumer adds a second frame value: Python's `sceneTexel` in `u_scene_from_target` and the anchor
in the turned viewport. The member and the anchor are already a general signed permutation, so that consumer brings only
its frame value and its proof. Proof (`oscilloscope_check.py --rounds turned`): each run's first three samples at
quarters 1 to 3 on odd sides (421 x 281 at dpr 1, 633 x 423 at 1.5), rule (a) on OpenGL against the Python renderer
drawn through a window 72 pixels larger, rule (b) on Vulkan. Pre-change control: on the ABI 28 module every turned frame
is refused (the M3 reason in the item's state), nothing is drawn, and rule (a) fails at all six
(`20261121_n51_turned_abi28_refused/`). Negative control `scene_frame_surface` (the turned scene anchored in the
surface's frame). The test `test_a_turned_card_keeps_the_scene_in_the_windows_frame` derives every expectation from
Python's own `item_pixel_rect` and float32 item matrix. On the ABI 29 build (of 6cd5f3cf3): the native tests pass with
it, and the round first failed at quarter 0 too: the graticule's tick band ended on a hard cut that ties exactly on odd
sides (R-244, fixed with a half-pixel ramp in ff9c255c5; the round now draws quarter 0 at the same sides, so what the
turn adds is read against it). With the ramp every round passes on both APIs (`20261121_n51_turned_abi29_band/`). Turned
rule (a): at most 2 levels at quarters 0 to 3 at both ratios, at most 5 scatter and 1 tie a frame. Turned rule (b): at
most 2 levels. Validation is clean (none unexplained; the turned round's phase none at all). The unturned pixels round's
native frames (OpenGL and Vulkan) and its Python references are hash-identical to ABI 28's
(`20261121_n51_oscilloscope_abi28/`, 126 of 126 each). The offsets round's figures are identical at all 8 placements;
ABI 28 kept no offset frames to hash. The control `scene_frame_surface` fails at quarters 1 to 3 at both ratios, on 20
of 21 frames each, up to 41 levels; quarter 0 is untouched by it. *Rule (b)'s one red at the audit's edge sizes
(checkpoint audit 10 L1; root-caused 21 Nov).* It is frame 918 at 32/35 (384 x 256), not 48/35. The pair is one level
each, outside the mask, and it counts as ties only because rule (b) admits no scatter. Cause: the `overlay_glow`
composite's discard cut, Python's own (`scene.a <= 0 && max(glow) < 1/512`), meets float16 bloom values that the two
compilers round apart. On the glow's faint fringe Vulkan keeps the pixel, its glow just over the cut, and shows its
dither (the composite's hash at those texels reproduces the kept values), while OpenGL and Python discard it. The fringe
is a contour, so its flips come in neighbouring runs. Over the 126 frames, all 10 rule (b) pixels outside the mask are
such flips; the other 15 past their allowance are on-mask 2-level ties within the bound. With the mask taken from both
frames (pixels either frame lights) every frame passes (evidence `n5_1_oscilloscope/20261121_l1_discard_flip/`,
`l1_discard_flip.py` and `figures.json`). *The lead's decision (21 Nov): rule (b) compares two peer APIs, neither the
reference, so its mask is the union over both frames, for every mode* ("The pixel tolerance", rule (b)'s mask).
*Registered (21 Nov).* The operator accepted the mode for the route without more 1:1 polish (it is reworked after the
flip, plan item 9): `GENERIC_MODE_SETTINGS["oscilloscope"]` and `renderer_backends` `("opengl", "vulkan")`, playbook
checklist 18. Verdicts: owner rule (a) passes all six 60 s recorded takes and 14 of the 15 offers; layer L identical;
layer C passed on a quiet machine with validation on (the whole surface on Vulkan under OpenGL's at 1440p and at a 4K
frame's pixel count, clear, bloom and composite most of it); layer T on Display 1, 90 s of recorded music, no load:
Vulkan keeps frame times level with the OpenGL control and no frame over 16.7 ms. Not matched, recorded in the plan's
Backlog (Oscilloscope parity and offers) and not owed a slot: rule (b)'s 60 s misses (2 to 6 levels, isolated, on edges)
and the one offer input that fails. Its Studio preview is not offered on Vulkan (the Studio is OpenGL only until N5.8).
Evidence: `n5_1_oscilloscope/` (cost `20261121_n51_oscilloscope_cost_quiet/`), `visualizers/oscilloscope/live_check/
20261121_osc_layer_t_{vulkan,opengl}/`; the figures are in the commit messages of b8c6c3528 and 4572f7e88.

**The composite tolerance for translucent modes (rule (a), lead's decision, 15 Nov).** For a mode drawn through the
composite's premultiplied surface, rule (a) is: fill pixels within 1 level (the surface's extra rounding of the
premultiplied product), plus edge pixels within 3 levels, at most 10 in a frame (the measured worst, 7, times 1.5:
float32 interpolation between the core's triangle and the Python quad, each such pixel within 4e-3 of a device pixel of
its rounding boundary). It covers every mode drawn through the composite, Spectrum included (lead, 15 Nov: its
translucent bars and glow pass through the same premultiplied surface; N2.5's "exact" was its own harness's
comparison, not the owner route). The proof: `.artifacts/evidence/native_core/n5_1_devcurve/
20261115_rule_a_per_pixel/` (`pixel_proof.json`, its script). Encoded once, `owner_render_parity.py` `RULE_A_*` and
`rule_a_verdict` (used by `devcurve_check.py`). Bubble and the Oscilloscope inherit it when ported. Spectrum's owner
runs (variants a and b, display and overscan) pass under it: 6.3M to 17.6M pixels over a run, every one at exactly 1
level, no edge pixel; the same figures with the route as it was before N5.1
(`.artifacts/evidence/native_core/n5_1_devcurve/20261115_rule_a_spectrum_tolerance/`, `..._spectrum_base_route/`).

**As built: the card's own quad (ABI 32; the lead's decision, 21 Nov: fixed at the source, no D12 class).** The 21 Nov
long-take reruns failed Spline Curve on 23 steady frames (11-12 ties in variant b; touching one-level pairs in the
bright core, both variants). Drawn again offline factor by factor, every failing frame's verdict and classified pixel
reproduced exactly (three whole frames bit for bit against the module), the cause was the geometry alone: the pack's
GLSL against the driver-compiled source is bit-identical, the premultiplied surface alone gives only the one-level mask
class, and the core's full triangle (a primitive three times the target, v_uv interpolated over it) lands every pixel
up to 1.0e-4 logical pixel across and 5e-5 down from where the Python quad's does, moving the fragment's colour by at
most 0.054 level: enough to tip pixels lying on a rounding boundary (one level off the mask; two on it, with the
composite's own rounding). Evidence: `longclip_recheck/20261121_devcurve_residual_causes/` (`causes.json`,
`measured_worst.json`, `emulation/`, its scripts). The fix: a mode's own pass reading `v_uv` on the surface draws over
the card's own quad (`mode_content.cpp cardQuad`): the Python renderer's item quad, its corners the oriented item's
through `item_from_window` and `window_from_target` inverted (composed in double), its `v_uv` exact (each corner 0 or 1,
turned by the card's quarter turns as Python's vertex stage turns it), its two triangles Python's strip's (top-left,
top-right, bottom-left, bottom-right drawn as (0, 1, 2) and (2, 1, 3)), so the diagonal splits the item where Python's
does. Offline, that quad passed all 23 frames (at most 5 ties; it is not bit-identical, since it lies in another
target). *Why the quad keeps the fine-derivative pairing:* `dFdx`/`dFdy` pair the pixels of the target's own 2x2 grid,
whatever the primitive; the surface's origin stays on the window's even device pixels (the 2x2 quad alignment,
`composite_geometry(quad_aligned=True)`, unchanged), so each pair is the one Python's draw in the window takes, and the
diagonal adds the helper lanes Python's own diagonal adds, on the same pixels. Unchanged: scene-target passes (the
scene's card triangle), the core's steps (bloom, defocus, composite, resolve), `vUv` passes (the transitions) and a
card-less content (the harness probes) keep the full triangle. The negative control is the harness's
`stage_control("card_triangle", True)` (`owner_render_parity.py --stage-control card_triangle`): the full triangle
again, which must fail the 23 frames as on 21 Nov.

**The pixel tolerance (every native parity harness; checkpoint audit 3 M1 and audit 4 M2, 15 Nov 2026).** The
tolerances above were histograms: "any pixel within 1 level" let a uniform one-level regression through (a fade packed
as 254/255, a colour converted twice), and "at most 8 pixels past 1 level" bounded neither how far those pixels were
off nor where they sat. One module now judges every harness's frames pixel by pixel, `tools/pixel_tolerance.py`, and
each harness states its bounds beside their measured reasons:
1. *Exact everywhere*, opaque content and background included, except:
2. *The explained one-level class, only through a mask derived from the reference*: the pixels the reference draws
   translucent, found by drawing it over two backgrounds (the owner-level rule (a): `owner_render_parity.py
   content_backdrop` clears the Python render host's viewport to magenta in a second Python run; a pixel is bare, out
   of the mask, only where it equals its own background in both draws, the first draw's read before the clear: the
   lead's decision, 21 Nov, for Spectrum's switch fade, whose faded bar pixels round to exactly magenta over the second
   background while they read a few levels over the card's fill in the first) or read from its own
   alpha in a target cleared to zero (`devcurve_check.py`, the scene targets' RGBA8 textures), and the pixels a blended
   layer sums into (`mesh_buffer_check.py`: alpha strictly between 0 and 255, or above 0 in an additive scene). A float
   texture's unit is its own rounding (one float16 ulp, or the depth bound), which every texel may reach.
   *Rule (b)'s mask (the lead's decision, 21 Nov; checkpoint audit 10 L1):* rule (b) judges two peer APIs, neither
   of them the reference, so its mask is the union of what the mode's class marks in each frame, and in the
   reference where the harness has one (`pixel_tolerance.peer_mask`). A class is read from a frame only where the
   frame can show it: the pixels a layer lights (`pixel_tolerance.lit`, the Oscilloscope's glow) from an opaque native
   readback, translucency from a frame's own alpha (`native_stream_player.py`'s frames). A harness readback over
   black cannot show translucency, so for Spline Curve and Bubble there the mask stays the reference's. Spectrum's
   rule (b) has no explained class (scatter only, `masked_level` 0), so it has no mask. A literal "every lit pixel of
   either frame" was not taken for those modes: it would give Bubble's opaque bubbles the one-level class (a uniform
   one-level shift of them would pass) and turn Spectrum's one-level scatter into ties. Every rule (b) rerun under it
   (`n5_1_oscilloscope/20261121_rule_b_peer_mask/`, its scripts and JSON): the Oscilloscope's kept frames judged both
   ways change one verdict, L1's frame 918 (fail to pass); its ABI 28 run, and the ABI 29 run's pixels (126 frames)
   and turned (168) rounds, change none. Bubble's four 60 s takes, every frame on both APIs on the ABI 29 module
   (`fast_proof/20261121_rule_b_peer_mask_*`), judged both ways: none fails either way and no figure moves (scatter
   worst 276, 193, 129 and 237, as measured on 21 Nov); their frames hold no translucent pixel on either side.
   Bubble's harness rule (b) (`n5_1_bubble/20261121_n51_bubble_rule_b_peer_mask/`): 684 frames pass, scatter worst 21.
   Spectrum's (`n2_5/20261121_n25_spectrum_rule_b_peer_mask/`): 513 frames pass, scatter worst 83, both as before.
3. *Scatter*: single-level pixels outside the mask where two compilers round a value within float error of a half
   level (a `NativeFragmentPass` against its Python renderer; Vulkan against OpenGL on one pack), at most a measured
   number a frame: a share of the frame, never the frame.
4. *Ties*: every other pixel past its allowance, at most a measured number a frame, each at most 2 levels off (3 only
   for the composite's edge class above), each isolated or on a content edge of the reference (its 3x3 neighbourhood
   spanning 32 levels).
5. *Flips*: none, except where a decision names them. The one so far is Surface Tension's specular flip where pools
   pinch (D13, N5.2b: one pixel a frame at 224 levels, with options at 0.80), admitted as one isolated pixel a frame on
   a content edge for the `NativeFragmentPass` rule (a) only.

The bounds, each the measured worst times 1.5 or the decision it came from: the composite (rule (a) of every mode drawn
through it) 1 level on the mask, 10 ties at 3 levels. Spline Curve's owner runs (variants a and b at both placements,
the three offers): 5.1M to 39.2M differing pixels a run, every one on the mask but at most 8 ties a frame; Spectrum's (a
and b at both placements): 6.3M to 17.6M, every one on the mask at 1 level, no tie. Bubble's owner rule (a): 68 scatter
(measured 45 on the four 60 s takes: 38, 36, 40 and 45; 34 on the 5.5 s replay; lead, 17 Nov, checkpoint audit 7 M3),
spread: no group of touching scatter and tie pixels larger than 22 (ties join the groups they touch, checkpoint audit 8
M1; measured 15 on the 5.5 s replay's 2,430 pixels, 1,908 of them with no scatter neighbour, audit 7 M1, and 17 on the
four 60 s takes with ties joined: 13, 17, 15 and 13), no 16 x 16 window holding more than 26 scatter and tie pixels
(audit 8 M1; measured 17 on the four 60 s takes: 16, 17, 16 and 17, times 1.5 rounded up; 21 Nov,
`fast_proof/20261120_m2_rule_a_60s_*`, `20261121_m2_rule_a_60s_*`), so a compact one-level patch, or ties inside one,
fails by its group or its window. Scatter never takes a tie's isolation away: the 17 Nov clause that did (a tie with 3
or more scatter pixels in its 3x3 not isolated) was retired by the lead on 21 Nov, once the joined groups and the
density bound covered the patch it was written for; a tie stays bounded by count, level, and isolation from other ties
or a content edge. A one-pixel line one level off that exact pixels split into groups within the cap (audit 8 M1's third
case: 16 pixels in a window, under the bound) is accepted as scatter (lead, 21 Nov): one level along a line is the
two-compiler rounding the class admits, bounded by its count. So are checkpoint audit 9 L1's diagonal line split the
same way and its sparse one-level lattice of 16 a window (lead, 21 Nov): one level, sparse, within the count, the group
and the window; the class's reason holds for them as for the straight line. Steady and fade; ties and flips as the
composite (lead, 17 Nov: the `NativeFragmentPass` two-compiler case, Python's driver-compiled composed GLSL against the
qsb pack; evidence `n5_1_bubble/20261117_steady_residual_classes/`, every pixel exactly one level, spread over the whole
content). On the four 60 s recorded takes, judged on 17 Nov before the spread rule, it held on 21,107 of 21,108 judged
frames; the operator accepted the one exception as measured (17 Nov, no bound or class change):
`nightsolong_acousticsoft1` input 22, cold-start reveal, an adjacent pair at 2 levels on the mask
(`n5_1_bubble/20261117_rule_a_60s_*`). Rejudged under the current rule (a) on 20 and 21 Nov (audit 8 M2; native against
Python, variant a, display placement): ragdoll and anything_mixed2 pass; human_heavy1 fails inputs 2182 and 2223 and
nightsolong input 2128, each one lone 2-level tie off a content edge with 3 or more scatter pixels in its 3x3 (the
isolation clause, not the spread rule; they pass once the clause is retired, 21 Nov), and nightsolong input 22 as
before. No bound changed. Two tracked exceptions of the same scene-fade double-rounding class (lead, 17 Nov, no bound or
class change): the offer runs `stream_direction=2` and `=6`, input 337 (the mode switch), adjacent 2-level ties on the
mask off a content edge (`n5_1_bubble/20261117_offers/`, `20261117_offer_tie_classes/`). The 23 Nov post-R-242 replay
retains input 337 as the sole failing frame for both
  offers at display and overscan. Keep the existing bounds and trace the remaining fade edge. The current receipt is
  indexed in [Native Bubble parity investigation](Native_Bubble_Parity_Investigation.md). The Oscilloscope's
owner rule (a) (lead's decision, 21 Nov): one-level pixels outside the mask on its beam are judged against Python's own
placement variance, at most 52 a frame, as scatter (one level only, outside the translucency mask); rule (a)'s ties
(10 a frame, at most 3 levels), isolation and every other limit are unchanged, and no group or density bound is added.
The reason: the rasteriser's interpolation follows the viewport the vertices pass through. The same Python frames
drawn through the owner's window and through an item-sized window plus a margin differ on 30 to 110 beam pixels a
frame, at most 2 levels. The native picture is placement-invariant (its offsets round is bit-identical across
placements), so fitting the core to one Python placement would change the viewport convention of every mode for no
visible gain. The bound is the Python-against-Python worst of one-level pixels outside the mask, not multiplied: 48 at
1.5 and 52 at 48/35, over the 7 offer runs x 36 frames each, with at most one 2-level pixel outside the mask
(`n5_1_oscilloscope/20261121_viewport_class_1_5/`, `_48_35/`; `viewport_probe.py` in `20261121_tie_cause_scripts/`).
It is `owner_render_parity.RULE_A_SCATTER_PIXELS["oscilloscope"]`, and the harness's rule (a) reads it too. Its
controls: `old_origin` and a one-level brightening of the whole native beam both fail. Bubble's rule (b)
(`bubble_check.py`, Vulkan against native OpenGL; lead's decision 21 Nov, measured on the acceptance material, every
frame of the four 60 s takes through `native_stream_player.py`, `fast_proof/20261121_rule_b_60s_*`): every differing
pixel is one level outside the mask or an isolated (or on-edge) 2-level tie, nothing else; bounds the worst times 1.5
rounded up: 414 scatter a frame (measured 276: 237, 193, 129 and 276), joined groups of at most 35 (23: 11, 7, 23, 9),
26 in a 16 x 16 window (17: 12, 13, 17, 17), 3 ties (2: 2, 1, 1, 0) at 2 levels. The 17 Nov bound (32 scatter, groups
of 11, no tie) was measured on the 5.5 s replay's 684 sampled frames (at most 21, groups of 7) and failed 18 and 12
of 5,313 frames on two long takes. A `NativeFragmentPass` (`transition_route_check.py`) rule (a): 72 scatter (measured
48), 8 ties, 1 flip; rule (b): 2,000 scatter (measured 1,317, VHS), 8 ties (measured 5). N5.2a's seven: rule (a) exact,
rule (b) 1,100 scatter (measured 736, Warp), no tie. Geometry passes (`mesh_buffer_check.py`, both rules): 1 level on
the mask, 8 ties (measured one, at 2 levels on a streak's edge). Scene targets (`scene_target_check.py`): 1 unit on the
mask, rule (a) 8 ties (measured 3 at 2 ulps), rule (b) none. The audits' probes fail every one of them: a one-level
shift on every pixel, a fixed 10-pixel artefact of 3 levels, 8 pixels off by up to 207 levels
(`tests/test_pixel_tolerance.py`). A port judges its own data with these bounds and its own mask; a new class or a
wider bound is a lead's decision recorded here.

## D13. The fullscreen pass and image sampling as a primitive (N4.a, 14 Nov 2026; proposed by the High agent)

Supersedes D12 point 3's refusal of samplers and its "v_uv only" input; the rest of D12 stands.

The first consumers of the background layer (N5.7a's presenter, N5.2a's seven transitions: Crossfade, Burn, Particle,
Ripple, Slide, Warp Dissolve, Wipe) each draw one fragment between two pictures through
`rendering/quick/transitions/fullscreen_pass.py`, and Bubble samples two textures from its ambient render, so N2.9's
pass (every sampler refused, `v_uv` only) could draw none of them. What the product fragments read (`vUv` y up,
`uOldTex`/`uNewTex` at bindings 0 and 1, one pass block at binding 18; `v_uv` y down for the 2D modes) is in the
History file ("D13").

**The decision.**
1. *The location-0 input is filled by its name.* The core's triangle carries both quads' uv at each vertex (exact
   values, from the one target correction: `conventions.h`), and each pass's pipeline feeds the one its fragment names
   (`v_uv`, or `vUv`) to `shaders/mode.vert`. Any other input is refused. On OpenGL and Vulkan `v_uv` is N2.9's value
   for value. No matrix or uniform carries the convention, and the product files are unchanged.
2. *A core member means one thing.* The core's `u_resolution` is the logical size (the 2D modes'); the three
   transitions that meant the viewport's pixels now name them `u_target_px`, the core's member for the target's pixels
   (an invisible change, drawn hash-identical on real photos at nine progress values:
   `.artifacts/evidence/native_core/n4_a/20261114_rename_identity/`).
3. *Samplers are data.* A pass names its samplers in the program's declaration, each bound by name to one of the item's
   textures with its sampler state beside it (filter, wrap, mip filter); the binding is the pack's own. Refused with
   the reason: unbound, unknown, doubly bound (by name or binding), at binding 17 or at the pass block's binding, not a
   `sampler2D`, a mip sampler over a texture without mips. Separate textures and samplers, storage and push constants
   stay refused.
4. *Textures are the core's.* Up to 8 named textures an item, RGBA8 from pixels Python holds, copied once and uploaded
   once on the render thread at the next record (mips generated on the GPU on request), the copy then dropped; the same
   object for an image of the same size; released on the render thread at the next record when removed, and with the
   content when Qt deletes the node. A node made again reports its textures lost and draws nothing until they are sent
   again (the owner keeps its pixels). Counted process-wide for the lifecycle proofs and the destruction barrier's
   reading (`composite_live`: `mode_textures`, `mode_texture_bytes`, `mode_texture_images`). N3.8 moves the upload to
   the job thread; the presenter's photo upload is its first job.
5. *The per-frame values of a transition* (`u_progress`, `u_time`) ride on a record in the harness (a runtime schema
   outside `MODE_CODES`); every other value is a setting, packed when it changes, and the Python renderer's
   `FullscreenPassRenderer.block_values` is the one owner of them all. Where the product's transition clock lives
   (a record from the GUI thread, or the progress computed by the core from the run's start and duration) is N5.2a's.
6. *An unbound stream forgets its schema*, so a program for another schema can be given before the next bind (found
   writing the harness: switching transition on one item was refused both ways).

**Rejected.** A second pass layer for images (the rule this replaces). Rewriting the transitions' fragments to
`v_uv` or to a texture block of the core's (both shapes would differ from the Python renderer's file). A placeholder
texture bound while a picture is missing (draws a wrong picture instead of none). Keeping the core's copy of every
photo to survive a rebuilt node (twice the memory of every displayed photo for a rare event).

**As proved (ABI 11 build round, merged at 8394b992).** `native/core/python/fullscreen_pass_check.py` (rule (a): OpenGL
equal to the production GL host; rule (b): Vulkan within 1 level; rule (e): GPU time and nothing at rest; rule (g);
the textures' lifetime; Vulkan validation clean), with N2.9's `generic_mode_check.py` unchanged in its verdict.

**As built (N5.2a, 14 Nov 2026; no C++, ABI 15).** The seven are data on this pass over N5.7a's background layer
(`rendering/quick/render/native_background.py`): each transition's pack is baked from its Python renderer's own fragment
by `tools/regen_qrc.py --shaders` into `rendering/quick/qml/shaders/transitions/<id>.frag.qsb` (checked current by
`tests/test_quick_shader_packs.py`); its two pictures are the layer's two texture slots (the destination uploaded by
its job; the slots swap at the run's end, nothing uploaded again); its values are `FullscreenPassRenderer.block_values`
(`run_values`) less the core's members, all of them settings. Point 5's clock: the product owner is the layer's `tick`
on the window's `afterAnimating` (GUI thread, connected only while a run is drawn), sampling the run as the Python
renderer does at its render; no record or schema. The layer gives the core a card (`background_card`: `uItemSize`).
`u_target_px` is the item's own pixels on both renderers (`QuickTransitionRenderFrame.item_pixels`), and every
transition that reads it takes its uv from the pixel (`floor(vUv * u_target_px)`); Burn, Particle and Ripple hash
integers (R-94's class) and Burn's front is `precise`. The seven carry `renderer_backends` Vulkan; others still run as
Crossfade there. Proved by `native/core/python/transition_route_check.py` (rule (a) exact on all seven with their
options at nine progress values, dpr 1 and 1.5, under the overscan placement; rule (b) within 1 level; the route
through `BackgroundRenderItem`; nothing at rest after a run) and `fullscreen_pass_check.py` widened to all seven.

**As built (N5.2b, 14 Nov 2026; no C++, ABI 16).** Five of the six item-quad programs are one fragment between two
pictures and join the seven as data: Chromatic Shear, Liquid Lens, Melt Drip, Surface Tension and VHS. The protocol is
`NativeFragmentPass` (`rendering/quick/transitions/fullscreen_pass.py`: `fragment_source`, `block_values` reading no GL
object, `run_values`); `FullscreenPassRenderer` derives from it, the five renderers implement it, and `regen_qrc` and
`native_transition_renderer` discover it. Each renderer's `block_values` is the one owner its GL draw packs too. The
frames a Python renderer draws as a plain picture (`draw_image`) are a block value, `uShow` (0 the effect, 1 the old
picture, 2 the new), decided by the same function, that the fragment honours; Liquid Lens's run plan stays a CPU cache
of a few numbers; Surface Tension's pool arrays reach the core flat (`transition_settings`). All five take their uv
from the pixel; Chromatic Shear and Liquid Lens hash integers (their float `fract(sin())` hashes, a new look reviewed by
the lead); VHS takes its signal line and tearing band from the pixel's row in integers (a row centred on a line's edge,
every third row at 720, fell either way by backend: 253 levels) and its dropout grain key through `int` (a `uint()` of
a negative float). **Beam is not ported:** its sparks are a second pass of their own geometry (900 instanced streaks
from their own vertex stage, additive), which the core's full-card fragment passes cannot draw; it stays Crossfade on
Vulkan until the core draws instanced geometry. Proved by `transition_route_check.py --topic n5_2b` (all 26 variants):
rule (b) within 1 level except single pixels at 2 (Chromatic Shear's options at 0.50, Liquid Lens at 0.80); rule (a)
not exact for three of the five: 1 level on up to 48 pixels (Liquid Lens, Melt Drip, Surface Tension) and one pixel
in Surface Tension at 0.80 (a specular flip where pools pinch and the gradient vanishes), since the Python renderer
compiles its GLSL source and the core the pack's (`precise` on the field and on the output changed nothing). The
seven stay exact against the product's frame at dpr 1.5 (`product_capture`: the item's logical size, as the runtime
gives it), which the reference now draws.

**Lead decision (14 Nov 2026): the tie budget.** The residuals are accepted. A `NativeFragmentPass` fragment, whose
pack the core compiles from translated GLSL, may sit within 1 level of its Python renderer (rule a), and under either
rule at most eight pixels a frame may pass 1 level where a threshold ties (a highlight where pools pinch, a slice
edge): invisible and transient, while making them exact would mean the Python renderer compiling the pack's GLSL,
which retires with it in N5.2h anyway. N5.2a's seven stay exact under rule (a) and within 1 level everywhere under
rule (b). `transition_route_check.py` encodes this (`TIE_PIXELS`, `_is_fragment_pass`). *Superseded in form by D12's
"The pixel tolerance" (15 Nov, audit 1 L1, audit 4 M2):* the single levels are scatter with a measured cap, the eight
pixels are ties of at most 2 levels, isolated or on an edge, and the Surface Tension pixel is the one named flip.

## D14. Scene targets (N3.1, decided 15 Nov 2026; proposed by the High agent, choices A to G answered by the lead)

*The draft of 15 Nov became this decision with the lead's answers folded in (the list at the end). The plan's N3.1
boxes carry the steps.*

**The oracle, read at de68ede75.** `rendering/quick/scene3d/target.py` `SceneTarget`: colour (RGBA8, RGBA16F with
`hdr`), depth (a depth24 renderbuffer, or a DEPTH_COMPONENT32F texture with `depth_texture`), opt-in emission,
shafts, velocity and OIT attachments, allocated at `_bucket` (64 px, grow-only, `begin`/`warm` reallocate only when the
rect outgrows the bucket or the key changes), the content at the allocation's GL origin (bottom-left), the whole
allocation cleared at `begin`, released at `park()` or retirement. `background()` copies, mid-scope, the colour
(averaged over samples; linear filter) and the nearest window depth (R32F through `viewDepthFromDepthTexture`, which
is the identity: window depth 0..1 on every backend, N0.3 scene 2; nearest filter) over the whole allocation, addressed
by pixel over allocation. Bubble's ambient target (`bubble_ambient_gl.py`): RGBA8 coverage plus an RGBA16F light
attachment that exists only while a particle glows, at `ambient_target_size` (at most 2048 a side), coverage blended
premultiplied-over and light added, `bubble.frag` reading the light only under `u_ambient_light_enabled`. Sample counts
come from six places: transitions' `scene3d_samples` (the tier or the transition's Off/2x/4x/8x), the tier's
`overlay_samples` in Extruded Bubble, Sphere and Neon Lake, doubled by Smooth Edges in Extruded Spectrum, a fixed 4 in
Waveform (`waveform.py:377`) and a fixed 1 in the Oscilloscope (`oscilloscope.py:165`); `SceneTarget._allocate` clamps
to the GL limits.

**The decision.**
1. *Targets are data, a primitive used by every consumer* (D12 point 3's rule, as D13 did for samplers). A program
   declares its targets beside its passes: a name; a size (the surface's device pixels, or explicit pixels from Python,
   Bubble's ambient size); colour attachments (at most 4, named; RGBA8, RGBA16F, R16F or R32F); a depth (none, or one
   D32F texture); a requested sample count. A pass names its target (the surface by default), its per-attachment write
   mask and blend (`QRhi::PerRenderTargetBlending`), its depth test and write, and outputs at locations 0..n-1 matching
   the target's attachments (`gl_FragDepth` only into a target with depth). A sampler binds a target's attachment by
   name (`<target>.<attachment>`), reading its single-sample texture or its resolve. One target is one QRhi render
   target with all its attachments; a pass writing fewer attachments masks the others (Python's `emission_writes` and
   `shaft_writes` are masks too), so no pass switches render pass to change outputs. Refusals, with the reason, as
   D12's.
2. *Allocation per size.* One `SceneTargets` owner per content (render thread; surface scope, choice B: the content
   already lives and dies with its node, and with one Visualizer per window a window registry would add nothing). An
   allocation is keyed by (allocated size, effective samples, the declaration), its size in 64 px buckets (choice A): it
   grows at once, to the needed size's buckets, whenever the needed size passes the allocation on either axis; it
   shrinks, to the needed size's buckets, only when the needed size falls two or more buckets below the allocation on
   either axis, so a drag across one bucket boundary does not reallocate back and forth. Each axis is decided on its own
   (audit 2, L1): a grow on one axis keeps the other axis's allocation unless that one passes or falls two buckets below
   it too. Both are decided at the size edge (a new card or explicit size reaching the item's sync), never by a timer or
   a settle poll. An allocation is made one attachment per step (N3.6 schedules the steps as warm-up units; until then
   the first record makes them), never per frame. The content sits at image rows [H-h, H) and columns [0, w) of a
   bucketed allocation, the Python renderer's GL bottom-left, so a linear read past the content's edge (refraction, a
   blur) reads what Python's reads. One function in `scene_targets.h` (`contentViewport`) turns that rect into QRhi's
   viewport and scissor per backend; `conventions.h` applies both to every draw, with `UsesScissor` on its pipeline.
   Clears, captures and nearest resolves cover the whole allocation; content draws, including defocus sprites, are
   scissored to the content. QRhi's viewport origin is the framebuffer's bottom-left, which on the core's OpenGL targets
   (F1's flip) is the image's top. A single-sample target is a plain texture (the lesson: a 1-sample multisample object
   does not rasterise like a direct draw).
3. *Resize and retirement.* A new key re-creates the same QRhi objects at the new size (Qt's pattern, as `Surface` and
   the backdrop do), so bindings follow the textures' generation and the passes' bindings are made again with the
   pipelines kept (N3.8's rebind); a sample-count or format change needs a new render-pass descriptor and so new
   pipelines. Everything is released with the content (the node's deletion, a mode switch, retirement, the scene graph's
   invalidation) on the render thread, the QRhi alive; process-wide counts (targets, attachments, bytes, allocations)
   join `composite_live` (the destruction barrier reads only the jobs in flight, `rendering/native/loader.py`; audit 2,
   L4). Counts include partial allocations after every attachment step, including a failed step awaiting release; they
   are updated only at allocation/release edges. Nothing at rest: a target is recorded only when its surface is dirty.
4. *The HDR intermediate is RGBA16F* (the Python renderer's: colour, emission, the HDR capture, Bubble's light). No
   R11G11B10F: QRhi lacks it and D5.3's formats service is admitted only on a measured cost. The tone map into the
   surface is N3.4's HDR resolve, not this primitive. Rules B and C hold for every attachment: preserved, cleared by a
   draw over the whole allocation, primed for the load on Vulkan.
5. *The sampled depth and the capture.* Depth is always one D32F texture (the same 4 bytes as D24S8; the Python renderer
   draws pixel-identically with either), preserved and cleared by a draw (rule B extended to depth; rule C's prime gets
   a depth twin if synchronisation validation asks). The capture (D5.6 row 15) ends the scene's render pass, draws the
   capture pass into a target of its own (colour RGBA8 or RGBA16F with linear sampling, the nearest window depth R32F
   with nearest sampling, the whole allocation) and begins the scene's pass again with its colour and depth loaded.
   Single-sampled, the capture is a copy and rule (a) is exact.
6. *The second attachment* is any target's attachment 1. Bubble's ambient target is RGBA8 coverage (premultiplied over)
   and RGBA16F light (added) at its explicit size; the light attachment is made with the target and cleared with it, so
   the pass that samples it always has a texture bound and `u_ambient_light_enabled` keeps the light unread when nothing
   glows (choice F).
7. *One sampling policy, one clamp.* The request has one Python owner, beside the tier table in
   `rendering/gl_programs/scene3d.py`: a transition's Antialiasing choice or Auto (the tier's `samples`), or a
   Visualizer's tier `overlay_samples` times its declared factor (Extruded Spectrum's Smooth Edges) or its declared
   fixed count (Waveform 4, the Oscilloscope 1); every caller listed above calls it and the Python pixels do not move
   (N1's last box is closed by it). The request travels as the target's `samples`; the core's clamp is the only place it
   meets a device: the largest of `QRhi::supportedSampleCounts()` not above it, 1 when the device offers no other. The
   effective count is reported in the content's state. The Python renderer keeps its GL clamp until it retires.
   Waveform's 4 and the Oscilloscope's 1 stay declared fixed requests (choice D: no pixel moves); whether they follow
   the tier is an operator look and cost question for later, and blocks nothing. *Amended 8 Dec 2026 (the operator:
   "even just going to 2x MSAA maximum would be a gain if nothing breaks"):* a Visualizer's request is at most 2
   (`SCENE_SAMPLES_MAX`, enforced by the same owner). High's `overlay_samples` is 2, as Balanced's; Waveform's fixed
   count is 2; Extruded Spectrum's Smooth Edges is the tier's count on, single-sampled off (no factor: doubling a 2x cap
   would leave the switch without effect). Transitions keep their own Antialiasing choice and tier `samples`. Evidence
   (`visualizers/msaa_2x_vs_4x/20261208`): no mode breaks; 2x against the old count is equivalent (EB) or slightly
   softer (Neon Lake, Sphere, Waveform, Extruded Spectrum from 8x); edge-on Waveform sheets stay continuous; at 4K on
   Vulkan the frame saves 0.29 ms (EB), 0.35 (Neon Lake), 0.37 (Waveform), 0.08 (Extruded Spectrum), 0.03 (Sphere). The
   per-mode Anti-aliasing row (Auto / Off / 2x / 4x) is plan 8.10c's.
8. *Multisampled targets resolve first* (D5.6 row 7): each attachment a sampler reads gets a resolve texture
   (`QRhiColorAttachment::setResolveTexture`), and depth a depth resolve (`setDepthResolveTexture`, where the device
   reports `QRhi::ResolveDepthStencil`; one sample's depth, not the nearest; choice E; **the depth half is superseded
   by point 10**, the lead after build round 2). The proof reads the flag on both
   backends; a backend without it stops the work and is reported, with no workaround built. On Qt's OpenGL backend a
   resolve is a framebuffer blit (Qt source; the lesson's 0.5 ms at 1440p was a blit): accepted if measured within
   budget, the figure recorded (choice G; the budget the proof applies is D7's, 0.3 ms at 2560 x 1440 and 0.6 ms at 4K
   for a frame's resolves, until the lead sets another); past it the work stops and is reported with the measurement.
   Multisampled output is judged repeat-relative (D8 point 1).
9. *Not built here.* Velocity (motion blur, with D5.3's formats box), OIT's second target sharing the scene's depth,
   bloom and the tone map (N3.4); geometry (N3.2); the warm-up schedule (N3.6). The declaration keeps room for a target
   that borrows another's depth (N3.4's OIT) without a contract change.

**The lead's answers (15 Nov 2026), folded in above.**
- A. 64 px buckets; grow at once whenever the needed size passes the allocation; shrink only with hysteresis, when
  the needed size falls two or more buckets below the allocation on either axis; decided at the size edge only, no
  timer and no settle polling.
- B. The content owns its targets (surface scope).
- C. Always one D32F texture.
- D. Waveform's 4 and the Oscilloscope's 1 stay declared fixed requests; following the tier is a later operator look
  and cost question that blocks nothing.
- E. QRhi's depth resolve now; the proof checks `ResolveDepthStencil` on both backends; a backend without it stops the
  work and is reported, no workaround.
- F. The light attachment is made with Bubble's target and cleared when nothing glows; the proof confirms the clear's
  cost is negligible.
- G. QRhi's OpenGL resolve is accepted if measured within budget, the figure recorded; past budget the work stops and
  is reported with the measurement.

**Accepted by the lead with build round 1 (15 Nov 2026, ABI 17 at 03a0ad8f).** Three additions of the build:
- *An explicit size changes without a new program* (`composite_mode_target_size`, `NativeMode.target_size`): Bubble's
  ambient target follows its card through the allocation rule above, the pipelines kept; a new program would rebuild
  every pipeline at every card resize.
- *The blend `additive`* (ONE, ONE on every channel) beside `replace`, `alpha`, `premultiplied` and `add` (which weighs
  the source by its alpha and keeps the target's): the light attachments add so in the Python renderer (Extruded
  Bubble's `emission_writes`, Bubble's ambient light).
- *At most 16 passes a program* (8 before), so a 3D scene's passes and its captures fit.

**The lead's decisions after build round 2 (15 Nov 2026), on the two stops below.**
10. *Multisampled depth: the core's own per-sample nearest resolve* (D5.3's per-sample service, in QRhi form). QRhi's
    depth resolve is out on both backends. A fullscreen pass (`shaders/scene_nearest.frag`) reads every sample of the
    multisampled source and writes the minimum (the nearest under the project's depth convention) into a
    single-sampled R32F texture; the samplers that read the depth and the capture bind that texture. Nothing sets
    `setDepthResolveTexture`, so the multisampled depth is stored and loaded for the passes after a capture (rule C
    primes it). Means in order: (a) the multisampled D32F read directly (`texelFetch` on a `sampler2DMS`) where QRhi
    admits it on both backends; (b) failing that, the depth-writing passes also write a depth into a multisampled R32F
    attachment declared `"resolve": "nearest"` (an attachment past the first), resolved by the same pass. The pass runs
    after a run of passes on the target only when a later pass reads it (or the harness reads the targets back). The
    proof is against the single-sampled analytic depth: equal where every sample is the same, the minimum at pixels
    of partial coverage (the harness's two bands drawn with `gl_SampleMask`), and a negative control (sample 0 alone)
    wrong exactly where sample 0 was not covered. This settles N1.8's open "nearest depth" A/B for Extruded Bubble:
    its multisampled `background()` keeps the nearest depth, as the Python renderer does, with no look question left.
11. *The four-sample cost at 4K*: D7's 0.6 ms applies to the substrate's overhead, not to the rasterisation a mode
    already pays. The measure is the Python path's 4x minus 1x on the same load at 4K on OpenGL
    (`scene_target_check.py --rounds python_cost`); the native figure is accepted when no worse, and a worse figure is
    a defect whose time is found (`--rounds cost_parts`). Whether 4K defaults to fewer samples is the operator's look
    call later; it blocks nothing.
12. *The fast clear: tried, measured, rejected* (the lead, 15 Nov 2026; build rounds 4 `1dfac891` and 5 `844e5681`,
    reverted, so the core keeps round 3's clearing draw over the loaded contents). The attempt: a target's first run in
    a record cleared through its pass's load op (a second render target over the same attachments without the preserve
    flags; a `persist` declaration opting out), its later runs loading. Measured on a quiet GPU at 4K
    (`20261115_round4_quiet_cost`; Python's 4x minus 1x 0.40 ms): it lowered the single-sampled baseline more than the
    four-sample time (a clearing draw and a plane, Vulkan: 0.14 ms at 1x against 0.20 with the clearing draw, 0.42 at
    4x against 0.49), so the 4x minus 1x figure grew (OpenGL 0.61 ms, Vulkan 0.93 ms); it slowed the capture variant at
    4x (OpenGL 0.99 against 0.91 ms, Vulkan 1.31 against 1.01); and QRhi's Vulkan backend does not store a
    multisampled colour attachment that has a resolve unless its contents are preserved, so the run after a capture
    loaded undefined samples (NaN in the final resolve at 2x, 4x and 8x; the persist control caught it; OpenGL
    unaffected). Round 5's fix (a twin without resolves and the core's average) was never built.
    *Taken up again for one sample (ABI 96, 26 Dec):* there the gain it already showed is the whole frame's, .09 to
    .20 ms at 4K in the modes with several such targets; more than one sample keeps the draw, for the reason above.
13. *Accepted at round 3's figures* (the lead, 15 Nov 2026). OpenGL's 4K 4x minus 1x 0.45 ms against Python's 0.41 is
    within run noise. Vulkan's 0.58 ms is 0.17 ms over at 4K and stays open as a plan box under N3: per-run GPU timing
    inside a content, then the capture step's four-sample cost located (the nearest pass, the depth's layout switch or
    the second run's load), settled before N5.6 (Extruded Bubble), the first consumer of a four-sample capture.

**As built (N3.1, 15 Nov 2026).** `native/core/src/scene_targets.*` holds the rules (`bucketPixels`, `nextAllocation`,
`contentViewport`, `clampSamples`) and `SceneTargets`, the content's owner; `rendering/native/scene_targets.py` mirrors
the rules for the GPU-free tests and `scene3d.scene_samples` is the one sampling request. The proof is
`native/core/python/scene_target_check.py` (evidence under `.artifacts/evidence/native_core/n3_1/`):
- N3.1c L3 (ABI 21, 16 Nov): parity includes a bucket-aligned card beside both unaligned DPR cases; the 1px-step drag
  matches the allocation rule and the true native 1px-bucket control. The content-at-top control is rejected by
  independent Python-renderer edge reads. Actual item destruction between attachment steps and render-thread scene graph
  invalidation retire targets before host close; their skipped-edge controls fail the same zero-resource predicate in
  separate processes. Partial objects are counted at every allocation edge
  ([R-227](../Historical_Bugs/R-227_Partial_Scene_Allocations_Invisible_To_Accounting.md)). Evidence:
  `20261116_l3_positive`, `20261116_l3_placement_control`, `20261116_l3_resize_control`,
  `20261116_l3_retire_after_accounting`, `20261116_l3_partial_control_after_accounting` and
  `20261116_l3_invalidation_control_after_accounting`; Vulkan validation has only the recorded Qt defect A.
- Single-sampled, both backends pass: rule (a) against the Python `SceneTarget` (exact but for `scene.colour`, 3 px one
  float16 step past, and coverage one level), rule (b) Vulkan against OpenGL (exact but the light, one float16 step),
  the analytic checks (captured depth within 1e-7, after-pass drawn only behind loaded depth, HDR above 1 kept,
  emission masked where written off, light cleared when nothing glows), nothing at rest, the drag across bucket edges
  both ways (5 reallocations against the no-hysteresis control's 7, an explicit target never reallocated, content equal
  to a fresh target's), retirement with validation, no frame-thread work from Python.
- The clamp reports the count created (8 forced away gives 4). QRhi's depth resolve (build rounds 1 and 2) gave wrong
  values on both backends (the resolved D32F read 0 on OpenGL, a strided pattern with NaNs on Vulkan) and stored no
  multisampled depth once set (`DontCare`), though `ResolveDepthStencil` read true on both: the stop that led to
  point 10.
- Point 10, proved at build round 3 (`20261115_round3_msaa`), both backends, 2x, 4x and 8x: means (a) works (QRhi
  samples the multisampled D32F with `texelFetch` on both), and (b) works beside it. Without partial coverage every
  resolve equals the single-sampled frame; with the `gl_SampleMask` bands the capture's depth, the depth a sampler
  reads, the nearest R32F attachment and its target's depth are the analytic nearest depth within 8.7e-8; the sample-0
  control is wrong on exactly the first band's 6720 pixels and nowhere else; validation clean but for Qt's defect A.
- Vulkan reported a write-after-write hazard on resolve textures no pass samples; resolves are made only for attachments
  a sampler reads (round 2).
- Rule C for depth's negative control (`--rounds prime_control`, Vulkan, 1x and 4x): with the prime skipped,
  synchronisation validation reports read-after-write hazards on the depth load (3 at one sample, 7 with 4x, where
  the nearest resolve reads the depth before the load); with it, none.
- Cost (GPU, the harness scene's passes, module de12cb82; on a quiet GPU, `20261115_round3_quiet_parts` and
  `_quiet_cost`; figures taken while a game held 40% of the GPU moved by tenths of a millisecond and are kept only as
  evidence). The light attachment's clear at 2048 x 1152 adds 0.01 to 0.02 ms (choice F: negligible). Four samples minus
  one at 4K: the Python renderer 0.41 ms (OpenGL, `python_cost`); native, the scene with its capture, OpenGL 0.45 ms and
  Vulkan 0.58 ms (the full scene with the ambient target and the surface pass: Vulkan 0.58, OpenGL 0.44 at p10); at 2560
  x 1440 Python 0.15, native OpenGL 0.19, Vulkan 0.22. Round 2's Vulkan 1.25 ms was QRhi's depth resolve. What is left,
  by part (`cost_parts`, 4x minus 1x, Vulkan / OpenGL): the clearing draw and a plane 0.29 / 0.13 ms, while a second
  full plane adds nothing at four samples (0.19 / 0.07 for both) and the other passes little: the four-sample cost
  points to the target's first write of every sample (the parts cannot tell the clearing draw from the load before it),
  the clearing draw over contents loaded first (rule B: `PreserveColorContents` loads, then the draw writes every sample
  of two RGBA16F attachments and the D32F, about 660 MB at 4K, where the Python renderer's `glClear` is a fast clear).
  The capture split adds 0.36 / 0.30 ms (the second run, the nearest resolve, the capture, a second colour resolve), as
  Python's `background()` does its own. The fast clear this pointed to was built and rejected (point 12); the figures
  above stand (point 13).
- Checkpoint audit 2 (15 Nov; the closed report is in git history,
  `git show 66e64a363:Docs/Future_Work/Checkpoint_Audits_Nov15.md`), fixed:
  - H1: QRhi gives a resolve attachment an UNDEFINED initial layout with no external dependency whatever the flags,
    so the validation above was clean only because the gate's rounds read back between records. The core orders a
    target's average resolves before every run on Vulkan (`primeResolvesForPass`, ALL_COMMANDS in the second scope);
    `prime_control` holds its negative control (40 consecutive 4x records), and a Vulkan cost round without the
    validation layer fails.
  - M3: a new program clears the sizes `target_size` set before it (`state()["target_sizes"]`).
  - M4: a pass may sample a target before any pass of the frame drew it only when the target declares
    `"previous_frame": true` (it reads the frame before), never on a multisampled target (its nearest resolves come
    after the runs that read them) nor on one no pass draws. The first frame after an allocation reads what the new
    textures hold.
  - M5: the targets' state is copied as values only when it changes and made into JSON only when asked for; no
    per-record list, JSON or byte-array copy is left in the N3.1 paths of the record.
  - L1 (point 2's per-axis rule) and L5: a failed allocation step leaves the target's objects to the content, which
    releases the pipelines first.

## D15. Meshes and buffers (N3.2, decided 15 Nov 2026; proposed by the High agent, choices A to J answered by the lead)

*The draft of 15 Nov became this decision: the lead accepted A to J as recommended, with the notes folded in (the list
at the end). It builds on N3.1's program and pass model (D14, `mode_program.h`, `scene_targets.h`) and on
`Native_Core_QRhi_Research_N3.md` Q4 to Q7 (Qt 6.12.0 source). The plan's N3.2 boxes carry the steps.*

**What the consumers draw today (read at 98214981).** Static meshes: Extruded Spectrum's box (`SCENE3D_BOX_VERTICES`,
position and normal, `extruded_spectrum.py:236`) drawn instanced over per-frame bar records in a storage buffer
(`bars[gl_InstanceID]`, `extruded_spectrum_program.py:297`); Sphere's voxel cube with a static per-instance stream
(centre, seed, polarity: `sphere_voxel.py:716-717,1143`) drawn up to six times a frame with patched copies of one
frame block (shadow layers, hero, outtake: `:994-1129`); Neon Lake's basin grid, sky and mark meshes; Extruded
Bubble's fixed-capacity instance streams (`_Instances`, `extruded_bubble.py:180-220`) and its vertex-pulled specks,
beads and trails over compute-written storage (D3's geometry goes through its arena, not the frame). Per-frame streams
(`scene3d/stream.py` `StreamRing`, persistently mapped and fenced): pass blocks (`uniforms.py`, 256-byte copies),
Extruded Spectrum's bar records, Neon Lake's events (both under the 4 KiB default hold), the Oscilloscope's points
(at most 16 traces of 3,072 bytes: 48 KiB), Waveform's knot packet (`ribbon_packet.py`: at most 8 x 20,544 bytes,
about 160 KiB) and strand cohorts (128 KiB, bound twice a frame), Extruded Bubble's drift steps and compute blocks
(8 KiB), and Bubble's ambient points (192 records of 6 floats, `glBufferSubData` into a vertex buffer,
`bubble_ambient_gl.py:402`). Point sprites (`gl_PointSize`): Bubble's ambient points (`bubble_ambient_gl.py:75`), Neon
Lake's marks (`neon_lake_basin_program.py:517`, a point mesh drawn twice), Waveform's sparks (`ribbon.py:475`,
instanced points, the instance taken by the ribbon). Instanced quads already: the Oscilloscope's beam (a strip of 4 per
segment, endpoints from storage, blend MAX on colour and emission, `oscilloscope.py:213`), Beam's 900 streaks (a strip
of 4 over the item quad's `aPosition`, the instance as the seed, culled to `vec4(2,2,2,1)`, additive,
`beam.py:152`, `beam_program.py:173-213`), Extruded Bubble's shells, clusters and proxies. One indirect draw exists
(`population.py:243`, a single compute-written command); nothing reads `gl_DrawID` or `gl_BaseInstance`.

**The decision.**
1. *A pass may bring its own vertex stage.* N3.1's pass is a fragment over the core's triangle (`shaders/mode.vert`).
   A pass may now declare a vertex pack (the product's `.vert` baked by `tools/regen_qrc.py`, as fragments are) and
   its geometry: a topology (triangles or a triangle strip; points refused, D5.6 row 11), a vertex count (a number, or
   its mesh's), an instance count (a number, a record `u32` field or a setting, by name; 0 draws nothing), a first
   vertex, its vertex inputs bound by name (reflected from the pack) to a mesh's attributes (per vertex) or a stream's
   or mesh's attributes (per instance, step rate 1 only: `CustomInstanceStepRate` is false on OpenGL), its storage
   buffers bound by name (read only, vertex or fragment stage), its cull mode and front face (fixed, or chosen per
   record by a `u32` member between two pipelines built ahead: Sphere's winding follows its matrix), and its blend as a
   full declaration (operation and factors for colour and alpha, `Max` and `Min` included: the Oscilloscope's MAX,
   Bubble's occluder erase) beside N3.1's named presets. A pass without a vertex stage is N3.1's, unchanged. D12's one
   rule extends to the draw: every count and selector is filled by name from exactly one of the record and the
   settings, and a name with two owners is refused. Indexed meshes are not built (no consumer draws indexed); the
   declaration keeps room for them.
2. *The mesh resource and its lifetime.* A mesh is data from Python, as a texture is (D13 point 4): a name, interleaved
   `f32` vertex bytes, its attributes (name, components, offset), its stride, optionally a per-instance stream of the
   same shape. The GUI thread stores the bytes (a new generation); the render thread uploads them once, at the next
   record, into an `Immutable` `QRhiBuffer` (`Static` keeps a staging buffer per frame slot for its whole life, point 4;
   that `Immutable` releases its staging after the upload is recalled, not read, and the proof's counts show it), then
   drops the core's copy. Nothing is uploaded again at rest. A mesh object edge compares the exact consumed QRhi input
   layout against the existing pipeline; compatible replacements keep pipelines, streams, arena and unwritten storage
   tails. Graphics binds the current buffer per draw; compute mesh SRBs explicitly retarget. A simultaneous texture edge
   uses full resource rebinding; failed retarget retains release/rebuild behavior. Existing redraw and retry generations
   remain authoritative. `mesh_buffer_check.py --rounds retarget` proves these edges (R-236); physical device-fault
   recovery remains N3.6. A replaced mesh is uploaded in the record that first draws it and the old buffer goes by
   `deleteLater` after that record, so no frame is drawn without one (D3 point 3's rule). Released with the content
   (choice A: content scope, as N3.1's targets and N4.a's textures), on the render thread, the QRhi alive. A content
   made again reports its meshes lost and draws nothing until the owner sends them again (D13 point 4's rule). Counted
   process-wide (meshes, bytes) for the lifecycle proofs and the destruction barrier's reading. Uploads stay in the
   frame: `QRhiBuffer` has no `createFrom` and no import of a native buffer in Qt 6.12.0, only the export-only
   `nativeBuffer()` (`qrhi.h:878-896` at v6.12.0, read by the research agent for the lead, 15 Nov; `createFrom` exists
   only for textures, renderbuffers and shading-rate maps), so N3.8's job thread cannot hand Qt's QRhi a buffer it made;
   meshes are small (the largest, Neon Lake's basin grid, is one warm-up unit). Closed. The built-in mesh `quad` is the
   item quad's four vertices exactly as `frame.quad_vao` holds them, so Beam's streaks and the Oscilloscope's graticule
   keep reading `aPosition` unchanged (choice J, D13 point 1's way).
3. *Dynamic buffers with dynamic offsets, and their limits.* Every block a content draws with (each pass's own, the
   conventions, the clears', the captures', the nearest resolves') lives in one `Dynamic` `UniformBuffer` per content,
   the *block arena*, each at an offset rounded up with `QRhi::ubufAligned`, bound with
   `uniformBufferWithDynamicOffset` and given its offset at each `setShaderResources` (choice C: N2.9's and N3.1's
   passes move to it, their proofs rerun bit-identical). It is written once per record, whole, through
   `beginFullDynamicBufferUpdateForCurrentFrame` (choice D: one copy, no batch copy; Qt warns that the fast path and
   batch updates must not be mixed on one buffer, so the arena never takes a batch update). Several draws of one
   pipeline in one pass differ only by their offsets (Sphere's six), so one shader-resource-bindings object serves
   them all and nothing is created per draw or per frame. The limits, per backend (research Q4):
   - Vulkan: the alignment is the device's `minUniformBufferOffsetAlignment` (`ubufAlignment()`); QRhi rebinds a set
     with dynamic offsets at every `setShaderResources`; its pools hold 256 dynamic uniform descriptors and 128 sets
     each and grow; QRhi never checks `maxDescriptorSetUniformBuffersDynamic` (the specification's minimum is 8, as
     recalled), so the core reads it, `maxUniformBufferRange` and the alignment from the physical device it creates
     (D6) and logs them once in the host state. (As built, audit 4 L7: they are read once into a map of their own,
     returned by `vulkan_device_facts(device)`, not the host state; QRhi's per-backend facts are not recorded.)
   - OpenGL: the alignment is 1; a "uniform buffer" is a CPU array and a bind issues one `glUniform*` per member of the
     pipeline's block from `data + offset`, at every bind when the set has dynamic offsets; at most 8 dynamic offsets
     per bind call (`MAX_DYNAMIC_OFFSET_COUNT`); `MaxUniformBufferRange` is `maxUniformVectors * 16`.
   - Both: a pass's bindings carry at most 4 dynamic-offset blocks (inside both 8s); a block is at most the device's
     `MaxUniformBufferRange`; storage buffers take no dynamic offset (a fixed offset at binding time); a
     `UniformBuffer` combines with no other usage on OpenGL and a `Dynamic` buffer cannot be a `StorageBuffer` on
     Vulkan.
4. *Streams: the per-frame data a record carries.* A record may carry `f32` arrays (a new field kind, choice B: the
   std430 bytes the Python renderer packs today, copied verbatim, no per-element conversion, the used length a `u32`
   field beside it with an `at_most` rule). A pass binds such a field by name as a stream: *instance* (a `Dynamic`
   `VertexBuffer` read as per-instance attributes, written by the fast path: one copy) or *storage* (a `Static`
   `StorageBuffer`, `uploadStaticBuffer` of the used bytes per record; `Dynamic` storage does not exist on Vulkan,
   choice E). The `Static` route, from Qt 6.12.0's source (research agent for the lead, 15 Nov): on Vulkan one staging
   buffer per frame slot, made lazily at the buffer's whole size, reused every frame and destroyed only with the buffer
   (`qrhivulkan.cpp:4283-4351, 7220-7237`), so no Vulkan allocation per upload in steady state; the copies are the
   batch's (the `const void *` overload copies; the `QByteArray` overload takes a reference, so the core passes a
   `QByteArray` it keeps across records, its implicit share released with the batch before the next record writes it),
   VMA's copy into staging, then `vkCmdCopyBuffer`. On OpenGL it is `glBufferSubData` (`qrhigles2.cpp:2864-2871,
   3807-3809`), no staging, with `retainBufferData` appending a ref-counted holder to a `QVarLengthArray` of 4 that can
   grow on the heap past four uploads a frame. Two points are open and the choice-I counter reports them: whether
   `QRhiBufferData::assign` reuses its heap block, and whether VMA's CPU_ONLY staging is persistently mapped. Each
   stream is sized at bind from its field's capacity and never resized; it is written only by a record that draws, so
   nothing is uploaded at rest. A consumer whose shader reads one record per instance (Extruded Spectrum's bars,
   Bubble's points) can take the instance form; one that reads neighbours (Waveform's knots, the Oscilloscope's points)
   needs storage. A record field fills a block member or a stream, never both.
5. *Instanced quads in place of point sprites* (D5.6 row 11), and their API. The draw is a triangle strip of 4
   vertices, one sprite per instance (`draw(4, n)`; choice F). The shader side is one include in the conventions
   (`srpss_conventions.glsl` and its Python twin `rendering/gl_programs/conventions.py`, a test holding them equal):
   `srpssSpriteCorner(vertexIndex)` gives the unit corner of the strip (and `srpssSpriteCornerList(vertexIndex)` the
   corner of a six-vertex list, for a consumer whose instance is taken: Waveform's sparks, one ribbon per instance);
   `srpssSpriteClip(clipCentre, corner, sizePx, targetPx)` places it, offsetting the centre by the corner times the
   pixel size in clip units with the conventions' clip Y, so it is the same square on every backend; the sprite
   coordinate is a varying with `gl_PointCoord`'s orientation (origin at the top left, y down), so a fragment changes
   only `gl_PointCoord` to it; a culled sprite puts all four corners outside the clip volume (`vec4(2,2,2,1)`), a
   degenerate quad. The point's `clamp(size, 1, 128)` and the like stay the consumer's. Each port converts its Python
   renderer's shader first, in the OpenGL renderer, with stills before and after (GL point rasterisation and two
   triangles cover the same pixel centres but for ties, and NVIDIA's point size granularity may round a size), then
   the core draws the same file (N1's way).
6. *`ShaderDrawParameters` and indirect draws: where they help, and the fallback.* `firstInstance` is always 0: on
   OpenGL `BaseInstance` is false on every version (QRhi ignores a direct draw's `firstInstance`, and `gl_InstanceID`
   never adds a base), and an indirect command's `firstInstance` is legal on Vulkan only with
   `drawIndirectFirstInstance` (the core's device enables every feature the physical device reports,
   `vulkan_context.cpp:656-686`; GL below 4.2 is not settled). A batch of instances is therefore chosen by (1) the
   instance stream's offset in `setVertexInput` (per-instance attributes; one draw a batch; both backends), (2) a base
   in the draw's block at its dynamic offset (vertex-pulled records; one draw a batch; both backends), or (3) one
   multi-draw indirect call where `gl_DrawID` indexes a per-draw table and `gl_BaseInstance` gives the batch's base,
   only where the device reports both `DrawIndirectMulti` and `ShaderDrawParameters` (else QRhi loops one draw per
   command and nothing is gained). (3) helps only where a port measures many same-pipeline draws a frame (the plan's
   N5 rule, "above a handful"): today's most is six (Sphere), and on OpenGL each is a draw call plus its block's
   uniforms, on Vulkan a descriptor bind and a draw, a few microseconds each. Built now all the same (choice G, the
   lead: a high-potential primitive needs no consumer): a pass may declare a *batched* draw, a table of batches (each
   its first instance, its instance count and its own block values) recorded either as (3), one
   `drawIndirect` call over commands the core writes from the table with `firstInstance` 0 and the batch's base in a
   per-batch table the shader reads by `gl_DrawID`, or as (2), one draw per batch with the batch's block at its
   dynamic offset. The pass ships two packs, its `draw_parameters` pack for (3) and its plain pack for (2); the core
   records (3) only where the device reports `DrawIndirect`, `DrawIndirectMulti` and `ShaderDrawParameters`, (2)
   everywhere else, and the two forms are proved equal pixel for pixel. A batched pass without its plain pack is
   refused. Both packs must expose the same reflected resource and vertex-to-fragment interface: uniform and
   storage blocks (including nested member layouts, access flags and descriptor sets), samplers, user inputs/outputs
   and output built-ins. Top-level declaration order is irrelevant. Input built-ins intentionally differ between
   the draw-parameters and loop forms; arbitrary shader semantics remain the caller's parity obligation. Admission
   checks this before constructing a pipeline, even when the current device would choose the plain form.
   The comparison uses Qt6.12's deep reflection equality for member layouts, excluding only uniform `structName`
   and storage `instanceName` aliases local to each pack (generated IDs or explicit GLSL aliases),
   rather than duplicating member-layout rules
   ([Qt source](https://github.com/qt/qtbase/blob/v6.12.0/src/gui/rhi/qshaderdescription.cpp)); it runs at program
   admission, never per frame. Audit4 L1 is proved on official build `6e187d2a6`:48 focused tests, nine old-module
   rejection falsifiers, valid built-in/reordered controls, and exact batched/loop/direct/sixteen-pass pixels on
   OpenGL and Vulkan. Both backends actually record form3; Vulkan synchronisation validation has zero unexplained
   errors/warnings (ten recorded Qt defectA errors excluded). R-233 retains evidence and the initial rejected candidate.
   Independently baked vertex and fragment stages also share one binding plan: any resource common to both
   must agree under the same deep predicates before a packing layout is selected. Stage-only resources remain
   legal. Geometry storage is readonly in each declaring stage, and distinct storage resources require distinct
   bindings. R-235 retains eight old-module rejection falsifiers, sixteen valid controls, 99 focused passes and
   211 live shared/stage-only/alias guards per backend on official `b1451eb11`.
   Reserved conventions additionally match the canonical embedded capture shader's reflected include, excluding
   only its pack-local alias. Every supported reflected uniform/storage/sampler/image resource uses descriptor set0
   in geometry, fullscreen and compute programs: QRhi provides one set-zero SRB layout. Compute still has no
   conventions block. These absolute admission checks are distinct from stage equality; R-237 owns their proof.
   Multi-element unsigned/bool uniform leaf arrays are refused across these same program owners while pinned
   Qt6.12's OpenGL uniform emulation uploads only one element. Length-one arrays remain legal; an enclosing
   struct array does not itself make a scalar leaf unsupported. This restriction does not apply to storage-buffer
   arrays or CPU block-layout introspection. Bubble uses one canonical unsigned vector for its four class words.
   The indirect draw itself (`drawIndirect`; `drawIndexedIndirect` waits for indexed meshes) is built here
   with commands from a record field or from a batched draw's table (a `Dynamic` `IndirectBuffer`); compute-written
   commands are N3.3's (`StorageBuffer | IndirectBuffer`, `Static`), and the populations' 1:1 port of
   `glDrawArraysIndirect` is N4.c's. The harness settles research Q5's open points: `qsb` compiles `gl_DrawID`,
   `gl_BaseInstance` and `gl_BaseVertex` for both targets, and the values read on each backend.
7. *The stream ring against D5.3's persistent-mapped pair.* QRhi's `Dynamic` buffers are already host-visible,
   persistently mapped and one per frame slot on Vulkan (research Q6), so for the block arena and the instance streams
   the pair could save only the batch copy (the fast path already does), the second slot's duplicate write and a
   flush that is a no-op on coherent memory. It can matter in two places: storage streams on Vulkan (QRhi's `Static`
   route costs a batch copy, a staging copy and a GPU copy against one write into mapped memory) and storage and
   instance streams on OpenGL (`glBufferSubData` and QRhi's retained copy against a write into a persistent coherent
   buffer), and only at the large sizes. Estimate [derived, to be measured]: one extra copy of 288 KiB (Waveform's
   packet and cohorts at eight ribbons) into write-combined memory is about 0.03 ms, so Waveform's largest frames sit
   near the 0.05 ms line on either backend; the Oscilloscope's 48 KiB is about 0.005 ms; everything else (blocks,
   bars, events, Bubble's points) is under a microsecond. The pair is also expensive to build here: `QRhiBuffer` has no
   `createFrom` in 6.12 (point 2), so a buffer the core maps can never be bound through QRhi's bindings, and the pair
   would be a raw draw of that pass inside `beginExternal` on both backends (D5.3's service form), not a buffer swap.
   <a id="stream-ring-floor-protocol"></a>
   The rule (choice E; current measurement protocol): measure QRhi's routes first and bound the pair from below without
   building it. The pair's floor is the resident record plus one payload copy into already allocated and touched memory
   on CPU, and its GPU time without the copy (the same pass with the data already resident).
   `mesh_buffer_check.py --rounds stream_ring` measures a resident floor immediately before and after **each** route.
   GPU timestamps measure the surface pass; native render-thread record counters measure CPU (per-record means over each
   20-frame batch). GUI wall time is diagnostic only; native counters must advance by **exactly one record per requested
   frame at each measured batch**, including a final partial batch; missing, stalled, under-counted or over-counted
   batches fail loudly. Evidence records the expected/observed batch count, actual covered frames and native record
   count (both must equal requested frames); CPU comparisons require full batch coverage and at least 30 batches (GPU
   and copy distributions also require at least 30 samples). The CPU floor adds the separately measured payload-copy
   distribution; a partial payload copies only its used bytes.

   All times and the unchanged material-admission margin are **milliseconds**: 0.05 ms. Each axis reports the raw
   route and both floor p10/median/p90 values, the route/floor median ratio (unitless), the raw median excess and
   whether that excess reaches 0.05 ms. Raw median excess is route median minus the mean of the two floor medians,
   minus copy median on CPU. The **baseline-drift sensitivity interval** is [route median minus the larger floor
   median minus copy median, route median minus the smaller floor median minus copy median] (copy is zero on GPU).
   It is not a statistical confidence interval. This avoids judging a clock-changing run against one later floor
   while preserving D5.3's median criterion. GPU load and clocks before/after remain in evidence.

   A route is `within` only when that sensitivity interval's upper end is below 0.05 ms on both axes. A lower end at or
   above 0.05 ms is `material`: stop and report the figures to the lead. A crossing interval is `inconclusive`: repeat
   under stated stable conditions (or warm to a stated clock); it fails the proof and cannot close the task. Missing,
   nonfinite, unordered or empty measurements are `invalid` and also fail. Raw median exceedances remain visible even in
   an inconclusive run; no automatic native-pair admission follows any outcome (handbook section 8 requires the lead's
   line). QRhi remains until a material measured case receives that admission.

   p10/p90 tails remain descriptive and watchlisted separately from median admission. The observed floor spread
   spans the smaller floor p10 to the larger floor p90 (plus copy p10/p90 on CPU); the descriptive excess spread is
   [route p10 minus floor high, route p90 minus floor low]. Neither spread gates the median verdict or guarantees
   unsampled frames. Large tails with stable medians therefore do not alone make the median result inconclusive.

   **Current-protocol proof (16 Nov, merged ABI 21, module `2b63f4752`):**
   `.artifacts/evidence/native_core/n3_2/20261116_n34_merged_abi21_median/` holds the summary and lead review.
   OpenGL and Vulkan PASS: 22 CPU/GPU comparisons per backend within the unchanged margin; all 33 route/floor
   measurements per backend cover exactly 600 requested frames, 600 native records and 30 complete CPU windows.
   Worst raw median excess: OpenGL 0.0298 ms (160 KiB instance CPU), Vulkan 0.01875 ms (288 KiB storage GPU).
   Required Vulkan validation is clean (only known Qt A excused). Ambient GPU activity was 43% at 1560 MHz before
   and 28% at 1980 MHz after: this establishes the repaired harness's contracts, not quiet-GPU performance admission.
   Repeat on a quiet GPU before a Waveform consumer, including D5.3's tail watch; the native pair remains unbuilt.
8. *No allocation per frame.* Every QRhi object (buffers, bindings, pipelines) is made at a build or a warm-up unit,
   none per record; the arena, the streams and the meshes are fixed in size between edges. The proof reads QRhi's
   resource counts and the core's ownership counts flat over a steady minute, and the core's own heap flat (a counting
   allocator in the harness build). QRhi's internal heap behind a `Static` upload (the batch's `QRhiBufferData`, and on
   OpenGL `retainBufferData`'s holders past four a frame) is Qt's, reported with its size and not counted against the
   rule (choice I); the arena and instance streams have none. The counter also reports point 4's two open Qt points.
9. *Not built here.* Compute-written buffers and the compute passes (N3.3); a depth clear between draws of one target
   (Sphere clears depth between its shadow and its hero: its port adds the step, or N3.4's pass structure);
   transparency and post (N3.4); warm-up scheduling of uploads (N3.6: an upload is one unit); populations (N4.c);
   indexed meshes.

**The lead's answers (15 Nov 2026), folded in above.** A to J as the agent recommended, with these notes:
- A. Meshes are content-scoped. D5's ownership table is amended (its Device row no longer lists static meshes; its Mode
  renderer row does, the scope the core's `ModeContent` is). The reason: a mode's meshes come from that mode's Python
  owner as data and are drawn only by its content, as N3.1's targets and N4.a's textures are; a device cache would need
  a key across modes and a release rule of its own for a re-upload that costs one warm-up unit at an activation.
- B. A record field kind `f32`, std430 bytes copied verbatim.
- C. Every pass moves to the block arena, but only with the existing proofs rerun bit-identical: `generic_mode_check`,
  `scene_target_check`, `fullscreen_pass_check`, `background_layer_check`, `backdrop_pyramid_check`,
  `transition_route_check`, and Spline Curve's `devcurve_check` once it is on main. A proof that moves a pixel stops
  the work, which is reported.
- D. The arena is written by the fast path only.
- E. `Static` plus `uploadStaticBuffer` (the `QByteArray` overload with a buffer kept across records); the pair is
  bounded by its floor and never built unless a QRhi route misses it by 0.05 ms. `QRhiBuffer` has no `createFrom` in
  6.12 (point 2): the question is closed.
- F. A strip of 4 a sprite; the list form where the instance is taken; `gl_PointCoord`'s orientation; each port
  converts its Python shader first.
- G. **Built now**: indirect draws with record-written commands and the batched draw with its two packs (point 6). A
  high-potential primitive needs no consumer.
- H. A core member `uMatrix`: item pixels to the drawn target's clip space.
- I. The core's objects and heap flat; QRhi's internal heap behind a `Static` upload reported, not counted.
- J. The built-in mesh `quad`.

**Accepted by the lead with the first build (15 Nov 2026, ABI 18 at 3a7fb6d3, compiled on GitHub first time).** Four
choices the build made where D15 left room:
- *`uMatrix` stays zeros on the core's triangle* (nothing reads it there, and `generic_mode_check` holds those blocks'
  bytes); a pass with its own vertex stage gets item pixels (the item's unrotated coordinates, y down) to the drawn
  target's clip space, corrected once (`itemClipMatrix`, conventions.h rule 1).
- *The conventions block's `z`* is no longer reserved: 1 where the target's top row lies at clip NDC -Y after the core's
  correction (the core's OpenGL and Vulkan targets), 0 in the OpenGL renderer and on D3D and Metal; the geometry
  include's sprites read it (`srpss_geometry.glsl`, its Python twin `SRPSS_GEOMETRY_GLSL`, the marker
  `//@srpss_geometry`; only the Python composer splices that marker: the core's own bake,
  `cmake/compose_shader.cmake`, replaces only `//@srpss_conventions`, so none of the core's shaders uses it).
- *A batched pass's batch table is the one record field two readers share*: the core reads its counts, the shader its
  bases as a storage stream; any other field has one owner.
- *Pack order*: a pass's fragment pack, then its vertex pack ("vertex": true), then a batched pass's draw-parameters
  pack (empty bytes: none).

**Decided by the lead from the first proofs (15 Nov 2026, `mesh_buffer_check.py` on 3a7fb6d3).**
- *Rules (a) and (b) take the transitions' tie budget*: a frame passes with at most 8 pixels past 1 level. Exact is not
  reachable for every scene: a blended or additive pixel sums per-layer roundings (SPIRV-Cross's GLSL against the
  source's own, each within 1 level), and an edge through an exact pixel centre is a tie the core's Y flip resolves
  the other way (the fill rule's top edge is its bottom edge under the flip), so whole rows can move. The harness data
  keeps edges off exact pixel centres; a port's own data is judged under the same budget. Measured: the box and the
  voxels exact under both rules; sprites, beam and streaks at most 7 pixels at 1 level and one additive streaks pixel at
  2 levels (dpr 1.5). *Judged since 15 Nov by D12's "The pixel tolerance"* (audit 4 M2): the single levels only on the
  pixels a blend wrote, the eight capped at 2 levels and isolated or on an edge.
- *Sprites against `gl_PointSize`* differ as quads and points inherently do, the Python renderer's own quads by the
  same amounts: at dpr 1, 41 to 42 pixels past 0 and 6 past 1 level (at most 3 levels); at dpr 1.5, 151 to 153 past 0
  and 70 past 1 level (at most 7). Accepted. Each port's parity is judged against its own quad conversion, made first in
  the Python renderer (point 5, choice F), never against its points.
  *Bubble's measured case (N5.1, accepted by the lead 15 Nov):* its ambient points (up to 192, with soft halos) and its
  hero-circle mask became instanced quads in the Python renderer (`903396393`). Over 15 sampled frames of variant a
  (the ambience and its glow on): the final frame 4,850 pixels past 0 and 675 past 1 level at dpr 1 (at most 104 past 1
  in a frame, worst 5 levels; 117,600 pixels a frame), 8,599 and 533 at dpr 1.5 (at most 81, worst 5); the RGBA8
  coverage attachment worst 9 levels; the RGBA16F light at most 0.0012 in radiance (its float16 rounding), never past
  1/255. Every difference lies on a microbubble ring's or halo's edge, no shift
  (`.artifacts/evidence/native_core/n5_1_bubble/20261115_quads_vs_points/`).
- *Draw-parameters packs are SPIR-V and GLSL only*: `qsb` bakes `gl_DrawID`, `gl_BaseInstance` and `gl_BaseVertex` for
  SPIR-V and GLSL 460 and 430, and HLSL 5.0 refuses them ("Unsupported builtin in HLSL: 4426"), research Q5. Nothing
  shipped draws with D3D, so form 3 is a Vulkan and OpenGL form; elsewhere the plain pack's per-batch form stands.

**As built (N3.2, ABI 18; proved on the merged head 07764f4d, 15 Nov 2026).** `native/core/src/mesh_buffers.*` holds the
meshes (`ModeMeshes`), the streams, the arena and the batched commands (`ModeStreams`), the counts and the harness
controls; `mode_content.*` holds the pass model (its own vertex stage, geometry, the front-face pipeline pair, full
blends), the arena's plan and fill, and the draws. The Python face is `rendering/native/mode.py` (`PassGeometry`,
`ModeStream`, `RecordLayout`, `BlendState`, `NativeMode.mesh`) and the geometry include (`srpss_geometry.glsl`,
`SRPSS_GEOMETRY_GLSL`); `tests/_native_arena_layout.py` mirrors the core's plan (`arena_layout`, moved there 24 Dec
2026). Beyond the points above:
- *Accepted as built (the lead, 15 Nov):* the meshes and the streams share one file pair, `mesh_buffers.{h,cpp}` (the
  plan named `meshes.*` and `streams.*`); and the proof does not count shader-resource-bindings objects (the core
  reports no such count), so "one bindings object for sixteen draws" stands on the construction (one per pass, given
  its offsets at each `setShaderResources`) and on the sixteen-draws-against-sixteen-passes picture.
- *The used length (point 4, the lead's decision of 15 Nov, built in the round after the first proofs):* an f32 stream
  names `"used"`, a record u32 scalar counting the field's elements in use, under an `at_most` rule no larger than the
  field's count; the core refuses an f32 stream without one (or with one that is not a u32 scalar, has no such rule,
  or a rule past the capacity) and a u32 stream with one; the used length is the stream's (never also a block member
  or a draw count). Each record writes only the used bytes (none at 0): the storage route uploads a view of them
  (`QByteArray::fromRawData` over the bytes kept across records, no copy, nothing allocated), the instance route
  writes them by the fast path. A variable-length consumer (Waveform's cohorts) pays for what it carries, never the
  capacity. Proved on e95d9306 (`--rounds used`, both backends): 40 of 192 sprites write 960 bytes a record; a beam
  drawn past its used points equals the composite of the two records exactly; a record whose used length breaks its
  rule is refused by the reader and writes nothing.
- *Narrowed by the lead after checkpoint audit 4 (H2, 15 Nov): only a storage stream keeps the bytes past its used
  length.* A storage stream is one buffer written by `uploadStaticBuffer` of the used bytes, so the bytes past them are
  an earlier record's. An instance stream is a `Dynamic` buffer written by the fast path, which Qt documents as a
  whole-buffer update: on Vulkan it is one buffer per frame slot, so the bytes past the used length are the record two
  frames back (or uninitialised in a slot not yet written), and on OpenGL QRhi maps with `GL_MAP_INVALIDATE_BUFFER_BIT`,
  so they are undefined. The audit measured it: an instance stream drawn 120 records with 40 used differed from the
  composite record on 94,698 pixels on Vulkan in alternate frames. So an instance stream draws exactly its used records:
  its pass's instance count is the stream's used records this record (`"mesh"`, the default), and any other count
  (a number, a record field or a setting) refuses that pass's draw with the reason, noted once in the mesh-buffer state
  (`draws_refused`) and named in the record's reason; nothing past the used length is ever read. The `used` round
  proves it on the sprites' instance stream (three records of 40 used after one of 120 each equal a fresh 40-sprite
  frame; another count is refused), and its control `instances_past_used` (the named count drawn past the used
  records) shows the alternating frames on Vulkan.
- *Draw counts are bounded at the record (the lead, after checkpoint audit 4, M1).* `robustBufferAccess` stays off, so
  every vertex, instance, indirect command and batch count a record or a setting names is checked when the pass is
  drawn against the buffer it reads: the first vertex plus the vertices within the mesh, the instances within the
  instance source's records (a mesh's instance stream, or an instance stream's used records), the draw count within
  the indirect stream's commands and each command within the mesh and the instance source, the batch count within
  the batch table's pairs. A count past its buffer refuses that pass's draw (the other passes draw), with the reason
  noted once in the mesh-buffer state (`draws_refused`), named in the record's reason and counted
  (`mesh_buffers_draws_refused`); the reason is made only at the refusal's edge, so nothing is allocated by the
  records that repeat it. A pass with no mesh or no instance source reads no vertex buffer for it, so its counts bound
  only the shader's own reads. A record's indirect commands are uploaded with their `firstInstance` written as 0, so
  "`firstInstance` is always 0" holds for every draw. The `forms` round proves both (the record's `firstInstance` 3
  draws the same picture as 0; four over-counts are refused), with the audit's `probe_n32` P3 and P4 as the controls.
- *The draw parameters' values* (read back as colour from the multi-draw, first vertex 4): `gl_DrawID` is the batch
  and `gl_BaseInstance` 0 on both backends; `gl_BaseVertex` is 4 on Vulkan (the command's first vertex) and 0 on
  OpenGL (`ARB_shader_draw_parameters`: a non-indexed draw has no base vertex), so a shader never reads
  `gl_BaseVertex` for a non-indexed draw. A culled sprite (`srpssSpriteCulled`) draws nothing on both backends.
- The built-in `quad` is made only for a program that draws it; once made it stays until the content goes (it is
  outside `ModeMeshes::sync`'s retire loop), so a later program of the same content that does not draw it still holds
  it.
- Every mesh the item holds with a new generation is uploaded, drawn by a pass or not, and a content made again reports
  an undrawn one lost too. A mesh whose buffer cannot be created is lost and its old buffer goes with it, so it is not
  drawn again until the owner sends it (audit 4, L5).
- A content whose program draws a mesh the item no longer holds draws nothing, its reason naming the mesh.
- The record's render-thread time is counted (`mesh_buffers_records_timed`, `_record_ns`, `_stream_write_ns`), timed
  with the record's own N3.8 timer: the stream ring's CPU axis, nothing at rest.
- Form 3 is recorded on OpenGL and Vulkan alike, so QRhi reports `DrawIndirect`, `DrawIndirectMulti` and
  `ShaderDrawParameters` on both of this machine's backends (inferred from the recording: QRhi's feature answers are
  not recorded anywhere); the RTX 4090's device facts: dynamic offset alignment 64, 15 dynamic uniform buffers a set,
  a 64 KiB uniform range.
- D15's limits are admission refusals (audit 4, L4): a pass binding more than 4 blocks at dynamic offsets and a batch
  table of more than 64 pairs are refused by the program's check, a block past the device's `MaxUniformBufferRange`
  and an indirect pass on a device without `QRhi::DrawIndirect` by the content's build, each with its reason.
- The proof (`native/core/python/mesh_buffer_check.py`, all rounds PASS on both backends, Vulkan validation clean):
  rules (a) and (b) as decided above; the batched draw's two forms, one direct draw and sixteen passes equal bit for bit
  (the first-offset control differs); `drawIndirect` equals the direct draw; nothing at rest; no buffer created over a
  steady minute (the remade-streams control: one a record); retirement to zero (the skipped-release control leaves its
  meshes counted). GPU time per scene (the content's whole record), Vulkan 0.025 to 0.031 ms at 2560x1440 and 0.051 to
  0.064 ms at 4K, OpenGL 0.055 to 0.065 ms and 0.107 to 0.122 ms; the record's render-thread time 0.005 to 0.010 ms, and
  about 0.025 ms on OpenGL where a `Dynamic` vertex or indirect buffer is written (QRhi's GL fast path is a buffer
  update call). The stream ring: D5.3's row (not built).
- Choice I, as measured: over the steady minute (a per-record instance stream, 159,696 records on OpenGL and 103,056 on
  Vulkan) no buffer was created and the process's private memory moved by one step (OpenGL 910.4 to 913.0 MiB, Vulkan
  1,010.6 to 1,011.5 MiB) and was flat on either side of it, so neither QRhi's `Static` route nor the driver grows per
  record. Not built: a counting allocator for the core's own heap (N3.2's arena, streams and commands are sized at the
  build; checkpoint audit 4, L3, found one list built per record, the drawn meshes' names for the meshes-ready test, now
  read in place; `pack()`'s per-record facts JSON predates N3.2, audit 2 M5); the two Qt points of point 4
  (`QRhiBufferData::assign`'s heap reuse, VMA's mapping of the staging) are therefore read only through that flat
  private memory, not counted directly.
- Choice C: N2.9's and N3.1's passes moved to the arena with their proofs' pictures unchanged (generic_mode_check,
  scene_target_check, fullscreen_pass_check, background_layer_check, backdrop_pyramid_check, transition_route_check and
  devcurve_check on 07764f4d against main's last evidence: every picture identical, every comparison figure the same;
  their contents hold fewer QRhi objects, the per-pass block buffers gone).

## D16. Compute passes (N3.3, decided 15 Nov 2026; proposed by the High agent, choices A to L answered by the lead)

*The draft of 15 Nov became this decision: the lead accepted A to L as recommended, with the notes folded in (the list
at the end). It builds on D14 (N3.1) and D15 (N3.2, ABI 18; under its audit when this was decided). Qt facts are
`Native_Core_QRhi_Research_N3.md` Q7 (Qt 6.12.0 source) unless marked; two were re-read at the v6.12.0 tag for this
decision: `qrhi.h` declares `QRhiCommandBuffer::dispatch(int, int, int)` and no indirect dispatch, and
`QRhiResourceUpdateBatch` has no buffer-to-buffer copy and no buffer clear (only `copyTexture`); in
`qrhivulkan.cpp` `QRhiVulkan::dispatch`, a binding declared load-store is entered in the pass's written set, and an
entry is removed only when a later dispatch uses it read-only (after its barrier). The plan's N3.3 boxes carry the
steps.*

**What the consumers dispatch today** (the plan's N3.3 box has the file:line of each). Waveform Ribbon: five programs,
seven dispatches a fogged frame, every one writing an image (`imageStore`, RGBA32F 2D, RGBA16F and R16F 3D) that a
later dispatch reads by `imageLoad` or the draws sample; one reads the knot packet as storage. Extruded Bubble's drift:
one dispatch a family over persistent read-write state buffers and one shared output, only for steps newer than the
last applied serial; buffer clears and prefix copies at reallocation edges; one readback, the pair self-check, once per
solver. The compacted populations: three dispatches over storage buffers ending in a compute-written indirect command.
Elsewhere (later consumers): the edge and propagation fields (N4.g), the motion tile-max (N4.i). The job service runs no
compute; N0.7's edge field ran one as a job, one QRhi compute pass per dispatch, clean under synchronisation validation.

**The decision.**
1. *Compute passes in a program's pass list.* A pass entry may be a compute entry: a compute pack (baked by
   `tools/regen_qrc.py` as fragments are; every product compute source already passes `qsb`, the N1 compute rule in
   `tools/vulkan_shader_readiness.py`), its own block (in the arena, D15 point 3, by dynamic offset), its group counts,
   its trigger (point 7) and its bindings by name, each with its access. It is recorded at its place in the list,
   outside any render pass: a compute entry between two passes on one scene target ends that target's run, as a
   capture does. The list's order is the dependency order (D5.6 row 1); a mode puts its compute before the passes that
   read it. Group counts are a number, a name the record or the settings fill (D15 point 1's rule), or `"over"` an
   image or buffer (the core divides its extent by the local size `qsb` reflects, rounding up: the fog grid follows
   the surface).
2. *Storage buffers and images, shared with draws.* A program declares storage buffers (name, bytes: a number or a
   setting; usage: storage, plus vertex and indirect where a draw reads it so) and storage images (name, 2D or 3D,
   size explicit or set by Python at a size edge as N3.1's `setTargetSize`, format RGBA8, RGBA16F, RGBA32F, R16F or
   R32F). Both are `Static`, GPU-resident and content-scoped (as D14 choice B and D15 choice A), created zeroed, never
   resized per frame. A draw reads a buffer through N3.2's bindings (storage `bufferLoad` in its vertex or fragment
   stage, vertex input, `drawIndirect` with `StorageBuffer | IndirectBuffer`), and an image through a sampler naming it
   (`sampler2D`, and `sampler3D` for a 3D image). Inputs from Python: N3.2's storage streams (per record, now bindable
   in the compute stage) and meshes with storage usage (D3's geometry, once per revision). A buffer is never reached by
   a raw handle: every use is declared through QRhi, or the tracker never sees it (research Q7).
3. *Barriers derived from binding access types.* Each binding declares `read`, `write` or `read_write`, mapped to QRhi's
   `bufferLoad`/`bufferStore`/`bufferLoadStore` and `imageLoad`/`imageStore`/`imageLoadStore`, checked against the
   pack's reflection (a block or image the shader can write, declared `read`, is refused). D5.6 row 12's rule: the
   `barriers` argument of `compute.py` is gone; the core never issues a barrier of its own. Vulkan: QRhi's pass tracker
   emits one barrier per resource at the next pass's start, from its last access to its first in that pass, skipped only
   for read after read, with the destination stage and access of the use (vertex input, indirect command, uniform,
   shader read). OpenGL: QRhi's `BarriersForPass` issues `glMemoryBarrier` with every bit of the class (buffers: vertex,
   element, uniform, buffer update, shader storage, command; textures: texture fetch, image access, pixel buffer,
   texture update, framebuffer) for each resource last written, and inside a compute pass
   `GL_SHADER_STORAGE_BARRIER_BIT` or `GL_SHADER_IMAGE_ACCESS_BARRIER_BIT` before a dispatch touching an earlier
   dispatch's write.
4. *Read-after-write and write-after-write inside a pass; write-after-read across passes.* Inside one QRhi compute
   pass QRhi covers read-after-write and write-after-write between dispatches, not write-after-read (dispatch N
   reads, N+1 writes: the read is never entered in the written set), and one buffer registered with two access types
   in one pass is ignored after the first with a warning. Across a pass boundary every change of access gets a barrier,
   read to write included; the draw-reads, next-record's-compute-writes direction is the research's one unproved
   pairing (Q7) and is settled under validation. Hence choice A: each compute entry is its own QRhi compute pass, so
   every hazard crosses a pass boundary and no in-pass rule is needed (N0.7's form). A ping-pong uses two buffers.
5. *Indirect dispatch.* Not in QRhi 6.12 (no `dispatchIndirect`). No consumer dispatches indirectly: the population
   scans in one fixed group and draws indirectly (`drawIndirect` over a compute-written command, N3.2's draw with a
   `Static` buffer). A GPU-sized dispatch is written as the maximum with an early return. A raw
   `vkCmdDispatchIndirect`/`glDispatchComputeIndirect` inside `beginExternal` would be a native route beside QRhi:
   not proposed (handbook section 8: it needs the lead's line, with its OpenGL twin).
6. *OpenGL's compute support.* `QRhi::Compute` needs desktop OpenGL 4.3 (or ES 3.1); the product already refuses a
   context without the compute entry points (`rendering/quick/bootstrap.py:91`). Storage buffers bind at the
   bindings' bind time with no dynamic offset (as on Vulkan). The class-wide barrier bits cost more than the
   Python seam's targeted ones; with one pass per entry that is one `glMemoryBarrier` per written resource per pass,
   about Python's count (one per dispatch). Accepted if GPU time is no worse than the Python path's on the same scene;
   otherwise choice A's alternative is measured. A device where `QRhi::Compute`, `ThreeDimensionalTextures` or a
   format's storage-image feature (Vulkan's R16F needs the extended storage formats) is missing refuses the program
   with the reason, read once at device creation; never assumed.
7. *Dispatch only when there is new work.* A content records whenever its card, settings or a texture change, so a
   compute entry carries its own trigger: `frame` (a newly accepted record, never a re-record of the same one: a fade
   step, a settings or card change dispatches nothing) or a record `u32` field (dispatched only when it changes: the
   drift's step serial). Nothing at rest by construction; a stateful pass is never integrated twice. The core fills
   `u_srpss_compute` = (the trigger's value, its value at the last dispatch, `fresh`, 0): `fresh` is 1 at the first
   dispatch after the state was created, so the drift's "apply the steps after the last applied serial, restart from
   zero when fresh" is the shader's arithmetic, not render-side Python. Anything else the drift's render side does is
   N5.6's.
8. *No readback in the product.* Compute results are consumed on the GPU only; the readback entry
   (`composite_mode_storage_read`) is the harness's. The one named exception is D4's pair self-check (choice G), also
   recorded in `Docs/Guardrails/Performance_Optimization_Contract.md` beside the rule.

**The lead's answers (15 Nov 2026), folded in above.** A to L as the agent recommended, with these notes:
- A. One QRhi compute pass per compute entry (point 4), N0.7's proven form: every hazard crosses a pass boundary
  QRhi barriers; no promotion rule, no write-after-read gap. The alternative (one QRhi pass per run with every buffer
  written anywhere in the run declared load-store in all its dispatches, which keeps it in QRhi's written set, and a
  split wherever a texture would be both sampled and image-accessed) is measured only if the per-pass cost shows on
  OpenGL.
- B. Content scope (D14 B, D15 A); a device cache would need a cross-mode key.
- C. The core's copy and clear kernels (clear a word range; copy a word range between two buffers), used only at
  allocation edges, never per frame. A resized buffer keeps its prefix (the drift's relayout and capacity growth keep
  their history, as Python's do); restarting a family's state at every resize (a visible jump at a Settings edge) is
  rejected. A buffer is zeroed at creation by the clear kernel.
- D. Access declared per binding and checked against the reflection (`QShaderDescription`'s storage block and image
  qualifiers where 6.12's `qsb` records them; else the declaration alone). Whether `qsb` records them for every target
  is a harness box.
- E. A per-entry trigger (`frame`, or a record `u32` field) and the `fresh` member, so a re-recorded frame never
  integrates the drift twice; the harness proves that a fade or settings re-record does not dispatch. An `inputs`
  trigger has no consumer and is not built.
- F. No indirect dispatch: QRhi 6.12 lacks it and no consumer needs it (point 5).
- G. D4's pair self-check is the one named readback exception: once, at its warm-up edge, never waited on, its
  result logged, through `readBackBuffer` with the completion read at a later frame. On OpenGL QRhi reads it
  synchronously when the batch runs: that stall belongs to the lifecycle, not to steady state. Removing the check
  would lose D4's guard against a compiler that drops `precise`. As built (N5.6 box 3, ABI 42): a compute trigger
  `"once"` (the entry's first record with its storage, or a new program changing it) and the entry's
  `"readback"` (a buffer it writes, one check a program, at most 4096 bytes), read in the batch that ends its
  compute pass, taken at a later record and reported once (the content's state `"check"`, one log line;
  `check_readbacks`, `check_readback_bytes`, `check_reports`). Built proof (`eb_core_check.py --rounds readback`,
  both backends): D4's kernel read once (2,048 bytes) at the second record, exact, flat over 300 more records,
  the harness readback unused; the kernel without its error terms reported inexact. The judgement stays Python's.
- H. QRhi's barriers on OpenGL (point 6), judged by GPU time against Python's; no raw `glMemoryBarrier` of the core's.
- I. A content made again creates its storage zeroed, dispatches with `fresh`, and tells the owner once
  (`NativeMode.on_state_lost`, as N3.8's `on_textures_lost`). A display move keeping the history is N3.9's. As built
  (N3.9, ABI 58, 7 Dec): the copy goes through host memory inside the core, not the job thread. QRhi has no copy between
  two devices, and the job thread's QRhi would add a device and a copy for nothing. The source's content captures its
  storage buffers at the record after `composite_mode_storage_capture` (a buffers-only readback in its own slot, never
  the harness readback's). It is asked as the move's fade-out begins, while the source still draws. The fullscreen moves
  and the small card's arrow swaps run that fade-through. The arrow swaps hopped at full opacity until 7 Dec, with no
  fade-out to capture in, so they lost the drift. A drag across the seam captures nothing, by decision (plan 01's "other
  paths": the capture's frame cost while the card is visible, and a capture the core cannot drop after a drag that turns
  back). Vulkan completes it at a later frame, never waited on; OpenGL reads it when its batch runs, a stall at this
  lifecycle edge, as G's check. At the hop, `composite_mode_storage_carry` hands the landed capture to the target's
  composite as a seed. The core keeps a seed on a composite's mode source, which its first program or bind makes, so the
  route carries in the same GUI-thread call that applies the target's pending bind (program, bind, carry), before the
  record that dispatches; carried at the adopt instead, a target that had never drawn the mode refused it and a first
  move restarted the drift (found by the built proof). The bytes stay in the core's implicitly shared arrays, so Python
  copies nothing (11,681,760 bytes, ten buffers, for Extruded Bubble at its canonical maximum). The target's next
  storage sync whose program declares a buffer of the seed uploads each buffer of the same name and size whole before
  any pass, and drops the edge's zeroing of it. Its compute entries over seeded buffers alone are marked as having
  dispatched over them, so they are not fresh, and no lost edge is sent. The drift's header names the step it last
  applied, so the target's next dispatch applies the window's steps after it, as the source would have; a gap past the
  window restarts it there, as any render gap does. A seed the target did not bind for (a refused hop, another
  activation) is withdrawn at the route's next bind. Storage images are not carried (made zeroed: Waveform's fog), as
  the operator scoped it. Built proof (`storage_carry_check.py`, 7 Dec, both backends, Vulkan under validation, clean):
  Extruded Bubble's first 404 drawn inputs of human_heavy1 (tier 1 fixture, 4x), two hidden hosts, the capture asked at
  input 200 and the move at 220. Every storage buffer at the end byte-equal to the run that never moved; the frames from
  the move byte-equal on Vulkan, and on OpenGL three frames one level off in one or two pixels (its multisampled
  run-to-run noise). Control: without the carry the drift restarts (four state buffers differ, every frame after the
  move, up to 244 levels). The capture landed at the record that served it (no hold) and cost that record of the source
  4 to 7 ms (12.6 against 8.3 ms on Vulkan, 13.5 against 6.1 ms on OpenGL); the seed adds nothing measurable to the
  target's first frame, which builds its renderer (65 to 160 ms, seeded or not). Evidence:
  `.artifacts/evidence/native_core/n3_9/`.
- J. Group counts: a number, a name (record or settings), or `"over"` a resource (point 1).
- K. Not built here; compute runs in the frame (D9 point 2c). A job's output handed to Qt's QRhi is a texture:
  `QRhiBuffer` has no `createFrom` in 6.12 (D15 point 2).
- L. Storage images are in scope, 2D and 3D, with `sampler3D` admitted for a draw reading one: Waveform's five passes
  are all image passes. Whether QRhi makes 3D storage views correctly on both backends is a harness box. The fog volume
  itself stays N4.f1's.

**Proof** (the plan's N3.3 harness box): rules (a) and (b) on results read back in the harness only, exact for
integers and copies, float differences reported with their ULP distance for the lead to judge; dispatches only on a
trigger, none at rest; barriers under Vulkan synchronisation validation over consecutive records with no readback
between them, with two negative controls (a written binding declared read must report read-after-write; a
write-after-read pair recorded in one QRhi pass must report write-after-read); OpenGL proved by values; copy and
clear; retirement to zero; cost at 2560x1440 and 4K against the Python path, by absolute times on a quiet GPU with
`nvidia-smi` and the display state recorded, the cost round also once under the layer.

**As built (N3.3, ABI 19; proved on the merged head 686ae09c, 15 Nov 2026).** `native/core/src/compute_passes.*` holds
the storage declarations and their parse, `ModeStorage` (the content's buffers and images, made, kept, made again,
released), the clear and copy kernels (`shaders/storage_clear.comp`, `storage_copy.comp`), the device's compute facts,
the counts and the harness controls and readback; `mode_content.*` holds the compute entry in the pass model, its
checks, the trigger decision (`decideDispatches`), the recording (`recordCompute`, one QRhi compute pass an entry) and
the draws reading storage. The Python face is `rendering/native/mode.py` (`StorageBuffer`, `StorageImage`,
`ComputeBinding`, `ComputePass`, `NativeMode.image_size`, `on_state_lost`; `read_storage` and `storage_data` are the
harness's), and `tools/regen_qrc.py` bakes a mode's `.comp` as it bakes its fragments. Beyond the points above:
- *Access against the reflection (D, settled on the GPU).* `qsb` records `readonly` and `writeonly` for storage blocks
  (`qualifierFlags` 1 and 2) and images (`imageFlags` likewise), unqualified 0, and reflects a declared block the
  shader never uses, so the check runs on every pack. Refused with the reason, on both backends: a readonly block
  declared write, a writeonly block declared read, a read-and-written block declared read, a writeonly image declared
  read, an image of another format or dimension than its storage image, a block the program binds to nothing. Qt
  6.12.0's `qsb -d` prints an rgba16f image as "rgba16" (its dump's name table); the reflected enum is right.
- *3D storage images (L, settled on the GPU).* QRhi makes 3D load-store images and their `sampler3D` views correctly on
  both backends: the fog scene's 3D RGBA16F and R16F images, written over their slices and integrated along z, read
  back per slice equal the Python seam's (rule (a)) and each other (rule (b)) exactly. Every storage image is made with
  `UsedAsTransferSource` beside `UsedWithLoadStore`, which only the harness's readback needs (Vulkan validates the
  copy's source usage).
- *N3.2's narrowed rules hold for storage (the lead, after checkpoint audit 4).* A storage buffer a compute entry
  writes is one `Static` buffer. Every count a draw reads from storage is checked when the pass is drawn: instances
  from a storage buffer within its bytes over its stride, an indirect draw count within its bytes over 16 (a count
  past either refuses that pass's draw, with its reason made at the edge only); a dispatch's groups past the device's
  limit a dimension are not dispatched, the reason likewise made once. *The commands a compute entry writes for
  `drawIndirect` are the mode's own trusted shader output (the lead, 15 Nov):* the core cannot read them without a
  readback, does not check their vertex and instance counts or force their `firstInstance`, and adds no GPU-side guard.
- *A resize's replaced buffer goes a record later.* QRhi's OpenGL backend runs a frame's commands at its end and its
  Vulkan backend writes a pass's barriers for its tracked buffers at the next pass, so the buffer a prefix copy reads
  is released at the next record's storage sync, never inside the record that recorded the copy (found by the first
  run: OpenGL lost the prefix, Vulkan barriered a null handle).
- *Triggers and `fresh` (E).* Over 20 records the frame trigger dispatched 20 times; 15 re-records of one frame (a fade
  step, a settings and a card change) dispatched nothing and counted 15 skips; the drift-shaped state, stepped 100
  times through a record field, equals the CPU reference; the `trigger_every_record` control integrates twice
  (dispatches 400, state wrong). A content made again finds its storage zeroed, dispatches with `fresh` 1 and tells
  the owner once (`on_state_lost` with the buffer names).
- *Copy and clear (C).* A resize from 256 to 512 rows ran two copies and two clears and kept the prefix exactly; a
  buffer is zeroed by the clear kernel at creation, an image by one zero upload.
- *The proof* (`native/core/python/compute_pass_check.py`, every round PASS on both backends, N33 VERDICT PASS, evidence
  `native_core/n3_3/20261115_20261115_n33_built`): rules (a) and (b) exact on every resource and pixel of the field,
  chain, volume and population scenes (the indirect population equal to the direct one); the write-after-read pair
  clean across two passes; nothing at rest; a steady minute with no object created (OpenGL 29,970 state records,
  59,940 dispatches; Vulkan 16,310 and 32,620; the population and volume scenes likewise); retirement to zero after a
  destroy, a program without storage and a destroy mid-resize, the skipped-release control counted and then released.
  Barriers: consecutive records with no readback between them clean under synchronisation validation with the layer's
  shader-access checks on (`syncval_shader_accesses_heuristic`, off by default in the layer, enabled for the harness
  through `VK_EXT_layer_settings`: without it the controls report nothing), and both controls seen to fail: a written
  binding declared read reports `SYNC-HAZARD-READ-AFTER-WRITE` (20 errors), the write-after-read pair in one QRhi pass
  `SYNC-HAZARD-WRITE-AFTER-READ` (10). The only other messages are Qt 6.12.0's recorded texture-create defect (A,
  `vk_validation.py`). This settles research Q7's open pairing: a buffer a draw reads, written by the next record's
  compute pass, is barriered correctly.
- *Cost* (`--rounds cost`, once, under the layer, evidence `native_core/n3_3/20261115_n33_cost`; the GPU was not
  quiet: an SRPSS process the agent did not start held the RTX 4090 at 47 to 57 % before and 48 % after, P5, driver
  617.42, one display active). GPU time of the content's whole record (its compute passes, its draws and the surface
  pass), median of 240 frames, 2560x1440 then 4K: Vulkan field 0.035 and 0.071 ms, chain 0.038 and 0.073, the fog
  volume (128x72x32) 0.041 and 0.083, the drift-shaped state (216,000 rows) 0.129 and 0.155, the population (262,144)
  0.112 and 0.128; OpenGL field 0.064 and 0.128, chain 0.066 and 0.131, volume 0.076 and 0.136, state 0.148 and 0.155,
  population 0.157 and 0.211. The render thread's record 0.008 to 0.015 ms on both. The Python seam's own dispatches
  on the same loads (GL `TIME_ELAPSED`, dispatches only): field 0.005, chain 0.007, volume 0.015, population 0.013 ms.
  The whole record less N3.2's floor for a record of that size (Vulkan 0.025 to 0.031 ms, OpenGL 0.055 to 0.065 ms at
  2560x1440) leaves the compute within a few microseconds of the Python seam's on the field, chain and volume, so
  choice H stands (QRhi's class-wide OpenGL barriers cost nothing visible) and choice A's alternative is not measured.
  The population's and the state's figures include their draws of 262,144 members and 216,000 rows, which the
  reference does not time. A quiet-GPU run without the layer was not possible here and is the Watchlist's.
- *Regressions on 686ae09c:* generic_mode_check, scene_target_check (rules (a) and (b) exact), mesh_buffer_check
  (parity, forms, used, rest, steady, retire), fullscreen_pass_check, background_layer_check, backdrop_pyramid_check,
  transition_route_check and devcurve_check all PASS with validation (their cost rounds not rerun: the GPU was busy).
  devcurve_check's block round first failed on `u_target_px` alone, a harness defect from main's N1.4 merge (bad5e2a53),
  not N3.3: fragPixel's target is the window's on the Python route and the core's own target on the native one, so
  the round now expects the card's target size there, as `tests/test_native_devcurve.py` does, and passes.

**As built after checkpoint audit 5 (15 Nov; the closed report is in git history,
`git show 66e64a363:Docs/Future_Work/Checkpoint_Audits_Nov15.md`, "Checkpoint audit 5"; ABI 19 unchanged, no entry or
state key added).**
- *M1, a program without storage.* `ModeStorage::empty()` now counts the buffers awaiting their delayed release and the
  kernels, so the content still syncs while any is held: the first record under a program without storage moves the
  last program's buffers to the retiring list, and the next record's sync releases them and the kernels (a resize's
  release, never inside the record that last used them). `holds()` (declared resources) is what the lost edge reads.
  The retire round's program-without-storage case now also runs after the population (five buffers), not only after
  the field (one image). A content that records nothing more keeps them until its next record or its release.
- *M2, `fresh` per entry (point 7 as written).* Each buffer and image carries the serial it was made zeroed at (a
  resize's prefix copy keeps its source's); an entry is fresh when the largest serial over its own storage bindings
  changed since its last dispatch, or at its first. A new program keeps the track (dispatches, last trigger, serial) of
  each entry it declares again by name; an entry whose pack, bindings or trigger changed is due at the next record, not
  fresh. So the same program sent again, or an image no entry of the state binds made again, restarts nothing: the
  trigger round's kept-history checks ([7, 7, 6, 6] after the program again, [8, 8, 7, 7] after the image). The
  content made again still dispatches fresh (its tracks go with it).
- *M3, one resource bound twice with two accesses* in one compute entry is refused at admission with the reason
  (QRhi's tracker keeps one access a resource a pass). The facts round's `one_buffer_bound_read_and_write` case. The
  draw-side form (one render pass reading a storage buffer two ways) is the plan's box.
- *M4, the three harness boxes.* (1) D4's pair-check kernel, the product's `PROGRAMS[2]` verbatim with `precise`, is a
  parity scene (`pair_check`): its cases from a storage stream, its results judged as `DriftSolver.check` judges them
  on each API, and under rule (b) with the other scenes; its control (`pair_check_broken`, the two error terms a
  compiler that drops `precise` may lose, zeroed) must not be exact. (2) Write-after-read's ping-pong form
  (`war_pingpong`: ping reads A and writes B, pong reads B and writes A) in the war round by value and clean in the
  barriers phase; its control records the written bindings as reads (phase "n33 control pingpong write_as_read":
  `SYNC-HAZARD-WRITE-AFTER-READ`, with read-after-write and write-after-write). The ping-pong in one QRhi pass is a fact
  phase, not a control, and is clean under the layer: QRhi's in-pass read-after-write barrier on B is a
  compute-to-compute execution dependency, which orders A's write after its read too. Both run in a Vulkan child of
  their own: the layer reports one message id at most 10 times an instance (its duplicate message limit), so after the
  single-pass control has used `SYNC-HAZARD-WRITE-AFTER-READ`'s ten, a later phase of the same process reports none.
  The first run, with them in the barriers round, showed exactly that. A clean phase is therefore a hazard proof only
  before any control of its process: "n33 barriers" is; the cost round, which follows the controls in the default
  order, is not. (3) *OpenGL's
  barrier calls are not counted, and cannot be without large new work:* QRhi issues `glMemoryBarrier` inside its GL
  backend through the function pointers `QOpenGLExtraFunctions` resolved at its creation, records nothing countable
  (no statistic, no debug-output message for a barrier), and the core may not hook them (a native route beside QRhi,
  handbook section 8) nor run an external API tracer here. By Qt's rules (point 3) one pass per entry gives one
  barrier per written resource at the next pass boundary, which is Python's one per dispatch for these scenes. Choice
  H already judges OpenGL by GPU time (the cost round), which stays the criterion.
- *Lows fixed.* L1: a record whose declarations are all kept returns from the storage sync before any list is built,
  and the left-behind control's mutex is taken only while it left anything. L3: an image's format is asked only when
  the image is made, from the Vulkan facts the core read at device creation (the format's `STORAGE_IMAGE` feature, and
  `shaderStorageImageExtendedFormats` for R16F) on a device the core made, QRhi's answer elsewhere; a compute pack's
  reflected local size is checked against `MaxThreadGroupX/Y/Z` and `MaxThreadsPerThreadGroup` at the build. Point 6's
  "read once at device creation" holds for the formats; `QRhi::Compute` is still asked at each build and at the
  kernels' creation, both edges, never per record. L4: a storage image is at most 256 MiB (`kMaxStorageImageBytes`, a
  buffer's bound), refused with the reason at the declaration and at a size edge. L5: Exception G's wording now matches
  choice G (once per solver, the warm-up edge defined, the bytes and what the result may do bounded). The other lows
  are the plan's boxes (N3.3 leftovers).


## D17. Transparency and post-processing as shared stages (N3.4, decided 15 Nov 2026; proposed by the High agent, choices A to I answered by the lead)

**Operator direction, 16 Nov 2026:** the unresolved OpenGL defocus performance investigation is a non-blocking
follow-up for another agent. R-232 retains detailed statistics, failed avenues, evidence and unresolved hypotheses.
Earlier performance-gate wording in historical receipts does not hold consumers; each consumer still proves its
own parity, lifecycle and measured cost. No unproved barrier/tracking workaround is admitted by this change.

*The draft of 15 Nov became this decision: the lead accepted A to I as recommended, with the notes folded in (the list
at the end). It builds on the lead's decided designs in the plan's N3.4 box (per-attachment blending with
`independentBlend`, coverage stored inverted, the blendable-format check, the depth prime, one texture per bloom
level), on D14 to D16 as built (ABI 19), and on `Native_Core_QRhi_Research_N3.md` sections 3, 8 and 9. The plan's N3.4
box carries the steps.*

**What the consumers do today (read at 0b63e9a3e).**
- *Extruded Bubble* (`rendering/quick/visualizer/implementations/extruded_bubble.py`): one overlay scope with bloom,
  a depth texture, transparency and HDR at exposure 1 (`:684-685`; bloom 0.55, `:87`; samples from the tier, `:131-133`;
  the warm-up `:494-499`, its programs `:430-435`). Inside it: the backdrop and the specks under `emission_writes`
  (specks added, ONE, ONE on colour, ZERO, ONE on alpha, no depth write, `:696-713`); the capture (`:714`); the shells,
  clusters, beads and trails under `transparent_writes` (`:717-746`), their fragments writing `sceneTransparent` and an
  emission at location 2 (`rendering/gl_programs/extruded_bubble_program.py:1110`, `:1257`, `:1898`); then the near
  layer (`DefocusLayer`, `:400`): near shells and clusters drawn sharp with `sceneDefocusWrite`
  (`extruded_bubble_program.py:1091,1102,1240,1249`; the circle from `sceneDefocusRadius`, `:690`) and composited onto
  the scene at `_near_spread` (`:751-764`). Leaving the scope resolves the emission, blurs it and tone maps the overlay.
- *The scene target's OIT* (`rendering/quick/scene3d/target.py`): `SCENE_OIT_GLSL` (`:175-188`: McGuire and Bavoil's
  weight on view depth, capped so a layer's weighted light stays at most 2048 in half float; revealage written as
  alpha); the attachments, accumulation RGBA16F and revealage R16F at the scene's samples in a framebuffer of their
  own that shares the scene's depth and, with bloom, its emission at location 2 (`:1229-1246`); `transparent_writes`
  clears accumulation 0 and revealage 1 at each entry (`:712-713`), blends accumulation ONE, ONE, revealage ZERO,
  ONE_MINUS_SRC_COLOR, emission ONE, ONE, depth tested and not written (`:714-722`); the resolve
  (`_OIT_RESOLVE_FRAGMENT` `:191-203`, and per sample `_OIT_RESOLVE_SAMPLES_FRAGMENT` `:204-217`, run once per sample
  through `gl_SampleID`) composites the weighted average over colour 0 only, premultiplied (colour ONE,
  ONE_MINUS_SRC_ALPHA; alpha ONE for an overlay, whose alpha is coverage, else ZERO), discarding below 1/1024
  coverage (`:765-809`).
- *Bloom and the HDR resolve*: `post.py` `BloomChain` (`:84-190`): four RGBA16F textures, one a level, each half the
  last from the scene's allocation (`:145-166`), a 13-tap downsample whose first pass keeps only the emitted light
  (colour scaled to alpha's brightness, `:46-65`), and a 3x3 tent upsample added onto the next larger level (`:67-81`,
  `:124-132` under `passes.py:11-23`'s blend: colour ONE, ONE; alpha ZERO, ONE); the glow is level 0, half size, read
  linearly. `SceneTarget.end` (`:931-1007`) runs it from the resolved scene (opaque scenes: emitted brightness in alpha)
  or from the emission resolve (overlays, `:1109-1123`), then composites: the overlay with glow (`_OVERLAY_BLOOM_GLSL`
  `:222-243`; premultiplied under ONE, ONE_MINUS_SRC_ALPHA, `:1084-1086`), with HDR the ACES fit on straight colour at
  the exposure (`:224-236`, `:1064-1065`, `:1072`) and an integer-hash dither where glow was added (`:240`); the plain
  overlay (`:281-299`); the opaque composite with glow (`:142-153`). The HDR intermediate is the RGBA16F colour
  (`:1190`), its capture and its resolve. Consumers: Extruded Bubble (above); Waveform Ribbon
  (`rendering/quick/scene3d/waveform.py:382-383`: overlay, bloom unless flat, transparency, HDR at the recipe's
  exposure; 4 samples fixed, `:34`; emission under `emission_writes` `:391-398` and `:402-425`, its light, sparks and
  strays added; the ribbon body under `transparent_writes` with `restore=False`, `:400-401`, `:42`, its fragment
  `rendering/gl_programs/ribbon.py:765-770`); the Oscilloscope
  (`rendering/quick/visualizer/implementations/oscilloscope.py`: one sample fixed, `:52`; bloom only when its glow
  setting is above 0, `:120`, with a strength that changes every frame, `:161`; MAX blends on colour and emission,
  `:171-173`, `:213-217`); later Neon Lake (`shockwave_grid.py:413`, with shafts, N4.k) and the opaque-scene transitions
  (`exploding_tiles.py:113`).
- *The defocus layer* (`rendering/quick/scene3d/defocus.py`): `SCENE_DEFOCUS_GLSL` (`:44-51`: premultiplied colour at
  location 0, the alpha-weighted circle at location 1); two full mip chains of RGBA16F at the card's exact size,
  reallocated at every size (`:250-297`); `begin` clears both to 0 and blends premultiplied over on colour and MAX on
  the circle (`:322-350`); `composite` (`:366-431`): `glGenerateTextureMipmap` on both (`:386-387`), a clip pass of the
  read level into a texture of that level's size (`:393-402`, `:433-448`; the level from the radius, `:316-320`), the
  gather over the bound target, premultiplied over (64 taps reading levels through `textureLod` plus 32 fine taps,
  `:82-135`, `:405-411`), and the highlight sprites, one instanced quad per texel of the read level, added on colour
  (`:163-212`, `:412-418`).
- *N1.8's per-sample reads* (the plan's N1.8, D5.6 rows 7 and 15): the composites' shader average `_RESOLVE_GLSL`
  (`target.py:114-121`, used by `:156-161`, `:251-256`, `:294-299`, the resolve `:348-353` and the emission resolve
  `:1114`); the per-sample OIT composite (`:204-217`); the shafts' source (`shafts.py:54`, N4.k); the capture's nearest
  depth (`target.py:326-343`, settled by D14 point 10).

**What the core has already.** Per-attachment write masks and blends with a pass's outputs, refused without
`QRhi::PerRenderTargetBlending` (`mode_content.cpp:5066-5074`); full blend declarations with MAX and MIN (D15
point 1); per-attachment clear values written by the target's clearing draw (`TargetAttachment::clear`,
`shaders/scene_clear{1..4}.frag`, rule B); RGBA16F and R16F targets; rule C primes for colour and depth
(`primeForLoad`, `primeDepthForLoad`); `texelFetch` on a `sampler2DMS` read on both backends (D14 point 10, means
(a)); a device that enables every feature the physical device reports (`vulkan_context.cpp:699-729`) with its facts
read once (`:770-808`).

**The decision.**
1. *Stages are data in a program* (D12's rule; D13, D14 and D16's shape), each absent unless declared: a program
   without it holds no object of it, records nothing of it and draws the same picture bit for bit. A mode turns a stage
   on or off by its program, which Python chooses at the Settings edge (the Oscilloscope's and Neon Lake's glow at 0,
   Waveform's flat view), never per record (choice E). As built (N5.6 box 5, ABI 42): a pass's `"when"` (a record
   u32) skips it at a record where the field is 0: a draw pass draws nothing in its run, a defocus step makes none of
   its passes; never on a compute entry, capture, cube face, prefilter, bloom or environment step (what those make
   is read later). Built proof (`eb_core_check.py --rounds skip`, both backends): the near layer and its defocus
   step under `"when"` at 0 leave the frame equal to the program without them, with no defocus record; the
   program-only form still draws at 0. The zero-shell GPU time against Python's is not measured yet.
2. *Transparency.* A target declared `"transparency": {"of": <scene target>, "borrow": [<attachment>, ...]}` owns two
   attachments, accumulation RGBA16F and coverage R16F, and borrows the owner's depth and the named attachments: the
   same textures, at the owner's allocation and samples, in a render target of its own (D14 point 9 left room for it).
   Its layout is accumulation (location 0), coverage (1), then the borrowed attachments in order, so EB's and
   Waveform's transparent fragments keep their emission at location 2. Its passes are the mode's ordinary passes (N3.2's
   own vertex stage, storage, instancing); the core fixes their blends on its two attachments (accumulation ONE, ONE on
   colour and alpha; coverage ONE, ONE_MINUS_SRC_COLOR), takes a borrowed attachment's blend from the pass (EB's
   emission: additive), and refuses a depth write. The mode's `sceneTransparent` is unchanged: it writes alpha into the
   coverage channel; only the blend and the resolve's read change (the lead's inverted coverage: c' = a + c(1 - a), so
   1 - c is the textbook revealage). Its clearing draw writes its own two attachments only (borrowed masked, depth
   neither tested nor written; choice B). Its run loads the borrowed depth through `primeDepthForLoad` and the
   borrowed colour through `primeForLoad`. A resolve step on the owner (`{"name", "transparency_resolve": <target>,
   "alpha": "coverage" | "keep"}`) composites it onto the owner's colour 0, the owner's other attachments masked: the
   core's shader, `target.py`'s resolve with `coverage = texelFetch(...).r` in place of `1 - revealage`, per sample when
   multisampled (choice C). Why not attachments of the scene target itself: the resolve samples them while drawing into
   the owner, and QRhi refuses a texture used two ways in one pass (research section 9). A borrowed attachment that a
   later pass samples is resolved by the owner's run that follows (the resolve step is always one), so the borrower
   sets no resolve texture; the program's check refuses a transparency target whose run is not followed by its resolve
   step before anything samples the owner.
3. *The gate and the fallback.* The stage is admitted where the per-attachment blend is real and the formats blend.
   Vulkan: the physical device's `independentBlend` (the core's device enables it when reported; QRhi reports
   `PerRenderTargetBlending` true on Vulkan whatever the device, research section 8, so N3.1's check at
   `mode_content.cpp:5066-5074` reads this gate too: on a device without the feature it would admit an invalid
   pipeline today), `VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT` on RGBA16F and R16F (optimal tiling, read with the
   storage formats at `vulkan_context.cpp:791-805`), and, for the per-sample resolve, `sampleRateShading` (SPIR-V's
   `SampleRateShading` capability behind `gl_SampleID`). OpenGL: `QRhi::PerRenderTargetBlending` (GL 4.0; GL 4.6
   guarantees both formats blend; per-sample shading is GL 4.0 core). Where a fact is missing the content records the
   fallback once in its state with the reason (choice D); this machine admits the stage on both backends, so only the
   harness's controls reach the fallback.
4. *Bloom.* A stage `{"name", "bloom": {"source": "<target>.<attachment>"}}`: four
   RGBA16F textures, one a level (never levels of one texture), each `max(1, w / 2)` of the last from the source's
   allocation, so the chain follows N3.1's bucket rule through its source and is made again with the source's objects
   (pipelines kept); the 13-tap downsample (the first level's with Python's bright pass, which keeps the light alpha
   names: an opaque scene's emitted brightness, or an emission's own luminance from `sceneEmission`) and the
   3x3 tent upsample added onto the larger level (colour ONE, ONE; alpha ZERO, ONE), each level a single-level render
   target sampled whole, reading by `textureLod(…, 0.0)` (the same texels as Python's `texture()` on a one-level
   texture); no `generateMips`. A larger level loaded by an upsample is primed (rule C). The glow is `"<stage>.glow"`
   (level 0) for a sampler. The source is the attachment's resolve when multisampled (D14 point 8: Python's shader
   average becomes QRhi's average resolve). Four levels is Python's `BLOOM_LEVELS`, a constant, not a declaration.
5. *The composite step and the HDR resolve* (choice F). `{"name", "composite": <scene target>, "form": "overlay" |
   "opaque", "glow"?: <bloom stage>, "strength"?: <member>, "exposure"?: <member>}` draws the target onto the surface
   with `target.py`'s composites: the overlay (straight colour times the fade, under the surface's alpha blend), the
   overlay with glow and optional tone map (premultiplied; the ACES fit on straight colour at the exposure; the dither
   where glow was added, its integer hash exact on every backend, R-94), and the opaque composite with glow. The scene
   is read through its resolve (N1.8's first use answered by D14 point 8). Strength and exposure are members filled by
   the record or the settings (the Oscilloscope's strength is per frame); the fade is the core member. The surface holds
   premultiplied colour (`composite.frag`). Oriented composites are N3.7's; the shafts' term joins at N4.k.
6. *Defocus.* A target declared `"mips": true`, surface-sized (colour RGBA16F premultiplied, circle RGBA16F, both
   cleared 0) and drawn by the mode's near passes with premultiplied-over on colour and MAX on the circle (D15's full
   blends), and a step `{"name", "defocus": <near target>, "onto": <scene target>, "radius": <member>, "level":
   <member>, "highlight"?: <member>}`: after the near target's run, `generateMips` on both textures (choice G); the clip
   pass into a texture the stage owns at the read level's size; the gather onto the scene target (premultiplied over);
   the highlight sprites (one instanced quad per texel of the read level, ONE, ONE on colour, ZERO, ONE on alpha),
   their count the core's from that level's size (choice I). The near target is allocated by N3.1's rule (choice H).
   Every read of a level is in a pass that renders elsewhere, so QRhi's whole-texture tracking holds.
7. *Shaders* (choice A): the stages' shaders are the core's (`native/core/shaders/`, baked by CMake as the capture's and
   the nearest resolve's are), each held equal to its Python source by a test (as `tests/test_native_backdrop.py:66`
   holds the backdrop's), with the conventions' `fragTexel` and the core's bindings. None holds a Settings value: every
   strength, exposure, radius and level is a member.
8. *Counts against resources*: borrowed attachments within the owner's (the transparency target's two plus them within
   `kMaxTargetColour`), one transparency target per owner, the resolve's target a transparency target of the step's
   target, the bloom source an attachment a target holds, the defocus level within the near target's mip count and its
   sprites within that level's texels. Every object is made at a build or an allocation step (N3.6 spaces them), none
   per record; the counts per stage join `composite_live`. `stage_pipelines` counts owned pipeline, sampler and
   shader-resource-binding wrappers, including partial builds, until released; `stage_textures` and `stage_bytes`
   separately count held stage textures and their created storage.
9. *Not built here*: the shafts (N4.k), motion blur (N4.i), the reduced-resolution layers (N4.f2), the oriented
   composites (N3.7), the warm-up schedule (N3.6). Waveform clears its colour each frame to a backdrop from its recipe
   (`waveform.py:387`), while a target's clear value is fixed in its declaration: a port decision recorded at N5.4.

**The choices as the agent put them (each answered as recommended; the lead's notes follow).**
- **A. Whose shaders.** (1) The core's, held equal to Python's text by tests; tuning a stage's filter needs a module
  build, but no Settings value lives in them (port rule (g) holds). (2) The mode's product packs, one set per mode,
  loaded at runtime. *Recommend (1):* the stages are shared (one Python source in `target.py`, `post.py`, `defocus.py`
  for every mode), and the capture and nearest resolve set the precedent.
- **B. The transparency target's clear.** The lead decided coverage stored inverted "so accumulation and coverage share
  the clear to 0 with no clearing draw". As built, rule B already clears every target by a draw that writes a value per
  attachment (`scene_clearN.frag`), so a shared value is not needed for the clear; a load-op clear would need a
  non-preserving render target, which brings back Qt's defect B (`createOffscreenRenderPass` without an external
  dependency) and is the fast clear D14 point 12 rejected, and the transparency target borrows the emission, which must
  load. (1) Rule B's clearing draw over the target's own two attachments (borrowed masked, depth untouched), both to 0,
  coverage still inverted (its half-float steps are finest near 0, where faint stacks sit; the harness's textbook
  comparison stands). (2) The decision's literal form: the transparent passes' emission into a third attachment of the
  target's own, added onto the scene's emission by the resolve step, and the whole target load-op cleared to 0; this
  needs the lead's line against D14 point 12. *Recommend (1).*
- **C. The per-sample resolve** (N1.8's second use). (1) Per sample, as Python: the core's resolve reads accumulation
  and coverage with `texelFetch` on a `sampler2DMS` at `gl_SampleID` (D14 point 10 proved the read on both backends;
  Vulkan needs `sampleRateShading`, enabled when reported). (2) Resolve first: average both, composite per pixel; it
  differs from Python at every partially covered pixel. *Recommend (1)*, with (2) only where `sampleRateShading` is
  missing, recorded once; no look question is left.
- **D. The fallback where the stage is not admitted.** (1) A transparent pass ships two packs, its OIT pack and its
  sorted pack (`SCENE_OIT_GLSL` under a define writing premultiplied colour at location 0 and the emission at 1), and
  the core draws the sorted pack into the owner with premultiplied-over, depth tested and not written, in the mode's
  own order (a mode sorts in its worker if it wants to; neither EB nor Waveform has a sorted path today). (2) Refuse the
  program on such a device. *Recommend (1)*, the lead's "falls back to its sorted path", as D15's batched pass ships its
  plain pack; the harness proves it under the gate's control.
  Both fragment packs must expose the same resource and user-input interface before device selection: full
  uniform/storage member layouts, descriptor sets, access qualifiers and resource categories. Top-level declaration
  order is irrelevant; generated uniform and explicit storage instance aliases are pack-local details. Every other
  reflected field retains Qt's deep equality. Output declarations intentionally differ
  and are validated against the owner target separately, with no sorted depth write. The admission comparator is
  shared with D15's alternate vertex packs (Qt6.12 deep member equality); it runs only when admitting a program.
  R-234 retains the sorted-pack defect and official `14be99283` proof:75 focused tests, both-backend post-stage
  gate/parity and actual forced-sorted SSBO alias draws with payload sensitivity and retirement checks. The live
  plan owns remaining cross-stage admission and N3.4 performance work.
- **E. Turning a stage off.** (1) By program only (Python picks the program at the Settings edge); within a program the
  stage records with every record. (2) Also skipped per record at strength 0, the composite then reading no glow.
  *Recommend (1)*: no consumer's strength reaches 0 within a program (the Oscilloscope's is at least 0.55 times its glow
  setting, EB's a constant, Waveform's from its recipe), and Python's overlay composite reads the glow unconditionally.
- **F. The composite into the surface.** (1) A core step with `target.py`'s composites. (2) Each mode's own last pass.
  *Recommend (1)*: those composites are shared by every 3D mode, carry the HDR resolve and the dither, and are where
  N3.7's orientation and N4.k's shafts join.
- **G. The defocus layer's mips.** (1) QRhi's `generateMips`: Python's own `glGenerateTextureMipmap`, the same call on
  QRhi's OpenGL backend; on Vulkan a linear blit, equal to the 2x2 box on even levels, and the 64 px bucket makes
  levels 1 to 6 exact halves. (2) The core's downsample into one texture per level: the gather's `textureLod` at a level
  computed in the shader becomes per-level samplers, a different shader from Python's. *Recommend (1)* for the defocus
  layer only; the lead's "never `generateMips`" stands for bloom and HDR chains, where the designed filter is not a box.
- **H. The defocus layer's allocation.** (1) N3.1's bucket rule (no reallocation per drag step; Python reallocates at
  every size, about 8 ms at 4K a step, `defocus.py:299-304`). (2) Python's exact card size. *Recommend (1)*. At a
  bucket-aligned card it equals Python's layer exactly; at an unaligned one Python's own odd levels are not a uniform
  grid (1000 px: level 4 is 62 texels of 16.13 px), so rule (a) there is judged and the difference reported, not made
  exact.
- **I. The read level's texture and the sprite count.** (1) The core derives both from the near target's allocation
  and the level (a member Python resolves from the radius at the lens or card edge, as `_read_size` does). (2) The
  below texture as an explicit-size target from Python and the count as a member. *Recommend (1)*: an explicit size is
  bucketed (D14 point 2) while the clip must draw exactly the level's texels, and a sprite count past the level reads
  past the texture (robust access is off); the core checks every count against its resource.

**The lead's answers (15 Nov 2026), folded in above.** A to I as the agent recommended, with these notes:
- B. The clearing draw stays (rule B) and coverage stays inverted. The reason is precision: half-float steps are
  finest near 0, where the coverage of faint stacks sits. The plan's decided-design text gave "no clearing draw" as the
  reason; that was wrong (the clearing draw already writes a value per attachment) and is corrected there.
- C. The resolve is per sample. `sampleRateShading` joins the device gate (point 3).
- G. QRhi's `generateMips` is admitted for the defocus layer only, because it is Python's own mip generation
  (`glGenerateTextureMipmap`). The rule "never `generateMips`" stands for bloom and HDR chains. The harness proves that
  the odd mip levels match.
- The latent N3.1 defect is fixed in N3.4's change: the per-attachment check (`mode_content.cpp:5066-5074`) reads the
  core's own device facts (`independentBlend` on Vulkan), never QRhi's always-true `PerRenderTargetBlending`, with a
  negative control that fakes a device without the feature.
- Waveform's per-frame clear colour is a port decision recorded at N5.4, not here.
- The sorted fallback's reach (the lead, 15 Nov, after the first build was started): it rescues an owner with one
  attachment, and a device that fails only the blend-format or the sample-shading part of the gate. An owner with
  several attachments written differently (Extruded Bubble's colour and emission) needs per-attachment blending for
  its own passes too (N3.1's check), so on a device without `independentBlend` the mode is not offered on that backend:
  the mode-level fallback, logged once. The harness proves the sorted fallback with a one-attachment owner.

**The lead's answers to the proof's findings (15 Nov 2026, after the build of b179301a).**
- *Python's bloom source sampler.* `SceneTarget` samples the bloom chain's source (the scene's colour or emission, or
  their resolves) at `_allocate_plain_texture`'s NEAREST and GL's default REPEAT (`target.py:1167-1173`): light wraps in
  from the opposite edge, and the 13-tap filter assumes bilinear taps. That is a defect of what ships today; the core
  samples LINEAR with CLAMP_TO_EDGE. Rule (a) is judged against Python with the source sampled LINEAR/CLAMP
  (`post_stage_check.py` `_bloom_source_as_designed`); against Python as it ships, the frames differ by up to 45 levels
  (reported, never gated). The Python fix (LINEAR, CLAMP, with a stills review) is the lead's to plan.
- *Odd mip levels.* QRhi's `generateMips` is the driver's filter on OpenGL and a linear blit on Vulkan; they agree on a
  level that halves an even-sized one and not on one made from an odd size (GL 4.6 section 8.14.4 leaves it to the
  implementation; at the 640 x 384 allocation levels 8 and 9 differ, up to 0.049 in colour and 0.40 px in circle). The
  core caps the defocus read level at two levels above the last level made only from even-sized levels (the clip's
  local mean and the sprites read level + 2): `defocusReadLevelCap`, derived from the near target's allocation; a
  deeper level is refused with its reason, the content's failure latched and noted once. A consumer that ever needs a
  deeper level gets its own downsample then. *Superseded (N5.6, 28 Nov 2026):* Extruded Bubble needs one (level 5
  below aperture ~0.54 on the 3840 x 2112 card, cap 4), and Python reads every level of its chain with the driver's
  `glGenerateTextureMipmap`, so an own downsample would differ from Python on OpenGL too. The cap is now the layer's
  chain (its last level less two); odd-built levels are each backend's own, judged by rule (b) and reported apart
  (choice G), as ABI 33's exact mipped targets.
- *The bloom prime's negative control is not observable.* With the upsample's rule C prime skipped, synchronisation
  validation (shader accesses on) reports nothing: QRhi's transition into the larger level has the load's stage
  (colour attachment output) in its second scope, and the layer does not flag the access-mask gap there (it does for
  depth, where the stages differ: early against late fragment tests). The prime stays (defect C's record), and the
  control is reported, not required.

**As built (N3.4, ABI 20; proved on the GitHub build 4c0ee9b7, 15 Nov 2026).** `native/core/src/post_stages.*` holds the
device gate (`transparencyGate`, `perTargetBlendReal`), the bloom chains, the defocus steps (`defocusReadLevelCap`), the
stage shaders' getters, the counts and the harness controls (`stage_control`); `scene_targets.*` holds the transparency
targets (`deriveTransparencyTargets`, borrowed attachments and depth, dormancy) and the mipped layer (every level read
back); `mode_content.*` holds the steps' parse and checks, the composite step as an ordinary surface pass with the
core's fragment, the fallback's sorted pipelines, and the record (`recordDefocus`, `effectiveTarget`,
`decideTransparencyGate`); `vulkan_context.cpp` reads `independent_blend`, `sample_rate_shading` and
`color_attachment_blend` once per device; the Python face is `rendering/native/mode.py` (`TransparencyTarget`,
`TransparencyResolve`, `BloomStep`, `CompositeStep`, `DefocusStep`, `ModeTarget.mips`, `ModePass.sorted_pack`). Beyond
the points above:
- *The core's shaders are Python's* (`tests/test_native_post_stages.py`, 17 GPU-free tests): the resolve with coverage
  read as stored, the 13-tap and tent filters with their taps mirrored to top-first rows, the clip, the gather (its
  sine negated), the sprites, the composites' ACES fit and integer-hash dither keyed at Python's pixel.
- *Two fixes the proof found.* The defocus run reads its layer in two shader stages (the gather's fragment, the sprites'
  vertex) and Qt 6.12.0's pass tracker keeps the earlier as the texture's last use, so the next barrier on the layer
  (a readback's transition) left the gather's reads unordered (`SYNC-HAZARD-WRITE-AFTER-READ` on `near.colour`): the
  core chains both stages' reads after that run (`targets.h` `chainShaderReads`; control `skip_read_chain`). The
  skipped-release control's objects stayed in the stages' counts after their release; they now leave the counts when
  left behind.
- *A transparent pass's first two "attachments" entries are `{}`* (the core's blends); the Python face writes them so
  and keeps a borrowed attachment's own entry.
- *The proof* (`native/core/python/post_stage_check.py` on `native/core/python/post_stages/`; every round PASS on both
  backends with synchronisation validation and its shader-access checks, clean outside the control phases; evidence
  `native_core/n3_4/20261115_n34_proof_4c0ee9b7`, `_n34_gate_barriers_4c0ee9b7`, `_n34_cost_4c0ee9b7`):
  - Rule (a), OpenGL against the Python stages under D12's pixel tolerance, the frame's mask from the reference (its
    translucent pixels and the pixels its glow, transparent layers and defocus blend into): every single-sampled case
    within one level on the mask and exact elsewhere; the transparency accumulation and every defocus mip level bit for
    bit; tiles and the one-attachment owner (admitted and as the sorted fallback) bit for bit; float textures within one
    float16 ulp (floored at 1/256) but the defocus-blended texels (5 ulps: the gather's 96 bilinear taps land at
    mirrored subtexel positions, measured 4.84) and 2 texels at 2 ulps. Multisampled cases repeat exactly (D8 point 1).
  - Rule (b), Vulkan against OpenGL: the EB, tiles and one-attachment frames exact, the Oscilloscope's within one level;
    float textures within one ulp but 36 texels at up to 3 (the backends' `sin()` on the trace's steep edge, measured
    24); the defocus mips exact at every level made from even sizes.
  - Analytic: the stored coverage against Python's revealage within 0.56 ulp; two draw orders within 1 ulp and one
    level; light up to 4.4 kept before the tone map; with no emission, no glow and no dither; the per-sample resolve
    within 0.96 ulp of Python's on 4,247 band pixels, and the first-sample control wrong on exactly those and nowhere
    else.
  - The gate: blend formats forced false falls back (one-attachment owner and EB's shape, recorded once, the
    transparency target holding nothing); sample shading forced false falls back at 4x and not at 1x; a Vulkan device
    made without `independentBlend` falls back for the one-attachment owner and refuses EB's shape by N3.1's check
    ("this Vulkan device does not enable independentBlend"); with the gate bypassed the layer reports
    `VUID-VkPipelineColorBlendStateCreateInfo-pAttachments-00605`. The read level's cap: at it drawn, past it refused.
  - Nothing recorded at rest; one setting change records each stage once; a steady minute of records creates no stage
    object; retirement to zero after a destroy, a program without stages, a switch to another program, a destroy
    mid-resize, the scene graph's invalidation and the skipped-release control.
  - Controls in their own phases: the depth prime skipped (READ_AFTER_WRITE on the transparency run's own depth load,
    attachment 3); the bloom chain as levels of one texture (layout and barrier errors); the read chain skipped
    (WRITE_AFTER_READ on `near.colour`); the device without `independentBlend` (00605); the bloom prime's not
    observable.
  - Cost (GPU time, median ms of 240 records; Vulkan under the validation layer; RTX 4090 at P8 and 9 % before the run,
    displays on, no SRPSS running; the stage is the record with it less without it), EB's shape:

    | | OpenGL 1440p 1x / 4x | OpenGL 4K 1x / 4x | Vulkan 1440p 1x / 4x | Vulkan 4K 1x / 4x | Python 4K 1x / 4x |
    |---|---|---|---|---|---|
    | transparency | 0.10 / 0.22 | 0.12 / 0.53 | 0.07 / 0.18 | 0.15 / 0.44 | noise / 0.21 |
    | bloom and glow composite | 0.06 / 0.14 | noise / 0.24 | 0.04 / 0.10 | 0.07 / 0.23 | 0.32 / 0.32 |
    | defocus | 1.54 / 1.58 | 4.95 / 3.71 | 0.97 / 0.99 | 2.10 / 2.18 | 2.98 / 2.36 |
    | whole record | 1.82 / 2.14 | 5.54 / 5.03 | 1.20 / 1.49 | 2.61 / 3.37 | 3.39 / 3.38 |

    The defocus split at 4K (variants): the near pass 0.09 ms, `generateMips` with the clip 0.16 ms (Python's two
    `glGenerateTextureMipmap` 0.11 ms; immutable and mutable storage time the same), the gather's taps and the sprites'
    vertex stage 2.04 ms on OpenGL and 1.90 on Vulkan (Python's gather 1.02 plus its sprites 0.99), and the sprites'
    raster 2.6 ms at 1x (1.2 at 4x) on OpenGL against about 0 on Vulkan, for the same sprites (53,383 texels lit on both
    backends, the frames within one level). With only the highlight's few sprites the raster costs nothing. Why native
    OpenGL rasterises them so slowly where Python on the same driver does not is not yet known (the plan's box). The
    lead's first hypothesis, a stall on a per-record instance upload that QRhi's OpenGL backend rewrites in one buffer,
    does not hold: the sprites have no instance stream (their pipeline has an empty vertex input layout; each instance
    reads its texel by `gl_InstanceIndex`), the record's only upload is the block arena, and the "few sprites" and
    "full" variants upload the same arena (they differ only in `u_defocus_highlight`) yet differ by the whole 2.6 ms.
    Its variants (a still record, a storage stream, a mesh) therefore have nothing to move. The `time_defocus_draws`
    control (OpenGL; GL timestamps before the gather, between it and the sprites, after them, read back latched; built
    at 6ba2776d) ran once, on a GPU loaded by a game the operator was playing (P0, 50 to 60 %; evidence
    `native_core/n3_4/20261115_n34_defocus_draws_loaded`, so the absolute figures are inflated about 1.5 to 3 times): at
    4K 1x the sprites' own interval was 3.14 ms with the sprites, 2.99 with the highlight's few and 3.08 with none (the
    vertex stage over 2.09 million instances, culled or not), and the gather's 3.67, 3.13 and 3.05, while the whole
    record took 10.68, 8.95 and 8.98 ms. So the record's extra time with the sprites (1.7 ms here) lies mostly outside
    the sprites' own timestamp interval (only 0.06 ms of it; 0.6 in the gather's). GL's timestamp is taken once the
    previous commands are "fully realized", so the raster itself is not the cost; where it lands is the plan box's next
    step, on a quiet GPU. **16 Nov diagnostic continuation (operator authorised available GPU activity):** ABI 21's
    unmarked split reproduced +2.5785 ms at 1x and +0.9595 ms at 4x; the draw-query run did not. Its gather/sprite
    intervals are means of 239 query results, not medians, and the high-threshold variant still submits the same
    instanced draw. ABI 22 adds a boundary-only control at the same three sites, plus the required `ExternalContent`
    declaration with one sync snapshot for flags and all marks. In `20261116_n34_boundaries_abi22`, off-before/off-after
    excess was about 2.67/2.69 ms (1x) and 1.28/1.22 ms (4x); boundary-only and query modes were about 0.01/0.02 ms.
    Every phase's pixels exactly match its corresponding off baseline; only query mode recorded queries (239, skipped
    0). Reported GPU conditions: 0% at 240 MHz before, 6% at 2775 MHz after, displays on, no SRPSS process. This
    implicates the external-command boundaries, not timestamp retrieval alone; it does not identify a driver defect or
    admit a production flush. Qt 6.12's [OpenGL
    implementation](https://github.com/qt/qtbase/blob/v6.12.0/src/gui/rhi/qrhigles2.cpp) executes queued commands in
    `beginExternal` and resets cached state and pass tracking in `endExternal`. ABI23 individual-site proof
    (`20261116_n34_individual_sites_abi23`) preserves exact pixels and measures 239 executed flushes for each isolated
    site, 0 queries. Only the gather→sprites boundary removes the excess: 1x off-before/off-after 2.2241/2.5262 ms
    versus −0.0492 ms between draws; 4x 1.2032/1.1878 versus 0.0072 ms. Before-gather and after-sprites remain slow. GPU
    18%/450 MHz before, 6%/2775 MHz after, displays on. ABI25 flag isolation (`20261116_n34_flags_abi25`) keeps exact
    pixels, actual 1x/4x, 239 defocus records, and zero flush/query counts for declaration-only and tracking-disabled
    phases; the latter scene has no compute. Neither removes the excess: declaration-only 2.2959/1.1673 ms,
    tracking-disabled 2.3040/1.2195 ms (1x/4x). Off brackets are 2.2333/2.2978 ms at 1x and 1.2094/1.2196 ms at 4x;
    between-only is 0.2181/−0.0062 ms. GPU 14%/405 MHz before, 5%/2775 MHz after, displays on. Independent High evidence
    review. Qt's boundary combines queued-command execution, cached-state reset, buffer/VAO unbinding and framebuffer
    rebinding; it does not run EndFrame's attribute-disable loop. These facts do not identify which change matters.
    Actual 1x command trace `20261116_n34_gl_trace` compares off/between/off and full/high-threshold, each with 16
    changing records, exact pixels, actual sample/counter guards and zero final live resources; High reviewed. The
    between boundary adds VAO/buffer unbinds, a memory barrier, same-FBO/draw-buffer rebind and full state replay.
    Example steady calls: off gather8274→sprite8290; boundary gather32052→barrier32057→sprite32089. Neither interval has
    glFlush/glFinish. Official apitrace14 late attach avoids its startup loader hook stripping Python DLL-search flags;
    it also disables program-binary formats. Headless replay's individual draw profiling does not reproduce the
    record-level excess, so neither capture nor replay timing is acceptance. Pinned Qt's `enqueueBindFramebuffer`
    registers attachments only while `passNeedsResourceTracking` is true; existing between-boundary and
    tracking-disabled controls therefore test barrier removal while retaining state replay. Combined-control command
    confirmation and untraced no-compute measurements follow below. No production flush or tracking exception admitted.

    **Research and causal isolation (16 Nov):** `20261116_n34_boundary_tracking_combo` proves the combined
    controls remove the inter-draw barrier while retaining the FBO rebind (34/34 tracked intervals have one;
    34/34 untracked intervals have none). Canonical and native programs are compute-free. Untraced 1x cases have
    240 settings records / 239 defocus records and timing samples, exact corresponding pixels and expected flags.
    Full-minus-high-threshold medians: off-before 2.0163 ms, tracked boundary 0.0378, untracked boundary 2.5651,
    off-after 2.3531. Completion GPU22%/870 MHz, displays on; no pre-run sample was recorded. This is diagnosis,
    not quiet-GPU admission. The flag changes tracking generally, so that result alone is not a single-call proof.
    A headless replay then omits only the 34 captured inter-draw barrier calls, retaining every other GL command.
    Existing whole-record elapsed queries (no per-draw profiling queries) give tracked excess
    0.0594→1.7940→0.3103 ms for original/omitted/restored; 15 samples/case. Independent High reviewed the
    call selection, query mapping and results. Exact invocations/exit0 receipts are recorded retrospectively in
    `trace/replay_invocations.json`. Replay query checks may wait for availability; this establishes an effect
    within replay, not native performance admission or a particular hardware failure.

    The resource graph samples near textures10/11 and blends into scene attachment3, with no shader stores or
    attachment feedback. [OpenGL4.6 §7.13.2](https://registry.khronos.org/OpenGL/specs/gl/glspec46.core.pdf#page=186)
    permits read-only data without MemoryBarrier; §2.1 orders framebuffer effects. Qt6.12's
    [pass-flag contract](https://doc.qt.io/qt-6.12/qrhicommandbuffer.html#BeginPassFlag-enum) permits the tracking
    hint only when the whole frame has no compute. No missing correctness barrier was established. This does
    not remove the separately proved Vulkan read-stage chaining requirement above.

    NVIDIA documents [concurrent vertex/pixel
    shading](https://developer.nvidia.com/content/life-triangle-nvidias-logical-pipeline) and [harmful overlap of
    workloads stressing shared cache/memory
    resources](https://developer.nvidia.com/blog/advanced-api-performance-async-compute-and-overlap/). Its [P3
    method](https://developer.nvidia.com/blog/the-peak-performance-analysis-method-for-optimizing-any-gpu-workload/)
    identifies glMemoryBarrier as an explicit pipeline-drain control and calls for throughput/cache measurements.
    Inference to test: gather's 96-tap fragments overlap the sprites' roughly8.36million vertex invocations, contending
    for SM/TEX/cache resources; the barrier may prevent that overlap. Current data does not prove contention or a driver
    defect. Python also differs in its empty VAO and real UBO updates, versus native's shared VAO and loose GL uniforms.
    First compare whole-query native/Python pairs without draw-local queries; hardware counters are optional if a
    specific ambiguity remains. Do not insert production synchronization on this inference. Nsight Graphics2026.3
    requires driver615+, so installed617.42 qualifies ([versioned release
    notes](https://archive.docs.nvidia.com/nsight-graphics/2026.3/ReleaseNotes/index.html)); 2026.4 requires620+ and is
    unsuitable for this unchanged-driver investigation. Profiler startup/injection troubleshooting is deferred: it is
    not a prerequisite. [R-232](../Historical_Bugs/R-232_Native_Defocus_Boundary_Barrier_Performance_Investigation.md)
    retains the failed approaches and the distinction between diagnostic improvement and production performance. The
    original Python draw split inserts a timestamp between gather and sprites (`python_defocus_steps`); `python_cost`
    has a whole-scope query but previously lacked the full/high-threshold pair. Those observations cannot establish an
    unperturbed Python sprite-raster cost. The highlight also changes the clipped texture consumed by gather, so
    full-minus-high-threshold is a paired-workload difference, not pure raster cost. An aligned3840×2176 native repeat
    retains the excess: off2.3542/2.2969ms, tracked boundary−0.0615ms, untracked boundary2.2456ms; exact bracket pixels,
    239 samples/records per case, actual1x and all guards PASS. This rules out the2160→2176 allocation mismatch as the
    explanation for this fixture. Evidence: `n3_4/20261116_n34_aligned_native_pair/`; GPU12%/390MHz before
    and86%/2775MHz after, so no quiet-GPU claim. The unmodified Python owner under whole-frame queries on the
    same3840×2176 fixture gives full-minus-high 0.6953/0.6339ms before/after,240 samples each,244
    begin/end/result/composite calls per case,zero draw timestamps, exact corresponding bracket hashes and visible
    full/high RGB differences. Evidence: `n3_4/20261116_n34_python_whole_pair/`; GPU30%/2595MHz before and6%/2790MHz
    after. Root viewed the frames; independent High source/evidence review agrees. This establishes a smaller paired
    difference without the old draw timestamps, not matched submission: Python blocks on query results and uses
    different UBO uploads. Native `wait_for_results` control retains the excess: off2.1883/2.5662ms, tracked
    boundary0.1024ms, untracked boundary2.2262ms. All eight cases verify enabled blocking mode,478 blocking reads and239
    results, no busy/abandoned slots, exact pixels and unchanged sample/count guards; independent High review is clear.
    Evidence `n3_4/20261116_n34_native_wait_control/`; GPU13%/330MHz before and41%/2775MHz after. Whole-pass
    blocking-read cadence alone therefore does not explain this fixture's excess. A Python populated-VAO control (owned
    four vertices, enabled float2 inputs0/1; setup outside queries, temporary borrowed name restored after each
    composite) gives0.6789/0.7024ms, retaining all four baseline image hashes and owner-function hashes. All244
    query/composite/restoration checks per case and resource release pass; independent High review is clear. Evidence
    `n3_4/20261116_n34_python_populated_vao/`; GPU5%/210MHz before and3%/2790MHz after. Populated unused inputs in this
    Python setup do not reproduce native's excess; the full native shader/VAO/submission is not reproduced. The actual
    native trace uses loose struct uniforms for gather and sprites; pinned Qt6.12's `qrhigles2.cpp` stores QRhi uniform
    buffers in CPU QByteArrays and uploads reflected fields with `glUniform`. The Python owner uses a real std140 UBO.
    This is an established submission difference, not a bad upload or performance cause ([Qt buffer
    contract](https://doc.qt.io/qt-6/qrhibuffer.html), [uniform
    reflection](https://doc.qt.io/qt-6/qshaderdescription-uniformblock.html)). A sprite-only declaration control
    preserves every shader-body byte, the original owner calls and placebo ring writes/binds. Actual buffered and loose
    modes retain all four original RGBA hashes; all cases have240 finite samples,244 whole-query/composite calls and
    zero draw-local timestamps. Full-minus-high before/after medians are0.6902/0.7363ms buffered and0.7157/0.6318ms
    loose. The alternative's four real uniform locations and values are read back, with setup in the first excluded warm
    frame. Deliberate half-size uSize fails exactly both full-case pixel checks; both high hashes and every other guard
    pass. Independent High review is clear. Evidence `n3_4/20261116_n34_uniform_submission/` retains helper/source
    hashes, shaders, research and all three receipts. GPU before/after: buffered47%/870MHz→12%/2775MHz;
    loose49%/765MHz→54%/2775MHz; negative48%/765MHz→13%/2775MHz, with SRPSS running. This is not quiet-GPU admission or
    timing equivalence. Sprite declaration/storage alone did not reproduce native's multi-ms excess in this fixture. It
    does not reproduce repeated Qt integer/sampler uploads, gather lowering, conventions or qsb-translated bodies, and
    does not establish the cause. Compare those remaining compiled-source differences before another control; no
    production synchronization or new core build is justified by this null result. Compiled-source comparison confirms
    the same gather row conditional and x value in both paths; no additional native-only branch, tap-count or discard
    defect was found. The required y mirror and sampled float32 literal expansions remain consistent. A second control
    changes only Python sprite size derivation to native's `textureSize(uColour,0)`, retaining the UBO
    declaration/data/ring and all steady calls. Uniform/query paired medians are0.7322/0.5908ms and0.6717/0.6697ms, with
    all four original image hashes,240samples,244query/composite calls and zero draw timestamps per case. Actual source
    mip0/1 and base level are checked in excluded warm-up; the deliberately wrong mip1 fails only both full-case pixel
    checks. Independent High receipt review is clear. Evidence `n3_4/20261116_n34_compiled_shader_comparison/`;
    GPU19%/420→6%/2790MHz for uniform, 0%/210→42%/2790MHz for query0. This expression alone did not reproduce native
    excess; no timing equivalence, driver diagnosis or production improvement follows. Generated gather control flow,
    varying initialization and full native compilation/submission remain unisolated before choosing the next falsifier
    (R-232). A current official `b1451eb11` paired backend check retains OpenGL's2.3204–2.3746ms full/high excess while
    Vulkan's is−0.0017–0.0024ms at aligned3840×2176/actual1x. All26 guards per API pass, including exact corresponding
    bracket pixels,240/239 records/samples, no diagnostic controls/churn, provenance and retirement. Vulkan validation
    has zero unexplained findings (ten QtA errors excused). This fixture avoids the observed excess on Vulkan; it is not
    a mechanism finding, global guarantee or production-gate closure. R-232 owns detailed timing, endpoint GPU
    conditions, pixel differences and limits; evidence `n3_4/20261116_backend_scope_b1451eb11/`.
  - The render thread's record (`stage_record_ns`, the whole record of a program with stages): on OpenGL 19 to 20 us
    for EB's shape at every size and count (6.7 to 9.5 us with no stage), 33 us mean over the steady minute at 4x; on
    Vulkan 1.1 to 1.4 ms, which is the validation layer's own CPU work (22 us with no stage under the same layer); the
    harness fails closed without the layer, so no layer-free Vulkan figure is recorded.

## D1, D2, D3 and the transport rule

*Decided by the lead, 12 Nov 2026 (answers in "Lead decisions on the N0 drafts"). The drafts, with every "today"
claim read at `7ac980d7`, are in the History file ("D1, D2, D3 and the transport rule"). D9's job thread uses D1's
barrier.*

### What exists today (the ground the three contracts stand on)

The inventory (file:line, read at `7ac980d7`) moved to the History file. The facts the contracts stand on: the frame
stream is one `PacketMailbox` per Visualizer session over the frame packet ABI (a 64-byte header, three slots, a
seqlock per slot, `consumed_sequence` written by the reader); the main process owns, closes and unlinks the mapping
and the worker attaches by name; the only reader was Python on the GUI thread and the render thread receives an
immutable snapshot; three readers of different strength call the mailbox (consuming take, peek, held frame); the
retained-frame drop edge exists once, in Python (R-184); slot identity is in the slot under the seqlock, so a head
read needs no payload, and `payload_schema` was written and read by nobody.

### D1. The native reader against the GUI thread closing the mapping (proposed; decided by the lead 12 Nov)

The hazard: the render thread reads slots through a raw pointer while the GUI thread closes, remaps, retires or
replaces the mapping; Python's `BufferError` guard does not exist for a C++ pointer.

1. **The core maps its own view by name** (`OpenFileMapping`/`MapViewOfFile`; `shm_open`/`mmap` on POSIX), validates
   magic, ABI and shape exactly as `_validate` does, and owns that view until its release edge. The name is plain
   data the activation carries (`mapping_name`). A mapped view keeps the section alive after the owner closes or
   unlinks the name, so the owner's close never unmaps memory being copied. A name that no longer opens means the
   stream is retired, never an error loop. The bounded GUI wait is rejected (it can deadlock against Qt's
   synchronisation of the two threads).
2. **The reader has three states, changed by one atomic: `open`, `retiring`, `retired`.** The GUI side's retire edge
   (the edge of `link.retire()`, which never waits) sets `retiring` and schedules the reader's release on the render
   thread (`QQuickWindow::scheduleRenderJob`, or `sceneGraphInvalidated` at window destruction). The render thread, at
   its next frame edge or job, finishes or abandons any copy, unmaps its view and any held frame, and stores
   `retired`. A frame never starts a copy once `retiring` is set. The GUI never waits for `retired`.
3. **A remap is a new stream, not a new pointer.** `commit_capacity` and worker replacement hand the core a new
   `(mapping name, engine generation, activation)` key; the core opens and validates the new view, then retires the
   old one. Frames of the old stream are not presented after the new stream's first frame is accepted.

D9's job thread holds a generation counter on the reader state (never a pointer into the mapping); a retire request
marks the stream's jobs abandoned; the job thread checks the stream state before it publishes; the device is not
destroyed until the render-thread retire job and the job thread have both reached their quiescent point (a join in
the device's destruction, never in the GUI thread's close).

**Liveness is per stream.** Writer-side liveness is `watch_cadence_liveness` (kept). Reader-side: the core keeps per
stream, readable by the GUI without a lock, `last_accepted_sequence`, `copies_started` and `copies_finished`;
`copies_started != copies_finished` across two observations a second apart is a reader stalled inside a copy and is
that stream's failure (the owner's existing failure edge), not a worker failure. The GUI reads the counters only on
the heartbeat edge and edges it already has: no timer, thread or poll.

**Tests that fail without it** (harness C++ test plus a Python driver, each with a negative control; the full list is
in the History file): close during a paused copy and a capacity remap (the copy completes against the pinned view,
the frame is discarded, the next stream's first frame is accepted; control: a reader borrowing Python's pointer);
resize and remap with frames in flight (no old frame after the new one's first; both views released once); retire
with the render thread parked or idle (the GUI call does not wait); worker replacement mid-publish (torn slot never
accepted); per-stream liveness (a paused reader is reported while worker heartbeats answer).

### D2. One consuming reader, a non-consuming head read, and the drop edge (proposed; decided by the lead 12 Nov)

**Rule.** Once a stream is native, the core is the only reader that consumes: only it writes `consumed_sequence` and
decodes payloads. The Python owner reads the slot head only. A stream is Python-consumed or native-consumed, chosen
at activation, never both.

- **Acknowledgement edge: the accept edge** (parity with today's `take`, decided 12 Nov; not the swap): after the
  whole frame is copied and validated (both seqlock reads, identity equal to the expected stream, schema known) and
  after the frame's protected-edge mask has been handed to the frame driver's edge handler, before the frame is
  recorded. A rejected frame (torn, wrong identity, unknown schema) is not acknowledged.
- **`read_head()`** returns, from the newest whole slot, only the 64-byte head (sequence, flags, protected-edge mask,
  runtime and engine generation, activation id, mode code, logical timestamp) under the seqlock check. It copies
  nothing, does not move `accepted` and does not write `consumed_sequence`. It serves every Python read that is not
  the consumer (`_worker_waiting_for_fresh_frame`, "anything unread").
- **The drop edge (R-184)**: every frame a native reader retains is tagged `(stream key, sequence)`. One
  `drop_retained_frame()` edge, posted from the GUI thread and applied at the core's next frame edge (a flag read, not
  a per-frame check), is raised by the same owner call sites as today (a hidden activation commit that discards the
  pending snapshot, a recovery hold's drop, display power off, retire). It clears the retained frame and keeps the
  stream bound and the geometry resident (D3). No sequence at or below the watermark is accepted again, so a head
  read or a late wake cannot resurrect a dropped frame. As built (ABI 9, audit 14 Nov low 2): the retained frame is
  always the last accepted one, so the accepted watermark is the drop's; the reader keeps no `dropped_through` of
  its own. The drop round's control is `head_resets_watermark`, which resets `accepted` and resurrects the frame.

**Tests that fail without it:** one consumer (`consumed_sequence` written only by the core; control: the owner calls
`take()`); head read non-consuming; the R-184 shape (publish, take, discard and drop in one GUI turn, card empty at the
next render; control: remove the drop call); no resurrection (drop at S, head read and replayed wake for S, S+2
presented; control: reset the watermark on a head read).

### D3. Extruded Bubble geometry once per revision (proposed; decided by the lead 12 Nov)

Today the drift families' geometry travels inside every frame and the slot is sized for the maximum, and the revision
counter (`itertools.count`) is unique inside one process only. The OpenGL solver deleted old buffers before
`_allocate` could fail and leaked old rows on a failed dispatch (fixed in the OpenGL renderer in N1, R-195).

1. **Identity.** A geometry resource is keyed by `(worker namespace, engine generation, activation id, family,
   geometry revision, capacity)`. The worker namespace is the stream's mapping token, so a replacement worker or a
   remap is a different namespace. Bare revision is never an identity.
2. **Geometry is not in the frame.** The frame carries the key of each live family and the small per-frame state
   (the step record, knot decisions, counts, controls). The bytes travel once per key in a geometry arena: a second
   mapping created and owned by the main process, two banks per family. The worker writes the back bank completely
   before it publishes a frame naming its key; the reader uploads when it first sees a key it does not hold; a bank is
   rewritten only after the core acknowledged a frame naming a different key for that family. The slot shrinks to the
   base envelope; the arena's size is part of admission.
3. **Residency and release, one rule per edge.** Per-key residency states: `requested`, `uploading`, `resident`,
   `failed`, `retiring`.
   - Geometry change (new key, same activation): the old key stays resident until the new is resident and one frame
     using it was recorded; never an empty frame between.
   - Failed swap or upload failure: the new key goes `failed` (one logged error, no per-frame retry; retry only for a
     new key), the old key stays resident and in use, and nothing is deleted before the replacement exists.
   - Capacity growth, same key: a new key, with the history rows copied from the old residency before release.
   - Mode or activation change, drop edge, retire, device loss, window destruction: all residencies of the stream are
     released on the render thread by the D1 retire job; device loss releases without reading back.
   - Counting: steady state one live key per family, transient two, after teardown zero.
4. **Oracle data stays off the wire.** The native frame schema has no array and no `source` field; the worker keeps
   `source` for `MaterialDriftReference` only. A frame built with a non-empty `source` is refused at encode.
5. **Per-frame state is separate and small:** the step record, the knot decisions and the counts.

**Tests that fail without it:** identity (two streams both publish "revision 1" with different geometry; control: key
on revision alone); once per key (upload counter; frame size independent of capacity); failed swap (allocation failure
injected, old buffers still drawn, logged once; control: delete-before-allocate); release (residency count zero after
teardown, drop, mode switch, window destruction; control: skip the retire job); oracle off the wire.

**As built (N5.6 box 2, ABI 42; built proof on the GitHub module of 6e9093f7a, 22 Nov 2026).** The reader is
`native/core/src/geometry_arena.*` (a main-process mapping by name, the layout in its header, two banks a family, each
read whole under its sequence) and `ModeStorage::syncGeometry` (`compute_passes.*`). A program declares a geometry
buffer `{"name", "geometry": {"family", "key"}}` (read only), its key the record's u32 array of 8 words (point 1's six
fields); the owner names the activation's arena with `composite_mode_geometry_arena`. Point 3 as built: a key is read
and uploaded once; the old key stays bound (also as `"<name>@previous"`, the rebase record's) until a record drew the
new one, then retires a frame later; a key the arena does not hold yet waits with the frame kept; a failed key (its
object, an invalid bank, another family's key) is logged once and never retried; every residency goes at release, at a
new arena name and when a program stops declaring it. The requested and uploading states are one record each (the read
and the upload happen in the record that first names the key). The allocation-failure injection and the
delete-before-allocate and retire-skipped controls are source predicates (`tests/test_native_eb_port_core.py`); the
built proof (`native/core/python/eb_core_check.py --rounds
geometry`, both backends, validation clean; evidence under `.artifacts/evidence/native_core/n5_6/`) drives a harness writer of the
layout: one upload for fifty records, the same revision under another namespace drawing its own bytes, the swap's
previous binding, a capacity growth as a new key, an invalid bank failed once with the old drawn, zero residencies after
a mode switch and after teardown. Point 2's worker writer, the slot shrink and the drifted run against
`MaterialDriftReference` are the port's. A field only the core reads (a geometry key, a pass's `"when"`) is the
program's read (`ModeProgram::coreReads`; the 6e9093f7a module refused it as unknown, fixed after that build).

**As built (N5.6 "Native record and route", ABI 46; written, not yet built).** Point 2's writer and owner are
`core/visualizer_engine/geometry_arena.py`. The main process owns the mapping (`GeometryArenaOwner`, created by
`engine_worker_link.configure` when the activation has a live drift family (`frame_capacity.geometry_bank_bytes`),
registered under the session's label namespace in `extruded_bubble_native_schema.open_stream_arena`, unlinked at the
link's close) and hands its name to the worker in the configure payload (`geometry_arena`). The worker's
`GeometryArenaWriter` stamps a fresh key namespace into header bytes 32..39 (the C++ reader ignores them), so a
replacement worker never matches a dead writer's key. It writes from inside `PacketMailbox.publish`, before the slot:
odd sequence, payload and key, even sequence. A bank is reused only when it is not the key the newest frame names and
the mailbox's `consumed_sequence` is past the last frame naming its key. With both banks live the key is not written
(`deferred`) and the frame keeps naming its previous key. On the main side the native route's projection
(`DriftStream` and `DriftRecordProjector.project(held=owner.holds)`) names a key only once the arena holds it whole;
otherwise the family keeps the key, epoch, rebase and birth it was last projected with. The route tells the bound item
the arena name once (`NativeMode.bind`'s `bound` hook and `NativeMode.geometry_arena`). ABI 46 makes the core hold a
compute entry whose geometry key is not resident, keeping its trigger. The ack is one hop short: `consumed_sequence` is
the main process's take, not the core's record, so a record the core misses can find a bank rewritten. That case is a
torn or absent read, held by ABI 46 until a later record names a resident key, never wrong bytes. Proofs:
`tests/test_native_eb_record_route.py` (the edge, seqlock, reuse, predecessor, deferral and lineage, retirement,
resize, replacement, and the C++ reader's offsets, each with a mutation control) and
`tests/test_native_eb_port_core.py` (the hold). A hidden activation whose drift geometry outgrows the arena, or that
first has a live family, stages a larger one (`engine_worker_link.set_mode`, `stage_stream_arena`). The worker
attaches it once the previous producer is joined, and the commit registers it and retires the old one
(`replace_stream_arena`). The new writer namespace starts fresh epochs, as an activation edge does. Not built yet:
the slot shrink, which waits for the Python renderer's codec frame to stop carrying geometry.

### The transport rule (proposed)

1. **Nothing crosses through the stdlib resource sharer.** An ordered control refuses a sharer-backed `Connection` or
   socket on every platform (`core/process/control_messages.py`): the sharer keeps a sender-side duplicate that a
   worker dying before decoding never collects. The core adds no descriptor of its own through any queue.
2. **How a handle or mapping reaches a process.** POSIX: a name in the control message, opened by the receiver.
   Windows: a name (named mappings), or a handle duplicated into the exact target process by the supervisor under its
   lock. A new native object that must reach the worker (D3's arena, a job-thread signal) is a mapping name or an
   exact-process duplicate, never a pickled handle.
3. **Fixed-layout per-mode native schemas** (explicit offsets, little-endian, 16-byte aligned, a version), so a native
   reader validates by size and offsets and decodes no tagged stream. The slot's `payload_schema` selects it; both
   readers validate it.
4. **The tagged Python codec namespace is reserved.** `payload_schema` 1 is the Python codec (`CODEC_SCHEMA`); native
   schemas are `0x100 | mode_code` in the low byte and the version in bits 16 to 23; 2 to 0xFF are reserved; mode codes
   are append-only. The numbering was confirmed by the lead.
5. **An unsupported payload fails explicitly.** A reader that does not know a slot's `payload_schema`, mode code or
   schema version refuses the frame at the slot head, before any payload copy: the stream is reported failed (the
   owner's failure edge), a counter and one logged error are recorded, and the frame is not acknowledged or presented.
   It never guesses, skips silently or falls back to the Python decode.

**Tests:** a native reader given an unknown `payload_schema`, mode code, newer schema version, or a size that
disagrees with the layout refuses, counts, does not acknowledge and reports the stream (control: a reader that falls
through to a generic decode); a sharer-backed `Connection` is refused and a native object's transfer leaves no
handle behind after the target dies before decoding; no native schema id equals `CODEC_SCHEMA` and the Python decoder
refuses a native payload.

**As built (N2.3, merged 14 Nov 2026, 8dff805e; module ABI 5; N23 VERDICT PASS on the GitHub-built module).**
- Rules 3 to 5 hold on both readers: `payload_schema` is now read. The numbering of rule 4 is the one shipped
  (`native_schema.native_schema_id`: `(version << 16) | 0x100 | mode_code`); `native_schema.admit_slot_head` is the
  Python reference's head admission and `PacketReader::admit` its C++ twin, check for check. Spectrum's record
  (`spectrum_native_schema.py`) is the only native schema; production still writes the tagged codec (nothing
  configures a native stream before N2.5).
- One table for both readers: `native/core/src/frame_abi_generated.h` is generated from `packet_abi.py` and
  `native_schema.py` by `tools/native_frame_abi_header.py` (`--check` in `tests/test_native_packet_reader_sources.py`);
  `NativeCore.packet_reader` refuses a module whose compiled-in table differs (`SchemaTableMismatch`).
- D1 as built: the reader maps its own view by name (`OpenFileMappingW` and `MapViewOfFile`; a name that no longer
  opens is a retired reader), the three states are one atomic, every read and head read pins the view and the last
  pin unmaps it, and the liveness counters (`copies_started`, `copies_finished`, `last_accepted_sequence`) are in the
  reader's state. The render-thread retire job and the "close during copy" hook exist since N2.5 (the reader's first
  user; the code decides).
- D2 as built: `read()` is the one consuming read and acknowledges at the accept edge (the slot whole under its
  seqlock, admitted by its head, the expected identity, the record's range rules held), with the frame's
  protected-edge mask retained for the frame; `readHead()` moves nothing; the drop edge clears the retained frame
  and no sequence at or below the watermark is accepted again. The seqlock's loads rely on x86-64 load order and a
  compiler barrier (no `<atomic>`: the module's runtime rule). Identity before admission (lead, 14 Nov, from that
  day's audit): both readers check a whole slot's identity before its head is admitted, so a slot of another stream
  (a stale activation's codec slot) is counted foreign whatever its schema says and never fails this stream; only
  this stream's own slots are admitted by their head (`packet_reader.cpp` `read`, `packet_abi.py`'s reader).
- The P3.0 adversarial table (`tools/packet_reader_adversary.py`) runs on the Python reference with its naive
  control and on the C++ reader with a named negative control per case; the in-place writer's race gave 0 mixed
  records in 200,000 reads, and the `skip_seqlock` control read until its first mixed record.

### Questions for the lead (D1 to D3 and the transport rule)

Answered by the lead on 12 Nov (D1: pin by the core's own view plus an asynchronous retire job; D2: the accept edge;
D3: the arena, two banks, and the OpenGL solver's failure order fixed now in N1; transport: the numbering stands).
The questions are in the History file.

## D5, the rest: resources, lifetime, admission, device loss, and what a mode may not do (N0.5)

*Bake targets (doc sweep, 12 Nov 2026): the spike still bakes `100 es`; the product module (`native/core/`) does not
(SPIR-V, GLSL 430, HLSL 5.0, MSL 1.2).*

*Decided by the lead, 12 Nov 2026 (answers in "Lead decisions on the N0 drafts"); this completes D5 and does not
change D5.1 to D5.4, D6, D7, D9 or D10. The draft and its source inventory (GL state sites, accounting, clocks) are
in the History file.*

### Today, in source

Moved to the History file ("D5, the rest"): the renderer Protocol, the host's boundary release, gradual warm-up,
passive accounting, one render thread and context per display, no clock in any mode implementation, no device-loss
handling, and 97 GL state-setting sites in six implementation files (the count the port removes).

### Resource ownership and lifetime (proposed)

**Scopes, outermost first.** Each resource has exactly one owner, in one scope, and is created and destroyed on one
thread.

| Scope | Created | Owns | Destroyed |
|---|---|---|---|
| Process | at module load, before any window (D6.1) | the instance (Vulkan), the shader bake tables (read-only), the pipeline-cache policy | at process exit, after every device |
| Device (one per window, D6.4) | with the window's scene graph, on that window's render thread | samplers, shader-resource-binding layouts, the pipeline cache for that device, the D9 job thread and its queue, staging (static meshes moved to the content by D15 choice A: a mode's meshes are its own data, drawn only by its content) | on `sceneGraphInvalidated` or device loss, after every window-scope resource; before the device itself (D6: windows, then devices, then the instance) |
| Window | the frame driver (D5.2), lazily per layer | the background layer target, the backdrop pyramid (D7), per-surface scene targets, the composite's texture providers | with the window's scene graph; the pyramid also when demand reaches zero (D7 point 2) |
| Surface (a Visualizer card, a transition) | when it is first admitted | its output texture, its mode's resources | when the surface goes away |
| Mode renderer | at the mode's first activation on the window (as `render_host.py:200-203`) | its pass graph, pipelines it alone uses, buffers, textures, static meshes (D15 choice A), geometry residencies (D3) | at the mode boundary after the active mode drew (as `:285-357`), or at teardown |
| Job | by the job thread (D9) | its inputs, its back slot | published, then retired by the frame driver |

**Rules.**
1. Resources are never shared across devices. A display transfer is: the target device's mode renderer is built and
   warmed, its first frame is presented, then the source device's renderer is released (the logical session
   stays; D6 point 4). Nothing vanishes between the two (fade-in on the target, fade-out on the source).
2. Creation and destruction of a device-scope or window-scope resource happens on that device's render thread,
   never on the GUI thread and never from a Python callback (D5.4). Job-scope resources are created on the job
   thread and **released on the render thread** after the completion edge or the D1 retire job.
3. Destruction order is the reverse of creation: mode, surface, window, device, process. A release that fails is
   recorded once and retried at the next boundary or at teardown, never per frame (the host's rule above).
4. Every resource registers itself in the device's ownership table (kind, owner, generation, bytes). The table is
   plain data reported to the existing accounting snapshot (`resource_metrics.py:41-88`); it is incremented at
   create and destroy only, so it costs nothing at rest. `has_resources` stays the per-owner question.
5. Pipelines are keyed by (shader hash, fixed pipeline state, render-pass compatibility) at the device and are
   created only in warm-up units (one per spaced already-rendered frame, next-likely first), never inside a frame
   that draws. The device cache is bounded by the finite set of modes, transitions and primitives; a mode release
   does not destroy pipelines other modes share.
6. Frames in flight: a resource a recorded frame still refers to is never freed while Qt's frames in flight use
   it; release is deferred to the frame edge (QRhi's own `releaseLater` discipline for QRhi objects; the core's raw
   objects follow the same two-frame rule).

**Test that fails without it.** Create and destroy cycles of a mode on a hidden host (the same mode, two alternating,
an injected failed release, a display transfer): the ownership table returns to baseline. Controls: free a resource a
frame in flight still uses (validation layers report it); delete one resource kind's registration (the baseline test
fails).

### Admission and dormancy (proposed)

- **Admission is lazy and edge-driven.** A window gets a device, a frame driver and layer targets when something needs
  them; a mode renderer exists only after its first activation; the backdrop pyramid exists only while the demand count
  is above zero (D7 point 2); the job thread and its QRhi are created at the first job, then parked (D9 point 1).
  Admission of capacity-bound inputs stays what it is today for the frame stream (the activation-time capacity envelope,
  `core/visualizer_engine/frame_capacity.py:12-42`); D3 adds the geometry arena to it.
- **Dormancy is a state with a definition:** a surface that is off, a display that is powered off, a mode that is
  not the active one, a transition that is not running. For each: no pass is recorded, no upload is issued, no
  wake-up is requested, no timer runs, no job is queued. The resources of an inactive *mode* are released at the
  next boundary (as today, `render_host.py:285-357`); the resources of a surface that is merely paused (display power
  off) are kept until the display's power edge says otherwise, and the frame driver records nothing for it.
- **The frame driver at rest records nothing** (D5.2's driver is woken by Qt's `beforeRendering`; with no surface
  dirty and nothing animating it records zero passes: the retained background and the retained card textures are
  simply composited by Qt).
- **Warm-up is the only way a pipeline or a large resource is created while hidden**: one unit per spaced rendered
  frame, next-likely first (the existing host does this, `render_host.py:252-262`). No burst at start-up, no
  polling, no driver thread.

**Test that fails without it.** A hidden host at rest for a minute: zero recorded passes, zero uploads, zero
job-thread wake-ups, ownership table unchanged. Control: a mode that requests a repaint at rest. A mode switch
releases the outgoing mode exactly once.

### Device loss (proposed)

QRhi reports loss (`FrameOpDeviceLost`, `QRhi::isDeviceLost()`); Qt Quick then invalidates and re-initialises the
scene graph.

1. **Detect once, at the frame edge**, from QRhi's result. The core marks the device lost with one atomic and stops
   recording for that device immediately (a lost device records nothing, even if the frame driver is called again).
2. **Release without touching the device**: every window-scope, surface-scope and mode-scope resource is dropped by the
   ownership table walk; destroy calls on a lost device are allowed to fail and their failures are not errors. Nothing
   is read back (nothing is read back from the GPU in production anyway, `extruded_bubble_drift_log.py:11-12`).
3. **The D9 job thread is quiesced by the D1 retire job** and its in-flight jobs are abandoned (D9 point 6).
4. **Rebuild from the last packet, through the ordinary admission path**: after Qt re-initialises the scene graph,
   the frame driver is `Absent`, the next frame's admission creates the targets and the mode renderer, warm-up runs,
   and the mode is revealed as an activation is (hidden, then faded in; never a vanish, never an abrupt pop: the
   card fades out before the rebuild if the loss is observed while visible, and in after). The logical side keeps its
   state; state that exists only in GPU memory (the drift solver's per-mote state) restarts as the solver already
   does when the render falls behind its history (`extruded_bubble_drift_solver.py:554-556`, "a lifecycle event").
5. **Bounded (lead, 12 Nov).** A second device loss on a window before 3,600 presented frames since its rebuild is a
   backend failure: the Visualizer on that window fades out and parks, the failure is remembered by D6 point 5's state
   file so the next start uses OpenGL, and there is never a teardown from Vulkan to OpenGL in a running process.
   Counted in frames at the frame edge, never by a timer. The drift solver's GPU-only per-mote state restarts after a
   loss, hidden by the mode's reveal fade (the log keeps 128 steps and cannot rebuild it).
6. **The OpenGL fallback** does the same on a reset status from the context (`GL_GUILTY_CONTEXT_RESET` and the
   other reset codes, where the context was created with robustness; else Qt's own context-lost handling).

**Test that fails without it.** A harness-only hook (compiled into the harness only) marks the device lost mid-frame,
mid-job, during a display transfer and during warm-up: no crash, the ownership table empty afterwards, validation
clean, a rebuilt frame equals the pre-loss frame, the mode is revealed by fade, and the second loss within the bound
parks the Visualizer. Control: a core that keeps recording after the lost mark.

### What a mode's native renderer may not do (proposed)

A mode renderer is a pure function of its inputs: the decoded frame, the resolved parameters the packet carries, the
targets and extents the frame driver gives it, and the core's matrices. Admission is accounting only (the ownership
table and today's capacity envelope; a per-window GPU-memory budget only if a measurement shows a surface exceeding
what the device can hold). Pipelines are device-scoped and survive a mode release.

| May not | Why | Enforced by |
|---|---|---|
| Read a clock (any `now`) | time is a logical input; the same packet draws the same pixels | the mode API offers no clock; a CI include check fails a mode unit that includes `<chrono>` or the platform timer |
| Compute or own a camera | one camera owner (N0.4); the core receives finished matrices and rays | no projection builder in the mode API |
| Allocate per frame (heap, GPU buffers, pipelines, descriptor sets, textures) | warm-up units create things | debug build: a counting allocator and the ownership table read zero growth over a steady frame; `prepare_step` is the only creating entry |
| Set render state (blend, depth, cull, front face, viewport, scissor, stencil) | state belongs to pipelines; the pass graph declares it | the mode API has no such call: it declares passes and pipelines as data |
| Name Qt Quick (`QQuickWindow`, `QSG*`, Quick's target, the item matrix) | D5.1: only the host adapter touches Qt | a CI include check: no `QtQuick`/`qsg` header in a mode or primitive unit |
| Hold or call Python (a thread state, a callback, an attribute lookup) | D5.4 | the P1 probe: calls with a Python thread state, zero, rerun at every port |
| Call the graphics API directly except through a D5.3 service | the service list is closed | include check on Vulkan and GL headers outside the service sources |
| Read back from the GPU, wait on a fence, or block the render thread | a frame is never held; D9 publishes by latch | the mode API offers no readback or wait |
| Create threads, do file, network or environment access, or read settings | modes are pure; settings arrive resolved in the packet; no environment flags | include check; the mode API takes no path or handle |
| Write outside its own targets | the composite owns the card edge (D5.2) | the mode has no handle to any other target |
| Keep state across activations that the ownership table cannot see | a mode must release to zero | the table baseline test |
| Build or compile a pipeline while a visible frame is recording | no hitch | a trace assertion: no pipeline creation inside a `render` call |

**Test that fails without it.** Per row a compile-or-run check with a negative control: three must-fail snippets
(clock, Quick, graphics API header) fail the include check; a mode that allocates inside `render` trips the counting
allocator; a mode that sets blend state does not compile; a mode with a Python callback reports a Python thread state.

### Questions for the lead (N0.5)

Answered by the lead on 12 Nov (device-loss restart of per-mote state, the 3,600-frame bound, accounting-only
admission, device-scoped pipelines; all folded in above). The questions are in the History file.

### D5.6 The dependency table: what OpenGL gives that QRhi does not, and the route for each (N0.2)

*Decided by the lead, 12 Nov 2026 (accepted as written, every row to its chosen route). It applies D5.2 and D5.3 to
the eighteen dependencies of the research file's table A.2. Each row's today-citation (file:line at `bdf9b246`), QRhi
route, and proof with its negative control are in the History file; the chosen route is here.*

| # | Dependency | Service | Chosen route |
|---|---|---|---|
| 1 | Offscreen passes and compute inside the node's `render()` | none | The frame driver records every offscreen and compute pass in dependency order on `beforeRendering` (D5.2); the composite is one texture node. No `prepare()`/`render()` split |
| 2 | GPU timer queries | GPU timer (per pass) | Whole-frame time from `setTimestamps(true)`, opt-in; per-pass time from the service (Vulkan `vkCmdWriteTimestamp`, OpenGL `GL_TIME_ELAPSED`), built with the substrate (D8 plus 2), off by default with no query objects (settled in N2.6, below); production telemetry stays absent |
| 3 | GL state restoration against Qt's scene graph (the protected clip and fence work) | none | Not written. Nothing reaches the window but a texture node, so Qt's scissor, stencil and clip apply and the clip is the coverage term of the composite material. The fence, the 17-value capture and the DECR redraw go with the Python renderer; the protected commits' behaviour is the oracle, not code carried over |
| 4 | Direct state access and immutable storage | none | QRhi; usage flags are part of each resource's declaration; the `direct_state_access` requirement goes with the OpenGL validator |
| 5 | Program binary cache | none | Quick's pipeline cache for pipelines on Quick's QRhi (the core's are, even on the module's device); shaders baked with `qsb` for every backend at build; pipelines created in warm-up units only; an own `VkPipelineCache` only for the raw pipelines of an admitted service |
| 6 | Per-draw image and sampler bindings, storage-image units | none | One shader-resource-bindings object per (pipeline layout, resource set), built in warm-up and per ring slot, never per frame; per-draw variation by dynamic offsets |
| 7 | Multisample resolve control | per-sample reads, only if resolve-first fails a mode's look or cost | Resolve-first: a QRhi resolve into a single-sample texture, then the composite samples that. Parity is single-sampled (D8.1); multisampled output is judged repeat-relative. The service is built for Extruded Bubble only if the A/B at its port shows a visible or cost loss (N1.8's rule) |
| 8 | Stencil for the card clip | none | As row 3: the coverage term in the composite, the same rounded-rectangle distance as `clip_host.py`; the anti-aliased edge replaces the hard `discard` (see D5.2 and R-191's contract) |
| 9 | Persistent mapped buffers (`StreamRing`) | stream ring | QRhi dynamic buffers, one per frame in flight, dynamic offsets for slices; the service only if the measurement shows 0.05 ms or more (D5.3) |
| 10 | Reading what Quick already drew (the backdrop blit) | none | D7: the pyramid is built from the core's own background layer texture with QRhi fragment passes, in the frame the layer changed and while demand is above zero; nothing reads the window |
| 11 | Point sprites | none | Instanced screen-space quads: per-instance pixel size, corners from the vertex index, the sprite coordinate as a varying; the cull trick becomes a degenerate quad |
| 12 | Compute dispatch, memory barriers, storage images | async jobs (D9) only where admitted | QRhi compute passes in the frame driver; the `barriers` argument is replaced by correct access types in the bindings; formats from row 13 |
| 13 | Texture formats QRhi lacks (`RG16F`, `RG32F`, `R11G11B10F`) | formats, only where widening measurably costs | N1.7 widens first: `RG16F` to `RGBA16F`, `RG32F` to `RGBA32F`, `R11G11B10F` to `RGBA16F` (not `RGB10A2`: unorm, no headroom); the service (raw formats wrapped with `createFrom`) only for a target whose measured memory or time hurts |
| 14 | Indirect draws | none since 6.12 | **Superseded 12 Nov 2026 by the move to Qt 6.12:** the population's `glDrawArraysIndirect` ports 1:1 to `QRhiCommandBuffer::drawIndirect`; the dead-tail cull (draw the maximum, cull in the vertex shader) stays only for a backend without `QRhi::DrawIndirect`. The `glMultiDrawArraysIndirect` start-up requirement is removed (nothing calls it) |
| 15 | Sampled depth textures and depth-dependent reads | per-sample reads (see row 7) | QRhi; `background()` splits the scene pass, the second pass loads the first's colour and depth; the capture is a resolve into plain textures. The product takes the nearest depth over the samples and a depth resolve returns one sample's value (which one depends on the backend, unverified); at single sample there is no difference |
| 16 | Pass structure, no state leakage | none | Passes declared as data (no state setters in a mode); each state combination is a pre-built pipeline created in warm-up; a mid-scope depth clear becomes a new pass with a clear load op or a clear draw; per-attachment write protection becomes a colour write mask in the per-target blend; the front face follows N0.3 |
| 17 | Image and texture upload paths, wrapped Quick textures | async jobs (D9) for upload, mips, derived maps | The native presenter owns its images as QRhi textures, uploaded in the frame driver's batch; D9's job form is the async variant with the in-frame form always present. The wrapped-texture bridge (`native_texture_bridge.py`) is a GL-only seam and is retired with the presenter |
| 18 | Needs no replacement, and the probe's six-face draw | none | Six draws per level, one per face view; `MultiView` only if a measurement asks |

No row needs a service outside D5.3's list. Row 13's missing formats are widened (never a service for parity); rows 7
and 15's nearest-depth rule has no QRhi equivalent, so a multisampled `background()` is a look question decided by
the row 7 A/B, not a blocker.

**Lead's answers (12 Nov, N0.2):** overflow modes keep their painted footprint and the anti-aliased coverage edge
replaces the hard discard (D5.2); a multisampled `background()` stays resolve-first (row 7); the per-pass timer
service's form was provisional until the N0.7 harness showed a timestamp around a whole pass from where the core
records it, settled as below.

*Per-pass timer, settled from where the core records a pass (N2.6, built 13 Nov 2026; proved when `timer_check.py`
passes in its build round):* the core records every pass in one place, the frame driver's `beforeRendering` edge,
before Qt Quick's pass and outside any render pass (D5.2). There the timer brackets each whole pass through
`QRhiCommandBuffer::beginExternal()` on the frame's own command buffer: outside a pass QRhi first records what it
holds into the primary command buffer, so the bracket sits exactly between the passes in submission order and no
secondary command buffer exists. Vulkan: `vkCmdWriteTimestamp` TOP_OF_PIPE before and BOTTOM_OF_PIPE after, in a
query pool of the timer's own, reset in the frame before its first write. OpenGL: `GL_TIME_ELAPSED` begun before and
ended after. D3D11 and D3D12: QRhi offers no per-pass time and D5.3 gives the service no third form, so the whole
frame is used, `QRhiCommandBuffer::lastCompletedGpuTime()` of a QRhi created with `EnableTimestamps`. Results are
latched in a ring of eight frame slots and read only when available (no wait bit); a frame whose slot still holds
unread results goes untimed and is counted, never waits; a switched-off timer's objects go once every result was
read; off, the driver holds no timer and no query object. The figures reach the frame trace as events 77 and 78 (GPU
nanoseconds), read by `tools/frame_trace_report.py`; admitted by `--gpu-pass-timing` with `--frame-trace`.

Questions for the lead (the four of N0.2) and "Where source differed from the research" are in the History file.

## N0.3. Conventions, written once and tested per backend

*Decided by the lead, 12 Nov 2026 (answers in "Lead decisions on the N0 drafts"); the draft, the inventory of what
today assumes OpenGL conventions (at `7ac980d7`) and the questions are in the History file. Metal is listed as QRhi
reports it; this project runs Windows only, so Metal is a Watchlist entry and never a claim.*

### The conventions, per backend

| Convention | OpenGL | Vulkan | D3D11 / D3D12 | Metal |
|---|---|---|---|---|
| Clip-space Y (`isYUpInNDC()`) | up | **down** | up (QRhi's rule: false for Vulkan only) | up |
| Framebuffer / render-target origin (`isYUpInFramebuffer()`) | bottom-left (true) | top-left | top-left | top-left |
| Clip depth range (`isClipDepthZeroToOne()`) | -1..1 | 0..1 | 0..1 | 0..1 |
| `gl_FragCoord` origin in the shader | bottom-left | top-left (SPIR-V `FragCoord`) | top-left | top-left |
| `QRhiCommandBuffer` viewport and scissor origin | bottom-left on every backend (QRhi's rule; research, QRhiCommandBuffer page) | same | same | same |
| Texture row order on upload | first uploaded row is texel row 0; QRhi's GL backend hides the API's own bottom-up order (proved, run 2) | same | same | same |
| Front-face winding | QRhi defines CCW-front on the pre-correction, Y-up output for every backend, and the Vulkan backend compensates for the Y flip (research; proved, run 2) | | | |
| Uniform and storage layout | std140 and std430, identical across backends after SPIRV-Cross; use reflected offsets | | | |
| sRGB | `QRhiTexture::sRGB` flag, not a format; non-sRGB targets in the product | same | same | same |
| HDR intermediates | RGBA16F/RGBA32F/R16F/R32F; `RGB10A2` is unorm; no RG16F, RG32F, R11G11B10F (N0.2 item 13) | same | same | same |

All rows were proved on Vulkan, OpenGL, D3D11 and D3D12 by the scenes below (run 2).

### The rules (proposed)

1. **CPU matrices stay in OpenGL form, from one owner, and are corrected once, at upload.**
   `core/settings/framed_camera.py` (`perspective_matrix`) builds the OpenGL form. For a target the core owns, the
   upload correction is `clipSpaceCorrMatrix()` times a Y flip where `isYUpInFramebuffer()` (F1), multiplied on the
   left exactly once, when the scene's uniform block is written, never in a shader and never twice. Matrices from
   Quick (`QSGRenderNode::projectionMatrix()`) are already corrected by Qt for Quick's own pass and are not corrected
   again; the composite uses Quick's matrices, the scenes the core renders itself use the corrected camera matrix. One
   flag in the matrix object records "corrected", and writing a corrected matrix through the correcting path fails an
   assertion.
2. **Offscreen targets the core owns have one defined origin: texel (0,0) is top-left, window Y points down, on every
   backend** (decided by the lead: Vulkan is the front face, OpenGL is the backend that flips). It holds by rule 1's
   flip, not by the include; the core's readbacks are never flipped (F1).
3. **One include, `srpss_conventions.glsl`, is the only place a shader learns a backend convention.** It provides
   `fragTexel()`, `fragUv(targetSize)`, `ndcToUv`/`uvToNdc`, `viewDepthFromDepthTexture(d)` and (F4) `srgbToLinear`.
   The backend values arrive in a small std140 block at one fixed, reserved binding (index chosen once in N2),
   declared by every stage that includes the conventions. Its values belong to the target and are set by the host
   that owns it: `x` the fragment Y flip (0 for every target the core owns) and `y` the clip-NDC Y flip
   (`isYUpInNDC() && !isYUpInFramebuffer()`: 1 on D3D11, D3D12 and Metal, 0 on Vulkan and OpenGL); the Python OpenGL
   renderer keeps 0 and 0 for every target until it retires. `ndcToUv`/`uvToNdc` take the clip NDC of the pass's own
   (uploaded) matrices and negate Y from `y` under the native core (F2).
4. **Front face is one function of (the item matrix's handedness, `isYUpInNDC()`), evaluated on the matrix after the
   upload correction (F3)** when pipelines are created, giving two pre-built pipeline variants (CW and CCW) for every
   culling pass. For Quick's item matrix the rule gives counter-clockwise on Vulkan, D3D11 and D3D12 and clockwise on
   the core's OpenGL (F1's flip turns the winding).
5. **Uniform blocks are std140, storage blocks std430, and C++ packs from reflected offsets, never hand-computed
   ones.** `vec3` aligns to 16; arrays of scalars, `vec2` or `vec3` in a std140 block have a 16-byte stride; `mat3` is
   three `vec4`; structs round to 16; a following scalar may fill a preceding `vec3`'s padding; storage blocks keep
   natural array strides but `vec3` stays 16-aligned; dynamic uniform offsets are aligned to `QRhi::ubufAlignment()`.
   N1.2 and N1.3 move every program to blocks; the Python packer `Scene3DBlockLayout` is the oracle the C++ packer is
   tested against.
6. **sRGB and HDR: targets are plain unorm or float and shaders do the math**, so a backend change moves no pixel.
   The `sRGB` texture flag is not relied on anywhere (F4): the one sRGB asset, the floor albedo, is plain RGBA8
   decoded in its shader. No `GL_FRAMEBUFFER_SRGB` is enabled anywhere in `rendering/`. An HDR swapchain is not
   admitted (D8 plus 9). Reverse-Z is not adopted; it is decided separately only if the near-plane bead check (plan
   N1) calls for depth precision.

N1.4 applies the include to every existing shader in the OpenGL renderer, each pixel-identical on OpenGL (the
include's OpenGL values make it an identity there), before any C++ exists.

### What today assumes OpenGL conventions (inventory, `rendering/` and `core/settings/`, at `7ac980d7`)

Moved to the History file ("N0.3"): 51 `gl_FragCoord` uses in 14 files, front-face and culling sites, the OpenGL
perspective matrix and depth clears, bottom-up readbacks, and the one sRGB asset.

### The three test scenes (hidden host, run on OpenGL, Vulkan, D3D11 and D3D12 where available; Metal Watchlist)

Each scene renders a fixed, single-sampled frame offscreen, reads it back (flipped by `isYUpInFramebuffer()` only in
the harness's own readback), and is compared with both the analytical image and the OpenGL result; they live in the
P1 harness. (1) A non-square checkerboard with gradients: texel (0,0) top-left, `fragUv`, `fragTexel` and `ndcToUv`
against the writing pass, the upload row order, the sRGB strip, a std140 block with `vec3`, `vec3` array, `mat3` and a
trailing scalar packed from reflected offsets. (2) A known-depth plane (with a nearer one overlapping) through the
project's camera into a `D32F` target, sampled by `viewDepthFromDepthTexture()`: analytical window depth, nearer plane
wins, clear value, near and far clip. (3) Two triangles authored CCW and CW, drawn with back-face culling and rule 4,
once with Quick's Y-down item matrix and once with an up-facing one, and a second pass colouring by `gl_FrontFacing`.
Each has negative controls (include flip inverted, no `clipSpaceCorrMatrix()`, hand-packed offsets, depth part
skipped, uncorrected matrix, front face fixed CCW); the draft's list is in the History file.

**Pass condition per scene:** the harness image equals the analytical image within its stated tolerance on each
available backend and the backends equal each other within the P1 spike's measured difference (0 to 3 of 255 on
trivial content, D8 point 1). A new backend or a Qt upgrade (D11) reruns the three scenes first.

### Questions for the lead (N0.3)

Answered by the lead on 12 Nov (top-left Y-down targets, no reverse-Z now, one fixed reserved binding). The questions
are in the History file.

### As proved (N0.3 harness, `native/spike_p1`, run 1, 12 Nov 2026)

Harness 63f0e75e (`src/n03_scenes.*`, `shaders/n03_*`, `python/run_n03.py`), built on GitHub and run by the lead with
the Khronos layer and `--require-validation` (`.artifacts/evidence/native_core/n0_3/20261112_n03_scenes/`, reanalysed
without a rebuild in `20261112_n03_scenes_reanalysed/`). One process, four backends: Vulkan on our N0.6 device, OpenGL
4.6, D3D11, D3D12 (RTX 4090, NVIDIA 617.42). Validation clean: 10 errors, all Qt defect A by ID, 0 unexplained. Scenes
2 and 3 proved on all four; scene 1 proved except two findings the lead then decided (F2, F4); the findings F1 to F4
below came from this run. The per-check figures are in the History file.

### As proved (run 2, 12 Nov 2026): all three scenes pass on all four backends

Harness 29816002 (the decided include: F1's correction, F2's block `y` in the core's form, F4's `srgbToLinear`),
built on GitHub and run by the lead with the layer and `--require-validation`: `N03 VERDICT PASS`
(`.artifacts/evidence/native_core/n0_3/20261112_n03_scenes_run2/`). Validation clean: 10 errors, all Qt defect A by
ID, 0 unexplained.
- Scene 1: every check on Vulkan (our device), OpenGL, D3D11 and D3D12. `ndcToUv` against the writer's uv within
  1.2e-7 per axis and `uvToNdc` against the clip NDC within 3.0e-7 on all four, D3D included (run 1: 0.982 and 1.964);
  the module wrote the backend's `y` (1 on D3D11 and D3D12, 0 elsewhere). `srgbToLinear` against the exact curve
  within 2.6e-7 on all four, against OpenGL's within 1.8e-7; the sampler's own decode stays a record (OpenGL none,
  defect E; the other three bit-identical). The checker identical to OpenGL's on every backend (max 0).
- Scene 2: window depth within 1.6e-7 of the analytical value, backends within 1.2e-7 of OpenGL.
- Scene 3: the authored-front triangle kept and `gl_FrontFacing` right on all four, with both matrices; images
  identical to OpenGL's (max 0, edge-masked).
- Negative controls fail wherever they change anything: the fragment flip inverted and the clip-NDC flip inverted
  (all four), no correction (Vulkan, OpenGL; changes nothing in 2D on D3D), the hand-packed probe (all four), the
  depth part skipped (Vulkan, D3D11, D3D12), no depth correction (all four), CCW fixed (up-facing on Vulkan and D3D;
  Quick's on OpenGL), rule 4 on the uncorrected matrix (Vulkan, OpenGL). Each control is vacuous only where its
  correction or front face equals the right one.
Left open: the y path through the native core itself, on a real D3D backend, when N2 runs it; Metal (Watchlist).

### Run 1's findings (decided by the lead 12 Nov 2026; drafted as proposals, kept below with their evidence)

All four accepted. The decided rules (the evidence and the drafts' recommended-rule text are in the History file).

**F1. OpenGL keeps texel (0,0) top-left only if the upload correction flips Y for core-owned targets.** Decided: for
the core's offscreen targets the upload correction flips Y on OpenGL; the include's flip is 0 for those targets on
every backend; the core's readbacks are never flipped. The shipping Python OpenGL renderer does not change: its
targets keep their value until it retires, so the block's values belong to the target and are set by its host.
Rejected: `clipSpaceCorrMatrix()` alone with the include's flip at 1 on OpenGL. As built: `conventions.py`'s docstring
says both (3a2e2e51); product pixels did not move (`tools/conventions_identity.py`: every mode and every catalogue
transition case identical frame for frame, 28 of 28 changed fragment sources identical).

**F2. `ndcToUv` and `uvToNdc` of the clip NDC are wrong on D3D11 and D3D12 (predicted, confirmed).** D3D's clip Y
points up while its rows are top-down. Decided: the block carries `ndcYFlip = isYUpInNDC() && !isYUpInFramebuffer()`
in `y`, read by `ndcToUv` and `uvToNdc`; stages that use them declare the block. One departure (3a2e2e51): the Python
renderer's text keeps the authored arithmetic (`ndc * 0.5 + 0.5`, `uv * 2.0 - 1.0`) and only the native core's text
(`#define SRPSS_NATIVE_CORE`, set by the core's bake and the harness) reads `y`, because reading `y` at run time (0
bound) changed the composed result's last bits on NVIDIA 617.42 OpenGL. `tests/test_conventions_include.py` proves the
core's text negates Y when `y` is 1, is the plain arithmetic at 0, and that the renderer's text never reads it.

**F3. Rule 4's input is the uploaded matrix, never the OpenGL-form one.** Decided: the front-face rule is evaluated on
the matrix after the upload correction (also in D6's amendment, `native/spike_p1/src/n03_scenes.cpp`
`frontFaceClockwise` and `front_face_clockwise`'s docstring). Rejected: the OpenGL-form matrix (wrong faces on Vulkan
and on the core's OpenGL).

**F4. Qt 6.12.0's OpenGL backend ignores `QRhiTexture::sRGB` for uncompressed formats** (cause in Qt's
`qrhigles2.cpp`, defect E in `Native_Core_N06_N07_Qt_Facts.md` section I; no rebuild fixes it). The hardware decode
where it exists carries 8 significant bits (worst 0.00375 linear). Decided: the floor albedo is uploaded as plain
RGBA8 and decoded in its shader with the exact IEC 61966-2-1 formula on every backend. Filtering consequence: a
filtered sample is `decode(average(encoded))` instead of the hardware's `average(decode(encoded))`; accepted for this
one asset (a dark, low-contrast concrete) and not a general rule: another sRGB asset gets its own decision. As built
(25688bbf): `srgbToLinear` in the include; `load_floor_textures` stores plain `GL_RGBA8`; the floor fragment decodes
its three albedo reads. On Waveform Ribbon pixels move by at most one 8-bit step on 0.513 % of pixels in 296 of 549
frames; every other mode identical (`n0_3/20261112_f4_floor/`, `20261112_identity_after_f4/`).

## N0.4. The camera (proposed D5.5; decided by the lead 12 Nov)

*Decided by the lead, 12 Nov 2026 (answers in "Lead decisions on the N0 drafts"). Today no finished matrix travels from
the worker to the renderer at all, so the contract says what has to be added. The source inventory (three consumers
building matrices from `framed_camera` in three places, rays rebuilt in shaders from the tangent pair) and the timing
(6.6 us median per frame for Extruded Bubble's whole build: cost argues against nothing) are in the History file.*

### What is true in source

Moved to the History file ("N0.4").

### Per-frame cost today (evidence)

Moved to the History file ("N0.4"). No per-frame cost justifies a second camera; the build leaves the render thread
because a Python call there puts the GIL back on it (D5.4).

### Proposed D5.5

1. `core/settings/framed_camera.py` stays the **only** implementation of camera math. The core contains no
   `perspective_matrix`, no `viewport_tangents`, no axes and no eye resolution.
2. **Finished camera data is built on the Python side by that module and published per frame in the packet**, in the
   fixed per-mode native schema: the view (`view_to_world` and `world_to_view` as float32, the eye as float32), the
   projection (a 4 by 4, OpenGL form, corrected once at upload, N0.3 rule 1) and the tangent pair `tan`: about 40
   floats, 160 bytes a frame. The core derives none of it.
3. **The builder runs where the inputs are exact: the worker's tick** (the GUI-thread build is rejected). It needs the
   card's exact pixel aspect and the exact aperture scale; three numbers as built (12 Nov): Extruded Bubble draws
   with the aperture scale of the whole extent (`framed_aperture_scale(presentation)`, content=False) and Waveform
   Ribbon with the content's, so `FramedView(pixel_aspect, aperture_scale, extent_aperture_scale)`
   (`core/framed_view.py`, `VIS_SET_VIEW` version 2), resolved by the GUI-side functions the renderer calls now and
   sent at the edges where they change (resize, CUSTOM edge resize, DPI), never per frame. It is an internal
   message, not a persisted shape: no bridge; the message's version is raised.
4. Per-frame inputs that change with the music (Waveform's `state.zoom` and `state.truck`, Auto-Zoom) are inputs to the
   worker's build, not to the core.
5. **A framed mode's pixels are a function of the packet alone:** same packet, same camera. Neon Lake's camera axes
   (built inside program builders today) move into the packet at its port (N5.5), not in N0.

### Tests that fail without it

(1) Equality to today's renderer: for a recorded parameter set and a range of card sizes and apertures, the packet's
matrices, eye and `tan` equal bit for bit (after the float32 narrowing) what `physical_camera` and `physical_view`
return; control: build with the approximate extent (`card_span`'s extent without the shell inset). (2) One owner: a
grep of the native sources and schemas for a perspective or tangent construction fails if one exists. (3) Resize edge:
an edge resize reaches the packet within the next worker tick, and a frame between the resize and the tick is drawn
with the old camera and the old target size together, never a mixed pair (the packet carries the extent it was built
for; on a mismatch the core holds the previous frame); control: ignore the stamp.

### Questions for the lead (N0.4)

Answered by the lead on 12 Nov (camera in the worker's tick; three view floats, no bridge; Neon Lake at N5.5). The
questions are in the History file.

## Lead decisions on the N0 drafts (12 Nov 2026)

The four drafted sections (D1 to D3 and the transport rule; the rest of D5; N0.3; N0.4) and the D5.6 dependency table
were accepted as written. The lead's answers are folded into those sections, so this section holds only the pointer;
the answers as the lead gave them (including "Nothing here is decided", which is history) are in the History file.

## Long-term risks of this direction, and what holds each (audit, 12 Nov 2026)

| Risk | Why it could make the direction fail | What holds it |
|---|---|---|
| The flip is a big bang | Vulkan gets no real-window hours until every Python renderer is gone | D10: the rehearsal path from the first port, both backends at every port, an explicit flip gate |
| The size of the port | About 31,000 lines of Python GL, 63 programs, 838 loose-uniform call sites, 9 modes, 28 transitions; agents stop at usage limits | The ladder is cut into ports that each finish inside one window (plan 8b); N1 makes shaders portable in the OpenGL renderer first, so a port is a translation; two ordered tracks instead of one queue; the parity gate, not review, says "done" |
| Qt and PySide6 churn | QRhi has limited compatibility guarantees; PySide6 exposes none of the Vulkan set-up; a Qt upgrade can change behaviour under us | D5.1: Qt is touched at one adapter; D6: the device is ours and does not change with Qt; D11: the version is chosen once and upgraded only between stages through a scripted step; the module refuses to load under another Qt (P1) |
| The native module's build and distribution | A compiled extension in a Nuitka build, an MSVC runtime that must match what shiboken loads, an SDK that must be fetched per Qt version, builds that run only on GitHub | P1 proved the frozen probe; the first box of the substrate (N2.1) is the build itself: the exact-Qt guard, the `msvcp140` import guard, a scripted SDK fetch, the GitHub workflow building the module, and a check that fails the build when the module is missing from the artifact |
| Driver variance on `precise` and `fma` (D4) | A compiler that contracts or reorders the two-product silently reintroduces drift on one vendor | D4.7's warm-up self-check on a known pair, logged and reported; the long-horizon test stays in the suite; the cross-backend parity record of the Extruded Bubble port includes the drift outputs |
| Driver variance in general on Vulkan | Start-up crashes, swapchain behaviour on sleep and wake, device loss, differences between vendors; the project has one development GPU | D6 point 5: automatic start on OpenGL with the reason shown, and the remembered failed start; device loss rebuilt from the last packet; OpenGL kept selectable for good; GitHub's frozen build as the second environment; what cannot be run here is a Watchlist entry, never a claim |
| Translucent windows on Vulkan | The Studio's window is translucent today and SMP's desktop window is planned; a Vulkan swapchain window may not be see-through on Windows | Proved in N0.6 before anything depends on it; since the operator's 12 Nov answer (D7 point 8) the SMP build's look depends on it, with the artwork backdrop as the fallback only; for the Studio the fallback is an opaque window with the system's own rounded corners, decided at the flip gate |
| Two forms of every service | Each native route doubles a test surface, and the less-used form rots | D5.3: the list is closed, each service must win a measurement to exist, the two forms are tested against each other, and QRhi stays the default |
| Async work | Cross-queue synchronisation bugs are rare, late and hard to reproduce | D9: self-contained jobs, latched publication with no GPU-side wait, an in-frame form that always exists, validation layers as a gate, adversarial teardown in the proof |
| Linux | Runs in Debian under WSL2 with software Vulkan, source and packaged Dashboard alike (4 Dec); bounded best effort by the operator's decision | Shared QRhi core, Vulkan default and explicit OpenGL selection; `Linux_Plan.md` §2 owns what is left of the platform port, Debian WSL2 testing and package work. Windows continuity at every checkpoint: `Docs/Guardrails/Linux_Compatibility.md`. Physical Linux evidence remains distinct and pending. |
| Building primitives nobody uses | High-potential work without a consumer can drift from actual artistic value | Keep each primitive's independent harness, measured costs, validation and dormancy. **After N5.8/NF** integrate all six approved optional reactive features with full Studio controls and newly authored, freely mutable demonstration presets as the main artistic proof. WebPs may document human visual review but do not replace motion or production utility. No preset is a test fixture, oracle, golden, schema case or pin. No integration holds the original parity/Studio/Vulkan flip (D8 plus 6; Current Plan N4/N6 integration box). |
| The Python path during the migration | Two renderers exist for a ported transition until the family switches; the protected clip and background optimisations must not be retuned meanwhile | D10 point 4 bounds it to the background family and deletes at the switch; the protected commits stay untouched; the native background must measure no worse than them before it replaces them |

## Where the audit of 12 Nov disagreed, in one place

The audit's list of where it differed from the lead's position of 12 Nov and the decision of 8 Nov is in the History
file ("Where the audit of 12 Nov disagreed"). The current rules it produced are D5.2, D5.3, D6, D7, D9, D10 and D8
as written above. Three sentences of the 8 Nov decision are superseded and recorded as such in the addendum of 12 Nov
in `Graphics_Backend_Decision_2026-11-05.md` (a raw pass being Vulkan-only; Qt Quick owning the device; async compute
as "not our bottleneck" and only a trigger). Everything else in it stands.
