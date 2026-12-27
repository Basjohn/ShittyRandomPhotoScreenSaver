# Extruded Bubble: drift, flow, framing and rays

The contracts of Extruded Bubble's motion, framed viewport and light rays. The mode is accepted. The builder's page is
[README.md](README.md). Section numbers are cited by tests. Rejected ways stand with their reason.

## 1.1 Drift

**Controls.** Drift holds the master Drift range, Drift Direction and Sway; each population has a signed quiet-to-loud
gain in `[-1, +2]`: 1x keeps its drift share, 0x adds none, negative reverses, 2x doubles. A gain interpolates on one
normalised drift response and modulates the master field (with both ranges varying, the result is their product); apply
it after resolving the field and never clamp a reversed or doubled share away. Gains are resolved for living identities
on every logical update: never latched at birth, never changing counts, reseeding ids, moving actors or hiding forming
actors' motion by opacity or radius. A flat `[1, 1]` is the parity case. Attached fizz and wakes keep their parent's
history and inertia and take no drift of their own (operator).

**Material paths.** Free GPU populations derive position from seeds and stream travel, so `time x drift` would make
beads jump when the music changes. Instead bounded knots on the logical clock move with the stream and integrate the
drift field at their deformed place; two ghost knots bracket the inlet and outlet, and only fresh upstream material
starts at zero. The GPU interpolates once between frozen knots (repeated resampling diffused strong spirals:
rejected). 128 knots a path; 240 stable seeded centreline paths for free chains (a plume's centreline, not every
scattered bead). Snow and specks integrate as compact arrays of stable ids (an 8x8 material grid was visibly wrong
near the spiral axis: rejected); per-id progress crosses the snapshot so CPU and GPU cannot disagree on a wrap, and a
recycled mote is invisible for one sample. Cloud capacity follows the resolved emission in power-of-two buckets; gain
0 stops new drift without erasing history, and populations nobody sees are not solved or uploaded. One field
expression owner; the renderer has no drift clock or formula. Bound: `240 x 128 + 2500 + 216000` vec4 records.

**Master Drift and idle.** While playing, master Drift follows its own handles on the passage (the stream's transient
factor hid the quiet end); the idle slowdown is pause-only. The passage comes from Extruded Bubble's own body tuple,
`clamp(.46 bass + .34 mid + .20 high) ** .7`: no floor, dead band or learned reference. A recording's historical
passage is never mixed with recomputed body bands.

**Proof.** Every direction mode with equal, varying, zero, negative, doubled and sign-crossing ends, on living and
forming ids, fused groups, chains, wakes, BEAM and SCENE, both light types; quiet, loud, held, quiet again without
needing a new onset to come back.

## 1.2 Stream Speed

Stream Speed is literal shared forward transport for ordinary and fused bubbles, independent of nominal size and birth
opacity; drift, sway and contact pushes add to it. It scales by `STREAM_SPEED_FULL` .25 and `WORLD_UNIT` 9 before the
musical envelope (full speed is 2.25 world units a second). Refused: speeding the whole stream to make up for small
bubbles that travel slower (it hides the class difference and speeds the procedural populations too).

## 1.2a Motion section and per-layer speed

The operator (22-23 Nov) asked for one Stream Speed range slider, a Motion section holding Stream Speed, Drift and the
stream's path, and separate quiet-to-loud speed ends for the particles and microbubbles. The spec owner
(`core/settings/visualizer_mode_settings.py`, bucket `motion`) holds every row; Settings and the Studio read it. These
are Extruded Bubble's own keys and do not touch the camera.

| Control (key) | What it does | Binds to | Default |
| --- | --- | --- | --- |
| Stream Source → End (`stream_direction`) | where the stream starts and heads | `controls.stream_path` | canonical |
| Emission Geometry (`emission_geometry`) | BEAM or SCENE | `controls.emission_geometry` | canonical |
| Stream Speed (`stream_speed`, 0..100 %) | quiet-to-loud forward speed | `controls.stream_speed` → the simulation's `_speed` → `travel` | `[0.25, 0.8]` |
| Particle Reactivity (`particle_reactivity`, 0..2x) | specks' and snow's speed as a multiple of the stream's; the particle bands are fixed in the world and do not move | `particle_travel` → `uSpeckTravel`, `uSnowDrift`, the drift log | `[1, 1]` |
| Microbubble Reactivity (`microbubble_reactivity`, 0..2x) | free chains, plumes and wake fizz | `microbubble_travel` → `uBeadTravel` (`rendering/gl_programs/extruded_bubble_program.py`), the drift log | `[1, 1]` |
| Drift, Drift Direction | master drift around the stream | as 1.1 | canonical |

The `drift` bucket is titled **Population Drift** (each population's share, and Sway). The Studio edits the path as the
scene's Path object by its handles.

**Layer speed.** The layer ends sit where Stream Speed's do: the stream's own quiet-to-loud place (its drive plus the
beat push while playing, 0 while paused), followed with the stream's attack (0.22 s) and release. A layer's speed is the
stream's current speed times `lerp(range, place)`, integrated into its own travel, on top of its calibration carry
(chains 5/9 with a 0.7-1.3 per-chain rate, snow 8/9, specks .30). `[1, 1]` is byte-identical to the shared travel, and
narrowing a range changes speed only, so no layer can vanish. The drift log carries each layer's transport
(`STEP_FLOATS` 32). The reaction itself is off limits beyond these ends. A stored Stream Speed pair is admitted
unchanged and a single number as equal ends; `tools/visualizer_preset_repair.py --repair-all` fills the two new keys.

## 1.3 Framed viewport

Resizing shows more or less of one fixed world: eye, orientation, scene scale, authored FOV and landmarks stay.
`framed_aperture_scale` compares the viewport extent with its baseline height (`core/settings/framed_camera.py`,
per-mode specifications). Extruded Bubble holds vertical FOV and widens horizontally (`tanX = tanY x width/height`),
with equal pixel focal scale on both axes; near-field blur uses the reference pixel height. Neon Lake's physical
half-width is fixed at 2.1 and terrain, events, celestials and the camera floor consume it. Side gestures in Edit and
Arrange send those extents; uniform card scaling leaves the aperture. `item_pixel_rect` snaps a corner only within its
own binary32 uncertainty, so an integer card is not rounded outward by a pixel.

Off-axis spheres stretch in a wide rectilinear view (measured 1.17 to 1.31, as the pinhole predicts) with equal focal
scales: that is the camera, not aspect stretching. Refused: a stereographic image, warping the picture, moving the
camera or remapping actors to hide it. Perspective is the only projection (a parallel-ray chooser was built and removed
with Orthographic). A camera choice belongs in the typed mode spec, and a dynamic shader branch changes sparse glints:
fold the selected branch at build time.

**Proof:** freeze one recorded snapshot, pose, seed and world; vary 16:9, 1:1, 9:16, 32:9, 4:1, 1:4, width, height,
area and DPR one at a time, on real offscreen pictures.

## 1.5 Light rays

Brightness comes from explicit strength ends and **Ray Modulation**; **Ray Shimmer** is cosmetic. One rule before
light and coverage: `strength = lerp(high, lerp(low, high, musical_drive), modulation)`.

| Strength range, modulation | Meaning |
| --- | --- |
| `[0, H]`, 0 | steady H; music cannot put the rays out (the low handle is kept, inactive) |
| `[0, H]`, 1 | the quiet end may be 0 |
| `[L, H]`, 1 | L is the real quiet strength, with no hidden collapse multiplier |
| `[L, L]` | fixed |
| `[0, 0]`, or Light Rays off | off |

Between, modulation narrows the excursion toward the upper end; there is no invisible floor. The held driver uses
absolute band energy and passage intensity (a difference against a learning reference faded sustained light); a short
onset accent stays. **Proof:** held passages, dips, pause and resume, tracing bands to the final shader uniforms; rays
alone with camera, light and blockers fixed, both light types, BEAM and SCENE.

## 1.6 Small shells at rest

Stippled, flickering rims on 5 to 12 px shells were cancellation in `sceneSphereRay`: `b*b - (dot(C,C) - r*r)`
subtracts large squares. The shared shader and its CPU mirror compute `r*r - dot(C - ray*b, C - ray*b)`; the native
temporal test fails with the old form at 5 px. Reopen only on a fresh example, reproduced before any change.
