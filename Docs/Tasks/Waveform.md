# Verify Waveform camera, floor, atmosphere and performance

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The single live list of Waveform Ribbon failures, proposed corrections and required evidence, awaiting native validation
or operator judgement. It leads with the Bead (operator, 16 Dec), a glass sphere that travels down the waveforms, then
two side defects (slow streams throwing tall arcs, travel never rebased) and reactivity findings that need the
operator's word, then covers the recovery baseline, four-ribbon Preset 3, particles, strands, floor, atmosphere, camera
and the loaded render budget. Tests establish mechanisms, not visual acceptance.

## Index

- [Bead](#bead)
- [7.1 Waveform Ribbon](#71-waveform-ribbon)
  - [Operator-selected recovery baseline (3 Nov)](#operator-selected-recovery-baseline-3-nov)
  - [Four-ribbon maximum and Preset 3 (Awaiting Validation)](#four-ribbon-maximum-and-preset-3-awaiting-validation)
  - [Particles (candidate)](#particles-candidate)
  - [Strands: rare, 3-5 seconds TOTAL life](#strands-rare-3-5-seconds-total-life)
  - [Colour, floor and mist (candidates; awaiting the lead's
    review)](#colour-floor-and-mist-candidates-awaiting-the-leads-review)
  - [Floor Give](#floor-give)
  - [Pulse Rim](#pulse-rim)
  - [Travel Direction](#travel-direction)
  - [Idle and first-play blackout](#idle-and-first-play-blackout)
  - [Grounded camera, near-flat tilt and infinite view](#grounded-camera-near-flat-tilt-and-infinite-view)
  - [Floor coverage, collision, reflection and viewport
    changes](#floor-coverage-collision-reflection-and-viewport-changes)
  - [Unified atmosphere (candidate)](#unified-atmosphere-candidate)
  - [Live performance and truthful evidence](#live-performance-and-truthful-evidence)
  - [Loaded render budget](#loaded-render-budget)

### Bead

**Context**

- Operator, 16 Dec: "Bead. This would be a modestly sized particle (or - preferred if performance can be good - small 3D
  glass glossy sphere default coloured the same as the waveform part it is on) the flows through the same direction as
  the waveform travel direction." Asked controls: on/off; which waveform (Shuffle, "random on each travel pass", W1 to
  W4, All, "up to 4 beads"); Bead Colour; Glow Colour; Glow Intensity; Glow Reactivity ("Brighter and higher range the
  higher the waveform activity or musical energy. Always fast attack slow decay"); Speed; Speed Reactivity ("always fast
  attack slow decay"); Echo Count 0-5 ("5 increasingly smaller beads following behind it, all evenly spaced"); Bead
  during idle ("a small modestly bright bead will travel the waveforms when idle"). "If I left something out - add it":
  Size, Echo Spacing, Clarity, and a Match Waveform switch for each colour.
- Motion (`core/waveform_ribbon_beads.py`, stepped by `WaveformDynamics` on the sole logical clock): a bead keeps its
  place along the history axis, so Travel Direction mirrors it as it mirrors everything else. Each tick it moves along
  the ribbon's own curve by arc length (an even pace over steep waves), at the stream's speed plus Bead Speed, so it
  always runs ahead of the cloth and never slips back. Its height and depth are the drawn cloth's (`cloth_values`), its
  echoes sit at equal arc lengths behind it. It enters beyond the camera's visible edge and leaves beyond the other.
- Reactivity is a pure function of the current level on the fixed real-music scale (no learned mean), through one
  follower with a fast attack and a slow decay each for glow and speed.
- Look: a ray-traced sphere on one quad, written with its own depth before the ribbons, so ribbons behind it are hidden,
  ribbons in front cross it and its own ribbon passes through it. Its refraction and reflection look up the planar
  reflection the floor already uses, so it bends the live ribbons without a copy of the scene. Its halo is an added pass
  after the ribbons, drawn again in the mirrored camera so the wet floor reflects it.
- Off draws nothing, simulates nothing and gives the former frame exactly. No C++ change: new passes, one stream and
  record fields, so the Windows and Linux cores get it together.

- Before the Bead: `b94282876` (operator, 16 Dec: commit the Studio fixes apart, "so if beads has any problems it can be
  reverted or checked against its older version"). Every Bead commit says "Waveform's Bead" in its title.
- The motion landed first (`tests/test_waveform_beads.py`): off is byte-identical to `b94282876` in every reaction mode
  and both directions. One bead adds 0.31 ms to a tick of about 1.15 ms, All with 5 echoes 0.93 ms, off nothing.

- [ ] Glass, halo and mirrored halo passes on Vulkan and OpenGL; off is pixel-identical; validation clean.
- [ ] Settings spec, Studio group with the usual rows and icons, presets filled with the neutral default by the repair.
- [ ] Reactivity measured on recorded music (glow and speed drives use their range, neither pinned nor flat).
- [ ] Lead review on rendered pixels: 3x crops on a dark and a bright wallpaper, quiet and loud, card and 4K, echoes 0
  and 5, All, idle, one WebP of a pass.
- [ ] GPU cost at card and 4K, off against one bead against All with 5 echoes.
- [ ] Sonnet High audit; the durable contract moves to the Migration Plan and this section leaves.

### 7.1 Waveform Ribbon

**Context**

- This is the single live list of reported failures, proposed corrections and required evidence (Awaiting native
  validation/operator judgement).
- Tests establish mechanisms, not visual acceptance.
- Work first on body/audio/accents, then grounded camera/viewport and replacement atmosphere.
- Binding references: `Docs/Guides/Visualizer_Reactivity_Authoring.md` sections 13A-13C; control/design ownership
  `Docs/Reference/Waveform_Ribbon_Migration_Plan.md` (recorded measurements: its section 8); motion targets and recorded
  bake-off `Docs/Reference/Waveform_Ribbon_Lab_Plan.md` section 5.1.
- Keep C-primary elastic response and A's accumulated twisting.
- [ ] **Slow streams throw tall arcs past the frame's top (side defect, 12 Dec).** At a constant 0.8 (equal ends, the
  former code path) the ribbon reaches the frame's top row at 4K; at 1.6 it stays more than 600 px below it
  (`display/d1_run/20261212_wf_stream_eq08` against `20261212_wf_stream_eq16`, recorded music). Stream Speed's quiet end
  keeps the old 0.8 floor until this is fixed (the design's 0.4 waits on it). First find why a slower history throws
  taller arcs (denser knots under the same swell, or the framed camera's vertical fit), then fix it at that owner, with
  a negative control at 0.4 and 0.8 on recorded music.
- [ ] **Travel is never rebased (side defect, 12 Dec, found by the stream's audit).** `WaveformDynamics.travel` only
  grows, and the history ring refuses a position past `MAX_WORLD_MAGNITUDE` (1e6, `core/ribbon_geometry.py`): about
  173 h of continuous running at 1.6, 92 h at Stream Speed's 3.0 ceiling, and the refusal is not caught in `advance`.
  First find what resets the dynamics in a long session (mode switch, sleep, track change); if nothing bounds it,
  rebase travel and the ring's positions by whole spans at one owner, with a test that crosses the limit.
- Findings for the operator (12 Dec, the Sensitivity measurement; reactivity, so no work starts without the operator's
  word): Hit Impulse at 0 and at 3 draws the same ribbon as its default (dead on the drawn ribbon); the born swell
  repeats at a near-fixed cadence instead of following the music; at the default the height drive sits at its ceiling
  almost all the time, so kicks 30-60 s into a song draw 0.17 of the early ones (0.79 with the curves doubled).
  Evidence: `visualizers/waveform_ribbon/sensitivity/20261212_candidates`.

#### Operator-selected recovery baseline (3 Nov)

**Context**

- `Docs/Reference/Images/Waveform_Ribbon_Material_Baseline_20261103.png` and its `.capture.json` preserve the exact
  chosen image/settings/source; the baseline settings are applied to Preset 3.

- [ ] Use this material direction; do not darken the background or lower the floor's colour level. Retain this
  reference before further work.
- [ ] Floor brightness is provisionally approved, not the entire floor/atmosphere.
- [ ] Remaining lumps and reactive detail still need improvement.

#### Four-ribbon maximum and Preset 3 (Awaiting Validation)

**Context**

- The operator's maximum is four ribbons (it overrides the first board's decorative count label); Preset 3's paired
  target uses four.

- [~] Lead review on mock | ours sheets (full resolution plus crops): validate Preset 3 against
  `references/Preset3Goal1.png` and `references/Preset3ReactivityGoalExample.png`:
  - [ ] Teal/orange contrast.
  - [ ] Readable lattice/twist/strands/particles.
  - [ ] Continuous wet textured floor.
  - [ ] The large quiet-to-peak geometric change shown.
- [ ] Native low/high/recorded captures must reach that range without pinning or swapping scene/camera identity.
- [ ] The recorded draft still needs visual correction: white/rope-like overlaps, repeated continuation, weak/dark
  atmosphere and a poor floor/contact strip remain rejected.
- [ ] Do not equate source tests, particle/root counts or larger amplitude with reference fidelity.

#### Particles (candidate)

- [~] Lead review on rendered crops and a WebP: crest-weighted, distributed births in each ribbon's colour, visible
  >=1 px cores with soft halos, gentle fade; swells gather particles (Pulse Particles).
- [ ] Open: still sparser than the high-react reference (admission-limited).

#### Strands: rare, 3-5 seconds TOTAL life

**Context**

- The latest operator correction supersedes the proposed 30-second fade.

- [~] Lead review on a rendered strand WebP: preserve the approved non-flickering look and make appearances much
  rarer.
- [~] Same review: use most of a configurable 3-5 second lifetime for a gentle tip-first fade.
- [~] Same review: reactivation restores them smoothly, with glow and movement/growth (retain the approximate 20%
  repeat extension), without abrupt respawn or pulse reset.
- [ ] Prove quiet/peak lifetime handles, tip/root fade ordering, slow decay, partial-fade reactivation and
  direct/reflected appearance.
- [ ] Retain birth look during travel; finite history eviction must not cut off a visible unfinished fade.

#### Colour, floor and mist (candidates; awaiting the lead's review)

**Context**

- Evidence `studio_20261105/floor4/`; measurements in Migration Plan section 8.

- [~] Lead review on rendered sheets: lattice sheets (V3).
- [~] Lead review on rendered strips: wet concrete with stable soft coloured reflection mass (no horizon line, no
  flicker-prone streaks; operator prefers smeared colour to streaks).
- [~] Lead review on rendered sheets: one bounded night medium with a slight local ribbon tint (strong Local Light
  can no longer wash the frame).
- [ ] Wide sheets (P2) still graze the floor on ~60% of ticks: optional Floor Give (below) lets the wet floor dent
  under them instead.

#### Floor Give

**Context**

- Operator, 5 Nov: "the floor can deform inwards, allowing crests"; awaiting the lead's review

- Evidence `.artifacts/evidence/visualizers/waveform_ribbon/floor_deform/20261107_floor_deform/`; design in the
  Migration Plan's Floor bucket.

- [~] Lead review on rendered stills and a WebP: where a lower edge comes down onto the floor the wet floor yields in
  a soft dent, so troughs stay round and dip in instead of flattening: in the visible frame P2 reaches the floor
  only in the ragdoll loud end (about 49.5-52 s); P3 never does, so it is unchanged there.

#### Pulse Rim

**Context**

- Operator, 5 Nov: "where the pulse is that section of the ribbon's rim can be even brighter with falloff"; awaiting the
  lead's review

- Evidence `.artifacts/evidence/visualizers/waveform_ribbon/pulse_rim/20261107_pulse_rim/`; design in the Migration
  Plan's Reaction bucket.

- [~] Lead review on rendered strips: the rims (line and rim glow) brighten on the pulse with the field's own smooth
  falloff, in every Reaction Mode and both Travel Directions.

#### Travel Direction

**Context**

- Operator, 5 Nov: "Travel Direction ... chosen in the studio ... an important basic need"; awaiting the lead's review

- Evidence `.artifacts/evidence/visualizers/waveform_ribbon/travel_direction/20261107_travel_direction/`; design in the
  Migration Plan's Flow bucket.

- [~] Lead review on a rendered WebP of a live change: it fades out, swaps while hidden and fades back (0.6 s each
  way).
- [~] Lead review on rendered strips: Left To Right mirrors history, pulses, held swells, Tilt Shift, sparks,
  strands and floor give.

#### Idle and first-play blackout

- [ ] Keep subtle low-energy body motion and the same ready scene on first play; no blackout, re-priming or scene
  reset.
- [ ] Test cold playing-before-start, silence, pause/resume and source changes.
- [ ] Idle must not emit fake musical hits or particles.

#### Grounded camera, near-flat tilt and infinite view

**Context**

- Perspective is the only projection and retains its positive clip contract.
- Native geometry and persistence tests alone cannot establish feel or beauty across moving audio, view and viewport
  extremes.

- [ ] Stable eye height above the floor, approach/retreat and bounded left/right orbit, waveform always in view and no
  escape into ugly areas.
- [ ] Admit a genuinely near-flat tilt with visible floor.
- [ ] Keep eye/basis, navigation, editor markers and saved pose under the shared owner; preserve continuous/infinite
  body with no exposed ends and complete Edit scaffolding.
- [ ] Reproduce the new cut-to-black at one end and staggered entry at the opposite end against recorded wide/angled
  playback.
- [ ] Current visual route (operator delegates the choice): a restrained long-lens Perspective primary view,
  calibrated with a farther physical eye and narrow lens together; preserve stable height, bounded orbit and actual
  camera movement; no camera-dependent actor density or audio compensation.
- [ ] Judge colours, restrained reactive twisting, floor material and full-scene mist together against the references
  before acceptance.

#### Floor coverage, collision, reflection and viewport changes

- [~] Lead review on rendered frames (D1 run, 1B.14 harness, for native pixels): the floor now intersects the same
  physical camera's pixel rays with the infinite world plane, covering foreground/far ground while actor clipping
  remains unchanged. Finish the unified atmosphere before visual judgment.
- [ ] After the strand slice, draw ground all the way through the foreground and beyond the waveform into heavy dark
  mist that GENTLY thickens until no horizon line is visible. A strip of reflections over black is rejected.
- [ ] Keep actors and physical floor contact correct, with smooth waveform collision rather than clipping.
- [ ] Compare identical snapshots at canonical/wide/tall/large sizes in Perspective; inspect reflection
  normalization/filtering separately.
- [ ] Preserve live reflectivity/tint/brightness and the shared resize contract; no audio-gain compensation. Columns
  remain secondary.
- [ ] Additional explicit rejection: material outside the core reflection is practically invisible. Validate readable
  dim texture across the foreground with reflection and atmosphere both OFF, then under the unified night medium;
  increasing reflection alone cannot satisfy this. The current candidate restores filtered concrete/roughness and
  ambient light.

#### Unified atmosphere (candidate)

**Context**

- Replacement medium in place (old banks/fringe/floor haze removed); P3 density 0.06-0.09, P1/P2 0.055-0.075.

- [~] Lead review on rendered sheets: the darker bounded haze with capped local tint.
- [ ] Open: the retained moving-body wake needs measurement.

#### Live performance and truthful evidence

**Context**

- Offline GPU at the live card size: P2 7.2-7.6 ms with strands, 6.0-6.6 without (strands ~1.1 ms); logical tick budget
  2.5 ms (measured history: Migration Plan section 8).

- [ ] Preset 2 with persistent strands currently exceeds the render budget (~14 ms median under game60): reduce
  repeated submission/preparation and prove tails without weakening the approved strands.

#### Loaded render budget

**Context**

- The prior run labelled fog-OFF rendered fog because preset activation overwrote its CLI values; it is a failed fog-ON
  run, not an A/B.

- [ ] One post-optimisation run, after the Preset 2 strand work above and step 8's Waveform Preset 4 box: the corrected
  actual-config live check under game60 on Presets 2 and 4. Verify the applied configuration, audible input and rendered
  features first (curated activation can overwrite CLI values), then packet lease/GPU envelope/culling retirement and
  finite-consumer parity, the body/birth/floor cost with the rejected volume disabled (CPU reduction as a test oracle;
  no readback or duplicate live preparation), and the replacement atmosphere's own measured budget.
