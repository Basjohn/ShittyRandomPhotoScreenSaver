# SRPSS | Current Plan

## Summary

This plan orders all live SRPSS work: the screensaver, the Dashboard, their widgets and the music visualizers. New
primitives are deferred; what stands is corrected, made cheaper and offered to older presets (10, 8). Beside it run
product fixes and quality of life (11), appearance (14) and the player's audio core (15), whose player comes last. The
lead clears dead code out of that player's way (14b). Accepted reactivity stays closed.

## Index

- [How this plan works](#how-this-plan-works)
- [0. Scope and rules](#0-scope-and-rules)
  - [Accepted baseline (not live work)](#accepted-baseline-not-live-work)
- [1. Order of work (strict)](#1-order-of-work-strict)
  - [Run order](#run-order)
- [Related work by scope](#related-work-by-scope)
- [Conditional work](#conditional-work)

## How this plan works

- `[ ]` work remains; `[~]` a candidate exists but is unaccepted, never an implicit pass. A landed box is deleted in its
  merge. This is no changelog: contracts live in `Spec.md` and `Docs/`, rejected mechanisms in `Docs/Historical_Bugs/`,
  unadmitted ideas in `Future_Work.md`.
  [Policy](Docs/Guides/Documentation_Maintenance.md#live-plan-and-task-checklists).
- Read only the assigned checklist and what it needs. Section numbers in linked documents are task IDs.
- An open question a test can answer is a box naming that test; one no test can answer is a
  [Watchlist](Docs/Tasks/Watchlist.md) entry. Only Winlogon is out of our reach.

## 0. Scope and rules

- The binding rules are in [Guardrails](Docs/Guardrails.md) and [Settings
  architecture](Docs/Architecture/Settings_Architecture.md); who works, how work is briefed, audited, merged and built
  in the [handbook](Docs/Guides/Orchestrator_Handbook.md); how a drawn change is proved in the [proof
  guide](Docs/Guides/Visualizer_Proofs.md); what gates a new shape in the [primitive
  rules](Docs/Reference/Primitives.md#what-keeps-a-primitive-cheap-and-rich).
- One Settings, capability, CUSTOM, render and lifecycle owner, and the sole Visualizer logical clock. No new floor,
  capture, DSP, timer, polling or camera-following population. What is only drawn (water, smoke, drifting pieces) may be
  simulated in the core.
- No agent rewrites storage, lifecycle or concurrency architecture on its own, bulk-deletes or renames a subsystem,
  changes a migration's meaning, loosens a proof or invents a second owner to make a task pass. An assumption that
  cannot be settled is reported, not guessed through.
- [`Linux_Plan.md`](Linux_Plan.md) alone owns what is left for Linux; none of it holds up Windows. New platform-facing
  work ships its Linux path, or an explicit inert one, beside the Windows path.

### Accepted baseline (not live work)

- Accepted: Bubble, Extruded Bubble, Neon Lake (`shockwave_grid`), Oscilloscope, Spectrum and Rainbow Ghost, Voxel
  Sphere (`sphere`), source routing, transitions and the Foundry launch buttons. Reopened only for a concrete new
  defect.
- **The ice is closed** (operator, 27 Dec): corrections and blatant performance faults go on, the rest is
  [deferred](Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026). The floes' light is never touched. The least
  it may look like is `f6_own_12` in `.artifacts/evidence/visualizers/extruded_bubble/ice/20261226_light_everywhere`.

## 1. Order of work (strict)

**Where it stands.** 5.2.1 is public since 24 Dec, Concrete Rain included. **5.2.2 is built and waits for the operator
to publish it** (29 Dec). On `main` since, in no build: what is captured on a sound device of another rate is brought to
48 kHz (66 stored stretches of eight modes the same to the bit), and Transitions on the common controls. **No product
build until the operator orders it** ("No full build yet", 29 Dec). Not tried: a real device that does not run at 48
kHz, the installers, sound, a real lock, the Linux packages, and Settings opened and closed over the running saver on
Display 1 (`visualizer_live_check.py --settings-session`). **The next product build after it, and every trial of a built
product, waits for the stable point** (operator, 28 Dec: a version in which hardly anything but the player and QoL still
moves, so that a build is not expected to break [the
rule](Docs/Guides/Orchestrator_Handbook.md#7-hard-limits-the-lead-keeps)). Until then the app is tried from source.

**The way there** (the lead's order, 28 Dec; the boxes below say what each is):
1. What is built lands: Settings' pages and material, the limiter, the Visualizer's full display, the cut of the tests.
2. What still reshapes the app: Gmail, Steam and Transitions onto the settings' description; the rest of the
   Visualizer's owner, the Alt controls with it; one build of the drawing core with all that waits for one. Beside it
   the audio core's last parts and the slowest tests. **Next, once what runs has landed (operator, 29 Dec): what is left
   of the audio core, side defects, and lingering dead code, the last with care; the order is the lead's.** Landed on 29
   Dec: the audio core's probe and its own defects, panning, a theme change three times as short, the fullscreen
   overlays, Page Curl's start. In small boxes, next: a damaged MP3 frame alone falls silent; the tags beside FFmpeg's
   reading; the thread checker over the newer half of the audio core; the Visualizer's owner, "The place", with the Alt
   controls.
3. What a user meets: side defects first, then the top of QoL, and every `[~]` judged.
4. **The stable point:** the hidden runs of [Validation](Docs/Tasks/Validation.md) from source, the list of shaders,
   then the build and its trial.
5. The player from step 5 on, with quality of life beside it.

Not seen in any built product yet: a resize
with DLSS or FSR, the Visualizer without a Media card, the Steam switch, the Theme Studio's window, the installers, the
Linux packages.

**How the slots are filled** ([roster](Docs/Guides/Orchestrator_Handbook.md#1-roles-and-roster)): **two builders and one
auditor** (operator, 29 Dec), and the lead; extra effort for core-level tasks only. In each line the box that stands
higher starts first. Every second task comes from the interface line. The week runs at full pace until 95 % of its
usage, [a soft brake](Docs/Guides/Orchestrator_Handbook.md#7-hard-limits-the-lead-keeps): save, plan, and one full
build if `main` is clean.

- **The lead's own:**
  1. [ ] **[Dead code](Docs/Tasks/DeadCode.md)** (operator, 27 Dec: worth far more than the plan had it): it
     clears the ground for the player. It fills all the time the lead has beside orders, audits and merges, and holds up
     no builder.
  2. [ ] [Raised parts of Settings without the material](Docs/Tasks/SideDefects.md#material-audit) (operator, 28 Dec):
     every page looked at, buttons and folding heads first.
  3. [ ] Every `[~]` that only waited for the operator's look is judged by the Visual Auditor and the lead: what passes
     is closed, what does not becomes a box. Among them: [Concrete Rain](Docs/Tasks/Design/Concrete_Rain.md), [Crescent
     Gap](Docs/Tasks/Design/N4_k_Shafts.md#two-light-sources), the [Theme Studio](Docs/Tasks/Design/Theme_Studio.md),
     the slots' previews and layout loads ([QoL](Docs/Tasks/QoL.md)), the Settings pages' alignment, Extruded Spectrum's
     shadow, Sphere's fragments and [line gloss](Docs/Tasks/VisualImprovements.md#the-boxes), the dark themes' shadows,
     System Stats over the fullscreen Visualizer, [Idle or
     Pause](Docs/Future_Work/Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec), the strip that tells shaders
     are being prepared, the new sources page, the two opaque Neon Lake looks.
  4. [ ] Night Mode is judged from the loudness of its three pairs; Vocal Boost gets one strength from its trial, or is
         dropped.
  5. [ ] All shader packs baked without Direct3D and Metal (`PACKS_BY_BACKEND` in `tools/regen_qrc.py`): the switch
         stands ready.
  6. [ ] [Sphere's stored proof](Docs/Tasks/NativeModes.md#sphere-proof), some night.
  7. [ ] Before the next public release: the whole [list of shaders](Docs/Tasks/Design/Shader_Preparation.md) made on an
     idle machine (36 minutes, last of all, because every change of the core makes it stale), then `--check` in the
     release build.
- **Visual,** one heavy visualizer job at a time. Box 3 goes to a builder; 1 and 2 are looks and so the lead's own,
  built while the operator is there to see them, with the dead code in between:
  1. [ ] Corrections and enhancements of the primitives that stand, each on its own page: Rain Slick's
     [stones](Docs/Tasks/Design/N6_7_Mesh.md#stones-its-first-use) (two small faults), Shadow Theatre's shadow edges and
     brown slab, Canopy Cut's stand, Rainfall Echo in orbit and in long silences, and what older presets can take from
     newer ones.
  2. [ ] A bubble's [way into the surface](Docs/Tasks/VisualImprovements.md#the-boxes) (box 13) stands in Ice Passage;
     where else is the lead's choice by the Visual Auditor's comparison. With it the [bubble before the
     lens](Docs/Tasks/SideDefects.md) that covers half the view on a loud beat, and the highlight one leaves behind
     there.
  3. [ ] [Border Studio's Showcase page](Docs/Tasks/QoL.md).
- **Interface, side defects and quality of life:**
  1. [~] [System Stats comes back on hover](Docs/Tasks/SideDefects.md#stats-hover) over the fullscreen Visualizer
         (operator, 27 Dec). Built, waiting for the operator's eye.
  2. [ ] The improvements a user would feel most, in the order at the top of [QoL](Docs/Tasks/QoL.md).
  3. [ ] [The GPU's row on the System Stats card](Docs/Tasks/QoL.md) for AMD and Intel.
  4. [ ] [The slowest tests](Docs/Tasks/Hygiene.md).
- **The cores** ([what a change of the core owes](Docs/Guides/Orchestrator_Handbook.md#core-changes)); the picture stays
  the same, the lead times each before and after, and what counts is 4K:
  1. [~] [HE-AAC](Docs/Future_Work/ShittyMusicPlayer/07_HE_AAC.md#the-order-of-commits), last of the formats: v1 and v2,
     its stereo too (28 Dec, audited, on `main` with its builds). Left: the lead hears it beside the mono. The patents
     are settled and read no further.
  2. [ ] Concrete Rain's [street kept on the disk](Docs/Tasks/Design/Concrete_Rain_Handover.md#left-open). Nothing may
         get worse than today.
  3. [ ] Extruded Bubble's shafts where no light falls (Ice Passage's dearest step, 1.9 of 4.4 ms) and kelp behind rock
     ([the candidates](Docs/Tasks/Performance.md#8v-vulkan-path)).
  4. [ ] What is left of a resize: a slow drag that costs 1.1 to 1.6 ms a frame more, and the one long frame that makes
     the settled feature (35 to 45 ms with DLSS) ([Performance](Docs/Tasks/Performance.md)).
  5. [ ] What a transition at the app's start still waits for ([side defect](Docs/Tasks/SideDefects.md)).
  6. [ ] The player's core: a trial of a small [Vocal
     Boost](Docs/Future_Work/ShittyMusicPlayer/03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#speakers-upmixing-and-headphones)
     without any AI model, by one amount for the whole song.

### Run order

The steps keep their numbers, because other pages name them.

- [ ] **10: primitives.** New ones are [deferred](Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026)
  (operator, 27 Dec); what stands is corrected and enhanced ([each checklist](Docs/Tasks/Design/README.md), [visual
  targets](Docs/Tasks/Design/Mockups.md), [proof presets](Docs/Tasks/Design/ProofPresets.md)). **Every primitive's gains
  are offered to the older presets** (operator, 17 and 22 Dec: "If it is an objective improvement it is always
  welcome"): they take one once the Visual Auditor passes it, and the operator sees before and after WebPs. How: [one
  control for each gain](Docs/Tasks/Design/README.md#how-a-primitives-gains-reach-the-other-presets).
- [ ] **8: performance** ([8.V and 8.0](Docs/Tasks/Performance.md)), with **6: switch gaps** and Extruded Bubble (8.4),
  Neon Lake (8.3), the settings and GPU gates and the [native checks](Docs/Tasks/NativeChecks.md).
- [ ] **13: Studio essentials only** ([Studio latency](Docs/Tasks/StudioLatency.md)). Standalone Settings cadence is on
      hold.
- [ ] **11: product fixes and quality of life** ([QoL](Docs/Tasks/QoL.md)). 8.19 Decay wobble comes last and only on the
  operator's word, because it moves with the music.
- [~] **14: appearance.** [Material density and borders](Docs/Tasks/Materials.md), then [what is left of materials, M4
  and the Theme Studio](Docs/Tasks/Appearance.md): the last proof across themes, and the roles nothing draws, for the
  format's next version.
  - [ ] **Settings' Smoked and Frosted have no material that answers to their name: the lead failed at it** (operator,
        29 Dec: "Complete failure"). Asked for: buttons and boxes in which Glass, Acrylic, Frosted, Mica and Smoked can
        be told apart, thematic, in the flat raised style. Glass and Mica were liked. Smoked and Frosted took five
        rounds of guesses, and none was good: pale milk and white wisps, soft drifts ("a lump of light"), etched ferns
        and waves, then Glass made darker and Mica made larger ("you just copied the others I sighted for inspiration").
        Frosted is again as it was, Smoked the plain dark pane; neither is what was asked for. Not taken up again unless
        the operator asks; then it begins with what smoke and frost look like, not with another variant. Pictures and
        notes: `.artifacts/evidence/settings/20261229_materials/AUDIT.md`.
- [ ] **12: new mode.** [What is left of Concrete Rain](Docs/Tasks/Design/Concrete_Rain.md). Melt Pool is deferred.
- [~] **14b: the audit of the code before the player** (operator, 23 Dec). Read and largely built: the [Python
  side](Docs/Audits/Code_Audit_Python_2026-12-24.md), the [drawing
  core](Docs/Audits/Code_Audit_Native_Core_2026-12-24.md) and the [audio
  core](Docs/Audits/Code_Audit_Audio_Core_2026-12-24.md); what is open stands in [Dead code](Docs/Tasks/DeadCode.md),
  the lead's first own work, and in their boxes. What the player needs of the app first: [Hosts
  8.0](Docs/Future_Work/ShittyMusicPlayer/Hosts.md). That page holds the rules for what is deleted.
- [ ] **15: the music player (SMP),** after the steps above; its audio core now. [Decisions and
  order](Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md#decided-by-the-operator-23-december-2026)
  own its steps. Nothing of it is in a Screensaver or Dashboard build until the operator calls it production ready.
  - [~] Sound (steps 2 and 3) and what the Visualizers hear (step 4) are in main, proven in memory. Owed: [the first
    runs on a real device](Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#owed-on-a-real-device), the
    lead's, softly and shared; the speakers, right by measure and heard by nobody; one level of every song for the
    Visualizers, whatever the ear is given.
  - [x] **The core is examined properly** (operator, 28 Dec): run part by part, in memory and on the operator's device,
    and held against what chapter 03 and the design promise. [26 of its 30 parts are
    built](Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#the-count); what is missing is named there. The
    readers of the files' formats were run and not read again.
  - [ ] What is missing of the core, one at a time. A file's title, artists and picture are
    [built](Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#what-a-file-says-of-itself) `[~]`. Vocal Boost's
    strength is settled by measuring (operator, 28 Dec), the beat map waits for the player, the network for radio.
  - [ ] The player starts at -10 dB the first time, later where it was left (lead, 27 Dec, from the operator's own run).
  - [ ] Steps 5 to 11.

## Related work by scope

Use remaining capacity after the work above, in the order inside each checklist.

- [~] [The operator's visual improvements of 22 December](Docs/Tasks/VisualImprovements.md): left are Smoke Signals' new
  design (deferred) and the digital clock's distance from its frame.
- [~] Voxel Sphere's musical zones ([how, and its known costs](Docs/Reference/Sphere_Visualizer.md)). Next: no stub at
  the lower outline, the voice clearer in Voxel Bloom and Glass Current.
- [ ] [Reported defects and expanded display gaps](Docs/Tasks/Product.md).
- [ ] [Live display moves and Neon Lake editing](Docs/Tasks/Lake.md).
- [ ] [Display editing, cursor and media geometry](Docs/Tasks/Display.md).
- [ ] [Window corners, presets and visible speed swing](Docs/Tasks/Presets.md).
- [ ] [Display 1 checks and tooling gaps](Docs/Tasks/Validation.md).
- [ ] [Persistence, hygiene and load findings](Docs/Tasks/Hygiene.md).
- [ ] [Audit and Linux credential findings](Docs/Tasks/Audit.md).
- [ ] [Worker and native substrate gaps](Docs/Tasks/NativeCore.md) and [mode, background and NF
      defects](Docs/Tasks/NativeModes.md).
- [ ] [Side defects](Docs/Tasks/SideDefects.md).
- [ ] [Startup, widget legibility and ocean preset](Docs/Tasks/Runtime.md).
- [ ] [Waveform camera, floor and atmosphere](Docs/Tasks/Waveform.md).
- [ ] [Bubble rendering and side defect](Docs/Tasks/Bubble.md).

## Conditional work

- [Reopen only on matching evidence](Docs/Tasks/Watchlist.md): physical topology, secure desktop, scheduled release
  verification (what the next requested build checks: its [frozen release
  gate](Docs/Tasks/Watchlist.md#frozen-release-gate-operator-scheduled)).
- [Parked native and test findings](Docs/Tasks/Parked.md), only on admission.

####################
ADDITION & SIDE QUEST BOX Never Remove This Box. Restore It If Removed. Only Remove Contents As you place them in the
active plan as real live checklist targets.
####################
Reactivity Issues:
General Issues:
###################
