# Waveform Ribbon: migration plan (WR-08 controls, reactivity and production port)

> **Orthographic removed 5 Nov 2026 (operator):** Perspective is the only camera projection in the whole project. Orthographic, its Projection control, raster-slab fit and parallel-ray paths are deleted; any Orthographic passage below is historical and superseded.

Planning owner for **WR-08**, subordinate to [`Current_Plan.md`](../../Current_Plan.md) §7.1 and the lab plan's WR-08
gates ([`Waveform_Ribbon_Lab_Plan.md`](Waveform_Ribbon_Lab_Plan.md)). The lab owns the look; this document owns the full
production control design, production calibration and the order of the port. A registered production candidate now
connects canonical Settings, the original two authored presets, candidate visual editors, the sole logical runtime and
the retained scene. A finite user-triggered quiet/middle/peak preview renders that same production body/scene without a
second clock or audio engine. Complete endpoint/framing audits and loaded live admission remain open in
`Current_Plan.md`; existence of the candidate is not acceptance. Core geometry/motion evidence and timing belong to the
lab plan §5.1. The 2 November selection of **C elastic dynamics as primary** is superseded (5 November) by the
travelling energy pulse described in [Current reaction model](#current-reaction-model-5-november); A's accumulated
twisting and the axial roll remain. Passages below that still describe C elastic bending as the primary response are
historical design context. Values quoted are the lab recipes' current values, recorded for orientation: presets are
operator-authored and never test oracles.

**Operator direction (1 November):**
- The migration is a **full Visualizer migration**: full controls, Settings and the preset/control systems, designed
  as a whole. Nothing is half-built ahead of it in the lab.
- **Everything a 3D Framed mode like Extruded Bubble has** (scaffolding, camera, presets, technical profile), with the
  projection **defaulting to restrained long-lens Perspective**. Its reactivity and most of its controls are its own: a
  waveform ribbon reacts very differently from EB's bubbles, and its visual editors are unique to it.
- **Every look value is adjustable** in the builder through **user-friendly visual editors**, not raw numbers alone.
- The **shape and reactivity tuner** is the most important new control. It is a tuner, not a free shape builder:
  it can never break the smooth-curve rules. Musical history stays the dominant force.
- **Mist is core** to every preset (the design direction) and becomes optional in Settings.

**Selected implementation (2 November):** C drives elastic bending/lateral/torsional response; A supplies independently
adjustable rolling twist. Add localized colour shifts in highest-power regions, controllable whole-waveform rotation
whose angular speed attacks quickly and decays slowly, particles and rim-rooted strands. Rotation is a waveform
deformation, separate from camera orbit and fixed history travel. Integrate angle from speed on the sole logical clock;
the operator's clarified motion is axial roll, like a skewer turning on its stick (the longitudinal world-x axis in this
scene), not rotation around another point. Its centre stays in place. All floor/reflection/accent/mist-clearance
consumers use the same transformed geometry. Bend, torsion, stretch, twist, rotation magnitude/speed and visual accents
remain customizable. Visual editors and quiet→peak range sliders expose their actual consumers, with audits of both
handles. Smooth fog-fringe grain before the port; floor reflectivity, colour tint and brightness become settings rather
than blocking visual polish. Retain the original primary/alternate presets and add Preset 3 from the new November 2
references; preserve all shared framed-3D features and technical/preset systems.

The single live operator-rejection checklist is `Current_Plan.md` section 7.1. It covers missing punch/shape response,
weak particles, strand flicker, highlights/colour, idle/first-play blackout, floor/viewport, grounded near-flat
navigation, rejected mist and deferred rejected UX. Working inputs or range tests do not constitute visual acceptance.

## Current reaction model (5 November)

Operator direction: reactions feel like water waves, gentle but strong, always **with** the waveform's own shape.
This supersedes the R1/R2 elastic body (standing bends and the retired axial stretch read as sideways bursts and
twitch). Owner: `core/waveform_ribbon_dynamics.py` (`WaveformDynamics`, `PulseControls`, the named module
constants); all state integrates on the sole logical clock and the projection only samples it. Decision record: the
"Decisions of the 5 Nov audit" block below (moved from the Waveform Studio and Reactivity Audit, deleted 11 Dec; in
git history). Visual/musical acceptance stays in `Docs/Tasks/Waveform.md` 7.1.

**Decisions of the 5 Nov audit** (moved here, wording kept):
1. **Axial roll stays, but musical vertical response becomes roll-invariant.** Supersedes the 2 November projection
   order (musical deformation applied before the roll). The operator's skewer roll remains a visible rotation of the
   cloth and its helix phase; Height/Bend now act on the world-vertical after the roll, so the louder passage can no
   longer hide its own excursion.
2. **Quiet→peak range position follows a calibrated musical drive, not raw passage alone.** A fixed (never learned)
   mapping widens real music's narrow passage window and blends in a medium-time body-energy envelope so phrases and
   beats move ranges inside a passage. Anchors come from pooled recordings, like the existing raw references.
3. **Bend travels with the cloth.** Spatial bend modes are evaluated in cloth (history) coordinates, so a bend is a
   sweep carried by the ribbon rather than a stationary lump field.
4. **Range-slider policy:** the design pack's control policy (§9) supersedes the 1 November "every pair is a range
   slider" rule for the authoring UI. Serialized `[low, high]` data is unchanged.
5. **The Settings Custom body for Waveform** becomes the sparse Studio launcher (button + camera-save checkbox).
6. **Opt-in Auto-Zoom (operator request, 5 Nov as Dynamic Zoom; one Choice since 11 Dec)** supersedes "music never
   changes the lens" for that option only. The rule and its controls are owned under Camera below (§ Auto-Zoom);
   `physical_view(zoom=)` scales the lens extents only, frozen while `view_camera_operated`. Off by default in every
   preset; tests in `tests/test_waveform_dynamic_zoom.py`.
7. **Travelling energy pulse replaces the standing elastic bend (operator, 5 Nov).** The operator judged R1/R2 motion
   "fundamentally wrong": reactions must feel like water waves, gentle but strong, always WITH the waveform's shape.
   Root cause in source: Bend inflated a fixed spatial sine the travelling ribbon slid through. Alternatives weighed
   (damped wave-equation height fields; Gaussian wavelet packets carrying `sin(kx-wt)`): both add their own
   crest/trough oscillation on top of the ribbon, i.e. motion against its shape. Chosen: a travelling *envelope* that
   multiplies the waveform's own displacement about its axis (sign never flips), plus width/light/colour. Beats inject
   (typed hits + body-energy rises above 0.08), no steady baseline (it merged swells into a bulge); dense rhythms form
   a moving swell train. Controls: direction, width, speed, colour shift, fade; Bend range = Pulse Strength.
8. **Gates not yet met when the audit was retired (the plan's 7.1 owns the sequencing):** R2 punch and grace, kick
   impulses visible as a fast vertical lift with a slow graceful settle, no twitch (attack ≤ 120 ms to 70% of peak
   excursion, settle 0.5–1.2 s, second-difference p95 not worse than baseline × 1.5); V1 floor fidelity (continuous
   textured wet foreground, long vertical streaked reflections, horizon dissolved; mock | ours sheets at matching
   framing; reflection OFF still shows material; no hard horizon line); V2 particles and lattice (dense
   crest-attached halos at peaks, few at quiet; fine lattice texture).

- **Travelling energy pulse.** Typed hits and body-energy rises inject energy at an origin set by Pulse Direction
  (Head To Tail, Tail To Head, Centre Out, Centre In: a pair from both ends that meets in the middle and passes through
  itself; `TRAVEL_WAYS`, shared with the Bead); edge origins sit just beyond the view, so a swell slides in already
  formed. Travelling Pulse's edge swells use the view the card's camera really shows (`core/waveform_ribbon_view.py`
  `card_span`, passed by the capture and the Studio as `view_span`): born `VIEW_MARGIN` envelope sigmas beyond its edge
  (never farther than `PULSE_ORIGIN`), ageing only once seen. Centre Out and the other modes ignore it. There is no
  steady baseline injection. The Bend range is presented as **Pulse Strength**.
- **Discrete pulse bands** (Travelling Pulse and Frozen Past, 7 Nov night; operator: "The pulse is a relatively small
  horizontal width and the full vertical width (except center out where it is 2x)"). A band launches on a musical
  onset while fewer than **Pulse Count** (1-3; operator: "editable 1-3 or so at once") pulses are still to come or in
  the framed view (a Centre pair is one pulse; a pulse that has left through the far edge frees its place), once
  the newest has travelled `BAND_SPACING` Pulse Widths plus its falloff at both sides; the release in between
  strengthens the newest band (capped at `BAND_STRENGTH_MAX`). Each band rises over `PULSE_RISE`, travels at Pulse
  Speed and fades over Pulse Fade (an edge band only once seen, a Centre Out pair from birth; each of the pair is a full
  pulse). A band is full over its Pulse Width core and fades out over **Pulse Falloff** at each side (smoothstep): that
  window is its light and its Frozen Past presence. Bands combine by maximum, never a sum, so overlapping bands never
  inflate the view; the swell is `soft(BAND_GEOM_GAIN x` the broad envelope`)` (.6: the measured knee, above which a
  Pulse Width band meets the flow-rule bound and only flattens its top). Every band publishes `RIM_EDGE_SHARE` of its
  light for Pulse Rim. Measured on recorded music (Human, Don't You See): Travelling Pulse tracks loudness best at
  Pulse Count 2 (1 loses about .15 correlation); Frozen Past is the same at 1-3. Group Wave keeps the summed travelling
  field (its sets), Whole Swell its one global level; neither reads Pulse Count or Pulse Falloff.
- **Flow rule.** Geometry multiplies the waveform's own displacement about its axis by a broad envelope (sign never
  flips) whose slope and curvature are bounded relative to the carrier wavenumber, so a swell may deepen existing
  curvature but never reverse it, add an inflection or dent a curve inward. The bounding share relaxes upward
  smoothly and is computed in closed form each tick. Horizontally, an **along-curve surge** slides knots along their
  own curve (exact resampling of the unsurged body) with bounded local compression, a rate limit and a fixed end
  taper; it moves the cloth's material with the swell without changing the curve.
- **Appearance band.** A narrower Pulse Width band carries light, Pulse Colour Shift and Pulse Saturation (never
  inventing a hue on neutral colours). It is led by fresh energy, so each beat's band is brightest while it travels;
  geometry follows the fresh field too, so overlapping swells do not inflate the whole view.
- **Pulse Rim.** The rims (crisp line and rim glow), already brighter than the sheet by design, brighten further
  where the pulse is. The logical owner publishes its appearance field (`pulse_at` on `PULSE_GRID`, history-axis x)
  in every snapshot; the scene uploads it once per frame (one small R32F texture, only while Pulse Rim > 0) and the
  light pass alone reads it at the fragment's history x (direct and reflected), so Travel Direction and every
  Reaction Mode place it exactly on the published field. The response is the square of the field over a reference
  level (a passing swell's in-view level on recorded music), softly capped, so the plateau of older swells keeps its
  rims near their own light while a passing swell's rims light up with the field's own smooth falloff. 0 is
  pixel-identical to the light pass without it (`tests/test_waveform_pulse_rim.py`). The reference is set where a
  swell carries half the injection (each Centre Out swell); an edge swell seen at full strength publishes
  `RIM_EDGE_SHARE` of its level, so its rims respond as Centre Out's do. The floor lift reads the card's visible span
  plus `TROUGH_LOOKAHEAD` sigmas of the mode's envelope, within ±`TROUGH_VIEW`.
- **Coupled accents.** Pulse Particles buys births once per injection, released over the swell's first journey and
  only into the headroom left after the authored Spark Count; Pulse Strands gives a restrained lean/chance/glow
  near the swell.
- **Reaction Modes** (`REACTION_MODES`, Settings "Reaction Mode"): **Travelling Pulse** (default); **Frozen Past**
  (operator, 7 Nov night: "each part stays frozen until the pulse reaches it, then it moves to match the current values
  low or high and freezes again when the pulse leaves"): every cloth cell holds everything that moves it (the
  `FROZEN_BODY` drives, Pulse Strength, each ribbon's shape springs, the logical clock, the unwrapped roll and twist
  phase, the passage, the swell, the final bounded gain, each ribbon's vertical offset and the surge displacement). The
  held cells are fixed to the cloth: whole cells roll with the history and are never re-interpolated (re-sampling them
  onto the scene grid each tick melted sharp held features, ~1.7 units of blur in 10 s), new cloth enters at the live
  values, and a cell follows the live values (`FROZEN_FOLLOW`) only where a band's window covers it, fully over the core
  and partly over the falloff. The held surge's compression is limited on the band's own cells
  (`SURGE_MAX_COMPRESSION`), so `_surge`'s per-ribbon fold guard rarely has to scale held cloth. Not smoothed: a
  geometric-kernel low-pass (+-3 sigma) spread every band's update across the gaps (Preset 5 moved as much outside its
  bands as inside); Pulse Falloff softens the band edges instead. On recorded music (Preset 5, Human 22-30 s) cloth
  motion outside the bands is median .002 world units/s against .46 inside. Leaving the mode blends into the live state
  over `FROZEN_BODY_RELEASE` (smoothstep, never a pop). Silence launches no band and erases nothing
  (`tests/test_waveform_reaction_modes.py`, `tests/test_waveform_pulse_count_and_falloff.py`); **Whole Swell** (one
  global level, ignores direction, width and speed); **Group Wave** (each swell arrives as a set spanning several
  carrier wavelengths, leaning toward its leading edge with a stronger surge; like Travelling Pulse, its geometry and
  surge follow the fresh field: built from the long-fade field its peak-keeping set envelope pinned the swell at the
  soft bound over the view, 5 Nov Preset 7). Every mode obeys the flow rule and the no-twitch rules.
- **Memoryless fixed response (7 Nov; operator: "Adaptivity is the enemy").** Geometry drives are a pure function of the
  current routed target on the real-music scale, the same for every song: `fixed_response` = gain x target^curve
  (`FIXED_RESPONSE`: height and lift on the curve fitted 6 Nov to the former remembered-peak gain's output quantiles;
  every other drive `FIXED_RESPONSE_DEFAULT`), eased above `RESPONSE_FIXED_KNEE` toward `RESPONSE_FIXED_CEILING` (.92).
  Nothing is remembered: no phrase mean, no widening about it, no learn rate, no remembered peak (the Adaptive Response
  setting is retired: `visualizer_retired_modes`), and the body and its kicks are gated by absolute audibility only
  (`transient_bus.audible`), never the bus presence ratio. The body lets go within the authored Decay: each stage of a
  two-stage cascade takes `CASCADE_SHARE` of Attack/Decay, the phrase energy settles over `PHRASE_RELEASE` (.6 s) and
  the body's attack floor is per stage (`GLOBAL_ATTACK`). Breathing is a faster release in soft passages
  (`BREATHING_REACH`), a function of the current passage only. The raw musical-signal path takes a fixed pre-FFT gain
  (`bar_computation.RAW_SIGNAL_INPUT_GAIN`) instead of the block peak normaliser. Lead audit and evidence: `MEMORYLESS`
  in `core/waveform_ribbon_dynamics.py`, guide §2A/§13D, `Docs/Tasks/Waveform.md`. **Kick Accent** (0..1, .7 in every
  preset but Preset 4, which ships 0): when the bend drive has little headroom, or (7 Nov night, operator: "You can also
  twist, particle flair, strand and rotate when capped") a kick cannot launch its own pulse (Pulse Count full, or the
  newest too close) and the newest pulse sits above the knee of its strength, the share of a kick the ribbon cannot show
  goes to an eased roll-speed nudge bounded at `KICK_ROLL_SHARE` of the roll's own speed (unbounded, dense kicks
  overlapped into a ~2x spin), spark births on the swell, an eased twist nudge bounded the same way against the twist's
  own speed (`KICK_TWIST`), and a stronger lean of free strands toward the pulse (`KICK_STRAND_LEAN`) (`KICK_SENSE_*`,
  `KICK_ROLL`, `KICK_BIRTHS`). **Freeze Deflate** (Frozen Past, 0-120 s, 0 in every preset): over that time held cloth
  eases back toward the current body where no pulse reaches it; 0 keeps the pure freeze. Light, colour and sparkle keep
  the fixed calibrated anchors. The whole body's size (height, lift, width) follows the passage, not each beat; beats
  belong to the pulse. Measured in continuous play the gain is not what muted mid-song kicks (removing it lowers kick
  response 40-50% at every point of a song); the frame runtime's per-kind running-mean contrast was (below).
- **Kick force in continuous play** (5 Nov). A typed onset's force follows its own unclipped magnitude (already
  relative to the bus's adaptive flux threshold), the fixed loudness scale and the passage ramp, never this kind's
  running mean: that second adaptation zeroed 2/3 of kicks and faded a steady beat to <1% of its first kick, so songs
  looked reactive at the start and muted in the middle. Accent admission (sparks, strands) keeps the contrast.
- **Breathing** (5 Nov, Reaction bucket). Softness = Breathing x how far the published passage sits below
  `BREATHING_LOUD`; a soft passage releases its geometry drives faster (up to `BREATHING_REACH` of Decay, on both
  stages), so it swells and lets go within its phrases instead of holding. Loud passages keep Decay and targets.
  Since 7 Nov it is a function of the current passage only: the former widening about a phrase-scale mean and the
  adaptive gain's memory hold are retired with the adaptive response. Swell-and-release breathing on the 2D Bubble
  method is open work (`Docs/Tasks/Waveform.md`).
- **Anchored history ends** (5 Nov, side-angle tail stagger). The packet header carries the history ring's admission
  phase (`extra.w`); the drawn history ends `ANCHOR_INSET` knots inside each end at anchors fixed in the scene, and the
  C2 continuation starts from the spline's own jet there (`core/ribbon_continuation.py` mirror, ribbon/atmosphere
  shaders). Continuing from the end knot stepped the far end at every 6 Hz admission, visible at the extreme turn.
- **No twitch.** Geometry drives pass through two cascaded followers with a minimum attack (velocity-continuous);
  hit kicks to the sway/torsion springs are spread over a short window; the rim's hit glow rises and settles like the
  pulse instead of flashing with the raw hit decay; swells land with a short rise, never a one-tick pop.
- **Whole-ribbon floor lift.** When a ribbon's lower edge (its sheet hang, width × |cos twist|) would come within the
  floor clearance inside the view, that ribbon lifts as a whole, bounded, through two cascaded followers (quick up,
  slow down). Shape is never changed; per-knot trough limits were rejected as boxy. The floor is cleared with height,
  never by shrinking a reaction (operator, 6 Nov: "Better to have good reactivity than excessively avoid the floor").
  **Floor first (operator 7 Nov; supersedes 6 Nov's top edge first):** `TROUGH_LIFT_MAX` 3 (the lift is a pure
  offset, so a higher limit changes nothing but height); with the card's top edge supplied
  (`core.waveform_ribbon_view.card_span`) the top may take back at most `TOP_GIVE_BACK` 1.5 of the lift the floor asks
  for, and a lift the top lowers eases down at `TROUGH_ATTACK`. Floor Give keeps `FLOOR_GIVE_LIFT_MAX` 1.5 (its floor
  yields); Static Height holds `STATIC_HEIGHT_LIFT` 1.5. At 1282x1005 the top sits far above every crest. A swell-gain
  bound that kept every trough clear was rejected: it cut peak kicks by up to a third. Gate:
  `tests/test_waveform_floor_first.py`.
- **Auto-Zoom** (opt-in, Off by default; § Auto-Zoom under Camera): Follow Loudness widens or narrows only the lens
  extents on a sustained-level follower, Follow Pulse narrows them toward the lit pulse section; both frozen while the
  user operates the camera.

Gates: `tests/test_waveform_energy_pulse.py`, `tests/test_waveform_reaction_modes.py`,
`tests/test_waveform_pulse_coupling.py`, `tests/test_waveform_no_twitch.py`, `tests/test_waveform_trough_clearance.py`,
`tests/test_waveform_dynamic_zoom.py`, `tests/test_waveform_ribbon_dynamics.py`,
`tests/test_waveform_continuous_play.py`, `tests/test_waveform_breathing.py`,
`tests/test_waveform_fixed_response_and_kick_accent.py` (a 2-5 s break, Adaptive Response off remembers nothing, Kick
Accent), `tests/test_waveform_reaction_continuity.py` (quieter passage after a loud one, Group Wave sets in
sustained/soft passages) and `tests/test_waveform_tail_continuity.py` (test-owned controls; structure, never authored
values). Probes: `tools/visualizer_replay/waveform_ribbon_breathing_probe.py` (continuous play: songs back to back
without a reset; kick response by time in song and passage, breathing contrast, reach) and
`tools/visualizer_replay/waveform_ribbon_tail_probe.py`.

## Latest target authority (2 November)

The operator's maximum is **four ribbons**, including complete runtime/clearance/accent support. Add **Preset 3**
using `references/Preset3Goal1.png` and `references/Preset3ReactivityGoalExample.png`; section 1.1 of the Lab Plan
owns native dimensions and hashes. Its teal/orange lattice, flowing twists, strands/particles, continuous wet ground
and clearly separated quiet/high geometric range are visual targets, not permission to optimize one still. The second
board's four-ribbon low/high comparison and explicit user maximum override the first image's count label.

`references/Mist Goal.png` is the new atmosphere/floor target: dark full-scene night fog, gentle near-ground diffusion,
local waveform light, wet foreground extending into softly obscured distance, no horizon seam, raised banks or fringe.
It replaces ALL older mist/fog mechanisms, including the separate legacy floor/distance mist. Migrate to one coherent
world atmosphere; do not retain the rejected layers underneath or as fallbacks. The earlier ground-bank-zero instruction
must not be read as permission to re-enable those banks; the new atmosphere alone supplies the target's soft ground
haze.

## Production signal ownership and calibration

Waveform selects `raw_musical_signals` through its mode descriptor. The sole existing FFT and transient bus
read fixed-reference raw levels for its musical level, passage and typed onsets, independently of Dynamic Floor.
Every other mode retains its established post-floor bus input. Changing numerical policy replaces musical bus
context and fences detached compute; same-policy settings application preserves it. Digital silence updates the
Waveform raw lanes and bus instead of retaining the previous music. PCM replay requires the current accepted
source and compute-configuration epoch, and reanalyses Waveform's musical bus as well as body bands. Bubble/EB
replay retains its documented recorded-event hybrid.

Own fixed band anchors are `(5.4, 3.1, 1.1)` at reference FFT 256, with the existing measured block-length correction
math. The passage scale maps raw held level `3.4` to the shared usual musical loudness, rounded from pooled median
`3.359` over four 60-second native PCM captures with three-second pre-roll. No song-relative level is learned. Elastic
impulses are expressed as requested normalized spring excursion: the velocity kick is scaled by the inverse analytic
unit-velocity peak for the current frequency/damping. Those controls change timing without accidentally removing the
hit's displacement. Authorable geometry remains smoothly bounded. Particle Admission selects eligible cohorts with
deterministic continuous-rate admission; admitted count and light each follow their own range once, instead of
multiplying count by the same musical strength repeatedly. Birth positions and halo strength are held world-space
records with bounded lifetime/capacity. Strand look/flicker is now operator-approved; persistent travel and repeat
pulses remain under validation.
 Event reward uses unclipped magnitude above its recent per-kind onset mean and shared acoustic/passage weighting; typed
 kick/snare/vocal
impulses have different elastic axes. Raw band routing follows the one eased passage; authorable idle motion is
independent of acoustic rewards. A ready scene survives source-epoch and idle/play changes within its runtime.

The controlled PCM audit (`tools/visualizer_replay/waveform_ribbon_signal_audit.py --mode-output`) produced
identical floor-OFF/ON raw bands, passage statistics, exact typed events and complete body/birth publication hashes
for all four captures. Passage medians at authored gain/block 256:

| Captured window | Median passage |
| --- | ---: |
| ragdoll_quiet_intro_loud_end1 | 0.617 |
| nightsolong_acousticsoft1 | 0.744 |
| human_heavy1 | 0.456 |
| anything_mixed2 | 0.677 |

All fourteen routed drivers retain headroom (no ceiling occupancy in this audit); do not classify these captures
by filename or substitute this source evidence for native musical response. The captures are only 60 seconds,
not full-song loud-section evidence. Remaining native acceptance and rejected UX are owned by Current_Plan.

## 1. Mode shape (shared 3D Framed scaffolding)

- Canonical descriptor and implementation wiring with the framed scene capability; lazy imports; only the active
  mode does per-frame work (Visualizer guardrails).
- Typed logical state and render snapshot on `VisualizerLogicalRuntime` dt and `QuickVisualizerRenderHost`
  resource ownership; generation fences; warm/reveal and inactive disposal. The ring of immutable knots (`RibbonRing`)
  is the logical history; rendering reads packets and never writes history.
- Settings: the canonical spec (`core/settings/visualizer_mode_settings.py`) owns every control; the Custom body is
  Studio-owned (`build_studio_owned_mode_ui` in `ui/tabs/media/spec_mode_builder.py`: preset row, one sentence,
  Open Waveform Studio). The former builder buckets are retired; `tests/test_visualizer_studio_parity.py` proves the
  Studio covers everything they built. Editing UX lives in the Studio (`Docs/Reference/Visualizer_Studio.md`).
- Shared framed camera (`core/settings/framed_camera.py`) with a Waveform spec. **Long-lens Perspective is the only
  projection** (Orthographic removed 5 Nov 2026). The candidate uses an 80-unit home radius, 64-104 physical dolly,
  stable 4.5-unit eye height and a 3-degree lens. Turn, tilt, Scene Scale and pan come from in-scene
  navigation as in EB (hidden sliders), with Camera Position as the scene editor.
- Every new control is authored into every preset (preset repair fill plus the completeness guard). Presets stay
  freely operator-authored.

## 2. Starting presets

The lab's named recipes become the first presets, each one scene across quiet and loud:

| Preset | Lab recipe | Look |
|---|---|---|
| 1 — Complete Scene | `complete` | Preserve cyan → blue-violet → magenta world grade and primary sheet identity; replace the rejected fog with the new unified atmosphere |
| 2 — Silk Bands | `alternate` | Preserve per-band ribbon colours (quiet blue/teal/lavender, loud magenta/orange/blue-violet), luminous silk and approved free strands |
| 3 — new operator target | new November 2 boards | Four ribbons; teal/orange lattice and twisting sweeps; high crests roughly twice quiet height, strongly richer geometric/particle response, continuous textured wet floor |

Names are suggestions for the operator to rename.

The shared preset store uses zero-based indices: displayed Preset 1/2/3 resolve stored 0/1/2. The native capture route
is `tools/waveform_studio_capture.py --clip <recording stem> --preset 1 --time <seconds> --output <new-directory>` (the
Python `tools/waveform_ribbon_capture.py` and its video flags are deleted; the hidden native Studio surface draws the
frame). It reanalyses original recorded PCM through the production worker and captures the real
logical/frame/retained-render path; audio is not shifted to conceal response latency.

### Production ownership

`core/waveform_ribbon_authoring.py` strictly admits matrix, ribbon cards and gradient nodes. Configuration is compiled
once into detached immutable inputs (`waveform_ribbon_parameters.py`); camera-only edits do not recompile body inputs.
`WaveformRibbonFrameRuntime` fences activation/source identity and consumes each typed onset serial once. Its neutral
`WaveformDynamics` integrates the travelling pulse field (see Current reaction model), depth-sway/torsion springs per
ribbon, A twist and axial speed/angle; history stays fixed at 6 Hz.
The travelling carrier's audio amplitude/twist uses the existing two-stage `Flow.shape_tau` contract; raw six-Hz
audio writes produced the rejected small dents. Whole-body elastic impulses and light/colour/accents retain their
immediate inputs. Every logical publication projects the existing body and supplies immutable bytes to the renderer. A
separate eased canonical passage moves appearance ranges independently of the editable Light routing row.

Event-owned sparks have at most 64 births per admitted event and a 160 ms minimum gap, with lifetime at most 8 s; 4096
slots cover the maximum 3200 simultaneous particles without deleting live particles. Count and appearance are authored
at birth on the actual swept rim. GPU flight uses the published scene time; render delivery cannot re-admit a birth.
Strands use bounded history slots, eased musical threshold growth and the same current body packet. Turning Sparks or
volume Mist off retires their own resources.

Matrix cells add independent bounded gains and power curves. Material, fog, floor and accent controls resolve their
quiet/peak endpoints at their actual consumer. The matrix targets name C+A deformations (bend, torsion, stretch,
axial roll, highlight packing) rather than retaining the discarded generic lab deformation grammar.

## 3. Controls by bucket

Each bucket lists its controls and the editor that shows them. "Existing" editors are already in the codebase;
"New" editors are built in this migration and shared by later modes where they fit. This is the 1 November control
design: the canonical control list is the Waveform spec in `core/settings/visualizer_mode_settings.py` (the pulse
controls sit in its Reaction bucket, elastic/attack/decay timing in the advanced Response bucket), and editing
happens in the Studio, whose instrument choice follows the design pack's control policy (audit §5 item 4) with
serialized `[low, high]` data unchanged.

**Range sliders (operator, 1 November).** Every control that can be a range is one: the existing `Range` control
(`core/settings/visualizer_mode_settings.py`, the shared range slider in `ui/widgets/visual_controls.py`), persisted
as `[low, high]`. The meaning is strict:
- **low** is the value with almost no sound (quiet music, the start of a fade-in);
- **high** is the value at the peak (the loudest passage).
- **In between:** the passage drive (§4.2) places the value; beats swing it inside the range and never past high.
- Controls marked **(R)** below are ranges; the rest are single values.
- A range never stands for anything else (for example, a random spread). Its tooltip says "quiet → peak".

The Shape Tuner's per-target quiet/loud values are these same ranges, edited on the tuner and shown in the bucket.

### Ribbons
- **Ribbon Count:** 1-4 (operator maximum). Four retained cards share the logical/body/clearance/accent paths;
  prove all four reach geometry, light, collisions, accents and reflection within the loaded cost budget. The generic
  ribbon packet allows eight; that is not this mode's authoring maximum.
- Former three-card state migrates forward by appending the canonical fourth card, preserving all original values
  and the visible count. Four-card output is canonical; no parallel legacy runtime. Presets 1/2 retain three visible
  identities; Preset 3 authors four. The extra retained path has an open incremental cost gate.
- The body needs a spatial carrier before axial roll: turning a planar Y wave into depth collapsed its visible height.
  Current candidate adds a quadrature depth carrier and stores local recorded amplitude/twist variation at admission,
  while C springs still punch the existing body immediately. Spring/body bounds leave more peak headroom; roll remains
  physical, with no angle-dependent or viewport-dependent audio gain. Recheck actual preset quiet/peak envelopes at all
  angles.
- Vertical Lift positions the world-space skewer axis after axial rotation, so rotation cannot move that axis around
  the floor. The candidate raises the resting axis to avoid a continuous flattened contact strip; troughs still deform
  smoothly onto the floor. The night medium uses broader height diffusion and thinner camera-side foreground air
  within its SAME world-density function, keeping the long viewing path readable while distant fog thickens gently.
- The operator delegates the visual route: use restrained long-lens Perspective as the primary candidate, with a farther
  physical eye and narrow field of view calibrated together. The shared edge-resize aperture contract is unchanged; the
  camera cannot excuse colour, material, fog or reaction defects. Defaults and native camera receipts own the concrete
  calibration. Production uses the scene's canonical fixed history head, not a second narrower head that exposes regular
  endpoint continuation inside the baseline view. Full-scene reference likeness and small/extreme aperture behavior
  remain open.
- Grounded camera calibration must show floor material and depth: use a stable above-floor eye, allow a near-flat
  endpoint, and tune the default downward view against the new reference. A visually rejected low, near-level default
  is not accepted merely because floor intersections and eye admission are mathematically valid.
- **Per ribbon (Ribbon Cards, New):** one card per ribbon with a live thumbnail of that ribbon.
  - band it follows (Bass, Mids, Highs, All);
  - character: height share, width share, wave rate share, phase offset, light share;
  - quiet and loud colours, as two swatch pairs (centre and edge);
  - Colour Reactivity (R): how far loud colour replaces quiet (the tuner's `tint` target, per ribbon).
- **Ribbon Count changes** fade: a removed ribbon fades out over its history and a new one fades in from the head
  (fade, never vanish); the ring keeps its capacity.
- **Sheet Look:** strand count and fineness, Strand Light (R), body fill, Rim Light (R), rim glow, glints. Sliders over
  a live close-up of one sheet (Glow Preview, New).

### Shape and Reactivity (Shape Tuner, New)
- The editor/control scope is required: the travelling pulse is primary (superseding elastic C; see Current reaction
model), with separately tunable A rolling twist and whole-body rotation. Source routing/curves and quiet→peak ranges
must reach these realized targets rather than dead head controls.
- **Matrix editor:** rows are energy sources, columns are ribbon properties; each cell has a gain and a response
  curve with draggable handles.
  - **Sources:** Bass, Mids, Highs, Loudness, Onsets, and the Head Wave (the authored oscillator that draws the waves,
    the musical history's carrier).
  - **Targets:** height, swell (local compression of neighbouring folds), width, twist, lift, spread between ribbons,
    depth sway, secondary deformation, light, sparkle, colour (tint), bass arc (one taller arc per bass passage).
  - Per target: a quiet → peak range (R) and a smoothing time with an enforced minimum.
- **Character presets inside the tuner:** e.g. Even Swell (complete scene), Dominant Peak (preset range), Silk Sweep
  (alternate).
- **Live preview:** a 3D or angled-2D ribbon driven by a synthetic sweep (bass, mids, highs, loud passage) so the user
  sees the result without music. The lab's `Shaping` dataclass prototypes ranges and source routing; it is not yet
  the complete multi-source/curve model this editor needs. Finalize that model after the bake-off.

### Stream (12 Dec)
The stream is the whole ribbon travelling across the view, as in Bubble and Extruded Bubble; pulses (Pulse Speed,
Pulse Direction) are swells running along it and are not the stream. Its own Settings bucket, Stream, holds:
- **Stream Speed** (R, `waveform_ribbon_flow_speed`, world units a second, 0.8-3.0; about 85 px a second per unit at
  4K): the quiet end is the speed with no music, the loud end the speed at the loudest passage. The floor is the
  former History Speed slider's bottom, kept until the slow-stream arc defect (below) is fixed. The top is the fastest
  stream the history ring holds (`stream_speed_ceiling`): its 255 retained knots span (255 / 6 knots a second) x
  speed world units, and the ring refuses a knot beyond its float32 position spread (128), so the plan's 6.0 (about
  8 s across a 4K screen) needs a longer ring domain or fewer retained seconds first. A follower of the
  calibrated level `power` (0-1, the real-music scale), spread over its real-music span (`STREAM_SPAN`, pooled 1 s
  p05..p98 over nine recorded songs; a follower of the raw level reached 0.77 at most), places it:
  speed = low + (high - low) x follower, and
  `WaveformDynamics` integrates `travel += speed x dt`. Equal ends are a constant stream, byte for byte the former
  music-blind History Speed; a stored scalar (every preset before 12 Dec) admits as equal ends (`Range(scalar=True)`),
  and a stored value that is not a speed at all falls back to the spec's default.
  Every reader of the speed takes the current one (the lag placement of a knot, Frozen Past's advection, the initial
  idle fill). The follower is ordinary dynamics state, so the Studio's exact replay and the worker carry it.
- **Idle at half speed** (operator, 18 Dec: "slow down the waveform ribbon idle travel speed by half for the whole
  mode"; `IDLE_STREAM` = 0.5): with no music the stream travels at half the speed it would have, and so does the head
  rate, so an idle ribbon keeps its shape, only slower. `awake` follows the presence the model is handed (audible
  loudness while the source is live, which reads 1 for any music, 0 otherwise) with the idle bead's own eases
  (`WAKE` 0.35 s, `SLEEP` 2.2 s): music starting ramps the stream to its full speed within about a second, a break
  inside a song barely slows it. Knots fall on a knot clock that runs at the same share (`_knot_clock`; the logical
  clock itself while awake), so the history keeps its world spacing and reaches as far as in music: the ring is 256
  knots, and at half the time rate the same knots per second would have covered half the distance and left half the
  view bare. A ribbon that starts in music travels as it always did (`awake` takes the presence while the history
  primes, once for the whole history; primed knots keep the quiet stream's places and phases, only their times
  stretch at idle). The head rate's limit scales with the idle share, so a knot never carries more phase than in
  music. Music is unchanged. Known limits (audit, 18 Dec): strands root only on knots younger than 42.5 s
  (`ribbon_strand_cohorts`), so for about 40 s after waking the oldest idle-laid knots take none; a knot laid off
  the 1/6 s grid (quiet passages, ramps) can, rarely (about 0.2-0.5 % a knot a rebase), round to the next identity
  at a 16 s float32 rebase and restart one strand record or re-seed one spark.
- **The same ribbon, travelling faster** (12 Dec, after the first build crowded crests where the stream was slow and
  stretched them where it was fast): a spatial feature laid into the history from a time-driven source is as long as
  speed / rate, so each one is decided.
  - The laid head wave (`phase`) advances at speed / quiet end (`head_rate`), so its crest spacing is the quiet end's
    at every speed. The carrier wavelength cap (`carrier_wavelength`) is the longest laid wavelength: the quiet end's,
    or, where the head rate's bound (next point) binds, the loud end's max(low, high / limit). The Head Wave
    routing source keeps its own time-driven phase (`source_phase`): its reactivity is not the stream's.
  - Knots stay music-timed (one music sample every 1/6 s; the renderer's age fade and admission anchor are on time),
    so a crest is sampled by fewer knots when fast. The head rate is bounded so the fastest laid card's carrier (all
    four ribbons are laid, shown or not, so a hidden card fades in clean) advances at
    most the phase a knot any constant speed already lays (`head_phase_per_knot`: Wave Rate's top, a card's top rate;
    about 7 knots a crest). At the canonical cards and Wave Rate it never binds (about 12 knots a crest at 1.6 -> 3.0);
    where a high Wave Rate, a fast card and wide ends meet, the crests stretch a little at the loud end instead.
  - The music laid on the knots (the bands' envelope) is music-timed by decision: a loud stretch covers more of the
    view while it travels faster. The depth sway is spatial already; twist, roll and the idle motion are global.
  - Equal ends: the head rate is exactly 1 in music, so they stay byte for byte the former stream there (idle
    runs at half, below).
  - A slow constant stream throws tall arcs past the top of the frame (0.8 equal ends, the former code path, reaches
    the frame's top row; 1.6 stays more than 600 px below it at 4K): a known defect of slow speeds, not of the stream.
    A quiet end at or above the default keeps the shape the default shows.
- **Stream Attack, Stream Decay** (seconds, defaults 0.5 and 3.0): the follower's rise and fall; the attack faster,
  the decay gentle, so the stream accelerates into a loud passage and coasts down after it. They act only while the
  ends differ (the spec's `enabled_when` compares to fixed values, so they stay enabled).
- **Travel Direction** (Right To Left default, Left To Right): `Flow.direction` is the history's one sign. All history
  computation stays on the history axis (head at +head_x, travelling toward -axis), so packets are identical either
  way; `WaveformScene` alone maps the axis into the world (x mirror on the history-bound view, the bursts' clip matrix,
  the frustum continuation spans and the mist volume lookup), the reduced fields (mist cloth, floor give) are built in
  world x (`uFieldSide`), and the colour grade is mirrored into history x so it stays put in the world. The Studio's
  projection applies the same sign. The logical owner publishes the direction: a change fades ribbons, sparks and
  strands out (`DIRECTION_FADE`, smoothstep), swaps while hidden, and fades back.

The Studio shows the Stream bucket's rows in its Flow group (one entry in the adapter's bucket map).

### Flow
- **Wave Rate:** the head wave's frequency (long sweeps to tight ripples).
- **Wave Swell, Height Swell, Depth Sway:** the head wave's slow variation.
- **Waveform Rotation:** enabled, quiet→peak axial angular speed, reaction strength, attack and decay.
  Speed changes integrate into continuous angle; this does not move the camera or modulate the stream's speed.

### Colour
- **World Gradient (Gradient Node Editor, New):** circular nodes, clickable and draggable, each click opening the
  colour picker (operator design). A quiet gradient and a loud gradient, blended by reactivity, up to six positions
  across both. Shown over a strip of the actual scene colours.
- **Gradient Share:** how much of each ribbon's own colour the gradient takes on the sheets, and on the mist.
- Ribbon colours live on the Ribbon Cards (above), so a look can be coloured by gradient (complete scene), by
  ribbon (alternate), or a mix of both.
- Colours are linear light internally; the pickers show display colours (lab lesson: (1, .4, .05) linear displays
  as gold).

### Glow
- **Sheet Glow (R):** the share of sheet light sent to the bloom (local glow without blooming the mist).
- **White-Hot Cores (R):** the brightest strands burn white; the rest keep their colour.
- **Bloom, Exposure:** scene-wide (also mirrored in Lens).

### Free Strands
- **Free Strands** toggle, then: Count (R), Length, Reach (R, how far they curl away), Halo (fuzzy splash), Glow
  (R), Droplets, Peel Time, total Lifetime (R) and Tip Fade Share (R). Latest target: rare strands, 3-5 seconds total,
  with most of their life spent gently fading from tip toward root; the earlier 30-second fade proposal is superseded.
- Strands grow from a rim, with root identity and all base geometry/light/finish held at birth. Latest operator policy
  supersedes endless life: configurable total EoL with a VERY gentle tip-first fade inside that lifetime. Birth
  admission follows real accents and the authored world span, selecting at most eight roots per accent with no
  camera-following population. Admission/renewal requires enough retained root history to finish the full lifetime.
  Expired cohorts submit no strand payload while retaining held metadata for smooth reactivation. A repeat at an
  occupied root preserves its birth/look and adds an approximately 20% temporary length extension plus glow/movement,
  then returns smoothly. Reactivation renews EoL and restores a partly faded strand gradually. Retriggers retain current
  fade/pulse envelope values instead of snapping them to zero. Validate gentle visible retirement and reactivation in
  direct/reflected admitted views, including wide views. Operator approved the look; persistence/pulse and wider scene
  acceptance remain explicit in the live checklist.

### Sparks
- **Sparks** toggle, then: Count (R), Size (a smallest/largest pair, not a quiet → peak range), Drift (R), Rise,
  Light (R), Lifetime, Whiteness.

### Bead
Small glass spheres that run down the ribbons (operator, 16 Dec).
- **Bead** toggle, then: Travels On (Shuffle, W1 to W4, All), Bead Direction, Size, Breathing with its Intensity,
  Clarity, Match Waveform Colour or a Bead Colour, Match Glow To Bead or a Glow Colour, Glow Intensity, Glow Reactivity,
  Speed, Speed Reactivity, Echo Count (0 to 12), Echo Spacing, Bead While Idle with its Idle Speed. Its rows show only
  while they apply (`when`).
- **Motion** (`core/waveform_ribbon_beads.py`, stepped by `WaveformDynamics` on the sole logical clock): a bead keeps a
  place on the history axis, so Travel Direction mirrors it with the ribbons. It is carried with the cloth and runs
  ahead along its ribbon's own curve by arc length, so its pace is even over steep waves and it never slips back. Echoes
  sit at equal arc lengths behind it. Past the ribbon's own history a bead rides the continuation the ribbon is drawn
  with (`core/ribbon_continuation.py::reaching`), so on a slow stream or a very wide card it still runs from edge to
  edge. A longer train shrinks more gently, so its last echo stays about a third of the
  bead. A pass starts and ends out of sight, and while idle it does not wait for the echoes nobody sees; another ribbon,
  the switch and idling fade. Echo Spacing starts at `MIN_SPACING` (1.3 diameters), the least that keeps two beads apart
  at their fullest breath at 100 % Breathing Intensity. Above 100 % that least distance grows as the fullest bead does
  (1.43 at 150 %): with the intensity, never with the breath, so the train does not pump. The slider and saved values
  stay as they are. The distance is along the ribbon: on a strongly cambered, turning sheet `standing` can bring two
  drawn beads together for a moment, at either intensity (under 0.6 % of neighbours, recorded music).
- **Bead Direction** (operator, 22 Dec: "have a centre in option?") has Pulse Direction's four ways. Both Centre ways
  send a pair on one ribbon, each with its own echoes: Centre Out from the middle, coming up as it leaves it, Centre In
  from both edges, meeting in the middle and passing through each other. A pair starts together, and the next pass waits
  for both. A bead that runs toward the head goes against the stream by as much as the other goes with it, so both keep
  one pace. Changing it fades the bead out first.
- **Idle Speed** (operator, 16 Dec: "we generally want a very different speed") is the idle bead's own speed, 0.1 to 20
  world units a second on top of the stream, and Speed is a playing bead's. The bead eases from one to the other as it
  wakes or falls asleep, so neither jumps. With Bead While Idle off there is no idle bead: one that fades out in silence
  keeps Speed until it is gone, and Idle Speed is neither read nor shown. The switch itself fades too, also in silence.
- **Speed Reactivity** goes to 3.0 (operator, 16 Dec: "increase the bead travel speed reactivity clamp by 50%"). Only
  the slider limits it. The bead runs 1 + 2.5 x reactivity x level times as fast, and the level's shares keep it under
  0.88, so loud music never pins it: at 3.0 the loudest moments run about seven times as fast. At Speed 20 and 3.0 a
  full level moves it 1.5 world units a tick: it is still in the view for about 30 ticks a pass, its echoes keep their
  distance and Shuffle passes on. It only looks a little dimmer, as a pass fades in over time.
- **It never leaves the waveform** (operator: "must not escape the waveform, generally travel the center"): `standing`
  puts it in the middle of the band its cambered sheet shows the camera and eases its size under that band, at any Size
  and breath. The floor lifts it as it lifts the ribbon.
- **Reactivity** is a function of the current level on the fixed real-music scale, with a fast attack and a slow decay
  for glow and speed. **Breathing** is Extruded Bubble's: `widgets/spotify_visualizer/large_body_breathing.py` owns the
  one follower both modes run, the Bead's at Extruded Bubble's Preset 1 values of 16 Dec (Breathing .3/.6, Sustained .6,
  Smoothing .55, Decay .8). Breathing Intensity goes to 150 % (`MOST_BREATHING`, operator 16 Dec): 100 % swings
  between 75 % and 125 % of Size, the bubbles' nominal size at 100 %, and 150 % between 62.5 % and 137.5 %. At
  100 % nine recorded songs swing between about 80 % and 117 %.
- **Look** (`rendering/gl_programs/waveform_beads.py`, native only): a sphere traced on one quad with its own depth,
  after the floor and before the ribbons, so its ribbon runs into it and out again. Its glass bends a small live picture
  of the ribbons (`ribbon_behind`, a third of the card's size), not the floor's planar reflection, whose low camera
  misses the crests. Every light on it comes from that picture: one to three small glints sit where light falls on the
  glass, never in one fixed direction (operator: "it makes the light look fake"). The glow is the shell's own light,
  brightest on the outline and gone a little way in and out ("attached to the shell/bead not escaping it"); the wet
  floor mirrors it. A bead smaller than a pixel dims by the share it covers instead of flickering, and one at the camera
  is not drawn.
- **Before it:** `b94282876` (operator: "so if beads has any problems it can be reverted or checked against its older
  version"); every Bead commit says "Waveform's Bead" in its title.
- **Evidence:** `visualizers/waveform_ribbon/bead/20261216_showcase` (a clip on recorded music, rendered by
  `tools/release_media.py`), `display/d1_run/20261216_bead_settings` (the saver and Settings on a private desktop),
  `visualizers/waveform_ribbon/20261216_bead_adjustments` (Breathing at 100 % beside 150 %, Idle Speed 1 and 8).
- **Cost** (RTX at 2.8 GHz, recorded music, 16 Dec): on costs 0.04 ms of GPU time a frame at card size and at 4K on
  Vulkan, the same for one bead as for 52; a logical tick of 1.5 ms gains 0.35 ms for one ribbon and 0.9 ms for four,
  whatever the echo count. Off draws nothing and is pixel-identical to the version before it (`b94282876`).

### Mist
- **Rejected 2 November:** the entire current shaped mist, including its band, side walls and fringe, is not an
  accepted baseline. The desired replacement is full-scene night fog displaced by the actual moving waveform, with
  reactive wake and light. Failure evidence, options and open validation are in
  [Waveform Ribbon: mist failure and replacement](Waveform_Ribbon_Mist_Failure_and_Replacement.md).
- Latest authority is `references/Mist Goal.png`; all previous fog/mist layers are superseded, including the old
  separate analytic floor/distance mist. Replacement controls and previews follow one unified atmosphere. Mist Off
  retires that atmosphere's passes/resources; old fringe/side-wall controls must be migrated away, not retained as
  debris.
- The replacement candidate uses one world medium for floor, sky, sheets, particles, strands and mirror: smooth
  height diffusion, gentle world-distance thickening behind the waveform, low-frequency drift, actual rolled/cambered
  floor-colliding cross-section clearance and local source light. The old envelope band, side walls, bake, detail march,
  fringe/crackle and independent analytic floor haze are removed. New controls: Density, Ground Diffusion,
  Displacement, Displacement Softness, Local Light, Soft Variation and Atmosphere Drift, with quiet/peak ranges.
- Fog slices use an ordered asinh depth mapping about the camera pivot (positive Perspective depth; the signed
  Orthographic slab was removed 5 Nov 2026).
  Floor samples integrated light/transmittance once to its hit; sky samples to far depth; additive actors sample
  transmittance; reflected rays use the same above-floor world medium. Off leaves no independent floor haze.
- The long lens puts the subject far from the eye: ordinary logarithmic froxels were several world units thick
  at the waveform and could miss its clearance/light. A focus-centred asinh mapping concentrates the SAME fixed
  grid around the actual body's camera depth, while integrating the complete near/far interval. Injection, surface
  sampling and detail helpers share one inverse mapping; legacy positive-depth consumers retain their old mapping.
- `waveform_atmosphere.py` and `waveform_field.py` own the packet-derived GPU field. Beyond its fixed table, evaluate
  the same retained interior spline or endpoint continuation as the drawn cloth. No camera-dependent field resampling,
  CPU readback, side closure or hidden alternate fog. Same-x cross-section distance remains an approximation around
  steep longitudinal bends; a retained moving-body wake is not yet implemented. Current status/gates remain in
  Current_Plan.

### Floor
- **Reflection Intensity (R)** (operator, 1 November): how strongly the floor mirrors the scene, quiet → peak.
- Reflection columns are workable production refinement, not a bake-off blocker. A modest reduction in reflectivity is
  an admitted compromise. Expose highlight density and localized packing, including reactive density, after the core
  geometry decision; comparisons use the same reactive accent mapping across candidates and retain body-only
  diagnostics.
- Wetness, Streak Length and Column Fade. The unified atmosphere's reflected light follows the same floor reflectivity.
- **Floor Colour/Tint and Brightness:** independently editable surface tint and brightness alongside reflection
  strength.
- Floor contact (sheets deform onto the floor) is a rule, not a control.
- **Floor Give** (opt-in, 0 = the rigid floor, drawn exactly as before): where a lower edge comes down onto the floor
  the wet floor yields in a soft dent and the ribbon dips in instead of being flattened along the plane. The
  published packet is reduced once per frame on GPU (two small compute passes,
  `rendering/gl_programs/waveform_floor_give.py`) to a bounded field: per world x and ribbon the dent depth (the
  Give share of the edge's softplus reach below floor + gap), its z centre and z radius (reach-weighted over the exact
  cambered section, so the dent follows a turning sheet continuously), blurred along x. `FLOOR_GIVE_GLSL` sums the
  Gaussian dents and soft-caps them (`Floor.give_depth`): no crease, no hole. The floor's ray marches then bisects to
  the first crossing (same coverage, the dented point's depth), its normal drives Fresnel, shading and a reflection
  bent through the dent; ribbons, strands and sparks ease their contact onto the same surface. Stateless and a smooth
  function of the cloth, so it moves as smoothly as the ribbons. Perspective only. Not consumed by the mist's cloth
  field (its plane-contact approximation is well inside its displacement softness).
- Floor material must stay readable away from core reflections. The candidate uses the existing concrete albedo and
  roughness maps with restrained neutral ambient light, without the rejected artificial dark-blue patch modulation;
  reflection OFF and atmosphere OFF must
  still reveal the foreground material. Full foreground/far coverage alone does not establish this visual requirement.

### Reaction
Waveform Ribbon's own controls, following the reactivity guide (`Docs/Guides/Visualizer_Reactivity_Authoring.md`);
the shared audio controls (input gain, block size) stay at their shared technical owners. Waveform owns no technical
noise-floor Sensitivity (it reads the raw lanes ahead of the floor); its Sensitivity is the mode control below.
- **Passage Response:** how far quiet → loud passages move every (R) control across its range (the eased passage
  drive, §4.2).
- **Beat Pulse:** how much a hit lifts height and light, and how gently it settles. About 45 ms rise / 0.65 s settle
  is an envelope starting point, not a visible-geometry timing claim; sampling, smoothness and travel are measured
  separately under the lab plan §5.1.
- **Accent Threshold:** how far an onset must stand out from the recent ones to throw sparks and strands.
- **Idle Motion:** the head wave's own drift in silence (honest idle, no fake music).
- **Sensitivity** (operator 11 Dec, lead decision 12 Dec; `waveform_ribbon_reaction_sensitivity`, 0.5-2.0, default 1.0;
  the Studio shows it in Energy Pulse): how far quiet music moves the waveform. The key is not
  `waveform_ribbon_sensitivity`: `<mode>_sensitivity` is the technical noise-floor Sensitivity's per-mode key, which the
  settings model drops for a mode that does not own it (and would collide with it if Waveform ever did). One global
  factor over the Source Matrix's own curve exponents: every cell's curve on the Bass, Mids, Highs and Loudness rows
  becomes curve / Sensitivity, clamped to the matrix's admitted curve bounds (`waveform_ribbon_authoring.CURVE_LIMITS`);
  Head Wave (authored, not music) and Onsets (events, sized at admission) keep their curves. Sources sit on 0..1, so a
  smaller exponent lifts a quiet source much more than a loud one (a source at 1 stays 1): higher Sensitivity lets soft
  passages move the ribbon, lower keeps it for loud music, and the loudest moments keep their size. It is a composition
  of the existing mapping, never a gain stage; Input Gain (technical) stays a pre-FFT gain under its own name, and the
  default 1.0 is the former mapping byte for byte. `CompiledWaveformSettings` resolves the matrix once per configuration
  (`sensitive_routing`), so the dynamics read one routing.
  - Measured (12 Dec, default Preset 3, nine recorded songs back to back without a reset; quiet / loud = the pooled
    bottom / top quarter of 1 s PCM RMS): drawn amplitude above idle, quiet 1.63 / 2.42 / 2.98 and loud 3.48 / 3.92 /
    4.02 at Sensitivity 0.5 / 1.0 / 2.0, so loud / quiet 2.14 / 1.62 / 1.35; the idle ribbon unchanged (1.22); no
    added fall latency (the height drive peaks 1.08 / 1.07 / 0.47 s after its unsmoothed target). The cost at 2.0 on
    this preset: its height drive already sits at the ceiling at 1.0, so kicks 30-60 s into a song drop from 0.021 to
    0.001 (born-swell rise). Over the nine-song chain every published frame at 1.0 hashes as the unreshaped matrix
    (1.01 and 2.0 differ). A plain gain on
    the same matrix (x0.5 / x2) scaled the idle ribbon too (0.91 / 1.71 against 1.22) and flattened peaks; the
    reaction thresholds (pulse rise floor, Power Threshold), Hit Impulse, Wave Swell and Height Swell did not behave
    as sensitivity (Height Swell and Wave Swell do not follow the music at all). Evidence:
    `.artifacts/evidence/visualizers/waveform_ribbon/sensitivity/` (metrics, envelope overlays, quiet-passage WebPs).
These sit beside the Shape Tuner, which says *what* each source moves; these say *how* the music arrives.

### Camera (advanced, shared framed camera)
- Camera Position (Existing: `SceneCameraPosition`), FOV, Auto Orbit with After, Speed and Width (21 Dec: 180 degrees
  goes all the way round), Auto-Zoom with Zoom Amount and Focus. (The Projection control was removed with Orthographic
  on 5 Nov 2026; Perspective is the only projection.)

#### Auto-Zoom (operator 11 Dec; built 12 Dec)
One Choice, **Auto-Zoom** (`waveform_ribbon_dynamic_zoom`, Off / Follow Loudness / Follow Pulse, default Off), with
**Zoom Amount** (`waveform_ribbon_zoom_amount`, 5-50 %, default 20 %, enabled for both options) and **Focus**
(`waveform_ribbon_zoom_focus`, 10-100 %, default 70 %, enabled for Follow Pulse). The options are mutually exclusive by
construction. The zoom is one logical scalar on `WaveformDynamics` (`zoom`, published on the snapshot): the lens extent
scale `physical_view(zoom=)` applies, about the authored view's centre. Follow Pulse adds a camera truck (`truck`,
published too): `physical_view(truck=)` moves the eye and its look-at point together along world x, so the pose and the
lens never change and the fog march's symmetric frustum still holds; the camera is built per frame in Python
(`waveform_camera`, the native record's own pass values), so the truck needs no native or ABI change.
`core/settings/waveform_ribbon_camera.py` owns the modes, their admission and the `AutoZoom` the capture and the
Studio pass to `advance(auto_zoom=)`.
- **Follow Loudness** is the former Dynamic Zoom, byte for byte at the default amount: a sustained-level follower of
  the passage (2.5 s up / 4 s down) places the target between 1 - Amount (soft or idle) and 1 + Amount (heavy
  sustained passages) on a smoothstep, and the zoom follows it (1.2 s out / 7 s in), so single hits never pump the
  camera.
- **Follow Pulse** frames the lit pulse inside the card's frame (`WaveformDynamics.pulse_framing`, the one owner of its
  maths). With discrete bands (Travelling Pulse, Frozen Past) it is the newest band in view (a Centre Out pair
  together), its Pulse Width core: every band is lit alike (their light saturates: in-view peak p5-p99 .61-.74 on the
  nine songs, so a field threshold spanned every band and the reach sat at the frame's edge), so the newest is the one
  arriving, and it hands over when the next enters. Otherwise (Group Wave, Whole Swell) it is where the published
  appearance field (`pulse_at`) holds about half its in-view peak (smoothstep .25-.75): the section runs between the
  outermost places that weight crosses one half, interpolated between grid cells so it moves continuously, its middle
  the field's weighted mass. The first form took the whole extent where the weight was above zero, which always held the
  window's middle (the weights fall to zero only at its ends), so Group Wave framed the centre; now its section leaves
  the middle and the truck follows it (tested on a turned camera). Whole Swell lights the whole ribbon at once: its
  section spans the view, so it narrows only by the light and keeps the frame where it is (tested). Travel Direction's
  mirror applies (world x = the published direction x the history's x). Its **reach** is the zoom at which the untrucked
  frame's edge reaches its farther end (1 at the frame's edge), its **lit** share its light over `ZOOM_LIT_LEVEL` (it
  fades with Pulse Fade). The view narrows toward it and centres on it:
  - **The frame's own geometry** (`core/waveform_ribbon_view.py`, which owns it for the dynamics and the renderer
    alike): the capture's view span carries the authored camera's projection x view (`card_span`'s (low, high, top,
    mvp)). On the scene axis, the frame zoomed to z shows `axis_window(axis_line(mvp), z)` (the axis leaves a turned
    and tilted frame through whichever plane it meets first, a side or the top/bottom; a turned perspective camera's
    window is not centred on its span). Without a camera (tests, the replay tools' bare span) it is an unturned frame
    showing the span.
  - **Zoom:** target 1 - Amount x lit x room, room = clip(1 - reach + Focus x |centre| / half, 0, 1) (centre the
    section's middle from the frame's, half the frame's half span): deeper the more room the framing leaves; never
    narrower than the narrowest window that can still hold the section while the authored frame does (a bisection on
    the frame's own windows).
  - **Truck:** the target brings the section's middle Focus of the way to the zoomed window's middle, eased into the
    room the zoom frees (a tanh toward the side it points, so it approaches the room's edge without stopping on it),
    then kept where the target window holds the section: the target framing always holds it while the authored frame
    does (tested at Turn .6 and -1 on the frame's real span). The eased camera lags it: at Pulse Speed 6 world units
    a second, Amount 20 %, Focus 70 %, the core's edge passes the trucked frame's edge by up to about half the core's
    half width on 7-9 % of the ticks it is in the authored frame, its middle never; at Amount 50 %, Focus 100 % by
    about 1.5 core half widths, the middle on 10-12 % (a recorded property of the two .45 s stages, not a bound).
  - **The bound** (`truck_room`, applied by the dynamics every tick and by `physical_view` to whatever it is given, one
    function on the same camera, so the drawn truck is the dynamics' to the last bit): everything the zoomed frame shows
    of the content's volume (`content_volume`) stays inside the authored frame. The volume is derived in one leaf,
    `core/waveform_ribbon_reach.py`, which owns every term (the dynamics and the spec's sliders import theirs from it; a
    test fails if one grows without it): the packet's soft bounds on a sheet's centre (5) and half width (3.5), Sheet
    Camber's bow (to 1 half width across, so 3.5 x sqrt 2), a Free Strand's Reach (to 4) with its sideways sway (a
    quarter more), then above the axis Vertical Lift (to 2), the floor lift (to 3) and Tilt Shift's lead (.6), below it
    Vertical Lift (to -.8) and the lead: 22.55 world units above, 16.35 below, 14.95 either side in depth. The sparks
    (thrown clear of the sheets, they fly out of any frame) and the floor with its reflection (the environment, past
    every frame edge) are not counted. The first box (11.5 each way: the centre, the half width and the floor lift)
    missed Vertical Lift, Tilt Shift's lead, the camber and the strands: its bound let the real volume show up to 154 px
    past the authored frame at 4K (Turn -1, Tilt .5, FOV 35, Amount 50 %). Each authored side/top/bottom plane is linear
    in the truck, so it holds over the volume's corners in the zoomed frame (the volume's edge lines across the frame's
    planes, the frame's edge rays across the volume's faces); the nearest content depth binds. None at a zoom of 1 or
    wider, and None with the eye inside the volume (a low camera looking along the ribbons, since the full orbit of 21
    Dec; from the front the grounded orbit keeps the eye 37 world units or more in front of it, so the eye is never a
    corner). The near and far planes are left out of the solid, which only enlarges it, so the bound stays safe: the
    near plane never cuts the volume, and the far plane only at the widest authorable frames (yaw at its 35 degree cap,
    the widest lens, a wide card, the eye flown out; corners to 1.0014 of the far depth), where the bound is a little
    tighter than needed. Further round a frame edge may run along the axis and the corners would run away, so the
    dynamics bound the camera held at 35 degrees (`heard_view`) and the truck eases away by 65. Cached on its inputs
    (zoom, camera), so the renderer's call reuses the dynamics' (Follow Pulse over Off on a turned camera: 126 to 90
    microseconds a tick, at Amount 50 % 137 to 102). Bounding on the scene axis alone (the first form) let content off
    the axis show past the authored frame: up to 101 px at 4K at Amount 50 % on an unturned camera (25 px at 20 %; the
    camera is 80 units away, the content up to 4 units nearer), and up to 4 144 px at Turn -1, Tilt .5, FOV 5. With the
    volume bound, content inside the volume shows 0 px past the authored frame (under a millionth of a pixel) over Turn
    -1 to 1, Tilt -.5 to .5, FOV 2-35, Amount 20 % and 50 %, at the solid's vertices and on a grid across it; what holds
    is that bound over that volume, so the sparks and the floor's reflection may still pass the frame edge as they
    always could. The room it costs at the default camera: 1.01 world units each way at 20 % where the axis alone gave
    1.24.
  - Two cascaded followers each (`ZOOM_PULSE_EASE`, both ways) make both speeds continuous; a handover to the next
    band glides. Nothing lit returns both home (zoom 1, truck exactly 0). Follow Pulse never widens past the authored
    framing (the zoom stays in [1 - Amount, 1]).
- **Unchanged:** the sustain follower runs in every option (as before), the pulse field, its dynamics and every other
  response are only read. While the camera is operated (`view_camera_operated`) the zoom, the truck and their stages
  hold; the held truck still meets the re-aimed frame's bound as the camera turns (continuously, as the frame turns),
  so the drawn truck stays the dynamics' and release eases on from it without a step. Switching options eases both on
  the followers, never a jump. Leaving the Waveform retires its logical state (the runtime controller clears its mode
  states on a mode change), so returning starts at zoom 1 and truck 0.
- **Migration at the spec's single admission point:** the same key admits a stored bool (True becomes Follow Loudness,
  False becomes Off; `auto_zoom_mode`, the Choice's normalizer), as Stream Speed's Range admits a stored scalar, so
  stored profiles and presets keep their look without a rewrite. The camera bucket's keys are read every tick, as the
  other camera controls are, so all three are live in Settings and the Studio; the Studio's preview orbit is not a
  camera operation (no hold).
- **The floor cache (8.W)** is on only while the zoom is exactly 1 and the truck exactly 0
  (`waveform_native_schema.project`; its key reads the eye and matrices, which the truck moves), so it stays off
  whenever the view moves. The floor's first pass keeps what it reads of the maps in a target of its own by the same key
  (`prepass_cache`, 27 Dec); neither is used under a yielding floor.
- Measured (12 Dec, default Preset 3, nine recorded songs back to back without a reset, 49 095 ticks; Amount 20 %,
  Focus 70 %): Off and Follow Loudness hash byte for byte as the former off and on (every tick's packet, sparks,
  strands, pulse field, drives, zoom; Amount 21 % and Follow Pulse differ), rerun with the truck and after the audit
  (Follow Pulse's figures below the same to three places then). Follow Pulse: zoom
  0.85-1.00 (p05 0.86, p95 0.91), never at its bound, no velocity reversal faster than 4 Hz; truck |p50| 1.57, p95
  1.91, max 2.05 world units of the 32-unit span (about 5 % of the view's width), bound held on every tick, best
  correlation with the band's centre 0.83 at 0.9 s, the band nearer the frame's centre than the authored centre on
  90 % of lit ticks. At 20 % the reframe reads but is mild (the zoom frees only (1 - zoom) x half to travel); a
  first form that let the zoom sit at its bound moved the frame 3.2 units but sat on both bounds (43 % of ticks).
  Follow Loudness for reference: 0.80-1.16, 11 % of ticks at its soft/idle bound (its design: idle narrows fully).
  Evidence: `.artifacts/evidence/visualizers/waveform_ribbon/auto_zoom/` (digests, traces, overlays, loud-passage
  WebPs and sheets; `*_truck*` are the reframing build's; `20261212_offaxis` and `20261212_audit` the audit's: the
  off-axis measurement, `offaxis.py`, and the negative controls).

#### Infinite floor and continuous world coverage

The physical eye, grounded admission, focus, editor inverse and persistence remain owned by
`core/settings/framed_camera.py` and the Waveform policy in `core/settings/waveform_ribbon_camera.py`.
The infinite opaque ground uses `FLOOR_WORLD_GLSL`: intersect the same camera's pixel line with world y=0 (a forward
hit is required), then write its projected depth. The world material/reflection coordinates do not move with
coverage. `tests/test_waveform_infinite_floor.py` protects complete coverage, actual world XZ, occlusion and the
positive Perspective actor interval.

> History (removed with Orthographic, 5 Nov 2026, operator): at nonzero yaw a fixed positive Orthographic actor slab
> clipped a continuous axial field inside the card's aperture, because view depth varies with world x (a diagnosis
> at yaw +35 degrees lost 2-5 world units per sheet). It was repaired with a camera-owned fitted raster depth slab
> (`orthographic_raster_projection`, `orthographic_depth_interval`, `tests/test_waveform_orthographic_raster.py`).
> None of that code exists now. Lesson kept: a clip boundary cannot be repaired by more history or smoother endpoint
> continuation; fit the projection to the admitted support instead.

- [ ] **Awaiting Validation:** replay recorded wide/yawed views with living particles and held strands; inspect complete
  body/accent coverage, resize stability and reflections without exposing endpoints or phase jumps.
- [ ] **Awaiting Validation:** measure actual fitting/cohort-support and whole-frame cost under game60, then obtain
  operator judgement on attractive framing. A fitted slab does not establish musical response or artistic acceptance.

### Lens (advanced)
- Exposure, Bloom (R); Focus and Aperture only once shared defocus exists for this mode.

### Technical profile
- **Quality tier:** one Low/Medium/High setting for the large-display caps (march heights, mirrored march, floor
  reflection target and reflection-term pre-pass, strand segments). Not separate sliders.

### Rules, never controls
- **Smoothing:** every history-carried control passes two smoothing stages with an enforced minimum time (features
  at least about half a wavelength long); no sharp bends, spikes or jagged plateaus.
- **Floor contact:** sheets ease onto the floor (smooth, monotone, no creases), never through it; with Floor Give
  the floor they ease onto is the yielding surface.
- **Mist clearance:** a minimum the slider cannot go below; distant haze never pure black.
- **Fade, never vanish:** anything that appears or disappears fades (count changes included).
- **Flow speed:** never driven by music.

## 4. Reactivity

Binding guide: `Docs/Guides/Visualizer_Reactivity_Authoring.md` (signal jobs §1-2, real-music scales §2A, loud
passages §3, timescales §5, anti-patterns §11, new-mode workflow §12, passage ranges §13C). Waveform Ribbon is a
flowing history plus an immediate projection (now the travelling pulse of the Current reaction model; the C-elastic
wording in §4.1-4.2 is superseded there): new detail is written at the head and travels,
while current bands, passage and typed accents deform the body already in view. Head travel must never delay
visible musical force. Light, sparks and strands also need immediate responses.

### 4.1 Waveform ribbon practice (research, 1 November)
Waveform ribbon visualisers commonly render the signal or its band energies as a flowing 3D ribbon. Bass, mids and
treble drive the geometry and colour, and hits drive bursts of light. Smoothing uses envelope followers with
separate attack and release. Sources:
- [3D Audio Visualizer, waveform as a flowing 3D ribbon (teamzlab)](https://tool.teamzlab.com/3d/audio-visualizer/)
- [How to Make a 3D Music Visualizer (Violet Recording)](https://violetrecording.com/how-to-make-a-3d-music-visualizer/)
- [Envelope detector (musicdsp)](https://www.musicdsp.org/en/latest/Analysis/97-envelope-detector.html),
  [Faust analyzers](https://faustlibraries.grame.fr/libs/analyzers)

**Selected response vocabulary; native strength and controls remain unaccepted:**
- **C elastic body with A rolling twist.** Keep the smooth flowing carrier; apply band-specific bend/torsion/depth
  and accented elastic impulses to visible geometry, plus accumulated twist and independent reactive axial roll.
  Raw bands plotted directly as head height make jagged plateaus (lab plan §4A).
- **One ribbon per band** (alternate board: bass, mid, high), each through the tuner; the complete scene's sheets
  share all bands with different characters.
- **Hits light things up immediately:** whole-ribbon light, sparks, free strands. Light needs no history, so it can
  be fast.
- **The passage sweeps the quiet → loud ranges**, slowly, never per beat.

### 4.2 Reaction vocabulary (guide §12)

| Musical moment | Waveform Ribbon response | Signal (existing authority) |
|---|---|---|
| Idle / silence | Subtle body/flow drift; no new musical sparks, strands or pulses; sparks expire smoothly; strands keep travelling with their roots | presence from `musical_weight`; an explicit idle lane, never fake energy |
| Sustained quiet passage | Ranges near their quiet handles: low waves, narrow sheets, quiet colours | one fixed-scale eased passage through authored attack/release; do not import another mode's constants |
| Sustained loud passage | Ranges near their loud handles: tall sweeps, wide sheets, loud colours, more sparkle; beat contrast kept inside the chorus | same passage drive; beats multiply inside it, never add a floor (§13C) |
| Kick / bass hit | Immediate C elastic bending/width with distinct kick impulse; A twist and history colour/light continue to flow | bounded passage-gated reward and consume-once typed onset; visible timing/attack must be judged in the recorded bake-off |
| Snare / generic onset | Light flash along the ribbons, sparks; free strands peel off on accents | typed event bus, consume once; accents = onsets above the recent mean (§13C) |
| Vocal rise / swell | Twist and depth sway grow; colour moves toward loud | mid/vocal lane, medium continuous envelope |
| Highs | Fine shimmer: glints, sparkle density | fixed-reference raw high band and local crest/light, ramped by the one passage |
| Release to calm | Ranges ease back over the passage stages; flow speed never changes | passage drive |

**History rules specific to this mode:**
- **Written at the head, never rewritten.** Normalized musical detail, tint and light are sampled when a knot is
  admitted. Current body geometry is a model-specific logical projection over that immutable history, shared by
  ribbons/accents/reflection/mist. Do not constrain the selected hybrid to head-only shape changes or a common global
  pulse. A history-carried control changing over d seconds draws a feature flow speed × d long; band-limit it
  appropriately (lab plan §4A). Projection remains pure; rendering never integrates elastic state or advances history.
- **Immediate channels** (whole-ribbon light, sparks, strands, glow) may follow the beat directly; they need no
  history.
- **Flow speed never follows the music** (gate A). DevCurve's lesson: a ±10% beat nudge on travel read as
  fast/slow/fast/slow.

### 4.3 Calibration boundaries
- **Visual admission and grammar selection: the lab.** The operator admits the current visual range with appearance
  caveats; synthetic low/high recipes alone do not establish a multi-band response. Follow the lab plan's live
  sequence, then §5.1 for the four-way comparison and
  causal timing decision. C-primary/A-twist is selected; native response strength and editor usability remain open.
- **WR-07 recorded-feature response calibration: the lab.** Replay existing recorded audio/analysis through its
  canonical authority into explicit logical time with valid pre-roll. Calibrate the selected grammar's ranges,
  smoothness and attack/settle against quiet, ordinary, hot and isolated-hit windows, including beat contrast over
  a loud bed. Trace actual signal scales and visible realization; a single quiet/loud smoke is insufficient.
- **WR-08 production calibration and reachability:** verify the same response through actual BeatEngine lanes,
  shared sensitivity, technical profile, Settings and presets. Port the accepted lab response rather than replace
  it with a second independently tuned mapping. Follow guide §12:
  - neutral to maximum synthetic cases with monotonic ordering;
  - silence, quiet song, ordinary, hot chorus and isolated hits over a loud bed;
  - the share of frames at each driver's ceiling (pinned drivers, §13B);
  - preset-to-source reachability;
  - then `tools/visualizer_live_check.py` with recorded music and `--load game60`, and installed eyes-on review.

### 4.4 Reactivity testing notes
Taken from the guide (§3, §5, §7, §8, §12, §13A-C) and the lab plan's WR-07 checks, specific to a flowing history:
- **Fixtures, not presets:** test-owned ranges and synthetic sources (neutral, weak, medium, strong, maximum) with
  monotonic ordering of each target. Never assert preset values.
- **Recorded music:** quiet song, ordinary, hot chorus, isolated kick/snare/vocal over a loud bed, from
  `logs/visualizer_recordings/*.jsonl` through the production lanes, with pre-roll so the history is warm. Measure:
  - each driver's p05/p50/p95 as a fraction of its range, and the share of frames at the top 15% (pinned drivers);
  - beat contrast inside a loud passage, not only quiet vs loud means;
  - attack and settle times of the height pulse and the light flash.
- **History-specific checks:**
  - a bass hit written at the head travels across the hall unchanged (the knot never rewrites);
  - a control that changes faster than the band-limit allows shows no lump or kink in the drawn ribbon (crops);
  - flow speed is identical across quiet, loud and silent windows.
- **Silence and state:**
  - silence → music, music → silence, pause/resume (warm and cold), short dropouts;
  - no sparks, strands or pulses in silence;
  - the idle drift is honest (no fake energy) and nothing vanishes.
- **Events:** one event authors one pulse (consume once; the latest-event snapshot never re-fires); an old
  activation's events never reach a new one.
- **Hot start:** activation into an already loud passage seeds the passage drive (no full-width first frame or
  overshoot), and a preset hot-swap does not reseed history into a jump.
- **Render rate:** identical logical history at 30, 60 and 144 fps and with irregular frame delivery. Frames read the
  latest state; they never append history or integrate.
- **Reachability:** preset → Settings → technical profile → audio lanes → mode capture, live, not only from
  pre-built features (guide §10).
- **Floor independence:** reactions hold with Dynamic Floor off (guide §13A).
- **Acceptance:** `tools/visualizer_live_check.py` with recorded music and `--load game60` (invisible saver), plus
  installed eyes-on review; automated correlation alone never closes it.

## 5. Current implementation and admission work

The retained scene is `tools/gl_reference/waveform.py:WaveformScene`; production supplies the existing Quick
frame/context, while the lab supplies explicit diagnostic time/camera. Plain scene inputs live in
`core/waveform_ribbon_scene.py`, appearance values in `core/ribbon_style.py`. No production owner imports the lab.
Retirement stays context-owned, attempts independent cleanup and retains failed handles for retry.

The single live visual rejection/acceptance checklist is `Docs/Tasks/Waveform.md` 7.1. Four-card migration, Preset 3,
the unified replacement atmosphere and grounded long-lens camera are candidates under validation. Legacy fog layers
are removed. Their existence or focused checks do not close the operator's visual, motion, UX or loaded-cost gates.

## 6. Historical camera work: evidence only

The 1 November sweep (`wr08_camera_sweep/`) used a behind-eye Orthographic near plane and shaped side walls. Those
wall/fog treatments are now rejected. A later positive actor clip interval exposed the foreground/far-floor gap at
near-level tilt; the opaque infinite world-plane path addresses that gap without reviving walls. The remaining
Orthographic actor-slab diagnosis, fitted raster contract and remaining validation are owned by the Camera section
above. Earlier promotion/parity captures do not establish the latest atmosphere, floor or musical target.

The 3 November `wr_smooth_sparse_shortlife_v8_20261103` capture replays recorded PCM at 20–26 seconds with stable
source hashes. The smoother broad carrier, sparse 3–5-second strands and larger particle population are visible, but
the operator explicitly rejects small travelling dents. Floor texture/reflection, fog and colour remain below the
references. Its GPU-only median 8.15 ms/p90 10.14 ms is scoped capture evidence, not a game60 whole-frame pass.

**Operator-selected material baseline (3 November):**
[preserved exact image](Images/Waveform_Ribbon_Material_Baseline_20261103.png),
[full source/settings/capture receipt](Images/Waveform_Ribbon_Material_Baseline_20261103.capture.json).
The supplied clipboard image is pixel-identical to `wr_preset3_material_balance_20261103/frame_0003.png`, at source
time 23 s. Source revision `51f7723d` plus the receipt's six explicit overrides reconstructs this baseline; Preset 3
now incorporates them. Keep background at least this bright and preserve the floor colour level. The operator calls
this a good direction, with remaining lumps; it does not approve full shape, musical motion, mist, floor texture or UX.

## 7. Remaining technical gates

- [ ] Prove history/continuation and persistent strand retirement across the widest admitted view and lowest flow speed.
- [ ] Cover four physical ribbons in geometry, transformed clearance, accents, light, collision and reflection.
- [ ] Prewarm one program per existing preparation opportunity; no shader burst on first playback or an enabled feature.
- [ ] Prove replacement atmosphere, strands, sparks and reflection Off paths retire their own work/resources.
- [ ] Measure whole-frame median/tails by quality tier at 1080p/1440p/4K and multiple displays, including actual
  applied settings, recorded source, CPU preparation, GPU work and uploads. The current strand preset is over budget.
- [ ] Keep all authored preset fields complete and mutable. Quiet/peak ranges remain pairs, never repurposed as random
  spreads, and all new visual editing must drive the same production renderer.
- [ ] Inspect slow motion for world anchoring, smooth density, floor detail/reflections and persistent strands. No
  screen-space fringe fibre test survives as a requirement to retain the rejected effect.

## 8. Recorded measurements and rejected mechanisms (moved from `Current_Plan.md` section 7.1, 11 Nov 2026)

Landed results of the reactivity work, kept so the plan holds only open steps. Evidence trees are under
`.artifacts/evidence/visualizers/waveform_ribbon/`.

- **Fixed-scale rework v7, lead review on whole recordings against main (6 Nov).** Crests clipped by the card's top:
  P7 Anything 66% (v4) -> 5.8% raw (main 2.9%); the residual is sparks drifting into the top rows, not crests (crest
  clipping <= main in 8 of 10 recordings). Frame sheets of P4 and P7 show main's dynamics, slightly fuller;
  music-vs-response at parity; no drift on a song replayed after 7 min; P4 roll identical. Every reaction mode (Centre
  Out, both Travelling Pulse directions, Group Wave, Whole Swell, Frozen Past's newly born swell): correlation with
  loudness/RMS/bass at or above main (+0..+.04), saturation +0..+1.9 points (Group Wave's born swell 5.1% against
  3.2%); Breathing adds +.01..+.02 correlation. Evidence `reactivity_preset7/20261107_reactivity_preset7/` (PROGRESS.md,
  `rangeaudit_*.txt`); the lead's scratch review was `tmp/waveform_review_20261106/` (gitignored).
- **Music-vs-response on main, every preset and Reaction Mode (7 Nov, after the tick cut).** chain7 (7 recordings back
  to back, continuous play), `waveform_music_response.py`, born swell for travelling/frozen modes; 16 runs (P1-7 as
  authored; P1/P4/P7 forced to Frozen Past, Whole Swell, Group Wave/Travelling Pulse). Means over songs: correlation
  with loudness/RMS/bass +.34..+.49, saturated 2.2-8.2%, dead 3.7-10.6%, spurious 2.0-4.4%, re-scale gap .11-.25
  (P1 = the v7 numbers exactly). Mid-song kicks are not muted: the median born-swell rise per kick in every later 15 s
  bin is 0.95-2.5x the first bin's. The floor lift sat at its 1.5 cap for whole loud songs (P2 song 0, P6 song 2):
  fixed by Floor first below. Evidence `followups/20261107_followups/music/` (summary.txt, kicks.txt, report_*/).
- **Floor first (7 Nov, operator: "rather it goes a bit higher when it has to than clips").** `TROUGH_LIFT_MAX` 1.5 ->
  3; `TOP_GIVE_BACK` swept .3/.6/1.0/1.5. Visible lower edge through the floor, chain7 continuous play, main -> now, at
  1282x1005: P1 21.0 -> .9%, P3 16.7 -> .3%, P4 7.8 -> .1%, P5 49.3 -> 2.2%, P6 47.6 -> .2%, P7 7.3 -> 0%, no crest
  above the top on any preset; at 640x560: P1 21.4 -> 3.9%, P3 16.4 -> 5.0%, P4 7.3 -> 1.6%, P7 2.2 -> .2%, with crests
  above the top on .2-1.1% of ticks (main 0-.1%). Rendered 640x560 frames (crest-clipped share): P1/P3/P7 0-2.5% (main
  0-.4%), P4 Anything 6.2% (main .4%), P4 Rag Doll 2.1% (.4%). P2 (Floor Give) unchanged (72% contact is its yielding
  floor). Evidence `followups/20261107_followups/` (floor/table_main_vs_final.txt, floor/sweep_640.txt,
  topclip_crest_640.txt, clipsheet_*.png, captures/). Earlier (6 Nov) residual lift-only contact on recorded continuous
  play: P1 1.3%, P3 .75%, P4 .19%, P7 .13% of music ticks (main 27/16/7/7%); a faster attack clears more but moves the
  lift harder (`TROUGH_ATTACK` .1: P1 .45%, lift acceleration p99 x1.3), so it was not adopted.
- **Preset 7 / Group Wave (5 Nov operator log `logse7a84d332e.zip`, Rag Doll).** Group Wave's set envelope built from
  the long-fade field with a peak-keeping blur sat at its soft bound over the visible span (median/max .98) and inflated
  the whole body with Pulse Strength; the adaptive gain's 30 s memory re-normalised a quieter passage to loud reach.
  Fixed (Group Wave follows the fresh field; the gain memory has since been retired with the adaptive response).
  Sustained-loud visible amplitude 6.4 -> 5.4 once the uniform inflation was gone. Whole Swell (Preset 6) sits at its
  soft bound in all music by design; de-saturating it barely changed the visible body, so it was left. The pulse-
  visibility WIP branch `worktree-agent-a470c20ffe5fe8b02` stays parked (the operator accepted the pulse as is).
  Evidence `reactivity_preset7/20261107_reactivity_preset7/`.
- **Swells reach the Preset camera (Presets 1-3).** The card's camera shows about +-16 of the scene axis at 1282x1005
  (+-5 at the canonical card); edge swells born at `PULSE_ORIGIN` 44 arrived ~2 s late at 5% strength (in-view swell
  p50 .13-.30 against Preset 4's 1.39). With the view span passed in, Travelling Pulse edge swells are born just beyond
  it and age only once seen (p50 .81-.99 at +-16; the peak visible swell after each kick is 1.7-5.6x main at every
  time in song); Preset 4 and Presets 5-7 byte-identical. An edge swell publishes half its level for Pulse Rim (rims at
  their ceiling over 43% of the view -> 0-1%; rim pixels at 255 4.3% -> 3.6% P1, 3.2% -> 2.5% P3); the floor lift reads
  the card's visible span plus 5 envelope sigmas within +-32. Evidence `visibility_tag_vs_final.txt`,
  `kicks4_table.txt`, `sheets/*_p1..3_*` in the preset7 tree.
- **Reaction modes (5 Nov).** R1/R2 elastic motion was rejected (sideways bursts from the retired axial stretch;
  standing bends). Dense music probe (ragdoll loud end): the light reads as one coherent front at the authored speed
  with no standing glow at the emitter; a packetised release was measured (emitter share .41 -> .40) and rejected as
  machinery without a visible gain. 8 s strips (`studio_20261105/modes_long/`): Frozen Past distinct (held crests stay
  raised when the passage quiets); Group Wave was indistinguishable, so a swell now arrives as a SET (envelope 3.5
  carrier wavelengths, light across the set, stronger forward lean).
- **Particles (5 Nov).** Crest-weighted, distributed births in each ribbon's colour, visible >=1 px cores with soft
  halos, gentle fade; hot passages hold ~3.4x quiet; Pulse births only fill the cohort headroom left after the
  authored Spark Count.
- **Colour, floor and mist (5 Nov vs `Preset3Goal1`).** Lattice sheets (V3); wet concrete with stable soft coloured
  reflection mass (operator prefers smeared colour to streaks); one bounded night medium with a slight local ribbon
  tint (strong Local Light can no longer wash the frame). The grey base was the far concrete level and surface
  brightness, and Reflection Colour was not the hue drift. All presets darker far surface (.2) and brightness (1.2); P3
  stronger, wider-smeared reflection masses (lit saturation .60 vs reference .59, current .54). Consecutive frames
  smooth (flicker .0068 -> .0105, from brighter moving masses, no column popping); evidence `studio_20261105/floor4/`.
  Floor collision (operator, 5 Nov): a ribbon whose lower edge nears the floor lifts as a WHOLE (shape-exact,
  two-stage eased); per-knot trough limits were rejected as boxy.
- **Unified atmosphere (5 Nov).** Replacement medium in place (old banks/fringe/floor haze removed); darker bounded
  haze with capped local tint; P3 density 0.06-0.09, P1/P2 0.055-0.075.
- **Fixed response (6 Nov, operator: "when it went suddenly quiet everything become more reactive ... Adaptive is a
  very problematic approach"; "many sustained kicks ignored").** Geometry drives are a fixed function of the real-music
  scale. Preset 4 differs from the tag only through it, Kick Accent and the floor lift.
- **Logical tick and GPU, Waveform (5 Nov).** The reaction work took the tick to 2.2-3.2 ms median offline (live ~1.4x,
  budget 2.5 ms); the along-curve surge and per-card colouring now run as rows (byte-identical packets proven per tick
  on real replays; paired -0.33 and -0.18 ms), quiet-machine median 1.32-1.35 ms on all presets. The no-twitch/pulse
  work added no tick cost against 5b69d6d8 (human_heavy advance median 2.45 ms both); the closed-form flow-rule share
  took it to 2.30 ms. A loaded fog-OFF run once rendered fog because preset activation overwrote its CLI values: it
  is a failed fog-ON run, not an A/B.
- **Studio.** Opens on the live card's world (Fill framing) with the mock's viewport toolbar, ribbon arrows and curve
  tiles; the old builder buckets are retired (Custom shows only the preset row and the Studio launcher).
