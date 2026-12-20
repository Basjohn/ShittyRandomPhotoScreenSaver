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
  The upscaler's next step is Extruded Bubble's whole-scene upscale at DLSS Quality, taken now beside (3) (operator, 19
  Dec afternoon: nothing waits on the settings work; a harness stage control until the settings row exists): measured to
  net about 3.8 ms median and 13 ms p90 where the bubbles come close (Upscalers guide, the prototype's order: an Auto
  Rotate Kelp take first, then jitter, depth, camera motion vectors and the evaluate). **Where it stands (19 Dec ~22:00;
  paused for the operator's format and system restore, `handoff.md`):** the upscalers are accepted (operator, 19 Dec:
  DLSS "seems good running live", DLSS and FSR approved): Render Method's Native | DLSS | FSR at Quality (ABI 69-79,
  [Upscalers_DLSS_FSR](Docs/Guides/Upscalers_DLSS_FSR.md)); its last box, P5 (the frozen product ships the runtimes and
  licences), has its tooling merged and is `[~]` until the full build proves it. ABI 80 bounds the hidden host's frame
  wait (Tooling 5) and an open hidden host no longer hangs process exit. Settings proposals 10, 8, 5, 3 and 1 with 4
  (steps 1-3) are merged: step 3 (19 Dec ~21:30) puts the write path, memos, prepared steps and activation on slices and
  deletes the flat model, which closes the click stall (cold preset 23.6 to 8.0 ms, cold mode 24.2 to 6.1 ms, prepared
  4.6 to 2.9 and 7.1 to 3.9 ms; the doc's Step 3 built) and the Show On Hover and both Rainbow side defects. **20 Dec
  (after the restore):** the Auditor read steps 2 and 3 together; its three must-fix findings are fixed with guards
  (non-Spectrum modes borrow Spectrum's stored analysis split again, an orbit save labels a section canonical only when
  it was, the slice memo keeps its input frozen; [the step 3
  notes](Docs/Future_Work/Settings_Architecture_For_Growth.md#1-a-slice-per-mode)), four smaller ones are in
  SideDefects; the chunked full suite on main is done: every red is fixed or passed alone, and its side defects are
  fixed (their root: 103 evidence files tracked under the ignored `.artifacts/` gave every worktree a real evidence
  folder). The full build of 20 Dec is in: Windows Screensaver, Dashboard and installers, the Linux Dashboard (after the
  packager learned to ship every file the native manifest lists) and P5 proven (the upscalers guide). The WSL2 check
  passed after re-provisioning (`scripts/linux/wsl_provision.sh`; the Linux Screensaver is never built: screensavers
  cannot work properly on Wayland, operator 20 Dec). **Next, in order (20 Dec):** (a) done 20 Dec (the audit's four
  findings: a partial composite refused, one owner each for the preset overlay and the stored Rainbow pair, the mirrors
  agree with their members); (b) done 20 Dec (proposal 2, [its
  section](Docs/Future_Work/Settings_Architecture_For_Growth.md#2-writes-declare-what-they-change): the prepared steps
  follow every write of their inputs, the Settings exit compares only the changed slices, the overlays publish only when
  their inputs changed; step 4 measured and not worth building); (c) proposal 6, one control registry, after 2 since its
  declarations carry 2's dependencies; alongside (b)-(c), Box 4's Phase 2 remainder by the Workhorse with the Auditor
  reading each batch (`owner_render_parity`'s worker scene, `onboarding_preview_foundry`, the eight test files, then the
  GL hosts deleted and the suite's wall-time review); (d) box 10a; (e) Linux FSR parity (Linux_Plan B), after (c) or
  when a lane is idle; then box 10's primitives. The 3D Quality page is accepted as built, Auto included (operator, 19
  Dec late: "We can leave Auto with the current visual design improvements"); its cards no longer flash windows at a
  Settings open (R-310). O starts or stops a 3D visualizer's auto-rotate (operator, 19 Dec). **Resume (20 Dec ~05:30;
  operator: work every remaining step and defect in the best order, stop only when the next task is a new primitive,
  then leave a detailed handoff):** the full build of `f9f1a8fe8` is in (every job green). (c) proposal 6's remainder
  (its guard test, three tidies, three side defects the map found: Extruded Bubble's renderer fallbacks, two dead
  contract functions, a test leaving profiles in `tests_tmp_appdata`) is with the Opus helper on its own branch, for the
  lead to review and merge. Box 4's Phase 2 (batch 4b and 5) is with the Workhorse, the Auditor to read it. 10a: the C++
  frame-phase stamps are built (ABI 81, `5b2520129`), their module building on GitHub; then their live test and a frame
  trace check. (e) Linux FSR: SDK 2.4 ships no Vulkan shader compiler, so the route is our own generator (DXC to SPIR-V
  with samplers at binding 320, reflection, AMD's header format; Linux_Plan's box), proven on Linux in the Debian lane.
  Then the WSL2 Extruded Bubble Kelp check, Small_Changes 4.5's two leftovers, the handoff.
- **Order decided 19 Dec (operator: "I leave the decisions and order to you"; roster: Workhorse Sonnet 5.5 Medium,
  Auditor Sonnet 5.5 High, at most one Opus 5.5 Medium while reliable).** (1) Clear the side-defect and stall list
  ([SideDefects](Docs/Tasks/SideDefects.md), Performance's click box): none of it is settings-shaped, so nothing built
  for it is thrown away by the settings rework. (2) The full build. (3) The settings architecture in full, all ten
  proposals ([Settings_Architecture_For_Growth](Docs/Future_Work/Settings_Architecture_For_Growth.md), promoted 19 Dec:
  proposal 10's cost contracts first, then 5 and 8, 3, 1 with 4, 2 and 6; 9 deferred with SMP (not current work); 7 moot
  once 1-4 land; delete the memos it replaces), lead with the Opus helper. The cost contracts (`CONTRACTS` in
  `tests/test_settings_visualizer_route_write_cost.py`) gate every later step beside the L compares: a step that makes a
  path cheaper lowers its line in the same commit. So does `tests/test_settings_no_disk_on_gui_thread.py` (proposal 8:
  no settings or preset file access on the GUI thread, the dialogs' file actions included). **Box 4, the tools and suite
  onto Vulkan, by its recipe ([Vulkan_Tool_Migration](Docs/Guides/Vulkan_Tool_Migration.md)), re-timed 19 Dec:** Phase 1
  (the Opus helper: the GL hidden hosts and two or three dependents) runs now, beside the defect tail, since nothing
  there touches the hosts and it closes the expanded-card looks; Phase 2's first batch is the settings-related tools and
  tests (the operator's suggestion), done before the settings rework starts so its gates run on the product backend; the
  other batches run beside the rework, each read by the Auditor. The WSL2 check follows the build. **Re-baselines:**
  done 19 Dec (Small_Changes 4.5: every store named and drawn on Vulkan). The named L compares key on the core's inputs,
  not on stored setting names, so the settings work leaves every one identical: they are its behaviour gate, and their
  frozen fixtures go through its load-time migration. **Defects:** the open ones are in
  [SideDefects](Docs/Tasks/SideDefects.md). The chunked full suite of 19 Dec ~10:40 (after the merges) found 25 reds
  whose focused runs had skipped the repo-wide contract tests (policy, owners, artifact paths, plan index, warm units):
  fixed on main, two load-sensitive ones with the Workhorse. Every agent's focused run now includes those contract
  tests. Then the full build.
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

- [ ] **10a — What is left of the operator's small changes (18 Dec), before the next primitive and its preset:** [the
      render thread's frame phases stamped in C++, the Debian WSL2 check of Extruded Bubble with Kelp, the in-process
      suite on Vulkan (box 4) and the reactivity digests' two leftovers](Docs/Tasks/Small_Changes.md); everything else
      the operator listed has landed.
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
