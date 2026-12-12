# N6.8 · Extruded Bubble frost and ice

**Step 10 exit review.** Compare to the local goal mock `references/EB Ice Primitives Goal Preset Mock.png`
and [whole-scene target](../../Reference/Extruded_Bubble/Target.md). The local image lives outside Git.
Review [Primitives](../../Reference/Primitives.md) for the operator's fidelity bar. [Bubble Ice Chunks](Bubble_Ice_Chunks.md)
has a different host and a separate acceptance decision.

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
- [ ] **Faceted chunks.** Use varied thin volumes with refracting facets. Bind stable identities to the same
  diagonal flow as the bubbles and shed ice dust and microbubbles behind them. Reverse flow, overlap and
  recycle chunks to expose detached wakes, sort errors and stale trails. Bound every particle population.

## Integration and judgement

- [ ] Assemble through `rendering/native/extruded_bubble_program.py`, its shader/value owners and the EB
  simulation and drift path. Expose every effect through typed EB Studio controls, including freeze direction,
  speed and amount, chunk count, size, independent reactivity and Stream Speed-style speed. Verify existing
  bodies respond and timing survives changing presentation. Use `eb_core_check.py` and `eb_stream_check.py`.
- [ ] Compare incremental costs per contribution and combined peaks. Use [shared proof](README.md#shared-proof-for-primitive-sheets)
  and author a new whole-scene ice preset. Judge 4K stills beside the mock, including crops of crystals,
  refracting facets, wakes, broken sheet, caustics and shafts. Compare four sides, above, below and travelled
  positions plus showcase WebPs over bright and dark wallpaper. Record each shortfall and iterate to parity
  or better. A remaining gap stays explicit for lead review, even after the best achievable attempt.
