# Extruded Bubble: drift, flow, framing and reliable musical response

> **Orthographic removed 5 Nov 2026 (operator):** Perspective is the only camera projection in the whole project. Orthographic, its Projection control, raster-slab fit and parallel-ray paths are deleted; any Orthographic passage below is historical and superseded.

Assessment and execution contract, 2026-10-28. **The operator approved implementation after reviewing the assessment.**
`Current_Plan.md` owns admission and sequencing; this document owns the detailed assessment and proposed gates.
The operator requires checkpointed slices audited by one Sol 6.1 High agent. Resizing must retain the authored lens,
physical world and camera, with no aspect stretching or automatic FOV retuning, and preserve the original rectangle.
The operator reopened these five specific issues after the 2026-10-25 acceptance. This is not a reopening of the
entire historical EB recovery or permission to retune accepted materials, populations, lighting coverage or presets.

## Evidence and its limits

Source baseline: `fa36022ccc8fe1c766cbbcf16f0cb46314f5f187`. No product code, settings or presets changed during assessment.
One Sol High read-only audit independently traced free-chain visibility and ray response. Findings below distinguish
source-established behavior, measured replay and hypotheses requiring further reproduction.

Recorded baseline: `logs/visualizer_recordings/dontyouseemetrying_mixed.jsonl`, SHA256
`92408f4f995713eb23ce426b94b614b27eedbe89326056636047805e5337fc01`.
Preset 8 was resolved from its current authored file, SHA256
`85c687867e8cd3b2b5e794634bf6e955eacd55a0f1f06c6e6b301f675c5a2e09`.
These identify historical evidence, not test oracles for mutable authored presets.

Evidence under `tmp/eb_assessment_20261028/`:

- `p8_recorded/`: production recorded-feature replay, including pre-roll, with measurements over 3–6 seconds;
  per-ID positions, nominal radii, classes, state scalars, exact resolved settings and source custody are retained.
- `p8_no_contacts/`: same recording/settings with only collision scope set to Off in memory; no saved changes.
- `motion_summary.json`: stream-axis displacement divided by the current snapshot's physical stream speed;
  fully visible, ordinary stable IDs exclude cluster members, leaving/popping identities and discontinuous births.
  Forming cohorts are reported separately. Samples are consecutive ID/time observations, not independent actors.
- `projection_summary.json`: current production camera calculations across five aspect ratios.
- `p8_pixels/`: 12 production-host offscreen frames at 960×540 over 3–5 seconds, contact sheet and silent GIF.
  This establishes current captured pixels; 6 fps is **not** a gentle-fade, native cadence or performance acceptance gate.

Replay used existing recorded post-DSP features. It is not a new live capture or PCM sensitivity reanalysis.
The three-second motion sample cannot establish response over all songs, pause/resume or extended held passages.
Offscreen jobs were externally bounded over their Windows process trees and retired their GL resources.
No performance optimization audit was performed; capture-tool timing output is incidental diagnostic metadata.

## 1.1 Drift ownership and proposed controls

### Confirmed current paths

`widgets/spotify_visualizer/extruded_bubble_simulation.py` owns logical motion. Its shared musical drift target is
range interpolation driven by passage/flow/body/sustain, multiplied by activity, followed over time and accented by
the bounded onset surge. `_drift_steer()` supplies directional motion; ordinary bubbles add wander/depth components.
All existing and forming ordinary bubbles use the current value every tick, irrespective of their opacity.
Fused members skip that loop: the cluster centre owns their common motion.

`extruded_bubble_frame_runtime.py:controls_from_parameters()` projects the persisted controls. The Settings surface
is generated from `core/settings/visualizer_mode_settings.py`; the EB builder and binding are delegates, not owners.

The procedural shader populations do not consume this Drift Direction field. Free bead chains use integrated stream
travel plus a fixed seeded arc/scatter shape. Snow and decorative specks use their own stream-carry coefficients.
Therefore Preset 8's ordinary-bubble spiral/free-chain mismatch is a **confirmed missing coupling**, not evidence that
the operator needs a larger Drift value.

Bead Scatter and Particle Spread already expose static plume/width geometry; neither is a substitute for musical
advection. Reuse existing motion variables only where their actual meaning matches the new control.

| Consumer | Current direct coupling to authored Drift | Proposed new gain range / important qualification |
| --- | --- | --- |
| Ordinary large bubbles, including forming | Yes: wander, depth and selected steering | `[1,1]`; normalize the existing contribution, preserving its calibration |
| Ordinary small bubbles, including forming | Yes: same owner with per-ID phase | `[1,1]` |
| Fused groups | Yes: one centre, its own wander calibration and shared steering | `[1,1]`; apply once to the centre, never again to each member |
| Free microbubbles / bead chains / scattered bead plumes | No; these are presentations of one population | `[0,0]`; highest-priority new consumer |
| Parent-attached wake microbubbles/fizz | Inherit parent/path motion; no direct shared-field coupling | Preserve parent history/inertia; no independent drift control (operator clarification) |
| Wake veils/strands and their retained water | Inherit parent history/entrainment; have independent coherent water flow | Preserve existing water motion/inertia; no independent drift added |
| Marine snow | No; existing stream travel only | `[0,0]` |
| Decorative particles/bands | No; existing stream travel only | `[0,0]` |

“Currently affected” must distinguish direct control coupling from movement inherited from a parent. Wake water
already has `ENTRAIN=0.45`, a decaying carry and `water_flow()` with `FLOW=0.012*WORLD_UNIT`; those are not equivalent
to authored Drift and must not be multiplied twice. Sway is already an exposed independent motion variable. Preserve
and clearly label that independence rather than claiming Drift 0 removes Sway. Physical lights/camera and water-wave
authoring retain their existing owners; adding unrelated drift controls to them needs an explicit scope decision.

### Proposed UX and numerical contract

- Add a **Drift** bucket using the existing spec/shared controls. Move the current Drift range, Drift Direction and
  related Sway control there. Leave Stream Source/End, Emission Geometry and Stream Speed in Motion.
- Add signed, dimensionless per-consumer two-handle gains, each endpoint clamped to `[-1,+2]`, displayed as multipliers.
  `1×` preserves that consumer's existing drift contribution, `0×` adds none, negative reverses it and `2×` doubles it.
  Newly introduced fields use flat `[1,1]` or `[0,0]` defaults from the inventory, not an inferred preset rewrite.
- A quiet/loud gain interpolates on one documented normalized logical drift response. It modulates the existing master
  drift field. With both ranges varying, the combined response is multiplicative, not a second linear absolute-speed
  range. Label gains honestly; do not hide this by adding another audio normalizer or per-renderer follower.
- Flat `[1,1]` is a parity gate. Flat `[0,0]` must remove only the added drift contribution. Apply signed gain after
  resolving the field; do not accidentally clamp negative motion away or clamp a doubled contribution back to 1.
- Resolve gains for current identities on every logical update. Never latch them only at birth, alter population
  counts, reseed IDs, teleport actors or use opacity/visual radius to suppress newly forming actors' motion.
- Zero defaults preserve existing unconnected populations. Demonstrating the requested Preset 8 spiral therefore
  requires a captured-copy/in-memory microbubble gain override; it must not silently rewrite the operator's preset.

### Bounded material-path architecture

Adding UI rows alone is insufficient. CPU ordinary motion is integrated, while free GPU populations currently derive
position from seeds and integrated stream travel. `time * current_drift` would make existing beads jump when the music
changes; moving every procedural bead into a CPU simulation would add substantial work.

The candidate uses bounded **Lagrangian material knots** on the existing logical clock. Knots move with the stream
and integrate the canonical field at their current deformed world position. Two boundary ghosts bracket actual
inlet/outlet material, and bounded reindexing preserves retained knots; only fresh upstream material starts at zero.
The GPU interpolates once between frozen knots. A rejected repeated-resampling prototype diffused strong spirals;
the retained scheme has no repeated interpolation of history. Each path has128 knots; initial convergence against512
and direct trajectories passes at physical field amplitudes-9/+9/+18, with a1-pixel budget at depth10/focal350.
Near-axis, stopped/slow and0.2/36-unit tracks and nonzero-travel span/direction edits have focused gates.

Free chains use240 stable seeded centreline paths. Static arc/scatter rides those paths, so this represents a plume
centreline rather than independently solving every scattered bead. Span edits retain a modulo1 per-path progress
phase and rebase retained world centrelines; existing independently authored arc/scatter/source geometry may still
change on explicit geometry edits. This does not claim to repair that pre-existing authoring behavior.

Snow/specks use compact NumPy arrays for actual stable mote IDs, integrating the same field at their current physical
positions. A rejected8×8 material grid was visibly inaccurate near the spiral axis; it is not retained as a second
path. Cached seeded inlet bases are checked against native production generators, including diagonal SCENE tracks.
Per-ID resolved progress crosses the snapshot so CPU/GPU rounding cannot disagree about a lifetime wrap. Recycling
starts invisibly for one logical sample, with the existing inlet fade continuing afterward; offset reset is never
visible. Source/span/direction/width edits rebase retained cloud world positions and modulo1 progress phases.

Cloud capacity follows the **actual resolved emission**, including musical lifts and Settings release tails, in
bounded power-of-two buckets. It covers all technical quality tiers; the renderer rejects short payloads before drawing.
Authored-off clouds retain their history through the release tail; only effective emission below1e-9 may discard it.
This cutoff retires invisible drift history only and changes no audio/emission follower. Never-drifted zero consumers
and actually invisible populations skip new solve/upload work. Gain0 stops new drift without erasing visible history.
Snapshots carry immutable finite float32 vec4 bytes; one lazy, bucket-growing SSBO packs active families. The absolute
bound is `(240×128+2500+216000)` vec4 records, with no per-mote Python objects or new render pass. Typical capacity
depends on resolved emission; worst-case CPU/GPU cost is an explicit subsequent performance gate.
The field expressions have one scalar/NumPy owner; the renderer owns no drift clock or independent field formula.
Wakes and attached fizz retain their original parent history/entrainment/inertia with no extra drift, per operator.

Master Drift now interpolates its actual quiet/loud handles on the passage while playing. Reusing stream's transient
activity factor previously hid the quiet endpoint and held loud Drift below its upper endpoint. Idle slowdown is
pause-only; existing release smoothing remains, and per-consumer gain1 retains the calibrated directional field.

### Live zero-minimum ingress correction

The operator's zero-minimum report exposed a separate input-scale defect: live EB body bands were active while
the shared bar-loudness passage stayed near zero. Earlier hybrid PCM probes recomputed body but retained the
recording's historical passage, overstating live Range response. Those captures establish their pixels only;
they do not close live reactivity acceptance.

`ExtrudedBubbleFrameRuntime` now derives its one passage input from that same body tuple:
`clamp(.46*bass + .34*mid + .20*high, 0, 1)**.7`. This fixed mapping has no dead band, floor, learned reference
or extra DSP state. External passage admission was removed from the runtime and all callers. Existing simulation
shaping/followers remain; original Bubble and shared audio analysis are untouched. Standalone simulation tests may
still supply passage explicitly, but production and replay cannot mix an unrelated scalar with EB's body source.

Recorded PCM quiet/loud/quiet probes cover 256/512/1024 blocks and forbid reads of the historical scalar. Native
production-host readback confirms chain, snow and speck displacement and stream acceleration, including master
Drift0 minimum and chain gain0…0.5. Mature/forming ordinary and fused transport retain forward gain1; chains retain
their authored per-chain .7…1.3 rate and carry5/9, snow8/9 and decorative specks0.30. Attached fizz/wakes inherit
their parent history/inertia. Fixed body-feed block-size variation remains measurable; this correction does not
claim to retune or eliminate it. Evidence: `tmp/eb28_live_passage/` (calibration, logical traces, native GPU receipt).

### Drift acceptance

Test every directional mode with equal, varying, zero, negative, doubled and sign-crossing gain endpoints. Include
existing and newly forming IDs, fused groups, free chains, attached wakes, BEAM/SCENE and both light types.
Trace raw/EB bands, passage, normalized drift response, target/follower/surge, resolved consumer gains and physical
displacement. Test quiet→loud→held→quiet repeatedly, without requiring fresh onsets to restore response.
An upper endpoint during genuinely loud input is legitimate; failure to release after energy falls is not.
No hard saturation or hidden activity factor may make an endpoint misleading. Idle behavior must be explicitly
distinguished from the quiet-playing endpoint. Preserve the original global audio/DSP and size response.

## 1.2 Stream speed: measured attenuation and remaining question

The displayed Stream Speed range is multiplied by `STREAM_SPEED_FULL=0.25` during control projection, then by
`WORLD_UNIT=9` in simulation. Full authored speed corresponds to 2.25 world units/s **before** the musical envelope
and per-actor factors. This is a unit calibration, not proof of an error.

Historical baseline ordinary forward velocity before the correction:

`stream_speed * (0.65 + 0.6 * clamp((nominal_radius - MID_MIN)/(LARGE_MAX - MID_MIN), 0, 1))`

Fused centres receive `0.9 * stream_speed`. Nominal size controls can therefore change travel speed too.
New/forming ordinary bubbles use the same formula as mature ones; there is no birth-opacity speed multiplier.
The global stream itself includes range interpolation, activity, smoothing and bounded onset surge.

Preset 8, recorded passage 3–6 seconds, contacts disabled:

| Quantity | p05 | Median | p95 |
| --- | ---: | ---: | ---: |
| Global physical stream speed, world units/s | 1.958 | 2.076 | 2.130 |
| Mature large forward speed / global stream | 0.965 | 1.192 | 1.250 |
| Mature small forward speed / global stream | 0.650 | 0.654 | 0.728 |
| Forming large forward speed / global stream | 1.016 | 1.044 | 1.073 |
| Forming small forward speed / global stream | 0.650 | 0.656 | 0.731 |

The no-contact sample has 3,197 mature large and 29,369 mature small consecutive observations. Predictions from the
nominal-radius formula agree with measured world motion. Original-contact medians are approximately 1.191/0.654.
Different forming/mature distributions are different size cohorts, not proof of an age-dependent speed change.

Thus small bubbles really are attenuated here; large bubbles are generally faster than the global stream. The global
speed is already near its 2.25 ceiling in this particular loud passage. Increasing the whole stream blindly would
conceal the class difference and accelerate procedural populations as well.

Before choosing a correction, measure more passages and separate global-envelope responsiveness, per-class transfer,
contact/fusion corrections and projected pixels/s. Compare drift/sway-off and original controls at the same camera.
The approved correction makes Stream Speed literal shared forward transport for ordinary and fused bubbles,
independent of nominal size and birth opacity. Drift, sway and contact pushes remain additive; the global stream
envelope and procedural layer calibrations are unchanged. Recorded P8 no-contact verification gives1x forward/global
speed for mature large/small and forming large/small across34,000+ consecutive measurements. The broader contact,
passage and pixel matrix remains part of the combined gate.

## 1.2a Motion section and per-layer speed (1B.10a, 12 Dec 2026)

The operator (22-23 Nov) asked for one Stream Speed range slider in the Studio instead of its Quiet / Peak pair, a
Motion section holding Stream Speed, Drift and the stream's Path, and separate quiet-to-loud speed endpoints for the
particles and the microbubbles. The spec owner (`core/settings/visualizer_mode_settings.py`, bucket `motion`, title
Motion) holds every row; Settings and the Studio read it (`ui/studio/schema.spec_properties`). These are Extruded
Bubble's own keys: Bubble's stream controls are separate, and nothing here touches the camera.

| Control (key) | What it does | Binds to | Default |
| --- | --- | --- | --- |
| Stream Source → End (`stream_direction`) | Where the stream starts and heads (the Path). | `controls.stream_path` | canonical |
| Emission Geometry (`emission_geometry`) | BEAM or SCENE emission. | `controls.emission_geometry` | canonical |
| Stream Speed (`stream_speed`, Range 0..100 %) | The stream's quiet-to-loud forward speed. | `controls.stream_speed` (x `STREAM_SPEED_FULL` 0.25, x `WORLD_UNIT`) -> the simulation's `_speed` -> `travel` | canonical `[0.25, 0.8]` |
| Particle Reactivity (`particle_reactivity`, Range 0..2 x) | Decorative specks and marine snow: their speed as a multiple of the stream's, quiet to loud. The particle bands are a field fixed in the world that the specks flow through (the speck admission and the sky dust's band glow read no travel), so the bands do not move; the specks gathered in them do. | `controls.particle_reactivity` -> `particle_travel` -> `uSpeckTravel` (specks), `uSnowDrift` (snow) and the drift log's cloud travel and speed (snow, specks) | `[1, 1]` |
| Microbubble Reactivity (`microbubble_reactivity`, Range 0..2 x) | Free bead chains, their plumes and the wake fizz behind bubbles: their speed as a multiple of the stream's, quiet to loud. | `controls.microbubble_reactivity` -> `microbubble_travel` -> `uBeadTravel`, which the chains' climb and lifetime, their plume scatter (`uBeadScatter` widens around the same climb) and the fizz's run along each wake all read (`rendering/gl_programs/extruded_bubble_program.py`), and the drift log's chain travel and speed | `[1, 1]` |
| Drift (`drift`), Drift Direction (`drift_direction`) | Master drift around the stream and its shape (moved here from the `drift` bucket). | unchanged | canonical |

The `drift` bucket is now titled **Population Drift**: each population's quiet-to-loud share of master Drift, and
Sway. Emission Geometry was already in Motion; Drift and Drift Direction moved in. The Settings dialog lays its
Extruded Bubble page out from these buckets, so its Motion and Population Drift sections show the same rows.
The stream keeps its own `travel` (`ExtrudedBubbleSnapshot.travel`, published as `ExtrudedBubbleFrame.travel`): the
record of the stream's transport that the stream-motion tests read. No uniform reads it any more; the layers read
`particle_travel` / `microbubble_travel`.
The Path stays in Motion; the Studio edits it as the scene's Path object by its Source / End handles, not as a row.

**Layer speed.** The layer endpoints are placed where Stream Speed's handles are: the stream's own quiet-to-loud place
(its drive plus the beat push while playing, 0 while paused), followed with the stream's attack (0.22 s) and release.
A layer's speed is the stream's current speed times `lerp(range, place)`, integrated into its own travel. So the
quiet handle acts in quiet passages and silence, the loud handle in loud passages, independently of Stream Speed's
own handles; each layer keeps its calibration carry on top (chains 5/9 with their 0.7-1.3 per-chain rate, snow 8/9,
specks 0.30). `[1, 1]` multiplies by exactly 1, so the defaults are byte-identical to the shared stream travel; the
response itself is unchanged (reactivity is off limits beyond these endpoints). Narrowing a range changes speed
only, so no layer can vanish.

**Drift log.** Each step carries each layer's transport: `chain_travel` / `chain_speed` (the free chains' knot clock
and solver) and `cloud_travel` / `cloud_speed` with `cloud_travel_high` / `cloud_travel_low` (snow and specks);
`STEP_FLOATS` is 32. A family's zero-gain lifetime is counted in its own layer's travel.

**Migration.** Stream Speed admits a stored `[quiet, peak]` unchanged (sorted and clamped to 0..1 as before) and a
stored single number as equal ends (`scalar`). The Studio's range slider edits the same stored pair endpoint by
endpoint, so no stored key moves. The two new keys are filled in presets only by
`tools/visualizer_preset_repair.py --repair-all`.

**Studio.** Every Range, Drift and the three speed ranges included, is one two-handle range slider (the Studio's
`RANGE` instrument, `Docs/Reference/Visualizer_Studio.md`). Motion is a column of the Bubbles workspace.

## 1.3 Framed viewport behavior

The registered framed modes are currently EB and Neon Lake; free-form Sphere/Extruded Spectrum are separate.
The shared camera authority is `core/settings/framed_camera.py`, with per-mode specifications.

**EB:** `physical_camera()` uses a fixed tank and an eye independent of aspect. The projection holds **vertical FOV**
constant and changes horizontal FOV with `tanX = tanY * width/height`. The central horizontal/vertical focal scale in
pixels agrees; the equations do not squeeze spheres by independently scaling X/Y. A wider card sees more sideways.
Increasing height at fixed width, however, grows focal scale in pixels while keeping vertical angular coverage fixed:
it looks like a zoom/crop change rather than revealing more above/below. Very wide rectilinear views also create genuine
peripheral perspective stretching. These are different from an incorrect aspect matrix.

For the captured P8 lens of 62°, the eye is identical at every tested aspect. Horizontal FOV is 93.78° at16:9,
62° at1:1, 37.35° at9:16, 134.82° at4:1 and17.09° at1:4. At fixed 540-pixel height, both focal axes remain449.36px.

**Neon Lake:** `half_width(aspect) = 0.8*max(1,aspect)+0.9` also changes actual terrain/world width. Half-width is
2.322 at16:9 and4.1 at4:1. Authored terrain, event/celestial X coordinates and the terrain floor used to re-bound
the rendered eye consume that width. Resizing can therefore change scene geometry and, where floor clearance binds,
the admitted eye. This is not purely a crop of one fixed scene.

**Approved implemented policy:** edge resizing changes the observed region of one fixed world, preserving physical
eye, orientation, scene scale, authored FOV and world landmarks. The existing canonical presentation reference owns
the aperture calibration: `framed_aperture_scale` compares the viewport extent to its baseline height. Neon uses its
actual inner content field/reference after chrome, calibrated with the actual vertical scale even for historical
independent stage aspects; EB uses its full scene item. Pixel aspect remains the real
target aspect in both axes. Uniform card scaling leaves aperture unchanged; edge height reveals/crops above/below.
EB near-field CoC/spread use reference pixel height, preventing height resize from changing blur strength.

Runtime Edit and Settings Arrange now send those extents on actual side gestures. The existing mode descriptor's
framed camera derives the capability through its canonical layout profile; it is not another persisted flag or mode
map. Framed gestures use vertical pixels-per-reference-unit, including historical independent outer/world aspects.
Unframed Sphere/Extruded Spectrum retain their stage-enlargement semantics. Profiles, authored camera values and
layout storage schemas are unchanged. Focused tests exercise the real gesture owner before projecting landmarks.

Neon's physical half-width is fixed at2.1, the previous width at the accepted basic1.5 rectangle. Terrain, event and
celestial coordinates and camera floor all consume that same fixed dimension. The shared camera owner retains
flight/orbit/pan/dolly admission. Initial recorded before/after renders at630×420 are EB pixel-identical and Neon
within1/255 (mean absolute channel difference0.000756); wider/taller views preserve the physical scene. Seven-extent
captures are under `tmp/eb28_framing/`; native/DPR/chrome/optical checks remain in the combined gate.

Before implementation, approve the reference framing and extreme-FOV policy. A finite fixed world may expose its
limits; do not hide them by moving the camera, stretching terrain or creating camera-following populations.
For Neon, audit terrain continuation and floor admission before changing its accepted world mapping.

**Gates:** freeze one recorded snapshot, pose, seed and world state; vary16:9,1:1,9:16,32:9,4:1,1:4, matched
width/height/area and DPR separately. Check central calibration shapes, known world landmarks, off-axis projection,
camera-eye invariance, near-plane/depth, rounded clipping, rays, reflections, particles and culling. CPU equations alone
do not close this issue: compare actual offscreen production pixels, then native resize/Settings behavior.

### Camera projection choices / spherical silhouettes

Native Quick resize validation exposed an independent raster-boundary defect: Qt's binary32 transform rounded
a630×420 integer card outward to631×421 and shifted its origin by a pixel, inconsistently with the wider view.
`item_pixel_rect` now propagates the stored coefficient uncertainty through each corner's homogeneous division
and snaps only within that corner's uncertainty before ordinary outward coverage/clipping. Authored fractional
edges outside that error bound remain fractional. Frozen native GPU readback now gives exactly630×420 and
1260×420 at the intended origin, unchanged eye/axes and matching world-pixel scale. This is a numeric-boundary
repair, not FOV fitting or an image-alignment workaround. Evidence: `tmp/eb28_framing_native_stabilized_percorner/`.
Central differences reduce substantially; complete optical pixels need not be identical when extra scene regions
become available to refraction/filtering. Geometry, raw camera uniforms and raster coverage are separate gates.

The later tall-view report is not evidence of deformed world geometry. Native production ordinary/fused shader
coverage matches pinhole conics with equal X/Y focal scales. At a fixed506.98px focal scale, an on-axis sphere
measures ratio1 in basic/tall/wide apertures; off-axis examples measure1.168 and1.307 against physical predictions
1.167 and1.307. Native evidence: `tmp/eb28_shape/`. Enlarging the aperture reveals more off-axis rays even though
eye, geometry, authored reference lens and pixel focal scale stay fixed. This distinguishes the established
camera projection from aspect stretching; it does not approve the resulting artistic distortion.

The operator rejected a stereographic image prototype (`tmp/eb28_camera_projection/`).

> History (superseded 5 Nov 2026, operator: Orthographic removed from the whole project). A Perspective /
> Orthographic Camera chooser (`extruded_bubble_camera_projection`) was built on 28 Oct, then greyed out for EB, with
> parallel-ray origins in `FRAMED_CAMERA_GLSL` and two lazy traced-fragment specializations. The chooser, the
> Orthographic paths and "future 3D modes default to Orthographic" are gone: Perspective is the only projection and
> future 3D modes design for it (`Docs/Reference/Scene3D_Resources.md`). A saved `Orthographic` value is read through
> `Docs/Architecture/Persisted_Input_Compatibility.md`. Lessons kept: a camera choice belongs in the existing typed
> mode spec (no new schema or live camera pose); a dynamic shader branch changed sparse glints through GPU
> compilation, and constant-folding the selected branch restored the arithmetic; hidden preparation and visible
> drawing use exactly the same resource keys; never remap actors or warp the final image to conceal a projection's
> artefacts.

## 1.4 Microbubble visibility on restart

Free chains multiply opacity by `_idle_activity(level)`, a smoothstep of `level/0.1`. The logical level follows audio
with80ms attack/450ms release. For an illustrative warm-resume target0.5, it crosses0.1 in approximately18ms: opacity
can reach full within a few frames. Warm capture resumes intentionally skip the BeatEngine cold play ramp, so cold
starts can mask the asymmetry. Lifetime/population fades remain separate. Attached wake beads have different opacity
ownership and must be checked independently, not “fixed” by applying every free-chain gate to them.

The logical simulation now publishes `chain_activity`: its rise follows the existing quiet-band target with a
0.35s exponential attack; its fall is bounded by the original quiet-band visibility target. This preserves the prior
fade-out and stable travel/IDs while making warm return gradual. The immutable capture projects this value directly
to `uChainActivity`; snow/specks and attached wakes retain their prior response. Legitimate source/activation retirement
still resets the generation. No shared audio level, size response or BeatEngine warmup is slowed.

Use recorded music with warm pause/resume, cold resume, short interruptions, repeated toggles and quiet playing.
Render at least60fps around transitions and retain every logical sample; the current6fps assessment GIF cannot judge
an18ms attack. Compare layer-isolated opacity and final composited pixels. Verify no first-frame flash, integer cohort
pop, position jump or new visibility gate on attached wakes/snow/specks.

## 1.5 Rays: sustained response and control semantics

`_ray_body_reference` follows current body energy; positive differences and onset lifts decay during a held passage.
A dip/recovery creates another positive difference. This supports the reported **enter → diminish → recover** pattern.
However, `ray_target = soft_top(passage*(0.6+0.7*ray_beats))` retains a sustained base. The source does not establish
that a constant positive passage must decay to zero. Shared PassageIntensity is fixed-scale, not a learned chorus
normalizer. Do not attribute the report to adaptive loudness without evidence.

Current `ray_strength()` interpolates the strength range, then applies a resting multiplier **only below drive0.15**:
`rest=clamp(drive/0.15)`, multiplier=`0.03+0.97*smoothstep(rest)`.
At drive>=0.15 it is ordinary authored interpolation; at drive0 the left handle is reduced to3%. Older linear-factor
comments/evidence must not be mistaken for the current equation. In the short recorded P8 sample, driver p05/median/p95
is0.778/0.848/0.872, strength before global light is0.456/0.470/0.474 and passage intensity is1 throughout. The resting
multiplier cannot explain disappearance in that sample; a longer reproduction is needed.

Flicker0 currently disables an extra cosmetic shimmer multiplier. It does not disable musical brightness, resting
suppression, sustained reach changes or ordinary time-driven shaft-pattern motion. Global Light Strength, coverage,
blockers, camera and composition can also change visible rays. Trace these separately before retuning audio.

### Approved implemented control model

Explicit strength endpoints and **Ray Modulation** (`0=steady at upper strength`, `1=full musical range`) now own
brightness. Independent cosmetic **Ray Shimmer** retains the old Flicker values. The shared input migration renames
that key for live mappings, presets and Custom caches, and Settings schema13 runs it before default fill. No runtime
consumer reads the retired key; authored preset files are not overwritten.

One continuous brightness rule, before global physical light/coverage, is:

`strength = lerp(high, lerp(low, high, musical_drive), modulation)`

| Strength range / modulation | Meaning |
| --- | --- |
| `[0,H]`, modulation0 | SteadyH; music cannot extinguish rays |
| `[0,H]`, modulation1 | Quiet endpoint can legitimately be0 |
| `[L,H]`, modulation1 | L is the actual quiet strength, without an undisclosed collapse multiplier |
| `[L,L]` | Fixed authored strength |
| `[0,0]` or Light Rays disabled | Explicitly off |

At modulation0 the lower handle is retained but inactive; explain this in the existing shared control tooltip/status.
Intermediate modulation narrows musical excursions toward the upper handle. Do not invent an invisible nonzero floor
to reconcile two contradictory zero contracts. “Always on” still respects disabled rays, global Light Strength0,
physical visibility/occlusion and an entirely zero authored range.

The held driver now uses absolute band energy and passage intensity rather than a positive difference against a
learning reference. A separate short onset accent remains transient by design. This removes the learning-dependent
fade without suppressing source analysis or changing other musical envelopes. Steady mode remains steady on pause;
reactive mode approaches its honest quiet endpoint. The original report's complete visible disappearance was not
reproduced in the short P8 passage; the combined gate still traces physical pattern/coverage/occlusion separately.

**Ray gates:** hold input long enough for transient references to settle; sustained brightness must not require new
onsets. Run recorded held passages, dips/recoveries and pause/resume, tracing body bands, passage, source-ramp flag,
phrase/lift, target/follower, range output, light multiplier and final shader uniforms. Isolate rays with fixed camera,
light, blockers and pattern phase; inspect linear shaft buffers and final composed pixels before/after bloom.
Test off/zero/flat ranges, modulation0/1, shimmer independently, both light types and BEAM/SCENE. Separately release
camera/pattern motion so a beam moving out of view is not misdiagnosed as lost audio response.

## 1.6 Idle tiny-shell stability

The operator's later5–12px stippled-rim report was reproduced with fixed identity/radius/opacity, source,
camera, time and actual production background/probe. Coverage and normals were comparatively stable while
reflected/transmitted optical output jumped. Holding the probe did not change the result; changing the4-ray
sampling pattern or using16rays did not materially fix it.

The root was cancellation in `sceneSphereRay`: `b*b - (dot(C,C)-r*r)` subtracts large camera-distance squares
to recover a tiny perpendicular distance. The shared shader and CPU mirror now compute the equivalent
`r*r - dot(C-ray*b, C-ray*b)`. This improves geometric precision without changing physical spheres, samples,
filtering, material, opacity, audio or clocks. The CPU mirror uses scalar locals without new tuple churn.

A frozen actual idle witness moving0.1px/frame reduced composed contrast steps17.71%→2.80%, reflection
21.14%→2.95% and transmission11.19%→3.06%; mean composed contrast increased, rather than dimming away the defect.
Evidence: `tmp/eb28_tiny_idle_host/production/comparison.json`. The native temporal regression uses a test-owned
scene/material with real host optics at5/8/12px, not mutable preset/profile goldens. Restoring only the old math
makes its5px case fail. Sphere/union/near/inside geometry and material guards remain separate checks. Normal
operator idle use is still a visual validation boundary, not a reason to retune the accepted audio response.

**Status (2026-10-31, moved out of `Current_Plan.md` when EB work closed):** EB28-8 stands as repaired and is
observed in ordinary paused/quiet use only. Reopen it only on a fresh example of stippled or flickering small shells,
reproduced before any change.

## 2. Lossless performance assessment

The audit followed behavioral verification, with frozen inputs and all optical passes retained. Bounded warmed
RTX4090 samples showed no general penalty from the precision correction; whole-frame timer deltas changed sign
on repeated measurements, so no causal FPS claim is made.

Two exact changes were admitted:

- **Empty ordinary population:** skip near-layer begin/draw/composite only when ordinary and fused record counts
  are both zero. Free beads/snow/fizz never write that layer. Warm preparation and retained resources remain, so
  returning near shells do not pay allocation/compile costs. Six native populated/empty/return before/after images
  are byte-identical, with no stale bokeh. Instrumented empty near work fell from about0.19–0.21ms to zero in the
  sampled scenes. Populated paths remain unchanged (`tmp/eb28_empty_near/`).
- **Repeated NumPy swirl work:** the array field computed the same near-axis mask, safe denominator, cosine and
  sine separately for each vector component. Reuse these local outputs once; scalar motion, broadcasting,
  arithmetic order, dtype, histories and identities remain unchanged. All36 direction/amount/near-axis array
  comparisons are byte-identical;364 complete recorded-PCM mode states hash identically, and three full native
  optical frames are byte-identical. A30k-point local velocity sample measured median3.83→2.96ms; this is a bounded
  diagnostic, not a native cadence guarantee (`tmp/eb28_performance/common_arrays_receipt.json`).

Before the array reuse, source P1/P8 simulation samples with dormant new free gains measured approximately
2.04/3.03ms median. A P8 stress case with all free gains1 and20chains measured13.21ms, including9.98ms free-drift
integration/packing, peaking at1.03MB snapshot payload. These scoped offline measurements identify active field
work as a continuing cost target, not a claim about every preset or worst-case/native refresh performance.

Further targets were reviewed but not admitted as cheap changes: immutable material/wake packing must retain
publication ownership and latent history; camera culling cannot remove logical actors, probes, blockers or wakes;
far-only near-layer dormancy must share the exact optical admission rather than duplicate a CPU culler; layered
probe submission would need shared-resource and bright-glint precision proof. Do not skip probe faces/refreshes,
reduce populations/samples, quantize cadence, lower solver resolution or change precision to obtain a benchmark.
No additional optimization is required merely to make the list longer.

## Execution order after authorization

1. **Freeze evidence and approve semantics.** Capture current editable presets as immutable evidence inputs; review
   the drift consumer inventory, procedural advection representation, literal stream-speed meaning, viewport policy
   and ray zero/migration contract. Make current probes enumerate actual preset files: forensics/world-probe CLI
   guards still cap presets at1–7. Assessment P8 logical replay used the existing Python API; the standard production
   capture CLI already accepts8. Do not introduce a parallel renderer to work around those stale guards.
2. **Logical drift/stream behavior, then Settings projection.** Establish the bounded field/gain contracts, prove
   existing/forming/cluster motion and endpoint release, then wire the Drift bucket through canonical defaults,
   model/spec, preset/import admission, immutable capture and production uniforms. No extra setting authority.
3. **Framed-view contract.** Prove the chosen policy independently on both framed modes before changing common
   projection or Neon geometry. Preserve existing reset/flight/orbit/pan/eye-clearance and per-preset camera ownership.
4. **Visibility and rays.** Repair the dedicated chain-presence transition and held ray response using the approved
   independent semantics, with no global audio/size retune. Verify all controls reach their actual consumers.
5. **Combined behavior gate.** Recorded quiet/loud/held/dip/resume passages; current P8 and representative other
   resolved presets; extreme aspects; both coverage/light types; fusion, source births, existing identities and
   zero/max/negative controls. Use production replay and offscreen renders, not lab-only art or formula-only passes.
   Review motion plus source traces; native Settings layout/runtime confirmation remain separate evidence.
6. **Only after all five requested behaviors pass: performance audit.** Then inspect CPU allocation/churn, uploads,
   actor/contact/wake work, pass/resource dormancy, overdraw and conservative culling/occlusion opportunities.

Performance changes need matched before/after source, input, seed, pose, dimensions and quality. Compare HDR/layer
outputs and final pixels across reveal/occlusion, near-field blur, fused shapes, glass/reflection, rays and moving
cameras. An actor hidden from the main camera may still affect another optical pass or wake. Keep its logical
lifecycle/audio current, prove any culling bound conservatively and reject speedups obtained by dropping detail,
reducing populations/cadence or making a non-equivalent image. No optimization is accepted merely because it is faster.
