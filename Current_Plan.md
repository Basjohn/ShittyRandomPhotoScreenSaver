# SRPSS | Current Plan

**Every plan, subplans included, starts with a rough summary and an index (operator, 16 Dec 2026).** A plan without both
is not finished being written. How: [live plan
policy](Docs/Guides/Documentation_Maintenance.md#live-plan-and-task-checklists); `python tools/plan_index.py --fix FILE`
writes the index.

## Summary

This plan orders all live SRPSS work: the screensaver, the Dashboard, their widgets and the music visualizers. Work runs
in this order: primitives for the existing modes (10), product fixes and quality of life (11), appearance and themes
(14), then new modes (12). Vulkan performance (8), switch gaps (6) and Studio latency (13) run alongside. Loose defects
and checks are listed by scope below the order. The music player's (SMP) audio core is built beside them, the player
itself after them (15), and accepted reactivity stays closed.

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

- `Docs/Reference/Architecture_Checklist.md`: the AC-13 remainder, AC-14 and AC-16 are boxes in
  [Hygiene](Docs/Tasks/Hygiene.md). Nothing else in it is admitted until it appears here.

### Packaging

- Ownership and build-output rules: `Docs/Guides/GitHub_Remote_Build.md`, including `release/gitpack` and batch
  receipts. What the next requested batch checks is in the Watchlist's [frozen release
  gate](Docs/Tasks/Watchlist.md#frozen-release-gate-operator-scheduled).

## 1. Order of work (strict)

- **Where it stands (23 Dec, afternoon):** [Concrete Rain](Docs/Tasks/Design/Concrete_Rain.md)'s live faults and Neon
  Lake's [Crescent Gap](Docs/Tasks/Design/N4_k_Shafts.md#two-light-sources) are mended and in main `[~]`: the operator
  tried Concrete Rain live and its corrections are under way. **Fresh Screensaver, Diagnostic and Dashboard builds**
  (operator: "Build them") are finished, from `b4df0f279`, with their installers in `release/gitpack`, and are in the
  release gate above `[~]`; what main gained after that commit is not in them. **The next build waits for the operator's
  own word** (23 Dec: "when I am genuinely satisfied with current code", probably after Concrete Rain and the ice):
  nobody schedules or starts one before. This is about the products only: native core and audio module builds go on as
  the work needs them. The [Theme Studio](Docs/Tasks/Design/Theme_Studio.md) and Canopy Cut's ninth round are in main
  `[~]`. Open defects are in [SideDefects](Docs/Tasks/SideDefects.md). The operator leaves the order to the lead (19
  Dec). [Settings architecture](Docs/Architecture/Settings_Architecture.md), its guards and cost contracts, gates every
  step that touches settings, new primitives' controls included; the [primitive
  rules](Docs/Reference/Primitives.md#what-keeps-a-primitive-cheap-and-rich) gate every new shape.
- **Who works on what (operator, 23 Dec): two builders**, one for SMP and one for visual and general work; auditors and
  runs do not count, and each new task in a slot goes to a fresh successor with the last one's handover page.
  - *SMP:* the limiter and the small test player are in `[~]` (`python tools/smp_player.py`, the operator's own ears are
    its first real device). Now
    [APE](Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#monkeys-audio-judged-not-written), then the [odd
    files](Docs/Tasks/SideDefects.md) of two test sets, the equalizer, [speakers and
    upmixing](Docs/Future_Work/ShittyMusicPlayer/03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#speakers-upmixing-and-headphones),
    the Visualizers' ring and Python's wake-up, each with a fresh builder. [FFmpeg leaves all
    products](Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md#ffmpeg-leaves-srpss) after
    that.
  - *Visual and general:* Extruded Bubble's ice ([design](Docs/Tasks/Design/N6_8_Frost.md)); then what the operator's
    live test of Concrete Rain asks for; Smoke Signals' new design, only once the ice is completely finished; Concrete
    Rain's [6e](Docs/Tasks/Design/Concrete_Rain_Handover.md#6e-step-by-step); then shaders that prepare themselves
    ([QoL](Docs/Tasks/QoL.md)).
  - *Ending with what they hold:* the showcase tool's card faults, and Extruded Spectrum's shadow with Sphere's
    fragments.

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


- [ ] **10 — Primitives, each with its proof preset (operator, 16 Dec: "All the primitives planned are planned before
  Melt Pool", deferred since).** Kelp Cathedral (N6.2) is done (18 Dec). N4.h's harness is done; next its two pictures
  ([open steps](Docs/Tasks/Design/N4_h_Shadows.md#open-steps-in-order)). **Then the wet ground** (lead, 22 Dec): N4.d
  with Waveform's Rain-Slick Floor and N6.1 with Neon Lake's Rainfall Echo, because Concrete Rain is the first new mode
  and stands on both. **N6.7's mesh shaders come forward into it** (operator, 22 Dec: "Why not draw the pebbles etc with
  mesh shaders? The current work relying on textures is extremely far"): the ground is real stones and the floor plane
  is the water they stand in ([the design](Docs/Tasks/Design/N6_7_Mesh.md#stones-its-first-use)). `[~]` 22 Dec: built
  and in Rain Slick; its cost at 4K is owed. `[~]` 22 Dec: N6.1's field and Neon Lake's Rainfall Echo (Preset 7) are
  built ([what remains](Docs/Tasks/Design/N6_1_Surface.md)). `[~]` 22 Dec: N4.k's Crescent Gap (Preset 8) is built with
  separate beams, an eclipsed Moon and real light on the water ([what
  remains](Docs/Tasks/Design/N4_k_Shafts.md#two-light-sources)). `[~]` 22 Dec: N6.3's smoke and Waveform's Smoke Signals
  (Preset 13) are built as moving sheets instead of a volume ([the design](Docs/Tasks/Design/N6_3_Smoke.md)); Concrete
  Rain's steam takes the same two files. `[~]` 22 Dec: N4.m's Abyssal Lanterns (Extruded Bubble's Preset 12) is merged,
  audited 7 against its plate and 8 on its own ([what remains](Docs/Tasks/Design/N4_m_Lights.md)); its 4K cost is owed.
  Then the rest. [Follow the dependency map and per-primitive checklists](Docs/Tasks/Design/README.md). Use the [visual
  targets](Docs/Tasks/Design/Mockups.md) and [dedicated proof presets](Docs/Tasks/Design/ProofPresets.md). N6.2's
  retained-mesh validation and cost wait for a consumer that sends a mesh. Require host parity and Studio acceptance
  before artistic integration. Include N6.1 and meet the N6.8 ice mock goal before closing; **the ice is under way since
  23 Dec** (operator: "a very valuable goal"), after Canopy Cut's [ninth
  round](Docs/Tasks/Design/N4_h_Shadows.md#canopy-cut-ninth-round). **Every primitive's gains are offered to the older
  presets as uplift** (operator, 17 Dec: "many of your changes could provide visual uplift for older presets, this will
  be true for all primitives going forward"). A primitive closes with a box naming what each older preset could take
  from it. **Parity+** (operator, 22 Dec: "If it is an objective improvement it is always welcome"): older presets take
  such a gain once the Visual Auditor passes it, and the operator sees before and after WebPs. How it is done without
  tangling the spec: [one control for each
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
- [~] **14 — Appearance.** The window corners are done (22 Dec, [1.9](Docs/Tasks/Materials.md)); the Theme Studio, Style
  Overrides on the Themes page and Guided Setup's theme choices are in main (23 Dec), waiting for the operator. One
  agent may take this step alongside step 10 (lead, 22 Dec): it barely touches the Visualizers. [Verify material density
  and borders](Docs/Tasks/Materials.md), then [Complete material work, M4 and Theme Studio](Docs/Tasks/Appearance.md).
  Move Style Overrides, include Guided Setup and integrate overlay roles. Launch [Theme
  Studio](Docs/Tasks/Design/Theme_Studio.md) from the theme section with **OPEN STUDIO**.
- [ ] **12 — New mode.** [Finish Concrete Rain](Docs/Tasks/NewModes.md): the last or second-last Visualizer mode,
      "depending on our results" (operator, 22 Dec). Melt Pool is deferred: Concrete Rain already passed the fidelity it
      aimed for ("No reason to go backwards").
- [ ] **14b — A full audit of the code, once the helpers have wound down** (operator, 23 Dec: "a full architectural,
      structural, duplication and dead code audit with extra emphasis on items that would make SMP
      smoother/easier/fit in better without breaking any existing functionality or fidelity and feel free to act on them
      if we have free slots with the appropriate level of reasoning"). Starts when at most two or three helpers run and
      the operator's builds are out; before SMP's steps 5 to 11.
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
  - [ ] Step 2: the decoders and the memory output are in main (23 Dec): WAV, AIFF, FLAC, MP3, Opus, Vorbis, ALAC,
    WavPack and our own AAC-LC, judged by FFmpeg on both systems. Under way: volume, dither, resampler, then the Windows
    and Linux outputs, proven in memory; no device is opened. HE-AAC comes last, WMA is refused by name.
  - [ ] Step 3: gapless joins, exclusive mode on a real device, equalizer, ReplayGain, fades.
  - [ ] Step 4: the Visualizers hear it, with today's reaction.
  - [ ] Steps 5 to 11: after the steps above.

### Step 13

Use the [13.2t reproduction and validation checklist](Docs/Tasks/StudioLatency.md).

Use agent-runnable source harnesses for all active measurements, with core builds only.

## Related work by scope

Use remaining capacity after the work above. Follow the order inside each checklist. Shared architecture: N3's
leftovers are in [NativeCore](Docs/Tasks/NativeCore.md); N4 and N6 follow step 10's [dependency
map](Docs/Tasks/Design/README.md).

- [ ] **The operator's visual improvements of 22 December** ([list, words and boxes](Docs/Tasks/VisualImprovements.md)):
  the Voxel Sphere's flicker first (it can hurt), its tracer and fragments, the Pause glyph, Extruded Spectrum's cast
  shadow, Shadow Theatre, Rain Slick, Smoke Signals and Crescent Gap.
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
