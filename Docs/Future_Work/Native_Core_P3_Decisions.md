# Native core P3: the decisions in force (D1 to D17)

## Summary

The rules of the native core (`native/core/`, `rendering/native/`): what a builder there must hold. Each decision keeps
its number, which code and tests cite. How they came about, what was measured and what was rejected at length:
[the history page](../Historical_Work/Native_Core_P3_Decisions_History.md). Open work: `Docs/Tasks/NativeCore.md`.

## Index

- [How to read](#how-to-read)
- [Direction](#direction)
- [D1, D2, D3 and the transport rule](#d1-d2-d3-and-the-transport-rule)
  - [D1. The native reader against the GUI thread closing the
    mapping](#d1-the-native-reader-against-the-gui-thread-closing-the-mapping)
  - [D2. One consuming reader, a head read, and the drop edge](#d2-one-consuming-reader-a-head-read-and-the-drop-edge)
  - [D3. Extruded Bubble geometry once per revision](#d3-extruded-bubble-geometry-once-per-revision)
  - [The transport rule](#the-transport-rule)
- [D4. Extruded Bubble's drift solver without 64-bit shader
  floats](#d4-extruded-bubbles-drift-solver-without-64-bit-shader-floats)
- [D5. The core's shape](#d5-the-cores-shape)
  - [Resource ownership and lifetime](#resource-ownership-and-lifetime)
  - [Admission and dormancy](#admission-and-dormancy)
  - [Device loss](#device-loss)
  - [What a mode's native renderer may not do](#what-a-modes-native-renderer-may-not-do)
  - [D5.6 The dependency table: what OpenGL gave that QRhi does
    not](#d56-the-dependency-table-what-opengl-gave-that-qrhi-does-not)
  - [N0.3. Conventions, written once](#n03-conventions-written-once)
  - [D5.5 The camera (N0.4)](#d55-the-camera-n04)
- [D6. Real Vulkan, and who owns the Vulkan device](#d6-real-vulkan-and-who-owns-the-vulkan-device)
- [D7. The card-material backdrop](#d7-the-card-material-backdrop)
- [D8. What Parity+ means](#d8-what-parity-means)
- [D9. Async GPU jobs](#d9-async-gpu-jobs)
- [D10. The backend and its fallback](#d10-the-backend-and-its-fallback)
- [D11. The Qt version](#d11-the-qt-version)
- [D12. Generic mode content: a mode drawn from data alone](#d12-generic-mode-content-a-mode-drawn-from-data-alone)
  - [Rules the first product modes set](#rules-the-first-product-modes-set)
  - [The composite's own quad](#the-composites-own-quad)
  - [The pixel tolerance](#the-pixel-tolerance)
- [D13. The fullscreen pass and image sampling](#d13-the-fullscreen-pass-and-image-sampling)
- [D14. Scene targets](#d14-scene-targets)
- [D15. Meshes and buffers](#d15-meshes-and-buffers)
- [D16. Compute passes](#d16-compute-passes)
- [D17. Transparency and post-processing as shared stages](#d17-transparency-and-post-processing-as-shared-stages)
- [Long-term risks and what holds them](#long-term-risks-and-what-holds-them)

## How to read

- Find your decision by its number; read that section and no more. The order here is the order of reliance: transport,
  shape, device, backdrop, parity, jobs, backend, then the primitives D12 to D17.
- A decision binds until the lead or the operator changes it here.
- New work has one form, Vulkan's ([Guardrails](../Guardrails.md#non-negotiable-boundaries)). Where a section names
  OpenGL, it speaks of what OpenGL already draws; that alone is kept working.
- How to build a mode: `native/core/README.md`, "How a new mode is built". How to prove one:
  `Docs/Guides/Native_Port_Playbook.md` and `Docs/Guides/Visualizer_Proofs.md`.

| Number | What it decides |
| --- | --- |
| D1, D2, D3 | the reader's own view, the one consumer, geometry once per revision, the transport rule |
| D4 | no 64-bit float in any shader |
| D5 (D5.1 to D5.7) | the core's shape, lifetime, what a mode may not do, conventions (N0.3), camera (D5.5) |
| D6, D7 | the Vulkan device, the card-material backdrop |
| D8, D9, D10, D11 | parity, async jobs, the backend and its fallback, the Qt version |
| D12, D13 | generic mode content, fullscreen passes and textures |
| D14, D15, D16, D17 | scene targets, meshes and buffers, compute, transparency and post |

## Direction

The operator, 11 and 12 Nov 2026, verbatim:

- "Vulkan is not the fallback backend, it needs to be the front strong stable face." A limit of Vulkan gets a solution
  of equal quality, not a degraded path.
- "We are a custom OpenGL and Vulkan Pipeline. Vulkan goes through QRhi from your suggestions but it should still be
  Vulkan. If we rely on QT then we run into other issues no?"
- "We want the best native core with Vulkan support we can muster, no shortcuts only smart low limitation direction
  with high potential ceilings. Async compute would be very useful for things like GIL contention, Transitions and
  Visualizers firing at the same time or other calculations but ultimately I leave it to you to get us to Parity+ with
  an emphasis on the plus."
- "You need to decide on the card-material backdrop but obviously we want it working and looking appealing."
- "Don't strictly build primitives when they have a consumer, we like to open potential. High potential primitives
  should be built regardless, low potential only when a consumer."

## D1, D2, D3 and the transport rule

The frame stream is one `PacketMailbox` per Visualizer session: a 64-byte header, three slots, a seqlock per slot,
`consumed_sequence` written by the reader. The main process owns, closes and unlinks the mapping; the worker attaches
by name. `tools/packet_reader_adversary.py` runs the hostile cases on the Python reference and the C++ reader, each
with a negative control.

### D1. The native reader against the GUI thread closing the mapping

1. **The core maps its own view by name** (`OpenFileMappingW`/`MapViewOfFile`; `shm_open`/`mmap` on POSIX), checks
   magic, ABI and shape as the Python `_validate` does, and owns the view until its release edge. A mapped view keeps
   the section alive, so the owner's close never unmaps memory being copied. A name that no longer opens means the
   stream is retired, never an error loop. Every read and head read pins the view; the last pin unmaps.
2. **Three states, one atomic: `open`, `retiring`, `retired`.** The GUI's retire edge sets `retiring` and schedules the
   release on the render thread; the render thread finishes or abandons any copy, unmaps and stores `retired`. No copy
   starts once `retiring` is set. The GUI never waits (a bounded GUI wait can deadlock against Qt's thread sync).
3. **A remap is a new stream, not a new pointer.** `commit_capacity` and worker replacement give a new
   `(mapping name, engine generation, activation)` key; the core opens the new view, then retires the old one. No old
   frame is shown after the new stream's first accepted frame.

Job threads (D9) hold a generation counter on the reader state, never a pointer into the mapping; the device is not
destroyed until the retire job and the job thread are both quiescent. Liveness is per stream: the reader keeps
`last_accepted_sequence`, `copies_started` and `copies_finished` for the GUI to read without a lock.

### D2. One consuming reader, a head read, and the drop edge

Once a stream is native, only the core writes `consumed_sequence` and decodes payloads; the Python owner reads the
slot head only. A stream is native or Python consumed, chosen at activation, never both.

- **Acknowledgement is the accept edge**: after the whole frame is copied and checked (both seqlock reads, the expected
  identity, a known schema, the record's range rules) and its protected-edge mask handed on, before it is recorded. A
  torn, foreign or unknown frame is not acknowledged. Identity is checked before the head is admitted, so another
  stream's slot is counted foreign and never fails this one.
- **`read_head()`** returns only the 64-byte head of the newest whole slot. It copies nothing and moves nothing.
- **The drop edge (R-184)**: `drop_retained_frame()` is posted from the GUI thread and applied at the next frame edge,
  by the owner call sites that drop a frame. It clears the retained frame and keeps the stream and geometry. No
  sequence at or below the watermark is accepted again, so a head read or a late wake cannot bring it back.

The seqlock's loads rely on x86-64 load order and a compiler barrier (no `<atomic>`: the module's runtime rule).

### D3. Extruded Bubble geometry once per revision

1. **Identity.** A geometry resource is keyed by `(worker namespace, engine generation, activation id, family, geometry
   revision, capacity)`; the namespace is the stream's mapping token. A bare revision is never an identity.
2. **Geometry is not in the frame.** The frame carries the key of each live family and the small per-frame state. The
   bytes travel once per key in a geometry arena: a second mapping owned by the main process, two banks a family. The
   worker writes the back bank whole (odd sequence, payload and key, even sequence) before it publishes the frame
   naming it; a bank is rewritten only when it is not the key the newest frame names and the consumer is past the last
   frame naming it (with both live the key waits). The writer stamps a fresh namespace, so a replacement worker never
   matches a dead writer's key. Owners: `core/visualizer_engine/geometry_arena.py` and
   `native/core/src/geometry_arena.*`.
3. **Residency.** States `requested`, `uploading`, `resident`, `failed`, `retiring`. A new key: the old stays in use
   until a record drew the new one (never an empty frame). A failed key is logged once and never retried. Growth is a
   new key. A mode or activation change, a drop, retire, device loss or window destruction releases every residency on
   the render thread. Steady state one live key a family, after teardown zero. A compute entry whose key is not
   resident is held, its trigger kept. The consumer's acknowledgement is the main process's take, not the core's
   record, so a missed record can find a rewritten bank: a torn or absent read, held until a later record, never wrong
   bytes.
4. **Oracle data stays off the wire.** The schema has no array and no `source` field; a frame built with a non-empty
   `source` is refused at encode.
5. Per-frame state (the step record, knot decisions, counts) stays in the frame.

The frame slot is still sized with the drift geometry (`frame_capacity.py`); shrinking it is not done.

### The transport rule

1. **Nothing crosses through the stdlib resource sharer.** An ordered control refuses a sharer-backed `Connection` or
   socket (`core/process/control_messages.py`): the sharer keeps a sender-side duplicate that a worker dying before
   decoding never collects. The core adds no descriptor of its own through any queue.
2. A new native object reaches the worker as a mapping name (POSIX and Windows) or a handle duplicated into the exact
   target process by the supervisor under its lock, never a pickled handle.
3. **Fixed-layout per-mode native schemas** (explicit offsets, little-endian, 16-byte aligned, a version), validated by
   size and offsets; no tagged stream is decoded. The slot's `payload_schema` selects it.
4. `payload_schema` 1 is the Python codec (`CODEC_SCHEMA`); a native schema is `(version << 16) | 0x100 | mode_code`;
   2 to 0xFF are reserved; mode codes are append-only.
5. **An unsupported payload fails explicitly**: refused at the slot head before any payload copy, a counter and one
   logged error, the stream failed, not acknowledged or presented, never a fall back to the Python decode.

`native/core/src/frame_abi_generated.h` is generated from `packet_abi.py` and `native_schema.py`
(`tools/native_frame_abi_header.py`, `--check` in the tests); a module with another table is refused
(`SchemaTableMismatch`).

## D4. Extruded Bubble's drift solver without 64-bit shader floats

No `double` in any shader on any backend; no device feature is asked, so no device is second class
(`shaderFloat64` is absent on Intel Arc, most mobile GPUs and Apple's).

1. Chain knot decisions are made by the engine worker in float64, as the reference computes them; the shader only moves
   the knot row by the published integer.
2. Growing phases are reduced mod 2 pi in the worker (float64) and published as float32 angles (four per step).
3. The growing quotient `progress` (up to 218,500 motes) stays on the GPU as pairs of floats: an exact two-product
   (`precise`, `fma`), about 48 significant bits for a float32 result. The error stays about 2.4e-7 of the longest span
   from one hour to 24 hours, where plain float32 reaches 3 % of a span after a day.

The bar is the float64 reference (`MaterialDriftReference` in `tests/_extruded_bubble_drift_reference.py`): chain
decisions equal as integers on every tick, outputs within 1e-4 at one and eight hours, no dispatch without a new step.
The pair arithmetic is first proved in NumPy float32 (`tests/test_extruded_bubble_drift_precision.py`). A compiler that
drops `precise` would break (3): a check of 64 known cases exists (`eb_drift_pair_check.comp`, D16 point 8) and runs in
the harness (`eb_core_check.py --rounds readback`), not in the product.

Rejected: a `double` path beside a second path (two solvers, a lesser face); all drift in the worker (about 4 MB a
revision); a rebased float32 quotient (rounding at every rebase, nothing to compare against).

## D5. The core's shape

Four rules, built in from the start so that a new mode only declares passes and resources and takes the host, jobs,
targets and lifetime from the core; it never touches Qt Quick or another mode.

**D5.1 The core does not know Qt Quick's frame; a host adapter does.** The core is a C++ library that renders into
targets it owns and hands out textures. A host gives it a device, a place to record and the frame edge. Hosts: the Qt
Quick window (saver, Dashboard, the SMP hosts), the hidden host (parity, capture, release media, Studio preview), and,
reserved and not built, a host that owns the swapchain and presents itself (the escalation, taken only when a
measurement demands it). Only the adapter names Qt, so each of those changes one small file.

**D5.2 Everything is recorded before Qt Quick's own pass; what reaches the window is a texture.**
- One frame driver per window records all the core's work in dependency order (background, backdrop pyramid,
  Visualizer, overlays) on `beforeRendering`, connected in C++ with a direct connection (a Python slot there would put
  the GIL on the render thread).
- Each surface reaches the window as a scene-graph texture node with our material (card alpha, rounded-rectangle
  coverage, quarter turn), not a `QSGRenderNode`. Qt applies clip, opacity, order and batching. No inherited state is
  read or restored.
- The card clip (nothing outside the card, nothing under the border's anti-aliased edge) is that coverage term plus
  Qt's scissor and stencil. Contract of R-191:
  `tests/test_visualizer_card_clip_contract.py`.
- Each layer is a texture provider, so a QML `ShaderEffect` can sample it at no cost when nobody does.
- The core renders at the item's device-pixel rectangle and texels map one to one. An overflow mode (Sphere, Extruded
  Spectrum) covers the painted overflow footprint and the coverage term clips to it, not to the item rectangle.

**D5.3 One definition per pass.** A pass is defined once by what it computes, in QRhi. Where QRhi lacks a capability or
measurably costs, it sits behind a *service* in raw form (inside QRhi's external block, or on objects the core owns).
New work has one form, Vulkan's. What OpenGL already draws keeps its OpenGL form. The list of services is closed;
adding one takes a line here.

| Service | Why | State |
|---|---|---|
| GPU timer per pass | QRhi times the whole frame only | built; opt-in, no query objects when off (D5.6 row 2) |
| Async GPU jobs | QRhi records on one queue | built (D9) |
| Per-sample multisample reads | QRhi forbids sampling a resolved multisample texture | the nearest depth (D14 point 10) and the OIT resolve (D17) |
| Stream ring (persistent mapped) | QRhi stages and copies | not built: within 0.05 ms (D15 point 7) |
| Formats RG16F, RG32F, R11G11B10F | not in QRhi's list | only where widening measurably costs; not built |
| Indirect draws | QRhi's own since Qt 6.12 | no service |

**D5.4 No Python on any thread the core runs on.** The render and job threads never hold a Python thread state;
connections are made in C++; every change reruns the probe (calls with a Python thread state: zero).

**D5.7 The module** is `native/core/`, `_srpss_native_core`; its only Python importer is `rendering/native/`, which
checks the module's Qt version and ABI.

### Resource ownership and lifetime

| Scope | Created | Owns | Destroyed |
|---|---|---|---|
| Process | module load | the Vulkan instance, the pipeline-cache policy | process exit, after every device |
| Device (one per window) | with the window's scene graph, on its render thread | samplers, binding layouts, pipeline cache, job thread and queue | `sceneGraphInvalidated` or device loss, after window scope (order: windows, devices, instance) |
| Window | frame driver, lazily per layer | background layer, backdrop pyramid, surface targets, composite textures | with the scene graph; the pyramid also when demand is zero |
| Surface | first admission | its output texture and mode resources | with the surface |
| Mode renderer | first activation of the mode on the window | pass graph, own pipelines, buffers, textures, meshes, geometry | at the mode boundary after the next mode drew, or teardown |
| Job | job thread | its inputs and back slot | published, then retired by the frame driver |

1. Resources are never shared across devices. A display move builds and warms the target, shows its first frame, then
   releases the source (the logical session stays). Nothing vanishes: fade in there, fade out here.
2. Device and window resources are made and destroyed on that device's render thread, never on the GUI thread or from a
   Python callback. Job resources are made on the job thread and released on the render thread.
3. Destruction is the reverse of creation. A failed release is recorded once and retried at the next boundary, never
   per frame.
4. Every resource registers in the device's ownership table (kind, owner, generation, bytes), updated only at create
   and destroy and reported by the accounting snapshot.
5. Pipelines are keyed by (shader hash, fixed state, render-pass compatibility), created in warm-up units only, never
   in a frame that draws; a mode release does not destroy pipelines others share. Admission is accounting only; a GPU
   memory budget only if a measurement shows a need.
6. A resource a frame in flight may use is freed at a later frame edge (QRhi's `releaseLater`; raw objects the same
   two-frame rule).

### Admission and dormancy

- A window gets a device, driver and layers when something needs them; a mode renderer only after its first
  activation; the pyramid only while demanded; the job thread at its first job. Frame-stream inputs keep the
  activation-time capacity envelope (`core/visualizer_engine/frame_capacity.py`).
- Dormant (surface off, display off, mode not active, no transition): no pass, upload, wake-up, timer or job. An
  inactive mode's resources go at the next boundary; a display powered off keeps its surface's, recording nothing.
- At rest the frame driver records nothing; Qt composites the retained textures.
- While hidden, a pipeline or large resource is made only by warm-up: one unit per spaced rendered frame, next-likely
  first, on the render thread. Pipeline compiles themselves run off it (D9, prime threads).

### Device loss

1. Detected once at the frame edge from QRhi; one atomic marks the device lost and nothing more is recorded on it.
2. Every window, surface and mode resource is dropped by the ownership walk; destroy calls may fail. Nothing is read
   back.
3. The job threads are quiesced and jobs abandoned (D9 point 6).
4. The next frame rebuilds from the last packet through ordinary admission and warm-up; the mode is revealed by a fade,
   never a vanish or a pop. State only in GPU memory (the drift's motes) restarts.
5. **Bound:** a second loss on a window within 3,600 presented frames of its rebuild is a backend failure: the
   Visualizer there fades out and parks, the start is remembered (D6 point 5) so the next one uses OpenGL, and a
   running process never changes backend. Counted in frames, never by a timer. Not built: the core only counts losses.
6. OpenGL does the same on a context reset status or Qt's context-lost handling.

The harness marks a loss by `HiddenHost.force_device_loss` (`device_loss_check.py`); no real loss can be caused.

### What a mode's native renderer may not do

A renderer is a pure function of the decoded frame, the resolved parameters, the targets it is given and the core's
matrices.

| May not | Why | Enforced by |
|---|---|---|
| Read a clock | time is a logical input | the mode API offers none; review holds it |
| Compute or own a camera | one camera owner (D5.5) | the core receives finished matrices |
| Allocate per frame (heap, buffers, pipelines, descriptors, textures) | warm-up creates things | the ownership table reads flat over a steady frame |
| Set render state | state belongs to pipelines | passes are data; no setters |
| Name Qt Quick | only the host adapter | review; no `QtQuick`/`qsg` header in a mode or primitive unit |
| Hold or call Python | D5.4 | the thread-state probe |
| Call the graphics API except through a D5.3 service | the list is closed | review of the includes |
| Read back, wait on a fence, block the render thread | a frame is never held | the API offers none |
| Create threads; touch files, network, environment or settings | modes are pure | review |
| Write outside its own targets | the composite owns the card edge | no handle to other targets |
| Keep state the ownership table cannot see | a mode releases to zero | the table baseline |
| Build a pipeline while a visible frame records | no hitch | a trace assertion |

### D5.6 The dependency table: what OpenGL gave that QRhi does not

Code cites rows by number.

| # | Dependency | Route |
|---|---|---|
| 1 | Offscreen passes and compute | the frame driver records them before Qt's pass (D5.2) |
| 2 | GPU timer queries | whole frame by `setTimestamps`; per pass by the service: brackets whole passes through `beginExternal` (Vulkan `vkCmdWriteTimestamp`, OpenGL `GL_TIME_ELAPSED`; D3D has only the whole frame), eight frame slots, never waits, a full slot goes untimed and is counted. Trace events 77 and 78, `--gpu-pass-timing` with `--frame-trace` |
| 3 | GL state restoration | none: nothing reaches the window but a texture node |
| 4 | Direct state access, immutable storage | QRhi usage flags |
| 5 | Program binary cache | QRhi pipeline caches; shaders baked with `qsb` at build; an own `VkPipelineCache` only for raw pipelines |
| 6 | Per-draw bindings | one binding object per (layout, resource set), made in warm-up; per-draw variation by dynamic offsets |
| 7 | Multisample resolve | resolve first, the composite samples the result; per-sample reads only on a visible or cost loss. Parity is single-sampled |
| 8 | Stencil for the card clip | the coverage term (row 3); the anti-aliased edge replaces `discard` |
| 9 | Persistent mapped buffers | QRhi dynamic buffers, one per frame in flight; the ring only if 0.05 ms or more |
| 10 | Reading what Quick drew (backdrop) | none: D7 builds from the core's own background layer |
| 11 | Point sprites | instanced quads (D15 point 5) |
| 12 | Compute, barriers, storage images | QRhi compute passes; access types in the bindings replace barrier arguments (D16) |
| 13 | RG16F, RG32F, R11G11B10F | widen to RGBA16F or RGBA32F (never RGB10A2: unorm) |
| 14 | Indirect draws | `QRhiCommandBuffer::drawIndirect` (Qt 6.12) |
| 15 | Sampled depth | QRhi; a capture splits the scene pass and resolves into plain textures; nearest depth over samples is D14 point 10 |
| 16 | Pass structure | passes are data; each state combination a pipeline built ahead; a mid-scope depth clear is a new pass |
| 17 | Image uploads, wrapped textures | the core's own textures and upload jobs (D9) |
| 18 | The probe's six faces | six draws a level; `MultiView` only if a measurement asks |

### N0.3. Conventions, written once

| Convention | OpenGL | Vulkan | D3D11/12, Metal |
|---|---|---|---|
| Clip-space Y (`isYUpInNDC`) | up | down | up |
| Framebuffer origin | bottom-left | top-left | top-left |
| Clip depth | -1..1 | 0..1 | 0..1 |
| `gl_FragCoord` origin | bottom-left | top-left | top-left |
| `QRhiCommandBuffer` viewport and scissor origin | bottom-left on every backend | | |
| Upload row order | first row is texel row 0 on every backend | | |
| Front face | QRhi: CCW-front before the Y correction, every backend | | |
| Block layout | std140 and std430, identical after SPIRV-Cross; use reflected offsets | | |

This project runs Windows and Linux; Metal is never claimed.

1. **CPU matrices stay in OpenGL form from one owner** (`core/settings/framed_camera.py`) and are corrected once, at
   upload: `clipSpaceCorrMatrix()`, times a Y flip where `isYUpInFramebuffer()` (F1), when the block is written, never
   in a shader. Quick's matrices are already corrected. A corrected matrix is flagged and never corrected again.
2. **Core-owned targets have texel (0,0) top-left, Y down, on every backend**; the core's readbacks are never flipped.
3. **`srpss_conventions.glsl` is the only place a shader learns a backend convention** (`fragTexel`, `fragUv`,
   `ndcToUv`/`uvToNdc`, `viewDepthFromDepthTexture`, `srgbToLinear`), with one std140 block at one reserved binding
   (17): `x` fragment Y flip (0 for core targets), `y` clip-NDC Y flip (`isYUpInNDC() && !isYUpInFramebuffer()`: 1 on
   D3D and Metal), `z` 1 where the target's top row lies at NDC -Y (sprites read it). Core-baked shaders define
   `SRPSS_NATIVE_CORE` and read `y`; the Python text keeps plain arithmetic.
4. **Front face is one function of the uploaded matrix's handedness and `isYUpInNDC()`** (F3), giving CW and CCW
   pipelines for every culling pass. For Quick's item matrix: counter-clockwise on Vulkan and D3D, clockwise on the
   core's OpenGL.
5. **std140 uniforms, std430 storage, packed from reflected offsets**, never by hand (`vec3` aligns to 16; std140
   arrays of scalars stride 16; dynamic offsets align to `ubufAlignment`). Oracle: `Scene3DBlockLayout`.
6. **Targets are plain unorm or float and shaders do the colour math**; `QRhiTexture::sRGB` is not relied on (F4: Qt
   6.12's OpenGL backend ignores it). No HDR swapchain; reverse-Z is not adopted.

The findings F1 to F4 are the reasons above; F4's one asset (the floor albedo) is plain RGBA8 decoded in its shader by
the exact IEC 61966-2-1 formula. Another sRGB asset gets its own decision.

A new backend or a Qt upgrade reruns the three convention scenes first (checkerboard and block layout; known depth
plane; CCW and CW triangles under culling).

### D5.5 The camera (N0.4)

1. `core/settings/framed_camera.py` is the only camera math; the core has no projection, tangents, axes or eye.
2. Finished camera data (view matrices, eye, projection in OpenGL form, tangent pair) travels per frame in the mode's
   schema.
3. It is built in the worker's tick from three view numbers, `FramedView(pixel_aspect, aperture_scale,
   extent_aperture_scale)` (`core/framed_view.py`, `VIS_SET_VIEW`), sent at edges only (resize, CUSTOM, DPI).
4. Music-driven inputs (zoom, truck) are inputs of the worker's build.
5. **A framed mode's pixels are a function of the packet alone.** A frame whose stamped extent differs from the target
   is held, never drawn mixed.

## D6. Real Vulkan, and who owns the Vulkan device

On Vulkan every command the core records is a Vulkan command; QRhi is a thin C++ recording layer (barriers, frames in
flight, pass compatibility), bypassed per pass only for a D5.3 service. Qt owns the swapchain and frame loop, with no
Python on that path.

1. **The module creates the instance and the devices and gives them to Qt Quick** (`setGraphicsDevice` before first
   show). The instance is ours too (`setApiVersion(1, 2)`; validation enabled in code, failing closed in a harness run
   that asks for it). The only harness environment exception is `VK_ADD_LAYER_PATH` via `--layer-path`.
2. The hidden host uses the same device model.
3. Why own it: a second queue for jobs (Qt creates one), and API version, extensions, features and GPU chosen in one
   place. The device enables what Qt's own would (every supported feature but `robustBufferAccess` and
   `robustImageAccess`), because QRhi derives its capability flags from the physical device.
4. **One device per window.** Two QRhi on one queue from two threads is undefined; a queue per window exists on some
   vendors only. Nothing is shared between displays on the GPU. A shared device only with an own-swapchain host.
5. **Baseline and fallback.** Vulkan 1.2; a job queue where the hardware offers one. A machine without the baseline
   starts on OpenGL, before any window, with the reason logged and shown beside the setting. A running process never
   tears down Vulkan for OpenGL. The start record is D10.
6. Qt's frame submit can wait on our binary semaphores (`setQueueSubmitParams`), at `COLOR_ATTACHMENT_OUTPUT` only,
   cleared every submit; a sampled job result is never consumed that way.

The device outlives the `QQuickWindow` object; after `vkDestroyDevice` call `resetDeviceFunctions`. On NVIDIA 617.42 a
device rebuild costs 3 process handles never returned, so a device is rebuilt only on loss or window replacement.
Alpha windows: Qt asks `PRE_MULTIPLIED`; see-through to the desktop holds on this machine. Proof owners:
`host_check.py`, `composite_check.py` (`--require-validation`, `--layer-path`).

## D7. The card-material backdrop

1. **The source is the core's own background layer** (wallpaper and transition, rendered into a kept target and
   composited). At rest nothing is redrawn. Nothing reads the window.
2. **Built only when the layer drew a new frame and only while demanded** (every surface Normal: no pyramid, pass or
   item). Also once when made, woken, resized or the dimming changed.
3. **Every layer frame, within budget:** at most 0.3 ms GPU at 2560 x 1440 and 0.6 ms at 4K (measured: 0.03 and
   0.05 ms). A device that misses would keep a minimum interval.
4. One texture with mips to 1/32, materials differ only in uniforms; fragment passes, not compute. Levels past 1 are
   not sampled; a continuous radius past level 1 would change the look and is not built.
5. Saturation and luminosity stay per material uniforms at sample time. **Dimming is baked in the seed**, so
   `MaterialSurface` stays unchanged; a dimming change is one build.
6. Cards do not change: the backdrop is a texture provider, fail-closed to Normal by its alpha (transparent until the
   first build, after a resize, or when a build is refused). Demand zero releases every object.
7. **Rejected (operator, 29 Nov): no glass over the live Visualizer.** Surfaces over it keep what they have (Now
   Playing: theme translucency; the Context Menu: the shared wallpaper backdrop). Frosted glass showing what is really
   behind belongs to SMP only, on the real desktop (point 8).
8. **SMP.** In the compositor host the backdrop is this one. In the SMP build's desktop window the material shows the
   desktop behind (operator: "Artwork Backdrop if running MC or Screensaver Profile/Builds. Desktop when running
   dedicated SMP builds. Material is meant to show what is behind, and that is the consistent way to it."). The
   artwork-and-Visualizer layer is only the fallback where the window cannot be see-through. The desktop is never
   captured by us.

Files: `native/core/src/backdrop.*`, `rendering/quick/render/native_surface_backdrop.py`; the layer
`native_background.py` (photo and crop owned by `rendering/quick/background_placement.py`; photos are core textures
uploaded by jobs). Proofs: `background_layer_check.py`, `backdrop_pyramid_check.py`.

## D8. What Parity+ means

Gates for anything that replaces or changes a drawn thing:

1. **Pixels.** What both backends draw: Vulkan equals native OpenGL within a stated, justified tolerance (D12).
   Multisampled output is judged repeat-relative, never exact. New work has no second picture: it is proved by the
   port playbook's shared proof.
2. **Behaviour.** Settings, Studio and worker parity; fades; lifecycle; nothing per frame at rest. Reactivity is
   unchanged and shown once per mode with the music-response trace.
3. **Cost no worse on any axis** (GPU per pass, render-thread CPU, late frames, memory, first reveal).
4. **Stability on Vulkan:** sleep and wake, arrangement change, device loss rebuilt, start-up fallback proved.

The plus items are plan work (`Docs/Tasks/NativeCore.md`, `NativeModes.md`, `Docs/Tasks/Design/`). Not admitted
without a consumer: HDR output, descriptor indexing, ray tracing, multi-threaded recording (a frame records well under
1 ms; reconsider past 2 ms). The six demonstration integrations are optional production features with Studio controls
and new example presets; none is a gate, and no automated test uses a real preset.

## D9. Async GPU jobs

Async compute is GPU scheduling. It does not touch the GIL (the engine worker and the Python-free core do that); it
stops long work lengthening one frame's command buffer. It adds no throughput on one GPU and is measured per vendor.

1. **Jobs, not only compute.** One job service per device: a job thread with its own QRhi on our device and the second
   queue of Qt's graphics family, its own allocator, created at the first job, parked on a condition variable (no
   polling or timer). A job is self-contained: it owns every input and writes its own output, never a slot a frame may
   read. If its QRhi or thread cannot be made, the service fails closed to the in-frame form.
2. **Consumers.** (a) An incoming photo (upload, mips): a frame never waits; the old picture stays until the item's
   textures commit together. A transition's field jobs: the run waits for its first frame, with a deadline
   (`FIELD_DEADLINE_MS`) after which the fields are made in the frame. (b) Warm-up: raw pipelines. (c) Simulation
   steps (drift, Waveform, fog) stay in the frame; one moves to a job only by its own measurement and a line here.
3. **Latched publication.** The job thread waits for its own queue (`QRhi::finish()`), then publishes one atomic
   state; the frame driver reads it at frame start and Qt imports the result with `createFrom`, layouts handed over
   with `setNativeLayout` both ways. The graphics queue never waits for the job queue.
4. A binary semaphore that Qt's submit waits on protects only a colour-attachment result (D6 point 6), never a sampled
   one; each use is a line here. None is used.
5. **The in-frame form always exists** (the same body on the graphics queue): OpenGL, a device without a second queue,
   a failed job, the harness control `in_frame`. Async changes when work happens, never what is drawn.
6. **Teardown and loss.** Job threads are quiesced first by D1's barrier (never in the GUI's close), jobs in flight
   abandoned, then `vkDeviceWaitIdle`, then the device. A superseded image cancels its job by compare-and-set. A
   replaced image is released only after the last Qt frame that sampled it (retire list, frame edge plus frames in
   flight; a window at rest is asked for those frames). Counts of jobs, images and threads are read by the destruction
   barrier.

Lost textures tell their owner once on the GUI thread (`NativeMode.on_textures_lost`). The job thread and render
thread use no QPainter or QImage conversion (it starts Qt's pooled threads). Core targets use `PreserveColorContents`,
are primed at creation and again before a load after a readback or sampling; the core never grabs the swapchain.

**Prime threads (raw pipeline warm-up).** A cold driver compile held the render thread for seconds (R-281, R-312).
Compiles run on prime threads of their own, a quarter of the processor's threads and at most three, each with its own
QRhi (and queue of Qt's family) and cache file (`srpss_core_vulkan`, `_2`, `_3`; the job thread's `_jobs`, 32 MB each
at most). The content's build submits recipes copied on the render thread; a twin is compiled off it and released, and
the driver's cache carries it to the window's QRhi (`pipeline_prime.h`). The consumer creates a unit when its prime
ended, or in frame after 15 s with nothing compiling; a held record draws nothing. Uploads never wait for a compile;
one shader set is never compiled twice at once; a queued or priming unit keeps the activation's deadline alive. A
device with one graphics queue (most AMD and Intel) gets prime threads on other queue families and no job thread; with
one queue in all it compiles in the frame (`stage_control("device_with_one_graphics_queue")` shows it). Every core
pipeline goes through `pipeline_door.h` as a recipe of bytes with a key stable across processes
([Shader preparation](../Architecture/Shader_Preparation.md#what-the-core-gives)). OpenGL keeps its program binary
cache.

Measured (RTX 4090): the 4K edge field in frame made every job frame late; as a job none, its latency median 20 to
33 ms, p99 to 217 ms (other GPU users). AMD and Intel are unmeasured.

## D10. The backend and its fallback

One window has one backend and a Vulkan window cannot host a Python OpenGL node, so the backend is one owner.

1. **`rendering/quick/bootstrap.py` chooses the backend once per process**: the request, else
   `--graphics-backend=vulkan|opengl`, else the Graphics Backend setting (default Vulkan). Never an environment
   variable. Every backend gets the same OpenGL surface format.
2. **A custom surface without a renderer on the backend is not created**: a mode is skipped and greyed with its reason,
   a transition resolves to Crossfade (`renderer_backends` on the descriptors;
   [What this run can draw](../Contracts.md#what-this-run-can-draw)).
3. The background family (fullscreen pass, presenter, backdrop, transitions) is drawn by the core.
4. A new wallpaper or transition feature never brings a second permanent renderer.
5. The proof of a change is the playbook's.

**Start-up fallback (D6 point 5).** A module or instance failure sets OpenGL before any window and logs why. Each
product Vulkan start (`main.py` RUN and CONFIG, not PREVIEW) writes
`<data root>/state/graphics_backend/<product>/vulkan_start_<pid>.json` before the module loads (a folder for each
product since 2 January 2027: one's crash says nothing about another's start); the first presented frame, a clean quit,
and a module or instance failure remove it (that process runs OpenGL, the next asks for Vulkan again: operator, 26 Dec,
OpenGL is the last resort). A window that could not be hosted marks it "failed". The next start reads failed, unreadable
or orphaned-pending records, removes them, runs OpenGL with the reason logged, and the start after tries Vulkan. Tools,
tests and checks keep no record and are never sent to OpenGL by one. `tests/test_quick_backend_owner.py` holds it.

**Hosting.** `QuickDisplayWindow` gives itself to the module in its constructor; a window that cannot be hosted quits.
`native_hidden_host` creates the process's one hidden host, keeps it and refuses another size; only the
[Studio capture owner](../Reference/Visualizer_Studio.md) may retire it at idle when a request outgrows it, keeping
the maximum on both axes.

**Exit.** Every exiting stop arms the terminal destruction barrier (R-207, R-209): a Vulkan window alive at process
end crashed it. Paths that bypass the stop release Quick windows first and end the loop from the last `destroyed`
(`engine/runtime_destruction.release_quick_windows_then`), bounded by `_RELEASE_BOUND_MS`, the one timer admitted
there. The Studio window closes on the quit edge (`tests/test_studio_exit_vulkan.py`).

## D11. The Qt version

The core is compiled against the exact Qt of the shipped PySide6, and every upgrade reruns the parity gates; Qt is
upgraded only between stages: matching SDK, rebuild, gates, a frozen build. The project is on Qt 6.12 (indirect
draws). 6.12 still has no RG16F, RG32F or R11G11B10F, no sampling of a resolved multisample colour texture, and no
QRhi compatibility guarantee. A Qt Quick change must leave the protected clip and background behaviour unchanged.

## D12. Generic mode content: a mode drawn from data alone

So that a mode or field is added without a module build.

1. **The schema is data.** A mode's `NativeSchema` is handed to the core when its stream is bound; `RuntimeSchema`
   validates it (transport rule, alignment, no overlap, range rules on u32 scalars), recomputes its fingerprint,
   refuses a code that disagrees with the mode table and never replaces a compiled schema. `_SCHEMA_MODULES` holds
   compiled schemas, `_RUNTIME_SCHEMA_MODULES` runtime ones; a mode is in one only.
2. **One block per pass, filled by name from three sources**: the core's conventions (`kModeCoreMembers`, mirrored as
   `MODE_CORE_MEMBERS` and held by a test), the settings (packed when they change), the record's fields (packed per
   accepted frame). A sequence of two to four u32 fills one unsigned vector. Refused with a reason: unknown, unfilled,
   a name with two owners, a core member at another size. A mode whose data does not match never draws zeros.
3. **Passes are data.** One to eight full-target passes, later passes with blends (`replace`, `alpha`,
   `premultiplied`, `add`) over the core's triangle. D13 to D17 add samplers, targets, meshes, compute and post.
4. A new program is packed against the current settings, else refused and the drawn one kept.
5. **The item** binds by mapping name on the GUI thread, reads at sync on the render thread, retires without waiting,
   records nothing at rest. A content that fails to build is latched until program, settings, card, stream or target
   change. A refused frame keeps the last drawn frame. It shows and hides by fade.

Rejected: a C++ renderer per mode; a table mapping record fields to uniform names (the name is the contract); silent
unused or zero members. Spectrum stays its own C++ content until its arithmetic moves to a simulation.

### Rules the first product modes set

- **A self-animating mode** (`requires_authoritative_first_source` false: Spline Curve, Bubble, Oscilloscope) has its
  frames marked source-current by the route's `_admission_flags`; the core admits a playing frame only with that flag.
  It stays in Python.
- **A shader passes no array to a function by value** (SPIR-V copies it per call: 1.97 ms against 0.03 ms);
  `tests/test_native_devcurve.py` refuses the pattern.
- **One program, not an off variant:** with Bubble's ambience off its target is held at the smallest bucket and those
  passes draw no instance. A glow setting at 0 is a second program variant chosen at the Settings edge.
- **The surface stays premultiplied**; a straight-alpha surface would not compose overlapping translucent passes.
- **A scene under a composite step is anchored at the item's own pixel** (the card's `scene_item`, owned by
  `item_target_rect`), so bloom pairs the item's pixels and light past the item is kept in the allocation's slack. A
  turned card's scene is declared by the composite step, `"scene_frame": "window"` (physical pixels); without it a
  turned bloom or composite is refused.
- A new stream's first sync clears the old stream's frame.

### The composite's own quad

A mode pass reading `v_uv` on the surface draws over the card's own quad (`mode_content.cpp cardQuad`), the item's
oriented quad with exact corners, not the core's full triangle (which moves pixels by up to 1e-4 and tips rounding
ties). Scene-target passes, core steps, `vUv` passes and card-less content keep the full triangle. Control:
`stage_control("card_triangle", True)`.

### The pixel tolerance

One module judges every harness's frames pixel by pixel, `tools/pixel_tolerance.py`; each harness states its bounds
with their measured reasons, each the measured worst times 1.5 or a lead's decision.

1. Exact everywhere, except:
2. the explained one-level class, only through a mask derived from the reference (translucent or blended pixels; a
   float texture's unit is its own rounding). Between Vulkan and OpenGL the mask is the union of what each frame marks
   (`peer_mask`);
3. scatter: single levels where two compilers round a value within float error, at most a measured number a frame;
4. ties: at most a measured number, each at most 2 levels (3 for the composite's edge class), isolated or on an edge;
5. flips: none but where named (Surface Tension's one-pixel specular flip).

Scatter is also bounded by joined-group size and density per 16 x 16 window, so a compact patch fails. A new class or a
wider bound is a lead's decision recorded here. `tests/test_pixel_tolerance.py` holds that uniform shifts, a fixed
artefact and large outliers fail. The one accepted exception of the Bubble takes is `nightsolong_acousticsoft1` input
22; the long-take figures and the classes' histories are in the code's comments and the history page.

## D13. The fullscreen pass and image sampling

Supersedes D12 point 3's refusal of samplers and its `v_uv`-only input.

1. The location-0 input is filled by name (`v_uv`, y down, or `vUv`, y up); any other is refused.
2. A core member means one thing: `u_resolution` is logical size, `u_target_px` the target's (or item's) pixels.
3. Samplers are data: named in the program, bound to the item's textures with filter, wrap and mip. Refused: unbound,
   unknown, doubly bound, at binding 17 or the pass block's, not `sampler2D`, a mip sampler without mips.
4. Textures are the core's: up to 8 named RGBA8 an item, copied once, uploaded once (by D9's job where possible),
   released on the render thread; lost ones are reported.
5. Per-frame transition values (`u_progress`, `u_time`): every other value is a setting. The clock is the background
   layer's `tick` on the window's `afterAnimating` (connected only while a run draws).
6. An unbound stream forgets its schema.

Every transition and the background layer draw this way (`rendering/quick/render/native_background.py`,
`NativeFragmentPass` in `rendering/quick/transitions/fullscreen_pass.py`); Beam's streaks are an instanced pass of
their own. Use integers for hashes and row tests, and `precise` for ties: float `fract(sin())` and line-edge
comparisons differ by backend. Transition shaders are baked into `rendering/quick/qml/shaders/transitions/`
(`tools/regen_qrc.py --shaders`; checked by `tests/test_quick_shader_packs.py`).

## D14. Scene targets

1. **Targets are data**: a name, a size (surface pixels or explicit), up to 4 colour attachments (RGBA8, RGBA16F, R16F,
   R32F), a depth (none or D32F), a sample count. A pass names its target, per-attachment mask and blend, depth test and
   write, and outputs. A sampler binds `<target>.<attachment>`. One target is one QRhi render target. At most 128 passes
   a program (`rendering/native/mode.py`, `MAX_PASSES`). An explicit size changes without a new program
   (`composite_mode_target_size`). Blend `additive` is ONE, ONE on every channel; `add` weighs by source alpha.
2. **Allocation** (content scope, choice B) in 64 px buckets: grows at once, shrinks only when the need falls two
   buckets below, per axis, decided at size edges only (never a timer). The content sits at image rows [H-h, H),
   columns [0, w). `contentViewport` (`scene_targets.h`) turns it into viewport and scissor; content draws are
   scissored; clears, captures and resolves cover the allocation. A single-sample target is a plain texture.
3. Resize re-creates the same QRhi objects (pipelines kept; a sample or format change makes new ones). Released with
   the content on the render thread. Counts join `composite_live`, partial ones included.
4. HDR intermediates are RGBA16F (no R11G11B10F). Every attachment is primed for a load on Vulkan (rule C), its
   resolves ordered before each run (`primeResolvesForPass`), depth included (hazards without). Targets are preserved
   and cleared by a draw over the whole allocation (rule B), **except a single-sample target on Vulkan, which clears
   by its pass's load op at pass begin** (no preserve flags; ABI 96, .09 to .20 ms a frame at 4K in modes with several).
   More samples keep the draw: QRhi's Vulkan pass does not store a multisampled attachment with a resolve unless
   preserved.
5. Depth is always one D32F texture (choice C). A capture ends the pass, draws into a target of its own (colour and
   nearest depth R32F) and resumes loaded.
6. A second attachment is any target's attachment 1 (Bubble's coverage and light; the light is cleared when nothing
   glows, choice F).
7. **One sampling request owner** (`scene3d.scene_samples`): a transition's Antialiasing choice or the tier, a
   Visualizer's tier count. **A Visualizer asks at most 2** (operator, 8 Dec: "even just going to 2x MSAA maximum would
   be a gain"; `SCENE_SAMPLES_MAX`). Waveform asks 2, the Oscilloscope 1 (choice D). The core clamps to the device's
   largest supported count; a previous-frame target is never multisampled.
8. Attachments a sampler reads get a resolve texture (choice G: accepted within 0.3 ms at 1440p and 0.6 ms at 4K).
   Multisampled output is judged repeat-relative.
9. Velocity, OIT, bloom and tone map are D17's; geometry D15's.
10. **Multisampled depth uses the core's per-sample nearest resolve** (`scene_nearest.frag`, into R32F); QRhi's depth
    resolve gave wrong values on both backends and stays unused. A `resolve: "nearest"` R32F attachment is the other
    means. The pass runs only when a later pass reads it.
11. The four-sample cost budget is the substrate's overhead, not rasterisation a mode already pays.
12. The fast clear for multisampled targets is rejected: it lowered the baseline more than the four-sample time,
    slowed captures, and needs preserved contents (point 4).
13. Vulkan's 4x minus 1x was 0.58 ms at 4K (budget 0.6 is met only by the substrate measure); the open box is in the
    plan.

Also: a pass may sample a target before any pass of the frame drew it only if it declares `"previous_frame": true`; a
new program clears `target_size`'s sizes. Rules: `scene_targets.py` mirrors the C++; proof `scene_target_check.py`.

## D15. Meshes and buffers

1. **A pass may bring its own vertex stage**: a vertex pack, triangles or strip (no points), vertex and instance counts
   (a number, a record `u32` or a setting), inputs by name from a mesh or stream (instance step 1 only), read-only
   storage, cull and front face (fixed or per record between two pipelines), a full blend declaration (`Max`, `Min`
   too). A name with two owners is refused.
2. **A mesh is data from Python** (name, interleaved f32, attributes, stride, optional instance stream), uploaded once
   into an `Immutable` buffer, content-scoped (choice A), released on the render thread, reported lost if made again.
   A compatible replacement keeps pipelines (R-236). `"weld": true` draws the distinct vertices by their places. The
   built-in mesh `quad` (choice J) is the item quad. `QRhiBuffer` has no `createFrom` in 6.12, so uploads stay in the
   frame.
3. **One block arena** per content (dynamic uniform buffer, choice C), written once per record by
   `beginFullDynamicBufferUpdateForCurrentFrame` only (choice D; never mixed with batch updates). Vulkan: alignment is
   the device's, 256 dynamic descriptors a pool. OpenGL: alignment 1, a bind is a `glUniform` per member, at most 8
   dynamic offsets a bind. A pass has at most 4 dynamic blocks; storage buffers take no dynamic offset.
4. **Streams** are record fields of kind `f32` (std430 bytes copied, a `u32` length with an `at_most` rule; choice B),
   bound as *instance* (dynamic vertex buffer) or *storage* (`Static` + `uploadStaticBuffer`, choice E; Vulkan has no
   dynamic storage). Sized at bind, written only by a record that draws. A field fills a block or a stream.
5. **Instanced quads replace point sprites** (choice F): a strip of 4 per instance (or a 6-vertex list where the
   instance is taken), `srpssSpriteCorner`, `srpssSpriteClip` from the conventions, `gl_PointCoord`'s orientation,
   culled sprites as a degenerate quad.
6. **Batches and indirect draws** (choice G). `firstInstance` is always 0 (OpenGL has no base instance). A batch is an
   instance-stream offset, a base in the block, or one multi-draw indirect where the device has `DrawIndirectMulti` and
   `ShaderDrawParameters`, chosen by the core from a pass's two packs, which must expose the same reflected interface
   (`structName` and `instanceName` aside; R-233, R-235, R-237). Every geometry resource uses set 0; compute has no
   conventions block; multi-element unsigned or bool uniform arrays are refused (Qt 6.12 uploads one element). Vertex
   and fragment stages share one binding plan. `drawIndexedIndirect` is not built.
7. <a id="stream-ring-floor-protocol"></a>**The stream ring is not built.** QRhi's routes are within 0.05 ms of the
   resident floor on both backends at product sizes. Re-admission needs a measurement by
   `mesh_buffer_check.py --rounds stream_ring`: the floor is the resident record plus one payload copy (CPU), the same
   pass with resident data (GPU), measured before and after each route, one native record per frame, at least 30
   batches; `within` only if the sensitivity interval's upper end is below 0.05 ms, `material` (stop and tell the lead)
   if the lower end is at or above it, else `inconclusive` and repeated.
8. **No allocation per frame**: every QRhi object is made at a build or warm-up unit; counts and the core's heap read
   flat. QRhi's own heap behind a `Static` upload is reported, not counted (choice I).
9. Not built: indexed meshes a consumer supplies, a depth clear inside one target run.

Also: `uMatrix` is item pixels to the target's clip space for a pass with its own vertex stage, zeros on the core's
triangle (choice H). A pass's pack order: fragment, vertex, draw-parameters. A batch table is the one record field read
by both core and shader.

## D16. Compute passes

1. A compute entry in the pass list: a compute pack, its block, group counts (a number, a name, or `"over"` a
   resource; choice J), a trigger, bindings with access. List order is dependency order.
2. Storage buffers and 2D or 3D images (`sampler3D` for a 3D read; choice L), `Static`, content-scoped (choice B),
   zeroed by the core's clear kernel, never resized per frame; a resized buffer keeps its prefix by the copy kernel
   (choice C). Every use goes through a QRhi binding.
3. **Barriers come from access types** (`read`, `write`, `read_write`), checked against reflection (`readonly` and
   `writeonly`, choice D). The core issues none of its own.
4. **One QRhi compute pass per entry** (choice A), so every hazard crosses a pass boundary.
5. No indirect dispatch (not in QRhi; choice F). A GPU-sized dispatch is the maximum with an early return.
6. Missing `QRhi::Compute`, 3D textures or a storage format refuses the program with the reason. OpenGL uses QRhi's
   barriers (choice H).
7. **Dispatch only on new work**: trigger `frame` (a newly accepted record, never a re-record) or a `u32` field
   (dispatch when it changes; choice E). `u_srpss_compute` = (value, last value, `fresh`, 0); `fresh` at the first
   dispatch after creation. Nothing at rest; a stateful pass never integrates twice.
8. **No readback in the product.** One exception (choice G): a `"once"` entry's `readback` (a buffer it writes, at most
   4096 bytes), read once at a later record, never waited on, reported once (state `"check"`) (D4). Harness reads:
   `composite_mode_storage_read`.

State lost or made again: zeroed, `fresh`, the owner told once (`NativeMode.on_state_lost`, choice I). **A display move
carries storage buffers** through host memory (`composite_mode_storage_capture` / `_carry`), captured at the fade-out,
seeding the target so its entries are not fresh; a drag across the seam carries nothing, by decision; images are not
carried (`storage_carry_check.py`). Choice K: compute runs in the frame (D9 point 2c). Files:
`native/core/src/compute_passes.*`, `rendering/native/mode.py`.

## D17. Transparency and post-processing as shared stages

1. **Stages are data**, absent unless declared (no objects, no records, same pixels). On or off by program, chosen at
   the Settings edge (choice E), never per record; a pass's `"when"` (record u32) skips a draw or defocus at 0.
2. **Transparency:** `"transparency": {"of": <target>, "borrow": [...]}` owns accumulation RGBA16F and coverage R16F
   (stored inverted; cleared to 0 by a draw, choice B: half floats are finest near 0) and borrows depth and named
   attachments. Blends are fixed (accumulation ONE, ONE; coverage ONE, ONE_MINUS_SRC_COLOR); depth is tested, never
   written; a borrowed blend comes from the pass. Its run must be followed by a resolve step
   (`"transparency_resolve"`) before the owner is sampled. The resolve is per sample (choice C).
3. **The gate:** real per-attachment blend (`independentBlend`, read from the core's own device facts, never QRhi's
   always-true flag), blendable RGBA16F and R16F, `sampleRateShading`. Where missing: the sorted pack (choice D; both
   packs with the same interface, R-234) for a one-attachment owner; a mode with differently written attachments is not
   offered; logged once.
4. **Bloom:** four RGBA16F textures, one a level (never mips, never `generateMips`), 13-tap down with a bright pass, 3x3
   tent up added; source is the attachment's resolve; `"<stage>.glow"` is level 0.
5. **Composite** (choice F): a core step, `overlay` or `opaque`, optional glow, ACES tone map at an exposure and an
   integer-hash dither; surface is premultiplied.
6. **Defocus:** a `"mips": true` target (colour and circle) and a step: `generateMips` (choice G, admitted here only),
   a clip pass at the read level, a gather and highlight sprites (count from the level, choice I; allocation by N3.1's
   rule, choice H). Every level read renders elsewhere. The read level is capped two below the chain's last level;
   odd-built levels differ by backend and are reported, not gated.
7. Stage shaders are the core's (choice A), with no Settings value in them.
8. Counts checked against resources; every object made at build or allocation; `stage_pipelines`, `stage_textures`,
   `stage_bytes` join `composite_live`.
9. Not built here: shafts, motion blur, reduced layers, oriented composites, warm-up schedule.

The core samples a bloom source LINEAR, CLAMP_TO_EDGE (the old Python NEAREST/REPEAT wrapped light). With the
upsample prime skipped, validation reports nothing: keep the prime anyway. R-232 is the history of the OpenGL defocus
cost investigation, which blocks no consumer.

## Long-term risks and what holds them

| Risk | Held by |
|---|---|
| Qt and PySide6 churn | one adapter (D5.1), our own device (D6), version chosen once (D11), module refuses another Qt |
| Native build and distribution | exact-Qt guard, `msvcp140` import guard, scripted SDK fetch, GitHub builds the module, the build fails if the artifact lacks it |
| Compiler drops `precise` (D4) | the long-horizon test and the pair check |
| Vulkan driver variance | start-up fallback (D6 point 5, D10), device loss rebuilt, OpenGL kept, the frozen build as second environment; what cannot be run is a Watchlist entry |
| Async bugs | self-contained jobs, latched publication, the in-frame form, validation, hostile teardown in proofs |
| Unused primitives | own harness, measured cost, dormancy; demonstrations hold no gate |
