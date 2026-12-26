# Visualizer Studio

Current owner reference for the reusable in-process authoring Studio (`ui/studio/`). It records what is true in
source now; open acceptance work (mock parity, hardware window checks, further adapters) lives only in
`Docs/Tasks/Waveform.md` 7.1. The viewport decision is recorded below ("Studio viewport decision"); the operator's
interface concept was `Docs/Audits/SRPSS_Waveform_Studio_Design_Pack_2026-11-03.zip` (not in the repository today).

### Studio viewport decision (5 Nov 2026, moved here from the Waveform Studio and Reactivity Audit, deleted 11 Dec)

**Superseded:** the Studio draws through the native route now (`ui/studio/native_viewport.py`, section 2's table); the
Python render node chosen here is gone. The reasons against the production item still hold.

Chosen then: **(a) a Studio-owned inline `QSGRenderNode`** (`ui/studio/viewport.py`) whose render-thread renderer is
the mode adapter's; for Waveform that renderer wraps the production `QuickWaveformRibbonRenderer` (its own
`WaveformScene`) and is fed a `WaveformRibbonFrame` built exactly as `capture_waveform_ribbon` builds it, from the
Studio's own `WaveformRibbonFrameRuntime`/`WaveformDynamics`. This supersedes the "offscreen target + present as
texture / readback" first slice.

- **Why not (b) the production `VisualizerRenderItem`:** it is bound to a `VisualizerSnapshotBridge`, runtime
  identities, `ResolvedVisualizerPresentation` card shell/clip SDF and mode registry resolution. A Studio bridge
  would have to forge runtime identities and presentation for a non-runtime surface; the render node, mode
  renderer and `WaveformScene` are the parts that carry visual truth, and (a) reuses exactly those.
- **Why not `QQuickFramebufferObject`:** an extra FBO + texture node and a copy per frame; the production scene
  already renders into its own scene target and composites through the item quad, so it can draw inline.
- **No readback, no rebuild per edit:** pixels go straight to the window framebuffer. The GUI thread evaluates at most
  once per Quick frame (`afterAnimating`), only when an edit, scrub or playback moved; a live drag re-publishes the
  current instant (dt = 0) and the gesture end replays exactly (while playing it plays on). Renderer resources live
  across edits; GL is released on `sceneGraphInvalidated` / node release with the scene-graph context current.
- **Measured** (`tools/waveform_studio_capture.py`, hidden `QQuickRenderControl`, 1600×900, Preset 3, Peak fixture,
  system load not controlled, glFinish per frame, playing): whole Studio frame p50 17.0 ms / p90 19.9 ms (QML shell +
  production scene + one logical step); one logical evaluation step p50 2.9 ms / p90 6.5 ms. Relative only: GPU timer
  queries and a no-scene control are still open. A backward scrub replays from the fixture start (≈1.3 ms per logical
  step; a full 10 s synthetic fixture ≈0.9 s); forward scrubs are incremental. The threaded visible window was not
  measured (no visible windows in probes).

**Settings lifecycle (6 Dec source reconciliation):** the Dashboard now uses the engine-owned asynchronous Settings
session; other profiles retain their existing route until promoted. The full target is in
`Docs/Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md`; remaining nested-Studio and profile checks are
owned by `Current_Plan.md` L5. References below to `QDialog.exec()` describe the legacy route, not a requirement to
reintroduce it on the Dashboard. `WindowPresence` and the session must preserve **Settings-concealed-while-Studio-open**
experience, not display two editor windows simultaneously. Settings remains visible until the Studio is revealed (the
content-ready reveal, section 4 Lifecycle: its preview has drawn, at most 1.5 s after its first frame), then is fully
concealed/non-interactive for the entire Studio lifetime; mode-to-mode Studio changes must not briefly reveal it. On
exit restore the SAME Settings QWidget with page, scroll, preset and undo unchanged, using the existing one-transition
under-Studio non-activating reveal, layered HWND repaint/exposure and foreground activation only after Studio
destruction. Never replace concealment with ordinary OS minimization, a taskbar button or a second Settings window.
Adapt the `exec()`-dependent modal/WindowPresence lifecycle to asynchronous Settings, keeping existing resource fences
and the one logical Visualizer. **Automated real Qt GUI tests** must verify visibility, focus/Z-order, HWND identity,
first present, each exit/failure path, lack of double flicker and absence of a frozen-but-clickable Settings window; no
routine operator check. Preserve the operator's Studio previews, undo and editable presets; secure/ unknown desktop
Settings keeps its current admission/exit route and cannot acquire an additional unproved live Studio window. All
existing Studio focus, stop, frame and error tests continue to bind until replaced by stronger shared-controller proofs.

## 1. What it is

A Studio is a top-level Qt Quick window (`ui/studio/qml/StudioShell.qml`) opened from a Visualizer mode's preset row in
Settings (Open Studio, on every preset slot). It shows a live preview drawn by the mode's **production** renderer from
the mode's **production** logical owner, plus an inspector that edits the mode's canonical settings and saves them
through Settings' own Custom save path. It is the only sanctioned Qt Quick window opened from Settings; Settings itself
stays Qt Widgets.

The framework is mode-neutral: nothing outside an adapter module names a mode's geometry or sources. A mode joins by
registering an adapter; every other piece (shell, session, transport, viewport host, Settings link, theme) is shared
and must not be copied per mode.

## 2. Module ownership### Studio admission for the six approved primitive integrations (23 Nov 2026)

When the already-native Extruded Bubble, Waveform Ribbon and Neon Lake receive
the **six optional** integrations documented in Current Plan's N4/N6 art box,
the new features **must appear inside their existing registered Studios** as
real production controls. This is not deferred UI polish. A feature is not
finished with just shader flags, a screenshot or a saved demonstration preset.

Every integration has one canonical typed mode-settings owner and proper
Studio adapter bindings/instruments. The Studio must expose enable/availability,
useful independent visual controls (geometry, distribution, material, light,
colour, depth and quality as relevant), as well as **distinct controllable
musical-response mappings** for the particular effects (quiet-to-peak
influence, timing and motion/emission/intensity where physically meaningful).
Group controls discoverably; resolve any unavailable Vulkan-only feature
through the normal capability rules instead of silently dropping a control
or disabling the whole legacy mode. Preview, response curves, live recorded
music, undo/redo, Save/Cancel, Custom, Save To Preset and restart follow
the same values through one production renderer/logical owner.
Synthetic engine-owned fixture/control traces prove binding and dynamic
response. Avoid fixed visualizer-specific DSP assumptions, invented clocks
and UI-only defaults.

**Presets are not tests (operator, 23 Nov):** the eventual six new
demonstration presets are mutable artistic examples. No test may open,
read, snapshot, count, hash, compare, pin or depend on the contents,
schema, filename/slot or pixels of ANY real curated/operator preset,
including the new six. Tests requiring save-as or schema cases must
write their own synthetic ephemeral preset-shaped files and drive the
real production Studio code through them. Real presets can be changed
without changing tests. Any WebPs of real looks are optional human
inspection records, not automated image goldens.

**Ordering:** native port of the original host mode, N5.8 native
Studio preview/capture path and NF must be accepted **before** these
six integrations enter product work. Building/proving independent
high-potential GPU primitives on the parallel track does not block NF.



| Module | Owns |
| --- | --- |
| `ui/studio/registry.py` | `mode_id -> "module:Factory"` registrations; `has_studio`, `studio_modes`, `create_adapter`. Adapters import lazily, so an unopened Studio loads no mode code. The registry is the membership authority: docs and tests say "every registered Studio adapter", never a count. |
| `ui/studio/adapter.py` | The adapter contract: `StudioModeAdapter`, `StudioEvaluator` protocol, `StudioCapabilities`, `StudioFixture` (kinds `REFERENCE`, `SYNTHETIC`, `RECORDED`), `StudioFraming` + `fill_extent`, `StudioNavigation` / `NavAxis`, `StudioPreview`. |
| `ui/studio/technical.py` | A mode's technical (audio-analysis) controls as Studio properties with Settings' own keys, ranges, choices, labels and coercion; adapters call it instead of copying them. |
| `ui/studio/schema.py` | Typed, mode-supplied property schema: instruments (`SCALAR`, `COUNT`, `SWITCH`, `CHOICE`, `RANGE`, `COLOUR`, `GRADIENT`, `SHAPE` with its `ShapeSpec`), workspaces/columns, scene objects, response tuner, starting-point presets, lifecycle timelines and rendered cards. `admit` is the mode's canonical validator; the framework stores no defaults. Also the one spec-to-Studio translator, `spec_properties` (§3 "Spec controls"), with its rule helpers (`control_condition`: a registry control's `when` as Studio terms; `control_available`, `control_label`, `control_tooltip`, `slider_decimals`, `choice_entries`, `control_bucket`) and `place_groups`. |
| `ui/studio/pages.py` | The one table a mode writes for its tabs, panels, groups and row order (`Page`, `Panel`, `Group`, read by `Layout`). |
| `ui/studio/session.py` | `StudioEditSession`: hydrate from the canonical store, preview vs committed values, one commit per gesture, undo/redo/dirty. The store answers each commit with its canonical post-save snapshot. No Qt, no mode knowledge. |
| `ui/studio/editor_controller.py` | `EditorController`: the life of one Studio window whatever it edits (single active instance, open → present → reveal → retire). Shared with the Theme Studio; a subclass builds the session and bridge and stops its own work. |
| `ui/studio/editor_bridge.py` | `EditorBridge`: what every shell talks to (history, coalesced previews, tabs, notices, a Studio's own questions, theme, window chrome) and `StudioValueMap` (`QQmlPropertyMap`): each property id notifies on its own, so a changed value re-evaluates only the bindings that read it. A subclass's `Property` never names an inherited signal as its `notify` (PySide crashes when QML connects); it relays into one of its own. |
| `ui/studio/controller.py` | `StudioController(EditorController)` and `StudioBridge(EditorBridge)`: the Visualizer's session, preview, clips and transport; the bridge is the only object QML sees. Bridge slots are plain methods (no `result=`), per the QML signal → result-slot crash rule. |
| `ui/studio/native_viewport.py` | `NativeStudioViewport`, the Studio's one viewport: each Studio frame is wrapped as the render snapshot the saver's scene hands its route and drawn by the native core through a `StudioVisualizerRoute` (the saver's `NativeVisualizerRoute`; every Studio frame is shown as one instant, a first frame before the framebuffer is shown at once, a reflecting mode's wallpaper is introduced settled). Under the viewport it paints `SCENE_BACKING`, the opaque backing snapshots also use, so nothing the chrome paints under the slot composites into a mode's transparent background or translucent edges. Snapshots (tiles, rendered cards, Copy Frame) are drawn by a second route in the process's hidden native host (`NativeFrameCapture`), at most one per frame and only on request. The viewport needs a window the core hosts; a degraded display opens no Studio. |
| `ui/studio/transport.py` | Play/pause/scrub/loop on the Studio's own time. No timer: it advances on the surface's `afterAnimating` frame start and requests another frame only while playing. |
| `ui/studio/surface.py` | `EditorShellHost`, `EditorWindowSurface` and `HiddenEditorSurface` carry any Studio's QML shell; `StudioShellHost` (QML engine, shell root and viewport in one `QQuickWindow`), `StudioWindowSurface` (visible window) and `HiddenStudioSurface` (the same shell in the native core's hidden host, used by tests and the capture tools) are the Visualizer's. Same shell, same signals (`frameStarted`, `presented`, `revealed`, `closeRequested`, `lost`, `failed`); the visible window is shown cloaked and revealed on request (section 4, Content-ready reveal). |
| `ui/studio/qml/` | `EditorShell.qml` (palette, title bar, window edges, tooltip, helpers) and the shared controls beside it; `StudioShell.qml` is the Visualizer's content inside it. |
| `ui/studio/settings_entry.py` | How any Studio opens from a Settings page and comes back to it: presence, anchor, Window Motion, theme following, the end of the session and "Studio Unavailable". |
| `ui/studio/settings_link.py` | `open_mode_studio` and `VisualizerSettingsStore`, the canonical store over the Visualizers tab (see §4), including Save To <Preset>. |
| `core/settings/visualizer_preset_file.py` | Shape-preserving edits of an authored preset file (section merge, in-place patching, source-like formatting, `save_changes_to_preset`), shared by the preset repair tool and the Studio's Save To <Preset>. |
| `ui/studio/presence.py` | `WindowPresence`: conceal/reveal the *same* Settings dialog without ending its `QDialog.exec()` loop (native `SW_HIDE` on Windows; zero opacity plus off-screen move elsewhere). |
| `ui/studio/framed.py` | Shared pieces for 3D (and card-presented) adapters: production presentation resolver and uniform aperture scale, `card_framings` / `live_card_framings`, `camera_navigation` over the shared framed camera, `orbit_navigation` for a free-orbit mode (the descriptor's `view_orbit_settings` only). |
| `ui/studio/engine_answers.py` | The Spectrum family's recorded engine answers (Spectrum, Extruded Spectrum, Neon Lake, DevCurve, Oscilloscope), mode-neutral (`EngineAnswerMode(mode_id, conditional_reads)`): synthetic audio (with the analysis spectrum and onsets a recording carries), the out-of-process `extract`, recorded inputs, the per-mode answer cache, `start_clip_load` and `EngineAnswerEvaluator` (the production step in process on `ExactReplay`). |
| `ui/studio/clip_loop.py` | Seamless Studio clips: the loop period a compact clip names, `Anchor` (the transport's unrolled time -> the history an evaluator replays; a rewind re-anchors to the pass the instant is in), `Cycles` (the endless tick sequence of a looped input: later passes shifted whole periods, onset serials kept increasing), the per-family tick shifts and `primed` (an analysis worker replays the loop's last 2 s before the clip). See §3 "Studio clips". |
| `ui/studio/exact_replay.py` | `ExactReplay`, the shared exact-history mechanism of the replaying evaluators (the engine-answer modes, Waveform, Bubble, Sphere and Extruded Bubble): checkpoints per values signature, rewinds, the frame budget (`converging`) and the live-gesture path. An evaluator supplies only its step, its state capture and its restyle. The engine-owned / mode-owned split follows from the production source projection (`source_config_applier`). |
| `ui/studio/brush.py` | The shared heightfield brush instrument: `BrushTarget` (the record's key, `pick` and `footprint` through the mode's production camera, from `adapter.brush_target()` when `capabilities().brush`) and `StudioBrush` (tool settings, held pointer points, the stroke; flushed at frame start). Strokes are painted by `rendering/gl_programs/heightfield_brush.py`. |
| `ui/studio/shape.py` | The shared shape instrument, mode-neutral: `ShapeInstrument` (the display model of one `SHAPE` row: stored nodes and lanes, the curve sampled by `utils.curve_nodes.interpolate_nodes`, the mode's `ShapeSpec.profile`) and `StudioShapes` (the one live gesture: press, the held pointer applied once per frame, release). See §3 "Shape instrument". |
| `ui/studio/spectrum_shape.py` | The Spectrum family's shape by key prefix (`ShapeKeys`): admission of each stored value, the structural edits (add / remove node, lane swap), the family's `ShapeSpec` (`shape_properties`) and its preview (`profile`, the engine's own bar shaping). |
| `ui/studio/theme.py`, `colour.py` | Chrome tokens derived from the active Settings theme with enforced contrast; display ↔ linear colour conversion for instruments. Scene colours never pass through the theme. |
| `ui/studio/chrome.py` | The painted chrome items (`StudioFrame`, `StudioWindowEdge`, QML module `SRPSS.StudioChrome`), painting with Settings' own owners (below). |

### Chrome and theme

The Studio's chrome follows the Settings theme (the Theme Studio's is fixed:
[why](../Architecture/Settings_Theme_Architecture.md#theme-studio)); the scene never does: the viewport clears the
scene's region to one fixed backing (`viewport.SCENE_BACKING`) before the mode draws, so a transparent background or a
translucent rim composites onto it, never onto the themed surface under it
(`tests/test_studio_scene_theme_independence.py` renders every registered Studio under the darkest and the lightest
shipped theme and compares the scene pixels). The chrome reuses Settings' owners rather than restating them:

- **Window.** `StudioWindowSurface` is a frameless top-level (`Qt.FramelessWindowHint`). The shell draws Settings'
  custom title bar in QML (`studioTitleBar`: "SRPSS STUDIO", minimise, maximise/restore, close, on the theme's
  `window.titlebar.*` roles); the Studio header (mode picker, preset, undo/redo, help, Save Preset As…, Close) sits
  directly under it, as Settings keeps its title bar free of controls. A title-bar drag is the system move
  (`QWindow.startSystemMove`: Windows snap and Aero snap), double-click maximises to the work area (manual, as
  Settings), a drag from maximised restores under the pointer, the window sides and corners resize through
  `startSystemResize`, and Esc / Alt+F4 / the title bar's × close through the same close path as before.
- **Rounded edge.** `StudioWindowEdge` paints `ui/settings_window_edge.py:paint_forged_window_edge`, the function
  Settings' edge overlay calls: the same radius and outer border (`chrome.outer_border`), see-through outside the
  border, square when maximised. There is one edge, not one per window. The shell's full-window fills (window
  surface, title bar) are rounded to `windowFillRadius` (7) so nothing the scene paints reaches the corner
  (`Docs/Architecture/Settings_Theme_Architecture.md`, "See-through corners").
- **Material.** Normal (`backdrop.mode` off) is opaque with no native material call. Every enabled Settings
  material uses the shared `native_backdrop_request()` (untinted Accent state 3) on the existing window.
  `SettingsThemeSpec.window_surface()` combines the calibrated material tint and semantic shell once in Qt;
  Glass has no material tint. The title bar, panels, headers, tabs, tools, inputs and instrument wells use semantic
  surfaces. A panel starts from its own projected alpha and the Studio floor; its already-painted window parent's
  alpha is not folded into it again. Runtime inks are minimally mixed toward a readable pole, preserving hue,
  against their actual panel/header/raised/input/well stacks and opaque checked fills. Accent/focus do not raise the
  whole panel's density; only an unavoidable body-ink bound may require additional child density. Toggle glyph ink
  is checked on its accent fill; checked-button text is checked on the separate selected fill. Trace inks are checked
  on the composed instrument well. All of this runs at the existing style projection edge. Scene preview overlays
  may retain a cheap opaque backing. The viewport and authored scene colours stay separate. Alpha is reserved before
  native creation; Normal still paints opaque. The existing Settings-theme subscription updates QML tokens and the
  native request on that same window. Enabled-material changes require only Qt tint/surface updates; Off removes
  native blur once. No panel creates a blur/capture owner. This transparency contract does not establish native
  rounded-corner clipping.
- **Cards and sections.** Main panels, the response dock, the tab strip and the viewport frame are `StudioFrame`s:
  Settings' hard outside-only cast (`ui/widgets/control_shadow.py:cast_shadow_path`, the `panel.group` shadow role at
  half its offset, `SHADOW_SCALE`), the surface, and the border stroked once along one continuous path
  (`ui/widgets/continuous_border.py:rounded_border_path`), 1.5 px. Smaller cards (group headers, schematic and trace
  cards, starting-point tiles, toolbar backings) are Quick rectangles whose border is one ring, also 1.5 px. A painted
  frame repaints only when its size or a colour changes: nothing per frame, no frame requests. A frame always paints
  under its content by `z`: the response dock's frame sits beside the dock (the dock clips, the cast does not), both
  reparented into the panel area, where sibling order is not declaration order. Without its `z` the frame landed over
  the editor and its fill ghosted every row into an empty-looking panel (operator, 7 Nov;
  `tests/test_waveform_studio_editors.py`, pixel contrast with a negative control). Every main panel (the objects
  list, the response dock, the dashboard panels) wears the same faint accent rim, a 1 px ring just outside its border
  (`PanelRim`, above its frame's cast). A panel that clips its content gets the rim beside it, as it gets its frame:
  inside the clip only the rim's corner arcs survived, bright corners on straight dark edges (operator, 7 Dec;
  `tests/test_studio_chrome.py`, the rim lit along every edge with a negative control).
- **Scrolling and single groups (16 Dec).** A panel with more below shows its scroll bar all the time, in the panel's
  margin (`inspectorScrollBar`, and the Response Editor's target list): without it, rows under the edge looked missing.
  The horizontal bar is off in every scroll view of the Studio: it never had anything to scroll and was never seen, but
  it took the clicks of the lowest 10 px (23 Dec; `tests/test_studio_switch_rows_click.py`).
  A panel whose only group repeats the panel's title shows no group header (`InspectorGroup.bare`).
- **A panel of a feature that is off (23 Dec)** ends under its switch, or under the line that says what it waits for: at
  most one row shows and the rest wait (`dashboardPanel.idle`). Its place and width come from the page's weights alone,
  so flipping a switch moves no panel; when the feature comes on the panel grows to the others' height where it stands,
  in 180 ms. A mode declares nothing for it.
- **Two columns of rows (23 Dec).** A panel wide enough for its rows in two columns shows them so (`groupRows`), read
  down the first and then the second; the Tab order is the same either way. Wide enough: 280 px a column, 340 with a
  colour and its opacity, 390 with a quiet and a loud end, so that no row loses its one line. Where the second column
  starts comes from the table (`pages.second_column`): nearest the middle, but never between a row and the one it works
  under, a switch and the row below it, or neighbours named alike, as far as a split can. Hidden rows count, so a
  switch moves no row to the other column. A list that would scroll beside short ones takes `pages.LONG_LIST` of the
  width (Spectrum's Render, Dev Curve's Audio Analysis). Tests: `tests/test_studio_control_alignment.py`.
- **Instrument wells.** Signal-trace cards, the response-curve box and the transport bar (with its time readout) sit
  on the `well` role derived from the theme's input surface in both palette polarities. Their inks
  (`wellText`, `wellDim`, `wellTrace1..3`) are the panel's
  text and trace colours checked on the well (`ui/studio/theme.py`).
- **Viewport corners.** The viewport frame reaches 2 px past its column so the slot keeps its exact place and size
  (the scene's pixels are unchanged) while every slot corner lies inside the frame's rounded outline; the frame's
  border is drawn over the scene (`viewportFrameBorder`), covering the slot's square corners. The viewport, its
  scissor and the saver's clip path are untouched.
- **Tooltips.** Every `C.ToolTip` in the shell is Qt's one shared tooltip, styled once per Studio
  (`styleSharedToolTip`): the theme's raised surface made opaque, its outline and text, wrapped to at most
  `tipMaxWidth` (420 px, never wider than the window less the popup's 12 px margins, which keep it inside). The
  instance belongs to the QML engine and outlives a Studio, so each shell restyles it with its own theme. No per-row
  tooltip styling (`tests/test_studio_tooltip.py`).
| `ui/studio/<mode>_adapter.py`, `<mode>_recorded_inputs.py` | One adapter per registered mode plus its recorded-clip extractor. |

## 3. Adapter contract

An adapter supplies `schema()`, `scene_objects(values)`, and `create_evaluator()`; everything else
is optional and defaults to "not offered":

The viewport's Rotate control advances content clockwise by one quarter-turn in every mode whose production
presentation policy admits it (all current modes except Sphere). This is per-open Studio preview state, initially
zero; it does not change camera/art values, preset saves or desktop CUSTOM orientation. The viewport carries the
selected turn explicitly through the production presentation resolver and `QuickVisualizerRenderFrame`.
Production shader/Scene3D orientation owns rendering, including the swapped logical extent at odd turns; the physical
viewport remains unchanged. Handle and terrain-brush layers use the same logical basis with a matching quarter-turn
item transform, so pointer input maps back into the authored scene. Copy Frame captures the selected orientation;
inspector tiles retain their authored orientation. Missing render-frame members are contract errors, never implicit
runtime substitutions. No Studio view-state persistence owner exists; reopening starts a fresh preview view.
Changing orientation re-enters bounded preparation on the existing live/snapshot renderer before its first turned
draw. Handle labels stay upright while gizmo axes and hit mapping turn; view controls move below input controls
when both toolbar groups cannot fit side by side.

**Handles on the scene.** `scene_handles()` supplies them in one workspace (`handle_workspace`, the first when empty).
Besides the axis and crosshair gizmos, a handle may be an object dragged itself (`axis` "free", Neon Lake's Sun / Moon):
it is grabbed anywhere on the object, shows its ring only while pointed at or held, and `place_handle()` says which
values put the object under the pointer, always from the values the drag began with, so a drag out and back ends where
it started. One whose object is out of view waits at the frame's edge, clear of the toolbars, and fetches the object to
the pointer. The frame projects every handle again at each step, so the handles are made by name and only their numbers
change, and the list of names holds still during a drag: one dragged out of sight stays in hand (17 Dec: they were
remade per frame, and every mode's handle let go after the first step; `tests/test_waveform_studio_editors.py`,
`tests/test_studio_body_drag.py`). Esc, Ctrl+Z and a pointer taken away (another window, the brush) take the drag back,
and the held pointer moves nothing more until it presses again. The sliders do the same on Esc
(`tests/test_studio_drag_coalescing.py`).

**A preview is a stream of its own (R-301).** What the native core solves from a stream's geometry arena (Extruded
Bubble's free microbubble, marine snow and particle drift) needs one in every preview too. The viewport and each capture
(`native_capture._Frames`) own a `PreviewDriftStream`: their frames carry its namespace, so a tile or a copied frame
never takes the live preview's arena or history, and a replay starts the stream over.

- **Spec controls: one translator (12 Dec).** Every adapter's `build_schema` turns the mode's Settings body controls
  (`ModeSettings.body_controls`) into rows through `ui/studio/schema.spec_properties`; no adapter loops over them. The
  adapter calls it through its page table (`pages.Layout.rows`: places, order and the fallback page, below) and passes
  its icons and what is its own: `own` (rows it builds itself: the view pose, visual editors, Waveform's camera
  position), `owners` (the Custom row editing a bucketless control when its name differs; by default the row of its
  name, colour/color alike), `conditions` (Settings' hand-written `when` / `when_any` terms, added to the registry's),
  `overrides` (fields of a control's whole-value row: Sphere's Finish Preset label, Spectrum's Render Mode words,
  Waveform's choice notes and its Count instrument) and `expand` (the rows of a control type the mode owns: Extruded
  Bubble's paths, camera position and blend triangle, Neon Lake's camera position). Then come its extra rows (Custom
  records, inspectors, the technical analysis, shared families). The rules, one for every Studio:
  - *Nothing vanishes.* A control with no Settings owner (no bucket, no Custom row, not placed, not the mode's own) or
    of a type no row builds raises when the schema is built. A control the page table does not name lands after the last
    named control of its Settings bucket, or on the fallback page under the bucket's title when the table names none of
    them. A control whose availability flag is off remains in its usual position, dimmed and disabled with the spec's
    availability reason as its tooltip. `StudioProperty.enabled` carries this state through the bridge; all instruments
    share the same row treatment. Disabled instruments cannot take pointer, wheel, keyboard, exact-entry or reset edits;
    the session also rejects their paths for direct and compound edits, including dependent changes. Existing visibility
    conditions and other disabled states still apply. A disabled row's hover remains available to explain the reason
    without offering an edit.
  - *Label*: Settings' row label (colon dropped), else a checkbox's own words, else the key's words in Title Case.
    A label longer than the 118 px label column wraps onto a second line there (the row grows to it) and is
    never elided while two lines hold it (12 Dec: Microbubble Reactivity was cut).
  - *Page, group and order (21 Dec, operator: "do a UX pass for where each control is placed and how it is shown",
    "Plenty of room for more control sections in the bar as well, applies to all studios").* A mode writes one table,
    `LAYOUT` in its adapter: pages (tabs), each with up to four panels, each a titled list of controls or a stack of
    such groups; tabs, panels, icons and row order all come from it. A panel shows most of its rows without scrolling;
    one that holds a node curve is `pages.CURVE` times as wide as a list of rows, so the curve has length to drag along;
    more pages rather than longer lists (the bar holds eight at full width and narrows its tabs, without their icons
    under 132 px, when the window cannot). A group opens with its switch or first decision, then what is tuned most,
    then the fine points. A feature's rows show while its switch is on (`when` in the registry); with it off its trace,
    card and life bar go too, and the switch stands above them. A group none of whose rows shows says what it waits for
    ("Works while Kelp Habitat is on.", `schema.group_waiting`). The live view's rows are the same in every 3D mode
    (`framed.view_rows`: Orbit Turn and Tilt in degrees, then Zoom and Pan where the camera has them). Every Studio
    keeps every control in the move: `tests/test_studio_pages.py`.
  - *Tooltip*: the control's own; a checkbox without one shows its own words unless they already are the label.
  - *Slider and range*: the value box says what the control's own `text` says (`schema.slider_display`): a percent
    (stored 0..1) as `70%`, a display multiplier applied (Bubble's sizes, x1000), Settings' decimals, none for an
    integer. Shown and typed so; the stored value is untouched (21 Dec: tooltips quoted percents beside boxes that read
    `0.70`). A value box shows its row's unit (`5°`, `3.00 s`) where the longest value and the unit fit it
    (`StudioShell.unitFor`, 21 Dec); a typed value may carry it or not. The view's turn and tilt read in degrees there
    and in the preview's readout (`NavAxis.shown_scale`: a framed camera's own spans, a freeform mode's
    `view_orbit_degrees`). Range is a `RANGE`, Gradient four `SCALAR` endpoints, a colour with alpha an Opacity row
    right after its swatch: stored 0..255, shown and typed in percent like every other opacity (`schema.ALPHA_ROW`,
    `StudioProperty.shown_scale`).
  - *Range (12 Dec).* Every `RANGE` in every Studio is one two-handle range slider, Settings' `RangeSlider` UX: the left
    handle is the quiet endpoint, the right the loud one, and neither passes the other (Settings' `Range` admits `low <=
    high`, so the Studio can no longer preview a crossed pair that saving would sort). Wherever the two handles' hit
    areas overlap, the drag's direction picks the handle (left the low one, right the high one), so a drag is never
    stopped by the handle it did not mean. A press on a handle selects its end for the group's rendered Quiet / Peak
    card without an edit or an undo step, and an edit names its endpoint, so the card also follows the handle being
    edited. A drag is one gesture and one undo; Left / Right step the focused handle (Shift: a tenth of the span), Tab
    moves from the low handle to the high one; each end has its exact entry, which `revealProperty(id, endpoint)`
    focuses. The row is one line like a slider row (16 Dec); only in a column too narrow for that (the Response
    Editor's) has the label its own line, and the track the whole row. The tooltip ends with "Left handle: quiet music ·
    right handle: loud music." It replaced the Quiet | Peak selector, one slider with the other end as a ghost marker
    (now both handles show), whose per-row endpoint meanings no spec or adapter ever set (the fields are deleted);
    retired 12 Dec, operator: the two-handle slider is its successor. A range row edits only a spec `Range`, a genuine
    quiet-to-loud pair; no scalar, Choice or colour ever becomes a range (operator, 12 Dec: "Yeah Blanket is a dumb
    idea, it is where it matters and in studio that is generally quiet->loud").
  - *Choice*: shows Settings' labels (else the choices) and always names the stored values (an indexed choice's
    position), so the bridge refuses a value that is no choice.

  Before 12 Dec each adapter carried its own copy of the loop and they had drifted (Oscilloscope raised on an unplaced
  control, the others skipped it or defaulted its workspace; three label fallbacks, two tooltip rules, four decimals
  rules, three choice encodings). The translation kept every row; it changed exactly: Bubble's Collision Filter gains
  its checkbox words as tooltip; Neon Lake's Horizon Thickness shows one decimal (Settings' own, its stored step)
  instead of two; thirteen plain choice rows (Extruded Bubble 5, Sphere 3, Waveform 5) name stored values equal to
  their labels. Evidence: `.artifacts/evidence/studio/translator/` (`before/`, `after/`, `diff_report.md`, the
  dump and diff scripts); `tests/test_studio_spec_translator.py`.
- **Truthful evaluator.** `evaluate(time, values, exact=...)` returns an immutable frame from the mode's production
  logical owner (its own instance; never the desktop visualizer's runtime, history, engine or GL objects). Identical
  fixture, values and time give an identical frame; `exact=False` may approximate during a live gesture, and the gesture
  end replays exactly unless the preview plays (below). Fixtures feed the exact keyword inputs the production capture
  passes to the mode's frame runtime. This is a sandbox timeline on the same code, not a second model or clock.
- **Fixtures.** Held Quiet/Mid/Peak references, synthetic inputs and recorded clips. Recorded clips are analysed in a
  separate process (`python -m ui.studio.<mode>_recorded_inputs`, via `QProcess`; a frozen build runs its own executable
  with `--studio-clip-worker`) through the production offline replay, so the running app's live visualizer is never
  disturbed; the finished job is released after its signal returns, never inside it. A worker never outlives its job or
  the Studio process (`core/process/worker_lifetime.py`): on Windows each worker and everything it starts (a venv
  `python.exe` is a launcher that starts the real interpreter suspended) runs in its own kill-on-close Job Object held
  only by the Studio, so a cancel ends the whole tree and the OS ends it when the Studio exits or crashes; on Linux the
  worker arms `PR_SET_PDEATHSIG` (and exits if its parent is already gone); elsewhere a cancel still ends it but a
  parent crash does not. Every worker exits non-zero at once on a missing or unreadable clip. The worker's temporary
  folder (`worker_tag`) names the starting process, so a leak is traceable. Every Studio lists the shipped clips
  (`assets/production/studio_clips`) first, then a checkout's own recordings. The controller discovers that collection
  once per opened mode session. Transport bindings, pending-source labels, default selection and clip loads share it;
  loaded/error status remains live. New sessions and mode switches discover again; direct adapter discovery remains
  available to explicit callers outside the session bindings. Frozen builds retain the adapter's shipped-only policy. A
  stale selection absent from the current collection cannot replace the current source or cancel its analysis. **The GUI
  thread never parses a worker's output:** `ClipLoadJob._on_finished` hands the JSON read and the mode's `convert` to an
  IO task on the app-shared ThreadManager and the inputs come back through `run_on_ui_thread`, dropped if the job was
  cancelled meanwhile (an Extruded Bubble clip is about 12 ms of parse; a tool with no app-shared manager parses in
  place). **Analysed clips live in one bounded store per mode** (`engine_answers.remember/analysed`, newest
  `ANALYSED_LIMIT` kept, keyed by the clip and its analysis values); no adapter keeps its own cache. Each Audio Analysis
  edit is a new key (about 0.66 MB per Extruded Bubble entry), so an unbounded cache grew for the process.
  `tests/test_studio_clip_cache_and_parse.py`.
- **Studio clips are seamless loops (6 Nov).** The three shipped clips are not 12 s windows that restart: each is a loop
  (12.6-13.2 s, 0.86-1.01 MB, 2.74 MB in all) whose first frame follows its last as the recording's own next moment, and
  the Studio plays on through the wrap instead of restarting. There is no audio playback in the Studio: a clip is the
  capture stream and lanes the analysis and every mode's logic are fed, so "the sound jumps" was the analysis input and
  the preview's simulation state jumping at `t = 0`. Three parts, each owned once. *Loop points*
  (`tools/studio_clip_loop.py`, run by `tools/build_studio_clips.py`): the start and the period are searched inside a
  span the clip is for (period 12-16 s) for the pair whose lead-ins match best (onset-envelope correlation, level,
  log-spectrum, and, where the recording has a reliable groove, the beat grid's phase, 15 ms at most); a steady groove
  gives a whole number of beats (Human 12.80 s = 32 beats of 0.400 s, Growing Pains 12.63 s = 20 of 0.631 s). *Baked
  seam*: the last second is an equal-power crossfade (`cos`/`sin`, level-matched to the equal-power target so alike
  sources do not bump 3 dB) of the source just before the end into the source just before the start, so the loop's next
  sample is the source's own next sample; the capture stream is periodic and every frame's history (the first frames'
  too) is read from it; the lanes are mixed with the same weights and the discrete onsets follow the louder source. The
  loop (frames, period, crossfade, source times, what the bake measured) is in the clip's header and `clips.json`
  (`loop`). *Played on through the wrap* (`ui/studio/clip_loop.py`): the transport counts passes (`cycles`, `unrolled`);
  the controller hands a loop fixture (`StudioFixture.loop`) the unrolled time (`StudioTransport.evaluation_time`);
  every evaluator (Bubble, Sphere, Extruded Bubble, Waveform, the engine-answer modes) steps its production logic on
  over the clip's ticks again, shifted whole periods (`shifted` on each `RecordedInputs`: times, onset serials and, for
  recorded engine answers, the onset query's `after_serial` argument), so no state resets. A later pass's tick is built
  when it is first read: building the whole next pass at the wrap took 11 ms, over the frame budget, and every loop
  stood still for two frames (16 Dec; only the pictures across the wrap showed it, the state did not). A rewind to the
  start (an edit, a seek, new answers) re-anchors to the start of the pass the instant is in, so it replays what it
  always replayed, never every pass played; `ExactReplay` drops checkpoints older than two passes and returns the
  re-anchored time, so a budgeted replay converges across a wrap exactly as before. *Primed workers*: a worker replays
  the loop's last 2 s (`PREROLL_S`) before the clip and the record keeps those ticks before the clip's origin (`Cycles`
  plays them once, as the first pass's head), so the Studio's history at the clip's start is the production replay's and
  a running loop's, and the engine's lanes at the start are a running loop's, not a cold start (measured: without it the
  first second of Bubble's overall lane sat at 0.008-0.014 against 0.33-0.45 steady; with 1 s of lead-in the lanes equal
  the converged third pass of an unbroken run, 2 s is the margin, +0.4 s of worker time on ~3.3 s, about +12%). A native
  recording, or a clip cut short by `seconds`, is not a loop and behaves as before. Why not 30 s clips: the best seam a
  22-30 s loop offers gains at most 0.05 of onset correlation over a 12-16 s one on the same recordings (Human .87 ->
  .92, Growing Pains .66 -> .68; Rag Doll gets worse, .47 -> .34), while size and a re-analysis grow with the length.
  Measured (`tools/studio_clip_length_cost.py`, 6 Nov, other agents' load on the machine, one run each): a 30 s window
  is 1.99-2.42 MB against the loops' 0.86-1.01 MB, and a worker takes 1.9-2.2x as long (the loops' time includes the 2 s
  lead-in): Bubble 6.5-9.1 s -> 12.9-13.8 s, Extruded Bubble 3.7-4.2 -> 8.0-8.8 s, Waveform 6.0-6.4 -> 11.8-12.7 s,
  Sphere 2.6-2.8 -> 5.3-5.7 s, Spectrum 2.9-3.1 -> 5.9-6.1 s. Seam, measured
  (`.artifacts/evidence/studio/clip_loop/20261106_clip_loop/`): the loop's last 5 ms are the source's own to -37 / -46 /
  -57 dB (Human / Growing Pains / Rag Doll), the sample step across the join equals the source's own step, the crossfade
  holds the equal-power level within 0.23 dB, the 20 ms RMS changes 0.1-0.23 dB across the seam (the music's own 95th
  percentile is 4-8 dB), no spectral-flux burst follows it, and the beat grid steps -25 / -47 / -85 ms against the
  loops' own 95th percentile of 65 / 302 / 94 ms (Rag Doll has no steady beat; Growing Pains' triple hit wanders). The
  two sources the crossfade blends sit 0.6 ms (Growing Pains), 12 ms (Rag Doll) and 33 ms (Human, a weak groove) apart
  on the beat grid. The picture: at the wrap the frame-to-frame step of each mode's state (Growing Pains) is 0.06-1.8
  against ordinary 95th percentiles of 0.09-71, and the old restart at zero is 21-299 times larger for eight of the nine
  recorded-input modes (Bubble 29x, Sphere 73x, Extruded Bubble 299x, Waveform 48x, Spectrum 225x, Extruded Spectrum
  229x, DevCurve 21x, Neon Lake 167x). Oscilloscope's carried beam state (afterglow, ghosts, flare, drive, tone) settles
  inside the lead-in, so a restart no longer moves it (its jump was the trace, which the baked audio now keeps
  continuous); DevCurve's travelling highlights respawn when their own travel ends and are left out of the step.
  Evidence: `tools/studio_clip_loop_report.py` (audio seam), `tools/studio_clip_loop_wrap.py` (the picture at the wrap
  for all nine Studios with recorded inputs), `tests/test_studio_clip_loop.py`.
- **Recorded engine answers (engine-processed modes).** A mode whose step consumes the engine's *own processing* (the
  Spectrum family, Spectrum, Extruded Spectrum and Neon Lake: `consume_engine_bars` ticks the engine and reads its
  smoothed, shape-processed bars, all on the process clock; Neon Lake's capture also reads the transient bus's onsets,
  the musical level and intensity and the pre-AGC analysis spectrum) cannot be served authored lanes and must not pin
  the clock in process. All use `ui/studio/engine_answers.py`; their worker modules and adapters only name the mode. Its
  worker stands `replay_engine.EngineAnswerRecorder` in for the engine during each production `logical_tick` and records
  every answer the engine gave the step (JSON via `encode_answer`, exact for floats; a getter answering twice
  differently in one tick raises). Getters a mode reads only under some mode-owned setting are named as the mode's
  `conditional_reads` and recorded every tick (Neon Lake's Terrain Reaction reads the musical level and the analysis
  spectrum only while it is on), so switching that setting on stays a mode-owned edit served from the record. The Studio
  runs the mode's production step in process with `RecordedEngineAnswers` standing in for the engine (commands inert; a
  read the record lacks falls through and is counted, and the parity tests require zero). Settings split into
  **engine-owned** (they change the answers: a new key re-runs the worker, the previous answers and their own engine
  values staying on screen until it lands) and **mode-owned** (exact and instant). The split is proven in both
  directions on the production replay; it is derived, not listed: engine-owned are the mode's keys the production source
  projection hands the engine (the Spectrum source keys and the technical analysis), mode-owned everything else the mode
  stores (spec controls, Custom rows, shared bar and rainbow families). A mode whose step reads the engine's lanes
  beyond its shaped bars (`EngineAnswerMode.production_lanes`: DevCurve, Oscilloscope, Neon Lake) records on
  `feature_replay.ProductionLaneEngine`: every lane, the transient bus, its onsets and events, the musical level and
  intensity and the analysis spectrum re-analysed from the clip's PCM through the production DSP under the edited
  values, so Sensitivity, the floors, Gain and Block Size move these Studios as they move the live engine (the others'
  shaped bars were always re-shaped from the PCM). Recorded clips only: a synthetic fixture keeps its authored lanes,
  since its held Quiet / Mid / Peak levels and scripted hits are references the production DSP's own normalisation would
  flatten (measured 6 Nov: a quiet bed reads at full scale, and the transient fixture's isolated kick no longer reaches
  DevCurve's accents). Its frames equal the production replay on re-analysed lanes tick for tick
  (`tests/test_studio_audio_analysis_response.py`, with the old recorded-lanes path as the negative control). Scale
  caveat: one analysis block per 11 ms tick, where live analyses every capture callback, so absolute levels approximate.
  Worker cost (6 Nov, the three shipped 12 s clips, frozen settings, best of two, Ryzen 9 5900X at ~12% load; recorded
  lanes -> production lanes): DevCurve 9.9 -> 11.0 s (+11%), Oscilloscope 3.8 -> 5.1 s (+35%), Neon Lake 5.8 -> 8.2 s
  (+41%), Bubble 10.1 -> 12.3 s (+22%), Extruded Bubble 4.2 -> 5.2 s (+25%), Sphere 2.0 -> 3.9 s (+100%, about 1.3 s a
  clip). A re-analysis runs once per release. DevCurve normalises its body to the song, so Sensitivity / floor / Gain
  move its picture only subtly, as live (evidence
  `.artifacts/evidence/studio/completion/20261106_completion/audio_analysis/`). Synthetic fixtures of such a mode are
  generated *audio* through the same worker, so engine-owned edits stay truthful for them too; each synthetic frame
  carries what a recording carries: its audio's analysis spectrum (the live engine's band math), the score's hits as the
  transient bus's onsets, and the loudness on the real-music scale (`PassageIntensity`), with presence against its own 6
  s running level. The store's 3D Detail tier (`scene3d_detail`) and, for a reflecting mode, the environment photograph
  reach the presentation as production hands them (both the worker's in-process replay and the Studio).
- **A mode with its own logical step (DevCurve).** DevCurve's tick runs its descriptor hook
  (`tick_pipeline.dispatch_devcurve_field`) on the engine's live answers (pre-AGC control lanes, transient lanes,
  musical level and intensity, the source frame), so it uses the same recorded engine answers: the worker records
  everything the engine answered the whole production `logical_tick`, and `EngineAnswerEvaluator._step` runs what
  `logical_tick` runs, the mode's hook included, between `consume_engine_bars` and the capture. Engine-owned are the
  technical (audio analysis) values, each re-analysed from the clip's PCM (production lanes, above), so every offered
  one moves DevCurve's frame here as live (`Docs/Reference/Visualizer_Reference.md` → Audio Analysis controls per mode);
  the split is proven both ways (`tests/test_devcurve_studio.py`). Its pages: Layers (one panel per layer with its
  Custom-row values, and Settings' stack re-ranking as `follow`), Contours (each layer's shape nodes, Add / Remove
  Node), Motion & Swell (with the analysis) and Foreground & Ghost (with the rainbow). Each layer group traces that
  layer's **Body** (over its body top), **Accent** (over its reserved accent room) and **Swell**; Motion traces Passage,
  Reaction and the strongest Swell; Audio Analysis the served band shares and loudness. All are reads of the evaluator's
  own runtime and served answers (`DevCurveStudioEvaluator.measurements`), never saver work. Instruments: no DevCurve
  value is a true interval, so none is a range; the stack order is a segmented count. The transport overview is the
  recorded loudness, as Oscilloscope's (`engine_answers.loudness_level`).
- **Arrays answered by identity (Oscilloscope).** Oscilloscope's capture reads the capture history (a read-only NumPy
  array the engine keeps as the *same object* while its capture serial holds), the 256-sample waveform, onsets after the
  runtime's serial, the musical level and intensity, the analysis spectrum and the history's rate; its frame runtime
  rebuilds the trace only for a new history object. The recorder therefore numbers every array an answer carries by
  identity (`replay_engine.RecordedArrays`: one number per distinct object for the whole recording, a reference held so
  an id is never reused) and the answer names the number; the worker writes the arrays' raw bytes to a binary sidecar
  beside its JSON (`<output>.arrays`, read before the job's folder is removed), and the Studio serves one read-only
  `np.frombuffer` view per number (`served_arrays`), so a held history is the same object tick to tick. `StepState`
  shares the recorded arrays instead of copying them, so a rewound step still holds the object the view serves. Without
  a pool an array answer is still refused, so a mode whose answers hold no arrays records exactly as before. A shipped
  clip: about 830 distinct 4096-sample histories (13.6 MB sidecar), 7.6 MB of answer JSON, about 0.1 s to load.
  Engine-owned are the technical values (re-analysed from the PCM: every offered one moves Flare and Drive, as live);
  every `osc_*` key is mode-owned. Its pages: Trace (Display, Screen), Beam, Reaction (with the analysis). Traces, read
  from the frame on screen (`OscilloscopeStudioEvaluator.measurements`): **Level** (the live trace's swing in its
  display's own units), **Afterglow** (the newest afterglow trace's brightness against a fresh one) and **Ghosts** (held
  traces against the capacity), **Flare**, **Drive**, **Tone**; the transport overview is the recorded loudness
  (`EngineAnswerEvaluator.timeline_measure`). No value is a true interval: every slider is one scalar.
- **Recorded-input modes re-analyse a clip for the Audio Analysis values (Bubble, Extruded Bubble, Sphere).** Their
  clip workers replay on `ProductionLaneEngine` (the events they record are those the production scheduler accepted,
  `feature_replay.fed_events`) and their adapters name the values a clip's analysis depends on
  (`clip_analysis_keys`: the mode's offered technical keys; clip caches are keyed by them). After a commit, undo or
  redo that changes them, the controller analyses the clip on screen again in the background
  (`StudioController._refresh_clip_analysis`); the previous inputs stay on screen until the new ones land at the same
  instant, and those keys' sliders update on release. Synthetic and held fixtures are authored lanes in every mode
  and do not react to Audio Analysis (the engine-answer modes' note above says why).
- **Exact replay without a stall (`ui/studio/exact_replay.py`).** The engine-answer evaluators (Spectrum, Extruded
  Spectrum, Neon Lake, DevCurve, Oscilloscope), Waveform, Bubble, Sphere and Extruded Bubble share one mechanism,
  `ExactReplay` (the last three without checkpoints, below). Such an evaluator never re-configures its controller for a
  mode-owned edit: `replay_engine.StepState` captures the production step state (controller, logical tick state,
  presentation state and the mode runtimes they hold; locks, QObjects and the engine view shared; Waveform: its frame
  runtime, the compiled configuration shared) right after configuration and at checkpoints (every 90 ticks, for the
  current values and the last two), and a rewind restores the pristine capture plus the production restyle (Waveform:
  the runtime's own `reset` and `configure`), or the latest checkpoint of the same values (undo, seek back). The rewound
  replay equals the production replay. The controller sets a frame budget (`set_frame_budget`,
  `StudioController.EVALUATION_BUDGET_S`); a replay that does not fit continues on the next frames (`converging`, the
  controller requests them) while the last frame shown stays on screen (the live-applied one after a click or a drag),
  and when a rewind alone used the frame's budget, stepping starts on the next frame. What remains per commit is one
  configuration build (an engine-answer mode's production settings model, Waveform's compiled settings) on the commit
  frame; a single production tick cannot be split. **Step-state contract:** a step state holds plain values only (the
  snapshot refuses what it cannot copy, naming the holder); a cache in a logical owner never keys or holds a NumPy dtype
  object (it fails every Studio of that mode as "uncopyable Float64DType"), but its string, `dtype.str`, as
  `core/waveform_ribbon_dynamics.py` keys its HSV columns. A step state that holds a logical capture's settings epoch
  (`config_applier.settings_epoch`) restores the runtime and both hosts together: an epoch restored alone matches a
  cache read under other values (Auditor, 19 Dec). Today the Waveform Studio steps the frame runtime directly, so its
  `settings_read` stays None.
- **Waveform presentation edits retain history.** Waveform's history identity is its compiled production
  `HybridControls` and advance options, resolved only when the session revision changes. A material edit whose
  compiled controls are unchanged re-presents the current logical snapshot with the new scene configuration;
  it neither steps nor rewinds the history. Dynamic edits replay exactly while paused. Checkpoint restoration restores
  logical state, then applies the current configuration, so seeking or undoing cannot restore an older material.
  A presentation edit during convergence re-presents the held ready snapshot without replacing the advancing
  logical state; the exact replay continues under the same production controls.
- **Bubble, Sphere and Extruded Bubble replay a paused edit under the frame budget (19 Dec).** Their evaluators are
  `ExactReplay`s (no longer bare `PassRestart`s): an edit made while paused replays from the fixture start over several
  evaluations within `EVALUATION_BUDGET_S` (`converging`), and the replay it lands is the same exact replay the old
  one-evaluation route gave (equal digest). What shows meanwhile: Extruded Bubble shows the edit on the first frame (the
  step re-published with dt = 0), then that frame stays until the replay lands; Bubble and Sphere keep the frame shown
  (their change shows from the next tick, so there is nothing to show before the replay) and the edit appears when it
  lands. They set `CHECKPOINTS = False` (their runtimes hold no capturable step state, so every replay starts at the
  fixture start) and Bubble and Sphere `RESTEPS = False`. A first-ever history (a fixture just selected, nothing shown)
  still replays in one evaluation. A gesture during a converging replay, a second edit during one (the frame shown
  stays; the new replay starts at once) and a seek with an edit stay within the budget and never show an earlier
  instant. While playing, the transport still waits for a converging replay (`controller.on_frame`): that wait is what
  lets a history slower than real time catch up (letting the transport run on left the preview frozen). Bubble's
  `restyle` re-presents the held frame with the new render parameters and its `measurements` read the frame shown, while
  converging. Measured 6 s into Human, paused edit, hidden, one logical control (`tools/studio_paused_edit_replay.py`,
  evidence `.artifacts/evidence/studio/paused_edit/20261219_budget/`; the "before" is the same code without a budget,
  one evaluation replaying everything, not a build of the old code):

  | Mode | Without a budget: longest GUI block = total | 8 ms budget: longest block / total / evaluations |
  | --- | --- | --- |
  | Bubble | 934 ms | 17.3 ms / 968 ms / 111 |
  | Sphere | 179 ms | 16.7 ms / 178 ms / 20 |
  | Extruded Bubble | 144 ms | 8.6 ms / 142 ms / 19 |

  The longest block of Bubble and Sphere is the first evaluation, which builds the new controller. Proof:
  `tests/test_studio_paused_edit_budget.py` (with its mutation controls), `tests/test_waveform_studio_replay_budget.py`.
- **An edit while playing plays on (16 Dec, `exact_replay.PassRestart`).** The exact history at a moving instant exists
  only by replaying from the pass start. Chasing it froze the preview until the loop wrapped (7 Nov), and restarting the
  pass instead still froze it for the clip's lead-in and threw the music back to the start (Waveform's Pulse Speed, 12
  Dec: about 2 s). So while playing (`set_playing`, no live gesture), a click, a typed value, undo or a drag's release
  is applied to the running history, as the saver applies a changed setting, and the history runs on (`_plays_on`): the
  next frame shows it, the music never jumps (Pulse Speed at 4K on Display 1, playing: 94 ms over 2 frames, no gap;
  `.artifacts/evidence/studio/harness/20261216_pulse_playing/`). Such a history is *carried*: it ran under other values
  before the edit, so it records no checkpoints. Pausing keeps it on screen. A paused edit, a jump of more than
  `RESTART_BACKLOG_S` (a seek, playing or paused) or a step back replaces it with the exact one. An undo many passes
  later replays the pass on screen, never every pass since the edit. Every Studio evaluator follows the rule, for the
  audio analysis controls too (Bubble's reached the preview only through an exact replay).
- **New inputs while playing restart the pass.** New answers, a re-analysed clip or a new extent have no history to run
  on from. A replay of more than `RESTART_BACKLOG_S` goes to the start of the pass; the controller takes the restart
  (`take_restart`) and puts the transport there (`StudioTransport.restart_pass`). While any exact replay converges, the
  transport holds (`StudioTransport.hold`; a hold costs the
  frames it held and not one more). What remains is the clip's analysis lead-in (Waveform about 0.7 s), shown as
  "Updating…" (`previewBusy`; "Analysing…" while the clip on screen or the answers are analysed). An edit must not
  resize the preview for the same reason: the header's "Modified" mark always has its room.
  `tests/test_studio_change_while_playing.py` covers every Studio-backed mode.
- **Source selection: latest wins (7 Nov).** Asking for a source retires every other clip analysis
  (`_retire_other_clip_jobs`), and the picker names an analysing clip at once (`pendingFixture`). A job that already
  finished inside its loader is never registered as running, which would otherwise block the clip for good.
- **Sidecar log (`logs/screensaver_studio.log`, 7 Nov).** One INFO line per event, written on the frame and job edges
  (no timer): each source selection (accepted, analysing first, or rejected), each clip analysis (started, finished
  and selected or superseded, failed, cancelled with its reason, all with durations), each replay after a change
  (trigger, duration, frames, restarted or resumed), and each preview gap longer than `PREVIEW_GAP_LOG_S` while the
  preview should move, with its cause.
- **Drags without a model build per frame (engine-answer modes).** A live gesture dragging one numeric key that the
  production build hands through verbatim takes the latest full build with that one entry replaced
  (`EngineAnswerEvaluator._mode_kwargs_for`). A key counts as such only after a full build in this Studio differed
  from the previous one in that key alone and produced exactly that key with exactly its value; anything else builds.
  The patched kwargs are never cached, so the release replays from a full build. Every Spectrum-owned slider passes
  (`tests/test_spectrum_studio_drag_model.py`).
- **Background analysis hooks.** An evaluator that analyses in the background exposes `set_invalidate(callback)`
  (the controller re-evaluates and refreshes the transport when a result lands), `analysing`, and
  `timeline_revision` (the transport overview is recomputed when it changes). A failure is reported through
  `analysis_failure` (the controller shows it once as a notice with **Retry**, `retry_analysis`; the previous
  answers stay on screen); a failed clip analysis offers Retry the same way. A background clip load that lands
  selects itself only while it is still the source last asked for (the user's choice, or the default before any).
  Its "Preview source" notice is withdrawn when the user picks another source (other notices stay).
- **Structural edits.** A schema `StudioAction` on a row (`StudioProperty.actions`) or under a group
  (`StudioSchema.group_actions`) is answered by the adapter's `structure_edit(action_id, values)` as one undoable,
  admitted change set, or None while not admissible (the button is disabled). `StudioSchema.row_label` titles a row
  from the current values (an element whose meaning moves with it). Spectrum family: Add Node (widest gap, on the
  current silhouette), Remove Node and lane swaps, under Settings' shape-editor rules; the shape instrument runs
  them (its Add Node button, right-click / Delete, its lane swap buttons), so there is one rule owner
  (`tests/test_spectrum_studio_shape_editor.py`). Neon Lake: the same for its Frequency Response shape and for
  Terrain Reaction's shaper (one record: nodes two to five, the first lane boundary pinned at the shoreline by
  `normalize_terrain_shaper`), and the terrain editor's whole-record edits (Extend Toward Horizon, Reset Terrain)
  on the authored heightfield. The heightfield's cells are painted with
  the shared brush (below); the session carries the record (undo, save, Save To <Preset>) through an
  `instrument_only` schema marker.
- **Brush (`capabilities().brush`, Neon Lake's terrain).** The viewport toolbar's brush button (or B) turns the viewport
  into a brush: left-drag paints, right / middle drag still pans and the wheel zooms; a floating panel holds (it folds
  into one small brush button and opens again from it, operator 18 Dec; the brush stays on and keeps its settings) the
  mode (Raise, Lower, Flatten, Smooth, Water), Radius, Strength, Falloff and Flatten Height (tool state, never saved),
  and the footprint (reach ring, dashed core) is drawn on the ground under the pointer. The adapter's `BrushTarget`
  names the record and picks a presented-frame point on the drawn ground through the frame's production camera (Neon
  Lake: `basin_view` at the card's content field, the ray met with `neon_terrain_surface`). Pointer points are held and
  painted at the next frame start, all of them in order (the path decides a stroke, not the event rate), with one
  preview per frame; release commits once (one save, one undo entry, "Paint Terrain (<mode>)"); Esc drops the stroke.
  During a stroke points are picked on the ground as it was when it began. `tests/test_visualizer_studio_parity.py`
  proves the pick against the production camera, the coalesced stroke, its save through Settings' owners, reload and
  Undo; `tools/waveform_studio_capture.py --brush` renders a stroke (evidence
  `.artifacts/evidence/studio/completion/20261106_completion/brush/`). **Radius** is a size on the ground, a share of
  the basin's side (`heightfield_brush.RADIUS_RANGE`), the same wherever the brush paints and however far the grid
  reaches (until 11 Nov it was a share of the grid, so an extended grid had a larger brush). Rescaled 12 Nov: the old
  default covered 0.21 of the basin on Presets 1 and 2 (their grid is 1.75 basins a side) and 0.12 on Preset 3; one
  ground size now serves all three, so the default (`RADIUS_DEFAULT` 0.16) sits between them (0.76x and 1.33x) and the
  range (0.03..0.6) keeps the old finest brush and Presets 1 and 2's old largest. The panel's Radius row reads that
  range from `brushState.radius_range` (it kept its own copy before). **Land past the stored grid (11 Nov, 1B.5).** A
  target may give `BrushTarget.grow` / `reachable` / `refusal` (Neon Lake: all the land the scene draws). `pick` then
  returns the ground point anywhere (outside 0..1 past the grid); when the brush would reach past the record's edge
  `StudioBrush._placed` asks the target for the record grown under it (`neon_terrain_extent.grow_heightfield`, whole
  `GROW_STEP` cells, square), carries the stroke on over it (`HeightfieldStroke.regrid`) and re-maps every later point
  picked on the stroke's first record, so the path stays where it was on the ground. Still one preview a frame and one
  commit: the growth and the paint are one undo step. A growth changes nothing on screen until paint lands
  (`Neon_Lake_Basin.md` "Terrain brush"). Past the largest grid's reach the brush refuses out loud: `brushState.refused`
  while the pointer is over such land (the footprint is drawn struck through in the danger colour under a forbidden
  pointer) and the target's one-line notice when a press or a stroke lands there; nothing is painted or saved. At the
  cap a footprint that pokes past the edge is clipped, not refused. `tests/test_neon_lake_brush_reach.py` drives all of
  it through the bridge.
- **Conditions.** A property's `when` terms must all hold, its `when_any` terms at least one (Settings' former OR
  rules, e.g. Bubble's particle rows while any population is on); `ui/studio/schema.condition_hidden` is the one
  evaluation the bridge's `conditionHidden` uses.
  A property whose `enabled_when` terms (the registry's, the same shape) do not all hold stays shown with its value
  but is greyed out and takes no input; hovering it says what it waits for ("Works while Auto-Zoom is Follow Loudness
  or Follow Pulse."). `condition_waiting` is the one evaluation behind the bridge's `conditionWaiting`, for every
  Studio: an adapter that builds its own row from `common` passes `enabled_when` on. From the Settings bodies' move
  into the Studios until 17 Dec 2026 nothing read these terms, so no dependent row was greyed anywhere.
- **Shape instrument (`SHAPE`, 11 Nov; operator: "converted music visual shape editing controls into sliders.
  That is a design regression").** A node curve with frequency lanes is edited on one canvas, never as rows of
  sliders. One instrument serves every such shape: Spectrum's and Extruded Spectrum's silhouette, Neon Lake's
  Frequency Response shape and its Terrain Reaction shaper.
  - *Schema.* A `SHAPE` property is the row; its path holds the nodes. `StudioSchema.shapes` gives its `ShapeSpec`:
    the lane layouts (`ShapeLayout`: where the lane positions and strengths are stored, the layout's name and the
    words for its axis ends, whether it is drawn mirrored), the stored boolean choosing between two layouts
    (`layout_switch`), the node limits, the lane mode (`blend`: a lane is a point and strengths interpolate between
    lanes, Spectrum; `bands`: a lane owns the axis up to the next one, the shaper), pinned lanes, the `StudioAction`
    ids for add / remove node and lane swaps, and `profile`, the mode's preview. Every value it edits besides the
    nodes (lanes, strengths, the layout switch) is carried by an `instrument_only` property, so the session saves,
    undoes and hydrates it like any other; no inspector row addresses any of them (`StudioSchema.edits`). A `SHAPE`
    row without its spec, or a spec naming a value no property carries, is refused when the schema is built.
  - *One rule owner.* The framework owns the canvas and the gestures only. Every candidate passes the schema's
    `admit` through the edit session (`spectrum_shape.admit_*`, Neon Lake's `admit_shaper`: ranges, node counts,
    the lane set, the pinned boundary), so the canvas always shows the admitted value. A dragged node or lane goes
    where the pointer is and the list is handed over in order (Settings' shape editor re-sorted the same way), so it
    passes its neighbours; the gesture follows it by index (nodes) or by name (lanes). Add at the widest gap, remove
    and lane swaps are the adapter's `structure_edit` actions.
  - *What is drawn comes from Python, from production.* The curve is `utils.curve_nodes.interpolate_nodes` at 161
    points (the function the engine and the terrain baker sample); the shell draws that polyline and interpolates
    nothing. Under the curve, per bar or sample: the silhouette (faint) and that height at its lane's strength.
    Spectrum family: `bar_computation.shape_bar_profile`, `lane_sample_positions` and `lane_strength_profile`, the
    helpers `fft_to_bars` itself shapes the bars with (extracted for this, same arithmetic; the bar count and the
    profile floor are the Studio's current values). The shaper: `bake_terrain_shaper`'s tables. A lane's strength
    shares the plot's one 0..1 axis with the curve (a bar is the one times the other): the strength line with a
    diamond per lane, discs for the curve's nodes. A mirrored layout shows the editable half (centre at its right)
    and, behind a veil of the well, a ghost of its mirror image.
  - *Gestures.* Drag a node; click empty space to add one there and keep holding it; right-click a node, Delete, or the
    strip's Remove Node to remove it; drag a lane's tag along the axis (a pinned lane's tag stays) and its diamond up
    and down; the header's two layout chips choose the layout (the one boolean that is not a `SwitchRow`: both layouts
    are named, beside the canvas they change). A press goes to the nearer of the nearest node and the nearest diamond;
    where they overlap (a diamond under a node, as at the right edge of the default curves), a press more than 1.5 px
    below the diamond's centre takes the diamond, any other the node. While an element is selected a strip under the
    canvas holds its exact Position and Height / Strength fields, Remove Node or the lane swaps; arrow keys step it
    (Shift: ten steps), Esc drops a held drag, then the selection. Hovering says in the header what the pointer would do
    there.
  - *Batching.* `shapePress` starts the session gesture and changes nothing; `shapeDrag` holds the newest pointer
    position (axis position and value, 0..1) and the controller applies it at the next frame start through the same
    queue as every drag (`_queue_preview`, kind `shape`); `shapeRelease` applies the last one and commits once (one
    save, one undo entry); `shapeCancel` restores. Exact entry and keyboard steps commit per step. Nothing is
    written to settings, presets or files, logged or re-analysed while the pointer is held. The canvas sets
    `preventStealing` (it sits in a scrolling panel: a drag holds until release, see "Drags are batched").
  - *Look.* On the instrument well with the well inks (`wellTrace1` the curve and nodes, `wellTrace3` the lanes,
    `wellDim` the grid), so it follows every Studio theme; hover, held and selected states ease over 120 ms; a
    node that is added or removed fades in or out where it is, a layout change fades the canvas through, the strip
    eases open: nothing pops. Keyboard focus shows on the well's own border (a ring outside it would be cut by the
    scrolling panel). The plot is sized so header, canvas and lane tags fit a dashboard panel of the default window
    (1500 × 864 logical on a 1440p / 150% screen) without scrolling; where the panel is too short for the strip, the
    panel scrolls with the strip as it opens, so the selected element's fields are never left under its edge. A
    marker that sits exactly under a node is reached through its lane's tag (select, then the Strength field or
    the Up / Down keys).
  - *Proof.* `tests/test_studio_shape_instrument.py`: every instrument of every registered Studio through the real
    controller, bridge and adapter (curve and preview against the production functions, with the engine's own
    `fft_to_bars` shown to take its shape from the shared helper; one preview per frame and one commit per drag, add
    within the limit, removal stopping at the minimum, lanes passing each other with the lane set kept, the pinned lane,
    each layout keeping its own lanes, exact entry and steps, undo / redo), real mouse events on the hidden shell (drag
    with a wobble, click to add, right-click to remove), the fades (a layout change, an added and a removed node), and
    the canvas repainting in a changed theme ink; negative controls throughout. Evidence:
    `tools/studio_shape_capture.py` (§5).
- **Switch rows.** Every boolean control is the shell's one `SwitchRow` (an `Item`: a `Row` ignores the `x` of its
  children, which once pushed the click area past the label and made every switch unclickable, 6 Nov), except a shape
  instrument's layout choice (above). A row whose `when` condition fails is hidden (`conditionHidden`).
  `tests/test_studio_switch_rows_click.py` clicks the rendered rows through real window events on the hidden offscreen
  surface and reads the canonical store.
- **Capabilities.** `StudioCapabilities(viewport, camera, handles, objects)`; the default is a plain 2D live preview
  with a scene-object list. A flat mode declares no camera and no handles and the shell then shows no navigation,
  view readout, Reset or handle overlay and never calls `navigation()` / `scene_handles()`.
  `objects=False` drops the scene-object list (the viewport takes its width). `viewport=False` gives an
  inspector-only Studio with no renderer.
- **Presented extent.** An evaluator whose logical step reads the card's world extent (for example Bubble's domain)
  exposes `set_viewport_extent`; the controller passes the extent actually presented before each evaluation and
  re-evaluates when a filling framing's extent follows a viewport resize.
- **Framings.** `framings(card_extent, card_style)` lists presentation frames, first = default unless
  `default_framing()` names one. Framed modes use `ui/studio/framed.py:card_framings`: **Fill** (default; the live
  card's world at the live card's scale, grown to the viewport's shape by `fill_extent` so it never shows less world
  than the card), **Live Card** (the card exactly, letterboxed), and 16:9 / 21:9 cards containing the live card's
  world. An empty tuple fills the viewport with no letterbox.
- **Navigation and camera saving.** `navigation()` maps orbit/zoom/dolly/pan onto the mode's own camera values. Preview
  navigation passes through the existing schema admission, so the displayed lens is a value the camera can save exactly.
  Save Camera is the one button that saves a view, and it saves every axis the mode navigates (the toolbar's second
  button, Keep View, saved only the lens and went on 16 Dec). `saved_with_camera_policy` keys are also saved as a
  gesture ends when the store's camera policy allows; anything else is a preview until Save Camera. One rule for every
  mode's live view pose (the descriptor's `view_orbit_settings`, turn and tilt): its rows are view-pose rows and the
  mode navigates it (framed modes through `framed.camera_navigation`, free-orbit modes, Sphere and Extruded Spectrum,
  through `framed.orbit_navigation`). A view the gesture did not save holds for the session; the Studio's notice and
  help say that Save Camera keeps it (`StudioController.view_save_hint`; `tests/test_studio_view_save_notice.py`, with
  the whole view's round trip in every mode). Until 11 Nov Sphere's turn and tilt were plain committed rows: the
  canonical save, which leaves view keys to the camera owner, read the old view back and the slider snapped back
  (`tests/test_studio_view_pose_sliders.py`).
- **Previews.** `preset_preview` (starting-point tiles) and `card_preview` (rendered cards at the Quiet or Peak
  endpoint) render once per commit while visible, never per frame. A preview whose first render needs a history
  replay prepares it within the Studio's frame budget (`StudioModeAdapter.preview_budget_s`, set by the controller to
  `EVALUATION_BUDGET_S`): the adapter returns `PREVIEW_PENDING`, the controller serves the same job first on the next
  frame, and the tile keeps its swatch meanwhile. The frame it lands is the one-shot replay's, byte for byte.
  Waveform's private tile evaluator is the one such preview: its 3 s replay of the Mid reference held the GUI thread
  for 0.85 s on the Appearance workspace (13.2t, 12 Dec).
- **Handles.** `scene_handles(...)` projects direct-manipulation handles through the mode's real camera (or item
  mapping for 2D); an `"xy"` handle is one undoable two-axis move.

Every adapter carries a registry-derived full-coverage test (every canonical control reachable), a production-parity
preview test and a Settings round-trip test, and is covered by the shared parity+ test
(`tests/test_visualizer_studio_parity.py`); see `Docs/TestSuite.md` → Visualizer Studio. A property whose path the
current values do not hold (an unused optional element, such as a curve-node slot) is hidden.

### Drags are batched

Every drag instrument (value sliders, range handles, lifecycle grips, response curves, XY handles, colour pickers,
gradient nodes, the shape instrument) goes through `previewValue` / `previewColour` / `previewGradient` / `shapeDrag`,
which only hold the newest value per target. The controller applies the held values at the next frame start (`on_frame`,
the surface's existing `afterAnimating` edge; no timer), latest wins, so the session previews at most once per rendered
frame however fast the pointer moves. An applied preview re-shows only the properties stored under the gesture's keys;
the whole values map, the starting-point state and the condition map are rebuilt when the gesture ends (or at once when
a changed key decides another property's visibility). The slider and its readout follow the pointer locally at once.
Release applies the last held value and commits once (one save, one undo entry); Escape drops the held value and
restores; keyboard steps and typed values commit per step. An evaluator can name keys whose preview follows only on
release (`release_only_keys`): the engine-answer modes' engine-owned keys, whose analysis runs once on release (a live
gesture evaluates with `exact=False`, which never starts one). Their sliders say "Updates On Release" while dragged.
`tools/studio_drag_profile.py` measures a drag (`Docs/Reference/Harness_Index.md`): Spectrum's mode-owned drag frames no
longer build the settings model (evaluation per frame 29.7 -> 7.3 ms median on a loaded machine), and Waveform's release
replay spreads over frames within the budget (one 222 ms evaluation -> about 8.4 ms per frame); evidence
`.artifacts/evidence/studio/followups/20261107_followups/drag_profile/`.

**No I/O while a drag moves (1B.3, 11 Nov).** A pointer move only holds a value (sliders, lanes, grips, the response
curve, XY handles, pickers, gradient nodes, brush points) or a preview pose (orbit / pan / wheel): nothing reaches the
canonical store, the tab's save, a file, a log line or an engine analysis until the release, which commits once
(one session commit, one tab save). Navigation is coalesced the same way: a pose step marks the values map stale
(`StudioBridge.note_pose`) and it is rebuilt once at the next frame start; before, every orbit / pan move rebuilt the
whole map and re-bound the inspector (1-4 ms a move, Neon Lake the most). `tests/test_studio_drag_io_churn.py` drives
every drag-capable schema property of every registered Studio, the camera, the transport scrub and the brush through
a real Settings store on a temporary profile and counts store revisions, `SettingsManager` writes, saves, flushes,
files opened for writing or replaced, INFO+ log lines that keep pace with the moves and engine analyses, with negative
controls (a save per move, a file and a log line per move, a rebuild per orbit move).

A drag holds until release. Drag instruments that sit in a scrolling panel set `preventStealing: true`: the value
slider, the colour picker's field and hue bar, gradient nodes, and the response curve in the scrolling dock (it scrolls
sideways when narrow and down when short, its vertical bar in the dock's right margin beside the fields; at the default
window on a 1440p / 150% screen its Range row was otherwise cut off). Without it, a vertical wobble past the drag
threshold handed the press to the panel's scroll view, and the slider let go mid-drag (operator, 6 Nov: "sliders snap
out of being dragged in mid motion"; it reproduced on every mode at the first wobble).
`tests/test_studio_drag_coalescing.py` drags every mode with a wobble, with a negative control.

## 4. Settings link and the restore guarantee

- **Entry.** Every visualizer mode's Settings body is `build_studio_owned_mode_ui`
  (`ui/tabs/media/spec_mode_builder.py`, operator 6 Nov: migrate fully once each Studio has parity+): the preset row
  with its **OPEN STUDIO** button (`VisualizerPresetSlider.set_studio_launcher`, where Edit Preset was; offered on every
  curated preset and on Custom alike) and one sentence; no Settings control is kept beside them. Opened on a curated
  preset, the Studio shows that preset. The body's values (`body_keys`: the bucketed controls, each Custom row's keys
  and the bucketless controls a Custom row edits) live in the section-lazy cache `_<prefix>_lazy_values`, admitted as
  the model admits them, with nothing built; the technical (audio-analysis) controls and the page's shared Bar
  Appearance / Rainbow rows keep their canonical widgets as value owners in the body's never-shown holder, so
  load/collect/save, preset switching and Custom snapshots run through unchanged owners. Neon Lake's terrain, the last
  Settings-only control, is painted with the Studio's brush since 6 Nov; its Settings section and editor are retired.
- **Parity+ proof.** `tests/test_visualizer_studio_parity.py` derives every mode (each descriptor with a registered
  adapter) and every control from the registries: spec bucket entries and Custom-row keys, the offered technical
  controls, and the shared families (Rainbow wherever owned; Bar Appearance where the mode `draws_bars`), each a Studio
  property with the registry's range, choices and condition; every preset-row control has a Studio action; plain and
  Custom-row edits through the bridge save and reload through a never-shown `VisualizersTab`; conditional rows hide
  live; negative controls drop a property per category; every authored heightfield is the brush's target, and a brush
  stroke saves once, reloads and undoes exactly. Before the flip it also proved each Studio against the body
  users had (every row the body collected and every row its spec and hand-written conditions hid; commit `2f44e510`).
- **Canonical save.** `VisualizerSettingsStore.commit` loads the values into the mode body with signals blocked. On
  Custom it then runs the tab's own `_force_visualizer_preset_to_custom` and `_save_settings_now`.
  `SettingsManager.prepare_visualizer_section_for_write` normalizes the merged section for the Custom snapshot.
  Its per-store memo keeps a private copy only under a stable preset catalogue. The widgets write still checks
  the catalogue, keys, types and values before reuse. Preparation alone publishes no revision or notice.
  On a curated preset there is **no automatic switch to Custom** (operator, 6 Nov). The edit is held as a *draft*:
  - It lives in Settings' widgets only, with nothing saved and the preset still selected.
  - The session reads it back as the canonical save would store it (`_draft_config`: the tab's own collect and
    merge, read as Custom, never written).
  - It is settled when the user saves explicitly (Save To <Preset>) or when the session would leave that preset.
    The user's own closes (Close button, Esc, title-bar close, window X / Alt+F4), a preset switch and a mode
    switch show Settings' prompt **Unsaved Preset Changes**, with four choices:
    - **Overwrite <Preset>** writes the changed keys into its file, the same patch as Save To. It is left out when
      the file is read-only.
    - **Save As New Preset** runs Settings' own Save Preset As file dialog into the presets folder; the new preset
      is then selected.
    - **Place In Custom** does what every edit used to do.
    - **Discard** reloads the preset and writes nothing.
  - Closing the prompt without a choice keeps the Studio open.
  - Edits returned to the preset's own values are dropped without asking.
  - Exits nobody can answer (application quit, Settings destroyed, a lost window, a failure, a programmatic
    `close()`) place the draft in Custom, so nothing is lost.

  The mode's shared families that
  Settings keeps outside the mode body (bar Fill / Border / Border Opacity, the per-mode rainbow toggle and speed)
  are loaded into their owning Settings widgets first, so the tab's own save collects them. The Studio never writes
  the settings map directly. Camera turn/tilt go through the framed camera editor's pose authority
  (`framed_camera_editor.hold_aim`): every commit loads the whole value map, which re-hydrates that pose as if it were
  saved, so the store keeps the values' orbit aimed whenever the edit moved it or it differs from the saved view. An
  orbit committed into a held draft therefore survives every later edit; before 8 Nov each edit read the preset's view
  back and the preview camera snapped to it ("studios reset the camera every slider change";
  `tests/test_studio_camera_survives_edits.py`). The preview view (`_pose`: dolly, pan, and the orbit while it is not
  committed) is the controller's and changes only by navigation, a camera row, Reset, or a preset or mode switch.
- **Header access.** At the native minimum (960 × 600), the existing mode/title and action rows move onto
  two lines when their natural widths would collide. Preset names elide within the action row's remaining
  space; every save and close action retains its full hit area. A store without the corresponding save action
  exposes a disabled button with a clear hint, never an enabled inert save action.
- **Explicit saves.** Every Studio offers **Save** in its header. It overwrites the currently selected curated preset
  through the same shape-preserving file patcher as Save To, or saves the currently selected Custom slot through
  Settings' canonical save. This explicit action needs no second overwrite prompt. The Save To menu keeps its existing
  confirmation and origin-preset target. **Save Camera** is offered on camera-capable Studios (disabled with a hint for
  flat modes) and captures the evaluated view the preview currently uses, including orbit, lens, dolly, pan and framed
  Camera Position. On a curated preset it writes that starting camera without saving unrelated artwork edits; on Custom
  it persists the live camera through Settings. This explicit camera action is independent of the Include Camera View
  checkbox. File failures leave drafts available and show the existing clear failure/read-only message; no alternate
  save root is used. If the preset file was saved before the live camera transaction fails, the error and log state that
  partial result explicitly and retain the Studio draft.
- **Live fullscreen entry (operator-accepted 10 Nov).** The Visualizer's Studio `S` glyph hands
  its current mode/preset and *transient evaluated camera pose/FOV* through the ordinary runtime teardown →
  Settings → Studio launch, never directly through the live display. Selecting a mode ID in Settings is
  insufficient when its lazy controls have not been constructed: the central Studio open path selects/builds
  that mode body before the Settings-backed store is created (the Neon Lake
  `_shockwave_grid_lazy_values` Save Camera failure). The Studio starts at the supplied preview pose without
  writing a curated preset; **Save Camera** explicitly persists the evaluated pose through the mode's existing
  Settings/preset authority. Studio's QQuickWindow uses the GUI process's QtGui application icon, with bundled
  ICO fallback, without imposing QtWidgets imports on the worker. Mode-appropriate navigation uses the
  shared framed/orbit camera policy; held-key rates stop on window/preset retirement. The accepted live
  Fullscreen Edit artwork sizing/alignment/fade contract remains with the Expanded Visualizer/overlay owners,
  not a second Studio layout system.
- **Live camera round-trip.** Framed Camera Position, like turn and tilt, is a live presentation value.
  Ordinary preset resolution, opening Settings and runtime reconstruction preserve its last saved value.
  Explicit curated-preset selection initializes Camera Position from that preset; its optional starting-view
  record initializes the remaining live pose. Free-orbit modes use that same metadata with their own two-key
  orbit schema; modes without a camera reject it. Neither navigation nor an ordinary Settings save edits a
  curated preset file. Its Studio rows are `framed.camera_position_axes(mode)`, derived from the mode's
  `FramedCameraSpec`: each axis spans the eye box in offset units (`2 * eye_half / offset_scale` either way), and an
  axis the spec fixes is not offered (a grounded orbit keeps its authored eye height: Waveform has no Camera Y; until
  11 Nov it offered one at a hard-coded -1..1 whose every drag saved and read back 0.0;
  `tests/test_studio_camera_position_rows.py`).
- **Preset menu.** The header's preset picker offers Settings' own preset-row actions: Move To Custom (on a curated
  preset), Save Preset As… (on Custom, Settings' own file dialog) and, for authoring the curated presets themselves,
  **Save To <Preset>**. This replaced Settings' Edit Preset (the preset file opened in the OS editor), deleted on
  6 Nov 2026 once every visualizer mode had a Studio.
- **Save To <Preset>.** The store remembers the curated preset this session's edits came from: the preset the Studio
  opened on, the preset a held draft edits, or the preset Move To Custom was used from. Choosing another curated preset
  starts afresh; returning to Custom keeps it. The store also remembers the keys edited since. While a draft is held, or
  on Custom with such an origin, the menu offers Save To <that preset>. It writes only the edited keys whose value
  differs from what selecting that preset resolves (its own settings over the canonical defaults), plus the starting
  view when the view was edited and Include Camera View is on. It always asks first (Settings' `StyledPopup`; Cancel
  writes nothing), then patches the preset's own file through
  `core.settings.visualizer_preset_file.save_changes_to_preset`: the path comes from `get_preset_file_path`, every
  section the loader reads is patched in place (existing keys keep order and value, a new key goes in by the repair's
  ordering rule, inert keys and metadata stay), the file keeps its indentation, escaping, line endings and final
  newline, the result must load the written values, and the catalogue takes the saved preset before the Studio
  continues (the write and the update run on the settings disk owner while the GUI waits responsive; Settings
  Architecture proposal 8). A read-only location (an installed build) gives a clear message pointing to Save Preset
  As… and writes nothing. A preset file moved or removed since the catalogue loaded it is found by the writer (the
  path is the catalogue's record, never checked on disk per lookup): **Preset File Missing** names the path and points
  to Save Preset As…, never a traceback, and the close prompt then leaves Overwrite out.
- **Presets changed on disk while Settings runs.** A mode page or Studio opens on the catalogue already loaded; the
  folder check runs on the settings disk owner and, when it finds the mode changed (an install, another process's save),
  the page follows a moment later, its slider on the stored preset found again by identity. An in-app save (Save To
  <Preset>, Save Preset As…) never waits for that check: it updates the catalogue itself. The slot that was selected
  stays selected (Custom with its values, or the preset, which now holds the edits and asks nothing more at close); the
  release mirror is not refreshed (an explicit release step). Opened on Custom, the origin is unknown and only Save
  Preset As… is offered.
- **Mode switcher.** Switching modes selects that mode's Settings page (as its pill would) and hands the Studio a new
  canonical store; only enabled modes with an adapter are offered. Like the pill, it chooses nothing for the saver: the
  stored `mode` moves when Settings closes on that page
  ([entry view](../Architecture/Settings_Bucket_Persistence_Contract.md)).
- **Hidden snapshot host growth.** A retained nonresident capture host is reused while a requested frame fits.
  On a size miss only, capture rechecks the current screens' physical bounds. A request must fit those bounds in
  both dimensions before growth is allowed; stale or unsupported oversize requests fail without touching the host.
  Growth retains each dimension's high-water allocation. Every old capture route and scene retires while its old
  host still lives, followed by a release frame and host recreation. Resident hidden Studio shells are never grown
  underneath their owner. All overlapping captures, including fitting requests, wait at the requester's existing
  frame steps while another capture owns the host; one weak active owner prevents overlapping roots and DPR changes.
  The snapshot stays pending until that job ends, with no extra timer or ordinary-frame screen query. The synchronous
  tool capture cannot drive another capture's owner and reports contention immediately instead of blocking it.
  Deferred requests survive scene retirement and end on close, explicit replacement, or the existing capture-frame
  bound. Only the capture that acquired a drawing ratio restores it; closing or delaying an idle scene cannot
  reset another job's ratio. A closed resident claim must be released by its owner before captures resume.
  An explicit begin replaces that capture's own active or pending request after restoring its ratio. Direct tool
  reserve/claim/host-retirement calls require no active capture and refuse contention before changing resources.
  The first allocation retains the original public tool contract: at least the requested size and current screens;
  screen validation restricts subsequent product growth. Tools needing an arbitrary extent reserve it before
  capturing. The product has one active Studio and serializes its snapshot jobs; each pending step requests its
  existing next window frame. Synchronous media tools finish one capture before starting the next. Additional
  frame-paced callers must keep stepping the current owner; contention has a frame bound instead of silent loss.
- **Lifecycle.** One Studio at a time (`StudioController.active()`; a second open raises the first). The Studio window
  is application-modal. Settings is concealed when the Studio is revealed (never `QDialog.hide()`, which would end
  Settings' modal loop).
- **Content-ready reveal (7 Dec, plan step 7 rung 2; always on, not a Window Motion toggle).** The shell's first
  frame is chrome around an empty viewport ("Preparing the production scene…") while the native core builds the mode's
  units; showing it was the operator's "shell then flash". So the production window is shown **cloaked**
  (`DWMWA_CLOAK`, `core/windows/dwm_cloak.py`) and without activation (`_q_showWithoutActivating`): it renders, DWM
  composes nothing of it (no shell, no backdrop rectangle), and Settings stays visible and unchanged beneath it. The
  controller reveals it when its preview has drawn (the viewport's first `rendered`), at its first frame for an
  inspector-only mode, or at the bound of 1.5 s after that first frame (`StudioController.REVEAL_BOUND_MS`; a cold
  pipeline compile then shows the Preparing badge, as before). The surface uncloaks at the **second swapped frame**
  after the request, so the composed picture already holds the drawn preview (never a partial frame), then raises and
  activates the window and reports `revealed`; only then is Settings concealed and the controller's `presented`
  emitted. `[STUDIO] live mode=... N ms after open (drawn | inspector | bound | ceiling | first frame)` records it.
  Only the current window's viewport counts as drawn: `rendered` is accepted by sender identity
  (`sender() is self.viewport`), so a draw of a retired window still queued when a switch happens never reveals the
  next one. **The reveal is guaranteed:** the bound stays armed until `revealed` (a requested reveal does not stop it),
  and when it fires it uncloaks at once without waiting for swaps (`reveal(force=True)`); a ceiling of 5 s from
  `show()` (`StudioController.REVEAL_CEILING_MS`) does the same however far the window got, even before its first
  frame. Showing the shell late is the last fallback; a cloaked application-modal window is never left on screen. A
  refused uncloak (`DwmSetWindowAttribute` fails) logs a warning and takes the Studio's failure path (`failed`), so
  the window is retired and Settings revealed. A window that cannot be cloaked (another platform, a refused DWM call
  at the show) reveals at its first frame, which is the former behaviour. The
  hidden host (`HiddenStudioSurface`) is never on screen: it reveals at its first frame unless a test asks it to await
  content (`await_content=True`). A close or failure before the reveal finds Settings never concealed: its reveal is a
  no-op, and Settings still comes forward once the Studio window is gone. The cloaked window's taskbar button may
  appear before the reveal: hiding it cleanly needs either a style toggle (a visible flicker) or `ITaskbarList`
  `DeleteTab`/`AddTab` around the reveal (a COM owner for one button), so it is left as is (accepted, operator, 7 Dec:
  "The button appearing on the taskbar is fine"). Qt's Vulkan window keeps rendering while cloaked (probe, 7 Dec: 260
  swaps in 2 s while cloaked, unthrottled; it uncloaks cleanly), so the preview's first frame arrives before the
  reveal.
- **Studio fades (plan step 7 rung 3; Display -> Interaction -> Window Motion, Fade).** With Fade on, the Studio fades
  in 600 ms (ease-out cubic) over Settings at its open and over the held old window at a mode switch, and out in 150 ms
  at an exit (operator, 8 Dec: "Give Studio exit a slightly longer fade 150ms"; Settings' own close stays 80 ms),
  through the shell root's opacity over a transparent window (`StudioWindowSurface.FADE_IN_MS` / `FADE_OUT_MS`; never
  the window's own opacity: on Vulkan that would make the presented window layered). The native composite honours the
  inherited opacity, so the preview fades with the chrome. Open and swap: the window renders at full opacity while
  cloaked (so its preview's draw is seen); the reveal request turns the root's opacity to 0 and the window colour to
  transparent, the uncloak follows at the second swapped frame, and the fade-in starts there; at its end the colour is
  restored (black under Normal), the surface reports `faded`, and only then is Settings concealed, the old window
  retired and the controller's `presented` emitted (`[STUDIO] shown in full mode=... N ms after open (fade |
  cut)`). A forced reveal (bound, ceiling) shows the window at full opacity without a fade, and a window that was not
  cloaked fades in from its first frame. Exit (the user's own closes: Close, Esc, the window's X; a failure, the
  application's quit, a lost window or Settings going away cut): Settings is revealed beneath as before, the surface
  swallows input and fades out, then retires itself (the queued hide and destruction), and Settings comes forward after
  the window is destroyed, as before. A native close (Alt+F4, the taskbar's or the system menu's Close) that starts a
  fade-out is ignored by the window (Qt 6 destroys the platform window on an accepted Close), so the fade's retirement
  destroys it; without a fade it is accepted as always. An application quit retires every window still fading out at
  once (`surface.cut_fading_out` on `aboutToQuit`), and a window lost mid-fade stops its fade and is released. While
  Fade or Slide is on, the window sets `DWMWA_TRANSITIONS_FORCEDISABLED` before its first show (Windows only,
  `core.platform_paths` branch), so Windows' own show animation never stacks on ours. With Fade off the Studio cuts as
  before and with both off nothing is set. Linux: the in-scene fades run wherever the window has alpha; nothing of DWM
  is imported.
- **Mode switch keeps the old Studio.** The switch settles the draft, cuts off the old bridge and stops its playback,
  but **holds the old window** (its last frame on screen, its input swallowed by a window event filter, its
  `closeRequested` still closing the Studio) while the next mode's window is built cloaked on top at the old window's
  place (geometry and maximised state). At the new window's reveal the old one is retired (queued hide and
  destruction, as any retirement), so the swap never shows a shell, a gap or Settings. A switch requested while the
  next window is still unrevealed **coalesces**: the held old window stays, only the unrevealed one is retired, and the
  latest pick is built (latest wins). A close or failure during the switch retires both windows and reveals Settings.
- **Restore guarantee.** Every exit path (Close button, Esc, window X / Alt+F4, surface loss, open/present failure,
  application quit, Settings dialog destruction) reveals and refreshes the *same* Settings window (page, scroll and
  preset slider intact) right after the edit and playback stop, *before* clip jobs, the window and the models are
  retired, and again (idempotently) in a `finally`, so neither a failing nor a hanging teardown step can leave
  Settings concealed; a mode switch retires without revealing because the next session follows (the old window stays
  until the next one is revealed, see Mode switch keeps the old Studio). Open failures show a
  "Studio Unavailable" popup over Settings.
- **One transition out (8 Nov).** While the Studio window is still on screen (`surface.covering_window()`), the reveal
  shows Settings *beneath* it: natively without activation (`SW_SHOWNOACTIVATE`), z-ordered directly under the Studio
  window, re-exposed and repainted while covered. Settings comes forward (`WindowPresence.bring_forward`: native
  front, Qt raise and activate, one more repaint) only when the Studio window is destroyed, after its queued hide; at
  once when the window's retirement fails or there is no window. The former reveal raised and activated Settings over
  the still-shown application-modal window: Qt handed the blocked Settings' activation back to the modal Studio
  (`QWindowsContext::handleFocusEvent`), so the windows swapped twice (the operator's "double flicker"; the 8 Nov
  field log shows the Studio still foreground and active right after a reveal that ran `SetForegroundWindow` on
  Settings). `tests/test_studio_exit_single_transition.py` records the sequence on the real SettingsDialog.
- **Reveal re-exposes (layered window).** Settings is frameless and translucent, so Qt presents it as a layered window,
  which never receives `WM_PAINT`; Qt exposes it only from a show it initiated, and `WindowPresence` shows it natively.
  Without help the revealed window stays *not exposed* to Qt: it accepts input but never repaints (the 6 Nov "frozen and
  unclickable" stall: saves logged for 25 s after a clean reveal). `reveal` therefore follows the native show with
  `RedrawWindow(RDW_INVALIDATE | RDW_ALLCHILDREN | RDW_UPDATENOW)`, which makes Windows send the missing `WM_PAINT` so
  Qt exposes and repaints; the reveal log line carries `exposed=`. `tests/test_studio_exit_repaint.py` guards it.
- **Post-close input record (one-shot).** The 6 Nov 21:56 report was a UI frozen after closing a Studio that
  recovered by itself after ~18 s, with the process idle and Settings revealed `exposed=True`. Qt's own state
  cannot reproduce it: an offscreen-QPA probe with a real application-modal `StudioWindowSurface`, closed by a click
  on its Close button, leaves Settings active, unblocked and taking clicks. So each reveal arms
  `presence.RevealWatch`, which logs `[STUDIO] after reveal +N ms ...` lines:
  - Qt's and Windows' window state (modal, focus, active, mouse grab, foreground, capture, `WS_DISABLED`) at the
    reveal and when the Studio window is destroyed;
  - up to 12 native activation, button and key messages, with the window Windows sent each one to;
  - the first input Qt delivers to Settings, and how long after the reveal it arrived.

  It removes its filters at that first input (once Settings has painted after it), when Settings is hidden, closed or
  destroyed, when Settings is concealed for the next Studio, or 60 s after the reveal, so nothing runs at rest; a reveal
  of a Settings that is not shown arms none. (12 Nov, plan 1D.0: a record armed over a never-shown or closed Settings
  lingered until its 60 s limit and logged its expiry in whatever ran next, a later test's drag included.) Its Qt filter
  sits on Settings' own window, never the application. An application-wide Python filter is handed every Qt Quick item
  an event visits, and wrapping items PySide had not wrapped yet deleted a live Studio item in a later test (7 Nov).
- **Repaint at the reveal (7 Nov, moved from the plan).** The 6 Nov 21:56 freeze was the third round: 5 Nov (`da1b86fb`)
  fixed a real deadlock with real-Studio tests; 6 Nov (`583401bd`, "re-expose so the layered window repaints") was
  proven only on a bare stand-in window and the freeze returned that night. The 7 Nov field log (operator's source run)
  of the 02:00:08 close (Neon Lake) showed Settings revealed, active, enabled and exposed, the first click delivered to
  Settings at +853 ms, and **no Expose, UpdateRequest or Paint since the reveal** (the 01:56:26 close painted at +80
  ms). Cause: Settings is a layered window, so the `RedrawWindow` re-expose produces no `WM_PAINT`, and when nothing
  else dirtied Settings Qt scheduled no repaint: the screen kept the pre-Studio picture while clicks changed state
  underneath. Remedy: `WindowPresence.repaint_revealed` asks Qt itself to repaint Settings at the reveal and again when
  the Studio window is destroyed; the watch records Settings' first Expose, UpdateRequest and Paint after the reveal,
  stays armed until the first Paint after the first input and logs `qt_exposed` ("repaint since reveal: none" is the
  takes-input-but-never-repaints signature). Acceptance needs a field log and a fix proven on the real SettingsDialog
  path, never a stand-in only. Also read from Qt 6.11's source: hiding the modal window unblocks Settings before the
  native hide, and while Settings is still blocked, focus given to it is handed to the modal window (`handleFocusEvent`)
  and the blocked window is natively `WS_DISABLED`.
- **Never hide the window from Python.** PySide holds the GIL through `QWindow.hide()`, and Qt's threaded render
  loop waits inside it for the render thread, which runs the viewport's Python (render-node release,
  `sceneGraphInvalidated`) when the non-persistent scene graph is invalidated: calling it from Python deadlocked the
  app with Settings concealed. `StudioWindowSurface.retire` queues the hide (and `deleteLater`) to the event loop,
  which runs them in C++ with the GIL released. The same rule holds for any other call that makes the GUI thread wait
  for the render thread.
- **Lifecycle record.** `[STUDIO]` INFO lines always reach the main log: open, shown, presented, Settings concealed,
  every commit / undo / redo, mode switch, failure, the close request with its path (flushed to disk before any
  teardown), each retirement step and the Settings reveal. `--studio` adds the `screensaver_studio.log` sidecar
  (`Docs/Guides/Logging_Guide.md`).

## 5. Tools

`tools/spectrum_studio_replay_budget.py` measures the Spectrum Studio's GUI-thread evaluation cost frame by frame after
mode-owned commits, undo, seeks and an engine-owned landing at the end of the longest shipped clip, checking every
landed frame against the production replay (`--budget 0` measures the former one-evaluation replay).
`tools/studio_clip_loop.py` searches, bakes and measures a clip's loop (`tools/build_studio_clips.py` builds the shipped
clips with it; `--check` verifies them); `tools/studio_clip_loop_report.py` measures the seam of the shipped clips
(sample step, RMS, spectral flux, beat grid, against a hard cut of the same loop and the former clips);
`tools/studio_clip_loop_wrap.py` drives every Studio's evaluator through a clip's wrap on a fake transport clock and
measures the frame-to-frame step of the mode's state across it against the steps around it and against the former
restart at zero (no window, no renderer); `tools/studio_clip_length_cost.py` measures what a longer clip costs (size and
each worker's time). `tools/waveform_studio_capture.py` renders any registered Studio (`--mode`, Waveform by default)
through the hidden `HiddenStudioSurface` against an in-memory store (nothing is saved), writing one PNG per workspace
plus frame and evaluation timings. It never shows a window. Command examples live in `Docs/Reference/Harness_Index.md`.
`tools/studio_shape_capture.py` renders a mode's shape instruments the same hidden way, driven by real mouse events: the
instrument alone and at twice its pixels, at rest, hovered, held mid-drag (before release), selected, a lane's strength
held and the add hint, and the whole Studio at rest and mid-drag, under any theme and device pixel ratio (a
material theme is laid over Settings' own material stand-in, since a hidden surface has no desktop behind it).

## 6. Adding an adapter

1. Read `Docs/Guides/Visualizer_Change_Checklist.md`; the canonical control registry
   (`core/settings/visualizer_mode_settings.py`) stays the value and range authority.
2. Implement the adapter in `ui/studio/<mode>_adapter.py` on the mode's production logical owner; framed 3D modes reuse
   `ui/studio/framed.py` and the shared framed camera (`core/settings/framed_camera.py`). Its schema is its page table
   (`pages.Layout`) and the shared translator behind it (`spec_properties`, §3 "Spec controls") with the mode's icons
   and own rows, plus its extra rows; never a copy of the control loop.
3. Register one line in `ui/studio/registry.py`.
4. Add the coverage, parity and Settings round-trip tests; render evidence with the capture tool.
5. The mode's builder is `build_studio_owned_mode_ui` with one plain sentence; `tests/test_visualizer_studio_parity.py`
   must pass for it (a control with no Studio home is a missing instrument to build, never a Settings section).
