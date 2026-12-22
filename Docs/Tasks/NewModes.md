# Develop Concrete Rain and Melt Pool

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The backlog checklist for the two new Visualizer modes, Concrete Rain (7.3) then Melt Pool (7.2), admitted one at a time
(operator, 22 Dec: "Rain first"; the section numbers stay, other files name them). Both are Vulkan-native with no OpenGL
twin, built production-components-first on a thin Lab host, with the mesh-shader harness of N6.7 brought online first.
Each mode has staged work with stop points and acceptance against its reference and its focused brief.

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

**Context**

- A heavy viscous molten body in a real concrete chamber; must never read as Neon Lake (`shockwave_grid`) water.
- Brief and hard gates H01-H14: `Docs/Future_Work/Melt_Pool.md` (mock in
  `references/Reactive_Liquid_Audio_Melt_Pool_Concept_Needs-Vulkan_Update.zip`).
- Uses S3D-3 (chamber), S3D-4 (surface field), S3D-5 (reflections), S3D-2 (droplets).
- **Second new post-flip Vulkan-native Visualizer, after Concrete Rain.** Its H01-H14 art,
  behaviour, camera, audio and acceptance contracts remain binding, but the implementation need not reproduce a
  nonexistent OpenGL mode.
- Bring N6.7 online first with its focused native harness, then let this mode consume it where the mock genuinely
  benefits.
- Mesh shaders may produce chamber, well, lip, floor or higher-fidelity dynamic geometry; the liquid solver can remain
  bounded compute/heightfield where that best meets the mock.
- A mesh-shader requirement is capability-gated rather than automatically imposed on every pass.
- Kelp is an independent later/parallel artistic consumer, never a prerequisite for this mode.
- **Construction rule:** follow §7.0's production-components-first / Lab-host-first method.
- The Lab must compose the actual native chamber/surface/material/reflection/simulation components that production will
  use.
- First settle the scene, liquid model and useful control vocabulary with explicit Lab inputs; only then bind the same
  composition into mode registration, Settings/presets, the sole logical clock, capability admission and Studio.
- There is no second "port the Lab into production" implementation phase.

- [ ] Stages with stop points:
  - [ ] The thin Melt Pool Lab host, after N6.7's native component harnesses (owned by N6.7, item 8b).
  - [ ] Static chamber + framed camera in the Lab; stop unless the place/scale/orbit already reads convincingly.
  - [ ] Connected viscous surface using the production-owned solver/material components; stop unless low-react mass
        and recoil work before durable Settings are invented.
  - [ ] Musical pressure and peaks on recorded analysis inputs; decide here whether a deformable/mesh-generated peak
        path is actually needed rather than freezing the assumption into production schema.
  - [ ] Material/environment interplay and bounded droplets in the same Lab composition.
  - [ ] Production admission of the same components: registration, Settings/presets, logical runtime, Studio,
        lifecycle/capability gates, then full product acceptance.

### 7.3 Concrete Rain

**Context**

- Rain on a night street: music changes the pavement's water, never the street.
- Contract: `Docs/Future_Work/Concrete_Rain.md` (reference `references/Low and High Reactivity Concrete Rain
  Comparison.png`, left low / right high).
- Reuses S3D-3 (street), S3D-4 (ripples), S3D-5 (wet surface, reflections), S3D-2 (impacts, crowns, droplets).
- **First new post-flip Vulkan-native Visualizer** (operator, 22 Dec), and the first scene that may consume N6.7. Its
  wet floor and ripples come from Rain-Slick Floor (N4.d) and Rainfall Echo (N6.1); Waveform's Night Drive shows the
  look the operator wants more of (car lights over wet asphalt). Target a small, coherent, procedurally authored wet
  street / crosswalk / intersection with real pavement slabs, curb and drainage geometry, asphalt relief and bounded
  mid-distance architecture; N6.7 mesh/task generation where worthwhile, normal/material/reflection and compute paths
  where they are better.
- The original comparison's camera and authored environment are identical between low/high reactivity captures, but
  separately prove modest orbit freedom (up to a believable 360-degree view of the bounded scene, not unrestricted
  street traversal), stable parallax and no missing geometry or reflections.
- Distant buildings may use controlled bokeh/impostor treatment where the orbit remains believable.
- No Blender asset requirement and no legacy OpenGL twin for Vulkan-only geometry; the existing visual/physics contracts
  still bind.

- [ ] Stages:
  - [ ] Wet surface and reflection.
  - [ ] Ripples and impact rings.
  - [ ] Splash crowns/droplets.
  - [ ] Music mapping (density, impact energy, ripple complexity, reflection disturbance).
  - [ ] Scene assembly and acceptance against the reference.
