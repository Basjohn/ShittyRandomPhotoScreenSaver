# Visualizer Presentation Guardrails

Read for visualizer cadence, source freshness, render state, fade/readiness, shell/clip policy, geometry and
presentation work.

For any performance-motivated change also read `Docs/Guardrails/Performance_Optimization_Contract.md`; it makes
freshness/reactivity and R-69 explicit admission vetoes, not post-hoc checks.

## Presets, modes and participation

- **Presets are operator-authored mutable product data, all of them**, accepted Preset 1, experimental and
  agent-delivered ones included. The operator may change any preset at any time. Generation, migration and tests respect
  the most recently authored values: never revert or overwrite a slot, and never freeze artistic values, images or
  hashes into regression oracles. An operator-authorized schema migration may preserve current artistic intent. Test
  behaviour with independent test-owned configurations.
- **Presets are never manifested** (operator, 12 Nov 2026). The operator, users and strangers add, delete, rename,
  renumber and swap them all the time. Nothing in product code, tools or tests lists, records, signs, counts, guards or
  compares the shipped presets' names, slots or contents: no manifest, no "known presets" table, no compatibility
  record, no test that fails when a preset is removed, renamed or added. The preset tree on disk is the only
  description, read at run time. A stored selection that no longer resolves falls back quietly (the same preset by name,
  else Preset 1) with one log line and never an error. A file that cannot be read drops only that preset, and a
  momentarily unreadable tree never fails the catalogue (R-190). A change that adds such a guard is rejected at audit
  (the lead greps every preset-related diff for preset names).
- The canonical preset resolver reconciles the **filename slot** with the embedded index: UI label, Edit target, loader
  and Save target agree. A frozen onedir, onefile or diagnostic process uses the accepted ProgramData curated/override
  authority, never an extracted bundle directory. Save and replacement never create competing authored slot files.
- Technical settings are ordinary Visualizer settings, **not** an authority above presets. A curated preset may author
  any mode-owned technical setting; Custom keeps the user's. Resolution: the preset or custom value, then the canonical
  product default only for a genuinely missing field. Runtime, DSP and tick consume the resolved mapping and carry no
  numeric fallback tuning of their own. Retired shared technical literals survive only as migration signatures, never
  refreshed to today's defaults or fed back into live runtime. Never flatten authored technical values into defaults.
- CUSTOM is a **mode-owned user snapshot**, not the last viewed curated slot. `Custom -> curated -> Custom` cycling
  never replaces it or alters other modes. Settings and runtime share the snapshot/restore/slot path; authored values
  survive Save, Cancel, Restore and source or mode changes.
- A new mode declares its shared settings capabilities in the canonical descriptor. Never synthesize `{mode}_bar_*` or
  `{mode}_rainbow_*` keys downstream. Voxel Sphere (`sphere`) owns its keys and acoustic analysis; Neon Lake
  (`shockwave_grid`) deliberately owns shaped Spectrum bars. Registry metadata is never a second default authority.
- An assigned display that stops participating suppresses its Visualizer until it returns or is explicitly reassigned:
  no grace-period relocation, no rewrite of committed CUSTOM monitor or geometry. Only the current Quick topology
  coordinator admits, retires or transfers an owner; stale monitor-generation callbacks and failed retirements never
  report success.
- Spectrum solid-bar quantization avoids one-step chattering without replacing movement with robotic hysteresis. Audio
  smoothing is fidelity work, never a reason to lower the authoring cadence or clamp live event response.

## 1. Ownership

```text
audio / analysis
  -> VisualizerLogicalRuntime
  -> latest logical/render state
  -> Quick presentation bridge
  -> display QQuickWindow scene/render owner
  -> physical presentation
```

`VisualizerLogicalRuntime` is the sole authored visualizer clock. It owns authored deadline/dt, source snapshot
consumption, mode simulation, envelopes, events and transients, visual-only logical motion and latest plain-data
publication. It never mutates a QWidget, a QQuickItem or QObject scene state from the worker, QPixmap/QPainter, or
GPU/RHI resources.

### Configuration ownership follows the consumer

Do not classify settings by legacy widget field, Settings subsection, or whether a name sounds "visual" or "technical".
What authored logical evolution or a mode's logical frame runtime (Spectrum, Oscilloscope, Bubble, Spline Curve
`devcurve`) consumes is presentation-neutral resolved logical configuration. Renderer-only colour, glow, card, chrome
and style stays presentation-owned. Never solve missing neutral configuration by copying presentation attributes
wholesale into the controller.

The resolved technical cache splits by consumer:

- floor, sensitivity, audio block, dynamic range, AGC, input gain, kick lane and similar DSP inputs go through the
  **single controller-owned BeatEngine/audio-worker boundary**;
- transient pulse/clamp and mode transient-mix values consumed by logical evolution live on controller-owned logical
  state, even though their settings are "technical";
- a bar-count change keeps controller `bar_count`, shared-engine reconfiguration and generation, and the logical
  display-bar mirror and freshness coherent;
- no mirror survives because something once wrote it, and needing the shared BeatEngine is no reason to keep a QWidget
  owner.

The engine worker is the default on every platform (`Docs/Contracts.md` "Process path"): its `WorkerType.VISUALIZER`
session configures these same controller-owned boundaries from the host binding's activation and `presentation_kwargs`,
and the main side keeps only presentation state (kept current by `VIS_SET_VIEW`) and the reflected wallpaper. The
in-process path (bounded fallback, or `--viz-in-process`) runs them in the product process. Both publish identical
frames (`tests/test_visualizer_owner_engine_worker.py`).

**Spectrum DSP shaper ownership:** only Spectrum (`spectrum`), Extruded Spectrum (`extruded_spectrum`) and Neon Lake
(`shockwave_grid`) enter authored Spectrum node/lane interpolation. Bubble and Voxel Sphere preserve raw FFT,
bass/mid/high, pre-AGC, transient and floor/drop history; Spline Curve has its own layer shaper and keeps its
musical-energy inputs without inheriting Spectrum shape nodes. Bubble PCM differential tests compare consumed outputs
against the shaping-enabled route at tight tolerance (`Docs/Reference/Visualizer_Reference.md`). No parallel BeatEngine
and no engine per mode.

**Audio analysis** is one persistent serial `visualizer.audio_analysis` compute lane: one packet executing, at most one
newest pending source replacement, retained detached DSP state, explicit config/activation/reset epoch invalidation and
stale-result rejection across epochs. No per-frame Future or task fallback. Keep the stable previous-bars packet
snapshot unless a replacement proves it removes the live-list mutation race.

**Loopback capture** has one owner: the BeatEngine admits exactly one `visualizer.audio_capture` affinity lane on
ThreadManager's dedicated `audio_capture` worker, where backend construction, stream open/restart and release run, never
on the GUI or logical thread. One admitted drain reconciles the newest desired state; blocked native work accumulates no
start/stop FIFO. A queued start counts as `STARTING` and native success starts the first-callback grace; restart returns
admission success, not the asynchronous outcome. Stop fences publication at once, and the callback rechecks capture
generation, activation and buffer identity atomically with its final publish. A failed native close keeps the backend
and the lane's `resource_held` observation after the worker exits: lifecycle accounting cannot report that debt drained.
No raw thread, synchronous compatibility path, polling clock, native retry or second capture owner.

### 1A. Active-mode dormancy and mode-count invariance

The family-wide rule is `Docs/Guardrails/Performance_Optimization_Contract.md` P5 (effect dormancy and count
invariance). Registration, enablement and persisted mode state are not runtime admission.

Exactly the current mode of the one active Visualizer owns mode-specific logical evolution, simulation, frame-runtime,
capture, renderer work and consumer GPU resources. Registered but inactive modes add no per-tick call, renderer call,
simulation, compute, GPU allocation, wallpaper preparation, worker or timing source. During an admitted mode replacement
the target may do its bounded hidden `prepared_reveal` work and the outgoing mode retires at the existing ownership
boundary; its logical state and consumer resources are not parked for reuse unless the Scene3D resource contract
sanctions them as shared infrastructure.

Hot paths stay independent of the number of registered modes: no unconditional per-mode `dispatch_*()`, `update_*()` or
helper call that relies on inactive implementations returning early. `VisualizerRuntimeController` keeps the one
optional callable returned by the descriptor-owned `load_mode_logical_tick_hook()` at construction or activation, and
the common tick invokes only that. A hook checks active identity before any energy, transient or event query, including
under a concurrent replacement fence. Disabled or unselected Settings bodies, frame runtimes and renderers stay lazy.
The native route (`rendering/quick/visualizer/native_route.py`) draws the active mode only and retargets its item
between modes.

Close admission before retirement, fence stale generation and request state, and destroy custom GPU resources on the
legal render owner. Never repair cadence with `glFinish()`, `DwmFlush()`, GUI sleeps or nested event loops. Dormancy
coverage scales from the registry, so a new mode joins import/construction, logical advance/query, repeated-switch
retirement and resource-ownership coverage automatically.

## 2. One logical clock

Forbidden logical owners: a recurring GUI visualizer timer, a UI animation's tick, a per-mode timer or thread, the
compositor or render timer, the Quick animation driver. Qt Quick may present at display cadence while logical simulation
stays independently authored.

## 3. Latest-state rule

Latest wins after authored integration. No FIFO, backlog, catch-up, required GUI callback per logical publication, or
paint/present acknowledgement. Protected short-lived visible edges need explicit survival tests.

## 4. Quick presentation bridge

The GUI/Quick boundary is bounded, latest-state, generation-fenced, safe for scene/render-thread ownership and
independent of physical paint completion. Never wrap or recreate the retired `present_tick`/QRhiWidget ownership.

### Bridge population is an ownership bar

A `VisualizerSnapshotBridge` connected to the Quick item is not enough. Exactly one GUI/Quick synchronization owner
combines the latest `VisualizerLogicalFrame` with the resolved presentation state into an identity-fenced
`VisualizerRenderSnapshot` on that bridge for the retained consumer. It may coalesce latest state; it adds no second
timer or cadence, FIFO or catch-up queue, producer wait, paint acknowledgement or legacy presentation call. The resolved
presentation record used to compose the snapshot is committed to the retained item at the same boundary, so geometry and
policy are not resolved twice into conflicting states.

A test calling `VisualizerSnapshotBridge.take_for_render()` proves only the bridge. Destination delivery needs the real
retained `VisualizerRenderItem`'s synchronization to admit the exact identity-fenced snapshot.

## 5. Physical presentation

The display's standalone `QQuickWindow` (threaded scene graph, one composed scene) is the sole accelerated runtime
surface: no visualizer native overlay window, `QQuickWidget`, second surface or separate swap/vsync owner. The deleted
QWidget/QRhiWidget/GLCompositor presentation is not a fallback, test scaffold or continuity layer: caller-dead residue
is deleted with its tests in the same commit, and no presenter is recreated to satisfy stale tests or prose.

## 6. Shell policy is not mode rendering

Never hard-code "a visualizer owns a card" into the render host. Each descriptor declares its presentation policy,
resolved before render-thread admission; registry membership implies none, and new modes declare it explicitly:

```text
shell: CARD | FRAMELESS          clip: CARD_INTERIOR | VIEWPORT_RECT
carded modes: CARD + CARD_INTERIOR      free-standing modes: FRAMELESS + VIEWPORT_RECT
```

`FRAMELESS` removes card background, frame and shadow only: no new native window, no unrestricted display-wide drawing.
Shell policy never becomes a second playback or mode clock.

## 7. Clip contract

A carded mode's drawing stays above the card fill, below the visible frame and inside the rounded inner card path. Never
shrink the render rect to hide bleed: that changes authored content geometry (R-21).

The clip is the native core's: it draws the mode into its own target and composites it as one texture node, testing each
texel's centre against the card's coverage (`rendering/native/composite.py`; `native/core/README.md`, `composite.*`). Do
not bring back a scene-graph clip node: the exact PySide 6.9.1 proof failed, and a proposal to replace the clip owner
must first repeat that proof on the current runtime (a newer version alone reopens nothing).

- `CARD_INTERIOR` uses the rounded canonical inner-card geometry; `VIEWPORT_RECT` the same path with zero radius.
- The coverage is skipped only for an admitted overflow.
- The clip is built from the record the scene draws the card from at this sync (the retained item's), never from the
  record inside a retained snapshot, which can be older and larger after a resize or a collapse from the display-wide
  card (R-188; `tests/test_visualizer_card_clip_contract.py`, every registered mode, steady and retained).
- The card is drawn on whole device pixels (`resolve_card_drawn_rect`; the record stays exact) and the clip ends exactly
  at the frame's inner edge as Qt Quick draws it (`resolve_card_clip_path`), so along straight edges no pixel is part
  frame, part content, and no card surface shows between them (a blended edge pixel over bright content reads as
  content reaching into the border; an inset leaves a dark seam, a defect). Corners are the frame's inner arc,
  anti-aliased by Qt. Pixel shift moves cards by whole device pixels. `content_rect` stays the authored geometry (R-21).
- Edit's Visualizer outline and handles sit on the drawn card (`drawnCardRect`), while a move's arithmetic keeps the
  session geometry (`test_visualizer_edit_outline_and_handles_sit_on_the_drawn_card` in
  `tests/test_qtquick_custom_layout_overlay.py`).

## 8. Card interior geometry

Derive the content clip from the actual retained Quick shell; never copy QWidget/QPainter mask constants or centred-pen
math. One geometry authority owns outer card, border width, inner content path, inner radius, content rect and DPR: card
frame and custom drawing never use competing calculations.

## 9. Geometry: one baseline aspect; scale and viewport extent are distinct

Carded modes share one canonical baseline viewport aspect; mode and preset changes do not resize it, and the retired
per-mode `*_growth` card-height controls are never copied back or used as a hidden extent alias. Keep distinct:

```text
uniform_visual_scale   wheel and corner resize: the whole authored size, aspect preserved
viewport_extent        side handles: independent world width (left/right) or height (top/bottom)
```

Every registered mode stays viewport-resize-capable through its declared policy (no false Bubble gate as a workaround).
Never make a wide or tall visualizer by stretching a rendered texture or scaling X and Y apart.

Where a logical mode needs spatial bounds, viewport metrics enter the logical runtime as configuration. Committed extent
is truth outside CUSTOM; an active CUSTOM working extent is a temporary override. Save commits it, Cancel restores the
old one, and ending CUSTOM removes the override without assuming canonical `(420,280)` (a saved non-baseline layout is
never reset by confusing "no override" with "baseline").

Bubble is the strict case (R-170): its world is in canonical-card units on every card shape, so motion, collision, spawn
and trail distances are canonical literals and each shape moves and sizes like the canonical card at equal uniform
scale. Only population follows area, and only the hero capacity (110 on a card) may zoom the whole world
(`world_scale`); the display-wide card zooms out from that rule with more heroes (`bubble_viewport_profile`,
`display_wide`). Circles stay round: the renderer projects radius once through the canonical card's equal-area response
height at the current uniform scale and inset, times `world_scale`. Geometry never becomes a clock.

The card's content scale has one absolute minimum, `VISUALIZER_MIN_PIXELS_PER_WORLD` (the shared 40% floor of the
canonical 1:1 card). Never floor a Visualizer on `resize_scale` alone: every session admits the card at 1.0, so such a
floor compounds across sessions, and a side drag then grows the world and widens a framed lens (R-181).

## 9A. Extreme viewport scaling: axis, amplitude and time are separate

A changed `viewport_extent` is not permission for one "large viewport" multiplier. For every effect, identify
separately: authored normalized response; viewport/world geometry (width and height independently); uniform visual scale
(stroke, radius, pixel-like sizes); temporal response (smoothing, decay, hysteresis, travel rate); final physical-pixel
displacement and velocity.

A bigger physical displacement is not by itself a bug. Compensate only a **proven** presentation-temporal failure
(aliasing, flicker, rate-zone change), only on the axis and channel that causes it, and never twice (source magnitude
and presentation timing together).

- A Y-only effect may use viewport height, an X-only effect viewport width, never the other; an isotropic 2-D effect
  uses both only when its geometry needs both. No `max(width_ratio, height_ratio)` proxy.
- Stroke widths, glow radii and other pixel-like sizes follow `uniform_visual_scale`, not edge-expanded extent.
- BeatEngine/DSP source magnitude is never attenuated to hide a renderer scaling defect.

Per mode:

- **Spectrum** (R-76, the one source-proven temporal scaling bug): live Quick visual smoothing scales from expanded
  vertical bar-field height only, in `SpectrumFrameRuntime` (no QWidget, painter or present-loop owner). Width never
  slows authored response. Continuous solid-bar hysteresis keeps a canonical internal segment domain, so height does not
  change rate zones; renderer segment geometry stays independent. Do not also change BeatEngine, the `0.55` upload
  transfer, `compute_spectrum_height_scale()` or peak lifetime without separate evidence.
- **Bubble** (R-170): never add aspect or extent speed or count modifiers (R-69, section 14).
- **Oscilloscope**: waveform X spans the width, amplitude and placement use the height, line spacing scales with height,
  line and glow thickness follow uniform scale; the 60/120 ms energy filtering and blend are viewport-neutral. If
  tall-only strobing is observed, trace Y displacement first and apply at most one height-local presentation correction.
- **Spline Curve** (`devcurve`): four normalized curves fill the content rect, and pixel-like outline and specular
  geometry is rebased by the normalized scales. Keep that renderer correction; never retune solver energy or amplitude
  for a viewport symptom. Watch X travel and specular speed at very wide extents. (Its slow passage drive is a musical
  response, not a viewport correction.)

For a new extreme-aspect symptom, compare canonical, wide-only, tall-only and wide-and-tall on the same recorded logical
input before tuning anything.

## 10. Readiness

Ready to be shown is not `reactive_source_ready`: paused Spectrum may reveal presentation-owned idle state while
source identity is absent. Readiness depends only on resources the resolved shell policy requires (a frameless mode
never waits for card resources). On Play, fresh current-generation, current-activation data replaces idle state in
place.

## 11. Fade

One authored fade authority applies to the whole visualizer presentation root. It resolves into two derived layer values
on `ResolvedVisualizerPresentation`: `scene_fade` (root/card opacity) and `content_fade` (the shader's `u_fade`, so
content arrives after the card). `content_fade` is a layer value, always a pure function of
the same progress as `scene_fade`: no independent animation, timer or second authority.

In the Quick path `QuickDisplayVisualizerOwner` eases `scene_fade` 0 to 1 once per activation (`_activation_scene_fade`,
smoothstep over `ACTIVATION_SCENE_FADE_DURATION_S`), sampled through the existing `sync_present` and transition clock:
no new timer, and the QWidget-era fade owners are not resurrected. The scene opacity (`scene_fade` x the generation
`startupRevealOpacity` gate, the root's `sceneOpacity`) fades the card chrome and its shadow in the display's shadow
lane; the content host carries none of it (R-242, "scene fade applied twice"). The scene hands it to the item
(`VisualizerRenderItem.set_scene_opacity`) and the native route folds it into `content_fade` through
`render_contract.scene_faded_snapshot`, only while genuinely fading. Never let Qt's opacity reach the content host: the
native item's surface would be faded after the shader (two roundings, and another formula where a shader mixes with
`u_fade`). Shell and content thus fade coherently and honour the coordinated startup reveal, and `content_fade` stays
free for the mode-transition crossfade.

For a same-view Vulkan resume from private playback pause, manual pause or auto-pause, the native composite
can instead mix the frozen and fresh premultiplied texels at that progress. The content itself draws at full strength behind it. This uses the same owner and clock,
one transient GPU copy of the last complete target and no readback or second live scene.

Frameless modes fade content without inventing card dependencies. Never two opacity owners or two presentation paths for
the same visible pixels.

## 12. Source freshness

Measure separately: capture/source age, logical integration, publication, presentation synchronization, render
consumption, physical delivery. Smooth motion over stale audio is not healthy. Do not retune Bubble or shader smoothing
to conceal staleness.

## 13. Pause / Play

Ordinary Pause/Play keeps the logical runtime, mode identity, warm source/capture policy and render identity where
practical, with no cold-start detour, no playback debounce and no recreated runtime.

That is Media's Pause/Play with "When Nothing Plays" on Idle. On Pause, two seconds without music end the session as the
saver's pause does, the last frame dimmed and still, and music brings a fresh one behind the same fade
(`Docs/Future_Work/Pause_Controls_and_Hidden_Work.md` decision 22). The saver's own pause and displays off both end the
Visualizer's session (no capture, analysis or helper) and their end opens a fresh one behind a fade; a pause keeps the
last frame on screen, dark displays hide it (`widgets/spotify_visualizer/visualizer_park.py`). Only a Settings session's
park is warm: it resumes behind the fresh-frame fence, rebases every logical last-step clock and starts a fresh deadline
sequence, as the in-process renewal does. A new dt-integrating mode state implements `rebase_clock()` (reset its
last-step timestamp to "no previous step") so resume never integrates the parked gap
(`Docs/Architecture/Compositor_Architecture.md`, Display power).

## 14. Fidelity

Preserve every current mode's personality and behavioural goldens. The stored Bubble references
(`Docs/Guides/Visualizer_Proofs.md`) also bind trajectory, elasticity, transients, source freshness, logical cadence,
edge survival, state-to-screen timing and final continuity. No anisotropic stretching of Bubble circles, line widths or
3D objects.

**R-69, the golden optimization rule.** Viewport or geometry adaptation and smoothing never weaken authored musical
response or freshness, in any mode. The canonical card's equal-area response is the radius unit, projected once (section
9): a larger card gains bubbles, not bigger ones. Never give Bubble head radius a global `baseline/current`,
`1 / viewport_extent` or similar large-viewport compressor, and never add one to state already projected into renderer
content coordinates: such a compressor made extreme CUSTOM Bubble look nearly non-reactive while DSP and logical
telemetry stayed healthy. Ghost consumes already-normalized historical positions exactly once and does not inherit the
ripple-wake axis or radial compression. Trail history is stored in canonical units with no per-axis compression; the
Quick ripple wake's ring constants and the head radius project once through the canonical response height (times
`world_scale`). Do not answer a viewport symptom with input gain, speed retuning, a new timer or a second motion state.
If an extreme visual tail is too large, fix only that proven tail.

Bubble birth and pop fades change only the existing per-bubble alpha (about 200 ms active birth, 500 ms idle birth,
400 ms pop): no cadence, timer, viewport multiplier, radius, pulse, motion, history or queue change, and the same timing
on canonical, wide and tall cards.

## 14A. Product display admission and semantic input

Product semantics admit one visualizer instance. Resolve its requested monitor against participating Quick displays
before constructing the owner: exactly one display owns the controller, logical runtime and Quick edge for an
activation, others construct none. Keep committed/CUSTOM geometry and requested-display fallback/transfer semantics.

Double-click inside the retained visualizer cycles the mode; only if visualizer semantic hit admission declines may the
display fallback advance the image. An in-card control (Reset Camera, preset steps, hover edit glyphs and any added one)
consumes all its presses, the second of a double-click included: its MouseArea accepts `onDoubleClicked` and declares
`consumesDoubleClick: true`, and `QuickDisplayWindow._double_click_owned_by_control` ends the double-click before any
semantic admission (Qt Quick does not report the MouseArea's acceptance on the window's event). Two quick clicks on
Reset Camera reset once or twice and never cycle the mode (operator, 6 Nov;
`tests/test_visualizer_in_card_control_double_click.py`).

## 14B. Hard retirement barrier

The sole `VisualizerLogicalRuntime` is non-daemon, generation-owned work. A failed stop or join blocks visualizer and
owning-display generation retirement: never detach the bridge, report successful retirement or continue terminal window
teardown while that runtime is owned.

## 15. Generation fencing

Generation and activation are ownership identity, and `0` is valid. Retired state cannot enter a replacement scene,
trigger reveal or mutate current render state.

## 16. Native renderer rule

The native core draws every Visualizer and new drawn work starts there ([native core first; Vulkan
first](../Guardrails.md#non-negotiable-boundaries)): no Python route exists, so no profile has to prove one too slow
first. It keeps the same logical contract and the same display `QQuickWindow`.

## Textures and threads

### Wallpaper alpha and native texture ownership

Wallpaper pixels are opaque: the ImageWorker prescale (right after decode, every display mode) and the in-process
`AsyncImageProcessor` (every branch, FILL perfect fit included) composite transparent source pixels over opaque black.
The core's background layer reads the `PresentationImage`'s bytes where they lie and uploads them itself
(`rendering/quick/render/native_background.py`, on both backends); the item keeps that image as long as the core may
read it (`tests/test_native_background_layer.py`). Never route non-opaque pixels into the wallpaper path, never drop
that ownership or reintroduce a per-change deep copy, and do not blanket-convert inside the generic `capture_qimage`
boundary. Only the degraded display (`degraded_background.py`) wraps the bytes in a `QImage`, labelled
`Format_RGBA8888_Premultiplied` with an opaque texture: the same bytes as straight RGBA where the pixels are opaque.

The native core owns the presentation textures; the Python texture host and bridge stay deleted
(`tests/test_python_route_deleted.py`). Never add a second deletion registry for presentation textures, and never let a
fallback upload go unattributed.

### Qt render-thread / Python GIL blocking boundary

**Never make Python on the GUI thread wait for a Quick render thread.** PySide can hold the GIL across a synchronous
render-loop wait (reproduced on 6.9.1; neither 6.11.2 nor 6.12.0 waives the rule unless the threaded-Quick probe proves
changed behaviour). `QCoreApplication.quit()` closes every window inside the call and `QScreen.grabWindow` does the same
for a rendering window; such a call deadlocks against a render thread running Python (`updatePaintNode`, a Python
scene-graph node, a `DirectConnection` render slot) and every thread wedges (R-96). Quit only through
`request_application_quit(reason)`, hide or close windows through the existing queued paths, capture the desktop only
before first show, and treat any new call that stops or synchronizes the render loop as unsafe until a threaded probe
proves it safe. Do not wrap `QQuickWindow.event()` in Python and call the C++ superclass for general delivery
(startup/render events can synchronize the scene graph while the bridge holds the GIL): use a narrow, nonblocking event
filter for pointer admission. Hidden-window input tests do not establish visible startup safety.
