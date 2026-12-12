# Build N6 primitives and admit demonstrations

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

#### N6. Primitives planned but never built (native only, on the primitives track)

- [ ] N6.1 Dynamic surface field. **High potential** (water, ripples, pools, melt, any reactive surface; Neon
  Lake's water could use it): a bounded GPU height and velocity grid with impulse injection and
  damping, a displaced mesh with true normals, reflection distortion driven by it (with N4.d).
- [ ] N6.2 Static scene geometry and materials. **High potential** (what turns a mode into a place: floors,
  walls, wells, simple skyline and tunnel slices, with roughness, bevel and contact shading, built once and
  kept). Operator, 28 Nov: a likely later help for modes like Extruded Bubble whose framing has very little room in
  which it renders correctly (surroundings that stay right at more poses). Not an EB defect and not scheduled:
  parity and the native core come first.
- [ ] N6.3 Advected smoke and haze on the volume primitive. **High potential** (atmosphere for every 3D scene;
  shares N4.f2's reduced-resolution path).

- [ ] N6.8 Frost and ice (operator, 20 Nov). Consumer known: Extruded Bubble's icy-water look. A step 10 deliverable
  (operator, 8 Dec: "before Step 10 ends we would have achieved our Mock ... Or done our best to do so or better";
  "Parity+ is the goal, we always accept uplift but mocks are the bar"). Goal image: `references/EB Ice Primitives Goal
  Preset Mock.png` (the operator's local reference folder). Research first (which parts are compositions of N4.d, N4.j,
  N6.1), then harness proof, then the consumer and its whole-scene ice preset (every effect spec-declared and
  customizable: freeze direction, speed and amount; chunk count, size, reactivity and speed). Detail: `Docs/Reference/
  Primitives.md`, "N6.8 Frost and ice and N6.7 dense procedural geometry".
- [ ] N6.7 Dense procedural geometry route (operator, 13 and 23 Nov: `VK_EXT_mesh_shader` for fidelity, not merely
  speed). First a focused native harness (feature and limit discovery, Vulkan-only `.mesh`/`.task` shader admission, raw
  pass in the core's frame driver, one triangle-count scene, clean validation, measured cost); Melt Pool is the
  preferred first production consumer (step 12), Kelp Cathedral never its prerequisite. Existing modes keep their
  OpenGL twin; new post-flip modes need none. Detail and the native seam: same Primitives.md section.

#### N4 / N6 approved primitive demonstration integrations (operator, 23 Nov; POST-FLIP ARTISTIC WORK)

- The admission contract (Studio controls for appearance AND music response, authored rather than generic reaction,
  fidelity bar, synthetic tests only and never a preset, portability) and each demonstration's art direction:
  `Docs/Reference/Primitives.md`, "Approved demonstrations: admission contract and art direction".
- Ordering is non-negotiable: original-mode ports, N5.8's native Studio and NF's flip never wait on these. Each box is
  scheduled in section 1's step 10, only after its host mode's native parity and native Studio are accepted, and
  needs its Studio implementation and a new mutable demonstration preset to count as done.

- [ ] 1. Extruded Bubble: Kelp Cathedral (N6.7 mesh shaders if valuable, N6.2 geometry, N4.h shadows, N4.k shafts).
- [ ] 2. Waveform Ribbon: Smoke Signals (N6.3 advected smoke, N4.f2 reduced-resolution volumes).
- [ ] 3. Neon Lake (`shockwave_grid`): Rainfall Echo (N6.1 surface field, N4.d wet optics, N4.c bounded impacts).
- [ ] 4. Waveform Ribbon: Shadow Theatre (N4.h shared directional shadow maps).
- [ ] 5. Extruded Bubble: Abyssal Lanterns (N4.m soft-light array; optionally N4.c).
- [ ] 6. Waveform Ribbon: Rain-Slick Floor (N4.d wet masks, planar reflections, rough receivers).
- [ ] 7. Bubble: Ice Chunks: a primitive with varied translucent chunks, an optional subtle chill glow, visible
  fragmentation shedding particles; Bubble Studio controls; proved in the native renderer with an ice-like Bubble
  preset.
