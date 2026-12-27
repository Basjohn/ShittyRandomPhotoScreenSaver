# HISTORICAL WORK: Extruded Bubble source audit, 22 October

## Summary

Eight source findings (A1 to A8) on breathing handles, exit rules, mode handoff, range compression, a disabled ray
pass and ray ceilings, about an accepted mode. No work follows from it. A2 is since mended (the surface exit applies
to surface scenes only); the others were not rechecked.

## Index

- [Record](#record)
- [Findings with exact owners and provenance](#findings-with-exact-owners-and-provenance)
  - [A1 | CONFIRMED semantics defect: high Breathing control changes SILENT
    radius…](#a1--confirmed-semantics-defect-high-breathing-control-changes-silent-radius-g22g23g13g14)
  - [A2 | CONFIRMED Deep-versus-Surface EOL authority leak
    (G04/G09)](#a2--confirmed-deep-versus-surface-eol-authority-leak-g04g09)
  - [A3 | CONFIRMED SCENE→BEAM inherited-cohort retirement on CURRENT BEAM End
    (G07/G08/G09)](#a3--confirmed-scenebeam-inherited-cohort-retirement-on-current-beam-end-g07g08g09)
  - [A4 | CONFIRMED separate GPU visibility can make a uniform SCENE geometry look
    clustered…](#a4--confirmed-separate-gpu-visibility-can-make-a-uniform-scene-geometry-look-clustered-g07g09g21g27g32)
  - [A5 | CONFIRMED stacked range compression (G19/G20/G21; interpretation needs
    operator)](#a5--confirmed-stacked-range-compression-g19g20g21-interpretation-needs-operator)
  - [A6 | CONFIRMED disabled-ray pass still executes; cost UNMEASURED
    (G05/G27/G32)](#a6--confirmed-disabled-ray-pass-still-executes-cost-unmeasured-g05g27g32)
  - [A7 | CONFIRMED ray endpoint semantics do not directly reach authored high
    (G24/G27)](#a7--confirmed-ray-endpoint-semantics-do-not-directly-reach-authored-high-g24g27)
  - [A8 | Negative result: ordinary CPU floor SCENE sampler genuinely spans the full
    face…](#a8--negative-result-ordinary-cpu-floor-scene-sampler-genuinely-spans-the-full-face-g07g08)
- [Priorities, proof status, and boundaries](#priorities-proof-status-and-boundaries)

## Record

**SOURCE-VERIFIED BEHAVIOR, NOT VISUALLY ACCEPTED.** Audited strictly against the superseding R45 godzip's own working
tree. No production code, presets, task closures, build outputs or existing visual statuses were modified. These are
**historical evidence receipts under the gate framework that was active at this checkpoint**, not a current execution
queue. The operator's 22 October SCENE screenshot remains **visually rejected**. A capable **local agent and/or operator
MUST inspect native Windows GL 4.6 pixels, motion, synchronized Settings/source state and GPU costs**, and alone can
accept a specific visual issue. Qt-free synthetic demonstrations below verify code semantics, not onscreen causes. Keep
all previous `[ ]` and `[~]` failures intact until an operator or visual agent explicitly validates and accepts each
one.

## Findings with exact owners and provenance

### A1 | CONFIRMED semantics defect: high Breathing control changes SILENT radius (G22/G23/G13/G14)

- **Source:** `widgets/spotify_visualizer/extruded_bubble_simulation.py` `_reaction_scale(pair,drive,expansion)`:
  `strength = max(pair)`; `rest = max(0.13,1.0-1.45*strength)`; return `rest + ...` with `drive` and
  `_lerp(pair,drive)`. Both Big Breathing and Small Pulse call the function.
- **Consequence:** At `drive=0` (settled silence), the quiet endpoint is *not* the sole owner of contraction. With quiet
  fixed at 0.04, changing high 0.18→0.50→0.85 gives silent nominal radius factors **0.739→0.275→0.130**. Lower-handle
  sweeps below an unchanged high handle cannot alter the `rest` factor at zero drive. This violates G22's explicit
  quiet/high-handle-independence acceptance question and plausibly complicates strong/resting/held comparisons. It does
  NOT prove the operator's musical judder is caused by this function.
- **Action/falsifier:** Keep same IDs, physical base radii, audio and camera; sweep quiet independently while loud
  fixed, then loud independently while quiet fixed; record `rest`, envelope, `current_radius`, `visual_radius`,
  projection and real pixels. Define honest independent quiet/crest semantics before any edit. Don't weaken strong
  peaks, change DSP, overwrite presets, add an oscillator or reset bubble IDs.

### A2 | CONFIRMED Deep-versus-Surface EOL authority leak (G04/G09)

- **Source:** `ExtrudedBubbleSimulation._outside(b)` in the same simulation applies **unconditionally**
  `b.y - b.current_radius > WATER_SURFACE_Y`. `WATER_SURFACE_Y=9.0`, while fixed world `WORLD_HALF.y=8.0`,
  `WORLD_MARGIN=2.25`. `controls.surface_scene` only guards the earlier *centre reaches water plane* retirement branch,
  **not** `_outside`. The SCENE path's own comment promises the individual world boundary as EOL for Deep/SCENE.
- **Reproducer:** A Deep Light/SCENE identity at `(x,y,z)=(0,9.3,0)`, physical radius `0.2`, no pop and full alpha
  starts fading on a `dt=0.1` synthetic logical capture (`alpha=0.8889`, `leaving=True`) even though the +Y world-margin
  boundary would be `8+2.25+0.2=10.45`. This is a real source-rule disagreement. Whether it causes a particular visible
  bubble to vanish **halfway up a card is unproven**; camera projection, source/end, actual Y and Light Type must still
  be captured.
- **Action/falsifier:** Instrument **separate exit reason codes** for Surface centre-plane, Deep world-boundary, BEAM
  authored End, contact/Pop, already-leaving, and frustum/opacity. Verify upward/downward/oblique world tracks and
  native water-plane projection for both light types before deciding which physical boundary should retire each cohort.
  Do not assert collision or population count without recorded proof.

### A3 | CONFIRMED SCENE→BEAM inherited-cohort retirement on CURRENT BEAM End (G07/G08/G09)

- **Source:** `advance` retains `_bubbles` across ordinary Settings changes, uses SCENE world's outgoing face on SCENE,
  and in BEAM iterates **all** nonretiring bubbles against the currently authored BEAM End plane. It does not remember
  each individual's admission/end policy.
- **Reproducer:** Injected existing SCENE ID at y=1.0, with changed BEAM Source y=-8 / End y=0, Deep Light, no contact
  and full alpha: first 0.1s BEAM step sets `leaving=True` and alpha `0.8889` despite its original SCENE track not
  reaching the tank boundary. Thus BEAM→SCENE may preserve old groups (already in the lighting handoff), but
  **SCENE→BEAM also has a distinct accelerated death mechanism**. A switch to Sunlit Surface can separately change
  lifetime policy for all already-living upward tracks.
- **Action/falsifier:** Test cold SCENE, cold BEAM, BEAM→SCENE, SCENE→BEAM and roundtrip with **birth-mode/end-policy
  per stable ID**, reason for first `leaving`, source/end positions, alpha, frames and elapsed natural takeover time.
  Agree a continuity policy with the operator, **never teleport/delete/reseed** living identities just for visual
  uniformity. It is not a universal cause of clustering on a cold SCENE start.

### A4 | CONFIRMED separate GPU visibility can make a uniform SCENE geometry look clustered (G07/G09/G21/G27/G32)

- **Source:** `rendering/gl_programs/extruded_bubble_program.py` `_SPECK_GLSL` SCENE uses constant
  `sceneKeep=clamp(uClouds.y+0.45*uClouds.z,0.35,0.9)` rather than the older BEAM cloud-shaped instance-rejection mask.
  But `cloudLight`, stable Gaussian brightness and nonlinear endpoint fades still affect luminosity. `PARTICLE_VERTEX`
  multiplies speck color by `phase = 0.3 + 2.2 * pow(max(dot(normalize(aPoint.xyz-uEye),uSunBelow),0),4)`; this factor
  alone spans **0.3–2.5 (8.33×)** with camera/light angle. `PARTICLE_FRAGMENT` then uses additive color, a thresholded
  HDR emission term and `uSpeckBloom`. R45 geometric decoupling therefore does **not** guarantee visually uniform
  projected brightness. The code is definite; it is **not proof** that the rejected screenshot's islands arise from this
  rather than actual physical grouping.
- **Action/falsifier:** Capture per-stage native overlays, separately for large/small shell XYZ, per-face speck
  positions, unlit occupancy, `kept`/`sceneKeep`, `cloudLight`/Gaussian, angle `phase`, source-to-point actual distance,
  HDR pre-bloom, emission-only, and composited post-bloom. Hold camera/light fixed, then move light only, then orbit
  camera only. Compare **equal world-space occupancy** and equal physical viewport projected coverage before changing
  any sampling law. Avoid artificially brightening every particle or blaming counts. This audit should join the
  lighting-authority repair rather than create another independent emitter.

### A5 | CONFIRMED stacked range compression (G19/G20/G21; interpretation needs operator)

- **Source:** `ExtrudedBubbleSimulation.advance`: quiet activity `idle_rate=0.03+0.06*idle`,
  `rest_motion_boost=1+0.10*quiet`, `activity=min(1,idle_rate*boost+1.6*level)`; `speed_target` and `drift_target`
  multiply the authored interpolated ranges by this activity, and `emission_target` multiplies by `max(0.25,activity)`.
  `speck_amount` **then squares** the resolved emission for instance density (`value²`) and uses `2.4*value` for
  brightness. Simplified pre-bloom speck energy thus scales approximately with `value³`, before lighting/thresholds.
- **Reproducer:** Using simulation defaults speed `(0.05,0.16)`, drift `(0.3,0.8)`, emission `(0.3,1.0)`, idle `0.5`,
  collision Off, steady silence 4s: physical stream **0.02970 world units/s**, drift **0.01980**, emission **0.075**,
  speck instance-density share **0.005625** and brightness **0.18**. Full-band `(1,1,1)` for 8s after silence: speed
  **1.23363**, drift **0.71082**, emission **0.79127**, density share **0.626105**, brightness **1.89904**. Those are
  synthetic, **not** the operator's actual authored settings or recorded audio.
- **Interpretation:** Compression is an implemented mapping, not automatically a software error. But it is a concrete
  independent explanation for nearly ineffective low/quiet-end controls or a dramatic change at loud passages; test
  actual normalized inputs and rendered px/s before claiming reactivity parity. Distinguish range meaning (physical
  transport at silence versus within-song music transfer) and respect authored quiet/high controls. Do not fix by simply
  adding more particles or making the entire scene glare.

### A6 | CONFIRMED disabled-ray pass still executes; cost UNMEASURED (G05/G27/G32)

- **Source:** `rendering/quick/visualizer/implementations/extruded_bubble.py:render` calls `_draw_shafts`
  unconditionally after probe capture. `_draw_shafts` submits a shaft draw and two blur full-screen passes even when
  `ray_strength()` returns zero because `rays_enabled=False`. The shaft shader marches 40 world samples/pixel at half
  resolution; the final backdrop multiplies sampled shafts by `uRays`, so no shafts may be visible even though the
  intermediate pass ran.
- **Action/falsifier:** On native GL4.6 measure stage GPU timing and pre/post-bloom correctness for disabled rays versus
  minimum positive rays at P1/P7 and several card sizes/DPRs. Consider skipping passes only if zero-rays all consumers
  (water/probe, reflections, targets, uniforms) remain pixel- and lifecycle-correct; avoid reallocating every toggle,
  triggering shader stalls or inserting new presentation authority. This is a **candidate optimization**, never a
  measured performance win on this host.

### A7 | CONFIRMED ray endpoint semantics do not directly reach authored high (G24/G27)

- **Source:** Simulation clamps `_rays` at `min(0.90, ray_target)`; `ray_strength()` multiplies the interpolated user
  Ray Strength range by `(0.03 + 0.97*drive)`. For an illustrative range `(0,1)`, a full mathematical ray drive `1.0`
  yields strength `1.0`, but the current simulation cannot supply >0.9, so even at the ceiling it yields **0.8127**.
  Many real songs may sit further below that limit. The cap is deliberately documented as preventing pinned rays;
  lifting it blindly could destroy transients and glare.
- **Action/falsifier:** Trace raw band/onset drivers, `_ray_phrase`, `_ray_lift`, `_rays`, `ray_strength`, shader
  uniform `uRays` and post-bloom brightness against independent quiet/high handles, including loud-within-loud changes.
  Decide desired semantics (reachable loud end vs reserved highlight headroom) explicitly before altering the transfer.
  This is a **source-certain design tension**, not yet a demonstrated defect in native ray responsiveness.

### A8 | Negative result: ordinary CPU floor SCENE sampler genuinely spans the full face (G07/G08)

- **Source:** `widgets/spotify_visualizer/extruded_bubble_geometry.py:scene_source_face_weights` / `upstream_source`,
  with floor Source `(0,-1,0)` and upward direction `(0,1,0)`, returns face weights `(0,324,0)` and independent uniform
  X,Z over -18…18.
- **Reproducer:** 10,000 deterministic Python floor-inlet samples produced X approximately **[-17.99,18.00]** and Z
  **[-18.00,18.00]**. This only tests inlet positions, not on-screen bubble trajectories, weighted pre-aged populations,
  the **GPU shader**, effective brightness, seed masks, old cohorts, performance or the actual operator's compiled
  runtime. It **disfavors blaming the most elementary CPU floor inlet** for narrow stripes in a fresh, straight-up
  scene. It neither repairs nor explains away the visually rejected screenshot.
- **Action/falsifier:** Match exact authored path, per-population seed and Settings/build version to native world-space
  point clouds at startup and later births; compare them with the GPU procedural point cloud and post-bloom pixels.
  Never close G07/G08 on sampling histograms alone.

## Priorities, proof status, and boundaries

- **First source-level repair candidates:** A1 (quiet/high range authority), A2 (Deep EOL rule), A3 (mode-handoff
  lifetime authority). These are independently reproducible with synthetic Qt-free snapshots, but visual severity and
  exact desired correction remain operator/local-agent questions.
- **Before concluding SCENE clustering:** A4 (separate projection/brightness/visibility), A8 (negative CPU floor
  result), and already documented R45 GPU face sampling, physical cohorts and lighting-authority disagreement. Cluster
  fix must not conceal A2/A3 deaths.
- **For responsiveness/cost:** A5, A7 are measured source mappings requiring real-song and visual interpretation; A6 is
  a confirmed redundant-pass opportunity requiring native timing and correct GL-state handling. Preserve performance
  invariants and previous user-authored presets.
- **Verifications performed here:** Python import/module isolation to avoid PySide6 startup; direct synthetic
  `ExtrudedBubbleSimulation.advance()` with injected stable IDs, `_reaction_scale()` scalar probes, quiet/full-band
  repeated captures, floor inlet deterministic Monte Carlo; direct shader and render-path inspection. These are strictly
  *source and numerical* checks. **No** Qt/PySide6 native run, GL 4.6 rendering, Windows compile, GPU timing, audio
  replay, actual preset-file mutation or operator visual inspection occurred. The original supplied screenshot is
  existing negative operator visual evidence, not validation of any new hypothesis.
- **Tests for local agent:** use the existing `G04`, `G07`–`G09`, `G19`–`G24`, `G27`, `G32` and `G33` runbook and
  focused no-env harness. Agent should write regression assertions for per-mode EOL ownership, mode-switch continuity,
  independent Breathing handles and meaningful range transfer **before changing production**. Use
  `& '.\.venv\Scripts\python.exe' -m pytest --noconftest -p tools.pytest_qt_noenv ...` with exact applicable test paths;
  **never introduce environment-variable setup**. Operator runs slow builds and supplies logs. Every original checklist
  failure remains OPEN until individually visually accepted.
