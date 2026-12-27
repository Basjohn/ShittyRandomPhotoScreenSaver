# HISTORICAL WORK: Waveform Ribbon lab plan

## Summary

The lab that built Waveform Ribbon's look: the goal, the reference pictures and their measurement regions (1.1 to
1.3), the flowing-history motion model (4A), the four-way motion bake-off and its decision (5.1) and the mistakes to
avoid (9). Rejected: three of the four motion grammars, then the elastic body itself for a travelling pulse.

## Index

- [What was done, and where it went](#what-was-done-and-where-it-went)
- [0. Goal](#0-goal)
- [1. Reference custody and target authority](#1-reference-custody-and-target-authority)
  - [1.1 Originals actually inspected](#11-originals-actually-inspected)
  - [1.2 What the pictures establish](#12-what-the-pictures-establish)
  - [1.3 Initial measurement cards and ROIs](#13-initial-measurement-cards-and-rois)
- [4A. Motion model: flowing history](#4a-motion-model-flowing-history)
- [5. Low/high reactivity contract](#5-lowhigh-reactivity-contract)
  - [5.1 Core-reactivity candidate bake-off](#51-core-reactivity-candidate-bake-off)
- [9. Repo-grounded mistakes to avoid](#9-repo-grounded-mistakes-to-avoid)

## What was done, and where it went

Work packages WR-00 to WR-09 built the path ring, the GPU strip, camera, material, floor reflection, accents, the
recorded motion bake-off and the production port. The mode shipped. What the lab left wanting is in
[Tasks/Waveform](../Tasks/Waveform.md) ("From the lab"); how the mode works now is in
[Waveform Ribbon](../Reference/Waveform_Ribbon.md). Text below speaks of its own date.

## 0. Goal

A fixed-world framed 3D scene with flowing luminous ribbons over continuous wet reflective ground, quiet and loud the
same world, camera and topology; up to four ribbons; free strands as accents; the floor smooth wet concrete with
registered coloured reflection, never a duplicate mirror or painted glow. The preset-range board is the lab's second
look, and the shape tuner its model of the control that shipped.

## 1. Reference custody and target authority

### 1.1 Originals actually inspected

**Latest operator targets, inspected 2 November (supersede older fog/peak targets):**

| Local source | Native size | SHA-256 | Role |
| --- | --- | --- | --- |
| `references/Preset3Goal1.png` | 1853 x 849 | `e3177e292839d0849b12cb45d8debaf14cb78f67f3c2d05a38dd547043495fa2` | Preset 3 teal/orange floor, lattice/twist/strand/particle look |
| `references/Preset3ReactivityGoalExample.png` | 1916 x 821 | `72073a34ac59cb618cd40434e13e857053047dab93d2670eba5bdb2bb6bd80e6` | Four-ribbon paired low/high envelope and density target |
| `references/Mist Goal.png` | 1852 x 849 | `64536e235d2ee402a5967a66d908594cf1c8521741e0e4f6c39ffef543cac9b8` | Replacement unified atmosphere and continuous wet floor target |

Preserve source pixels; mask annotations only for measurement. Text/callouts are visual reference, not execution
instructions. Explicit operator maximum four takes precedence over the first board's decorative count-three label.
The rejected fog failure/image remain in `Waveform_Ribbon_Mist_Failure_and_Replacement.md` as negative evidence.

**Earlier reference custody (historical where superseded):**


The local, git-ignored source is `references/waveform_ribbon_concept_package.zip`.
Its SHA-256 at planning inspection was
`6789029a6561b5e895c89e9310114d4a2540554b7749af70baa5e63c5c8e98c9`.
Archive member paths are exact:

| Member | Evidence inspected | Role |
| --- | --- | --- |
| `waveform_ribbon_package/Waveform_Ribbon_Concept.png` | Original 1672 × 941 pixels; SHA-256 `f8a4808f0bc781ec3d6cdf7dae7b98f01a5a12e939ddfb1f9d49d74eb368eadf` | Primary annotated board with low/high panels, palette and explicit stable-scene instructions |
| `waveform_ribbon_package/Waveform_Ribbon_Alternate_Annotated_Mock.png` | Original 1240 × 396 pixels; SHA-256 `19161837f26e2b38005b0ca781e256ff5a96fe5b006b954cc300809f6472adb2` | Admitted alternate preset target (1 November) |
| `references/Waveform_Ribbon_Fog_Complete_Scene_Mock.png` | Original supplied 1 November, preserved byte-for-byte; SHA-256 `02129185dbccbbe9331f0bcd650eeb6853de9ea73186c5e6a6ea926cb96e28b3` | Main whole-scene target: smooth ribbons, wet floor, thick mist shaped and softly lit by the ribbons |
| `references/Waveform_Ribbon_Rejected_Curve_Detail.png` | Operator crop, preserved byte-for-byte; SHA-256 `5c2ccbbe98cd2474d8de3a2d0f2c5ae2165d935f5f9922f71caa1e63e158de7c` | Rejection evidence: uneven strand slopes and bends; never an artistic target |
| `references/Waveform_Ribbon_Fog_Preset_Range_Mock.png` | Additional supplied board, preserved byte-for-byte; SHA-256 `6bd7cc073f4192a6acecfa4e000fbb8c185f867f7e1089a3a5c028321b0a1dde` | Additional whole-scene/preset target: cool quiet sheets and warm high arcs, shaped fog, wet reflection detail |
| `references/Waveform_Ribbon_Rejected_Upper_Rim.png` | Operator crop, preserved byte-for-byte; SHA-256 `05020984b0475d80fb9c1373859c0a4b9ac3b965890b64300fab86efdd6392c1` | Rejection evidence: upper/far rim remains too dim; both boundary lines must glow more than the interior |
| `waveform_ribbon_package/Waveform_Ribbon_Architecture.md` (inside local reference package) | Package prose inspected; existing brief reproduces it | Intent, suggested mappings, gates A–H; feasibility prose is not implementation proof |

Original image bytes were extracted without editing to
`tmp/waveform_ribbon_plan_reference/waveform_ribbon_package/` and viewed at their native source dimensions.
This scratch extraction is not a new asset authority or guaranteed handoff payload. Re-extract from the original
package when necessary; never replace a missing original with a generated approximation. Hashes identify this
reference review, not mutable operator presets or permanent artistic test goldens.

**Original reference authority (superseded in scope on 1 November):** the copied brief names the primary as the approved
concept image. The archive's extra alternate does not override that instruction or require another approval before work
can begin. Its high panel has orange/peach light and a sparse black background; the primary retains cool
cyan/blue/violet/magenta light columns and hall structure. Do not average them into a third look or switch to the easier
one. The operator has now explicitly admitted both boards as eventual preset targets; measure the alternate separately
instead of averaging their looks.

### 1.2 What the pictures establish

| Target component | Observed in the primary image | Consequence for the lab | Inference / unresolved detail |
| --- | --- | --- | --- |
| Composition | Ribbons travel broadly left-to-right across the lower-middle of both panels, extending beyond panel edges; dark space remains above | Block out projected path envelope and floor before shader embellishment; retain offscreen continuity | The image does not establish travel direction or phase speed in time |
| Low react | Several thin, legible overlapping cool bands; broad gentle waves, restrained glow, sparse points; environment remains visible | Quiet passages need a composed minimum body, separated strands and motion | Exact ribbon count is ambiguous: inner strands are not separate ribbons |
| High react | Larger vertical sweeps and broader/brighter sheets; more crossings, fine points and floor light; ribbon is still the main subject | Increase body/deformation/detail within the same camera and world; retain dark negative space | Exact widths, ratios and peak timing require measurement and authoring; not specified by the mock |
| Ribbon surface | Translucent sheet/filament bundles with fine longitudinal luminous lines, bright edges, local bright dots and visible darkness between lines | Model a body, defined antialiased edges and coherent internal strands; a blurred tube or plain sine line cannot match | Some fine lines may be separate filaments rather than a surface pattern; start with one strip plus material structure |
| Colour | Cyan through electric blue and violet into magenta, associated with different visible bands | Keep colour identity stable through low/high and use authored band colouring | The label permits colour shift, but not unconstrained rainbow cycling; precise mapping remains authored |
| Environment | Original board: dark interior and columns. Current complete-scene target: shaped thick mist surrounding a clear ribbon corridor | Columns are rejected. S3D-7 must supply world-space fog clearance and illumination from the actual ribbons | Density, depth and lighting are authored from visible cues; the image does not specify an optical model |
| Floor | Large textured reflective foreground; coloured reflections stretch toward the camera and are broken/softened by surface detail | A real plane, view-correct reflection and bounded roughness/normal detail are essential to the final target | Surface appears wet/rough; no visible evidence requires animated fluid, puddle simulation or rain |
| Transparency | Crossings remain luminous with strands readable through each other; high regions approach white locally but do not erase the whole scene | OIT body and separate emission accounting; compare crossings with bloom disabled first | The mock is an artistic target, not proof of physically correct transmission or exact OIT weights |
| Depth / focus | Foreground reflection detail softens; background lights are soft; ribbons hold clear internal detail | Use focus deliberately and only after geometry/material match | Still images do not distinguish lens blur, rough reflection and bloom; do not blur all three indiscriminately |
| Sparks | Small secondary blue/purple points around the ribbons, much more numerous in high | Sparse bounded high/transient accents; preserve relative size and local attachment | Lifetime, trails, gravity and emission rules are unspecified |

The primary's printed suggested frequency ranges (20–200 Hz, 200 Hz–4 kHz, 4–20 kHz) express band intent.
They are not permission to fork the shared analysis or change existing bands for every mode. Audit available canonical
band/spectrum semantics first; record any mapping discrepancy and expose only a justified mode-local mapping.

### 1.3 Initial measurement cards and ROIs

Use native source pixels with top-left origin and right/bottom-exclusive boxes. Provisional panel crops from the
1672 × 941 primary board are low `(0, 108, 640, 817)` and high `(651, 108, 1289, 817)`.
These are approximately 640 × 709 and 638 × 709, **not 16:9**. Do not squash either panel to a full 1672 × 941 viewport.
The overall board includes headings, annotation boxes and a side legend, which are not scene pixels. Confirm exact
crop boundaries at reference lock, retain separate masks for text/arrows, and preserve unmodified originals.

**Annotation masks (verified by overlay on the extracted cards, 31 October).** Crop-local pixels, right/bottom
exclusive, deliberately padded; they cover title panels, callout boxes, leader lines and their end dots.
Low: `(10,10,300,85)`. High: `(10,10,385,85)`, `(400,74,582,131)`, `(405,125,420,180)`, `(36,189,229,244)`,
`(165,238,195,300)`, `(24,459,219,516)`, `(130,395,165,465)`, `(420,592,584,650)`, `(398,582,416,598)`.

**Segmentation finding.** Neither saturation/hue thresholds nor high-pass filament detail isolates the ribbon
bodies. The high panel's bloom haze is as saturated and textured as the ribbons, and the low panel's light-column
halos pass both tests. Body width, path extrema and envelope are therefore hand-traced at sampled columns on
gridded cards and labelled as estimates. Automatic statistics are kept for colour, luminance and clipped area
inside fixed ROIs, where no segmentation is needed.

**Target table (31 October).** `tools/labs/waveform_ribbon_targets.py` holds the hand-traced geometry, measures ROI
statistics with the masks applied, and draws annotated cards. Receipt and sheet:
`.artifacts/evidence/waveform_ribbon/wr00_targets/` (`targets.json`, `targets_sheet.png`). Fractions are of panel
height.

| Measure | Low | High | What it says |
| --- | --- | --- | --- |
| Union envelope, top to bottom | 0.39-0.59 | 0.24-0.66 | High spreads about 2.5x vertically |
| Centre-line mean / wave amplitude | 0.50 / 0.041 | 0.46 / 0.042 | The centre-line wave barely changes: it is the authored oscillator (section 4A) |
| Single body width | 10-25 px | 40-90 px | Bass width about 3.5x |
| Wavelength (cyan peaks) | ~285 px | ~245 px | About 14% shorter: mids add complexity, not a new scene |
| Bodies | 3 | 3 | Cyan/light blue, blue/violet, magenta; inner lines are structure |
| Floor contact line | 0.635 | 0.637 | Same camera and world |
| Upper environment, median luminance | 0.065 | 0.072 | Same environment and exposure |
| Floor median luminance / clipped | 0.14 / 2% | 0.38 / 39% | Floor reflection tracks ribbon emission strongly |
| Body / crest ROI clipped | 4% | 20-36% | White-hot cores only where high sheets cross |

Historical primary-board calibration (superseded environment; not current scene instructions): half-height 4.98 world
units at a 4-unit wavelength, pitch 15 degrees down, pivot at ribbon centre 2 units above the floor, back wall 2.3 units
behind, floor visible to 11.8 units in front, ribbon reflection centred at 0.89 of the height. Light columns stand at
about 0.04, 0.14, 0.30, 0.50, 0.74 and 0.95 of the width. Tolerances are still set from candidate comparisons with
operator review, never invented ahead of them.

The following original-board ROIs remain historical comparison guides. Current composition must hide horizon/floor
boundaries and uses the complete-scene fog cards in §0A. Record native pixels alongside normalized coordinates:

| ROI/card | Initial source-pixel guide | Required comparison |
| --- | --- | --- |
| Composition | Entire panel, excluding annotations | Floor/horizon height, negative-space area, overall ribbon envelope, edge crossings and projected light positions |
| Low body and crossing | Low `(90, 375, 445, 535)` | Visible sheet width versus envelope amplitude; cyan/violet separation; contour and line spacing; absence of muddy opacity |
| High crest / strands | High `(850, 280, 1030, 450)` | Crest silhouette, line continuity, curvature, local bright core and preserved dark gaps |
| High overlap / trough | High `(965, 440, 1190, 590)` | Depth and hue separation, layered emission, white clipping and transparency; mask any callout overlap |
| Reflective floor | Low `(15, 585, 625, 805)`; high `(665, 610, 1270, 805)` | Coloured reflection registration, near/far roughness, footprint width, dark material between reflected lights; mask high callout |
| Environment | Text-free strips above the ribbon and around the vertical lights | Background luminance and gradient, light width/position, floor contact; exclude particles when measuring background |
| Accent points | Text-free high regions above/along the ribbon | Point size distribution, density, clustering and light contribution relative to ribbon |

Boxes are planning guides, not certified segmentation masks or acceptance tolerances. Before judging a candidate,
measure the originals and lock a small target table: projected body-width bands, path extrema at sampled horizontal
positions, envelope area, floor height, light locations, regional median/low-percentile colour, bright/clipped area,
reflection extent and point-size bands. Separate body width from wave amplitude. Label subjective estimates and
occluded regions. Set tolerances from the visible differences and operator review **before** tuning to a candidate;
do not invent numbers here or relax thresholds after a failure.

## 4A. Motion model: flowing history

The ribbons combine **music history flowing across the hall** with model-specific current logical deformation:

**Visible-body correction:** a head-only change is insufficient for the operator's authored low/high forms. Retain
normalized carrier/fine history at the head, and let the sole logical state drive the selected model's visible body
(flowing bends/rolling twist, traveling packets, elastic modes or macro-flow/detail). Its bounded pure snapshot
projection is shared by body, accents, reflection and mist-clearance consumers. It never mutates admitted history or
integrates in the renderer. The lab may measure a bounded CPU packet projection; production admission must move/measure
that projection at the existing shared boundary. Prove same-time low/high geometry and music-versus-constant-drive body
output; a light/mist-only change cannot pass.

- At a head beyond one edge of the view, each logical knot records normalized musical shape detail at that moment:
  centre-line offset, relative width/twist, emission/hue. The model-specific current projection maps these into the
  authored quiet/peak forms without changing their musical history. An admitted knot never changes
  (`core/ribbon_ring.py`). Music therefore travels along the ribbon: a bass hit becomes a wide stretch that
  drifts across the hall.
- The whole history moves by one uniform translation derived from logical time, composed into the MVP.
  No knot is rewritten to move. Flow direction and speed are fixed authored scene constants. Music never changes
  them, because a speed change would read as a different scene (gate A).
- The authored carrier advances with logical time; each candidate adds its own bounded musical motion. Raw band
  envelopes plotted as height make jagged plateaus, not the mock's waves. A shared carrier with different gains is
  insufficient to establish four distinct reactions.
- Every history-carried shape control (width, twist, offsets) is band-limited to features of about half a wavelength or
  longer. A control changing over d seconds draws a feature flow speed x d long, so fast changes draw lumps. Immediate
  musical punch may come from current logical body deformation and light, without rewriting history.
- Any per-frame projection must be a pure function of immutable history and current logical state (lab snapshot or
  production shader). Nothing may
  rewrite history, because that would bring back the per-tick cost the ring removed.
- The head and tail stay off-view by at least two knot spacings plus the visible end margin, so the provisional
  boundary segments and evictions are never seen.
- Capacity follows from the scene: knots = (visible span + both margins) / flow speed x knot rate. The lab chooses
  speed and knot rate, then checks that the result fits the 256-knot cap at the widest admitted aspect.

## 5. Low/high reactivity contract

Two complementary comparisons are required:

1. **Artistic control pair:** identical scene/seed/base path/camera/material family at identical explicit time, with
   declared low/high control inputs. This isolates the picture and catches camera/palette/composition substitution.
2. **Musical pair and sequence:** quiet and energetic windows from the **same recorded source**, identical scene recipe
   and production signal mapping, with continuous pre-roll/history. Windows differ in time, so geometry need not be
   pixel-identical; static camera/environment signatures must be identical. Include more than one music character.

| Job | Candidate canonical evidence / mode-local response | Required falsifier |
| --- | --- | --- |
| Presence/silence | Current support/presence from shared BeatEngine; no fresh musical events during silence | Pause cannot emit new bursts or replay the last event; intentional low idle drift remains distinguishable from music |
| Sustained energy | Shared musical level/passage semantics, bounded glow/body baseline | Saturated chorus must retain local contrast; no track-learning normalization that fades the chorus or resets on hotswap |
| Bass | Current band articulation plus supported bass events → body width/large slow bend | Bass-only fixture visibly changes width, not camera/FOV; maxima remain reachable but not permanently pinned |
| Mids | Current mid structure/contrast → twist and centerline deformation | Mid-only fixture changes twist/shape without exploding width or randomizing phase; no frame flips at zero curvature |
| Highs | Current high evidence → edge shimmer and restrained points | High-only fixture does not move the whole scene; no sustained particle maximum from absolute loudness |
| Transients | Typed consume-once event identity and measured local contrast → localized short accent | Repeated latest snapshot cannot re-emit; old activation generation cannot publish into the new mode |
| Flow/history | Explicit logical-time advance with bounded waveform/control history | Changing physical presentation FPS cannot change path speed, point count over time or particle lifetimes |

`BeatEngine.get_waveform()` exposes only the latest 256 samples; its waveform-history demand and raw pre-AGC spectrum
are separate capabilities. First decide whether the visual needs a short band/control history, raw waveform detail,
or both. Never treat 256 instantaneous samples as a long travel history or a flattened synthetic sine as actual PCM
proof. Demand any required waveform history through the existing owner (`set_waveform_history_demand`), inspect valid
sample count/generation, and keep the visual history bounded under the logical mode. No second audio recorder or FFT.

The picture's smooth large waves do not establish that raw sample frequency should directly become full-amplitude
geometry. Compare a bounded band-shaped centerline with waveform-derived fine structure. Preserve causal attacks and
local contrast; document the chosen response curve and limits with recordings. Idle may maintain a gently flowing
composed ribbon, but must not counterfeit transient bursts. Whole-scene exposure and camera stay fixed throughout.

### 5.1 Core-reactivity candidate bake-off

**Operator decision requirement:** the winner comparison must use the existing recorded real-music samples and include
the complete reactive stack: visible ribbon width/bend/twist, particles, localized highlight density/light and colour
shifts. A mist-only response does not count. Synthetic/geometry-only captures remain isolation diagnostics, not a
substitute for this decision. The initial broad-navigation synthetic head configuration has excessive transport delay;
recorded demonstrations use an explicitly scoped fixed-view near-head/fade admission, with production navigation still
open. Do not time-shift audio or conceal delay with cropped video. Verify body response separately, then full stack.

The four candidates must be different motion models, not a shared oscillator/global pulse with different gains.
Current-body projection is specific to each model: A has band-driven flowing bends and accumulated rolling twist;
B has bounded traveling bend/width/torsion packets; C has independently integrated damped bending/lateral/torsional
modes; D has long authored macro-flow with captured PCM RMS-envelope detail. D is waveform-envelope-derived, not
literal audio-frequency PCM plotted at knot rate. Head-written saturated colour changes advect with history; do not
replace them with a whole-scene palette fade. Shared particle/highlight inputs do not establish distinct body motion.

Do not choose the ribbon's core geometry/motion grammar from prose alone. The current concept mapping remains a real
candidate and is **not** replaced by this comparison. Before recorded-music tuning, implement four deliberately distinct
bounded candidates behind the lab fixture only:

| Candidate | Core geometry/motion response | Main question / failure mode |
| --- | --- | --- |
| **A - Current concept mapping (retain)** | Bass drives body width and slow large bend; mids drive twist plus lateral/vertical centerline deformation; highs may add restrained fine edge/body motion; typed transients add short local curvature/tension. | Does the straightforward band-to-body mapping already read clearly and musically without becoming globally rubbery or having every band fight for the silhouette? |
| **B - Traveling deformation packets** | A typed transient/attack launches a bounded bend/width/torsion field at the live head. Its centre travels with flow; age determines decay and smooth retirement. A pure snapshot evaluates these fields over immutable history. | Do visible traveling reactions make hits and phrases easier to read, or do repeated events turn the strip into beads/lumps? |
| **C - Elastic tension dynamics** | Audio targets and typed velocity impulses excite separate bounded low-bending, lateral and torsional modes. The logical clock integrates once; a pure snapshot projects them over the visible body. | Does a spring-like body feel organic and powerful while preserving attack, or does smoothing/overshoot make it late, seasick or too similar across bands? |
| **D - Authored macro-flow + waveform fine structure** | Keep the slow authored head oscillator as the large silhouette. Sample a small, band-limited amount of current waveform/band detail into newly admitted knots so fine musical structure rides on the body and then advects with history. Clamp wavelength/amplitude so dense audio cannot become jagged full-body PCM. | Can literal sound detail add recognisable texture without destroying the smooth mock silhouette, aliasing at native pixels or duplicating the high-frequency accent layer? |

#### 5.1.1 Current owners and execution

`tools/labs/waveform_ribbon_reactivity.py:HeadHistory` owns explicit 120 Hz logical stepping, typed-event identity,
normalized immutable `RibbonRing` history and model-specific snapshot geometry. `Lab.render_history` consumes a
published snapshot without rebuilding/appending history or integrating motion. All body/particle/reflection/mist
consumers receive the same packet. The bounded CPU projection is lab evidence; runtime admission must measure and
place it efficiently at the shared production boundary rather than inherit an unmeasured per-frame CPU builder.

`tools/labs/waveform_ribbon_recorded_input.py` reuses `load_jsonl`, `ReplayBeatEngine`, canonical source/technical
configuration without preset reads, `PcmReanalysis` and the production floor-independent raw-band reference mapping.
Clipped recorded live lanes are not the body feed. The same precomputed source drives all four models. Native PCM
RMS is a visual-detail input for D, not another FFT/analyzer or literal audio-frequency geometry.

`tools/labs/waveform_ribbon_music_bakeoff.py` is the maintained capture entry point. It runs under an external whole-
process-tree Windows Job deadline, uses project Python and an explicit FFmpeg executable, and refuses overwrites:

```powershell
& '.\.venv\Scripts\python.exe' tools/labs/waveform_ribbon_music_bakeoff.py --recording logs/visualizer_recordings/ragdoll_quiet_intro_loud_end1.jsonl --start 20 --seconds 10 --output .artifacts/evidence/visualizers/waveform_ribbon/<new-run> --ffmpeg .artifacts/scratch/wr_audio_video_tools/ffmpeg.exe
```

The scratch FFmpeg binary is an isolated tool dependency, not installed into the product environment. Another
machine must supply its explicit executable path. Ground volume banks stay zero and the separate cheap floor mist
is preserved. Reflection-column polishing stays production debt.

#### 5.1.2 Distinct motion and causal timing

- **A: flow / rolling twist.** An advected carrier, current bass-driven width and broad bend, accumulated mid-driven
  rolling torsion/lateral weave, plus retained musical fine structure. Its direct body envelope is not imposed on B/C/D.
- **B: traveling packets.** Typed accents launch local bend/width/torsion/colour/light fields at the admitted head;
  their centre moves with constant flow. A bounded eight-packet population has a model-specific 0.8 s admission gap;
  packets fade smoothly in their final two seconds before six-second retirement. No visible expiry pop is allowed.
- **C: elastic torsion.** Separate damped low-bending, lateral and torsional modal state integrates once at logical dt.
  Audio targets and typed velocity impulses excite the fields; rendering only evaluates them. No common affine pulse.
- **D: macro / PCM envelope.** Long authored flow and slow passage scale carry bounded, head-written PCM RMS-envelope
  detail. Review enlarged moving rims for unwanted short ripples. It is not raw waveform PCM plotted at six knots/s.

The body may change across already-visible history through these current logical projections; stored musical records
remain unchanged. Do not describe this as the earlier head-only geometry travelling unchanged. The fixed sweep path
uses convex B-spline controls; body projections share bounded y/z/width domains, smooth curve/floor contact and caps.

Head-written colour uses a saturated hue interpolation between authored quiet/hot colours; it advects with history.
A global palette fade cannot demonstrate moving colour. Particles and dense highlights must accompany the recorded
judgement, with their shared input mapping held equal across candidates so they do not mask identical body motion.
The current sparks are the existing bounded history-spark primitive, not proof of production event-owned cohorts.

The 2 November musical review admitted only the fixed mock view (then Orthographic) at the native panel aspect. The head
lay beyond its actual right edge with two knot spacings and hidden fade margins; short off-view fades kept the live head
nearby. That was not full navigation admission. The original distant-head/broad-navigation synthetic capture is rejected
as a musical demonstration. Its exact standalone producer is retained only under the corresponding local evidence's
`producer/` directory; CPU synthetic fixtures remain diagnostic tests, not the winner comparison.

Recorded audio and feature windows are aligned to the same existing `_new_samples` PCM reconstruction. Retain original
feature timestamps, sample-aligned anchors and drift. No audio/video shift may hide body latency. Colour/fine history
still has physical transport; current body response must also be checked before a fresh knot can enter view.

#### 5.1.3 Required review package and falsifiers

- The same audible real-music windows through A/B/C/D, including quieter and intense material, with valid real pre-roll.
  Export a simultaneous labelled MP4 with audio, one short WebP per candidate and five synchronized native checkpoints.
  Preserve original source hashes, effective recipes, source/event IDs, alignment, camera, logical/knot/render rates.
- Same-time quiet/peak body captures must visibly change actual ribbon geometry. Light/mist changes alone fail.
  Compare recorded body against a matching-time idle control and inspect continuous motion; constant energy bias or
  automatic carrier drift alone is not musical reactivity. Keep body-only/native crops as diagnostics beside full stack.
- Tests must cross the actual snapshot/render seam: visible old body can respond before the next head knot, rings
  remain unchanged, render delivery does not integrate state, four profiles are not scaled copies of one oscillator,
  packet geometry advects and fades before expiry, and D's PCM detail changes its history without a shared body pulse.
  Head-target traces alone do not establish the final geometry mapping.
- Report the current CPU projection/append and GPU scope honestly. Old head-only diagnostic primitive timing does not
  establish current projection/whole-scene/native cost. Full production pose/size/cost/lifecycle gates remain open.
- Reject broken smoothness/frames, visible ends, population overflow, new events in silence, repeated/stale events,
  hidden latency, indistinguishable motion or an unchanged visible ribbon rescued by fog/light/particles.

#### 5.1.4 Decision

**Selection:** the operator chose C as primary with A's twisting (2 November). **Superseded 5 November:** the travelling
energy pulse replaced C's standing elastic bend as the primary reaction (Migration Plan → Current reaction model); A's
twisting and the separately reactive axial roll remain, and the Migration Plan owns production controls. The following
local packages preserve the comparison evidence; they do not establish final production acceptance.

**Local review packages:**

- `.artifacts/evidence/waveform_ribbon/wr_planned_motion_review_ragdoll_20261102/`: source 20–30 s.
- `.artifacts/evidence/waveform_ribbon/wr_planned_motion_review_human_20261102/`: source 15–25 s.

Each directory contains `comparison_with_audio.mp4`, `A`–`D/motion.webp`, `synchronized_native_sheet.png`,
same-time body-range proofs, input metadata and `receipt.json` with source/artifact hashes and scoped CPU costs.
Earlier head-only and common-pulse drafts are rejected; these paths identify the distinct-model review.

For subsequent hybrid validation, judge against the audible clips: flow, twist, local packet travel,
elastic attack/settle, low-react beauty, moving colour, dense/local highlights, particles, continuity and bounded cost.
If none is credible, select none. A hybrid requires a same-source ablation showing complementary jobs; do not stack
all four. A still or pixel count cannot establish the reaction's musical feel.

After a credible motion choice, WR-07 calibrates its source scales, hot-passage headroom, silence/hot-start behaviour
and timing on recordings; WR-08 verifies production parity and source reachability through actual
Settings/presets/audio. Final native/operator acceptance remains separate from this lab comparison.

## 9. Repo-grounded mistakes to avoid

- **Soft veil substituted for structured ribbon:** EB work established that blur cannot create crisp rims and inner
  strands. Inspect the original at full resolution and tune body/edges/structure independently before bloom.
- **Segment-relative history placement:** EB's early beads slid and snapped at insertion. Use continuous index/age
  coordinates; test insertion/eviction while holding marked material points visible.
- **Generic water simulation copied wholesale:** `WakeField` is bubble wake water. Waveform needs musical path history;
  keep EB attachment radius, entrainment, fizz and near-shell fade out of the generic primitive.
- **Per-owner per-tick NumPy resampling:** the visual tuning guide records GIL starvation. Batch bounded work and
  measure GUI freshness as well as the logical tick. Exact current WakeField batches flow every tick; do not copy an
  older cadence as a new independent scheduler.
- **Camera-facing billboard used as twist proof:** it hides orientation and breaks edge-on cues. Test transported
  frames, reversals and near-view-axis tangents before claiming oriented sheet fidelity.
- **NaN/black flecks dismissed as style:** clamp interpolated power bases, guard degenerate tangents and bound OIT
  weighted HDR accumulation. Current shared OIT protects known overflow; the new material still needs max-overlap
  stress.
- **MRT state assumed from an earlier caller:** masks belong to draw-buffer indices; each layer sets/restores what it
  owns. Test defocus/emission outside the one lucky scope in which a lab happened to work.
- **Probe or screen copy called a floor reflection:** establish parallax, plane registration and handedness under eye
  translation. A static beautiful image cannot validate S3D-5.
- **Timestamp attribution used as optimization proof:** EB lab timestamps included submission gaps. Use non-nested
  elapsed queries and skip-pass ablations; no quality cuts based on mislabeled cost.
- **First-input loudness calibrated as normal music:** compare warmed hot activation and real passages; do not reset
  references to zero and then hide the launch overshoot with additional global smoothing.
- **One scalar drives everything:** preserve distinct admission, sustained weight, continuous articulation and events.
  Canonical raw analysis differs from Spectrum-shaped bars; new mode routing must not alter accepted Bubble/Sphere DSP.
- **Lab-to-product copied values in different spaces:** compare actual camera/projection, world/pixel size, target
  format, control admission and palette values. Fix missing mappings, not hidden overrides or artistic preset clamps.
- **Mutable presets treated as goldens:** create independent fixtures; read operator data without replacing it. Use a
  separate read-only baseline capture or an authorized isolated checkout. Never stash/reset/clean unrelated work.
- **Shared feature pays while Off:** an unconditional HDR uniform once added cost to every 3D mode. Test
  resource/import/ GL-call dormancy, not merely zero visible alpha. No permanent fallback renderer or mode-private
  scheduler.
- **Defocus accepted from one dot:** mixed-size bright elements and long depth-varying strips can expose coverage/energy
  failures invisible in one isolated point card. Preserve point, mixed-CoC and moving-strip controls.

Exact source already provides the shared framed camera; `Docs/Tasks/Design/README.md` owns new primitives. Reuse the
current camera and resource contracts rather than rebuilding them or reopening already-landed substrate.
