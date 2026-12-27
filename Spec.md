# SRPSS Specification

Canonical durable architecture and product-behavior contracts. [Current Plan](Current_Plan.md) owns sequence under the
[live plan policy](Docs/Guides/Documentation_Maintenance.md#live-plan-and-task-checklists); durable
regression/failed-method history belongs under `Docs/Historical_Bugs/`, while ordinary chronology belongs in source
control.

Reddit acquisition and independent Reddit 1/2 setup are owned by
[`Docs/Reference/Reddit.md`](Docs/Reference/Reddit.md). Arctic Shift is the canonical default provider for new
profiles; explicit saved provider choices remain respected. The existing provider, reservoir and SettingsDraft
owners govern transport, last-good content and setup edits; no automatic provider substitution is introduced.

Recurring service timer handles are terminal on stop: the owning handle stops and
defers Qt destruction, which releases callbacks and passive resource registration.
Gmail's retained family adapter carries the display generation into its shared
runtime lease, including generation 0; final lease retirement removes the shared
owner without shutting down the process-wide backend.

Operator music capture and replay format are documented in `Docs/Reference/Harness_Index.md`;
`Docs/Guides/Fast_Reactivity_Baselines.md` owns the Vulkan reactivity fingerprint method, local recording-corpus
protection, durable reference compatibility across driver, Windows and ABI updates, warm-window proof budgets and native
timing identity/coverage limits; `Current_Plan.md` owns any remaining proof work. Native performance admission and
Vulkan upscaling eligibility are owned by `Docs/Guardrails/Performance_Optimization_Contract.md`; investigate waste and
churn before upscaling. Spectrum's display-filter ownership, physical motion-span transport and retained family behavior
are documented in `Docs/Reference/Visualizer_Reference.md` under Spectrum display filtering; measured evidence and
acceptance limits live in `Docs/Diagnostics/Spectrum_Filter_Reproduction.md`. `tools/music_recorder.py` is the
standalone DPR-aware 60-second clip UI. Capture remains private to the tool, with no added runtime owner or idle
recorder timer. GODZIP Foundry's FOUNDRIES page starts the operator's tools; its entries and launch contract live in
that same Harness Index.

Visualizer defaults and hover/Edit preset-navigation controls are documented in
[Visualizer Reference](Docs/Reference/Visualizer_Reference.md#preset-navigation-glyphs).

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
`Docs/Future_Work/Linux_Native_Core_Investigation.md`. The per-profile Linux payload is the shared distribution source,
not another renderer. Compile, runtime and physical-desktop evidence remain distinct.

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

Visualizer process model (native core P2): the Visualizer's audio capture, DSP and
logical tick run in one engine worker process (`WorkerType.VISUALIZER`, leased by the display's Visualizer owner and
retired with it); the main process sends control edges and presents the worker's frames from shared memory, so the
tick no longer holds the main process's GIL. In process is the bounded fallback when the worker cannot run or keeps
failing, and the `--viz-in-process` diagnostic control. Automatic fallbacks log their reason at WARNING/ERROR;
capacity-contract violations remain terminal. The worker is the default on every platform; it is measured and
accepted on Windows. On Linux it has run in Debian under WSL2 (its start, its wake pipe, a killed and a suspended
worker: `Docs/Future_Work/Linux_Native_Core_Investigation.md`); a physical Linux desktop and PipeWire stay unproved,
and the in-process fallback is the safety net there.
A session whose cadence stops stepping while its process still answers heartbeats fails closed and is recovered like
any failed session. The worker path draws the in-process path's pixels (gate 2, recorded 11 Nov 2026 at non-default
settings for every mode). The session's wake pipe crosses to the worker as a pipe handle on Windows and as a name on
POSIX; no control message registers a descriptor with the multiprocessing resource sharer.
Contract: `Docs/Contracts.md` "Process path".

The exact PySide6/Qt runtime pin is owned by `requirements.txt`; the native SDK/private headers must match it.
Vulkan (the native core) is the default production graphics API since the flip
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
this start fell back to OpenGL the row shows the reason. A profile from before the row existed (its `opengl` was a
repair, not a choice) reads as the default once and is stamped. The key is per machine and never travels in an SST
transfer.

The native core's current ABI is owned by `native/core/src/abi.h`. It probes `VK_EXT_mesh_shader`, reports it in the
device facts and draws mesh-shader passes (`Docs/Tasks/Design/N6_7_Mesh.md`; Waveform's floor stones are the first use,
the ice ceiling is the next), and it recovers from device loss on Qt's threaded render loop.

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

**Build execution owner:** Agents may edit/review build source and inspect reports. The lead has standing
authorization for **GitHub native-module builds** through `tools/build_runner.py --mode github --run --select <jobs>`;
native compilation never runs locally. Frozen product/helper/installer builds, publication and live/load runs follow
the current operator authorization in `Current_Plan.md`; the standing native-module authorization does not authorize
those gates. Subagents do not dispatch builds. Use focused checks in proportion to a change rather than automatically
requesting a full suite. `Docs/Guides/Python314_Cutover.md` owns current interpreter/toolchain details.


`tools/build_runner.py` owns build execution and dispatch. One active process owner places the Windows build root in a
kill-on-close Job Object before resuming it; Emergency Stop and runner shutdown cancel that tree and prevent queued jobs
from starting. Operator abort is distinct from compiler failure. A new run creates a fresh owner. The Screensaver job
compiles once and publishes the same binary twice: `release/screensaver/SRPSS_Screensaver.scr` and
`release/diagnostic/SRPSS_Screensaver_Diagnostic.scr` (checked byte-for-byte against the compiled binary). The published
file's name selects the diagnostic flavour at startup (`core/build_profile.py`: exactly `SRPSS_Screensaver_Diagnostic`,
read from the launched binary's long path), so there is no Diagnostic job or second compile (operator direction,
2026-10-10). Builds compile without a console; the diagnostic flavour opens a terminal only with `--debug`, so
installing it from Explorer or running a soak never pops one. Screensaver and Dashboard each have an installer; what
each is and does is described once, in `core/product.py` (Contracts, "Products"). Build concurrency remains
script-owned. The Linux Dashboard job uses the GitHub CLI and runs `scripts/linux/build_from_windows.ps1`, which builds
on a GitHub Ubuntu runner and downloads `release/linux/SRPSS-<version>-linux-dashboard-x86_64.tar.gz` (the Linux
Screensaver is never built). The Linux job compiles on GitHub (`Docs/Guides/Linux_Guide.md` §7). The **GitHub Remote**
tab builds Screensaver and Dashboard on GitHub-hosted Windows runners through the same venv workers, downloads them to
staging, validates them against a manifest and the requested pushed commit, and only then publishes them into
`release\`; its opt-in local installers package only builds validated in the same run whose repository installer inputs
equal the built commit (`Docs/Guides/GitHub_Remote_Build.md`). Dashboard uses its own Settings profile and shares the
Screensaver data root for caches and credentials. Credential protection is owned by `core/windows/dpapi.py`: Windows
DPAPI and Linux Secret Service AES-GCM. Linux authenticates the credential purpose (Steam, Gmail IMAP or Gmail OAuth),
refuses locked keyrings without invoking prompts, and keeps GUI credential status checks free of D-Bus calls.
`core/gmail/imap_credentials.py` owns IMAP worker persistence and Linux plaintext adoption/removal; the GUI backend
commits prepared state after its lifetime fence. Legacy-token compatibility is maintained in
`Docs/Architecture/Persisted_Input_Compatibility.md`; native Linux keyring validation is tracked in `Linux_Plan.md`.
Linux per-user application-directory identities and migration/refusal rules are maintained in
`Docs/Guides/Linux_Guide.md` §2; they do not rename the Settings profiles or shared data root. Settings storage and
migration: Settings state, below.

Installed acceptance does not block source work.
The canonical runtime dependency probe reads the four exact Qt pins from `requirements.txt` and checks both
distribution metadata and loaded PySide/Qt/shiboken versions before compilation, in Normal and Venv modes.
Build Runner owns the QRC prerequisite before any selected runtime-product jobs. It delegates deterministic
generation to `tools/regen_qrc.py` using the selected mode's interpreter; resource child processes share its existing
cancellation owner. Direct build scripts invoke the same prerequisite. A generation failure prevents compilation;
unchanged resources do not recompile for each job. Before any expensive PowerShell product compilation, Build Foundry
and the direct worker both clear that job's canonical `release/<product>` directory. A locked old artifact therefore
fails before compilation rather than after a full Nuitka run, and publication retains one bounded four-attempt retry for
a transient Windows handle race. Every Screensaver and Dashboard runtime build also
writes a persistent Nuitka compilation report and a compact footprint JSON into `logs/`: artifact/published bytes,
file count, largest payload files/top-level buckets, and QRC source-vs-generated-module reference sizes. These reports
describe the current build only and exist to identify real package/dependency bloat before exclusions are added.
Themes and presets retain their loose editable packaging.

The frozen QML package contract is evidence-gated rather than `qml`-means-everything. Project-authored QML currently
imports `QtQuick` and `QtQuick.Effects` (the saver scene and everything shared) plus `QtQuick.Controls.Basic` and
`QtQuick.Shapes`, which are the Settings-side Studio's only (`ui/studio/qml`, never the saver scene); the shared
build-layout authority checks both QML trees and rejects any other external QML namespace until the package contract is
deliberately reviewed. Nuitka's broad QML scan is therefore pruned for source-proven unused families, including
WebEngine, QML PDF and the `qpdf` image plugin, VirtualKeyboard, Qt3D/Quick3D, the non-Basic Controls styles (the Basic
closure the Studio imports is kept), Charts/Graphs/DataVisualization and Location/Positioning. Screensaver, Dashboard
and their Venv workers use the same exclusion authority; the diagnostic file is the Screensaver binary itself. Qt
Multimedia and the FFmpeg it needs are in no product: the two sounds of the app (a new mail, Jedi Mode) play through its
own audio core, `core/audio/app_sounds.py` with the module `_srpss_app_sound`. QtQuick/Qml/Effects,
QtGui's OpenGL context surface, NumPy/OpenBLAS and other currently owned runtime dependencies are not removed merely for
size. The PySide6 QtQuick binding has a binding-level dependency on `PySide6.QtOpenGL`, even though SRPSS application
source obtains `QOpenGLContext`/`QSurfaceFormat` from QtGui and queries the current context through Qt-resolved function
addresses. Therefore `PySide6.QtOpenGL` and the native `Qt6OpenGL` substrate are mandatory frozen dependencies and must
not be pruned by source-import reasoning alone. `Qt6OpenGLWidgets` remains outside the runtime contract because the
QWidget/QOpenGLWidget presentation path is retired. `opengl32sw.dll` is retained unless a frozen-runtime acceptance
probe proves that this particular PySide/Qt Windows package does not require the fallback loader path; hardware OpenGL
4.6 remains the actual runtime floor, but that policy is not evidence that a Qt deployment support DLL is loader-safe to
remove. Linked framework DLLs belonging solely to QML namespaces rejected by the authored-import allowlist may be denied
only when the current frozen dependency graph and runtime acceptance both agree. WGL remains a valid Windows OpenGL
platform surface and must not be confused with WebGL. A new dependency cut requires a fresh current-build report plus
runtime acceptance of the affected surface.

Screensaver and Dashboard each have an installer. Their two canonical `.iss` files are self-contained and each requires
Inno Setup 6.7.2 or newer, deletes the previous expected `Setup_*.exe` before compilation so failure cannot masquerade
as success, and owns the same fixed SRPSS installer visual language (`modern dark slate includetitlebar hidebevels` plus
a charcoal wizard surface). No third installer-visual include is an authority. This is an installer-specific VCL
presentation contract, not a second Settings Theme renderer and not a user-selectable theme. The existing transparent
`SRPSS.ico` is the single brand asset: `SetupIconFile` owns the executable/window icon while each installer loads that
ICO into Setup and Uninstall's small wizard bitmap plane with transparent background handling. The explicit ICO
`[Files]` entry is first so early extraction does not traverse the solid runtime payload. Build Foundry discovers Inno 7
before 6, retains explicit override/PATH fallback, and removes stale expected installer output before invocation. The
Screensaver installer preserves immutable imagery in the QRC package. The Dashboard installer's recursive release
wildcard is the one app-payload copy. The obsolete `ui/assets/installer/LogoBMP.bmp` has no remaining installer or Build
Foundry owner and is retired rather than retained as dead source baggage.

For venv products, the Foundry first invokes the existing worker's preparation-only mode, which returns before
build-directory mutation or compilation.

## Retired presentation architecture

The legacy `DisplayWidget` / QRhiWidget / `GLCompositorWidget` physical path is retired. The accepted Quick runtime is
the sole production presentation authority; the old path is not rollback architecture, a facade, test convenience or
fallback. Caller-dead residue is cleanup debt and must not be rebuilt merely to satisfy stale tests.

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

Static UI paint evidence for unification is indexed in
`Docs/Audits/Theme_Hardcoded_Colour_Inventory_2026-12-05.md`; it does not assign new roles or establish runtime pixels.

One **Appearance Theme** sets the Settings window and the widgets together (`[~]`, 22 Dec 2026): one document
(`.srappearance`), one list on the Themes page and one stored choice, `appearance.selected_id`. An older profile's pair
of themes, Custom and own files are converted once at settings load without changing a look, after a verified backup.
Contract: `Docs/Architecture/Settings_Theme_Architecture.md` → One Appearance Theme.

The list has four-colour palette previews and a favourite star. Favourites stay above the rest without selecting or
activating another theme; previews and favourites do not change theme files.

Light semantic palettes use a shared, reversible font-weight presentation policy in Settings and runtime text.
It preserves the stored font choice and dark-theme matching, with actual variable weight rather than a rounded static
face request. Ownership and native-validation boundaries live in `Docs/Architecture/Settings_Theme_Architecture.md`.

Settings disclosure rails use the existing widget/layout hierarchy through shared bucket builders. Connect only
visible relevant rows and nested headers, terminate at the last child and exclude explanatory/status annotations.
Use semantic border colours and a shared child gutter; preserve values, lazy loading, accordion persistence and
sibling alignment. Layout/paint events own updates, without polling, refresh timers or a duplicate hierarchy.
Widgets → General → Appearance owns the global Show Glyphs and default-on Show 3D Control Hints preferences.
The latter reveals noninteractive RCC artwork briefly in eligible bordered 3D views, with one five-second
physical-hover visit and smooth fades. Suppressed/disabled/retired presentation cannot leave an active observer
or restart the same visit through menu/Ctrl changes. Settings collection remains with the existing deferred save.

Settings remains a frameless translucent QWidget top-level. `SettingsThemeSpec`, the theme's Settings half, is the
semantic visual authority and compiled Default Dark is the unconditional no-file fallback. A theme may request `off`,
`acrylic`, `glass`, `frosted`, `mica` or `smoked` and must pass strict whole-theme validation. The shared runtime
composition derives material density and ink from the authored recipe without mutating it:
`Docs/Architecture/Settings_Theme_Architecture.md`. Schema v6 owns `about.art.liquid`, the explicit Settings-only colour
used to recolour only the masked liquid/background field in the two About artworks while preserving source shading,
alpha and all unmasked artwork. Every shipped theme seeds this role from its own primary accent (`chrome.outer_border`
RGB at full alpha); Nocturne Split therefore uses its pink-red primary accent while other themes use their own primary
colour. Schema-v5 user themes migrate the new role from that same existing primary accent rather than failing
whole-theme load.

The current Windows Settings top-level is a layered HWND. Enabled materials use the proven
`SetWindowCompositionAttribute` AccentPolicy blur family:

```text
Glass/Acrylic/Frosted/Mica/Smoked -> ACCENT_ENABLE_BLURBEHIND (state 3), no native tint
Off                             -> ACCENT_DISABLED        (state 0)
```

`ui/settings_surface_composition.py` owns the cached combined-stack projection. `SettingsThemeSpec.window_surface()`
composes the resolved material tint and semantic shell once in Qt; Glass has no material tint. Settings, Studio and
Foundry share that fill and native request. Non-Windows uses an explicit neutral underlay with the same Qt fill.
The native adapter retains its exercised state-4 primitive, but product composition does not select it.
Native rounded-corner clipping remains a separate open acceptance gate. AccentPolicy state 3 is
not the documented `DwmEnableBlurBehindWindow` API and must not be reasoned about as though those mechanisms were the
same.

DWM system-backdrop/redirection-bitmap experiments are not part of the current Settings contract. Reintroducing them
requires an intentional window/presentation architecture change and new physical proof, not a theme tweak. Native
activation is not repaired by timers, duplicate calls or QSS replay.

`themes/dark.qss` is retired and physically absent, not theme authority. Production Settings/tray code has severed the
loader/caller dependency; the surviving structure is owned by narrow renderers and semantic visual values remain in
`SettingsThemeSpec`. The file-absent runtime/build matrix is accepted. Do not restore a loader, copy the QSS
blob/literals elsewhere, use native-backdrop workarounds, or add a fail-open theme path. The complete permanent contract
is `Docs/Architecture/Settings_Theme_Architecture.md`.

## Guided Setup / Quick Start

With no picture source Settings opens Guided Setup after its show, always; closing without a source is refused by the No
Image Sources popup. Quick Start reruns it by hand. Both use normal Settings owners and shared source/account/theme
operations. Guided Setup edits a draft: nothing persists until Finish (or Keep Changes when leaving early). Account
setup requires the calling thread's interactive Default desktop. Arrange stages the canonical CUSTOM session and shared
commit (Settings → Layout, or Guided Setup's Arrange step), with content-sized anchored placements and Runtime Edit's
own sizing functions (one gesture saves one entry in either editor). It draws the saver's own geometry: sizes measured
through each family's QML on detached items, placement by the saver's anchor, stacking and Media-docking functions; once
anything is placed, Apply saves the whole canvas because CUSTOM is global. It admits no provider, scene or audio
runtime. Static previews are release assets, never live render work in Settings. Product and ownership details:
`Docs/Reference/Guided_Setup.md`.

## Runtime Widget Themes / semantic visuals

The runtime Widget Theme is the widget half of the selected Appearance Theme (`WidgetThemeSpec`); its renderers never
read the Settings half. The Themes page's second section, Style Overrides, has a row for each shared surface (Cards,
Card Borders, Headers, Media Bar, Settings Window) with its colour, surface and opacity, and Card Border Width: a colour
edit makes a working copy of the theme in settings (`appearance.custom`), everything else is the user's own value on top
of the theme's, one key and one Undo step a control. One resolver admits the stored width for every card (ordinary
families, the Visualizer card, the Studio's live card chrome):
`core/settings/default_contract.py::resolve_card_border_width_px` clamps a finite number to 0-12 px and draws a fraction
as stored; anything else (missing, non-numeric, NaN, infinite) is the canonical default. The page's integer spin shows
and saves whole pixels through the same module (`resolve_card_border_width_setting_px`, the drawn width truncated); no
consumer restates the clamp. Branded-header family colour swatches are retired; header Fill/Text/Border resolve through
Widget Theme semantics instead of a Media/Gmail/Reddit/Steam Settings bucket. Existing non-header per-family colour
swatches remain higher-precedence only when intentionally authored. `Reset All Colours to Theme` asks, then puts every
ordinary widget's colour fields (and card alpha fields that make a colour explicit) back to canonical implicit-Inherit
values, in one write that Undo takes back; it never runs at startup and never changes the selected theme or its working
copy. Specialized optional visual roles are sparse and inherit through one resolver
(`intentional family override -> exact role -> semantic parent -> local/current semantic value -> preserved fallback`);
`local.*` roles are presentation context and never persistence. Visualizer-authored colours remain outside this generic
reset/theme authority. The retained Context Menu has no family override and consumes the generation-scoped Widget Theme
palette directly.

Clock is semantic through shared `card.text` when its family swatch remains canonical.
Abandonment Issues' archive/BACKLOG accent is the specialized `abandonment_issues.accent -> widget.accent` role; the
block consumes that accent while its label consumes ordinary themed text for contrast.

Live Settings theme publication must distinguish Python wrapper lifetime from C++ QObject lifetime. Registries may use
weak references for ownership, but before applying live QSS they must verify that the PySide wrapper still owns a valid
C++ QObject and prune stale wrappers. A stale deleted wrapper is cleanup, not a renderer failure; an exception from a
still-live renderer remains transaction-fatal and rolls the theme back.

Runtime card surfaces: **superseded decision (6 Nov 2026).** The Sep 2026 Glass/Acrylic card experiment stays rejected
(no schema field in Widget Theme files, no card-material Loader, no background capture/layer, mask tree or material
cadence callback; its record is `a36fd32d:Docs/QtQuick_Migration/Rejected_Card_Material_Experiments_2026-09-02.md`), and
the wallpaper and its transitions (the native core's background layer) stay directly composited under the display scene.
Card surface materials returned through a different design, `Docs/Architecture/Card_Surface_Materials.md`:
the surface of Cards under `Themes -> Style Overrides` (Theme default, then Normal, Acrylic, Glass, Frosted, Mica,
Smoked) is inherited by ordinary cards and the Context Menu, with an explicit `widgets.<id>.surface_material` winning.
Theme follows the active theme's `card.material` (Card_Surface_Materials.md section 4). Non-Normal surfaces sample one
per-display backdrop that reads the already-drawn frame. Settings-window Glass/Acrylic is drawn by the native
QWidget/HWND backdrop; a theme names the same material for its cards (AC-17, 7 Nov 2026), so the runtime reads only the
widget half.

The opacities under Style Overrides are stored in `widgets.global`, each bounded to -1..1 with neutral zero. They adjust
surface density through `core/settings/surface_opacity.py`, leaving text, borders, shadows and authored theme files
independent. Settings solves combined layers before deriving readable semantic ink; widget materials retain their
actual-ink contrast guard. One shared backdrop per display remains the only runtime card capture owner. Contract:
`Docs/Guides/Custom_Style_Implementation.md`.

The shipped themes are `.srappearance` documents and their own source, including deliberately light/white-adjacent and
silver/metal palettes; `tools/ship_theme.py` takes one that the Theme Studio exported into the pack. The
folder owns membership; documentation does not pin the editable pack count. A theme's name ends with its material tag
(`[Glass]`, `[Acrylic]`, `[Frosted]`, `[Mica]` or `[Smoked]`; operator, 8 Nov 2026: one material per theme, the Settings
window and the cards alike), and its ID holds none, so a theme that changes material stays the chosen one. Source/dev
reads `<repo-root>/themes`, every Windows frozen/installed flavour `%ProgramData%\SRPSS\themes`; a user's own themes lie
in `%APPDATA%\SRPSS\themes`. Both installers replace the shipped documents and never empty the folder; frozen runtime
does not merge the bundled extraction/app-local copy into the active catalogue.

Linux maps the shared curated family to the user's XDG data home through `core/platform_paths.py`. Immutable
package launchers deploy missing curated data through the Linux deployment owner before product startup, preserving
existing authored catalogues and keeping theme discovery read-only; details and acceptance are in
`Docs/Contracts.md` and `Linux_Plan.md`.

Immutable application assets are Qt resources. Their canonical sources live under `ui/assets/`, grouped by ownership;
`ui/resources/assets.qrc` embeds ordinary fonts, UI icons, branding and widget imagery under `:/srpss/...`.
Qt image APIs use that path; QML uses `qrc:/srpss/...`. Consumers must not resolve install directories or extract
resources back to disk. Frozen products do not ship duplicate loose imagery.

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

Lazy Settings family bodies follow the same lifetime discipline as runtime families. Before a section is retired or its
QObjects receive `deleteLater()`, invalidate queued/coalesced UI callbacks that were admitted under the old section
generation and remove retained references to its labels/combos/anchors/other child controls. Any later generic refresh
must validate the underlying C++ QObject (`shiboken6.isValid()` or equivalent) and fail closed on a stale wrapper. Do
not solve deleted-object failures with timers, event-loop pumping, leaked hidden sections or family-specific unload
exceptions.

## Shared 3D rendering foundation / dormancy

Usu character authoring material lives in the local working checkout under `assets/usu/` (see its Windows-local
`README.md`, not bundled in normal GODZIP handoffs). The Blender source and review renders are authoring assets; they do
not admit a runtime Visualizer, rig, animation or engine export. Asset modelling and approval notes stay in the
Windows-local `assets/usu/README.md`; they do not belong in `Current_Plan.md`.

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

**Consumer-driven prerequisites:** framed modes consume proven G0/G1/FC/G3A and only the G2/G3B subset
demanded by their actual materials. Shared work stays import-safe/dormant for nonconsumers; ribbons/volumes are
not blanket prerequisites. `Current_Plan.md` owns active sequencing/acceptance, `Future_Work.md` routes deferred
consumers, and `Docs/Reference/Scene3D_Resources.md` / `Docs/Reference/Visualizer_Reference.md` own shared contracts.

The operator's authorized 28 October drift, stream, framing, visibility and ray-control follow-up lives in
`Docs/Reference/Extruded_Bubble/Motion_Reactivity_Viewport_Plan.md`; that scoped follow-up is accepted reference
material and reopens only for a concrete new defect. Framed edge resize changes the observed aperture of a fixed world,
preserving authored lens/eye and the basic rectangle; stream transport is independent of bubble size/fusion. Rays have
honest strength endpoints, independent modulation and shimmer. Drift uses signed per-consumer gains on the sole logical
clock; free populations default0 while wakes retain parent path/history/inertia. Combined recorded/native and later
performance gates remain distinct.

**Extruded Bubble** (`extruded_bubble`) owns its logical 3D population, reactive evolution, Settings and frame runtime
on the sole Visualizer clock, using existing audio feeds. Original Bubble remains independent and supplies the minimum
musical response-scale reference. Large-body phrase-edge support must not outlive the current positive body change and
pin size through falling music. In idle every reactive aspect settles slowly into its collapsed/resting state, leaving
room for expansion on music return; an autonomous idle oscillator is not the target. Size, drift/sway, stream, rays,
emission and ambient/surface motion must all remain gentle while idle. Authored particles remain visible while losing
glow and most of their active size. Ordinary/fused bubbles remain at their smallest resting size without breathing and
keep slow physical source births, travel, surface breach where applicable and scene exit. Idle must not freeze their
lifecycle or hide the population. Free bead chains instead fade out smoothly and fade back in with musical activity; a
stalled visible chain is not an acceptable idle state. Small free-chain bubbles need only modest musical size
contraction; their idle disappearance uses opacity. Ordinary size reaction resolves quiet contraction independently of
loud expansion, with distinct large/small rest calibrations. Particle Amount controls squared density at constant
per-point radiance; existing logical activity separately releases displayed particle radius and glow. Subpixel energy
retains the authored radius when display contraction reaches the existing raster floor; SCENE physical fades still use
the contracted radius. Zero authored amount still draws no particles. BEAM lighting preserves the pre-regression
artistic fan, Source→End axial fades and selective four-bubble attenuation. Beam Width1x retains the accepted footprint;
changes scale its angular spread/concentration. SCENE uses a fixed-world march: Surface density backprojects to the
actual water plane and shares the sun's broad structure; Deep density radiates from the physical Light Source. Its
selective shadow sample uses the contribution centroid and ignores blockers behind the emitter. These are two explicit
lighting choices, not a fallback. Further physical-field experiments are confined to SCENE; do not retune BEAM to force
that model. Shared positional-light optics, moving all-angle quality and complete diffusion remain acceptance work. The
restored BEAM equations are an explicit artistic baseline: its fixed-depth masks/attenuation are retained
approximations. SCENE physical-light experiments must not replace them or migrate P1 to another coverage mode. Minimum
size is a separate requirement from excursion, particularly for the big population. The scene exists independently of
camera pose; projection and material lifetime opacity must not relocate populations or replace transparency with
geometric shrinking. Detailed requirements: `Docs/Reference/Extruded_Bubble/Target.md`; measured failures and native
2D/EB comparison: `Docs/Reference/Extruded_Bubble/Investigation.md`. EB's fixed orbit target is the fixed tank centre,
at the nominal 15-world-unit reference distance for a reset view. It never follows stream nodes or populations. Authored
orbit/pan/dolly/offset values remain independent of physical simulation; camera reset must look into the authored tank
rather than begin in its inlet plane. The finite populated-world option is operator-authorized: movement stops before
the eye leaves useful populated water. A joint pure resolver admits the actual eye with three world units of clearance
from every tank face; the effective existing XYZ offset is shared by hydration, flight/orbit/pan/dolly, Aim and all
special 3D editors. No separate rendered eye, camera-following actors, count multiplication or artificial tank walls
implement this boundary. Legal canonical home remains unchanged. Domain containment does not establish visual density or
idle readability. Preset starting-view metadata owns pose; independently admitted Camera Field of View remains an
authorable mode control in the normal preset snapshot. A reset's canonical lens policy does not prohibit that authored
value. **Perspective is the only camera projection** for every framed 3D mode (Extruded Bubble, Waveform Ribbon
(`waveform_ribbon`), Neon Lake and future modes). Orthographic was removed outright on 5 Nov 2026 (operator: "you can
kill it"): there is no Projection control, no per-mode `*_camera_projection` key and no parallel-ray code path. A saved
or authored `Orthographic` value is forward-stripped on load as a retired key
(`core/settings/visualizer_retired_modes.py`) and the scene renders through its own Perspective camera with every other
authored camera value unchanged (`Docs/Architecture/Persisted_Input_Compatibility.md`). The Perspective camera applies
consistently to geometry, ray origins, footprints and optics; cubemap probes are Perspective too. No post-image warp,
per-bubble roundness patch or separate camera cache.

EB lighting is subject to the physical-authority repair contract in
`Docs/Reference/Extruded_Bubble/Lighting_Authority_Repair.md` (partially implemented, visually unaccepted): one
directional Surface or positional Deep emitter governs medium light, core glow, bubble glints, world-space ray
scattering and attenuation. Ray Source/End can author the illuminated region but not a contradictory second emitter.
BEAM retains its accepted stylized footprint; SCENE scattering is bounded by the fixed physical tank. `Light Type`
remains Surface/Deep. Independent `Lighting Coverage` BEAM/SCENE defaults to BEAM for existing presets; Beam Width
defaults to1x and scales the BEAM light footprint. SCENE scattering uses the fixed tank, directional sunlight or actual
Deep Light Source, ignoring the unused beam path/width. Motion `Emission Geometry` remains independent. No preset/Custom
overwrite or automatic coverage migration is permitted. Physical lighting, broad-beam fidelity, native all-angle
quality, SCENE grouping and surface retirement remain active visual acceptance work, not blanket spec compliance.

EB positions/radii, sources and stream bases use physical world units before contact and immutable capture.
SCENE refill derives its passage length from the same selected physical inlet faces and actual box tracks;
the longest tank dimension is not a substitute for the stream's residence geometry. Existing admission pacing,
source-only births, overlap rejection and authored population ceilings remain authoritative.
Rendering packs them directly; authored global counts never multiply by camera sector. Reacted radii govern
contacts and wake attachment, while nominal size remains independent for mass and modest bead dimensions.
Ordinary/fused geometry shares projection/depth and the existing near-defocus owner. Lifetime alpha is material
opacity, including coherent union weights; a pop is a gentle opacity retirement with musical radius independent.
Stochastic tiny-shell material membership is stable-ID-owned; a breathing radius must not reseed sparkle state.
Optical wall thickness remains authored geometry; pixel-footprint filtering must not thicken the traced wall
or erase its air core as a bubble recedes.
The water-plane exit applies only to Sunlit Surface. Deep Light retains physical world bounds and,
for BEAM emission, its authored End; an invisible Surface ceiling must not retire Deep identities.
SCENE procedural opacity fades at physical entry/exit and wall crossing over distances tied to the actor's
footprint. A broad fraction of the tank's transverse width must not hide valid interior populations.
Existing Light Strength owns glint-proxy radiance, analytic and tiny-shell/bead/snow glints, water glow/caustics,
shaft compositing and particle direct scattering exactly once. Already-lit proxies bypass a second particle gain.
Independent environmental fill and the particles' faint ambient phase remain when direct strength is zero.
Deep particle phase uses Source at each physical particle; the eye's source direction cannot substitute for it.
Surface analytic glass highlights share the refracted sunlight direction used by particle lighting
and probe glint placement. Translating directional-light endpoints together must not move that emitter.
Deep analytic glass uses Source direction at each local traced interface or matching homogeneous
lens exit, transformed through the actual camera eye/basis. Light End must not redirect a fixed positional
Source's glass highlight. This is positional direction ownership; shared attenuation/finite-source optics
and the existing fused tangent-sphere approximation remain separately subject to visual acceptance.
Near-lens ordinary and fused shells have render-only footprint protection: around half the viewport
they require strong defocus even at low aperture; near-full-viewport/extreme proximity must gently
fade/cull rather than become a sharp screen-filling wall. Sensor-clipped extent and per-member union
handling preserve off-axis slivers and smaller neighbours. The physical identities, radii, contacts,
motion and wake ownership continue independently of this temporary presentation opacity.

EB large bodies breathe significantly downward in softer passages and carry sustained body specifically during
sustained loud passages. Ordinary small size follows changing vocal/high body rather than a bass/transient-held
plateau; emission, drift, stream and rays retain changing authority beneath held bass. Counts remain normalized
passage occupancy. Sustained Response must strengthen loud large support and change responsiveness without
inflating held ordinary smalls. Preset/Range controls must produce meaningful, separately verified effects.
EB derives passage at its frame-runtime boundary from the same admitted fixed-scale body tuple used for breathing;
it never reads the shared bar-loudness passage scalar. Existing simulation shaping/followers then place Range
endpoints. Recorded PCM reanalysis must exercise this same boundary, without mixing historical passage with new
body bands. Original Bubble and the shared analysis remain independent.
Tiny traced shells use a perpendicular-distance sphere discriminant, avoiding subtraction of large squared
camera distances. Idle/subpixel stability must be verified through real reflection/transmission and composition,
not coverage alone; do not conceal numerical flicker by dimming, changing radius or increasing samples.

EB view-aware overlap interactions supplement physical contacts using the existing camera's derived projection;
they must not redefine the population around the camera or teleport separated geometry. Pops are extremely
gentle opacity fades. Correct world/source placement, perspective, transparency, depth attenuation and near DoF
must first make depth-separated overlaps readable, as in the copper mock. Preserve convincing crossings;
projected intersection alone is not an automatic interaction trigger. Fixed-camera crossing proof comes before
the later Auto Rotate challenge; detailed
interaction and class/count acceptance gates remain in the focused target and current plan.

Future 3D modes/effects should therefore begin by inventorying the files above, then add the smallest missing substrate
needed by the real vertical feature. Do not cargo-cult Block Spins' transition-specific projection/math, and do not
distort an existing helper merely to claim reuse.

## Ordinary widgets

Ordinary CUSTOM semantics are divided between family-owned retained QML paint/reflow and the shared session-owned
Edit/persistence path. A semantic child-role list declares stable identity and real paint targets, not live
normalization values, visibility or provider snapshots. The selected Edit delegate resolves the current family-owned
normalization and paints through the actual retained transform/clip chain; a change in size or readiness must not
replace a selected role delegate. Repeated content exposes meaningful editing units, not overlapping per-primitive
handles: System Stats uses header, top separator and one complete metric stack; Friend Pulse uses grouped row/grid
representatives. No parallel geometry owner, polling, normal-render Edit observer or per-pointer Settings writes are
allowed.

Gmail and Reddit/Reddit2 expose widget-wide semantic columns: top grips reorder, while the solid spans' endpoints
adjust text start/width and truncation through shared child geometry. The existing CUSTOM transaction retains both
order and geometry across Save/Cancel, Undo and layout slots. `Docs/Guides/Custom_Child_Geometry.md` owns the contract.

```text
provider/backend/runtime/cadence/actions
-> stable presentation model/state
-> retained Quick pixels
```

Current proven patterns are deliberately heterogeneous:

- Clock: shared `GlobalClockTicker` + stable models; no invented service;
- Weather: neutral manager-owned runtime service + retained model;
- Media: runtime-generation shared owner with display leases, separate narrow volume/mute owners and a process-engine
  artwork provider;
- Reddit/Reddit2: separate configured member runtime services/models using shared family policy;
- Gmail: runtime-generation shared Gmail owner/backend with per-display lease; with no saved sign-in method it uses
  IMAP with an app password (`core/gmail/gmail_bootstrap.py` `DEFAULT_BACKEND_MODE`; `Docs/Contracts.md`
  owns the rule);
- Achievement Pulse: neutral Steam runtime/preparation/cache/selection ownership. `Progress Pulse` is a presentation of
  the existing Total field: the first numeric value establishes baseline, later numeric changes emit one presentation
  edge, and the 2 s build / 3 s decay is QML animation frame demand only—no second refresh, polling, worker, thread or
  application timer. `Shelf Style` is a presentation-only alternate for the supporting fields and reuses existing Steam
  metric/accent/text semantics;
- Abandonment Issues: neutral Steam runtime/data/cache/rotation ownership;
- Friend Pulse: one runtime-generation Steam friend/cache/avatar owner shared by display leases; cache-first FriendList
  + bounded PlayerSummaries, account-private pin persistence and retained Grid/Rows presentation. No
  Steam-chat/message-session backend is part of the product;
- System Stats: one runtime-generation low-priority sampler shared by display leases; CPU/Memory/Uptime/Network/GPU
  selection suppresses unused underlying observations inside that same owner rather than creating per-metric
  timers/services.
- FEEDS CUSTOM 1–4: one generation-scoped family owner with endpoint-deduplicated source leases, endpoint-isolated
  durable last-good state, retained List/Grid/Compact QML and event-admitted local artwork. It uses the ordinary shared
  `content_extent` and child-geometry/Edit owners; repeated article artwork shares one stable semantic geometry role
  rather than persisting article identities.
- FEEDS NEWS (World, US, Politics, Gaming, Tech, Anime): each card is one ordinary lease per selected publisher on that
  same family owner, merged newest first; no NEWS scheduler or downloader. Every Feeds card shares one family refresh
  cadence (`widgets.feeds.refresh_minutes`), and each source refreshes on its own slot of that interval, so publishers
  never refresh as one train (`Docs/Reference/Feeds.md`).

Do not create services/managers merely for naming symmetry.

App volume is a Media-dependent scene-local accessory, not an independent widget-family capability. Its default
presentation is an **external right accessory lane inside the same retained `OverlayWidget` root** as the Media card.
`OverlayWidget.rightAccessoryExtent/rightAccessoryContent` reserves authored width beside the card; the card then keeps
its accepted ordinary content width while the accessory receives its own visible bounds/hit target and the whole Media
presentation still shares one outer geometry/session, lifecycle and display route. Corner/wheel CUSTOM resize applies
the one uniform transform to card + accessory. Media's shared horizontal `content_extent` changes only the card's
logical content width and does **not** widen the accessory lane; vertical extent changes the shared presentation height,
so the already top/bottom-anchored volume track length follows that height. The display-level ordinary-card shadow uses
the card-only visual width and therefore does not expand over the accessory lane. The lane exists only while Media plus
provider app-volume capability are effective and is default-enabled by the Media setting. It consumes the existing Media
presentation model plus its one `MediaVolumeRuntimeService` lease/action seam. It does **not** persist an independent
CUSTOM child rect, own an independent monitor, create another retained presentation root, or gain its own
model/controller/poller/service. A future independently movable volume child would require a separately approved
geometry contract rather than being inferred from this accessory lane. Moving volume back inside the card is likewise an
explicit presentation option/feature, not a parity fallback, and must not steal the reclaimed Media card content width.

### Last-good cache / freshness policy

For network/provider features with a durable cache, **freshness is metadata, not expiry authority**. A coherent
successful cache record remains eligible for cache-first presentation regardless of age. Freshness decides whether a
refresh is due and whether presentation is marked cached/stale; a failed/private/rate-limited/malformed refresh must not
overwrite, freshen, or delete the last-good record. Cache removal requires an explicit user/account/cache reset, schema
rejection/corruption, or a proven semantic identity change. Do not improve nominal freshness by blanking useful stale
content. Friend Pulse, Games You Follow and FEEDS use this cache-first rule.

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
Images | Change Transition, Change Visualizer, Select Preset, Select Layout Slot | Settings, Edit Widget Layout (Save,
Cancel and Reset while editing), Pause | Background Dimming, Interaction Mode | Exit Screensaver. Settings → Layout →
Context Menu turns each row on or off; `input.context_menu_hidden_rows` stores the ids turned **off**, so a row added
later shows by default and an unknown id is kept. `build_quick_context_menu_entries` is the one composition: a hidden
row leaves no entry and so no action to ask for, a submenu with nothing to pick is left out, a separator stands only
between two sections that show something, and with every row off a right click opens nothing. Keys, glyphs and action
owners do not change. The preview beside the checkboxes paints the same entries: both sides take the settings' share
of the facts from `rendering/quick/context_menu_facts.py`; it holds no action.

- **Pause** is P's toggle (`DisplayManager._toggle_user_pause`): it reads Resume while a user or auto pause holds, and
  is disabled while Settings holds the pause and in Edit, whose draft a pause would discard.
- **Select Layout Slot** lists the saved slots with the widgets each shows and loads one through the number keys' own
  `_load_layout_slot`; it is disabled in Fullscreen Edit. No slot is marked as current: nothing records which one was
  loaded.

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

Retained Windows GSMTC event observation has a stricter ownership rule than ordinary burst IO. The manager, selected
session and their subscription/remove tokens are created, rebound, detached and released only on one lazy
ThreadManager-owned **affinity lane**. The general IO pool is not an apartment authority and the Qt UI thread must never
clear retained WinRT wrappers. Native manager callbacks capture only a coarse edge and queue any session rebind back to
that lane; session dirty callbacks remain presentation-neutral. Teardown fences the observation generation first, then
synchronously executes detach/release on the affinity owner. This lane is Condition-driven and owns no polling cadence.

Media refresh queries (the Visualizer's play/pause truth) and transport commands run on a separate lane owned by the
shared Media runtime owner: a ThreadManager-owned dedicated `media` worker (`create_affinity_lane(worker="media")`),
created on first use, generation-tagged and stopped when the owner retires. They never run on the FIFO IO pool, where
network work (unbounded DNS/connect stalls) could starve them, and never on the observation worker, whose teardown waits
a bounded 2 s on that thread. The owner injects the lane into its controller (`set_work_executor`);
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
value. Quick runtime Space/Home (play/pause), Left (previous) and Right (next) shortcuts route through `DisplayManager`
to exactly one **live** Media presentation across all active displays, preferring the invoking display when it owns
Media. Input focus on a display without Media must not drop the command. Retired display/generation units are
ineligible. The canonical Media action names are `play`, `previous`, `next`; do not reintroduce `prev` at the Media
boundary or emit commands on multiple displays. P is the overlay Pause glyph's toggle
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


Ordinary card CUSTOM resize starts with one retained whole-card transform, with Settings-authored baseline values
unchanged. A family may additionally opt into the **shared `content_extent` presentation-reflow contract** on selected
side axes. Side handles then change one logical family content axis at constant uniform scale; an optional
selected-parent diagonal corner may change both admitted content axes through the same owner; existing square
corners/wheel still resize the whole retained presentation uniformly. The descriptor/session/owner is the sole
persistence authority for that extent. Family QML/models may consume it to reflow rows, spacing, metadata or artwork,
but may not persist geometry, mutate product Settings, create a placement solver, or add a resize timer/debounce/poller.
Family-owned logical side-drag floors are allowed only through the shared content-extent policy and must not replace the
generic whole-card uniform shrink floor.

Restore Size is a separate shared edit action. It uses the canonical preferred geometry captured **before CUSTOM payload
hydration** and retained separately from effective/committed CUSTOM geometry. It restores only the selected widget's
authored size/shape, clears family `content_extent`, preserves current X/Y + display, remains in CUSTOM, and does not
invoke stacking or ordinary auto-fit/shrink. Uniform emergency reduction is allowed only when the authored rectangle
itself cannot fit the owning display. A live CUSTOM side resize must never redefine that authored restore target.

Wheel resize shows nearby peer-alignment guides but never snaps; the generic edit grid remains 1 px while authored
alignment/centre/gutter guides use the thicker guide treatment. Clock retains variant-aware sizing; Visualizer retains
separate viewport and visual-scale intents. New-widget implementation starts with the
[authoring checklist](Docs/Guides/10_WIDGET_GUIDELINES.md#whole-card-custom-resize-default).

Outer geometry is Python/session-owned. Variant key supports `(widget_id, display_identity, geometry_variant)`. Clock
digital/analogue are the first required example. **That existing variant axis is also the only admitted persistence seam
for Visualizer pose compatibility.** Visualizer descriptor `geometry_kind` selects mechanics (`planar` / `freeform_3d`)
while `layout_profile` selects the existing CUSTOM variant slot. Current profiles are `planar`, `3d:extruded_spectrum`
and `3d:sphere`. All framed Visualizers, including framed 3D modes such as Neon Lake (`shockwave_grid`) and Extruded
Bubble (`extruded_bubble`), share the exact `planar` rectangle/viewport and resize rules; only frameless/freeform 3D
modes own separate `3d:*` stage profiles. Future freeform modes may share a profile only by explicit descriptor choice
when their stage geometry is compatible. The split remains inside the same `custom_layout` map, `CustomLayoutSession`
and commit/hydration owner; it may not introduce parallel 2D/3D roots, per-mode X/Y settings or a second geometry
service. When source and target share the same layout profile, activation leaves the committed rectangle/viewport
untouched and does not perform a sibling-profile lookup or copy; this is the framed-2D ↔ framed-3D `planar` path. Only a
true cross-profile activation restores the target profile, and it never borrows outgoing geometry.
Turn/tilt/camera/material/preset values remain mode-presentation state and are never serialized into layout profiles.
Legacy `default` / `freeform_3d` variants are one-way interpretation input only. Read-only projected 3D Edit
envelope/cage paint and migration/transaction semantics are defined in `Docs/Contracts.md`'s CUSTOM contract; The
operator accepts implemented geometry/profile authoring; reopen from the specific R-111–R-113 incident only if new
symptoms are reported.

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

Media docking is a declared placement policy in the layout descriptor vocabulary:
`WidgetRuntimeDescriptor.docked_to` is `media` (the Visualizer) or `none` (every other widget). While authored placement
applies, a `media`-docked Visualizer sits beside Media's unstacked card and follows it when Media moves, with both
reserved as stacking obstacles and Media held fixed; `none`, global CUSTOM and live Edit resolve undocked, on Media's
plain authored slot, and moving Media leaves it in place. The saver's binding and Settings Arrange resolve it through
one function (`rendering/visualizer_placement.py::resolve_visualizer_authored_placement`), so the canvas shows the
Visualizer exactly where the saver puts it.

CUSTOM is a **global layout mode**. If any effective widget route is `Custom`, ordinary authored stacking and the
non-CUSTOM Media/Visualizer adjacency projection are disabled for the entire retained layout, not selectively per
widget. The same subsystem switch is asserted before live Edit Layout captures geometry; a layout load derives it from
the slot, with every place, once the old cards have faded out. Live Edit preserves the currently visible
stacked/adjacent rectangles when capturing its initial session: disabling Follow Media or stacking changes authority
without moving or resizing the cards. A newly constructed uncommitted Visualizer in global CUSTOM uses Media's plain
authored slot. Cancel restores authored packing only when no effective route remains `Custom`. This boundary is
event-driven and owns no cadence.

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

Free-form 3D (Extruded Spectrum (`extruded_spectrum`) and Voxel Sphere (`sphere`)) retains WASD orbit and Alt+left drag.
A mode with the framed physical camera (`framed_camera` on its descriptor: Neon Lake, Extruded Bubble, Waveform Ribbon
and Concrete Rain) instead uses **plain WASD for physical camera-relative travel**, **Shift+W/S for pitch and Shift+A/D
for yaw**, plus Q/E as alternative yaw keys, and Alt+left drag for orbit; Alt+right pan and Alt+scroll card scaling
retain their established meanings. Waveform's W/S changes its distance and A/D goes round the scene. Travel does not
alter scene zoom or lens FOV. A held right-drag over a pan-capable card (a mode with a scene pan, interaction or Ctrl
mode, outside Edit) pans the scene as the Studios do; a right click there opens the context menu on release, at the
release point; every other right press opens the menu on press as before (plan 1B.13; routing in `Docs/Contracts.md`).
For framed 3D modes these operations affect internal scene turn/tilt/pan/scale only; they never change the outer card's
geometry or viewport. The canonical view-pose owner persists them separately from art presets and CUSTOM geometry. Save
Preset As can capture the settled pose as optional `starting_view` metadata, outside its artwork snapshot; it is an
activation input, never a second persistent live camera or renderer override. Studio's explicit Save writes the selected
preset/Custom slot; Save Camera writes the evaluated starting camera without unrelated draft artwork. Camera-capable
descriptors share the metadata schema through the existing view owner. Ordinary hydration preserves the live framed
Camera Position, while explicit preset activation seeds it. Frozen saves use the canonical ProgramData preset tree
(installed with ordinary-user Modify on that data tree) and report read-only failures without an alternate root.
`Docs/Reference/Visualizer_Studio.md` owns save/draft details.

Every registered descriptor must explicitly declare how it supports the two CUSTOM operations:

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

Registry-wide viewport capability is part of the destination contract and the core Bubble reflow path has landed.
Bubble's per-head specular mutation and light ellipse use the canonical content aspect at the current uniform
scale/inset; edge resizing changes playroom without stretching or rotating the local highlight. Do not reintroduce a
Bubble false capability gate to conceal a viewport ownership or spatial-domain defect. **R-69 is golden for
optimization:** wide/tall geometry may not globally compress renderer-facing Bubble head radius, already-normalized
Ghost/history displacement, or another mode's authored musical response/freshness. If an extreme Bubble full-expansion
tail is too large, fix only that proven tail.

Committed viewport extent is ordinary runtime truth. While CUSTOM is active, its working extent may temporarily override
that committed value. Ending CUSTOM removes the temporary override: Save leaves the newly committed extent
authoritative; Cancel restores the pre-edit committed extent. "No active CUSTOM session" is not synonymous with
canonical `(420,280)`. During one live Edit session, viewport-only resizing has exactly one cached pixels-per-world
authority. Side and corner handles consume that scalar; they must not relearn scale independently from later retained
presentation publications. Only explicit wheel uniform scaling or an unavoidable cross-display target-fit projection may
update the scalar, and the new rectangle + viewport extent + scalar must remain one coherent transaction. Cross-display
transfer may clear a retained target Visualizer admission only when `DisplayManager` proves that target display unit
owns **no** Visualizer lifecycle owner; any target lifecycle owner is a hard conflict. A manager-proven orphan is
scene-local residue, not permission to recreate or move the logical runtime.

During a live edit, the working rectangle also owns its preview scale. Normal logical-frame publications cannot
restore the saved size at the new dragged origin; independently rounded axes must admit the same uniform scale.

Line-visualizer glow spreads perpendicular to the curve and scales with visible content area relative to
420x280. A huge saved world at a small uniform scale must not weaken a halo on the same visible footprint.
Glow size/intensity and line-core antialiasing remain independent.

Voxel Sphere (`sphere`) is a **standard registered Visualizer mode** with the same canonical per-mode
activation/selection semantics as other modes; registry growth must not require rewriting this contract. The current
representation is **Voxel Sphere**: a frameless transparent stepped-voxel shell using one static cube mesh and one
static instance buffer with vertex-shader deformation. Its current musical behaviour—32 small zones owned by five parts
of the spectrum with vocals first, event-owned fragmentation/cohorts, stable per-voxel population identity, sustained
body growth, event-stepped tracer travel, continuous rotation and vocal-linked intake recoil—is a golden preservation
target. Presentation or maintenance work may not reduce its reactivity/freshness or introduce ambient/private cadence.

Sphere uses the shared Scene3D resource/ring substrate while its reaction remains mode-owned. Its descriptor lazily
resolves its Settings builder, capture, frame runtime and renderer; heavy resources stay dormant while disabled and
retire through the normal render-context lifecycle. Canonical `sphere_*` state owns the descriptor-declared consumed
technical inputs and selected frequency splits. Missing old values are promoted once from the former RAW Spectrum
profile before defaults, including Custom-cache and SST inputs; there is no live Spectrum dependency. Only Spectrum
(`spectrum`), Extruded Spectrum and Neon Lake (`shockwave_grid`) enter the Spectrum-authored bar-shaping pipeline; Neon
Lake preserves that frequency profile for its midband light, while Growth and Indents read the passage and the hits,
never the bars; the terrain editor owns spatial height authoring. Bubble (`bubble`) and Voxel Sphere consume shared
FFT/zone/control/transient analysis without Spectrum shape nodes or lane interpolation. Spline Curve (`devcurve`) gets
pre-AGC musical energy independently of bar shapes and owns its separate layer editor. Activation fencing carries the
policy across the existing shared BeatEngine and detached compute snapshots. The original Sphere isolation was
operator-accepted in R150, expanded here to all mode capabilities. Direct fill/edge/tracer RGBA and Sphere-local Rainbow
speed/extent retain their renderer consumers without opting into unused shared Rainbow/bar-appearance controls. Product
admission is standard: Settings and Guided Setup expose Voxel Sphere normally, while renderer/runtime imports and heavy
resources remain lazy and dormant whenever the mode is disabled or inactive. `Docs/Reference/Sphere_Visualizer.md` owns
the detailed settings contract.

The reusable architectural asset is the **experimental host/isolation seam**—descriptor-driven lazy wiring, independent
dormancy/retirement, private setting prefix and explicit shared-family opt-outs. It is suitable for future experimental
modes. Sphere audio logic, voxel settings, shader semantics and mode-specific capability memberships are not a shared
foundation and must not be generalized merely to make that seam look cleaner. Any future experimental mode begins
isolated; sharing beyond the host seam requires an explicitly scoped promotion.

Curated Sphere presentations (for example an intake/transparent snapshot, or an outtake/opaque snapshot with shadow
enabled) are operator-authored, editable, renameable and renumberable content, and **must never be frozen as test
oracles**. Any historical behaviour snapshot used by a test must be test-owned and not regenerated from today's curated
files. Dead experimental-era controls Block Relief, Bass Response, Mid Response, High Response, Energy Curve and Idle
Drift are retired and stale state is forward-stripped; Base Rotation owns continuous idle rotation. The former
Deformation × Block Reactivity coupling is migrated exactly to one Fragment Strength control plus independent Particle
Distance, while Particle Amount changes only post-admission cohort population. Rainbow Ghosting is retired; Sphere-local
Taste The Rainbow can independently colour Surfaces and Edges without shared-family ownership. Perspective Strength is
Sphere-local and bounded `0..1`, where `1.0` is the accepted projection exactly and lower values only flatten toward
orthographic. Edge Weight (`1.0`), Voxel Size Variation (`0.35`) and Tracer Color (`[255,242,194,255]`) expose the
renderer's accepted pre-existing constants as Sphere-local presentation controls; those baseline values are visually
equivalent to the previous hard-coded path. Optional Depth Shading may only darken rear voxels from already-transformed
depth in the existing draw; it adds no neighbouring-voxel sampling, extra pass or audio/geometry authority. Sphere Drop
Shadow is now a flat-colour **projected voxel silhouette** that compiles the exact hero vertex shader, so
rotation/deformation/tracer-local turns and detached intake/outtake positions cannot drift from the visible voxel
geometry. Sphere-local Shadow Opacity (`1.0`), Softness (`0.18`), Distance (`1.0`) and Size (`1.0`) parameterize that
pass; softness is one optional expanded instanced layer, not an FBO blur or shadow map. Recommended slider marks remain
UI guidance matching Glass Current, not defaults. The accepted Sphere preservation/isolation contract lives in
`Docs/Reference/Sphere_Visualizer.md`.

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
[Visualizer Reference](Docs/Reference/Visualizer_Reference.md) and `Docs/Reference/Waveform_Ribbon_Migration_Plan.md`,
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
  (`Docs/Reference/Waveform_Ribbon_Mist_Failure_and_Replacement.md`).
- **Camera:** a restrained long-lens Perspective view, the only projection. Navigating moves no population and
  re-authors no fog. Surface smoothness, reflection blur and source light are separate controls.
- The path, its transported width frames and the shared planar reflection are in `Docs/Reference/Ribbon_Path.md` and
  `Docs/Reference/Scene3D_Resources.md`; the CPU versions are test oracles, never a renderer. Mock custody and visual
  evidence: `Docs/Reference/Waveform_Ribbon_Lab_Plan.md`.

Every registered original mode declares its body controls once in `core/settings/visualizer_mode_settings.py`; canonical
defaults and editable presets remain value authorities. Lazy Settings bodies, model serialization and consumer-specific
appliers use that spec. Bespoke shape/layer editors remain Custom entries at their existing owner. Reference → Settings
declarations describes the boundaries, including descriptor source-profile projection, runtime aliases, authoring-only
metadata and conditional availability. A declaration migration preserves rendering, saved intent, explicit runtime
failure contracts and musical response. Bubble keeps one persisted drift/Swirl choice, one versioned gradient-direction
input migration and one ghost-enable intent feeding both existing consumers. Slider, stored and runtime bounds are
distinct declarations where required; the precise Bubble ranges and external accessory owners live in Reference →
Settings declarations. Bubble's Appearance group offers a shared two-node Custom Gradient editor. Its single endpoint
field is active only for Custom; existing directional/radial recipes retain their literal inputs and appearance. A node
gesture selects Custom, while session undo restores recipe and nodes together. `Docs/Reference/Bubble_Gradient.md` owns
the endpoint, aspect, import and native compatibility contract. This changes no Bubble audio or motion input.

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
variant, resources, held history and overflow are registered there, and the native core draws it on OpenGL and Vulkan.
Voxel Sphere (`sphere`) is on this route and registered on Vulkan. Its record schema is `sphere_native_schema`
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

No frosted or glass material is drawn over the live Visualizer. The Context Menu keeps its current material and Now
Playing stays Normal; frosted and glass materials are for ShittyMusicPlayer (SMP), where they sample the desktop.

## Visualizer interactions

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

Outside CUSTOM, the Visualizer follows Media's effective position/monitor route. In committed CUSTOM, the Visualizer's
own persisted position, monitor and geometry are authoritative and may place it on a different selected display from
Media. A live `QuickDisplayUnit` participates when it is not retired and has no display-binding loss; Media presence on
that unit is not an admission condition. Numbered widget routes bind to physical display identity; Windows renumbering
does not reassign them. An unavailable assignment suppresses its widgets until that display returns or the user
explicitly changes the route. Saved CUSTOM geometry is retained on its original display. `DisplayManager` decides which
unit hosts the Visualizer, with no delayed relocation; ALL continues to select its first participating display.
Fullscreen can temporarily draw the same Visualizer on another display. Collapsing with `V` or the down glyph returns it
to its last ordinary display and placement. The ordinary CUSTOM record remains the placement authority. Everything that
binds the one owner to a host unit lives in one host-neutral binding,
`widgets/spotify_visualizer/visualizer_host_binding.py`: construction (the only construction site, and the rejection of
a second owner), bind/start, committed-CUSTOM hydration, authored placement and Media docking, the double-click /
middle-click / wheel input admissions, the transactional cross-host transfer, route release (which clears the
admissions) and Edit retirement. A host is any unit with the display-unit surface the binding names. Of the place the
Visualizer is shown in, the owner and the binding know one written interface and nothing behind it, `VisualizerHost`
(`widgets/spotify_visualizer/visualizer_host.py`): the rectangle, the item that draws, what the place tells the owner, a
move, the input. A display's runtime is the only one there is. The caller keeps only the admitted (owner, unit) record
and reaches the binding through `VisualizerHostServices`, whose callables hold it weakly.
`DisplayManager` never imports or builds the owner; a future host (Expanded Visualizer, SMP dock or Pop Out)
binds through the same binding and never adds a second construction site. Whether music plays the Visualizer hears
itself: its owner holds a lease on the shared Media runtime (`widgets/media_runtime.py::MediaPlaybackLease`, given to it
through `VisualizerHostServices.playback_lease`), so it moves on any display, with a Media card, without one, and on
while a card is closed. It is told before every card, because its capture opens with that edge. Only the full-display
Now Playing reads a Media card: its own display's, else the next one's; no second card is built for it.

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

- The independently enabled system-master-volume/mute OSD (on by canonical default) is an ordinary retained Qt Quick
  widget inside the single display scene. It shares the event-driven Core Audio endpoint/action authority with Media,
  coalesces notifications onto GUI publication, uses one event-owned visibility deadline/fade and the ordinary CUSTOM
  owner, and has no separate audio poll/endpoint/window. The old import-owned process-global mute runtime/poll is
  retired; do not restore it. See `Docs/Reference/System_Volume_OSD.md`.
- Games You Follow is the default-off `steam_progress`-identity ordinary Steam card for explicitly followed games. Its
  source uses the existing linked identity/key, globally date-ranked discovered news, secure identity-derived article
  action, verified cached art and a bounded account-private last-good cache. Initial complete coverage is followed by
  persisted-cursor maintenance of up to eight apps per refresh session. One retained Quick model and four grouped CUSTOM
  roles own presentation; no surrogate follow source or second Steam backend. See
  `Docs/Reference/Steam_Games_You_Follow.md`.
- FEEDS CUSTOM 1–4 are the four fixed CUSTOM feed identities, admitted through one
  adapter/descriptor/presentation/Settings path. It reads RSS, Atom, JSON Feed, JF2 and IndieWeb h-feed into one model.
  Its address may be a feed or a website; the site's feed is found by standards-based discovery (no per-site rules) and
  found again if it moves. It uses the bounded shared Feed transport/parser/cache/source runtime, local-only optional
  artwork, secure HTTP/S and validated-magnet product actions, shared `BrandedHeader`, independent X/Y `content_extent`,
  and shared semantic child geometry. Semantic colour is the resting border/state language; admitted active clickable
  boundaries/text use the product-wide bright-white cue, while dense List rows remain borderless with a neutral-white
  surface wash. See `Docs/Reference/Feeds.md`.
- FEEDS NEWS are six fixed category cards (`feeds_news_world`, `_us`, `_politics`, `_gaming`, `_tech`, `_anime`) on the
  same adapter/descriptor/presentation/Settings path. Each merges the selected official no-signup publisher feeds of its
  category (at least twelve independent publishers per category in the data-table catalog, stable provider IDs in
  `core/feeds/news.py`) newest first, with exact-URL deduplication only and the publisher named on every row. A failed
  publisher keeps its last-good stories and never blanks the others. SRPSS does not rank, score or filter stories. See
  `Docs/Reference/Feeds.md` § NEWS.
- FEEDS refresh stays busy from accepted request through queued publishers and optional artwork. Terminal failures
  retain last-good content and settle the request; NEWS waits for every accepted publisher even when none has usable
  stories. Manual requests respect provider backoff. Runtime completion and admission contracts live in
  `Docs/Reference/Feeds.md`.
- A new transition identity enters the one canonical transition registry and lazy Quick render host. Effect-local
  resources remain removable/dormant, canonical Settings owns persistence, and neither a parallel experimental engine
  nor permanent second architecture is required. Existing Slide modifiers stay in Slide. Accepted Voxel Sphere isolation
  and Bubble/Visualizer goldens are unaffected by this transition extension rule.

## Lifecycle

**Current implementation (source reviewed 7 Dec 2026):** every RUN with an initialized display generation (Dashboard,
ordinary saver and the Diagnostic build, on the user's desktop, Winlogon's or a secure saver's; operator, 16 Dec) uses
the engine-owned asynchronous session in `engine/settings_session.py`, selected by `engine/engine_handlers.py` /
`use_session_route`. Canonical SettingsManager remains the value authority. While Settings is open every display shows
PAUSED and edits apply live through their owners. Every kept exit is the gentle partial rebuild: the compositor stays,
every family instance and the Visualizer are admitted fresh from the store, and one coordinated reveal fades them in
behind the held PAUSED dim. Only which displays are shown, a key the classifier does not name or a failed renewal take
the logged destruction-barrier rebuild; keys read only at the start apply at the next start, and the dialog says so. L1
to L7 are implemented, with no validation box open (closed 7 Dec). This is partial implementation, not physical or
frozen-build acceptance. Only a runtime without a display generation keeps the stop-and-restart route; CONFIG has none.
Neither the build nor the desktop decides (R-291). The current profile/nested-editor route table is in
`Docs/Future_Work/Live_Settings_L2_Readiness.md` ("Current route inventory"). Widget theme/card retention and failure
recovery are owned by `Docs/Contracts.md` and the readiness document's "Current fade ownership and Widget theme
boundary"; a theme change alone no longer requires a display rebuild. The common design is in
`Docs/Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md`. They admit no player, audio-source or library
work: SMP has a plan and a gate of its own. Account setup is the same on every desktop (operator, 16 Dec); only a
browser is never started on the saver's own desktop (`Docs/Contracts.md`, "Winlogon URL handoff authority"). Both scoped
retirement and rebuild retain legal Qt/render ownership and fail-closed barriers.

Old generation loses admission before replacement gains authority; generation 0 is valid. GPU resources are
created/used/destroyed by legal render/context owner. No `glFinish()`, `DwmFlush()`, GUI sleeps or nested event pumping
as cadence repair. Shared `QQmlEngine` is component/cache owner, not hidden runtime-generation owner.

**Displays off.** One process-scoped `core.display_power.DisplayPowerAuthority`, owned by the application kernel from
its start to its end, is the only listener for console display power (Windows: `GUID_CONSOLE_DISPLAY_STATE`; dimmed
counts as on). It is event-driven, coalesces each event-loop turn to its latest state and numbers edges by generation.
While off: rotation stops, each display runtime snaps an in-flight transition to its destination and suspends transition
frames, the Visualizer's session ends as under a pause (no cadence, capture or helper process; its card is hidden, so
the return has nothing to cut), and the shared clock ticker stops. Windows stay visible and bound (wake input must reach
them), and topology stays with the monitor reconciler; a generation built while off starts paused. Hidden work stops as
it does under a pause (`PauseState.work_held`, one rule for both): every widget provider but Media, the RSS wallpaper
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

**Application services.** The application kernel’s `core.application_services.ApplicationServices` registry
(`engine/application_kernel.py`, `Docs/Architecture/Application_Kernel.md`) owns services that outlive display
generations. Its production catalogue is empty.
[SMP](Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md) will use this boundary for its
library, playback and queue services.
- **Lifetime:** the registry is created when the kernel starts. No non-terminal stop touches it (Settings, CUSTOM,
  monitor topology). Terminal shutdown retires it once, in reverse creation order, after the display teardown and before
  the ThreadManager shutdown; on the terminal stop path the network admission fence closes first.
- **Every exit retires the terminal tier once:** the terminal stop's finalization retires the process-scoped resources
  (beat engine audio, usage sampler, display power, ProcessSupervisor, network fence, application services,
  ThreadManager) through one once-only `ApplicationKernel.end`. A bare `QCoreApplication.exit` (a replacement barrier's
  timeout, a failed Settings single-shot cancellation) ends the loop without that finalization, so
  `ApplicationKernel.run`, which holds the event loop, ends the kernel on the UI thread once `app.exec()` returns: the
  engine first disarms any pending barrier (`drop_pending_rebuild`), and after a normal terminal stop nothing is left to
  do (`tests/test_fatal_exit_backstop.py`).
- **Leases, not ownership:** a display generation is admitted in `_initialize_display` and a Settings dialog
  generation before the dialog is built. Each leases services by name. `teardown_display_runtime` (beside the
  generation's single-shot and queued-callback cancellation) and the dialog's `cancel_scheduled_single_shots` edge
  revoke that generation's leases; the service itself stays. A revoked lease resolves to nothing, and a retired
  generation cannot lease again, so a late callback that escaped single-shot cancellation still cannot reach a
  service. Consumers resolve `lease.service` per command and never cache the instance. The registry holds no strong
  reference to a lease, so the destruction barrier's strict refcount judgement of the retiring generation is
  unchanged.
- **Dormancy:** registration stores a factory only, filtered at the kernel's start by each descriptor's launch-time
  product gate. The first lease creates the instance, and only while its capability is active; factories import their
  implementation inside the call. Screensaver declares no service and creates nothing.
- **Service rules:** every service exposes `retire()`. A service never tags its own delayed work with a display or
  Settings generation; it uses `service_owner_key(name)` and cancels that key itself.
- **Settings-teardown failure stays fatal.** When `stop(reason="settings")` raises, no half-retired generation can be
  proven gone, so there is no safe host for a replacement. Live services are retired first (exactly once, on the UI
  thread) so devices and database handles close deterministically, then the process exits with code 1.
  The existing live Settings session (`engine/settings_session.py`) can retain a healthy display generation.
  Future SMP Settings must revalidate that session’s supported routes and failure boundaries before extending them.

## Production authority

The accepted Quick destination is the sole production owner:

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

Do not run old/new production runtime managers in parallel or restore the deleted physical presenter/backend. Preserve
semantic cardinality. Ordinary committed Visualizer viewport extent remains authoritative outside CUSTOM and the
temporary CUSTOM working override wins only while editing.

Current source must be reasoned about from present owners/contracts rather than the former F/G/H/I/J cutover phase
labels. Surviving compatibility and persisted-schema migration bridges are documented as architecture in
`Docs/Architecture/Persisted_Input_Compatibility.md` (user-data protection, horizon-gated); active product/bug work
lives in `Current_Plan.md`.

## Documentation roles

- `Current_Plan.md`: active work/next acceptance debt;
- `Spec.md`: durable product/architecture;
- focused docs/guardrails: durable subsystem contracts;
- `Docs/TestSuite.md`: live test inventory/status ledger;
- `Docs/Architecture/Persisted_Input_Compatibility.md`: persisted-input compatibility-bridge guard (user-data
  protection, horizon-gated);
- `Future_Work.md`: deferred features, their admission rules and dormant order;
- `Docs/Historical_Bugs/`: durable regression/failed-method history; ordinary chronology remains in source control.


## Runtime integration details

### Voxel Sphere orbit, authored alpha and quarantined Extruded cast shadows

Voxel Sphere's (`sphere`) instanced voxel shells project through the shared Scene3D camera with one CPU mirror for Edit
bounds. The operator accepted normal Sphere orbit/spin in runtime; an Alt+left-drag release adds a **finite** momentum
tail evaluated against the existing logical capture clock. The transient velocity is not preset state or a second
camera/animation owner. Persist only the analytically resolved endpoint; re-grab, held-key orbit and preset activation
cancel the old tail. Sphere's authored perpetual base spin continues independently. Momentum was physically accepted on
Windows (R132); Sphere is operator-accepted; any later loaded-GPU-tail anomaly belongs to `Docs/Tasks/Watchlist.md`.

Extruded bodies consume fill-swatch alpha and their independent edge lines consume border-swatch alpha; the retired Body
Alpha multiplier has no authority. **Extruded cast shadows are disabled** across the renderer, Edit bounds and
greyed-out Settings. Historical shadow settings survive for compatibility but cannot reactivate the GL pass. The
disabled feature's failed implementations belong in
`Docs/Historical_Bugs/R-125_to_R-128_Extruded_Cast_Shadow_Failure.md`; no shadow physics acceptance is claimed.

### Persistent Ban Image admission

The image menu's Ban Image acts on the original local path or stable remote URL, never the decoded/cache derivative.
`core/sources/image_bans.py` persists SHA-256-named empty sentinels in the Settings profile. When `.active` is absent,
nothing is hashed or enumerated; when bans exist, digest filenames are read **once per runtime generation** into an
in-memory membership set. The `ImageQueue` keeps all original source metadata for Clear while active local/RSS/combined
queues contain *only eligible images*. Initial hydration and explicit Ban/Clear reindex these queues; normal
Next/Peek/Preview/Wrap never call a ban predicate, hash an image, probe the filesystem or loop over banned candidates.
All-banned returns immediately; incoming source updates are filtered once, and Clear restores eligibility without
source-provider rescan. Multi-display/worker retries and history also use the in-memory membership gate. Only explicit
actions write/delete persistent bans. Memory and one-time index work scale with bans/source count; the active rendering
and rotation paths do not. No Settings list, polling, new scheduler or GPU work. Implementation is operator-accepted;
reopen only from a concrete regression.


### Off-frame transition preparation contract

Reserved Random and explicitly selected upcoming transitions may be prepared only after *all selected displays* have
finished the current foreground transition batch. The display manager owns one serial bounded Qt render-job stream for
the entire runtime; display GL preparation never overlaps across monitors. Each step is scheduled with
`QQuickWindow.scheduleRenderJob` at `NoStage` in the owning window's current GL context, never through
`QQuickItem.update()`, forced frames, redraw loops, or independent polling. Steps are spaced using the existing
generation-owned GUI one-shot authority (200 ms, at most 96 per display), in display order. New transition admission, a
different reservation, window retirement or generation changes cancel delayed steps and invalidate queued results;
completion from an old job cannot start a sibling display. If optional preparation fails, the actual transition retains
the authoritative render-time compilation path; it must not strand liveness or foreground image delivery. First-image
startup remains 200 ms apart; subsequent multi-display starts use 400 ms and duration compensation for the later
display, without modifying user-authored transition durations.

### Wallpaper cache lock containment

The cache serializes only LRU/accounting/protected-key decisions. Its shared mutex is never held while logging or
releasing the final cache reference to a large QImage. Speculative completions and foreground lookups must remain
mutually consistent, while diagnostics and deallocation may finish after unlocking. No new cache, worker, timer, copy or
eviction-policy authority is introduced. The previously severe dual-display physical performance regression was reported
recovered only after a Windows restart (2026-10-09); root cause remains unproven. See
`Docs/Historical_Bugs/R-134_to_R-145_Dual_Display_Reboot_Recovery.md`. The cache contention fix remains a useful bounded
safeguard, not a proved cause of the recovery.

### Speculative response CPU ownership and foreground admission (R144)

The separate IMAGE_PREFETCH worker process remains the authorized source of scaled derivatives. Its supervisor-side
**response listener also performs full-resolution RGBA shared-memory transfers/cache admission** inside the parent
process; this existing listener must run at Windows below-normal/no-boost priority, using
`core.windows.thread_priority.apply_best_effort_thread_priority()` **on that listener thread**. Other listeners,
foreground image processing, Qt GUI and Qt Quick render-thread priorities must not be demoted. Priority tuning is best
effort and cannot strand a response or kill the listener if denied by the OS.

The owned `ImagePrefetcher` may begin a new source batch only when the runtime is active and the owning GUI has neither
foreground loading nor a pending multi-display image-change/transition batch. The gate reads only already-published
scalar state; it does not call GUI-owned Qt objects from the speculative response listener. It is checked *at each new
source admission*, not just at the initial resume, so a previous derivative finishing during a new transition cannot
spawn further work. **An already-admitted derivative may finish**; retain queued intents and byte budgets, do not
invalidate a generation or cancel the prefetch worker. The existing final-display transition-complete resume reopens the
pump **even when the latest lookahead adds no new requests** and retains bounded source ordering and 100 ms source
spacing. No new timer, thread, periodic polling or reduced lookahead is permitted. This removes unnecessary CPU
scheduling contention but does not prove that the larger, pre-existing dual-display regression is solved.

### Render-thread GL job QObject lifetime (R140)

`QQuickWindow.scheduleRenderJob(..., NoStage)` takes ownership of its `QRunnable` and deletes it on Qt's render thread,
including after an optional one-shot. A Python QRunnable may retain only Python-owned GL retirement state, scalar
reservation fields, and a thread-safe cancellation token. **Do not store a strong reference to any GUI-affine Qt object
(`QQuickWindow`, GUI signal reporter, QObject parent, timer, or bound GUI slot) in such a job**: PySide wrapper
refcounts can release on the render thread and invoke destruction of Qt timer-bearing GUI wrappers from the wrong
thread. Resolve GUI-owned window/reporter through weak references only at execution, and fail closed if the
runtime/window/receiver has retired. Render-thread completion may signal the GUI receiver through its existing
explicitly queued Qt connection; stale reservation serials/generations are ignored. Never poll or cause a repaint to
compensate. R139's weak-reference-only Python `QRunnable` subclass did not resolve the startup abort:
`logs13afa0ec418.zip` reproduces the paired `QBasicTimer::stop` wrong-thread warnings and `Fatal Python error: Aborted`.
**R140 MUST NOT pass a Python-defined QRunnable subclass into Qt-owned render-thread deletion**. Use
`QRunnable.create(payload.run)` where `payload` is a plain Python object holding weak references to GUI-affine QObjects
and a non-QObject scenegraph retirement owner. The GUI manager retains reporter and window lifetime; a queued job that
Qt drops without executing cannot make a stale GUI callback. Qt remains the owner of the native runnable. R141 received
operator-confirmed Windows clean-startup acceptance with no Qt timer warning; source tests alone would not have
sufficed. Preserve the same weak-reference/Qt-native runnable design and continue the separate performance
investigation.

### First-use GL and texture attribution (R142–R143)

**Correctness invariant (R143):** Every event name used inside Qt Quick `updatePaintNode()` must resolve in that module
at actual execution, not merely parse and appear in a text assertion. R142 omitted the `FrameTraceEvent` import in
`background_item.py`, so `--frame-trace` could prevent node creation with no logged Python traceback while Qt continued
its frame cycles. The traced node-construction path is now executable under GPU-boundary doubles, and
`tools/frame_trace_report.py` decodes paired first-use durations and reports a no-background-render anomaly when Qt
cycles are present. This diagnostic repair must never change QSG node/GL ownership.

The existing opt-in binary `FrameTraceEvent` v1 adds event IDs **66–73** for paired retained scenegraph node creation,
first background GL initialization, first frame of each transition run, and native image identity changes. Native
completion's auxiliary field differentiates **1 = adopted existing GPU texture** from **2 = upload/new texture**.
**Nothing emits these eight any more**: the code that did was the Python presenter and its texture bridge, deleted when
the native core took over drawing (N5.2h); the report still decodes them in older traces. The rules they were added
under bind any new first-use marker: only the already-enabled frame-trace path emits it; ordinary frame rendering, image
selection and widget work must incur no new tracing computation. No new frame request, QTimer, worker, GL allocation or
synchronous texture upload may be introduced just to collect evidence. Compare first-use spans against
`QT_SYNC`/`QT_RENDER_PASS`, worker completion and per-display transition admission before attributing the observed
dual-display regression. The operator accepted R141's crash fix; the dual-display regression it did not touch recovered
after a reboot, cause unknown (`Docs/Historical_Bugs/R-134_to_R-145_Dual_Display_Reboot_Recovery.md`).

### Bounded idle transition-preparation ownership (R138)

**On Vulkan** (all that ships) each step of the idle warm-up is one unit of work on the GUI thread after a frame that
was rendered anyway: a module, a transition's shader files, a table. Its last unit draws the next run once on a small
stage out of sight (`rendering/quick/render/transition_rehearsal.py`), once for a transition and its settings in a
window. For that unit alone the core asks for frames itself, as it does for every still picture whose pipelines are not
made yet: 4 to 8, and up to about 30 while the driver compiles. That is the one exception to "no repaint-for-warmup"
below (27 Dec). A run ends its rehearsal at once.

**A run begins with its first drawn frame** (27 Dec). It stands at its first place, 1 ms into its course, until the core
has drawn its program; its course and its whole duration start there. The standing photo stays until then. After 5 s
without such a frame, or when it cannot be drawn, it begins by the clock. A window that shows nothing keeps to the clock
from the start.

What follows was written for the OpenGL renderer; its rules about timers and about who may start the warm-up still bind.

The serial idle GL warm-up is optional, batch-idle-only and Qt `NoStage`-owned. Its 200 ms step spacing uses **only**
`ThreadManager.single_shot` on the GUI thread. **This timer is an accepted exception to "timers are a last resort" (lead
decision, 6 Nov).** The warm-up's `NoStage` jobs run on the render thread without a frame, so they reach displays that
render nothing (wallpaper only, no ticking widget). Pacing them on rendered frames instead (tried 6 Nov, reverted in
8708a87b) left those displays cold for their first transition. It also slowed a once-a-second clock display to one step
per second, up to 96 s for 96 steps. There is no frame edge to pace on, so a one-shot is the only clock. Schedule the
bound `DisplayManager._admit_idle_warm_step` slot (never an anonymous closure) so the QTimer is parented to the runtime
owner and registered against its generation. Retire its one pending handle on new reservations, active transitions and
runtime teardown. No OS-thread `threading.Timer`, no independent recurring clock, and no repaint-for-warmup. Prefetch
source-batch delayed callbacks are generation-tagged and checked at execution; stale-runtime deferrals must be
cancellable through the same central timer registry. Preserve the historical deferred-Qt-delete callback-release
guardrail (R-89). Do not attribute the 2026-10-09 reboot-dependent dual-display recovery to this preparation path; see
the historical incident.

**Delayed runtime callbacks join the single-shot registry (AC-10, 7 Nov).** Every delayed callback a display-generation
owner schedules is a `ThreadManager.single_shot` on a bound slot (held weakly) whose owner reports the generation
(`_runtime_generation`), or a callable tagged `_srpss_runtime_generation`, so the generation's
`cancel_scheduled_single_shots` edge cancels it. The Visualizer owner's mode-transition deadline is
`QuickDisplayVisualizerOwner._on_transition_deadline`, fenced by the request serial
(`tests/test_visualizer_transition_deadline_registry.py`). Raw `QTimer.singleShot` remains only for 0 ms deferrals and
`main.py`'s CLI/auto-accept timers (and the opt-in perf driver `core/performance/visualizer_switch_abc_driver.py`);
`tests/test_lifecycle_hygiene_guards.py` fails any other delayed one. **Cancel, never only fence:** a Settings exit
renews the widgets inside the same generation, so that generation's cancel edge never runs; a deadline invalidated only
by a token or serial stays pending (a QTimer under the application holding its closure), one more per exit. An owner
that fences a delay of a second or more keeps the `single_shot` handle and cancels it wherever it bumps the token
(`widgets/feed_runtime.py`, `steam_followed_runtime.py`, `reddit_runtime.py`, `friend_pulse_runtime.py`,
`weather_runtime.py`); the guard fails a token bump beside a dropped handle. A closure over an owner is never stored on
that owner's own child (a cycle the destruction barrier, reference counting only, refuses): such links hold the owner by
`weakref` (`QuickDisplayRuntime`'s pixel-shift defer check and hold target). The Media OS-volume write debounce
(`widgets/media_volume_runtime.py`, 80 ms, token-fenced and generation-tagged) is an **accepted coalescing exception**
to "timers are a last resort": it coalesces a slider drag into one OS write and is not a cadence timer.
