# Transition effects

All effects use the canonical transition catalog, Settings activation and Random-pool controls, an immutable
request/run, and the existing inline Quick render host. They share the current monotonic run; none adds a clock or
changes Visualizer cadence. Activate an effect in **Transitions -> SETUP**, then select it and configure its options.
Activation and Random-pool membership are separate controls.

`rendering/transition_registry.py` is the catalog authority. Tables and named sections in this reference describe
effects/options with specific contracts; they are not a second exhaustive membership list and must not encode a fixed
transition count. Registry-derived Settings/tests/tools discover the current set.

## Expanded effects

What is activated, what is in the Random pool and every option's start value stand in
`core/settings/default_settings.py` alone and change with the operator's word. Tendril Reveal was rejected and is fully
retired: it has no registry descriptor, Settings surface, renderer or shader, and stored Tendril state is removed by
canonical transition normalization. Melt is accepted as it is: the photograph itself melts from a chosen origin under
gravity, without the rejected detached droplet bodies or ray-marched pseudo-volume. All landed transitions are
operator-accepted (2026-10-12); the reference appearance checks apply only to new work or a concrete regression.

| Effect | Appearance | Controls |
| --- | --- | --- |
| Glass Shatter | Seeded closed beveled prisms depart geometrically offscreen. Screen-space destination transmission, refraction, dispersion and sheen make the glass material independent of the printed source face. Optional **Shards Collide**: shards that meet in flight (on screen, before 0.80) bounce off each other with a spin kick, at most about a quarter of shards per run. Optional **Shards Break Again**: shards crack into two or three convex pieces in flight — on collision when Shards Collide is on, otherwise about 30% of shards at a random moment. A split piece can crack once more — shortly after an impact with collisions on, otherwise 30% of split pieces later in flight. All of it is solved once per run at build time; every piece still leaves the frame. Shards whose flights would pass through each other on screen get small constant depth offsets (within +-0.25, ramping in at launch; crash partners share one, split pieces keep their parent's), which cuts on-screen intersections by ~80% (93% Center Out) for ~7 ms more per-run build on COMPUTE at 95 shards (~15 ms at 180) and no per-frame cost. | Direction including Center Out, 24–180 shards, depth, thickness/transparency/refraction/dispersion/sheen 0–1, collide/break-again, duration |
| Exploding Tiles | The picture is blown apart by a blast. Cracks race out from the blast point along the tile grid; the wall domes at its heart and, in the last part of each tile's wait for the shock front, gives a low shudder (about 2.7-5 Hz, neighbouring tiles nearly together, hardest near the blast); at the detonation (9% of the run) a flash and a shock front release each tile with an impulse. Tiles burst outward and toward the viewer, then drift, tumble and fall, dark grey stone tinted toward the photograph's most used colour, briefly white-hot near the blast and lit by the fireball, which also glows on the new photograph. Sparks stream from the front; the tiles cast soft shadows on the new photograph and the unbroken wall shadows its own edges. Center Out blasts near the middle; a direction blasts from the opposite edge or corner. | Direction including Center Out, 6–48 columns, depth (toward the viewer), thickness 0–1, force 0.5–2, Anti-aliasing, Bloom, Bloom Strength and Motion Blur, duration |
| Directional Pixel Accretion | Destination micro-tiles translate along one event direction, then settle in sequence over the source. Slight temporary height and oversize give the landing front depth. | Eight directions or Random, physical tile size, travel, duration |
| Melt Drip | The photograph melts, starting at a chosen origin (Top Left, Top Center, Top Right, Center Out or Center In; Random picks one per run). A seeded melt-time field reaches each point with an irregular boundary; melted paint sags with accelerating weight, runs in soft viscous drips, smears and thins until the new image shows through, and casts a soft shadow onto it. Points the melt has not reached stay the untouched source. | Origin, detail, depth/gloss 0–1, duration |
| Page Curl | The old picture is a laminated print that peels from a corner or an edge and rolls up, the roll growing as it travels at an even pace across the picture and off the far side, while the new picture lies beneath, shaded under the roll. The rolled sheet keeps the print's full colour (its back shows the print mirrored through the clear plastic) under a glossy clear coat that catches highlights and reflects the new picture (Gloss). | Origin (four corners, four edges, Random), Curl Size 0-1 (thin and tight to the original wide roll), Gloss 0-1, Anti-aliasing, duration |
| Disintegrate | The old picture crumbles into fine grains that the wind blows away, revealing the new picture. A noisy release front crosses the picture from the side the wind comes from; each grain then flies (a hard start that keeps accelerating, a swirl across the wind, a little lift), shrinks and fades. Grains are drawn from the old picture's own pixels, so the front has no seam. | Wind direction (eight, Random; the labels say where the wind blows), Grain Size 2-8 px, Wind 0.5-2, Anti-aliasing, duration |
| Cube Turn | The picture is the front of a box that turns a quarter to show the next picture on its side, the camera drawing back mid-turn so the whole box stays in view, over a dim blur of the new picture. | Direction the front moves (Left, Right, Up, Down, Random), Gloss 0-1, Anti-aliasing, duration |
| Volumetric Dissolve | The old picture bursts into luminous particles and mist along a sweep (or from the centre out): each cell flies toward the viewer, rounding into a glittering point that brightens into the mist's light, some glinting as they turn; near ones grow into soft bokeh discs and a few become tumbling petals carrying a patch of the picture. Behind the front, glowing mist tinted by the old picture rises in layers that rush toward the viewer, and the new picture resolves from haze to sharp through it. | Direction (eight, Center Out, Random), Particle Size 2-8 px, Mist 0-1, Depth 0-1, Anti-aliasing, duration |
| Jigsaw Piece Flip | The picture's jigsaw cut lines fade in piece by piece in a quick wave from where the flips start (each outline whole at once), then the pieces flip one after another: each lifts toward the viewer showing its part of the old picture, turns over across the way the flips travel and lands showing its part of the new picture, and its cut line fades once it has landed. While a piece is in the air its place shows the puzzle board, under its soft shadow. The pieces are solid cards with bevelled cut edges and cardboard walls. The clean-room successor to Block Puzzle Flip (retired 2026-10-10). | Order (Top Left, Top Right, Bottom Left, Bottom Right, Random Start, Unordered, Random), Pieces 12-150, Anti-aliasing, duration |
| Beam | A beam of light like a lightsaber's blade (no hilt) sweeps across the picture at a steady pace: a white-hot core in a band of its colour inside a soft halo, lighting the picture around it, brightening slightly as it goes and never flickering. Sparks spray from where it cuts and fall away. Behind it the new picture is lightly scorched and cures back to the clean picture, unevenly as if drying; a longer Cure Time has the beam cross sooner so the cure still ends with the run. | Direction (eight, Random; the labels say where it travels), Beam Colour, Glow 0-1, Scorch 0-1, Cure Time 0-1, Sparks on/off, duration |
| VHS Distortion | The tape loses tracking and the picture rolls to the next one. Lines jitter and sway, tearing bands smear across the picture, colour bleeds and rings with red/cyan fringes, snow, dropout streaks, scanlines and a drifting interference band crawl over it; then vertical hold slips and the old picture rolls off, followed by the black blanking bar (sync band, dancing caption-data dashes) and the new picture rolling in behind it, slipping unevenly and catching with a small jolt. Each frame's top lines flag sideways and its bottom lines carry head-switching noise. Tracking settles and every distortion is gone by 0.97 of the run. | Roll direction (Top to Bottom, Bottom to Top: where the new picture comes in; Random), Tracking 0-1, Colour Bleed 0-1, Noise 0-1, duration |
| Edge Bloom Reveal | The old picture sinks into night while its own contours glow; then the new picture's contours appear over it as luminous, crackling lines, strongest first, area by area; light spreads from them and the new picture blooms outward from its contours (a soft rim on the front), flat regions closing last; the lines dim once their area has filled and every light is gone by 0.97. | Glow Colour (Custom, Next Picture: the next picture's most vivid colour for every line, Each Picture: each picture's own colour for its own lines), Custom Colour, Glow 0-1, Detail 0-1 (only the strongest outlines up to fine detail), duration |
| Liquid Lens | A small, thick, glass-clear lens of water appears in the middle of the old picture and grows, showing the new picture through it, magnified and bent at its rim. It hops from pitstop to pitstop on a seeded, semi-random path, easing between them, and at each stop swells larger with a springy liquid settle; the view through it twists as it travels and grows, and rings of ripples run out from its rim across the old picture, surging as it arrives. At the chosen stop it floods the picture, thinning to a film, and the water flattens out before the end. | Stops 1-8 (the stop it floods from; 1 floods from the middle), Refraction 0-1, Colour Fringes 0-1, duration |
| Membrane Turnover | The old picture is a taut, glossy membrane over the new one. A broad twist travels across it: each cross-section turns over about the sweep's axis, rising off the picture as it turns, so the membrane twists like a ribbon, stretching between parts turned by different amounts, with a gentle billow; turned past edge-on it shows its back, the print seen through a thin translucent sheet that fades as it lands, leaving the new picture. | Direction (Left to Right, Right to Left, Top to Bottom, Bottom to Top, Random), Gloss 0-1, Anti-aliasing, duration |
| Surface Tension Merge | The new picture arrives as a liquid pooling on the old one: seeded pools spread over the picture appear one after another, swell and drift; neighbouring pools reach out, bridge and merge as drops do, and the last islands of the old picture shrink and close. Along every edge both liquids rise from a dark contact line, the groove bending each picture toward it under highlights and sheen. | Pools 4-20, Gloss 0-1, duration |
| Chromatic Shear | The picture splits into broad slices that shear apart along one axis, each fanning into spectral layers, a clean prism fringe; at the height of the shear the layers turn to the new picture one after another, red first and violet last, so the change passes through the spectrum, then the slices slide back together on the new picture. Faint light lines where slices part. | Direction (Horizontal, Vertical, Diagonal, Random), Spread 0-1, Slices 3-14, duration |
| Depth Card Cascade | The old picture separates into a few large cards that lift off one after another in a wave across the picture, tilting as they rise and sliding past the viewer and out of the frame, faster and faster, so later cards sweep over the ones still flat; the new picture lies beneath, under the cards' soft shadows. Each card's face catches the light as it tilts, with a thin bright rim. | Direction (Left to Right, Right to Left, Top to Bottom, Bottom to Top, Random), Cards 4-14, Gloss 0-1, Shadows, Anti-aliasing, duration |
| Capillary Bloom | The new picture spreads through the old like dye through wet paper: from a few drops started one after another it races along the paper's fibres in fingered, grain-stretched fronts, joins and blooms out to fill the gaps; ahead of a front the paper darkens, wet, the front gathers a darker pigment line, and the dye first shows the new picture stained into the paper before clearing to it. | Sources 1-6, Fibres 0-1 (round blooms up to fingering along the grain), duration |

**Slide -> Motion Style -> Perspective Push** is an option in the existing Slide identity. It uses an aspect-correct
view-ray/tilted-plane intersection for the outgoing image, with shallow translation/tilt/depth and the existing sealed
coverage partition. Linear, Elastic, Wobble and Flex keep their existing authored math. Perspective Push does not add a
scene, mesh owner, transition ID or clock.

**Burn -> Flames and Ember Veins** (`transitions.burn.flames`, `transitions.burn.ember_veins`; with both off the
accepted look is pixel-identical). Flames are tongues of fire rising up the screen from the burning edge, whichever way
it travels: from a horizontal or diagonal edge they rise above it (into the burned picture for Top to Bottom, over the
old one for Bottom to Top); along a vertical edge they stand as a wall of fire on both sides. Their shape is value-noise
scrolling up the screen on the run's own clock, cut off by height above the edge (0.07-0.16 of the picture's height with
Glow Intensity), coloured from the ember colour through the glow colour to white-hot, and they fade with the burn. Ember
Veins are thin glowing ridged-noise cracks through the fresh char, in a mix of the ember and glow colours, cooling as
the char ages; they draw only inside the char.

**Blinds -> Style -> 3D Slats** (`transitions.blinds.style`: Flat, pixel-identical to the authored bands, or 3D Slats)
turns each stripe into a solid slat: the old picture on its front, the new one on its back and a thin laminated edge.
Slats (6-48) turn over about their long axis one after another, from the top (lying slats, direction Vertical) or the
left (upright slats, Horizontal: the same stripe orientation as the flat style); each turns for half the run, eased. The
axis runs through the middle of the slat's thickness, so a front rests exactly on the photograph and a turned slat's
back rests exactly there too. Through the gap a turning slat opens, the new picture shows, darkened by the slat. While
turning, slats are lit by the shared physically based material and reflect the new picture (Slat Gloss 0-1); the light
is blended in by each slat's lift (4e(1-e) of its eased turn), so slats at rest and both ends are the photographs
exactly. Slats turn only about horizontal or vertical axes: with 3D Slats, Diagonal and Random pick one of the two per
run. Anti-aliasing follows the shared Advanced bucket. The Flat style never loads the slats shader module or allocates
scene resources.

## Implementation contracts

The native core draws every transition; `rendering/quick/render/native_background.py` puts a run's passes together from
the texts and values its Python class gives (`rendering/quick/transitions/`). Shared resources are
`Docs/Reference/Scene3D_Resources.md`; the effect-specific looks and physical acceptance are here.

### Transition dormancy and transition-count invariance

The canonical family-wide rule is `Docs/Guardrails/Performance_Optimization_Contract.md` P5, **Effect dormancy and count
invariance**. A transition being registered, activated, eligible for Random, or carrying persisted Settings does not
admit its implementation to runtime work.

During a transition, only the selected run may own effect-specific simulation/evaluation, render passes, per-run
buffers, targets, histories, prepared geometry or other consumer resources. The one transition explicitly reserved as
the next run may also perform the existing bounded gradual warm-up described under **Preparing runs (S11)**. That
reservation is the sole look-ahead exception: it is a known next run with resolved parameters/seed, not speculative work
for the registry.

All other transitions remain dormant. They do not instantiate renderers merely to be checked, compile or warm programs,
allocate scene targets/buffers, advance state, preprocess source/destination images, dispatch compute, or retain per-run
resources because they are registered or activated. Random selection may inspect cheap registry/configuration metadata
without constructing candidate implementations.

Common transition hot paths must be independent of transition count. Do not add one unconditional per-frame,
per-image-change, or per-run `dispatch_*()`, `update_*()`, warm/check or equivalent call per registered transition and
depend on inactive implementations to return. Resolve the selected implementation at run admission, resolve the single
reserved-next implementation at reservation, and invoke only those admitted owners.

If the reserved next run is replaced before presentation, preparation no longer owned by the replacement must retire
through the existing legal owner. Shared context-local programs/meshes may remain warm only where they are genuinely
shared infrastructure under `Scene3D_Resources.md`; transition-specific per-run resources do not become a cache merely
because future reuse is possible.

Registry-scaled tests must prove that adding transitions does not increase recurring work for an unrelated running
transition, that non-selected implementations are not constructed/advanced/warmed, and that repeated run/reservation
replacement returns transition-specific resources to the expected parked floor.

- Direction and seed resolve before request admission. Renderers consume explicit immutable parameters; no per-frame
  Settings access or random choices. Random reserves its next session-memory choice on the preceding idle edge, with the
  selected implementation and CPU run geometry prepared ahead of the next batch. Warm-up is one unit at a time over all
  displays, spaced through the existing ThreadManager behind a generation/seed fence. Only the same selected
  implementation and parameters are warmed, never the entire registry.
- Ordinary multi-display transitions start `TRANSITION_STAGGER_MS` apart (`core/constants/timing.py`), first images and
  the gentle start `FIRST_IMAGE_STAGGER_MS`. Secondary transition requests extend their duration by their own start
  offset without altering the shared resolved batch spec, the Random choice, or single-display authored durations. The
  same delay applies to Previous. Deferred owners remain runtime-generation fenced.
- Random rotation is session memory. The engine picks the transition (plus a Slide/Wipe direction, with anti-repeat) and
  hands `RandomTransitionSelection` to `DisplayManager`, which resolves one batch spec from it; Previous reuses the
  current pick. Rotation never writes Settings and never overwrites the authored Slide/Wipe `direction`; a persisted
  `random_choice` from older builds is ignored. Random mode always randomizes the Slide/Wipe direction, whatever
  direction is authored; outside Random mode a direction set to `Random` is randomized per batch.
- Glass and Crumble share deterministic closed fracture prisms. Glass uses screen-space transmission/refraction and
  analytic offscreen departure without a shrink retirement; Crumble first draws growing recessed cracks along those same
  polygon borders while the image stays still, then releases thick chunks and small irregular seam debris. Debris uses
  an asymmetric solid seed shape plus deterministic per-instance XYZ deformation and size variation, avoiding a repeated
  box/diamond stamp. Rough stone sides and release weighting remain. Glass keeps the jittered-grid fracture; Crumble's
  own seeded layout (`crumble_cells`) changes every run: each seed picks an impact point (small shards near it, large
  slabs away from it), stress clusters or an organic warp, and crack complexity (0.5–2.0) sets how far the layout
  departs from the grid over its whole range. Cells stay convex Voronoi cells of the wall (gap-free; minimum site
  spacing prevents slivers), so the crack stage still draws on real shared borders. Debris is seeded per run too: a
  fine/mixed/chunky grain and a hot spot that concentrates chips along nearby cracks; the debris amount drives both chip
  count and chip size. Crumble accepts 4–128 pieces, depth 0.2–1.5 and thickness/debris 0–1; its float seed remains
  intact across its deterministic geometry and debris.
- Crumble chunk motion is analytic in `CRUMBLE_VERTEX`, but each chunk's release time, sideways drift and tumble axis
  are drawn once per run on the CPU (`rendering/quick/transitions/crumble_dynamics.py`, seeded) and carried as vertex
  attributes, so the path is known exactly on the CPU and identical on every GPU; debris breaks off exactly at its
  parent's release. **Slabs Collide** (`transitions.crumble.collisions`) simulates the collapse once per run on COMPUTE
  and bakes it into a per-run motion table (64 keyframes × chunks of offset xyz and extra tumble, RGBA32F, ≤128 KiB)
  that the shader interpolates and adds to the analytic path; with the option off the table is all zeros. Overlapping
  slabs (discs that sweep a growing volume as they tumble) exchange mass-weighted impulses (restitution 0.30) and are
  pushed apart, so a fast slab falling onto a slower one drives it down instead of passing through it; a standing slab
  struck by a falling one is knocked loose (released at that moment, its debris with it). Offsets that would hold a
  chunk in view are faded out over the last 15 keyframes. The chunk program reads the table as a texture of the run
  (`NativeSceneTexture`, sampled nearest). The bake costs COMPUTE ~18 ms at 45 pieces and ~57 ms at 128. Guards:
  `tests/test_qtquick_crumble_collisions.py`.
- Exploding Tiles uses one immutable closed beveled-cube mesh and `gl_InstanceID`; every tile's state is analytic in the
  vertex shader (`rendering/gl_programs/exploding_tiles_program.py`, with CPU mirrors for its timeline, blast light
  and epicentre). Its speed is the blast's own push, raised only as far as `sceneDepartureTravel` requires
  for the tile to be clear of the frame by its exit time and still clear at 98%, where it settles in front of the
  photograph (so perspective only pushes it out). The rumble runs at a real-time rate from the run's duration
  (`uSeconds`), so it keeps its speed at any duration; it starts 40% of the way from a tile's cracking to its release.
  The rejected first rumble (8-15 Hz from the moment of cracking) shook the far wall for ~1.4 s at 8000 ms and was
  jarring. The body tint is the source's most used colour, sampled once per run (64 x 36 points, ~1 ms at 4K). Accretion
  uses one immutable micro-quad mesh, a viewport-derived grid capped at 60,000 instances, and a bounded flight interval
  so early tiles land before later ones start. Neither uploads evolving instance arrays.
- Melt is an analytic gravity melt rather than a ray-marched pseudo-volume or fluid simulation: a seeded melt-time field
  (spread from the origin, roughened by value noise on an exact integer lattice hash) decides when each point melts;
  melted content samples the source from higher up with a sag that grows with the square of its age, soft drip columns
  sag further, and the film thins to the destination by 0.94 of the run. Depth drives film relief, fold darkening,
  refraction and the cast shadow; Gloss drives highlights and a wet sheen, never the silhouette; Detail drives drip
  count and boundary irregularity. Points not yet melted sample the source at original coordinates. It has no detached
  sphere/capsule bodies or independent clock.
- Glass/Crumble per-run fracture geometry is pure CPU work in `rendering/quick/transitions/run_geometry.py` (the one
  reference builder). `DisplayManager` starts it on COMPUTE when the batch spec resolves, keyed on each display's render
  size (`transition_logical_size()`, the R-63 window — R-95); the run takes the prepared bytes, waits up to 0.25 s for a
  preparation still in flight, or builds the identical bytes itself. Only immutable CPU bytes are shared (bounded LRU
  keyed by every builder input); the core holds a display's own copy on the card.
- **3D Block Spins Edge Glass** (`transitions.blockspin.edge_glass`: Off, pixel-identical to the plain look, Reflection,
  Refraction, Both). The slab's side faces become polished glass showing the next image: refraction samples it directly;
  reflection reads it as a photo environment by the reflected ray (see Photo reflections). The edge is rounded: across
  the slab's thickness the glass normal rolls from the front face's normal to the back face's, so the edge holds a
  compressed miniature of the picture. (Flat, the thin face sampled a single column and read as a vertical smear.)
  Reflection sweeps the image across the edge as the slab turns. Refraction bends it through the glass with slight
  dispersion. Fresnel weighs the two, so the rounded borders read as mirror and the middle as glass. The sheen band and
  gloss outline keep the flat normal and are drawn over the glass unchanged. `resolve_block_spins_parameters` is the one
  resolver, used by production and the capture harness; the choices live in
  `rendering/gl_programs/blockspin_options.py`.
- `rendering/quick/scene3d/resources.py` holds the image underlay's program and the packing of mesh vertices. No
  always-resident 3D engine or dependency on Sphere exists.
- **Shared 3D scene library.** `rendering/gl_programs/scene3d.py` is the import-safe GLSL library (its CPU copies:
  `tests/test_scene3d_glsl_mirrors.py`): integer hash, rigid rotation, the pinhole camera with a real near plane
  (`sceneProject`), impulse flight, the departure solver, key-light shading with highlights and Fresnel rim, point
  lights, ember colour, planar soft shadows of any rigid piece (`ScenePiece`, `scenePieceShadow`, drawn MIN-blended),
  camera-facing streaks, particle flight (`sceneParticleAt` / `sceneParticleStreak`, drawn added as light) and the
  bendable grid surface (an effect writes `vec3 sceneDisplace(vec2 uv)`; `scene3d_grid_vertex_source` gives it normals
  and projection; Membrane and Page Curl). The native core's scene target is a multisampled colour+depth target for the
  item's pixel rect, reused while the rect fits a 64 px bucket, resolved and composited through the item quad (Quick's
  clip and item bounds apply). Exploding Tiles is the first consumer.
- **Advanced bucket.** Each 3D transition page keeps its optional quality and look choices (Anti-aliasing, Bloom with
  Bloom Strength, Motion Blur, Motion Trails, Edge Glass) in one shared collapsible **Advanced** bucket, closed by
  default. The controls that shape the effect itself stay on the page. New optional settings go into that bucket.
- **Per-transition quality over one tier.** Each 3D transition's page has its own quality choices: Anti-aliasing (Auto,
  Off, 2x, 4x, 8x) and Motion Blur (Auto, Off, On) on Exploding Tiles, Glass Shatter, Crumble, Directional Pixel
  Accretion and 3D Block Spins, and Bloom (Auto, Off, On) plus Bloom Strength on Exploding Tiles. Auto follows the 3D
  Transitions tier (3D Quality tab); any other value is authoritative for that transition. `resolve_scene_quality` in
  `parameter_resolution.py` is the one place the two combine, so the request carries effective values (`samples`,
  `bloom`, `motion_blur`) plus the tier (`detail`) for tier-only features (shadows, spark budget); renderers never
  consult the tier for anything a transition can set.
- **How a scene is drawn.** A class gives its passes, meshes, samples and values (`NativeScenePasses` in
  `rendering/quick/transitions/native_scene.py`); `native_background.py` adds the trails, motion blur, bloom and
  composite a run asked for, and the core draws them. What a run did not ask for is no pass, target or texture.
- **Bloom** (the core's bloom step, `native/core/src/post_stages.cpp`): only emitted light glows. In a scene with bloom
  the colour's alpha is the brightness of the light each pixel emits (opaque passes write theirs; additive sparks add
  theirs); a bright pass scales each pixel to that brightness, then four half-float levels blur and add back.
  Photographs write 0, so a bright sky never glows and endpoints stay exact; Exploding Tiles marks sparks, hot cracks,
  embers and the flash (not the fireball's wash, which is light on the picture).
- **Motion blur** (texts and tile size: `rendering/quick/scene3d/motion.py`): moving pieces blur along their own screen
  motion over a fixed real-time shutter (`SCENE3D_SHUTTER_SECONDS`, 1/60 s: the whole frame interval at 60 Hz), so a
  piece blurs by how fast it moves on screen whatever the run's duration. Half that shutter and a cap of 1/30 of the
  height read too weak on High; the cap is 1/20 of the height. The scene target then has a second image for the motion,
  which only the passes that move write. Their vertex shaders evaluate every point analytically at t and t - shutter
  (`sceneVelocity`; Exploding Tiles through `tileAtTime`). The other effects draw motion variants of their own shaders
  made by `scene3d_motion_vertex` / `scene3d_motion_fragment`: the vertex `main` becomes a function of the run's time
  input (`uProgress`; Block Spins' `uAngle`) and runs at both times. Glass shards, Crumble chunks and chips, Accretion
  tiles, Exploding Tiles' slabs and Block Spins' slab write motion; photographs, shadows, sparks (already streaks) and
  the void write none. With Motion Blur Off each draws exactly its own program. The reconstruction follows McGuire et
  al. 2012 without depth (moving pieces are in front of the still photograph): a compute tile max (K = 1/40 of the
  height; the longest blur is 2K), then a 16-tap gather along the longest motion of the pixel's 3x3 tile neighbourhood
  with a quarter-tap integer-hash jitter. Where nothing nearby moves the pixel is returned unchanged, so still frames
  and endpoints are exact.
- **Photo reflections** (`sceneEnvironment` / `sceneReflectionUv` / `sceneEnvironmentLight`): once per run the core
  makes a box-filtered, mipmapped copy of the destination photograph (`rendering.native.mode.EnvironmentStep`, its size
  from `rendering/quick/scene3d/environment.py`). The presentation textures themselves are only sampled, never given mip
  levels. Glossy surfaces read the copy blurred by roughness, taken as a mirror ball: the reflected ray's direction, not
  the surface's place on screen, picks the point. 3D Block Spins' Edge Glass reflection reads it; Glass Shatter's
  Fresnel reflection carries the new photo's colours (sheen zero still removes all reflection); released Exploding Tiles
  reflect the new photo on their photo faces (glossier) and stone sides (rough), and the wall is exact until each tile's
  release.
- **Motion Trails** (`rendering/quick/scene3d/trails.py`; offered only on 3D Block Spins, Exploding Tiles, Glass
  Shatter, Crumble and Directional Pixel Accretion). These are faint, fading, light outlines of where pieces just were.
  Each effect draws its pieces three more times, 0.045 s of real time apart (`scene3d_trail_ghosts`), as flat
  silhouettes. The ghost variant is `scene3d_ghost_fragment` of its motion-writing shaders, so a ghost also knows where
  its piece is now: a piece that moved less than the trail line reaches draws no ghost. The silhouettes are MAX-blended
  with the newest brightest. An edge filter turns them into soft lines (about 1/540 of the height), laid over the
  photograph before the pieces draw, so a piece covers its own trail. A still or slow piece never trails or wears a halo
  (a nearly still run is pixel-identical with trails On), and a dense field of moving tiles still trails.
- **3D Detail** is the tier every Auto choice follows, set on the **3D Quality tab** (Settings -> 3D Quality, pills
  General / 3D Transitions / 3D Visualizers; `ui/tabs/scene3d_tab.py`). One resolver,
  `core/settings/scene3d_quality.py`, combines the `scene3d` section's levels: the General tier (`Auto` by GPU class:
  discrete High, integrated Balanced, software Performance), each family's (`General` follows it) and, for 3D
  Visualizers, each mode's (`Auto` follows the family); each level stores only its own choice. A transition request
  carries its resolved tier (`resolve_quick_transition_spec`), never a stored Transitions leaf: the old
  `transitions.detail_3d` is retired by an input bridge (`Docs/Architecture/Persisted_Input_Compatibility.md`). **High**
  takes four samples, soft shadows and every spark; **Balanced** one sample, shadows and 60% of the sparks;
  **Performance** skips the shadow pass and keeps 30%; **KAK** keeps 15% and nothing optional. The tier also sets the
  bendable grid's density (192 / 128 / 64 / 48 cells along the longer side). A malformed stored level follows the level
  above. High and Balanced admit post effects (Auto Bloom on); Performance does not.
- **Camera.** Effects project through `sceneProjectAt` (their authored resting distance) or `sceneProjectCamera`
  (offset, tilt, zoom). An effect whose camera moves projects the photograph through it as well, with the zoom from
  `scene3d_camera_overscan`, so no frame edge is ever exposed (R-63); shake comes from `scene3d_camera_shake` at
  real-time rates.
- **Page Curl** (`rendering/gl_programs/page_curl_program.py`) is the first consumer of the bendable grid. Each strip of
  the page along the peel direction winds behind the moving line into an Archimedean roll: at the largest Curl Size the
  free edge is innermost at radius 0.05 of the picture's height with 0.01 more radius per radian, so the roll grows with
  what has peeled (about 0.2 for a whole diagonal) and a corner peel makes a conical roll. Curl Size scales the inner
  radius by k and the pitch by k squared (k 0.1-1; lower values deliberately produce tighter/thinner rolls), so a wound
  roll (radius about sqrt(2 pitch length)) shrinks in step with k: the thinnest is a tight roll about a tenth as thick.
  The roll is a uniform (`uRoll`), so sizes share one program. `sceneDisplace` solves the spiral for arc length exactly
  (four Newton steps), so the sheet never stretches, and tilts the roll so the sheet leaves the page level, with no
  crease; once a strip has peeled completely its roll rolls on. The line moves at an even pace with soft quarter-run
  ramps (no rush through the middle; the authored result is a gradual substantial laminate roll, not a single shallow
  fold) until the largest roll is 1.6 radii past the far side; the shade under the roll (strongest at its foot, falling
  off over 1.2 roll radii) fades out from half a roll past the far side, so the run ends on the new picture exactly. The
  flat page is the photograph exactly (the grid at rest). The lifted sheet is a vivid print gently shaded by its turn
  (never greyed by diffuse lighting) under a clear coat (shared material's specular and photo-environment reflection),
  with its cut edge catching the light; the back is chosen per pixel by which way its normal faces the camera. Grid
  density follows the 3D Detail tier.
- **Cube Turn** (`rendering/gl_programs/cube_turn_program.py`) draws the shared unit box (`SCENE3D_BOX_VERTICES`, also
  Blinds' slat) as deep as the picture is wide (left/right) or tall (up/down), so its side has the new picture's shape.
  It turns a quarter about its centre (eased) while the camera's zoom dips by 0.22 x sin(pi e) and returns, so at rest
  the front, and once turned the side, lie exactly on the photograph. The side shows the new picture where it rests
  after the turn. Faces are lit by the shared material, blended by sin(2 angle). The backdrop is the run's copy of the
  new picture at mip 5, at 35%.
- **Beam** (`rendering/gl_programs/beam_program.py`) is a 2D effect with no scene target: one full-picture pass and,
  with Sparks on, one instanced draw. The beam crosses at a steady pace over the first part of the run (72% at the
  quickest cure, 31% at the slowest), from a full glow reach before the picture to one past it (reach 0.07-0.16 of the
  picture's height with Glow), so it enters and leaves with nothing to fade. Its core (0.0035 high, white), band (3.2
  cores, its colour), halo and the light it casts on the picture are all windowed to exactly nothing at the reach, so
  both pictures are exact beyond it. Brightness gains linearly from 0.9 to 1.15 over the sweep and never varies
  otherwise (no flicker). Behind it the new picture is scorched (Scorch: darker and warmer, with a hot rim in the beam's
  colour over the first 4% of the run after it passes) and cures over 0.22-0.55 of the run (Cure Time; the range is
  intentionally long enough to remain visible) times a value-noise factor of 0.8-1.25, so it dries unevenly; the sweep
  ends early enough (`beam_sweep_end`) that the longest cure of the last point crossed ends before the run does. Sparks
  are 900 instanced streaks computed from their instance number and the run's seed, with no buffers: born on the cutting
  line inside the picture, thrown forward and across, falling under gravity, white fading to the beam's colour, each
  living 0.22-0.55 s, capped so the last is gone before the run ends even on a one-second run.
- **VHS Distortion** (`rendering/gl_programs/vhs_program.py`) is a 2D effect with no scene target: one full-picture pass
  over both photographs. The old picture, a blanking bar 0.12 of the height and the new picture form one strip that
  rolls by `vhs_roll` (a trapezoid-speed roll over 0.10-0.84 with an uneven slip and a 4.5% overshoot when hold
  catches); `vhs_envelope` (0 at both ends, full from 0.2 to 0.8, gone by 0.97) scales every distortion, and before the
  roll or after it with the envelope at zero the renderer draws the photograph itself. The distortions come from the
  shared **analog-signal library** (`rendering/gl_programs/analog_signal.py`: lattice hash, 1D value noise, per-line
  jitter, tearing bands, sway, `signalBleed` for sharp ringing luma with delayed, smeared chroma and red/blue
  misregistration, scanlines, snow, dropouts), pure functions of position, signal time (30 fields a second) and the
  run's seed, each neutral at zero strength; Chromatic Shear or a CRT look can reuse it. Tracking scales jitter, sway,
  tears, flagging and head switching; Colour Bleed the chroma terms; Noise snow, dropouts, scanlines, flicker,
  interference and the vignette, so all three at zero leave a clean roll. Up to eight texture reads a pixel.
- **Edge Bloom Reveal** (`rendering/gl_programs/edge_bloom_program.py`) is one full-picture pass over both photographs
  and two **edge fields** (`rendering/quick/scene3d/edge_field.py`, a shared primitive): per photograph and run, compute
  stages at 768 px on the longer side make a box-filtered luma copy, blur it twice (5x5 binomial), keep Sobel ridges
  only (non-maximum suppression across the gradient, as Canny does) above a Detail-chosen window, seed each ridge texel
  at its sub-texel ridge position (a parabola through the magnitudes across the ridge) and jump-flood those 32-bit
  positions (N/2 ... 1, plus 1) to a field of distance to the nearest contour and its strength, sampled with linear
  filtering. Lines are drawn from the distance (1.8 field texels wide, a white core), so they stay smooth; the fill time
  is the distance over 0.6 picture heights per run plus a seeded low-frequency bloom order (up to 0.4 of the run), never
  a per-contour value, so the front never breaks into the flood's cells. Glow colours come from the shared photo-colour
  helpers (`rendering/gl_programs/photo_colour.py`: `photo_accent_colour`, the most used vivid colour weighted by chroma
  times brightness, made luminous by `photo_glow_colour`; `photo_dominant_colour` is Exploding Tiles' body colour, in
  the same module). The core builds both fields once a run (`native_fields.py`, a job beside the frame on Vulkan).
- **Retired 2026-10-10 (operator):** Diffuse, Block Puzzle Flip (succeeded by Jigsaw Piece Flip), Ink Bloom, Relief Rise
  and Accordion Fold. Startup strips them from stored profiles (`core/settings/transition_retired.py`; a retired current
  type becomes Crossfade). What stays of their sheets is the two-sided print and flat-face normals
  (`rendering/gl_programs/sheet_fold.py`).
- **Liquid Lens** (`rendering/gl_programs/liquid_lens_program.py`) is one full-picture pass (no scene target, nothing
  allocated per run). Its motion is planned on the CPU once per run (`lens_plan`: the middle, then seeded pitstops
  scored for a hop of about 0.45 picture heights away from earlier stops, each keeping the lens inside the picture at
  the size it grows to; radii grow geometrically from 0.085 to 0.23 picture heights; the schedule gives each pitstop's
  growth weight 1 and each hop 1.35 up to 0.72) and evaluated per frame (`lens_state`: smootherstep hops, a
  damped-spring growth `1 - e^(-5u) cos(10u)(1 - u)`, a stretch along the travel up to 12%, a twist of the view up to
  0.85 rad at the centre falling as `(1 - u^2)^2` to the rim, ripple strength surging by 1 on each arrival and decaying
  over 0.8 s above a calm 0.3, then the flood over 0.72-0.87 to a radius past the farthest corner at the narrowest
  wobble while the dome thins as the cube of its growth; the water flattens over 0.86-0.97), reaching the shader as a
  dozen uniforms. The lens is a plano-convex **spherical cap** half as thick as its radius (`lensCap`,
  cancellation-free) plus a film meniscus; the view is drawn in toward the centre in proportion to the dome and bent by
  the shared refraction helpers; the rings outside displace the old picture radially (0.011 picture heights) with a
  0.042 wavelength travelling out at 0.11 per second over a 0.13 reach, shading each slope and lighting each crest.
  Lighting: Fresnel room reflection, a window-shaped reflection, a sharp glint, a dark edge where the surface turns
  away, a gathered-light glow on the far side, the film's caustic once it floods, and a soft shadow offset away from the
  light. The bend fades over the picture's outer 8% and folds back at the edges, so no clamped sample smears.
- **Membrane Turnover** (`rendering/gl_programs/membrane_program.py`) draws the new picture, then the old one on the
  bendable grid with depth and alpha blending. Each grid point's phase follows its rank along the sweep (a front 0.55 of
  the sweep wide, eased, the whole run compressed into 0.92); its cross-section turns by `pi * phase` through the new
  shared **sheet twist** (`sheetTwist` in `rendering/gl_programs/sheet_fold.py`: rigid per cross-section, the axis
  rising by the half-width times `sin(angle)` so the sheet stays in front of the picture and lands back up), plus a 0.05
  billow and an axis wandering by 0.08, both scaled by `sin(pi * phase)`; a seeded spin picks which edge comes forward.
  The front is the photograph exactly until it moves, then the shared material with photo-environment reflections and a
  Fresnel sheen (`fresnelSchlick`); the back (`sheetShowsBack`, preserved from Accordion Fold) is the print dimmed and
  softened at 0.72 opacity fading to nothing between phases 0.6 and 1, so from 0.92 the frame is the new picture exactly
  (drawn as an image). Per run: the photo copy and the scene target.
- **Surface Tension Merge** (`rendering/gl_programs/surface_tension_program.py`) is one full-picture pass; its pools
  (position stratified over a grid of cells, full radius 0.32-0.55 scaled by `sqrt(10 / pools)`, birth 0-0.45, drift up
  to 0.07) are drawn on the CPU per run from the seed and passed as uniforms, nothing allocated. Their kernels sum in
  the new shared **meniscus field** (`rendering/gl_programs/meniscus_field.py`: Wyvill `poolKernel`, `meniscusDistance`
  from the field and its central-difference gradient, the `meniscusProfile` groove and its `meniscusSlope`), threshold
  0.3; a flood term rising over 0.62-0.88 passes it everywhere. The groove (0.024 wide, 0.014 deep) bends both pictures
  through the shared refraction helpers; highlights only where the surface actually tilts, a dark contact line two
  pixels wide, all fading over 0.84-0.92, from which the frame is the new picture exactly.
- **Chromatic Shear** (`rendering/gl_programs/chromatic_shear_program.py`) is one full-picture pass, nothing allocated.
  Slices across the axis each shift by a seeded offset plus a slow sine (0.16 picture heights at full Spread), easing
  into their neighbour over a pixel and a half at each seam; every slice is drawn as the seven layers of the new shared
  **spectral** helper (`rendering/gl_programs/spectral.py`: `spectralWeight`, normalised so the layers add to exactly
  one per channel, and `spectralPosition`), fanned 0.045 across, each turning from old to new over 0.06 either side of a
  moment between 0.44 (red) and 0.56 (violet). The separation envelope is `sin(pi t)^1.4`; samples beyond the picture
  mirror back in.
- **Depth Card Cascade** (`rendering/gl_programs/depth_cascade_program.py`) draws the new picture, the cards' shadows
  (blended, before depth) and the cards (depth-tested, opaque) from one per-run instanced mesh: a unit quad plus eight
  floats per card (rectangle, start, slide heading, turn sign, slide distance), built once from the run's seed. Cards
  come from the new shared **depth cards** primitive (`rendering/gl_programs/depth_cards.py`: `card_partition`, a seeded
  guillotine tiling; `cardPose`, a rigid Rodrigues turn about an in-plane axis plus lift and slide; `cardShadow`, the
  shadow point under a directional light). Starts follow the card's rank along the sweep over 0.5 of the run (plus 0.05
  jitter); each flight takes 0.4: lift `0.9 smoothstep(0, 0.6, f) + 0.3 f`, slide `distance f^2.2` along the sweep
  turned up to 0.6 rad, turn up to 0.7 rad about the axis across the slide. `cascade_exit` gives each card the distance
  that clears the frame past the edge it heads for by its half-diagonal plus 0.12, so every card is gone by 0.95 (then
  the new picture is drawn as an image). Shadows soften and fade with height and are gone by 85% of their card's flight.
- **Capillary Bloom** (`rendering/gl_programs/capillary_bloom_program.py`) is one full-picture pass over a per-run
  **propagation field** (`rendering/quick/scene3d/propagation_field.py`, a new shared primitive): compute stages at 256
  px on the longer side seed each texel's cost and a straight-line upper bound, relax the geodesic arrival over a
  16-neighbour stencil (192 passes, each reading one field and writing the other: R-203) and reduce its extent into a
  1x1 texture read with `texelFetch` (no readback). The cost is the new shared **capillary field**
  (`rendering/gl_programs/capillary_field.py`: integer-hash `fibreNoise`, ridged grain-stretched `fibreChannels`, and
  `capillaryCost`, 2.0 on bare paper down to 0.25 on a full channel as a cube). The reach is `extent * (t / 0.8)^0.8`,
  so the last point is dyed at 0.8 whatever the layout; the front's distance comes from screen-space derivatives of how
  far behind it a pixel lies; the wet edge reuses `meniscusSlope` and the refraction helpers; all fades over 0.86-0.94,
  then the new picture is drawn as an image.
- **Disintegrate** (`rendering/gl_programs/disintegrate_program.py`) is the first consumer of the compacted population
  (`Docs/Reference/Scene3D_Resources.md`). Grains are a device-pixel grid capped at 600,000 (larger grains past that).
  The release time per grain is the front's rank along the wind, roughened by smooth value noise on the exact integer
  lattice hash, plus jitter; every grain is gone by 0.97 of the run, so frames from 0.97 on, and before the first
  release at 0.03, are the photographs exactly through the full population path. The intact picture is one pass that
  shows the old picture before each grain's release and the new one after; live grains are evaluated once each in
  compute and drawn with one indirect draw, blended over each other in id order (deterministic). One frame block serves
  the intact pass and both population passes. The population (~20 bytes per grain, about 8 MB at 2560x1440) is per run;
  why it is compacted: `Docs/Reference/Scene3D_Resources.md`.
- **Volumetric Dissolve** (`rendering/gl_programs/volumetric_dissolve_program.py`) is the second consumer of the
  compacted population. A seeded release front (rank along the sweep, or radius for Center Out, roughened by value noise
  on the exact integer lattice hash) releases each cell between 0.04 and 0.55; a released particle flies in 3D through
  the shared camera (drift along the sweep, swirl, lift, depth toward the viewer up to 1.55 units, 8% of particles up to
  2.6), so it grows by perspective and defocuses: its quad spreads by `1 + defocus + 4 defocus^2` and its light spreads
  with it (alpha divided by the area gain). At release a particle is its square cell exactly (no seam); it rounds into a
  disc over the first 12% of its flight. 2% are petals (4.5x, a leaf outline, tumbling, keeping more of the picture's
  colour); 25% glint (soft flashes added as light). Particle colour lifts toward the mist's light and adds an emissive
  term on top of the premultiplied colour, so it brightens without adding coverage. The population state is one `vec4`
  (pixel centre, size, alpha); the draw recomputes defocus, spin, petal and glint from the particle id through the same
  frame block. The backdrop pass is analytic: the old picture before release; after it the new picture resolving from
  its mipmapped copy (lod 1-5 by haze) to sharp over 0.38, under three value-noise mist layers that zoom toward the
  viewer at different rates and rise (parallax depth), screen-blended as light from the old picture's blurred copy
  lifted toward white, plus a thin glow where the front has just passed (hidden under the leaving particles). Both photo
  copies are per run. Everything has finished by 0.93, so both ends are exact. The particle grid is capped at 400,000
  (larger particles past that).
- **Jigsaw Piece Flip** (`rendering/gl_programs/jigsaw_program.py`, layout
  `rendering/quick/transitions/piece_layout.py`). The shared piece-layout generator cuts a grid of near-square pieces
  (at most 160) with Draradech's three-Bezier tab per interior edge (flattened adaptively to 1 px at 1080 lines; the
  first uniform 4/8/4 sampling showed corners straying about 6 px on large knobs at 2160), seeded and widened with
  independent neck width, head width and height, position along the edge, lean and tilt (the first draft's 3.5% jitter
  made every knob look the same), each edge stored once so both neighbours hold the very same points; edge ends are
  pinned to one grid-corner expression, so pieces meeting at a corner hold bit-identical corners. A piece whose outline
  or bevel would cross itself (two large knobs meeting near a corner) has its edges re-seeded at half the variety, up to
  four times, then nominal knobs (always simple). Each piece is ear-clipped incrementally (non-convex knobs;
  per-edge-configuration templates were measured and rejected: the jitter folded 35-45% of them), inset by a 0.004-unit
  bevel ring whose attribute is the distance from the cut (small loops the inset forms where a neck curves tighter than
  the ring are cut at their crossing), and extruded into a card. The vertices carry item UV, so the cards cover the
  picture exactly at the item's real aspect. The order planner ranks pieces by distance from the start corner (or a
  seeded random piece) plus a seeded jitter that breaks diagonal ties into a ragged front, or shuffles them, and gives
  each the axis across its travel. The layout is per-run CPU geometry in `run_geometry` (`jigsaw` builder): COMPUTE
  prepares it (about 0.08 s for 48 pieces, 0.26 s for 150, pure Python); the run builds it itself only as the fallback.
  The order is a resolved parameter (the run has no direction) so warm-up can key it. One flat pass draws every front
  face at rest (old picture, board while airborne, new picture once landed) with cut lines sized to the picture (a dark
  line 0.0032 of the height across both pieces, a light lip each side, never under about 1.2 px, antialiased by `fwidth`
  of the bevel distance) kept off the picture border; the first draft's fixed 1.8 px line vanished on busy art and at
  480 px wide; tiers with shadows multiply a soft piece shadow (the shared `scenePieceShadow`, strength 0.6: 0.42
  vanished on dark art) onto it; the flight pass draws only airborne cards, lit by the shared material blended in by
  `sin(pi e)`. A half turn mirrors a card and jigsaw pieces are chiral, so while a card is nearly edge-on (turn
  0.38-0.62) its outline morphs into its own mirror image and the half turn lands it exactly on its place. Each piece's
  cut line fades in whole over 7% of the run, starting in rank order across the first 10% (a wave from the flip start
  that stays ahead of the flips), and fades over 3% after its piece lands; flips run from 12% (the nearest outlines show
  first) to 97%, each lasting `3.5 / pieces` of that span (clamped 7-30%). Per-piece data (centre, rank, axis) is one
  `vec4` uniform array. Ends draw the photographs exactly.
- **Materials (S17).** `SceneMaterial` (albedo, perceptual roughness, metalness, dielectric specular, emissive) and
  `SceneLight` (directional, point or spot with a smooth range window and cone) feed one GGX/Cook-Torrance BRDF with
  Smith-Schlick visibility and Schlick Fresnel (`sceneBrdfLight`, `sceneMaterialLit` for the key light plus ambient and
  emission, `sceneMaterialLight` per local light). Photo-environment light uses the split-sum approximation with Karis'
  analytic environment BRDF (`sceneMaterialEnvironment`), so no BRDF lookup texture is allocated. Every function has a
  CPU mirror checked on the GPU; a rough white dielectric lit head-on reflects between 80% and 100% of the incoming
  light. Blinds 3D Slats is the first consumer; `sceneShade` stays for the existing effects.
- **Values and memory.** Per-frame values travel in std140 blocks (`Scene3DBlockLayout`) the core writes by name. The
  core owns every transition's targets, meshes and programs; a transition's class only owns values (`block_values`,
  `native_scene`, `scene_values`) and shader texts, baked by `tools/regen_qrc.py`.
- The mesh effects draw the destination (departure effects) or source (accretion) beneath the pieces. Exact full-image
  endpoint draws are supplemented by near-endpoint continuity tests so endpoint branches cannot hide pops.
- New Settings pages follow the same lazy build, hydrate, save and retirement owner. Canonical defaults and generated
  snapshots remain under the existing Settings authority.
- Crumble's weighting menu names the actual release order: Top, Bottom, Random Weighted, Random Choice and Age Weighted.
  Former Bias Old Image/Bias New Image values both resolved to Top; reopening and saving replaces those misleading
  labels.

## Verification and remaining acceptance

`tests/test_qtquick_future_transition_gl.py` renders through the real driver and production host to check exact/near
endpoints, repeatability, parameter and direction sensitivity, and resource retirement. Dormancy/count-invariance
coverage must also derive from the canonical transition registry: unselected implementations stay
unconstructed/unadvanced/unwarmed, only the current run plus one explicitly reserved next run may own
transition-specific runtime preparation, and adding a registered transition must not add recurring dispatch work to an
unrelated run. The `test_qtquick_*` file of each effect covers bounded topology, material controls and continuous
departure; registry/request/Settings/run/fence suites cover integration.

`tools/transition_contact_sheet.py` produces textured progression frames, optional supplied-image contact sheets, and a
60-frame/two-second WebP with `--animate`. It accepts `--source` and `--destination` photos, and
`NativeTransitionCapture.run(..., duration_ms=)` (`tools/native_transition_capture.py`: the native background layer in
the process's hidden host, no window) renders real-time motion (Exploding Tiles' rumble) at an authored duration instead
of the 1000 ms default. See `Docs/Reference/Harness_Index.md` for commands.

No perceptual work is open: every landed transition is operator-accepted. The boxes of the [appearance
review](#operator-triggered-appearance-review-reference-checklist) are a regression reference, not open work.

## Owners and invariants

- `rendering/transition_registry.py` owns identities/activation participation; `core/settings/default_settings.py` owns
  values, with existing Settings UI/model/schema integration.
- `rendering/quick/transitions/parameter_resolution.py` resolves settings, direction and seeds once before immutable
  `TransitionRequest` admission. `state.py` owns monotonic progress/exactly-once completion; effects never create clocks
  or CPU simulation loops.
- `implementation_registry.py` lazily resolves each transition's value owner (`block_values` / `scene_values`); the
  native core draws it and owns the GPU lifetime. The one display scene remains the sole presentation surface.
- `rendering/quick/transitions/implementations/block_spins.py` and `rendering/gl_programs/blockspin_program.py` hold the
  authored mesh/depth contract inside Quick. Voxel Sphere is an independent consumer to inspect for small identical
  resource seams, not a transition foundation or base class.
- Existing transition tests and `tools/qtquick_render_node_smoke.py` provide production host, endpoint and lifecycle
  seams; transition pixels come from `tools/native_transition_capture.py`. The render-node smoke calls
  `show_on_screen()` (a real window): it is an operator-run tool, never an agent probe or test; agents use the offscreen
  hosts in the transition tests and `tools/overhead_baseline.py`.

## Resource rules

Feature-local: fracture topology and metadata, tile motion/material shaders, growth formulas, per-run seeds, image
mapping. A planned primitive may land, proved by its own tests, before any effect uses it (`Spec.md`, 3D substrate).
Shared primitives stay lazy and own no clock. Do not build a scene engine, generic physics, material hierarchy or
always-live 3D subsystem. Instancing derived from `gl_InstanceID` needs no per-frame instance upload.

Per-run geometry may be reused only while its key matches.

## Negative controls (binding)

- Melt: Center In's melt time is a smooth minimum of the four edge distances, never the hard nearest-edge `min` (it
  creased along the diagonals, so the last patch melted as straight-sided wedges meeting in the middle; operator report
  2026-10-10). No detached sphere/capsule/bulb bodies, no ray-marched pseudo-volume, no narrow wet-band front
  (rejected), and no seams that cut the photograph into slabs (R-94: exact integer lattice hash).
- Glass/Tiles: no premature in-viewport shrink or fade as a departure substitute; every piece leaves the frame.
  Exploding Tiles' sparks burn out (they are not departing pieces) and a tile's shadow fades as its tile leaves the
  view.
- Exploding Tiles: no ease-in launch (the rejected "falling tiles": pieces started from rest and accelerated), no crack
  glow across the whole wall, no brown/wood sides.
- Organic effects: no generic feathered mask under a new identity; Tendril Reveal stays retired.
- No clocks, evolving CPU fluid simulations, parallel surfaces or fallback effects; per-run options are solved once
  (Glass collisions/re-shatter, Crumble Slabs Collide) and evaluated analytically on the GPU.

## 3D foundation lessons (binding)

What building the shared 3D effects taught. It binds every change to their shader library
(`rendering/gl_programs/scene3d.py`, `rendering/quick/scene3d/`) and every new 3D transition or Visualizer mode; a new
lesson is added here. What binds targets, transparency, compute, buffers, fog, wet floors, the framed camera and a
measurement of them is in [Scene3D Resources](Scene3D_Resources.md#what-binds-a-pass-and-its-resources).

**Rendering**
- Post effects work only from emitted light (alpha in a scene with bloom); photographs write 0, so endpoints stay exact
  and bright photos never glow. With bloom every blended pass's alpha factors matter, not only its colour's: an opaque
  composite never reads alpha and hides a wrong alpha blend until a bloom reads it. Declare all four factors and both
  equations.
- Stochastic sampling needs its jitter checked on real photos: a full tap of white-noise jitter left sandy speckle
  along blur edges and ordered (Bayer) dither left stripes; a quarter tap with 16 taps is clean. Fewer, heavier taps
  read as grain: taps adapted to the blur length (4-16) stippled fast blurs, so the gather keeps 16.
- New shader variants (motion, ghosts and later others) are made from the effect's own sources by one tested transform,
  and the feature Off draws the original program, so Off stays pixel-identical by construction; prove it against the
  version before anyway.
- An after-image (trail, ghost) decides from its own motion whether to draw: a whole-frame mask of what is still
  here killed every trail in a dense field (Pixel Accretion) and a fixed dilation left specks along slivers; a
  ghost that knows where its piece is now simply skips pieces that barely moved.
- A reflection of the photograph is looked up by the reflected ray's direction (`sceneReflectionUv`), never by the
  surface's place on screen: a screen-position lookup made every edge near the top of the screen reflect the
  picture's top border, so early diagonal Block Spins read dark and flat while X/Y spins looked fine.
- A refactor onto shared functions keeps every expression's operation order (return a product's factors separately
  rather than regrouping them); floating point is not associative. Then prove pixel identity, per tier and option.
- Photo textures are lent: sample them, never modify them (no mipmaps, no writes). Anything derived is a per-run copy.
- Reflection or refraction on thin geometry (slab edges, bevels) needs a normal that varies across the face (a rounded
  edge). A flat thin face samples a single column of the picture and reads as a smear.
- A transition resolved in more than one place (production and the capture harness) calls one shared resolver, or
  the harness silently drops new settings.
- Randomness in GLSL is the integer hash with a CPU mirror checked on the GPU (R-94); float `fract(sin())` hashes
  seam.
- Resources are per run or per 64 px bucket; nothing is allocated per frame.
- Interactions between pieces (Glass depth layers and collisions, Crumble Slabs Collide) are solved once per run on
  the CPU/COMPUTE and evaluated analytically on the GPU.

**Materials and new looks on old transitions (S17)**
- Lighting a photograph changes its pixels: blend the lit look in by how far a piece is from rest (Blinds' lift,
  4e(1-e)), never by a separate endpoint branch, so rest, ends and near-ends are exact by construction.
- A new style on an existing transition keeps the old style untouched and dormant: its shader module loads, and its
  scene resources allocate, only when the style is used (the lazy-import bar caught the first draft importing it).
- Prefer analytic approximations to lookup textures when they cost a few ALU instructions (the environment BRDF):
  nothing to allocate, warm or release.

- A mirror-tolerant pixel bar can be blind to drift in one direction (a narrower wave only enlarges the exact regions
  it checks); test the shader's own GLSL against its CPU mirror directly.

**Directions**
- Direction labels must describe what the viewer sees, and one convention holds everywhere: a label names where the
  motion starts and the way it travels ("Left to Right" starts on the left; a diagonal starts in its first named
  corner), and a resolved code names the way it travels (``right``). The mapping never sends a label to the starting
  side while renderers read codes as the travel, a texture's v is not taken as pointing up, and a diagonal sweeps along
  the named diagonal instead of spinning about it. `tests/test_transition_direction_labels.py` renders every labelled
  direction of every transition through the production resolver; a new directional effect joins it.

**Particles and mist (Volumetric Dissolve)**
- A population's state is one `vec4`; recompute any further per-particle look (defocus, spin, kind, glint) in the
  draw from the id and the frame block instead of widening the state.
- Light that particles emit rides on top of premultiplied colour (rgb above alpha): it brightens without adding
  coverage. Dark grains blended "over" read as dust; the first draft looked like Disintegrate until they emitted.
- Mist that must read on dark pictures is screen-blended light (the source tint lifted toward white), never a mix
  toward a dark tint, which veiled the picture grey and vanished on dark art.
- A defocused sprite spreads its light: divide its alpha by its area gain, or near particles become solid blots.

**Liquid (Liquid Lens)**
- A swelling lens with a smoothstep radius covers the picture by half way and then shows nothing for the rest of the
  run; an accelerating spread (`t^1.6`) keeps its edge crossing the picture until about 0.82.
- A lens that grows straight to cover the picture spends most of the run as a huge, nearly flat sheet and stops reading
  as a lens; one that glides across in a single sweep moves too fast, and droplets read as comic (operator, 2026-10-11).
  A small lens hopping between pitstops, growing at each with a liquid settle, a twist and ripples, and flooding only
  from the chosen stop, reads as a lens of water.
- What makes a lens read as solid glass is its lighting, not its refraction: a window-shaped reflection plus a sharp
  glint, a Fresnel room reflection, a dark edge where the surface turns away, the gathered light on its far side and an
  offset shadow. A vortex stir under it reads as marbling and, while it spreads, smears the picture's edges: dropped.
- Any screen-space bend near the picture's own edge samples beyond it, and clamped samples smear into streaks: fade the
  displacement out over the outer few per cent.

- Ripples drawn on a busy photograph vanish at a 0.005 picture-height displacement and 9% shading; about twice the
  displacement plus a lit crest on each ring is what makes them read.

**Sheets (Membrane Turnover)**
- A twist about an axis on the picture plane sends half the sheet behind it; raise the axis by the half-width times
  `sin(angle)` and the turning sheet stays in front and lands back on the plane at a half turn.
- Fading the turned back to nothing while it lands, rather than flying it away, leaves the new picture without a hard
  wipe edge: the twist itself is the reveal.

**Highlights on flat surfaces (Surface Tension Merge)**
- A key light's half vector sits about 19 degrees off straight up, so `pow(dot(n, halfway), 70)` is still about 0.02 on
  a perfectly flat surface: +3 levels over the whole picture. Gate highlights on the surface's tilt so flat regions stay
  each photograph exactly (the test that compares untouched regions caught it).

**Spectra (Chromatic Shear)**
- A wide spectral fan (0.07) ghosts the picture seven times into a muddy rainbow blur, and layers turning across a long
  window (0.36-0.64) tint the whole frame green and purple; a fan of 0.045 reads as a prism fringe and a 0.44-0.56
  switch as a brief rainbow passage.
- Splitting into layers whose weights sum to exactly one keeps both ends exact without special cases: zero offset
  rebuilds the photograph.

**Cards (Depth Card Cascade)**
- One generous slide distance for every card clears them all by half way; give each card the distance to its own exit
  edge and the cascade fills the run.
- A shadow falls aside of a high card (down and right of it here), so it can stay in frame after its card has left: fade
  shadows out over the end of their card's flight.

**Propagation (Capillary Bloom)**
- A cost read only at the point (or averaged along the straight line) cannot make tendrils: an isolated cheap point
  lights up as a speckle ahead of the front. Fingering needs the true cheapest way, a geodesic arrival map.
- Even geodesically, short sparse channels and a 3x cost contrast leave fronts round; long grain-stretched channels and
  a cubic cost curve (about 6x) make them finger.
- Time a spread by the field's own extent (a GPU reduction read in the shader), not a CPU worst case: worst cases are so
  conservative the picture fills by half way.

**Contours (Edge Bloom Reveal)**
- Raw Sobel on a photograph is texture, not structure: lines read as sparkle and the fill shattered. Blur first and
  thin to ridges (non-maximum suppression); then a low seed threshold keeps contours continuous (weak stretches
  dim, not dashed), where a high one broke them into dashes.
- Never time a fill by the nearest seed's own value: flood cells meet along hard borders and the front shatters into
  facets. Use the distance (continuous) plus smooth noise for ordering.
- Distances on dense pictures are all short, so a distance-only fill happens at once; a seeded low-frequency order
  spreads the bloom across the run.
- Lines drawn from the distance field need about 1.8 field texels of Gaussian width, or the point seeds show as
  pixel chains, and seeds at their sub-texel ridge position: texel-centre seeds stair-step by up to half a texel
  (operator saw it at 1440p). 16-bit floats cannot hold sub-texel positions above 512, so the flood is 32-bit.

**Analog signal (VHS Distortion)**
- Tearing must leave most lines clean: a wide threshold band and a strong stretch smeared half the picture into
  streaks. Narrow bands (smoothstep width 0.12 over the noise), small shifts and mild stretch read as VHS; the
  mock's picture stays readable between tears.
- Chroma delay and smear alone (composite colour) is too faint at showcase size; the familiar red/cyan fringe needs
  red and blue misregistered to either side as well.
- Scale every distortion by its own strength so all strengths at zero is a pure roll; the test compares that roll
  with the photographs rolled into place, which pins the strip geometry without pinning the look.

**Pieces (Jigsaw Piece Flip)**
- A half turn mirrors a card. A chiral piece (jigsaw knobs) lands as its mirror image unless its outline morphs into
  that mirror while the card is edge-on; morph by the turn, not by time, so the morph hides where the card is thinnest.
- Shared cut points must be bit-identical, corners included: compute each edge once and pin its ends to one corner
  expression. Two pieces deriving the same corner through different arithmetic differ in the last bit, and a test
  comparing the shared points as sets caught it.
- Measure a geometry cache before relying on it: per-configuration triangulation templates looked free but the
  seeded jitter folded 35-45% of them, so every piece is ear-clipped (only reflex vertices can block an ear).
- Seeded variety must be visible, not merely present: jitter of a few percent on a fixed tab drew identical knobs
  (the operator saw it at once). Vary the shape's own proportions, then validate the result rather than shrinking the
  ranges until nothing can go wrong.
- Keep resting pieces in a flat pass with no depth and draw only airborne ones with depth: a card that dips below
  the plane never fights the resting picture, and the flat pass is the photograph exactly.
- Judge the look from one showcase WebP (`tools/release_media.py`, a dark and a bright Usu scene, 480 px wide) before
  calling a transition done: it showed the first Jigsaw's cut lines invisible on busy art, its intro too short and its
  shadows too faint, none of which the synthetic test fixtures revealed.

**Preparing runs (S11)**
- When every display is idle again, the engine settles the next run (a reserved Random pick, a batch seed) and
  `DisplayManager.prepare_next_transition` prepares it, never at the image change: the batch then meets the same spec,
  seeds and geometry. A replaced or stale reservation is cancelled; the run itself prepares whatever is left.
- One unit at a time over all displays, at least 0.2 s apart, at a frame the window renders anyway
  (`BackgroundRenderItem.schedule_warm_step`): the class's module and its `WARM_PIECES` (its shader texts), then the
  layer's own units (the run's first resolve, a few shader packs a unit), last the rehearsal
  (`rendering/quick/render/transition_rehearsal.py`): the run drawn once, small and out of sight, so its pipelines
  stand at its first frame. No startup work, bursts, timers, polling or forced frames.
- The rehearsal is the run's own start, so a new program or pass needs no list of its own. What builds slowly in Python
  goes into `WARM_PIECES`, a per-run mesh into `run_geometry.py`, a parameter that changes with every run and changes no
  pass into `RUN_SEED_FIELDS`. No program is too small to prepare: one compile on a first frame cost 3-18 ms.
- A run begins with its first drawn frame, whatever was prepared. Only the next transition is prepared.
- Seeds are per display: a batch shares type, Settings and direction, and each display's run draws its seeds
  (`RUN_SEED_FIELDS`) from the batch seed and its `screen_key` (`ResolvedQuickTransitionSpec.for_display`), never its
  index, so a display keeps its own sequence across a move. Geometry (Glass Shatter, Crumble, Jigsaw) is therefore one
  set a display, 6 to 85 ms of COMPUTE each, prepared one display after the other; admission builds only what is
  missing. Guards: `tests/test_transition_warmup.py`.

**Motion and look**
- Real-time rates (rumble, shake, flicker) run on real seconds (`uSeconds`), not progress, and are judged at long
  authored durations (8000 ms), not the harness's 1000 ms default: the jarring rumble only showed at length.
- Pieces launch with their full speed (no ease-in: that read as falling), and every piece leaves the frame.
- Judge looks on real photos. Render new animations only for new transitions, not for tweaks to an existing one.
- Lines a shader draws on a face (rims, edge lines) are measured in screen pixels (`fwidth` of the face coordinates),
  not in face units times a head-on size: foreshortened faces otherwise thin them below a pixel and they alias, and MSAA
  only smooths geometry edges.
- A flat face under a distant camera mirrors a distant environment as one flat colour: take a mirror's reflection
  toward a near virtual eye. Reflect real content (the photo, or for a Visualizer what Quick drew beneath it);
  an invented studio reads as washout (Extruded Spectrum's Mirror Faces).

**Settings**
- A transition's quality choices (Anti-aliasing, Bloom, and future ones such as Motion Blur) live on its own page.
  "Auto" follows the 3D Transitions tier, and any other value wins over it. `resolve_scene_quality` is the only
  place the two combine, and renderers never read the tier for a value the transition can set.
- Tiers are hardware choices, never look choices: they live in the `scene3d` section, outside every preset, and
  `resolve_scene3d_tier` is the one place General, family and entry combine. A Visualizer's tier reaches its renderer
  as a resolved parameter (`scene3d_detail`), so renderers still never read Settings.
- Choices shared by the Settings page and the resolver live in an import-safe module (`scene3d.py`,
  `blockspin_options.py`). The runtime imports the Settings tabs, and a `*_program` shader module may load only when
  its transition renders; the import-isolation tests in `test_qtquick_transition_implementations.py` enforce it.

**Where a mode's work lives on the native core**
- One layer by default. A mode is its logical tick in the engine worker (off the render thread, publishing its frame
  record), its shader and compute packs loaded at runtime from the product's `.qsb`, and its spec. What it grows,
  scatters, places or moves is a compute entry from the start ([native core
  first](../Guardrails.md#non-negotiable-boundaries)). The core packs the settings block (on a Settings or card change
  only) and the frame block (from the record) by reflected name. Studio and Settings work, shader changes and simulation
  changes never need a module build.
- Escape hatch: when a measurement shows the tick too slow in the engine worker (its tick misses the frame
  budget, or GIL-holding calls stall it), only that hot path moves to C++, after the mode's visual and reactive
  goals are met, never while it is still being iterated toward its mock.
- No competing layers. The move replaces the Python path in the same change: one owner of the simulation at any time,
  never a Python and a C++ version both live or selectable. It is proved against the Python simulation's records (bit
  for bit, or a tolerance the change states and the lead accepts), with the tick's cost before and after.
- A new GPU technique (depth, multiple targets, compute, a new resource kind) is a primitive, built and proved once
  in C++ on its own harness and then used by every mode as data, never a per-mode C++ renderer.

### Lessons of one Visualizer

They bind that mode alone; its own page takes them over.

**A scene that stands in something (Extruded Bubble's Kelp Habitat)**
- Light with a place in the world holds from every side; light drawn in screen space or along the view never does. Work
  the rays, the surface and what they light out from that one place.
- The eye reads a volume of light by its unevenness: the same rays looked like cartoon streaks until cloudier and
  clearer water, fixed in the world at several depths, multiplied all of them.
- Everything in the scene goes through one veil function, glass included. What is veiled differently looks pasted on.
- Small bright points carry wetness and detail; light spread over a face reads as plastic.

**Ribbons (Waveform Ribbon)**
- Anything recorded into a flowing history becomes shape at flow speed: a control changing over d seconds draws a
  feature speed x d long. Band-limit history-carried shape controls to features of about half a wavelength or longer
  (cascaded smoothing, C1), and interpolate per-knot values with a monotone cubic, never linearly. Linear
  interpolation left a corner at every knot, and a 0.45 s settle drew 0.7-unit lumps on a 4-unit wave. Quick
  musical punch belongs to whole-ribbon light, which needs no history (Waveform Ribbon, 2026-10-31).
- Thin emissive translucent sheets: scale light and opacity by path length 1/|N.V|, which conserves light per unit
  length as the projected width shrinks, and widen sub-pixel stretches to a minimum screen width (2 px) with the gain
  set to face-on width over drawn width. A fixed grazing boost made flat neon bands; unwidened edge-on stretches
  rasterised as dashes. Orient any screen-space widening by a smooth world quantity (sign of N.V), never by the sign
  of a projected length that is near zero: that sign is noise and draws bow-tie gaps (ribbon folds, 2026-10-31).

**Sky effects (Neon Lake clouds, nebula, beat stars, 2026-10-17)**
- Design a sky effect in a full-sky scratch view first, then judge it on the card: a nebula that filled the lab frame
  showed only a ragged edge in the card's narrow sky. Gather such effects toward the sky a mode actually frames (a
  focus direction) and give authors a position, instead of hoping a region falls in view.
- Value noise shows its lattice as axis-aligned blocks once highlights clip into plateaus: turn each octave against
  the last and roll highlights off; never clip an emission field flat.
- Reflections are where sky cost hides: glass samples the sky five times per water fragment, so a full nebula there
  cost five times its visible sky (0.86 ms against 0.36 at 684x418). Reflections take a broad version through the
  same function (fewer octaves, no warp, filaments or dust).
- An effect that reaches beyond its own point (a starburst's spikes) needs its occlusion judged at its source, not
  per pixel, or spikes from a star hidden behind the Moon reach out past the limb; take the lesser of the source's and
  the pixel's visibility, and own it in one place so it is never applied twice.
- Star bursts read like the reference only with a tiny intense core, long thin spikes and a broad faint halo; a fat
  core plus a wide sheath saturates into a white blob under bloom.
- Light shafts need their own source: blurring all emitted light toward the light smears every bright line into
  rays. A dedicated source attachment written by one depth-tested far-plane pass gets occlusion from the depth buffer
  for free, with no blend changes in the passes that drew the occluders.
- A broad bright source glow makes shafts read as one big haze; rays come from what breaks the source (peaks,
  clouds), so keep the source a disc plus a modest corona and let Spread widen it.
- Post light composited over an overlay must be masked by the scene's own alpha, or it lights the empty card and
  shows the item's rectangle as a frame.

**Transparent spheres and water (Extruded Bubble primitives, 2026-10-17)**
- An air sphere's physical total-reflection band covers the outer quarter of its radius and reads as a hoop; bubbles
  read round and light with a thin-shell band (effective index ~1.15), a clear low-coverage interior over the real scene
  behind (order-independent, so other bubbles show through), a rim lit from above and dim below. Grazing reflections see
  dark water sideways; add the light a rim scatters in.
- Snell's window lit by one flat sky colour breaks into hard blobs at every ripple's critical angle; a sky that dims
  toward the horizon, strong distance fog and gentle slopes keep the window a glowing patch with dappled light.
- Shafts read as beams only when their source is streaky (the window times its caustics, squared) and the light
  position is the sun as seen under water (refracted), not above it.
- Depth of field for a deep scene: blur strongly in front of the focus and gently behind; symmetric blur haloed
  every distant bubble.
- Judge against every mock side by side at the mock's own resolution, crops included; a single mock or a scaled
  thumbnail hid most of the gaps the operator saw immediately (2026-10-17).
- An underwater surface reads as water only through refracted sunlight on noise-based wind ripples (bright wavelet
  patches, stretched by perspective, fading with distance); sine-wave sums read as regular patterns and Voronoi
  cells as mosaics. Window/mirror decisions per ripple alias into blocks: let ripples shape light, not coverage.
- `waterMedium` must fade the scatter in by mean transmittance: per-channel fading tilted a glowing medium brown.
- Populations should be authored by on-screen size bands (what the mocks show), back-computed to world radius by
  depth; world-radius distributions made everything mid-sized. Specks need their light kept at sub-pixel sizes.
- (Operator, 2026-10-17.) Build a look
  as one layered model and match each layer on a pixel-aligned test card: the mock's own subjects at their measured
  positions and pixel sizes (`extruded_bubble_lab.py --card`), compared with that mock at full zoom. Patching a
  scaled full-scene sheet term by term piled up conflicting terms (grey caps, sticker bokeh, ring-stack giants).
- A bubble, as the mocks draw one: lighter than the water everywhere (a faintly milky interior over the scene seen
  through the lens, a wide luminous glass wall, a rim at least as light as the wall, never a dark edge), soft bright
  reflections spread along the wall, round soft highlights inset toward the light (about 0.62 of the radius) with a
  fainter one opposite. Physically mirrored highlights land on a large bubble's silhouette and merge with the edge.
- Place highlights and sparkles in screen space toward the light's on-screen position. Glints on glass are soft
  cores with short rays; long four-point star sprites read as stars, not bubbles (operator).
- Colour comes from the scene (its sky and beam colours and the reflected water), the soap film only modulating in
  patches with greens folded out. Fixed blue or white constants read wrong across palettes (operator). Every
  highlight derives from the scene's one light; a fixed secondary light put them on the wrong side (operator).
- A defocused near giant must hide the sharp scene behind it: mostly opaque, filled with a blurred view of the
  captured background, wall and highlight softened. A transparent one shows crisp bubbles through a blurry rim.
- Filter environment lookups on curved mirrors by the tangential footprint (~2 / radius px), not the radial
  `1 / facing` one; the radial width averages the whole hemisphere into rims and turns them into uniform hoops.
- Specular from a probe alone loses the light at small sizes; evaluate the scene's light analytically as a finite
  area source on each mirrored path, widened by the pixel footprint with its energy kept, and fix its direction in
  world space so highlights survive orbit.
- Change one variable family per checkpoint and re-render every scene: lowering the deep scenes' reflection fill
  fixed giant interiors but dimmed every bead stream, caught only by the all-scene sheet.
- Light shafts seen toward the sun read as one fan from its vanishing point: shape them by azimuth round the world
  light axis (world-fixed, so orbit keeps them). A depth march over a surface pattern averages many columns per ray and
  leaves narrow, disconnected pencils; a few solid wedges are no better. Many fine rays with soft contrast.
- Find haze by ablation before retuning the suspect: the Extruded Bubble "shaft haze" was surface flecks outside Snell's
  window, and the grey corners were defocused giants.
- Measure against the mock in numbers where the eye disagrees with itself: zone brightness relative to the water beside
  a bubble, open-water colour per region. Mock-driven numbers settled reflection fill and deep-scene water at once.
- A face-reflection share must not scale the light's own reflection: dimming the mirrored water keeps clear glass, the
  highlight stays bright.
- A gather depth of field with fixed taps cannot draw a small bright source as a round disc at a coarse read level;
  scatter highlights as sprites and gather a clipped copy so light is kept.
- Budget by ablation before optimising: an exact early-out that looks free can be both small and inexact (half-float
  mips flush tiny coverage); find which population pays (here 2-6 px beads through the full shell trace) first.
- Porting lab scenes to Settings-only presets: convert each authored quantity in the space it was authored in (a
  view-space light at the scene's pitch, a screen-space stream), check every value through its control's `admit`,
  and prove the preset through the real activation path (pixel-equal to the authored scene). A scene that will not
  reach is a missing control or a wrong mapping; never a hidden value.
- A driver that clamps by design (passage intensity holds at 1 through loud music) pins anything read linearly at
  it. Give the reaction its own follower that mixes the clamped level with onset lifts and eases below the top, so a
  saturated passage still moves; test it on the real recordings' saturated windows, not on synthetic ramps alone.
- Time each draw by its program before cutting cost: the suspected pass is rarely the whole story, and a
  per-draw table names what disappears. Size floors in vertex stages ("at least half a pixel so specks resolve")
  turn every left-out instance (radius 0) into a shaded dot: cull zero size before any floor. A fragment whose
  result a later blend replaces whole (a sub-pixel bead's trace under its speck light) should not compute it.
- A camera that only rotates needs no simulation change to make a field world-fixed: rotation has no parallax, so
  place the field by the unrotated camera and wrap each point by whole periods round the heading. A wrap period must
  be per point and constant under the motion (for a turn: from the point's elevation, which a turn keeps), and wide
  enough at that elevation: a pitched view spans more azimuth near its top, so one period for every point shows the
  seam. Planar-depth tangent mappings are not rotations; check world-fixedness numerically before tuning anything.
- A product port of a lab scene: keep one source for programs and knobs (the lab imports both), render the product
  through its production host from a real recording, and compare with the lab at the same size before tuning anything.

**Ember Grain and the deep red ocean preset (EB, 2026-11-06)**
- An option layered onto an existing shader expression leaves that expression verbatim and adds only the
  difference in its own branch (`colour += (new - old) * amount`). Rewriting `colour += x` as `smoke = x; ...;
  colour += smoke` moved 23 pixels by one level in Preset 7 (compiler contraction); the verbatim form is
  zero-difference against HEAD. Measure the renderer's own noise floor first (two base runs): EB differs by one
  level on one pixel between identical runs, so judge identity against base-vs-base, not against zero alone.
- Smooth noise never reads as embers, however it is coloured or thresholded: a thresholded fbm became camouflage
  blotches. Glowing debris needs structure sized in pixels (1-2 px sparks in ~5 px cells, gathered where the cloud
  is thick) plus thin along-stream strands, with dark water between them; colour it from the light (a deep
  smoulder, orange only at hot cores) and let it lean only gently toward the light (burning things glow by
  themselves).
- Place a light by projecting it through the preset's own physical camera (Sunlit Surface: the refracted sun,
  which cannot drop below Snell's window), never by trial renders. A Deep Light just outside the frame still floods
  that corner with its broad glow lobes, and its fan has no dark gaps; a corner of distinct beams came from Sunlit
  Surface with Surface Brightness 0 and the sun put just off the corner by the camera turn.
- An eye inside the tank sees only a few units of water toward a near wall: composition density across the frame
  is set by the pose, not by population counts. Check visible counts per on-screen band (`eb_screen_stats`) before
  raising counts.
- Judge regional colour over several moments of a recording, never one frame: single frames swung warm share by 2x
  as populations moved.

**Lit Glass, Stream Lanes, Ember Band (EB deep red ocean, second pass, 2026-11-06)**

- Size a shell's rim in screen pixels in from the silhouette, `(1 - sqrt(1 - facing^2)) * radiusPx`, never as a
  band of the facing cosine: a facing band of `k / radiusPx` is about `k^2 / (2 radiusPx)` px wide, sub-pixel on a
  large shell, and read as a dotted hairline.
- A lit shell in a field of embers reads as glass by what it mirrors: a crisp pale line plus a string of seeded hot
  points just inside it (one per ~9 px of circumference, more on the light side) and sparse points on the face. A
  brighter or wider Fresnel band alone read as a golden marble; filling the interior read as amber.
- Never key a shell's seeded points to a whole count that follows its size in pixels: each step of the count moved
  every point, so a breathing shell's rim reshuffled (Lit Glass, 18 Dec audit: 10% of a large shell's rim points kept
  their places over a 4% change of radius). Count by octaves instead: two octaves share the rim, each cell keyed by
  its own octave, and as the shell grows each finer point is born and each coarser one lapses at a size of its own
  (93% kept over the same change).
- Light added on top of OIT glass (`sceneTransparent(rgb * alpha + light, alpha)`) brightens without adding coverage:
  the weighted average returns it exactly where one layer covers the pixel.
- Glitter is a broad glint on tiny beads: the bead glint's lobe exponent at 2-4 px is a few units, so it fills the
  bead. A lit-glass mode attenuates that glint (a multiplier that is exactly 1.0 at 0, bit-identical) and draws a
  ring instead; the stream then reads as micro-bubbles.
- In the near (defocus) layer drop the fine detail and widen lines by the lens circle, but keep the hot points: the
  lens spreads them into the bokeh discs a defocused lit shell shows. Fine sharp lines in that low-resolution layer
  stair-step.
- Shared paths again: gathering chains into lanes, gathering ordinary births and banding the dust all use one axis
  (the stream's Source -> End midpoint along the stream). Author the band by moving that path, then project it
  through the preset's camera before rendering.
- Gathering a population off its inlet faces starts members mid-water: give them a fade over a share of their run
  (beads: a fifth; shells already fade in from alpha 0), never the wall fade's few radii.
- A mask that confines a glow to a band removes it from places the goal still lights (embers caught in the beams
  near the light): let the light's own lobe reopen it, or the shaft corner loses its glitter.
- Concentrating a population raises local density by the inverse of the kept spread: re-author counts after
  gathering (P9's small bubbles 110-130 -> 40-60), or the band reads as a crowd.
- Comparisons of the same inputs on EB are not bit-exact (weighted OIT over thousands of micro-glass fragments):
  tests compare within its noise floor (max 2 levels, under 1e-4 of pixels), measured, never zero.

**Heightfield land: growing and deforming one surface (Neon Lake, 2026-11-11)**
- A stored cubic cannot stand in for a generated surface. Storing samples of a procedural landscape and drawing
  their cubic changed 12-38% of the picture: the generated land had creases (an edge profile carried outward) that
  no smooth surface through samples reproduces. Store what is authored as a **delta over the generated surface**
  (zero where untouched) and add its cubic: an untouched extension is then the generated surface itself.
- A finer mesh is a visible change even when the height function is the same: it draws creases and thin ridges the
  coarse mesh aliased. Refine only where the content changed (the painted bounds), never with the grid's extent.
- Decide exact zero (water) on exact reads (`texelFetch`), take heights from the filtered read: hardware bilinear
  weights are 8-bit, so a filtered read beside a nonzero neighbour is not exactly zero, and the same texel read
  from a larger texture rounds differently (a few single pixels differ; say so, do not chase it).
- Give every origin-relative quantity (distance fades, curvature, mark lattice, camera floor) one stored origin;
  measuring from "the data's edge" moves them all when the data grows.
- Splitting part of a triangle lattice: step counts must nest (1, 2, p even, 2p), a shared edge takes the finer
  side's steps, and both sides must place a shared point by the same share (`a + (b - a) * (k / n)`, never
  `(b - a) * k / n`: 2/8 and 1/4 are the same float, the products are not). Test: every interior edge belongs to
  exactly two triangles.
- Per-vertex deformation indexed by a property of the surface (elevation lanes) tears along that property's
  contours unless the index cross-fades: blend memberships (they sum to 1), read tables through a smooth filter,
  index by the smooth surface (not its bilinear cells) and replace hard `max` floors with an eased bound. Prove it
  on the GPU's own height function against a control with the blend removed.
- Landforms that appear with a drive: a fixed site lattice (integer hash, compact bumps with zero slope at the rim,
  radius at most half a cell so a 3x3 block holds every contributor) with a per-site wake level; calibrate the
  drive on recorded music first (the first scale put ordinary passages at 0.26 and nothing showed).
- Geometry the camera floor cannot know about (music-driven forms) should give way round the eye rather than raise
  the floor: a floor tall enough for a spire lifts every authored low view when the control is merely enabled.

**Heightfield land, second pass (Neon Lake refinement, 2026-11-12)**
- A dip must be sized by an absolute term, not only a share of what stands there: a share of low land (dunes a tenth
  of the height scale) sinks a few hundredths and reads as nothing. Bound it under the room above a floor with
  `room * tanh(law / room)`, and let the form's own profile scale the result (`most * tanh(k * press)`). Saturating
  the press against the room instead flattens low land's bowls into shelves with sharp rims: prove smoothness by
  where the curvature sits (max over mean of the second difference across the bowl: 10-13 for the shelf, under 2
  for the profile-scaled law), not by a step bound, which both pass.
- Forms that only lower the land need no wide clearance round the eye (the camera floor never needs them); give
  way only over a short reach, or every default view's near ground stays untouched.
- Refine a mesh under the tiles that changed, not under one bounding box of them: two far corners refined everything
  between (5.49 ms against 2.29 ms with tiles). Steps along an axis that depend only on the column (or row) keep
  split and unsplit neighbours nesting, so the crack-free rule still holds per edge.
- No CPU-side cache of large static geometry once it is on the GPU: an lru_cache of float tuples keyed by an
  edit's bounds kept 22-30 MB per entry after upload, after the mode left and after the host released. Build per
  change into a compact array, upload float32 bytes, keep the handle only.
- Per-frame CPU work that depends only on settings (the camera floor's cell reads) is resolved on the edge where
  its inputs change, keyed by the record's identity and the values, and reused at rest (194 Python calls a frame).

- Continuous play across songs: chain the recordings into one clip (shifted timestamps, capture serials continued)
  and replay once; a fresh activation per song hides what a follower carries over the boundary.

## Operator-triggered appearance review (reference checklist)

Automated image differences are not aesthetic acceptance. Previously implemented work is operator-accepted; use the
following reference checks **only if** a newly observed regression or new transition tranche requires targeted
appearance review:

- [ ] appearance and timing with actual photos at authored durations, including optics/depth controls;
- [ ] Glass Shards Collide / Shards Break Again, and Crumble Slabs Collide (default and low Collapse Depth), judged in
  motion;
- [ ] Crumble crack complexity at its default and debris;
- [ ] Motion Trails on every transition descriptor/request surface that offers it: strength and length
  on real photos;
- [ ] Photo reflections: Block Spins Edge Glass in both halves of diagonal spins; Glass Shatter's and
  Exploding Tiles' reflections on real photos (deliberately subtle: look at full size);
- [ ] Motion Blur on every shared-3D transition that exposes it: strength of the 360-degree shutter at
  its default duration and at short durations, blur edges on real photos, High and Balanced;
- [ ] 3D Block Spins Edge Glass: Reflection, Refraction and Both on real photos in every direction, next
  to Off (the sheen and gloss must read the same);
- [ ] Exploding Tiles: build-up, rumble and detonation timing, burst and drift pacing (debris clears by ~65-80%), side
      colour, sparks, shadows and flash strength on several photos and directions; 3D Detail High vs Balanced vs
      Performance on both displays, including cost with active Visualizers;
- [ ] both displays with active music and representative heavy load: Visualizer freshness, frame-spacing tails and
  transition first use;
- [ ] Direction labels on real photos: "Left to Right" moves from the left, Burn's "Top to Bottom" and diagonals burn
      from the top and its ash falls, Block Spins' diagonals sweep from the named corner;
- [ ] Beam on real photos in several directions and colours at its default duration and longer: the blade's look
  (core, band, halo), the light it casts, steadiness (no flicker anywhere), spark density and fall, the scorch's
  strength and how it cures, Glow, Scorch and Cure Time at both ends (a slow cure crosses sooner);
- [ ] Burn's Flames and Ember Veins on real photos in every direction: flame height and colour
  with Glow Intensity and the two colours, the wall of fire along a vertical edge, how visible the veins are at
  different Char Widths;
- [ ] Cube Turn on real photos in every direction: turn pace, how far the camera draws back, the
  backdrop's dimness, Gloss;
- [ ] Disintegrate on real photos in several wind directions: grain size, wind strength, swirl, the noisy
  front and fade; High vs Balanced on both displays, and GPU cost with active Visualizers;
- [ ] Page Curl (laminate roll) on real photos from every origin: roll size and growth across Curl
  Size (the thinnest roll on Performance's coarser grid especially), pace, the print's colour on the roll, the clear
  coat and Gloss, the shade under the roll, High vs Balanced vs Performance smoothness of the roll on both displays;
- [ ] Blinds 3D Slats on real photos in both orientations: the wave's pace, slat
  lighting and Slat Gloss, the shade through the gaps, 6 vs 48 slats, High vs Balanced;
- [ ] the installed/frozen build: activation and Settings round-trip, repeated switch/interrupt/retire.
