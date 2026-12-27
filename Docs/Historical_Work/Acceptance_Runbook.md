# HISTORICAL WORK: Extruded Bubble acceptance runbook

## Summary

The gate protocol used while Extruded Bubble was being recovered (gates G00 to G33). The mode is accepted and the
gates are closed; kept for their reproductions and falsifiers. Its test commands are old: every run goes through
`tools/run_turn.py`. The evidence protocol still in use is on the
[builder's page](../Reference/Extruded_Bubble/README.md).

## Index

- [Record](#record)
- [A. Evidence protocol: must pass before a visual claim](#a-evidence-protocol-must-pass-before-a-visual-claim)
- [B. Ordered gates: what the agent must *actually see*](#b-ordered-gates-what-the-agent-must-actually-see)
  - [Stage 0 | Reliable Settings and valid evidence before touching visual
    response](#stage-0--reliable-settings-and-valid-evidence-before-touching-visual-response)
  - [Stage 1 | The one world/camera/lighting coordinate system](#stage-1--the-one-worldcameralighting-coordinate-system)
  - [Stage 2 | Physical populations, source/end/lifetime and
    contacts](#stage-2--physical-populations-sourceendlifetime-and-contacts)
  - [Stage 3 | Recorded-audio response and every Range's real
    semantics](#stage-3--recorded-audio-response-and-every-ranges-real-semantics)
  - [Stage 4 | Optical and material fidelity after spatial/musical
    truth](#stage-4--optical-and-material-fidelity-after-spatialmusical-truth)
  - [Stage 5 | UI, multi-display, cost and final operator
    sign-off](#stage-5--ui-multi-display-cost-and-final-operator-sign-off)
  - [SCENE acceptance extension of G07–G09 and G32
    (unaccepted)](#scene-acceptance-extension-of-g07g09-and-g32-unaccepted)
- [D. Narrow focused-test map (tests are supporting evidence, never visual
  passes)](#d-narrow-focused-test-map-tests-are-supporting-evidence-never-visual-passes)
- [C. Minimal reproducible evidence bundle per changed gate](#c-minimal-reproducible-evidence-bundle-per-changed-gate)
- [2026-10-23 targeted native agent comparisons (OPEN)](#2026-10-23-targeted-native-agent-comparisons-open)

## Record

**Historical 23 October falsifiers:** [operator
reconciliation](2026-10-23_Operator_EB_Neon_Settings_Reconciliation.md) records the then-open Stream/Drift,
Bounce, Lighting and breathing comparisons. Preserve those reproductions when a related regression is reopened; they do
not describe current task status.

**Read alongside `Target.md` and `Investigation.md`.** Extruded Bubble is an accepted baseline; this runbook is retained
as a regression/reproduction protocol for any concrete defect that is reopened, not as a live backlog. Historical issue
records remain useful for symptoms, constraints, failed approaches and source details, but their old checkbox state does
not override current acceptance.

## A. Evidence protocol: must pass before a visual claim

1. **Fix the comparator.** Record the exact audio-file identity, playback start/stop, capture block size (notably 256
   and 512), presentation FPS/DPR/card dimensions, preset name and *current mutable* preset values, light type, camera
   transform/FOV, and selected Settings. Use `logs/visualizer_recordings/anything_mixed2.jsonl` plus the operator's
   Ragdoll, Heavy and quieter passages where accessible. If those files are absent locally, report them as unavailable;
   never synthesize a replacement and call it a same-recording comparison.
2. **Synchronize 2D and EB.** On the identical source recording, mark the same sample-time or timestamped musical
   events. Pair `2D Bubble` and `Extruded Bubble` at those times, preferably with screenshots/contact sheets **and**
   short high-frame-rate captures. Track per-ID target radius, displayed radius, centre XYZ, physical radius, alpha,
   bubble kind, population/admission state and the actual pixels. The 2D behavior is a minimum *reactivity-scale and
   temporal role* oracle, **not** a request to duplicate its artistic geometry.
3. **Trace the single ownership chain.** Input/bands/AGC → logical tick → per-ID physical and display state →
   snapshot/instance/uniform → final HDR/bloom/defocus pixel. State where a mismatch first appears. Synthetic numerical
   tests, GLSL compilation, a single photo, or an apparently convincing camera angle are **not** sufficient by
   themselves.
4. **Controlled A/B.** Hold audio, card dimensions, camera and all unrelated controls steady; vary **one** parameter.
   Include idle → soft → loud → different loud/fast → soft → silence, as well as startup, pause/resume, preset changes
   and light-mode switches where relevant. A control must demonstrate perceptible impact *during continuous playback*,
   not merely stopped-versus-playing.
5. **Motion evidence, not FPS alone.** Compare frames on the same clock, annotated with sample time; inspect 90-Hz frame
   sequences for discontinuities, bands, missing instances, shader aliasing and speed changes. A still can establish
   geometry and appearance but **cannot** establish a fade, bounce, judder or intra-song response. Record GPU frame/p99
   and logical-age impact only with existing bounded diagnostic options, not new observers.
6. **Disposition.** For each gate record
   `Observed / Expected / Reproduction / Evidence location / Source owner / Focused tests / Remaining competing cause / Operator or visual-agent decision`.
   On failure, retain `[ ]` or `[~]` and add the new evidence to the existing item. On a candidate source fix, retain
   `[~]`. Do not promote to `[x]` without a specific visual approval, even if all code tests pass.

**Costs and authority:** no additional polling, source clock, render scheduling authority, camera-relative populations,
screenshots on every frame, thread worker, global GC policy change, lifecycle timeout increase, hidden
environment-variable configuration, or preset overwrite. Only minimal failure-scoped instrumentation, switched off when
not needed. Do not request a full chunked suite, build or frozen test for routine checks. On the operator's Windows
tree, use the repo-root `.venv\Scripts\python.exe` with focused pytest and the existing no-environment test fixture only
when compatible with that test; do not set or mutate environment variables. The original 2D Bubble contract remains
intact.

## B. Ordered gates: what the agent must *actually see*

The gate IDs below are stable for evidence reports. The ordering represents dependencies. When a concrete regression is
reopened, the relevant gate starts OPEN until native/visual evidence resolves it; historical OPEN/[~] labels elsewhere
in this runbook do not override the accepted EB baseline.

### Stage 0 | Reliable Settings and valid evidence before touching visual response

**G00 Lifecycle retirement and Settings entry** (EB-L, EB-S; P0): Reproduce successful and failing entry from EB/Neon
Lake into Settings plus exit, including multiple presets and dual displays. Collect failure-only strong-referrer
ownership of `QuickDisplayUnit` and `QuickDisplayVisualizerOwner`; correlate with the eight-second strict retirement
barrier and cold/warm lazy buckets. **Must see:** every previous display owner retires, no surviving Python strong edge,
and Settings opens reliably without barrier extension or eager construction. **Reject:** a longer timeout, forced
cleanup without attribution, unretired owner, or a green Settings widget construction test substituting for retirement
evidence.

**G01 Lazy Settings, controls and persistence** (EB-S, R31–R36): Open every closed EB bucket, including the
volume/camera controls, from the actual Settings page. Verify first-open only builds that bucket, no repeated
hydration/duplicate callbacks, and all controls are usable across preset switch/Custom/save/reset. **Must see:** real
native Qt construction without callback tracebacks or barrier stalls; operator's mutable preset content and current
Custom survive. **Reject:** code-only test success, input-state loss on bucket open or callback exceptions swallowed by
Qt.

**G02 Source/timestamp/frame-chain attribution** (EB-F, EB-D; R28): Align capture sample sequence and 2D/EB frames for
256 vs 512 under identical music and visual settings. Record source age, logical dt, delivered frame age, per-ID radius
and GPU presentation, including active and idle periods. **Must see:** the cause of 512 judder isolated to an explicit
stage; no discontinuity or frame staleness hidden by interpolation. **Reject:** inferring cause from a reported 80%
improvement, or reducing fidelity/frequency to make motion appear stable.

### Stage 1 | The one world/camera/lighting coordinate system

**G03 Physical camera projection and controls** (EB-B, R30–R35): Hold objects fixed; move/turn the eye with WASD,
Shift+WASD, Q/E, Alt orbit, Aim, pan, dolly, reset and FOV independently. Use project(world point → native pixels)
overlays at centre, extreme peripheral positions, shallow/deep distances, and camera inside source volume. **Must see:**
markers align with rendered bubbles and light objects, continuous parallax, unchanged FOV under travel, no
stretched-aspect cheat or hidden camera reset/teleport. **Reject:** a second position or orbit owner, a correct oblique
editor without pixel agreement, or a light source that jumps as camera moves.

**G04 Surface-world parity, camera bound and visible breach** (EB-B, R37/R42/R43): In Sunlit Surface, render the surface
with a fixed `WATER_SURFACE_Y` and choose near-horizontal, upward, and looking-down viewpoints. Trace every tested
bubble's world Y, centre+physical radius, alpha, exit cause and projected distance to the actual rendered surface in
synchronized frames. **Must see:** no fade well below the visible water ceiling; fade begins at a physically believable
breach and completes gently, with collision/bounds/pop distinguished. Camera cannot breach the surface; Deep Light has
no fictitious surface ceiling. **Reject:** assuming centre-Y=9 automatically matches a shader ripple under all
projections, or counting a bubble that simply moved offscreen as a proper fade.

**G05 Light/Ray/Camera source authority** (EB-B/C, R34/R41): In both **Sunlit Surface** and **Deep Light**, project
authored Light Source/End, Ray Source/End, effective Deep Light origin, camera eye and Aim into the production view.
Move one authoring node at a time and photograph each result. **Must see:** Deep Light core glow, glint proxies and
shaft origin coincide in world coordinates; Ray End independently shapes extent. In Surface, distinguish directional
distant sunlight from finite ray-volume authoring and clearly label that semantic difference. **Reject:** claiming two
visually separate controls should coincide in Surface mode without an explicit product contract, or interpreting the
oblique editor's XY placement as a production camera screen position.

**G06 Rays from all viewing angles, including downward** (EB-C, R27/R34/R41; see Investigation §38/§63): Verify restored
BEAM against the accepted broad structured fan at width1x; preserve its artistic masks and selective shading. For SCENE,
fix the Sunlit Surface light and capture at the same time looking down, up, sideways and obliquely. Shafts must occupy
the same world region and descend consistently, with soft bubble/particle attenuation and natural view-dependent
intensity. Reject misplaced sheets, reversed/relocated fields or gain masks that erase a visible physical SCENE volume.
Experiments to satisfy that physical contract must not replace BEAM's accepted equations.

**G05/G06/G27 focused lighting falsifiers** (see [Lighting Authority Repair](Lighting_Authority_Repair.md)): Trace one
authored light through water/core/bubble-glints/shaft/attenuation/HDR. Use Surface and Deep, camera
up/down/side/along/oblique, shaft-only and whole composite, same audio/card/DPR. Independent Lighting Coverage
BEAM/SCENE is already implemented and must remain separate from Motion Emission Geometry. Verify BEAM's pre-acceptance
equations, uniform mapping and full-backdrop width1x parity independently; a shader oracle sharing current uniforms does
not prove all three. For SCENE, verify water-plane Surface projection, radial Deep Source placement, continuous
tank-medium support and a real attenuation sample even when only the Surface fan contributes. Retain the
maximum-four-blocker approximation and measure native GPU p95/p99. Reject shader-link-only claims, misplaced
columns/sheets, ineffective controls and ray strength stuck during music. Use actual Dashboard with saved routes and
normal updates; fixed-intensity stills do not prove moving/music parity. Presets/Custom stay mutable and unmodified.

### Stage 2 | Physical populations, source/end/lifetime and contacts

**G07 Source birth, spread and startup seeding (BEAM and SCENE)** (EB-C/B, R27/R29/R34/R42/R43): Trace source XYZ,
candidate nominal/reacted radius, neighbor clearance and actual accepted ID for every ordinary large/small birth. At
startup and during musical count rises, capture a moving view with Bubble Spread low/high and Columns fixed. **Must
see:** all births visibly enter at Source without clamped-boundary strips, repeated overlapping bunches or synchronous
size bands; spread is wider when requested even near world edges. **Reject:** moving bubbles into the middle of the
volume, teleporting source cohorts with camera orientation, silently discarding dense groups without recording why, or
treating one passing snapshot as proof of temporal spacing.

**SCENE-specific falsifier (R45):** use the actual *floor Source / upward End* from the operator's 22 October log, not a
synthetic centre beam. Compare the world distribution of 1000 CPU and GPU inlet samples in X/Z, then inspect actual
visible bubbles/specks in the same camera and Settings pose. Separate face sampling, procedural cloud-shaped instance
rejection, and physical population scarcity. For early disappearance record a single stable large ID's XYZ, `leaving`,
`popping`, alpha, camera eye/view and the rendered surface projection over consecutive frames. **Reject** collision as
the explanation without observed contact/Pop and **reject** a mode-control test as proof of tank-wide visible emission.
Preset contents and existing global cap remain mutable/unchanged.


**G08 Population targets versus actual admission and death** (EB-D/C, R26/R33/R37/R43): For large and small populations
separately, graph quiet/loud handle → musical count target → admission credit → actual IDs over soft/loud/fast/soft
music. **Must see:** meaningful headroom below maximum during ordinary sections, controlled inlets, no instant
whole-scene bands; admitted IDs travel to End or physical surface rather than disappearing when target drops.
**Reject:** using unbounded target count to overdrive births; equating instantaneous target with visible count; hiding
count pops with radius smoothing.

**G09 EOL and procedural population parity (BEAM and SCENE)** (EB-C/B, R27–R29/R37): Track ordinary, fused, free bead,
marine snow, decorative speck and parent-attached fizz. Verify each population's source, direction, motion fraction,
fading at entry/end and changes in admitted instance count; attached fizz stays parent-owned. **Must see:** no newly
opaque procedural elements appearing halfway along a path, no abrupt removal during count shrink, no detached wake at
parent pop/fusion, no permanent static speck layer masquerading as movement. **Reject:** spatial fade alone as proof of
individual birth-age opacity when changing instance populations.

**G10 Contacts, Fuse, Pop and Bounce** (EB-B/C, R37/R42): Use a deliberately reproducible pair-contact scene with
physical positions/radii and action trace. **Must see:** contact at the actual sphere shells, Fuse geometrically joins
without discontinuity; Pop is clear but gently opacity-retired; Bounce produces a sustained smooth separating impulse
without repeated overlap/vibration or teleport. **Reject:** increasing penetration correction until apparent positional
snap, or claiming collision works merely because the code selects Bounce.

**G11 Near-lens spheres and mixed depth** (EB-B/A, R27/R37): Approach and pass very near/in front of very large and
fused shells at small and 2560×1440 cards, different DPRs. Log per-ID CoC and admission at the 1.5-pixel normal/near
switch, defocus texture footprints, shell coverage and culling decision. **Must see:** readable smooth glass/blur and
correct occlusion from both sides of the threshold, no giant sharp sphere swallowing the viewport, noisy dot lattice or
popping at the branch. **Reject:** lens-attached static cohorts, deleting physical identities or hiding valid
smaller/grazing shells to avoid lens handling, or attributing all 256/512 judder to DoF.

**G11 operator clarification (22 October):** approaching half-viewport projected size requires much
stronger visible blur; near-full-viewport/extreme proximity requires smooth render-only occlusion/culling.
Record projected diameter/viewport dimensions, near-layer membership, applied blur footprint and effective
alpha while moving toward/away and across screen edges, including low aperture and eye-inside unions.
Reject a sharply viewport-filling shell, instant disappearance at a threshold, or deletion/reseeding of its
physical identity. This is an explicit correction to the reported current failure, not accepted existing DoF.

**G07/G08/G09 SCENE clustering and mode-switch A/B extension (new visually rejected screenshot):** 22 October operator
screenshot (`Evidence/2026-10-22_SCENE_operator_rejected_clustering.png`, local historical evidence omitted from normal
GODZIPs) shows ongoing bright clumping while emission is SCENE. The R45 shader-coordinate/rejection changes have **not**
passed the visual gate. In a true cold SCENE start, BEAM→SCENE after a long live BEAM interval, and SCENE→BEAM→SCENE,
keep source/camera/light/counts identical. Log each ordinary bubble's stable ID, birth mode/time,
XYZ/radius/lifetime/exit, compare separate world vs shader speck/free-chain/snow/fizz seed/visibility masks, then
pre/post-bloom pixel coverage. Verify running native binary contains R45 before inferring candidate failure mechanism.
Older BEAM cohorts are not redistributed by choosing SCENE; this is a **testable conditional cause**, not proof or a
reason to teleport/delete them. Population size may explain emptiness, **not concentration conditional on distributed
positions**. Reject a fix that covers over clumps by lifting caps or reseeding when camera changes. Keep apparently
early Sunlit bubble disappearance separately at G04 with per-ID cause/projection/fade evidence.

### Stage 3 | Recorded-audio response and every Range's real semantics

**G12 Visual-only Smoothing invariance** (EB-D, R25/R26): Compare 0 / 0.5 / 1.0 with identical music, initial state and
IDs. **Must see:** logical musical envelopes, physical collisions, admission and stream velocities are identical; only
smooth displayed-radius history changes and still follows meaningful musical attacks/release. **Reject:** smoother video
obtained by changing DSP/AGC references or flattening logical responsiveness.

**G13 Large breathing role and maximum plateau** (EB-D, R25/R26/R33): At matched audio timestamps show 2D/EB
target/displayed radius and percentage of time near each lane's soft ceiling. Include quiet vocal, held loud, meaningful
successive loud phrases and silence. **Must see:** sustained body in appropriate loud sections **and** visible
expansion/contraction between them, including downward movement; smooth continuous per-ID radii, no artificial startup
overshoot. **Reject:** a held maximum throughout a varied song or only lowering sustained contribution without measuring
regained musical crest/headroom.

**G13/G14/G25 mandatory asymmetric 2D breathing reference (operator 2026-10-22, OPEN):** capture
accepted **2D Bubble with Dynamic Floor ON** as the *visually established positive reference*, then
**EB/3D Bubble with Dynamic Floor OFF** as the desired ordinary operating case. Keep the **same recording and
exact timestamps**, and record each mode's floor state, Sensitivity, present authored settings, capture frame rate,
block size and viewport. Differences in the floor switches are *intentional*; do not demand identical DSP floors.
Use stable IDs *within* each mode, not a fictional shared 2D/3D bubble identity, to measure normalized resting
radius, minimum/maximum excursion, onset-to-visible-size delay, smooth mid-phrase variation and release. Include
soft/quiet, dramatic onset, shifting bass-vocal balance, different sustained loud segments, and pause/restart.
Dynamic Floor can adapt during music and may worsen 2D's response after it engages; mark such transitions
explicitly and do not make EB imitate the failure. EB must retain at least the 2D benchmark's *musically appropriate*
expressiveness throughout while its own floor is OFF. 2D floor OFF and EB floor ON/max Sensitivity are diagnostic
controls, not acceptance requirements. Native time-aligned video and operator/visual-agent review are essential;
no synthetic replay or screenshot alone passes this gate.

**G14 Small breathing, 256/512 judder and source identity** (EB-D, R25–R28): Pair frame-time series and video clips from
2D and EB on the *same* Ragdoll/Heavy timestamps, for 256 and 512 block sizes. Track per-ID target/displayed radius and
times of changed count/ID. **Must see:** small bubbles glide between sizes without state-like snapping and contribute
major musical expressiveness; no pulse stuck to shared large-body/silence floor. **Reject:** smoothing hiding underlying
logical leaps or falsely calling an admission/pop a radius jump.

**G15 Starts, pause/restart, rest and real transients** (EB-D, R25/R26/R31): Compare hot join into already-playing
music, engine-tagged ramp, untagged gradual music, preset swaps, pause and resume. Measure peak/final ratio and visual
time to resting state across all lanes. **Must see:** no activation inflation/yank-down, no fake repetitive resting
breath, genuine subsequent musical transients still visible, slow decay without stale hold. **Reject:** fixing the
tagged ramp while leaving untagged rises or pause-to-rest regressions unmeasured.

**G09/G15/G18/G21/G25 idle populations:** compare settled idle and active→idle→active at fixed camera,
including enabled populations and zero-authored negative controls. Track stable ordinary/fused IDs, source
births, world travel, Surface breaches/physical exits, particle footprint/glow and free-chain opacity.
**Must see:** particles remain visible with no idle glow and strongly reduced size; bubbles settle to their
minimum resting size without breathing while continuing slow birth→travel→exit; free bead chains fade out
and return smoothly with activity. **Reject:** frozen visible chains, global idle population disappearance,
breathing at rest, stopped ordinary lifecycle, instance-count popping or opacity used to conceal bad motion.

**G16 Large Bubbles count Range** (R33/R34): With constant physical stream speed, sweep its two handles separately and
replay multi-band and single-band loudness. **Must see:** left endpoint is real quiet target, right only approached with
meaningful high/broad musical content, and stable admission respects throughput. **Reject:** an easy single-band maximum
or abrupt populations midstream.

**G17 Small Bubbles count Range** (R33/R34): Same independent exercise, but track small IDs/size and the 256/512 split.
**Must see:** both handles have distinct meaning and count response is not mistaken for size snapping. **Reject:**
maximum on nearly any sound or a changing instantaneous target applied as an instant scene population.

**G18 Bead Chains count Range** (R33/R34): Sweep left/high endpoints with low, loud, mid/treble-only and constant-band
input; trace logical chain fill, instance count and individual opacity/location. **Must see:** accessible and not
trivially pinned endpoints; continuous visible fill and proper source/end fade. **Reject:** upper count from any one
maximum normalized band or abruptly admitted chains halfway through scene.

**G19 Stream Speed Range** (EB-C, R28/R33/R34/R41): Choose the same stable set of bubbles and measure XYZ
distance/second and projected px/second across 10-second slow→fast→slow music without stopping playback. Compare 2D
stream timing where useful. **Must see:** clearly perceivable acceleration and deceleration with fast musical rise and
slower release, even inside sustained music; both handles meaningfully bound the result. **Reject:** large
stopped→playing step followed by virtually fixed speed or extra activity scaling crushing the usable range.

**G20 Drift Range** (EB-C, R28/R33/R34/R41): Freeze camera and track stable bubble lateral displacement against primary
stream axis on the same recording. **Must see:** visible, bounded sway changes within-song, calm low idle, no synthetic
unrelated constant pulse or total cancellation by average stream movement. **Reject:** a numerical follower change with
no pixel-level displacement at the card.

**G21 Particles Range, glow and movement** (EB-C/A, R25/R28/R33/R34): In P1 and P7, isolate speck
count/brightness/width, glow intensity and optional glow reactivity. **Must see:** attractive authored warm/cool field,
30%-stream movement where intended, source→end fading and meaningful controlled musical modulation without glare or
static appearance. **Reject:** emission change confused with brightness-only scaling, excessive active glow or
indiscriminate deletion of P7 specks.

**G22 Large Breathing Range endpoint independence** (EB-D, R33/R34): Independently change left/high handles and measure
silent nominal size, sustained size and genuine crests. **Must see:** lower handle actually controls low-response
behavior, high handle controls peaks, neither covertly sets the other's endpoint, and per-ID radius remains smooth.
**Reject:** high handle changing the resting size via hidden coupling.

**G23 Small Bubble Pulse Range endpoint independence** (EB-D, R33/R34): Same exercise plus original 2D comparator; note
attack, release and cross-lane bass/body independence. **Must see:** smooth responsive motion and distinguishable
low/high ranges inside varied and sustained audio. **Reject:** upper handle creating a binary size state or saturating
on almost any sound.

**G24 Ray Strength Range and phrase reactivity** (EB-C, R28/R33/R34/R41): Hold the camera/light/geometry unchanged; log
ray target, flash/onset, shimmer, GPU uniform and final beam pixel brightness/area for successive
soft→loud→medium→fast→soft sections. **Must see:** lower handle maps to meaningful quiet brightness, right handle is
actually reachable on sufficiently strong input, transients gently brighten with fast attack/slow fade without flicker,
and multiple loud phrases are distinguishable. **Reject:** an idle→playing step with visually pinned sustained rays or a
capped driver/post-shape suppressing advertised endpoint values.

**G25 Sustained, sensitivity and passage-role separation** (EB-D/C): Show each lane's musical driver separately (large
body, small high/mid, transient, counts, flow, rays) against 2D Bubble with identical recordings. Test sustained and
changing loud songs at reasonable controls, including author's current Custom values. **Must see:** no shared all-lane
saturation, no AGC compounded by Smoothing, no need to max sensitivity to get a tiny generic pulse. **Reject:** a nice
overall video concealing flattened lanes, or retuning presets instead of repairing a broken mapping.

### Stage 4 | Optical and material fidelity after spatial/musical truth

**G26 Water surface appearance/coverage** (EB-B/A, R37): From multiple distances/angles, capture the whole upper water
hemisphere and bright local sunlight with identical scene parameters. **Must see:** continuous credible water surface
with strongly localized lighting, ripples and caustic detail; no detached bright island or discontinuous ceiling.
**Reject:** cheating with a camera-following sheet or making every patch uniformly blown out.

**G27 Ray geometry, occlusion and ambience** (EB-C/A, R27–R29): Evaluate actual authored beam volume and attenuation
through large/fused bubbles and dense particles; use controlled occluder positions and final HDR/bloom images. **Must
see:** soft plausible weakening behind relevant objects, no hard discontinuities, authored ray
length/softness/fan/strength/flicker controls individually effective and bounded by performance. **Reject:** shader
uniform is nonzero but no final-pixel variation, or passing a four-bubble proxy off as complete volumetric shadowing.

**G28 Glass shell, specular, double rim and material identity** (EB-A, Target §§7–11): Compare 7 presets to operator
target full-size crops, including front/off-axis/near/far, moving lighting and actual camera changes. **Must see:**
rounded glass volume (not flat coins/vertical lines), distinct inner/outer rims, specular highlights responding to
intended light strength, coherent Fresnel/refraction/film and stable projected circles where applicable. **Reject:**
sharper rims hiding wrong geometry or glossy impostors that fail from other camera angles.

**G29 Speck lattice, banding, P7 optics and full reference registry** (EB-A/C, R25/R34): Check near pixel-scale dots,
extruded small glass coverage, P7 particle band/glow brightness, gas/ember/smoke path and all seven preset/reference
mappings. **Must see:** operator-comparable compositions across motion and card sizes, supported P7 debris retained and
no dot-lattice artifacts or excessive glare. **Reject:** preset copies treated as immutable art goldens, or fixing
specks by deleting their requested presence.

### Stage 5 | UI, multi-display, cost and final operator sign-off

**G30 Camera/volume Settings UI and tooltip parity** (EB-S, R30–R36): Use native real Settings and actual input on the
3/4 mapper, including aim, camera position, source/end/depth, coloured legend, reset and light-mode semantics. **Must
see:** intended physical world edits, readable non-misleading tooltips, saved current values after switching
buckets/presets, no duplicate/retained handlers. Keep shared old 2-node controller for other visualizers. **Reject:** a
pretty control that moves only the diagram or lies about positional sunlight.

**G31 Universal glyph remainder and capture** (UI R41/R42/R43): Operator has accepted basic capture and hover/edit
usability; don't reopen them as a new project. Verify only outstanding transfer/topology eligibility, glyph
placement/sizing and native hitbox/tooltip regressions on Media/Visualizer at both DPRs. **Must see:** small correct
glyphs inside the actual cards, one existing Edit action authority and delay/fade behavior that never intercepts
invisible clicks. **Reject:** duplicate control owner, extra popup thread/timer, or falsely calling accepted foundations
unimplemented.

**G32 Native cost, dormancy and stress (including SCENE)** (EB-P/F): Compare GPU/p99 and source/logical timing for
old/new optic variants, dual-display 1440p vs smaller/large cards, long idle, rapid camera motion and Settings churn.
**Must see:** Qt Quick remains presentation scheduler; no resource leakage, idle polling, new workers, sustained
pipeline stalls or cost spikes without measurable visual return. **Reject:** average FPS alone when frame latency, eye
age or memory grows; do not sacrifice accepted 2D modes for an EB improvement.

**G33 Integrated preset and operator acceptance pass** (all EB sections): Revisit the full mutable P1–P7 set, including
surface and deep, fast/soft/held recordings, startup/pause/end, free camera and extreme display sizes. Collect paired
short captures and signed/explicit approval for individual items. **Must see:** physically convincing source/breach,
musical life within songs, glass, depths, rays and streams cohere simultaneously. **Reject:** replacing old failure
descriptions with broad “looks good,” or marking any earlier visual item complete because unrelated improvements were
welcomed.


### SCENE acceptance extension of G07–G09 and G32 (unaccepted)

Use the same authored camera, 90 Hz source, preset counts, light and card size for BEAM-versus-SCENE comparisons. Change
**only Emission Geometry**. With Source at the floor and End above, show large/small shells, free chains, marine snow
and specks emitted across the whole floor, not a narrow column. Move Source to a corner with an inward diagonal End:
show occupancy on both incident inlet faces without spawning from unrelated faces; inspect a third orientation
(wall-to-wall). For each scene record one actual stable ID entering its inlet, moving inside the fixed box, reaching its
physical exit (Surface has its own breach rule), and disappearing with the correct fade. Verify startup has a
deterministic mature distribution without a fresh opaque midstream birth when music changes; during playback change
count handles and watch source-only admissions. Moving the camera must not change live world identities or make the
simulation regenerate. The faint colored faces in the editor must match those physical inlets. The End node in SCENE
specifies **direction**, not a point sink.

Native performance gate: same count targets, actual live bubble count and GPU instance allocation, no extra render
target or pump, record logical tick p95 and GPU frame p95/p99 with P1/P7 and small/large cards on both displays. Never
claim zero cost just because the shaders link: per-instance face sampling has arithmetic cost and dispersed glass may
cover more screen pixels. Do not introduce view-dependent simulation culling; only consider render-only LOD after
measured native evidence. Default BEAM and all mutable presets must remain untouched; SCENE alone never closes the
surface/large-bubble death, judder, drift, rays or geometry-authority gates.

## D. Narrow focused-test map (tests are supporting evidence, never visual passes)

Use the **real current working tree**. A proposed first-pass PowerShell command shape is:

```powershell
Set-Location 'F:\Programming\Apps\ShittyRandomPhotoScreenSaver'
& '.\.venv\Scripts\python.exe' -m pytest --noconftest -p tools.pytest_qt_noenv -q tests/test_extruded_bubble_r43_inlet_and_breach.py
```

Do not copy `--noconftest` into an unrelated test that depends on the shared fixture: check the test's setup contract
first. Do not set or change environment variables. If the test's required recording or native GL is absent, report a
**skip/block**, not a pass. One/few matching tests at a time is preferable to whole-suite testing or a frozen build.

| Gates | Existing narrow tests to inspect/select | Additional proof still required |
| --- | --- | --- |
| G00–G01 | `test_visualizer_studio_parity.py` (EB's Settings body is Studio-owned since 6 Nov), `test_extruded_settings_spec.py` | Failure-only referrer capture, real Settings retirement and repeated native open/close |
| G02, G12–G15, G25 | `test_extruded_bubble_recorded_reactivity.py`, `test_extruded_bubble_startup_and_sizes.py`, `test_extruded_bubble_display_only_smoothing.py`, `test_extruded_bubble_full_dynamic_audio.py` | Same-timestamp 2D/EB source→ID→pixel recordings, 256 vs 512, actual playing output |
| G03–G06, G30 | `test_extruded_bubble_physical_camera_contract.py`, `test_extruded_bubble_world.py`, `test_extruded_bubble_r34_alignment_candidate.py`, `test_extruded_bubble_world_gpu.py` | Native 3D projection overlays, downward rays, surface/Deep source parity and animated camera |
| G07–G09, G16–G18 | `test_extruded_bubble_scene_emission_candidate.py`, `test_extruded_bubble_r43_inlet_and_breach.py`, `test_extruded_bubble_r42_source_surface_candidates.py`, `test_extruded_bubble_population_candidate.py`, `test_extruded_bubble_source_end_candidate.py` | Native moving bands, actual admitted IDs and lifetime alpha; controlled count handle changes |
| G10–G11 | `test_extruded_bubble_simulation.py`, `test_extruded_bubble_world_gpu.py` | Reproducible on-screen pair contacts, visibly separating impulses and near-CoC crosses |
| G19–G24, G27 | `test_extruded_bubble_motion_contract.py`, `test_extruded_bubble_range_energy_audit.py`, `test_extruded_bubble_ray_particle_candidate.py`, `test_extruded_bubble_uniform_source_parity.py` | Per-ID XYZ+screen motion, beams before/after bloom and source-level timed clips |
| G26, G28–G29 | `test_extruded_bubble_renderer.py`, `test_extruded_bubble_shader_contract.py`, `test_extruded_bubble_bead_gpu.py` | Native current-preset full-frame materials/water and motion across cards/DPRs |
| G31 | `test_r39_hover_edit_qml_native.py`, `test_r40_lock_immediate_edit_native.py`, `test_r41_glyph_tooltip_and_light_audit.py` | Actual Media/Visualizer placement and interaction, multi-display transfer eligibility |
| G32–G33 | `test_extruded_bubble_renderer.py`, `test_extruded_bubble_recovery_candidate.py` | Operator-owned native frame trace, long idle/retirement and full preset video review |

**No automatic `-k` exclusions or expected-failure changes to make results green.** If an assertion is stale, show its
former product contract, current intended requirement and evidence before altering it. If a source candidate violates a
true accepted contract, the test is telling you something important. Tests of fake source strings or simulated pixels
alone must not displace a real native UI/shader check.

## C. Minimal reproducible evidence bundle per changed gate

Use existing bounded diagnostic tools. A gate's evidence folder should contain: `conditions.md` (recording
identity/time, preset/current values, 256/512, frame/DPR/light/camera and exact focus); `trace` (only stage-specific
numbers, stable IDs where relevant); `before_after` (matched timestamps/crops or a short motion clip);
`focused_tests.txt` (command + exit/result); and `verdict.md` (Observed/Expected/What still fails/Accepted by whom). Do
not invent screenshot or audio content when the actual asset is absent. Use the confirmed manual capture shortcut where
useful; turning on always-on screenshot capture is prohibited.

**Suggested next-agent first move:** run **G00** when a failing Settings transition is reproducible; otherwise do **G02
and G03/G04/G06** as a bounded paired evidence pass before changing more size, ray or count curves. Then address G07/G08
and G13/G14 using matching events. Record the first stage where a hypothesis disagrees with evidence, repair only that
owner and retest connected gates. Geometry and lighting can be audited in parallel with the strict lifecycle
attribution, but source/clock correctness precedes claims about physical response.

**Historical 22 October source-audit falsifiers (not another live checklist):** For G22/G23 independently sweep quiet
and high Breathing endpoints and record *silent* per-ID radius; for G04/G09 contrast Deep/Surface `_outside` vs
world/plane EOL reasons; for G07/G09 include SCENE→BEAM first-fade reason for inherited identities; for G07/G21 separate
SCENE world XYZ coverage from camera/light-relative speck brightness and HDR/bloom; for G19–G21 record pre/post-activity
Range signals; for G24/G27 log `_rays` cap vs authored high; for G27/G32 measure disabled-ray draw/blur GPU cost before
optimizing. Synthetic source receipts are in
[`Additional_Source_Audit_2026-10-22.md`](Additional_Source_Audit_2026-10-22.md). **No native visual sign-off was
implied at that checkpoint; preserve the falsifiers for any future reproduction.**


## 2026-10-23 targeted native agent comparisons (OPEN)

- **SCENE lighting editor:** compare physical face/region/edge targeting with
  Motion SCENE controls at identical camera and world box poses. Drag/select
  each face, change depth, reset/reopen/persist, then capture illumination from
  up/down/side/near-flat observer positions. The coverage must follow actual
  world coordinates, not a screen-space imitation; verify independent
  Lighting vs Motion selections, stable BEAM appearance and GPU cost.
- **Breathing temporal parity:** synchronously play **all** relevant recordings
  from `F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings`
  through 2D Bubble (Dynamic Floor ON) and EB (Dynamic Floor OFF). Track several
  large and small *persistent IDs* through attack, crest, contractions, held
  notes, quiet gaps and tempo changes. Measure displayed radius, per-ID
  step-to-step continuity, contraction/expansion granularity, normalized
  time-aligned expressive range and **at-maximum-size** judder. Inspect
  actual rendered pixels and audio time alignment, not just numeric followers.
  Operator now calls P1 big/small reactivity generally good, but smoothness,
  peak judder and granularity still visibly below 2D. Do not close G13/G14.
- **Speed and drift live-cohort response:** mark ages of bubbles already in
  view before a slow→fast→slow segment and of newly born bubbles. Confirm
  both groups accelerate/decelerate and gain/lose lateral drift progressively,
  without sudden travelling newcomers, teleports, artificial synchronization
  or repeated collision recontacts. Distinguish screen projection from world
  velocities. Lighting and particle speed already show meaningful response;
  this does **not** establish bubble velocity parity.
