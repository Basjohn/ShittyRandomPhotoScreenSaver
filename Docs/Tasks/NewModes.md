# Develop Concrete Rain

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The checklist for the new Visualizer mode, Concrete Rain (7.3), the last or second-last one "depending on our results"
(operator, 22 Dec); Melt Pool (7.2) is deferred. The section numbers stay, other files name them. Vulkan-native with no
OpenGL twin, built production-components-first on a thin Lab host, with stop points and acceptance against its reference
and its focused brief.

## Index

- [7. Visualizer modes (backlog; when admitted, one at a time in this
  order)](#7-visualizer-modes-backlog-when-admitted-one-at-a-time-in-this-order)
  - [7.0 Method: production components first, Lab host first, then product
    admission](#70-method-production-components-first-lab-host-first-then-product-admission)
  - [7.2 Reactive Liquid / Audio Melt Pool](#72-reactive-liquid--audio-melt-pool)
  - [7.3 Concrete Rain](#73-concrete-rain)

## 7. Visualizer modes (backlog; when admitted, one at a time in this order)

### 7.0 Method: production components first, Lab host first, then product admission

- Owned by `Docs/Guides/Visualizer_Labs.md` (reusable pieces land at their final native owners; the Lab is a thin
  offscreen host; no second renderer, solver, clock, DSP lane, camera controller or persistence authority; nothing is
  "finished in the Lab") and `Docs/Guides/Visualizer_Visual_Tuning.md` (mock | Lab | ours on recorded music).
- Native from the start ([native core first](../Guardrails.md#non-negotiable-boundaries)): geometry, simulation of what
  is drawn and every derived field are the core's entries; Python holds the Settings, the logical tick and the record.
- Target first: the mock/concept package and its low/high pair; the mode's contract and hard gates are written into its
  focused doc before code. Only Lab knobs proven useful graduate into durable controls.
- A stage is done only with a same-scene low/high proof, measured cost, dormancy and retirement; the live-shape check
  under the calibrated game load (`tools/visualizer_live_check.py --load game60`, budgets in
  `Docs/Guides/Visualizer_Change_Checklist.md` 1C) runs once at mode acceptance, and the operator signs off only then.
- Backends: Vulkan only, as everything new ([the rule](../Guardrails.md#non-negotiable-boundaries)). A new mode's
  descriptor is Vulkan only unless it says otherwise, and names mesh shaders if it cannot draw without them; where it
  cannot draw it is skipped and greyed with its reason ([What this run can
  draw](../Contracts.md#what-this-run-can-draw)).

### 7.2 Reactive Liquid / Audio Melt Pool

**Deferred** (operator, 22 Dec: "This has much higher fidelity than melt pool was aiming for and melt pool was going to
be the basis for this. No reason to go backwards"). Its [brief](../Future_Work/Melt_Pool.md) keeps the stages.

### 7.3 Concrete Rain

**Context**

- Rain on a night street: music changes the pavement's water, never the street.
- **How it is built, in which order: [the construction plan](Design/Concrete_Rain.md)** (lead, 22 Dec).
- Contract: `Docs/Future_Work/Concrete_Rain.md` (reference `references/Low and High Reactivity Concrete Rain
  Comparison.png`, left low / right high).
- Reuses S3D-3 (street), S3D-4 (ripples), S3D-5 (wet surface, reflections), S3D-2 (impacts, crowns, droplets).
- **First new post-flip Vulkan-native Visualizer** (operator, 22 Dec), and the first new mode that may consume N6.7
  (Waveform's floor stones drew with it first, 22 Dec). Its wet floor and ripples come from Rain-Slick Floor (N4.d) and
  Rainfall Echo (N6.1); Waveform's Night Drive shows the look the operator wants more of (car lights over wet asphalt).
  Target a small, coherent, procedurally authored wet street / crosswalk / intersection with real pavement slabs, curb
  and drainage geometry, asphalt relief and bounded mid-distance architecture; N6.7 mesh/task generation where
  worthwhile, normal/material/reflection and compute paths where they are better.
- The original comparison's camera and authored environment are identical between low/high reactivity captures, but
  separately prove modest orbit freedom (up to a believable 360-degree view of the bounded scene, not unrestricted
  street traversal), stable parallax and no missing geometry or reflections.
- Distant buildings may use controlled bokeh/impostor treatment where the orbit remains believable.
- No Blender asset requirement and no legacy OpenGL twin for Vulkan-only geometry; the existing visual/physics contracts
  still bind.

- [~] In the product since 5.2.1 (24 Dec). What is left of [the construction
      plan](Design/Concrete_Rain.md#order-of-work): 6c, the alley, and step 7.
