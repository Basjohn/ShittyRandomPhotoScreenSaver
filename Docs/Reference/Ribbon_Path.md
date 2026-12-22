# Shared ribbon path and width-frame CPU reference

> **Orthographic removed 5 Nov 2026 (operator):** Perspective is the only camera projection in the whole project. Orthographic, its Projection control, raster-slab fit and parallel-ray paths are deleted; any Orthographic passage below is historical and superseded.

`core/ribbon_geometry.py` owns the bounded CPU history/interpolation reference for future S3D-1 strips.
`tools/labs/ribbon_path_probe.py` consumes it to produce CPU XY cards and traces. It is not a renderer or
simulation and is not attached to any runtime mode. Existing EB wake code and shaders remain unchanged.

## Admission, ownership and capacity

One `RibbonHistory` owns one preallocated float64 ring, capacity 2–256. Its eight-float record is
`coordinate, x, y, z, half_width, twist, reserved0, reserved1`; both reserved fields are zero. At capacity256
the numeric payload is 16,384 bytes, excluding Python/NumPy owner overhead. Diagnostic `records()` returns
an owned chronological copy, not a writable view or GPU upload ABI. Evaluation also allocates reference
temporaries; this is not a proposed per-vertex production CPU loop.

Samples must be finite, with strictly increasing coordinates, positive half-width, positions/width within
1e6 world units, absolute unwrapped twist within 1e6 radians and absolute coordinate within 1e12. These are
reference arithmetic limits, not product Settings clamps. Duplicate/reversed coordinates fail loudly; position
reversal and repeated positions are valid. A complete input batch is admitted before mutation and cannot
exceed capacity. Full rings evict the oldest record without renumbering retained coordinates. `clear()` zeros
and reuses storage and increments `epoch`; persistent marks are identified by `(history owner, epoch, coordinate)`.
The consuming owner controls lifetime and drops the plain CPU object on retirement; no timers or subscriptions exist.

There is no population allocator yet. Maximum active ribbons, GPU stride/local coordinate precision/rebasing,
longitudinal tessellation, total vertex/index caps and the SSBO ring/fence contract must be fixed before WR-02
allocations. Float64 CPU records must not be cast to float32 and assumed to preserve large absolute phases.

## Continuous coordinate and interpolation

For the proposed musical history, coordinates represent caller-supplied logical sample times, not distance,
point number divided by count, or renderer wall time. Callers admit their signal on an explicit sampling lattice.
Changing submission batch boundaries for identical admitted knots is invariant; different dt observations of
an arbitrary curved trajectory are not assumed equivalent. No second sampling clock/resampler is introduced.

Evaluation locates the segment using its absolute coordinate. Geometry follows centripetal Catmull-Rom with
sqrt(chord-length) intervals, following the EB wake's numerical lesson without importing its water physics.
Repeated central points give an exactly constant segment. Exact endpoints reproduce their knots. Missing outer
controls are linearly extrapolated; empty history evaluates to None and one point to that point. Fewer than two
distinct positions cannot establish a strip tangent/visible strip; consumers must wait for valid support.

Four-knot-supported interior segments are stable across insertion/eviction. The newest and oldest boundary
segments are provisional because their outer support changes; consumers must budget guard knots before
claiming edge continuity. Expired/outside coordinates raise rather than pinning to a new endpoint. Half-width
interpolates linearly and stays positive; twist interpolates as an unwrapped angle, preserving authored turns.

## Evidence and remaining work

Focused tests falsify segment-share sliding, batch-partition changes, partial invalid-batch mutation, uniform
spline overshoot on unequal spacing, stale storage after clear, and nonfinite repeated/reversing paths.
Run `.venv\Scripts\python.exe tools/labs/ribbon_path_probe.py --output .artifacts/evidence/ribbon_path/<new-run>`.
The receipt records actual payload size, retained knots, evaluated positions and producer/core hashes. Cards are
CPU XY plots, not GPU/scene fidelity evidence. Output directories are never silently overwritten.

WR-01b CPU width frames and station construction are implemented in `core/ribbon_frames.py`; see below. WR-02a now
supplies an independent oriented GPU strip prototype; see the admitted scope below. `core/ribbon_ring.py` is the
incremental per-tick producer (below). Broader GPU coverage, OIT/defocus and full cost acceptance remain open. Scene
composition, real audio, reflection and artistic acceptance remain later gates.

## Width frames, stations and continuation (WR-01b)

`width_frame` consumes an explicit finite tangent; the caller owns derivative evaluation/sampling. Minimal-rotation
transport carries `base_side`, never the already-twisted `side`. Authored unwrapped twist applies once at each
station. Tangent, twisted width and their cross-product form a right-handed orthonormal centre-line frame.
`strip_station` emits left/right points at centre +/- half-width, with UVs `(absolute_coordinate, 0/1)`.
Frame normals describe the centre line only; the displaced/twisted surface must derive its normals from its
actual expanded geometry at WR-02. Two-sided shading must orient those normals by face direction rather than
changing world geometry, forcing positive normals, or disabling required occlusion.

No hidden frame cache exists. Batch continuation passes its last valid `WidthFrame` as `initial_frame`;
eviction retains the anchor preceding the first evaluated station. Anchors are scoped to history owner/epoch
and sampling lattice by the caller. Reseeding a new oldest point can change global roll and is not equivalent.
`strip_path` validates bounded sample/tangent pairs, preserves explicit gaps and returns immutable records.
It accepts at most `(256-1)*8+1 = 2041` stations, derived from shared history/subdivision caps.

Zero-length tangents yield None: no visible station and no triangle bridge across the gap. A first oriented frame
requires a non-parallel authored seed, projected onto the tangent-normal plane; it does not silently invent a world
axis. Camera-facing mode can use its well-defined camera side if that seed is parallel. Tangent cosine <= -1+1e-6 raises
`FrameDiscontinuity`: split the strip with an explicit new seed, or admit better-resolved tangents. This refuses the
arbitrary roll at a true/near reversal rather than quietly flipping UVs. Input errors never mutate an immutable caller
anchor. Cusp segmentation and actual vertex admission remain GPU-harness gates.

Camera-facing width uses the actual eye-to-position sight (Perspective is the only projection; the former Orthographic
shared parallel view direction was removed 5 Nov 2026). At a camera pole, cross(tangent,sight) has no unique width. The
declared pole treatment hemisphere-aligns that camera side to the transported base and smoothstep-blends from
transported width to camera width over sine(angle) 0..0.05. `camera_parallel` explicitly reports this band; harness
receipts must expose it. When the candidate camera width is nearly perpendicular to the transported anchor (absolute dot
below 0.1), hemisphere choice is roll-ambiguous and raises `FrameDiscontinuity` before blending. It cannot silently
choose one of two almost-opposite rolls from a tiny azimuth change. The caller must provide a consistent anchor or split
the strip, not suppress the error. A positive width whose two edges collapse at current coordinate precision also
raises; rebase geometry rather than inventing a minimum width. It is a defined geometric singularity treatment, not an
error-recovery path. It cannot make an end-on sheet broad without altering geometry; no width inflation is applied.
Twist still applies after this operation. Native camera-motion/edge coverage proof remains open.

The CPU frame probe uses the shared projection matrices and emits three diagnostic cards (oriented, oriented
twisted and camera-facing, all Perspective), plus full frame/vertex/UV traces and source hashes:
`.venv\Scripts\python.exe tools/labs/ribbon_frame_probe.py --output .artifacts/evidence/ribbon_frames/<new-run>`.
These are CPU-projected wire cards, not GL/native scene images or material/lighting acceptance.

## WR-02a oriented GPU prototype and input contract

`core/ribbon_packet.py` owns immutable std430 packet admission. `rendering/gl_programs/ribbon.py` expands
centripetal centre-line knots into independent oriented triangles. `rendering/quick/scene3d/ribbon.py` owns
only its context-local program/VAO and shared `StreamRing`; it does not own camera/target/depth/blend, a mode,
clock, simulation or material authority. The standalone consumer is `tools/labs/ribbon_strip_probe.py`.
No runtime mode imports this prototype; EB and all existing modes receive no work or appearance changes.

- At most 8 admitted paths, 256 knots/path and 1–8 subdivisions/interval. Bounds apply before GL admission;
  at most 12240 vertices/instance and 97920/scene. Empty/non-drawable input allocates/uploads/draws nothing.
- Each path has 64 bytes metadata plus 256*80 bytes knot storage (`KNOT_ROWS` = 5), even when fewer knots are
  live. Maximum packet 164352 bytes.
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
    `hot` whitens the brightest hashed strands' cores. Defaults 1 and 0 leave every earlier look unchanged.
  - Earlier: 64-byte knots, 131584-byte packets. Metadata holds count/subdivision/origin phase/period,
  reduced origin twist, diagnostic colour and reserved colour storage. This is a diagnostic RGBA material,
  not the Ribbon scene's final shading or palette.
- Positions upload relative to the first active knot's float64 packet origin. The owner composes the supplied
  world MVP with that translation in float64 before float32 uniform upload; logical positions/eye remain fixed.
  Packets enforce a 1024-unit local spatial domain and float32 quantization checks. The spline derivative uses
  segment-local differences, so exact large-coordinate input cannot erase a tangent. Native translation to 1e6
  world units preserves the reference image byte-for-byte. Shader position varyings are packet-local; future
  lights/probes/eye inputs must use that same coordinate frame, not mix local and absolute spaces.
- Absolute CPU coordinates remain unchanged. Local float32 coordinates rebase to the oldest knot with a 128-second span
  ceiling (64 until 18 Dec: the Waveform's idle history spans up to 85 s) and strictly preserved ordering. Periodic
  phase = CPU-reduced origin phase + local/period; at most 4096 periods/window. Twist similarly rebases to a reduced
  origin angle with at most 32 local turns. Nonfinite, collapsed-width or unrepresentable float32 positions/widths fail
  before upload. These limits are explicit prototype admission, not silent Settings clamps. Long-record phase/native
  rebase comparison passes.
- Vertex-stage expansion emits two independent triangles per subdivision. Both endpoint stations must be valid
  before any of their six vertices emit. Invalid/gap intervals cannot leave one vertex at an offscreen sentinel
  and stretch a surviving triangle across the viewport. Invalid outer support knots are replaced by endpoint
  extrapolation, so they cannot pull geometry across a gap. Ends remain open thin-sheet edges.
- GPU side frames interpolate the untwisted knot bases, project onto the local spline tangent, normalize and
  apply local authored twist. That is an initial GPU interpolation scheme, not a claim of exact continuous
  transported-frame equality for every curve. GPU camera-facing/pole behavior is **not implemented yet**.
- Diagnostic surface normals derive from actual triangle world-position derivatives and face winding; the
  native plane oracle catches reversed winding. Curved/twisted normal fidelity, near-plane/edge-on motion,
  all dynamic width/extreme-curvature cases and anti-aliasing remain native admission gates.

The primitive saves/restores program, VAO and SSBO binding 0/range, including thrown draws, and leaves inherited
framebuffer/viewport/scissor/depth/blend/texture state untouched. Native sentinels include an existing nonzero SSBO
range/generic binding. Legal current-context ownership is checked before GL work; foreign-context use or retirement
fails before touching resources. Successful release is idempotent and allows later reactivation. It drops the released
stream owner, so a new context gets a freshly sized alignment budget rather than reusing the previous context's slot
shape. Partial-admission/retry failure coverage beyond these focused cases remains part of the broader WR-02 gate.

The stream has three fixed slots, each MAX_PACKET_BYTES + actual SSBO alignment. On the measured driver this
is 394800 bytes of mapped buffer storage, plus the dummy 8-byte mesh, program and driver overhead (not a total
VRAM claim). Ring rotation/fences use the existing owner; no per-frame resource allocation or live-count readback.

### CPU oracle versus GPU input preparation

The CPU geometry/frame reference is a correctness oracle for testing the GPU. It is **not a software rendering
backend** and is not intended to run as a full per-frame rendering path. Its standalone execution time is not a
runtime performance requirement or a cost inherent to ribbon rendering.

The current prototype conflates two jobs: `core/ribbon_packet.py:pack_ribbons` calls the CPU reference
`strip_path` to reconstruct every knot frame, then validates/rebases/packs the upload. The probe's full-build
measurement additionally includes fixture/sample creation. Thus the approximately 90 ms result measures this
particular all-history preparation route, not software rasterization, GPU draw time, or an existing app regression.
No application runtime mode calls it. The risk would arise only if a production mode rebuilt this route every tick.

### Incremental producer (WR-02 input path, landed)

`core/ribbon_ring.py:RibbonRing` is the per-tick producer; the stateless route stays the oracle. It keeps the
packet ABI as one persistent float32 staging array per ribbon and addresses knots as a ring: chronological knot
`i` lives in slot `(start+i)%capacity`, with `start` in `extra.y` and `capacity` in `extra.z` (a stateless
packet writes start 0, capacity 256). Admitting a knot writes one 64-byte record per ribbon; nothing retained is
rewritten, so a published packet is just `tobytes()` of the staging array, cached until the next change.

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
widths, strand phase and twist through eviction and all three rebases. A wrapped ring renders pixel-identically
to the oracle packet of the same window (negative control: forcing `start` to 0 changes 1,799 pixels). A
strip-start flag removes exactly the joining interval. Admitted knots are byte-unchanged by later appends below
a rebase. Rejected knots leave everything untouched.

### Native proof and cost boundary

Run `.venv\Scripts\python.exe tools/labs/ribbon_strip_probe.py --output .artifacts/evidence/ribbon_strip/<new-run>`
under the bounded process-tree launcher. The receipt records driver/viewport, 90 warm frames/case, packet/draw
caps, GPU draw query median/p90, CPU submit median/p90, and full reference packet-build CPU measurements.
Current receipt: `.artifacts/evidence/waveform_ribbon/wr02a_native_final/receipt.json`.

On RTX 4090 at 640x384: draw medians about 0.004ms (one 32-knot path) and 0.0195ms (eight 256-knot paths), CPU
submit medians about 0.12–0.16ms; both projections tested. Draw timing excludes packing and upload; submit timing
includes upload/bindings/fences but excludes readback/wait. Full stateless CPU fixture/frame/packet rebuilding
measured median 1.52ms for one path and 89.49ms at the cap (three build samples, p90 96.40ms). **This rebuild is
not admitted as a per-frame production path.** Cheap GPU draw is not a whole-mode cost or fidelity pass.

Incremental input path, same machine and probe, 8 ribbons x 256 knots full and evicting, 2,000 knots
(receipt `.artifacts/evidence/waveform_ribbon/wr02_incremental_ring/receipt.json`): append median 0.17 ms
(p90 0.25-0.30, max 0.65 ms at a rebase), publish 0.04 ms, CPU submit 0.18-0.19 ms, GPU draw 0.018 ms.
The stateless rebuild of the same packet measured 102.6 ms. Append and publish are per admitted knot for
all ribbons, not per frame: a tick that admits no knot reuses the cached packet. GPU frame generation would
remove no measured work, so it is not pursued.

## Filament material (S3D-1, landed 31 October)

`RibbonPrimitive.draw(..., shading='body'|'light', view=, material=RibbonMaterial(...))` draws the ribbon look in
two passes over the same geometry (`rendering/gl_programs/ribbon.py`):

- **Body:** a faint translucent sheet, drawn inside `SceneTarget.transparent_writes` through the shared
  weighted-blended OIT. It is order-independent and depth-tested, and writes no depth.
- **Light:** the sheet's own glow (a fill brightening toward the edges), a wide rim glow beside a crisp rim line,
  longitudinal filament strands, glints riding the strands, and fold glow (more light where the sheet turns
  edge-on). Both references show the body glowing in its colour; a dark tint with lines alone read thin and flat.
  Drawn after the OIT resolve inside `emission_writes`. The caller sets additive blending on colour,
  `(ONE, ONE, ZERO, ONE)`, with depth testing on and depth writes off. Addition is order-independent; crossings
  sum in HDR and turn white only after the scope's single tone map.

Why the split: weighted-blended OIT averages overlapping colours. The mock's crossings get brighter, which only
additive light gives, and the faint body keeps strands readable through each other.

- Strands and rims are box-filtered over the pixel footprint (`fwidth` of the strand coordinate). They fade to
  their mean density once a strand spacing nears a pixel, so narrow or distant ribbons neither crawl nor alias.
- Both boundary filaments have the same authored emission independent of the sheet's local grazing/path-length
  gain. A bowed cross section gave the far/upper rim a different normal and left it visibly dimmer. Each rim has
  a minimum resolved core (1.2 pixels inward) and a minimum glow width (2 pixels), still bounded by half the sheet.
  Boundary light also bypasses the flat sheet's artificial-widening coverage factor: these line emitters remain
  visible when the surface turns edge-on; only the sheet interior uses projected surface-area compensation.
  Age, authored emission and mist attenuation apply to both boundaries. A native curved-sheet regression reproduces
  the former unequal edge energy; this is a material correctness check, not visual acceptance of the lab look.
- Strand spread/gather follows the absolute path phase, so it moves with history and never slides.
- The vertex stage now carries smooth centre-line normals, the across-width coordinate and per-knot emission
  (`side.w`, admitted by `RibbonRing.append(..., emission=)`, 0..64; the stateless packer writes 1).
- Width, twist and emission interpolate with shape-preserving cubic Hermite using one harmonic-mean slope per
  knot; the base side uses Catmull-Rom Hermite. Scalar values stay inside the interval's endpoints, keeping widths
  positive. The former per-interval slope limiter could assign two different slopes to one knot and left corners.
  Guard knots across a break or beyond the run repeat the endpoint.
- The across-width coordinate is clamped before use. MSAA shades a covered sample at the pixel centre, which on
  an edge-on sliver lies far outside the triangle, and `exp(-edge/width)` overflowed into solid bloom blocks.
- Glints are sparse hashed points on strands, fixed to the absolute path phase, so they travel with the history.
  They fade with the strands once those are sub-pixel; before that they smeared into white dashes on thin sheets.
  Their radial distance uses the inverse local surface-to-screen Jacobian: separate `fwidth` divisions assumed
  orthogonal projected axes and stretched dots into dashes on skewed folds. Continuous phase/across derivatives
  are evaluated before cell selection; hashed offsets never enter them. Singular coordinate grids emit no glint.
  A sheared-grid test runs the production fragment and verifies a round footprint; the previous shader's footprint
  covariance eigenvalues were 0.891 and 40.139. Native candidate and scoped draw cost: `wr04_round_glints/`.
  At 820x718 on RTX 4090 (45 warm samples), direct plus reflected light draw medians were 0.070/0.072 ms
  before and 0.070/0.074 ms after (low/high). This excludes every other pass, upload and CPU work.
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

`RibbonMaterial.cross_curve` (0..1, default 0) bows the cross section in half-width units. Enabled sheets have eight
transverse strips; flat sheets retain the original vertex count. Width and twist remain authored in history.
The normals differentiate the actual surface including width, twist and camber changes; a centreline-only normal
miscomputed grazing light. Sparks sample the same surface evaluator at birth, including interpolated controls and
break guards. Both paths use the same sweep axis and material. Cross-curved sheets retain physical geometry through
folds rather than applying the flat strip's pixel widening.

### Axial projection (18 Dec 2026)

Waveform draws every ribbon-attached point (the sheet, its edge-on widening and continuation, sparks, strays, bursts,
beads and their mirrored passes) with its screen x taken at the depth of a reference line beside it: the rest axis (the
line along x through the camera pivot) dropped onto the floor's mirror plane, at the point's own axial x. Height and
depth stay the true perspective's. Why: the lens is vertical, so the wide live card (7.7:1) looks 18.6° off axis at its
sides, where the true perspective turned a cross-section's depth (twist, depth weave, the bundle's separation) into 8–16
px of sideways shift on a 2128 px frame (2–3 px at the centre): the ripples leaned and twisted edges folded into cusps
(operator: "the side edges looked warped ... on both sides"). Why the floor's line: the reflection draws the unmirrored
scene through the mirrored camera, and the mirror leaves that line where it is, so a ribbon and its reflection take one
reference depth and meet at the floor (a reference on the axis itself split them by up to about 14 px at the sides); its
depth differs from the axis's by under 1 %. One owner: `core/waveform_ribbon_view.py` `axial_clip` and `axial_w_row`
(the Studio's handles use them), mirrored by `axial_clip_glsl` in `rendering/gl_programs/ribbon.py`, built from the same
constants. A program text includes the variant of its matrix's frame once: world for the beads and bursts,
packet-rebased for the sheet, sparks and strays (their matrix carries the packet origin, which the dynamics publishes on
the rest axis, `PACKET_REST`). `axialShift` moves a billboard (a bead, a burst) by its anchor's shift so it stays round,
and the bead's glass looks the ribbons' light picture up axially, as that picture is drawn. The renderer culls the
continuation's span on the axial side planes (`frustum_axial_span(..., side_w)`), so a turned camera never cuts the
drawn ribbon short. Left true on purpose: the fog, and the floor with its light pools, which stay under the ribbons'
true depth (at the card's sides a pool can sit up to about 2–4 % of the half-width off a ribbon swung 1.5–3 units in
depth: soft light, no edge), and the logical bounds that feed the dynamics (`visible_span`, Auto-Zoom's `truck_room`),
which this never moves; so Follow Pulse at its bound can show up to about 4 % of the frame's half-width more ribbon past
the authored side than the bound assumed. Proof:
`.artifacts/evidence/visualizers/waveform_ribbon/edge_warp/20261218_after`; test:
`tests/test_waveform_axial_projection.py`.

### Turned cameras and the ribbon past its history (22 Dec 2026)

Two causes of one complaint ("why is there this pattern instead of ribbon shape?"), both drawn as a row of pinched
arches toward the far end:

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

Focused native proof captures the production vertex outputs: a wide swept bend stays in each axial plane;
normals agree with actual surface derivatives and across shared knots; zero-drift sparks lie on the tessellated
sheet within tessellation error. The joint regression failed before the interpolation correction (normal-vector
disagreement 0.1169). A GLSL compute check verifies monotone filament coordinates at maximum gather/jitter.
General strip geometry, context affinity, breaks, OIT and large-origin regressions remain separate tests.

Measured draw-only cost in `wr04_parity_pass7/surface_cost.json` (RTX 4090, 640x709, 45 warm samples/state):
cambered sheets' direct body/light plus half-resolution reflected light sum to median 0.102–0.111 ms, p90
0.114–0.119 ms. The same input with camber disabled measured median 0.043–0.049 ms. Enabled camber draws
293,760 vertices/pass for three full histories versus 36,720 flat. This explicitly adds GPU work; it is not
performance neutral. Queries exclude packing, upload, sparks, floor, bloom, readback and the lab's CPU fixture
rebuild. Whole-scene and runtime admission remain separate gates.

Proof (`tests/test_ribbon_material.py`, through overlay + bloom + OIT + HDR, 4x MSAA): crossing ribbons are
identical in either draw order (max difference 1) and brighter than either alone. An opaque strip in front hides
the body and light behind it, matching the wall drawn alone; negative control: with depth testing off for the
light pass the test fails. Eight overlapping ribbons at emission 64 with maximal light and body stay finite
(saturated white, no NaN holes). The probe's low and high scenes render no overflow garbage; negative control:
without the clamp the low scene had 4,862 garbage pixels and the test fails.

Cards: `tools/labs/ribbon_material_probe.py` renders three flowing-history ribbons (labelled synthetic head, no music)
with the WR-00 proposed camera, beside the mock's low/high crops, plus a wide card. Evidence:
`.artifacts/evidence/visualizers/waveform_ribbon/ribbon_material/20261107_ribbon_material/s3d1_filament_material_v4/`
(`mock_vs_material.png`). Warm GPU at 960x540 with both passes is about 0.1-0.25 ms (absolute figures swing about 2x
with GPU clocks). The probe's synthetic head band-limits its shape controls (Lab Plan section 4A); raw steps drew lumps.

Scene parity is unaccepted. Current waveform/material/texture/mist deficits and the newly supplied whole-scene
reference are owned by `Waveform_Ribbon_Lab_Plan.md` §0–1; historical material cards above are primitive evidence.

Remaining for the primitive, only as a consuming scene needs it: camera-facing GPU width, near-plane motion, AA
coverage under slow motion, defocus, and full lifecycle/cost proof. The Waveform scene's live order is in
`Waveform_Ribbon_Lab_Plan.md` section 0. No scene likeness, music or full performance acceptance exists yet.
