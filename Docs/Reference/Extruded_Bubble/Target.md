# Extruded Bubble: the target

What Extruded Bubble is to look like and how it is to react, in the operator's words and the rules drawn from them. The
mode is an accepted baseline (`Current_Plan.md`). The builder's page is [README.md](README.md); what was built and
failed on the way is history ([attempts](../../Historical_Work/Extruded_Bubble_Target_Attempts.md),
[investigation](../../Historical_Work/Investigation.md)). Section numbers 1, 2 and 8 are cited by code and tools. Preset
values are the operator's and never test values.

## 1. Visual target (the operator's mocks, 17 and 18 Oct)

Seven frames in `Docs/Reference/Extruded_Bubble/Targets/Originals` (three looking up toward a sunlit surface, one with
wake tendrils, the abyss, camera down, the diagonal orange stream) plus two annotated **informational mocks**
(`Docs/Reference/Extruded_Bubble/Targets/Originals/Informational mock.png`,
`Docs/Reference/Extruded_Bubble/Targets/Originals/Informational mock 2.png`, blue and copper) whose detail panels name
each material requirement: broad specular from the light with inset peaks, real front/back double rims with Fresnel and
colour separation, spherical volume with refracted background, merged bubbles with continuous surfaces, wide soft
shafts, and dense micro-bubble trails ("no ribbon/sperm lines"). Where a mock shows a seabed or ribbons, the operator's
later rulings below win.

| # | Element | What it must look like | Measurable goal |
| --- | --- | --- | --- |
| T1 | Bubble shell | Thin clear film: dark-ish interior that shows the water behind it slightly bent, a bright Fresnel rim, one or two sharp specular glints, faint iridescent (thin-film) fringes toward the rim | Rim brighter than centre at every size; transmission bends the background (not a flat alpha disc); iridescence varies with view angle and film thickness |
| T2 | Silhouette and size range | Perfect circles from a few pixels to a third of the card; touching doublets/triplets | Exact sphere silhouettes at any size (no tessellation facets), depth-correct intersections where two bubbles touch |
| T3 | Overlap | Bubbles in front of and behind each other, each still visible through the others | Order-independent: the same picture whatever the draw order (G3A) |
| T4 | Depth and focus | Near bubbles large, soft and bokeh-like; far ones small and crisp; a few hundred micro-bubbles in columns | Per-bubble defocus by depth; thousands of micro-bubbles within the tier budget |
| T5 | Water above | Bright Snell's-window surface with moving ripples and refracted sunlight at the top of frame | Animated surface normals, total internal reflection outside the window, brightness falling off with depth |
| T6 | Light shafts | God rays from the surface fanning down, broken by the surface ripples | Reuse the shared `LightShafts` (landed 2026-10-17) with a surface-pattern source |
| T7 | Below | **A palette-coherent murky abyss, not a seabed** (operator 2026-10-17, supersedes caustic seabed) | Darker with depth; the seabed primitive stays unused by Extruded Bubble (the [Kelp Habitat](Kelp_Habitat.md) is the operator's later, separate choice) |
| T8 | Trails | **Discrete tiny-bead trails and rising chains** (operator: "no ribbon/sperm lines", supersedes wake ribbons) | Individual micro-bubbles; G4 ribbons are not demanded |
| T9 | Water volume | Blue absorption and in-scattering with distance; darker abyss | Distance fog in the medium's colour, deeper = darker |
| T10 | Camera | Framed internal camera that can look up, level or down | Shared FC capability with Bubble-specific bounds |

**The goal pictures** (`*Goal.png`) refine composition and material and are the authority for appearance; the rulings
against a seabed and ribbons hold beside them. Stills say nothing about the musical response or how things appear and
leave.

| Goal | Distinct requirement | Authoring versus shared architecture |
| --- | --- | --- |
| P1 | Readable quiet rings and dust in the scene as it is | Its idle picture is accepted |
| P2 | Neutral silver glass, dark water, bright overhead opening | Existing light/water/surface controls; clear front/back shell optics must remain legible |
| P4 | Brighter blue water, broad descending shafts, varied shell depth | Physical ray geometry and coherent medium first; authored reach/softness and lens composition afterwards |
| P5 | Deep blue contrast, violet film, diagonal streams, restrained particles | Existing film/stream/spread/band controls over correct material and world population |
| P6 | Cyan/violet glass and caustic-looking background | Existing colours/glass/veils do not provide rocky geometry. Its pictured floor is outside the current explicit no-seabed contract; do not claim that haze substitutes for it |
| P7 | Copper-lit clear shells, diagonal microbubble streams, broad warm upper-right illumination over dark teal water | Shared light/optics first; substantial particle, stream, camera and glass-emphasis authoring remains |
| P9 Deep Red Ocean (`Preset7Goal.png`, 6 Nov) | The same goal read literally: near-black teal water, burning ember grit and strands on the diagonal streams, copper-lit shells, warm beams from the upper-right corner, defocused foreground, but no shell close to the lens (operator, 14 Nov) | Shared, each dormant at 0: **Ember Grain** (Water) turns the dust clouds into grit, strands and sparks; **Ember Band** (Water) keeps them along the stream's axis; **Lit Glass** (Glass) lights shells and beads in the light's colour; **Stream Lanes** (Bubbles) gathers chains and SCENE births toward that axis; **Wake Tint** (Bubbles) colours wake strands with the light. The rest is authoring (Sunlit Surface with Surface Brightness 0, sun placed off the upper-right corner by the camera, stream path moved so its axis crosses the frame where the goal's band does) |

P7's goal is clear spherical shells, separated highlights, readable interiors and dark space between streams, never a
field of orange points and bokeh. A mismatch there does not call for more global population or brightness: compare
isolated glass and particle layers before changing controls, and match camera and focus before laying a difference to
depth of field.

Not in the target: hard cast shadows without a demonstrated receiver, GTAO or screen-space reflections without
an actual target need. **Operator, 20 Oct:** the fiery example's debris/gas/smoky appearance,
proper stream source points and useful EB camera control/centring are in scope, with whatever bounded runtime or shared
architecture the examples require; no blanket exclusion of volumetric smoke or fire may exclude needed gas, wisps or
volume. EB's open volume need not inherit Neon Lake's camera restrictions. `tools/labs/extruded_bubble_lab.py` and its
`ExBubble1`–`ExBubble6Diagonal` variants are comparison assets; matching a lab still does not establish the product's
emitters, lifetimes, reactivity or physical camera.

**The physical world.** Simulation positions and radii are world units in the fixed domain owned by
`extruded_bubble_geometry`; all ordinary, union and wake packing preserves them directly. The camera neither spawns nor
places populations. GPU procedural populations use the same world stream and basis; zoom, aspect and pose affect the
projection only. Authored counts are global, with no per-view copies. The fixed length conversion calibrates nominal
size at one reference distance, so near and far have true perspective elsewhere. The camera has an authored place in the
world, flight relative to itself, a lens FOV of its own and an Aim marker in the volume; panning moves the physical eye,
never the lens off its axis.

**A finite world** (operator, 22 Oct): open water that is populated is preferred, without building populations around
the camera; where that cannot be, the world is finite and the camera's movement is bounded. Every special 3D control
respects the same legal area through one shared pure resolver. It adds no visible walls.

**Spheres on the screen.** Ordinary and fused geometry use common pinhole rays and bounds. Off the axis a sphere may
elongate as a rectilinear lens makes it, so T2's circles are no numeric test there; but both paths agree and the
material reads as a sphere. Near-plane and eye-inside guards never collapse a valid bound nor shade a surface behind the
eye. Lifetime alpha reaches the material without scaling the physical radius. Union opacity follows smooth-min surface
weights; reacted radii preserve connected contact edges without snapping the first layout. Pops retire smoothly over
seconds without a separate growth of the radius. The near surfaces of both use the shared defocus pass, with Focus and
Aperture and a lens budget that scales with resolution.

## 2. Reactivity: its own simulation (operator 2026-10-18, supersedes "reads original Bubble")

**Operator, 20 Oct:** accepted 2D Bubble sets the minimum *response scale*, especially the
immediate strong changes in `anything_mixed2.jsonl`. In idle EB must slowly settle into a collapsed resting state
across size, drift/sway, stream, beads/wakes, rays, emission and ambient/surface motion. Nothing remotely fast;
no autonomous idle size oscillator; section 8's light idle energy is subordinate to this.

**At idle** (operator, 22 Oct) enabled particles remain visible but lose glow and most of their
active size. Ordinary/fused bubbles remain visible at their smallest resting size, with no breathing, and
continue slow physical source births, travel, Surface breach where applicable and real scene exit. Idle is
not a simulation freeze or a global population fade. Free bead chains instead fade out smoothly during idle
and fade back in when musical activity returns; visible stalled chains fail this requirement. Preserve zero
authored amounts, physical identities and ordinary lifetime/near-lens visibility rules.
Measurements and the failed ways are in the
[investigation](../../Historical_Work/Investigation.md).

**Breathing** (operator, 22 Oct): use *visually confirmed* 2D Bubble with **Dynamic Floor ON** as
the minimum music-correlated breathing benchmark. The ideal EB result matches or exceeds it while EB has **Dynamic Floor
OFF**, without extreme Sensitivity, periodic fake idle breathing or a tiny fast pulse unrelated to musical phrases. This
applies separately to large and small stable identities: compare relative resting-to-crest size, musical onset/release
timing, downward contraction and passage-to-passage variation on the same captured recording. The 2D floor can respond
adversely when the track's dynamics change and the automatic floor engages; do **not** copy that failure or require EB
to turn its own floor on. The two runs deliberately have different floor settings; document both. Also test 2D floor OFF
and EB floor ON only as diagnostic contrasts when needed. This is a *quality/fidelity* comparator, not an instruction to
share the 2D DSP implementation or mutate operator-authored presets. Judged on synchronized native pictures of the same
recording.

The simulation's current reaction strength spans contracted rest and musical expansion; nominal size is not a lower
bound. Quiet strength owns contracted rest independently of the loud handle. At quiet strength .15, large rest is about
.52× nominal and small rest about .64×; large/small full-drive crests at high .6/.8 are 3.4×/4.2×. Zero strength
disables size reaction. The deepest rests (.13× large, .35× small) come at .5 (`reaction_scale` in
`large_body_breathing.py`). Minimum size and maximum excursion are separate acceptance measures. Compare mature,
nonpopping stable identities against accepted 2D, including the big population and projected/visible size at fixed
depth. Do not count entry fade, pop shrinkage, changed perspective or a departing identity as musical contraction.
Large-body phrase-edge support must not outlive the current positive body change and pin size through falling music.

Size follows clean body bands and their changes, with distinct bass-led large and vocal/high-led small lanes.
Discrete onset events accent motion/light rather than sustaining size between attacks. Very quiet input must
blend gently into the long collapsed-rest release without an abrupt threshold switch.
Large held support develops in sustained loud passages; soft passages must retain significant downward breathing.
Small change authority and flow/emission/rays must retain headroom under held bass, rather than all following the
maximum passage level. Sustained Response strengthens large loud support and responsiveness to change, not an
inflated ordinary-small plateau. Range and preset endpoints are part of any proof.

Ray Softness must reach both the angular sun fan and the marched Deep Light shaft pattern. The Light Rays Range is
resolved once (`ray_strength`): its ends are the real quiet and loud strengths, with no hidden multiplier at rest
([Light rays](Motion_Reactivity_Viewport_Plan.md#15-light-rays)). Shimmer/phase comes from the logical simulation, with
gentle release rather than a pause reset. A shader that links proves nothing about the look of the shafts.

Free and attached bead bubbles have at most roughly −10%/+10% musical size variation. A changing parent's radius moves
the wake attachment, while nominal parent size seeds bead dimensions and trail extent. Every visible attached bead
remains strictly smaller than its current parent, including the half-pixel raster limit; fade/hide a bead if a
tiny/fading parent cannot support that bound. Keep nominal size through retirement rather than rebinding to a compacted
slot. Slow idle must remain visibly alive: particle amount keeps its authored quiet endpoint instead of inheriting the
stream's resting-motion attenuation (density squares emission). Amount changes density alone, at one fixed radiance per
point (`speck_amount`). Displayed particle size and glow release separately on the logical activity follower. Authored
radius owns subpixel energy at the raster floor, so display contraction does not also erase quiet light; SCENE
entry/wall/exit fades still use the contracted display radius. This visible resting population applies to particles and
ordinary/fused bubbles, not free bead chains, which fade out at idle. Zero authored amounts remain zero. The
ray-strength and particle-amount followers have a modest extra release (operator): min(150ms, 20% of their own release).

Each population resolves its authored Range once. Bead Chains follows the slow passage, swung a little by the beat,
independently of Particles; snow and attached fizz use already-resolved emission. Continuous budgets fade the fractional
final mote, including the snow fragment; quality thins each stable wake instead of dropping entire owners.

Large/Small count Ranges bound new admission including identities still retiring. A lower newly selected ceiling
allows previously admitted records to fade, then waits for their slots rather than deleting them. Musical
drivers must remain normalized before count interpolation. Small bubbles primarily track vocal/body changes
with restrained held support; a sustained vocal plateau must not turn the whole small field into hero-size shells.

View-aware crossing/overlap handling supplements world contacts using the existing camera's derived projection. First
make depth readable through fixed world/source placement, perspective, transparency, depth attenuation and near DoF. The
operator's copper mock/product comparison demonstrates that projected overlaps can look convincing; preserve those
crossings rather than triggering every screen intersection. Intervention is for persistent unreadable overlap only. It
must track stable pairs, depth and relative motion, never redefine the world around the camera or teleport distant
surfaces into a fusion. Use continuous steering/approach or extremely gentle opacity retirement as the authored response
permits. Prove crossings with a fixed camera before an orbiting one. Pops must fade opacity, not implode geometry.

Extruded Bubble has its **own** logical simulation: a 3D population (large/mid bubbles, small bubbles,
bead chains, fizz, particulate) with its own spawn, streams, drift and sway, collisions (Fuse / Pop / Bounce), breathing
and reactivity, advanced by its own frame runtime from a logical tick hook on the **sole Visualizer clock**. It reads
the existing audio feeds (fixed loudness, energy bands, transients, the event scheduler) and adds no clock, capture,
DSP, floor or renderer-owned simulation. Original Bubble is only a guideline, for gradients, drift, breathing motion and
visual smoothing, nothing more: never shared code, settings or a projection, and Extruded Bubble is free to be better
and unique (operator 2026-10-18). Original Bubble stays untouched and its replay unchanged. The native core draws the
simulation's immutable frame snapshot.

## 8. Product requirements recorded from the operator (2026-10-17)

- **Collision behaviour (operator 2026-10-17, supersedes the two-way ratio):** a triangle control with **Fuse**, **Pop**
  and **Bounce** at its corners; the node the user places by mouse inside it sets the three ratios (barycentric). Bounce
  is a gentle elastic push apart. Checkboxes choose whether it applies to **Big**, **Small** or **All** bubbles; bubbles
  it does not apply to pass through each other freely. Earlier note: a settable ratio of **merge** (touching bubbles
  join with a neck, `sceneClusterRay`) versus **pop** (a very gentle fade out) when bubbles collide; merges must vary
  (sizes, neck width, orientation, two to four members), never one uniform shape.
- **Trails:** dense wakes of tiny bubbles behind mid and large bubbles that follow the drift.
- **Reactivity priorities (operator 2026-10-18):** breathing; drift rising and falling with intensity; stream speed
  rising through saturated passages; particle emission (specks, dust, trails), especially in 3D. Quick attack and slow
  decay on all of them, the stream above all: never a stutter, judder or sudden stop. Each is a range-slider (EB5a)
  candidate. A light idle energy in silence (original Bubble does this well). Fixed-scale drivers only (passage
  intensity, onsets by musical weight): no dynamic floors; room to optimise rather than Bubble's specific simulation.
  **Sustained loud passages** need their own response (drift, stream speed and especially the small bubbles reacting
  through sustained loudness, not only hits); always check them on the real recordings in `logs/visualizer_recordings`.
  Avoid pinning almost everywhere: big bubbles may hold large through sustained loud passages (better than flickering)
  while small bubbles and motion compensate with their breathing and movement; real-music volume decides it.
- **Reactivity:** light shafts react to the music (intensity, spread or flicker), alongside bubble breathing, speed
  and drift, all through Extruded Bubble's own logical simulation on the sole clock, never a second clock or DSP.
- **Sizes:** strong variation with a slight bias to small bubbles, authored by on-screen size bands.
- **Camera down:** a darker abyss below, not an ocean floor (operator 2026-10-17); the seabed primitive stays
  in the library unused by Extruded Bubble.
- **Highlights and colour (operator 2026-10-17):** highlights sit toward the light and inset from the rim, never
  merging with the edge; glints read as light on glass, not stars; bubble colour follows the scene's water and light.
- **Look:** parity with all six mocks, judged side by side at full resolution with crops
  (`tools/labs/extruded_bubble_lab.py` renders one variant per mock against it).

- **Presets (operator 2026-10-18):** each mock must eventually be an easily achievable preset.
- **A preset is a whole scene (operator, 8 Dec: "the scene feels like a true scene without gaps from all
  orbitable/travelable directions. That is a weakness many presets in Bubble have where lighting or Bubble bands are
  hyper focused"):** from every direction the camera can orbit to or travel through, the preset reads as one continuous
  world: water, light, shafts, bubbles and particles fill the view with no empty side, no lighting or band that exists
  only for the default view, and no edge where the world visibly stops. Judged from stills at the default view and from
  at least the four sides, above, below and a travelled position. New presets meet it; the existing ones get their gaps
  filled in the [QoL round](../../Tasks/QoL.md), and only where their default view keeps its fidelity, activity and
  busyness ("their default positions must not lose fidelity/activity/busyness").

## 9. Light, glass and the tank

- **One emitter decides.** Surface (directional sunlight) or Deep (the Light Source's own place) governs the medium's
  light, core glow, glints, scattering and attenuation. Source and End may shape the lit region, never a second,
  contradicting emitter. Deep reads the direction from Source at each particle and each traced interface; Light End
  never redirects a highlight. Moving both ends of a directional light together moves nothing.
- **Lighting Coverage:** no preset or CUSTOM value is ever migrated to SCENE. BEAM's fixed-depth masks
  and attenuation are an accepted artistic baseline: experiments with physical light stay in SCENE.
- **Light Strength** owns glints (analytic and probe), tiny-shell, bead and snow glints, water glow and caustics, the
  shafts' share and the particles' direct scattering, each exactly once. The fill from the surroundings and the
  particles' faint ambient light remain at strength 0.
- **The water plane retires bubbles only under a Surface light.** With Deep light an unseen ceiling retires nothing.
  Opacity at entries, exits and walls fades over distances tied to the bubble's own size, never over a broad share of
  the tank.
- **Sizes keep their meaning.** Reacted radii decide contacts and wake attachment, nominal size decides mass and beads.
  The glass wall keeps its authored thickness with distance: filtering never thickens it or closes its air core. Which
  tiny shells sparkle follows the bubble's id, so breathing never reseeds them.
- **Flicker in tiny shells is cured in the arithmetic** (the perpendicular-distance sphere test), never by dimming,
  resizing or more samples, and is proved through real reflection and composition.
- **Near the lens** a shell is defocused strongly from about half the view and fades before it fills it; its identity,
  contacts and motion go on. Off-axis slivers and smaller neighbours of a union keep their own protection.
- **Refill** takes its passage length from the chosen inlet faces and the real tracks, not from the tank's longest side.
- **The camera** orbits the tank's fixed centre from 15 world units at a reset, looks into the tank and never into its
  inlet plane, and stops three world units before every face; one resolver admits the eye for flight, orbit, pan, dolly,
  Aim and the 3D editors.
- **Passage loudness** is derived at the frame runtime from the same body bands that drive breathing, never from the
  shared bar loudness; a replay from recorded sound must cross that same edge.

## 10. What makes the look

Learned while the mocks were matched. A change to one of these parts keeps to it.

**Glass**
- A bubble is lighter than the water everywhere: a faintly milky interior over the scene seen through the lens, a wide
  luminous wall, a rim at least as light as the wall. Its reflections are soft and spread along the wall; round soft
  highlights sit inset toward the light, about .62 of the radius, with a fainter one opposite. Mirrored where physics
  puts them, they land on a large bubble's edge and merge with it.
- The physical band of total reflection covers the outer quarter of the radius and reads as a hoop. The shell uses a
  thin one (an effective index near 1.15) and adds the light a rim scatters in, for a grazing reflection sees only dark
  water.
- The soap film only modulates, in patches, with the greens folded out. No fixed blue or white and no second light:
  every highlight comes from the scene's one light.
- The light's own highlight is worked out analytically, as a source with a size, on each mirrored path, widened by the
  pixel's footprint with its energy kept, and fixed in the world so that it holds while the camera turns. A probe alone
  loses it on small bubbles. Dimming what a face mirrors never dims that highlight.
- Lookups of the surroundings on the curved mirror are filtered by the footprint along the rim (about 2 / radius in
  pixels), not across it (1 / facing), which averages half the sky into every rim and makes hoops.
- Glints are soft cores with short rays; long four-pointed stars read as stars.
- Light added to transparent glass goes on top without cover (`sceneTransparent(rgb * alpha + light, alpha)`).

**Before the focus**
- Blur strongly in front of the focus and gently behind it; blurred alike, every distant bubble has a halo.
- A defocused giant hides the sharp scene behind it: mostly opaque, filled with a blurred view of the background. A
  clear one shows crisp bubbles through a blurry rim.
- Small bright sources are scattered as sprites and the gather gets a clipped copy: fixed taps draw no round disc.
- In that layer fine detail goes and lines widen by the lens's circle, but the hot points stay: the lens makes its
  discs of them.

**Water and light**
- The surface reads as water only by sunlight refracted through wind ripples made of noise, stretched by perspective
  and fading with distance. Sums of sines read as patterns, Voronoi cells as mosaics. Ripples shape light, never cover:
  window or mirror decided for each ripple breaks into blocks.
- A window onto one flat sky colour breaks into hard blobs at every ripple's critical angle; let the sky dim toward the
  horizon, with strong fog and gentle slopes.
- Shafts need a streaky source and the sun where it is seen from under water, refracted. Seen toward the sun they are
  one fan from its vanishing point, shaped by the angle round the light's axis in the world: many fine rays of soft
  contrast. A march over a surface pattern leaves short pencils, a few solid wedges are no better.
- The medium's scatter fades in by its mean transmittance; faded for each colour, a glowing water turns brown.

**Embers and lit shells** (the deep red ocean)
- Smooth noise never reads as embers, however it is coloured. Glowing debris is made in pixels: sparks of 1 to 2 px in
  cells of about 5, gathered where the cloud is thick, with thin strands along the stream and dark water between. Its
  colour comes from the light, orange only at hot cores, and it leans only gently toward the light.
- A shell's rim is sized in pixels in from its outline, `(1 - sqrt(1 - facing^2)) * radius`. A band of the facing angle
  is thinner than a pixel on a large shell and reads as a dotted line.
- A lit shell among embers reads as glass by what it mirrors: a crisp pale line, a string of hot points just inside it,
  a few on the face. A brighter or wider rim alone read as a golden marble, a filled interior as amber.
- Its seeded points follow its size by octaves, never by a whole count: at each step of a count every point of a
  breathing shell jumped.
- Glitter on tiny beads fills the bead. Lit glass dims that glint and draws a ring, and the stream reads as small
  bubbles.
- What confines a glow to a band also takes it from places the goal still lights: the light's own lobe opens it again.

**Placing things**
- Place a light, or a band, by projecting it through the preset's own camera, never by trial renders. A Deep Light just
  outside the picture floods that corner; a corner of single beams is a Sunlit Surface with Surface Brightness 0 and
  the sun put just off it by the camera.
- An eye in the tank sees few units of water toward a near wall, so how full the picture is comes from the pose. Read
  the bubbles of each size on the screen (`eb_screen_stats.py`) before raising a count.
- Lanes, births and dust gather to one axis, from Source to the middle of End: move that path. Gathering raises the
  density by as much as it narrows the spread, so author the counts again after it. Members that start in the middle of
  the water fade in over a share of their run (beads a fifth), never over the few radii of a wall's fade.
