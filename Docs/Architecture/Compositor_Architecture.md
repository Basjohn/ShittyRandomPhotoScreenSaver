# Runtime Presentation Architecture

## 1. Decision

SRPSS's accepted runtime presentation architecture is:

```text
one physical display
        ↓
one standalone top-level QQuickWindow
        ↓
threaded Qt Quick scene graph
        ↓
one composed runtime scene
        ↓
physical presentation
```

The one-surface Quick design was physically compared against the former QWidget/QRhiWidget reference and accepted under
both light and heavy external load. The decision is closed unless new production evidence contradicts it.

## 2. Retired physical path

The former presenter (`DisplayWidget` → `GLCompositorWidget` → OpenGL `QRhiWidget`) is absent from production source.
Do not restore it for compatibility or test convenience, create new QRhiWidget-specific architecture, treat its class
names as product contracts, or add a runtime switch between the old and the Quick presenter. Product acceptance belongs
to the Quick runtime and its maintained tests and physical evidence.

## 3. One-surface invariant

Each physical display owns one independently presented accelerated runtime surface.

Allowed inside that surface:

- retained base image;
- transition rendering;
- visualizer content;
- optional retained visualizer shell/chrome;
- runtime overlays;
- retained Quick widgets;
- inline native-core items.

Forbidden:

- separate native visualizer window;
- transparent accelerated overlay window;
- per-widget accelerated top-level surface;
- `QQuickWidget` as the runtime presenter;
- per-effect fallback to an independently presented old surface.

A frameless visualizer mode is still part of this one surface. `FRAMELESS` means the visualizer omits
its own card fill/frame/shadow; it does not mean a separate window or display-global renderer.

## 4. Threading model

The current presenter requires the Qt Quick **threaded** scene-graph render loop on the supported
Windows path.

The GUI thread remains responsible for GUI/event-loop work and may prepare/publish synchronized state.

The Quick render thread owns custom rendering according to the selected inline scene-graph primitive.

Do not move visualizer logical simulation onto the render thread merely because a render thread exists.

`VisualizerLogicalRuntime` remains independent and authoritative for authored visualizer time.

## 5. State flow

Conceptual flow:

```text
models / providers / logical runtimes
        ↓
bounded immutable/latest render state
        ↓
Quick scene synchronization boundary
        ↓
render-thread scene consumption
        ↓
physical presentation
```

Properties:

- latest-state semantics;
- no FIFO/catch-up;
- no producer wait for paint/present;
- no paint acknowledgement;
- no callback-per-logical-frame requirement;
- generation fencing;
- stale-state rejection.

The exact bounded GUI→Quick synchronization object may vary by owner, but those semantics may not.

## 6. Selected renderer primitives

The ordinary retained-presentation primitive is normal Qt Quick items/components.

The selected SRPSS custom-render primitive is the native core's item:

```text
QQuickItem(ItemHasContents)
    -> updatePaintNode()
    -> scene-graph texture node with a material of its own (not a QSGRenderNode)
    -> the native core draws into targets it owns, inside the owning QQuickWindow scene, on OpenGL or Vulkan
```

There is no Python render path: transitions and Visualizer modes supply values (`scene_values` / `block_values` / the
native route's frame stream) and the core draws them. `Docs/Guardrails.md` (graphics backend) and
`Docs/Future_Work/Native_Core_P3_Decisions.md` own the decision.

Why this is the selected path:

- custom rendering stays inline in the one scene;
- correct stacking with retained Quick content;
- no GIL on the render thread;
- preserves one physical presentation surface.

`QQuickRhiItem` is not the normal/final SRPSS custom-render path. `QQuickWidget` is prohibited. Do not keep multiple
product primitives as compatibility fallbacks.

## 7. Visualizer

The visualizer remains split:

```text
source/audio
   ↓
VisualizerLogicalRuntime
   ↓
latest immutable logical/render state
   ↓
Quick visualizer item synchronization
   ↓
the native core's scene-graph item (custom drawing)
```

The logical runtime never mutates Quick scene objects or GPU resources. The presenter never advances authored
visualizer simulation.

### 7.0 The surface and its host

`VisualizerSurface` (`rendering/quick/visualizer/surface.py`) is the Visualizer's part of a window: the card's shell
(`VisualizerPresentation.qml`), the item that draws in it with its native route, the source, the framed view, the quiet
dim, the preparing line, the opacity, the card's material, the hit test and the move to another surface. It knows no
display. Its host gives it an item to stand in, that item's window, the QML engine and five listeners:

| Listener | Hears | What a display does then |
| --- | --- | --- |
| `shell_changed` | the card was made (before it is placed or drawn), or goes | makes its controls over it or ends them, gives it its shadow and its dim |
| `placed` | the card stands by a record of its owner's | in Edit, lends it the working size and place over it |
| `presented` | a frame is asked for, just before it is | the performance text and a running transition's count ride on it |
| `material_wanted` | what the card needs a backdrop for may have changed | makes or frees the backdrop |
| `left` | the Visualizer went from here, moved or dropped | forgets the record by which Edit lent the card its size |

**The host's item outlives the surface.** Who ends or folds away a part of a window moves the Visualizer out of it first
(`give` and `take`, or both as one, `hand_to`), or ends the surface. Where that is broken, the surface refuses to begin
or to show and says why; asked, it answers "no".

The card is made at the first source or record, whole and in that one call: a host without a Visualizer pays nothing,
and nothing undressed is ever drawn. `quiesce` ends admission, `detach` takes the card out while the window lives and
lets go of the host. In a display the host's item is `visualizerPlace` in `DisplayScene.qml`, as large as the display,
and `QuickSceneController` is the host. Everybody else asks the surface itself (`visualizer_surface`); the controller
passes nothing on. What the owner asks of a display (`VisualizerHost`) its runtime answers through the same surface, and
says "no" once the scene is gone. `hand_to` moves the running Visualizer to any other surface and takes it back where
that one refuses; a display's runtime drops one that nobody owns, and then tells nobody of it any more
(`discard_unowned_visualizer_admission`). The player's window is to be the next one ([Hosts
8.5](../Future_Work/ShittyMusicPlayer/Hosts.md#85-one-visualizer-surface-many-hosts-operator-approved-13-dec)).

**What a display lays over the card is not the card's.** The glyph row with its tips, the hover Edit glyphs, the 3D
control hint, the glow, the fullscreen overlays and the performance text are `VisualizerCardControls.qml`. The card
takes the wheel and nothing else of the pointer, so that it can stand in a window that wants none of these.
`DisplayScene.qml` makes one set for a card the moment it hears of it and ends it with the card; a display without a
Visualizer has none. The controls fill the card inside its upper layer (`overLayer`), so they have its coordinates and
fade with it, over the frame, the quiet dim and the preparing line; only the glow lies under the frame. They read the
card's state from `shell`. The display's facts reach them through `QuickSceneController._tell_visualizer_controls`
alone, which keeps none of them: the controller's own fields do, and a new card's controls are told all at once. Edit is
given the controls too, and asks their `shell` where the card is drawn.

### 7.1 Shell policy

Card existence is a presentation policy, not a universal visualizer invariant. A carded mode's descriptor selects
`shell_policy = CARD` with `clip_policy = CARD_INTERIOR`: retained Quick card fill, shadow and frame around the
custom content. A frameless mode (`FRAMELESS`, `VIEWPORT_RECT`; Voxel Sphere and Extruded Spectrum) omits that chrome
and keeps the same Quick visualizer root, fade and lifecycle authority and assigned viewport.

### 7.2 Content clipping and geometry

For carded modes, custom drawing stays above the card fill, below the visible frame and inside the rounded inner path.
The native core owns the clip inside the same `QQuickWindow` and uses no stencil for it
([clip contract](../Guardrails/Visualizer_Presentation.md#7-clip-contract)). A `QSGClipNode` -> `QSGRenderNode`
handoff was tried under PySide 6.9.1 and failed (rounded cases exposed stencil metadata not matching framebuffer
contents; rectangular ones an invalid sentinel scissor). It is not a fallback; a proposal to replace the clip owner
repeats that proof on the current runtime first, and a newer version alone does not reopen it.

Do not shrink visualizer render geometry to simulate clipping, or copy old QPainter border-mask constants into Quick.

One geometry authority feeds shell, clip, custom drawing, DPR and CUSTOM/Edit. The rules (baseline aspect, uniform scale
against viewport extent, side and corner handles, Save and Cancel) are in [Visualizer presentation
9](../Guardrails/Visualizer_Presentation.md#9-geometry-one-baseline-aspect-scale-and-viewport-extent-are-distinct).

## 8. Runtime overlays

Providers, models and settings do not move because pixel ownership changes:

```text
existing Python data/model/action owner
        ↓
small generation-scoped presentation state
        ↓
retained Quick runtime item/layer
```

The one Quick scene owns every runtime pixel that coexists over the screensaver: dimming, pixel shift, the context
menu and the system-volume OSD (`Docs/Reference/System_Volume_OSD.md`) are retained items in it, not new surfaces or
QML polling. Cursor Halo is deliberately **outside** the scene: `QuickCursorController` supplies one native `QCursor`,
so pointer motion cannot dirty wallpaper or Visualizer pixels. No network, provider, business or settings authority is
reimplemented in QML.

A new transition is registered in the transition catalog and resolved lazily by
`rendering/quick/transitions/implementation_registry.py` through the existing Quick render host. Its GPU objects stay
private and dormant while off; no shared-controller copies of its shaders and no parallel compositor. Slide modifiers
belong to the Slide owner.

## 9. Readiness / first frame

A runtime window must not be visibly exposed until it can show intentional current-generation content.

Preserve:

- no white/default flash;
- no black placeholder;
- no stale image/texture pop;
- no visualizer/shell flash;
- coordinated multi-display reveal that is never held by a stalled or failed sibling, and never opens a display before
  its own first wallpaper (Contracts § Startup composition).

Separate:

```text
presentation_ready
reactive_source_ready
```

Do not make real audio/source freshness a universal prerequisite for an intentional idle scene.

Readiness depends only on resources required by the resolved presentation policy; a frameless mode does
not wait for card resources it does not own.

## 10. Lifecycle

Topology, Settings/recreate, Edit, and shutdown remain generation-owned.

Old generation retires before replacement gains authority.

Successful Visualizer retirement joins its sole logical runtime, releases its engine lease and detaches presentation
routes before dropping Quick-runtime references. A failed join retains ownership and blocks display retirement. A
display unit drops its runtime/presenter edges only at the real `retirement_completed` boundary, retaining scalar
identity for diagnostics. This breaks signal-callback cycles even for a startup-frozen Python generation; neither forced
collection nor a longer destruction-barrier deadline is a release authority.

Quick scene/render resources are destroyed on the legal render/context owner for the selected
native item's contract.

Do not copy QRhiWidget-specific context assumptions into Quick.

Generation `0` remains valid.

### Display power

**Authority.** `core.display_power.DisplayPowerAuthority`, owned by the application kernel (`Application_Kernel.md`; its
start → its end), is the only display-power listener. Windows: `core.windows.display_power_notifier` registers one
message-only window for `GUID_CONSOLE_DISPLAY_STATE` and receives `WM_POWERBROADCAST` / `PBT_POWERSETTINGCHANGE` through
the GUI thread's ordinary pump (0 off, 1 on, 2 dimmed = on; Windows also sends the current state at registration).
Linux: GNOME Mutter `PowerSaveMode` over a blocking D-Bus `PropertiesChanged` listener on a ThreadManager lane, else the
explicit inert backend (always on, one `[PLATFORM]` line). `deliver()` records the latest state and queues one dispatch:
every state before that dispatch collapses into it, and one that ends where the authority already is emits nothing (no
rebuild loop on an off→on→off burst). Each emitted edge carries a new `generation`; the application kernel
(`apply_display_power`) drops older ones. No timer, polling or environment flag.

**Off pauses** (engine `_on_display_power_changed` → the pause owner → `DisplaysPause.apply_pause_state`):

- rotation: the engine's rotation timer stops;
- transitions: each live `QuickDisplayRuntime.set_display_power(False)` snaps an in-flight run to its authored
  destination once (`cancel_current`) and suspends `QuickFramePacer` demand (`power_suspended`, independent of the
  visibility pause, so neither can restart the other's frames); a run admitted while off finishes on its own deadline
  timer without frames;
- Visualizer: `QuickDisplayVisualizerOwner.set_display_power(False)` ends the session, as a pause does
  (`widgets/spotify_visualizer/visualizer_park.py`; `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md` decision 2). On
  the engine worker its stop is sent and the helper exits once no lease is left; in process the logical runtime parks
  (its thread blocks on an event with no timeout; the call returns once no step is in flight), the engine reference is
  released and its session ended. The card is presented once more at content fade 0 and no frame is held. The park
  request lives on the `VisualizerRuntimeController`, so a runtime started while off (activation, restart) starts
  parked;
- Clock: `GlobalClockTicker` stops, so no 1 Hz frame of the whole scene (heavy Visualizer included) is rendered;
- hidden work, the same as under a pause (`PauseState.work_held`): every provider on the widget hosts'
  suspension edge (`QuickSceneController.set_ordinary_widgets_held`), the RSS wallpaper refresh and Media's 30 s
  reconcile. Each catches up once when neither the dark nor a pause holds it, if something fell due.

**Keeps running:** windows stay shown and bound (wake input must reach them; hiding would expose the desktop and churn
the scene graph); topology stays with `engine/monitor_watch.py`; Media's native events keep arriving, and a content
change still renders one frame; pixel shift (one shift per configured minute) and the `--usage` sampler continue.
Measured cost while off: ~4% of a core median, GPU ~0-1%, ~0.6 swaps/s, 0 publishes/s (before the listener existed:
~142% of a core, ~10% GPU, 51 swaps/s all night).

**Other pause reasons** (Settings open, the user's pause, covered fullscreen, auto-pause) compose with display power in
one owner, `engine/pause_owner.py`, so clearing one never unparks another; the display-power boolean is not an authority
for any of them (design: `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`). A parked Visualizer has no tick,
capture or GPU work; a disabled feature is fully retired instead.

**On resumes:** the Visualizer opens a fresh session, hidden until it publishes a presentable frame and then faded in
(`_renew_session`); under a pause it shows one frame and parks again. A renewal that fails or is slow falls back in
process for that activation and is never counted against the worker. In process, and after a Settings session's park
(the only warm one: its session is kept), the engine reference and capture return, `arm_reentry_fresh_frame_fence` keeps
a retained pre-off audio frame from being the first reactive result, `rebase_logical_clocks_after_park` resets every
logical last-step clock (tick state plus each mode state's `rebase_clock()`) so the first resumed step integrates no
parked gap while all simulation state stays warm, and the runtime resumes on a fresh deadline sequence (the parked
interval is not counted as skipped deadlines). The clock ticks at once, then every second; rotation restarts from a full
interval (a fresh hold, never a catch-up). Pure wall-time functions (Auto Rotate pose, shader time) simply read the
current time.

**Interactions.** A generation built while off (topology rebuild, a Settings rebuild) inherits the state: new units
suspend their pacer, the Visualizer owner parks before `start`, and `engine.start()` leaves rotation waiting. The
Settings exit's renewal does the same for the owners it admits into the kept generation: a renewed Visualizer owner
inherits the power park and stays parked until power on (`tests/test_settings_exit_renewal.py`). Exit while off retires
normally (`stop()` releases a parked loop). Dashboard (windowed) and the secure-desktop run use the same engine path.

**Limit.** Windows exposes the console (session) display state, not per-monitor power. A monitor switched off at its own
button over DisplayPort usually leaves the topology and already pauses through binding loss; an HDMI panel switched off
at its button that stays enumerated is not observable and keeps running. Evidence and the injection probe:
`tools/visualizer_live_check.py --display-off AT:FOR`
(`.artifacts/evidence/display/display_power/20261105_display_power/`); tests `tests/test_display_power.py`,
`tests/test_linux_display_power.py`.

**Hardware finding (6 Nov 2026).** With both screens switched off at their own buttons, no console display-off event
appeared on the operator's machine: the DisplayPort panel left the topology and was handled, the HDMI TV stayed
enumerated and rendered on (32-37% of a core for ~2 h). The TV rejects DDC/CI power queries even while on, so there is
no signal to read; an overnight check lets Windows' screen timeout turn the displays off. Operator decision: no Screens
Off command (it would put the burden on the user).

## 11. Transition model

Transition request/run semantics are display-local, immutable, monotonic, and exactly-once for
completion/cancellation.

Canonical transition implementations resolve lazily and render through the display's inline Quick
custom-render owner. Existing authored shader/math is preserved where valid.

Do not individually retune transitions to hide physical frame holes.

## 12. Evidence bar

Physical presentation is judged primarily by:

- p95/p99/max physical gaps;
- severe-gap counts;
- continuity;
- load resilience;
- correct per-display refresh behaviour.

Internal render callbacks are not physical-display proof.

The accepted one-surface result selects the architecture. Later evidence is for implementation quality, not for
re-litigating Quick versus the old presenter on every step.
