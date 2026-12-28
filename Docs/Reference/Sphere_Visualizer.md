# Voxel Sphere

Voxel Sphere (`sphere`) is an accepted, normally selectable mode. Its activation, presets and reset are those of every
mode; it can be removed by itself and is lazy and dormant while off. Its reaction, state, audio and voxel logic are its
own and never become shared Visualizer architecture; nor does the ordinary widgets' Edit and lifetime machinery own its
viewport.

## What must be preserved

The shape is the stepped voxel shell, never a smooth sphere. What is preserved of the reaction is its *vocabulary*:
strong, local, detached fragmentation; granular cohorts of incoming and departing blocks, owned by events, around the
place their sound struck; sustained body growth; a tracer that steps with events; continuous rotation; and the recoil of
incoming blocks with the voice. Its *numbers* are not (operator, 4 Oct): small sounds and near-silence are deliberately
calm. Work on the drawing or a cleanup may not make loud passages or big hits quieter or slower to react, nor the mode
less spatially articulate or more ambient and free-running.

Two looks are its goldens, held as frozen settings by the [golden gate](#promotion-golden-gate): **Glass Current**
(incoming blocks, translucent fill, bright independent edges) and **Voxel Bloom** (opaque neutral blocks and the
shadow). `sphere_golden.py` replays exactly those settings, also for `--write`, and never reads a curated preset:
presets are the operator's content, not a test oracle. A change of what draws the mode keeps resolved behaviour, not
only names or similar slider values.

## Musical zones (operator 2026-12-21)

The operator asked for faster reactions "in more targeted zones across its surface (instead of whole massive sections
outside of rare cases)", smooth and never pinned, with vocals always first. `sphere_zones.py` owns the zones,
`sphere_frame_runtime.py` what they do, `sphere_voxel.py`'s vertex shader how the shell joins them.

- **28 patches on the shell and four places for the voice** (`uSectionDrives[32]`, and where the voice's places stand,
  `uVoicePlaces[12]`; each place's light, `uZoneLights[32]`). The record's version is `VERSION` in
  `core/visualizer_engine/sphere_native_schema.py`.
- **A patch is a tight cluster of blocks** (`moundField`): about nine blocks stand up together, the ones around them a
  little, nothing 0.54 radii away. A full one rises 0.6 radii (three block widths) at the accepted Fragment Strength
  (3.6); beyond that the slider adds at most 11 % (`raises`), because a longer column would open. Where two meet the
  higher one leads, so there is no seam and no pile-up.
- **A hit takes one patch of its lane, a hard one in loud music a second** (`_patches_for`), on the same logical frame:
  one near the middle of the ball's face rather than at its outline (`_VIEW_SAY`), that has rested, away from what still
  stands out or was struck just before it (`_CROWD_SAY`: sounds struck together lie apart) and from the place that
  sings; the one just struck goes last. A second patch near the outline stands lower. A patch of few blocks at the lower
  outline is taken after the others (`_TAIL_SAY`). So about four places are out at a time, each told apart, and a song
  still visits most of the ball. A patch rises by how loud its own band is in the sound (`zone_bands`). No lane waits
  for or silences another.
- **A place at the outline stands lower** (`_eased_at_the_outline`), alone or not: a strong one by about a third, a weak
  one not at all, so none hangs there as a snout or a tail. It is a soft curve, not a clamp: a louder hit still stands
  higher. At the lower outline a patch of few blocks (`patch_blocks`; one whose middle lies between blocks has four or
  five) would hang as a tail: it stands lower again there, at about half of the others' height (`_NARROW_STANDS`). One
  on the ball's face has its whole height, and the voice always has.
- **Nothing stands still while it is out** (`_AGAIN_PUSH`): a patch struck again before it is home stays lit and
  answers with a small push from where it has sunk to, and goes on falling between its hits.
- **A hit also lights its cluster** (`moundField`'s third value): faces and rims in the block's own hue, as bright as
  that hue goes and never paler (where only the edges are coloured, theirs is the hue), and a soft spill on the blocks
  right beside it, so it shows face-on. It goes by the hit's strength (`LIGHT_BY_STRENGTH`) and gives way to a voice
  that opens on it. A patch lit in full takes nearly four times the light of the ball at rest (`HIT_LIGHT` over
  `REST_LIGHT`, before the tone map).
- **Every hit lights its own place, and no light strobes** (operator 2026-12-22: "Light changes need to be generally
  gentle but still reactive", then: "No need to be so paranoid about flashing, one mode was merely too excessive, we do
  need a degree of reactivity you know", and of the two versions: "Don't revert it all, balance"). Every place has a
  light beside its height (`zone_lights`, `_ease_lights`), whatever Fragment Interpolation is set to. A hit's swells in
  two equal stages of 12 ms (`_LIGHT_SWELL_S`), nearly whole after some 45 ms and never there in one frame, and dims
  over 0.28 s (`_LIGHT_DIMS_S`), so the next hit finds it low. What a hit adds is a share of what the place still lacks
  (`_light_from`), so one struck again while it glows brightens too. The voice's, white and the brightest, comes a
  little softer and holds longer (`_VOICE_LIGHT_*`): its colour is whole after some 35 ms and it breathes with the
  syllables. The voice's colour (`VOICE_SHOWN`) and the core read these lights; how high the voice's blocks stand
  (`VOICE_WHOLE`) reads its drive.
- **The tracer is three single blocks at most** (`_trigger_tracer`, `TracerBlocks` in `sphere_blocks.py`, `tracerField`;
  operator, 26 Dec). Every event queues a stretch of its
  way and speeds it up; without events it lies still. The three move on in turn, one coming up as another goes out, so
  their light stays even and none flashes. Where two come close they part outward, each in a direction of its own by
  chance (the same chances in every run). They keep off the voice's blocks, and turn back before they wander out of
  sight behind the ball.
- **Five lanes** of the analysis spectrum own them, chosen by frequency so a changed block size keeps a lane's music
  (`lane_bands`): low (below 240 Hz), mid (240-820 Hz), snap (2.7-6.2 kHz) and air, seven patches each, and vowel
  (820-2700 Hz), the voice's four places. Sizes were read at Sphere's own 512-sample block. A 128-sample block cannot
  tell the mid lane from the bass: that lane then rests and the vowel lane alone hears the singing.
- **The voice stands on three blocks** (`VoiceBlocks` in `sphere_blocks.py`; operator, 26 Dec). All three are surface
  blocks (`surface_blocks`: 126 of the 278, those no neighbour stands farther out than), side by side: the bright one
  shares a whole face with each of the other two (`leading_blocks`: 78 blocks have two such neighbours). It alone has
  the full light and the full height; its companions have half of the light or less, most of the voice's colour
  (`VOICE_SHARE_SHOWN`) and three quarters of the height or more. A block of the voice never flies: a travelling piece
  leaves it at home, and a copy that breaks off the ball carries none of the voice's colour.
- **It travels from phrase to phrase** (`open_voice_place`). A phrase opens on a surface block that faces the viewer, at
  least sixty degrees from the last phrase's; it then belongs to the ball and turns with it. The way there is walked:
  the two companions go out (0.10 s), the bright one goes over the shell one block at a time (0.06 s each, low), and the
  next two come up beside it (0.22 s). A phrase ends after 0.4 s without voice; in unbroken singing an onset moves on
  after 2.4 s, or as soon as the ball has carried the place to its edge. The last place's drive eases home meanwhile
  (`_VOICE_LEAVES_S`).
- **It rises and falls with the singing** (`_hear_voice`): the vowel lane's level and half the mid lane's while the
  vowel lane is heard, in a straight line from heard to full, up to 0.54 radii, and less in quiet music (`_SUNG_QUIET`),
  so a soft passage stays calmer than a loud one. Between syllables its height sinks and its colour stays. Its blocks
  stand alone: a patch round them gives way as the voice rises (`VOICE_QUIETS`, never at once), and hits near it are
  rare and low.
- **The voice is the ball's own colour** (`sungColour`), computed from what is seen of each block: lighter the louder it
  sings (5 to 175 %), paler, most at the edge, its hue turned at most 34 degrees towards the warm side; on a grey ball,
  which has no hue to turn, a warm white. A cool ball's white is a plain one that keeps its hue (`VOICE_COOL`), and on
  blue, straight across from the warm side, the voice is nearly that white (`VOICE_ACROSS`). Where a block of the voice
  would be too little lighter than it was (`VOICE_STANDS`: a soft voice, a bright ball), what it lacks makes it a
  bright, nearly white tint of itself. Pale is the voice's alone. A ball that shows the
  whole rainbow at once (surfaces on, a wide extent) has no hue of its own: there the voice is all but white
  (`VOICE_PALE_RAINBOW`), each face still by its own shade; over a rose, orange or gold band, where a warm white is no
  contrast, a clear and brighter white (`VOICE_CLEARER`). It comes over the phrase's first quarter of a second, as its
  light does. Its two companions take it by their share of the light. The tracers stay off it, tinted deep in the
  block's hue.
- **The ball is solid**: under each of the 278 shell blocks stand two more (`build_voxel_instances`, `aInstanceFill`,
  834 instances), near the foot of a raised column and a little over halfway up it (`FILL_STANDS`), where the two close
  a column at every height a place can have. On a calm ball only the foot is drawn: it closes the gaps between the
  blocks before it.
- **One key light** tells a block's faces apart: the face to the light, the one to the viewer and the one turned away
  are three clearly different tones of the block's colour. A block's sides are darker, the more the nearer to the ball,
  and so are the blocks inside a raised column. Polished faces (Gloss with Specular) also mirror a studio, dark below
  and bright above (tinted glass never as dark as metal), with two strips of light and a small sharp glint, every tile a
  little askew in its own way so no two glint alike; a matt finish has none of it.
- **Up at once, home over several pictures:** a patch has more than half of its height in the hit's first frame and the
  rest in the next (`_HIT_FIRST`), but rises at most 0.17 of its drive in any (`_HIT_MOST`), so a strong one is half way
  up in its second frame and up in five; the voice rises by the same step. A place loses at most 16 % in a frame
  (`_ZONE_HOME_S`), so it sinks into the ball over six to eight pictures at 24 a second.
- **Big moments** (at least four lanes at once in a loud passage, at most one in six seconds) raise two more patches of
  every lane, about half of all.
- **The body** follows the absolute loudness on one always rising curve (`_BODY_CURVE`), up within 0.15 s and down over
  0.5 s, so it is large at the crests, small in quiet passages and no beat pulse. Loudness alone moves no
  place. Never the passage intensity: it is full from loudness 10.7 on and holds the body at its ceiling for most of a
  song.
- **Never pinned:** zone drives end in a soft top (0.86) and leave it at once. The body's top is 0.609 at full Size
  Response (`body_top`, the same bound as `SPHERE_MAX_SIZE_PULSE` of the drawing) and only the very loudest music nears
  it. Expanded keeps its size and lets those peaks use the spare height.
- **Fragments** (Particle Flow, an option; operator 2026-12-22: "it no longer has any fragmentations or particles?") are
  single blocks that break off round a place, each in its own time, its own distance and its own tumble (`inCohort`,
  `particleFlow`; `FLOW_*` in `sphere_zones.py`). With Particle Outtake they leave from the patch the hit just struck,
  or from the place that sings, and shrink away over the second half of their way, fastest at the end, so none ends as a
  speck. Without it they break off their own places on a patch that rests, fly further out (`FLOW_HOMEWARD`) in the
  first part of their time (`FLOW_OUT`), and come home to them, whole all the way. A flying block is as bright as its
  face was on the ball: its sides differ (`FLOW_SHADE`), none goes dull, no neighbour darkens it, its edges are as light
  as a block's can be, and its light is strongest toward the ball (`FLOW_LIT`). A block two flights want goes with the
  one that has it farther out, so it never leaps. A leaving block smaller than half its size (`FLOW_CRUMB`) is not
  drawn: it reads as dust. **The gap:** under a homeward block the lowest fill block takes its place (`standsIn`), sinks
  into the gap and darkens as that flies off (`FLOW_HOLE`, `flies`) and stands again as it lands, so the ball misses
  what is in the air, is never open to see through, and nothing pops; no pass and no instance more. What leaves for good
  (Outtake) is a copy over a ball that stays whole, on purpose: it leaves from the patch the hit just raised, which is
  the reaction itself and must not sink, and it never lands to close a gap. Nothing in the drawing fades, so the hero
  pass has no `discard`.
- **Inside the picture:** the vertex stage eases outward travel off before the picture ends (`easedTravel`; `uRoom`, the
  way to the card's edge, or with Scene Overflow to the end of the scene target or the window, whichever is nearer) and
  lets a block coming straight at the camera travel only 0.6 radii more, so none is cut and none fills the view. Every
  block has its own share of that way, so they never line up at it. A flying block has its room on its own slanting way,
  with its corner as large as it looks that near the camera (`flightTravel`), and turns back after its own share of it
  (`FLOW_TURNS`, 0.30 to 1), the farthest one `FLOW_CLEAR` radii before the edge: with shares from 0.45 and no clearance
  the highest gathered as if under glass. Measured as for a block that rises straight from the ball's middle, a near one
  was cut at the top. `flight_travel` in `tools/visualizer_replay/sphere_zones.py` is this function's mirror on the CPU
  and changes with it; after a change to the `FLOW_*` figures or the texts bake with
  `tools/sphere_native_shaders.py --write`. Pieces may cut into each other (accepted).
- **Three lights** (operator 2026-12-22: "help show reactivity in multiple ways"), each its own part of
  the music (`musicLight`), the core from the places' lights, the glints from the drives themselves (a sparkle on single
  blocks), the rim from the body's growth:
  **Inner Glow** (`uInnerGlow`), a warm core that follows the voice and shines through the gaps while the voice's place
  glows itself; **Edge Glints** (`uEdgeGlints`), each snap and air patch flashing on the edges of 4 % of all blocks,
  scattered over the ball; **Body Light** (`uBodyLight`), a rim that grows with the body, over blocks that
  shade one another where they meet. A light at 0 leaves the picture without it, to the pixel.
- Every size is a fixed function of the music now playing; nothing is learned from the track.

`python -m tools.visualizer_replay.sphere_zones --clip PATH` measures all of this on a recording (today's production DSP
on the recording's own PCM; `--recorded-lanes` for the stored, quieter lanes). A change is compared with what stands,
over nine whole songs: half of a reaction is there 11 ms after its onset; 90 % of the onsets are answered within 22 to
33 ms; three to four places are out at a time; a song visits 69 to 86 % of the surface; no place stays near its highest
for longer than 0.06 s; and no block is cut by the picture's edge. A hit brightens its own place by 16 L* in the median,
nine tenths of it after 44 ms. The logical step costs about 0.1 ms.

Known costs, open to the operator's eye:

- Room at the outline and the small push for a place struck again cost some travel, some places and some of the surface
  visited.
- A strong hit has about a third of its height in its first frame, not half: half of any hit there (`_HIT_MOST` 0.45)
  doubles the jerk and gains nothing in the half-rise.
- A hit at the lower outline still draws a short stub when no other patch of its lane is free, and so can the voice's
  own place when the ball has carried it down.
- A voice that fades passes through a greyish tint of the ball's colour.
- Under loud bass a fixed quarter of the picture follows the voice only loosely: the voice is a small place that
  travels, and hits land beside it.
- Between two hits of a sparse passage the ball is calm: at 24 pictures a second three or four in a row can differ only
  by the settling and the voice.

## Events and cohorts

The rules below come from five incidents about silent intakes, density, velocity and corners that jumped
(`Docs/Historical_Bugs/Sphere_2026-09-10_Acoustic_Admission_And_Cohort_Motion_Investigation.md`). They rest on one
distinction: **source active ≠ live acoustic energy ≠ transient confidence ≠ particle population ≠ per-cohort speed**.

- A new cohort needs current pre-AGC energy and a qualified event, never only a playing flag or a held gate.
- Shared event confidence may saturate at 1.0 and cannot alone set the greatest speed: local onset contrast, flux
  accents and stable per-cohort launch state own travel. New events never teleport or accelerate cohorts already flying.
- **Population** (Particle Density Response) is decided after admission and never by how loud the passage is. Loud beds
  must keep strong kick and voice reactions. A qualified cohort keeps the accepted visible least share; then event
  confidence and Sphere's own granular motion evidence decide, and a full one is exceptional.
- Each voxel keeps a stable seed rank; a cohort takes the voxels around one free place of its lane, more of them the
  fuller it is, without re-ranking the shell.
- **Near-silence authors nothing:** the presence gate has a floor of current energy, so a gate still open or a latched
  typed event cannot throw a cohort. Quiet intros stay calm, and a pause's first quiet frames throw nothing.
- None of this is reached by raising shared transient thresholds or weakening loud events.

**Everything ramps** (operator, 4 Oct): how often fragments, particle cohorts and tracer steps may fire
(`_ramp_interval`), what each earns (`_ramp_reward`), the tracer's light and the spin follow the shared **passage
intensity** (`BeatEngine.get_musical_intensity`, `transient_bus.PassageIntensity`): how loud the heard passage is on a
fixed real-music scale, 0 in near-silence. Nothing is learned from the track: every learned level made Sphere overreact
after a Settings rebuild or preset swap and fade inside a sustained chorus. `python -m
tools.visualizer_replay.sphere_ramp` measures rate and size per passage band. Loud passages keep the accepted cadence
and strength.

**Two energy floors.** Fragment Energy Floor and Particle Energy Floor are Sphere's own thresholds on that intensity,
asked after an event has qualified. Each closes only its own admission: neither changes the tracer's, a packet's
amplitude, a population, a speed or a cohort in flight, and the particle floor cannot defeat the presence gate. They are
never built by changing the shared event scheduler, the pre-AGC spectrum, the drawing or another mode. Reset restores
the canonical defaults, Custom keeps the user's values, and nobody retunes authored values on the operator's behalf.

## Isolation / ownership contract

### Consumed controls and source seams

`config_applier.py` owns configure-time Sphere parameters; `sphere_capture.py` supplies immutable frame input to
`SphereFrameRuntime`, and the native record (`rendering/native/sphere_values.py`) consumes its result. The following
field suffixes use the `sphere_` prefix. This is a consumer inventory, not another settings/default catalog: canonical
defaults own values, the mode's declaration in `visualizer_mode_settings.py` owns types, ranges and consumers, and the
descriptor owns capabilities. The controls are in the Studio (`ui/studio/sphere_adapter.py`); what Settings holds of a
mode is told in the [Visualizer Reference](Visualizer_Reference.md#settings-declarations).

| Consumer | Controls that reach it | Meaningful boundary |
| --- | --- | --- |
| Logical event admission | `fragment_energy_floor`, `particle_energy_floor` | Acoustic gates after typed/event-spectrum qualification; quiet/inactive sources cannot author cohorts |
| Logical fragment/flow response | `fragment_interpolation_enabled`, `incoming_density_response_enabled`, `incoming_transient_velocity_enabled`, `particle_outtake_enabled`, `vocal_response` | Section easing and immutable cohort density, event velocity, intake/outtake direction; `vocal_response` is how high the voice's place stands, and at 0 no vocal event is heard, so none recoils |
| Logical body/tracer motion | `size_response`, `light_tracer_enabled`, `base_rotation_speed`, `rotation_speed` | Body growth, event-stepped tracer travel, continuous base rotation and musical velocity reaction |
| Voxel transform | `fragment_strength`, `particle_distance`, `particle_amount`, `perspective_strength`, `voxel_size_variation`, `fade_incoming_blocks` | The same hero/shadow vertex transform; bounded section displacement, travel/population, projection, cube size, and Particle Flow on or off (`fade_incoming_blocks`) |
| Surface material | `fill_color`, `edge_color`, `tracer_color`, `edge_weight`, `gloss`, `specular`, `light_direction`, `cel_shading`, `depth_shading_enabled`, `depth_shading_strength` | Literal independent RGBA, face lighting, edge thresholds, tracer colour, cel quantization and rear-depth luminance; of the music only the voice's places recolour blocks |
| Music lights | `inner_glow`, `edge_glints`, `body_light` | Light added by the voice, the highs and the loudness, from the zone drives and the body's growth; each 0 leaves the material alone |
| Rainbow | `taste_the_rainbow_enabled`, `taste_the_rainbow_surfaces`, `taste_the_rainbow_edges`, `taste_the_rainbow_speed`, `taste_the_rainbow_extent` | Independent surface/edge switches, phase speed and spatial hue extent |
| Shared source analysis | `bar_count`, `audio_block_size`, `adaptive_sensitivity`, `sensitivity`, `dynamic_floor`, `manual_floor`, `input_gain`, `transient_clamp`, `analysis_notch_positions` | Analysis band count, PCM block size, FFT sensitivity/floor/gain, transient clamp and exact two selected frequency splits |
| Projected shadow | `shadow_enabled`, `shadow_opacity`, `shadow_softness`, `shadow_distance`, `shadow_size` | Actual voxel silhouette, optionally one expanded feather layer; disabled/zero-opacity does not issue a shadow draw |
| Presentation resources | `allow_overflow`, `mirror`, shared `scene3d_detail` and displayed `backdrop` | Stable authored reach, tier multisampling/reflection admission and window-owned wallpaper copy; no music-driven target resize |
| Finish bundle (authoring only) | `finish` | The selection writes Gloss and Specular; the drawing consumes those two axes, not a separate material selector |

Source input is generation/activation-fenced current playback. The immutable pre-shape/pre-AGC spectrum, read as five
lanes, supplies every zone's onsets and the singing; the musical level supplies the body and the
near-silence rule, the passage intensity how often and how much the rest may fire; live pre-AGC energy gates the
incoming blocks, and the support-aware bands supply only rotation and tracer articulation; the existing typed event
scheduler supplies kick/snare/vocal/onset packets. No Sphere FFT, source manager or audio clock exists.
`get_technical_profile_mode("sphere")` selects Sphere's own profile. Descriptor metadata selects only its eight consumed
technical fields; the complete shared-worker API resolves unused output knobs from canonical engine defaults, never
mutable Spectrum settings. The selected notch record owns only the first and penultimate interior fractions consumed by
the worker, with no unused Spectrum shaper nodes. Spectrum shape/ghost presentation controls are not Sphere controls.
The audio-contract tests and the frozen golden protect the vocabulary of events and response.

### Shared frame upload and retirement

Hero and shadow programs declare the same `SphereFrameBlock` through `Scene3DBlockLayout`. Its fixed-size section and
cohort arrays use standard std140 strides; it includes the zone drives, the voice's places and the voice's and the
tracer's blocks. Shadow layer overrides and outtake pass selection are separate copies, so every draw keeps its own
projection/pass values. The native core owns the block, the mesh, the scene target and the wallpaper's copy, allocates
them at the prepared reveal or first draw and retires them with the mode. Shader arithmetic, mesh/instance identity,
draw order and reaction state stay Sphere-owned.

- The descriptor stays independently enabled and disabled, with lazy capture, frame runtime and native program. Heavy
  resources stay dormant while disabled and retire through the existing render-context lifecycle.
- Canonical persisted state remains in the existing `sphere_*` namespace. Do not invent a private Settings
  manager/default store, and do not promote Sphere into shared setting families merely for tidiness.
- Sphere declares its consumed technical subset and its private Taste the Rainbow controls. Shared bar appearance and
  the older generic Rainbow family remain absent; its literal fill/edge/tracer RGBA and richer field stay Sphere-owned.
- Visualizer schema v10 seeds missing owned analysis fields once from the former **RAW** Spectrum profile, including the
  selected mirrored/linear notch fractions, before default filling. An active Spectrum preset never supplies this
  bridge. Explicit Sphere fields survive, subsequent Spectrum edits cannot alter them, and Custom snapshots normalize
  through the same canonical model.
- Legacy mode-local Custom snapshots seed missing analysis from the same persisted RAW source section, preserving
  explicit cached fields. SST normalization passes the complete incoming RAW source to that same cache authority before
  processing sections, so nested/flat payloads and cache-first order retain exact historical analysis values.
- Existing BeatEngine spectrum/live-pre-AGC/musical-level (`get_musical_level`) seams remain read-only consumers of
  already-authored analysis. No second FFT, worker, timer, poller or private cadence is allowed.
- What may be shared is low-level GPU, resource, material, post and compute infrastructure, and the host seam
  (descriptor-driven Settings, runtime, renderer and capture, independent enable, a private persisted prefix). Sphere's
  parameters, audio and voxel logic, capability memberships and shader semantics stay private, and shared runtimes and
  analysis gain no Sphere-specific behaviour. Sharing more of its behaviour needs the operator's approval and a
  test-owned preservation gate.

## Rules of its controls

- Dependent controls keep their stored values while their master is off. Recommended marks are only marks on a slider,
  not defaults, and alter no saved or runtime value.
- Finish persists only what was chosen and writes Gloss and Specular; it creates no renderer attribute.
- Fill, edge and tracer opacity are the alpha of each RGBA; there is no competing opacity setting.
- The configuration freezes one logical bundle at configure time. An invalid number, colour or enum in trusted runtime
  values is an explicit error; the model's entry keeps its own normalization and repair.
- Each curated look holds the whole consumed analysis record and Rainbow speed and extent.
- **Base Rotation** is the sole continuous rotation at idle; **Velocity Reaction** adds the music's. **Particle Amount**
  multiplies the population after admission, 1 being the accepted one. Vocal Response and Size Response end where their
  effect does.
- Retired keys are stripped at load (`core/settings/visualizer_retired_modes.py`). Schema v8 migrates the old pair of
  Deformation and bump reactivity: their product becomes **Fragment Strength**, the old Deformation **Particle
  Distance**. Rainbow Ghosting is retired too.
- **Taste The Rainbow** is Sphere's own (Surfaces and Edges): its keys are not `sphere_rainbow_*` and do not opt the
  descriptor into the shared Rainbow family. The shader moves one partial-spectrum field across the blocks in the
  existing draw and keeps the authored Fill and Edge alpha.
- **Perspective Strength** is one-sided: 1 is exactly the accepted projection, less only flattens toward orthographic,
  and it never goes beyond.
- **Edge Weight** at 1 is exactly the accepted face-edge thresholds (0.72 to 0.90).
- **Depth Shading** darkens the rear hemisphere a little from the depth of the blocks already transformed. It samples no
  neighbour, adds no occlusion, reflection or shadow pass and never alters hue, alpha, geometry or audio.
- **The drop shadow is a projected voxel silhouette**, not a circle and not light between voxels. Shadow and hero
  compile the same vertex shader and consume the same rotation, fragmentation, size pulse, tracer turns, perspective and
  cohort transforms; the shadow's fragment gives flat inherited colour only. Softness may add one expanded instanced
  feather layer; off or at zero opacity there is no second shadow clear or draw. It becomes shared 3D shadow
  infrastructure only when another concrete consumer proves the same contract.

## Promotion golden gate

`tools/visualizer_replay/sphere_golden.py` and `tests/test_sphere_promotion_golden.py`, over the test-owned reference
`tests/goldens/visualizer_replay/sphere_promotion.json`. Every case's resolved Sphere settings (Glass Current, Voxel
Bloom, Voxel Bloom with Particle Outtake, with the hidden technical profile) are frozen in the reference and replayed
unchanged, also by `--write`; a missing case fails and never reads a curated preset.

- **Behaviour:** one deterministic clip (silence, kicks and snares, a flat low passage after them, vocals, a sustained
  loud bed, a big hit, a quiet outro, silence) through the production capture; every authored `SphereFrame` field of
  every frame. Only behaviour frames can fail the comparison; settings and profile are informational.
- **Pictures:** the visual cases test visibility, musical state changes and Mirror Cubes' observable effect, not
  equality to stored PNGs. `--visual` writes before and after sheets for the eye into the evidence
  area `visualizers/sphere` (`golden_review`).
- The golden is a **reference, not a lock**: a reaction change is allowed when it is measured against it, intended, and
  the reference is recorded again. It is refused if event ownership, the response vocabulary, voxel or cohort identity
  or source freshness are lost, if loud passages or big hits react less strongly, if the stepped-voxel identity or a
  preset's intent is lost, or if any other mode changes in reactivity, latency, fidelity, cadence, lifecycle, cost or
  dormancy. Better antialiasing, light, depth or shadow is welcome when the music's response stays.
- Extend the existing deterministic replay; do not build a Sphere-only one.

**Mirror Cubes** (`sphere_mirror`, 0..1, presentation-owned like Extruded's Mirror Faces; operator, 4 Oct):
the cube faces (never the edge lines or the tracer) become polished mirrors of the displayed wallpaper (the owner's
small copy, on 3D Detail tiers with reflections), each face by its own rotated normal toward a near virtual eye, so the
picture slides across them as the shell turns; as sharp as the greater of Gloss and Mirror Cubes, highlights on top,
faintly tinted by the fill. Mixed in display space after Sphere's tone map. A new wallpaper crossfades in the
reflections with the transition that brings it (2 s without one), never a one-frame switch.

## Camera and the drag's momentum

The mode's shared Scene3D view (turn and tilt) comes from the presentation's pose, not from the shell's continuous spin.
A held-left (or Alt+left) drag steps that view directly. Release samples the last admitted drag velocity, adds one
finite cubic ease-out tail on the **existing** logical capture clock, and writes the final camera pose once to the
canonical mode-owned view-settings authority. A new drag, held-key motion or preset rebase cancels the stale tail
without a snapback or extra resource owner. Accepted by the operator; reopen only on a concrete drag or momentum
regression (`tests/test_visualizer_view_orbit.py`).
