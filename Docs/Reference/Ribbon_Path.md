# The ribbon: its path, frames, packet and material

The strip the Waveform Ribbon is drawn from: what a sample may be (`core/ribbon_geometry.py`), its frames
(`core/ribbon_frames.py`), the packet (`core/ribbon_packet.py`), the incremental producer (`core/ribbon_ring.py`), the
shader texts (`rendering/gl_programs/ribbon.py`), the look's values (`core/ribbon_style.py`) and the numbers of each
draw (`rendering/quick/scene3d/ribbon_values.py`). The native core draws it for the Waveform Ribbon, its only mode.
`tools/gl_reference/ribbon.py` (`RibbonPrimitive`) is the reference drawing the checks use; the product never runs it.
How the mode looks is owned by [Waveform Ribbon](Waveform_Ribbon.md).

## What a sample may be, and the curve through them

- A `PathSample` is finite, with a positive half-width. Bounds: position and width 1e6 world units, unwrapped twist 1e6
  radians, absolute coordinate 1e12. They are limits of the arithmetic, not of a setting. Anything else is refused by
  name.
- A coordinate is the caller's logical sample time, on its own sampling lattice: never a distance, a share of the point
  count or the renderer's clock. Coordinates rise strictly; positions may repeat or turn back.
- The curve is centripetal Catmull-Rom (intervals by the root of the chord). Repeated points give a constant piece,
  exact ends give their knots, missing outer supports are extrapolated in a line, and fewer than two different positions
  make no strip. Half-width runs linearly and stays positive; twist runs as an unwrapped angle, so whole turns survive.
- A piece with its four knots does not move when one is added or let go. The newest and the oldest piece still do: a
  consumer keeps guard knots before it claims a still edge.
- 64-bit coordinates are never cast to 32 bit as they are: large absolute phases would be lost.

## Width frames, stations and continuation

`width_frame` consumes an explicit finite tangent; the caller owns derivative evaluation/sampling. Minimal-rotation
transport carries `base_side`, never the already-twisted `side`. Authored unwrapped twist applies once at each
station. Tangent, twisted width and their cross-product form a right-handed orthonormal centre-line frame.
`strip_station` emits left/right points at centre +/- half-width, with UVs `(absolute_coordinate, 0/1)`.
Frame normals describe the centre line only; the displaced/twisted surface derives its normals from its
actual expanded geometry. Two-sided shading orients those normals by face direction rather than
changing world geometry, forcing positive normals, or disabling required occlusion.

No hidden frame cache exists. Batch continuation passes its last valid `WidthFrame` as `initial_frame`;
eviction retains the anchor preceding the first evaluated station. The caller keeps an anchor to its own
path and sampling lattice. Reseeding a new oldest point can change global roll and is not equivalent.
`strip_path` validates bounded sample/tangent pairs, preserves explicit gaps and returns immutable records.
It accepts at most `(256-1)*8+1 = 2041` stations, from the caps on samples and subdivisions.

Zero-length tangents yield None: no visible station and no triangle bridge across the gap. A first oriented frame
requires a non-parallel authored seed, projected onto the tangent-normal plane; it does not silently invent a world
axis. Camera-facing mode can use its well-defined camera side if that seed is parallel. Tangent cosine <= -1+1e-6 raises
`FrameDiscontinuity`: split the strip with an explicit new seed, or admit better-resolved tangents. This refuses the
arbitrary roll at a true/near reversal rather than quietly flipping UVs. Input errors never mutate an immutable caller
anchor.

**Camera-facing width** exists in this CPU reference only; the shader has none. It uses the actual eye-to-position
sight (Perspective is the only projection). At a camera pole, cross(tangent,sight) has no unique width. The declared
pole treatment hemisphere-aligns that camera side to the transported base and smoothstep-blends from transported width
to camera width over sine(angle) 0..0.05; `camera_parallel` reports this band and a harness must show it. When the
candidate camera width is nearly perpendicular to the transported anchor (absolute dot below 0.1), hemisphere choice is
roll-ambiguous and raises `FrameDiscontinuity` before blending. It cannot silently choose one of two almost-opposite
rolls from a tiny azimuth change. The caller must provide a consistent anchor or split the strip, not suppress the
error. A positive width whose two edges collapse at current coordinate precision also raises; rebase geometry rather
than inventing a minimum width. It is a defined geometric singularity treatment, not an error-recovery path. It cannot
make an end-on sheet broad without altering geometry; no width inflation is applied. Twist still applies after this
operation. `tools/labs/ribbon_frame_probe.py --output <new-run>` draws these frames as wire cards on the CPU; they say
nothing about the drawn scene.

## The packet and what the vertex stage makes of it

`core/ribbon_packet.py` owns immutable std430 packet admission; the shader expands centripetal centre-line knots into
independent oriented triangles. Neither owns a camera, target, depth, blend, clock, simulation or material.

- At most 8 admitted paths, 256 knots/path and 1–8 subdivisions/interval. Bounds apply before anything is uploaded.
  Empty/non-drawable input allocates/uploads/draws nothing.
- Each path has `METADATA_BYTES` of metadata plus 256 knots of `KNOT_ROWS` rows, even when fewer knots are live
  (`MAX_PACKET_BYTES`). Metadata holds count, subdivision, origin phase and period, reduced origin twist, the ring's
  start and capacity, and the ribbon's two colours.
  - std430 knot rows: position.xyz/half-width; local-coordinate/local-twist/valid/strip-start;
    tangent.xyz/sparkle; untwisted base-side.xyz/emission; tint rgb/share.
  - The tint is a history-carried colour: `RibbonRing.append(..., tint=)` sets it per knot, and its share replaces
    the header colours. Colour then flows and mutates along the history like shape does. Share 0 (the stateless
    oracle, the default) keeps the header colours.
  - A world colour grade (`ribbon_grade(stops, x_range, share)`: 1-6 `(position, rgb)` nodes at strictly ascending
    0..1 positions across a world-x range, eased between neighbours) is a separate preset look applied by the light
    pass and sparks.
  - Floor contact (`draw(..., floor=(world height, gap, softness))`): every surface point's height is eased
    (softplus) onto the floor plus the gap, a smooth strictly increasing map of height alone, so a sheet that
    reaches the floor flattens along it without folding, creasing or passing through. Sparks are eased the same
    way; None is off.
  - Free strands (`shading='strays'`, `RibbonStrays`): liquid filaments drawn as screen-width quads from the sheet
    surface. Each grows out of a rim line at its knot (fading in from nothing) and leaves along a smooth curl, growing
    with distance along it and with the knot's age, and carries droplet beads toward its free tip. Per-knot sparkle
    times `chance` gates them; they are drawn additively in the emission pass, like sparks. Stateless: a pure function
    of the packet and the clock. `halo` adds a soft glow around each filament and `glow` scales its bloom share.
  - Material `glow` scales the light pass's emission (its bloom share) without changing its colour output;
    `hot` whitens the brightest hashed strands' cores. 1 and 0 leave the look unchanged.
- Positions upload relative to the first active knot's float64 packet origin. The owner composes the supplied
  world MVP with that translation in float64 before float32 uniform upload; logical positions/eye remain fixed.
  Packets enforce a 1024-unit local spatial domain and float32 quantization checks. The spline derivative uses
  segment-local differences, so exact large-coordinate input cannot erase a tangent. Shader position varyings are
  packet-local; lights, probes and eye inputs use that same coordinate frame and never mix local and absolute spaces.
- Absolute CPU coordinates remain unchanged. Local float32 coordinates rebase to the oldest knot with a span ceiling
  of `MAX_LOCAL_SPAN` (128 s: the Waveform's idle history spans up to 85 s) and strictly preserved ordering. Periodic
  phase = CPU-reduced origin phase + local/period; at most 4096 periods/window. Twist similarly rebases to a reduced
  origin angle with at most 32 local turns. Nonfinite, collapsed-width or unrepresentable float32 positions/widths fail
  before upload. These limits are explicit admission, not silent Settings clamps.
- Vertex-stage expansion emits two independent triangles per subdivision. Both endpoint stations must be valid
  before any of their six vertices emit. Invalid/gap intervals cannot leave one vertex at an offscreen sentinel
  and stretch a surviving triangle across the viewport. Invalid outer support knots are replaced by endpoint
  extrapolation, so they cannot pull geometry across a gap. Ends remain open thin-sheet edges.
- GPU side frames interpolate the untwisted knot bases, project onto the local spline tangent, normalize and
  apply local authored twist. That is an interpolation, not a claim of exact continuous transported-frame equality for
  every curve.

The reference drawing saves and restores program, VAO and SSBO binding 0/range, also when a draw throws, leaves the
caller's framebuffer, viewport, scissor, depth, blend and texture state alone, and refuses a foreign context before it
touches a resource.

### The CPU route is an oracle

`strip_path` frames packed by `pack_ribbons` rebuild every knot. That is the correctness oracle for the shader and the
ring, never a path for each frame: at the cap one rebuild takes about 90 ms, where the ring admits a knot in some 0.2
ms.

### Incremental producer

`core/ribbon_ring.py:RibbonRing` is the per-tick producer. It keeps the
packet as one persistent float32 staging array per ribbon and addresses knots as a ring: chronological knot
`i` lives in slot `(start+i)%capacity`, with `start` in `extra.y` and `capacity` in `extra.z` (a stateless
packet writes start 0, capacity 256). Admitting a knot writes one knot record per ribbon; nothing retained is
rewritten, so a published packet is just `tobytes()` of the staging array, cached until the next change. A tick that
admits no knot reuses the cached packet. Making the frames on the GPU instead would remove no measured work.

- **One lattice:** all ribbons of a ring share one coordinate per knot, one cursor and one epoch. Independent
  per-trail lattices are separate rings. The consuming logical owner calls `append`/`packet` from its own tick.
- **Frames:** each knot's untwisted base is transported along the chord into it with the oracle's
  minimal-rotation formula (the first knot uses the forward chord). The shader already re-projects the
  interpolated base onto the actual spline tangent, so chord transport is all it needs.
- **Breaks:** a knot after a start, `clear()` or reversal (chord cosine <= -1+1e-6) is pending (invalid) until
  the next chord seeds it from the seed side. It is then marked as a strip start (`q.w`). The shader draws no
  interval into a strip start and uses no guard knot across one, so a reseed never bridges or flips roll.
  A repeated point keeps its frame. A seed parallel to the chord keeps the knot pending.
- **Local precision:** float64 truth (coordinate, positions, twist) stays on the CPU. Float32 locals rebase in bulk only
  when the newest knot drifts past 16 s, 64 world units or 16 pi from its origin; retained spans must fit 128 s, 128
  world units and 64 pi, so every local is within float32 rounding of 3.9e-6 world units. Knot step >= 1e-4 s and
  half-width >= 1e-4 keep ordering and edges resolvable. All admission (finite, bounded, increasing, spans) happens
  before mutation: a rejected knot leaves the ring and its cached packet untouched.

Proof (`tests/test_ribbon_ring.py`, `tests/test_ribbon_gpu.py`): ring fields match the oracle's frames, positions,
widths, strand phase and twist through eviction and all three rebases, and a wrapped ring renders pixel-identically to
the oracle packet of the same window. A strip-start flag removes exactly the joining interval. Admitted knots are
byte-unchanged by later appends below a rebase. Rejected knots leave everything untouched.

## Filament material

`RibbonMaterial` draws the ribbon look in two passes over the same geometry (the native passes `ribbon_body` and
`ribbon`; the reference's `shading='body'|'light'`):

- **Body:** a faint translucent sheet, drawn through the shared weighted-blended transparency. It is order-independent
  and depth-tested, and writes no depth.
- **Light:** the sheet's own glow (a fill brightening toward the edges), a wide rim glow beside a crisp rim line,
  longitudinal filament strands, glints riding the strands, and fold glow (more light where the sheet turns
  edge-on). Both references show the body glowing in its colour; a dark tint with lines alone read thin and flat.
  Drawn after the transparency is resolved, additively on colour, `(ONE, ONE, ZERO, ONE)`, with depth testing on and
  depth writes off. Addition is order-independent; crossings sum in HDR and turn white only after the single tone map.

Why the split: weighted-blended OIT averages overlapping colours. The mock's crossings get brighter, which only
additive light gives, and the faint body keeps strands readable through each other.

- Strands and rims are box-filtered over the pixel footprint (`fwidth` of the strand coordinate). They fade to
  their mean density once a strand spacing nears a pixel, so narrow or distant ribbons neither crawl nor alias.
- Both boundary filaments have the same authored emission independent of the sheet's local grazing/path-length
  gain, or a bowed cross section would leave the far/upper rim visibly dimmer. Each rim has a minimum resolved core (1.2
  pixels inward) and a minimum glow width (2 pixels), still bounded by half the sheet. Boundary light also bypasses the
  flat sheet's artificial-widening coverage factor: these line emitters remain visible when the surface turns edge-on;
  only the sheet interior uses projected surface-area compensation. Age, authored emission and mist attenuation apply to
  both boundaries.
- Strand spread/gather follows the absolute path phase, so it moves with history and never slides.
- The vertex stage carries smooth centre-line normals, the across-width coordinate and per-knot emission
  (`side.w`, admitted by `RibbonRing.append(..., emission=)`, 0..64; the stateless packer writes 1).
- Width, twist and emission interpolate with shape-preserving cubic Hermite using one harmonic-mean slope per
  knot; the base side uses Catmull-Rom Hermite. Scalar values stay inside the interval's endpoints, keeping widths
  positive. A slope limited per interval would give one knot two slopes and leave corners. Guard knots across a break or
  beyond the run repeat the endpoint.
- The across-width coordinate is clamped before use. MSAA shades a covered sample at the pixel centre, which on
  an edge-on sliver lies far outside the triangle, and `exp(-edge/width)` overflowed into solid bloom blocks.
- Glints are sparse hashed points on strands, fixed to the absolute path phase, so they travel with the history.
  They fade with the strands once those are sub-pixel, or they would smear into white dashes on thin sheets.
  Their radial distance uses the inverse local surface-to-screen Jacobian: separate `fwidth` divisions assume
  orthogonal projected axes and stretch dots into dashes on skewed folds. Continuous phase/across derivatives
  are evaluated before cell selection; hashed offsets never enter them. Singular coordinate grids emit no glint.
- **Folds (edge-on sheets).** A thin emissive translucent sheet seen at an angle gets brighter and more opaque
  with its path length 1/|N.V|, while its projected width shrinks by the same factor, so its light per unit
  length is conserved for the sheet interior (light times path; opacity 1-(1-a)^path). Boundary filaments are separate
  line sources and do not receive this sheet gain. A fixed
  "grazing" boost (the operator's "odd bright blue fold") lit the whole near-edge-on stretch as one flat neon band.
  - Where the projected width drops below `min_pixels` (2 px), the vertex stage widens the sheet across the screen
    tangent and the fragment's gain becomes face-on width over drawn width. That equals the path length where
    widening starts, so light per unit length stays continuous through the fold. Without it, edge-on stretches
    rasterised into dashes and gaps; at 1.25 px, real geometry just above the threshold still dashed.
  - Widened edges are oriented by the sheet's facing, sign(N.V) in world space, which flips once where the sheet
    turns over. The sign of the projected width is noise along a long near-edge-on stretch.
  - Folds now render as thin, intense lines that turn white after tone mapping, like the mock's crests.
- Colours run across the width from `colourA` to `colourB` (`RibbonRing(colours=, edge_colours=)`).
- The material knows only the ribbon (widths, strands, light): no music, palette or scene.
- The view matrix is rebased with the same float64 origin as the MVP, so eye/forward/view depth stay packet-local.
- Unused material uniforms are compiled out per pass; diagnostic-only use never compiles the material programs.

### Smooth swept sheets

`sweep_axis=(x,y,z)` is optional. It admits paths sampled along one monotonic world axis, such as the
lab's `x=speed*time`; consumers with arbitrary paths keep the transported strip. Cross sections stay perpendicular
to that axis, so wide inner bends cannot fold back along it. Position, width and twist use the same
uniform cubic B-spline: history knots are controls rather than forced interpolation points, with continuous slope
and curvature at the joins. Convex weights preserve positive widths and monotonic axial progression even with
unequal spacing. Mixing centripetal speed with uniform width/twist slopes left
corners in the offset edges despite a direction-continuous centreline. This is a surface representation, not a new
simulation or clock; the history packet is unchanged.

The axial cross section has a fixed world reference (projected Y, or projected Z when the axis is within the
specified .95 alignment threshold of Y). Authored twist is its sole rotation. Projecting a transported frame into
the fixed plane amplified torsion at steep bends and produced overly tight turns. General transported strips keep
their carried side frames. The reference choice is fixed for a fixed sweep axis, not camera dependent.

`RibbonMaterial.cross_curve` (0..1) bows the cross section in half-width units. A bowed sheet has more pieces across and
along (`BOW_STRIPS`, `BOW_STATIONS`; folded cloth `CLOTH_STRIPS`, `CLOTH_STATIONS`), which is added GPU work; a flat one
has one piece across. Width and twist remain authored in history.
The normals differentiate the actual surface including width, twist and camber changes; a centreline-only normal
miscomputes grazing light. Sparks sample the same surface evaluator at birth, including interpolated controls and
break guards. Both paths use the same sweep axis and material. Cross-curved sheets retain physical geometry through
folds rather than applying the flat strip's pixel widening.

### Axial projection

Waveform draws every ribbon-attached point (the sheet, its edge-on widening and continuation, sparks, strays, bursts,
beads and their mirrored passes) with its screen x taken at the depth of a reference line beside it: the rest axis (the
line along x through the camera pivot) dropped onto the floor's mirror plane, at the point's own axial x. Height and
depth stay the true perspective's.

- **Why:** the lens is vertical, so a wide card looks far off axis at its sides. The true perspective turns a
  cross-section's depth (twist, depth weave, the bundle's separation) into sideways shift there: ripples lean and
  twisted edges fold into cusps (operator: "the side edges looked warped ... on both sides").
- **Why the floor's line:** the reflection draws the unmirrored scene through the mirrored camera, and the mirror leaves
  that line where it is, so a ribbon and its reflection take one reference depth and meet at the floor. A reference on
  the axis itself splits them at the sides.
- **One owner:** `core/waveform_ribbon_view.py` `axial_clip` and `axial_w_row` (the Studio's handles use them), mirrored
  by `axial_clip_glsl` in `rendering/gl_programs/ribbon.py`, built from the same constants. A program text includes the
  variant of its matrix's frame once: world for the beads and bursts, packet-rebased for the sheet, sparks and strays
  (their matrix carries the packet origin, which the dynamics publishes on the rest axis, `PACKET_REST`).
- `axialShift` moves a billboard (a bead, a burst) by its anchor's shift so it stays round, and the bead's glass looks
  the ribbons' light picture up axially, as that picture is drawn. The continuation's span is culled on the axial side
  planes (`frustum_axial_span(..., side_w)`), so a turned camera never cuts the drawn ribbon short.
- **Left true on purpose:** the fog; the floor with its light pools, which stay under the ribbons' true depth (at the
  card's sides a pool can sit up to about 2–4 % of the half-width off a ribbon: soft light, no edge); and the logical
  bounds that feed the dynamics (`visible_span`, Auto-Zoom's `truck_room`), which this never moves. So Follow Pulse at
  its bound can show up to about 4 % of the frame's half-width more ribbon past the authored side.

Test: `tests/test_waveform_axial_projection.py`.

### Turned cameras and the ribbon past its history

Two things, left alone, each draw a row of pinched arches toward the far end instead of a ribbon:

- **Depth seen as lean.** A ribbon swings as far in depth as in height. From a turned camera that depth shifts it along
  its own length, and past one unit a unit each crest folds over itself. `core/waveform_ribbon_view.py::depth_drawn`
  narrows the swing at each place to a lean of `DEPTH_LEAN` at most. It is exactly 1 for an unturned camera, and the
  whole swing is back when looking along the ribbons. Heights never change, so neither does what the music moves. Folded
  cloth (Gather) places its own sheets and is left alone.
- **Copies past the history.** Beyond its recorded ends (`core/ribbon_continuation.py`, mirrored in
  `rendering/gl_programs/ribbon_continuation.py`) a ribbon goes on with its own wave number, carried in the packet
  header's `colourB.a` (`continuation_waves`: its carrier's, or its folds'). One number for all made a locked zigzag;
  its own number alone made exact copies. So the carried wave's crests and spacing vary, its depth settles within about
  one wave and its height within about three (the `CARRIED_*` constants). All of it starts level at the join to the
  second derivative and never grows past the wave it leaves, so the join stays smooth and the culling bounds hold.

Filament gather uses a monotone rational stretch instead of an additive warp that could reverse the material
coordinate. `strand_variation` (0..1, default 0) controls the contrast of fine and dominant lines at equal average
energy. Exact periodic box integration preserves still-resolved lines; unresolved lines fade to mean density.

Proof (`tests/test_ribbon_gpu.py`, `tests/test_ribbon_material.py`): a wide swept bend stays in each axial plane;
normals agree with the actual surface and across shared knots; sparks without drift lie on the drawn sheet; filament
coordinates stay monotone at the greatest gather and jitter. Crossing ribbons are identical in either draw order and
brighter than either alone; an opaque strip in front hides body and light behind it; eight overlapping ribbons at
the greatest emission stay finite. Shape controls that jump draw lumps: a producer band-limits them first.

Not built, and only when a scene needs it: camera-facing width in the shader and defocus.
