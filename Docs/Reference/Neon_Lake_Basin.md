# Neon Lake

**Accepted 7 Nov 2026 (operator):** "In general the neon lake fidelity is much improved and I would say accepted, it
also gives us a much nicer starting line for water deformation later." The accepted look is the baseline; what is added
to it below does not reopen it. The gaps left against the goal mocks are enhancements, not acceptance failures. The
deforming water that starts from here is [N6.1](../Tasks/Design/N6_1_Surface.md). The camera step on real music is open
in `Docs/Tasks/Watchlist.md`.

The stable mode id and settings prefix are `shockwave_grid` and `shockwave_grid_*`; its CUSTOM layout profile is the
shared `planar` profile of the framed 2D modes. It is the reference for the framed 3D internal camera: a shared opt-in
capability, not view code to copy into a new mode. Every preset is the operator's to edit and no preset value is a test
value. Proofs of music response use the operator's recordings in `logs/visualizer_recordings`.

## Card, scene pose and input

The descriptor declares CARD / CARD_INTERIOR with the same shared `planar` CUSTOM stage geometry as framed 2D
Visualizers. The saved outer card rectangle and logical viewport remain the sole geometry authorities across framed-mode
swaps; internal camera pose never creates a mode-specific layout profile. Shell policy supplies ordinary card chrome and
the rounded interior stencil. Every rendered pose remains clipped, including Edit and extreme zoom/pan.

| Existing 3D input | Framed scene result |
| --- | --- |
| WASD | Flight of the framed camera on the existing logical capture clock (Q/E and Shift+A/D yaw, Shift+W/S pitch; [below](#landscape-camera-clipping-and-terrain-skyline)) |
| Alt+left-drag | Internal turn/tilt |
| Alt+right-drag, held right | Internal pan: the land or water under the pointer goes with it |
| Alt+scroll, on either Qt wheel axis | Internal scale about the interior centre |

These operations never move or resize the card or change its viewport. Plain CUSTOM geometry controls retain their
ordinary Edit behavior. Native Alt input during framed Edit is intercepted before QML wheel delivery; the filter exists
only while that capability and Edit are active. Descriptor admission and runtime generation fence all gestures.

The descriptor's `view_orbit_settings` and optional `scene_transform_settings` supply the complete five-key view pose.
The existing view owner settles and persists it once through canonical Settings, independently from curated art presets,
Custom art snapshots, layout Save/Cancel and SST geometry. A pan goes on from where the view stands, scaled or not.
Scene settlement does not cancel held WASD. Dormant input does not poll Settings. Framed presets can additionally supply
optional `starting_view` metadata to seed these same live keys on explicit preset selection. Save Preset As captures it
by default, outside the artwork snapshot; ordinary reloads and restarts retain the adjusted live view.
Validation/selection/repair behavior is owned by the Visualizer reference's **Framed preset starting views** contract.
Existing art files are not rewritten automatically.

Edit selection remains the fixed card rectangle. The internal eight-point guide and pivot use the same `basin_view`
(`item_point`) projection as rendering and clamp to the card interior. They remain paint, never geometry authorities.

## Authoring and migration

`core/settings/visualizer_mode_settings.py` owns typed controls, ranges, defaults admission, conditions and
presentation/source projections. `core/settings/default_settings.py` owns default values. Every control is edited in the
[Studio](Visualizer_Studio.md); its pages and panels are the `LAYOUT` table of `ui/studio/shockwave_grid_adapter.py`.
The Frequency Response shape keeps the consumed nodes, notches, lanes and smoothing; those audio coordinates are never
relabelled as terrain. Surface Style admits only three choices through the one typed spec and preset projection;
`neon_lake_basin_options.py` owns their immutable choice/bit domain:

| Style | Surface presentation |
| --- | --- |
| Vertices | Lit vertices on shared displaced lattice |
| Glass | Reflective continuous terrain and water |
| Glass + Vertices | Glass with outlined surface markers |

There are no general-purpose mesh-edge wires. The lake shoreline is separately composited; the skyline pass uses shifted
copies of the actual land triangles against the landscape depth buffer, never guessed highest points in projected
columns. Retired surface-style strings are converted only during forward input/preset migration.

Shoreline highlights are admitted only within the authored 0..1 terrain domain;
positive continued land cannot become a second lake by crossing a smoothed height
band. Point/edge pixel mapping uses Quick's actual item matrix and render viewport,
never whole-window width divided by card width. Embedding a card in a larger window
must not inflate its points or water-detail strokes.
Every visible authored lattice point retains its opacity and emission; viewport size,
perspective or DPR must not randomly thin the population. Point diameter follows the
actual item's pixel scale, preserving apparent size across DPR. Glass + Vertices fills
tiny marker cores and smoothly admits an interior hole only at 3..5 physical pixels,
where an outlined marker has enough samples to remain visible. This changes coverage
within a mark, never its lattice membership or authored density.

Tint, strength and roughness rows appear for Glass choices. Roughness is authored within .05.. .5, respecting the shared
material's .045 numerical floor. Plain vertices expose main/accent RGBA; glass vertices expose outline RGBA. Terrain
fill, crests, water, sky, stars, clouds, horizon, Sun, Moon and rays retain separate RGBA controls. **Ripple / Shore
Colour** authors the water lines' base colour and alpha; crests blend toward **Wave / Ridge Glow**. **Water Colour**
owns the underlying fill. Vertices are unique points on the actual displaced surface lattice. Quality and Surface Detail
bound that lattice; points and triangles always share it to avoid hiding points beneath a different approximation. Glass
alone creates no point mesh and retires an existing one. Glass + Vertices uses smaller outlined markers to keep the
combined picture readable. Reflected marks draw before depth-writing water, direct marks after it; point-size and
depth-function state restore even when drawing fails.

The canonical terrain record is `{version: 1, size: N, heights: [N*N floats]}`, with `N` within 2..257 and finite
heights within 0..1, plus two optional squares of whole cells (each the whole grid when absent): `basin` (where the
scene's basin sits in a grid that reaches past it) and `origin` (the grid the terrain brush grew it from: "Terrain
brush"). Rows run near/front to far/back. Explicit malformed records raise; missing old terrain receives the canonical
basin seed. Positive values below the normal float32 minimum are rejected so packing cannot silently turn authored land
into water. `rendering/gl_programs/heightfield.py` owns admission, float32 packing and the bilinear CPU sampler. Water
is exactly an authored sampled height of zero, independent of waves, view pose and land height scale.

The terrain brush is the Studio's (**Terrain brush** below). One heightmap cell is square to the brush whatever the
panel's shape, and stored heights are never resampled. It supports Raise, Lower, Flatten, Smooth and exact Water, a
circular brush, bounded brush radius/strength/falloff, per-stroke Undo/Redo, reset and an explicit blue water preview.
Brush effect depends on the stroke's path, never on pointer speed: dabs fall every 0.15 radii of physical distance (the
remainder carries between pointer events) and each stands for that much stroke; a press that never moves applies a
quarter radius once. Strength is quadratic (Raise/Lower add up to 0.5 height per radius of stroke at 100%, barely
anything at 1%). The profile is flat in a core of (1 - Falloff) radius and eases with a cosine skirt out to 1 +
Falloff/2 radii; the cursor shows both circles. Flatten approaches its height exponentially with that weight and snaps
the core only at 100%. Lower stops at a small positive land height and leaves water alone, so only Water authors exact
zero (inside the brush's half-weight contour). One completed stroke saves once; Escape cancels an unfinished one.

Old source profiles and Custom snapshots retain their consumed musical intent. Input/model serialization, Settings,
preset application and repair all use canonical admission. Shipped presets explicitly own the current art/source keys,
exclude view pose, and remain operator-editable; their artistic numbers are not regression goldens.

## Shared rendering and lifecycle

The native core draws the mode: `rendering/native/shockwave_grid_program.py` declares its passes and compute entries,
`shockwave_grid_values.py` fills the record and the settings, `shockwave_grid_shaders.py` holds the packs,
`core/visualizer_engine/shockwave_grid_native_schema.py` the record. The Python file
`rendering/quick/visualizer/implementations/shockwave_grid.py` only reads what the route needs of a frame (quality,
lattice keys, surface style, light terms, program values); it draws nothing.
`rendering/gl_programs/neon_lake_basin_program.py` owns the projection and the terrain/water shader texts.

Only active Neon Settings configuration packs terrain into immutable FrozenFields; other modes and unknown hosts perform
no terrain normalization/packing. Equal full configurations reuse the frozen payload; changed grids derive their bytes
once at configuration. Captures retain that same payload by identity; they do not copy or pack the control grid. The
distance to the bank is derived once at configuration, leaving exact authored-zero water ownership unchanged. The
shoreline, the waves' ease onto it and the land's foot come from one smooth curve near the painted cells, traced by the
native core (**The shoreline** below). Only changed authored data is uploaded. The mode creates no clock or global
texture cache.

The existing Scene3D bendable mesh samples an opt-in positive cubic B-spline surface, and its height/vertex coordinates
are shared across triangles and points. The three present-day surface styles do not enable general-purpose wire edges.
Cubic smoothing cannot overshoot its local control-height range; authored bilinear zero remains the water-classification
authority. The mode-owned terrain lattice now overscans all four authored edges, with geometrically growing cell width
away from the authored 0..1 sub-lattice. `neon_lake_basin_mesh.py` generates both triangles and actual point markers
from exactly the same axis coordinates, keeping the edited interior topology untouched. A shader-side, deterministic
land continuation joins the authored boundary, lets steep near-edge ridges settle into a shallow convex distant world
rather than extruding indefinitely, and fades detail/emission/vertices while retaining opaque land/depth up to its real
terrain/sky tangency. The finite outer mesh edge stays behind nearer land, not a painted horizon. Off-editor
continuation is not another terrain editor or an infinitely repeating tile; it never invents a lake, but water the user
painted to the grid's edge keeps flowing outward as a stream or coast to the horizon (2026-10-24, operator: a stream out
of the scene). **Terrain reach:** the authored grid may extend past the basin (`basin: [column, row, cells]` in the
heightfield record; default the whole grid). The editor's **Extend Toward Horizon** grows it back and to the sides by
whole cells (basin cells kept exactly, new cells seeded from the continuation, max 257 a side); the shaders keep every
distance in basin uv and convert only heightfield reads (`basinGrid`, `uTerrainGrid`), and the mesh's fine lattice spans
the whole grid. CPU mirrors: the Studio brush's surface (`neon_terrain_surface.scene_surface`), the camera floor and
beat-star terrain checks. An authored tier change replaces the one active mesh; ordinary frames allocate/rebuild
nothing. Authored patch bounds are derived once per terrain change; static conservative fitting changes only with
authored terrain/view/aspect. Audio cannot pump the fit, resize the target or move the water boundary.

The preserved Shockwave onset ring admits each serial once, spaces events by passage intensity, caps capacity and ages
on the existing logical clock. Water uses travelling crests and echo rings, with bounded displacement even when events
overlap. Dry land keeps static surface detail and frequency-driven lighting, and optionally reshapes with the
music (Terrain Reaction, below). Sky, celestial body and bloom remain optional. All context-local resources retire
through the normal mode owner; unchanged shared consumers acquire no heightfield work.

### Terrain Reaction

**React to Music** (opt-in; presets choose), **Strength** (a share of
Terrain Height), three amounts — **Pulses** (each admitted onset sends a broad ground roll through the land from its
origin, heave then softer sink, `tanh`-bounded when hits overlap), **Peaks** (landforms answer their lane of the
spectrum with signed patterns, so some places rise and others sink and the land changes shape) and **Swell** (a broad
slow rise and fall) — the **shaper**, **Motion Speed**, **Rise** and **Settle**. The shaper is the Studio's shared shape
instrument (**Reaction Shaper**, `Docs/Reference/Visualizer_Studio.md` §3 "Shape instrument") laid along the land's
height, shoreline (left) to the authored summit (right): its curve is how strongly each elevation deforms (it biases all
three amounts), its lane boundaries split that axis into five frequency lanes (Bass .. Treble: which part of the
spectrum moves which elevation) and each lane's strength marker weights it. It is stored as one record
(`shockwave_grid_terrain_shaper`: nodes, notches, lanes; admitted part by part in
`rendering/gl_programs/neon_terrain_reaction.py`) and baked once per change into 32-sample elevation tables.

Logically, the analysis spectrum (log-spaced, low to high, already published for other consumers) splits into five
lane energies by equal stretches. Each lane's drive is mostly how far it rises above its own recent level (a 4 s
follower; a relative envelope, not a noise floor) and a little its capped share of the whole, times the existing
passage-ramp x musical-weight gate; Rise/Settle ease it on the capture clock. A sustained wall of bass settles to a
modest share and a rising lane over it takes the lead, so no band pins or drowns the land. The landforms' wander phase
advances only with the music's drive (Motion Speed sets its rate): silence holds the land still. Disabled, nothing is
read or kept and re-enabling starts from rest; generation/source/clock changes and retirement reset it.

The deformation lives in the single height owner (`basinLandHeight`), so vertices, glass normals (central differences),
flat-shaded normals, the skyline pass, the depth prepass and body visibility all follow it; the skyline is given the
event count it needs for Pulses. It is zero on water and fades in over the shore band, so the water boundary never
moves; it fades with the distant continuation's detail; land never sinks below 30% of its authored height (Indents carve
on to 8%, below) and never rises more than the bounded lift. The light-ray volume's land bound is fixed by the settings
(never pumped by audio). The renderer only uploads amounts, five drives, the phase and the baked tables.

### Smooth reshaping, Growth and Indents (2026-11-11, 1B.6)

Operator: "true smooth (no tearing/jagged edges) deformation ... optional growth of spires, mounds and land that
doesn't visibly exist at low reactivity and indents of land that does."

**Smooth at every drive.** Switching lanes at a boundary tears the land into terraces along that elevation, so lanes
cross-fade along the height (`lane_membership`: `REACTION_LANE_BLEND` 0.06 either side of a boundary, shares summing to
1); the baked tables are per lane (`lanes`, 5 x 32) and are read through the land's own cubic filter; the elevation is
the smooth cubic land; downward change eases onto the floor share (`-room * tanh`) instead of stopping on it; the
reshaping comes in up a bank over the smooth land's rise (`smoothstep(shore, 0.10, curved)` beside the cell-height term)
so it never stands as a wall along a shore.

**Growth and Indents** (0 draws nothing; Strength scales them like the other amounts):
- **Growth** raises landforms that do not exist at rest: one site per cell of a fixed lattice of the land
  (`basinSites`, an integer hash, world units), a smooth compact bump with zero height and slope at its rim.
  **Growth Shape** runs from broad low mounds (0: cell 1.05, up to 0.30 of Terrain Height) to slender tall spires
  (1: cell 0.70, up to 0.72, profile power 2.6). Each site wakes at its own level of the drive, so louder music
  raises more of them and each eases in and out. They stand back from the eye (`GROWTH_EYE_CLEAR` 0.8..2.0 world
  units) instead of raising the camera floor, so turning Growth on never lifts an authored low view.
- **Where Growth stands:** on the lattice's own places a spire beside a hill's summit rises as a separate lobe on its
  shoulder, two tips with one lit. So each site settles on the land (`neon_growth_sites`): it climbs to the highest
  ground within 0.7 of a cell, goes on to a summit within another 0.45 (widely spaced sites run out of reach on a hill's
  shoulder otherwise), gives way on a long steep slope (from 0.22 to 0.42 of world height a world unit), and one summit
  carries one site, the one the music wakes first. Level land and water keep the lattice's places. Two compute entries
  of the native core do it (`growth_climb`, `growth_settle`) on the same heightfield texture and ground GLSL the mesh is
  drawn with (`NEON_GROUND_GLSL`), for the 32 x 24 cells round the basin (farther cells stand at their own places). They
  hand the land one image (`uGrowthSites`) laid out by patch, sixteen to a cell: the sites that reach that patch, then
  an empty slot, so a point reads one or two sites instead of searching the nine cells round it. **Spires need land to
  rise from:** a site's bump ends within half a cell, so on level ground each stands as a separate cone. On land
  sculpted as one surface (concave slopes up to summits, ridges sagging between them) a site climbs to each summit and
  draws it up, and the surface stays whole. By Elevation with a shaper curve low at the left keeps the low land calm.
  Keep a hill's summit at least two of its own widths inside the grid: past the edge the land goes on as a shelf, so a
  hill cut there looks lopsided. Nothing in it follows the music: the entries run only when the record's `growth_ground`
  changes (the land, Growth Shape, Growth Density or Terrain Height; 0 while Growth is off), so a frame pays for
  neither. Python sends that one number and places nothing. Tests: `tests/test_neon_growth_sites.py`.
- **Indents** carve bowls into visible land in the same kind of sites (cell 0.85): hollows that open with the passage
  and deepen on hits. **Depth law:** the most a point may sink is a share of its authored height plus an absolute depth
  (`INDENT_SHARE` 0.65 x authored + `INDENT_ABSOLUTE` 0.40 x Terrain Height), eased under the room above the Indents
  floor (`room * tanh(law / room)`, room = height - `INDENT_FLOOR` 0.08 x authored); the bowl's own profile scales it
  (`tanh(INDENT_PRESS 1.5 x press)`, so a bowl's middle at full drive takes 68-90% of it and overlapping bowls ease
  toward it). The bowl's shape is the same on any land and only its depth scales: over half the land's height in a
  full-drive bowl, dunes included. Two laws were rejected: a share of the land alone sinks low dunes by a few
  hundredths, nothing to see; a press that saturates against the room flattens low land's bowls into shelves with sharp
  rims. Indents only lower the land (the camera floor never needs them), so they give way round the eye over a short
  reach (`INDENT_EYE_CLEAR` 0.25..0.75 world units), not Growth's 0.8..2.0, which leaves every start view's near dunes
  untouched. Never below 8% of the authored height (land never reaches the water plane; the water's edge never moves:
  zero on water, faded in over the shore band).
- **Growth Density** (`shockwave_grid_terrain_growth_density`, 0..1, 0.5 the usual) scales Growth's
  site cell by `growth_cell_scale` = 2^(1 - 2 x density) for both forms: fewer, wider mounds or spires toward 0,
  more and narrower toward 1. At 0.5 the scale is exactly 1, so the usual Growth is untouched.
- **Growth Region** (`shockwave_grid_terrain_growth_region`: Everywhere, Far Land, By Elevation; choices in
  `neon_lake_basin_options.BASIN_GROWTH_REGIONS`, the shader's `uGrowthPlace.y`): Far Land raises Growth only past
  the authored terrain's edge (`basinOutside`, in over `GROWTH_FAR_LAND` 0.05..0.40 of the basin), By Elevation
  weighs it by the Reaction Shaper's curve at the land's height (`reactionBiasAt`, the same table and cubic filter
  as the reaction's own bias). Everywhere weighs nothing (the branch is skipped).
- **Spire Glow** (`shockwave_grid_terrain_spire_glow`, 0..1, with `shockwave_grid_terrain_spire_glow_color`): the land
  Growth raised lights in the chosen colour on each hit. The light is the amount, times the hit (`terrain_forms`' third
  value through `SPIRE_HIT` 0.05..0.85, so songs' usual 0.3 between kicks stays dim and 0.45..0.75 on them reads
  bright), times how far Growth raised the point (`basinRaised`, eased, so the tallest light most and mounds less than
  spires). It goes into what is already drawn there: the vertex points, the contour lines, the ridge line and a share of
  the face, and into the bloom; a solid face colour alone drowned the lines. At 0, with Growth or React to Music off, or
  between hits, the shaders skip it. Tests: `tests/test_neon_spire_glow.py`.
- **Vertex Trace** (`shockwave_grid_vertex_trace`, 0..1, with `_vertex_trace_color`, `_vertex_trace_start`,
  `_vertex_trace_length`; owner `rendering/gl_programs/neon_vertex_trace.py`): hits send fronts of a chosen colour
  through the land's points and its contour lines (which stand in the points' rows), the water's points too where Water
  Shine leaves them.
  - **The order.** Every point has a place from 0 to 1, worked out in the vertex stage from where it stands on the bare
    ground, so land the music moves never changes it. Trace Start picks it, as the camera sees it and not by the world's
    axes: Left To Right is the card's own width; Front To Back and Back To Front run between the card's foot and the
    curving ground's horizon (`trace_horizon`; the flat plane's horizon stood far above it and half the run was never
    seen); Center Out is the distance from the middle of the lake's water over the ground; Random is a fixed scatter of
    each point's own place, the same every frame.
  - **The fronts** live in the frame runtime on the capture clock (`_advance_trace`, `ShockwaveGridFrame.terrain_trace`,
    at most `TRACE_FRONTS` 8): how far each has run and how deep its colour goes. The voice sets their pace (operator,
    18 Dec: "crawl during soft and speed up during high. Best linked to vocals or mids ... big swings are always
    wanted"): every front alive runs at the music drive's pace of the moment, from 18 s through the whole order at no
    drive to 0.6 s at full drive, by equal ratios (`trace_crossing`), so the fronts slow and race together with the
    singing. An onset launches one when it stands out for its passage (`trace_hit`: loudness on the fixed scale times
    how sharply it came; the bar rises from 0.22 to 0.47 with the passage's intensity) and the newest front has run 0.3
    of the order (`TRACE_GAP`), so a soft voice spaces them far apart. The hit gives a front its depth (0.2 easing
    toward 0.95). A stopped song's fronts finish at the pace they had.
  - **The music drive** (`heard_music.music_drive_target`, eased 0.25 s up and 0.4 s down by `advance_music_drive`; read
    only while the trace or a drifting sky runs) is the analysis spectrum's bands whose centres lie in the voice's
    range, 300 to 3400 Hz (`VOICE_BAND`; `raw_audio_scale.analysis_band_centres`), by frequency and not by a share of
    the bands, which moves with the block: at 512 samples the Low-Mid lane sits at 280 to 860 Hz and loses a vocal song.
    The voice is brought to the 256-sample reference block (a 512-sample block reads it 7 % higher:
    `MUSIC_DRIVE_BLOCK_EXPONENT` 0.15) and read on a fixed scale, 0 at 1.1 and 1 at 2.9 (`MUSIC_DRIVE_SCALE`), easing
    toward 1 above 0.8 so it never pins, and gated only by audibility on the absolute scale. Nothing learned from the
    track.
  - `tools/visualizer_replay/vocal_tracking.py` measures how the fronts' speed follows the recordings' vocal band. Never
    take the pace from the passage's intensity at launch: it sits high through most music, so the land is always swept
    and never crawled.

  - **The look.** A point takes the colour as the front reaches it and lets go over the tail (Trace Length). Fronts that
    overlap show the deeper, never their sum. The front's edge adds light to the bloom and swells the marks a little,
    both falling with distance, where crowded marks' lights added up to a solid block. Where Spire Glow lights the same
    mark its light stands and the trace's gives way.
  - With no front alive, at 0, or with React to Music off, the stages skip it. Tests: `tests/test_neon_vertex_trace.py`.
- Both are terms of the one height owner (`basinLandHeight`): vertices, normals, skyline, depth and reflections
  follow; zero on water, faded at the shore and with distance like the rest of the reaction.

**Their drives** are the terrain reaction owner's own (`ShockwaveGridFrameRuntime._advance_forms`, capture clock,
`ShockwaveGridFrame.terrain_forms`), on the fixed real-music scale only: the passage's intensity through an S-curve
(`forms_level`: nothing below 0.10, `FORMS_CEILING` 0.92 from 0.90), eased by Rise / Settle, with each onset's hit on
top (`forms_hit`: `audible` x `musical_emphasis`, in over 0.07 s, out over 0.30 s; 30% of Growth's drive, 45% of
Indents'). The hit alone is the third value, Spire Glow's. No learned level, no presence ratio, no spectrum: with only
these on the capture reads nothing but the passage's intensity. How little Growth stands on some loud songs is open:
`Docs/Tasks/Lake.md`. Off (amount 0 or React to Music off) nothing is collected, kept or computed. A frame nothing
drives tells the shader the reaction is off.

Contracts: `tests/test_neon_terrain_smooth.py` (GPU, with a control that takes the cross-fade away),
`tests/test_neon_terrain_forms.py`, `tests/test_neon_terrain_reaction.py`.

**An ungrown grid does not pay for the overlay.** A grid that never grew (`terrain["delta"] is None`) draws builds of
the same three sources with one `#define NEON_LAKE_UNGROWN` after `#version` (`neon_lake_basin_program.neon_program`,
programs keyed `"<name> ungrown"`): the origin is the constant whole grid and `basinGrown()` is a constant false, so the
compiler removes the overlay's branches, which cost about 11 % of a frame. Pixels are the grown build's within the MSAA
repeat floor.

## Glass, celestial body and light

Glass uses the shared Scene3D GGX/Fresnel material helpers. Vertex normals are central derivatives of the same
`basinSurface` displacement (cubic land, static detail, growth, old waves and bank taper), interpolated across the
surface. Four extra evaluations occur only for nonzero Glass strength/tint alpha on direct surface triangles;
ordinary point markers and mirrored passes do not evaluate them. Five bounded reflected directions
sample the authored sky and actual ray-hit Sun/Moon; roughness widens them. This is a procedural scene-environment
approximation, not photo capture, refraction or a new reflection target. Neon environment radiance supplies restrained
grazing highlights; optional body lighting uses the same material and coarse heightfield occlusion.
Zero-area raster normals use a finite zero-direction limit. Bare `normalize(0)`
can introduce one NaN emission texel that expands into a black bloom rectangle;
normalizing the geometric area safely prevents contamination at its source.

The existing `sun_enabled` key gates the selected Sun or Moon independently from sky intensity. Sun keeps vibrant
bands; the Moon uses authored phase and one of three looks.

**Moon Style** (operator, 17 Dec; `shockwave_grid_moon_style`, shown while Body is Moon) chooses how the Moon shows its
phase. All take every colour from the preset: Moon Colour, and the *air's* own colour (`basinAirColour`: the Sky and
Horizon colours with a little of the nebula's gas, brightest channel 1).

- **Disc** (the default): the whole Moon as the goal picture draws it. One even glowing face with **no texture**:
  craters, seas and relief were tried and refused ("really doesn't click with the style"), so do not bring them back.
  The shaded part is the air's dusk, near black at New and a luminous sliver when most of the Moon is lit. The line
  between the two is one clean arc through tips just inside the rim (`basinMoonIllumination`), not a globe's terminator.
- **Crescent**: only the light, never a dark side; sky and stars show where it is not lit, and it alone hides stars,
  casts rays and is mirrored. It is the disc less one round bite (`basinMoonBite`). As Moon Phase fills, the tips reach
  round toward each other; past half full the gap keeps its size and dissolves, slipping out over the Moon's edge while
  the rim closes behind it. A gap that shrank, or faded where it stood, looked like a pupil in an eye.
- **Eclipse** (22 Dec 2026, rebuilt 23 Dec, not yet accepted): a full black face with a lit edge that thins to nothing
  at both tips on the limb itself. The edge is a pale tint of its own rays' colour (`uMoonRim`: Ray Colour, or Moon
  Colour without rays), white only in a thin core where the crescent is widest. What it sheds over the black face is
  the sum of what every point of the lit arc gives, each as much as the crescent is wide there (`basinMoonSpill`), so
  the glow dies out toward both tips by itself: any mask or angle test drew a straight cut through the disc.
- **An eclipse's rays** leave the lit side: longest and brightest opposite the crescent's middle, weaker with the angle
  to either side, a faint rest downward behind the dark limb (`rayShare`). The picture's beams are one function of the
  way from the light (`eclipseBeams`, `neon_rays.py`), so sky and ground agree wherever they meet. The sky takes them
  in the last gather, and the black face stands before them. The ground's own surface shader takes them itself
  (`basinMoonlight`): they hang in the mist behind each crest, lie on what is turned toward the Moon, go on faintly
  through the air over the lake and are bent by its waves. Near hills on the lit side stand dark before the beams, and
  on near water a beam lies in the lake's own strokes, no flat sheet over both.
  An eclipse's ground always takes the smooth normal glass uses; on each triangle's own, the beams showed the mesh.
  Where path, waves and rays together are more light than fits, the brightest channel limits all three, so bright
  water stays the Moon's colour. Cut channel by channel it went flat grey.

**Moon Tilt** (22 Dec; `shockwave_grid_moon_tilt`, -90 to 90 degrees, 0 as before) turns the lit side round the Moon.
The rays and the glow follow it.

The Sun and the Moon are drawn as **round** discs wherever they stand in a wide picture (`basinBodyRay`); the true
sphere was stretched into a tilted egg off-centre. The place and the area are kept, and reflections and light still use
the sphere.

The Moon Phase slider (0..1) is operator-authored art, not real-world ephemeris,
local clock, calendar date, or orbital position. Its direction is resolved relative
to the viewing basis, so moving the scene or camera does not silently change a
selected waxing/waning crescent into another phase. 0/1 is New, .125 waxing
crescent, .25 first quarter, .5 Full, .75 last quarter and .875 waning crescent.
Optional orbital motion moves only the body, not the phase.

The whole lit Moon supplies soft emission: strong on the bright face and faint on the shaded part. Rim-only emission was
explicitly rejected as tube-like. The exterior halo starts at full strength on the limb, so no dark line parts the two,
and takes on the air's colour as it spreads. On the Disc it surrounds the full silhouette at every phase, New Moon
included: it leans toward the lit side but never leaves the shaded one, and a fine bright rim closes the dark side,
fainter the less of the Moon is lit. The Crescent's glow follows the crescent's own shape. Light Rays come only from
what is lit, in every style. Celestial Halo gates this emission, while its Intensity/Reactivity remain the single glow
authority. A bounded surface gain retains headroom through maximum reactive bloom; the exterior halo keeps its musical
response. GPU tests distinguish colour and emission, require positive surface emission, and cover New, thin and wide
crescents both ways, quarters, gibbous and Full. Neither effect changes orbit timing, reflection/light sampling, the
shared celestial body, Sun presentation, or authored controls. Both bodies have separate RGBA. XYZ and radius are art: X
is in basin half-widths and Y/Z/radius in scene units. Optional orbit is off by default, analytic on the existing
logical animation time around `(0, 0, -1.2)`; speed is revolutions/second. It does not affect the five camera keys or
outer geometry. The sky background is drawn continuously first, then the terrain's **real depth-only pass** erases sky
colour/emission in proportion to the same surface coverage/fade. Subsequent surface/sky-body passes use that terrain
depth, so distant stars or Moon/Sun are occluded by foreground land without creating a separate card-wide alpha band.
The translucent/glass surface retains its material appearance while **opaque terrain coverage** blocks the sky behind
it. Sun/Moon draw **after** surface colour as celestial background with LEQUAL at far depth, so the same terrain depth
clips both body and halo at the horizon. Their analytic sphere retains authored apparent pose, phase, orbit, reflection
and illumination; direct presentation no longer places an astronomical body in front of distant land merely because its
artistic XYZ is nearby. No additional depth target, mask or timer is created. **At infinity (2026-10-24, operator:
bodies must not change with the camera):** Position X/Y/Z is where the body appears from the fixed reference viewpoint
`CELESTIAL_REFERENCE` (0, 1, 2) in front of the basin; that gives its direction and, with Size, its apparent size. Each
frame `celestial_placement` puts it `CELESTIAL_DISTANCE` (40) from the real eye along that direction with a radius
keeping its angular size, so flying, dollying or panning never moves, grows or re-phases it and its light on the land is
effectively directional (the basis for scene lighting). Reflected body hits retain the authored land-volume
approximation. Near-camera visible-body attenuation still prevents an enormous disc without changing world lighting or
orbit.

The land hides the body's direct light from itself through `sceneHeightfieldVolumeLightOccluded`
(`heightfield_volume_glsl.py`); Light Rays are screen-space shafts (below), not a volume.

Every curated preset is the operator's to edit and never a golden of colours, values or pictures. A starting view is
judged on several card shapes, never one: the standard 420 x 280 card shows only the middle of what a tall one does
(`framed_aperture_scale`), and a very wide one less of its height. 420 x 280, 979 x 409, 2285 x 409 and 1300 x 750 cover
them; the body sits at infinity, so pulling back never brings it into view, turning or moving it does. The active
authored directory owns the catalog; the source shipping manifest lists packaging assets without overriding user
additions or deletions. Runtime positions compact those sparse authored ordinals, with Custom always trailing. Schema 12
moves the historical schema-11 Custom index 1 to the current trailing Custom before default/lender/preset resolution;
older retired nonzero selections also retain live art as Custom. The independent Custom snapshot and current authored
values survive. No runtime heuristic reinterprets a new experiment as historical Custom. Preset creation never
overwrites another slot; an explicitly authorized schema migration may update files while retaining current artistic
intent. Camera pose remains excluded from art presets. Behavioral and visual regression tests use independent,
test-owned settings, never mutable curated art.

The tests are listed in `Docs/TestSuite.md`.

## Continuous sky, terrain visibility and glow

The land's depth is laid first, a hair behind the land (`PREPASS_BEHIND`), and the sky, its body and its shafts' source
are drawn at the far plane only where no land stands, tested against that **same** actual terrain depth. The land covers
all it stands before (`basinDistanceFade` is 1): land that faded would show nothing behind it. The landscape, vertices,
glass, sky and celestial body must share one opacity/depth truth. A detached horizontal alpha strip, background
wallpaper showing through opaque mountains or far geometry glowing after its surface faded is a regression. No second
render target, geometry authority, body mesh, timer or opacity control is admitted.

Glow controls sit beside what they light: **Surface Glow**, **Ridge Light Response** and **Water Line Glow** (colour and
strength), **Celestial Halo** (Intensity/Reactivity), **Light Rays** (Strength/Colour), and **Starscape Beat** with Star
Glow Intensity/Reactivity/Colour. Both glow colours mix in by their alpha, so alpha 0 is the earlier look: the water
lines' emission moves from their ripple palette toward Water Line Glow, scaled by its strength (1 is the shared Surface
Glow, and nothing glows while Surface Glow is zero); beat stars move from the Stars colour toward Star Glow Colour, in
the sky and in their emission, with their brightness still from Star Glow Intensity. Spec-owned conditional controls are
hidden when their prerequisites are off, retain their saved value while hidden, and reappear on re-enablement. The
optional Celestial Rim Vertices use sparse antialiased marks on the lit outer rim only. Fixed angular slots fade
additional marks smoothly during resize; there is no second mesh, surface lattice, phase or glow owner.

### Clouds and nebula

Both are optional and react to the music only in their drift (below); with the sky off they draw nothing. They come from
the shared sky library `rendering/gl_programs/scene3d_sky.py` (lattice noise and octave sums on the Scene3D integer
hash, `skyClouds`, `skyNebula`, each with a CPU mirror proved equal on the GPU), so another 3D mode can take the same
sky without copying it. **Volumetric Clouds** replace the flat cloud bands while on: Coverage, Softness, Scale, Opacity
and Drift; their look is below. **Nebula** (after operator reference photographs: the Bubble and Veil nebulae, a
cyan-cored nebula with red filaments, soft violet star clouds) is emission gas in regions with dark space between them,
gathered toward the sky the card faces above the far shore: warped, billowing gas that burns from **Nebula Rim Colour**
to **Nebula Core Colour** and toward white at its densest, ridged bright **Filaments** (soft gas at 0, thin strands at
1), and **Dust** lanes that absorb the stars and sky behind them. Intensity, Detail, **Position** (where around the sky
it sits) and Drift complete it. Highlights roll off rather than clip, and the octave sums turn each octave against the
last so the lattice never shows as blocks. Inside a nebula the ordinary star field crowds (up to three times as many
stars) and takes on the nebula's colours. Drift runs on its own clock (`ShockwaveGridFrame.sky_drift_time`,
`advance_sky_drift`): the animation clock, run up to 30 % faster at full music drive (the voice, as Vertex Trace's pace;
`SKY_MUSIC_DRIFT`, operator, 18 Dec) and never slower, so silence drifts as authored. Cloud drift slides the cloud
plane, and **Nebula Drift** streams the gas along its own bands, folding as it goes (at 1 two thirds of a degree of sky
a second; the bands keep their place, the patches round them follow at a quarter of the pace, the threads run a little
ahead). At zero the sky is still, and no drift asks for frames on its own. The shaders get this clock as `uSkyClock` and
the drifts as paces on it (`steady_clock.py`), and each octave of the noise asks for its own share of the way, so the
sky moves as finely after months as at the start.

**The gas's look:** bright ropes glow into the gas round them, threads burn where they cross a rope, the lanes between
are darker, and fainter streams run beside the main band over the rest of the sky (operator: it "shouldn't feel so
limited in area"). Each star is a little warmer or cooler than its neighbours, and the few great ones have a wide glow.

**The clouds' look.** They bend along a slow swell of their own, so their edges curl into billows. They run down to the
land's own skyline (`basinHorizonElevation`, the same march the horizon glow uses, done once a pixel), so no bare band
stands over the far hills. Light: two looks toward the Sun/Moon say how much cloud stands in its way, thin cloud before
the body glows, and the Cloud colour leans to the body's round it. Shadow: the sky's own colour and the horizon's, with
a little of the Cloud's (a darkened Cloud colour alone turned brown). A star behind a cloud fades faster than the
cloud's own thickness, since it is far brighter. The light shafts take the same density (`skyCloudDensity`), so cloud
before the body thins them where it is seen to.

**Cloud Threads** (`shockwave_grid_cloud_threads`, 0..1, 0 as before; 23 Dec, not yet accepted) draws the clouds out
into long level banks of fine threads, low over the land with a clear sky above. In the lake's mirror a bank is only
its soft body: mirrored threads read as scratches on the waves.

**Changing a sky effect:**
- Judge it on the card, not in a view of the whole sky: what filled the lab's frame showed only a ragged edge in the
  card's narrow sky. Gather it toward the sky the mode frames and give the author a position.
- Never clip an emission field flat: highlights that end in plateaus show the noise's lattice as blocks.
- A burst needs a tiny intense core, long thin spikes and a broad faint halo; a fat core in a wide sheath turns into a
  white blob under bloom.
- Light Rays need a source of their own: rays gathered from all the light in the picture smear every bright line. What
  breaks the source makes the rays (peaks, clouds), so it stays a disc with a modest corona, and Ray Spread widens it; a
  broad bright glow reads as one haze.

**The shoreline** (`rendering/gl_programs/neon_shore.py`, R-298). The land is painted in square cells; moving water that
followed them beside a lit shore showed sharp blocks. Three compute entries of the native core turn the painted land
into one image (512 x 512 over the grid): the signed distance, in cells, to a smooth shoreline, above 0 over water. The
shoreline's light, Shore Glow, the rings, the waves and the land's foot all read it, so they always agree. It is worked
out again only when the land changes (the record's `shore_ground`), never for the music.
- The curve stays within `HOLD` (0.4) of a cell of the painted contour, so islands, coves and two-cell inlets stay. Land
  painted lower than the visible shoreline is water: its own square edge is no shore.
- The waves settle over the last cell before it (`SHORE_WAVE`) and the land rises over the first 1.2 cells behind it
  (`SHORE_FOOT`). A small island so stands low; the operator prefers it (17 Dec: "it is fine being a bit
  more subtle as you made it").
- A grid grown with Extend traces its shore at its own spacing, a hair (under 0.005 of height) from the smaller grid's.
- Past the authored origin the land rises over its own stored height instead (`FAR_BANK`), so growing the grid moves no
  far hill.
- The Studio's terrain brush picks and draws its ring on the same foot, before the curve's smoothing
  (`neon_terrain_surface.scene_surface`).
Tests: `tests/test_neon_shore.py`.

**Rain on the lake** (`rendering/gl_programs/neon_rain.py`, `neon_struck_water.py`, 22 Dec 2026, a candidate). With Rain
above 0 the water is a simulated surface ([N6.1](../Tasks/Design/N6_1_Surface.md)): drops strike it, their rings run
out, cross and come back off the shore, and each beat lands as a large drop. Strikes that stand up are crowns, no two
alike, most of them low and soft. The lake's calm-evening glints and Water Lines' ripple shimmer rest under rain, and
mist lies over the far water. At 0 none of it exists: no field, no draws. Tests: `tests/test_surface_field.py`,
`tests/test_native_neon_lake_program.py`; on the GPU `native/core/python/surface_field_check.py`.

**The sky the lake mirrors** (`rendering/gl_programs/neon_sky_map.py`). Making the sky again for every mirrored ray
costs up to half a frame on rough glass. So one compute entry of the native core draws it for every direction into a 256
x 256 map (octahedral, its edge folded onto itself), and the lake reads the map. It is drawn again only when what it
shows changes: the record's `sky_map` number, made of the sky's settings and the drifts in steps under a tenth of a map
texel, so a still sky is drawn once. The Sun and Moon are still worked out per fragment, sharp, in front of it.
Liberties, each too small to see: the mirrored horizon's dusk is the one seen from the lake's middle just over the
water; the mirror shows the gas's broad body without its threads (drawn in full they broke into marbled streaks on
curved glass); beat stars are not mirrored.

**Light Rays** are screen-space light shafts (`rendering/gl_programs/scene3d_shafts.py`, `neon_rays.py`), never a volume
of haze. With rays admitted (body on, Light Rays on, Ray Strength above 0) the scene target has a shafts attachment;
after the body a sky pass (`shaft_source`) draws the light's source (the disc and a soft glow round it widened by **Ray
Spread**, dimmed by volumetric clouds in front) into it at the far plane, so terrain and water left in front leave it
out. `shockwave_grid_values._shaft` places the body on the card through the frame's `BasinView` (no light while it is
behind the camera): reach from **Ray Length** (short beams to the whole card), colour from **Ray Colour** times its
alpha, Ray Strength and `RAY_GAIN`. Two half-size gathers run toward the light and the composite adds the rays only
where the scene drew. Rays off leaves all of it out. **Separate Beams** (22 Dec; `shockwave_grid_sun_rays_beams`, 0..1,
0 as before) parts the light into single beams that slowly come and go (`uBeams`, `SHAFT_DRIFT`), and lets them carry
over the land and water before them (`BEAM_THROW`: a mean of the whole way to the light ends at the skyline, because the
land gives none). **The gathers' taps** stand the same share nearer the light each time, and the second gather fills one
step of the first exactly (`fine_reach`). Taps evenly apart leave gaps near the light, seen as rings and as bars across
the rays.

**Beat stars** peak as diamond starbursts rather than dots: a sharp diamond point, four spikes that taper to nothing
inside a faint sheath, a soft halo and, toward the top of **Star Size**, four shorter diagonals. Star Size sets how far
the spikes reach at the peak (a small diamond at 0, about 36 px spikes at 1), and the burst draws back in as the star
fades. Each star swells in over `STARSCAPE_BEAT_ATTACK` (0.2 s) instead of switching on, so one beat's stars rise while
the last beat's fade. A burst shows by the lesser of its own star's and the pixel's clearance of the solid Sun/Moon, so
a hidden star's spikes never reach out past the limb and a visible star's spikes still pass behind the disc.

Beat-star admissions use the existing onset ring, sample panoramic stars within the **actual projected framed sky**,
select three spaced star cells per admitted event, and decay on the single logical frame clock. The onset floor is
`STARSCAPE_BEAT_MIN_STRENGTH` (`neon_starscape.py`; the operator had it eased twice). Selection spans upper, middle and
lower sky bands with event-driven horizontal/vertical strata, rather than a shallow row near the card's top. Up to eight
recent beats keep their three stars (24 cells); once six newer beats have theirs, an older beat's stars fade over 0.6 s
instead of vanishing. The onset ring remembers events for `SHOCKWAVE_EVENT_MEMORY` (6 s, up to 48) so the stars' tail is
never cut; the water and the land draw only events younger than `SHOCKWAVE_LIFETIME` (3.8 s), each eased to zero
strength from `SHOCKWAVE_FADE_OUT` (3.2 s), and every one the admission gap lets live (`SHOCKWAVE_CAPACITY`), so a wave
fades out and is never dropped while it shows (N5.5: the land's slower ground roll was cut at 3.2 s). Up to three
candidates per star prefer clear sky around the visible body and authored terrain; coarse terrain checks are bounded and
cached by star/view/terrain, independent of event age. This admission preference creates no depth readback. Canonical
camera/fit inputs are required; there is no alternate tilt-only projection. Terrain and solid celestial coverage still
mask hidden stars. The terrain coverage pass erases both sky colour and star emission, so transparent terrain materials
cannot leave hidden stars feeding bloom. Sun/Moon are also celestial background: the same depth coverage hides them
behind land and water regardless of material alpha. Their authored analytic spheres still govern apparent pose, phase,
reflection and lighting; they must not be composited as foreground lake objects or revealed through zero-alpha/glass
surfaces. Moon/Sun halo reactivity consumes already captured midband/onset signals rather than introducing a new vocal
detector. A smooth bounded drive retains pulse contrast at high Reactivity instead of pinning most musical frames at a
hard gain ceiling. Beat stars and their bloom are suppressed behind the solid Sun/Moon disc, including the Disc Moon's
shaded part, using its same analytic limb coverage; a Crescent hides only what it covers. Hidden/transparent bodies do
not carve starless holes. Whole-surface Moon emission follows its lit and shaded parts, with a subordinate same-colour
rim. The orbit-speed setting admits 0..0.025 revolutions/s. Nothing about these authored settings creates new per-frame
Settings polling or new DSP. At **large** cards star-peak brightness/shape and Moon/Sun **reactive modulation** need
clear presence without amplifying unrelated terrain/shoreline glow. At **small** cards crowded vertices/overlapping
bloom need physical viewport/DPR-aware antialiased point coverage and readable glow, **never random population thinning,
a blanket glow increase or edits to authored preset values**. The viewport-scaling behavior must derive from the actual
card/render-target dimensions within the existing SceneTarget and mode-owned presentation path, maintain continuous
results across resize/zoom/aspect, preserve canonical glow/density input authority and avoid per-frame mesh rebuilds or
unrelated-mode costs. Any reopening is admitted as a new `Current_Plan.md` item with its own size examples and hands-on
GPU visual acceptance criteria.

## Landscape camera, clipping and terrain skyline

Neon Lake uses the shared framed physical camera (`core/settings/framed_camera.py`, spec
`core/settings/neon_lake_camera.py`; operator: EB's camera controls are the standard for framed 3D). A real eye orbits
the basin centre `(0, 0, -1.2)` at 3.6 (Scene Scale dollies it), pans by translating, flies with W/A/S/D (Q/E yaw,
Shift+W/S pitch), moves by Camera Position and resets with R. Turn spans **-0.75..0.75** (saturating, never wrapping);
tilt **-0.15..0.70**: 0 is a level horizon, negative looks slightly up (`TURN_RANGE` / `TILT_RANGE` in
`core/constants/neon_lake_world.py`). What keeps the eye out of the scene is collision, not a pose clamp: the floor
under the eye is the highest drawable surface within `_COLLISION_RADIUS` (0.08, twice the 0.04 near plane) of it, so no
near-plane corner can dip under a slope beside the eye (`tests/test_neon_lake_camera_limits.py`: 27 extreme poses pushed
down over a spiky test terrain; with radius 0 it fails). Camera Field of View (20°..62°) is the lens; Auto Rotate sweeps
the view back and forth across the turn range, easing to a stop at each end; Camera Position is the shared editor, with
the basin's water-level outline drawn in its eye box. The eye, not the pose, is bounded: inside a box around the basin
and at least 0.05 above the land or water under it — the heightfield cell maximum times Terrain Height with detail, the
music's actual Terrain Reaction lift, the lake's ripple crest, and the continuation from the basin edge down to the
rolling ground. Settings and flight bound with the nominal 16:9 width; the renderer re-bounds over the card's exact
width. Pan keeps only a loose composition envelope. The live camera is separately owned; preset starting metadata is
only a seed.

The overscanned surface can cross the camera near plane under admitted views. Its shader
emits a homogeneous clip position and relies on hardware clipping rather than dividing
before clipping. Surface triangles, glass normals, point markers, skyline and celestial
apparent position must agree with the same projection/scene pose, including extreme zoom/aspect.
No second mesh or renderer is permitted to hide holes.

**Terrain to the horizon.** The land never ends: past the authored grid's continuation it settles into broad far hills
(`FAR_HILLS`) and the whole distant world curves away gently (`DISTANT_CURVATURE` per basin uv squared past
`DISTANT_FLAT`), so the horizon line is a real terrain/sky tangency in every direction while land reaches tens of units
out. The overscan mesh reaches `FAR_OVERSCAN` (12/12/8/20 basin uv left/right/front/back) with cells growing with
distance (about 13.7k vertices), the far plane is `FAR_PLANE` (120); coverage never fades (faded land floats over sky
once the eye roams), only detail and glow settle into the haze (`basinDetailFade`). The CPU mirrors
(`neon_terrain_extent.far_hills`, the Studio brush's `neon_terrain_surface`) share the constants. Past the grid, glass
takes one environment sample and land is lit unshadowed (that far land is most of the screen).

The **main mountain skyline** uses depth-tested land geometry offset narrowly in
screen space against the real surface depth; water is excluded and its **lake shoreline**
is independent. Do not reintroduce projected highest-column scans, grazing-angle paint,
general wire edges, billboard strips or a separate remote rim. The **distant** horizon
is the tangency of the same convex distant terrain. Its highlight inherits the
editable Ridge/Shore Colour and has a physical-pixel Horizon Thickness control;
zero hides the highlight while retaining land/body occlusion. Detail and emission
fade before the finite outer edge, but distant coverage/depth remain. A detached
magenta/blue ring, floating oval, flattened extension, wallpaper-alpha seam or remote
geometry edge is not an acceptable skyline. Compare physical GPU frames from multiple
camera angles, zoom scales, card aspect ratios and Glass+Vertices surfaces. Maintain the
accepted mountain and lake contours while repairing the far-right horizon. Compilation
alone cannot establish visual correctness; approval requires agent review of rendered
pixels or operator acceptance.

The lifted copy belongs at crests alone. Each point looks over the land behind it, along its own column of the screen
(`basinColumnAway`), until that land has risen past the lift (the point lies on a face: its copy is pushed behind and
fades) or fallen away (a crest: the line stays). R-297 holds how the line once swelled into solid patches.

## Runtime lifetime and proofs

Settings opens only after the active display generation retires. A Settings -> Neon Lake -> Settings sequence retires
cleanly, also after the generation was frozen by the GC policy; the strict Python-owner destruction barrier stays, and
no mode gets its own Settings timer or a bypass for the display owner. `Docs/TestSuite.md` lists the proofs. A change
of look or response is proven on real recordings, before against after (`Docs/Guides/Visualizer_Proofs.md`), across
horizon, card sizes, loud and quiet passages and vocals without bass washing them out.

## Terrain brush

The authored heightfield is painted on the Studio's live preview with the shared brush instrument (`ui/studio/brush.py`;
`Docs/Reference/Visualizer_Studio.md` §3). The Sun / Moon is dragged itself on the preview in the Studio's Sun & Moon
workspace (`ui/studio/shockwave_grid_adapter.py`, `body_handles` / `place_body`): the camera's ray through the pointer
is its new direction from the fixed reference viewpoint, and Position X / Y / Z follow in one edit. Its distance, which
only sets how large it looks, is kept; where a slider's range ends first, the nearest distance inside it is taken and
Size keeps the body as large as it was, and gets its own value back with the distance. How a stroke paints is one owner,
`rendering/gl_programs/heightfield_brush.py` (Raise, Lower, Flatten, Smooth, Water; Smooth eases each land cell toward
the mean of the land around it, as the dab found it, so blocky, sharp land rounds out without rising or sinking as a
whole, and water and land stay as they are (operator, 18 Dec); radius in grid uv, strength, falloff, flatten height;
dabs every 0.15 radii along the path, so pointer speed never changes a stroke; exact-zero water only from the Water
mode). A pointer is picked on the drawn ground through the frame's production framed camera: the ray from the eye meets
the CPU mirror of the drawn land (`rendering/gl_programs/ neon_terrain_surface.py: scene_surface`, the mirror of
`basinCurve` / `basinLandHeight`: the smooth cubic land at the scene's Terrain Height, without the music's reaction or
fine detail), so a hill hides what is behind it. During a stroke points are picked on the ground as it was when the
stroke began, or a raised ridge would catch every next point on its face and climb toward the camera.

**All visible land is paintable.** Land the scene draws past the stored grid (the continuation and far hills) has no
cells to paint. A stroke there grows the grid under it through the extend owner (`neon_terrain_extent.grow_heightfield`;
whole `GROW_STEP` = 16 cells, square, toward the brush, the axis that needs less padded toward the horizon;
`MAX_GRID_SIZE` 257). The growth is **invisible**:

- The record keeps its **authored origin** (`origin: [column, row, cells]`, `heightfield.heightfield_origin`; the
  whole grid by default, so every shipped terrain loads exactly as stored). The generated landscape belongs to the
  origin: the continuation, far hills, distant curvature (`basinDistantDrop`), the fade of detail and glow, the
  waves' and ridge energy's reach, the shoreline's domain and the mark lattice are all measured from the origin's
  edge and read only the origin's own cells (`uTerrainOrigin`, `basinOriginHeight` / `basinOriginCurve`).
- Cells past the origin are an **overlay** on that landscape. A grown cell stores the height the scene drew at its point
  (zero where it drew water); the scene adds only the cell's delta (stored minus generated,
  `neon_terrain_surface.terrain_delta`, a second R32F texture `uTerrainDelta` that exists only for a grown grid),
  smoothed by the land's own cubic. An unpainted growth therefore draws the generated landscape itself. A cubic through
  seeded samples cannot: the generated land has creases along every edge cell's extrusion, and a cubic of stored seeds
  softens them visibly.
- Past the grid's edge the edge's delta eases out over `CONTINUATION_DESCENT`, so paint never ends in a wall.
- The triangles split finer (to the tier's own cell) only under the **painted tiles** (`overlay_fields`' `painted`: each
  16-cell square of the grid within 2 cells of a painted cell, `painted_tiles`; never one bounding box, which refines
  everything between two far corners): a finer mesh draws the generated land's creases more exactly, which is a visible
  change, so an unpainted growth keeps the very same mesh. The split is crack-free (a lattice cell's steps along an axis
  depend only on its column or row, so a split and an unsplit neighbour's counts nest and shared edges take the finer
  side's; `neon_lake_basin_mesh._grown_mesh_vertices`) and the marks never move. Both sides must place a shared point by
  the same share, `a + (b - a) * (k / n)`, never `(b - a) * k / n`: 2/8 and 1/4 are the same float, the products are
  not.
- Whether a point is exactly zero (water) is decided on an exact read (`texelFetch`), its height on the filtered one: a
  filtered read beside a cell that is not zero is not exactly zero.
- The built mesh lives on the graphics card alone; the program keeps its handle, never the vertices.
- The camera floor is the generated bound exactly as before; only painted cells can raise it. The authored summit
  (`maximum`, the Reaction shaper's right edge) ignores unpainted cells.

`tests/test_neon_terrain_growth.py` holds every preset to an invisible growth, with the authored Extend as its control.
A density by distance from the eye is not taken: the mesh does not know the eye (it flies anywhere in its box, so far
paint can be seen from close by), and a view-dependent mesh would rebuild and pop as the camera moves, which the
one-active-mesh rule forbids. Land painted past the origin is far land: it keeps the continuation's simpler look (no
shoreline line or wet fringe, detail and glow fading with distance); **Extend Toward Horizon** turns the whole grid into
ordinary authored land (and so moves the generated landscape's start). Past the largest grid's reach the brush refuses
out loud (`Visualizer_Studio.md`, Brush).

## Layered water

Water is a layer of its own, whatever the land's surface style. **Water Shine** (Waves bucket, 0..1) mixes a tinted
body under a rippled mirror of the real visible sky into the water fill (Fresnel: dark looking down, bright at grazing
angles, so the Sun/Moon at infinity glint in it) and adds that mirror to emission. Its ripple normal scales with Water
Detail (0 = a still mirror; nothing else moves with the clock). Vertex marks belong to land: on water they fade out by
Shine 0.6, the resting water curves fade (event crests stay whole), mirrored land marks thin, and a passing crest
lifts the body itself in its palette. Waves keep travelling along
water that leaves the grid as a stream (`basinSurface`), easing out toward the horizon, so a channel painted to the
edge reads as flowing water rather than a flat dotted plain.

**No splash bursts:** the operator rejected droplet bursts as out of place and uniform; the lake's gentle movement is
the wanted water motion. Stage onsets for stills with `tools/neon_lake_capture.py --event`. The soft crest cap is
`WATER_PEAK` (`core/constants/neon_lake_world.py`; the camera floor's ripple allowance follows it), high enough that
full-height authored waves do not flatten to one crest.

### Water Swell (2026-12-23, not yet accepted)

**Water Swell** (Waves bucket, `shockwave_grid_water_swell`, 0..1, default 0: no work and the water as before) gives
the lake waves of its own that the music drives. Shape: `rendering/gl_programs/neon_swell.py`. Hearing:
`widgets/spotify_visualizer/neon_swell_runtime.py`, handed over as `WaterSwell` in the frame's state.

- **The passage is the sea**: six crossing trains of long waves. Its height reads the loudness itself on a fixed
  scale (`SEA_LOUDNESS`), not `PassageIntensity`, which is full all through a loud chorus.
- **The voice is the chop** and shows in the Sun / Moon Path, along all of it: a wider core, glints far out to both
  sides, and glitter. It rests at the path's quiet look and is never held at its top.
- **A hit is one ring** near the path. Its height is the hit's strength. Its front is steep for a snare's crack and
  soft for a kick's thump, the steeper the more sudden the jump (`HIT_FRONTS`). It is seen because its shoulders mirror
  the Moon a second time beside the path (`struck` in `basinSwellPath`), and the small waves and glints beside it hush
  while it passes. On calm water fainter crests trail it. Just struck it is a soft gleam, strongest where it is
  steepest (`lamp`); strokes in so narrow a band were bars. A hit's second, stronger sound raises the ring by degrees
  (`RING_GROWS`), and its light goes out evenly all along it, a little before the ring does.
- **A ring on a running sea** (`SWELL_RING_SEA`) is one swell without troughs, whose far walls caught the light too and
  made it the two edges of a pipe. It stands higher, lays the waves behind its front flat (`SWELL_RING_OVER`), and an
  older ring close before it gives way. A strong one lives long enough to reach both ends of the lake
  (`SWELL_RING_LIFE`). Where it crosses the path the strokes are thin, short and few on a soft gleam, and lie further
  apart so the path keeps its light: whole ones stood there like the rungs of a ladder.
- **No hump comes back.** How high a crest stands along its length, and how it bows, is the crest's own and moves on
  from each to the next. Tied to the place, the same hump stood at the same spot all through a loud passage. The lake
  also begins at another water every time (`LAKE_STARTS`, told by the capture clock, so a replay is the same).
- **The lake has its own clock.** It reaches the shaders as whole ticks (`steady_clock.py`), as the scene's does: ask it
  for a pace (`clockSwings`, `clockRuns`, `clockTurns`), never for the time, and send noise that runs through
  `basinRound`. At rest it runs on slowly (`IDLE_PACE`), and a loud passage runs it faster than a quiet one (`PACE`), so
  where the waves stand is the song's own. A stall or a park moves no water.
- Waves and rings are seen only by the light on their slopes; nothing about them glows by itself. Near the viewer a
  lit slope is drawn as the thin crossing lines of its ripples (`basinGlintLines`), which the path is made of too. The
  lines' rows are unevenly spaced, long and thick: evenly they were a window blind.
- Behind the dark limb nothing is lit at rest. In music the faces of its waves mirror the Moon and the glow round it,
  only what they show beyond what flat water would, as much as the passage and the voice drive (`mirrored`), so swell
  and voice are read there too.
- No part of the picture is darker in music than at rest: what a ring takes from the path, the voice and the sea give.
- Height and slope come from the same sums, so the mirror, the path and the faces agree with the mesh. Only what
  changes slowly along a crest is left out of the slope (a train's groups, a ring higher here than there).

The lake moves at rest, as every preset of this mode does, so idle is drawn at the full rate.

**A still lake has builds of its own** (`still_source`). Without Water Swell and without an eclipse's rays the land's
stages are drawn from builds that hold neither: code that is only skipped still costs a few percent of a frame.

**The lake is as solid as its colour (23 Dec, every preset).** The depth prepass lays a dark bed under the water, as
solid as Water Colour's alpha and never more than the land beside it covers (Floor), so Water Shine never lets the
desktop through.

### Reactivity calibration

A hit counts fully at onset magnitude 1.0 (`SHOCKWAVE_HIT_MAGNITUDE`), near the recorded p90; Oscilloscope keeps its own
accepted scale. Beat stars keep the newest `STARSCAPE_BEAT_HELD` beats lit, up to 8 fading (24 sky slots): with 1-4
admitted beats a second, fewer held beats displace every star within about a second. Their brightness runs from a
visible floor at the admission strength to full at strength 1.2, so a big hit stands out. Strength stays
volume-dependent by design (the fixed loudness scale).

## Goal mocks and the controls they added

The operator's goal mocks `references/NeonLakeGoalPreset1.png` (portrait) and `references/NeonLakeGoalPreset3.png`
(landscape), each low and high react, are what Presets 1 and 3 aim at. Compare with `tools/neon_lake_capture.py` at
the mock's panel size (722x1086 and 1419x548; the framed aperture grows with card height, so compare at one size).
The gaps left against the mocks (whole-scene high-react look, net hue, dot field, far-shore line) are enhancements.
Four controls came from that work, each drawing nothing at 0:

- **Depth Scale** (Surface): vertex marks and ridge lines grow toward the camera, from their authored pixel size at
  `BASIN_DEPTH_REFERENCE` (2.4) scene units to at most `BASIN_DEPTH_GROWTH_MAX` (3x).
- **Shore Glow** and its colour (Glow): light along the visible shoreline in screen pixels, a short lip up the bank,
  swelling with ridge energy; colour mixes in by alpha over the shoreline palette, its bloom follows Surface Glow.
- **Sun / Moon Path** (Water): each small wave whose slope turns the body to the eye lights, over a soft sheen
  (`basinWavelets`, `basinWaterGlint`); waves finer than a pixel light in rows of the finest that can be drawn
  (`basinSparkle`). Rained water keeps the older column of streaks. Nothing without a body.
- **Contour Lines** (Surface): the range's wireframe, rows of constant depth (`LAND_CONTOUR_SPACING`) draped over the
  raised land beyond the basin's near edge; vertex marks give way to them there.

**Water Reaction** (Waves, no work at 0) is how loud music reaches the lake. The display bars are no good for it: after
AGC and Height Scale the midband sits at or above 0.95 for 72-75 % of every song, so loud and usual passages drew the
same lake. It reads the admitted waves instead (`shockwave_music_drive`: their fixed-scale strengths over the last
3 s, compressed, swung 40 % by the newest waves' light) and drives a glowing net of two crossing ripple families, a
slight lift of the water, shore, shore glow, rings and path, and the ridges' breath in place of the pinned midband.
`tools/visualizer_replay/neon_lake_music_response.py` measures it; `tests/test_neon_water_reaction.py` holds it.

Traps, each found by eye:

- The mirrored land's horizon march must skip water cells: counted as land at rest level, they made a swell trough
  mirror "land" all round it, a dark blob mid-lake (`tests/test_neon_water_layers.py`).
- A ridge's skyline lift is never more than 1.45x: it is a screen shift of the whole land, and a wider near ridge
  exposed the lifted copy over a dune's own face as a solid molten lobe. The lifted copy lies behind the depth its own
  face reaches over the lift. At Depth Scale 1, thickness 3 and a grazing view over dunes some exposure remains.
- Splitting the whole mesh for smooth near ridges cost 0.5 ms at 1300x750; only the band in front of the basin
  (`BASIN_MESH_FINE_ROWS`, `BASIN_MESH_SUBDIVISION`) is split, and every vertex mark stays a vertex.
- Beat stars are chosen once per beat and keep their sky direction; chosen per frame they travelled with the camera.

## Water Lines

Operator: the water's edge and face lines can be hidden completely. **Water Lines** (`shockwave_grid_water_lines`,
Water bucket, 0..1, 1 = as authored) scales the fragment program's `uWaterLines` (face, edge).

- **Face lines:** the wave curves, the ripple network, the rings from every shore and the sheen hairlines, over the
  water and its wet fringe, with their glow and their reflections; Water Reaction's net is face lines too, both its
  thin cores and the soft light beside them (with either kept, a driven lake at 0 still read as a grid).
- **Edge line:** the shoreline and Shore Glow.

At 0 those are skipped by branches on the uniform and the mirrored-line draw is not issued. What stays: the water's
colour, reflection and mirrored land, shine, the Sun / Moon path, the crest wash, Water Reaction's flat lift of the
lake and every land line. `tests/test_neon_water_lines.py` holds it.

## Water improvements still wanted

Three new capabilities the operator authorised and deferred are listed in `Future_Work.md`: taller water with a
connected splash, a water-height brush (raised water that stays water, not land), and a water-edge glow (Shore Glow
covers flat water only).
