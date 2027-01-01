# Disposable implementation checklists

## Summary

The index of the design sheets: what of the drawing primitives, the appearance work and Concrete Rain is built and waits
to be accepted, what is open, and what is deferred. An open box in this folder is work somebody could start today. It
also holds how a primitive's gains reach older presets, what the first one taught, and the proof every primitive owes.

## Index

- [Scope and status](#scope-and-status)
- [The sheets](#the-sheets)
- [How a primitive's gains reach the other presets](#how-a-primitives-gains-reach-the-other-presets)
- [What the first primitive taught](#what-the-first-primitive-taught)
- [Shared proof for primitive sheets](#shared-proof-for-primitive-sheets)

## Scope and status

[Current plan](../../../Current_Plan.md) schedules work and owns the order. These sheets break the [primitive
catalogue](../../Reference/Primitives.md), integrations and [appearance](../Appearance.md) checklists into reviewable
changes; use only the section the admitted consumer needs. Every primitive is the native core's ([native core
first](../../Guardrails.md#non-negotiable-boundaries)): its sheet names its packs, entries and storage, and the few
record fields Python sends. At completion move an enduring rule to its owner and prune the sheet and its links; keep no
second progress log here.

Visual targets are the [mock gallery](Mockups.md); the [dedicated proof presets](ProofPresets.md) are one distinct
editable treatment per primitive and host.

## The sheets

**After the ice, new primitives are [deferred](../../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026)**
(operator, 27 Dec): only corrections of what is built are at work. A host takes an artistic integration only with its
accepted native Studio.

| Sheet | Stands for | State |
| --- | --- | --- |
| [N4 ports](N4_Ports.md) | sampling, ribbons, populations, terrain, fog, glass, photo environments | shipped; gaps in their harnesses; the small studies and the fine fog deferred |
| [N4.d receivers](N4_d_Receivers.md) | Waveform · Rain-Slick Floor | built, a candidate |
| [N4.h shadows](N4_h_Shadows.md) | Waveform · Shadow Theatre, Extruded Bubble · Canopy Cut | built, candidates |
| [N4.k shafts](N4_k_Shafts.md) | Neon Lake · Crescent Gap | built, a candidate; one owner for both passes is open |
| [N4.m soft lights](N4_m_Lights.md) | Extruded Bubble · Abyssal Lanterns | built, a candidate |
| [N6.1 struck water](N6_1_Surface.md) | Neon Lake · Rainfall Echo | built, a candidate |
| [N6.2 retained geometry](N6_2_Geometry.md) | what of Concrete Rain others can take | its mesh route has no consumer |
| [N6.7 mesh shaders](N6_7_Mesh.md) | Waveform's stones, the ice ceiling | built |
| [N6.8 frost and ice](N6_8_Frost.md) | Extruded Bubble · Ice Passage | closed |
| [N6.8 crystals](N6_8_Crystals.md), [N6.3 smoke](N6_3_Smoke.md), [N6.4 to N6.6](N6_Parked.md) | standing crystals; Smoke Signals; photo shells, deformable sheet, lightning | deferred |
| [Shaders that prepare themselves](Shader_Preparation.md) | every mode and transition | built; the list for a release, three proofs and the look open |
| [M4 Appearance Theme](M4_Appearance.md), [Theme Studio](Theme_Studio.md) | [Appearance](../Appearance.md) | built, candidates |
| [Concrete Rain](Concrete_Rain.md), [its handover](Concrete_Rain_Handover.md) | the first new mode | in the product; what is open is in both |

The [approved
demonstrations](../../Reference/Primitives.md#approved-demonstrations-admission-contract-and-art-direction) hold the
control and visual requirements. [Melt Pool](../../Future_Work/Melt_Pool.md) is deferred (operator, 22 Dec).

## How a primitive's gains reach the other presets

Operator, 17 Dec: gains must be "usable without making an utter mess of our systems and spec", and an older preset
changes only after a yes on its before and after clips. So every gain a primitive brings follows these rules:

- **A mode is one body of code, and a preset is its values** (operator, 2 Jan: "it's why we even have studios. To have 3
  codebase sections for each preset would be stupendous"). A new preset starts from the accepted ones' methods,
  untouched, seen beside the mock and beside them. Where they fall short, first find why. Then it takes another value of
  what exists, then a new value or control that every preset can set, and only then a new method, offered to all. A new
  place brings its own things, lamps and values; it never patches or copies a shared pass.
- **One control for each thing one can see**, declared once in `core/settings/visualizer_mode_settings.py`, with its
  `Needs` and a default that draws what was drawn before. A new way to draw something that exists is a new entry in a
  choice (Water Surface: Ripples or Wavelets), never a second switch beside it.
- **Quality is not a look.** Caps, resolutions and detail steps come from 3D Quality's tier and its feature registry
  ([its owner](../../Future_Work/Scene3D_Quality_Architecture.md#3-architecture-tier-authority-and-feature-registry)),
  never from a Studio control or a preset.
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
first](../../Guardrails.md#non-negotiable-boundaries), which also says what is checked on OpenGL). It has no old picture
to match, so the parity rules and recorded-take coverage of the [port playbook](../../Guides/Native_Port_Playbook.md)
and [proof guide](../../Guides/Visualizer_Proofs.md) do not apply: use the playbook's port checklist and the primitive's
own section, and the guide for timing in the running saver. Paths start at the repo root; harness basenames resolve
under `native/core/python/`. Check the source before acting on a catalogue status. Keep each measurement repeatable by
an agent from this checkout: hidden hosts, private inputs, CLI options, and a record of command, revision, core
identity, input, camera and seed, output path and pass criteria. A missing measurement needs a harness check.

- State in the sheet, before code, the core limits the primitive takes and what its host mode has left, and the GPU
  ceiling for the whole mode at 4K with it on ([the rule](../../Guardrails.md#non-negotiable-boundaries)).
- Start with a small deterministic failing scene and a negative control for the named defect. Compare to the
  original component harness where available. Keep new rendering native, in the existing program, resource and
  frame owners. Use triangle lists or degenerate strips, instanced quads for points and lines, no restart indices.
- Prove it on Vulkan with shader validation, pixel probes and motion, then resize, quality switch, teardown and
  device loss. Measure CPU and GPU p50/p90 and tails, allocation and work counts at card and 4K.
  Record workload, clocks in MHz, utilisation and delivered frames alongside those costs.
  Disabled features must match the original frame with no effect-only resources, analysis, passes or simulation.
- For **each integration**, declare typed controls in `core/settings/visualizer_mode_settings.py`, with what the
  feature `needs` on its switch or amount ([What this run can draw](../../Contracts.md#what-this-run-can-draw)), route
  through the mode bucket and `ui/studio/schema.py` (`spec_properties`) and existing adapter to production. Reuse that
  mode's clock and audio snapshot. Exercise each control, off, extremes, quiet, sustained, accent and recovery. Cover
  preview, undo/redo, Save/Cancel, Custom, Settings and restart with synthetic, test-owned settings. Use the proof
  guide's recorded audio for production response and timing comparisons.
- Independently review the Studio and a **new** editable Save To Preset demonstration. Preserve authored files.
  Never automate against presets, even for persistence. Judge quiet/loud motion, near/far and camera movement on
  bright and dark wallpaper at card and fullscreen. Keep native cost, visual evidence and live response acceptance
  distinct. Report a missing gate explicitly.
