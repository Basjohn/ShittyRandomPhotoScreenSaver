# Waveform Ribbon

The reference for the Waveform Ribbon visualizer: how it reacts, what it draws, its controls and their owners, and the
rejected ways. Open work is in [Tasks/Waveform](../Tasks/Waveform.md). Pictures are judged by the [visual authority
page](Waveform_Ribbon_Visual_Authority_20261103.md). The lab that built the look is history ([lab
plan](../Historical_Work/Waveform_Ribbon_Lab_Plan.md): target measurements, motion bake-off). Preset values are the
operator's and never test values.

## Current reaction model

Operator direction: reactions feel like water waves, gentle but strong, always **with** the waveform's own shape. The
elastic body before it (standing bends, an axial stretch) read as sideways bursts and twitch and is rejected; so are
wave-equation height fields and wavelet packets, which add their own crests against the ribbon's shape. Owner:
`core/waveform_ribbon_dynamics.py` (`WaveformDynamics`, `PulseControls`, the named module constants); all state
integrates on the sole logical clock and the projection only samples it.

Decisions that stand:

- **Axial roll stays, and musical vertical response is roll-invariant:** the roll is a visible rotation of the cloth;
  Height and Bend act on the world vertical after it, so a louder passage cannot hide its own excursion.
- **The quiet-to-peak position follows a fixed, never learned musical drive** (the passage window widened, with a
  medium-time body-energy envelope).
- **Bend travels with the cloth** (spatial bend modes in history coordinates).
- **Auto-Zoom** (opt-in) is the only way music changes the lens (§ Auto-Zoom).

- **Travelling energy pulse.** Typed hits and body-energy rises inject energy at an origin set by Pulse Direction
  (Head To Tail, Tail To Head, Centre Out, Centre In: a pair from both ends that meets in the middle and passes through
  itself; `TRAVEL_WAYS`, shared with the Bead); edge origins sit just beyond the view, so a swell slides in already
  formed. Travelling Pulse's edge swells use the view the card's camera really shows (`core/waveform_ribbon_view.py`
  `card_span`, passed by the capture and the Studio as `view_span`): born `VIEW_MARGIN` envelope sigmas beyond its edge
  (never farther than `PULSE_ORIGIN`), ageing only once seen. Centre Out and the other modes ignore it. There is no
  steady baseline injection. The Bend range is presented as **Pulse Strength**.
- **Discrete pulse bands** (Travelling Pulse and Frozen Past, 7 Nov night; operator: "The pulse is a relatively small
  horizontal width and the full vertical width (except center out where it is 2x)"). A band launches on a musical onset
  while fewer than **Pulse Count** (1-3; operator: "editable 1-3 or so at once") pulses are still to come or in the
  framed view (a Centre pair is one pulse; a pulse that has left through the far edge frees its place), once the newest
  has travelled `BAND_SPACING` Pulse Widths plus its falloff at both sides; the release in between strengthens the
  newest band (capped at `BAND_STRENGTH_MAX`). Each band rises over `PULSE_RISE`, travels at Pulse Speed and fades over
  Pulse Fade (an edge band only once seen, a Centre Out pair from birth; each of the pair is a full pulse). A band is
  full over its Pulse Width core and fades out over **Pulse Falloff** at each side (smoothstep): that window is its
  light and its Frozen Past presence. Bands combine by maximum, never a sum, so overlapping bands never inflate the
  view; the swell is `soft(BAND_GEOM_GAIN x` the broad envelope`)` (.6: the measured knee, above which a Pulse Width
  band meets the flow-rule bound and only flattens its top). Every band publishes `RIM_EDGE_SHARE` of its light for
  Pulse Rim. On recorded music Travelling Pulse tracks loudness best at Pulse Count 2; Frozen Past is the same at 1-3.
  Group Wave keeps the summed travelling field (its sets), Whole Swell its one global level; neither reads Pulse Count
  or Pulse Falloff.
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
  bands as inside); Pulse Falloff softens the band edges instead. Leaving the mode blends into the live state over
  `FROZEN_BODY_RELEASE` (smoothstep, never a pop). Silence launches no band and erases nothing
  (`tests/test_waveform_reaction_modes.py`, `tests/test_waveform_pulse_count_and_falloff.py`); **Whole Swell** (one
  global level, ignores direction, width and speed); **Group Wave** (each swell arrives as a set spanning several
  carrier wavelengths, leaning toward its leading edge with a stronger surge; like Travelling Pulse, its geometry and
  surge follow the fresh field: the long-fade field pins the swell at the soft bound over the whole view). Every mode
  obeys the flow rule and the no-twitch rules.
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
  (`bar_computation.RAW_SIGNAL_INPUT_GAIN`) instead of the block peak normaliser. Evidence: `MEMORYLESS` in
  `core/waveform_ribbon_dynamics.py`, guide §2A/§13D, `Docs/Tasks/Waveform.md`. **Kick Accent** (0..1): when the bend
  drive has little headroom, or (7 Nov night, operator: "You can also twist, particle flair, strand and rotate when
  capped") a kick cannot launch its own pulse (Pulse Count full, or the newest too close) and the newest pulse sits
  above the knee of its strength, the share of a kick the ribbon cannot show goes to an eased roll-speed nudge bounded
  at `KICK_ROLL_SHARE` of the roll's own speed (unbounded, dense kicks overlapped into a ~2x spin), spark births on the
  swell, an eased twist nudge bounded the same way against the twist's own speed (`KICK_TWIST`), and a stronger lean of
  free strands toward the pulse (`KICK_STRAND_LEAN`) (`KICK_SENSE_*`, `KICK_ROLL`, `KICK_BIRTHS`). **Freeze Deflate**
  (Frozen Past, 0-120 s): over that time held cloth eases back toward the current body where no pulse reaches it; 0
  keeps the pure freeze. Light, colour and sparkle keep the fixed calibrated anchors. The whole body's size (height,
  lift, width) follows the passage, not each beat; beats belong to the pulse.
- **Kick force in continuous play.** A typed onset's force follows its own unclipped magnitude (already
  relative to the bus's adaptive flux threshold), the fixed loudness scale and the passage ramp, never this kind's
  running mean: that second adaptation zeroed 2/3 of kicks and faded a steady beat to <1% of its first kick, so songs
  looked reactive at the start and muted in the middle. Accent admission (sparks, strands) keeps the contrast.
- **Breathing.** Softness = Breathing x how far the published passage sits below
  `BREATHING_LOUD`; a soft passage releases its geometry drives faster (up to `BREATHING_REACH` of Decay, on both
  stages), so it swells and lets go within its phrases instead of holding. Loud passages keep Decay and targets.
  It is a function of the current passage only.
- **Anchored history ends.** The packet header carries the history ring's admission
  phase (`extra.w`); the drawn history ends `ANCHOR_INSET` knots inside each end at anchors fixed in the scene, and the
  C2 continuation starts from the spline's own jet there (`core/ribbon_continuation.py` mirror, ribbon/atmosphere
  shaders). Continuing from the end knot stepped the far end at every 6 Hz admission, visible at the extreme turn.
- **No twitch.** Geometry drives pass through two cascaded followers with a minimum attack (velocity-continuous);
  hit kicks to the sway/torsion springs are spread over a short window; the rim's hit glow rises and settles like the
  pulse instead of flashing with the raw hit decay; swells land with a short rise, never a one-tick pop.
- **Whole-ribbon floor lift.** When a ribbon's lower edge (its sheet hang, width × |cos twist|) would come within the
  floor clearance inside the view, that ribbon lifts as a whole, bounded, through two cascaded followers (quick up, slow
  down). Shape is never changed; per-knot trough limits were rejected as boxy. The floor is cleared with height, never
  by shrinking a reaction (operator, 6 Nov: "Better to have good reactivity than excessively avoid the floor"). **Floor
  first (operator, 7 Nov):** `TROUGH_LIFT_MAX` 3 (the lift is a pure offset, so a higher limit changes nothing but
  height); with the card's top edge supplied (`core.waveform_ribbon_view.card_span`) the top may take back at most
  `TOP_GIVE_BACK` 1.5 of the lift the floor asks for, and a lift the top lowers eases down at `TROUGH_ATTACK`. Floor
  Give keeps `FLOOR_GIVE_LIFT_MAX` 1.5 (its floor yields); Static Height holds `STATIC_HEIGHT_LIFT` 1.5. A swell-gain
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

## Targets

The operator's maximum is **four ribbons**, with full clearance and accent support. Preset 3 is built on
`references/Preset3Goal1.png` and `references/Preset3ReactivityGoalExample.png`: teal and orange lattice, flowing
twists, strands and particles, continuous wet ground, a clearly separate quiet and high range. They are visual targets,
not a still to optimise. `references/Mist Goal.png` is the atmosphere and floor target: dark full-scene night fog,
gentle near-ground diffusion, local waveform light, wet foreground fading into the distance, no horizon seam, banks or
fringe.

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
records with bounded lifetime/capacity. The strand look is the operator's approved one.

Event reward uses unclipped magnitude above its recent per-kind onset mean and shared acoustic/passage weighting; typed
kick/snare/vocal impulses have different elastic axes. Raw band routing follows the one eased passage; authorable idle
motion is independent of acoustic rewards. A ready scene survives source-epoch and idle/play changes within its runtime.

`tools/visualizer_replay/waveform_ribbon_signal_audit.py --mode-output` checks that Dynamic Floor on and off give the
same raw bands, passage statistics, events and published bodies.

## 1. Mode shape

- Canonical descriptor and implementation wiring with the framed scene capability; lazy imports; only the active
  mode does per-frame work (Visualizer guardrails).
- Typed logical state and render snapshot on `VisualizerLogicalRuntime` dt and `QuickVisualizerRenderHost`
  resource ownership; generation fences; warm/reveal and inactive disposal. The ring of immutable knots (`RibbonRing`)
  is the logical history; rendering reads packets and never writes history.
- The canonical spec (`core/settings/visualizer_mode_settings.py`) declares every control; all of them are edited in the
  [Studio](Visualizer_Studio.md), whose pages are `ui/studio/waveform_adapter.py::LAYOUT`.
- Shared framed camera (`core/settings/framed_camera.py`) with a Waveform spec. **Long-lens Perspective is the only
  projection.** The camera uses an 80-unit home radius, 64-104 physical dolly, stable 4.5-unit eye height and a 3-degree
  lens. Turn, tilt, Scene Scale and pan come from in-scene navigation as in EB (hidden sliders), with Camera Position as
  the scene editor.
- Every new control is authored into every preset (preset repair fill plus the completeness guard). Presets stay
  freely operator-authored.

## 2. Presets and captures

The presets are the operator's; the first two began as the lab's complete scene and silk bands, the third as the
four-ribbon target above. The stored preset index is zero-based. `tools/waveform_studio_capture.py --clip <recording
stem> --preset 1 --time <seconds> --output <new-directory>` reanalyses the recorded PCM through the production worker
and captures the real logical and retained-render path; audio is never shifted to hide latency.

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

The canonical control list is the Waveform spec in `core/settings/visualizer_mode_settings.py`; editing happens in the
Studio. Values are stored as written there.

**Range sliders (operator, 1 November).** Every control that can be a range is one (`[low, high]`): **low** is the value
with almost no sound, **high** the value at the loudest passage; the passage drive places it in between and beats swing
it without passing high. Controls marked **(R)** are ranges, shown as "quiet -> peak"; a range never stands for
anything else.

### Ribbons
- **Ribbon Count:** 1-4 (operator maximum). Four retained cards share the logical/body/clearance/accent paths;
  prove all four reach geometry, light, collisions, accents and reflection within the loaded cost budget. The generic
  ribbon packet allows eight; that is not this mode's authoring maximum.
- Former three-card state migrates forward by appending the canonical fourth card, preserving all original values and
  the visible count. Four-card output is canonical; no parallel legacy runtime.
- The body needs a spatial carrier before axial roll: turning a planar Y wave into depth collapsed its visible height.
  A quadrature depth carrier supplies it and local recorded amplitude/twist variation is stored at admission,
  while C springs still punch the existing body immediately. Spring/body bounds leave more peak headroom; roll remains
  physical, with no angle-dependent or viewport-dependent audio gain.
- Vertical Lift positions the world-space skewer axis after axial rotation, so rotation cannot move that axis around
  the floor. The resting axis is raised to avoid a continuous flattened contact strip; troughs still deform
  smoothly onto the floor. The night medium uses broader height diffusion and thinner camera-side foreground air
  within its SAME world-density function, keeping the long viewing path readable while distant fog thickens gently.
- The operator delegates the visual route: use restrained long-lens Perspective as the primary view, with a farther
  physical eye and narrow field of view calibrated together. The shared edge-resize aperture contract is unchanged; the
  camera cannot excuse colour, material, fog or reaction defects. Defaults and native camera receipts own the concrete
  calibration. Production uses the scene's canonical fixed history head, not a second narrower head that exposes regular
  endpoint continuation inside the baseline view.
- Grounded camera calibration must show floor material and depth: use a stable above-floor eye, allow a near-flat
  endpoint, and tune the default downward view against the new reference. A visually rejected low, near-level default
  is not accepted merely because floor intersections and eye admission are mathematically valid.
- **Per ribbon (Ribbon Cards):** one card per ribbon with a live thumbnail of that ribbon.
  - band it follows (Bass, Mids, Highs, All);
  - character: height share, width share, wave rate share, phase offset, light share;
  - quiet and loud colours, as two swatch pairs (centre and edge);
  - Colour Reactivity (R): how far loud colour replaces quiet, per ribbon.
- **Ribbon Count changes** fade: a removed ribbon fades out over its history and a new one fades in from the head
  (fade, never vanish); the ring keeps its capacity.
- **Sheet Look:** strand count and fineness, Strand Light (R), body fill, Rim Light (R), rim glow, glints.

### Shape and Reactivity (Response Editor)
- The travelling pulse is primary (see Current reaction model), with separately tunable local rolling twist and
  whole-body rotation. Source routing/curves and quiet→peak ranges reach these realized targets, never dead head
  controls.
- **Matrix editor:** rows are energy sources, columns are ribbon properties; each cell has a gain and a response curve
  (`core/waveform_ribbon_authoring.py`).
  - **Sources** (`SOURCES`): Bass, Mids, Highs, Loudness, Onsets, and the Head Wave (the authored oscillator that draws
    the waves, the musical history's carrier).
  - **Targets** (`TARGETS`): height, width, bend (Pulse Strength), torsion, twist, stretch, lift, spread between
    ribbons, depth, axial rotation, light, sparkle, colour and highlight packing. Each has a quiet → peak range (R). A
    target that no longer moves geometry keeps its data.

### Stream
The stream is the whole ribbon travelling across the view, as in Bubble and Extruded Bubble; pulses (Pulse Speed, Pulse
Direction) are swells running along it and are not the stream. Its controls:
- **Stream Speed** (R, `waveform_ribbon_flow_speed`, world units a second, 0.8-3.0; about 85 px a second per unit at
  4K): the quiet end is the speed with no music, the loud end the speed at the loudest passage. The floor stays until
  the slow-stream arc defect (below) is fixed. The top is the fastest stream the history ring holds
  (`stream_speed_ceiling`): its 255 retained knots span (255 / 6 knots a second) x speed world units, and the ring
  refuses a knot beyond its float32 position spread (128). A follower of the calibrated level `power` (0-1, the
  real-music scale), spread over its real-music span (`STREAM_SPAN`, pooled 1 s p05..p98 over nine recorded songs),
  places it: speed = low + (high - low) x follower, and `WaveformDynamics` integrates `travel += speed x dt`. Equal ends
  are a constant stream, byte for byte the former music-blind History Speed; a stored scalar (every preset before 12
  Dec) admits as equal ends (`Range(scalar=True)`), and a stored value that is not a speed at all falls back to the
  spec's default. Every reader of the speed takes the current one (the lag placement of a knot, Frozen Past's advection,
  the initial idle fill). The follower is ordinary dynamics state, so the Studio's exact replay and the worker carry it.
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
- **The same ribbon, travelling faster** (else crests crowd where the stream is slow and stretch where it is fast): a
  spatial feature laid into the history from a time-driven source is as long as speed / rate, so each one is decided.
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

### Flow
- **Wave Rate:** the head wave's frequency (long sweeps to tight ripples).
- **Wave Swell, Height Swell, Depth Sway:** the head wave's slow variation.
- **Waveform Rotation:** enabled, quiet→peak axial angular speed, reaction strength, attack and decay.
  Speed changes integrate into continuous angle; this does not move the camera or modulate the stream's speed.

### Colour
- **World Gradient (Gradient Nodes):** circular nodes, clickable and draggable, each click opening the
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
- **Free Strands** toggle, then: Count (R), Length, Reach (R, how far they curl away), Halo (fuzzy splash), Glow (R),
  Droplets, Peel Time, total Lifetime (R) and Tip Fade Share (R). Target: rare strands, 3-5 seconds total, with most of
  their life spent gently fading from tip toward root.
- Strands grow from a rim, with root identity and all base geometry/light/finish held at birth. Life is never endless: a
  configurable total EoL with a VERY gentle tip-first fade inside that lifetime. Birth admission follows real accents
  and the authored world span, selecting at most eight roots per accent with no camera-following population.
  Admission/renewal requires enough retained root history to finish the full lifetime. Expired cohorts submit no strand
  payload while retaining held metadata for smooth reactivation. A repeat at an occupied root preserves its birth/look
  and adds an approximately 20% temporary length extension plus glow/movement, then returns smoothly. Reactivation
  renews EoL and restores a partly faded strand gradually. Retriggers retain current fade/pulse envelope values instead
  of snapping them to zero. Validate gentle visible retirement and reactivation in direct/reflected admitted views,
  including wide views. The operator approved the look.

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
- **Cost:** about 0.04 ms of GPU time a frame, the same for one bead as for 52; a logical tick gains with the ribbon
  count, not with the echo count. Off draws nothing and is pixel-identical to a waveform without beads.

### Mist
- One full-scene night medium (the `Mist Goal` target); the shaped banks, side walls, fringe and separate floor and
  distance haze are rejected ([why](../Historical_Work/Waveform_Ribbon_Mist_Failure_and_Replacement.md)). Mist Off
  retires its passes and resources.
- The medium covers for floor, sky, sheets, particles, strands and mirror: smooth height diffusion, gentle
  world-distance thickening behind the waveform, low-frequency drift, actual rolled/cambered floor-colliding
  cross-section clearance and local source light. Controls: Density, Ground Diffusion, Displacement, Displacement
  Softness, Local Light, Soft Variation and Atmosphere Drift, with quiet/peak ranges.
- Fog slices use an ordered asinh depth mapping about the camera pivot (positive Perspective depth).
  Floor samples integrated light/transmittance once to its hit; sky samples to far depth; additive actors sample
  transmittance; reflected rays use the same above-floor world medium. Off leaves no independent floor haze.
- The long lens puts the subject far from the eye: ordinary logarithmic froxels were several world units thick
  at the waveform and could miss its clearance/light. A focus-centred asinh mapping concentrates the SAME fixed
  grid around the actual body's camera depth, while integrating the complete near/far interval. Injection, surface
  sampling and detail helpers share one inverse mapping; legacy positive-depth consumers retain their old mapping.
- `waveform_atmosphere.py` and `waveform_field.py` own the packet-derived GPU field. Beyond its fixed table, evaluate
  the same retained interior spline or endpoint continuation as the drawn cloth. No camera-dependent field resampling,
  CPU readback, side closure or hidden alternate fog. Same-x cross-section distance remains an approximation around
  steep longitudinal bends. A retained moving-body wake is not built.

### Floor
- **Reflectivity (R)** (`floor_reflection`; operator, 1 November): how strongly the floor mirrors the scene, quiet →
  peak.
- Wetness, Reflection Spread and Column Fade. The unified atmosphere's reflected light follows the same floor
  reflectivity.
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
- Floor material must stay readable away from core reflections. It uses the existing concrete albedo and roughness maps
  with restrained neutral ambient light, never an artificial dark-blue patch modulation; reflection OFF and atmosphere
  OFF must still reveal the foreground material. Full foreground/far coverage alone does not establish this visual
  requirement.

### Reaction
Waveform Ribbon's own controls, following the reactivity guide (`Docs/Guides/Visualizer_Reactivity_Authoring.md`); the
shared audio controls (bar count, input gain, block size) stay at their shared technical owners. Waveform owns no
technical noise-floor Sensitivity (it reads the raw lanes ahead of the floor); its Sensitivity is the mode control
below. Pulse, Breathing and Kick Accent are described in the reaction model above; Attack, Decay and Hit Impulse are the
body's timing.
- **Idle Motion:** the head wave's own drift in silence (honest idle, no fake music).
- **Sensitivity** (operator, 11 Dec; `waveform_ribbon_reaction_sensitivity`, 0.5-2.0, default 1.0;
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
  - A plain gain on the same matrix was rejected: it scales the idle ribbon too and flattens peaks. The reaction
    thresholds, Hit Impulse, Wave Swell and Height Swell do not behave as sensitivity either (Height Swell and Wave
    Swell do not follow the music at all). Where a preset's height drive already sits at its ceiling, a high Sensitivity
    makes kicks smaller.

### Camera (shared framed camera)
- Camera Position, Field of View, Look Down, Perspective and Frame Shift
  ([below](#folds-cloth-key-light-floor-water-stones-smoke-and-camera)), Auto Orbit with After, Speed and Width,
  Auto-Zoom with Zoom Amount and Focus.

#### Auto-Zoom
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
- **Follow Loudness** is a sustained-level follower of
  the passage (2.5 s up / 4 s down) places the target between 1 - Amount (soft or idle) and 1 + Amount (heavy
  sustained passages) on a smoothstep, and the zoom follows it (1.2 s out / 7 s in), so single hits never pump the
  camera.
- **Follow Pulse** frames the lit pulse inside the card's frame (`WaveformDynamics.pulse_framing`, the one owner of its
  maths). With discrete bands (Travelling Pulse, Frozen Past) it is the newest band in view (a Centre Out pair
  together), its Pulse Width core: every band is lit alike, so the newest is the one arriving, and it hands over when
  the next enters. Otherwise (Group Wave, Whole Swell) it is where the published appearance field (`pulse_at`) holds
  about half its in-view peak (smoothstep .25-.75): the section runs between the outermost places that weight crosses
  one half, interpolated between grid cells so it moves continuously, its middle the field's weighted mass, so the truck
  follows a section that leaves the middle (tested on a turned camera). Whole Swell lights the whole ribbon at once: its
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
    does (tested at Turn .6 and -1 on the frame's real span). The eased camera lags it, so at a high Amount and Focus a
    fast pulse's core can pass the trucked frame's edge for a moment.
  - **The bound** (`truck_room`, applied by the dynamics every tick and by `physical_view` to whatever it is given, one
    function on the same camera, so the drawn truck is the dynamics' to the last bit): everything the zoomed frame shows
    of the content's volume (`content_volume`) stays inside the authored frame. The volume is derived in one leaf,
    `core/waveform_ribbon_reach.py`, which owns every term (the dynamics and the spec's sliders import theirs from it; a
    test fails if one grows without it): the packet's soft bounds on a sheet's centre (5) and half width (3.5), Sheet
    Camber's bow (to 1 half width across, so 3.5 x sqrt 2), a Free Strand's Reach (to 4) with its sideways sway (a
    quarter more), then above the axis Vertical Lift (to 2), the floor lift (to 3) and Tilt Shift's lead (.6), below it
    Vertical Lift (to -.8) and the lead: 22.55 world units above, 16.35 below, 14.95 either side in depth. The sparks
    (thrown clear of the sheets, they fly out of any frame) and the floor with its reflection (the environment, past
    every frame edge) are not counted. Each authored side/top/bottom plane is linear in the truck, so it holds over the
    volume's corners in the zoomed frame (the volume's edge lines across the frame's planes, the frame's edge rays
    across the volume's faces); the nearest content depth binds. None at a zoom of 1 or wider, and None with the eye
    inside the volume (a low camera looking along the ribbons, since the full orbit of 21 Dec; from the front the
    grounded orbit keeps the eye 37 world units or more in front of it, so the eye is never a corner). The near and far
    planes are left out of the solid, which only enlarges it, so the bound stays safe: the near plane never cuts the
    volume, and the far plane only at the widest authorable frames, where the bound is a little tighter than needed.
    Further round a frame edge may run along the axis and the corners would run away, so the dynamics bound the camera
    held at 35 degrees (`heard_view`) and the truck eases away by 65. Cached on its inputs (zoom, camera), so the
    renderer's call reuses the dynamics'. The bound is on the volume, never on the scene axis alone: content off the
    axis would show past the authored frame.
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
  stored profiles and presets keep their look without a rewrite. The camera bucket's keys are read every tick, so all
  three are live in the Studio; the Studio's preview orbit is not a camera operation (no hold).
- **The floor cache (8.W)** is on only while the zoom is exactly 1 and the truck exactly 0
  (`waveform_native_schema.project`; its key reads the eye and matrices, which the truck moves), so it stays off
  whenever the view moves. The floor's first pass keeps what it reads of the maps in a target of its own by the same key
  (`prepass_cache`); neither is used under a yielding floor.

#### Infinite floor and continuous world coverage

The physical eye, grounded admission, focus, editor inverse and persistence are owned by
`core/settings/framed_camera.py` and the Waveform policy in `core/settings/waveform_ribbon_camera.py`. The infinite
opaque ground uses `FLOOR_WORLD_GLSL`: the camera's pixel line meets world y = 0 (a forward hit is required) and writes
its projected depth, so world material and reflection coordinates do not move with coverage
(`tests/test_waveform_infinite_floor.py`: coverage, world XZ, occlusion, actor depth interval). A clip boundary is
never repaired by more history or smoother continuation: fit the projection to the admitted support.

### Folds, cloth, key light, floor water, stones, smoke and camera

Candidate, not yet accepted ([Tasks/Waveform](../Tasks/Waveform.md)). Every default leaves an older preset as it was.
Keys carry the prefix `waveform_ribbon_`.

| Feature | Controls | What it does |
| --- | --- | --- |
| Cloth | `material_strand_body`, `_strand_gap`, `_strand_sheen` | Filament Body 0 is the ribbon of light every older preset has; above it the sheet is woven cloth: it hides what is behind it, takes the key light and mirrors in a wet floor. Gaps are how open the weave is; Sheen is its gleam in the Key Light, greyed without one. Quiet and loud ends like every material. |
| Threads of light | `material_lattice_light` (Cross Threads), with `material_strands` and the other Filament rows | A ribbon of light is lengthwise filaments under a fine diagonal net. Cross Threads is the net's light: 25% is what every older preset has, 0% leaves the filaments alone, which reads as silk (Rain Slick). Filaments closer than a pixel or so fuse into a sheet and dash where they slant: fewer, thinner ones keep dark between them. Cloth hides the net. |
| Folds | `gather`, `gather_open`, `_spacing`, `_turn`, `_variety`, `_lean`, `_fan`, `_sink`, `_arch` | Waists along the waveform with folds between them, travelling with it (`core/waveform_ribbon_dynamics.py::Gather`). Gather, Fold Turn, Fold Fan, Waist Sink or Fold Arch above 0 shapes them; Variety and Lean then act, Open Crossings with Gather. Smooth curves, never dents. Logical: they are part of the motion. |
| Key Light | `key_enabled`, `key_light`, `_colour`, `_turn`, `_height`, `_shadow`, `_layers`, `_softness` | One far light over the floor and the shadow the ribbons cast in it (`core/waveform_ribbon_scene.py::KeyLight`, `rendering/native/light_fit.py`; design: `Docs/Tasks/Design/N4_h_Shadows.md`). Vulkan only; off in the OpenGL renderer. The shadow is deep and sharp where the ribbon nearly touches the floor, softer and lighter with height; its edges are smooth, never blocky or smudged (operator, 22 Dec), because the light map is read as a smooth curve through its cells; Fold Shade (`_layers`) is how much each sheet behind the first darkens it: 0% one flat shade, 100% panes of glass. |
| Camera | `camera_raise` (Look Down), `camera_depth` (Perspective), `camera_shift` (Frame Shift), `auto_rotate_width` (Orbit Width) | Turn is a full circle that wraps, the eye always above the floor; far ends fade before they would show a cut. On a card wider than 16:9 a slanted view turns back towards the ribbons so they stay in frame (`wide_card_pose`); square on, nothing changes. Orbit Width is how far Auto Orbit swings to each side; at 180 it goes round and round. |
| Floor | `floor_texture` | Surface Texture: the concrete's grain and relief, 0% a smooth, even floor. |
| Puddles | `floor_puddles`, `floor_puddle_size`, `floor_puddle_edge` (Shore Roughness), `floor_ripples` | Water in fixed, seeded hollows of the floor (`rendering/gl_programs/wet_ground.py`). Puddles raises its level: 0% is the floor without any, and the other three then draw nothing. Water shows the Reflection Style whole and hides the ground's grain; damp ground is darker; dry ground stands up in stones that glint in the ribbons' colours and holds next to no reflection, so a reflected ribbon breaks at the shore. Ripples bend what the water shows, quiet to beat (the Sparkle target drives them); nothing else about the puddles moves with the music. |
| Stones | `floor_stones`, `floor_stone_size` | Loose wet rock as real geometry (`rendering/gl_programs/stones.py`, lit in `waveform_stones.py`): grit, pebbles and a few large stones, fixed and seeded, on the ground the puddles leave dry, so a shore is stones coming out of the water. 0% draws none, at no cost. Mesh shaders where the device has them; else a plain form without the grit. Vulkan only. Nothing about them moves with the music but the light they mirror. |
| Smoke | `smoke_enabled`, `_amount`, `_rise`, `_wind`, `_curl`, `_whirls`, `_place`, `_length`, `_life`, `_strands`, `_body`, `_light`, `_cooling`, `_colour` | Sheets of smoke that wicks on the ribbons let go, in the ribbons' light (`core/smoke_sheets.py`, `rendering/gl_programs/smoke_sheets.py`, `waveform_smoke.py`; design: `Docs/Tasks/Design/N6_3_Smoke.md`). Amount, Rise and Curl run from quiet to loud; a hit of a quarter of the scale or more lets a whirl go, at most one every 2 s. Its clock is the frame's (`SmokeClock`, logical) and the picture is the same at any frame rate; a still means something only with the frames before it drawn. Off it runs, stores and draws nothing. Vulkan only. |
| Reflection Style | `floor_style`, with Reflectivity, Reflection Spread, Wetness (`floor_reflection`, `_streak`, `_wetness`) | How the floor shows the ribbons themselves, light or cloth (`rendering/gl_programs/waveform_cloth_mirror.py`), always as an option (operator, 21 Dec: "is the light floor optionally reflective? Optionally, I don't intend for the showcase preset to have that."): off in Shadow Theatre. **Streaks**: their light drawn out into columns; Reflection Spread is the columns' length. **Mirror**: a crisp picture; Spread does nothing. **Soft Mirror**: the picture under a clean Gaussian, softer the higher a sheet hangs. **Light Pools**: round out-of-focus lamps, each smearing toward the viewer, over faint columns; Spread is their size, and with the music they swell in place. On a dark floor a mirror keeps hot light and lets dim light sink, and its hot light glows in the scene's bloom. Vulkan only; OpenGL draws Streaks. Off at Reflectivity 0, at no cost. Beside a mirror picture the mist and sparks reflect at a fixed share (`LIGHT_SHARE`). |

The program has two forms (`native_route.waveform_variant`): with a shadow (Key Light on, Light Strength and Shadow
above 0) or without, so a preset that casts none holds no shadow pass, target or sampler. Dragging Shadow or Light
Strength through 0 in the Studio therefore builds the other form once. Every other feature is a count in the one
program.

### Lines of light

Threads, rims, folds and free strands of every preset (operator, 23 Dec: "The rim light should be restored but the
smoothness of these ribbons maintained"; a candidate). A line many times brighter than white is white at half its light
too, so a soft edge of the usual kind still comes out as a hard step. The text is `rendering/gl_programs/ribbon.py`.

- **A thread is round in section** (`threadLight`): a Gaussian as wide as the thread and the pixel together, with the
  light a thread of its width has.
- **An edge is counted in pixels along the bow itself** (`bowOutline`, `ribbonEdges`), not from how fast the numbers
  change from pixel to pixel, which says nothing near a fold. The sheet is drawn a pixel wider on each side for the soft
  foot.
- **Each colour channel fades by its own brightness** (`lightLeft`): under white over exactly one pixel, above it from
  further out, the excess first. Faded by the brightest channel alone, a hot orange rim came out thin and deep red.
- **A rim is as wide on a slope as on the flat** (`RIM_LEAST` along the rows and the columns), a little stronger where
  its edge lies a few pixels behind a fold, and a fold is outlined however far away its edge has gone. Without these
  three the lines are smooth and lose light.
- **Free strands** (`strayRound`) reach to where their halo ends, or they stand along a rim as a row of dots.
- Judged in motion, on neighbouring frames: a dot that hops along a line shows in no still. Tests:
  `tests/test_ribbon_lines.py`.

### Lens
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
- **A thin glowing sheet** (Light, not Cloth) scales light and opacity by the way through it, 1/|N.V|, so that its light
  per length stays as it turns edge-on; a stretch under 2 px is widened to that, with the gain of face-on width over
  drawn width. A fixed grazing boost made flat neon bands, and edge-on stretches left narrow broke into dashes. Widen by
  a smooth world quantity (the sign of N.V), never by the sign of a projected length near zero: that is noise and tears
  bow-tie gaps into the folds.
- **The stream follows the level only through Stream Speed** (Stream bucket, above); Wave Rate and roll speed have
  their own rules.

## 4. Reactivity

The guide is binding: [Visualizer Reactivity Authoring](../Guides/Visualizer_Reactivity_Authoring.md) (signal jobs,
real-music scales, loud passages, timescales, anti-patterns, passage ranges). Waveform Ribbon is a flowing history plus
an immediate projection (the travelling pulse above): new detail is written at the head and travels, while current
bands, passage and typed accents move the body already in view. Head travel never delays visible musical force.

### 4.2 Reaction vocabulary (guide §12)

| Musical moment | Waveform Ribbon response | Signal (existing authority) |
|---|---|---|
| Idle / silence | Subtle body/flow drift; no new musical sparks, strands or pulses; sparks expire smoothly; strands keep travelling with their roots | presence from `musical_weight`; an explicit idle lane, never fake energy |
| Sustained quiet passage | Ranges near their quiet handles: low waves, narrow sheets, quiet colours | one fixed-scale eased passage through authored attack/release; do not import another mode's constants |
| Sustained loud passage | Ranges near their loud handles: tall sweeps, wide sheets, loud colours, more sparkle; beat contrast kept inside the chorus | same passage drive; beats multiply inside it, never add a floor (§13C) |
| Kick / bass hit | A travelling pulse from the hit; twist, colour and light keep flowing | bounded passage-gated reward and consume-once typed onset; visible timing and attack are judged on recordings |
| Snare / generic onset | Light flash along the ribbons, sparks; free strands peel off on accents | typed event bus, consume once; accents = onsets above the recent mean (§13C) |
| Vocal rise / swell | Twist and depth sway grow; colour moves toward loud | mid/vocal lane, medium continuous envelope |
| Highs | Fine shimmer: glints, sparkle density | fixed-reference raw high band and local crest/light, ramped by the one passage |
| Release to calm | Ranges ease back over the passage stages; Stream Speed coasts down | passage drive |

**History rules specific to this mode:**
- **Written at the head, never rewritten.** Normalized musical detail, tint and light are sampled when a knot is
  admitted. Current body geometry is a model-specific logical projection over that immutable history, shared by
  ribbons/accents/reflection/mist. A history-carried control changing over d seconds draws a feature flow speed × d
  long, so its smoothing is chosen from the feature it may draw (Rules, never controls). Values between knots go through
  a monotone cubic, never a line: a line leaves a corner at every knot. Projection remains pure; rendering never
  integrates elastic state or advances history.
- **Immediate channels** (whole-ribbon light, sparks, strands, glow) may follow the beat directly; they need no
  history.
- **Stream speed follows a slow follower, never the beat:** a ±10 % beat nudge on travel read as fast/slow/fast/slow.

### 4.3 What a reactivity proof of this mode adds
How to prove a mode is in [Visualizer Proofs](../Guides/Visualizer_Proofs.md); what a flowing history adds:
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
  - the stream speed moves only through its own follower.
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
- **Acceptance:** recorded music through `tools/visualizer_live_check.py` under load, and the pictures judged in
  motion by the lead.

## 5. Owners

The native core draws the mode. The frame's plan is `rendering/quick/scene3d/waveform_plan.py`, the one owner of the
arithmetic behind every pass's values; the pass values and packs are named in
`rendering/quick/visualizer/implementations/waveform_ribbon.py`, the record in
`core/visualizer_engine/waveform_native_schema.py`, the shader texts in `rendering/gl_programs/waveform_*.py`. Plain
scene inputs are in `core/waveform_ribbon_scene.py`, appearance values in `core/ribbon_style.py`.
`tools/gl_reference/waveform.py:WaveformScene` is the reference stage of the checks; the product never draws with it.

## 6. Material baseline

**Operator-selected material baseline (3 November):**
[preserved exact image](Images/Waveform_Ribbon_Material_Baseline_20261103.png),
[full source/settings/capture receipt](Images/Waveform_Ribbon_Material_Baseline_20261103.capture.json).
The supplied clipboard image is pixel-identical to `wr_preset3_material_balance_20261103/frame_0003.png`, at source
time 23 s. Source revision `51f7723d` plus the receipt's six explicit overrides reconstructs this baseline; Preset 3
now incorporates them. Keep background at least this bright and preserve the floor colour level. The operator calls
this a good direction, with remaining lumps; it does not approve full shape, musical motion, mist, floor texture or UX.

## 7. Rejected ways

- **Elastic body motion** (standing bends, an axial stretch): it read as sideways bursts and twitch.
- **Wave-equation height fields and wavelet packets:** they add their own crests against the ribbon's shape.
- **Per-knot trough limits:** boxy. A ribbon near the floor lifts as a whole.
- **A faster floor lift** (`TROUGH_ATTACK` .1): it clears a little more floor and moves the lift visibly harder.
- **Any adaptive response** (a remembered peak, a phrase mean, a per-kind running mean of kicks): a sudden quiet made
  everything more reactive, and steady kicks faded out (operator: "Adaptive is a very problematic approach").
- **A packetised pulse release:** machinery without a visible gain; the light already reads as one front.
- **Edge swells born far outside the view:** they arrive about 2 s late and at a fraction of their strength. They are
  born just beyond the visible span.
- **Group Wave from the long-fade field:** its set envelope sat at its soft bound over the whole view and inflated the
  body. Whole Swell sits at its soft bound by design; taking it off barely changed the visible body.
- **Reflection streaks as hard columns:** the operator prefers smeared colour to streaks. The floor's grey came from the
  far surface level and the surface brightness, not from Reflection Colour.
- **An A/B whose fog came from the preset:** activating a preset overwrites command-line values, so a "fog off" run may
  have fog; look before you compare.
