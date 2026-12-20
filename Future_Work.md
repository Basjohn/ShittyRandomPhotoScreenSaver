# Future Work

## Summary

The single router for deferred work; the live plan owns active sequencing and nothing here is admitted until the
operator or the plan promotes it. It sets admission rules, routes the graphics horizon, visual concepts and the
long-term player work (SMP, which needs renewed operator instruction), and lists deferred maintenance items and ideas
moved out of the plan. Landed items move to their owners and leave this file.

## Index

- [Scope and status](#scope-and-status)
- [1. Admission rules](#1-admission-rules)
- [2. Graphics API horizon.](#2-graphics-api-horizon)
- [3. Visual concepts](#3-visual-concepts)
  - [Usu Moonscape: character/world foundations (deferred until
    §7.4)](#usu-moonscape-characterworld-foundations-deferred-until-74)
- [4. Deferred maintenance / product work](#4-deferred-maintenance--product-work)
  - [EB composition-lab clean](#eb-composition-lab-clean)
  - [2.5 SMP: deferred long-term work, not an active milestone (operator, 23 Nov
    2026)](#25-smp-deferred-long-term-work-not-an-active-milestone-operator-23-nov-2026)
  - [Remaining non-code organization](#remaining-non-code-organization)
  - [Qt distance-field antialiasing set through the environment (moved from the 6
    Dec…](#qt-distance-field-antialiasing-set-through-the-environment-moved-from-the-6-dec-foundations-audit-11-dec-2026)
- [5. Boundary](#5-boundary)
  - [Shared widget glyph reveal / developer captures: R38 follow-up (not
    closed)](#shared-widget-glyph-reveal--developer-captures-r38-follow-up-not-closed)
  - [Release catalogue/showcase work — explicit request only](#release-catalogueshowcase-work--explicit-request-only)
  - [EB vectorised logical simulation (deferred by the operator,
    2026-10-31)](#eb-vectorised-logical-simulation-deferred-by-the-operator-2026-10-31)
  - [EB glass at the surface: the surround approach (parked 19 Dec
    2026)](#eb-glass-at-the-surface-the-surround-approach-parked-19-dec-2026)
  - [Orthographic camera projection — removed 5 Nov 2026 (operator), not
    deferred](#orthographic-camera-projection--removed-5-nov-2026-operator-not-deferred)
- [Moved from the plan, 5 Dec 2026](#moved-from-the-plan-5-dec-2026)

## Scope and status

The single router for **deferred** work. `Current_Plan.md` owns active sequencing. Implemented capability belongs in
`Spec.md` / Architecture / Guardrail / Guide / Reference documents; rejected mechanisms belong in Historical Bugs.

Nothing in this file is automatically admitted. The operator or `Current_Plan.md` must promote an item before
implementation.

The Settings PAUSED presentation (former live Settings L4-g) is implemented (`Spec.md`, `Docs/Contracts.md`). The one
pause owner, PAUSED's resource work, the overlay control glyphs and AUTO-PAUSE are promoted (operator, 11 Dec):
`Current_Plan.md` steps 13 and 11, design `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`. The overlay glyphs'
Minimize is parked, built but not drawn, until SMP needs it (operator, 14 Dec); its options are in
`Docs/Future_Work/Minimize_Options.md`.

## 1. Admission rules

For any deferred feature that becomes active:

- record the visual/product contract and concrete acceptance gate before coding;
- join existing canonical registries/descriptors/defaults rather than creating a second catalog;
- use the retained Qt Quick presentation authority and existing lifecycle/resource owners;
- preserve lazy resolution, retirement and count-invariant dormancy;
- use deterministic inputs/seeds and bounded state where applicable;
- prove real Quick rendering, lifecycle and measured CPU/GPU/resource cost, not only an offline preview;
- remove rejected experiments cleanly rather than retaining dormant fallback architecture.

Transition and Visualizer membership is deliberately **count-neutral** here. Source registries own the current catalog;
future docs should not encode a cardinality that becomes stale when another effect is registered.

## 2. Graphics API horizon.

The [graphics decision](Docs/Future_Work/Graphics_Backend_Decision_2026-11-05.md) records the original trade-offs.
Vulkan is the default and OpenGL remains selectable. Follow the [live order](Current_Plan.md) for optimisation and the
[performance contract](Docs/Guardrails/Performance_Optimization_Contract.md) for any upscaling proposal. Player
admission is separate (§2.5).

## 3. Visual concepts

Accepted transition membership belongs to the canonical registry and `Docs/Reference/Transitions.md`.

The [live plan](Current_Plan.md) routes [Waveform](Docs/Tasks/Waveform.md), [shared
primitives](Docs/Tasks/Design/README.md) and [new modes](Docs/Tasks/NewModes.md). Reactive Liquid / Audio Melt Pool and
Concrete Rain precede SMP. Usu Moonscape remains a separate long-term concept with no bearing on SMP entry. Expanded
Visualizer is already accepted. The cross-backend port-readiness rules remain binding on legacy mode ports; N6.7 governs
explicitly Vulkan-only new content. Their contracts: `Docs/Future_Work/Waveform_Ribbon.md`,
`Docs/Future_Work/Melt_Pool.md`, `Docs/Future_Work/Concrete_Rain.md`, `Docs/Future_Work/Usu_Moonscape.md` (with
`Usu_Blender_Work.md`). **23 Nov 2026 implementation refinement:** existing modes retain OpenGL/native-Vulkan port
parity; the first two *new* modes after the Vulkan-default flip, Melt Pool then Concrete Rain, may be Vulkan-only and
use the N6.7 mesh-shader route without a forced OpenGL twin. N6.7 itself is proved first in a focused native harness.
Melt Pool is the preferred first production/artistic consumer; optional Kelp Cathedral in accepted Extruded Bubble may
consume the same service later or opportunistically earlier if independently scheduled, but it is not the mesh-shader
foundation or a prerequisite for Melt. Other mode concepts were dropped on 2026-10-25; the architecture they called for
is the shared step in `Current_Plan.md` §6.

### Usu Moonscape: character/world foundations (deferred until §7.4)

Usu walks, runs, Naruto-runs, skids/falls/gets up and lies down across a round moon under a starscape, with orbit
framing and optional fuzz-tip bloom. Its missing foundations, proven one at a time in offscreen harnesses before
combining (no physics engine, no extra animation clock):

- **S19 → S20:** deterministic validated Blender/glTF bake with provenance-stamped packed assets, then shared
  material/instancing static-mesh rendering. Runtime consumes packed data, not Blender authoring graphs.
- **S21 → S22 → S23:** bounded GPU joint palettes/skinning; logical-time clip sampling/crossfades/masks/additive
  layers/root motion/eye tracks; deterministic secondary-motion springs. Usu static silhouette approval remains a
  separate hard gate.
- **S24:** opt-in felt/sheen/bounded fuzz shells and emitted tips; preserve existing shaders and measure tier costs.
- **S25:** the shared shadows of `Current_Plan.md` §6 (S3D-6). **S27 → S26:** prove world-view projection distinct from
  the photo-plane camera, then seeded sphere/crater/stars and logical travel. Bordered consumers use the shared framed
  camera input/persistence; unframed world travel may differ in projection, never duplicate framed-camera authority.

## 4. Deferred maintenance / product work

- Settings architecture for growth (operator, 19 Dec: "take note of any architectural suggestions you have for our
  settings system to prevent further issues as we add more items"): per-mode slices, writes that declare what they
  change, immutable stored values, one model per mode, migrations at load only, one control registry, no CPU work
  on GUI-process threads, no disk on the GUI thread, SMP's own root, cost contracts as tests:
  [Settings_Architecture_For_Growth](Docs/Future_Work/Settings_Architecture_For_Growth.md).

- Live Settings independent-family projection while an unrelated unsupported key is held: current blocking protects
  whole-snapshot consistency. Reopen only for demonstrated usability/cost, with dependency isolation proved first;
  not a required correctness repair or a reason to weaken unknown-key recovery.

- The process/Studio-local class factories in `rendering/quick/bootstrap.py` and `ui/studio/presence.py` are optional
  cleanup if touched for a real defect. Unlike the repaired per-generation edge receiver, no per-trip growth was
  demonstrated; they are not current Settings blockers.

- Give managed worktrees distinct evidence and scratch junction targets (`tools/artifact_paths.py`).
  Codex worktrees can share the leaf directory name, so the current leaf-based key merges their evidence roots
  and can race first-use junction creation. Preserve existing evidence and update the handover path resolver
  alongside new keys. Until then, use distinct run labels for parallel managed worktrees.

Keep these deferred unless new evidence or an explicit request promotes them:

- ImageWorker lean-spawn entry and residual memory-footprint follow-up;
- `--usage` observer-cost refinement and residual handle-slope attribution;
- remove `SounddeviceBackend`'s unreachable Windows WASAPI selection path after the factory's canonical PyAudioWPatch
  Windows routing; its non-Windows input-device policy also needs an explicit source-selection contract rather than
  silent first-device prioritization;
- Widgets-tab stale position estimates and overfull authored-display planning cost;
- Weather child-edit loading height and low-priority Settings FlowContainer polish;
- surface-preference SSOT cleanup and narrowing broad Qt-test slot-miss suppression;
- Spectrum extreme-viewport smoothness where physical evidence demonstrates a defect;
- installed archive Foundry Windows-diff acceptance;
- wallpaper-feed consolidation only where shared normalization simplifies code without merging cache/scheduling
  authorities; the Settings resume path already uses the strict runtime/dialog destruction barriers.
- shared HTTP all-phase cancellation: `requests.get` can remain inside status/header parsing while a peer trickles
  bytes, despite per-socket timeouts. Body `read1` cancellation does not solve that phase. Prove it with a bounded local
  server before admitting a transport-level correction; retain strict runtime destruction barriers and refuse source
  cache-writer overlap. Do not add private socket cancellation, weaken retirement or claim a hard deadline from read
  timeouts;
- Steam asset-cache/catalog reconciliation if missing-image requests recur: the 2026-10-07 loaded RUN received HTTP 404
  for asset hashes `4b349d51e996` and `3f5b734df3c5`. Resolve the source identities and verify failure backoff before
  changing asset admission;
- bindless/sparse texture extension research only for a concrete consumer and without a permanent duplicate renderer
  path.
- optional long-tail test-oracle cleanup from the completed durability tranche: manually review remaining default-pin,
  source-string and exact-UI-copy advisory candidates only when touched or when they obscure a real contract. Preserve
  deliberate compatibility mappings, goldens, geometry/state oracles, architecture-negative bars and wording contracts;
  do not turn the advisory queues into a standing release blocker or a project-wide rewrite campaign.

### EB composition-lab clean

Clean up scratch and no longer needed files related to labs unless they explicitly help a future visualizer lab
implementation.

### 2.5 SMP: deferred long-term work, not an active milestone (operator, 23 Nov 2026)

SMP requires **renewed operator instruction** after native parity and the flip, the current product’s
substantial QoL review, Melt Pool and Concrete Rain. Completing a prerequisite never starts M0 automatically.
Keep all SMP implementation deferred, including `--smp`, player services, audio adapters, library, desktop profile,
SMTC and skin packages. The [live order](Current_Plan.md) governs current-product work.

Current-product Live Settings is built (L1 to L7, [shared
session](Docs/Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md), reviewed 7 Dec) and independent of
distant player work; future player extensions belong in plan 02 below.

- Start with [plan 02](Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md) for milestone
  order and [M0 re-entry](Docs/Future_Work/ShittyMusicPlayer/Reentry.md) for a new source and evidence inventory.
  Use the Dashboard first. Prove Expanded Media before separating the player profile in this repository.
- Consult [native audio and PCM](Docs/Future_Work/ShittyMusicPlayer/03_PCM_Source_and_Native_Core_Seams_2026-11-09.md)
  for playback and output-device changes. Endpoint controls alone establish no decoded audio path.
- Keep [the full-player brief and unresolved
  choices](Docs/Future_Work/ShittyMusicPlayer/04_Full_Player_Mock_2026-11-11.md) with the operator’s original
  references. The [future skin extension](Docs/Future_Work/ShittyMusicPlayer/05_Theme_Skin_Studio.md) builds on the
  current-product Theme Studio. Its scope does not enter today’s M4 work.
- Today’s [presentation preflight](Docs/Guardrails/Presentation_Change_Preflight.md) protects reusable Media,
  Visualizer, Edit and native host boundaries. Add no speculative player machinery to meet it. Keep current
  capture checks in [D1 validation](Docs/Tasks/Validation.md).

### Remaining non-code organization

- The dated-reports review is the plan's item 6 box (one owner).

### Qt distance-field antialiasing set through the environment (moved from the 6 Dec foundations audit, 11 Dec 2026)

`rendering/quick/bootstrap.py:391` sets `QSG_DISTANCEFIELD_ANTIALIASING` through `os.environ` (commit `395341905`).
It is an upstream Qt configuration variable, not a new application configuration channel, but it affects all Quick
text and conflicts in spirit with the no-environment-variable rule. Not decided: evaluate it against that rule and
visual acceptance; do not claim a visual regression from source alone. Admission follows section 1.

## 5. Boundary

This is not a changelog or a completed-work register. When a deferred item lands, move its durable contract to the
appropriate current authority and remove it from this file. Retired/rejected work is routed through Historical Bugs and
source control, not kept here as a museum list.

### Shared widget glyph reveal / developer captures: R38 follow-up (not closed)

The physical action-handoff watch item lives in `Current_Plan.md` §5 (R38). The global Edit-only glyph handoff (existing
session first, then existing command) remains required across all families; no new edit model or repaint/polling
service. Diagnostic `\` capture is source/diagnostic only and requires native evidence of custom GL pixels before
treating it as an accepted substitute for Snipping Tool. The UI presentation transition is not acceptance.

### Release catalogue/showcase work — explicit request only

Deferred by the operator on 28 October: animated catalogue reconciliation, visualizer showcases and catalogue
loop/metadata proof (formerly RM1–RM3), plus the Blinds Flat publication endpoint investigation (SC2). Do not maintain
or regenerate these automatically after graphics changes. Reopen only on an explicit request. Guided-setup stills are
maintained per `Docs/Reference/Guided_Setup.md` (audited 2026-10-31).

### EB vectorised logical simulation (deferred by the operator, 2026-10-31)

The last measured lever on Extruded Bubble's frame age. Under the calibrated game-like load the logical tick is
~4.2 ms and holds the GIL ~38% of the time, which stalls the render and GUI threads. It is pure-Python per-bubble
motion, collision and wake work, and the bit-identical trims are exhausted
(the 29 Oct performance investigation, closed 31 Oct and deleted 11 Dec; in git history. Its measured A/B under the
calibrated `game60`, pre-change `00b00731` against the closed result, medians: HUD age 38.8 → 22.4 ms, publish to
swap 28.4 → 17.4, render-mode 9.1 → 5.0, logical tick 4.9 → 4.2, frames 67.9 → 72.1 fps; the old code reproduced the
operator's ~40 ms). A NumPy structure-of-arrays rewrite is estimated at a
~2 ms tick and ~7-10 ms less frame age (22 → about 13-16 ms). It cannot be bit-identical: collisions are chaotic, so
it needs behavioural proof that reactivity, population, fusion and pop rates are unchanged on recorded music, plus
`tools/visualizer_live_check.py --load game60` evidence. The operator chose not to risk it now; reopen only on an
explicit request.

### EB glass at the surface: the surround approach (parked 19 Dec 2026)

The operator accepted Codex's shader-only fill "for now" (19 Dec). If the glass's fill near the surface is reopened,
the measured alternative is a surround: a source for the bent views that leave the frame. The measurement worktree's
findings, kept on the local branch `park/eb-glass-surround` (`51e176a8d`, tools and report only, no product change):
- On input 1055 the surface bubble's untrusted views leave through the top edge (upper half) and the left edge (left
  side), with a fade band between; none points toward the eye. The normal bubble's upper-left crescent falls back the
  same way, so the exit edge alone does not separate the two.
- A world-aligned cube surround (six face passes plus `PrefilterStep`) can reuse `eb_probe_backdrop.frag` with scoped
  `uProbeMode` 0 and the face rotations: no new program key, no record change, and it covers views toward the eye. A
  camera-oriented 2D surround needs its own program key mapped to the backdrop's state like `SAME_STATE`; today
  `settings_values` skips every `SAME_STATE` program when the variant is clear, which would have to become near-layer
  only.
- Bit-identity: keep `seen = mix(here, behind.rgb, behind.a * lit)` and branch only where `behind.a < 1`; the small
  bubble share (`1 - lit`) stays `here`. Any bent-view fallback source changes the normal bubble's crescent, so a gate
  must be zero on even water; a detail gate sits close to speck-level detail and is fragile.
- Unmeasured risks: the probe's shafts are analytic where the frame's are marched; the surround has no kelp or specks;
  coarse texels weaken `behindSoft`'s bright-hold weighting over the ripple band.

### Orthographic camera projection — removed 5 Nov 2026 (operator), not deferred

The former "optional EB Orthographic appearance parity" entry is withdrawn: Orthographic was removed from the whole
project ("its awful everywhere"). Perspective is the only projection for EB, Waveform and all future 3D modes;
there is nothing to reopen here.

## Moved from the plan, 5 Dec 2026

Ideas and no-consumer items taken out of `Current_Plan.md`. Admit one back only with a named consumer.

- Circle selector for direction controls (operator, 22 Nov; much later, with the Studio work): Bubble's gradient
  direction and the other direction controls use the circular `DirectionMapper` / `DirectionChoiceMapper`
  (`ui/widgets/visual_controls.py`) adapted for Qt Quick, with custom positions and, where it makes sense, a two-node
  "pie" range. Defaults stay as now; the Settings spec system owns the values.
- Metal scenes (N0.3): run the three native harness scenes on Metal when a Metal machine is available; the product has
  no Metal target.
- Dispatch-total bound (N3.3 L3): only each dimension of a compute dispatch is bounded, not the product of three
  admitted group counts (2.8e14 groups, a device timeout from an owner bug). Bound the product at admission and per
  record, refused at its edge, with a GPU-free test.
- Storage-image zeroing in bands (N3.3 L4): `compute_passes.cpp` zeroes a storage image from one host `QByteArray` of a
  whole slice on the render thread (up to 256 MiB). Upload zeros in bands of rows from one bounded block, and decide
  whether `UsedAsTransferSource` stays on every storage image.
- Harness readback ban (N3.3 L5): a test that no module under `rendering/`, `widgets/`, `core/` or `ui/` calls
  `NativeMode.read_storage` or `storage_data` (the harness's only), with its control.
- N6.4 Photo-textured shells and planes with real depth: low potential until a consumer (a transition or a mode built
  round the user's photos).
- N6.5 The opt-in deformable sheet: low potential until a consumer.
- N6.6 Lightning, procedural bolt geometry and its light: low potential until a consumer (one effect).
- N6.9 Render scale and temporal resolve (operator, 7 Dec: "put it off as a future primitive that a new mode can adopt
  or an existing one can make use of if needed later"; asked as DLSS/DLAA or FSR in place of Neon Lake's MSAA). A
  heavy mode draws below its card's resolution, and a temporal pass reconstructs it at full size (or anti-aliases at
  1.0x). FSR 3.1 first (MIT, compute shaders on any vendor's GPU and on Linux, a native-AA mode); DLSS/DLAA at most an
  optional NVIDIA backend on the same inputs (RTX-only, NVIDIA's runtime, device extensions at the core's device
  creation). Most of the work is the inputs: motion vectors for music-driven geometry and the camera, depth, projection
  jitter, and a reactive mask for glow, shafts and reflections (the ghosting risk on fast audio changes). Not an MSAA
  swap: at 1.0x it saves little (MSAA's cost is traffic and resolve, not shading); the gain is the lower render scale,
  which is lossy (stills to the operator), and FSR 1 (spatial only) needs anti-aliased input. Neon Lake's 8.3 exact
  cuts come first.
- Studio shape instrument extras (operator's call): a pop-out larger canvas; Spline Curve's layer nodes and Voxel
  Sphere's zone boundaries on the same instrument; Shift axis lock, snapping and double-click reset.
- `tools/flicker_test.py`'s Widgets-tab `setup_ui_only_*` modes patch `widgets_tab_media.build_visualizers_ui`, which no
  longer exists, so they fail at `getattr` before measuring.
- Production never calls `engine_lifecycle.cleanup` (the terminal path is `stop(exit_app=True)` and its barrier
  finalization); only tests reach it. A change to one terminal path must check the other.
- Dead evidence references (`tools/artifact_migration.py refs` lists them): `logs/evidence_chest/08_*` in
  Historical_Bugs R-53 to R-62 and several `.artifacts/evidence` folders cited by the Ribbon docs. Prune or mark
  historical.
- Extruded Bubble drift family revisions are process-global (`extruded_bubble_drift_log._REVISIONS`), so two identical
  replays in one process publish different labels; a per-runtime counter would remove the trap.
- A takeover fade completes on the publication edge only: with no publication (displays off) an expand or collapse in
  flight waits and the coordinator refuses requests as busy.
- An ordinary root's initial fade starts from the family's `Behavior` (the OSD's 1150 ms), so it animates 1 to 0 and a
  same-turn `set_fade_opacity(1.0)` is skipped; fix at `OrdinaryWidgetPresentationHost._adopt_item`.
- `tools/overhead_baseline.py` renders render nodes on a bare host and never sees `DisplayScene.qml`; scene dormancy is
  proven by the QObject census instead.
- `tests/test_visualizer_expansion_overlays._render` relies on the native hidden host's offscreen frame waiting for
  the GPU (it called `glFinish` on the old GL host, whose unthrottled frames made uploads wait 40-390 ms and
  time-based animations jump). Untested: prove it (frame timing across a texture upload) or finish frames
  explicitly.
- The overlays' Edit placeholders ("Preset Name", "Track Title", "Artist") are fixed English words.
- Archive Foundry's close joins a read-only worker for up to 10 s on the GUI thread (bound the join or detach the
  result).
- A display move back to a display whose Visualizer shell already exists replays the 3D control hint (the transfer
  reuses the retained root and does not re-project `controlHintShown`); fix at the transfer edge.
- Usu Moonscape (eventual): a long-horizon character/world vertical (`Docs/Future_Work/Usu_Moonscape.md`, Blender work
  `Docs/Future_Work/Usu_Blender_Work.md`); the static silhouette approval stays a separate hard gate, and the
  foundations S19-S27 (asset bake, skinning, animation graph, secondary motion, felt/fuzz, world-view projection, sphere
  world/starscape) plus S3D-6 are proved first.
