# Shared scene3d GPU resources

The catalogue of every primitive and shared service (consumers, harnesses, native-ladder ids, potential classes, planned
ones) is `Docs/Reference/Primitives.md`; this file keeps the resource-level detail.

**The native core draws every mode and transition and owns their GPU resources** ([the engine's
design](../Future_Work/Native_Core_P2_Engine_Design.md)); shader texts are GLSL 4.60 for Vulkan, with OpenGL as the
fallback. `rendering/quick/scene3d/` holds what the core's passes are made of: shader texts, block layouts, sizes and
values.

**Sections marked "reference stage" describe `tools/gl_reference/`**, the Python OpenGL owners two labs, the core's
checks and tests draw with; no product module may import them (`tests/test_product_imports_no_pyopengl.py`). Their
geometry, limits and rejected approaches bind the native owner too, which `Primitives.md` names.

Visualizer content quarter-turns use the shared scene-frame orientation and the target's final composite. The logical
camera viewport swaps axes for odd turns at unchanged pixel scale; integer texels map back into the fixed physical stage
without another target or pass, or changing the camera and world payload. Overflow stays in the oriented scene frame and
clips to the same physical window. Transition frames are not turned.

## Rejected Extruded cast-shadow receiver and Scene3D camera (R-120/R-121 consolidation)

Early receiver attempts produced triangular near-footprint casts or a corner-only sliver even at long distance. A
translated top cap is **not** the requested cast: any future operator-approved design sweeps from the bar's base
footprint toward the shifted upper silhouette, stays visible without gigantic side smear, and respects screen-edge
clipping and overflow without shrinking the authored Spectrum geometry. These experiments stay rejected and disabled;
the full history is `Docs/Historical_Bugs/R-125_to_R-128_Extruded_Cast_Shadow_Failure.md`. Sphere's turn, tilt, box and
Edit cage share the live Scene3D pose authority, not preset-managed camera copies.

## Shared framed-camera and transparent-scene admission contract

The opt-in **framed 3D camera capability** is implemented in `core/settings/framed_camera.py` with the existing
view-orbit/scene-transform declarations and shared physical projection/admission helpers. Neon Lake, Extruded Bubble,
Waveform Ribbon and Concrete Rain are current consumers (each declares `framed_camera` in
`core/settings/visualizer_mode_registry.py`); future modes reuse this owner rather than repeating per-mode camera
plumbing. The outer retained card and CUSTOM stage remain fixed, while its content orbits/pans/zooms inside
CARD_INTERIOR. Mode declarations supply bounds, pivot, pan/zoom safety, fit and near-plane behavior; do **not**
globalize landscape angles, wrap bounded modes, give future modes copied camera controllers or change unframed 3D
behavior. Live gesture pose persistence stays with the existing view-pose/presentation owner; a mode's authored initial
pose retains its declared Settings/preset keys.

Perspective is the only camera projection for every 3D mode. The 28 October "Orthographic default" decision is
superseded: Orthographic was removed from the whole project on 5 Nov 2026 (operator), including `orthographic_matrix`,
the parallel-ray branch of `rendering/gl_programs/framed_camera.py` and every per-mode Projection control. That GLSL
supplies the explicit Perspective per-pixel ray origins/directions and footprints.

A consumer with overlapping translucent geometry uses the shared primitives, never a mode-local copy: lazy attachments
and depth, order-independent transparency (no transplanted special-case glass logic), the fitted shadow maps and the
optics. Inactive consumers allocate and pay nothing for them. Validate opposite-order overlapping renders, near-plane
crossings, card resize and mixed DPR, alpha/depth/bloom agreement, context loss and retirement, both displays and the
CPU/GPU budget. A primitive may be proved by a small test scene without shipping a consumer. Particle ribbons and
volumes are demand-driven. `Docs/Reference/Visualizer_Reference.md` owns visible and view-pose semantics. The rejected
Extruded Spectrum shadow is not re-enabled by the shadow owner existing.

### Rules of the framed camera

- Bound the eye, never the sliders: a near-flat horizon is a pose, entering the land is an eye position. Derive the
  floor from the shader's own height function (Neon Lake: cell maximum x Terrain Height x detail, the music's actual
  lift, the ripple crest, the continuation past the edge). A constant "tallest peak" floor lifted every preset's eye.
- A wider screen-space envelope is not a camera bound: keep `scene_pan_envelope` loose for a physical camera and let the
  eye bounds protect the scene. An old screen-space fit (scale and offset after projection) is a lens shift, which an
  on-axis camera cannot match both near and far: convert poses by least squares over many visible world points.
- Raster passes use homogeneous clip from view depth (numerator linear in view position), the sky ray the same
  right/up/back and tan, and one per-frame CPU view object (`BasinView`) serves every CPU projection, never a second
  CPU camera.
- The lens has one owner, `viewport_tangents`: it caps the horizontal view at `FRAMED_MAX_HORIZONTAL_FOV_DEG` and solves
  the vertical tangent from it, so every consumer gets the cap with no copy. What scales pixels by the aperture divides
  by `effective_aperture_scale`, which is the aperture itself below the cap. Pan stays on the authored lens: it is pose,
  and the eye must never depend on the card.
- A spec's `fov_range` is the only lens range: the Settings slider is built from it, and the Studio wheel, preset repair
  and admission read that slider.
- Diagnose a "wide-angle" complaint from the lens the card really draws (its record and `viewport_extent`), never from
  the settings file alone: CUSTOM profiles can hold a stale entry the card does not use.

## What binds a pass and its resources

Lessons of building the shared 3D on the native core. A new one is added here; what binds an effect's look is in
[Transitions](Transitions.md#3d-foundation-lessons-binding), the traps of each primitive in the [Native Port
Playbook](../Guides/Native_Port_Playbook.md).

**Targets and samples**
- No blit resolves (~0.5 ms at 1440p on drawn content, whatever the sample count): render into attachments and resolve
  in the shader that reads them. A target of one sample is a plain texture: a multisampled one of one sample does not
  rasterise like a direct draw.
- A resolve image nothing reads still races its own last store at the next pass (a write-after-write hazard on Vulkan):
  make resolves only for what is read. Never set a depth resolve texture; the core's nearest pass reads every sample.
- A target is larger than the scene in it (64 px buckets). Address a captured picture by `gl_FragCoord.xy / allocation`,
  never by projected screen uv, and clamp a pass that looks round each pixel to the scene's rectangle, or the empty
  margin comes in along two edges. One function gives each backend's viewport, never a per-pass sum.
- Multisampling shades a covered sample at the pixel centre, which on an edge-on sliver lies far outside the triangle;
  interpolants extrapolate there (a ribbon's across-width reached about -50). Clamp every interpolant before `exp`,
  `pow` or division: one overflow became solid colour blocks across the bloom.
- One non-finite pixel becomes a black block once bloom spreads it. Guard every division, never let `fwidth` carry a
  neighbour's NaN, and find the source by painting each suspect term a different colour.
- A depth written through `gl_FragDepth` is per fragment, so a scene of full-screen passes with `discard` has no partial
  coverage: prove a per-sample rule with coverage made on purpose (`gl_SampleMask`).
- Clearing through the load operation lowers the time of a one-sample target only; at four samples it slowed a split
  scene. Judge such a change by both counts' absolute times, never by their difference.

**Shader text**
- A branch added to shared shader text, even one never taken, changes the compiler's rounding by a step in scenes that
  do not use it. A look only some scenes need is a pack of its own (`#ifdef`, a second pack), never a uniform branch; so
  an opt-in feature also costs nothing when off.
- Hash per-object constants only through `flat` varyings: interpolation reproduces a constant only to ~1e-7, and a
  large-argument hash turns that into row-by-row banding.
- A per-pixel loop over a whole tile in one pass starves the GPU of parallelism (Motion Blur's 24x24 tile maximum:
  0.118 ms at 1440p, 0.019 ms in separable steps with identical output).
- Supersampling inside a shader stays inside the pixel, and its ray offsets are computed analytically: derivatives taken
  after a `discard` come back zero.
- `smoothstep` is undefined with edge0 >= edge1; a reversed ramp turned a scene white.
- A weighted-blended layer that fades out must lose its weight faster than its coverage (R-305).

**Compute**
- Compute earns a drawing stage only where it removes passes, targets or calls: particles culled in the vertex stage,
  single instanced draws and per-level chains gain nothing from it.
- The core places barriers from each binding's declared access. A missing barrier can show in no picture (NVIDIA hid one
  completely), so prove the declaration, not pixels alone.
- Large per-tick state only the GPU reads belongs on the GPU: the logical side publishes a small float64 step log and a
  compute entry applies each step once, in order. Prove it in two stages: a CPU reference replaying the log matches the
  old path bit for bit, then the GPU matches the reference. Discrete decisions (`floor` of a shift, a wrap) are made
  once on the logical side; the precision rules are in [Primitives](Primitives.md#7-important-to-note).
- A capture that samples sparse frames hands over every step in between (`tools/visualizer_replay/driver.py`), or
  stateful GPU work restarts and pixels differ by hundreds of levels.
- A resource a recorded command names outlives the record; a resized buffer goes at the next one.
- HLSL has no `gl_NumWorkGroups`: a kernel that strides over its range takes the stride in its block.

**Meshes and mips**
- An edge through an exact pixel centre is a tie, and a Y flip resolves it the other way: keep harness geometry off
  pixel centres and judge it by the shared pixel tolerance (`tools/pixel_tolerance.py`).
- Prove the front face by pictures: with depth testing the box culled equals the box unculled, and the opposite winding
  shows the inside faces.
- `generateMips` agrees across backends only where a level halves an even size: cap the reads where sizes go odd.
- QRhi keeps the earlier of two shader stages that read one texture in one pass, so a pass that samples a texture in its
  vertex and fragment stages needs the core's `chainShaderReads` after it.

**Populations**
- A population sized by a continuous count fades its edge across a band of several members, and the count is a slow,
  rate-capped logical follower, never a beat follower: a one-member ramp driven by the beat let one Extruded Bubble
  chain cross it in 20-80 ms several times a second, so a column blinked. Bound the fade (band / rate seconds) and prove
  it per member over recorded music, not by eye.

**Proofs and their controls**
- A pass's cost is a difference of program variants (the pass left out; an empty pass drawn twice), timed in turn over
  several rounds, each one's least-loaded round kept: on a shared GPU one sequential pass per variant made a 0.002 ms
  pass read as 0.5 ms. Time the render thread with the core's own counter, not the GUI's frame time.
- Compare a target by reading its textures back, never through a composite. Float targets are judged in float16 ulps
  floored at a value under one output step (1/256).
- Synchronisation validation is silent about shader storage by default. Turn it on (`vulkan_instance(validation=True,
  shader_accesses=True)`) and keep the controls that must report a hazard; a clean run with silent controls proves
  nothing. A readback needs `UsedAsTransferSource`, which only the Vulkan run finds.
- A negative control must be able to fail: an instance stream "offset by one record" over a regular grid draws the same
  sprites in another order; read the attributes out of step instead. A control validation cannot see is recorded as not
  observable, never as passed.
- The messenger keeps the first message of each id in a phase: settle the scene before the phase whose finding must be
  placed. A control that leaks releases again before the device goes.
- One `draw(n)` publishes one record however many frames it waits: state carried from record to record needs n records.
- A record field nothing reads is refused, and a storage block a variant never reads can leave its pack: every variant
  reads what it declares.

## Opt-in authored heightfields

`scene3d_grid_vertices` accepts an optional bounded front extension; default consumers keep the original UV domain and
data. An extended mesh's near controls sample clamped authored data.

`rendering/gl_programs/heightfield.py` and `heightfield_glsl.py` share bilinear authored-zero water classification and
opt-in positive cubic B-spline surface sampling, over the existing bendable mesh. Fragment-only helpers supply curved
surface wire coordinates and contours; tessellation edges are not the artistic wireframe. Only admitted heightfield
consumers import/use these primitives. The field is one float item texture per consumer, sent on change (one component,
or two in RGBA32F). The optional second channel holds authored distance to bilinear land support; its bounded separable
distance transform runs at configuration, never on the logical or render clock. There is no shared simulation, clock or
global texture cache. `heightfield_volume_glsl.py` supplies opt-in bounded single scattering over that same sampler.
High/Balanced/ Performance/KAK admit 12/8/6/4 world-ray steps with four coarse light-occlusion taps each, at most 60
height samples per fragment. Density fades from water/lower slopes with world height; zero strength returns transparent
black. Thin ridges between taps may be missed, and this is not a shadow map or a fluid simulation. No volume texture or
independent clock is created. Neon Lake's source and authoring contract is `Docs/Reference/Neon_Lake_Basin.md`.

## Photo reflection resources

The native core makes the photograph's small mipmapped copy (`rendering.native.mode.EnvironmentStep`), one a run, of
`environment_size` (`rendering/quick/scene3d/environment.py`): the photograph's aspect, `SCENE3D_ENVIRONMENT_SIZE` (512)
pixels on the longer side, its levels by the shared box kernel (`rendering/gl_programs/mip_chain.py`), never the
driver's. A Visualizer's reflection of the wallpaper crossfades from the old one over the transition that brings the new
one, or `BACKDROP_BLEND_S` (`rendering.native.extruded_spectrum_values.Reflection`). Never read the picture Qt is
drawing into: that stalls the GPU ~0.55 ms at 2560x1440 whatever the region's size.

## Fog volume and detail march (S3D-7; reference stage)

- **`tools/gl_reference/fog_volume.py:FogVolume`:** one camera's coarse froxel grid.
  - x and y follow the viewport; z is exponential in view depth. One view matrix and lens serve both projections.
  - A consumer's `fogMedium(world, radiance, extinction, steady)` compute source (`gl_programs/fog_volume.py`) is
    evaluated per cell.
  - The front-to-back integral is exact per slice and lands in an RGBA16F 3D texture that `MIST_GLSL` samples:
    `mistTransmittance` for additive and OIT passes, `mistOver` for opaque surfaces.
  - The analytic mist path is unchanged when no volume is bound.
- **`FogMarch`:** reads the coarse medium at reduced resolution.
  - It erodes the non-steady coverage with a baked tiling 3D noise and self-shadows toward lower coverage, where a
    consumer's lights sit.
  - Steps are adaptive: long through clear air, short in the medium.
  - It stops at an optional analytic ground plane and composites `dst x T + S`, plus a bloom share.
  - The steady share, smooth haze for example, is never eroded.
- **Resources and lifecycle:**
  - Two RGBA16F 3D textures per volume (medium, integral) and an R16F steady share, plus one 2D target and the noise
    per march. All allocate at first use, are reused at a size, and are released in the owning context.
  - A mirrored reflection camera uses its own instances.
- **Proof:** `tests/test_scene3d_fog_volume.py` proves exact slab transmittance and in-scatter in both projections,
  world anchoring (a moved clear sphere; a moved eye), the steady share surviving full erosion with erodible coverage
  as the control, and lazy allocation, bounds, foreign-context rejection and release.
- **Cost:** the coarse update is cheap (0.03-0.15 ms on an RTX 4090 at 820x718); the detail march is not (0.4-1.2 ms,
  its mirrored one 0.2-0.7 ms) and is too costly for a full screen until it takes a precomputed clear-air direction in
  place of six gradient fetches a step, fewer steps and a lower scale.
- **What makes mist read:**
  - *Detail per pixel.* Froxel resolution alone draws washes: keep lighting and coverage coarse and erode detail in a
    reduced-resolution per-pixel march.
  - *Shaped edges.* Billows displace the mist's edge, never only its density; an averaged interior shows nothing.
  - *Light by depth into the mist*, with a finite reach through clear air: inverse-square sums from many sources lit
    every bank evenly.
  - *Adaptive steps inside the medium.* Exponential steps aliased billows into speckle; interleaved gradient noise
    jitter drew hatching.
  - *Ceilings.* A clear-air ceiling must rise toward the camera faster than the view rays descend, or the upper field is
    mist starting at the eye.
  - *Never erode haze.* Keep smooth haze in the steady share; erosion removes thin fog entirely.

## Planar reflections and rough receivers (S3D-5; reference stage)

`tools/gl_reference/reflection.py:PlanarReflection` owns one mipmapped RGBA16F target and depth renderbuffer, allocated
lazily at the requested size. `gl_programs/reflection.py:mirror_view` mirrors the physical camera in a horizontal plane.
The caller draws the same scene snapshot, excludes the receiver, disables winding culling and admits only geometry above
the plane: this primitive does not yet clip crossing geometry. `end()` builds mips.

The receiver samples the reflected scene at its projected position, with its own taps: Waveform's floor reads columns.
`PLANAR_REFLECTION_UNIFORMS` declares what a receiver is given. Optional contact hardening (`uReflectionContact`: plane
height, spread per unit height, along/across ratio, probe mip) reads the light-weighted height of what is reflected from
a coarse probe of the target's alpha and widens the footprint with it. Emitters opt in by writing luminance x world
height into alpha and blending alpha ONE, ONE in the reflection pass. The ribbon light and spark passes do; scene
targets keep alpha with ZERO, ONE. This is a bounded directional filter, not a full microfacet ray-traced reflection.

`tests/test_scene3d_reflection.py` proves mirrored object registration in both projections with camera translation,
foreign-context rejection and lazy reuse/retirement; `test_ribbon_material.py` proves the light pass's height alpha.
Not built: the receiver's inclusion of transparent bodies and volumes, clipping and the resize and failure paths.

What makes a wet floor read (Waveform's floor):
- *Smoothness and wetness come before streakiness* (operator).
- *Contact hardening.* Reflections stay crisp near the contact line and spread with the reflected light's height.
- *Long streaks.* Hardware anisotropy integrates at most 16:1; a footprint as long as a wet streak forces a coarse mip
  on the short axis too and washes every highlight. Split it into abutting segments, each within the ratio.
- *Smooth spatial controls.* Drive a spatially varying filter from a coarse, continuous probe; a fine one switched
  between "crisp" and "wide" and drew blocks.
- *Relief normals* come from texture-space differences, not dFdx/dFdy, which are constant per 2x2 quad and stair-step a
  reflection's wobble.

## Scene targets and post stages: what each allocates

A feature that is off acquires no resource, one size's targets are reused while the scene fits their bucket, and there
is no second pool, background cadence or binding cache. How a native program declares its targets, meshes, streams,
storage and post stages, and that the mode's content owns them, is `native/core/README.md`.

| Part | Storage and contract |
| --- | --- |
| Scene target | RGBA8 colour (half-float with HDR), depth, the run's samples, 64-pixel buckets; motion blur adds a velocity image. An **overlay** (a Visualizer drawn over its card) clears to transparent and is composited as straight alpha times an opacity, discarding where nothing was drawn |
| Overlay with bloom | An RGBA16F emission image, written only by passes that emit, blurred by the bloom chain and composited premultiplied with the glow added: exactly additive over what Quick drew, and no emission means no glow. The overlay without bloom is unchanged |
| Background capture | What has been drawn so far, mid-scene, as a plain colour (averaged over samples) and the nearest depth, for a pass that reads it |
| Order-independent transparency | An RGBA16F accumulation and an R16F revealage over the scene's depth (tested, never written), with bloom the emission as well. A pass writes `sceneTransparent(premultiplied, alpha, view_depth)` (`SCENE_OIT_GLSL`: weighted blended, McGuire-Bavoil equation 10 on view depth; each layer's weighted light is capped at 2048, or bright layers at the eye overflow to black holes); it resolves per sample |
| Light shafts | An R16F source written only by the pass that draws the light, resolved at half size, two 16-tap radial gathers, added where the scene drew |
| Bloom | Four progressively halved RGBA16F levels |
| Motion blur | One compute-written tile-maximum image and one RGBA8 output |
| Motion Trails | One R8 mask |

## Per-frame values and std430 storage (S14)

`Scene3DBlockLayout` (std140: scalars, vectors, matrices and fixed arrays with their padded strides) and
`Scene3DStorageLayout` (std430 records: member offsets, stride rounded to the largest member alignment only, so three
floats stride 12; `pack(records)` and an equivalent numpy `dtype()`), both in `rendering/gl_programs/scene3d.py`,
declare a block once for GLSL and Python. Sphere's hero and shadow programs share one such block (`SphereFrameBlock`;
`Sphere_Visualizer.md`, Shared frame upload and retirement).

### Owned frames: `restore=False`

Reference stage only. `stream.py`'s ring carries small per-frame payloads (four 16 KiB slots, at most 4 KiB per
outermost `bound`; over capacity is a loud error; a slot is written again only after its fence and never rotated inside
a scope). Every save and restore of OpenGL state reads it back, a round trip to the driver thread (20-25 us quiet,
milliseconds on a saturated CPU), so a scene that owns the state of its whole frame opts out per call
(`bound(..., restore=False)`, `transparent_writes`, `bound_image`).

## Compute passes (S15)

The core runs a mode's compute entries under declared triggers; bindings, barriers and caps are `native/core/README.md`
and the [Native Port Playbook](../Guides/Native_Port_Playbook.md#pb-e10). A compute text has no loose uniforms: its
values are one std140 block at `COMPUTE_BLOCK_BINDING`, and samplers, images, storage and blocks share one namespace of
binding numbers. A scalar half-float storage image is `r16f`.

**Motion blur's tile maximum** is the one drawing stage compute won for the 3D transitions (particles, piece compaction,
Exploding Tiles' body colour and bloom were measured and gained nothing). One dispatch, one workgroup per K x K tile,
exactly the separable column-then-row scan (first strictly longest at each step, partial edge tiles included). Tile rows
are held in a fixed 256-row shared array; a target over about 10,000 px high is a loud error. Motion Blur Off compiles,
allocates and dispatches nothing.

## Compacted GPU populations (S16/S18)

A compacted population (`population.py`'s texts, `rendering/quick/transitions/native_scene.py`'s passes) holds a large
deterministic pool whose live members change every frame. A consumer supplies two GLSL hooks over a member id,
`populationActive` and `populationState` (one `vec4` per live member), reading its own uniforms. Each frame, three
dispatches run:

- **count:** each 256-member workgroup counts its live members.
- **scan:** one 1024-invocation workgroup turns the counts into each group's first slot and writes the indirect command
  (vertices, live count, 0, 0) itself.
- **scatter:** a workgroup prefix sum gives each live member its slot; the member writes its id and its state there.

The draw is one indirect draw reading `populationIds` and `populationStates` (`POPULATION_DRAW_GLSL`).
Properties:

- **No readback:** the live count never returns to the CPU.
- **Stable order:** slots follow id order (no atomic append), so membership changes never reorder survivors and
  order-dependent blending is identical every frame and on every GPU.
- **Barriers:** the native core places them from each pass's declared access.
- **Fixed capacity:** five immutable buffers (counts, offsets, command, ids, 16-byte states) per allocation. A larger
  population is a loud error.
- **Uniforms:** the population has its own dispatch block; the consumer's frame values stay its own
  (Disintegrate streams them as one uniform block).

**First consumer: Disintegrate** (up to 600,000 grains). Against drawing the whole pool and culling dead grains in the
vertex shader, compaction took 29-49 % off the GPU time (0.13-0.24 ms against 0.22-0.34 at 1440p to 4K, RTX 4090) for a
fixed ~0.1 ms of CPU submit. A consumer with a smaller pool is measured the same way first.

## Edge fields (contour distance)

`rendering/quick/scene3d/edge_field.py` derives, once per run and photograph, a field of the distance to the picture's
nearest structural contour and that contour's strength (.rg of an RGBA16F, linear) from the lent presentation texture:
luma copy, two binomial blurs, Sobel ridges after non-maximum suppression (seeded at their sub-texel ridge position),
jump flooding on 32-bit positions (16-bit floats cannot hold sub-texel positions above 512), resolve. Seven dispatches
plus one per flood step, run by the core as one field recipe (`native_fields.py` `edge_field_recipe`): a job beside the
frame on Vulkan. Six textures at 768 px on the longer side (about 14.6 MiB at 16:9), for the run alone. First consumer:
Edge Bloom Reveal. Seeded differently it can serve organic fills (Capillary Bloom, Surface Tension Merge).

## Propagation fields (geodesic arrival)

`rendering/quick/scene3d/propagation_field.py` derives, once per run, the cheapest cost-weighted arrival from a few
sources over a consumer's GLSL cost function (`propagationCost`): a seed stage (cost plus a straight-line upper bound),
192 relaxation passes over a 16-neighbour stencil, each reading one arrival field and writing the other (ping-pong, so
the result is bit-repeatable; relaxing in place read texels other workgroups were writing, R-203) and a one-workgroup
reduction to the largest arrival in a 1x1 texture consumers read with `texelFetch`. Four R32F textures, three of them
256 px on the longer side (about 0.44 MB at 16:9). The native core runs it as one field recipe (`native_fields.py`
`propagation_recipe`): an async job on Vulkan, in the frame on OpenGL. The CPU mirror is `propagation_reference` in
`tests/test_propagation_field.py`. First consumer: Capillary Bloom.

## Sphere impostors

`rendering/gl_programs/scene3d_spheres.py` (import-safe GLSL + CPU mirrors) draws exact spheres from one view-space
quad per instance: `sceneSphereCorner` sizes the quad to the silhouette cone through the centre
(`(r + blur) d / sqrt(d^2 - (r + blur)^2)`, collapsed when the eye is inside), `sceneSphereRay` intersects the view
ray, `sceneSphereCoverage` antialiases the silhouette (or softens it over `blur` for defocus) and `sceneSphereDepth`
writes the true surface depth, so interpenetrating spheres meet along their real intersection. View space has the eye
at the origin looking down -z; consumers supply their own placement and projection. No resources: a consumer's own
instanced draw and program. Proven by `test_scene3d_spheres.py` (GPU id/depth picture equals a CPU ray cast apart
from under 1% edge pixels, silhouettes within 1% of the analytic area from 1.5 to 0.02 radius, blur widens and softens
the edge) and `test_scene3d_spheres_mirrors.py` (GLSL equals the mirrors).
Vertex stages include `SCENE3D_SPHERES_VERTEX_GLSL`: it compiles out the fwidth-based `sceneSphereCoverage`
overload, because derivatives are fragment-only and strict compilers (Mesa) reject them even unused in a vertex
shader. Fragment stages keep `SCENE3D_SPHERES_GLSL`.

Round on screen (2026-10-17): a rectilinear view draws an off-axis sphere as an oval stretched toward the frame's edges.
`sceneSphereScreenCorner` (vertex) places a screen-aligned square round the projected centre, sized to the apparent
width across the line of sight, and `sceneSphereFacingRay` (fragment) gives the view ray as if the sphere were seen
straight along the line to its centre, so every sphere is a circle wherever it sits (deformation is reserved for
collisions). The mirror test proves every unit-circle corner grazes the silhouette.

## Scene probe (reference stage)

`tools/gl_reference/probe.py`: `SceneProbe(label, size)` owns one RGBA16F cube with a full mip chain, a depth
renderbuffer and a framebuffer. `capture(draw)` renders the six faces (GL's cube convention; each face's 3x3
world-to-view rotation and a 90-degree projection are handed to the callback), then pre-filters every mip level from the
one above over a Gaussian cone (32 taps, sampled across face edges, about two texels of that level wide), so blurred
lookups are a smooth, rotation-invariant filter (GL's per-face mipmaps read as blocks). Nothing is allocated after the
first capture. GLSL `sceneProbe(probe, direction, blur, levels)`. It is how glass, water and bubbles show the scene they
sit in (the light, beams, lit particulate) instead of painted highlights. `test_scene3d_probe.py`: face rotations follow
the cube convention, every direction reads back what the scene put there (with a mirrored-face negative control), blur
is the same filter across faces and full blur is the hemisphere.

## Defocus layer and HDR scenes (reference stage)

`tools/gl_reference/defocus.py`: `DefocusLayer` is depth of field for objects near the lens. The near objects are drawn
sharp into an RGBA16F premultiplied colour and an alpha-weighted circle of confusion (`SCENE_DEFOCUS_GLSL`
`sceneDefocusWrite(premultiplied, alpha, cocPixels)`; colour masks are per draw buffer index, so an inherited mask once
dropped every circle); `composite(max_radius)` spreads every pixel evenly over its own circle (64 golden-angle taps,
each read from the mip level matching the taps' spacing so no source pixel is missed, weighted by 1 / its circle's area
so light is conserved) and lays the result over the scene. A near transparent object should write only its own light
(reflections), so the scene behind stays visible. Highlights (`composite(max_radius, highlight=0.25)`, 2026-10-18): the
fixed taps catch a small bright source unevenly at a coarse read level (striped, blocky blobs where a lens draws a round
disc). Light in a texel of the read level above the floor and above the mean round it (two levels coarser) is taken out
of the gather (a clipped copy of that level, so gather and sprites split the same texels and light is kept) and drawn as
one instanced disc per such texel, of its circle, antialiased and slightly brighter at its edge.

The full-resolution gather must cover at least the wide gather's actual mip-texel width. Otherwise
an intermediate circle can be too small for that mip while receiving neither fine-gather nor
resolved-highlight coverage. The split remains smooth, with fixed tap counts and the caller's budget.

`test_scene3d_defocus.py`: a bright point becomes an even filled disc of its circle holding its light, a sharp pixel
stays exactly in place; a highlight under a wide circle is one even round disc (and the gather alone, the case it
guards, is measurably lumpier).

`SceneTarget.scope(..., hdr=exposure)` (overlay with bloom only): colour, background capture and resolve are
half-float, so light brighter than white survives for every pass that reads the scene (refraction, reflection,
bloom), and the overlay composite tone maps it once (ACES fit) at that exposure to an ordinary display. This is HDR
rendering, not an HDR display. Without `hdr` everything is as before. `test_scene3d_target.py` proves light past
white in the background capture and a smooth monotonic tone curve, single- and multisampled.

## Shared optics and underwater light

Import-safe GLSL + CPU mirrors, no resources. `scene3d_optics.py`: `sceneFresnelDielectric` (exact unpolarised, total
internal reflection past the critical angle), `sceneThinFilm` (two-beam interference with the inner reflection's half
wave, seven wavelengths folded into RGB) and `sceneSphereRefraction` (in at the front, out at the back of a homogeneous
sphere). `scene3d_water.py`: `waterWaves`/`waterNormal` (eight golden-angle deep-water waves, height and gradient),
`waterCaustics` (two layers of moving Voronoi edges on the shared hash), `waterSurfaceFromBelow` (Snell's window with
transmission and refracted sun glare, a mirror of the deep outside it) and `waterMedium` (per-channel absorption and
in-scatter). `test_scene3d_optics_water.py` holds each to its mirror and its physics (Fresnel at normal incidence and
past the critical angle, no colour without a film and shifting fringes with thickness, an air sphere passing the axis
straight and spreading the rest, wave gradients equal to finite differences, a thin moving caustic network, the sky
overhead and the deep past the window, the medium's colour with distance).

Light paths through spheres (2026-10-17, `scene3d_optics.py`): `sceneSpherePaths` (a homogeneous sphere: front
reflection, through, one inner bounce, exact Fresnel weights) and `sceneHollowSphereNext` (a ray traced through a shell
between two concentric spheres, outside/shell/core indices: every interface splits by Fresnel, the reflected share
handed back as a path and the refracted share followed, total internal reflection followed without loss, so light
entering a glass wall near the silhouette is guided round inside it; up to eight direction/weight paths with matching
local interface/exit points, the last the ray that leaves). GLSL hands them out one
a call, never as an array (that cost a sixth of a near bubble's time, 27 Dec); the CPU
mirror returns `(direction, weight, point)` triples. `sceneSphereRefraction` also returns its matching unit-sphere chord
exit via `exitNormal`, including the front point on entry TIR. EB uses these points to evaluate the physical Deep Source
direction; directional/probe consumers retain their ray directions. Tests hold both to CPU mirrors on the GPU,
conservation, the air bubble's mirror band, straight passage with matched indices and a solid sphere's reflection when
the core is empty.

## What is not built or not needed

- **Normal, material and history attachments** of a scene target: not demanded.
- **Rough transmission and dispersion**: evaluated, not needed by Extruded Bubble's target.
- **A shadow map** is built (N4.h, Vulkan only: `rendering/native/light_fit.py`; [as
  built](../Tasks/Design/N4_h_Shadows.md#what-is-built)); Waveform's key light and Extruded Bubble's Canopy Cut use it.
- **An early-out of the defocus gather** where the coverage mip shows nothing: rejected; it saved at most 0.2 ms and was
  not exact (half-float mips flush tiny coverage to zero).
- **Extruded Bubble's shells cost mostly beads** (2-6 px each with the full eight-path trace): a cheaper small-bead
  model below a pixel threshold is the lever, judged against the mocks.

## Direct translucent bodies and directional shadows

Extruded Spectrum keeps its opaque body draw unchanged at body alpha 1. Below that value it draws only each box's
eye-facing faces, in the existing far-to-near bar order, with depth writes disabled; this is exact for the row's
disjoint x slabs and lets the photographed backdrop remain visible. This is not an Extruded-local OIT target.

Extruded Spectrum's cast shadow is one more pass into the same scene target, drawn before the bars with no depth and
summed blending. Off, the program declares no such pass: no target, texture or background cadence comes with it.

## Change boundaries and regression routes

The `test_scene3d_*` files hold the reference stage and the shader texts, `native/core/python/*_check.py` the core.

- `test_scene3d_resources.py`: real static mesh pixels, untouched generic bindings, partial-upload retirement and
  rebuild.
- `test_scene3d_dsa_targets.py`: immutable scene and post storage, and injected partial-allocation failures that leave
  no owned names behind.
- `test_scene3d_stream.py`: driver-reported std430 offsets and strides equal the layout; every reused slot waited on its
  fence; fixed loud capacity; release returns to zero and rebuilds.
- `test_scene3d_uniforms.py`: std140 layout and values.
- `test_transition_warmup.py`: the idle preparation of the next run.
- `test_scene3d_population.py`: live ids, slots, states and the indirect count equal a CPU reference exactly from 1 to
  300,000 members, survivors keep their order when membership changes: the transitions' own three texts and values on
  the tests' small compute rig (`tests/_gl_compute_rig.py`).
- `test_scene3d_compute.py`: the compute tile max equals the column-then-row reference exactly on random, tied,
  single-texel and still fields with partial edge tiles (a non-strict tie rule fails it); the dispatch is followed by a
  texture-fetch barrier before the gather; fixed loud tile capacity; release returns to zero and rebuilds; failed
  compute compiles/links leave no shader or program.
- `test_scene3d_target.py` (G1, shafts): a depth-texture target draws the same pixels as the renderbuffer one; its
  mid-scope background holds the colour and nearest depth at 1 and 4 samples and drawing resumes exactly where it was;
  targets that ask for neither allocate no depth texture or background; the shafts composite is one transform of the
  overlay composite and its programs warm with the target.
- `test_scene3d_target.py` (G3A): overlapping translucent layers give the same pixels in either draw order at 1 and
  4 samples (ordinary alpha blending of the same layers, the negative control, differs by over 40 levels), the nearer
  layer outweighs the farther, an opaque wall hides the layer behind it, blend/depth state comes back, and nothing is
  allocated without `oit`.
- `test_scene3d_target.py` (G3A near plane): eight bright (HDR) translucent layers at the eye stay finite, keep light
  past white and give the same picture in either order (it failed before the weight cap).
- `test_scene3d_target.py` (G1 scale): one logical card on a 100% then a 200% display reallocates to its device pixels
  and matches a direct draw at 1 and 4 samples with depth texture and OIT on; so does a 3x2 px card.
- `test_scene3d_target.py` (G1 lifetime): with depth texture, background, OIT and HDR all on, every attachment
  reallocates when the rect outgrows its bucket and no GL object survives `release` (negative control: skipping one
  OIT texture's delete fails it).
- `test_qtquick_extruded_spectrum.py`: translucent bars draw in a painter's order for any view, projection and heights
  equal their mirrors on the GPU, and the owner keeps a wallpaper only while its mode reflects.

## S3D-1: a ribbon's references

`core/ribbon_geometry.py` says what a ribbon's sample may be; see `Docs/Reference/Ribbon_Path.md`.
`core/ribbon_frames.py` is the CPU's transported and camera-facing width reference: a test oracle, neither a software
renderer nor a runtime cost.
