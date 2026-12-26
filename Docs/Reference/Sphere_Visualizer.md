# Voxel Sphere — standard-mode preservation and shared-Scene3D contract

Status: **STANDARD VISUALIZER — MODE-OWNED.** Sphere is normally selectable in Settings and Guided Setup, uses canonical
per-mode activation/preset/reset semantics, and remains independently removable, lazy and dormant when inactive.
Standard product admission does **not** promote Sphere reaction/state semantics into shared Visualizer architecture.

## Current golden

Sphere is a standard Visualizer mode whose enablement comes from canonical `mode_activation`; its accepted look and
response are preservation inputs, not permission to collapse its behavior into the shared carded-mode implementation.
Ordinary-widget semantic Edit/lifetime machinery is not part of Sphere's viewport ownership.

The accepted representation is the stepped voxel shell, not the retired smooth icosphere. The musical *vocabulary* is
the preservation target: strong/local detached fragmentation, granular event-owned intake/outtake cohorts around the
zone their sound struck, sustained body growth, event-stepped tracer travel, continuous rotation and the vocal-linked
intake recoil. Its reaction *numbers* are not (operator 2026-10-04): the S19 ramp retune makes small sounds
and near-silence deliberately calmer. Presentation or cleanup work may not make loud passages or big hits quieter or
slower to react, nor the mode less spatially articulate or more ambient/free-running.

Two original Sphere goldens remain (two additional Rainbow variants are separately curated):

| Preset | Name | Golden role |
| --- | --- | --- |
| 5 | **Glass Current** | Former Preset 5 / Transparent React snapshot (Preset 1 until 2026-10-04, when Mirror Ball took slot 1). Intake (`Particle Outtake` off), translucent fill and bright independent edges preserved. |
| 2 | **Voxel Bloom** | Former Preset 6 / Reactive Voxel snapshot. Opaque neutral presentation and Sphere shadow enabled. |

The historical reference contains test-owned frozen settings. `sphere_golden.py` always replays those same settings,
including for `--write`, and never seeds from curated slots. The curated files are operator-authored content, not a test
oracle. The active substrate promotion must preserve resolved behaviour, not merely names or superficially similar
slider values.

## Musical zones (operator 2026-12-21)

The operator asked for faster reactions "in more targeted zones across its surface (instead of whole massive sections
outside of rare cases)", smooth and never pinned, with vocals always first. `sphere_zones.py` owns the zones,
`sphere_frame_runtime.py` what they do, `sphere_voxel.py`'s vertex shader how the shell joins them.

- **28 patches on the shell and four places for the voice** replace the eight octants (`uSectionDrives[32]`, and where
  the voice's places stand, `uVoicePlaces[12]`; each place's light, `uZoneLights[32]`; record schema version 5).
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
  that opens on it. A patch lit in full is three times as bright as the ball at rest (`HIT_LIGHT`, `REST_LIGHT`).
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
  asked for by the operator on 26 Dec, before that it was one patch of six to nine). Every event queues a stretch of its
  way and speeds it up; without events it lies still. The three move on in turn, one coming up as another goes out, so
  their light stays even and none flashes. Where two come close they part outward, each in a direction of its own by
  chance (the same chances in every run). They keep off the voice's blocks, and turn back before they wander out of
  sight behind the ball.
- **Five lanes** of the analysis spectrum own them, chosen by frequency so a changed block size keeps a lane's music
  (`lane_bands`): low (below 240 Hz), mid (240-820 Hz), snap (2.7-6.2 kHz) and air, seven patches each, and vowel
  (820-2700 Hz), the voice's four places. Sizes were read at Sphere's own 512-sample block. A 128-sample block cannot
  tell the mid lane from the bass: that lane then rests and the vowel lane alone hears the singing.
- **The voice stands on three blocks** (`VoiceBlocks` in `sphere_blocks.py`; asked for by the operator on 26 Dec, before
  that it was a hill of six to nine). All three are surface blocks (`surface_blocks`: 126 of the 278, those no neighbour
  stands farther out than), side by side: the bright one shares a whole face with each of the other two
  (`leading_blocks`: 78 blocks have two such neighbours). It alone has the full light and the full height; its
  companions have half of the light or less, most of the voice's colour (`VOICE_SHARE_SHOWN`) and three quarters of the
  height or more. A block of the voice never flies: a travelling piece leaves it at home, and a copy that breaks off the
  ball carries none of the voice's colour.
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
  place. The passage intensity it used before is full from loudness ~10.7 and held the body at its ceiling for
  70-96 % of eight of the nine recordings.
- **Never pinned:** zone drives end in a soft top (0.86) and leave it at once. The body's top is 1.45 times the old one
  (0.609 at full Size Response, `body_top`, the same bound as the renderer's `SPHERE_MAX_SIZE_PULSE`) and only the very
  loudest music nears it. Expanded keeps its size and lets those peaks use the spare height.
- **Fragments** (Particle Flow, an option; operator 2026-12-22: "it no longer has any fragmentations or particles?") are
  single blocks that break off round a place, each in its own time, its own distance and its own tumble (`inCohort`,
  `particleFlow`; `FLOW_*` in `sphere_zones.py`). With Particle Outtake they leave from the patch the hit just struck,
  or from the place that sings, and shrink away over the second half of their way, fastest at the end, so none ends as a
  speck. Without it they break off their own places on a patch that rests, fly further out (`FLOW_HOMEWARD`) in the
  first part of their time (`FLOW_OUT`), and come home to them, whole all the way. A flying block is as bright as its
  face was on the ball: its sides differ (`FLOW_SHADE`), none goes dull, no neighbour darkens it, its edges are as light
  as a block's can be, and its light is strongest toward the ball (`FLOW_LIT`). (Until 23 Dec they began far out at half
  their size and stood clear of the ball from their first frame.) A block two flights want goes with the one that has it
  farther out, so it never leaps. A leaving block smaller than half its size (`FLOW_CRUMB`) is not drawn: it read as
  dust. **The gap** (23 Dec): under a homeward block the lowest fill block takes its place (`standsIn`), sinks into the
  gap and darkens as that flies off (`FLOW_HOLE`, `flies`) and stands again as it lands, so the ball misses what is in
  the air, is never open to see through, and nothing pops; no pass and no instance more. What leaves for good (Outtake)
  is a copy over a ball that stays whole, on purpose: it leaves from the patch the hit just raised, which is the
  reaction itself and must not sink, and it never lands to close a gap. A gap there would need its own way to close.
  They were gone because every curated preset had the option off since the eighth round, and turned on it moved one rare
  closed slab. Rainbow Intake and Rainbow Exhaust now show the two directions; the others keep it off. Nothing in the
  drawing fades any more, so the hero pass has no `discard`.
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
- **Three lights, off by default** (operator 2026-12-22: "help show reactivity in multiple ways"), each its own part of
  the music (`musicLight`), the core from the places' lights, the glints from the drives themselves (a sparkle on single
  blocks), the rim from the body's growth:
  **Inner Glow** (`uInnerGlow`), a warm core that follows the voice and shines through the gaps while the voice's place
  glows itself; **Edge Glints** (`uEdgeGlints`), each snap and air patch flashing on the edges of 4 % of all blocks,
  scattered over the ball; **Body Light** (`uBodyLight`), a rim that grows with the body, over blocks that
  shade one another where they meet. At 0 the picture is the old one to the pixel. The preset Ember Heart is made for
  them.
- Every size is a fixed function of the music now playing; nothing is learned from the track.

`python -m tools.visualizer_replay.sphere_zones --clip PATH` measures all of this on a recording (today's production DSP
on the recording's own PCM; `--recorded-lanes` for the stored, quieter lanes). Measured on nine whole songs (twelfth
round, 2026-12-22; in brackets the tenth and the eleventh): half of a reaction is there 11 ms after its onset on all
nine (22 on seven of them, 11), and 90 % of the onsets are answered within 22-33 ms (22-33, 22-33). The jerk of the most
abrupt thousandth is 0.20-0.26 radii (0.08-0.10, 0.19-0.25), the step at that rank 0.15-0.19 (0.11-0.15, 0.15-0.19), the
largest step 0.23 (0.21, 0.22). The furthest hundredth of the blocks stands out 0.37-0.43 radii (0.43-0.49, 0.39-0.44;
"cindarellaman", the quietest, 0.32), 3.3-4.3 places are out at a time (3.6-4.7, 3.8-5.0; "cindarellaman" 2.3), and a
song visits 69-86 % of the surface (75-90, 71-86). 2.9-3.5 separate places move at once (3.0-3.5, 3.1-3.5), and the
largest single one takes 13-18 % of the surface in the widest twentieth of the frames (10-17, 11-16). The voice's own
places follow the PCM voice at r 0.54-0.81 ("dontyouseemetrying" 0.31), and at r 0.35-0.62 while the bass is loud (read
again on 22 Dec with today's DSP; the 0.70-0.90 that stood here was an older reading, and the build before the gentle
lights gives the same). They take at most 16 % of the blocks the viewer sees. No place stays near its highest for longer
than 0.06 s, and no block is cut by the picture's edge. How much a hit brightens its own place
within 0.4 s, on five loud songs (7,619 hits; in brackets the version before the lights had their own timing, then the
first, too calm one): 16.0 L* in the median (21.5, 5.2) and 19.9 for the strongest tenth (26.0), nine tenths of it after
44 ms (22, 176); 2 % of the hits brighten it by less than 4 L* (1, 36). The tracer's light comes in 0.08 s and leaves
over 0.50 s (0.045 and 0.34, 0.16 and 0.80). Inner Glow follows the voice at r
0.39-0.92 (0.71-0.91): it now holds between syllables. The tracer passes 75-78 % of the ball (18 %) at 63-95 degrees a
second in the picture (40-47) and stays within 20 degrees of a place for at most 0.4-1.0 s (0.9-1.9). In the lower third
of the outline a hit stands more than 0.3 radii past the ball in 1-17 % of the frames (15-55, 14-51). The logical step
costs 96-97 us on two recorded songs (97-99, 96-97; the same calls, interleaved); its slowest hundredth 210-223 us
(193-226, 196-223), the frames that choose patches.

Known costs, open to the operator's eye. Travel is about a tenth shorter than in the tenth round, about a tenth fewer
places are out than in the eleventh and less of the surface is visited, the price of room at the outline and of the
small push for a place struck again. A strong hit has about a third of its height in its first frame, not half: half of
any hit there (`_HIT_MOST` 0.45) doubles the jerk (0.30-0.50) and gains nothing in the half-rise. A hit at the lower
outline still draws a short stub when no other patch of its lane is free, and so can the voice's own place when the ball
has carried it down. A voice that fades passes through a greyish tint of
the ball's colour. Taking a fixed quarter of the picture instead of the voice's own place, the quarter that follows the
voice best does so at r 0.28-0.66 under loud bass (0.30-0.60, 0.25-0.63): the voice is a small place that travels, and
hits land beside it. Between two hits of a sparse passage the ball is calm: at 24 pictures a second three or four in a
row can differ only by the settling and the voice. On the stored, quieter lanes the voice's places follow it at r
0.43-0.73, half of a reaction is there in 11 ms, and on "1985", "human" and "nightsolong" the onset p90 is 100-139 ms,
as before; there less of the surface is visited than in the eleventh (13 % for 21 % on "human"). The vertex stage's own
time still needs a timer query.

## Consolidated Sphere event/cohort investigation

The five September 10 incidents about silent intakes, density, velocity and corner continuity are preserved together in
`Docs/Historical_Bugs/Sphere_2026-09-10_Acoustic_Admission_And_Cohort_Motion_Investigation.md`. The lasting distinction
is **source active ≠ live acoustic energy ≠ transient confidence ≠ particle population ≠ per-cohort speed**. A new
cohort needs current pre-AGC energy and a qualified event, not a stale playing flag or held gate. Shared event
confidence may saturate at 1.0 and cannot alone set maximum velocity; local onset contrast/flux accents and stable
per-cohort launch state own travel. Passage loudness is not population authority. Each voxel keeps a stable seed rank; a
cohort takes the voxels around one free place of its lane, more of them the fuller it is, without re-ranking the shell.
New events must not teleport or accelerate existing cohorts. Specific historical threshold/population percentages are
evidence, not immutable operator-curated preset defaults.

## Isolation / ownership contract

### Consumed controls and source seams

`config_applier.py` owns configure-time Sphere parameters; `sphere_capture.py` supplies immutable frame input to
`SphereFrameRuntime`, and `sphere_voxel.py` consumes its result. The following field suffixes use the `sphere_` prefix.
This is a consumer inventory, not another settings/default catalog. Canonical defaults own values, the mode's
declaration in `visualizer_mode_settings.py` owns scalar types/ranges/consumers, and the descriptor owns capabilities.
The lazy spec body retains Custom Frequency Zones, Finish and combined RGBA/alpha hooks; the existing input boundaries
retain migration.

| Consumer | Controls that reach it | Meaningful boundary |
| --- | --- | --- |
| Logical event admission | `fragment_energy_floor`, `particle_energy_floor` | Acoustic gates after typed/event-spectrum qualification; quiet/inactive sources cannot author cohorts |
| Logical fragment/flow response | `fragment_interpolation_enabled`, `incoming_density_response_enabled`, `incoming_transient_velocity_enabled`, `particle_outtake_enabled`, `vocal_response` | Section easing and immutable cohort density, event velocity, intake/outtake direction; `vocal_response` is how high the voice's place stands, and at 0 no vocal event is heard, so none recoils |
| Logical body/tracer motion | `size_response`, `light_tracer_enabled`, `base_rotation_speed`, `rotation_speed` | Body growth, event-stepped tracer travel, continuous base rotation and musical velocity reaction |
| Voxel transform | `fragment_strength`, `particle_distance`, `particle_amount`, `perspective_strength`, `voxel_size_variation`, `fade_incoming_blocks` | The same hero/shadow vertex transform; bounded section displacement, travel/population, projection, cube size, and Particle Flow on or off (`fade_incoming_blocks`) |
| Surface material | `fill_color`, `edge_color`, `tracer_color`, `edge_weight`, `gloss`, `specular`, `light_direction`, `cel_shading`, `depth_shading_enabled`, `depth_shading_strength` | Literal independent RGBA, face lighting, edge thresholds, tracer colour, cel quantization and rear-depth luminance; of the music only the voice's places recolour blocks |
| Music lights | `inner_glow`, `edge_glints`, `body_light` | Light added by the voice, the highs and the loudness, from the zone drives and the body's growth; each 0 leaves the material alone |
| Rainbow | `taste_the_rainbow_enabled`, `taste_the_rainbow_surfaces`, `taste_the_rainbow_edges`, `taste_the_rainbow_speed`, `taste_the_rainbow_extent` | Independent surface/edge switches, phase speed and spatial hue extent; canonical `0.05` / `0.22` preserve the accepted field |
| Shared source analysis | `bar_count`, `audio_block_size`, `adaptive_sensitivity`, `sensitivity`, `dynamic_floor`, `manual_floor`, `input_gain`, `transient_clamp`, `analysis_notch_positions` | Analysis band count, PCM block size, FFT sensitivity/floor/gain, transient clamp and exact two selected frequency splits |
| Projected shadow | `shadow_enabled`, `shadow_opacity`, `shadow_softness`, `shadow_distance`, `shadow_size` | Actual voxel silhouette, optionally one expanded feather layer; disabled/zero-opacity does not issue a shadow draw |
| Presentation resources | `allow_overflow`, `mirror`, shared `scene3d_detail` and displayed `backdrop` | Stable authored reach, tier multisampling/reflection admission and window-owned wallpaper copy; no music-driven target resize |
| Settings-only finish bundle | `finish` | UI selection writes Gloss/Specular; the renderer consumes those two axes, not a separate material selector |

Source input is generation/activation-fenced current playback. The immutable pre-shape/pre-AGC spectrum, read as five
lanes, supplies every zone's onsets and the singing; the musical level supplies the body and the
near-silence rule, the passage intensity how often and how much the rest may fire; live pre-AGC energy gates the
incoming blocks, and the support-aware bands supply only rotation and tracer articulation; the existing typed event
scheduler supplies kick/snare/vocal/onset packets. No Sphere FFT, source manager or audio clock exists.
`get_technical_profile_mode("sphere")` selects Sphere's own profile. Descriptor metadata selects only its eight consumed
technical fields; the complete shared-worker API resolves unused output knobs from canonical engine defaults, never
mutable Spectrum settings. The selected notch record owns only the first and penultimate interior fractions consumed by
the worker, with no unused Spectrum shaper nodes. Spectrum shape/ghost presentation controls are not Sphere controls.
Existing audio-contract tests and the frozen promotion golden protect event/response vocabulary; visual control
usability and standard-mode promotion have now received operator physical acceptance (2026-10-09).

### Shared frame upload and retirement

Hero and shadow programs declare the same `SphereFrameBlock` through `Scene3DBlockLayout`. Its fixed-size section/cohort
arrays use standard std140 strides: **56 fields / 2560 bytes**, including the 32 zone drives, the voice's places and the
voice's and the tracer's blocks.
Shadow layer overrides and outtake pass selection are separate copies, so every draw keeps its own projection/pass
values. The native core owns the block, the mesh, the scene target and the wallpaper's copy, allocates them at the
prepared reveal or first draw and retires them with the mode. Shader arithmetic, mesh/instance identity, draw order and
reaction state stay Sphere-owned.

- The descriptor remains independently enabled/disabled with lazy Settings builder, capture, frame runtime and renderer.
  Heavy resources stay dormant while disabled and retire through the existing render-context lifecycle.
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
- Product acceptance does not authorize extracting Sphere behavioural internals into shared infrastructure. The active
  promotion authorises sharing low-level GPU/resource/material/post/compute infrastructure only; Sphere reaction/state
  semantics remain private.

### What is reusable from the experimental-isolation method

The **boundary mechanism** remains valuable: descriptor-driven lazy Settings/runtime/renderer/capture resolution,
independent enable/disable/dormancy, a private persisted prefix where behaviour is mode-specific, explicit capability
metadata and normal renderer retirement. Sphere itself is a legacy exception because it was built before shared Scene3D.
**Future experimental modes must use the canonical shared low-level Scene3D/compute/resource/material/quality substrate
from their first implementation.** Experimental status may keep them default-off and behaviorally private; it must not
create a private GPU engine that later requires a second "promotion" job.

Do **not** generalize Sphere itself to achieve this. `sphere_*` parameters, Sphere audio/voxel logic, hard-coded Sphere
capability memberships and Sphere shader semantics remain private implementation. The completed substrate promotion does
not authorize extracting or refactoring those behavioural owners into a shared experimental framework. Reusable
isolation means a reusable **host seam**, not a reusable Sphere feature stack.

## Current Settings hygiene

Sphere Custom now uses the shared themed circular checkbox styling and collapsible bucket scaffold while all
persisted/runtime ownership remains Sphere-local. Recommended slider notches are presentation-only hints matching the
accepted **Glass Current** baseline; they are not defaults and do not alter saved or runtime values.

Dependent controls remain visible and disabled when their master is off, retaining all saved child values. Finish
persists only authoring intent and writes Gloss/Specular through its existing convenience editor; it creates no renderer
attribute. Scalar configuration freezes the same logical bundle once at configuration time. Invalid trusted runtime
numeric, colour and enum values remain explicit errors; model ingress keeps its existing normalization/repair rules.
Direct spec hydration is silent, preserves outer signal blockers and reapplies the bespoke tracer swatch/alpha
dependency.

The lazy Settings body exposes the descriptor-selected analysis controls as **Analysis Bands**, PCM block size,
sensitivity, noise floor, input gain and transient clamp, with two **Frequency Zones** splits. Direct fill, edge and
tracer opacity edit each existing RGBA alpha byte; there is no competing opacity setting. Quiet preset hydration
preserves exact analysis fractions and does not save or switch to Custom. Each curated look explicitly owns the complete
consumed analysis record and Rainbow speed/extent; default/Reset and Custom persistence use the normal Settings/preset
authorities.

The following experimental-era controls had no live runtime/render authority and are fully retired rather than displayed
disabled: `sphere_surface_detail` (old Block Relief), `sphere_bass_response`, `sphere_mid_response`,
`sphere_high_response`, `sphere_energy_curve`, and `sphere_idle_motion` (old Idle Drift). **Base Rotation** is the sole
continuous idle rotation authority; **Velocity Reaction** adds music-driven rotation velocity.

The formerly overloaded `sphere_deformation` + `sphere_bump_reactivity` pair is also retired as canonical state.
Visualizer schema v8 first migrates their exact resolved local-displacement product into **Fragment Strength** and
copies the old Deformation value into **Particle Distance**, then strips both legacy keys. **Particle Amount** is a
renderer-side post-admission population multiplier (`1.0` preserves accepted behaviour), and the UI label for the
existing density-response toggle is **Particle Density Response**. Vocal Response stops at its existing effective
ceiling (`1.35`); Size Response stops at the existing growth saturation (`2.54`).

**Everything ramps (operator 2026-10-03/04):** near-silence fragmented and launched particles as fully as a full blast,
and nothing ramped. Causes measured on recorded music (`tools/visualizer_replay/record.py`, 2026-10-04: "Rag Doll", "I
Said Hi", "Human", "Into Your Room"): the gates and floors compared the live pre-AGC lane, clamped at 2.5 and pinned in
80-95% of frames; event sources are loudness-blind; admission rate never depended on the music; the tracer's light never
faded while it travelled (pinned ~1.0); the body grew from the pinned lane. Now every reaction ramps on the shared
**passage intensity** (`BeatEngine.get_musical_intensity`, `transient_bus.PassageIntensity`: how loud the heard passage
is on the fixed real-music scale, 0..1, 0.65 at the usual loudness 8.5, 0 in near-silence; 2026-10-04: every version
that learned a level from the track, a falling peak and then a 20 s usual level, made Sphere overreact after a Settings
rebuild or preset hotswap and fade inside a sustained chorus; a hit's standout is likewise its own loudness on that
scale): how often fragments, particle cohorts and tracer steps may fire (`_ramp_interval`: fragments by lane .45 to .90
s at the quietest down to .11 or .12 s from intensity .6, particles 1.6 s down to .26 s), what each earns
(`_ramp_reward`: the shared near-silence rule x a convex ramp from 0.2 x the event's own loudness on the fixed scale),
tracer light and speed, and spin velocity. The body follows absolute loudness instead (`_BODY_CURVE`). Measured then
(`python -m tools.visualizer_replay.sphere_ramp`, Glass Current, quiet / usual / loud passages, four songs): fragment
bursts 3-4/s flat -> 0.1-0.75 / ~1.5 / ~3 per s, fragment size 0.10 / 0.15 / 0.31, particle launches inverted (Human
quiet 11/s, loud 4/s) -> 0.6-1.9 / 2-3 / 4-4.7 per s with strength 0.15 / 0.3 / 0.5, tracer 1.0 flat -> 0.45 / 0.6 /
0.7, spin 0.6 flat -> 0.25 / 0.39 / 0.53, body 0.19-0.25 / 0.24-0.29 / 0.27-0.31. Loud passages keep the accepted
cadence and strength. Event qualification, sources, the hysteretic gate and the live-lane real-silence floor are
unchanged.

**Independent acoustic-floor controls:** The fragment Energy Floor and particle Energy Floor are Sphere-only thresholds
on the 0..1 passage intensity (a fixed scale: 0 near-silence, 1 loud), evaluated after the existing typed/onset
candidate qualifications. (They used to compare the saturated live lane and so never bit.) The fragment floor defaults
to `0.000`, applying no extra admission filter; the particle floor defaults to `0.075`. Both controls use `0.001` steps
across `0.000..1.000` and have separate persisted `sphere_fragment_energy_floor` / `sphere_particle_energy_floor` keys
in canonical defaults, Custom, and curated Sphere preset snapshots. Older user-authored preset payloads missing the keys
receive these same defaults. The particle slider cannot defeat the separate real-silence presence safeguard; it does not
tune population, velocity, or in-flight cohorts. The fragment floor changes neither tracer admission nor particle
admission or packet amplitude. Do not change the shared event scheduler, pre-AGC spectrum, renderer, or other visualizer
modes to implement these controls.

**Detached-particle population authority:** Particle Density Response must remain post-admission and independent of
absolute passage loudness. Loud beds are allowed—and required—to retain strong kick/vocal reactions. Qualified cohorts
keep the accepted visible participation floor, then event confidence plus Sphere-local granular motion evidence
determine population; full population is exceptional. The Sphere-local presence gate also has a current near-silence
authoring floor, so a recently-open hysteretic gate or latched typed event cannot create a new cohort from residual
near-silence. Do not implement either rule by raising shared transient thresholds or weakening loud-passage events.

Rainbow Ghosting is likewise retired and forward-stripped. Sphere now has its own isolated **Taste The Rainbow**
presentation controls for Surfaces and Edges; they are not `sphere_rainbow_*` keys and do not opt the descriptor into
the shared Rainbow family. The voxel shader uses one moving partial-spectrum field across blocks in the existing draw
while retaining authored Fill/Edge alpha. **Perspective Strength** is also Sphere-local and deliberately one-sided:
`1.0` is the accepted camera projection exactly and `0..1` may only flatten toward orthographic, never intensify
projection beyond the golden envelope.

Additional presentation controls expose existing renderer constants rather than inventing new behaviour: **Edge Weight**
defaults to `1.0`, which resolves to the accepted `0.72 -> 0.90` face-edge thresholds; **Voxel Size Variation** defaults
to `0.35`, the former fixed shader constant; and **Tracer Color** defaults to `[255,242,194,255]`, the former hard-coded
warm tracer colour. **Depth Shading** is the only new visual effect and defaults off. When enabled it applies a
restrained rear-hemisphere luminance reduction from already-transformed voxel depth in the existing shader; it samples
no neighbouring voxels, adds no AO/reflection/shadow pass and does not alter hue, alpha, geometry or audio authority.
These controls remain private Sphere parameters under standard product admission.

The current Sphere drop-shadow implementation is a **projected voxel silhouette**, not the old circular proxy and not
voxel-to-voxel lighting. Shadow and hero compile the same Sphere vertex shader and consume the same rigid rotation,
fragmentation, size pulse, tracer-local turns, perspective and intake/outtake cohort transforms. The shadow fragment
contributes flat inherited shadow colour only. Sphere-local **Shadow Opacity / Softness / Distance / Size** controls
parameterize this pass; softness may add one expanded instanced feather layer, while disabled/zero-opacity shadow adds
no second shadow clear/draw. Do not generalize this into shared 3D shadow infrastructure unless another concrete
consumer proves the same contract.

## Promotion replay reference and future-change preservation gate

For future shared-substrate changes, retain the *test-owned* replay and visual preservation evidence for **Glass
Current** and **Voxel Bloom**, rather than freezing the current user-authored presets, with:

- their exact persisted Sphere snapshots, including presentation baselines such as Edge Weight `1.0`, Voxel Size
  Variation `0.35`, the accepted Tracer Color and Depth Shading disabled unless explicitly re-authored;
- the exact resolved hidden technical profile/settings that reproduce today's behaviour;
- fixed deterministic `FeatureFrame` / existing Visualizer replay input covering silence, flat/low qualified events,
  vocals, kicks/drums and sustained passages;
- Sphere logical outputs important to behaviour: event admission/source, section drives, tracer phase/drive, size pulse,
  rotation, cohort admission/density/velocity/direction/progress and vocal recoil;
- representative renderer captures at ordinary and extreme CUSTOM aspect/scale where the existing capture seam can
  provide deterministic evidence;
- baseline replay evidence for every accepted comparison mode represented by the maintained replay-floor cohort over the
  same shared-analysis change boundary.

**Captured 2026-10-04** (`tools/visualizer_replay/sphere_golden.py`, `tests/test_sphere_promotion_golden.py`):

- *Behavioural:* one deterministic real-scale clip (silence, kicks + snares, a flat/low passage after them, vocals, a
  sustained loud bed, a big hit, a quiet outro, silence; quiet passages follow loud ones so the passage ramp is
  exercised) replayed through the production capture for Glass Current, Voxel Bloom and Voxel Bloom with Particle
  Outtake on (the curated snapshots currently all choose intake). Every authored `SphereFrame` field per frame (drives,
  phases, incoming section/blend, every cohort's progress/strength/density/section/lane/velocity/recoil/ direction), the
  resolved hidden technical profile (Spectrum-backed: bar count 33, sensitivity 0.4, block 512, dynamic floor 0.12, AGC
  0.5, ...) and each preset's resolved parameters:
  `historical sphere promotion replay reference (not bundled in this GODZIP)`.
- *Visual:* the production render host offscreen on replayed snapshots: both goldens at rest, mid-kicks and on the
  big hit (480x270 item), and extreme CUSTOM wide (960x120) and tall (200x600) through the production presentation
  resolver: `tests/goldens/visualizer_replay/sphere_visual/` (bit-identical run to run).
- *Historical cost* (a cost probe since removed, `sphere --size 2560x1440`): CPU submit median 0.44 ms / p90 0.47,
  GPU 0.03 ms. Its reported 17 Python GL calls omitted Sphere's renderer module and is not a complete call baseline.
- *Accepted comparison cohort:* the maintained replay floors
  (`historical visualizer replay-floor reference (not bundled in this GODZIP)`).

The 2026-10-07 shared-frame migration adds Sphere, shared uniform blocks and the raw stream multi-bind to the existing
cost probe's call counter. A same-process-code baseline comparison loaded the pre-migration renderer from Git in a
separate process, without changing the tree: High detail, shadow/softness `0.18`, `960x540`, 90 frames after 15 warm
frames. Two interleaved runs measured CPU submit median `0.490–0.504 ms` before and `0.433–0.457 ms` after; a separately
counted run measured `185` versus `78` GL calls. Whole-host GPU median stayed around `0.025 ms`, but its p90 rose from
about `0.026 ms` to `0.21–0.33 ms`. Draw-only diagnostic queries measured voxel draw p90 `0.0102 ms` before and
`0.0133 ms` after: the larger whole-host tail includes submission/stream intervals rather than a corresponding increase
in voxel draw time. This is scoped offscreen evidence; loaded-desktop p90 comparison remains historical scoped evidence;
source behavior and physical mode acceptance are complete, and only new concrete symptoms reopen this audit. No
behavioural or visual golden was rewritten for this migration.

**Behavioural golden re-recorded 2026-12-22 (fourth round of the musical zones).** The singing now spreads pair after
pair and a band striking with the voice gives way to it, so the places' drives differ from the first sung frame on in
every case (highest drive per segment: vocals 0.61 to 0.56, big hit 0.78 to 0.81, the rest within 0.02). The visual
golden is unchanged.

**Re-recorded the same day for the fifth round:** a singing pair now rests after 1.2 s instead of 2.5 s, so the frames
differ from the first long phrase on (frame 214; peaks: flat low bed 0.691 to 0.721, vocals 0.560 to 0.565, big hit
0.814 to 0.816, nothing else). The domes are the shader's and not in this golden; the review pictures in
`sphere_visual/` still show the shape before them.

**Re-recorded the same day for the sixth round:** a place rises quicker (follower 0.030 to 0.017 s, at most 0.13 a
frame) and falls no faster than `_ZONE_HOME_S` lets it, so every frame with a drive differs; no cohort, tracer, rotation
or body value does.

**Re-recorded the same day for the seventh round:** the voice's drives are its home and its second place (30 and 31)
instead of eight places on the shell, the other lanes' places are dealt anew over 30 zones, and a cohort names the free
place it flies to. Highest drive per segment: vocals 0.597 to 0.623, big hit 0.825 to 0.728, sustained 0.742 to 0.710,
flat low bed 0.710 to 0.663, the rest within 0.023. No tracer, rotation or body peak changes.

**Re-recorded the same day for the eighth round:** 28 patches and four voice places take the 32 drives' slots, every
onset moves half of its lane's patches instead of one place, and the voice is the level itself, so every frame with a
drive differs. Highest drive per segment: vocals 0.623 to 0.729, big hit 0.728 to 0.781, kicks 0.827 to 0.776, quiet
outro 0.648 to 0.685, flat low bed 0.663 to 0.698, sustained 0.710 to 0.729; the silence after the end 0.025 to 0.275,
its first frame, where the last hit is still going home. The tracer's peak at the big hit rises 0.759 to 0.803, because
a lane's onset is no longer made smaller by another's; no rotation or body peak changes.

**Re-recorded the same day for the ninth round:** an onset takes one or two patches instead of every second one, hits go
home sooner (0.20 to 0.18 s) and the voice has more room above it, so every frame with a drive differs. No tracer,
rotation or body rule changed.

**Re-recorded the same day for the tenth round:** a hit starts softer, takes the patch the viewer sees best, apart from
those struck with it, and stands lower beside a neighbour at the outline, so every frame with a drive differs. Highest
drive per segment: kicks 0.754 to 0.744, big hit 0.753 to 0.745. No tracer, rotation, body or cohort rule changed.

**Re-recorded the same day for the eleventh round:** a hit is up a frame sooner, one struck again while still out gets a
small push only, and every place at the outline stands lower, so every frame with a drive differs. Highest drive per
segment: kicks 0.744 to 0.778, the rest as before. No tracer, rotation, body or cohort rule changed. Recorded once more
without `incoming_section` and the two fields beside it, which no drawing read any more: the other values of all 3,510
frames are identical.

**Re-recorded the same day for the twelfth round:** hits struck together share a frame's new light, and a patch of few
blocks at the lower outline is taken later and stands lower, so frames with a hit differ. No tracer, rotation, body or
cohort rule changed.

**Re-recorded the same day for the gentle lights and the travelling tracer:** only the tracer's brightness and way
differ (it comes in 0.16 s and leaves over 0.80 s); heights, body, turn and cohorts are the same to the last digit.

**Re-recorded on 23 Dec for the livelier lights:** only the tracer's brightness (0.08 s and 0.50 s) and the places'
lights differ; heights, body, turn and cohorts are the same to the last digit.

**Re-recorded on 26 Dec for the single blocks:** two new entries (`voice_blocks`, `tracer_blocks`) and where on the
shell a phrase opens, now always a surface block. Hits keep away from where the voice sings, so other patches answer
some of them; how strongly a passage moves the ball stayed. With the places as before, only the two new entries
differed.

Presets are authored content and never tested against (operator 2026-10-04). Every case is wholly test-owned:
its resolved Sphere settings are frozen in the historical reference and replayed unchanged even when using `--write`.
Missing cases fail rather than silently reading a current curated preset. Only behavioural frames can fail the
replay comparison; settings and the technical profile are informational. GL visual cases test visibility, musical
state changes and Mirror Cubes' observable effect rather than equality to obsolete PNGs. Optional `--visual`
before/after sheets remain for human assessment. Captures render at pinned High detail against a synthetic
wallpaper (no personal photos in the repository).

**Mirror Cubes** (`sphere_mirror`, 0..1, default 0, presentation-owned like Extruded's Mirror Faces; operator
2026-10-04): the cube faces (never the edge lines or the tracer) become polished mirrors reflecting the displayed
wallpaper (the owner's small copy, `backdrop_setting`, on 3D Detail tiers with reflections), each face by its own
rotated normal toward a near virtual eye, so faces show different parts of the picture and it slides across them as the
shell turns; as sharp as the greater of Gloss and Mirror Cubes, highlights kept on top, faintly tinted by the fill, a
mirrored face more opaque. Mixed in display space after Sphere's tone map so the photograph reads as itself. A new
wallpaper crossfades in the reflections alongside the image transition that brings it (from its start, over its
duration; 2 s without one) and the first fades in (`Reflection`), never a one-frame switch. Curated **Preset 1
(Mirror Ball)** shows it off: silver cubes, thin graphite edges, full Gloss and Mirror.

`python -m tools.visualizer_replay.sphere_golden` prints the per-segment summary and what differs; `--visual` writes
before/after sheets to `logs/sphere_visual_review/` for review by eye. `--write` refreshes **behavioural output**
using the same frozen test-owned inputs. `--write-visual` is optional, manual review evidence, not a required
step to repair CI after a legitimate renderer change. Neither operation reads curated preset values.

**Re-recorded 2026-12-21** for the musical zones, an intended change: the frames now carry 32 zone drives; onsets are
answered on their own frame; the body is smaller (kicks 0.206 to 0.113, big hit 0.409 to 0.303) because it follows
loudness instead of parking; the sustained bed's fragment peak rises 0.173 to 0.819 because singing-band energy now
holds a phrase, and the synthetic clip's spectrum lies far above the scale real recordings reach. The frozen settings
did not change.

**Re-recorded 2026-12-22** for the second round, an intended change: the body follows the loudness itself with a higher
top and a wider range (kicks 0.113 to 0.412, sustained 0.189 to 0.442, big hit 0.303 to 0.515; flat low bed 0.203 to
0.105, quiet outro 0.288 to 0.132, silence 0.177 to 0.0), and the fragment peaks sit up to 0.08 lower because singing
eases towards its top and lanes that strike together share their size. The frozen settings did not change.

Re-recorded twice more the same day for the third round: the breath no longer starts from no loudness at all (vocals
fragment peak 0.691 to 0.662), then raised places come home sooner in softer music (vocals 0.662 to 0.608, quiet outro
0.713 to 0.684, silence after the end 0.179 to 0.052; sustained and big hit within 0.012). Every other segment's peak
stays within 0.015.

For any future shared-resource change, replay the same test-owned evidence. Sphere's behavioural golden is a
**historical reference, not a lock**: the 2026-10-04 replay identified under-reactive and overactive bands, after which
the mode-owned passage ramp was retuned and operator-accepted. New work must compare against test-owned preservation
inputs, not today's mutable curated preset contents. Promotion is rejected if event ownership, the response vocabulary,
voxel/cohort identity or source freshness are lost, if loud passages or big hits react less strongly, if a behavioural
difference is not measured against the golden and intended, or if the recognisable stepped-voxel/preset identity is
lost, **or** any accepted permanent mode changes in reactivity, latency, source freshness, visual fidelity, cross-mode
bleed/isolation, cadence, lifecycle, CPU/GPU resource behaviour or dormancy. Pixel-for-pixel visual parity is not the
objective: improved antialiasing, lighting, material/depth readability, shadows, reflection/refraction or other
presentation quality is welcome when it is demonstrably better and preserves musical response, silhouette/voxel identity
and preset intent. Technical controls require particular caution because the formerly hidden RAW resolved values are
preserved behavioural input at migration.

The existing deterministic Visualizer/`FeatureFrame` replay seam is the preferred foundation. Extend it only as needed;
do not build a Sphere-only second replay engine.

This gate removes competing low-level 3D architectures. Promotion means moving Sphere onto the shared
`rendering/quick/scene3d/` GPU/resource/material/post/compute substrate while preserving the complete behavioural golden
above. It does **not** authorise retuning/renaming Sphere behavioural state, replacing its logical runtime, or turning
Sphere into a base class. R150 already replaced Sphere's old hidden Spectrum-profile projection with a Sphere-owned
**analysis-only** policy, retaining required acoustic inputs while skipping the Spectrum visual shaper; Shockwave
intentionally retains its shape output. Do not reopen that completed migration or reseed tests from curated presets.

## Current shared-boundary rule

Sphere-specific presentation controls remain confined to Sphere-owned descriptor/capture/runtime/renderer/config
branches. Permanent-mode runtimes/renderers and shared logical analysis must not gain Sphere-specific behavior merely to
tidy the experiment. The low-level shared Scene3D substrate is the accepted presentation path; further behavioural
extraction requires separate approval and a test-owned preservation gate, not another migration programme.

## Accepted energy-floor control boundaries

The independent fragment and particle minimum-energy settings are implemented with curated/default and user-authored
preset protection.

- Native Settings/preset controls preserve independent fragment and particle energy floors.
- Each floor affects only its own event admission path.
- Near-silence and quiet intros stay calm (no full fragmentation or particle bursts); a pause's
  first quiet frames throw nothing, loud passages and drops react as before.
- Reset restores the canonical authored defaults.
- Custom Save/reopen preserves user-authored values.

Do not retune authored values on the operator's behalf.

## Shared camera and drag-release inertia (current)

The mode's shared Scene3D view (turn and tilt) comes from presentation pose, not the voxel shell's continuous audio/base
spin. A held-left (or Alt+left) drag steps that view directly. Release samples the last admitted drag velocity, adds one
finite cubic ease-out tail on the **existing** logical capture clock, and writes the final camera pose once to the
canonical mode-owned view-settings authority. A new drag, held-key motion or preset rebase cancels the stale tail
without a snapback or extra resource owner. Sphere orbit and inertia are operator-accepted; reopen only on a concrete
drag or momentum regression. See `Current_Plan.md` and `tests/test_visualizer_view_orbit.py`.

Extruded shadow geometry is unrelated: that rejected optional cast pass is centrally disabled; do not reenable it as
part of Sphere/parity work.
