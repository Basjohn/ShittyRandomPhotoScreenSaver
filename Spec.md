# SRPSS Specification

Canonical durable architecture and product-behavior contracts. [Current Plan](Current_Plan.md) owns sequence under the
[live plan policy](Docs/Guides/Documentation_Maintenance.md#live-plan-and-task-checklists); durable
regression/failed-method history belongs under `Docs/Historical_Bugs/`, while ordinary chronology belongs in source
control.

Leads start with the [Orchestrator Handbook](Docs/Guides/Orchestrator_Handbook.md#start-here).
Read the section of your subject. [Index](Index.md) finds a page by the question you have, and
[Contracts](Docs/Contracts.md) says which module owns what.

## Product priorities

1. visualizer fidelity/reactivity;
2. lifecycle/resource safety;
3. frame pacing/perceived continuity;
4. multi-display correctness;
5. bounded resources;
6. CPU/task efficiency;
7. average FPS;
8. elegance.

Do not improve counters by reducing authored cadence, visual quality, overlay behavior or topology support.

## Platforms

Windows is the reference product (`.scr` modes, installer, secure-desktop helper, WinRT media, WASAPI). Linux runs the
same source: per-OS data roots come from `core/platform_paths.py`, Windows-only features present as unavailable there,
and Windows behaviour never changes for Linux. Rules: [Linux Compatibility](Docs/Guardrails/Linux_Compatibility.md);
live work: `Linux_Plan.md`. The native core also requires best-effort Linux compatibility through bounded platform
ports, sharing the Qt/QRhi renderer. Windows remains independently buildable and runnable at every merged checkpoint,
including interrupted Linux work; environment/artifact isolation and regression gates are binding in the Linux
guardrail. `Linux_Plan.md` owns the detailed port, Debian WSL2 verification and Linux package-format work;
`Current_Plan.md` owns its priority; bounded source findings and environment limits live in
`Docs/Historical_Work/Linux_Native_Core_Investigation.md`. The per-profile Linux payload is the shared distribution
source, not another renderer. Compile, runtime and physical-desktop evidence remain distinct.

## Accepted runtime presentation

```text
Python / QWidget application shell
-> Settings / persistence / providers / media / orchestration
-> logical runtimes + models
-> bounded presentation state
-> one standalone threaded QQuickWindow per selected physical display
-> one retained Quick scene + the native core's inline scene-graph items (custom GL/Vulkan drawn in the core)
```

Hard: one accelerated runtime surface per selected display; standalone `QQuickWindow`, never `QQuickWidget`; threaded
Quick scene graph; Settings may remain QWidget; business/runtime ownership remains Python; transition+visualizer drawing
remains the native core's items inline in the one Quick scene; no permanent old/software presenter fallback.

The Visualizer's audio capture, DSP and logical tick run in one engine worker process, on every platform by default;
the main process presents its frames from shared memory. In process is the bounded fallback and the `--viz-in-process`
diagnostic control; automatic fallbacks log their reason, and capacity-contract violations stay terminal. Measured and
accepted on Windows; on Linux run only under WSL2, a physical desktop and PipeWire unproved. Contract:
`Docs/Contracts.md` "Process path".

The exact PySide6/Qt runtime pin is owned by `requirements.txt`; the native SDK/private headers must match it.
Vulkan (the native core) is the default production graphics API
(`Docs/Future_Work/Native_Core_P3_Decisions.md` D10); OpenGL is the user's alternative and the Windows startup fallback
described below. The OpenGL backend requests OpenGL
4.6 Core and uses GLSL 460 core. The existing render-context initialization boundary records actual
GL/GLSL, vendor, renderer and required capabilities, and rejects unsupported contexts. Validation is scoped to
context lifetime, with no steady-frame driver queries. The accepted swap interval remains zero.
Maintained render/capture diagnostics reuse `rendering.quick.bootstrap`; owned offscreen shader contexts request
and validate the same floor.

Graphics backend selection happens once, at start-up, in `rendering/quick/bootstrap.py`, before any window exists. On
Windows, a Vulkan start that cannot load the native core or create its instance runs on OpenGL at once and logs
CRITICAL; the next start asks for Vulkan again. Only a Vulkan start that could show no picture (a window that could not
be hosted, a process that died before its first frame) sends the next one to OpenGL, which logs ERROR with the reason;
the start after that tries Vulkan again. No failure ever writes the setting. There is never a fallback in a running
process: a failure of the running backend logs critical and quits. Linux preserves the selected API and refuses missing
native support, failed Vulkan instance creation or window hosting through the existing quit owner; it never accepts an
API switch or photo-only degraded path as native success ([Linux
compatibility](Docs/Guardrails/Linux_Compatibility.md#6-rendering)). The backend asked for is the Settings → Display →
Quality → "Graphics Backend" row (Vulkan, OpenGL; Vulkan by default) on `display.render_backend_mode`
(`core/settings/render_backend.py`), read once by the bootstrap at the product start; `--graphics-backend=<name>`
overrides it for one start. A change applies at the next start, never in a running process, and the row says so; when
this start fell back to OpenGL the row shows the reason, and Settings says so in its title bar, never the photos: a
click there leads to the row (`ui/settings_opengl_note.py`). A profile from before the row existed (its `opengl` was a
repair, not a choice) reads as the default once and is stamped. The key is per machine and never travels in an SST
transfer.

The native core's current ABI is owned by `native/core/src/abi.h`. It probes `VK_EXT_mesh_shader`, reports it in the
device facts and draws mesh-shader passes (`Docs/Tasks/Design/N6_7_Mesh.md`; first used by Waveform's floor stones), and
it recovers from device loss on Qt's threaded render loop.

Native program, shader-interface, target, mesh/buffer, compute and post-stage contracts are in
`Docs/Future_Work/Native_Core_P3_Decisions.md` D12–D17. `Docs/Tasks/NativeCore.md` and `NativeModes.md` own their
remaining admission, performance and rollout gates; the decisions document routes the retained proof and research.

Wallpaper lookahead uses bounded source batches in the supervised speculative image worker. The parent caches only
display-ready derivatives; requested images retain their separate foreground worker and authored quality settings. The
construction, generation and shared-memory ownership contract lives in `Docs/Contracts.md` → Wallpaper image cache and
prefetch. Display quality uses the canonical `display.resample_filter` choice (Smooth, Hamming or Lanczos) with
independent downscale sharpening. Every choice supports bounded lookahead with foreground-identical pixels. Processing,
one-way migration and quality/cost measurements live in `Docs/Reference/Image_Quality.md`.

## Build control and products

**Who builds what.** Agents edit and review build source and read reports. Native modules are built on GitHub only
(`tools/build_runner.py --mode github --run --select <jobs>`, the lead's standing authorization); native compilation
never runs locally. Frozen products (saver, Dashboard, installers) are built on GitHub only, on the operator's word; the
one local build left is the operator's own Reddit Helper. Publication and live or load runs need the operator too.
Builders do not dispatch builds. `Docs/Guides/Python314_Cutover.md` owns interpreter and toolchain details,
`Docs/Guides/GitHub_Remote_Build.md` the remote build, its checks, output and installers.

**Products.** Screensaver and Dashboard each have an installer; what each is and does is described once, in
`core/product.py` (Contracts, "Products"). The Screensaver compiles once and publishes the same binary as the saver and
as `SRPSS_Screensaver_Diagnostic.scr`: the file's name alone selects the diagnostic flavour
(`core/build_profile.py`; operator, 10 Oct), which opens a terminal only with `--debug`. The Linux Dashboard is built on
a GitHub runner; the Linux Screensaver is never built. Dashboard has its own Settings profile and shares the data root.
Credentials are protected by `core/windows/dpapi.py` (Windows DPAPI; Linux Secret Service, the purpose authenticated, a
locked keyring refused without prompts). Themes and presets stay loose, editable files. The frozen package keeps
`PySide6.QtOpenGL` and `Qt6OpenGL` (the QtQuick binding depends on them); any new dependency cut needs a fresh build
report and runtime acceptance of the affected surface. Installed acceptance does not block source work.

## Retired presentation architecture

The legacy `DisplayWidget` / QRhiWidget / `GLCompositorWidget` physical path is retired. The accepted Quick runtime is
the sole production presentation authority; the old path is not rollback architecture, a facade, test convenience or
fallback. Caller-dead residue is cleanup debt and must not be rebuilt merely to satisfy stale tests.

The Quick runtime is the sole production owner:

```text
selected display
-> one QuickDisplayRuntime
-> one display-owned WidgetRuntimeManager
-> canonical capability/ordinary-instance resolution
-> existing neutral runtime/service leases
-> stable family presentation models
-> QuickSceneController
-> retained family items
```

Do not run old/new production runtime managers in parallel or restore the deleted physical presenter/backend.
Preserve semantic cardinality. Ordinary committed Visualizer viewport extent remains authoritative outside CUSTOM
and the temporary CUSTOM working override wins only while editing. Surviving compatibility and persisted-schema
migration bridges are architecture (`Docs/Architecture/Persisted_Input_Compatibility.md`: user-data protection,
horizon-gated).

## Settings state

`SettingsManager -> JsonSettingsStore -> OrderedSettingsPersistence` is the one settings authority: meaning and
publication, the in-memory state, the writer thread. `Docs/Architecture/Settings_Architecture.md` owns the rules and
names the test that holds each. What the product promises:

- **A change pays for what it changes.** A preset or mode click, a Save or a Studio edit costs its own mode's keys,
  however many modes, primitives and controls exist. Each hot path has a counted cost contract.
- **Stored values are read-only** and handed out without copies; a write that changes nothing stores and publishes
  nothing.
- **A key is declared once**, with one canonical default. Models, Settings and Studio rows, Custom and presets come from
  the declaration.
- **A profile is never lost to an upgrade.** Old input is migrated only where it is loaded, by
  `core/settings/visualizer_migrations.py` for the Visualizer and `core/settings/json_store.py` and
  `core/settings/legacy_setting_aliases.py` for profile folders and other keys, never on a
  later path. Visualizer input that cannot be migrated is set aside and Settings says so once
  (`Docs/Architecture/Persisted_Input_Compatibility.md`).
- **A crash never mixes revisions** across the profile's owner files
  (`Docs/Architecture/Settings_Bucket_Persistence_Contract.md`), and no settings file is read or written on the GUI
  thread once a window shows.

## Settings themes / native backdrop

One **Appearance Theme** (`.srappearance`) sets the Settings window and the widgets together (`[~]`): one list on the
Themes page, one stored choice (`appearance.selected_id`), favourites first, older profiles converted once without a
change of look. Compiled Default Dark is the unconditional no-file fallback. A theme may ask for `off`, `acrylic`,
`glass`, `frosted`, `mica` or `smoked`; its name ends with that material's tag and its ID holds none (operator,
8 Nov: one material per theme, window and cards alike). The shipped documents are their own source and the folder owns
membership. A user's own themes lie in `%APPDATA%\SRPSS\themes`; installers replace the shipped ones and never empty the
folder. Light palettes use a reversible font-weight step that keeps the user's stored font. Settings disclosure rails
follow the real widget hierarchy. Widgets → General → Appearance owns Show Glyphs and Show 3D Control Hints (on by
default: artwork in eligible bordered 3D views for one five-second hover, never restarted by a menu or Ctrl).
Contract: `Docs/Architecture/Settings_Theme_Architecture.md` (themes, files, native
backdrop, painting).

## Guided Setup / Quick Start

With no picture source Settings opens Guided Setup after its show, always; closing without a source is refused. Quick
Start reruns it by hand. It edits a draft: nothing persists until Finish (or Keep Changes when leaving early). Its
Arrange step, and Settings → Layout's, draw the saver's own geometry and admit no provider, scene or audio runtime.
Contract: `Docs/Contracts.md` "Guided Setup / Quick Start ownership"; product detail: `Docs/Reference/Guided_Setup.md`.

## A saver without a picture

A start whose sources bring none (online sources and no network, or folders of files that cannot be read) never leaves
the desktop on show: the displays go dark, the widgets come, and one line low on each display says what it waits for,
after 2.5 s. The first picture, from a later refresh or from sources changed meanwhile, comes at once, beneath widgets
that stand still, and takes the line with it. Owners: `engine/picture_notice.py`,
`StartupReveal.go_without_a_wallpaper`.

## Runtime Widget Themes / semantic visuals

The Widget Theme is the widget half of the selected Appearance Theme. The Themes page's Style Overrides has a row for
each shared surface (Cards, Card Borders, Headers, Media Bar, Settings Window) with colour, surface and opacity, and
Card Border Width: a colour edit makes a working copy of the theme, everything else is the user's own value on top of
it, one key and one Undo step a control. Reset All Colours to Theme asks first, is one Undo step and never runs at
startup. Card Border Width has one resolver (`core/settings/default_contract.py::resolve_card_border_width_px`, 0-12 px,
fractions kept). Visualizer-authored colours stay outside theme authority. Card surfaces (Theme, Normal, Acrylic, Glass,
Frosted, Mica, Smoked; a widget's own `surface_material` wins) are drawn over one per-display backdrop of the
already-drawn frame: `Docs/Architecture/Card_Surface_Materials.md`, which keeps the rejected card-material experiment of
September as rejected. Theme publication validates the C++ QObject of each registered root and prunes stale wrappers.
Immutable application assets are Qt resources. Their canonical sources live under `ui/assets/`, grouped by ownership;
`ui/resources/assets.qrc` embeds ordinary fonts, UI icons, branding and widget imagery under `:/srpss/...`. Qt image
APIs use that path; QML uses `qrc:/srpss/...`. Consumers must not resolve install directories or extract resources back
to disk. Frozen products do not ship duplicate loose imagery.

Guided Setup previews have one separate `onboarding_assets.qrc`, registered on the first explicit asset request. The
split follows measured import cost of the consolidated resource family; importing Settings/onboarding helpers must not
register the preview pack. The selected pinned PySide toolchain compiles `assets.qrc` and `onboarding_assets.qrc` to raw
binary `assets.rcc` / `onboarding_assets.rcc` via `rcc -binary`. Build Foundry and the standalone product workers own
content-based regeneration and provenance. Runtime registers the ordinary binary pack with `QResource` at the
resource/UI boundary and registers the onboarding pack lazily. Existing `:/srpss/...` and `qrc:/srpss/...` identities
are invariant. Frozen products package the `.rcc` files as data and must not rely on generated Python resource modules
or loose-image fallbacks. Generated `.rcc` packs/provenance are reproducible build products and stay opt-in for GODZIP
transfer. The `.qrc` manifests are the GODZIP handoff authority for resource membership and aliases; canonical
`ui/assets/` sources remain local and are intentionally hard-excluded from normal GODZIP transfer. Legacy generated
Python QRC modules are retired rather than retained as fallback. Themes, presets, user content, caches, credentials and
replaceable notification/Jedi sounds retain filesystem ownership. Installer artwork is a compile-time Inno Setup input,
not loose runtime imagery.

Qt Multimedia and the FFmpeg it needs are in no product: the app's two sounds (a new mail, Jedi Mode) play through its
own audio core, `core/audio/app_sounds.py` with the module `_srpss_app_sound`, and only in an app that somebody has
started ([who may open a device](Docs/Future_Work/ShittyMusicPlayer/08_FFmpeg_Leaves.md#who-may-open-a-device)).

Clock named-zone authority is `PySide6.QtCore.QTimeZone`, already present through QtCore. SRPSS must not bundle
`pytz`, `tzdata`, or a loose world `zoneinfo` tree merely for Clock display. Local detection uses Qt's system timezone
identity rather than offset matching; the bounded Settings/Onboarding catalogue, explicitly persisted SRPSS aliases,
DST-aware current/future conversion and explicit `UTC±hh[:mm]` values remain supported. On Windows Qt maps the native
Windows zone through its built-in IANA/CLDR mapping; obscure historical-zone fidelity outside the SRPSS-authored
catalogue is not a reason to ship a second global timezone database.

## Capability / ordinary instance state

Family activation/deactivation is different from ordinary instance ON/OFF. Capability deactivation preserves detail
settings and suppresses family-exclusive ownership; ordinary `enabled=False` is the casual per-widget off state inside
an activated family.

CUSTOM X and layout-slot replay may change ordinary ON/OFF only. They never activate a deactivated capability/family.

## Import dormancy

Common Quick scene/host imports must not eagerly import inactive family business/runtime/backend trees. Family
implementation resolves at actual family caller/activation. Static presentation-only registry metadata is fine.
Common Quick import must not bootstrap provider/controller/runtime/backend singletons.

Lazy Settings family bodies follow the runtime families' lifetime discipline (`Docs/Contracts.md`, "Lazy
Settings-section lifetime").

## Shared 3D rendering foundation / dormancy

Usu character authoring material is local, under `assets/usu/` (its `README.md` holds modelling and approval notes); it
admits no runtime feature.
SRPSS already has a bounded **real-3D foundation inside the accepted Qt Quick scene**; future 3D work must inspect and
reuse/extend this foundation where appropriate rather than creating a second renderer stack.
Shared mesh, reflection and scene/post resource ownership, immutable storage, multi-bind and state restoration are
detailed in `Docs/Reference/Scene3D_Resources.md`.

**3D presentation is SDR-only.** Do not add an HDR swapchain, HDR metadata, HDR display/output mode, HDR Settings
surface or HDR-specific tone-mapping pipeline. Higher-precision internal render targets are admissible only when a
concrete effect needs numerical headroom; they remain an implementation detail and resolve into the canonical SDR
Qt Quick presentation path.

Current proof points:

- `rendering/quick/transitions/implementations/block_spins.py` is a lazy Quick value owner that builds the BlockSpin
  effect's real mesh geometry, depth-tested pass and source/destination textures as scene values
  (`rendering/quick/transitions/native_scene.py`) for the native core to draw;
- `rendering/gl_programs/blockspin_program.py` is the OpenGL-free authored mesh/shader contract and already demonstrates
  3D positions/normals/UVs, transformed normals and bounded directional/specular treatment;
- `rendering/quick/visualizer/implementations/` holds each Visualizer mode's value owner (layout, shader levels,
  settings values), resolved lazily by `rendering/quick/visualizer/native_route.py`; the native core draws every mode
  and no Python GL draw path remains;
- `core/settings/visualizer_mode_registry.py` already defines the presentation-policy vocabulary including
  `CARD / CARD_INTERIOR` and `FRAMELESS / VIEWPORT_RECT`; the frameless geometry/clip path is covered by
  `tests/test_qtquick_visualizer_geometry.py`;
- `tools/gl_reference/gl_resources.py` owns bounded context-local shader/program resources for what still draws with
  Python OpenGL: labs, reference tools and tests. A product mode or transition has its resources in the native core.

This is a **substrate**, not a general-purpose scene engine. Reusable low-level primitives may include static
mesh/buffer ownership, small aspect-correct projection/MVP helpers, GL resource lifetime helpers, safe depth-state
composition and presentation-neutral direction/light math. Feature semantics remain local: deformation fields, fracture
logic, material identities, audio mapping, per-effect physics/easing and authored visual behavior do not move into a
generic 3D framework merely because two features both contain Z coordinates. A shared primitive the roadmap plans to use
(step 10's primitives, the Usu Moonscape foundations) may be built before any transition or mode consumes it: it
is proved by its own focused tests, offscreen renders and measurements, and costs nothing until something activates it.
Never design or ship an effect around a primitive merely to give it a consumer. What stays forbidden is abstraction
nothing on the roadmap needs.

3D work inherits the existing clock rule. `VisualizerLogicalRuntime` remains the mode-general authored Visualizer clock;
a mode-owned logical/frame runtime may produce compact 3D state, but render refresh never becomes simulation cadence.
Transitions similarly consume their one canonical monotonic run rather than creating an effect-local clock.

**3D dormancy is mandatory for meaningful cost.** If every admitted mode/effect that needs additional 3D machinery is
dormant, the project must not keep 3D-only shader programs compiled, meshes/VAOs/VBOs allocated, effect-specific GPU
resources retained, depth-specific per-frame work running, workers alive, or a separate 3D cadence ticking. Heavy
implementation modules resolve at the consuming renderer boundary and context-local assets retire with that renderer or
context. There is no background "3D subsystem" owner.

Cheap/import-safe pure math, immutable types, tiny contracts/helpers and canonical catalog metadata may remain shared or
eager when their cost is effectively nil and doing so prevents duplication. Dormancy protects meaningful work/resources;
it is not a requirement to hide zero-cost helpers behind artificial import machinery.

**Framed 3D Visualizer camera is a reusable opt-in capability, not a separate camera system per mode.** Neon Lake
(`shockwave_grid`) establishes the accepted direction: fixed ordinary card/border, bounded orbit/pan/zoom *inside* its
clipped viewport, one canonical persisted presentation-view owner separate from artwork and Edit/CUSTOM stage geometry,
near-plane-safe projection and composition-aware limits. Framed presets may supply validated starting-view metadata to
that owner on explicit preset selection; ordinary hydration/resume preserves the live pose. Extruded Bubble, Waveform
Ribbon and Concrete Rain use that same capability (`framed_camera` on the mode's descriptor). Individual framed modes
choose their own safe bounds/pivot/fit; this does not change the unframed Voxel Sphere (`sphere`) or Extruded Spectrum
(`extruded_spectrum`) controls. Do not clone Neon Lake's special-case bounds or create an independent controller,
gesture timer, view-pose persistence schema or per-mode GPU camera owner. Large and small card pixels/DPR require
deliberate fit, LOD and glow-footprint validation, not a global bloom boost.

**Consumer-driven prerequisites:** a framed mode consumes only the shared work its own materials demand. Shared work
stays import-safe/dormant for nonconsumers; ribbons/volumes are not blanket prerequisites. `Current_Plan.md` owns active
sequencing/acceptance, `Future_Work.md` routes deferred consumers, and `Docs/Reference/Scene3D_Resources.md` /
`Docs/Reference/Visualizer_Reference.md` own shared contracts.

**Extruded Bubble** (`extruded_bubble`) is its own mode with its own population, evolution, settings and frame runtime
on the sole Visualizer clock; original Bubble stays independent and is its minimum response-scale reference. What it
promises:

- It is reactive both ways: large bodies breathe clearly downward in soft passages and hold body through loud ones; in
  idle everything settles slowly to a gentle resting state, without an idle oscillator, while bubbles keep being born,
  travelling and leaving. Free bead chains fade out in idle and back in with the music.
- One emitter authority lights medium, glows, glints and rays (Surface or Deep). Lighting Coverage BEAM (the accepted
  stylized look, the default) and SCENE (physical) are two explicit choices, never a fallback; no preset is migrated.
- The world is physical: a fixed tank; the camera never moves or re-populates it and stays inside the water. Pops are
  gentle opacity fades.
- Perspective is the only projection of every framed 3D mode (operator: Orthographic was killed).

Target and acceptance: `Docs/Reference/Extruded_Bubble/Target.md`, the builder's page `README.md` beside it; measured
failures (history): `Docs/Historical_Work/Investigation.md`.

Future 3D modes and effects begin by inventorying the files above, then add the smallest missing substrate the vertical
feature needs. Do not copy Block Spins' transition-specific projection, or distort a helper to claim reuse.

## Ordinary widgets

Ordinary CUSTOM semantics are divided between family-owned retained QML paint/reflow and the shared session-owned
Edit/persistence path. A semantic child-role list declares stable identity and real paint targets, not live
normalization values, visibility or provider snapshots. The selected Edit delegate resolves the current family-owned
normalization and paints through the actual retained transform/clip chain; a change in size or readiness must not
replace a selected role delegate. Repeated content exposes meaningful editing units, not overlapping per-primitive
handles: System Stats uses header, top separator and one complete metric stack; Friend Pulse uses grouped row/grid
representatives. No parallel geometry owner, polling, normal-render Edit observer or per-pointer Settings writes are
allowed.

Gmail and Reddit/Reddit2 expose widget-wide semantic columns (reorder, start, width, truncation), kept through
Save/Cancel, Undo and layout slots. `Docs/Guides/Custom_Child_Geometry.md` owns the contract.

```text
provider/backend/runtime/cadence/actions
-> stable presentation model/state
-> retained Quick pixels
```

The families' runtime owners are deliberately heterogeneous (`Docs/Contracts.md`, "Ordinary widgets"); do not create
services or managers for naming symmetry. Achievement Pulse's **Progress Pulse** is one presentation edge when the
Total rises (2 s build, 3 s decay, QML only) and **Shelf Style** a presentation-only alternate. Friend Pulse has no
Steam chat or message backend. All Feeds cards share one refresh interval, each source on its own slot of it
(`Docs/Reference/Feeds.md`).

App volume is a Media-dependent accessory, not a widget family: an external lane to the right of the Media card inside
the same root, sharing its geometry, lifecycle and display route. Corner and wheel resize scale both; Media's width
extent reflows only the card, its height also the volume track; the card shadow stays card-wide. On by default, it
exists only while Media and the provider's app volume are effective. An independently movable volume, or volume back
inside the card, would be a new explicit feature (`Docs/Contracts.md`, "Scene-local accessory lane").

Reddit acquisition and independent Reddit 1/2 setup are owned by
[`Docs/Reference/Reddit.md`](Docs/Reference/Reddit.md). Arctic Shift is the canonical default provider for new
profiles; explicit saved provider choices remain respected. The existing provider, reservoir and SettingsDraft
owners govern transport, last-good content and setup edits; no automatic provider substitution is introduced.

### Last-good cache / freshness policy

For network features with a durable cache, freshness decides whether a refresh is due and whether the card says stale;
it never expires content. Rules: `Docs/Contracts.md`, "Last-good cache / freshness".

## State / actions

Ordinary widgets support optional **Widget Glow on Hover** and **Widget Glow on Click** under Display -> Interaction.
One shared swatch inherits the active Widget Theme's `card.border` semantic by default (`input.widget_glow_color=null`);
an explicit RGBA choice persists until **Use Theme** clears it. `input.widget_glow_intensity` is the canonical 0-100%
opacity scalar (default 100). `input.widget_glow_distance` is the canonical 6-48 px halo travel/spread scalar (default
14 px; the former analytical extent was fixed at 12 px). Both project once with the other immutable input options.
Existing interaction/Ctrl/context-menu admission gates the shared retained glow. Hover uses the existing passive hover
edge: it fades in, settles with no running animation while hovered, and only begins a gentle fade when hover ends.
Admitted discrete presses select the last-clicked ordinary card or retained Visualizer without consuming its semantic
action; that click glow remains settled until a later admitted press selects another target or empty space, then fades
out. The retained Visualizer uses the same primitive only while its real card/frame shell is rendered.
`cardShellEnabled` is the single glow-eligibility truth for ordinary widgets and the Visualizer: frameless presentations
(including Voxel Sphere (`sphere`), frameless Clock, Media, Reddit, Weather, or any future shell-less family) receive no
hover glow, no click-glow target and no Jedi Mode trigger. Losing the shell clears any retained click selection. Only
state edges trigger finite Quick animations; there is no new poller, timer, worker, independent frame loop or visualizer
clock. Runtime theme colours resolve with the existing generation configuration.

**Window Motion** (Display -> Interaction, its own group below Interaction; `core/settings/window_motion.py` owns the
keys and their repair): **Fade Settings And Studio Windows** (`ui.window_motion.fade`, default on), **Slide Settings
Into Place** (`ui.window_motion.slide`, default on) and **Slide In From:** (`ui.window_motion.slide_from`: `left`,
`right`, `top`, `bottom`; default `top`; enabled only while the slide is on). A stored value outside that set reads as
the canonical default. They are user settings (Revert Changes counts them) read at each open, swap and close edge, so no
live apply exists. They cover motion only: with both off, Settings and the Studio show and close as before. The Studio's
content-ready reveal is not one of them: it is always on (`Docs/Reference/Visualizer_Studio.md` section 4, Lifecycle).
The Studio's fades are `Docs/Reference/Visualizer_Studio.md` section 4. **Settings' motion**
(`ui/settings_window_motion.py`, owned by the dialog; the slide's path and edge choice are pure, `ui/window_motion.py`)
is read at its first show and at each close. While Fade or Slide is on, Settings sets `DWMWA_TRANSITIONS_FORCEDISABLED`
before its first show. **Fade:** Settings fades in over 600 ms (ease-out cubic) from its first show through the window's
own opacity (a layered window: each step changes only the blend constant) and takes input from its first frame. An
interactive close (the title bar's close, Esc or Enter, a native close such as Alt+F4) runs its prompts first, then
fades out in 80 ms with input swallowed and closes past the fade; a programmatic close (the terminal exit, an aborted
session, Run, the wallpaper seed's retried close) cuts as before, and one arriving during a fade-out ends it at once.
However it closed, the hidden dialog is back at full opacity and a later show runs its motion again. **Slide** (Windows
only): Settings enters from off screen past the chosen edge of the display holding its settled rect, 450 ms ease-out
(cubic) to 10 logical px past that rect along its travel, then 150 ms ease-in-out back: 600 ms, together with the
fade-in. An edge shared with another monitor uses the nearest free edge (the opposite one, then the nearer of the two
perpendicular ones); a display enclosed on all four sides, a Settings reaching onto another monitor, or a maximized
Settings gets no slide. The overshoot never leaves that display (it shrinks where Settings sits within 10 px of the far
edge), so no part of the path crosses another monitor or a DPI boundary. Input is taken throughout; a press anywhere on
Settings (a drag, a resize grip, the maximize button, a click) or a maximize settles the slide at once, before it is
handled, so every gesture starts from the settled rect; a move from elsewhere is overridden, and the slide always ends
on the settled rect. While Settings slides, what is placed from its rect uses the settled one: the geometry a close
saves and the Studio's anchor; the open's popups (the no-sources prompt) run once the open's motion ends. The Studio
conceals Settings only once its motion settled (a running fade-in or slide ends at once at full opacity and the settled
rect), so a Linux soft-hide saves and restores the final state. Linux: X11 with a compositor fades; Wayland fades where
the compositor honours window opacity, else Settings shows and closes at once. No slide and no slide controls: Wayland
clients cannot place a window, and X11 desktops animate a map themselves with no portable way to turn it off.

Producers integrate work then publish coherent accepted current state. Presentation consumes bounded latest state with
generation/request fencing. No producer wait for paint, paint acknowledgement, FIFO render backlog, catch-up replay or
display-rate division of authored cadence.

```text
QML semantic action
-> Python action owner
-> business side effect
-> accepted current state
-> presentation
```

QML does not persist settings or directly invoke providers/backends.

Context menu **Images → Save Image** (alongside Previous/Next Image) is always offered (checking each image's source per
open would be extra work). The engine copies the file it already has for the display that was right-clicked, byte for
byte, with one I/O-worker `copy2` (`core/sources/image_collection.py`): into the Sources "Save All RSS Images To Disk"
folder when the user ever chose one, else `Pictures/SRPSS Collections`. The first save there adds that folder to
`sources.folders`; the engine marks this one write as its own so the running sources and prefetch are not rebuilt (the
image is already in rotation). No timer, poll, extra size or cache change is involved.

**What the right-click menu holds.** Its rows and their order are one table, `core/settings/context_menu_rows.py`:
Images | Change Transition, Change Visualizer, Select Preset, Select Layout Slot | the card's own Settings (over a
card), Settings, Edit Widget Layout (Save, Cancel and Reset while editing), Pause | Background Dimming, Interaction Mode
| Exit Screensaver. Settings → Layout → Context Menu turns each row on or off; `input.context_menu_hidden_rows` stores
the ids turned **off**, so a row added later shows by default and an unknown id is kept.
`build_quick_context_menu_entries` is the one composition: a hidden row leaves no entry and so no action to ask for, a
submenu with nothing to pick is left out, a separator stands only between two sections that show something, and with
every row off a right click opens nothing. Keys, glyphs and action owners do not change. The preview beside the
checkboxes paints the same entries: both sides take the settings' share of the facts from
`rendering/quick/context_menu_facts.py`; it holds no action.

- **The card's own Settings** ("Weather Settings") stands right above Settings while the menu was opened over a card,
  and opens Settings on that card's page. The card is the one painted on top at the pointer
  (`QuickSceneController.card_at`: the volume display over the Visualizer over the cards; what is drawn inside the
  fullscreen Visualizer is the Visualizer). Its page is the one its family declares
  (`WidgetFamilyDescriptor.settings_section_id`, through `card_settings_target` in `ui/settings_launch_targets.py`);
  the Visualizer's is the page of the mode that runs at the click. No row away from cards, for a family switched off,
  in any Edit (it would throw the draft away) or in a preview. Which card it is lies outside the entries
  (`QuickContextMenuModel.set_card`), so another card changes one label and QML builds no row anew (16 ms an open
  against 0.6).
- **Pause** is P's toggle (`DisplaysPause.toggle`): it reads Resume while a user or auto pause holds, and
  is disabled while Settings holds the pause and in Edit, whose draft a pause would discard.
- **Select Layout Slot** lists the saved slots with the widgets each shows and loads one through the number keys' own
  `LayoutSlots.load`; it is disabled in Fullscreen Edit. No slot is marked as current: nothing records which one was
  loaded.

**Every key the running saver knows** stands in one table, `core/settings/runtime_keys.py`. Settings' About page lists
it in columns, and the menu rows' tips name their keys from it. `tests/test_runtime_keys.py` presses every key Qt names
in every state the input code tells apart and fails on one that does something and is not listed.

Each display's retained context menu (`rendering/quick/context_menu.py::QuickContextMenuModel`) always holds the
current rows, but a hidden menu tells QML only when it next opens: `replace_entries` on a hidden menu marks the rows
stale and `open_at` publishes them before it shows. An open menu updates at once. A Visualizer mode change therefore
rebuilds no menu (it rebuilt every display's, 50-85 ms of GUI block per switch); the first open after a change
rebuilds that one menu.

A local source folder has one spelling. Every place that adds, shows, de-duplicates or removes `sources.folders`
entries (Sources tab, Guided Setup, the collection above) goes through `core/sources/folder_paths.py`: Windows
separators, case- and separator-insensitive identity, so Qt's `C:/…` picker result and a `C:\…` path are one folder.
Stored values are read as they are and never rewritten merely to change separators.

**Just Make It Work** opens one staged pool selector shared by Sources, Guided Setup and no-source recovery. Stable pool
IDs and discovery order are stored separately from custom feed URLs; Cancel writes nothing and Guided Setup retains its
existing Finish boundary. Pools and custom feeds stand in one list in the user's order (`sources.online_order`): the
higher, the likelier a source gives the next new picture, at most 60 % and never nothing. Selected pools reuse the RSS
coordinator's bounded acquisition, cache, backoff and draw of the next source. They add no playback shuffle or
scheduler. Provider admission, exact retired-URL migration and the focused verification contract live in
`Docs/Reference/Wallpaper_Pool_Selection.md`. Settings/runtime replacement retires generation-owned wallpaper jobs
before re-admitting a fresh coordinator at positive-display admission; unchanged queue/history/cache survive, and
pending source edits remain deferred with no live display. A Settings exit that keeps the generation replaces the
coordinator in place only when the sources changed. Settings offers one finite background cache seed for committed
online sources on first show/enablement: at most five usable cached images in total, through the same coordinator,
pacing/backoff and display-size admission. Existing sufficient cache causes no listing/image requests. Draft Guided
Setup choices do not download, and Settings relinquishes its cache writer before closing into a saver runtime. No
periodic Settings acquisition or separate pool/transport is added. Detailed bounds and lifecycle proof live in
`Docs/Reference/Wallpaper_Pool_Selection.md`.

The ThreadManager's shared pools are sized by what goes through them and never by the processors: four threads for files
and networks, at most four for computing (a picture, a transition's geometry, the Visualizer's next steps). Work of many
pieces brings an executor of its own.

Retained Windows GSMTC event observation has a stricter ownership rule than ordinary burst IO. The manager, selected
session and their subscription/remove tokens are created, rebound, detached and released only on one lazy
ThreadManager-owned **affinity lane**. The general IO pool is not an apartment authority and the Qt UI thread must never
clear retained WinRT wrappers. Native manager callbacks capture only a coarse edge and queue any session rebind back to
that lane; session dirty callbacks remain presentation-neutral. Teardown fences the observation generation first, then
synchronously executes detach/release on the affinity owner. This lane is Condition-driven and owns no polling cadence.

Media refresh queries (the Visualizer's play/pause truth) and transport commands run on a separate lane owned by the
shared Media runtime owner: a ThreadManager-owned dedicated `media` worker (`create_affinity_lane(worker="media")`),
created on first use, tagged with no display generation and stopped when the owner retires. They never run on the FIFO
IO pool, where network work (unbounded DNS/connect stalls) could starve them, and never on the observation worker, whose
teardown waits a bounded 2 s on that thread. The owner injects the lane into its controller (`set_work_executor`);
one-in-flight/one-pending refresh, command de-duplication and event authority are unchanged, and there is no polling
fallback.

Every native dirty edge still yields the one shared refresh (coalesced, never throttled by reason). A refresh caused
only by timeline edges narrows its query scope: when the fresh snapshot has the same host/title/artist/album identity
and that track's artwork is already held, the WinRT thumbnail stream is not re-read and the held payload is reused.
Properties, playback, activation, reconcile, wake and command refreshes always read artwork, and a track without held
artwork keeps reading so a lazily published thumbnail is picked up.

Source/developer runs and explicit debug/verbose runtime logging must persist recoverable native/SEH faulthandler output
to `native_faults.log`; the dedicated diagnostic build uses `diagnostic_crash.log` and adds lifecycle breadcrumbs.
Ordinary compiled non-diagnostic runs without explicit debug/verbose logging must not activate this native-fault
companion. One-shot hang diagnostics may schedule `faulthandler.dump_traceback_later()` to their own file but may not
call `faulthandler.enable()` or retarget the persistent native-fault stream.

Media transport is non-blocking at GUI ingress. Queue admission is not provider success: GSMTC
Play/Pause/Toggle/Previous/Next/seek publishes its asynchronous Boolean or exception outcome to the single shared Media
runtime owner, which generation-fences it and then refreshes accepted state. Play/Pause capability is the
state-appropriate union of canonical GSMTC Play, Pause and Toggle controls; seek position is an absolute 100 ns tick
value. Quick runtime Space/Home (play/pause), Left (previous) and Right (next) shortcuts route through
`engine/media_routes.py` to exactly one **live** Media presentation across all active displays, preferring the invoking
display when it owns Media. Input focus on a display without Media must not drop the command. Retired display/generation
units are ineligible. The canonical Media action names are `play`, `previous`, `next`; do not reintroduce `prev` at the
Media boundary or emit commands on multiple displays. P is the overlay Pause glyph's toggle
(`Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`, decision 11), never media.

## Dynamic images

Use stable identity and bounded presentation image ownership. Proven Media shape:

```text
runtime-owned decoded QImage + stable artwork key
-> retained artwork rectangle hard-clips dynamic image buffers; family mask/border owns rounded edge containment
-> process-engine image provider
-> retained Image source identity
```

No QPixmap worker transport, base64 churn, tempfile-per-update or unchanged-image reupload. Dynamic artwork uses the
shared readiness-gated `ArtworkFadeImage`: the displayed texture stays visible until the replacement reaches
`Image.Ready`, the incoming buffer fades over it for 520 ms with `InOutSine`, then the old texture is released; an
explicit empty source fades the current image out over 280 ms. This is finite event-driven frame demand only and retains
no second artwork texture at idle. Family-specific artwork QML may own geometry/mask/shadow, but not another swap
cadence/transition owner.

## Shadows / fade

Canonical direction is NW/N/NE/W/E/SW/S/SE, default SE, resolved in Python. No Text Blur, Intense mode,
`widgets.shadows.offset`, `shadowtuning.json`, or replacement hidden tuning. Ordinary card = cached retained
`RectangularShadow`; ordinary text = duplicate glyph + signed offset; whole-widget fade = one retained root opacity.
The visible Soft Text Shadows on Light Themes modifier diffuses only that shadow glyph and existing header-logo
shadows through one shared profile. Foregrounds and authored direction/offset/alpha remain unchanged; dark themes
retain hard shadows. Its bounded measured cost was explicitly accepted; see `Docs/Contracts.md` → Shadow authority.
Clock analogue hard shadows are permanent family-authored exceptions under doc 11.

Settings-window theme/shadow ownership is separate from runtime overlay-widget shadow authority; see
`Docs/Architecture/Settings_Theme_Architecture.md` and `ui/widgets/control_shadow.py`.

## Geometry / CUSTOM

Runtime display identity, CUSTOM and Clock face overrides share `rendering/custom_layout_contract.py`.
Serial-backed keys use serial/model/name; Qt's manufacturer label is metadata and cannot move a saved layout.
Old manufacturer/geometry-qualified keys are accepted at the input boundary, with independent widget/face variants
merged and canonical/current-label entries winning conflicts. Explicit layout saves migrate them to one canonical
bucket without changing the geometry. Serial-less keys retain exact monitor facts and geometry; there is no
monitor-index or approximate-geometry replay.

Non-CUSTOM stacking first attempts full authored sizes, then bounded whole-card
shrink/re-stack trials down to the shared 40% whole-card floor only when placement remains unresolved.
The bounded search samples 5% bands and refines the first fitting band in 1% steps;
it proves accepted fits without claiming exhaustive or globally optimal packing. Each
accepted scale carries its freshly solved placement and 10px clearance; growth
restores authored size as space returns. Clock and fixed Media/Visualizer obstacles
are excluded from shrink. No-fit remains an explicit overfull diagnostic. Global
CUSTOM disables this derived planner; first Edit preserves the visible footprint.

Ordinary card CUSTOM resize is one whole-card transform with authored values unchanged. A family may also reflow one or
both content axes from side handles and a diagonal corner (`content_extent`); square corners and the wheel stay uniform.
**Restore Size** restores the selected card's authored size and shape, keeps its place and display, and stays in CUSTOM.
Owners and the edit-only controls: `Docs/Contracts.md`, "Ordinary CUSTOM geometry / normalization"; new widgets start
with the [authoring checklist](Docs/Guides/10_WIDGET_GUIDELINES.md#whole-card-custom-resize-default).

Wheel resize shows nearby peer-alignment guides but never snaps; the generic edit grid remains 1 px while authored
alignment, centre and gutter guides are thicker. Clock keeps variant-aware sizing; the Visualizer keeps separate
viewport and visual-scale intents.

Outer geometry is session-owned, keyed `(widget_id, display_identity, geometry_variant)`: Clock's digital and analogue
faces, and the Visualizer's layout profiles. All framed Visualizers, framed 3D ones included, share the `planar`
rectangle; only the frameless 3D modes have their own `3d:*` profiles, and a switch never borrows the outgoing mode's
geometry. View pose, material and presets never enter layout profiles. Rules: `Docs/Contracts.md`, "Geometry / CUSTOM".
The operator accepts the implemented authoring; reopen from R-111 to R-113 only on new symptoms.
Edit-mode X changes working session only: duplicate removal or singleton ordinary-enabled OFF. Never family capability
deactivation. Save/Enter commits; Cancel restores pre-edit geometry/instances/enabled state.

Layout slots save/load ordinary visible-layout state, including ordinary ON/OFF, but never capability activation or
provider/account/source settings. The Visualizer's active `mode` is part of visible layout/hot-swap state and is
captured with its geometry; per-mode tuning/preset fields are not. Clock is the other explicit stateful case: each Clock
slot captures its shared `display_mode` baseline **and** the complete per-display `display_mode_overrides` map, while
`custom_layout` continues to own the independent digital/analogue geometry variants. Slot replay applies that mode state
before the widgets are built from it so the presentation selects the geometry belonging to the saved face. Empty
override maps are meaningful state; legacy payloads that predate override capture fall back deterministically to their
saved shared baseline rather than inheriting a newer runtime override. **The number keys show before they act**
(`engine/layout_slot_previews.py`; one preview a display, `rendering/quick/layout_slot_preview.py`). A digit slides the
slot's preview in from the top of its display and changes nothing; the same digit again loads it, also in the middle of
the slide. Shift+digit saves to an empty slot at once; over a used one it first shows what would be replaced, in the
theme's warning colour, and whether that is lost or another slot keeps a copy, and the same press again saves. A preview
goes after 4 seconds or on Esc, which then does nothing else. The context menu's Select Layout Slot loads directly. A
preview shows the slot's picture: the scene's own frame, a quarter of the display wide, one JPEG a slot in
`layout_slots/` beside the settings file, taken at a save (or after the first load of a slot without one) and named by
the fingerprint of the stored layout, so a slot changed any other way never shows an old one. **Pictures never leave
that folder**: no export, backup or snapshot takes them, they can show mail and feeds. A slot without a picture shows
its cards in miniature where the app would draw them (`sketch_layout`); one nobody arranged only names them. Another
slot with the same layout is named ("Same as slot 5"). **A slot load keeps the windows** (operator, 23 Dec;
`engine/layout_load.py`): the wallpaper, a running image change and the data services go on, the widgets and the
Visualizer fade out, are admitted anew from the store at their new places and fade in (about a second, no PAUSED). A
layout already on screen changes nothing; a further load during the fades goes on to the newest one. Only what the
classifier does not name, or a renewal that fails, takes the fenced runtime rebuild, logged with its reason. Edit's
Reset to authored and a Save that Edit cannot hand over live take the same way. Ordinary live Edit Save, including a
successfully transferred cross-display Visualizer, renews nothing and must not gain teardown/reinit from this rule.

Media docking is a declared placement policy in the layout descriptor vocabulary: `WidgetRuntimeDescriptor.docked_to` is
`media` (the Visualizer) or `none` (every other widget). While authored placement applies, a `media`-docked Visualizer
sits beside Media's unstacked card and follows it when Media moves, with both reserved as stacking obstacles and Media
held fixed. Global CUSTOM and live Edit resolve undocked: a Visualizer with no stored place is put beside Media's place
of now once, when a start, a change of mode (inside Edit too) or a renewal needs it, and then stays there when Media
moves and reserves nothing. Edit's display arrow puts one that still stands so beside the other display's Media; one the
user has placed keeps its relative place. Where a side has room for the card but not for the whole gap, the gap gives
way before Media is covered. Without Media on that display, or declared `none`, it stands on Media's plain authored
slot. The saver's binding and Settings Arrange resolve it through one function
(`rendering/visualizer_placement.py::resolve_visualizer_authored_placement`), so the canvas shows the Visualizer exactly
where the saver puts it.

CUSTOM is a **global layout mode**. If any effective widget route is `Custom`, ordinary authored stacking and the
non-CUSTOM Media/Visualizer adjacency projection are disabled for the entire retained layout, not selectively per
widget. The same subsystem switch is asserted before live Edit Layout captures geometry; a layout load derives it from
the slot, with every place, once the old cards have faded out. Live Edit preserves the currently visible
stacked/adjacent rectangles when capturing its initial session: disabling Follow Media or stacking changes authority
without moving or resizing the cards. Cancel restores authored packing only when no effective route remains `Custom`.
This boundary is event-driven and owns no cadence.

**Edit edits the display it was entered on** (operator, 11 Nov 2026). Every entry (context menu, double-right shortcut,
hover glyph) names its display. With no Expanded Visualizer the one Edit session binds every display, from whichever
display it was entered. With the Visualizer resting expanded on one display, Edit entered there is Fullscreen Edit (its
overlays only); Edit entered on another display is the same ordinary Edit with the expanded display left out (no Edit
chrome, nothing captured or transferred there), while the view stays expanded and running. There is still one session
owner and one Save/Cancel/draft contract; menus offer Save/Cancel only on the displays the session edits. Details:
`Docs/Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md` M3c "Edit beside the view".

CUSTOM terminalization is one **shared all-display transaction**. Save/Cancel may not clear one display and then throw
before the others are released. Every display cleanup is attempted, shared coordinator/session/binding ownership is
retired in a `finally`-equivalent boundary, and repeated cleanup is safe. A Python retained-presentation wrapper must
not outlive its C++ `QQuickItem`; unexpected Qt destruction is captured from the object's `destroyed` edge and pruned
without polling. Healthy geometry-only Save—including a coherent cross-display Visualizer transfer—still performs no
teardown/reinit. If persistence has committed but a dead retained Qt root or failed live promotion proves the current
retained graph corrupt, finish the shared Edit session first and then queue exactly one generation reconstruction from
committed truth. That reconstruction is an invariant-repair path, never the normal Save contract. Lifecycle/diagnostic
snapshots are observational: encountering an already-deleted Shiboken wrapper must be reported/fail-closed and can never
abort runtime destruction.

## Visualizer geometry

`VisualizerLogicalRuntime` remains sole mode-general authored visualizer clock. Quick presentation does not own
simulation cadence.

The engine-worker frame path uses the existing mailbox/wake and presentation owners. The child inherits the admitted
logging profile and writes a bounded `worker_visualizer.log`; the main log names
that file and consumes the mapping-addressed final STOP report after GUI retirement. Disabled logging remains
disabled. `Docs/Future_Work/Native_Core_P2_Engine_Design.md` owns capacity, ABI, lifetime and diagnostic details;
`Docs/Tasks/NativeCore.md` (P2 remainders) owns what is left of its audit.

Visualizer geometry is capability-driven. Modes using the shared reflowing card policy use the canonical 1.5 baseline
aspect. Every mode except Sphere offers content quarter-turns through the existing CUSTOM presentation owner in ordinary
Edit and, where supported, Fullscreen Edit. Outside Edit the hover Rotate glyph commits one turn at once through the
same owner (the card through the direct session and its Save, the expanded card through Fullscreen Edit's turn and Save
in one call), promoted live with no Edit chrome; inside Edit it is an undoable draft step. Restore Size and Child Lock
still open Edit (operator, 14 Nov 2026). Scene3D rotates its logical viewport and existing final composite at uniform
pixel scale while preserving the camera and physical stage. Fullscreen's Now Playing offers the shared Media transport
bar or floating glyphs and uses ordinary Media's metadata fitting/wrapping primitive; its detailed overlay contract is
in `Docs/Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md` §G.

Sphere and Extruded Spectrum support fullscreen against the wallpaper with automatic composition sizing and horizontal
centering. Sphere stays vertically centered; reflected Extruded Spectrum grounds the bars below center, allowing the
reflection to extend offscreen. `Docs/Contracts.md` owns the composition and ordinary-return invariants.
Their existing turn/tilt orbit remains available; fullscreen position and card size are fixed by the presentation
owner. Automatic fitting is independent of audio and does not overwrite ordinary layout or authored view settings.
The detailed fit and restoration invariants live in `Docs/Contracts.md`, Visualizer geometry.

A bordered/framed 3D Visualizer uses the normal card shell with an orbitable 3D scene **inside** it. CARD /
CARD_INTERIOR keeps the scene inside the border at every pose, scale, viewport and Edit state; orbit rotates the scene,
not the card. Applicable 3D geometry/layout-profile contracts still apply, but no overflow option can bypass the
interior clip. Neon Lake (`shockwave_grid`) uses this presentation contract; `Docs/Reference/Neon_Lake_Basin.md` owns
its terrain and lifecycle detail.

Free-form 3D (Extruded Spectrum (`extruded_spectrum`) and Voxel Sphere (`sphere`)) retains WASD orbit and the held-left
drag. A mode with the framed physical camera (`framed_camera` on its descriptor: Neon Lake, Extruded Bubble, Waveform
Ribbon and Concrete Rain) instead uses **plain WASD for physical camera-relative travel**, **Shift+W/S for pitch and
Shift+A/D for yaw**, plus Q/E as alternative yaw keys, and the held-left drag for orbit. Waveform's W/S changes its
distance and A/D goes round the scene. Travel does not alter scene zoom or lens FOV. A held right-drag over a
pan-capable card (a mode with a scene pan; in interaction or Ctrl mode, and in Edit, fullscreen too) pans the scene as
the Studios do; a right click there opens the context menu on release, at the release point; every other right press
opens the menu on press as before (plan 1B.13; routing in `Docs/Contracts.md`). In Edit the left drag moves the card, so
the view is turned by the frame's Orbit glyph; in Fullscreen Edit, which has no such frame, a held left drag beside the
overlays turns it as outside Edit. For framed 3D modes these operations affect internal scene turn/tilt/pan
only; they never change the outer card's geometry or viewport. The canonical view-pose owner persists them separately
from art presets and CUSTOM geometry. Save Preset As can capture the settled pose as optional `starting_view` metadata,
outside its artwork snapshot; it is an activation input, never a second persistent live camera or renderer override.
Studio's explicit Save writes the selected preset/Custom slot; Save Camera writes the evaluated starting camera without
unrelated draft artwork. Camera-capable descriptors share the metadata schema through the existing view owner. Ordinary
hydration preserves the live framed Camera Position, while explicit preset activation seeds it. Frozen saves use the
canonical ProgramData preset tree (installed with ordinary-user Modify on that data tree) and report read-only failures
without an alternate root. `Docs/Reference/Visualizer_Studio.md` owns save/draft details.

Every registered descriptor declares how it supports the two CUSTOM operations:

```text
uniform_visual_scale
    wheel -> whole visualizer scales uniformly; viewport extent unchanged
    never below 40% of the canonical card's pixels per world unit, across any number of sessions (R-181)

viewport_extent
    left/right edge -> width only
    top/bottom edge -> height only
    corner -> width + height independently, opposite corner anchored
```

Viewport extent is world/layout playroom, not final-pixel X/Y stretch. Every registered mode must remain
viewport-resize-capable through its descriptor policy and adapt its authored domain to wide/tall extents without
anisotropic final-pixel stretch. Bubble's viewport bounds are spatial configuration to its logical side; changing them
must preserve round geometry, motion/collision semantics and the stored Bubble references and must not create another
clock. **Bubble's world is in canonical-card units on every card (R-170):** a committed extent makes it
`extent / (420, 280)` units wide and tall, and every authored speed, drift, swirl, margin, entry depth, cluster spread,
collision gap/push, overlap allowance and trail length is that literal unprojected, so at equal uniform visual scale a
tall, wide, tiny or huge card moves and sizes exactly like the canonical card. Only the population follows the card's
area (authored counts describe one canonical card). A card holds 110 heroes including trails still draining off-card, so
a card larger than the canonical one grows its live population to 72 (or the authored population if larger) and past
that the whole world zooms isotropically by `world_scale` (bubbles, speeds and distances together, like a larger uniform
scale); the canonical card and anything no larger never zoom, and live bubbles keep their place when the zoom changes.
The display-wide card (its drawn world) zooms out from that rule (operator, 22 Nov: room to breathe): its zoom is the
overflow (needed / live capacity) to the power 0.26 instead of its square root, its live population halfway between the
card rule's count and the zoomed world's density by area (at most 126), within the renderer's 192 heroes
(`bubble_viewport_profile`). Positions/trails normalize by the world size; radius stays in canonical units and the Quick
layout projects it once through the canonical card's equal-area response height `sqrt(w * h / 1.5)` at the current
uniform scale and inset, times `world_scale` (`BubbleFrame.world_scale`); on the canonical extent that is the operator's
2026-09-05 projection exactly. Wake ring constants project the same way; there is no per-axis history compression.
Optional decor moves in the same units and its count follows area up to its own 96 caps. There are **no aspect or extent
speed/count modifiers** (the retired 2026-09 `wide_tail`/`tall_tail` modifiers and the content-fraction motion
projection they compensated are R-170 failed methods). None of this changes random-draw order or adds a tick; canonical
output is byte-identical. Bubble viewport geometry is one cached world
(`widgets/spotify_visualizer/bubble_viewport_profile.py`): resolved when the committed extent or authored population
changes, never per audio/render tick. The main-head outline uses a bounded physical-pixel curve (about **1.6 px total
canonical floor**, about **4.7 px total ceiling**) that firms only with `world_scale`, never with card aspect. These may
not alter drift, radius, Ghost/history displacement, reaction amplitude or cadence.

Bubble consume-once kick/snare/vocal events may accent stream and drift motion only through the existing decaying
stream-burst state. They must not add a clock, mutate authored motion settings, replay an event, or leak into
pulse/radius authority. Motion diagnostics report renderer-normalized, pre-collision stream/drift contributions; final
trajectory can still be changed by the existing impulse and collision stages.

Registry-wide viewport capability is part of the destination contract. Bubble's per-head specular mutation and light
ellipse use the canonical content aspect at the current uniform scale/inset; edge resizing changes playroom without
stretching or rotating the local highlight. Do not reintroduce a Bubble false capability gate to conceal a viewport
ownership or spatial-domain defect. **R-69 is golden for optimization:** wide/tall geometry may not globally compress
renderer-facing Bubble head radius, already-normalized Ghost/history displacement, or another mode's authored musical
response/freshness. If an extreme Bubble full-expansion tail is too large, fix only that proven tail.

Committed viewport extent is ordinary runtime truth. While CUSTOM is active, its working extent may temporarily override
that committed value. Ending CUSTOM removes the temporary override: Save leaves the newly committed extent
authoritative; Cancel restores the pre-edit committed extent. "No active CUSTOM session" is not synonymous with
canonical `(420,280)`. During one live Edit session, viewport-only resizing has exactly one cached pixels-per-world
authority. Side and corner handles consume that scalar; they must not relearn scale independently from later retained
presentation publications. Only explicit wheel uniform scaling or an unavoidable cross-display target-fit projection may
update the scalar, and the new rectangle + viewport extent + scalar must remain one coherent transaction. Cross-display
transfer may clear a retained target Visualizer admission only when `VisualizerAdmission` proves that target display
unit owns **no** Visualizer lifecycle owner; any target lifecycle owner is a hard conflict. A manager-proven orphan is
scene-local residue, not permission to recreate or move the logical runtime.

During a live edit, the working rectangle also owns its preview scale. Normal logical-frame publications cannot
restore the saved size at the new dragged origin; independently rounded axes must admit the same uniform scale.

Line-visualizer glow spreads perpendicular to the curve and scales with visible content area relative to
420x280. A huge saved world at a small uniform scale must not weaken a halo on the same visible footprint.
Glow size/intensity and line-core antialiasing remain independent.

Voxel Sphere (`sphere`) is a **standard registered Visualizer mode**: a frameless transparent stepped-voxel shell on
one static cube mesh and one instance buffer. Its musical behaviour (32 zones owned by five parts of the spectrum with
vocals first, event-owned fragmentation and cohorts, stable per-voxel identity, sustained body growth, event-stepped
tracer travel, continuous rotation, vocal-linked recoil) is a golden preservation target: presentation or maintenance
work may not reduce its reactivity or freshness or introduce a private cadence. It reads no Spectrum bar shaping; only
Spectrum, Extruded Spectrum and Neon Lake (`shockwave_grid`) enter that pipeline, and the policy is fenced per
activation. Its host seam (lazy wiring, independent dormancy, private settings prefix) suits future experimental modes;
its audio logic, settings and shaders are no shared foundation. Curated Sphere snapshots are the operator's and are
**never test oracles**. Settings contract: `Docs/Reference/Sphere_Visualizer.md`.

## Visualizer Settings declarations

Future modes use the lab-first method and shared offscreen target described in `Docs/Guides/Visualizer_Labs.md`.
For newly authored native modes this means **production-components-first / Lab-host-first**: reusable renderer,
simulation and primitive pieces live at their final native owners, while the Lab composes those exact pieces with
explicit fixture time/input before Settings or registration. Labs introduce no shadow renderer/solver, runtime
scheduler, DSP lane, camera owner, palette or persistence authority, and production admission binds the same
components rather than porting a finished prototype.

**3D presentation quality is separate from authored Visualizer state.** The current inherited `scene3d_detail` tier
remains presentation context, not a preset/Studio value. The design in
`Docs/Future_Work/Scene3D_Quality_Architecture.md` keeps one tier/inheritance authority and adds one capability-aware
quality-feature registry so modes expose only meaningful granular rendering controls (for example MSAA, and VRS only
after that mode proves a useful route). Mode descriptors declare feature membership; they do not duplicate feature
semantics. Do not grow the tier object into an all-renderer-features god struct or add per-mode quality
persistence/Settings islands. Render Method (Native, DLSS or FSR) is one such feature (`render_method` in
`core/settings/scene3d_quality_features.py`): Native by default, stored explicitly, no Auto; DLSS draws with its light
model, without a row to choose another; `Docs/Guides/Upscalers_DLSS_FSR.md` owns its versions, placement and proof.
Variable Rate Shading is the other one built (on at every tier unless switched off; operator, 18 Dec); the MSAA row is
open (`Docs/Tasks/Performance.md` 8.10c).

**Waveform Ribbon (`waveform_ribbon`)** is a registered, native mode with descriptor-owned capture, runtime and renderer
and spec-driven Settings. What the product promises (how it works:
[Visualizer Reference](Docs/Reference/Visualizer_Reference.md) and `Docs/Reference/Waveform_Ribbon.md`,
"Current reaction model"; what is open: `Docs/Tasks/Waveform.md`):
- **The reaction is a travelling energy pulse** (operator, 5 November): beats launch swells that travel along the
  waveform and amplify its own crests and troughs, and a swell never reverses curvature or bends a curve inward. A
  shared global scale or pulse is no substitute. The response is fixed; Adaptive Response is opt-in. Existing geometry
  answers before new head history travels into view.
- **One clock.** The pulse field, the depth sway and torsion springs, the twist and the axial speed integrate on the
  sole logical clock; the projection only samples them. Sparks are admitted once, bounded by lifetime and capacity, and
  fly analytically on published time. Configuration and packets are detached immutable values.
- **Strands** belong to immutable logical root cohorts, never to renderer thresholds. Their end of life is configurable
  with a gentle fade from tip to root; reactivation restores visibility without an abrupt rebirth, and history retires
  only when nothing direct or reflected still shows it.
- **One atmosphere:** a single integrated night fog across ground, ribbons, sky and mirror, displaced by the waveform;
  Off leaves no separate floor haze. The older layered mist is rejected
  (`Docs/Historical_Work/Waveform_Ribbon_Mist_Failure_and_Replacement.md`).
- **Camera:** a restrained long-lens Perspective view, the only projection. Navigating moves no population and
  re-authors no fog. Surface smoothness, reflection blur and source light are separate controls.
- The path, its transported width frames and the shared planar reflection are in `Docs/Reference/Ribbon_Path.md` and
  `Docs/Reference/Scene3D_Resources.md`; the CPU versions are test oracles, never a renderer. Mock custody and visual
  evidence: `Docs/Historical_Work/Waveform_Ribbon_Lab_Plan.md`.

Every registered original mode declares its body controls once in `core/settings/visualizer_mode_settings.py`;
canonical defaults and editable presets stay the value authorities, and a declaration migration preserves rendering and
saved intent (Visualizer Reference, "Settings declarations"). Bubble's custom gradient changes no audio or motion input
(`Docs/Reference/Bubble_Gradient.md`).

## Theme Studio

Settings → Themes → OPEN STUDIO edits a whole Appearance Theme beside the product's own surfaces: the real Settings
window and the real cards, drawn by a preview process with a private profile. It shares its window life with the
Visualizer Studio and always returns to the same Settings page. Every part of the theme is edited in its side panel, one
by one or a colour everywhere at once, and parts are found on the stage and shown there. The user's own Style Overrides
are told, never taken into the theme. Saving follows.
[Contract](Docs/Architecture/Settings_Theme_Architecture.md#theme-studio).

## Visualizer Studio

A Visualizer mode with a registered Studio adapter (`ui/studio/registry.py`) is edited in the reusable in-process Qt
Quick Studio opened from its Custom body. The Studio previews the mode's production logical owner through its production
renderer (own instances, never the live visualizer's), edits canonical settings through one typed session and saves
through Settings' canonical preset/Custom authority. Settings stays alive and is concealed only after the Studio's first
frame; every exit path reveals and refreshes the same Settings window. The framework is mode-neutral; a mode contributes
only an adapter. A mode whose controls are all Studio-edited shows only its preset row and the Studio launcher in
Settings. `Docs/Reference/Visualizer_Studio.md` owns the contract.

The Studio preview, its window and the release media draw through the screensaver's own native route
(`rendering/quick/visualizer/native_route.py`) on both OpenGL and Vulkan: the preview is `ui/studio/native_viewport.py`
and offscreen snapshots and media frames are drawn by `NativeFrameCapture`
(`rendering/quick/visualizer/native_capture.py`). The Studio is offered on Vulkan for every ported mode. The Studio
does not open when the core refuses to host a window (no Python viewport remains).

Studio Rotate follows production capability admission (all current modes except Sphere). It turns the preview and
its editing coordinates through the shared render contract, independently of camera/artwork and desktop CUSTOM
state; reopening starts at zero. Copy Frame includes the preview orientation.

## Visualizer preset catalogue ownership

Per-mode visualizer preset JSON files are **user-authored state**. Users may add arbitrary counts, delete presets down
to one survivor, and leave sparse authored numbers such as `1, 5, 20`. Runtime compacts whatever authored presets exist
into slider positions plus trailing Custom without renaming/deleting their files. The Studio's Save To <Preset> resolves
the real backing file; Save Preset As chooses a non-colliding authored number. The actual mode directories are the
catalogue and packaging authority; no preset inventory manifest or mtime pruning is maintained. Startup never deletes
files or requires contiguous numbers. Explicit imports/release refresh validate and snapshot all incoming presets before
transactionally replacing numbered target files; Custom and unnumbered operator files survive. See
`Docs/Reference/Visualizer_Preset_Repair.md` for replacement and installer ownership.

A shipped catalog expansion that moves the trailing Custom position must migrate historical persisted selection before
default, lender or preset overlays can reinterpret it as newly authored art. Preserve live artistic values and the
independent Custom snapshot; a versioned input migration must not become a runtime selection heuristic. Frozen
Screensaver, Dashboard **and Diagnostic** share the **same** `%ProgramData%\SRPSS\presets\visualizer_modes` curated
directory and `%ProgramData%\SRPSS\presets\visualizer_mode_overrides` explicit-override directory. Diagnostic is a
logging/build profile, never a separate curated-preset authority; it must not select or migrate old `diagnostic-onefile`
preset copies. Source/dev mode retains repository preset resolution. Do not alter, normalize or silently replace
operator-authored JSON when enforcing path parity.

## Visualizer native route

Every Visualizer mode has a native route (`rendering/quick/visualizer/native_route.py`): the mode's settings, program
variant, resources, held history and overflow are registered there, and the native core draws it: on Vulkan, and on
OpenGL where the mode's descriptor names it (`renderer_backends`; new modes do not). Voxel Sphere (`sphere`) is on this
route and registered on Vulkan. Its record schema is `sphere_native_schema`
(`core/visualizer_engine/sphere_native_schema.py`), its settings are `sphere_values`
(`rendering/native/sphere_values.py`) and its program is `rendering/native/sphere_program.py`. Its shader packs are
`widgets/spotify_visualizer/shaders/sphere/`, baked or checked by `tools/sphere_native_shaders.py` from the texts
`rendering/native/sphere_shaders.py` makes. Bubble's program (`bubble_program` there) runs a tile pass before its card
pass (8.2): `bubble_tiles.frag` writes, per 16-px tile of a square grid over the card, six 32-bit words naming the
bubbles whose conservative hero, ghost and wake boxes touch the tile, and `bubble.frag`'s three loops visit only those
bubbles, in index order, with their bodies unchanged (pixels past the grid visit every bubble). A skipped bubble is one
every loop rejects there, so the cull changes no pixel: OpenGL frames are byte-identical to the untiled pass, and
Vulkan's differ only where the driver's codegen of the changed source moves an isolated rounding tie by one level. No
C++ is Bubble-specific.

**A window that changes its size** shows its Visualizer at the new size in the first frame that has it `[~]`. The route
does not wait for a frame to tell it the new pixels: right before that frame (Qt's polish,
`rendering/quick/visualizer/frame_edge.py`), when everything in the window stands, it asks which pixels the frame will
have (`composite.coming_window_pixels`: Windows' client area; elsewhere Qt's size times its ratio, up to a pixel off).
What the native item then reads wins. Windows sizes a window at once and Qt tells its scene from the event queue, where
a frame asked for before comes first, so the same edge also tells the scene its size. Somebody has to ask for the edge
in time. The route does whenever it runs; a window that a hand can size does it by itself at `WM_SIZE`, as both Studios'
does (`_StudioQuickWindow`, `ui/studio/surface.py`). The displays, the Studios and the player's window all go this one
way. Which framebuffer is a window's own is one rule too (`composite.is_windows_framebuffer`, the core's). Guard:
`tests/test_window_frame_edge.py`.

No frosted or glass overlay is drawn on top of the live Visualizer: the Context Menu keeps its material and Now Playing
stays Normal. Frosted and glass overlays that sample the desktop are for ShittyMusicPlayer (SMP). The planned [player
drawer](Docs/Future_Work/ShittyMusicPlayer/Media.md#player-drawer) and [track
data](Docs/Future_Work/ShittyMusicPlayer/Track_Data.md) are shared by the Dashboard and standalone SMP. For the planned
player see [Full view](Docs/Future_Work/ShittyMusicPlayer/04_Full_Player_Mock_2026-11-11.md#4-full-view-design),
[section sizing](Docs/Future_Work/ShittyMusicPlayer/Hosts.md#fitting-the-given-space) and [material
hierarchy](Docs/Future_Work/ShittyMusicPlayer/05_Theme_Skin_Studio.md#material-hierarchy).

## Visualizer interactions

Visualizer defaults and hover/Edit preset-navigation controls are documented in
[Visualizer Reference](Docs/Reference/Visualizer_Reference.md#preset-navigation-glyphs).

Double-click inside the active retained Visualizer advances to the next visualizer mode. Middle-click is a separate
action: it advances exactly one preset in the current mode with wraparound and consumes no next-image, exit or
context-menu action. The Custom slot is user-owned: leaving it snapshots the exact normalized **mode-owned** payload and
returning restores it. Preset/Custom payloads never own widget admission, `position`, `monitor`, or outer CUSTOM
geometry; those remain live route and layout authority across every preset transition. Runtime preset persistence
replaces only `widgets.spotify_visualizer` plus the canonical `visualizer_custom_presets` cache in one Settings
transaction; it must not refresh the whole widgets map or disturb Media. A same-mode preset activation reuses the one
Visualizer owner, controller, BeatEngine/source, logical-runtime slot, retained presentation and display frame pacer.

In Settings one looks at and edits any mode's page without choosing that mode. Closing Settings on a mode's page makes
it the one the saver shows; closing anywhere else leaves the chosen one.

A mode request (double-click, context menu) takes the target's canonical activation and settings model from the
Settings owner, `SettingsManager.resolve_visualizer_mode_activation`. It keeps each mode's result while the stored
slices that mode reads are the same (the shared one, apart from `mode` and the Rainbow mirrors, its own and its
lenders'), so an edit of another mode keeps it; a new preset catalogue or drawing ability drops every mode's
(`core/settings/visualizer_mode_activation.py`).
A completed switch's preset toast reads only the mode, its preset index and the preset references.

## Visualizer display routing

Display Settings presents one row per current monitor and observes Qt topology changes while its page exists.
Rows have no fixed count cap. The canonical saver selection and physical bindings retain absent targets through
unrelated saves; only explicit selection authoring changes that intent (`Docs/Contracts.md` → Saver display selection).

The saver-wide display choice preserves selected physical monitors across renumbering, power-off and restart. ALL
includes displays connected later; a fixed numbered selection stays fixed even when it includes every present display.
NONE selects none. If every assigned display is absent, the saver observes topology without creating a window or
acquiring fresh image work, then restores normally when a selected display returns. Unrelated Settings saves retain
unavailable choices; explicit display selection or import/reset changes the assignment. The canonical owner and
persistence shape are in Contracts → Geometry / CUSTOM.

Outside CUSTOM, the Visualizer follows Media's effective position and monitor route. In committed CUSTOM its own
position, monitor and geometry are authoritative and may put it on another selected display. Numbered widget routes bind
to the physical display: Windows renumbering does not reassign them, and an unavailable assignment suppresses its
widgets until that display returns or the user changes the route. ALL picks the first participating display. Fullscreen
may draw the same Visualizer on another display; collapsing (`V` or the down glyph) returns it to its last ordinary
placement. It moves on any display by the music itself, with or without a Media card. Host ownership:
`Docs/Contracts.md`, "Visualizer ownership".

## Transitions

Transition membership is owned by the canonical transition registry and lazy Quick implementation host; this
specification does not duplicate a fixed catalog count. Registry entries resolve immutable request parameters once,
remain dormant while unselected and retire effect-local resources through the shared owner. Effect-specific appearance,
defaults, accepted/rejected variants and physical acceptance live in `Docs/Reference/Transitions.md`; persisted state
for retired identities is normalized away rather than preserving hidden compatibility renderers. Shared options such as
Slide Perspective Push remain options of their owning transition identity rather than creating duplicate registry
entries.

Transitions resolve canonical settings/admission into immutable request/run state and lazy Quick rendering. Old
`GLCompositor*Transition` pixels are not destination authority after caller proof.

Slide has one canonical identity and four cardinal directions. Its frozen per-run `motion_style` is one of Linear,
Elastic, Wobble or Flex: endpoints sample the unmodified source/destination, each pixel has one image owner, and
Elastic's bounded late-arrival settlement samples destination coordinates relative to arrival without wrap strips.
Slide adds no effect-local timer, clock, worker or resource owner; true Perspective remains a separate 3D feature.

## Optional feature extension contracts

- The system-volume OSD (`system_audio_osd`, on by default) is an ordinary card sharing Media's Core Audio endpoint:
  `Docs/Reference/System_Volume_OSD.md`.
- Games You Follow (`steam_progress`, default off) shows news of followed games only, never a surrogate list:
  `Docs/Reference/Steam_Games_You_Follow.md`.
- Feeds: four CUSTOM cards (RSS, Atom, JSON Feed, JF2, h-feed; a feed or a website address, found by standards, no
  per-site rules) and six NEWS category cards over at least twelve official no-signup publishers each. SRPSS does not
  rank, score or filter stories; a failed publisher or refresh keeps last-good content and never blanks the others:
  `Docs/Reference/Feeds.md`.
- A new transition enters the one transition registry and lazy Quick render host, with removable, dormant resources; no
  parallel engine. Slide's modifiers stay in Slide.

## Lifecycle

Recurring service timer handles are terminal on stop: the owning handle stops and
defers Qt destruction, which releases callbacks and passive resource registration.
Gmail's retained family adapter carries the display generation into its shared
runtime lease, including generation 0; final lease retirement removes the shared
owner without shutting down the process-wide backend.

Every RUN with a display generation, in every build and on every desktop (R-291), opens Settings in the live session:
the displays show PAUSED, edits apply through their owners, and every kept exit is the gentle partial rebuild (the
compositor stays; widgets and the Visualizer are admitted fresh and fade in). Only a change of the displays shown, an
unclassified key or a failed renewal rebuilds the display generation behind the destruction barrier; keys read only at
the start apply at the next start and the dialog says so. CONFIG has no generation. Owner of the mechanics:
`Docs/Contracts.md`, "Physical presentation". This is partial implementation, not physical or frozen-build acceptance;
open checks are in `Docs/Tasks/Validation.md` and `Watchlist.md`. Account setup is the same on every desktop (operator,
16 Dec), but a browser is never started on the saver's own desktop (Contracts, "Winlogon URL handoff authority"). Both
scoped retirement and rebuild keep legal Qt and render ownership and fail-closed barriers.

Old generation loses admission before replacement gains authority; generation 0 is valid. GPU resources are
created/used/destroyed by legal render/context owner. No `glFinish()`, `DwmFlush()`, GUI sleeps or nested event pumping
as cadence repair. Shared `QQmlEngine` is component/cache owner, not hidden runtime-generation owner.

**Displays off.** One process-scoped `core.display_power.DisplayPowerAuthority`, owned by the application kernel from
its start to its end, is the only listener for console display power (Windows: `GUID_CONSOLE_DISPLAY_STATE`; dimmed
counts as on). It is event-driven, coalesces each event-loop turn to its latest state and numbers edges by generation.
While off: rotation stops, each display runtime snaps an in-flight transition to its destination and suspends transition
frames, the Visualizer's session ends as under a pause (no cadence, capture or helper process; its card is hidden, so
the return has nothing to cut), and the shared clock ticker stops. Windows stay visible and bound (wake input must reach
them), and topology stays with `engine/monitor_watch.py`; a generation built while off starts paused. Hidden work stops
as it does under a pause (`PauseState.work_held`, one rule for both): every widget provider but Media, the RSS wallpaper
refresh and Media's reconcile; Media's own events still arrive, and a content change still renders one frame. On: the
Visualizer opens a fresh session and fades in (under a pause it shows one frame, then parks), rotation restarts from a
full interval, and the hidden work catches up once unless a pause still holds it. Detail:
`Docs/Architecture/Compositor_Architecture.md` → Display power.

**Screensaver over the Dashboard.** While a Screensaver of the same user runs, the Dashboard is paused as by hand, but
no key or click ends it; it goes on when the saver's displays have gone. The two hear of each other through an open
local connection (`core.running_apps`; Contracts, "Which of our apps run").

**Worker processes die with their parent (R-91, R-284).** `daemon=True` reaps a multiprocessing child only on the
parent's normal exit; after a crash or a kill every worker must notice by itself. The one watch is
`core/process/parent_watch.py`, on the handle multiprocessing already gives each child,
`multiprocessing.parent_process().sentinel` (Windows: the parent's process handle; POSIX: a pipe only the parent
writes, EOF at its death), so both platforms and every start method behave alike.
- A loop we own (`BaseWorker`: IMAGE, IMAGE_PREFETCH, VISUALIZER) blocks on its request pipe and the sentinel together
  (`ParentWatch.wait_for`, `multiprocessing.connection.wait`, no timeout: an idle worker never wakes). On the
  sentinel it cancels its response queue's feeder join (nobody reads that pipe any more), runs its cleanup and exits.
- A loop we do not own (the FEEDS parser's `ProcessPoolExecutor` child, blocked in the stdlib call queue) gets
  `exit_with_parent` as its pool `initializer`: one daemon thread blocks on the sentinel and ends the process with
  `os._exit(0)` (it holds no file, shared memory or state of its own).
- Every new multiprocessing child uses one of these two. Never a polling timer, a zero-timeout `is_alive()` loop, a
  heartbeat-from-parent deadline or a copy of the watch. (The diagnostics handle-attribution sidecar already waits on
  its target's process handle and needs neither; Studio clip workers, the Theme Studio's preview and the preparer of the
  shaders are bound by `core/process/worker_lifetime.py`.)
- Decided (lead's helper, 12 Dec): no Windows Job object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) for supervisor or parser
  children, because every observed orphan was idle in a queue wait (not native code), the sentinel covers both platforms
  where a Job object would be a Windows-only second mechanism, worker native work (decode, prescale, capture reads)
  returns in bounded time and then reaches the watch, and the one unbounded exit wait we can name (the response feeder
  flushing into a pipe nobody reads) is cancelled. Reopen only on a worker seen alive after its parent with a native
  stack; then use `core/process/worker_lifetime.WorkerTree`, never a copy of it.
- Bars: `tests/test_worker_parent_death.py` (a real supervised parent hard-killed, every child gone within 5 s; the
  negative control with the watch disabled in its children only outlives the bound).

**Application services.** State of the app that outlives display generations belongs to the kernel's one service
registry; its production catalogue is empty. The music player will add the client: the link to the music's process,
which alone holds queue, playback and library, and what the app last heard from it. Owners and leases:
`Docs/Contracts.md`, "Application services"; `Docs/Architecture/Application_Kernel.md`. Terminal shutdown retires every
process-scoped resource exactly once through `ApplicationKernel.end`, a bare `QCoreApplication.exit` included
(`tests/test_fatal_exit_backstop.py`).

**Settings-teardown failure stays fatal.** When `stop(reason="settings")` raises, no half-retired generation can be
proven gone, so there is no safe host for a replacement: live services are retired first (exactly once, on the UI
thread) so devices and database handles close, then the process exits with code 1.

## Measurement, proof and tools

Operator music capture and replay format are documented in `Docs/Reference/Harness_Index.md`;
`Docs/Guides/Visualizer_Proofs.md` owns the Vulkan reactivity fingerprint method, local recording-corpus
protection, durable reference compatibility across driver, Windows and ABI updates, warm-window proof budgets and native
timing identity/coverage limits; `Current_Plan.md` owns any remaining proof work. Native performance admission and
Vulkan upscaling eligibility are owned by `Docs/Guardrails/Performance_Optimization_Contract.md`; investigate waste and
churn before upscaling. Spectrum's display-filter ownership, physical motion-span transport and retained family behavior
are documented in `Docs/Reference/Visualizer_Reference.md` under Spectrum display filtering; measured evidence and
acceptance limits live in `Docs/Historical_Work/Spectrum_Filter_Reproduction.md`. `tools/music_recorder.py` is the
standalone DPR-aware 60-second clip UI. Capture remains private to the tool, with no added runtime owner or idle
recorder timer. GODZIP Foundry's FOUNDRIES page starts the operator's tools; its entries and launch contract live in
that same Harness Index.

What each place in the documents is for: [Documentation Maintenance](Docs/Guides/Documentation_Maintenance.md#roles).

## Runtime integration details

### Voxel Sphere orbit, authored alpha and Extruded shadow

A held-left drag's release on Voxel Sphere adds a finite momentum tail on the logical capture clock; only the resolved
endpoint persists, and a re-grab, held-key orbit or preset activation cancels it (R132). Extruded bodies take the fill
swatch's alpha and their edge lines the border swatch's. Extruded Spectrum's **cast shadow** is an option: a flat
strip on the floor behind each bar (operator, 22 Dec; `[~]`;
[Visualizer Reference](Docs/Reference/Visualizer_Reference.md), Extruded Spectrum). The swept screen-space cast
stays rejected (`Docs/Historical_Bugs/R-125_to_R-128_Extruded_Cast_Shadow_Failure.md`).

### Persistent Ban Image

The context menu's Ban Image bans the original local path or remote URL for good; Clear restores without a rescan, and
rotation never checks a ban per pick. Contract: `Docs/Contracts.md`, "Ban Image admission".

### Idle transition preparation

- The next transition may be prepared only after all selected displays finished the current batch. The display manager's
  `engine/transition_warmup.py` owns one serial stream for the runtime, in display order, never two monitors at once:
  steps 200 ms apart, at most 96 per display, each one GUI-thread unit of work after a frame that was rendered anyway (a
  module, a shader file, a table). A new admission, a different reservation, a retirement or a generation change cancels
  the rest. A failed preparation never strands the transition or image delivery.
- **No repaint for warm-up.** The one exception (27 Dec): the last unit draws the next run once on a small stage out of
  sight (`rendering/quick/render/transition_rehearsal.py`), and for that unit alone the core asks for frames, 4 to 8 and
  up to about 30 while the driver compiles. A run ends its rehearsal at once. A display on which nothing moves is not
  woken for it: there the photo stands 30 to 240 ms longer and the run then begins at its beginning (lead, 28 Dec).
- The 200 ms one-shot (`ThreadManager.single_shot` on the bound `TransitionWarmup._take_step`) is an accepted
  exception to "timers are a last resort" (lead, 6 Nov): displays that render nothing have no frame edge to pace on, and
  pacing on frames left them cold. No other timer, `threading.Timer` or recurring clock.
- First-image starts are 200 ms apart; later multi-display starts 400 ms, with duration compensation for the later
  display, never changing the authored durations.

**A run begins with its first drawn frame** (27 Dec). It stands 1 ms into its course until the core has drawn its
program; its course and whole duration start there, and the standing photo stays until then. After 5 s without such a
frame, or when it cannot be drawn, it begins by the clock. A window that shows nothing keeps to the clock from the
start.

### Image cache, prefetch and render-thread rules

- The cache's lock covers only LRU, accounting and protected keys, never logging or a large image's release
  (R-134 to R-145). The prefetch response listener runs below normal priority and a new source batch waits for
  foreground work: `Docs/Contracts.md`, "Wallpaper image cache and prefetch".
- A render-thread job, if one is ever scheduled again, is `QRunnable.create(payload.run)` with a plain Python payload
  holding only weak references to GUI-affine objects: never a Python `QRunnable` subclass or a strong Qt reference
  (R140, the startup abort).
- A first-use trace marker is emitted only on the opt-in frame-trace path and adds no frame, timer, worker or upload.

**Delayed runtime callbacks join the single-shot registry (AC-10, 7 Nov).** Every delayed callback a display-generation
owner schedules is a `ThreadManager.single_shot` on a bound slot (held weakly) whose owner reports the generation
(`_runtime_generation`), or a callable tagged `_srpss_runtime_generation`, so the generation's
`cancel_scheduled_single_shots` edge cancels it. The deadline of a change of the Visualizer's mode is
`VisualizerModeChange._on_deadline`, cancelled where its request ends
(`tests/test_visualizer_transition_deadline_registry.py`, `tests/test_visualizer_mode_change.py`). Raw
`QTimer.singleShot` remains only for 0 ms deferrals and `main.py`'s CLI/auto-accept timers (and the opt-in perf driver
`core/performance/visualizer_switch_abc_driver.py`); `tests/test_lifecycle_hygiene_guards.py` fails any other delayed
one. **Cancel, never only fence:** a Settings exit renews the widgets inside the same generation, so that generation's
cancel edge never runs; a deadline invalidated only by a token or serial stays pending (a QTimer under the application
holding its closure), one more per exit. An owner that fences a delay of a second or more keeps the `single_shot` handle
and cancels it wherever it bumps the token (`widgets/feed_runtime.py`, `steam_followed_runtime.py`, `reddit_runtime.py`,
`friend_pulse_runtime.py`, `weather_runtime.py`); the guard fails a token bump beside a dropped handle. A closure over
an owner is never stored on that owner's own child (a cycle the destruction barrier, reference counting only, refuses):
such links hold the owner by `weakref` (`QuickDisplayRuntime`'s pixel-shift defer check and hold target). The Media
OS-volume write debounce (`widgets/media_volume_runtime.py`, 80 ms, token-fenced and generation-tagged) is an **accepted
coalescing exception** to "timers are a last resort": it coalesces a slider drag into one OS write and is not a cadence
timer.
