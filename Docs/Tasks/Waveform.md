# Verify Waveform camera, floor, atmosphere and performance

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The single live list of Waveform Ribbon failures, proposed corrections and required evidence, open until a
recorded-music run and the lead's judgement of the pictures close it. It leads with two side defects (slow streams
throwing tall arcs, travel never rebased) and reactivity findings that need the operator's word, then covers the
recovery baseline, four-ribbon Preset 3, particles, strands, floor, atmosphere, camera and the loaded render budget.
Tests establish mechanisms, not visual acceptance.

## Index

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
  - [Camera, retirement and cost gates (from the port)](#camera-retirement-and-cost-gates-from-the-port)
  - [From the lab](#from-the-lab)

### 7.1 Waveform Ribbon

**Context**

- This is the single live list of reported failures, proposed corrections and required evidence (proven by runs and
  judged by the lead; reactivity is the operator's).
- Tests establish mechanisms, not visual acceptance.
- Work first on body/audio/accents, then grounded camera/viewport and replacement atmosphere.
- Binding references: `Docs/Guides/Visualizer_Reactivity_Authoring.md` sections 13A-13C; control/design ownership
  [Waveform Ribbon](../Reference/Waveform_Ribbon.md) (rejected ways: its section 7); targets
  and motion bake-off, history: [lab plan](../Historical_Work/Waveform_Ribbon_Lab_Plan.md) section 5.1.
- Keep the travelling pulse and the accumulated twist (the reference's reaction model).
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

- Evidence `studio_20261105/floor4/`; measurements in Waveform Ribbon reference section 7.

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
  reference's Floor bucket.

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
  reference's Flow bucket.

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

- [~] **A full 360 degree orbit** (operator, 21 Dec: "Ideally a full 360 orbit should be possible with the waveform
  staying in its position and the far edges either fading out, mist covered or reaching our full view so there is no
  awkward cut off"). Built 21 Dec; stills of all presets, `full_orbit/20261221_trial` (cap lifted, before) and
  `full_orbit/20261221_built`.
  - **The turn is a full circle and wraps**, as Extruded Bubble's (`view_orbit_turn_wraps`): keys, drags, the Studio's
    drag (which stopped at the back in every mode that wraps, mended for all), Auto Orbit. One unit stays 35 degrees, so
    stored views and presets keep their look; a key step turns 2 degrees as in the other 3D modes (it was 0.4).
  - **Auto Orbit** has an Orbit Width: 35 degrees to each side as before, 180 goes all the way round. Its speed is now
    the degrees a second it says (it was a fifth of that; off in every shipped preset).
  - **The front is untouched**: up to 35 degrees either side 52 of 56 frames are the same, four differ by one pixel by
    one level. **The back is the front mirrored.** Between them, by how square the camera looks at the ribbons: the
    ribbons fade out to both sides (from a sixteenth of the camera's distance, gone by a third), their light eases to a
    tenth (every fold lies on one line there), and the mist's thick side turns with the camera (`ribbon_ends`,
    `mist_away`). A camera looking down needs little or none of it.
  - **The music hears the same view from every side**: the pulse's birth edge, the lift's ceiling and Auto-Zoom's bounds
    are read from the camera held at 35 degrees (`heard_view`); Follow Pulse's slide eases away end-on.
    - **A vertical pan** (a drag up or down, Pan Y in the Studio, Pan Up and Down) did nothing in this mode: the
      grounded
    orbit took the height out again. It now slides the picture, on top of Frame Shift and held to half a frame together
    with it. No shipped preset stores one.
  - Every new control driven through the real Studio on Shadow Theatre, 21 Dec (Flow's nine, Key Light's seven, Camera's
    four, the cloth's three, Surface Texture): each changes the picture, and an undo brings the value and the picture
    back exactly. The material tiles keep the light that shades a cloth.
    - **Turned a degree at a time round one moment** (all nine presets, 21 Dec): no jump anywhere, after one fault was
    mended. The ribbons' level projection (`axial_clip`) has no meaning along them, and the key light's shadow, moved
    along the ribbons to stay under the drawn ones, ran off: a dark slab on the floor from 87 to 93 degrees, which a
    still at exactly 90 did not show. The projection now eases into the true perspective between 35 and 65 degrees
    (`axial_share`). Preset 7 was a white ball end-on; the shorter fade shows its ribbons again.
    - **Frame Shift stays with the scene** past 35 degrees: the view turns about the ribbons and what they throw on the
    floor before them together. Turning about the ribbons alone left Shadow Theatre's lower half empty from behind, the
    one thing a blind audit rejected (21 Dec; it took the two glowing presets as they are, front, end-on and back
    alike).
  - [ ] Judge it moving with the music: Auto Orbit at 180, a held key and a drag; wide cards and the pinch end-on too.
  - [ ] The key light stays where it is in the world, so from behind a shadow falls away from the camera. Judge whether
    that reads, or whether the light may follow the camera as an option.
- [~] **Where the Studio's controls sit and how they are shown** (operator, 21 Dec: "do a UX pass for where each control
  is placed and how it is shown some are poorly arranged/placed"): every Waveform page, its groups, order, conditions
  and units. The operator allows changes to the presets where one would help. Built 21 Dec (candidate, the operator has
  not seen it): eight pages for the former four, the folds, cloth, rims, bead, camera and auto orbit in panels of their
  own; each feature opens with its switch and hides its rows, card and life bar while off; units in the value boxes,
  turn and tilt in degrees. The Mist and Floor cards went: they repeated the preview above them over half of their
  panels.
- [~] **Settings audit of the new controls** (21 Dec, by a reader who did not build them): no wrong default, no stored
  value lost, no per-frame read; load, preset, Custom, import and reset fill a missing key alike. Fixed from it:
  Filament Sheen is greyed without a Key Light; fold and cloth tooltips name what they act with; Frame Shift, Waist Sink
  and Perspective reworded; the reference has the section it lacked (`Visualizer_Reference.md` 16D). Found on the way
  and fixed for every Studio: percent settings read `0.70` beside tooltips that quote percents; value boxes now say what
  the control's own text says. Left as designed: Shadow or Light Strength dragged through 0 builds the program's other
  form once, so presets that cast nothing carry no shadow pass.
- [~] **Judge the reactivity afresh, after the settings audit** (operator, 21 Dec: "you probably shouldn't test the
  reactivity and pixel proofs on waveform given the extensive intentional changes we've made. Reactivity should be
  judged again [on] our reactivity knowledge and simulated real music clips with a clear focus on not pinning, big
  swings and motion speeds noticably changing throughout a song"). No comparison with old pictures or old traces: every
  preset and Shadow Theatre on the recorded clips, by the method of `Docs/Guides` and the reactivity notes; nothing at
  its ceiling for long, wide swings between quiet and loud, and travel, roll and swell visibly quicker and slower
  through a song. Judged 21 Dec on nine recorded songs back to back (`reactivity/20261221_fresh`, `judge.txt`):
  - *Pinned:* Height in presets 1, 3, 4 and 8. Their Height row listens to the bass at 1.3-1.7 times its strength, so in
    loud songs it sits at 0.88-0.92 of its drive (preset 3 in every song); presets 2, 5, 6 and 7 listen to loudness and
    range over 0.0-0.8. Those four rows were set by hand in the Studio. The operator, 21 Dec: "Ease them": each row's
    gains scaled as one, its mix of sources kept (presets 1 and 8 x0.5, 4 x0.65, 3 x0.3, whose row sums all six
    sources). On the nine songs the share of a song at the ceiling falls from up to 93 % (preset 3: 58-99 % in every
    song) to at most 9 % (1 and 8), 11 % (4) and 16 % (3), beats move the Height 13-62 % (preset 3 0-14 % before) and
    the quiet-to-loud swing within a song stays 1.3-7.6 times. Quiet passages sit lower than before: that is the room
    the loud ones swing into. Drives only (`ease.py`, a dynamics run on `20261221_fresh/chain.npy`); no stills.
  - *Swing:* size 1.3-5.3 times between quiet and loud inside a song; preset 7 widest, preset 3 least.
  - *Speed:* roll changes 1.6-2.7 times in every song. Travel did not change at all in presets 1-3 and 5-8 (both Stream
    Speed handles stood together); its follower works (0.1-0.9 over the songs, preset 4 uses it a little). The operator,
    21 Dec: "do the adjustment and save them": each now runs from about two thirds of its former speed to twice that low
    end (presets 1-3 and 8 1.03-2.06, 5 0.8-1.6, 6 0.97-1.94, 7 1.16-2.32), so a passage of middling loudness travels as
    before, quiet ones slower, loud ones faster. Preset 4 keeps the operator's own 1.54-2.49. Not replayed or looked at
    after the change, at the operator's word.
  - *Shadow Theatre* was the weakest: pinned like preset 1, beats 6-16 % of its size, one travel speed. Its Height row
    follows loudness now, its travel runs 1.3-3.0, beats bend, lift and breathe: size 1.8-2.5 times within a song
    (1.3-1.8), beats 12-24 % (8-13 %), at the height ceiling at most 15 % of the loudest song, curves no sharper than
    before. Below a travel of about 1.3 a quick beat packs its bumps into a regular ripple: the slow end stays there.
- [~] **More sections in the Studios' top bar** (operator, 21 Dec, with a picture of Waveform's four tabs in a mostly
  empty bar: "Plenty of room for more control sections in the bar as well, applies to all studios but this one the most
  it seems"). Built 21 Dec (candidate, the operator has not seen it): one page table for all nine Studios
  (`ui/studio/pages.py`; five adapters built their tabs from the buckets by copies of one loop); Neon Lake 7 pages (5;
  its Sky was one list of 33 rows), Extruded Bubble 7 (5), Bubble 5 (4), Sphere 4 (3), Spline Curve 4 (3); Spectrum,
  Extruded Spectrum and Oscilloscope keep their count with fuller panels.
- [ ] Stable eye height above the floor, approach/retreat and orbit, waveform always in view and no
  escape into ugly areas.
- [ ] Admit a genuinely near-flat tilt with visible floor.
- [ ] Keep eye/basis, navigation, editor markers and saved pose under the shared owner; preserve continuous/infinite
  body with no exposed ends and complete Edit scaffolding.
- [ ] Reproduce the new cut-to-black at one end and staggered entry at the opposite end against recorded wide/angled
  playback.
- [ ] Current visual route (operator delegates the choice): a restrained long-lens Perspective primary view,
  calibrated with a farther physical eye and narrow lens together; preserve stable height, orbit and actual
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
- [ ] **Rain Slick beside its [plate](Design/N4_d_Receivers.md#rain-slick-floor):** a thin broken rim of colour along
      the waterline, rain rings on the pools ([the struck water](Design/N6_1_Surface.md)'s field), form on the near
      right bank, and the lone boulder on its edge set down.

#### Unified atmosphere (candidate)

**Context**

- Replacement medium in place (old banks/fringe/floor haze removed); P3 density 0.06-0.09, P1/P2 0.055-0.075.

- [~] Lead review on rendered sheets: the darker bounded haze with capped local tint.
- [ ] Open: the retained moving-body wake needs measurement.

#### Live performance and truthful evidence

**Context**

- Offline GPU at the live card size: P2 7.2-7.6 ms with strands, 6.0-6.6 without (strands ~1.1 ms); logical tick budget
  2.5 ms (measured history: Waveform Ribbon reference section 7).

- Today's cost: [Benchmarks](../Reference/Benchmarks.md#what-each-visualizer-costs).

#### Loaded render budget

**Context**

- The prior run labelled fog-OFF rendered fog because preset activation overwrote its CLI values; it is a failed fog-ON
  run, not an A/B.

- [ ] One post-optimisation run, after step 8's Waveform Preset 4 box: the corrected
  actual-config live check under game60 on Presets 2 and 4. Verify the applied configuration, audible input and rendered
  features first (curated activation can overwrite CLI values), then packet lease/GPU envelope/culling retirement and
  finite-consumer parity, the body/birth/floor cost with the rejected volume disabled (CPU reduction as a test oracle;
  no readback or duplicate live preparation), and the replacement atmosphere's own measured budget.

#### Camera, retirement and cost gates (from the port)

- [ ] History, continuation and persistent strand retirement across the widest admitted view and the slowest stream.
- [ ] Four ribbons in geometry, transformed clearance, accents, light, collision and reflection.
- [ ] One program prewarmed per preparation opportunity; no shader burst on first playback or a feature switched on.
- [ ] Atmosphere, strands, sparks and reflection Off retire their own work and resources.
- [ ] Whole-frame median and tails by quality tier at 1080p, 1440p and 4K and on several displays, with the applied
  settings and recorded source.
- [ ] Slow motion: world anchoring, smooth density, floor detail and reflections, persistent strands.
- [ ] Replay recorded wide and yawed views with living particles and held strands: body and accent coverage, resize
  stability and reflections without exposed ends or phase jumps.

#### From the lab

- [ ] Floor reflection: roughness, filtering and material scale until smooth concrete, gentle blur and coloured dark
  gaps agree with the references.
- [ ] Reflection registration under a moving eye (an off-centre coloured light; the same logical snapshot, no lag).
- [ ] Fine strands and points at native pixels, several subpixel offsets and small cards: nothing sparkles or crawls.
- [ ] Bloom-off and emission-only pictures: crossings neither wash out nor clip the dark gaps.
