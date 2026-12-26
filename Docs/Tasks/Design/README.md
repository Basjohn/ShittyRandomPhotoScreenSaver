# Disposable implementation checklists

## Summary

The index of the disposable implementation checklists that break the primitive catalogue, integrations and appearance
work into reviewable changes. It gives the dependency order for the step 10 demonstrations, names the parked sheets, and
holds the shared proof every primitive sheet follows. Enduring rules move to their owner and the sheets are pruned at
completion; no second progress log is kept here.

## Index

- [Scope and status](#scope-and-status)
- [Dependency order](#dependency-order)
- [How a primitive's gains reach the other presets](#how-a-primitives-gains-reach-the-other-presets)
- [What the first primitive taught](#what-the-first-primitive-taught)
- [Shared proof for primitive sheets](#shared-proof-for-primitive-sheets)

## Scope and status

[Current plan](../../../Current_Plan.md) schedules work. These sheets break the [primitive
catalogue](../../Reference/Primitives.md), integrations and [appearance](../Appearance.md) checklists into reviewable
changes. Use only the section needed by the admitted consumer. Every primitive is the native core's ([native core
first](../../Guardrails.md#non-negotiable-boundaries)): its sheet names its packs, entries and storage, and the few
record fields Python sends. A reuse check is conditional on touching that boundary. It does not reopen a port. At
completion move any enduring rule to its owner, link evidence from the appropriate guide, and prune this sheet and its
links. Do not keep a second progress log here.

Open the [Visualizer mock gallery](Mockups.md) for visual targets. Use the
[dedicated proof presets](ProofPresets.md) to plan each Visualizer demonstration. Keep one distinct
editable treatment per primitive and host. Completed transitions are outside this art assignment.

## Dependency order

**After the ice, new primitives are [deferred](../../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026)**
(operator, 27 Dec): of the chains below only the ice, and corrections of what is built, are at work.

Require native parity and accepted native Studio for each **host** before
its artistic integration. Never make an earlier port or the flip depend on this work.

| Step 10 dependency chain | Consumer and review |
| --- | --- |
| [N6.2 retained geometry](N6_2_Geometry.md), [N4.h directional shadows](N4_h_Shadows.md), [N4.k shafts](N4_k_Shafts.md) | 1. Extruded Bubble (EB) · Kelp Cathedral, integrated in N6.2: **done** 18 Dec; next N4.h, then N4.k |
| [N4.b ribbons](N4_b_Ribbons.md), [N6.3 smoke](N6_3_Smoke.md) | 2. Waveform Ribbon · Smoke Signals |
| [N4.f1 fog](N4_f1_Fog.md) → [N4.f2 reduced layers](N4_f2_Reduced.md) | Expanded Visualizer M6, Veil Study |
| [N4.e terrain](N4_e_Terrain.md), [N4.c populations](N4_c_Populations.md), [N4.d receivers](N4_d_Receivers.md) → [N6.1 dynamic surface](N6_1_Surface.md) | 3. Neon Lake · Rainfall Echo |
| N4.b + N4.h | 4. Waveform Ribbon · Shadow Theatre, integrated in N4.h |
| [N4.m soft lights](N4_m_Lights.md), N4.c only if justified | 5. EB · Abyssal Lanterns, integrated in N4.m |
| N4.b + N4.d | 6. Waveform Ribbon · Rain-Slick Floor, integrated in N4.d |
| [Ice chunks and fracture](N6_8_Frost.md#demonstration-7--ice-chunks-below-the-surface) | 7. Extruded Bubble only · part of the N6.8 ice scene |
| N4.d, [N4.g optics](N4_g_Optics.md), [N4.j environments](N4_j_Environment.md), N4.k, N6.1 → [N6.8 frost and ice](N6_8_Frost.md) with its [crystals](N6_8_Crystals.md) | EB whole-scene ice mock is a step 10 exit review |

The numbers identify demonstrations in the [art
direction](../../Reference/Primitives.md#approved-demonstrations-admission-contract-and-art-direction). Use that section
for the full control and visual requirements. Independent harnesses need no artificial serial dependency.

- Other port boundaries, only where affected, are [N4.a sampling](N4_a_Sampling.md), [N4.g transition
  fields](N4_g_Fields.md), [N4.i motion](N4_i_Motion.md) and [N4.l grid, silhouettes and
  tiles](N4_l_Grid_and_Shadows.md).
- After step 11 and its overlay roles, step 14 goes from [M4 Appearance Theme](M4_Appearance.md) to
  [Theme Studio](Theme_Studio.md). M3 material-border acceptance precedes M4.
- [N6.7 mesh shaders](N6_7_Mesh.md) closes step 10 with its own harness (operator, 16 Dec: every planned primitive comes
  before Melt Pool). Step 12 is [Concrete Rain](../../Future_Work/Concrete_Rain.md) ([Melt
  Pool](../../Future_Work/Melt_Pool.md) is deferred: operator, 22 Dec), so after N4.h come the two it stands on: N4.d's
  Rain-Slick Floor (6), then N6.1's Rainfall Echo (3). Kelp never gates mesh bring-up.
- **Parked** until a real consumer is admitted per the [catalogue](../../Reference/Primitives.md) are
  [N6.4 photo shells](N6_4_Photo.md), [N6.5 deformable sheet](N6_5_Sheet.md) and
  [N6.6 lightning](N6_6_Lightning.md). No implementation or schedule is implied.

## How a primitive's gains reach the other presets

Operator, 17 Dec: gains must be "usable without making an utter mess of our systems and spec", and an older preset
changes only after a yes on its before and after clips. So every gain a primitive brings follows these rules:

- **One control for each thing one can see**, declared once in `core/settings/visualizer_mode_settings.py`, with its
  `Needs` and a default that draws what was drawn before. A new way to draw something that exists is a new entry in a
  choice (Water Surface: Ripples or Wavelets), never a second switch beside it.
- **Quality is not a look.** Caps, resolutions and detail steps come from 3D Quality's tier and its feature registry
  ([its owner](../../Future_Work/Scene3D_Quality_Architecture.md#24-presentation-quality-is-not-authored-art)), never
  from a Studio control or a preset.
- **A control does one thing.** Atmosphere once also set how far the bead chains wander; that is Stream Wander now, and
  the presets that had it hold it themselves.
- **The renderer keeps no defaults.** It reads each setting with `parameter` (`implementation_values.py`); a frame
  without one is a fault, never a value made up on the spot.
- **No control switches another on.** Any preset may take one and leave the rest; every combination draws.
- **Code reads values, never a preset or a neighbour.** No test for Kelp, a preset's name or its number. What a preset
  needs is in its own file, so tuning one cannot change another.
- **The old way stays untouched until nothing uses it, then it goes.** A look that needs other shader text is a pack of
  its own, so presets without it keep theirs to the pixel. A fault found on the way (R-305) is fixed for all.
- **Order:** build it on the primitive's own preset; offer it to the older ones with clips from the same music and
  moment, old beside new; have a critical second pair of eyes compare them blind; land it on the operator's yes.

## What the first primitive taught

From Kelp Cathedral, 16 and 17 Dec. The sheets name techniques; the picture named what was missing, and the two were not
the same list: the planned shadow map and retained mesh were not needed, a light with a place, glass that belongs to its
water and fine relief were.

- **Read the goal picture before the sheet.** List what it shows by area (light, depth, surfaces, each material, what
  stands near), then take from the catalogue what serves that. A primitive the picture does not need waits for a picture
  that does.
- **Light and depth first, objects second.** Better leaves and bubbles looked pasted in until they took their light,
  haze and dimness from the same water.
- **The builder never judges alone.** At each milestone the Visual Auditor (Orchestrator handbook section 1), who did
  not build it, compares blind, area by area at 3x, against the picture and the last accepted version, with a score for
  each. Every claim of parity made without that was wrong. It is very critical on a new proof preset and on every older
  preset adjusted for a primitive's uplift.
- **Orbit early.** What is made for the home view (rays, surface, where bubbles come from) fell apart when turned.
- **Count every variant's passes, buffers and targets**, not only the shipped presets'. Kelp with Atmosphere at 0 needed
  49 of 48 passes and only a test of that variant showed it.
- **Measure cost from several sides, with the camera as the product admits it**, and find which draw costs before
  changing one: "the leaves" were mostly rock.
- **Know what is cheap before you design with it**: the catalogue's [What keeps a primitive cheap and
  rich](../../Reference/Primitives.md#what-keeps-a-primitive-cheap-and-rich), measured on 21 Dec, and its check.

## Shared proof for primitive sheets

**This list is a new primitive's whole proof, on Vulkan** ([Vulkan
first](../../Guardrails.md#non-negotiable-boundaries)). It has no old picture to match, so the parity rules,
recorded-take coverage and OpenGL halves of the [port playbook](../../Guides/Native_Port_Playbook.md) and [native proof
guide](../../Guides/Native_Parity_And_Timing_Proof.md) do not apply: use the playbook's port checklist and the
primitive's own section, and the guide only for timing in the running saver. OpenGL owes one check: the host mode, with
the feature off, draws there as before. Paths below and in sheets start at repo root. Harness basenames resolve under
`native/core/python/`. Recheck source before acting on historical catalogue statuses. Keep each measurement runnable by
an agent from this checkout with the native cores. Use hidden hosts, private inputs and CLI options. Record a repeatable
command, revision, core identity, input, camera and seed, backend, output path and pass criteria. A missing measurement
needs a harness check. Leave package and installer work outside the measurement path.

- [ ] State in the sheet, before code, the core limits the primitive takes and what its host mode has left, and the GPU
  ceiling for the whole mode at 4K with it on ([the rule](../../Guardrails.md#non-negotiable-boundaries)).
- [ ] Start with a small deterministic failing scene and a negative control for the named defect. Compare to the
  original component harness where available. Keep new rendering native, in the existing program, resource and
  frame owners. Use triangle lists or degenerate strips, instanced quads for points and lines, no restart indices.
- [ ] Prove it on Vulkan with shader validation, pixel probes and motion, then resize, quality switch, teardown and
  device loss. Measure CPU and GPU p50/p90 and tails, allocation and work counts at card and 4K.
  Record workload, clocks in MHz, utilisation and delivered frames alongside those costs.
  Disabled features must match the original frame with no effect-only resources, analysis, passes or simulation.
- [ ] For **each integration**, declare typed controls in `core/settings/visualizer_mode_settings.py`, with what the
  feature `needs` on its switch or amount ([What this run can draw](../../Contracts.md#what-this-run-can-draw)), route
  through the mode bucket and `ui/studio/schema.py` (`spec_properties`) and existing adapter to production. Reuse that
  mode's clock and audio snapshot. Exercise each control, off, extremes, quiet, sustained, accent and recovery. Cover
  preview, undo/redo, Save/Cancel, Custom, Settings and restart with synthetic, test-owned settings. Use the proof
  guide's recorded audio for production response and timing comparisons.
- [ ] Independently review the Studio and a **new** editable Save To Preset demonstration. Preserve authored files.
  Never automate against presets, even for persistence. Judge quiet/loud motion, near/far and camera movement on
  bright and dark wallpaper at card and fullscreen. Keep native cost, visual evidence and live response acceptance
  distinct. Report a missing gate explicitly.
