# N6.8 · Extruded Bubble frost and ice

## Summary

The checklist for Extruded Bubble frost and ice, the step 10 exit review. Ice belongs to Extruded Bubble only and
ordinary Bubble stays untouched. It starts with isolated proofs for shell frost and the broken ice sheet, then faceted
chunks and fracture, then assembly and a whole-scene Ice Passage preset judged against the operator's mock, with any
remaining gap kept explicit.

## Index

- [Scope and status](#scope-and-status)
- [Research and isolated proofs](#research-and-isolated-proofs)
- [Demonstration 7 · Faceted chunks and fracture](#demonstration-7--faceted-chunks-and-fracture)
- [Integration and judgement](#integration-and-judgement)
- [Ice Passage composition](#ice-passage-composition)

## Scope and status

**Step 10 exit review and demonstration 7.** Ice chunks, fragments and their wakes belong exclusively to **Extruded
Bubble**. Use the operator's [existing EB ice
mock](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png) (local, outside Git), the [whole-scene
target](../../Reference/Extruded_Bubble/Target.md) and the [art
direction](../../Reference/Primitives.md#n68-frost-and-ice-and-n67-dense-procedural-geometry-design-and-operator-wording).
Keep ordinary Bubble's simulation, shaders, controls and presets untouched by this feature.

**Under way since 23 Dec** (operator: "I just realised we never did the ice primitive and preset for EB! That is a very
valuable goal"), by one builder, after [Canopy Cut's ninth round](N4_h_Shadows.md#canopy-cut-ninth-round). Order: the
mock marked up part by part, then shell frost, then the sheet, then chunks and their break-up, then the preset. What the
live runs of 23 Dec taught holds here too: every part is judged in motion; light has its minimum and is never dimmed to
be brightened again; the ice carries the music (frost creeps and recedes with the passage, a hit cracks a chunk, high
notes sparkle in the rime), with calm between; idle is slow.

[Ice Passage proof preset](ProofPresets.md) · [Visual brief](Mockups.md#frost-and-ice)

## Research and isolated proofs

- [ ] Before coding, mark up the goal by contribution. Map [probe and rough receiver](N4_d_Receivers.md),
  [environment](N4_j_Environment.md), [surface field](N6_1_Surface.md), [shell optics](N4_g_Optics.md),
  [shafts](N4_k_Shafts.md) and existing EB stream to it. Record where composition suffices, which new
  primitives remain and their per-tier cost bounds. Test each missing capability in isolation first.
- [ ] **Shell frost.** Grow directional rime in shell-local coordinates. Couple crystal density, normals,
  scatter and sparkle to coverage. Compare zero, partial and full freeze in motion across near and small
  bubbles. Rotate the view to detect screen-locked growth. Keep unfrozen glass transmissive.
- [ ] **Ice sheet.** Build the broken underside and ice-to-water transition in world space. Align caustics,
  light openings and shafts through it. Probe moving light, grazing cuts, edge continuity and the view from
  above. Check camera travel reveals no hard plane boundary or unlit reverse side.
## Demonstration 7 · Faceted chunks and fracture

- [ ] Trace `widgets/spotify_visualizer/extruded_bubble_simulation.py`, `extruded_bubble_frame_runtime.py`,
  `extruded_bubble_drift.py` and `core/visualizer_engine/extruded_bubble_native_schema.py`. Bind thin volumes to the
  same diagonal stream as the bubbles. The chunks, fragments and dust are a population of the core's, moved by compute
  entries on the drift's logical steps as the beads are; the Python simulation gains no chunk loop, only the few numbers
  that drive them (the fracture's onset among them). Keep stable seeds, identity, bounded populations, one logical step
  and a single fracture per parent. Preserve existing bubble, particle and wake behaviour.
- [ ] Show irregular silhouettes, refracting facets, slight translucency and independently switchable subtle
  chill glow over bright and dark backgrounds. Inspect real shape bounds, edges, shell occlusion and lighting
  through the camera's orbit. Reject screen-aligned shards and incorrect depth ordering.
- [ ] Break a moving chunk into visible fragments with inherited travel, separation and particle shedding.
  Trail ice dust and microbubbles. Reverse the flow, overlap and recycle chunks. Track birth, decay and
  retirement under varied presentation rates, repeated frames, silence, bursts, capacity, resize and replay.
  Reject double fractures, detached wakes, abrupt replacement and stale dust.
- [ ] Exercise EB Studio shape variation, transmission, glow, fragmentation and shedding with separate
  drift and fracture response. Prove the entire break-up sequence in the same EB ice preset. Check off-state
  costs, frame-to-frame motion and the existing temporal fidelity gates in the EB harnesses below.

## Integration and judgement

- [ ] Assemble through `rendering/native/extruded_bubble_program.py`, its shader/value owners and the EB
  simulation and drift path. Expose every effect through typed EB Studio controls, including freeze direction,
  speed and amount, chunk count, size, independent reactivity and Stream Speed-style speed. Verify existing
  bodies respond and timing survives changing presentation. Use `eb_core_check.py` and `eb_stream_check.py`.
- [ ] Compare incremental costs per contribution and combined peaks. Use [shared
  proof](README.md#shared-proof-for-primitive-sheets) and author a new whole-scene ice preset. Judge 4K stills beside
  the mock, including crops of crystals, refracting facets, wakes, broken sheet, caustics and shafts. Compare four
  sides, above, below and travelled positions plus showcase WebPs over bright and dark wallpaper. Record each shortfall
  and iterate to parity or better. A remaining gap stays explicit for lead review, even after the best achievable
  attempt.

## Ice Passage composition

- [ ] Match the [operator target](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png)
  first with Camera Position, Sunlit Surface, Depth Colour, Haze, Light Rays and the existing diagonal
  Stream Source → End. Tune Clarity, Rim Glow, Bead/Wake Size and Wake Trails before adding ice.
- [ ] In `extruded_bubble_program.py` align the new sheet openings to the underwater light, grade shell-local
  frost against transparent glass and carry fractured facets through the lit stream. Suppress chunk births
  and watch the last fragments and dust clear. Disable the sheet and shell contributions independently,
  then compare all ice disabled with the original EB frame. Keep the full target in view during the final orbit.
