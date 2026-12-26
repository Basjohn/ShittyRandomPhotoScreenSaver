# SRPSS | Current Plan

**Every plan, subplans included, starts with a rough summary and an index (operator, 16 Dec 2026).** A plan without both
is not finished being written. How: [live plan
policy](Docs/Guides/Documentation_Maintenance.md#live-plan-and-task-checklists); `python tools/plan_index.py --fix FILE`
writes the index.

## Summary

This plan orders all live SRPSS work: the screensaver, the Dashboard, their widgets and the music visualizers. Work runs
in this order: primitives for the existing modes (10), product fixes and quality of life (11), appearance and themes
(14), then new modes (12). Vulkan performance (8), switch gaps (6) and Studio latency (13) run alongside. Before the
player comes a full audit of the code (14b). Loose defects and checks are listed by scope below the order. The music
player's (SMP) audio core is built beside them, the player itself after them (15), and accepted reactivity stays closed.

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

- The music player (SMP) is admitted since 23 Dec, step 15 below. [Plan
  02](Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md) owns its decisions and order.

## 0. Scope and rules

### Rules

- One Settings/capability/CUSTOM/render/lifecycle owner and the sole Visualizer logical clock.
- No new floor, capture/DSP, renderer-side simulation, timers/polling or camera-following replacement populations.
- Preserve authored presets and the operator's changes to defaults (accepted as made, mutable, never test-pinned), the
  stored Bubble references, accepted timings, parallel work and strict retirement barriers.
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

- Follow current operator assignments. Work is given to roles; [one
  table](Docs/Guides/Orchestrator_Handbook.md#which-model-takes-which-role) says which model takes which.
- Before dispatch, check remaining usage and inspect open worktrees and journals. Usage cut-offs, checkpoints and the
  handoff are owned by the
  [Orchestrator_Handbook](Docs/Guides/Orchestrator_Handbook.md#5-usage-limits-cut-offs-and-session-changes); the roster
  is there too.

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
- Debian WSL2 runs are the lead's call, no question needed, and few: they are very slow and heavy (operator, 18 and 23
  Dec; owner: `Docs/Guardrails/Linux_Compatibility.md` section 7).

### Accepted baseline (not live work)

- Accepted: original Bubble, Extruded Bubble, Neon Lake (`shockwave_grid`), Oscilloscope, Spectrum/Rainbow Ghost, Voxel
  Sphere (`sphere`), source routing, transitions and Foundry launch buttons.
- Reopen an accepted area only for a concrete new defect; deferred or unadmitted work belongs in `Future_Work.md`.
- Historical recovery IDs, completed gates and rejected mechanisms belong in source control or their focused
  historical/investigation docs, not in this working plan.

### Architecture checklist

- `Docs/Reference/Architecture_Checklist.md`: the AC-13 remainder and AC-14 are boxes in
  [Hygiene](Docs/Tasks/Hygiene.md). Nothing else in it is admitted until it appears here.

### Packaging

- Ownership and build-output rules: `Docs/Guides/GitHub_Remote_Build.md`, including `release/gitpack` and batch
  receipts. What the next requested batch checks is in the Watchlist's [frozen release
  gate](Docs/Tasks/Watchlist.md#frozen-release-gate-operator-scheduled).

## 1. Order of work (strict)

- **Where it stands (25 Dec, night):** 5.2.1 is public since 24 Dec, Concrete Rain included. **No further product build
  without the operator's word,** and none while a significant bug is open ([the
  rule](Docs/Guides/Orchestrator_Handbook.md#7-hard-limits-the-lead-keeps)); core and audio module builds go on as the
  work needs them. Not seen in any built product: a resize with DLSS or FSR, the Visualizer without a Media card, the
  Steam switch, the Theme Studio's window (its Vulkan picture reads back blank), the installers, the Linux packages. In
  main and waiting for the operator `[~]`: [Concrete Rain](Docs/Tasks/Design/Concrete_Rain.md), Neon Lake's [Crescent
  Gap](Docs/Tasks/Design/N4_k_Shafts.md#two-light-sources), the [Theme Studio](Docs/Tasks/Design/Theme_Studio.md), the
  layout slots' previews, layout loads that keep the windows ([QoL](Docs/Tasks/QoL.md)), the Settings pages' alignment,
  Extruded Spectrum's shadow and Sphere's fragments.
- **Finished work goes to main the same hour** (operator, 23 Dec: "we've been holding too much back from merging
  lately"), after the lead's look and its narrow tests. Only a change to an approved look is shown to the operator
  first.
- **While the operator was away (26 Dec, night; back since noon):** the lead and the Visual Auditor judged for them,
  could merge and push, and owed them one comparison of the theme shadows. So the lead and the Visual Auditor decide
  together, the dark themes' shadows and the near-black panels included; everything that passes both looks and its tests
  is merged and pushed. Still their word alone: what is closed (the ice on the bubbles, the glass), reactivity, sound, a
  product build. Kept ready for their return: the shadows before and after, four pages
  (`.artifacts/evidence/settings/20261226_dark_shadows_series/`).
- **What waits for an answer from the operator (never nag):** whether each bubble also starts clear and freezes as it
  rises (on a yes: an own Studio setting, old ice never regrown); a page of general lessons from Concrete Rain, offered;
  pictures without a reaction yet (Crescent Gap, the slots' previews, the Settings pages' alignment, the alley's smooth
  edges, the new sources page, the two opaque Neon Lake looks); whether lamp glints and rain glitter move to a fixed
  scale; crisper wall lettering in Concrete Rain's Preset 2 under VRS; a friend's name on a public page; the silent
  PulseAudio sink on GitHub's Linux machine; with both displays on, one hidden run that moves the Visualizer between
  them. Each measured run on their real sound device needs a yes of its own, at -40 dB or less.
- **The lead's own work now (order agreed with the operator, 25 Dec):**
  - [ ] [The stored reactivity proofs](Docs/Tasks/SideDefects.md#stored-proofs): seven of eight judge again (26 Dec).
        Extruded Bubble's is taken once, right after the ice film's merge.
  - [x] [What each Visualizer costs](Docs/Reference/Benchmarks.md#what-each-visualizer-costs), for Guided Setup's pill
        (26 Dec).
  - [x] The [design of shaders that prepare themselves](Docs/Tasks/Design/Shader_Preparation.md): audited against the
        core and rewritten round a list of what was really asked (25 Dec), and its second audit is answered on the page
        (26 Dec).
- Open defects are in [SideDefects](Docs/Tasks/SideDefects.md). The operator leaves the order to the lead (19 Dec).
  [Settings architecture](Docs/Architecture/Settings_Architecture.md), its guards and cost contracts, gates every step
  that touches settings, new primitives' controls included; the [primitive
  rules](Docs/Reference/Primitives.md#what-keeps-a-primitive-cheap-and-rich) gate every new shape.
- **Who works on what:** two builders, one for the player and one for visual and general work (operator, 23 Dec), and in
  the week after 25 Dec a third for code only, without 3D tests or captures (operator, 24 Dec; the lead runs those for
  it). Since 26 Dec the native core has a line of its own beside it, under the same condition. At most three do real
  work at any time (operator, 26 Dec), so the free line that stands higher in this list starts first and the rest wait.
  Auditors, captures and runs do not count. Each new task in a slot goes to a fresh successor with the last one's
  handover page. The order in each slot is the lead's, agreed with the operator on 25 Dec. If the week's usage runs
  ahead, the player's slot pauses first, for it is the last step of this plan.
  - *Visual and general,* one heavy visualizer job at a time:
    1. [x] The ice on the bubbles and in their joins is the one of 23 Dec again, off in every preset (operator, 26 Dec:
           "The first image is better than all the work any of you have done"). Its look is
           [closed](Docs/Tasks/Design/N6_8_Frost.md#handover): no change without the operator's word.
    2. [ ] [The ice's whole scene, rough](Docs/Tasks/Design/N6_8_Frost.md#whole-scene-first): the sheet with its gap and
       rays, the [lumps](Docs/Tasks/Design/N6_8_Frost.md#lumps-not-shards) and the preset's water, each in its simplest
       form. The operator sees it at that point. Six rounds built (branch `worktree-agent-a40fcb30a7cf1f6e4`, off in
       every preset; the minimum bar is `20261226_light_everywhere` in
       `.artifacts/evidence/visualizers/extruded_bubble/ice`, the operator's words on it: a big step the right way, not
       the finish. Its rule for all light here: the sun lies on the whole surface, everywhere, and is only brighter
       where it stands): one place from every side since the fifth, ice with light in it since the sixth. The seventh
       gave it weight, the mock's fall of light and pale lumps; the eighth closed the ice over the whole surface with
       the sun behind it, from every angle, but it reads as rock or silk (Visual Auditor 5 of 10, the lead 7). The ninth
       draws the plates and ridges as real bodies with mesh shaders and [makes the shared mesh work better on the
       way](Docs/Tasks/Design/N6_7_Mesh.md#the-ice-its-second-use), core changes included (operator, 26 Dec: it was
       always meant so; the height map gave folds and stays only as the thin ice behind them), first in a small study
       (26 Dec: the first round that reads as sea ice; lead 6, Visual Auditor 3.5, who is right: flat cards with
       knife-cut edges). Now a few great, thick, overlapping masses with melted rims, their relief made in the mesh
       stage and looked at before any light; then clear ice by the light bent through each body, gaps that glow, and a
       ceiling that goes on into the haze. Then the shafts from the leads, disturbed water round the lumps, currents.
       Verdicts, numbers and order: `AUDIT.md` and `BRIEF_round_seven.md` in
       `.claude/worktrees/agent-a40fcb30a7cf1f6e4/.artifacts/evidence/visualizers/extruded_bubble/ice/20261226_whole_scene_six`,
       the look at the form in `20261226_whole_scene_seven` beside it; the operator's words to the builder of round
       three: `AUDIT.md` in `20261226_whole_scene_three` in
       `D:/Temp/Scratch/SRPSS/worktrees/agent-aaf26b65c29e849f1/evidence/visualizers/extruded_bubble/ice`. Not merged:
       its code gets one audit when the look stands.
    3. [ ] The ice, the part that spoils the whole most first, until the preset stands, with [what the milky ice took
       along](Docs/Tasks/Design/N6_8_Frost.md#handover) (bubbles that look bare, the lanterns' light on the ice);
       [standing crystals](Docs/Tasks/Design/N6_8_Crystals.md) among them (not in main before the core prepares mesh
       pipelines ahead, [step 7](Docs/Tasks/NativeCoreOneBuild.md)), the break-up last.
    4. [ ] A bubble's [dissolve into the surface](Docs/Tasks/VisualImprovements.md#the-boxes) (box 13), and with it the
       [bubble before the lens](Docs/Tasks/SideDefects.md) that covers half the view on a loud beat: one glass, one
       film.
    5. [ ] [Border Studio's Showcase page](Docs/Tasks/QoL.md).
    6. [ ] Smoke Signals' new design, only once the ice is finished.
  - *The native core, a job always in it* (operator, 26 Dec: core builds are always fine when they are a real gain; the
    core is to be improved and refined, which is why it was built). Each change is built when it is ready and waits for
    no other; [what a change of the core owes](Docs/Guides/Orchestrator_Handbook.md#core-changes):
    1. [x] [Steps 2 to 6](Docs/Tasks/NativeCoreOneBuild.md): in main since 26 Dec (ABI 90 and 91).
    2. [x] [Step 7](Docs/Tasks/NativeCoreOneBuild.md): mesh pipelines made ahead, and the six things the shaders'
           preparation needs (ABI 92, 26 Dec: a cold first start of Rain Slick holds the window 49 ms, before 335).
           What its audit asked before the first list is in main too (ABI 93, 26 Dec).
    3. [x] The count of what a frame does (the [drawing core's audit](Docs/Audits/Code_Audit_Native_Core_2026-12-24.md),
       6), and what it proves: a transition's frame no longer checks its whole program (7, with 14's first cut). In main
       since 26 Dec (ABI 94). The same build cures a hang in NVIDIA's driver: DLSS starting on one window's device while
       the next display's was being made could stop both for good, on any NVIDIA card with two displays (52 devices made
       beside it: none hangs, no frame is only enlarged). The compile threads keep their usual priority: at the lowest
       one a list made as many frames late beside a playing Visualizer (68 and 68 of some 3,300, before 68 and 85).
    4. [x] [What the ice asks of the mesh pass](Docs/Tasks/Design/N6_7_Mesh.md#what-the-core-learns-next): it stands
           alone, its time is told for each pass, a depth-only first run, a texture and values for each triangle. In
           main since 26 Dec (ABI 95), read by an auditor. With it DLSS is no longer on offer where the driver lacks
           what it needs.
    5. [ ] Exact cuts where the heavy modes spend most: Rain Slick's stones first (2.1 of 5 ms at 4K, worked out anew in
       every frame), then [the candidates](Docs/Tasks/Performance.md#8v-vulkan-path). The lead times each before and
       after; the picture stays the same. With them [the upscalers that do not
       save](Docs/Tasks/Performance.md#upscalers-that-do-not-save): DLSS and FSR do not make Extruded Bubble or Concrete
       Rain lighter, DLSS makes them heavier (measured twice, 26 Dec).
    6. [ ] What is left of a [resize](Docs/Tasks/NativeCoreOneBuild.md#beside-step-1): a slow drag that costs 1.1 to 1.6
           ms a frame more (1d), and the one long frame that makes the settled feature (35 to 45 ms with DLSS).
    7. [ ] A transition is seen from its first frame (the audit's 3: its clock with the shaders' lists, then the photos
       that are copied whole).
    8. [ ] The native checks' halves that compare with the old stage (12, about 1,500 lines), with `tools/gl_reference/`
       (27 files, 5,700 lines) and their tests, after the ice is merged, because two labs are its builder's (the [Python
       audit](Docs/Audits/Code_Audit_Python_2026-12-24.md), C2 steps 3 and 4). With them the code that stored pixels:
       `--store` in `native_stream_player.py`, `--layers P` in `native_record_identity.py`, `reactivity_plan.py` and
       `reactivity_store.py`, layer P in `recordings.json` and `record.py`, their tests, and the
       [guide's](Docs/Guides/Fast_Reactivity_Baselines.md) sections 10, 14.2, 17 D and 18.
  - *Code only, interface and Python:*
    1. [x] [Looking at a Visualizer's page in Settings](Docs/Tasks/QoL.md) does not choose it (26 Dec).
    2. [x] [Guided Setup says how heavy each Visualizer is](Docs/Tasks/QoL.md), and what it asks besides (operator, 25
       Dec).
    3. [x] [Concrete Rain's small controls](Docs/Tasks/Design/Concrete_Rain.md) and its darker pipe (26 Dec).
    4. [x] The dark themes' [shadows that could not be seen](Docs/Tasks/SideDefects.md) (26 Dec): every one is clear
       now, eight near-black themes got lighter panels for it, and closed buckets and group titles keep their whole
       edge.
    5. [~] [Idle or Pause](Docs/Future_Work/Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec) for a Visualizer
           while nothing plays (operator, 26 Dec; decision 22), with its one question in Guided Setup: in main since 26
           Dec, the operator has yet to see it. The player's open Settings use the same thing later.
    6. [~] [Shaders prepare themselves ahead](Docs/Tasks/Design/Shader_Preparation.md), the app's side: in main since 26
           Dec, both parts (6.5 and 12.4 seconds of compiles became 0.3 and 0.4), with the strip in Settings and the
           line on the card, which the operator has yet to see. A list made at one size and scale serves every other.
           Left before the next public release, in the page's eight steps: the whole list on an idle machine (36
           minutes, the lead's, last of all because every change of the core makes it stale), then `--check` in the
           release build.
    7. [x] [A Qt object is never ended by a background thread](Docs/Tasks/SideDefects.md#qt-ends-on-a-worker) (R-318, in
           main since 26 Dec): six groups of the app's objects had no owner, and three older ones; a test names the
           next.
    8. [ ] The Python audit's C5, D3 and B5.
  - *The player's audio core:*
    1. [x] The audit's [last step (g)](Docs/Audits/Code_Audit_Audio_Core_2026-12-24.md): in main since 26 Dec.
    2. [~] The searching job for damaged files (the same page, E1): in main since 26 Dec. Its first long search went
           through 1.97 million files and found three faults in FLAC and ALAC, all mended. The next search has to come
           out empty before the core ships in every product with step 5.
    3. [ ] Quiet evenings.
    4. [ ] One fixed level of every song for the Visualizers.
    5. [ ] [FFmpeg leaves all
       products](Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md#ffmpeg-leaves-srpss).
    6. [ ] HE-AAC, last of the formats.
  - *Beside them, now:* [ ] [the GPU on the System Stats card, and a GPU figure for any clock](Docs/Tasks/QoL.md). Moved
    up 25 Dec (operator: useful to every user, and to them in place of the Task Manager's). In main since 26 Dec: the
    card's row, and the figure in the performance text and the usage log. The same rows over a
    fullscreen Visualizer, a user's choice, are in main `[~]` and wait for the operator's look. Left: AMD and Intel.
  - *Workhorse, between the visual slot's heavy runs:* Voxel Sphere's gloss in lines and its single blocks for tracer
    and voice are in main, to be judged by the operator ([box 14](Docs/Tasks/VisualImprovements.md#the-boxes)); then
    [Sphere's stored proof](Docs/Tasks/NativeModes.md#sphere-proof), some night. After the ice film is merged: all
    shader packs baked without Direct3D and Metal (`PACKS_BY_BACKEND` in `tools/regen_qrc.py`).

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


- [ ] **10 — Primitives, each with its proof preset** (operator, 16 Dec: every planned primitive comes before another
  new mode). Built and in main `[~]`, each with what is left on its own page: the wet ground of real stones in
  Waveform's Rain Slick (N4.d with [N6.7's mesh shaders](Docs/Tasks/Design/N6_7_Mesh.md#stones-its-first-use); its cost
  at 4K is owed), Neon Lake's [Rainfall Echo](Docs/Tasks/Design/N6_1_Surface.md) and [Crescent
  Gap](Docs/Tasks/Design/N4_k_Shafts.md#two-light-sources), Extruded Bubble's [Abyssal
  Lanterns](Docs/Tasks/Design/N4_m_Lights.md) (4K cost owed), and Shadow Theatre and Canopy Cut ([N4.h's open
  steps](Docs/Tasks/Design/N4_h_Shadows.md#open-steps-in-order)). Kelp Cathedral (N6.2) is done. **Under way: Extruded
  Bubble's ice (N6.8)** (operator, 23 Dec: "a very valuable goal"), to its mock; then [Smoke
  Signals](Docs/Tasks/Design/N6_3_Smoke.md) anew (N6.3). Then the rest: [the dependency map and each primitive's
  checklist](Docs/Tasks/Design/README.md), the [visual targets](Docs/Tasks/Design/Mockups.md), the [proof
  presets](Docs/Tasks/Design/ProofPresets.md). N6.2's retained-mesh validation and cost wait for a consumer that sends a
  mesh. Require host parity and Studio acceptance before artistic integration. **Every primitive's gains are offered to
  the older presets as uplift** (operator, 17 Dec: "many of your changes could provide visual uplift for older presets,
  this will be true for all primitives going forward"). A primitive closes with a box naming what each older preset
  could take from it. **Parity+** (operator, 22 Dec: "If it is an objective improvement it is always welcome"): older
  presets take such a gain once the Visual Auditor passes it, and the operator sees before and after WebPs. How it is
  done without tangling the spec: [one control for each
  gain](Docs/Tasks/Design/README.md#how-a-primitives-gains-reach-the-other-presets).
- [ ] **8 — General Vulkan performance watch.** Track shared presentation and per-frame cost in [8.V and
  8.0](Docs/Tasks/Performance.md). Investigate repeatable stalls or regressions alongside affected work. Controls and
  primitives take priority. Retain Extruded Bubble (8.4), Neon Lake (8.3), settings and GPU gates and the [native
  checks](Docs/Tasks/NativeChecks.md) for later performance work. **21 Dec:** the [waste
  audit](Docs/Tasks/Vulkan_Waste_Audit.md) of the Vulkan path and the native core is closed: nine findings landed (Neon
  Lake 25-40 % less on the card, Night Water 19, Ember Drift's glass up to half the frame), Kelp's small triangles tried
  and left; the bubbles' lens past the frame's edge is kept in every preset (operator, 21 Dec).
  - [ ] **6 — Switch gaps** alongside step 8. Reconcile prefetch coverage with measured misses before moving work.
    [Measure GUI stalls and retained mesh cost](Docs/Tasks/Switches.md).
- [ ] **13 — Studio essentials only.** Keep the remaining
  investigations in [Studio latency](Docs/Tasks/StudioLatency.md). Standalone Settings cadence is on hold.
  Do not gate controls, Vulkan work or isolated primitive proofs on these measurements.
- [ ] **11 — Product fixes and QoL.** [Deliver the quality of life round](Docs/Tasks/QoL.md).
  Include overlay glyphs and theme roles. Keep 8.19 Decay wobble operator-gated after QoL and before new modes.
- [~] **14 — Appearance.** The window corners, the Theme Studio, Style Overrides on the Themes page and Guided Setup's
  theme choices are in main, waiting for the operator (23 Dec). [Verify material density and
  borders](Docs/Tasks/Materials.md), then [Complete material work, M4 and Theme Studio](Docs/Tasks/Appearance.md). What
  is left there: the last proof across themes; and the roles nothing draws, for the format's next version. The older
  theme pairs, both Foundries, the Theme Sorter and the generators are gone (24 Dec, in main; closes with the ordered
  build).
- [ ] **12 — New mode.** [Finish Concrete Rain](Docs/Tasks/NewModes.md): the last or second-last Visualizer mode,
      "depending on our results" (operator, 22 Dec). Melt Pool is deferred: Concrete Rain already passed the fidelity it
      aimed for ("No reason to go backwards").
- [~] **14b — A full audit of the code, once the helpers have wound down** (operator, 23 Dec: "a full architectural,
      structural, duplication and dead code audit with extra emphasis on items that would make SMP smoother/easier/fit
      in better without breaking any existing functionality or fidelity and feel free to act on them if we have free
      slots with the appropriate level of reasoning"). Starts when at most two or three helpers run; before SMP's steps
      5 to 11. What the player needs of the app first is in
      [Hosts 8.0](Docs/Future_Work/ShittyMusicPlayer/Hosts.md).
  - Begun 24 Dec: the Python side, in an extra slot the operator opened for the night ("we'll safely checkpoint/handoff
    shrink back to 2 Extras + Auditor/Runner when I next respond"). The
    [report](Docs/Audits/Code_Audit_Python_2026-12-24.md) is in main with the lead's order of building; batch 1 (slow
    tests, dead modules, tabs that change at once) and [the application kernel](Docs/Architecture/Application_Kernel.md)
    (A1, A2, audited) are in main, and so is batch 3, the duplicates (B4, B1, B2, B3, B6), with the Steam switch that
    governs all four Steam cards. Since the morning of 24 Dec the extra slot is open again for code and audit work, on
    one condition of the operator: no 3D tests and no captures in it, because those are what loads the computer; what
    draws in 3D the lead runs. Batch 2 is in main: the old Python and OpenGL stage is out of the product (what the
    native checks still read of it is `tools/gl_reference/`), the members nobody calls are gone, and nine sets of copies
    have one owner each. The older theme pairs are being taken out there now. A3 (the Visualizer hears from the media
    runtime itself, with or without a Media card) and A5 (each product described once, `core/product.py`) and A4 (the
    Visualizer's own host interface) are audited and in main. **The native side was read on 24 Dec** (operator: "let's
    get that C++ Audit done and documented, Audits don't use many system resources and it could expose more valuable
    items"), by two readers who wrote none of it, reading only:
    - the drawing core: [read, 24 Dec](Docs/Audits/Code_Audit_Native_Core_2026-12-24.md), eighteen findings and the
      lead's order of building. Nothing in it crashes or loses data for a user. In main: the resize with DLSS and FSR,
      the transitions' files through one reader, the capture's cold compile, the start's upscaler probe, the old spike
      gone. What is next stands in the core's line of section 1; the shader packs without the third for Direct3D and
      Metal follow once the ice is merged (the switch stands ready).
    - the audio core: [read, 24 Dec](Docs/Audits/Code_Audit_Audio_Core_2026-12-24.md), sixteen findings. What could be
      loud, hang, or ask for too much memory is mended and in main (ABI 12); what is left stands there as boxes, most of
      it with the player's own process.
  - Two readers on extra reasoning, apart: the Python side (owners, layers, duplicates, settings, widgets) and the
    native cores with their shaders and tools. They start from what is known: the [SMP
    audit](Docs/Audits/SMP_Plan_Audit_2026-12-22.md), the unused code the [doc
    sweep](Docs/Audits/Docs_Sweep_2026-12-22.md) lists, the open [side defects](Docs/Tasks/SideDefects.md).
  - SMP first: what must outlive the displays and has no owner of its own; one seam for who plays the music and one for
    where the Visualizers hear it; profiles and the switch between Dashboard and SMP; panels that move and swap; what a
    second product would copy instead of share.
  - Every finding names its proof (who calls it, who reads it, what a removal changes), its gain and its risk; the lead
    decides the order. Then built one area at a time in a worktree, in small commits: no change to behaviour, reaction,
    cadence or stored settings, pictures identical to the pixel where drawing is touched, no guard or cost contract
    loosened, dead code deleted and not parked.
- [ ] **15 — The music player (SMP), after the steps above; its audio core now** (operator, 23 Dec: "an extra reasoning
  agent can build that, test it, build more while other agents handle earlier tasks"). [Decisions and
  order](Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md#decided-by-the-operator-23-december-2026).
  Nothing of it is in a Screensaver or Dashboard build until the operator calls it production ready. No sound leaves the
  operator's machine and no output device is opened without a yes for that one run
  ([rules](Docs/Future_Work/ShittyMusicPlayer/Verification.md#0a5a-the-operators-sound-and-drives)).
  - [x] Steps 0 and 1: the core's design page; the empty core built on GitHub for both systems; proof that ordinary
    builds do not contain it.
  - [~] Step 2: sound, in main and proven in memory (23 Dec): the decoders with FFmpeg as judge, volume, dither, our own
    resampler, both systems' outputs on pretended devices, the limiter, and the small test player the operator uses
    (`python tools/smp_player.py`). APE and the odd files of two test sets are in too. HE-AAC comes last, WMA is
    out. Owed: [the first runs on a real
    device](Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#owed-on-a-real-device), each with the operator's
    yes.
  - [ ] Step 3: gapless joins, ReplayGain, fades and the
    [equalizer](Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#the-equalizer) are in main `[~]`, and so are
    the [speakers and
    upmixing](Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#the-speakers-one-stage-behind-the-ring) and the
    ring (24 Dec, ABI 10; nobody has heard the speakers yet). Open: quiet evenings, exclusive mode on a real device,
    loudness for songs without tags.
  - [~] Step 4: the Visualizers hear it, with today's reaction
        ([figures](Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#what-the-visualizers-hear)). In main since
        24 Dec, proven in memory; nothing in the products asks for it until the music's own process does (step 5). Open:
        every song at one level for them, whatever the ear is given, from the one measurement of the song.
  - [ ] Steps 5 to 11: after the steps above.

### Step 13

Use the [13.2t reproduction and validation checklist](Docs/Tasks/StudioLatency.md).

Use agent-runnable source harnesses for all active measurements, with core builds only.

## Related work by scope

Use remaining capacity after the work above. Follow the order inside each checklist. Shared architecture: N3's
leftovers are in [NativeCore](Docs/Tasks/NativeCore.md); N4 and N6 follow step 10's [dependency
map](Docs/Tasks/Design/README.md).

- [~] **The operator's visual improvements of 22 December** ([list, words and
  boxes](Docs/Tasks/VisualImprovements.md)): all built but Smoke Signals' new design, one size for the context menu's
  glyphs and the digital clock's distance from its frame.
- [~] Voxel Sphere's musical zones (operator, 22 Dec): small places all over the ball answer their own part of the
  music, the voice has places of its own ([how, and its known costs](Docs/Reference/Sphere_Visualizer.md)). Audited 7
  for looks and 7 for reaction after eleven rounds. Next: less of the ball may brighten in one frame, no stub at the
  lower outline, the voice clearer in Voxel Bloom and Glass Current.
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

- Re-baseline captures run when appropriate without asking, on an idle system (operator, 19 Dec).
- O starts or stops a 3D visualizer's auto-rotate (operator, 19 Dec; `rendering/runtime_input.py`).

####################
ADDITION & SIDE QUEST BOX Never Remove This Box. Restore It If Removed. Only Remove Contents As you place them in the
active plan as real live checklist targets.
####################
Reactivity Issues:
General Issues:
###################
