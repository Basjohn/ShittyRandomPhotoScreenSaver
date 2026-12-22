# N6.1 · Dynamic surface field

## Summary

The checklist for a dynamic surface field (step 10): a bounded height and velocity simulation proved against a CPU
reference before Rainfall Echo is integrated. It then displaces Neon Lake's shared grid, derives normals, and binds
droplets, crowns and spray to the real water. It reuses the terrain, receiver and population sheets and carries the
Rainfall Echo composition.

## Index

- [Scope and status](#scope-and-status)
- [Rainfall Echo](#rainfall-echo)
- [Rainfall Echo composition](#rainfall-echo-composition)

## Scope and status

[Rainfall Echo concept](Mockups.md#rainfall-echo) · [EB ice reference](Mockups.md#frost-and-ice)

**Step 10.** Prove the field before integrating Rainfall Echo. Reuse [terrain coordinates](N4_e_Terrain.md),
[receiver optics](N4_d_Receivers.md) and only the needed [impact population](N4_c_Populations.md).
The native compute declarations live in `rendering/native/mode.py` and `native/core/src/compute_passes.cpp`.

- [ ] Define field extent, cell spacing, bounded height/velocity storage, impulse units and water mask. Inject
  deterministic impulses in surface coordinates: the core chooses the strikes from a seed, the logical clock and the
  record's few numbers (rate, strength), and Python sends no list of them. Use separate read and write states with
  explicit pass order. Bound the integration step and catch-up from the existing logical clock. Specify edge and shore
  conditions, damping and reset on genuinely replaced domains.
- [ ] Compare a tiny grid against a CPU calculation in a compute harness. Probe zero input, a central strike,
  interference, a shore strike, a large elapsed gap and return to calm. Verify finite state, bounded energy,
  no land leakage and no new step on a repeated presentation. Check compute-to-vertex visibility on Vulkan.
- [ ] Displace the shared grid. Derive normals from actual neighbouring heights and world cell spacing.
  Show a reflected asymmetric marker bending with the slope. Check flat restoration, oblique camera,
  non-square grids and domain resize. Record storage, dispatch, vertex and receiver cost by resolution.

## Rainfall Echo

- [ ] **Splashes vary and are soft** (operator, 22 Dec: "We want more variation and less sharpness to the splashes
  though than in the mocks"). The mocks' crowns are one crisp crown stamped at several sizes: do not copy them. Each
  strike draws its own kind and shape from its seed: most are a ring alone or a low soft spatter, some a lopsided crown
  with uneven, missing and leaning points, few a tall one with a rebound drop. Size, height, lean, point count, life and
  start time all differ, and a crown changes shape as it lives (a sheet rises, frays, falls back). Edges are thin water,
  seen through and faded by thickness and motion, never an outline; distance softens them more. How deep the water is
  decides too: a thin film spatters, a pool crowns. Judged: no two crowns in a still look alike, and none reads as an
  icon at 3x. Concrete Rain uses the same splashes.
- [ ] Bind optional droplets, crowns and spray to actual Neon Lake (`shockwave_grid`) water. Route
  `rendering/native/shockwave_grid_program.py` and its shader/value owners through the same mask and field.
  Keep authored land, brush edits, shoreline, baseline music and analytic water reflection intact.
- [ ] Implement the full placement, material and dynamics controls from the [art direction](README.md).
  Give sustained rain density, transient impact strength, propagation and optical breakup independent mappings.
  Exercise sparse and overlapping strikes, near/far perspective, orbit, repainting and long silence. Reject
  screen-space rings or a moving coastline. Require [shared proof](README.md#shared-proof-for-primitive-sheets).

## [Rainfall Echo composition](Plates/Rainfall_Echo.jpg)

- [ ] Frame water across most of the view with a low, distant dotted rim. Disable the Celestial Body,
  use blue Vertex Colour and dark teal Water Colour, reduce Water Lines and Idle Swell and keep enough
  Water Reflection to see the bank. Use a dim overcast sky and restrained Water Shine for pearl highlights.
- [ ] In `shockwave_grid_program.py` trigger two seeded impacts at unequal depths before raising density.
  Couple visible crowns, displaced normals and reflected dots to the same field time. Turn off only the
  field and compare the undisturbed basin. Keep [Ice Passage](N6_8_Frost.md) in EB's own surface domain.
