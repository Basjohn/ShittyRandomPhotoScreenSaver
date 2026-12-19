# SRPSS | Current Plan

**Every plan, subplans included, starts with a rough summary and an index (operator, 16 Dec 2026).** A plan without both
is not finished being written. How: [live plan
policy](Docs/Guides/Documentation_Maintenance.md#live-plan-and-task-checklists); `python tools/plan_index.py --fix FILE`
writes the index.

## Summary

This plan orders all live SRPSS work: the screensaver, the Dashboard, their widgets and the music visualizers. Work runs
in this order: primitives for the existing modes (10), product fixes and quality of
life (11), appearance and themes (14), then new modes (12). Vulkan performance (8), switch gaps (6) and Studio latency
(13) run alongside. Loose defects and checks are listed by scope below the order. The music player (SMP) is deferred,
and accepted reactivity stays closed.

## Index

- [How this plan works](#how-this-plan-works)
- [0. Scope and rules](#0-scope-and-rules)
  - [Rules](#rules)
  - [Agents](#agents)
  - [Linux compatibility](#linux-compatibility)
  - [Accepted baseline (not live work)](#accepted-baseline-not-live-work)
  - [Architecture checklist](#architecture-checklist)
  - [Packaging](#packaging)
- [1. Order of work (strict)](#1-order-of-work-strict)
  - [Run order](#run-order)
  - [Step 13](#step-13)
- [Related work by scope](#related-work-by-scope)
- [Conditional work](#conditional-work)
- [Operator execution and evidence rules](#operator-execution-and-evidence-rules)

## How this plan works

Live, ordered work only.

- `[ ]` work remains; `[~]` a candidate exists but is unaccepted (awaiting validation, never an implicit pass).
- Remove completed work; retain only extremely brief, useful native-core reference boxes.
- Durable contracts live in `Spec.md` / `Docs/` (Reference, Architecture, Guardrails, Guides); rejected mechanisms in
  `Docs/Historical_Bugs/`.
- This is not a changelog. Deferred, unadmitted ideas live in `Future_Work.md`.

Follow the [live plan policy](Docs/Guides/Documentation_Maintenance.md#live-plan-and-task-checklists).
Read only the assigned checklist and relevant prerequisites. Section numbers in linked documents are task IDs.

- Accepted reactivity stays closed unless the operator reports a new defect; no music-response changes are admitted.
- An open question a test can answer is a box naming that test; one no test can answer is a
  [Watchlist](Docs/Tasks/Watchlist.md) entry, never a box. Only Winlogon is out of agent reach (operator, 7 Dec).

- [SMP admission](Future_Work.md#25-smp-deferred-long-term-work-not-an-active-milestone-operator-23-nov-2026)
  remains deferred. [Plan 02](Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md)
  owns its future sequence and links the architecture checks.

## 0. Scope and rules

### Rules

- One Settings/capability/CUSTOM/render/lifecycle owner and the sole Visualizer logical clock.
- No new floor, capture/DSP, renderer-side simulation, timers/polling or camera-following replacement populations.
- Preserve authored presets (mutable, never test-pinned), the stored Bubble references, accepted timings, parallel work
  and strict retirement barriers.
- Native core first, Vulkan first: new features, controls, primitives, modes and optimisations put their drawing and
  derived work in the core, not Python, and are Vulkan only; OpenGL stays alive and stable with what it draws today
  ([both rules](Docs/Guardrails.md#non-negotiable-boundaries); operator, 16 and 17 Dec).
- CLI/sidecars, never environment-variable configuration.
- Tests: the smallest meaningful focused checks; no full suite without an operator request or a major architecture
  change. File-isolated execution is opt-in diagnosis, not a routine gate.
- Builds: GitHub native-module builds have standing operator authorization (30 Nov); frozen product builds/installers
  still need a request.
- Visual work is judged on rendered pixels against its target (`Docs/Guides/Visualizer_Visual_Tuning.md`), and any claim
  of "fixed" needs the failure reproduced first.

### Agents

- Follow current operator assignments. The Claude handbook is optional background.
- Before dispatch, check remaining usage and inspect open worktrees and journals. At 5% remaining, stop dispatch,
  preserve work in each journal, update this checklist and write a disposable `handoff.md` with exact resume paths.

- Every agent, before handoff: rereads its owning plan box, inspects its own diff, runs the smallest focused tests plus
  every named negative control, searches callers/owners for a duplicate path, and reports exact changed files and
  evidence; an unresolved assumption is reported instead of guessed through.
- No agent autonomously rewrites storage/lifecycle/concurrency architecture, bulk-deletes or renames a subsystem,
  changes migration semantics, relaxes a proof/tolerance or invents a new SSOT to make a task pass.
- Settings/storage/lifecycle slices get an independent audit of the receipt, with the negative controls rerun, before
  merge.
- This is not a reason to bloat every task or repeat the full suite after every edit.

### Linux compatibility

- [`Linux_Plan.md`](Linux_Plan.md#2-completed-820-milestone-and-residual-follow-up) remains the sole owner of residual
  Linux distribution and narrow provider/functionality work (for example Flatpak/FUSE/release integration or
  provider-specific verification); none of that is a global gate for Settings.
- **Windows continuity at every merged checkpoint, including an interrupted task**, remains binding
  (`Docs/Guardrails/Linux_Compatibility.md` §1, §5, §9).
- New platform-facing work (power, display, input) still ships a basic Linux path or an explicit inert one alongside the
  Windows path, so it never needs its own Linux audit later (operator, 5 Nov).
- Debian WSL2 runs are the lead's call, no question needed (operator, 18 Dec: "You don't need my permission to run the
  WSL2 tests when you choose to"). Displays may be off later: probe them before a run, never assume either way.

### Accepted baseline (not live work)

- Accepted: original Bubble, Extruded Bubble, Neon Lake (`shockwave_grid`), Oscilloscope, Spectrum/Rainbow Ghost, Voxel
  Sphere (`sphere`), source routing, transitions and Foundry launch buttons.
- Reopen an accepted area only for a concrete new defect; deferred or unadmitted work belongs in `Future_Work.md`.
- Historical recovery IDs, completed gates and rejected mechanisms belong in source control or their focused
  historical/investigation docs, not in this working plan.

### Architecture checklist

- `Docs/Reference/Architecture_Checklist.md`: the AC-13 remainder and AC-14 to AC-16 are boxes in
  [Hygiene](Docs/Tasks/Hygiene.md). Nothing else in it is admitted until it appears here.

### Packaging

- Ownership and build-output rules: `Docs/Guides/GitHub_Remote_Build.md`, including `release/gitpack` and batch
  receipts. What the next requested batch checks is in the Watchlist's [frozen release
  gate](Docs/Tasks/Watchlist.md#frozen-release-gate-operator-scheduled).

## 1. Order of work (strict)

- **Operator, 19 Dec ~04:40 (away for some time; displays going off: renders offscreen only, D1 is HDMI and disconnects,
  so no d1_run until displays return):** (1) attempt Extruded Bubble's defocus at reduced resolution and see the results
  (offscreen `native_stream_cost.py` at 4K, 3x before/after sheets). (2) Implement the current FSR and the current DLSS
  ("we don't go for shitty older versions"; DLSS is far superior on this system, so never FSR alone), as optional render
  methods (toggled off at will) for the modes or parts of modes where they lose least (the lead decides the placement;
  Kelp and Waveform suggested), confirmed with no ghosting and minimal loss; the lead acquires the SDK files from
  official sources or the operator's system. This promotes Future_Work N6.9 and Performance 8.10c. Guide:
  [Upscalers_DLSS_FSR](Docs/Guides/Upscalers_DLSS_FSR.md). (3) The settings architecture in full together with the tool
  and test migration, so a few quick tests can run when displays are back, then primitives in a healthy state. Order the
  lead's: defocus first (small, native, one build); in parallel the Opus helper takes the settings architecture after
  migration Phase 1 and the Workhorse takes Phase 2 after the Studio replay, each read by the Auditor; the lead
  researches, acquires and integrates DLSS and FSR in the core (hardest, native). The full build follows the Studio
  replay landing. Re-baseline captures run when appropriate without asking (operator, 19 Dec ~04:50): on an idle system
  (no agent GPU work), after the identity run's Vulkan-only fix and the pairwise branch trim, before the settings
  rework. **Where it stands (19 Dec ~07:00):** (1) done as the defocus sprites' exact cull (pixel-identical, about 4 ms
  off a 4K frame; reduced resolution was not needed). (2) DLSS 310.9.16 and FSR 3.1.6 are in the core (the NGX bridge,
  `upscaler_facts`, `upscaler_benchmark`) and measured at 4K on the RTX 4090; placement by those numbers ships no
  per-layer upscale (Waveform's whole frame is below one DLSS evaluate; Extruded Bubble's opaque layer nets under 1 ms).
  The upscaler's next step is Extruded Bubble's whole-scene upscale (motion vectors, glass and particle masks), after
  the glass run's lossless work (Performance, the glass-run box: 4.5 ms median, 14.4 ms p90 at 4K) and after (3). **In
  flight (19 Dec ~08:15):** the exit fix and the pairwise sets are merged (cc4cd048b, 7931842b7), and settings proposals
  10 and 8 (6e0a10810). The lead's re-baseline batch runs on the idle system from bead-base
  (`.artifacts/scratch/lead/rebaseline.sh`, log `rebaseline.log`): L `--convert` for Bubble, DevCurve, Extruded
  Spectrum, Oscilloscope and Spectrum; Neon Lake (`shockwave_grid`) L and P, Waveform P and Extruded Bubble L and P
  captured with `--replace-backend`; then check each step (a refusal is reported, never forced), commit the stores,
  update Small_Changes 4.5 and Fast_Reactivity_Baselines 11.2. Next: proposal 5 by a fresh Opus helper after the 5-hour
  reset (above 75% one working agent), then 3, 1 with 4, 2 with 6; Phase 2's next migration batches; the glass run's
  lossless work; the full build.
- **Order decided 19 Dec (operator: "I leave the decisions and order to you"; roster: Workhorse Sonnet 5.5 Medium,
  Auditor Sonnet 5.5 High, at most one Opus 5.5 Medium while reliable).** (1) Clear the side-defect and stall list
  ([SideDefects](Docs/Tasks/SideDefects.md), Performance's click box): none of it is settings-shaped, so nothing built
  for it is thrown away by the settings rework. (2) The full build. (3) The settings architecture in full, all ten
  proposals ([Settings_Architecture_For_Growth](Docs/Future_Work/Settings_Architecture_For_Growth.md), promoted 19 Dec:
  proposal 10's cost contracts first, then 5 and 8, 3, 1 with 4, 2 and 6; 9 at SMP; 7 moot once 1-4 land; delete the
  memos it replaces), lead with the Opus helper. The cost contracts (`CONTRACTS` in
  `tests/test_settings_visualizer_route_write_cost.py`) gate every later step beside the L compares: a step that makes a
  path cheaper lowers its line in the same commit. So does `tests/test_settings_no_disk_on_gui_thread.py` (proposal 8:
  no settings or preset file access on the GUI thread, the dialogs' file actions included). **Box 4, the tools and suite
  onto Vulkan, by its recipe ([Vulkan_Tool_Migration](Docs/Guides/Vulkan_Tool_Migration.md)), re-timed 19 Dec:** Phase 1
  (the Opus helper: the GL hidden hosts and two or three dependents) runs now, beside the defect tail, since nothing
  there touches the hosts and it closes the expanded-card looks; Phase 2's first batch is the settings-related tools and
  tests (the operator's suggestion), done before the settings rework starts so its gates run on the product backend; the
  other batches run beside the rework, each read by the Auditor. The WSL2 check follows the build. **Re-baselines
  (operator, 19 Dec: displays off, the cheapest reliable runner), after the build and before the settings work:** no
  agent: conversion judges itself (a run is re-stored named only where every column the old capture judges is identical
  at every input, else it keeps its digests and is reported), so a queued batch runs it and the lead reviews the report
  and 3x sheets of the new P in the morning. Owed: L `--store capture --stored --layers L --convert` for Bubble,
  DevCurve, Extruded Spectrum, Oscilloscope and Spectrum (about 8 min of replay by the stored wall times); P
  `--store capture --stored --layers P --apis vulkan` for Neon Lake (about 20-40 min, `--full --milestone-reason`) and
  Waveform (about 6-12 min). Not again: Extruded Bubble, Neon Lake and Waveform L (18 Dec). First step: the identity run
  starts the Vulkan backend (SideDefects, 19 Dec), which moves Extruded Bubble's variant-b L (it asks for Atmosphere),
  re-captured then. Sphere has no store. The named digests key on the core's inputs (record fields, settings JSON, card,
  block members), not on stored setting names, so the settings work must leave every L compare identical: they are its
  behaviour gate, and their frozen fixtures (stored-section format) go through its load-time migration.
  - **Defect pass (19 Dec, lead), paused for the operator's summary.** Landed on main: the core's per-item shader cache
    (a preset variant change 20-32 -> 7-13 ms), the hidden-host barrier (Waveform's validation round gates again), the
    route letting a left display's item go (1134 -> 162 MB), the Waveform tick's settings epoch (26.7 -> 2.3 us), the
    Vocal-band lane, R-175 closed (the measuring loop's, no product leak), Extruded Bubble's clear-glass rim sliver and
    Lit Glass rim points (shader packs, no GPU regression visible), and two tool defects (`native_stream_cost` starts
    the backend owner; `native_record_identity` refuses an ignored `--settings-file`). Open, in order: (1) the Studio
    paused-edit replay onto `ExactReplay` (Workhorse, read by the Auditor); (2) done 19 Dec: the no-Python stalls are
    Extruded Bubble's GPU cost under game-like load, attributed by visible D1 runs (Performance's box), and the 18 Dec
    260/298 ms pair is a watch (not reproduced twice with its trigger); the Feeds-closing save and `replace_rows` are
    settled. Then the full build. The stores' Vulkan-only gap lands first in the re-baseline; the expanded-card looks
    wait on the migration's Phase 1.
- Live checklist: every open step is its own box; landed boxes are deleted at merge; keep `[~]` validation steps and
  open side defects.
- **Load runs:** game60 at most 10 minutes in total, started by the lead only; agents never start load (invisible
  checks without load, at most 3 min); the operator's own running load is not a load run and is measured under
  (`Agent_Worktree_Rules.md`). Operator, 12 Dec: "if you need load when we don't have any remember we have --game60":
  a take that needs load while none runs uses game60 without a question card.

- Every port and optimisation is proved by one method, `Docs/Guides/Native_Parity_And_Timing_Proof.md` (layers L, P, T,
  C); per-mode tools are named in each mode's own guide.

### Run order

Use the sequence below. Independent checks may run alongside their parent step. Prioritise proven faults.
Keep visible sessions and frozen builds under their existing holds. Measure under available load and record
workload, GPU and CPU clocks in MHz where available, utilisation, frame times and delivered frames together.
Use the system as it is. When simulated load is needed, use the game60 harness. Disclose missing counters.

- [ ] **10a — The operator's small changes (18 Dec), before the next primitive and its preset:** [Vertex Trace and
  cloud drift follow the music, a terrain Smooth brush, the Waveform ribbon's idle speed and gradient blocks, presets in
  the context menu, the suite on Vulkan](Docs/Tasks/Small_Changes.md). After the Kelp Habitat merge, presets 2–7 and the
  debt the merge left.
- [ ] **10 — Primitives, each with its proof preset (operator, 16 Dec: "All the primitives planned are planned before
  Melt Pool").** Started 17 Dec with Kelp Cathedral's: N6.2, then N4.h, then N4.k, held strictly to its goal picture.
  [Follow the dependency map and per-primitive checklists](Docs/Tasks/Design/README.md). Use the [visual
  targets](Docs/Tasks/Design/Mockups.md) and [dedicated proof presets](Docs/Tasks/Design/ProofPresets.md). Close N6.2
  validation and cost checks. Require host parity and Studio acceptance before artistic integration. Include N6.1 and
  meet the N6.8 ice mock goal, then prove [N6.7](Docs/Tasks/Design/N6_7_Mesh.md), before closing. **Every primitive's
  gains are offered to the older presets as uplift** (operator, 17 Dec: "many of your changes could provide visual
  uplift for older presets, this will be true for all primitives going forward"). A primitive closes with a box naming
  what each older preset could take from it. Older presets may change, but only once the operator has accepted the
  change from before and after WebPs; until then they draw as they did. How it is done without tangling the spec: [one
  control for each gain](Docs/Tasks/Design/README.md#how-a-primitives-gains-reach-the-other-presets).
- [ ] **8 — General Vulkan performance watch.** Track shared presentation and per-frame cost
  in [8.V and 8.0](Docs/Tasks/Performance.md). Investigate repeatable stalls or regressions alongside
  affected work. Controls and primitives take priority.
  Retain Extruded Bubble (8.4), Neon Lake (8.3), settings and GPU gates and the
  [native checks](Docs/Tasks/NativeChecks.md) for later performance work.
  - [ ] **6 — Switch gaps** alongside step 8. Reconcile prefetch coverage with measured misses before moving work.
    [Measure GUI stalls and retained mesh cost](Docs/Tasks/Switches.md).
- [ ] **13 — Studio essentials only.** Keep the remaining
  investigations in [Studio latency](Docs/Tasks/StudioLatency.md). Standalone Settings cadence is on hold.
  Do not gate controls, Vulkan work or isolated primitive proofs on these measurements.
- [ ] **11 — Product fixes and QoL.** [Deliver the quality of life round](Docs/Tasks/QoL.md).
  Include overlay glyphs and theme roles. Keep 8.19 Decay wobble operator-gated after QoL and before new modes.
- [ ] **14 — Appearance.** [Verify material density, borders and corners](Docs/Tasks/Materials.md), then [Complete
  material work, M4 and Theme Studio](Docs/Tasks/Appearance.md). Move Style Overrides, include Guided Setup and
  integrate overlay roles. Launch [Theme Studio](Docs/Tasks/Design/Theme_Studio.md) from the theme section with **OPEN
  STUDIO**.
- [ ] **12 — New modes.** [Develop Melt Pool and Concrete Rain](Docs/Tasks/NewModes.md) in that order, once every step
      10 primitive is proven.

### Step 13

Use the [13.2t reproduction and validation checklist](Docs/Tasks/StudioLatency.md).

Use agent-runnable source harnesses for all active measurements, with core builds only.

## Related work by scope

Use remaining capacity after the work above. Follow the order inside each checklist. Shared architecture: N3's
leftovers are in [NativeCore](Docs/Tasks/NativeCore.md); N4 and N6 follow step 10's [dependency
map](Docs/Tasks/Design/README.md).

- [ ] [Resolve reported defects and expanded display gaps](Docs/Tasks/Product.md).
- [ ] [Verify live display moves and Neon Lake editing](Docs/Tasks/Lake.md).
- [ ] [Verify display editing, cursor and media geometry](Docs/Tasks/Display.md).
- [ ] [Verify window corners, presets and visible speed swing](Docs/Tasks/Presets.md).
- [ ] [Run D1 checks and close tooling gaps](Docs/Tasks/Validation.md).
- [ ] [Verify persistence, hygiene and load findings](Docs/Tasks/Hygiene.md).
- [ ] [Resolve audit and Linux credential findings](Docs/Tasks/Audit.md).
- [ ] [Close worker and native substrate gaps through N3](Docs/Tasks/NativeCore.md).
- [ ] [Close N5 mode, background and NF defects](Docs/Tasks/NativeModes.md).
- [ ] [Investigate tooling, Studio replay and layout defects](Docs/Tasks/SideDefects.md).
- [ ] [Address startup, widget legibility and ocean preset](Docs/Tasks/Runtime.md).
- [ ] [Verify Waveform camera, floor and atmosphere](Docs/Tasks/Waveform.md).
- [ ] [Review Bubble rendering and side defect](Docs/Tasks/Bubble.md).

## Conditional work

- [Reopen only on matching evidence](Docs/Tasks/Watchlist.md). Includes physical topology, secure desktop and scheduled
  release verification.
- [Reassess parked native and test findings only on admission](Docs/Tasks/Parked.md).

## Operator execution and evidence rules

Keep details and evidence at their focused owner, this checklist actionable, and `Index.md` / `Spec.md` navigation
current. No memory updates without an explicit request.

####################
ADDITION & SIDE QUEST BOX Never Remove This Box. Restore It If Removed. Only Remove Contents As you place them in the
active plan as real live checklist targets.
####################
Reactivity Issues:
General Issues:
###################
