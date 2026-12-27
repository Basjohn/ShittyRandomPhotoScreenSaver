# Test Suite Guide

This file is the **current test/acceptance authority** for SRPSS. It describes what deserves trust now, how to classify
evidence, and which architecture contracts must stay guarded. It is not a checkpoint diary or migration changelog;
source control and `Docs/Historical_Bugs/` preserve chronology.

`Current_Plan.md` owns execution order. The exact source tree plus `tests/run_chunked.py` own executable inventory.
`Docs/Reference/Harness_Index.md` owns operator-tool/harness lookup.

`tools/run_matrix.py` is the maintained bounded RUN coordinator. Its JSON case contract, source/argument allowlists,
per-run log snapshots, output schema and physical-acceptance limits are documented in `Docs/Reference/Harness_Index.md`
→ Bounded self-terminating RUN sessions. It is operator tooling, not a test-runner facade or product runtime owner.

**Execution owner:** Frozen-product builds, installer compilation and lengthy whole-suite Windows acceptance are run
only by the operator (locally) or the lead (GitHub workflows only), with logs delivered to the agent. A
source/documentation agent must **never attempt a build**, and should return only affected focused tests unless asked to
request or run a full suite.

**Optional tool testing policy:** Disposable or subjective preview/authoring tools do
not need GUI/style/usability tests. Only tools capable of changing critical
state or data warrant tests, limited to schema, SSOT, transformation correctness,
and transactional/data-integrity behavior using test-owned fixtures. Theme
visuals and authored content are never test goldens. Keep experimental tooling
out of the project's active visualizer/workstream acceptance queue.

**Exact-value provenance preflight:** For every added or rewritten assertion,
classify the expected value as operator-authored, code-owned, test-owned, or
protocol/safety-owned. Mutable authored presets, fonts, themes, Settings and
Defaults Foundry values cannot be pinned. Legitimate code-owned dimensions and
pixel offsets may be asserted when their resulting geometry matters. Never
remove functional/physical visual falsifiers merely to reduce failures. The
[durability guide](Guides/Test_Durability.md#ownership-test-before-creating-or-deleting-an-assertion)
owns the examples and required review.

**No visual-recipe goldens:** Tests must not pin the current tint,
legibility-panel preference, opacity, colour, font multiplier, chosen material
or other presentation tuning as a hard-coded oracle, including when authored
in production QML rather than Settings. Drive chosen values as test-owned inputs
and assert admission, fallback, persistence, contrast bounds and semantic
ownership. The mandatory provenance rules and narrow exceptions live in
[the durability guide](Guides/Test_Durability.md#presentation-recipes-are-not-contracts-materialopacity-trap).

## 1. Current authority and inventory

The maintained product profile is `destination` in `tests/run_chunked.py`.

The live `test_*.py` inventory and maintained destination targets are resolved from the actual source tree and
`tests/run_chunked.py`. Do not copy a previous checkpoint’s count into this reference.

The destination profile is **target-isolated**: each selected target runs in its own fresh pytest subprocess so queued
Qt/QQuick teardown from one target cannot poison another target's result.

Do not record a transient focused-run status or checkpoint-era target count in this guide. Re-evaluate the maintained
profile from `tests/run_chunked.py` and report PASS/RED only from an actual run on the tree being discussed. Historical
performance landmarks belong in `Docs/Historical_Bugs/` and the relevant Guardrails, not in current suite inventory
prose.

**Evidence rule:** Targeted Windows Qt tests and operator-observed behavior are distinct claims. Unrelated families need
not be rerun merely to document another family. A focused green selection establishes only the submitted tests on that
exact tree, not full-suite completion, a live-network benchmark or universal physical visual acceptance. For subsequent
code changes, execute the affected tests against that changed tree.

`tests/test_settings_live_arrange_geometry.py` crosses real Arrange persistence, the Settings journal and retained
Quick presenters. It checks placement/payload parity with fresh admission, mixed presence changes, owner identity,
and fail-closed recovery. Its parked Visualizer case uses a replay engine; it establishes geometry/control ownership,
not native render fidelity, physical monitor transfer or focus acceptance.

The maintained `destination` profile's status must come from its actual current run, not from piecing together passing
focused counts from other checkpoints.

The current agent/container may lack PySide6/OpenGL. In that environment, a collection failure caused by missing runtime
dependencies is **ENVIRONMENT BLOCKED**, not a product RED and not a PASS.

**Operator no-environment-mutation rule (2026-10-13), and what is accepted test isolation (6 Nov 2026):** do not set or
modify process environment variables on the command line to select Python, graphics plugins or test storage, and product
code reads no `SRPSS_*` variable (`tests/test_no_srpss_environment_reads.py`; diagnostics are CLI admissions).
`tests/conftest.py` setting `APPDATA` / `LOCALAPPDATA` / `PROGRAMDATA` (and `XDG_*`) so no test can read or write the
operator's real settings or shared data (the last is a new, empty folder for each test process), and a test handing
`QT_QPA_PLATFORM` to a child process it launches, are **test isolation, not product flags**: they configure the
harness's own process tree, are never a way to select product behaviour, and are accepted. Removing them would risk real
user data; do not "fix" them, and do not widen them into a product switch. The same holds for
`QT_FORCE_STDERR_LOGGING=1`, which a live native test sets in the environment of the check script it runs as a child so
it can read that child's `qInfo` lines on Windows (Qt otherwise logs them to the debugger, not stderr). It goes on the
test's child only, never on the product. The independently runnable Neon mesh/projection regression avoids the shared
fixture:

```powershell
& ".\.venv\Scripts\python.exe" -m pytest -q --noconftest tests/test_neon_lake_landscape_extension.py
```

This command has no environment-variable manipulation. It validates pure mesh/projection
geometry only, not Qt/OpenGL pixels, visual acceptance or full suite status.

Focused GL tests that own their storage and lifetimes may explicitly load `-p tools.pytest_qt_noenv --noconftest`. This
supplies only `qt_app` via public Qt APIs; it does not supply the ordinary suite's storage, QML or runtime cleanup
fixtures. `tests/test_waveform_ribbon_reactivity.py` exercises the lab's deterministic four-candidate logical producer:
varied render-delivery partitions produce identical logical knots, events consume once, silence cannot replay events,
fixed-loudness head differentials remain distinct and geometry stays bounded. Snapshot tests reject scaled copies of one
motion profile, verify packet travel/smooth retirement and distinguish PCM-envelope detail from a constant source.
`tests/test_waveform_ribbon_lab.py` crosses the GL seam: retained-history captures neither rebuild nor append knots,
disabled accents do not draw, and already-visible body geometry can react before a new head knot is admitted. These
checks do not certify real music, production source reachability or native visual acceptance.
`tests/test_neon_presentation.py` checks item-matrix physical pixel mapping across window sizes/DPR and executes the
production shoreline and normal helpers on real GL: continued land cannot emit a false lake contour, authored shoreline
admission remains, and zero-area derivatives cannot seed NaN emission and a black bloom rectangle.
`tests/test_neon_lake_renderer.py` checks actual GPU point shape, small-marker survival at fractional pixel positions
and true item/DPR mapping without population thinning. It also checks inherited horizon colour and independent
thickness, low-body terrain occlusion, solid phase coverage, a full exterior Moon halo at every phase and finite surface
emission. `tests/test_neon_celestial.py` holds the Moon's two styles: the Disc's face is even and its shaded side takes
the sky's colour; the Crescent shows no dark side, fills evenly, closes its opening and lets stars through it. Synthetic
fixtures distinguish faint New from bright Full and require Halo OFF to remove emission without removing albedo. The
composed bright-face check covers maximum glow/reactivity with test-owned art, so a finite MRT value alone cannot
conceal a white-clipped Moon after bloom. `tests/test_neon_celestial_response.py` checks the default-OFF rim
experiment's canonical round-trip and real-GL bounded halo response, zero-reactivity stability and phase-limited marks.
Its production exterior-annulus check requires source emission in all four quadrants at New, thin crescents, quarters
and Full, separately from illuminated-only rim marks. `tests/test_neon_water_layers.py` also proves the water's mirror
shows only land, never the water's own rest level from a swell trough (all-water basin under heavy waves at a low view;
negative control: counting water as land changes about 6% of pixels). `tests/test_neon_visible_stars_and_horizon.py`
also proves a lit beat star keeps its world direction when the camera later turns or tilts (negative control: choosing
again from the new view lands it on different sky). `tests/test_neon_lake_camera_limits.py` pushes the loosened Neon
camera (27 extreme turn/tilt/scale poses, four Camera Positions each) down over a spiky test-owned terrain and requires
the eye a near plane above every drawable surface within twice the near plane of it (a zero collision radius fails), and
pins the slider ranges to the world constants. `tests/test_neon_presentation.py` keeps the shoreline GLSL off
continuation and deep water. `tests/test_neon_lake_reaction.py` checks the waves' travel, the authored membership,
moving concave water junctions and continuity through the shallow fringe to the stationary visible shore. Dry land stays
unchanged. The beat-star projection tests require three deterministic spaced cells across upper/middle/lower sky, slower
release, bounded body/terrain avoidance and at most two events. The renderer tests also force a star behind transparent
terrain: both colour and emission vanish; restoring the old emission blend leaks it. Framed input/orbit tests cover
zoom-aware sky-facing pan, persisted gesture settlement and unchanged card geometry; actual QSG pixel checks cover the
expanded sky view with rounded card clipping and nested parent scissor still enforced.
`test_visualizer_preset_starting_view.py` crosses actual Save Preset As file output, catalogue/override parsing, repair
preservation, runtime cycling, the presentation applier and real Settings selection. It requires complete finite
framed-only camera metadata, rejects malformed files loudly, preserves adjusted views through ordinary hydration, and
keeps pose leaves out of artwork/Custom snapshots. All art inputs and output paths are test-owned.

### EB R34 focused Windows regression (without the shared env-mutating fixture)

From the repository root in PowerShell:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest --noconftest -p tools.pytest_qt_noenv -q tests/test_extruded_bubble_r34_alignment_candidate.py tests/test_extruded_bubble_source_end_candidate.py
```

The lazy-bucket test owns a temporary SettingsManager and uses the focused Qt fixture. Its R34 Aim invariant preserves
the physical camera eye while changing turn/tilt without touching FOV. The Qt-free alignment test now reads source
explicitly as UTF-8 (Windows defaults may be cp1252), and independently verifies camera offset round-trip precision. The
six-decimal offset candidate and `.read_text(encoding='utf-8')` correction are **pending operator native rerun**; never
interpret a Qt-free numerical pass as Settings acceptance. If the native assertion still fails, capture the complete
assertion/trace and identify whether eye, pose, FOV, Save or Qt callback failed. Do not broaden to the chunked suite.

## Visualizer migration and framed-3D proof gates

Original Bubble V5 is a **parity migration**, not a new reactivity version: save an operator-independent
frozen-settings baseline, use synthetic fixtures for durable behavior tests and validate real Bubble music
recordings for physical fidelity. No curated preset values become frozen oracles. Close Settings-spec coverage
for all original Visualizers before commencing shared 3D-primitive work.

`test_extruded_bubble_simulation.py` covers Extruded Bubble's own simulation and frame runtime without Qt/GL:
determinism, population across its quiet..loud counts, stream direction, breathing/smoothing, each Fuse/Pop/Bounce
outcome alone, Off and scope, idle, and the runtime's logical-time, onset-once and activation fences.
`test_extruded_bubble_kelp.py` runs the Kelp Habitat's compute entries and its bend in OpenGL on its own numbers: every
plant rooted on the rock and out of the bubbles' way, the home view in open water in all 24 layouts, roots that never
move, leaves that stay on their bent stalk, density that grows the stands one by one, light that only ever lessens
behind what stands in it, kelp in the eye's way that withers or keeps its place and crown, relief tiles that repeat,
what settles it again and what never does, the fixed light's place, every gain as a control of its own that rests
undrawn, and a program without it that has none of it. `test_extruded_bubble_shelf.py` covers its sunlit shelf (Ground):
nothing of it in a scene off it, no map without Leaf Shadows, no light grid beside the map, blades cast before anything
reads them, the rock at full shading rate under VRS, what settles the ground again, the sun where its settings put it,
every blade that can shadow the ledge inside the map, each ground drawn with its own packs, Kelp Density growing its one
stand, no blurred near kelp, a map that follows 3D Detail and the rows the Studio shows on each ground.
`test_extruded_bubble_shelf_current.py` covers the shelf's one current: kelp, surface, mirror cube and bubbles going one
way for any stream, the surface's own pace, a stored Water Surface that changes nothing there, bubbles that come in over
the ledge, apart from each other and never through it, one that sinks leaving as it touches it, and shadow reads at the
tier's taps. `test_visual_controls.py` covers the shared visual controls: spec admission (order, clamp, normalise,
wrap), real mouse/keyboard gestures (a range handle never passes the other, stacked handles follow the drag, spoke
snapping, clamping outside), wheel ignored, and the spec builder's build/load/collect with one save per gesture
(negative control: saving on the live signal fails it). Widgets are never shown. `test_visualizer_mode_settings_spec.py`
requires exact coverage of every registered original mode and exercises their real lazy Settings bodies, canonical
model/default admission, conditional rows and actual consumer routes. `test_bubble_spec_ui.py` replaces the retired
fake-widget Bubble binding checks with real-body tests for all nine drift/Swirl choices, silent hydration, one-time
gradient migration, ghost conditions, labels/quantization and external accessory ownership.
`test_bubble_spec_runtime.py` counts one application per existing consumer and checks stored versus runtime bounds.
`test_bubble_parity_capture.py` proves full replay observation is non-mutating and detects trail, extra, protected-event
and fade differences that position-only comparisons miss. `tools.visualizer_replay.bubble_parity` saves native-recording
full-frame fingerprints, source/settings provenance and actual GPU stills, then fails on drift against a separately
saved frozen-settings run. This is deterministic output evidence, not physical display cadence or audible latency.
Existing lazy-body/preset/resource checks retain zero unopened bodies, canonical Custom saves and reusable renderer data
ownership.

Neon Lake (`shockwave_grid`) is operator-accepted; its historical closure required actual rendered horizon/depth and
size/DPR evidence. Future visual/temporal changes to star/celestial response, terrain reactivity or water must still be
checked on both synthetic replay and the operator's real-music recordings at
`F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings`. The local agent may run these replays and
compare low/high signal, transient and sustained passages. Six new disposable experiment presets must round-trip through
canonical schema without silently replacing the operator's current Preset 1 edits. All preset values, including those in
Preset 1, are freely operator-editable and must not become test assertions about fixed artistic data. Preset experiment
aesthetic rejection does not redefine the mode's behavioral regression contract.

The shared Scene3D substrate requires real GL/reference-pixel tests for attachments/depth, the framed camera,
order-independent overlapping translucency, and any actually demanded optics. Shared fitted shadow maps are native
(N4.h, Vulkan only; `tests/test_native_core_shadow_maps.py`), their work owner `Docs/Tasks/Design/N4_h_Shadows.md`.
Measure CPU/GPU cost and memory, GL state on success/failure, context retirement, card resize/aspect/DPR and
dormant-mode neutrality. Test actual overlay alpha/near-plane occlusion and multi-display framing. A passing offline
shader compile or an attractive static mock cannot close these gates. The subsequent EB renderer must consume **these**
primitives rather than maintain duplicate view/transparency/shadow code. Only relevant targeted tests run after a
change; operator physical acceptance remains a distinct check. Do not introduce environment-variable mutation or runtime
Settings exposure into test setup.


**Extruded Bubble recovery gates (standalone and native).**

`test_extruded_bubble_particle_idle_gpu.py` reads production colour/emission attachments: idle retains
particle colour while both intrinsic and authored glow vanish. The bead generator test holds world seeds
fixed while free-chain opacity releases, protecting attached wakes. Renderer integration checks activity,
size and proxy parity without remapping count ranges. Logical idle tests retain the particle quiet endpoint,
zero amounts and five simulated minutes of constant-radius Source births, Surface breach/Deep End and exits.
Native P1/P7 captures are required for visible ordinary coverage; positive logical residency is insufficient.

`test_extruded_bubble_scene_fade_gpu.py` controls only generator input seeds and executes production speck/snow
inlet/trajectory/opacity code. It protects near-wall interior brightness, transparent birth/exit and finite
containment. Repeated SSBO-variant probes use both shader-storage and buffer-update memory barriers: update-only
probes returned a prior uniform variant on the observed native context; the underlying driver cause is unproved.
The bead GPU probes use the same complete readback/subsequent-write visibility boundary. The structural source
test admits the existing SCENE/BEAM ternary rather than requiring its obsolete BEAM-only prefix.

`test_extruded_bubble_exit_authority.py` crosses the logical advance/snapshot seam: Deep BEAM/SCENE
identities survive above the Surface water plane until their actual exit; all six SCENE world bounds
and Surface's above-water retirement retain the existing fade. Native projected breach and
mode-switch cohort continuity remain separate G04/G09 acceptance work.

`test_extruded_bubble_world_gpu.py` uses fully contained centre/off-axis silhouettes for its
whole-ellipse covariance oracle, with an analytic sensor-margin guard. The former edge fixture
was clipped on two sides at 45 degrees; its visible fragment could not satisfy that oracle.
`test_extruded_bubble_world_probe_camera.py` protects the evidence tool's physical-eye translation,
unchanged lens during dolly, Surface/Deep bounds and grazing-sphere frustum candidates.
Its native glass test also crosses Settings/scene mapping/uniforms into ordinary and union reflected/
transmitted pixels at 0/0.5/1 Light Strength in both light modes. It isolates analytic emitter radiance
over unchanged ambient; near-pass appearance, proxy direction/intensity and full-preset bloom remain open.
`test_scene3d_defocus.py` includes the 5–10 px circle transition under a 54 px budget, preserving
the existing energy tolerance, small-circle centroid and lattice-strip checks. The fine/wide split
must not send unresolved intermediate circles exclusively to the wide mip gather.
The native world-GPU gate additionally checks half-viewport defocus through the actual shared
compositor at zero aperture, smooth near-full-viewport opacity/culling, eye-inside suppression,
off-axis near-plane continuity, sparse-union survival and wide/tall/scaled framebuffer admission.
The operator's near-lens clarification supersedes the old expectation that an eye-inside shell
remain drawn across the whole viewport. Actual refractive appearance/motion and GPU cost remain G11/G32.

`& .\.venv\Scripts\python.exe tests\test_extruded_bubble_motion_contract.py` is a dependency-free,
no-environment-mutation logical gate for: zero spawned synthetic near bubbles, sustained large-bubble radius excursions
exceeding four equivalent pixels at 1080p, smooth kick onset, and both surface and bead phase rates being materially
slower at idle than during sustained playback. It deliberately runs without Qt fixtures, not on a GPU.
`test_extruded_bubble_simulation.py` checks the same physical logic through the normal Qt-integrated test suite;
`test_extruded_bubble_renderer.py` has legacy projected-seam and focus-path checks, which do **not** prove a
camera-independent physical world; `test_extruded_bubble_shader_contract.py` checks GLSL varying ownership. All nine
linked shader pairs in Mesa compatibility mode are **not** a native NVIDIA display acceptance. Native test runs must
still prove the ordinary shell goes through ONE optical pass at the near cutoff (no double-composite, no abrupt change
or unblurred newborn lens bubble), with authentic bubbles from near-depth 2.8 to far-depth 32.0 and varying Focus; fused
clusters currently have no near-focus routing. Existing source tests do not prove what the camera sees or the perceived
speed of moving backgrounds.

**Extruded Bubble's 2026-10-18 operator failure ledger is not closed by these green coverage claims.**
`Docs/Reference/Extruded_Bubble/Target.md` §10 (D → B → C → A) and §11 (five additional findings)
are the physical acceptance authority. Extend the targeted tests with stable whole-bead-chain identities and
birth/retirement opacity envelopes at fractional population changes (not merely per-bead end fades); curved
world-space advection, 15%-wider chain footprint; no unowned fixed-time acceleration in silence; smooth
silence→onset→sustained→release phase/speed changes. Trace level/flash/sustain→ray snapshot→actual GL uniforms
and capture actual ray pixel brightness/spread (flicker without visible musical range fails). Diagnose coin/edge-on
clear glass in Preset 7 and another scene via existing reflected/transmitted/normal/alpha/depth views, capture
both stills and animated orbits. The existing renderer and simulation checks alone do **not** prove these.
For sporadic Extruded Bubble→Settings failure, stress real generation retirement and cold/warm lazy Settings
body entry; capture surviving Python-owner referrers and first-body-build duration **separately** without
disabling the strict destruction barrier. A synthetic Settings builder test cannot prove retired Qt/GL resources.
Use real recordings at `F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings`
with the local agent; never fabricate run results. The shared DirectionMapper's opt-in horizon/midline stroke
requires offscreen painted-pixel/DPR and unchanged drag, theme, keyboard and one-save-per-gesture coverage.

**Neon Lake future work (not a regression against the accepted mode):** when admitted, test larger water
height/splash as actual geometry and world-space spray (not just capped crest luminance), versioned water-height
brush authoring and falloff with preserved wet/dry distinction, and independent real-contour Water Edge Glow
colour/intensity without changing existing Water Line Glow. The deferred contract is in
`Docs/Reference/Neon_Lake_Basin.md` and `Future_Work.md`.

## Mandatory authored-data test prohibition (pre-creation gate)

**STOP before writing a test which assumes an operator theme/preset/default/setting
currently has any particular artistic value or identity.** Every authored option remains
freely mutable. Tests may prove controls, serialization, compatibility, schema and test-owned
fixtures; they may not require a particular current preset colour, beam type, list of
named themes, luminance, volume, number, geometry, hash or authored appearance.
Assertions copied from curated content are themselves regressions and must be removed,
not made green by restoring operator art. Source-level tests may compare runtime consumers
to the canonical default authority, but must never duplicate the authority's current number.

Preflight (all agents creating or changing tests):

```powershell
& '.\.venv\Scripts\python.exe' tools/test_durability_audit.py
& '.\.venv\Scripts\python.exe' -m pytest --noconftest tests/test_test_suite_durability.py -q
& '.\.venv\Scripts\python.exe' tools/default_pin_scan.py --summary
```

The last scanner is review-only; existing fixture-written values are legitimate.
The blocking audit must go RED with a source location for new high-confidence pins.
The machine/runtime-dependent checks remain separate and agent-executable on Windows.
See [Guardrails](Guardrails.md) and [Test Durability](Guides/Test_Durability.md).

## 1.1 Test durability and authority hygiene

Tests are strict about product contracts, not accidental copies of today's authored data. Mutable defaults, extensible
registry membership/cardinality and curated preset payloads remain owned by their canonical source. Authored Markdown
explains contracts and is never a proxy runtime oracle. Behavior tests derive expectations from the owning source or use
self-owned fixtures; exact literal pins remain appropriate when the literal itself is a protocol, compatibility, golden,
geometry, ownership or negative-control invariant. The blocking audit follows canonical-default aliases transitively so
an intermediate `widgets = defaults[...]` assignment cannot hide a copied authored value.

Runtime-shaped worker fixtures must preserve production callback topology. A fake may execute work synchronously, but
when production completion is asynchronous it should queue that completion and let the test drain it explicitly; do not
invoke completion re-entrantly from inside ``submit_*``. For shared FEEDS/NEWS owners this is required so cache
admission, serialized remote work and family settlement are tested without sleeps/polling or impossible nested
callbacks.

Vulkan is the product's default backend and OpenGL only its fallback; tools and harnesses that name none get Vulkan, and
so does the in-process suite (20 Dec). `conftest.py` names no backend: at `pytest_configure` it selects the product
default (or the run's `--graphics-backend`, the product's own switch), makes the one `QApplication` and starts the
native core through the backend owner (`start_quick_backend`), once a process; the report header names the backend. On
Vulkan every window renders on the core's device, so a test's own Qt Quick window is hosted by
`tests/_invisible_windows.keep_off_screen` through the owner (which hosts a window once), and a process holds about 56
hosted windows at a time (one device each): `conftest.py` collects retired ones between tests and deletes every Quick
window before the interpreter exits (left to finalisation, every such process exited with an access violation). No file
needs an OpenGL process: the checks whose subject is the OpenGL fallback start their own OpenGL child process or GL
context; `--graphics-backend=opengl` (the product's switch) runs a deliberate OpenGL process. A test whose subject
depends on what the run can draw (Vulkan-only controls, presets, effects) states the run it assumes with `conftest.py`'s
`run_on(api, missing)` or `vulkan_run` (the primary run, every ability), never with its own patch of the abilities; a
contract written for the degraded display (no core) takes `core_less_display`. The backend owner's answer is restored
after each test.

The maintained blocking bar is:

```powershell
python tools/test_durability_audit.py
python -m pytest tests/test_test_suite_durability.py tests/test_default_pin_scan.py tests/test_test_oracle_review.py -q
```

`tools/default_pin_scan.py` is deliberately review-only. It filters literal dict values explicitly authored by the same
test, but computed/control-driven fixture values and legitimate exact contracts may still appear and require review.
`tools/test_oracle_review.py` is also review-only: it separates source-string implementation oracles, exact UI-copy
oracles and potentially intrusive window operations for classification. Neither review queue changes test selection or
acceptance: do not skip, xfail, deselect, stop a run or request operator action solely because a candidate exists. Never
mass-edit either queue. Full policy, examples, source/UI-copy markers and non-intrusive-window guidance live in
`Docs/Guides/Test_Durability.md`.

## 1.2 Qt delivery and painted-geometry evidence

`tests/test_qt611_display_identity_migration.py` crosses runtime identity, committed hydration, Clock face selection,
Arrange and explicit save: changing a manufacturer label must preserve saved geometry, merge independent variants, avoid
another monitor's data, and retire old keys without repeated migration. `tests/test_qt611_presentation_messages.py`
parses every canonical QML component and captures warnings during real construction of every ordinary family (both Clock
faces), exercises onboarding paint with pixel and point fonts, and reproduces the native Windows 11 combo font warning
in a fresh process before proving identical text metrics and zero font warnings with the corrected shared style.
`tests/test_qtquick_blinds_transition.py` compiles/links the authored band shaders in a real OpenGL context; the
existing Blinds smoke checks source/midpoint/destination patterns and retirement per direction.
`tests/test_qt611_shader_admission.py` compiles the registered transition/Visualizer implementations, including optional
scene3d motion/trail/AA/post variants, proves resource retirement, and renders the actual Spectrum preview with the
production OpenGL floor. These are bounded admission checks, not aesthetic or long-duration acceptance.

`tests/test_qtquick_bootstrap.py` verifies the strict 4.6 Core / GLSL 460 floor, actual-context admission/retirement,
and fresh-process startup parity for production, the Settings flicker diagnostic and both ordinary-widget capture
tools. The capture cases render real retained cards and reject Qt warnings. Its shader-source gate covers runtime
and maintained diagnostics; shared scene3d GPU mirrors, grid, environment, target, trails and uniform fixtures also
compile GLSL 460 while retaining their independent pixel, packing, state-restoration and retirement oracles.

Immutable resource ownership is covered by `tests/test_qt_resource_assets.py` (Qt lookup and lazy Guided Setup
registration), `tests/test_widget_theme_link_and_asset_contract.py` (immutable resources versus editable themes), and
the retained widget/About tests. `tests/test_qrc_regeneration.py` protects selected-toolchain regeneration, staleness,
failure and Foundry sequencing; `tests/test_build_runner_cancellation.py` protects the shared process-tree owner (and
its dependent owner: a second tree beside it, cancelled with it, checkpoint audit 11 A11-L2);
`tests/test_github_remote_build.py` protects the GitHub Remote contract without contacting GitHub (the workflow builds
only the requested commit with the canonical workers; a download is published only when it is that commit's whole,
unaltered build; any failure keeps the previous payload; a stop cancels the real runs; installers are the venv tab's own
local jobs, compiled alone or after this run's products, with no GitHub gate; the optional Linux job builds the pinned
commit on its own thread and process owner, started before the Reddit Helper, while the Windows runs are retrieved and
published and their installers compiled without waiting for it (the job inside `between` fails it), and one stop ends
both (an unlinked Linux owner runs on); a stop cancels the Linux run even before the worker followed it, by its run
token, its commit and start time, or its tag (the audited reader cancels none); only a `-Commit` dispatch sends the
workflow's inputs, text-checked (A11-L2/L3/L4)); `tests/test_earlier_build.py` holds what a product may take from an
earlier build (the newest green one with the same inputs and compiler; what is not what it says it is stops the
product); `tests/test_build_linux_declarations.py` (every platform) proves the
Linux build reads every Windows Nuitka declaration, comments with quotes included, and that the comment stripper reads
backtick escapes, doubled quotes and here-strings as PowerShell does (A11-L8; the audited stripper misreads 6 of its 12
lines). These are source/resource proofs; fresh frozen size and installed rendering remain operator-build evidence.
`tests/test_clock_timezone_resolution.py` exercises the actual Clock resolver for local/UTC/explicit offsets, named DST
and non-DST zones, persisted aliases, and the Troll/Casablanca cases that require the retained database.

A green geometry owner/source suite does not verify which MouseArea receives a click or whether a short post headline
makes a timestamp rail float. `tests/test_qtquick_edit_pointer_delivery.py` sends real press/release events into a
QQuickWindow and verifies top-strip selection, header-gap selection, and that the flip target calls the existing flip
authority instead of selecting/moving the parent. `tests/test_qtquick_reddit_presentation.py` asserts retained
Reddit/Reddit2 title/age/AGO paint-item rectangles and common timestamp alignment across short and long titles, parent
resize and semantic flips. Both are Windows/PySide6 a required native regression gate when their actual input or
geometry paths change. Only screen-pixel appearance/hardware-specific DPI, OS mouse routing, and real GPU dual-display
behavior require a bounded physical check when affected; never carry an old checkpoint-specific red/green assertion into
another tree.

## Shared paint/Edit parity acceptance

The selected Edit mapper must project actual QML paint through inherited item/QML Scale/Translate/Rotation, ancestor
clipping and inherited visibility without adding a normal-runtime geometry observer. Read ordinary bindable ancestor
geometry directly; QQuickItem.transform is a non-bindable list and must never be enumerated by an active QML binding.
QML transform owners declare the **applied properties** of their named Scale/Translate objects through
`customEditMappingDependency`, rather than early-notifying source/model inputs; the mapper reads those markers on
retained ancestors and uses `mapToItem()` for exact paint geometry. Guard both the absence of transform-list binding
warnings and stable Edit delegate identity under repeated transform changes. Semantic role identity is stable while
paint availability toggles, including Pulse artwork, Weather location text and Media optional bands; Clock mode-specific
roles remain intentional. Transparent structural Edit targets may represent actually painted child content and must not
be discarded solely for opacity. Family QML remains responsible for normal X/Y reflow; CUSTOM owner remains responsible
for edit/persistence/Undo. Clock's four digital targets and analogue face/three footer targets publish their own applied
Scale/Translate signature, with the analogue face's scale origin explicitly included; mode-specific roles and the
transparent centred face carrier remain intentional. No source-input-only signature is sufficient when QML applies the
transform asynchronously. Clock markers are lightweight property bindings updated at actual geometry-change edges, not a
second clock tick, timer, scene scan, or persistence owner.

`tests/test_qtquick_child_mapped_geometry.py::test_selected_mapper_tracks_nested_qml_scale_translate_clips_and_role_readiness`
verifies dynamic and direct applied-object QML transforms, ancestor clipping, retained role identity and both geometries
with **different independent oracles**. The Qt test performs direct QML transform writes via a QML-owned function and
`QQmlExpression`; do not fetch `QQuickTranslate*` with Python `QObject.property()` because PySide6 has no converter for
that pointer. On PySide6 builds where `QQmlExpression.evaluate()` returns `(value, isUndefined)`, unwrap the primitive
and assert `isUndefined` is false before checking the requested applied transform value; do not compare the tuple to a
scalar. While a clip is active the exact visible intersection in the fixture's axis-aligned clipping-parent coordinates
is projected into the Edit frame, and only after clip-off are all four uncut target corners compared. A full-target
bounding box must never be substituted for the clipped visible paint inside the 24-update stress phase.
`tests/test_qtquick_other_family_owner_save_reopen.py::test_other_family_real_owner_save_live_promotion_fresh_generation_and_reedit`
checks exact painted target object and its actual exposed rectangle on the third generation, plus Cancel/no-write
preservation. `tests/test_qtquick_media_presentation.py::test_media_volume_opposite_axis_reflow_updates_live_edit_proxy`
finds the live visual delegate, varies supported normalized volume-bar X/Y offsets and moves the parent across the
display centre to exercise automatic accessory-side relocation. It compares the proxy to the actual painted track
without ever asserting an artificial direct `slider.x/y` move against `anchors.fill`. The nested-transform Qt gate
captures and rejects selected-mapper non-bindable-property and binding-loop warnings across repeated retained-transform
edits. The source gates reject reading `node.transform` or `ancestor.transform` inside the selected Edit mapper. These
Qt cases require **Windows/PySide6 execution** when affected behavior changes; syntax/source checks alone cannot certify
real-time drag responsiveness.

**Live-normalization / role-lifetime gate:** `tests/test_live_normalization_role_lifetime_contract.py` protects stable
semantic arrays in Media, Reddit/Reddit2, Gmail, Weather, System Stats, Friend Pulse, Achievement Pulse and Abandonment
Issues, including the external-volume distinction, the whole metric-stack role and named `baseAuthoredWidth/Height` on
dense families.
`tests/test_qtquick_child_mapped_geometry.py::test_selected_roles_retain_identity_when_live_normalization_baselines_change`
uses a native retained QML object to change the card's independent X/Y, Media-like accessory X and dense family's named
authored X/Y baselines twenty times while checking all three original delegate identities, bindable baseline values,
actual painted target/blue rectangle agreement, role hide/reveal and full Edit teardown without Qt warning cascades.
Pair these with existing real-family Media opposite-side volume, Reddit/Gmail header/refresh and shared owner tests;
source-only passes are not native proof, and whole-list column rails must not be reinterpreted as individually editable
row positions. Clock's separate changing preferred text dimensions continue through the same selected-only normalization
path. This gate adds no normal-runtime observation.

**Selected child snap-guide churn gate:**
`tests/test_custom_layout_guides_contract.py::test_child_snap_guide_chrome_is_retained_and_idempotent_during_selected_edit`
protects two Edit-only retained guide items, no per-sample guide arrays or Repeaters and no extra scheduler/persistence
path.
`tests/test_qtquick_child_mapped_geometry.py::test_child_snap_guides_retain_one_item_per_axis_during_repeated_pointer_samples`
uses the actual selected retained QML scene to verify unchanged guide QQuickItem and role-delegate identities through 24
repeated samples per position, both axes, two semantic styles, hide/reveal and teardown. The Edit-only guide-publisher
test does not by itself prove end-to-end physical drag latency or wider outer peer-guide performance; require a physical
check only when the changed seam can affect those properties.

## Current child-geometry and owner lifecycle gates

The inventory below describes the live contracts and their evidence state. New or
modified tests must be entered here in the same change as their source changes.
These focused gates supplement rather than replace the maintained destination profile.

| Contract | Executable gate | What the gate establishes |
| --- | --- | --- |
| Normalized child persistence, physical floor and resize no-churn | `tests/test_qtquick_child_persist_floor_regression.py` | Stable persisted geometry and no republish floor churn across enrolled families. |
| Shared parent/Visualizer Edit no-op publication and gesture release | `tests/test_qtquick_edit_noop_publication.py` | No-op gestures do not manufacture state/publication and release retires transient work (its hand-built owner/scene fakes declare ordinary, not Fullscreen, Edit). |
| Mapped child/proxy geometry and cancelling axes | `tests/test_qtquick_child_mapped_geometry.py` | Selected Edit proxies follow real painted geometry through transforms/clips while axis cancellation remains coherent. |
| Reddit/Reddit2 committed painted child reopen | `tests/test_qtquick_reddit_child_committed_reopen_scene.py` | Save/live promotion/fresh display/re-Edit uses committed painted geometry rather than stale delegates. |
| Achievement Pulse semantic header/list flip and paint | `tests/test_qtquick_achievement_pulse_presentation.py` | Header/list semantics, text/badge paint and family reflow remain coupled to one orientation intent. |
| Achievement Pulse/Weather owner save and fresh generation | `tests/test_qtquick_other_family_owner_save_reopen.py` | Real owner Save/live promotion/fresh generation/re-Edit with injected cached provider data. It does not establish external-service activation. |
| Reddit/Reddit2 title/time clearance | `tests/test_qtquick_reddit_presentation.py`, `tests/test_reddit_spacing_contract.py` | AGE/AGO/title rails remain legible across ordinary/scaled CUSTOM geometry and both alignments. |
| Bounded three-action Edit undo | `tests/test_qtquick_custom_layout_owner.py::test_three_level_undo_retains_only_three_completed_edit_actions`, `tests/test_qtquick_custom_layout_owner.py::test_three_action_undo_is_global_across_items_and_clears_on_retirement`, `tests/test_qtquick_input_controller.py::test_edit_only_undo_and_lock_hotkeys_preserve_plain_z_and_ignore_repeats` | Only completed state-changing Edit actions enter the global three-action history; no pointer-sample snapshots, redo, polling or Settings writes. |
| Media compact-height and independent-axis reflow | `tests/test_qtquick_media_presentation.py::test_compact_media_essential_rows_survive_flip_and_transient_capability_loss`, `tests/test_qtquick_media_presentation.py::test_media_child_axis_edits_keep_live_band_flow_at_compact_y`, `tests/test_media_content_extent_contract.py::test_media_nested_seek_and_transport_keep_axis_independent_band_reflow` | Compact active tracks, saved offsets and flipped right-rail metadata reproject coherently. Model/source gates do not substitute for a changed real-owner physical sequence. |
| Outer-only child containment and dense requirement retirement | `tests/test_custom_layout_guides_contract.py`, `tests/test_qml_reflow_loop_contract.py`, `tests/test_qtquick_child_edit_off_dependency_contract.py`, `tests/test_quick_child_paint_containment_contract.py`, `tests/test_qtquick_child_persist_floor_regression.py`, `tests/test_qtquick_custom_layout_owner.py` | Children remain inside their legal parent/accessory surface and cannot resurrect the retired child-driven parent-growth owner. Dynamic Qt/pointer feel still requires native evidence when this path changes. |
| Clock paint/Edit alignment and compact intrinsic fit | `tests/test_qtquick_clock_presentation.py::test_clock_selected_edit_proxies_follow_actual_applied_transforms_in_both_faces`, `tests/test_clock_applied_edit_transform_contract.py` | Digital/analogue targets follow applied transforms; compact digital paint fits without adding a second cadence/observer. |
| Media seek bar is the one shared component (plan 1B.7a) | `tests/test_qtquick_media_presentation.py::test_media_seek_bar_is_the_shared_component_with_the_models_look_and_seek_route` | The card draws `MediaSeekBar.qml`; its look equals the model's progress traits and `seekBarLook` (the plain-value carrier for a second drawing); its own seek request reaches the card's seek owner. Red on the inline seek bar (no component, no carrier). |
| Media external-volume proxy and automatic side relocation | `tests/test_qtquick_media_presentation.py::test_media_volume_opposite_axis_reflow_updates_live_edit_proxy` | The Edit proxy follows the actual painted external-volume track while family logic remains free to choose left/right placement. |
| Reddit Restore Size loading/ready invariant | `tests/test_qtquick_reddit_presentation.py::test_reddit_loading_and_ready_state_use_the_same_authored_height`, `tests/test_qtquick_custom_layout_owner.py::test_flip_wheel_restore_repeatedly_returns_authored_shape_and_clears_stale_extent` | Authored preferred height remains stable across loading/ready and Restore clears stale extent without deleting valid CUSTOM placement. |

**Dense-family reflow and test lifetime:** Achievement Pulse's Header-flip and Abandonment Issues' BACKLOG/semantic-flip
Qt tests check painted rails and unchanged committed parent `content_extent` across repeated event-loop settlement.
`customEditableChildRequirementTarget` is deliberately null in both families; tests must not resurrect or inspect the
retired `customChildRequirement` object. The live-normalization stress fixture detaches its test-owned probe before
retiring its presentation host, preventing test teardown from accessing a destroyed C++ `QQuickItem`; this is distinct
from the asserted retained selected-Edit delegate identity during the test. Full/native Qt execution is required after
fixture or oracle edits: import-free source checks cannot certify lifetime or rendering.

The offline Achievement Pulse/Weather Save/reopen fixture explicitly activates the
real retained-family ports and injects synchronous cached data. It must not be used
to certify full service activation or external-service readiness. A future
activation regression requires a separate test with a real activation
service seam and should inspect the event-edge activation warning rather than
mistaking an inactive family for a persistence failure.

Reddit's authored preferred height must be stable while row data is absent or
loading. The CUSTOM content extent is a separate user-authored resize override;
do not fix Restore by deleting saved extents, changing the post limit, or
introducing an extra geometry/size owner. After the focused QML gate passes,
physically check loading -> populated -> Restore Size and live reversed Edit;
a render-level source assertion alone cannot accept the previous reported snap.

For Reddit post rows, check the actual painted geometry after the shared retained
presentation scale. A QML source literal or unscaled logical-gap assertion is
insufficient: both alignments and all rows must retain visible separation between
AGO and the title, without changing the 01HR/AGO internal gap.

**Repeated-list semantic rail swap gate:** `tests/test_column_rails_contract.py` validates all permutations, no-op and
invalid input.
`tests/test_qtquick_custom_layout_owner.py::test_column_rail_swap_is_one_bounded_owner_undo_action_and_restores_authored_order`
checks one whole-list discrete Undo transaction without Settings I/O.
`tests/test_qtquick_reddit_presentation.py::test_three_semantic_column_rails_reorder_every_retained_post_and_rehydrate`
and `tests/test_qtquick_gmail_presentation.py::test_gmail_semantic_column_rails_reorder_all_retained_message_rows` check
actual retained painted positions in all rows, order reversal, header-flip independence, Y/width reflow and retained
delegate identity. Retain the native Qt suite as regression coverage; repeat physical rail checks only when paint/input
behavior can change. The canonical CUSTOM payload is `column_rails`, never per-row `x_offset`; no normal-runtime rail
observer, and a dedicated column-order notification so child-geometry changes do not churn the list columns. See
`Docs/Guides/Custom_Child_Placement_And_Headers.md`.

**Normal-runtime cross-family churn gate:** `tests/test_qtquick_normal_runtime_publication_churn.py` protects unchanged
versus independent effective QQuickItem property writes, QML-side divergence and repeated retained menu-model binding.
Pair it with the real ordinary-host/context-menu Qt suites when that path changes; static/recording-target passes do not
establish measured pointer latency or repaint cost. Do not rerun unrelated families solely to refresh a count.

## 2. Status vocabulary

Use these labels consistently:

- **PASS** — executed against the stated tree/environment and passed.
- **NEEDS RUN** — current coverage is structurally valid but still requires the intended Windows/PySide/OpenGL or
  installed environment before it can be acceptance evidence.
- **ENVIRONMENT BLOCKED** — collection/execution cannot begin because a required platform/runtime dependency is absent.
  This is not a product failure.
- **RED** — a current test executed in an appropriate environment and failed a current contract.
- **OBSOLETE** — the test targets a retired owner/architecture and no longer expresses a current contract. Delete it or
  preserve its lesson in Historical Bugs.
- **REHOME** — only part of a mixed old test still has value. Move that assertion to the current owner/suite and retire
  the dead shell.

A green static/source test is never a substitute for a required Qt/QML, real-GL or installed physical gate.

**Cross-family Edit and repeated-role gate:** The retained QML geometry checks cover Clock digital/analogue mapped child
targets, System Stats' single retained metric-stack Edit role against the union of all enabled painted cards (both
header orientations, compact/expanded X/Y and shared block offsets), with no per-metric ghost Edit handles, and Friend
Pulse's row/grid first painted frame, avatar and username against its grouped targets under live resize. System Stats'
import-free role/rail guard in `tests/test_system_stats_reflow_contract.py` rejects overlapping metric child editors;
the real selected-Edit Qt gate checks the three retained roles, exact mapped group bounds, all painted panels and
absence of role-delegate reconstruction during repeated flip/move updates. A family is not sent through an unrelated
physical gate solely because a test-only fixture changed. The 0.02px tolerance applies to exact painted target/proxy
bounds; the Clock's non-painted Column layout-box containment alone permits 1.0 logical px for fractional text metrics.
The selected Edit lifetime test also covers 20 independent card, accessory and dense authored-baseline updates, three
retained delegate identities, exact paint and warning absence. Native Qt is required for retained scene truth and
no-warning evidence; source-only validation cannot establish drag latency or formal performance neutrality.

## 3. Standard commands

### 3.0 Where a test process runs

**On Windows, never on the user's desktop (operator, 23 Dec 2026).** `python -m pytest ...` and `tests/run_chunked.py`
started there start their own command again on the shared desktop `SRPSS_Tests` and pass on its output, its exit status,
Ctrl+C and a kill (`tests/conftest.py`, `tools/private_desktop.py`). The report header says `desktop: SRPSS_Tests`.
Everything a run opens is there with it: windows a test shows, and those nobody can list, such as a combo's list and the
window its unrolling is drawn in, tooltips, menus, message boxes and a child process's windows. No test needs a helper
to stay unseen, there is no switch to turn this off, and no test needs the user's desktop today. On Linux the same idea
is the private X display (§3.5.1).

`tests/test_no_visible_test_windows.py` proves it by asking Windows about both desktops.
`tools/window_watch.py <command>` does that for any run: which windows it shows, how large and how opaque, and on which
desktop.

What differs there, for a test that asks: Windows does not compose the desktop (no Mica, no cloaking; frame pacing is no
evidence), nothing on it gets the real pointer, keyboard or foreground, `is_interactive_user_desktop()` is False as it
is for a secure saver, and Windows' own `UAC Input Indicator` windows (0x0) may belong to the test's process. The
clipboard is the session's: Python code of a test gets one of its own from `tests/conftest.py`, never the operator's.

**Real display windows are opt-in (operator, 7 Nov 2026).** A test that reaches `QuickDisplayWindow.show_on_screen`
(directly, or through production code) opens a full display window; on the user's desktop, before §3.0, the operator saw
blue and black screens that "disrupt my entire display ecosystem". `tests/conftest.py` skips such a test, before the
window shows, unless the run passes `--display-disruptive`. The refusal is an ordinary error inside production
(`DisplayWindowBlocked`, a `RuntimeError`), so production's own show-failure path retires what it already started, and
the test is then reported as skipped; never refuse with `pytest.skip` there (a BaseException escapes every
`except Exception`, abandons the running Visualizer logical thread, and the pytest process never exits:
`tests/test_engine_cleanup_joins_runtime_threads.py`). Pass it only when the change is directly about on-screen display
presentation, and never in routine or milestone runs. A Qt Quick window a test makes itself is hosted on the native core
by `tests/_invisible_windows.keep_off_screen`, which also keeps it out of the way of tests running beside it.

**Modal popups never show in tests (7 Nov 2026).** If a test reaches a `StyledPopup.exec()` it hasn't patched, the
popup is not shown. It is answered as dismissed, and the test fails at teardown with the popup's title and message.
Unguarded, it would wait for an answer that never comes and block the run: a Studio that failed to open
under the GL-less `offscreen` platform hung its test in the error popup. A test that expects a popup patches
`StyledPopup.exec` and answers it. Both guards install when their module is first imported, including a lazy import
inside production code (`tests/test_conftest_guards.py`). Studio tests need GL: never run them with
`QT_QPA_PLATFORM=offscreen`. Never force it on the suite either: forced offscreen breaks the native
hidden host and leaves closed Quick runtimes in their retiring phase, which reads as leaked windows and false reds
(found 5 Dec; `tests/test_engine_lifecycle.py`, the Studio scene tests).

Two more things `tests/conftest.py` does for every test (24 Dec, measured: eight files that build a Settings dialog, 471
s before and 124 s after). `os.fsync` only checks that the file is open, because each flush waits 10 to 40 ms for the
disk; a test about the flush itself is marked `@pytest.mark.real_fsync` or patches it. And the Settings dialogs a test
built are deleted before the theme is reset, which used to restyle every one left alive. A module's own dialog stays.

### 3.1 Maintained product gate

```powershell
python tests/run_chunked.py --profile destination --chunks 4 --timeout-seconds 900 --log
```

### 3.2 Whole suite, balanced batches (default / Foundry Run Chunked Suite)

```powershell
python tests/run_chunked.py --chunks 32 --jobs 3 --log
```

Three batches run at a time (20 Dec: 3,164 s wall, every batch green, against 4,813 s at two; GPU-exclusive batches
still run one at a time). On 26 Dec such a run took 4,165 s, all its work spread evenly over three jobs is 4,059 s and
the one-at-a-time lane alone 4,119 s: another order of the files saves nothing, only faster tests do. Every batch runs
on the product default, Vulkan. Every batch passes pytest `--durations`, and the run folder's `durations.json` ranks
every file and test: cut from it, never from a guess ([Vulkan_Tool_Migration](Guides/Vulkan_Tool_Migration.md) "Done
means" holds what a cut may not remove).

The normal full-suite gate runs **all** `tests/**/test_*.py` files admitted by the
current platform; the initial pytest collection preflight must pass first. It
uses the source-owned `tests/chunk_duration_baseline.json` (measured on
19 Nov and 26 Dec 2026), overridden by newer local
`logs/pytest_isolated_durations.json` values (each whole or isolated run writes the times of its files there; a failed
batch and a run with `--extra` teach nothing), and estimated weights for
otherwise unknown files. This keeps fresh agent worktrees balanced. The runner writes only below
`logs/pytest_*/`, and a test's own logging goes to `tests_tmp_logs/` (`tests/conftest.py`): nothing of a test run lands
beside the product's logs. The 32 batches are balanced
by file, with three subprocesses concurrently and a conservative **single GPU/
Studio/QtQuick-heavy batch** lane. A batch does *not* mean a separate process
per test file. Three processes are a maximum **within this checkout**; this is
not a cross-worktree lock. Agents must coordinate concurrent GPU-heavy runs.

Each batch writes a continuously updated, **verbose per-test progress** log in
`logs/pytest_chunked/<unique-run-id>/batch_NN.log`, with `plan.json` (complete file allocation) and `summary.json`
(results). The 900-second timeout applies to **each smaller batch**, not a quarter of the 16,000-test suite; `-o
faulthandler_timeout=60` prints Python thread stacks into the batch log on a stall. On Windows, the parent also tries a
DbgHelp native `.dmp` (of the interpreter, not of the virtual environment's launcher that waits on it) of a
still-running child before terminating its process tree. No failed batch silently blocks the next; all logs survive
independently, and return status remains RED. The default scheduler does not automatically retry each failed file: use a
focused diagnosis instead. The previous `pytest-chunk` four-way/serial mode is retired for the normal full-suite button.

**GODZIP Foundry → CMD → Zip Run + New Logs** captures newly written
`logs/pytest_chunked/<run-id>/*.{log,dmp}` and the JSON plan/summary, plus
loose logs and isolated evidence. The existing 50 MB cap still protects
archives; oversized minidumps remain on disk with a notice. Dumps can contain
sensitive data and must be reviewed before sharing.

### 3.3 File-isolated diagnostics (explicit / Foundry Run Isolated Suite)

```powershell
python tests/run_chunked.py --isolated --jobs 2 --timeout-seconds 300
python tests/run_chunked.py --split 4 --jobs 2 tests/test_studio_drag_coalescing.py   # one slow file, in parts
python tests/run_chunked.py --split 6 --jobs 3 tests/test_waveform_beads.py            # 7 minutes in one piece
python tests/run_chunked.py --isolated --changed --base HEAD~3
```

File isolation is **not** the routine whole-suite default: it starts a fresh
pytest interpreter and collection for each file and can take hours. Use it to
investigate Qt cross-test contamination, troublesome files, or a focused
change; failed files get a separate alone retry. Per-test logs and native
minidumps go in `logs/pytest_isolated/`, written as each subprocess runs.
`*.under_load.log` / `.dmp` preserve the original failure before the retry.
That directory is cleared by a new isolated run, so preserve evidence first.
`--changed` uses `tools/impacted_tests.py` and the actual changed import graph.

For a conventional manual narrow test, call `pytest <test file or nodeid> -q`
directly. The maintained `destination` profile remains a separate target-isolated
contract with its own explicit `--profile destination --chunks 4` command.

### 3.4 Defaults authority

```powershell
python tools/check_defaults_authority.py
```

Run this whenever canonical defaults, Settings normalization or Defaults-Foundry-facing keys change. Nothing is
generated from the defaults: readers use the canonical source (or an in-memory projection).

### 3.5 Focused tests first

Prefer the smallest set capable of falsifying the current change:

```powershell
pytest path\to\test_file.py -q --tb=short
```

Then widen to the maintained profile and installed/physical gates only when the change actually requires them.

### 3.5.1 Linux

The same tests run on Linux through `tools/linux_pytest.py` (private Xvfb display and the OpenGL 4.6 floor confined to
the child; `--chunked …` drives `tests/run_chunked.py`). Linux-only tests are `tests/test_linux_*.py` and are never
selected, collected or run off Linux. A test that loads the built native module takes it from `tests/_native_module.py`
(`MODULE_DIR`, `MODULE_FILE`, `BUILT`): the module the bootstrap loads on this platform, so Linux loads the one image it
holds rather than the Windows payload's name (20 Dec). A test that reads the core's C++ as text names a function or a
class, never the file: `tests/native_core_sources.py` (`mode_source()`, `mode_header()`, `body(signature)`) finds it, so
a source can be cut without touching a test (26 Dec). Windows-branch owner selection is pinned in
`tests/test_platform_selection.py`. A test that pins a Windows contract opts into it with the `windows_platform` fixture
or skips off Windows with a stated reason; rules in `Docs/Guardrails/Linux_Compatibility.md` §7, current triage in
`Linux_Plan.md` §2 Phase 3. For the admitted Linux port use the isolated Debian WSL2 lane (`Docs/Guides/Linux_Guide.md`
§10), with focused foreground tests first. The balanced two-worker chunked suite is lead-only at an admitted milestone;
`--isolated` is opt-in diagnosis. Record actual backend/module/driver identity separately from a test pass; software or
WSLg results are not physical Linux desktop/pacing acceptance.

### 3.6 Test-authority hygiene

```powershell
python tools/test_durability_audit.py
python tools/default_pin_scan.py --summary
python tools/test_oracle_review.py
```

`test_durability_audit.py` is blocking and intentionally high-confidence. The other two commands are review queues and
always remain advisory. A review queue never changes suite selection, creates a skip/xfail, stops execution or becomes a
request for operator action.

### 3.7 Temporary files and tool output

- **pytest temp folders** stay pytest's default (per-run numbered folders under `%TEMP%\pytest-of-<user>`, the
  last 3 runs kept). `tmp_path_retention_policy = failed` was tried and reverted (7 Nov): some tests still read a
  folder an earlier test created (Current_Plan.md §3).
  Never put `--basetemp` in `addopts`: pytest wipes the basetemp at session start, so concurrent runs (agents,
  chunked isolation) would delete each other's folders. An explicit `--basetemp` for one manual run is fine.
- A test never creates a folder it does not remove: use `tmp_path`, `TemporaryDirectory` or an in-place atomic
  `mkstemp(dir=...)`; never `tempfile.mkdtemp()`, `delete=False` or `gettempdir()` without guaranteed removal
  (a subprocess probe takes the test's `tmp_path` as an argument). Tool CLIs write only into the evidence layout
  (`tools/artifact_paths.py`, `Docs/Reference/Harness_Index.md` §0); tests that drive a CLI redirect the layout
  with `artifact_paths.use_root(tmp_path / ".artifacts")`.
- Guard: `tests/test_artifact_paths_contract.py` (hard-coded write roots, unrouted output arguments, PNG
  evidence, temp-folder leaks in `tools/` and `tests/`, this pytest setting).

## 4. Evidence levels

Use the minimum relevant combination, but never claim a higher level from a lower one:

1. **Static/schema contract** — ownership, imports, canonical defaults, descriptors, manifests, forbidden paths.
2. **Deterministic behavioural test** — equations, normalization, response, persistence, compatibility normalization,
   lifecycle state.
3. **Qt/QML runtime-shaped test** — real objects/signals/bindings/layout/teardown/retained presentation.
4. **Real GL/platform test** — shader/resource/context/driver behavior where fakes are insufficient.
5. **Installed physical review** — final visual/timing/input/multi-monitor/lifecycle acceptance on the target machine.

Do not collapse levels 3–5 into “unit tests passed.”

## 5. Stale-test and retirement rule

When a test fails because an import or owner no longer exists:

1. establish whether the production owner was deliberately retired;
2. identify the surviving behavioural contract, if any;
3. rehome a surviving contract onto the current owner/path;
4. delete the test if the contract itself retired;
5. preserve important failure mechanisms in `Docs/Historical_Bugs/`, not fake compatibility architecture.

For every migration/compatibility retirement slice, search the test tree for the retired symbol, owner, import path and
fixture shape **before checkpointing**. Classify each hit in the same change: update/rehome tests that protect a
surviving current contract, delete tests whose contract/owner retired, and record environment-blocked current coverage
honestly. Intentional automatic reds are not an acceptable migration artifact.

Diagnostic CLI retirement follows the same rule: when an operator-retired spelling has no current workflow, remove the
parser/filter token, tool aliases/descriptions and tests that keep it callable. Do not preserve a narrower hidden
diagnostic mode merely because old tests can exercise it; current diagnostic authority must be proven through the
surviving canonical flag.

Do not:

- create forwarding modules solely for tests;
- restore QWidget/old compositor presenters to satisfy stale imports;
- keep whole-file skips as permanent tombstones;
- weaken a current assertion merely because an old test encoded obsolete topology;
- treat an old phase/checkpoint name as current authority;
- “fix” a test by changing protected product behavior without first establishing that the product contract changed.

Fixtures must follow current architecture. A fixture that manufactures a retired owner can give convincing green results
for a product path that no longer exists.

Dead code goes the same way: `tests/test_every_product_module_is_loaded.py` (24 Dec, 5 s, imports nothing) follows
every import and every module named as a string from the product's entry points, and names a module nobody loads. Delete
it with its tests, move it to `tests/` or `tools/`, or list it in `KEPT` with its reason; an entry that is loaded again,
or gone, is red too.

### 5.1 Stale-oracle discipline

A red test is evidence to classify, not permission to resurrect retired architecture or weaken a current product
contract. Reconcile each failure against the exact current owner first. Persisted-input compatibility retirement is
governed per item by `Docs/Architecture/Persisted_Input_Compatibility.md`; update the complete affected test cascade in
the same change. Keep checkpoint-specific suite counts and closed audit narratives out of this living reference.

Current retained-Quick Visualizer contract modules are `test_qtquick_visualizer_owner_contract.py`,
`test_qtquick_visualizer_technical_sync_contract.py`, and `test_qtquick_product_wiring_contract.py`.
Phase/checkpoint-named predecessor files are retired; do not restore them to satisfy an external stale test list.

A test that mentions a retired owner is not automatically obsolete. **Negative absence/import guards are current
contracts.** Conversely, a test with no meaningful oracle, a tautological assertion, a permanently skipped empty shell,
or a loop over a schema root that no longer exists is not useful evidence merely because it is green.

## 6. Permanent architecture gates

### 6.1 Qt Quick presentation and lifecycle

Protect:

- one retained accelerated `QQuickWindow` per admitted display;
- no `QQuickWidget`, second accelerated widget surface or generic fallback presenter;
- current family binders and retained models;
- generation/activation fencing;
- destruction on legal owners and clean replacement-generation retirement;
- QML emits semantic actions rather than owning provider/business side effects;
- ordinary family presentation remains normalized from authored size plus one resolved runtime geometry authority;
- event-driven monitor/sleep/wake reconciliation rather than polling.

High-value suites include `test_qtquick_runtime.py`, `test_qtquick_window.py`, `test_qtquick_scene_controller.py`,
`test_qtquick_monitor_wake_reconcile.py`, `test_qtquick_family_binder*.py`, `test_qtquick_ordinary_widget_host.py`,
lifecycle/terminal-destruction suites and family-specific Quick presentation tests.

`test_qtquick_monitor_wake_reconcile.py` protects the event-driven topology contract, including replacement after
binding loss despite identical final screen facts. `test_widget_monitor_bindings.py` and the real family-binder/Arrange
tests protect physical assignment through renumbering, return, Settings edits and restart; restore/slot/import tests
protect persisted intent. Installed dual-display wake/topology validation is already recorded in the relevant Historical
Bug; do not reintroduce a debounce/poller merely because a future test fixture is easier that way.

`test_onboarding_flow.py` walks Guided Setup page by page. Its Pause page shows what is stored, names when the saver
pauses and resumes, and writes only what was changed.
`test_saver_physical_selection.py` crosses real Settings, DisplayManager admission, Display tab, onboarding and Arrange
seams: fixed physical choices survive disappearance/reorder/restart; ALL/NONE, Dashboard repair, unresolved migration,
explicit reassignment, atomic import/bulk authoring and silent writes stay coherent.
`test_display_selection_lifecycle.py` proves empty admission keeps topology detection alive without Quick allocation,
image/provider/retry/rotation work or a stale replacement watchdog; cold source work is deferred until a selected
return. Requested-window construction failure remains distinct. Together with the replay/destruction bars these are
focused source evidence; physical power-cycle observations remain the nonblocking watchlist.

**Runtime replacement / Settings admission:** `tests/test_qtquick_transition_controller.py` guards silent transition
terminalization and forbids live `clear_all()` / `unit.clear()` from the full destruction path;
`tests/test_visualizer_owner_retirement.py` guards manager + display-unit Visualizer owner detachment after confirmed
retirement; `tests/test_audio_event_mailbox.py` guards bounded callback delivery and callback-cycle severing at
retirement; and `tests/test_settings_dialog.py` guards semantic tab/section/builder restoration with top-of-section
scroll anchoring. `tests/test_settings_no_transient_windows.py` builds the real dialog with every tab (never shown) and
fails on any widget shown as a window of its own, a taskbar flash (R-18, R-310). `tests/test_precise_timer_slots.py`
takes all 16 precise timers of the process, builds every Settings page and Guided Setup and lets none of them ask for
another (R-311). These are current lifecycle contracts. Qt/Windows execution is required for replacement-generation,
retained-scene and native COM acceptance; pure source/default/mailbox gates alone do not close those physical checks.

**Replacement first image, hang window, reveal ownership and quit (R-96):**
- `test_monitor_replay_admission.py`: one first-image admission per replacement.
- `test_replacement_hang_window.py`: one shared construction path and a hang window from construction to reveal.
- `test_startup_reveal_stalled_display.py`: failed and stalled siblings; the two-monitor late-recovery bar reads each
  display's gate at the real 1,800 ms.
- `test_quit_request_render_thread_gil.py`: a subprocess with a real threaded-GL window running the production node; the
  queued quit must exit, and `MODE=synchronous` reproduces the wedge.

These bars run real engine/manager code on the real Qt loop. Native Windows wake and topology acceptance stays physical.

### 6.2 Widget normalization and CUSTOM

Tests must distinguish:

```text
authored/natural size
resolved runtime size
uniform scale
content extent when admitted
CUSTOM working geometry
committed geometry
serialized stale payload
```

Required properties:

- stale stored dimensions normalize once, not repeatedly;
- reconstruction does not compound scaling;
- Save commits exactly the working geometry;
- Cancel restores pre-edit committed geometry;
- layout-slot replay does not mutate authored baseline;
- dynamic content does not redefine natural size unless the product contract explicitly says it does;
- fitted text remains presentation inside resolved geometry, not another widget-scale authority;
- global CUSTOM suppresses ordinary stacking/adjacency authority as specified.

Primary suites include `test_qtquick_resize_normalization.py`, `test_widget_auto_shrink.py`,
`test_qtquick_family_size_policy.py`, `test_qtquick_geometry_resolver.py`, `test_qtquick_custom_layout_owner.py`,
`test_qtquick_custom_layout_overlay.py` and capture/geometry tests.

**Current Edit acceptance:** `test_qtquick_custom_layout_owner.py` exercises three completed-action undo, flips, wheel
then reset; `test_qtquick_input_controller.py` exercises keyboard admission only in Edit without stealing non-Edit plain
`Z`; `test_qtquick_child_lock_scene.py` checks keyboard and glyph signals against one retained lock frame, and (hidden
production scene, real Clock and Media, real pointer events) that opening a lock exposes the children at once without a
parent edit (operator, 8 Nov): the Edit frame's hover-revealed lock focuses its parent when another widget is selected,
the children fade in (never pop) whether or not the parent was selected, sit where a no-net parent nudge puts them, and
fade out on lock; the hover glyph's route (select, then the lock request before the frames exist) exposes them too.
Negative control on the pre-fix overlay: the four Edit-frame cases red (parent not focused; selected parent's children
popped in), the hover-glyph route green (it selects first). Only a click that opens a lock selects: a locking click on
an unselected frame left unlocked keeps the selection on the frame being edited and cancels none of its held child
gesture (checkpoint audit 11, A11-L7; selecting on every click moves the selection). Its Reddit case (no runtime
service, sockets refused) checks the three column rails fade in on a lock click and out on the next (input off at once),
and that a grip held across the L-route lock is cancelled with no swap and no Undo while the same drag unlocked swaps;
red on the old lock-gated loader (rails popped in). `test_qtquick_reddit_presentation.py` checks flipped title → age
value → AGO order and compact live spacing; `test_qtquick_friend_pulse_presentation.py` checks separator growth/reset
and edited width-scale preservation. Confirm these in the intended Windows Qt environment plus actual
pointer/Save/Cancel/Restore interactions. Source tests cannot prove QML signal delivery, pointer grabs, render alignment
or full paint/geometry parity.

Clock face state is independent from its digital/analogue geometry variants. `test_layout_slots.py`, the real
DisplayManager slot path, and Clock Settings preservation coverage must keep those authorities separate.

The number keys' previews: `test_layout_slot_previews.py` holds that a first press shows and changes nothing, the second
loads or replaces, what cancels it, whose picture a slot shows and when one is taken, that a picture never leaves its
folder, and what the sketch draws. Its scene reads and threads are doubles: that a read costs no frame, and how the card
looks, is shown by hidden saver runs (`tools/d1_run.py --private-desktop`, `--step key:3`).

### 6.3 Settings, defaults and themes

Protect:

- the settings rules: `Docs/Architecture/Settings_Architecture.md` names the test that holds each, and a change to
  settings storage or to a hot path runs those;
- `core/settings/default_settings.py` as defaults SSOT;
- defaults snapshots and SST documents projected in memory, with no checked-in copy;
- no second fallback/default authority;
- lazy Settings hydration cannot masquerade as user edits;
- a Widget theme close commit updates retained typography, family projections and Visualizer chrome without replacing
  their owners; a selection written to the store alone resolves before the dialog's catalogue is released, no-op
  metadata skips presentation, and failures reach logged rebuild recovery (`test_settings_live_theme_l4.py`,
  `test_settings_live_theme_dialog_l4.py`);
- Settings warms only hidden Display/Transitions; dormant tabs construct on first visit. Only SettingsManager repairs
  the OpenGL-only backend and hardware acceleration, without DisplayTab load/save writes; retain
  `test_settings_dialog.py`, `test_display_tab.py`, and `test_settings_manager.py` as targeted acceptance;
- one Appearance Theme: one click is one activation, one write and one undo step, and a theme that cannot be drawn never
  replaces the stored choice (`test_appearance_selection.py`, `test_settings_undo_store_steps.py`); older themes are
  converted once each, whenever they appear, only after a verified backup, with a failure injected at every step, from
  every build's theme folder, never over a file its user edited; a missing one is remembered, an odd or locked one holds
  nothing up, and a start with nothing new opens no theme file
  (`test_appearance_conversion.py`);
- descriptor/load/save/default keys remain mutually complete;
- Window Motion (`test_window_motion_settings.py`): the three `ui.window_motion` keys default from the canonical literal
  (never a named value), a stored value outside the edge set or a non-boolean reads as that default, the keys count as
  user settings for Revert Changes, and Display -> Interaction's group loads and saves them in a round trip with the
  edge combo enabled only while the slide is on; the slide's two rows are offered on Windows only, and elsewhere a save
  keeps their stored values;
- leaving a widget page (Widgets page, tab, Guided Setup, close) with a widget routed only to disabled displays asks
  Switch For Me / Trust Me Bro, closing the popup stays, Switch reloads the page so no stale combo saves the old route
  back, and the saver reads `show_on_monitors` through the same parser (`test_widget_display_route_prompt.py`, real
  SettingsDialog, patched popup exec and display count);
- compatibility normalization happens at explicit input boundaries and retired aliases do not become current output;
- read-oriented defaults/manifest validation and runtime preset catalogue loading must not rewrite shipped Visualizer
  preset artifacts; explicit regeneration is the source-tree write authority and no-op manifest writes must remain
  byte-stable across host newline conventions;
- Defaults tooling consumes the canonical schema rather than inventing parallel fields;
- collapsible-bucket identities stay canonical while persisted state remains sparse/local-scope;
- every descriptor with Technical controls has canonical outer/leaf UI-state identities, and every statically authored
  Visualizer builder bucket is represented in the canonical bucket map; lazy page construction must never discover
  schema identity by crashing at first selection;
- solid Spectrum bar tops retain at least one logical pixel of horizontal-cap coverage throughout fractional height
  motion; tests must inspect rendered endpoint pixels, not infer correctness from source strings or bar geometry alone;
- Windows PyAudio capture accepts a valid float32 payload according to the payload's actual channel-divisible length
  rather than treating callback `frame_count` as byte-shape authority; malformed channel framing still fails loud and
  bounded;
- the former Spectrum-borrowing Extruded profile is frozen under mode-owned keys with the historical Organs-effective
  35-bar/128-sample response, schema-10 generated 33/512 bundles receive a narrow field-preserving schema-11 repair, and
  the owned Kick Lane Mix reaches the technical cache;
- the current 3D modes cross the full Settings-to-runtime ownership seam: resolved Custom/preset state configures the
  retained Quick owner, source/BeatEngine projection and Technical destination from each mode's own namespace, and
  Visualizer Reset returns those namespaces to canonical defaults without erasing the separate user-authored Custom
  preset cache;
- current 3D lazy Settings pages round-trip mode-owned/Technical values across reopen and through the real
  curated-preset ↔ Custom transaction without cross-mode leakage;
- `themes/dark.qss` stays physically absent; narrow structural renderers plus `SettingsThemeSpec` own Settings styling
  and no fallback monolithic QSS may return;
- Widget Theme semantics stay separate from Settings HWND material/backdrop ownership; while old material-bearing Widget
  Theme profile/SST/QSettings state remains supported, only `core.settings.widget_theme_input_compat` may name that
  retired runtime-card material schema, and current Widget Theme runtime/file I/O stay schema v3 with only the
  optional `surface_material` (`tests/test_widget_theme_surface_material.py`).
- Settings Theme authoring/runtime remains schema v6; supported schema-v5 `.srtheme` files may be named only by the
  explicit file-input compatibility owner, and tests must keep current assertions separate from
  historical v5 migration assertions. A v5 fixture must remain distinguishing and incomplete old themes must still fail
  whole rather than default-merge.
- Canonical storage-path tests target current `core.settings.storage_paths` and engine startup only. The retired
  `%TEMP%` storage importer and Weather home-cache bridge have no surviving compatibility-test owners: tests must not
  reintroduce their historical filenames, startup probes, generic migration helpers or compatibility-only facades.
  Current cache/runtime tests own only canonical behavior.
- Reddit helper runtime/install tests own only the current session-scoped helper plus canonical root
  `SRPSS_RedditHelper` scheduled task. Retired HKCU Run startup, historical task-name fallback and runtime
  `persistent=True` bootstrap have no surviving test owners and must not be reintroduced to satisfy stale tests.

Primary coverage includes `test_defaults_schema_authority.py`, `test_storage_paths.py`,
`test_settings_theme_input_compat.py`, `test_widget_theme_input_compat.py`, `test_widget_theme_no_material_contract.py`
(the rejected Sep 2026 card-material mechanisms stay gone), `test_surface_materials.py` (card surface materials:
resolution, compositor contract, dormancy and parking, GL state restore, Normal pixel identity, a material following a
running transition, the shared surface shader block, a small text run that only its legibility plate brings to 4.5:1,
the per-family Surface Material row round trip), Settings manager/persistence/binding/default parity, descriptor suites,
`test_ship_theme.py` (what every shipped theme holds), default-settings-editor, bucket-state and Settings-theme lifetime
tests.

### 6.4 Visualizers

Read these before changing visualizer behavior:

- `Docs/Guides/Visualizer_Change_Checklist.md`
- `Docs/Guardrails/Visualizer_Presentation.md`
- `Docs/Guides/Visualizer_Reactivity_Authoring.md`
- `Docs/Guardrails/Performance_Optimization_Contract.md`

Permanent shared-mode work must preserve source freshness, authored logical cadence, latest-state delivery, mode hotswap
and viewport/normalization contracts.

**Audio analysis is not visual shaping.** The active mode descriptor/capability projection owns admission to the
Spectrum visual shaper: Spectrum (`spectrum`), Extruded Spectrum (`extruded_spectrum`) and Neon Lake (`shockwave_grid`)
currently use it; every other registered mode (for example Bubble (`bubble`), Voxel Sphere (`sphere`), Oscilloscope
(`oscilloscope`) and Spline Curve (`devcurve`)) does **not**. Those unshaped modes still consume shared FFT, pre-AGC
bands, waveform/transient or onset data as appropriate; the shared worker legitimately returns zero Spectrum-shaped bars
for them. Spline Curve has its own independent curve-layer shaping, which is not the Spectrum bar shaper. Do not force
`_spectrum_shaping_enabled=True` in a nonshaper fixture, infer missing acoustic analysis from zero bars, or restore a
retired cross-mode dependency to satisfy an old test. `tests/test_audio_analysis_only_isolation.py`,
`tests/test_visualizer_spectrum_shaper_ownership.py` and `tests/test_visualizer_compute_lanes.py` guard the current
boundary. An explicitly test-owned Spectrum DSP fixture **must** configure Spectrum's own source/shaper when the test is
intended to measure shaped Spectrum bars; it must not borrow a curated preset.

**2D and Extruded Spectrum ghosts have different mode-owned configuration paths.**
`tests/test_spectrum_rainbow_ghost_contract.py` checks the production source-routing seam (ordinary 2D ghost enablement
must survive normalization, and Rainbow Ghost must not be confused with bar or border rainbows);
`tests/test_qtquick_visualizer_spectrum.py`, `tests/test_qtquick_extruded_spectrum.py` and
`tests/test_visualizer_settings_plumbing.py` cover the relevant retained render/settings ownership. Test a synthetic
source with ordinary ghosting on/off and rainbow on/off, but do not pin the operator's Organ preset or make Extruded's
already accepted ghost implementation inherit 2D settings. The presence, hue and motion of a painted trail require the
appropriate native GL and eyes-on evidence when affected; green configuration tests alone do not establish visibility.

**Bubble is the strongest protected canary.** Idle traces are insufficient for any production change that touches Bubble
cadence, simulation, payload/coalescing, reactive uniforms, event admission, attack/settle, elasticity/breathing,
loud-passage expansion, ghost/tail motion or presentation timing. Such a change requires an explicit active-music
installed lane plus operator feel. Never retune Bubble merely to satisfy a benchmark or stale golden.

**Preserve the operator's real-music reactivity corpus and its test route.** The canonical operator-authored schema-2
recordings live **only on the local Windows checkout** at
`F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings` (repository-relative
`logs/visualizer_recordings/`): since 30 Nov the nine takes whose names and hashes
`tools/baselines/reactivity/recordings.json` holds (`human_heavy1`, `nightsolong_acousticsoft1`,
`samesea_sustainedchallenge`, `ragdoll_quiet_intro_loud_end1`, `1985_loud1`, `anything_mixed2`,
`cindarellaman_heavy2`, `dontyouseemetrying_mixed`, `growingpains_triplehitbeat`). They replaced `balanced`, `heavy1`,
`quiet_intro` and `quiet_intro2`, which were lost that day; a protected master copy now lies outside every checkout
([Fast Reactivity Baselines](Guides/Fast_Reactivity_Baselines.md) section 2). This
local path and these recordings are a standing part of reactivity evaluation; do **not** delete their mention when
updating this guide, silently replace them with synthetic clips, or expect normal Godzips to contain them.
`tools.visualizer_replay.record.recorded_clips()` selects the active takes and deliberately ignores archived/derived
`*_vN` and `*_noevents` takes. Do not alter, re-record, delete or reseed operator recordings as a byproduct of tests.

**The Visualizer Studios ship three short clips of that corpus.** `assets/production/studio_clips` (Rag Doll, Human,
Growing Pains: seamless 12.6-13.2 s loops of three native-PCM recordings, `tests/test_studio_clip_loop.py`, compact
`.srclip` form owned by `widgets/spotify_visualizer/compact_clip.py`) are what every Studio lists first and defaults to,
in a checkout and a frozen build alike; a checkout's own recordings follow them. Rebuild or verify them with
`.venv\Scripts\python.exe tools\build_studio_clips.py [--check]` (provenance in `clips.json`).
`tests/test_studio_shipped_clips.py` proves the size budget, that each clip replays through the production Waveform
analysis to its source window's drive sequence (skipped where the recording is absent), the lookup with no recordings
folder, the frozen clip worker (`main.py --studio-clip-worker`) and that Settings never reads the clips.

**Local-agent replay route (run from the operator's Windows checkout, not this archive):**

```powershell
$root = 'F:\Programming\Apps\ShittyRandomPhotoScreenSaver'
Set-Location $root
& '.\.venv\Scripts\python.exe' -m tools.visualizer_replay.mode_audit
& '.\.venv\Scripts\python.exe' -m tools.visualizer_replay.sphere_ramp
& '.\.venv\Scripts\python.exe' -m tools.visualizer_replay.bubble_judder --px-per-unit 300 --compare-release
```

`mode_audit` reads the local recorded-music corpus and measures Spectrum, Oscilloscope, Spline Curve, Neon Lake and
Bubble (`tools/visualizer_replay/mode_audit.py` `MODES`); `sphere_ramp` exercises Voxel Sphere's real-scale response;
`bubble_judder` measures Bubble's observed radius and movement in the same recordings, including the release-envelope
comparison. Agents must report the actual recorded clip names, mode, measured quiet/usual/loud response or event
coverage, and any replay limitations. These offline results are **logical/observation evidence, not native GPU pixels,
physical musical feel, or measured end-to-end latency**. Recordings complement rather than replace committed synthetic
fixtures/frozen-settings regression floors; `python -m tools.visualizer_replay` and `tests/test_visualizer_replay.py`
run that **different synthetic suite**, not the operator's recordings. Do not automatically recalibrate a golden from
local music, nor force Spectrum shaping into modes that lack the Spectrum shaper.

`test_bubble_render_judder.py` protects the accepted release-envelope negative control and exact authored small-radius
snapshot targets. `test_bubble_fidelity_report.py` protects identity-preserving observation, truthful frame indices,
delay/pixel-bound/representation/simulation-change detection and unchanged production logical/Quick output while
observing. The replay report uses supplied projection pixels; first radius movement in a moving musical window is not
causal latency.

Bubble shape invariance (R-170): `test_bubble_shape_invariance.py` runs the real simulation and Quick layout on tall,
wide, square, tiny and TV-card extents and requires canonical-card stream speed, |velocity|, radius and density per
area (sampling-noise tolerance), with a negative control that restores the retired content-fraction motion and must
fail by more than 50%; it also pins the canonical-extent renderer projection to the pre-R-170 arithmetic exactly.
`test_bubble_viewport_reflow.py` and `test_visualizer_viewport_scaling_contracts.py` pin the per-bubble laws
(impulse, swirl, trail, collision, overlap, entry depth, margins) in canonical-unit pixels at 1e-9, area-only
population and the capacity zoom. Measure on recorded music with
`python -m tools.visualizer_replay.bubble_shape_invariance --report <path>`.

Bubble's own generator (native core P2b slice 5.6): `test_bubble_own_generator.py` — the simulation never draws from
the process RNG (its state is unchanged across a spawning, drifting run), its own seed alone decides the frames
(unseeded simulations differ even with the process RNG seeded alike), `VisualizerRuntimeController.seed_mode_generators`
seeds Bubble runtimes built before and after it, and the owner, host binding and worker link never seed. Bubble tests
seed the simulation (`BubbleSimulation(seed=N)`, `sim.seed_generator(N)`, `BubbleFrameRuntime(seed=N)`), never
`random.seed`: a process seed no longer reaches Bubble (only the historical 510520e anchor, old code, still uses it).

Voxel Sphere is a standard selectable Visualizer while retaining lazy mode-owned behavior on the shared low-level
Scene3D substrate. Its behavioural/state contract remains private and golden-protected; standard product admission does
not make its reaction/material schema a shared family. `Docs/Reference/Sphere_Visualizer.md` owns the current contract;
current Voxel Sphere tests supersede the retired smooth/material Sphere family.

User-authored Visualizer preset counts/numbers may be arbitrary or sparse. Runtime compacts selectable positions without
renaming/deleting authored files or treating shipped manifests as catalogue authority.

3D Visualizers (Extruded Spectrum, Neon Lake) and the shared 3D Detail tiers:

- `tests/test_heightfield.py`, `tests/test_scene3d_heightfield.py`, `tests/test_heightfield_brush.py`,
  `tests/test_neon_lake_settings.py` — strict authored terrain, exact-zero water, CPU/GL sampling, upload-on-change and
  state restoration, the brush's path-not-speed strokes and profile, Smooth rounding a cliff without raising or lowering
  the land and keeping water and land, lazy spec bodies, migration and pose/art separation (the Studio brush's
  stroke-batched save, Undo and reload: `tests/test_visualizer_studio_parity.py`); the brush box folding into a button
  and opening again through real clicks: `tests/test_studio_brush_panel.py`);
- `tests/test_studio_gradient_drag.py` — a Studio gradient node follows the pointer both ways through real drags on
  the strip and keeps its place on release (the node delegates survive the drag; the original QML fails both ways).
- `tests/test_r38_capture_native.py` — also Ctrl+\\ (18 Dec): the saver's input asks for the whole screen with Ctrl
  and for the hovered widget without, one edge each; the whole screen is saved uncropped and one at a time; Settings
  gets the shortcut only where capture is allowed, holding its dialog weakly; a failed grab releases the lock; Ctrl+Alt
  (AltGr) stays the widget capture; `tests/test_studio_screen_capture.py` drives Ctrl+\\ through the Studio's shell.
- `tests/test_framed_scene_input.py`, `tests/test_neon_lake_renderer.py`, `tests/test_neon_lake_reaction.py` — actual
  native WASD/Alt input, five-key settlement/reload with fixed card/viewport, production QSG rounded stencil plus
  inherited scissor, warm resource reuse and two independent contexts, GPU quiet/onset/sustained classification and
  distinct bounded water/land. Wire-style cases exercise actual displaced GL points, lazy point resources, shared
  surface depth, reflection ordering, round-marker pixels and inherited state restoration; float attachment probes
  expose unbounded coverage before an 8-bit target could hide it. These establish source contracts; the mock's artistic
  values and physical musical feel are separate acceptance.
- `tests/test_neon_terrain_reaction.py` — Terrain Reaction: lane energies cover the spectrum in frequency order at any
  band count; drives start at rest, stay bounded and ignore capture partitioning; a sustained wall of bass settles to
  its capped share and a rising lane over it takes the lead; rise/settle/repeat/pause; the phase wanders only while the
  music drives it (faster with Motion Speed, held in silence); resets on generation/source/clock/retirement; disabled
  reads no spectrum and resumes from rest; typed frames bound and detach the drives; the shaper is admitted part by part
  and baked into elevation tables (lanes shoreline to summit, weight = curve x lane strength, bias = curve); the capture
  feeds the analysis spectrum and asks for no music when the land cannot move. `tests/test_neon_lake_reaction.py` GL
  probe: the reaction reshapes dry land both up and down while water, its membership and the shoreline stay exact, and
  dry land stays within the floor share and the bounded lift.
- `tests/test_scene3d_sky.py` — the shared sky library's noise and octave sums equal their CPU mirrors on the GPU
  (negative cells included, a drifted mirror caught); clouds follow coverage and opacity, stay premultiplied and off the
  ground, drift moves them and the light side shades them; the nebula comes in regions with empty sky between them
  (nothing outside its region), shows both rim and core colours, is linear in intensity, changes with scale and
  filaments, streams with its drift and stands without it; noise that runs is the still noise further on, flows as
  finely after months as at the start and comes round to the bit; the nebula also keeps a mirror's gas smooth and in the
  same places, gathers around its focus, and its dust absorbs and only ever dims.
  `tests/test_neon_glow_and_sky_composition.py` and `tests/test_neon_skyline_occlusion_and_starscape.py` hold the beat
  stars' swell-in (zero at the onset, rising to a peak, then fading); `tests/test_neon_lake_renderer.py` keeps a star
  behind the solid Moon from showing any of its burst.
- `tests/test_scene3d_target.py` (light shafts) holds the shafts composite to one transform of the overlay composite
  that adds rays only where the scene drew, and its program list to a superset of the shafts-off list (frames without
  a light warmed too).
- `tests/test_neon_growth_sites.py` — where Neon Lake's Growth stands: on test-owned hills the raised tip is the hill's
  own summit (with the unsettled lattice as control), a spire stands on its hill's summit or clear of it at every
  spacing, no two sites share a summit, level land keeps the lattice, a long steep slope carries none; the record's
  `growth_ground` follows the land and Growth's settings alone; the native core dispatches the two entries once a change
  and never for the music.
- `tests/test_neon_land_switch.py` — a change of land as playback makes it (a Vulkan child process, whose upload job
  lands records later) is drawn as if the new land had been the first (R-302).
- `tests/test_camera_flight_crosses_to_worker.py` — every framed mode's held-key flight crosses to the engine worker as
  plain data and flies the same course there, floor included (R-303).
- `tests/test_neon_shore.py` — Neon Lake's shoreline (R-298): a coast painted as a staircase becomes a straight line,
  the distance is signed and in cells, small islands, narrow inlets and water over shallow land stay, water and land
  meet on it without a step at rest or under a wave, and the native core traces it once a land and never for the music.
- `tests/test_surface_field.py` — the struck water's reference (N6.1): the same steps however frames split them, a gap
  is left out, water settles, nothing crosses land, a beat's strike is put in once, the count of steps goes round after
  194 days and nothing notices, and the numbers the shader is built with. The shader itself is held to it cell for cell
  on both APIs by `native/core/python/surface_field_check.py`.
- `tests/test_neon_sky_map.py` — the sky Neon Lake mirrors: the native core draws its map once and again only for
  another sky, the record's `sky_map` follows what the map shows alone and moves in small steps with a drift, a
  direction is read where it was drawn and the map's edge folds onto itself; and the skyline's look ahead keeps to each
  point's column of the screen (R-297).
- `tests/test_neon_vertex_trace.py` — Vertex Trace: its controls, which hits launch a front and how one runs and leaves,
  a pace the voice sets (a crawl on a soft voice, fast on a loud one, the drive never pinned, silence driving nothing),
  launches spaced by how far the newest front has run, depth by the hit, no starvation over a long loud stretch, off
  collecting nothing, the sky drifting at most 30 % faster with the music and never slower, the curving ground's
  horizon, the lake's middle, and native pixels: each Trace Start runs the way it says, deeper with the front and the
  amount, nothing at 0.

- `tests/test_vocal_tracking.py` — the vocal-tracking tool's own measures: the PCM vocal band hears the voice's
  range and not the bass or the air, and the front speed matches each front to itself across a launch and a leaving.
- `tests/test_neon_spire_glow.py` — Spire Glow: its controls beside Growth, the hit's ramp and release, the shaders'
  amount only while there is something to light, and the native pixels' chosen colour on a hit.
- `tests/test_neon_celestial.py` holds beat stars to the Stars colour at Star Glow Colour alpha 0, to that colour at
  alpha 1, linearly between.
- `tests/test_neon_celestial.py`, `tests/test_heightfield_volume.py` — actual GL
  Sun/Moon colour/phase, logical-clock orbit, bounded premultiplied scattering, controlled world-height falloff and land
  occlusion; all seven surface styles and authored material colours, no warm static allocation, and actual QSG glass/ray
  clipping. Pixel regressions protect foreground partial-alpha/AA body blending and rear-body transmission through
  transparent water/glass, plus buried-body rejection in visible and reflected paths. Frozen test-owned inputs protect
  contracts; authored preset numbers remain editable. Smooth glass uses the exact displaced surface for vertex normals;
  moving highlight fidelity remains visual acceptance. Active configuration caching and inactive-mode EDT dormancy are
  covered at the real presentation/default-install owner by `tests/test_neon_lake_settings.py`.

- `tests/test_qtquick_extruded_spectrum.py`, `tests/test_qtquick_shockwave_grid.py` — renders through the production
  host on an offscreen context: projections against their GPU mirrors, Smooth Edges, polished Mirror Faces reflecting
  the displayed wallpaper (uploaded once per photograph) with the old procedural brushed/hash grain barred from
  returning, translucent painter's order, onset events taken once by serial, reactivity (quiet gating, big vs. medium
  hits, echo, idle swell), glow that only adds light;
- `tests/test_visualizer_prepared_reveal.py` — first use prepares on hidden frames, the reveal waits (with a deadline
  counted from the last completed preparation unit); R-180: the render host counts each unit and first draw per
  activation, and a slow-but-alive target extends the 6 s activation deadline (bounded, never for an uncommitted
  worker target) instead of reloading the displays (negative control: the same live target is failed); ABI 59: a unit
  priming on the native job thread (seconds, no unit completing) holds the reveal and keeps the deadline alive while
  it runs, within the same bound;
- `tests/test_native_warm_units.py` — step 6 (ABI 53, 59), the C++ read as text with a negative control per rule: a
  build queues its pipelines as warm units, a record never draws with one left, a warming record's ask, the step's
  budget and latched failure, the drawn edge, the content status's 24 values in order; ABI 59: a unit still priming
  on the job thread holds the step (no record counted, no frame asked), a build's primes go with it, and the waited
  unit's wake is never lost;
- `tests/test_product_imports_no_pyopengl.py` — no product module imports PyOpenGL or a tool (`tools/gl_reference` holds
  the old Python OpenGL stage), at the top, in a function or by name; it reads the source and imports nothing;
- `tests/test_visualizer_view_orbit.py`, `tests/test_visualizer_direct_gestures.py` — W/A/S/D and Alt + left orbit;
  Alt + right move and Alt + wheel resize outside Edit through Edit's own session, one commit at the gesture's end;
- `tests/test_visualizer_geometry_profiles.py`, `tests/test_visualizer_custom_geometry_profiles.py` — independent
  descriptor geometry-kind/layout-profile metadata, N-profile CUSTOM persistence, one-way legacy claim, hidden 2D↔3D and
  3D↔3D hot-swap, profile-local Save/Cancel plus Arrange/slot/transfer, and proof that turn/tilt/camera state is not
  layout geometry;
- `tests/test_visualizer_content_scale_floor.py` — R-181: three real Runtime Edit sessions (a 2D card mode and a framed
  3D one, from the registry) and four Settings Arrange sessions each shrink the card as far as allowed, then a side drag
  grows it; the content scale (pixels per world unit) stays at the absolute minimum (before the fix: 1.0 -> 0.4 -> 0.16
  -> the pixel floor). The load repair (`SettingsManager.validate_and_repair`, Standard and Dashboard) lifts every
  stored planar/legacy-`default` card entry below it in the live CUSTOM map and in layout slots, keeping the card and
  the world's aspect; legal, freeform, retired-profile and unjudgeable entries stay bit-identical and a second load
  repairs nothing. Values derive from the canonical minimum and world;
- `tests/test_visualizer_edit_native_input.py`, `tests/test_visualizer_edit_footprint.py`,
  `tests/test_visualizer_edit_content_envelope.py`, `tests/test_visualizer_edit_orbit_publication.py`,
  `tests/test_qtquick_visualizer_render_bridge.py` — native QQuickWindow/QML wheel/move/orbit delivery, actual GPU
  footprint, projected eight-vertex 3D cage + north marker, stable gesture targets, bounded existing-wake framing with
  closed/deselected dormancy, and explicit profile-switch/Edit-Save snapshot discard/rebase without false geometry
  mismatch counts. Test stages lie inside their bound native window; hidden window pixels or supplied event coordinates
  alone cannot certify physical feel;
- `tests/test_scene3d_quality_settings.py` — the 3D Quality tab, the tier resolver (General / family / entry, Auto by
  GPU), the `transitions.detail_3d` bridge, each tier's levers in the renderers;
- `tests/test_visualizer_profile_lender_presets.py`, `tests/test_3d_curated_preset_ownership.py` — descriptor-declared
  borrowing, one-time ownership promotion and complete preset isolation through persisted startup and production
  callers;
- `tests/test_sphere_authoring_contract.py`, `tests/test_sphere_analysis_consumers.py` — consumed technical ownership,
  RAW startup/Custom/SST promotion and real PCM analysis;
- `tests/test_gl_error_policy.py` — the application's entries load no PyOpenGL; an offscreen read reports a GL error
  once.

**Waveform reaction gates** (`core/waveform_ribbon_dynamics.py`; contract in
`Docs/Reference/Waveform_Ribbon_Migration_Plan.md` → Current reaction model). All use test-owned controls and assert
structure, never authored values:

- `tests/test_waveform_energy_pulse.py`, `tests/test_waveform_reaction_modes.py` — the travelling pulse, every Reaction
  Mode and the flow rule (no curvature reversal, no inward bend, along-curve surge only);
- `tests/test_waveform_pulse_coupling.py` — saturation, swell-carried particles within Spark Count headroom, restrained
  strands;
- `tests/test_waveform_axial_projection.py` — the axial projection (18 Dec): on the authored camera at the live card's
  aspect, plain and turned, the reference line, height and depth project as the true perspective does; a frontal camera
  draws every cross-section where its reference point projects; a twisted edge the true perspective folds at the frame's
  sides (its negative control) stays unfolded; the reflection pass draws a point where the main pass draws its mirror
  image (a reference on the axis itself fails it); the packet-rebased frame draws as the world frame; the renderer's
  culled span holds every point drawn in the frame (the true frustum's misses them on a turned camera).
- `tests/test_native_waveform_route.py` — Waveform's native route: one program holds every stage with nothing
  unread; the pre-pass reads the reflection with its own mips; a frame publishes only for its drawn card's view
  and an unready ribbon is held; the scene composites in the core's rows; the glass sits under the ribbons and
  its glow over them; the sky follows the floor in the same run at the far plane under `less_equal`, its
  emission unwritten and its mirror untouched (Performance 8.V: early depth keeps it off the floor); a
  stage off draws nothing through its counts; the floor maps are prepared once on the pool, reused, released
  with their last consumer and never kept for a dropped request; shader packs are read from disk once.
- `tests/test_native_vrs_floor.py` — Waveform's floor VRS (Performance 8.V): a pass declares a shading rate only
  when it asks for one; only the floor asks, at `WAVEFORM_FLOOR_SHADING_RATE`, and only while the frame's resolved
  `scene3d_vrs` is on (off, the program differs by that key alone); the variant carries the toggle; the core admits
  Python's rates, flags both pass builders and returns to 1x1 after the pass. The device's half is the A/B on a built
  module.
- `tests/test_scene3d_quality_features.py` — the 3D quality features: every mode's membership has its canonical
  `scene3d.<mode>_<feature>` value and nothing else does; VRS Auto is On at every tier, a choice wins, a malformed value
  means Auto and a non-member never has it; the activation hands the mode its resolved `scene3d_vrs`; on the real
  Settings dialog a feature switch shows its own value and never changes or relabels the tier (no Custom text anywhere),
  an old store's `Custom` and `Auto` read back unchanged (also after the dialog closes), a mode section reuses its card
  through reselection with one handler call per change, and a deleted card leaves nothing connected.
- `tests/test_settings_one_declaration.py` — every stored key has exactly one declaration
  (Settings architecture, rule 6), from the canonical defaults only: each Visualizer key by one spec
  control, model own rule or stamp, or shared field, in its own slice; each Custom row key one of its model's own rules;
  each technical and shared bar member stored as its canonical default's type; each `scene3d` key one tier or one
  admitted feature key.
- `tests/test_scene3d_quality_widgets.py` — the shared painted controls of the 3D Quality cards: the switch and the
  segmented choice report only the user's change (never a reload), a disabled option is skipped with its reason, the
  recommended marker, the row's own tooltip where an option has none, and weights taken from the theme typography owner.
- `tests/test_waveform_no_twitch.py` — velocity-continuous body motion on strong beats with the production constants;
- `tests/test_waveform_trough_clearance.py` — the floor is never hit and the floor rule only lifts a ribbon as a whole;
- `tests/test_waveform_dynamic_zoom.py` — Auto-Zoom: the Choice admits the former toggle, Follow Loudness's
  excursion scales with Zoom Amount, Follow Pulse reframes toward the lit pulse (mirrored with Left To Right), the
  renderer draws the dynamics' own truck on a turned camera, the drawn truck keeps the content's volume inside the
  authored frame at every turn and tilt, checked at the shown solid's own vertices (negative controls: a truck past
  its bound, the axis-only bound), the content volume follows every reach term from its one owner (negative control:
  a soft bound the dynamics grew alone), the eye never enters the volume (an eye inside gets no room), Group Wave's
  meaningful section leaves the window's middle and is followed on a turned camera while Whole Swell holds the
  centre, both hold while the camera is operated (turning it mid-hold never steps the truck), switching options
  never jumps and leaving the Waveform resets both;
- `tests/test_waveform_ribbon_dynamics.py`, `tests/test_waveform_ribbon_ranges.py`.
- `tests/test_waveform_cloth_mirror.py` — Waveform's Reflection Style: each style draws only what it shows (columns, the
  ribbons' picture, or pools over columns) and nothing on a floor that reflects nothing; at true pixels a picture, not a
  glow (cloth darker than the floor darkens it), on the floor alone; Reflection Spread softens Soft Mirror and Light
  Pools, never Mirror; under a picture alone no reflected light is worked out, and any light of its own brings it back.
- `tests/test_waveform_beads.py` — the Bead: it sits on the cloth drawn with it, also past the ribbon's own history;
  its pace, echoes, paths and breathing; Bead Direction's four ways, a Centre In pair meeting in the middle at one pace;
  nothing pops. Slow (about four minutes alone): run it in parts.
- `tests/test_waveform_cloth.py` — cloth and its folds: curves stay curves, folds stay on the cloth, an even ribbon is
  left alone.
- `tests/test_waveform_key_light.py` — the key light's shadow: only a light that is on and stops something casts, what
  lands its shadow in the frame is inside the light's view, the view moves by whole blocks while the camera orbits, and
  Travel Direction mirrors the ribbons and not the light.
- `tests/test_native_core_process_gpu.py` — the core over a process's whole life, each case in a process of its own: it
  ends at once with a hidden host, a hosted window or NGX's first question open, and NGX is asked once, before the first
  window.
- `tests/test_native_core_shadow_maps.py` — the shadow maps (N4.h): what a depth target, comparing sampler and depth
  bias may declare, the light's view (on a floor too) and the built core's comparisons; the pictures are
  `shadow_map_check.py`'s.

These establish mechanisms only; musical feel and visual acceptance stay in `Docs/Tasks/Waveform.md` 7.1.

**Theme Studio** (`ui/studio/appearance/`; [contract](Architecture/Settings_Theme_Architecture.md#theme-studio)). No
window shows.

- `tests/test_theme_studio_protocol.py` — what the two processes say to each other: requests, pictures and words survive
  the trip and anything else is refused; and the draft: it holds every role a theme can hold, tells an explicit zero
  from an inherited value, goes back unchanged and refuses what a theme file refuses;
- `tests/test_theme_studio_lifecycle.py` — opening from the real Themes page and coming back to it: Settings away only
  after the reveal, the same page, scroll and focus, failure before the first frame, a second press, quit;
- `tests/test_theme_studio_preview.py` — the real preview process (it takes no program's name, and the Studio's process
  knows how long it lives): pages fill the stage and come to rest, a theme edit reaches the pixels (with a control), the
  newest request wins, the other view is ready ahead, a view looks the same whichever was opened first, a map names the
  part that paints a pixel, a part is found on the page that shows it, a request in the middle of a search comes first,
  a death is said once, nothing is left after close, quit or a killed Studio;
- `tests/test_theme_studio_editing.py` — the draft's parts and where a value comes from, one gesture as one step, whole
  colour sets, the user's own overrides told and never taken; the side panel with real mouse events;
- `tests/test_theme_studio_saving.py` — Save, Close, Export and Import from the real Themes page, questions and file
  dialogs answered by the test: what each kind of theme becomes, Undo and Redo in Settings, a restart, the other
  product's choice, failed writes, a quit with edits, files that are no theme;
- `tests/test_theme_studio_locate.py` — finding parts on the stage: what the searches conclude from small drawn
  pictures, how a find is lit, and what the Studio asks and keeps;
- `tests/test_theme_studio_coverage.py`, `tests/test_theme_studio_card_coverage.py` — every part the Studio lists is on
  a page of the stage in the state it is of, what is not listed changes no page, and a Settings page is as it was after
  its controls were shown in use;
- `tests/test_theme_studio_parity.py` — a stage edited into a theme is the one a start with that theme draws, on every
  page, light and dark, at two scales; a half that is held back is seen; and Settings is the window the product builds;
- `tests/test_theme_studio_material.py` — the picture of Windows' blur behind the Settings window;
- `tests/test_border_choice_input_compat.py` — older on/off border choices read as today's three states.

**Visualizer Studio** (`ui/studio/`; contract in `Docs/Reference/Visualizer_Studio.md`). Nothing shows a window: the
shell renders through `HiddenStudioSurface` and Settings dialogs are never shown.

- `tests/test_waveform_studio_session.py` — hydrate/preview/commit/undo/redo/dirty against test-owned stores;
- `tests/test_waveform_studio_evaluator.py` — same inputs and times give byte-identical packets to the production path;
- `tests/test_waveform_studio_lifecycle.py` — Studio ↔ Settings on a real VisualizersTab: conceal after first frame,
  canonical save, reveal of the same window on every exit path;
- `tests/test_studio_pages.py` — every registered Studio's page table: it names real controls only, every row has a
  panel, no group is one long list, an unnamed control still appears after its bucket, a key in two places is refused,
  and a group whose rows are all hidden says what it waits for;
- `tests/test_studio_spec_translator.py` — the one spec-to-Studio translator (`ui/studio/schema.spec_properties`):
  every registered Studio's spec-control rows follow its rules (tooltip, decimals, choice values, Opacity rows; no
  available control missing), and on synthetic specs an ownerless control or an unbuilt type raises, an unmapped
  bucket lands in the fallback workspace, a bucketless control follows its Custom row, labels fall back to the
  checkbox words then the key in Title Case, overrides and conditions reach the row;
- `tests/test_visualizer_studio_parity.py` — every mode's Studio has parity+ with the Settings body it replaced
  (membership from the mode registry, controls from the canonical registries): spec entries, Custom-row keys,
  technical controls and the shared families, with their ranges, choices and conditions; preset-row actions; plain
  and Custom-row edits saved and reloaded through a never-shown `VisualizersTab`; conditional rows live; each body only
  the preset row and launcher; the terrain brush (pick through the production camera, one coalesced stroke saved
  once, reload, exact Undo, sky / cancelled strokes save nothing); Bar Count named by `draws_bars`; negative controls
  per category;
- `tests/test_studio_audio_analysis_response.py` — the Spline Curve, Oscilloscope, Neon Lake (onset waves), Bubble,
  Extruded Bubble and Voxel Sphere Studios react to Sensitivity, the fixed floor and Input Gain as the live engine does:
  their clip workers' frames move on `ProductionLaneEngine` and stay bit-identical on the old recorded lanes (negative
  control), the engine-answer workers equal the production replay on re-analysed lanes, and a bridge edit re-analyses
  the selected clip and moves the frame on screen (without re-analysis it does not);
- `tests/test_waveform_analysis_ownership.py` — Waveform owns no sensitivity or floor setting (retired 8 Nov): on
  re-analysed PCM the shared worker's sensitivity and floor leave its frame bit-identical while the post-floor lanes
  move (control) and Input Gain moves the frame (control); no owner offers, stores or authors them, and saved profiles
  and imported presets drop them while keeping Input Gain;
- `tests/test_waveform_studio_framing.py` — the Studio opens on the live card's world (Fill), measured as production
  measures it;
- `tests/test_waveform_studio_editors.py`, `tests/test_waveform_studio_theme.py` — direct editors, handles (one held by
  real mouse events follows to the end of its drag), tiles, cards; the response editor paints over its frame (its rows
  read clearly; the frame forced over it washes them out) and scrolls to every row when its panel is short (held to the
  panel's height they fall out of reach); theme-derived chrome contrast in every shipped theme, the instrument wells'
  inks readable on their well in every theme with dark themes unchanged and the shell bound to the well roles (control:
  the former viewport-tone pairing is illegible on every light theme);
- `tests/test_waveform_studio_replay_budget.py` — Waveform's exact replay on the shared `ExactReplay`: under the
  budget a commit shows the live-applied frame, steps at most one tick per evaluation while that frame stays, and
  lands byte-identical to a fresh replay; a gesture release keeps the last live frame until then; undo and seeks back
  resume from checkpoints; the Studio sets the budget and keeps requesting frames (control: no budget replays in one
  evaluation);
- `tests/test_waveform_studio_second_mode.py` — the framework driven by a tiny test-only mode (reuse contract);
- one adapter test per registered Studio mode (for example `tests/test_extruded_bubble_studio.py`): registry
  coverage, production-parity preview, handles and Settings round trip;
- `tests/test_spectrum_studio.py` — Spectrum and Rainbow Ghost on recorded engine answers: full logical frames
  byte-identical to the production replay at every tick (synthetic audio and a shipped clip, both variants), the
  engine-owned / Spectrum-owned split proven both ways on the production replay, engine edits re-running the worker
  (in process, out of process and through `main.py --studio-clip-worker`), identical production-renderer pixels,
  Rainbow Ghost recolouring only ghost pixels, families and Custom rows saved through Settings, every exit restoring it,
  analysis failures shown with Retry, Save Preset As writing a valid curated preset.
- `tests/test_extruded_spectrum_studio.py` — Extruded Spectrum (Rainbow Ghost included) on the shared recorded
  engine answers: full logical frames byte-identical to the production replay at every tick (synthetic audio and a
  shipped clip, canonical and a turned / Bar Colours / no-overflow variant; Mirror Faces reflecting the environment
  photograph), the derived split proven both ways, the worker in and out of process and through `main.py
  --studio-clip-worker`, identical production-renderer pixels, Rainbow Ghost recolouring only ghost pixels, registry
  coverage (Settings-unavailable controls excluded by their flag), the free orbit as a preview view, Settings round
  trip and every exit restoring it, theme; framework pieces it relies on: overflow clipped to the viewport slot and the
  presentation pixel ratio from the item mapping, each with a negative control.
- `tests/test_devcurve_studio.py` — Spline Curve (`devcurve`) on the shared recorded engine answers with its own logical
  hook: full logical frames byte-identical to the production replay at every tick (synthetic audio and a shipped clip,
  canonical and a reordered / one-layer-off / reshaped variant; zero unrecorded engine reads), the split proven both
  ways, registry coverage (spec controls, every Custom layer key, every node slot, technical, rainbow), layer values and
  stack re-ranking equal to Settings' own layer binding on the real tab, node limits, traces measured read-only and
  showing a hit in the accents while the body holds, the worker out of process, identical production-renderer pixels,
  theme, the preset row, Settings round trip and every exit restoring it, and Save To <Preset> on a tmp copy of a
  curated Spline Curve preset through the real SettingsDialog.
- `tests/test_kept_street.py` and `tests/test_concrete_rain_mode.py` — Concrete Rain: how far its street is asked for
  (one step a record, still once whole, over again for another view or build), its weather and drizzle, that no lamp
  ever gives less while music plays and sparks at most three times a second, that every kick heard at the engine's
  pace lands and goes down the road, the road as a record of what was heard, the record against the program's own
  members, what each setting moves, the Studio's rows and traces, Vulkan only, a still that waits for a whole street,
  and real frames: music darkens no part of the street and the road's waves end at the stone.
- `tests/test_oscilloscope_studio.py` — Oscilloscope on the shared recorded engine answers with arrays recorded by
  identity: full logical frames byte-identical to the production replay at every tick (synthetic audio and a shipped
  clip, canonical and a Phase / full afterglow / full reactions variant; zero unrecorded reads), with afterglow
  traces, flare and drive driven by the fixture; the array pool (identity numbering, exact bytes, one served object,
  refused without a pool), the served history keeping the engine's identity pattern across ticks and rewinds, the
  worker's binary sidecar and the out-of-process job; the split proven both ways (arrays included), mode-owned edits
  replaying exactly and under the frame budget, engine edits re-running the worker, a perturbed-answer negative
  control; registry coverage with a negative control and registry instruments / conditions; the Level / Afterglow /
  Ghosts / Flare / Drive / Tone instruments and the loudness overview; dormancy; on a real VisualizersTab the preset
  row, Settings round trip and every exit restoring it, identical production-renderer pixels, theme; on the real
  SettingsDialog, Save To <Preset> into a tmp copy of a curated Oscilloscope preset.
- `tests/test_studio_body_drag.py` — Neon Lake's Sun / Moon dragged on the preview: it lands under the pointer at any
  view and orbit, stays inside its sliders, a drag out and back leaves Position and Size as they were, and a real mouse
  drag is one undoable edit that Esc takes back;
- `tests/test_studio_population_drift.py` — Extruded Bubble's microbubble, snow and particle drift reach a preview's
  picture, each preview its own stream, a replay from fresh, no arena left behind (R-301);
- `tests/test_neon_lake_studio.py` — Neon Lake (`shockwave_grid`) on the shared recorded engine answers: full
  logical frames byte-identical to the production replay at every tick (synthetic audio and a shipped clip, canonical
  and a Terrain Reaction / Starscape Beat / Glass + Vertices / turned variant), with the fixtures driving waves from
  onsets and the land from the analysis spectrum; the derived split proven both ways (Terrain Reaction's reads
  recorded while it is off, with a negative control), mode-owned edits replaying exactly and under the frame budget,
  engine edits re-running the worker (in and out of process); registry coverage (every control, Custom row and
  vector element; the terrain record through its whole-record actions) with negative controls, shaper and terrain
  structural edits, no wallpaper backdrop, dormancy of the registry lookup; on a real VisualizersTab the preset
  row's Open Studio, Custom rows and families saved through Settings' own editors, every exit restoring it, the
  framed camera's navigation saved only under the camera policy, identical production-renderer pixels, theme; on the
  real SettingsDialog, Save To <Preset> into a tmp copy of a curated Neon Lake preset.
- `tests/test_spectrum_studio_shape_editor.py` — the Spectrum shape's structural edits (add / remove node within the
  limits, lane swap) as single undoable, admitted edits; the shape instrument's canvas follows them.
- `tests/test_studio_shape_instrument.py` — the shared shape instrument, for every instrument of every registered Studio
  (Spectrum, Extruded Spectrum, Neon Lake's Frequency Response shape and terrain shaper) through the real controller,
  bridge and adapter: the canvas is given the production curve and the engine's own bar shaping (`fft_to_bars` proven to
  take its shape from the shared helper), the shaper's baked tables; a drag previews once per frame and commits once on
  release (undo / redo), a dragged node passes its neighbour, click adds within the limit, removal stops at the minimum,
  lanes pass each other with the lane set kept, the pinned lane, each layout's own lanes, exact entry and keyboard
  steps; real mouse events on the hidden shell (drag with a wobble, click to add, right-click to remove; each geometry
  read waits with `settle_geometry` in `tools/studio_shape_capture.py`, pumping until the node and lane-marker positions
  are equal on two consecutive pumps, never a wall-time pump; a 30 s deadline fails loudly naming what never settled),
  the fades (layout change, node added / removed) and the canvas repainting in a changed theme ink. Negative controls
  throughout.
- `tests/test_spectrum_studio_replay_budget.py` — exact replays rewind (pristine / checkpoints) instead of
  re-configuring, equal production for every Spectrum-owned key, and spread over frames under the Studio's budget.
- `tests/test_spectrum_studio_drag_model.py` — a drag of every Spectrum-owned slider builds the production settings
  model only on its first changed frames, applies kwargs equal to a full production build on every frame, and the
  release replays exactly (controls: without the learned pass-through every frame builds; a key whose build changes
  more than itself is never patched).
- `tests/test_studio_scene_theme_independence.py` — every registered Studio's scene pixels are the same under the
  darkest and the lightest shipped Settings theme, within the multisample noise (control: without the viewport's
  scene backing the theme leaks into Bubble's and Spectrum's scenes).
- `tests/test_window_edge_see_through_corners.py` — the window edge both windows share: where the system rounds the
  window, the border fills to its curve with a concentric inner edge and a borderless window is left as its content;
  where it does not, everything outside the painted border is see-through.
- `tests/test_studio_chrome.py` — the Studio wears Settings' chrome through Settings' owners: frameless window, the
  shell's title bar and the forged edge painted by Settings' own painter; Normal / Acrylic / Glass follow the active
  theme through the shared backdrop mapping (Settings uses it too); card borders stroke one continuous path (control:
  the same outline in pieces seams); the scene is clipped to the viewport frame's rounded corners, read back from a
  hidden magenta render (control: a slot at the frame's square corner bleeds) and keeps its place and size; chrome
  paints once and idles (no repaint, no frame request, no evaluation).
- `tests/test_studio_drag_coalescing.py` — real mouse drags on the hidden shell: many moves between two frames apply
  one preview (latest wins) for every drag slot (value, colour, gradient); only the dragged key re-shows during the
  gesture; release commits once with one undo entry; Escape restores and drops the held value; keyboard steps commit
  per step; an engine-owned key analyses once, on release. Each with a negative control on the per-move path.
- `tests/test_studio_drag_io_churn.py` — every registered Studio from a real Settings body on a temporary profile:
  every drag-capable schema property, the camera (orbit, pan, zoom, dolly), the transport scrub and the terrain brush
  write nothing while they move (store revision, `SettingsManager` writes/saves/flushes, files written or replaced,
  INFO+ log lines per move, engine analyses) and commit at most once on release through the tab's one save; an orbit
  drag rebuilds the inspector once per frame. Negative controls: a save, a file and a log line per move; a rebuild per
  orbit move.
- `tests/test_neon_lake_basin_mesh_bytes.py` — R-281: the basin mesh's float64 vertices and float32 upload bytes
  keep the digests the per-element Python build made, for eleven test-owned lattices (plain, band, painted corners,
  an L, scattered tiles at 60x40 and 180x120), and the marks stay every lattice point row after row.
- `tests/test_shader_lists.py` — the lists of what the app asks a driver for (`core/shader_preparation`), without
  graphics: read, joined and written, by two programs at once too; damaged, half-written and outdated ones; one that
  cannot be read or that a newer app wrote stays as it is; what is ready under which head; when a mark is wrong and who
  may say so (not the second program of a name, not an app on two cards); the order; what a run's quiet moments write;
  the index against the packs and the core's own names. The labels are in `tests/test_native_visualizer_route.py`,
  `tests/test_native_background_layer.py` and `tests/test_qtquick_visualizer_render_bridge.py`.
- `tests/test_shader_preparer.py` — the process that compiles what is on them: the product's own, in real processes,
  over a core that only takes time (`tests/shader_preparer_child.py`). Killed at random moments it repeats at most the
  compile in flight; one that takes the process with it is left out after two; a passing fault of the driver is held
  against none; one call ends it, in the middle of a compile, before it has an instance, and while another process has
  the lists; nobody who stands at its socket holds an app's start for long; it goes with who started it.
- `tests/test_shaders_ahead.py` — who compiles while Settings is open: the running app in small helpings, the process
  where no instance is, nobody beside a second program of the name; Pause, another order, the closed Settings and the
  app's end each take back what no thread has begun; nothing while a Visualizer of the app, a playing Studio or Theme
  Studio's preview runs, not even a step that was queued before, and after Settings' own event loop as well; the lists
  are read once; the name is one process's at a time; held back from the start, it is only counted what is left.
- `tests/test_settings_preparation.py` — what Settings tells whoever compiles (the open mode and preset, the cycle, what
  is off, the close) and the strip in its title bar: Pause, Go On, the battery, the bar by time, its fades, that it
  moves and covers nothing at the smallest window and that nothing in it moves from state to state; the one setting, on
  its page and off. The battery itself is in `tests/test_display_power.py`, with the mechanism it shares.
- `tests/test_visualizer_preparing_notice.py` — the line and bar on a Visualizer's card: only past a second, only for
  pipelines, until the first drawn frame, gone with a park, the presentation that parks included; its fades, its place
  at every size, and that nothing of it stays.
- `tests/test_process_end.py` — a process that must not unload its libraries ends itself last, with its true exit code
  (0 and 1 too); the app does so with a pipeline in flight; the preparer of its lists is gone before the app takes its
  Vulkan instance, one that was only starting too.
- `tests/test_shader_recipes.py` — the tool that makes the app's own list, without graphics: every pack belongs to one
  part, what is played at which 3D Quality, what a part played again replaces, what makes a list stale (a shared file, a
  part's own, a missing entry, a shader that is gone); its session in the saver; the proof's judgement.
- `tests/test_native_core_pipelines.py` — ABI 92 and 93, GPU-free. Read from the source, so without the module: one file
  makes and creates every pipeline; a mesh pass's is handed to the compile threads; only a driver that was asked can
  have failed; a compile thread looks the device's functions up once, under the lock; a list never reaches a compile
  thread's file (each with a changed copy as its control). On the built module, over Qt's Null backend: each state and
  binding a driver compiles and the render pass, changed alone, have a key of their own, and the recipe comes back from
  the bytes as the same pipeline; recipes from outside go all the way to a pipeline or are skipped with the reason
  (another key, every word damaged, stages, capabilities, entry points and limits that are not the code's); an entry of
  another shape is a TypeError; the preparer is its thread's own;
  the keys are the same in another process and are the BLAKE2b-256 of the bytes; bytes that are cut, longer, of another
  form or none are refused with the reason; a shader's name is its SPIR-V's hash; the core knows each of its own
  shaders; what a device does not give is told; notes come once for each who asked, uses by label whoever made the
  pipeline; what failed or has no recipe is only counted; the creates in flight; the salt changes the code and neither
  the key nor the shader. When a list may compile, and what a stop, a failed compile and a dropped list leave:
  `tests/test_native_core_jobs.py`.
- `tests/test_neon_lake_brush_reach.py` — Neon Lake's brush over the presented frame of every shipped preset: all land
  on the authored grid is paintable; land drawn past the grid (continuation / far hills) is refused today (strict
  xfail on "every visible land point paintable", 1B.5 open).
- `tests/test_studio_background_sources.py` — a landing background load never takes the user's source choice;
  failed analyses are shown with Retry.
- `tests/test_studio_worker_lifetime.py` — Studio clip workers: every worker module exits non-zero within a bound on
  a missing or unreadable clip (control: the bound catches a worker that never ends); a cancel at any point of the
  venv launcher's setup leaves no process (control: without the job tree the launcher's child is orphaned,
  suspended); a parent that dies abruptly takes its worker with it (control: unbound, the worker survives); the
  guard below sees a live worker (control). `tests/conftest.py` fails any module that started a worker and left one
  running (`tests/studio_worker_probe.py` holds the helpers and the stand-in worker / parent).
- `tests/test_studio_exit_every_mode.py` — every registered Studio, after a commit, through the shell's Close button:
  Settings revealed before teardown, forced retire failures, the window never hidden from Python, the `--studio`
  sidecar and main log receiving the lifecycle.
- `tests/test_studio_exit_repaint.py` — a natively concealed and revealed frameless translucent (layered) window is
  exposed and paints again, through every exit path (Close, Esc, window X, `close()`), plain and with the acrylic
  AccentPolicy; negative controls without the re-expose and an opaque control. Mechanism-level on a bare window with
  Settings' window recipe (the real `SettingsDialog` raises visible guided-setup / "No Image Sources" popups when
  shown); every window has an empty region and an `EnumWindows` guard asserts no visible window with pixels.
- `tests/test_studio_exit_single_transition.py` — leaving a Studio is one transition, recorded in order on the real
  SettingsDialog, the real controller and presence and the production `StudioWindowSurface` (its show, the native
  calls and material applications recorded, never made): through Close, Esc, window X and application quit, Settings
  is shown once beneath the Studio window, painted while covered, and comes forward exactly once, after the window is
  gone; no opacity change or material re-applied. Negative control: the former reveal in front is named; a window
  whose retirement fails never leaves Settings behind it.
- `tests/test_studio_fades.py` — the Studio's fades (plan step 7 rung 3). Controller half (stand-in surfaces): Settings
  is concealed and `presented` emitted only when the fade-in ends; a swap keeps the old window until the next one faded
  in; Close, Esc and the window's X fade out while quit and Settings going away cut; a close during the fade-in never
  conceals Settings; a forced reveal cuts in. Window half (native core; the real `StudioWindowSurface.show()` on the
  real SettingsDialog, `test_studio_exit_single_transition.py`'s recorder, the window's show / raise / activation and
  the DWM calls, every root-opacity and window-colour change and the host's retirement recorded, nothing on screen):
  with Fade and Slide off the recorded sequence (Close button and a native close event) equals today's as recorded on
  the code before rung 3, with no opacity, colour or transition call; a native close event (as Alt+F4 delivers it) with
  Fade on is ignored, keeps the platform window, fades and then destroys it; a second close, a quit (`aboutToQuit`) and
  a window loss during the fade-out each end it once and leave no fading surface held; with Fade on the attribute comes
  before the show, the fade-in ends at opacity 1, Settings is concealed after it, the exit stays one clean transition
  with Settings brought forward after the window is destroyed, and the window faded out before its retirement; Slide
  alone sets the attribute without a fade; an application quit cuts.
- `tests/test_settings_window_motion.py` — Settings' fade and slide (plan step 7 rungs 4-5;
  `ui/settings_window_motion.py`), nothing shown, a synthetic screen layout. Mechanics on a never-shown stand-in window
  that reports itself visible: with Fade and Slide off no transition attribute, opacity call or move, and a close goes
  ahead at once; the fade-in starts at opacity 0 after the attribute and only rises to 1; the slide starts wholly past
  its edge, goes past the settled rect and ends exactly on it (Slide alone: no opacity call); a shared edge slides from
  the free one; an enclosed display, a maximized Settings and Linux get no slide while the fade still runs; fade and
  slide run together and `settled` fires once at their end; a press on the native window (client or title area) settles
  the slide before the press is delivered (a filter installed earlier sees the settled position) while the fade-in goes
  on, and the filter leaves with the slide; a move from elsewhere is overridden; the fade-out swallows input at the
  native window (a recorder filter installed first sees nothing until the fade ends), closes once and releases input,
  and the reset returns opacity 1; a close mid-open fades down from where it was and moves nothing more; a cut stops the
  fade-out and its close never runs; a settle ends the open at opacity 1 on the settled rect and leaves a fade-out
  alone; a close mid-slide returns the hidden window to its settled rect and a later show runs the motion again; the
  Studio's conceal settles Settings first. The real SettingsDialog (temporary profile with an image folder): Fade off
  closes at once with no opacity call; an interactive close fades out and finishes once (a second click waits) at
  opacity 1 again; the title bar's close and a native close event (as Alt+F4 delivers it) fade, and a second native
  close waits; a programmatic close never asks for the fade-out, and one during the fade-out ends it, closes once and
  leaves opacity 1 with the motion re-armed; Esc, Return and Enter close interactively; a repeated show never restarts
  the motion; a close mid-slide saves the settled rect, which is also the Studio's anchor while sliding; a maximize
  mid-slide keeps the settled rect for its restore and is never pulled back along the path; the open's no-sources
  decision is scheduled once at the motion's end (at the show without motion). The real screen layout helper names the
  display holding a rect on the primary screen; the slide's mechanics otherwise use the synthetic layout.
- `tests/test_window_motion_slide_path.py` — the slide's pure path and edge choice (`ui/window_motion.py`): from each
  edge the path starts wholly off the display and ends exactly on the settled rect; the overshoot peaks at its size
  along the travel only, in then back with no other wobble; the operator's rig (a monitor to the right) turns Right into
  Left; after the opposite edge the nearer perpendicular one is taken; an enclosed display gives no slide; a neighbour
  beside part of an edge blocks only where the window would pass; a settled rect reaching onto another screen gets no
  slide (alone, it slides); the overshoot never leaves the display; over 400 seeded random layouts no sampled position
  of a chosen path lies on another screen (a choice that ignores neighbours fails it).
- `tests/test_studio_content_ready_reveal.py` — the Studio's content-ready reveal (plan step 7 rung 2) on the real
  controller, presence and Settings link with recording stand-in surfaces (nothing shown, no native core): a window
  awaiting content is revealed, and Settings concealed, only after its preview drew (also when the draw came before the
  first frame), at the bound without a draw, at once for an inspector-only mode or a surface that does not await; the
  `[STUDIO] live` line names why; a mode switch holds the old window (no input) until the next one is revealed, opens
  the next at its place and then retires it; a close or a failure during the switch retires both and reveals
  Settings; a close before the reveal finds Settings never concealed (no native show, no reveal); a reveal that never
  completes (a stalled swap) is forced by the bound, and one whose first frame never comes by the 5 s ceiling; a switch
  during an unrevealed switch keeps the held window, retires only the unrevealed one and builds the latest pick; a
  `rendered` of the old viewport already queued when the switch happens never reveals the next window; a refused
  uncloak retires the Studio and reveals Settings. With the native core (skipped without it): the real
  `StudioWindowSurface.show()` cloaks through `dwm_cloak.set_cloaked` (recorded, the window's own `show` stubbed so
  nothing is shown) without activation, and a refused cloak activates at once; the production window's reveal
  uncloaks only at the second swapped frame after the request, raises and activates it and clears the no-activation
  show; a forced reveal uncloaks with no swap; a refused uncloak emits `failed` and never `revealed`; the held window
  swallows input but not a close; the hidden host with `await_content` conceals Settings only after the native
  preview drew.
  `test_studio_mode_switch_bindings.py` checks the old window stays until the next one's first frame.
- `tests/test_studio_camera_survives_edits.py` — every Studio with a camera, curated and Custom, view included and
  not: after orbit / zoom / dolly / pan, a slider drag and a switch keep every camera axis (the controller's view,
  the evaluated frame's values, the stored orbit); a camera row applies only its own value. Negative control: the
  store's former aim rule resets the camera on a curated preset.
- `tests/test_settings_percent_slider_round_trip.py` — Settings sliders reload stored hundredths exactly (no `int`
  truncation in any Settings tab), through the real widgets and a Studio commit.
- `tests/test_studio_preset_row_and_save_to_preset.py` — on the real SettingsDialog: every registered Studio mode offers
  Open Studio in its preset row on a curated slot and on Custom with no other launcher, and every mode the preset owner
  serves has a Studio (Edit Preset is deleted); the launcher opens the Studio on the slot shown; Save To <Preset> asks
  first (Cancel writes nothing), writes only the edited key into a tmp copy of a real curated preset in the file's own
  shape (LF and CRLF), reloads presets, and a read-only file gives the message and writes nothing (negative control:
  writable prompts); opened on Custom it is not offered; the shared patcher touches nothing else.
- `tests/test_visualizer_held_right_pan.py` — held-right pan of the live Visualizer (plan 1B.13): a click opens the
  menu once, on release, at the release point; a drag pans through the one capture owner with no menu; press on the
  card and release off it; the wallpaper, a mode that cannot pan, Alt-right and Edit keep the menu on press; a second
  right press with the menu open; double-right still enters Edit; focus loss, mode edge, input close and display loss
  release the capture; Dashboard's forced interaction; end to end on the production card, the Studio's pan
  direction and one save on release, and a stale gesture never saving another view.
- Plan 1B.12 (full-display glyphs relative to the Visualizer's display: Up here, up-left / up-right to the
  neighbours) is covered in `tests/test_display_neighbours.py` (the arrangement rule: rows of one to three from each
  display in every key order, vertical stacks, offset and corner-only displays, nearest, ties, mixed-scaling gaps),
  `tests/test_visualizer_expansion_reducer.py`, `..._coordinator.py` (the manager's publication and side press on
  arrangements built from geometry with indices against the arrangement, the expanded moves, the Edit holds, V, a
  display added or removed), `..._qml_native.py`, `tests/test_visualizer_glyph_row.py` and
  `tests/test_visualizer_display_move_retarget.py` (the live owner kept: the small card's arrow and Save both ways, a
  refused move, the expanded moves).
- `tests/test_visualizer_expansion_two_display_edit.py` — Edit edits the display it was entered on with an Expanded
  Visualizer on another display (plan 1B.1): the display manager's real Edit entry, Save, Cancel, Settings and menu
  routes, the real takeover coordinator and Edit owner, a real clock display beside the hidden production scene drawn
  expanded. Entry from the other display (menu and shortcut, view on display 0 or 1) opens its ordinary Edit while
  the view stays expanded without Edit chrome (red on the pre-fix entry); no expansion binds both displays from
  either; Save/Cancel on each; an unsaved Fullscreen draft against a request from the other display and the reverse;
  a shared widget's X keeps the expanded display's copy; the view's holds under the Edit beside it.
- Plan 1B.7b (the overlays' parent geometry through ordinary Edit's handlers):
  `tests/test_visualizer_expansion_fullscreen_edit.py::test_the_overlay_blocks_parent_gestures_are_the_ordinary_edit_handlers`
  — no parallel solver on the overlay editor; Now Playing's corner grows about its top centre (red on the former
  opposite-corner solver), its side handle reflows the text box and leaves the artwork factors (red on the former
  artwork-border rule), Restore Size returns the canonical size and keeps the top left; the frame is what is drawn. The
  parity map and the Volume OSD's corner now expect the ordinary rules.
- Plan 1B.7g (the optional Seek Bar):
  `tests/test_visualizer_expansion_fullscreen_edit.py::test_the_optional_seek_bar_is_the_media_cards_one_with_its_seek_route_and_a_child_part[False/True]`
  (off by default; the shared component under the metadata and above the controls; its look and fill from the model, a
  progress event moves it; double-click ownership; the scene's seek signal; a child part whose move Saves),
  `tests/test_visualizer_expansion_overlays.py::test_the_display_manager_sends_a_seek_to_the_one_media_seek_owner`
  (admission and owner order), the Fullscreen Mode page's checkbox in `tests/test_visualizers_fullscreen_mode_pill.py`.
  Saved-profile load (1B.7f):
  `tests/test_visualizer_expansion_fullscreen_edit.py::test_a_saved_profile_with_the_retired_artwork_factors_loads_to_the_same_geometry`.
- Plan 1D.2 (the Fullscreen Visualizer's display styles): `tests/test_expanded_display_styles.py` (Default bit for
  bit against the pre-1D.2 record, `tests/fixtures/expanded_default_style_geometry.json`, with a 1 px negative
  control; margin and frame only; whole device pixels inside the display at 100/125/150 %; the multi-display layouts,
  the neighbour never reached, the enclosed axis's stretch recorded), `tests/test_expanded_display_style_switch.py`
  (retarget in place with one fade-through, a change while collapsed, the display manager's and the engine's routes),
  `tests/test_expanded_display_style_overlays.py` (glyph inset, safe area, one placement, the overlays' card chrome,
  the neighbour host's pixels), `tests/test_visualizer_card_clip_contract.py` (per style; overflow held),
  `tests/test_framed_view_record.py` (VIS_SET_VIEW per style and across a switch),
  `tests/test_visualizers_fullscreen_mode_pill.py` and `tests/test_visualizer_expansion_overlay_settings.py` (the
  setting), `tests/test_d1_run.py` (the live `set` step).
- Plan 1B.7e (snap and guides through the ordinary owner), same file:
  `test_a_move_snaps_to_the_safe_area_and_draws_its_guide_on_the_edit_layer` (safe-area centre and edge, and the
  other overlay as an ordinary peer with its guide in the Edit layer's coordinates); the one-step undo of a child
  move ending in a corner pin (`test_now_playings_parts_move_and_size_inside_the_block_through_the_child_editor`; red
  on the shared owner's former second step). `tests/test_custom_layout_guides_contract.py`'s containment assertion
  follows the current two-line `containmentTarget` expression (the guarded rule is unchanged).
- Plan 1C.3 (supersedes 1B.7b-d's "side handles reflow only the text box" and 1B.7c's corner-side orientation), same
  file: `test_parent_axes_reflow_the_artwork_by_the_media_cards_rule` and
  `test_metadata_stays_compact_and_centred_as_the_parent_reflows_its_text_box[False/True]` (the side handles give or
  take the block, the artwork is what `MediaArtworkRule.js` gives it, evaluated as written; the text column is the rest;
  Media's artwork look still applies; red with the artwork height held at its natural size);
  `test_the_first_sample_of_a_gesture_on_a_never_edited_block_moves_nothing[handle]` (each side, a corner, a two-axis
  diagonal: the first sample stores the block and its base and moves nothing; then width taken narrows and width given
  widens the artwork from natural; red on the reference-without-base rule, taking 50 px widened it to 165 px);
  `test_the_artwork_is_the_same_for_a_short_and_a_very_long_track[corner-box]` (one stored record, a short and a very
  long track, album present or not: the same artwork rectangle, natural and with a stored box; red on the text-relative
  share); `test_now_playings_orientation_follows_the_side_of_the_display_it_lies_on[...]` and
  `test_moving_now_playing_to_the_other_side_in_fullscreen_edit_flips_it_and_top_or_bottom_does_not` (red on the
  corner-side rule); `test_the_text_group_moves_and_scales_every_line_as_one_with_a_reachable_handle[corner]` (one
  `metadata` part, its handle inside the block and safe area and clear of the artwork at each corner, every line moves
  and scales with it, the Seek Bar follows its width and place; red before the group);
  `test_the_same_gestures_through_the_edit_layer_and_the_owners_own_seams_store_the_same_record` (parity);
  `test_a_part_flush_with_the_blocks_edge_still_resizes_by_its_strip` (R-189, the shared child editor's containment
  slack; red on the pre-fix QML); `test_media_content_extent_contract.py` pins that Media draws the one rule; the
  text-group load bridge in
  `test_visualizer_expansion_overlay_settings.py::test_a_raw_profile_file_with_the_text_line_parts_loads_them_into_the_text_group`
  (fixture `tests/fixtures/fullscreen_overlays_now_playing_text_lines_profile.json`; red without the title mapping).
  Off-screen sheets: `tools/now_playing_edit_sheet.py`.
- Plan 1B.7d (one artwork size carrier, Media's artwork look): its artwork-look assertions live on in the 1C.3 test
  above; the load bridge in
  `test_visualizer_expansion_overlay_settings.py::test_a_value_stored_with_the_retired_artwork_factors_loads_them_into_the_artwork_record`.
- Plan 1B.7c (alignment as declared roles), same file:
  `test_the_text_groups_flip_glyph_flips_now_playings_orientation_through_ordinary_edit` (flip/anchor capabilities on
  the text group since 1C.3, the owner's flip handler, undo, Cancel; red without the declared roles and the bound
  handler).
  `test_edit_geometry_reads_never_invalidate_another_holders_overlay_wrappers` (a held slot wrapper survives Edit's
  geometry reads; red on the Loader `item` lookup, the cause of the refade test's red on main).
- `tests/test_visualizer_expansion_fullscreen_edit.py` — Expanded Visualizer Fullscreen Edit (plan 01 M3c) on the
  hidden production scene with the real Edit owner, model and gestures: the parity map (one gesture script, moves,
  wheel, corners, side handles and a two-axis diagonal included, through a draft; Cancel restores exactly, Save
  commits what the draft showed); every part shows the ordinary content-extent side strips, each grabbable on a
  one-line toast; a side handle changes only its axis and one extent member (the text parts keep the opposite
  edge); a set extent elides, wraps and crops (the artwork keeps its size under a taller text box); undo and
  Restore Size; a uniform scale keeps the font-relative box. Negative controls: no content axes on the parts (18
  red), writing both axes from a side drag (8 red), the toast ignoring its set width (3 red), the old 20 px strip
  inset (the strip check red). Rotate Widget Content on the expanded card: the card item's glyph, preview through
  the viewport/orientation seam, undo, Cancel, a turn-free Save byte-identical, Save writing the Visualizer's CUSTOM
  entry at its unchanged rect and promoting it; no glyph for a mode that cannot turn; and the production owner end
  to end on an unshown runtime (the display-wide card turns in place uncommitted, Cancel exactly back, Save commits,
  the collapsed card keeps it). Negative controls: the card not rotation-capable (2 red), Save not persisting the
  turn (2 red), the live promotion validating against the drawn display-wide record (the production test red).
  The operator's live M3c defects (8 Nov): Now Playing's rows fill a set text box, the artist at its bottom (with
  and without Media Controls, draft and after Save; red on the former centred column); Now Playing's text dragged
  with real pointer events through the window moves it as one (guides, undo, Save); the Volume OSD as a part
  (frame without side strips, move, undo, corner scale, Save writing `volume_osd`, the ordinary layout and the OSD's
  layout rectangle untouched, collapse returning it exactly; red without the part).
  Now Playing's parts as its block's children (operator, 8 Nov; the parts are now `now_playing` = the whole block,
  no separate artwork item): with real pointer events the block is selected, its child lock opened through its
  glyph, the title, the artist and the Media Controls bar moved through the child editor's move areas and the
  artwork sized on one axis through its side strip (the block and the other parts stay put), a drag far past the
  block stays inside it, undo, Cancel exactly back, Save drawing what the draft showed, with and without a Card;
  the toast offers no child lock, a part's edit alone makes the draft pending, the parts keep their places under
  the block's scale and a record past the block's edge draws at the edge. Negative controls (one at a time): no
  presentation for the block (3 red), the draft dropping the records (parity and child tests red), Restore Size
  keeping the records (red), the title ignoring its offset (2 red), the artwork ignoring its size (2 red), no
  presentation containment (red), no draft mark on a part's edit (red), the block keeping the text block's frame
  (2 red). The block's hover-revealed lock clicked while the toast is selected opens the parts at once (the block
  focused and unmoved, the parts' frames those a no-net block nudge gives); red on the pre-fix overlay.
  `tests/test_visualizer_expansion_overlays.py` (M3b, hidden production scene) also holds Show On Hover (real
  pointer moves: a hover where the faded Now Playing sits fades it in and holds it, leaving runs the reveal's hold
  and fade-out, the toast untouched, a press there reaches what it reached with the option off, nothing while
  Fullscreen Edit is open, nothing with the option off; the hover region is exactly the shown block while faded,
  Media Controls included; red with the handler disabled, without the hover hold, and with the old leave rule; the
  region red when the text layout follows the slot's own fade) and the Media Controls bar:
  Now Playing's controls and the Media card's bar are the one `MediaTransportBar` (the card's look from the one
  Media model, its three segments pressing with the overlay's keys), smaller than the card's, and the narrowest set
  text width still holds the whole bar; the overlays leave no connection on the Media model after Media state
  changes and an undraw. Negative controls: the former three-circle Row (red), the card's former inline bar (red),
  the bar's colours read as QColor through the model (`var`): 5 connections left per state change (red).
  `tests/test_visualizer_expansion_overlay_settings.py` holds the one value
  (`core/settings/fullscreen_overlays.py`): schema, clamps, projection, a value stored before the extents reading
  them as the natural look (idempotent), and Now Playing's part records (`child_geometry`, ordinary Edit's carrier
  and parser; a value stored before it and Show On Hover reads both as canonical). `tests/test_visualizers_fullscreen_
  mode_pill.py` writes every Fullscreen Mode check (Show On Hover included) through the real Settings dialog (red
  when the check writes another member).
- `tests/test_visualizer_expansion_covered_presentation.py` — Expanded Visualizer M3 Suspension on the hidden
  production scene, cover driven through the scene controller's one setter: a covered Clock leaves the real global
  ticker (its timer stops when it is the only Clock), straggling ticks reach nothing, uncovering publishes the
  current time at the edge before the first fade-in frame and rejoins with one subscription and one timer, and the
  frame at the pre-cover time is pixel-identical; a Clock built under the cover or moved onto a covered display
  joins it paused (and resumes when moved off); a refresh BUSY edge under the cover starts no epoch on the
  display's refresh-edge clock (the production `RefreshStateGlyph.qml` settles at once, no phase callback) and
  animates again after uncover. Negative controls: no host call at the cover edge (3 red), the Clock not bound to
  the cover (2 red), refresh edges animating while covered (1 red), a transfer ignoring the target's cover (1 red).
- `tests/test_expanded_visualizer_covered_crossfade.py` — plan 01 E0 option C: the display under the Expanded
  Visualizer runs each batch as Crossfade with the batch's own duration (stagger included), requested name, Random
  record and images, compared with the same seed's uncovered run; the other display keeps the authored run unchanged;
  coverage is frozen as the batch opens (both directions); idle preparation warms Crossfade there and builds no run
  geometry for it; through the real image pipeline the covered display stays an ordinary destination (work, queue,
  publication, history, batch close). Negative controls: no cover, a cover on an unselected display, idle preparation
  without a cover, the pipeline uncovered. Disabling the Crossfade branch turns 4 of 11 red.
- `tests/test_qrhi_texture_formats.py` — N1.7: no texture, render target or storage image under `rendering/` or
  `widgets/` uses a format QRhi lacks (RG16F, RG32F, R11G11B10F, as a GL enum or a GLSL image layout), except the
  targets D5.3's formats service takes (the scene target's multisampled velocity attachment); a stale service entry
  fails too. A second test shows the scan finds each format in both spellings and passes the widened ones. Negative
  control: the scan over the pre-N1.7 sources (`git show` of each file at the parent of the N1.7 commit) reports 20
  unlisted uses.
- `tests/test_vulkan_shader_readiness.py` — port-readiness rule 5: every GLSL compute shader the tool discovers in
  the product compiles with PySide6's `qsb` for every shipped backend's target (SPIR-V, GLSL 430, HLSL 5.0, MSL 1.2;
  GLSL 310 es is loaded by nothing we ship and is not baked), with
  no exception list (the legacy list emptied with D4 and N1.2 and was removed: nothing can be added back). Further
  tests pin the rule's two sides on a tiny program (loose uniform fails, std140 block compiles), that discovery still
  finds the converted modules, that a 64-bit float, which SPIR-V alone accepts, fails the full target set, that the
  required set is the shipped backends', and that a storage-image format a target rejects fails the bake (`r16f`
  with GLSL ES added) while `r16f` and `rgba16f` compile for the shipped targets. Negative
  control: any of the pre-N1.2 sources (e.g. `git show 7ac980d7:rendering/quick/scene3d/motion.py`) fails it.
- `tests/test_visualizer_glyph_row.py` — the Visualizer card's one bottom-right glyph row (operator, 8 Nov) on the
  hidden production scene: on the ordinary, a narrow and the display-wide card, every combination of Reset Camera and
  the expand glyph lays the offered glyphs in one row (one bottom edge and size, preset steps then Reset Camera then
  expand, one spacing, no overlap, inside the card, the last member at the row's corner); admission hides and never
  moves a member; the tips sit above the row; the upper-right corner is the 3D hint's alone. Ordinary Edit continues
  the row (Edit's preset steps, Rotate Widget Content, then the card's Reset Camera) clear of every Edit chrome, and
  the card's admission never moves Edit's members while a withdrawn member still gives its place up; Fullscreen
  Edit's expanded card carries Rotate Widget Content in the same row, and overlays moved into the right-hand column
  keep clear of it. Structure only (no pinned size or wording). Negative controls: 16 of 19 red on the pre-row code
  (only the preset-steps-plus-Reset-Camera case lined up before); admission back on the Row itself (its width then
  goes stale while not admitted) turns the two Edit Reset Camera cases red. Card-level fixtures without a frame
  loop lay the row out with `tests/test_framed_scene_input.polish_glyph_row`.

Cost: a transition's with `tools/overhead_baseline.py` (all, or one with `--match`), a Visualizer mode's with
`tools/visualizer_replay/native_stream_cost.py`: offscreen, on the native core; how to run and read them and what the
stored baselines are is in `Docs/Reference/Benchmarks.md`.

### 6.5 Visualizer performance/trace authority

The frame-trace sidecar remains current diagnostic authority for Visualizer performance/freshness attribution.
Historical R-87/CHK26 measurements and their comparison baseline live in `Docs/Historical_Bugs/` and
`Docs/Guardrails/Performance_Optimization_Contract.md`; do not duplicate checkpoint status here.

High-value permanent guards include:

- `tests/test_visualizer_logical_hook_dormancy.py` — activation-resolved hooks, registry-derived repeated switching,
  lazy import, malformed-descriptor rejection and synthetic registry growth without common-tick work;
- `tests/test_visualizer_sound_source.py` — one source of sound at a time: a change while capture runs closes the old
  one before the new one opens, nothing the old one still delivers counts, the floor begins anew once and in the
  analysis' own copy, the bars go over from where they stand, only a source that delivers by itself can be dead, and one
  that is asked is asked in the engine's step alone, while music plays. The controls take the fence and the bounded step
  away.
- `tests/test_p2_audio_capture_lane.py` — backend create/open/restart/release are serial on the dedicated capture
  owner; blocked opens leave the GUI free, newest-state admission stays bounded, callback conversion cannot publish
  after stop, and rejected/failed native operations release exactly once or retain explicit ownership debt;
- `tests/test_affinity_lane_resource_ownership.py` — native ownership remains visible after task drain and worker join,
  while successful owner-thread release clears the existing lifecycle observation;
- `tests/test_qtquick_runtime_purity_source.py` — forbids retired Python pacing/live-state ghosts and other source-level
  regressions;
- `tests/test_frame_trace.py` — binary trace format, bounded rolling retention, optional phase/clip/Bubble attribution
  and backward-compatible reporting;
- `tests/test_lifecycle_window.py` — startup/teardown are not stall points: every display teardown opens the lifecycle
  window before anything is torn down and the current generation's coordinated reveal closes it; inside it the
  event-loop recorder, Visualizer latency and slow-tick warnings stay silent and count again after; the trace report
  keeps lifecycle frames out of steady-state spacing and flags late frames in the 2 s after a reveal;
- `tests/test_visualizer_switch_abc_harness.py` — causal switch/lifecycle scoring and freshness gates;
- Native core P2 engine worker (`Docs/Future_Work/Native_Core_P2_Engine_Design.md`):
  `tests/test_visualizer_engine_live.py` is P2b's live-engine gate — the production `_SpotifyBeatEngine` with its real
  audio worker, capture lane and compute pool, fed the shipped clip's PCM through the capture callback
  (`RecordedCaptureBackend` via the audio worker's source seam; a device open fails the test), ticks identical frames in
  process and in a `WorkerType.VISUALIZER` process for every mode; the recorded stream rebuilds every capture history;
  each tick reads the asynchronous commit of its own block (`order="settled"`, the portability order: the engine's
  analysis-settled edge, committed on the lane's thread). It also holds (slice 5.6) a tick that raises closing its
  session (`session_closed`, the next input refused; ported from the deleted snapshot input's gate) and checkpoint audit
  2's A2-M2: the session's `seed` reaches Bubble's own generator through its controller, never the process RNG, so a
  tick drawing from the process RNG (Bubble handed the `random` module) makes two seeded sessions diverge. The lossless
  engine snapshot (`engine_snapshot.py`, `inputs="snapshot"`) and its test were deleted in slice 5.6.
  `tests/test_visualizer_engine_live_off_steady.py` (P2b slice 2, 4b) runs the rig in production commit order (the
  tick's own step submits, the tick reads the previous commit, held at the compute lane's admission gate; an adversarial
  50 ms schedule fails it without the gate) through warm and cold pause/resume, display-power re-entry and in-session
  mode switches (`VIS_SET_MODE`), identical frames and slot heads in process and in the worker; the fence never admits
  the retained frame on resume or unpark (control: arm disabled); a cold pause stops capture and the resume reopens it;
  a switch is in place (same engine, capture, mailbox); each slot's identity and flags read back with plain `struct`
  (ABI 2); spectrum readers publish on the first commit after an activation (control: demand disabled); a recorded
  session refuses a device in any process; the warm resume's capture restart is frame-neutral; a free-running worker
  never strands or tears a frame; a paused input with new capture fails closed; checkpoint audit 4's follow-ups: a
  same-mode `VIS_SET_MODE` is the owner's preset activation (A4-M3), an admission failure publishes nothing of that tick
  (A4-L6), the device refusal is per engine (two sessions closed out of order leave the module's device factory and
  other workers untouched, A4-L3) and an installed capture source is used whatever its truth value (A3-L5).
  `tests/test_visualizer_engine_packet_abi.py` pins per-slot identity and one code per registered mode (`MODE_CODES`,
  append-only: the ABI 2 table is a pinned prefix, A4-L2); a protected edge never crosses into another activation's slot
  (A4-M4, control within one activation); the odd `sequence_begin` is its own store before the rest of the slot head
  (A4-L1). `tests/test_visualizer_engine_packet_mailbox.py`: a writer-side clear drops its pending edges from the frame
  and the slot's edge mask (A5-L3; control: without the clear the edge is carried).
  `tests/test_visualizer_engine_publish_stamp.py` (gate 3 preparation): each slot's `publish_ns` is bytes 56-63 with the
  identity still at 40, the payload at 64 and the version 2; an unstamped frame carries 0, a stamp that does not fit a
  u64 is refused (nothing published), a torn slot is refused with its stamp; a stamp made by the engine worker's writer
  in a spawned process lies between two `perf_counter_ns` readings the parent takes around it (negative control: a
  per-process clock, `process_time_ns`, falls outside the bracket); the reader records `LOGICAL_PUBLISH` at the writer's
  stamp once per frame it takes (a peek records nothing, superseded frames never), and nothing with an unstamped writer
  or no trace; an unstamped writer reads no clock (control: the stamping one reads it once per publish); the reader asks
  for stamps only while the trace is admitted; end to end, the owner on a spawned worker with the trace admitted
  configures `publish_stamps`, runs no tick in main, and records over 30 worker publishes whose stamps lie on main's
  clock. `tests/test_visualizer_live_check.py` reads synthetic traces: the worker path's age chain (consumed age, newest
  age, publish -> swap, tick -> publish) equals the in-process one, and revisions/s is the worker's 90/s from the
  revision numbering although main took 45/s; negative controls: read as in process the rate halves, and without the
  stamps the chain is empty; the tick and GIL are labelled by process. `tests/test_visualizer_engine_native_schema.py`
  (N2.3, the Python half of the transport rule): Spectrum's native record round-trips the shipped clip's real frames
  (and variants moving every declared input) bit for bit against the tagged codec's decode (control: a float32 reader
  differs); the record's field list is the renderer's own input declaration and the renderer reads nothing outside it
  (control: the pre-N2.3 render shape); the layout is aligned and pinned to its version (controls: a misaligned array,
  one more field); no native id equals `CODEC_SCHEMA` and the codec refuses a native record; each slot-head refusal
  (reserved or malformed schema, unknown or disagreeing mode code, a mode with no schema, a newer version, a short
  record, the other stream kind) is counted, never acknowledged, fails the stream and reaches the owner once (control:
  the unchecked reader accepts each slot). The recorded-PCM check is path-aware (gate 3 record): the real Waveform body
  (`WaveformRibbonFrameRuntime.advance`) ticked on loud synthetic inputs, its frame built as the capture builds it and
  carried through the frame codec (the worker-to-main seam), is a receipt (`eb_live_phases.note_waveform_frame`:
  playing, its own source identity, passage above zero); negative controls through the same seam: silence, a paused body
  and another activation's source are not. `waveform_pcm_receipt` passes in process on a body input row and on the
  worker path on rendered frames; it fails with no evidence on either path (the 8 Nov worker run's crash), on a stale or
  silent row, on rendered frames standing in for input rows in process, and on input rows on the worker path (the body
  ran in main). `tests/test_visualizer_logical_edges_parity.py` (A4-H1, A5-M2, A5-L1, A6-L4): the production owner and
  the engine session call one module for configuration, activation and the engine edges
  (`widgets/spotify_visualizer/logical_edges.py`); the same edge scripts through each host's own path (the owner built,
  configured, bound, started and parked by the host binding's own `VisualizerHostBinding.construct`, its activation
  resolved from the Settings section, never a hand copy; the session's `_configure`, display power and start) on warm
  and cold recording engines, worker-paced and input-paced sessions, give identical engine/controller call logs and
  logical state, including a construction while the displays are off (the pre-start park flag compared by count); both
  hosts' cadence starts are recorded (`controller.start_logical_runtime`: the owner's real `_start_logical_runtime`, a
  worker-paced session's at start and after every activation, an input-paced one's never); the owner's Edit-profile and
  backdrop steps sit inside the transaction / configure; the park order with a running logical runtime and the owner's
  activation failure stages are pinned (the failure log names `begin_engine_transaction` for a profile-discard failure,
  A5-L5); negative controls: the session configured with the replay copy, a drifted hand copy of its play edge, and
  unparking before the resume inside the shared module each fail it, and (shown by reverting) so do a binding that drops
  `activation=` and a paced session that does not restart its cadence after a switch. `tests/test_visualizer_host.py`
  (audit A4): the display's runtime has every name of `VisualizerHost` with the same parameters, the owner, its binding
  and the display manager ask the owner's host for those names and no others, and none of them is unused; the real owner
  begins, draws, moves and ends in two places that are no displays, each step in its written order; a target that has
  gone, a place that refuses the view, a beginning that fails half way and a display that is ending each leave a whole
  state and nobody listening; the display hands on the three gestures it was given. Tests that need a place take
  `visualizer_host_double` (`tests/_display_manager_doubles.py`), which knows the interface's names only.
  `tests/test_visualizer_host_binding.py` also pins that the binding hands the owner's `configure` the resolved
  activation (model, activation, technical cache; A6-L4). `tests/test_visualizer_owner_production_path.py` (A6-L5; both
  process paths since the engine worker became the default, 8 Nov): the product's own configure-and-start path on the
  in-process fallback, stated (`tools/visualizer_replay/owner_production_replay.py`: the binding's `construct` on an
  unshown runtime, the recorded engine at the binding's bar count, the owner's installed cadence step once per frame, no
  thread) ticks the offline replay's frames (`owner_replay(..., bar_count=)`) for every mode; dropping the logical,
  engine or presentation kwargs from the configure fails it (frame-neutral steps, the activation record and a cold
  engine's fence, are the parity and binding tests'). The same replay at `32f28d4f^` gave identical digests for all nine
  modes. The default path (no path stated, the admission cleared; not gated by platform since the H3 flip of 11 Nov, and
  never yet run on Linux) builds the owner through the same binding on a real `WorkerType.VISUALIZER` process and, per
  mode, presents the same owner's in-process frames frame for frame through `owner_worker_gate`'s identity script, never
  falling back (the gate refuses a default that resolves in process). The path selection itself:
  `tests/test_platform_selection.py` (the worker by default on both platform branches, `--viz-in-process` wins; the
  non-Windows branch fails on the pre-H3 default), `tests/test_linux_runtime_branches.py` (Linux-only, so not run on
  Windows: the same selection there), `tests/test_live_check_resources.py` (the live check reads the path as the saver
  resolves it). The raw-pipe senders that crossed a real supervisor in tests and gate tools go through
  `wake_channel.open_wake_channel` (`tests/test_visualizer_engine_worker.py`,
  `tests/test_visualizer_ordered_control_delivery.py`, `tools/visualizer_replay/live_engine_gate.py`): on POSIX the
  ordered channel refuses a raw pipe end. Tests whose owner must tick in this process state it with the
  `visualizer_in_process` fixture (`tests/conftest.py`). The fresh-spawn probe in
  `tests/test_visualizer_engine_worker.py` ticks one live input per mode and pins QtCore/QtGui only (it caught the
  Spectrum DSP importing the Settings shape editor); it also reports the worker's Qt modules at spawn (QtCore at most)
  and after its first activation (QtCore and QtGui today: the presentation config's `QColor`s, A5-L2; work order 5 slice
  5.4 flips it). `tests/test_visualizer_engine_paced.py` (work order 5 slice 5.1, checkpoint audit 6): a worker-paced
  session (`cadence="worker"`) ticks on the logical runtime's own cadence, fed the shipped clip's PCM on the audio clock
  at the cadence's edges (`PacedPcmSource`: device blocks, the remainder carried, nothing while closed or paused, at
  most a device's buffer per edge, A6-L1), with a reader that stalls after every take: one frame per step, the cadence
  within 5% of the authored rate, latest wins on every take after a stall (A6-L6), never stranded, 0 torn, and the audio
  reached the engine (A6-M1: every offered block published by the audio worker's capture callback, analysis commits on
  most steps, frames with energy), in process and in the worker for every mode; the cadence parks with the display and
  resumes at its rate with no burst, a mode switch restarts it at its rate; a capture open restarts the clock before its
  stream can deliver (an edge anywhere inside `start` after a 60 s park delivers nothing, A6-L1); a step that raises
  once is logged and the next step publishes, in the owner's cadence and the session's alike (A6-M3); a failed paced
  `VIS_SET_MODE` closes the session with `session_closed` and releases capture, a refused one leaves it (A6-M2);
  `VIS_STOP` closes the session even when `finish` raises (A6-L7). Negative controls: a writer held by its reader, an
  ~11% slow cadence, a FIFO reader, one block per edge, an `offer` that never calls the capture callback (the audit's
  probe b) and the pre-fix catch-and-freeze step each fail; reverting each fix fails its test (the start order, the
  backlog cap, the switch and stop handlers). Whole-clip gate (scenarios steady / pause_warm / pause_cold / reentry /
  switch, `--order`, `--stress`; `--paced` for 5.1) and cost: `tools/visualizer_replay/live_engine_gate.py`,
  `tools/visualizer_replay/live_engine_cost.py` (below-normal priority; never in the suite);
  `tests/test_visualizer_owner_engine_worker.py` (work order 5 slice 5.2 and the core of 5.3: the production owner on
  the engine worker, the default on Windows since 8 Nov and on every platform since H3 (Linux runtime proof in
  `Linux_Plan.md` §2 C / Phase 4); each rig states its path): the REAL owner built by the host binding's `construct` on
  an unshown runtime (`tools/visualizer_replay/owner_worker_gate.py`'s rig), the worker side a real
  `WorkerType.VISUALIZER` process on the shipped clip's PCM (`engine_worker_link.recorded_capture_for_testing`, the
  device refused; no test opens a device). Pinned: the path (the platform default unless argv chooses it,
  `--viz-in-process` winning); in process, no link and no supervisor call; on the worker, the main process makes no beat
  engine and runs no tick; the identity gate per mode (the owner on the worker publishes to its render bridge exactly
  the frames the same owner publishes in process on the live engine in production read order, through configure/start,
  play, a warm pause, park/unpark and a mode switch through the owner's crossfade; a one-tick drift fails it); real time
  for Spectrum and Extruded Bubble (the worker's cadence within 5% against a GUI stalling 40 ms per presentation, latest
  wins, never stranded, 0 torn, the audio in the engine); the wake listener draining while the GUI thread is blocked;
  A6-L8 (the reader cleared after the park reply: clearing before it or never fails); a preset change as a session
  re-activation with the owner's inputs; the binding's own activation in the session (A6-L4); the framed view (layout
  metrics, `VIS_SET_VIEW`) following the owner's controller; a retired owner leaving no callback of its own on its
  controller (gate 4, R-178: the layout-metrics observer kept owner -> controller -> observer -> owner alive, the
  Settings barrier timed out and the saver exited; the test also fails if the worker path stops installing an owner
  callback at all); a fresh label namespace per configure; a worker that cannot configure or start leaving that
  activation in process; a lost session's held frame fading out on the replacement's frames, reconfigured once, a second
  loss in process for the run; the production session opening the device through the normal capture path on its capture
  lane, and a device that does not open keeping the session and being retried at the next capture edge (A7-L4). The
  edge-order tests run the same `VisualizerEngineWorker` in this process behind a supervisor stand-in. Mutations each
  failing their test: the admission ignored, an engine kept in the main process, no recovery fade, no second-failure
  rule, a failed start kept, the device unchecked or refused, the offline activation, no view forwarding, the
  layout-metrics observer left on the controller at retire. Whole-gate run (identity, real time and the main process's
  cost on vs off, per mode): `tools/visualizer_replay/owner_worker_gate.py` (below-normal priority; never in the suite);
  `tests/test_visualizer_owner_engine_worker_liveness.py` (slice 5.5 and checkpoint audit 7's failure items): no control
  edge waits on the worker (against a suspended, hung worker each edge returns within one frame, and the supervisor's
  heartbeat, sped up for the test, ends it and the owner recovers on a fresh worker); a killed worker seen by its pipe's
  end (the replacement's configure resent once to the restarted worker); a full wake pipe never blocks the writer; a
  replacement that never publishes bounded by the recovery deadline (falls back in process once); a fallback that raises
  contained; a crossfade deadline fenced out of a recovery; A7-L1 (no flash of the faded-out frame), A7-L2 (an early
  replacement failure leaves the in-process identity bound), A7-L3 (no pre-park frame at the unpark), A7-L5 (play-edge
  T1/T2 records, "parked" only on success) and A7-L6 (a paused switch reveals on the same frame as in process, frames
  identical). Each test carries or was shown with its negative control (the design doc's 5.5 record lists them);
  `tests/test_visualizer_owner_engine_worker_inputs.py` (slice 5.4 and checkpoint audit 7's A7-M1/A7-M2): the view gate
  per 3D mode (the owner on a real worker process vs in process, frame for frame, with a reflecting photograph on the
  rig's unshown scene, a held-key orbit and a preset's Auto Rotate exercised: `owner_worker_gate
  .identity_script_view`; without the forwarded presentation inputs or the frame completion it fails); the reflected
  wallpaper completing the worker's frames; a presentation setting step reaching the session without a rebuild (the
  mode's runtime kept); the Fullscreen Edit envelopes on the worker (Sphere's from the newest frame, the bar count the
  session's); the Qt-free presentation colours equal to what a `QColor` froze to. The fresh-spawn probe in
  `tests/test_visualizer_engine_worker.py` asserts QtCore only after every mode's activation;
  `tests/test_visualizer_engine_worker_lifetime.py` (slice 5.7 and checkpoint audit 9's A9-L1/A9-L2, each with its
  negative control): starting a dead role retires its stale response listener in the supervisor (without it the fresh
  reply never arrives); the heartbeat only retires the engine worker it judged, fenced by identity, never starts it (an
  unfenced restart stops the client's fresh worker), and retires a hung one past the restart window; the supervisor
  names the worker's PID without an OS query; a worker-paced session whose steps keep failing fails closed (its wake
  pipe ends, its cadence parks, a later edge gets `session_closed`; unbounded it keeps stepping); the lifetime policy
  (the last lease retires the worker at the end of its GUI turn, a lease in the same turn keeps it, a reload hold keeps
  it across turns until the replacement leases it, a retirement task that finds a new lease leaves the worker, a link's
  start waits for a retirement in flight); a stale spawn task touches nothing (the pre-5.7 task stopped the later link's
  worker) and a spawn that finishes after its link closed retires what it started; the engine's reload hold (CUSTOM
  commit and monitor topology hold, Settings and the exit never; nothing off the admission); the supervisor wired before
  the displays admit the Visualizer; the first configure's deadline inert on a half-retired owner (the pre-fix fence
  falls back and starts a runtime); and, on a real worker process with the REAL owner, the worker spawned by its first
  owner and retired (the process reaped) with its last. Checkpoint audit 10 adds, each with its negative control: a
  retire whose logical join fails or raises still sends the session's `VIS_STOP` and releases its lease, and a link
  close whose mailbox or `deleteLater` raises still releases it (A10-L1; the old order leaves `leases == 1`); the
  heartbeat restarts a dead `IMAGE` / `IMAGE_PREFETCH` worker once after its backoff, and a judged image worker a
  foreground start replaced while the restart waited for the lifecycle lock is left alone and costs no restart (A10-L3;
  the old restart charged one); and an engine-level CUSTOM reload (the real `engine_lifecycle.stop`, teardown,
  destruction barrier, `_construct_and_start_replacement_runtime` and `_initialize_display`, a display-manager stand-in
  that admits the REAL owner through the host binding) where the replacement's owner adopts the held worker: no stop, no
  start, one lease (A10-L5; configured on a later turn the worker is retired and started again).
  `tests/test_visualizer_engine_worker_device.py` (slice 5.3's rest: audio device changes): the production session in
  process on a loopback stand-in with its own delivery thread (a device's clock, concurrent with the tick; bound at open
  to the default output, silent while nothing renders there; no device is opened). With the session's delivery watch,
  and without it as each case's negative control: a default-output switch the player follows is followed mid-song by one
  reopen on the audio worker's own restart (without it, only Media's next play edge follows); a device that raises
  mid-stream (every packet fails in the capture callback) is reopened (without it, silent and reported healthy); a
  device whose callbacks stop is reopened once per silent run (no retry loop, re-armed when it publishes again); the
  only output unplugged is a device failure in the replies, never a step failure or a session end, retried at the next
  capture edge. Guards: a player pinned to the old output keeps its capture; digital silence and a pause never reopen
  (an energy-keyed watch without the stale gate fails it); the link logs each device-state change once (the store-only
  link fails it), also from the state nested under `VIS_STOP`'s `report["engine"]`, awaited or as an event (A11-L5; a
  top-level-only reader fails it). Evidence and the mutation runs: the design doc's 5.3 record;
  `tests/test_visualizer_engine_frozen_spawn.py`: the worker factory pickles by name, and a spawn from a parent whose
  `__main__` is `main.py` (the child runs `main.py`'s module level first, as the Nuitka child runs it as
  `__parents_main__`) reaches `visualizer_worker_main`'s message loop with no QtGui, QtWidgets, QtQuick or QtQml loaded
  (by `sys.modules` and by the child's mapped Qt DLLs); an image worker spawned from `main.py` or `main_dashboard.py`
  maps no Qt GUI DLL; the entry modules executed as `__parents_main__` import no Qt, engine or Settings, and under any
  other name import all of it (checkpoint audit 10, A10-M1; the pre-fix `main.py` fails 5; the frozen run itself is the
  operator's). `tests/test_nuitka_worker_qt_plugin.py` (R-176's frozen half): on the installed Nuitka's own PySide6
  plugin class, an executable icon makes the `PySide6` package's post-load code import QtWidgets and QtGui (the negative
  control), and with `tools/nuitka_worker_qt_plugin.py` active nothing GUI is left while QtCore's own trigger stays; the
  user plugin refuses a build without the PySide6 plugin; both Windows build workers pass it with the icon (the pre-fix
  scripts fail). `tests/test_frozen_build_audit.py` refuses a report whose PySide6/QtCore load trigger imports a Qt
  module other than QtCore (the 8 Nov build's `PySide6-postLoad` shape) or that has no such trigger.
  `tests/test_smp_gate.py` and `tests/test_audio_module_build.py` hold the music player's gate shut: only a source run
  with `--smp` opens it, no product source imports the player, the loader refuses a missing, foreign or other-ABI audio
  core, and a product report or Dashboard folder with any planted part of the player is refused (the clean one passes);
  no outside library's header is included outside the folder of its codec. `tests/test_smp_player.py` drives the window
  of `tools/smp_player.py` on the real core, in memory: nothing plays before Play, files follow each other as the list
  of joins says, a file opened in silence waits, the volume begins at -20 dB and rises slowly, broken files are named, a
  song that follows plays at the loudness that was measured, and the PC's effects can be skipped only where the device
  offers it, with the reason where not. `tests/test_smp_measure.py` holds the one pass over a song against a second way
  to compute each of its numbers (loudness by the spectrum, the hash by `hashlib`), sees that the file is read once,
  that others run beside it and that it stops, that its numbers count as a tag does, and that by its line Night Mode
  gives each part of a song one level. `tests/test_admin_drops.py` posts the message Windows sends an administrator's
  program for a drop and expects it as Qt's own drop at its place. `tests/test_smp_no_sound_here.py` reads the sources:
  no script consents to a device, one button presses, one place admits a process to the app's own sounds, behind every
  worker, no tool of ours asks for them, and nothing plays with Qt Multimedia. `tests/test_app_sounds.py` plays those
  two sounds in memory: two of Jedi Mode's at once and no third, a mail that begins anew, a file that cannot be played
  and the default one instead of it, a disk that does not answer, no device, the end in the middle.
  `tests/test_smp_sound_picture.py`: the picture of a sound setting measures as the standard does and shows both forms.
  `tests/test_smp_visualizer_sound.py`: the Visualizers hear the player's ring block by block, at one level whatever the
  song's loudness is, at 48 kHz from any rate, within 6 ms of the ear, with silence for a player that stands or is gone;
  a running session changes over and back; the ring's name reaches every later session and the engine in this process;
  and a real engine worker shows what the real core plays into memory. The audio core's own tests are a C++ program
  (`native/audio/tests`) that the GitHub build compiles and runs on both systems, never this machine: it computes its
  sounds, makes its files, plays into memory and opens no device. `native/audio/controls.json` names the code each
  important test guards; the Linux build takes it out piece by piece, and the test must fail
  ([guide](Guides/GitHub_Remote_Build.md#the-audio-core)). `native/audio/judge.py` compares the core with FFmpeg on
  files of many encoders, on the runner only, and spoils one file of each kind in several ways: it must notice every
  one. `tests/test_visualizer_engine_frame_codec.py::test_encoding_and_decoding_leave_nothing_for_the_cyclic_collector`
  (R-179): with the collector off and `DEBUG_SAVEALL`, round trips and both refusal paths leave no codec closure for the
  collector (before the fix: 30 for 10 round trips). `tests/test_extruded_bubble_frame_drift_boundary.py` keeps
  CPU-reference arrays out of canonical captured frames, preserving renderer bytes/digests and descriptor reuse through
  capacity growth and edits without cyclic retention. EB's drift solver without 64-bit floats (D4,
  `Docs/Future_Work/Native_Core_P3_Decisions.md`), all against the float64 `MaterialDriftReference`:
  `tests/test_extruded_bubble_drift_precision.py` is the NumPy float32 model of both compute programs in their operation
  order at an hour's and eight hours' travel and phase (no GPU; a plain float32 port of the quotient on the same run
  must miss the bound: its negative control); `tests/test_extruded_bubble_drift_publication.py` proves the published
  knot decisions are the reference's own on every tick across an edit and a resize, and the angle and pair fields;
  `tests/test_extruded_bubble_drift_solver.py` runs the real programs on GL 4.6 (hidden): every drift direction, an
  edit, a render gap, the long-horizon runs (tick-exact chains, no mote recycled on another tick, within 1e-4; keep
  these in the suite), no 64-bit type in any program, a frame with no new step dispatching and uploading nothing, the
  step ring sized to the chain rows, and the warm-up pair check (a broken compile is reported). Today's `double`
  programs live test-only in `tests/_eb_drift_solver_fp64_baseline.py` as the comparison baseline.
  `tests/test_visualizer_engine_frame_capacity.py` covers non-default/schema-maximum controls in every mode, maximum EB
  geometry/step/wake/body payload, activation-time admission, matching hidden-edge remaps and read quiescence,
  stale/failed/retired mappings, initial IPC allocation cleanup, and terminal overflow reporting without execution-path
  fallback. Its real-owner IPC checks require native wake-pipe access and refuse audio devices.
  `tests/test_visualizer_engine_frame_capacity_high_water.py` crosses actual producer/capture/codec/mailbox boundaries
  with simultaneous full Waveform history/cohort/burst/pulse buffers (product population and portable packet maximum),
  all DevCurve layers/nodes and Neon's maximum extended terrain plus event ring; a reduced-capacity negative control
  rejects the combined high-water payload. `tests/test_visualizer_engine_diagnostics.py` proves admitted and disabled
  logging profiles across actual spawn, persisted module exceptions in the child-only file, native-fault companion
  admission, enabled-to-disabled parent re-entry, and the production factory snapshot. It also proves delayed STOP
  reports retain no GUI link/Qt object, validate H1 mapping candidates, survive the supervisor's bounded listener/drain
  handoff, and remain bounded to one unanswered report per reused worker with final cleanup cancellation. Negative
  controls strip the actual child profile or restore STOP callback cancellation and fail the corresponding regression.
  No window/device is opened. A late superseded STOP cannot enter/evict ordinary buffered replies or accumulate
  correlation tombstones; the child-path announcement remains in the actual main log with visualizer sidecar routing
  enabled. `tests/test_visualizer_worker_fallback_logging.py` exercises initial missing-supervisor and run-disabled
  fallback through the production owner and real log filters, preserving one WARNING reason in the main file under
  `--viz` / `--life`. Capacity-contract failure is independently required to remain terminal by the H1 gates.
  `tests/test_usage_sampler.py` also pins the engine worker's labelled `--usage` breakdown (from the sample's own
  per-process pass; a topology refresh only when a named child is new, once per distinct PID even when the refresh
  cannot find it, forgotten once no longer named; a process the sample's own refresh added reports `na` CPU and stays
  out of `cpu_app_pct`: A10-L2, the pre-fix collector refreshed on every sample and counted a 5000 % figure);
  `tests/test_visualizer_owner_engine_worker.py`'s lost-session test also holds A10-L4: a recovery whose reveal
  completed starts the failure count again (a later loss recovers), and a loss before a recovery's reveal is the second
  strike (in process for the run, reason "second failure"); without the reset the count stays 1. Its recovery limit test
  holds A11-M1: a session that fails again after every completed recovery recovers (each resetting the count) up to
  `MAX_RECOVERIES_PER_RUN`, and the failure after that is in process for the run (reason "recovery limit", revealed and
  presenting); without the limit it recovers on the worker again;
- the phase-boundary audit's 11 Nov items (the audit was deleted 11 Dec 2026; in git history):
  `tests/test_visualizer_owner_render_parity.py` (M4 / gate 2: per mode, the production owner's drawn pixels on a real
  worker equal the in-process path's at settings moved off every default, scene targets single-sampled, exact; about 30
  s a mode; fails for Sphere, Extruded Spectrum and Waveform Ribbon without R-184's fix when written, but not on 27 Dec,
  when those three passed with the owner's retained-frame drop removed, so R-184 has no live control here
  (`tests/test_qtquick_visualizer_item.py` still holds the item's own drop); the settings generator must move every
  ranged control and differ between its variants). The tool behind it, `tools/visualizer_replay/owner_render_parity.py`,
  also reports the product's sampling beside a same-path repeat and is never in the suite; both draw the Visualizer
  through the native route (the one renderer). `tests/test_live_check_resources.py` (M5: memory over mode switches is
  judged per mode from the second visit; a memory-map file never names an NTFS alternate data stream).
  `tests/test_visualizer_live_check.py` (L2: wall and CPU shares under their own names, the waiting count None on the
  worker path). `tests/test_usage_sampler.py` (L3: the collector never runs psutil's GIL-held working-set walk, the
  native reader keeps one handle per process and gives them back, and a Python thread keeps running through a read).
  `tests/test_visualizer_engine_worker_cadence_liveness.py` (L4: a cadence blocked inside a step fails its session
  closed after spaced heartbeats only; heartbeats handled together count once; a stepping, parked, stopped or
  input-paced session is never failed; a park that waits behind the blocked step is still watched; and the real owner
  recovers onto a second session with the reason in the main log, negative control: the heartbeat answered as every
  worker answers it leaves the owner on a session that publishes nothing).
  `tests/test_visualizer_owner_engine_worker_inputs.py` (L4: a Qt colour is forwarded as plain data, any other Qt
  value is refused with one error and never sent; negative control: dropped silently, and a nested one sent).
  `tests/test_visualizer_ordered_control_delivery.py` (the ordered channel refuses a sharer-backed Connection or
  socket before anything is registered, negative control: the stock reducer leaves a registration nobody collects;
  R-185: a worker being torn down is not running and a send to it never raises).
  `tests/test_visualizer_wake_channel.py` (the POSIX wake pipe's ordering, rollback at every step and release, with
  its system calls injected; the Windows channel for real; the real owner and session over a named transfer; a
  configure never decoded leaves the link holding nothing after its close). **No test runs a FIFO, forkserver or a
  Linux worker: the POSIX runtime is unverified.** `tests/test_visualizer_engine_import_weight.py` (listed here since
  audit L5): the logical runtime, tick pipeline, render state, ABI, codec and every mode's frame runtime import QtCore
  at most;
- real-GL visualizer clip/render tests where driver/context behavior matters.

The following are **not** valid “fixes” absent contradictory evidence: Python display-refresh pacing,
`frameSwapped -> requestUpdate()` feedback, lower Bubble cadence/reactivity, global GIL switch-interval tuning,
high-rate render text logging, or removal of inherited clip/stencil restoration fences. Detailed falsifiers live in
R-87.

### 6.6 Transitions

Burn: `test_qtquick_burn_transition.py` also renders Flames and Ember Veins: flames only from the burning band upward
(flames on both sides fail), veins only inside the char, both continuous at the ends. Expansion gates:
`test_transition_direction_labels.py` (every direction label of every directional transition, resolved by production and
rendered: the new picture shows first on the side the label starts from, and Block Spins turns its start side toward the
viewer; the pre-fix labels fail 16 cases), `test_qtquick_glass_shatter.py` (fracture coverage, bounded topology, depth
scissor and failed cleanup), `test_qtquick_instanced_transition_effects.py` and `test_qtquick_tile_departure.py` (closed
cube topology, impulse launch not ease-in, shock-front timing, blast light, epicentre, the blast opening the picture at
detonation, and weak-force departure), `test_qtquick_glass_layers.py` (Glass depth layers: at least 65% fewer on-screen
shard intersections than none, crash partners share a layer, split pieces keep their parent's),
`test_qtquick_block_spins_edge_glass.py` (3D Block Spins Edge Glass: only the side faces change, nothing gets darker so
the sheen and gloss stay, the glass visibly shows the picture edge-on, exact endpoints on every axis, resolver repairs
unknown values; negative controls drop the sheen and leak the glass onto a photo face), `test_scene3d_trails.py` (motion
trails: ghosts a fixed real time apart, oldest and faintest first; the ghost transform needs a motion-writing fragment
and draws only pieces that moved), `test_transition_warmup.py` (S11/S10 gradual warm-up: after warming, the first frames
of every registry-covered shared-3D transition compile nothing and allocate no scene textures or stream rings (and
compile no graphics or compute programs) across anti-aliasing, motion blur, trails, bloom and Edge Glass setups, and
park still releases every texture; a step compiles one program or allocates one texture unit, plainly, with no driver
compile threads; without a render size it only compiles; the size estimate before any render is never smaller than the
window; the background node's own program is a step; steps run only on spaced rendered frames and stop when done or
cancelled, and a starting run cancels them; the next Random pick is reserved when the displays go idle and taken by the
next rotation, replaced if it left the pool, and busy displays get nothing; the next batch meets the warmed spec and
prepared geometry unless Settings changed; completion and the startup reveal trigger it), `test_scene3d_grid.py` (the
bendable grid: one winding, exact closed coverage, density by tier and aspect, a flat grid draws the photograph, normals
face the viewer and follow a bend), `test_scene3d_camera.py` (the shared camera: overscan is the least zoom that covers
the view, a moving camera never exposes frame edges, shake is deterministic and bounded), `test_scene3d_uniforms.py`
(per-frame uniform blocks: driver-reported std140 offsets equal the Python layout, values arrive, the previous binding
is handed back; partial named updates reach only their owned block even when the generic UBO binding changes, and draws
before an update keep their values), `test_qtquick_beam.py` (Beam: the path starts and ends a reach off the picture at a
steady pace, the brightness only gains, the last cure and spark finish before the run ends; both pictures exact beyond
the beam's reach and the new one once cured for straight and diagonal directions (an unwindowed glow fails 6, a cure
that never finishes fails 5), near-end continuity, scorch only behind the beam and darker there, the colour tints only
the beam and its light, sparks only mid-run and gone at the end even on a one-second run (uncapped spark life fails),
warm-up compiles and allocates nothing per run, resolver repairs), `test_qtquick_cube_turn.py` (Cube Turn: the turn and
dolly mirror end square on with the camera home, exact and continuous ends for every direction and tier, the new picture
arrives from the side the box turns away from (a swapped turn fails), gloss touches nothing at rest, warm-up builds the
box, park/release, resolver), `test_qtquick_liquid_lens.py` (Liquid Lens: every Stops value plans the middle first and
seeded pitstops inside the picture, larger at each, flooding past every corner; the lens settles at each stop and only
steps up in size; the dome is an exact spherical cap and the shader helpers equal their mirrors on the GPU; exact and
continuous ends; it appears in the middle and shows the new picture at each stop; ripples run out while the far picture
is untouched; Refraction changes only the lens; warm-up compiles everything; resolver; stored origin and droplets are
dropped), `test_refraction.py` (a flat layer bends nothing and a tilted one bends toward the thicker water, dispersion
spreads channels around green, Fresnel spans f0 to 1, GPU equals the mirrors), `test_qtquick_membrane.py` (Membrane
Turnover: every part turns and fades by 0.92 along the sweep, exact and continuous ends for every sweep and tier, the
twist begins where the sweep comes from with the new picture showing there (a reversed sweep fails), Gloss touches only
the moving membrane, warm-up compiles and allocates everything, park/release, resolver); `test_sheet_fold.py` also
proves the sheet twist: cross-sections keep their width, stay in front of the plane and land reversed, GPU equals the
mirror, `test_qtquick_surface_tension.py` (Surface Tension Merge: pools spread over the picture and the flood passes the
threshold everywhere before the meniscus settles, exact and continuous ends, pools of the new picture grow over the
untouched old one, each exactly away from the edges, Gloss touches only edges, more pools make more boundary, warm-up
compiles everything, resolver), `test_meniscus_field.py` (compact kernels, two near pools bridge into a neck, signed
distance matches the true one near the boundary, the groove rises on both sides, GPU equals the mirrors),
`test_qtquick_chromatic_shear.py` (Chromatic Shear: no shear at either end and layers turning red first, exact and
continuous ends on every axis, seams run across the shear axis (rows for horizontal, columns for vertical), the middle
is neither picture nor a plain crossfade, Spread 0 is exactly the spectral change, more slices make more seams, warm-up
compiles everything, resolver), `test_spectral.py` (weights sum to one per channel and run red to violet, GPU table
equals the CPU one), `test_qtquick_depth_cascade.py` (Depth Card Cascade: cards start along the sweep and every card
projects clear of the frame at the end of its flight, before 0.95, exact and continuous ends for every sweep and tier,
the cards near the sweep's start lift first over the new picture, Shadows only darken the new picture, warm-up compiles
everything and park drops the cards, resolver), `test_depth_cards.py` (the partition tiles the picture exactly without
overlap and stably, poses are rigid, shadows fall away from the light, GPU equals the mirrors),
`test_qtquick_capillary_bloom.py` (Capillary Bloom: the cost falls several times along channels and the fibre noise
equals its exact-integer GPU twin, exact and continuous ends, the dyed area only grows and covers the picture by the
fill, Fibres reshape the fronts, warm-up builds the whole field in bounded steps so the first frame compiles and builds
nothing, park drops it, resolver), `test_propagation_field.py` (Capillary Bloom's own recipe on the tests' compute rig,
`tests/_gl_compute_rig.py`: the GPU arrival equals the CPU geodesic mirror, never exceeds the straight-line bound, runs
ahead along a cheap channel and is round without one, extent is the largest arrival, repeated builds are bit-identical
at 1920x1080 and 256x144 (the in-place relax failed with up to 1,128 values differing, R-203)),
`test_qtquick_edge_bloom.py` (Edge Bloom Reveal and the edge field: GPU ridges and flooded distances match the CPU
mirror, contour seeds on a slanted edge lie on a straight line (texel-snapped seeds scatter 0.29 texel RMS and fail),
everything fills and all light fades before the end, exact ends, light first on the new contours and the fill reaching
them before flat regions, Glow only adds light, Next Picture glows in the next picture's colour, each field built once
per run into its warmed textures and dropped at park, resolver), `test_photo_colour.py` (majority colour with first-seen
ties, vivid accent over grey, luminous glow), `test_qtquick_vhs.py` (VHS Distortion: tracking and hold settle by 0.97,
tearing leaves most lines clean, exact ends both ways, all strengths at zero is the photographs rolled into place with a
dark bar, each strength changes the picture, warm-up compiles everything, resolver),
`test_qtquick_volumetric_dissolve.py` (Volumetric Dissolve: everything finishes by 0.93 with releases inside their
window, the front starts where the sweep starts, a bounded grid, exact ends and near-ends for three directions on every
tier, unreached cells exactly the old picture, Center Out reveals the centre first, mist only behind the front and never
at the ends with texture unit 3 handed back, a warm-up that allocates the population and leaves the first frames nothing
to compile or allocate, park drops copies and population, resolver directions and repairs),
`test_release_media_transition_loop.py` (the transition showcase loop through the production host: there and back with
both ends and the rest exact), `test_qtquick_jigsaw.py` (Jigsaw Piece Flip: knobs differ in shape across a layout, the
pieces cover the picture exactly with counter-clockwise simple ear-clipped faces at three aspects and piece counts,
neighbours hold bit-identical cut points including corners (per-edge corner arithmetic fails), vertices lead with the
flat front faces and stay on the picture, a corner order starts at its corner and turns pieces away from it,
random-start and unordered orders are seeded permutations, every piece lands and every cut line is gone by the end and
the flip pose ends turned with its outline mirrored, exact and continuous ends on every tier, the order's corner turns
to the new picture first, a warm-up from COMPUTE-prepared pieces leaves the first frames nothing to compile or allocate
and park drops the pieces, resolver orders and repairs), `test_sheet_fold.py` (the two-sided helpers of a sheet equal
their CPU mirrors on the GPU), `test_qtquick_disintegrate.py` (Disintegrate: the schedule keeps both ends exact and the
grid bounded, frames before the first release and after the last death are the photographs exactly through the
population path, a frame renders identically twice, the GPU's live grains equal the CPU mirror's in id order, the wind
blows the way its label says on both axes, a warm-up that leaves the first frames nothing to compile or allocate
including the population, park/release, resolver repairs), `test_scene3d_population.py` (S16/S18 compacted population:
the transitions' own texts and values on the same rig: exact live ids/slots/states/indirect count against a CPU
reference up to 300,000 members, order kept through membership changes), `test_qtquick_page_curl.py` (Page Curl: the
roll bends without stretching and leaves the page level, its radius grows by its pitch per turn, the line starts at the
page, keeps an even pace through the middle and ends with the roll gone and no shade, the roll's GLSL equals its CPU
mirror on the GPU (a drifted roll angle fails), exact ends on every tier, the flat page and the uncovered new picture
exact (shade as the mirror predicts) away from the roll for corner and edge origins, near-end continuity, every origin
peels from its own side, gloss only on the peeled sheet, a warm-up that leaves the first frames nothing to compile or
allocate including the tier's grid, park/release, resolver origins and repairs), `test_qtquick_blinds_slats.py` (Blinds
3D Slats: exact ends, slats at rest are the photographs exactly and the wave runs first to last on both axes and every
tier, judged through the schedule's CPU mirror (a drifted GLSL schedule fails), turning slats differ from both
photographs, gloss changes only turning slats, near-end continuity, a dormant Flat style, a warm-up that leaves the
first frames nothing to compile or allocate, park/release, resolver axis choice and repairs), `test_scene3d_compute.py`
(S15 compute seam and motion-blur tile max: exact column-then-row reference with ties and partial tiles, dispatch-owned
texture-fetch barrier before the gather, image units handed back, no compute without Motion Blur for every covered
transition consumer, fixed loud tile capacity, release/rebuild and failed compile/link cleanup),
`test_scene3d_stream.py` (S14 stream ring and std430 layouts: driver offsets/strides and values, restored indexed ranges
with untouched generic bindings, fence-waited slot reuse across unsynchronised frames, fixed loud capacity, GL-free
dormancy, release/retry/rebuild and failed-mapping cleanup), `test_scene3d_target.py` (the shared scene target for any
item rect: equals a direct draw, honours an inherited scissor, reuses its allocation, hands state back after a failure,
resolves in shaders and never through a blit, with or without bloom; motion blur leaves a still scene exact and smears a
moving surface along its motion only, both axes, 1 and 4 samples; an overlay leaves undrawn pixels exact, matches a
direct draw where drawn, mixes by its opacity, blends smoothed edges without a dark fringe (a premultiplied composite
fails) and refuses bloom and motion blur), `test_scene3d_glsl_mirrors.py` (every shared 3D library GLSL function against
its CPU mirror on the GPU, with a drifted-mirror negative control; the motion shader transforms keep the shader, add its
motion and refuse shaders they cannot handle), `test_scene3d_foundation.py` (bloom glows emitted light only and follows
each transition's setting over the tier, and a single-sample bloom target draws like a direct draw; motion blur blurs
only moving tiles, follows each transition's setting over the tier and is dropped at park; every other 3D transition
blurs its motion and is exact when a shutter moves nothing; each 3D transition's anti-aliasing choice decides its scene
target; the shared 3D library's departure solver, projection, shadows, 3D Detail tiers, exact endpoints and framebuffer
restoration per tier, High multisampling and `park()` dropping only the scene target), `test_qtquick_crumble_volume.py`
(closed fracture solids, parent-bound chip debris and release weighting), `test_qtquick_melt_surface.py` (bounded
implicit liquid surface), `test_qtquick_transition_material_settings.py` (canonical material ranges), and
`test_qtquick_future_transition_gl.py` (actual endpoint/near-endpoint pixels, seed/option/direction sensitivity and
retirement). `test_qtquick_organic_transition_renderers.py` no longer owns actual-driver compilation.
Registry/request/default/Settings tests remain the integration authority. Oscilloscope (the 2026-10-11 rework):
`test_oscilloscope_rework.py` (a steady tone's trace stands still at a rising crossing, every bin's low and high survive
a long span (an interpolating subsample fails), Detail removes hiss and keeps the tone, Phase widens a thin figure
within its cap, spans convert at the capture's real rate, a trace cached before the source was ready is rebuilt, stale
onsets flare nothing and fresh ones rise then decay, the capture history stays contiguous within one
generation/activation/demand epoch and keeps whole oversized blocks, the engine drops history once demand ends, restored
Custom snapshots never bring retired keys back, frames admit only whole bounded traces, and real offscreen GL: a flat
beam on its row, graticule only off the beam, Glow 0 allocates no emission, bit-identical repeats, quarter-turn
rotation, full release) and `test_oscilloscope_trace_calm.py` (the trigger finds a chord's previous trace again where
the old 11 ms search did not; Trace Calm 0 is the plain trace, keeps the new loudness, lets a louder trace in at once,
steadies Trace and Ring without changing their size, leaves Phase alone and restarts on a new span) and
`test_qtquick_visualizer_oscilloscope.py` (readiness, the stale-source fence, afterglow aging, onsets taken once, layout
per display, dormancy). `test_visualizer_mode_settings_spec.py` holds every spec'd Visualizer mode's Settings
(`core/settings/visualizer_mode_settings.py`; membership from `iter_mode_settings()`) to the canonical defaults and
bucket states, the registry prefixes, the model (clamps, repairs, round trip), the appliers (each control on its logical
or presentation owner, the renderer's parameters); the control types read and persist as declared (percent and
multiplier labels, whole numbers, indexed choices). The Settings bodies themselves are the Studio-owned preset row and
launcher: their controls, conditions and save/reload are proven through each Studio by
`test_visualizer_studio_parity.py`. `test_transition_settings_spec.py` holds every transition's Settings spec
(`rendering/transition_settings.py`) to its defaults section (exactly its fields, defaults admitted unchanged), the
registry, request admission (page numbers clamp to the page's ranges) and the real Settings tab (every declared control
and direction built with the spec's range and choices, saved and reloaded); a new spec is checked by it automatically.
`test_tendril_retirement.py` permanently guards the rejected Tendril capability against registry/default/runtime/source
resurrection and verifies stale persisted state is pruned.

Recorded-response migration checks use frozen fixtures and identical clips; full logical-series equality also protects
styling and parameter projection, and remains separate from actual GPU/physical pixel acceptance.

`test_extruded_settings_spec.py` crosses the real body and source/application seams: typed renderer values apply once,
descriptor-projected source values create no private authored attributes, and shaping/ghost aliases reach their existing
consumers once. Rainbow/shape/smoothing Custom loads are silent; saved shadow values survive while availability remains
disabled on load/reset; orbit and external Bar Appearance stay outside the body payload. Independent Rainbow Ghost and
ordinary ghost detail conditions retain their behavior. Fixed-recording equality uses the same frozen-fixture
discipline.

`test_spectrum_settings_spec.py` checks canonical/legacy input precedence and one write to each existing runtime alias,
source shaping and capture-style projection, independent ghost/Rainbow routes, and saved radii beyond the UI range.
Spectrum cases in `test_visualizer_settings_plumbing.py` use the real body/editor for silent load, nested blockers,
render buttons, conditional rows and mirrored/linear lane/notch migration rather than fake controls.

`test_sphere_settings_spec.py` checks one application per actual consumer, configuration-only frozen-bundle identity,
authoring-only Finish, malformed trusted runtime errors and strict enum ingress. Its real body checks visible disabled
children with latent values retained, direct spec tracer hydration, precise Frequency Zones, RGBA alpha, Finish axes and
recommended markers. Shared condition coverage proves availability cannot be overridden by an enabled condition, while
immutable declaration membership is reused during repeated parameter extraction. Existing Sphere source/audio/orbit and
lazy-body suites retain their production contracts; recorded equality uses frozen fixtures rather than curated art.

Quick transition ownership is current. Do not restore old compositor transition presenters to satisfy stale tests.

Protect:

- canonical registry/settings/activation parity;
- authored shader/math and exact endpoints;
- request/run generation fencing;
- lazy implementation/resource ownership;
- transition completion/lifecycle;
- no transition-driven background scheduler feedback loop.

Real-GL/capture oracles supplement source/uniform tests when visual effect semantics cannot be proved statically.
`Docs/Guides/Transition_Change_Checklist.md` owns the change procedure.

### 6.7 Media and runtime services

Shared service tests target current service ownership directly. Old `MediaWidget`/deleted manager anchor setup is not
integration authority.

**System-audio / OSD gate:** the read-only native callback registration module runs directly on Windows with
`python -m pytest tests/test_core_audio_callback_native_probe.py -q --tb=short`; no environment-variable gate is used.
Shared system-audio source and Media lease integration are covered by `tests/test_audio_shared_source.py`,
`tests/test_audio_event_qt_bridge.py`, `tests/test_audio_event_session.py`, `tests/test_system_mute_runtime.py` and
`tests/test_media_generation_recreation.py`. Native registration alone cannot prove external event arrival; require
bounded hardware evidence when the callback/device-lifecycle seam changes.

`tests/test_visualizer_hears_media.py` drives the real manager, Media cards, Media runtime and Visualizer owner with a
made-up player (`tests/_media_play_rig.py`): the Visualizer follows the music with and without a card, hears it before
every card, hears on when cards close or Settings changes the player, and holds nothing once retired.

Current injection/admission belongs to `rendering/widget_runtime_services.py`, retained Quick family binders/models and
the actual runtime-service implementations. Preserve event-driven media ownership, bounded reconciliation/watchdogs,
generation fencing and clean family dormancy/retirement.

Shared scene3d resource regression routes are in `Docs/Reference/Scene3D_Resources.md`: real DSA mesh drawing and
binding isolation, linked-program sampler lifetime, immutable reflection/scene/post allocation, partial-failure
retirement, and real reflection/multisample state restoration on failures. `test_scene3d_dsa_targets.py` checks named
target construction and allocation failure cleanup.

**Pause, AUTO-PAUSE and Auto-Resume:** `test_pause_owner.py` (the one owner and its composition), `test_auto_pause.py`
(the triggers on a manual clock), `test_auto_resume.py` (what may end an automatic pause, random event orders that
never end a user, Settings or Minimize pause, the guard behind the resuming input, and the real Raw Input registration
with one posted message: no test injects input into the PC), `test_display_power.py`, `test_waking_input.py` (its spent
clicks on a real display's own scene, shown but never on screen: R-299), `test_cursor_shapes_over_controls.py` (the
pointer's shape over a live control, Edit's links and resize edges and PAUSED, also after a rest: R-304),
`test_paused_click_resume.py` and `test_accessibility_pause_section.py` (the rows). A real hand on the mouse and a real
display wake need the displays on.
`test_screen_labels.py`: a monitor back from a wake under the other one's output keeps its own identity (R-300).

### 6.8 Caches, prefetch and long-lived workers


Cache tests protect useful bounded caches, ownership and reclamation, not arbitrary low memory numbers. Do not “fix” a
cache test by destroying hot-cache value or turning event-driven work into polling.

Historical Bugs R-82/R-83 and related worker/lifetime records own the mechanisms that justified permanent regressions.
`test_network_tls_context.py` protects the one verified direct-socket TLS context (R-98). Memory-owner bars (R-99):
- `test_image_pipeline.py`: consumed derivatives leave the cache.
- `test_native_thread_pools.py`: one OpenBLAS thread in the app and its spawned workers.
- `test_settings_manager.py::test_settings_reads_leave_no_reference_cycles` The test suite should encode their surviving
  invariants rather than repeat the incident diary here.

`test_image_prefetcher.py` protects bounded source batching, cooldown, cancellation and stale-cache fencing.
`test_image_prefetch_transport.py` crosses the production construction/packed-response seam, including a spawned
worker's near-aspect FILL request, detached QImage lifetime and malformed/cancelled shared-memory retirement. Manifest
rejection retains expected/actual geometry and complete spaced paths in console diagnostics.
`test_image_worker_prefetch_batch.py` spawns the image worker, proves Qt byte parity for ordinary Smooth and exact
foreground/batch parity for every canonical resample filter with/without sharpening, and rejects repeated source
decodes, mixed-quality inputs and over-budget batches. Transport fixtures reject mismatched filter/sharpen manifests as
well as geometry, and pipeline fixtures isolate every canonical filter/sharpen quality cache identity.
`test_image_quality.py` guards bounded visible-region FILL work, sharpening halo, severe-reduction detail and opaque
source ownership; `test_resample_filter_settings.py` and `test_display_tab.py` preserve old Lanczos selections and
round-trip the new enum without retaining a second setting. The mechanism and measured scope are in
`Docs/Reference/Image_Quality.md`. `test_async_image_processor_current.py` checks exact FILL coverage at near-matching
source/target aspect ratios, with no black edge padding for RGB or RGBA, and pixel-exact odd-width Qt/Pillow row-stride
conversion. `test_frame_trace.py` protects explicit parent-handoff attribution and interval-overlap counting; these
automated bars do not close two-display performance acceptance.

### 6.9 Build/package evidence

`tests/test_build_layout.py` protects canonical publication, QRC regeneration/inclusion and the current-build evidence
contract. Standard, Diagnostic and Dashboard workers must request a Nuitka XML report and write one compact footprint
JSON after publication. The JSON records artifact/published bytes, file count, top-level buckets, largest files and QRC
source-vs-generated-binary-pack sizes; the `.rcc` bytes are the deployed Qt resource representation and generated Python
resource modules are explicitly excluded from product workers. The report files live directly under `logs/`, so ordinary
LOGZIP capture includes them without a second collector or scheduler. Package exclusions require evidence from the
**current** build report for the actual import/plugin owner or dead payload, not source-directory-name suspicion.
`test_build_layout.py` also pins the authored QML import allowlist and the shared dead-family exclusion surface so a new
QML namespace cannot silently ship against a stale prune. `test_installer_contract.py` protects the two self-contained
Inno 6.7.2+ dark installer contracts, Build Foundry Inno 7/6 discovery, pre-compile stale-output retirement,
transparent-ICO Setup/Uninstall branding, retired-BMP boundary, QRC-owned-image boundary, ICO-first solid-compression
ordering and Dashboard single-payload-copy rule. These are static packaging bars; successful Inno 7.1 compilation and
eyes-on installed wizard/DPI behavior remain physical/operator evidence when that seam changes.

`tests/test_godzip_foundry_core.py` owns the GODZIP transfer-safety contract: manifest/hash/debris semantics, reversible
apply, repository-local Foundry state, hidden internal Git child processes, embedded `.godzip/workflow.md`, and the hard
exclusion of `ui/assets/` from normal handoff payloads even when a caller attempts to force-select it. The embedded
workflow is explicitly an archive-handoff contract; it must not redirect Codex, Claude or another application already
working directly in the local repo. GODZIP CLEAN age classification must reuse the core hidden Git path; a cleanup scan
may inspect many archives and must never spawn a visible console per relation query. These tests do not authorize
deletion: cleanup likelihood remains advisory and only explicit debris/recycle actions mutate files.

## 7. Test infrastructure rules

### Destination profile

- every profile target must resolve to an existing file/node id;
- each target runs in a fresh subprocess;
- do not add obsolete coverage merely because it once represented a migration gate;
- add durable regressions for current behavior likely to recur;
- keep environment-specific coverage visible rather than silently dropping it.
- never wait with `QTest.qWait` around a threaded-render `QQuickWindow`: it keeps the GIL while processing events, and
  the first expose then deadlocks against the render thread's GIL acquisition. Use `qtbot.wait` or `QEventLoop.exec()`,
  which release the GIL (R-96).

### Goldens and replays

Do not regenerate goldens merely because architecture changed. If an approved product decision changes protected
behavior, state the behavioral change explicitly and update the golden deliberately.

`tests/test_music_recorder.py`, `tests/test_visualizer_record_capture_lifetime.py` and
`tests/test_visualizer_replay_capture_history.py` cover full-duration admission, stream publication/cancel/failure,
private-worker retirement, UI state, exact float32 history round-trip and source identity through replay. These do
not replace an operator real-music recording or physical mixed-DPR check.

**Distinguish the retired physical-host replay executable from the current deterministic offline replay.** The old
physical host is retired and must not be restored. `tests/test_visualizer_replay.py`,
`tools/visualizer_replay/driver.py`, `tools/visualizer_replay/floors.py` and `python -m tools.visualizer_replay` are
**active**, test-owned post-DSP replay authorities. The maintained `destination` profile includes the replay test. Its
offline logical/Quick-snapshot result is not real GPU pixels, live capture or scheduler evidence. Current
temporal/viewport tests provide complementary coverage; Bubble's specific protection is the stored references of
`Docs/Guides/Fast_Reactivity_Baselines.md`.

The deterministic replay uses committed synthetic feature clips under `tests/fixtures/visualizer_replay/v1/`,
**independent frozen settings** under `tests/fixtures/visualizer_frozen_settings/` and the reviewed reference at
`tests/goldens/visualizer_replay/reactivity_floor.json`. Test input and reference provenance must be checked together.
An old reference description such as *current authored preset zero* does not override the current test's explicit
`frozen_visualizer_settings` injection or license resetting an operator-editable curated preset. Normal Godzips may omit
the fixture/golden payloads; missing artifacts prevent independent recalibration from that handoff, not the operator's
installed-tree test run.
Saver runs (`tools/visualizer_live_check.py`, `tools/d1_run.py`) use the same set on one frozen profile,
`tests/fixtures/saver_frozen_profile/` (`tools/freeze_saver_profile.py`); the run rule is the live check's entry
in `Docs/Reference/Harness_Index.md`.

When a current Windows replay test is RED, report the exact measured mode output, floor and case, then inspect the
actual fixture, frozen input, reference provenance and current mode-owned consumer before classifying it as a stale
floor or behavioral regression. For unshaped modes, zero **Spectrum bars** can be correct while the independent mode
output remains active; Spline Curve (`devcurve`) `output_flux` measures its curve output, not the unused Spectrum bar
shaper. Do not silently lower/reseed floors, update historic artistic snapshots or restore phantom Spectrum shaping to
make the gate pass. A reviewed recalibration must demonstrate the intended behavior with test-owned inputs and retain
meaningful negative controls.

### 4x MSAA repeat-render noise (driver, 5 Nov 2026; was "Floor Give run-to-run noise")

The same frame rendered again through a 4x scene target differs by 1 level (rarely 2-3) on a pixel or two in Waveform
Ribbon (more often with Floor Give and mist) and on ~0.7% of pixels in Neon Lake. It is not renderer state: packet,
uniforms, every vertex position, fields, fog volumes, reflection and all four depth samples are bit-identical,
single-sample renders are exact (shown by a repeat-render test that went with the Python renderer), and no
barrier/finish/stream pinning changes it; the multisampled colour itself flips up to 3/255 per sample. Per-sample
Waveform floor shading removes it there but costs +1.2 ms (Floor Give off) / +2.0 ms (on) at 1080p, so it was not
taken. Tests compare such renders with `tests/_msaa_render_noise.py`.

### Static source assertions

Static tests are appropriate for:

- forbidden imports/owners;
- canonical defaults/manifest/reference paths;
- no timer/poller/thread additions;
- isolation/dormancy boundaries;
- exact shader/source contract fragments when runtime execution is unavailable.

They are insufficient for proving:

- QML layout actually fits;
- signal/lifetime ordering under Qt;
- OpenGL output;
- visual smoothness/reactivity;
- physical focus/input;
- installed multi-monitor lifecycle.

### Qt/QML sidecar

Runtime-shaped Quick/QML evidence must inspect both `logs/screensaver.log` and `logs/screensaver_qml.log`. A missing QML
sidecar means the Qt/QML evidence plane was unavailable; it cannot prove “zero QML errors.” See
`Docs/Guides/Qt_QML_Observability.md`.

## 8. Installed and physical acceptance

Installed eyes-on validation is mandatory when a change can materially affect pixels, timing, reaction, focus/input,
multi-monitor ownership or GPU behavior.

Examples:

- visualizer cadence/freshness work requires logs **and** eyes-on response;
- Bubble-touching work requires active music, not idle-only traces;
- Voxel Sphere reaction/particle changes require music, silence, loud passages and geometry review;
- real-GL shader/resource changes require the intended driver/context environment;
- Settings theme/backdrop changes require contrasting themes, live switching and the relevant native Glass/Acrylic path;
- widget normalization changes need normal/CUSTOM reconstruction and Save/Cancel/slot replay where applicable;
- multi-display ownership changes require a physical topology/hop lane when the seam is actually display-sensitive.

A unit/static green never overrules a reproducible installed visual or interaction regression.

## 9. Physical evidence routing

This guide does not maintain a list of historically accepted checkpoints or completed visual reviews. Closed evidence
belongs in `Docs/Historical_Bugs/` or the owning Guardrail/Reference document. Current tests should state **when** a
physical gate is required, not preserve a diary of when one once passed.

Rerun a physical gate only when the changed seam can affect what that gate observes: pixels, authored reaction/timing,
native focus/input, DWM/taskbar behavior, real driver/context behavior, multi-monitor ownership, or installed lifecycle.
Do not rerun unrelated families merely to refresh a suite count or checkpoint label.

A native Qt/GL test that needs a genuinely shown/exposed window for scene-graph/context creation shows one: its process
is not on the operator's desktop (§3.0). Offscreen-QPA/software rendering is appropriate only when it preserves the
evidence level being claimed.

## 10. Maintenance and completion rule

When changing tests or this guide:

1. count current `test_*.py` modules from source instead of copying an old inventory;
2. validate every maintained-profile target exists;
3. run focused tests first, then the maintained profile when appropriate;
4. classify dependency blockers separately from product REDs;
5. delete obsolete whole-file tests once surviving assertions are rehomed;
6. mark **NEEDS RUN** only for current tests that genuinely require another environment;
7. remove NEEDS RUN only after an actual intended-environment execution;
8. update this file in the same slice whenever test authority, maintained routing, evidence level, durability policy or
   operator-containment policy changes materially; do not append per-run diary entries;
9. put failure archaeology in Historical Bugs, not numbered checkpoint sections here;
10. keep tests off the operator's desktop by where their process runs (§3.0), never by a rule each test has to follow;
    pure/model tests create no top-level window. A physical focus/input/DWM contract is proved in a saver run or by the
    operator, not in a test;
11. never pin what the operator or user can edit (defaults, presets, copy): derive it from its owner or assert
    structure, and mark a genuinely fixed literal `EXACT-VALUE INVARIANT:` (`Docs/Guardrails.md`).

A test-affecting slice is complete only when:

- production behavior and test expectation agree on the current owner/contract;
- directly runnable focused tests are green;
- environment-blocked current coverage is described honestly;
- obsolete tests are deleted/re-homed rather than converted into permanent skips;
- `tools/check_defaults_authority.py` passes when defaults changed;
- maintained-profile membership is valid;
- installed/Qt/GL evidence is requested where static/headless proof cannot close the claim.

Git and `Docs/Historical_Bugs/` preserve history. `Docs/TestSuite.md` should remain small enough to answer one question
quickly: **what deserves trust now?**

### Feeds family regression routing

`tests/test_feed_core.py` protects feed normalization, image-optional validity, URL/magnet normalization, bounded
conditional transport, last-good cache durability/backoff and endpoint-isolated CUSTOM identity.
`tests/test_feed_projection.py` protects List/Grid/Compact projection and sparse per-story artwork.
`tests/test_feed_runtime.py` protects generation-shared source ownership, same-endpoint deduplication, active-lease
cadence recomputation, cache-first scheduling, manual refresh and retirement/callback detachment.
`tests/test_feed_news.py` protects the NEWS categories discovered from the canonical feed catalog, stable provider
identity, newest-first merge, publisher attribution, failure isolation, one lease per selected publisher and Settings
round-trip. `tests/test_feed_custom_slots.py`, `tests/test_feed_artwork_multisource.py` and the live-artwork tests
protect simultaneous CUSTOM/NEWS sources, cancellation/pruning, artwork eviction fencing and bounded warming.

`tests/test_feed_terminal_outcomes.py` drives real FEEDS owner/retained-model/NEWS/gate seams with controlled worker and
GUI faults: terminal cache/refresh/artwork/submission errors, cancellation health preservation, dispatch before/after
delivery, IO publication fencing, throwing-consumer isolation, inline completion, late-token protection, queued NEWS
busy with/without stories, source removal and retirement claim release. Linked NEWS artwork protects bundle continuation
through the gate and the cooldown boundary. `test_feed_core.py` also proves persisted backoff through restart and exact
deadline admission; runtime manual refresh must queue behind that same floor. These tests do not establish real network
fairness or native painted fade acceptance; new operator evidence remains the nonblocking contention watchlist.
Synchronous FEEDS fixtures must still model the production cadence contract: accepted runtime results carry a current
success timestamp, failures carry a retry/backoff floor, and any test-only collapse of the inter-source stagger may
remove elapsed waiting but must not bypass serialization or create a second scheduler. Do not add sleeps to make
serialized NEWS tests pass.

`tests/test_feed_f2_contract.py` is the family admission contract for **every registered FEEDS card**: every runtime
descriptor is identical apart from identity, every card supports the same independent X/Y `content_extent`, the Settings
section is descriptor-owned/lazy, QML owns no network/timer/remote image source, and foreground actions are HTTP/S pages
or validated magnets only. `tests/test_qtquick_feed_component_load.py` is the mandatory native `QQmlComponent`
compile/retained-visual gate and exercises sparse local Grid art, X/Y extent, stable child roles, real-artwork Edit
proxy, authored-surface containment and widget-wide semantic flip. `tests/test_feed_custom_reflow_contract.py`,
`tests/test_feed_header_parity_contract.py` and `tests/test_click_affordance_parity.py` protect freeform artwork reflow,
shared header/monogram semantics and hover language. Source-string checks do not replace the native component gate.

No deterministic FEEDS test should require live publisher access. `tools/feed_probe.py --catalog` is the separate native
endpoint probe. Remaining operator-only lifecycle/visual checks are the live checklist in `Docs/Reference/Feeds.md`;
there is no per-card promotion gate for already-admitted FEEDS identities; family membership is owned by the canonical
FEEDS registry/configuration, not by a copied card count.

### Steam inline imagery and disk-budget gate

`tests/test_steam_followed_inline_news_artwork.py` covers complete Steam Clan image-macro removal from preview prose, up
to three validated local article thumbnails, offline restart, invalid reference rejection, failed lookup negative
caching, independent game/inline cache pruning, and recovery of pre-thumbnail ranked/per-game cached article rows whose
preview contained image paths without image-reference fields. Assert cache-first visual metadata and full text
sanitation before the affected game's next rolling-news batch, with a second offline source lifetime; fresh-news
fixtures alone do not protect existing user caches. `tests/test_steam_profile_assets_events.py` additionally guards the
shared Steam asset writer/pruner. Source and cache fixtures retain game news and hub click eligibility when old records
have no source URL or contain a rejected article target; Qt staging verifies no extra public row publication is required
for a private link revision, portable QUrl file-path identity, a responsive thumbnail rail and preview text based on the
actual displayed thumbnail count.
`tests/test_qtquick_games_you_follow_staging.py::test_followed_inline_article_thumbnails_keep_local_sources_and_retained_slots`
is the *native* QML role/border/geometry/source-release gate; a green Python source fixture cannot certify appearance.
Disk caps are per-profile/per-cache-family, not proof of an aggregate installation-wide budget.

**Retained refresh and inner-shadow gate:** The native `tests/test_qtquick_games_you_follow_staging.py` exercise must
distinguish locally cached third-image availability from the image source of a third *painted* frame, including a
narrower two-image tile and a broad tall single-column three-image tile on the same retained model. It also checks that
artwork and thumbnail contacts exist while the tile's cached frame shadow stays separate.
`tests/test_qtquick_reddit_presentation.py` (both Reddit identities), `tests/test_qtquick_gmail_presentation.py` and
`tests/test_qtquick_feed_component_load.py` cover real retained refresh controls and QML readiness; hover treatment and
cursor require native interaction/physical evidence when that seam changes, not source-string assertions; automated
source tests alone never certify the painted interaction. `tests/test_qtquick_friend_pulse_presentation.py` covers
row/grid frame and avatar contact targets with unchanged authored dimensions. Preserve stable child-role identity, no
new image shaders, retained shadow-direction projection and safe normal/Edit hitbox gating. The source-only Steam news
tests do not establish Qt painted-state or shadow acceptance.

### Games You Follow | current regression routing

`tests/test_steam_games_followed_source.py`, `tests/test_steam_games_followed_projection.py`,
`tests/test_steam_games_followed_g0.py`, `tests/test_steam_games_followed_news_g0.py`,
`tests/test_steam_followed_shared_runtime.py` and `tests/test_games_followed_live_admission_contract.py` cover
followed-set provenance, bounded newest-first source selection, durable private cache and incremental maintenance,
generation/shared-owner retirement, projection and admitted runtime behavior.
`tests/test_steam_games_followed_g2_staging_contract.py` protects the staging/presentation contracts although the family
is now live; the filename is not a claim that the product remains unadmitted.
`tests/test_steam_followed_metadata_and_artwork.py` covers durable AppID name hydration/restart/negative retry, correct
attribution without title text, mixed/corrupt artwork and stale snapshots without live network.
`tests/test_qtquick_games_you_follow_staging.py` exercises actual Qt/QML retained slot identity, paint-capacity
equivalence, reflow, game-name projection and mixed-image rail/placeholder admission on Windows. A green automated gate
still does not prove real provider language accuracy, Steam's personalized What's New parity, hardware/network cost or
every live article route. Automated coverage does not certify a real provider article route. When link-routing/provider
ingestion changes, use a newly refreshed syndicated story that actually carries its validated original article URL;
legacy cached rows without one correctly fall back to the app news hub.

### Sphere drag momentum / wallpaper ban ownership (R129)

`tests/test_visualizer_view_orbit.py` protects Sphere presentation-clock inertia, finite settle/cancel and pose
persistence boundaries, including preset rebase without held keys. `tests/test_image_bans.py` protects zero-ban
no-lookup admission, hashed sentinel restart/clear, local-vs-remote canonical identity, queue skipping, preview/peek and
all-banned termination, plus context-menu routing. Both require the operator's Windows Qt runtime before reporting a
green gate; pure local source/execution probes are not real Quick/GL acceptance. The R128 focused result (140 pass)
predates these modifications.

## 2026-10-13 Neon Lake (`shockwave_grid`) terrain continuation / camera checkpoint

`tests/test_neon_lake_landscape_extension.py` uses test-owned lattice sizes to prove
that the authored editor 0..1 subgrid is preserved verbatim, all four sides overscan,
triangle and vertex-point UVs are identical, and mesh caching/reduced density holds.
`tests/test_visualizer_view_orbit.py` covers independent Neon Lake turn saturation for both
held keys and drag, plus the scale-dependent internal pan clamp and config reload;
Sphere/Extruded keep circular turn. Real GL/QSG acceptance is still mandatory for
cut-off edges, skyline contours, Glass + Vertices, celestial occlusion and cost.
Keep the operator's real recordings at
`F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings`
in the musical validation loop alongside test-owned synthetic replay fixtures.

### Neon Lake sky/GL continuity and glow gate

`tests/test_neon_glow_and_sky_composition.py` asserts closed canonical Glow bucket ownership, dependent visibility,
conservative celestial orbit headroom, continuous sky-before-depth ordering and matching colour/emission opacity
subtraction, plus deterministic, bounded visible panorama beat-star selection.
`tests/test_neon_skyline_occlusion_and_starscape.py`, `tests/test_neon_skyline_and_preset_retirement.py` and
`tests/test_neon_lake_landscape_extension.py` protect the accepted terrain-triangle skyline, actual continuation lattice
and retired Edge styles without freezing operator-authored Preset 1 numbers. These are structural/mathematical tests,
not proof of raster alpha correctness or musical presentation. After a GODZIP apply, use the project `.venv` and no
environment-variable commands. Windows GPU inspection must include full/partial-alpha background, terrain skyline and
rear horizon at low and high tilt, star events against quiet/loud recorded clips, and Sun/Moon halo with and without
active audio. Preserve the operator's local real-music recordings at
`F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings` alongside synthetic replays.

### Neon Lake horizon, sky and celestial acceptance

`tests/test_neon_final_horizon_and_beat_floor.py` checks the source-owned
Starscape Beat entry floor (**0.224**), which consumes the existing onset ring
without creating another detector, and protects continuous sky alpha/distant
terrain fade from rival false-horizon authorities. `tests/test_neon_visible_stars_and_horizon.py`
checks the same projected-camera star positions; `tests/test_neon_celestial.py`
exercises sphere/phase/rim physics and the common celestial mask that prevents
ordinary stars and beat-star emission from appearing through an enabled Moon or
Sun. Full-New and crescent phases, opposite orientations, and dark-side emission
remain required GPU image checks. A fully transparent or camera-culled body must
not leave an empty starless disc, and the body/sky/emission masks must agree.

GPU shader compilation and these structural/unit tests are **not** physical
acceptance for the horizon, reactive halo, star visibility or tiny-card LOD. Neon Lake is an accepted baseline; these
remain regression/extension evidence requirements and only a concrete new defect re-enters `Current_Plan.md`. Compare
silent/onset/sustained clips and the operator's
real-music recordings at
`F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings`.
Use the project `.venv`, and never mutate environment variables.


### Extruded Bubble historical recovery/regression notes

Extruded Bubble is an accepted baseline. The dated sections below retain failure mechanisms, negative oracles and
regression evidence from its recovery; their historical `[~]` labels are **not** current task status and do not recreate
a live recovery queue. New EB work enters `Current_Plan.md` only as a concrete reproduced defect.

### Extruded Bubble shader-interface crash gate (historical partial record)

`tests/test_extruded_bubble_shader_contract.py` is dependency-free and can run as
`python tests/test_extruded_bubble_shader_contract.py` outside Qt; it checks that each authored vertex varying
assignment has an output declaration in its own vertex stage, including the `vOpacity` bead-fade varying. The operator
observed `clusters vertex shader compile failed ... undefined variable "vOpacity"`, caused by stray `vOpacity = 1.0` in
both the cluster and particle vertex shaders. The source candidate removes only those two assignments. A temporary
offscreen Mesa 4.5/GLSL 450 compatibility check linked all nine authored production pairs after version substitution and
an unused shared vertex derivative substitution; this is **not** an OpenGL 4.6/NVIDIA production admission. The operator
subsequently reported 26 focused tests passed in 5.90 s and rendering works on Windows after that fix. Verify **all
preset** shader compile/link and complete full render passes, first-frame preparation, resize and clean release on
Windows before moving this blocker from `[~]` to `[x]`. Do not collapse, delete or overwrite any Extruded Bubble §10/§11
physical failure or its acceptance details.

### Extruded Bubble recovery acceptance (historical record)

Previously attempted near-field identity/lifetime and world-fixed orbit mapping are **retained as rejected source
history**: the operator found those added bubbles distracting and initially focused. The current implementation spawns
no separate near-field shells. A normal large bubble can enter shared near DoF only when its actual depth and authored
focus admit it. Also retain shader-managed bead-chain opacity/curvature/width, integrated travel for bead motion and
surface ripple phase, and the typed opt-in DirectionMapper midline (`tests/test_visual_controls.py`). The first
energy-travel correction did not pass: the operator saw idle movement FASTER than playback. Retest the current
music-integrated ambient/surface phase and 5× stream-distance bead climb; do not call phase-rate assertions visual
acceptance. The normal Windows focused tests require PySide6/OpenGL and the local test fixtures; absence of those
dependencies in an external analysis container is not a failing product result. Require a real shader compile/link,
premultiplied transparency/defocus verification and a motion review at quiet/first onset/sustained/decay on all seven
presets. The existing local real-music recordings at
`F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings` remain evidence; no replay was performed
here. Do not mark the renderer's visual fidelity, independent near-field authoring, ray response, settings retirement,
or breathing fixed from source-only or synthetic validation.


### Extruded Bubble wake-emitter ownership and micro-glass gate (2026-10-19, `[~]`)

`python tests/test_extruded_bubble_wake_contract.py` is a dependency-free *contract* test for live/retiring stable
emitter identity, pop/compaction stability, source-head-to-tail fade parameters, reset and zero-parent cases, and a
scene-lit microglass branch. `tests/test_extruded_bubble_shader_contract.py` protects vertex/fragment outputs. The 9
production shader pairs must also be compiled and linked with the actual Windows OpenGL 4.6 renderer; Mesa GLSL 4.50
compatibility linking is **not** native acceptance. Fixed buffers remain bounded to 2× `MAX_BUBBLES`, and retired
sources must be consumed only by the existing simulation and immutable frame seam; no extra clocks, GPU random emitter
authority or leaked GL resources.

At the time of this recovery record, these checks could not override the then-confirmed full-mode reactivity failure.
Bead shimmer must be assessed while moving under shafts in Presets 1/7; wake termination must be filmed at pop, fuse,
surface exit and ordinary disappearance, with the dissolution marching from its travel-facing end backward. The
still-open fused-cluster near DoF must have its own real-driver camera/Focus/Aperture acceptance. Use
`Docs/Reference/Extruded_Bubble/Target.md` and the dedicated investigation ledger when reproducing a related regression;
do not reinterpret historical source checks as visual acceptance. Preserve real-music playback evidence at
`F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings` as well as synthetic replay fixtures.

### Extruded Bubble: negative source probes versus physical acceptance (2026-10-19)

Native investigation evidence and reproducible tooling now live in the Extruded Bubble failure ledger §6 and Harness
Index → Extruded Bubble forensic tools. The `anything_mixed2` positive 2D/EB comparison, same-frame GPU zero-swell
intervention and production control probes are diagnostic evidence, **not new green acceptance tests**. The pre-recovery
Sustained Response consumer was dead; the current band-path candidate requires native validation. Idle means gently
collapsed/resting, not an oscillator. Legacy seam/no-visible-wrap/constant-projected-radius tests cannot establish world
invariance or correct perspective. This paragraph records the historical pre-acceptance state. EB is now accepted;
preserve these falsifiers as regression tools and reopen only the specific reproduced defect.

- [~] `tools/extruded_bubble_source_audit.py` is a **read-only diagnostic with expected negative findings**
      (camera-origin relocation, projected size cancellation, alpha-as-radius and double Particles Range). Run it as an
      investigation, **not** in the green test suite, and do not relabel its documented violations as passing
      assertions.
- [~] Two **removed** tests ("a bubble keeps its share of the view at any depth", which asserted the wrong product
      behaviour, and "turning a full circle never wraps a bubble on screen", which permitted camera-dependent world
      relocations because it only measured onscreen seam continuity) were **false visual oracles**. Never write their
      like again: neither is proof of proper 3D perspective, material birth/death fade or fixed world-space orbit.
      When rebuilding camera/opacity, replace these with identity-stable physical coordinates and actual pixel/opacity
      measures; preserve the old failure history.
- [~] A playback capture-capable agent or the operator must observe full-res images/video of a constant snapshot while
      turning the camera, and a fixed camera through quiet→onset→sustained→silence. Sample tracked IDs, projected
      radius, opacity, stream heading, rays and emission across several presets. Do not equate live
      `get_musical_intensity`/onset wiring or snapshot scalars with perceived reactivity: the user reports **no visible
      large/mid breathing at all**. Preserve all open EB checklists and mutable presets.
- [~] Micro-glass shader performance requires A/B capture on the **pre-micro-glass** and current full trees through the
      native core (`tools/visualizer_replay/native_stream_cost.py`; the Python capture
      `extruded_bubble_capture.py --passes` went with the Python renderer) with identical clip/Settings/size/tier, plus
      warmed-frame total GPU median/p90 and source call counts where available. Required at 1672×941 and 2560×1440,
      notably dense beads and Presets 1/7; compare both image quality (some chains shimmer) and costs. Rendering quality
      and GPU budget remain **unmeasured**, regardless of pass/link success. Source audit and source-only math do not
      justify a performance conclusion.



### Extruded Bubble full-dynamic reactivity negative controls (2026-10-19, `[~]`)

`& .\.venv\Scripts\python.exe tests\test_extruded_bubble_full_dynamic_audio.py` runs without Qt, user Settings or GPU.
It holds scalar musical intensity at 1.000 while exercising *different* bass/mid/high bands from the shared
original-Bubble feed and tests the **source-only** resulting separated large/mid swells, ray/stream/emission fields,
single Particles Range ownership and zero constant sine in the production band path. These tests must NOT be interpreted
as visible breathing: the previous scalar-only numerical tests were green while the operator saw nothing. **The
full-dynamic candidate itself has now ALSO FAILED an operator real-display retest (`logs3a0d4fa1176.zip`)**: large and
small bubbles still show no meaningful music-driven growth/shrinkage; maximum Sensitivity or enabling Dynamic Floor
gives only a small, rapid, repeating, musically unrelated pulse. All tested reactivity (idle/live, streams, beads, rays
and emission) is still `[~] COMPLETELY FUCKED`. Neither the successful test, the presence of bass/mid/high input, nor
source-side radius deltas permit a downgrade to partial success. Scalar-only fixture branches have been retired; tests
now provide the production band tuple and do not manufacture idle sine pulses. Real clips are in
`F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings`; require real input features matched to
actual rendered 3D pixels by operator or offscreen/capture-capable agent. Dynamic Floor must not be necessary for
breathing; maximum Sensitivity and Dynamic Floor are diagnostic toggles only and the current pulsing behavior with them
is an **explicit negative acceptance case**. For any new mode-dependent CPU work, verify no additional clock/timer,
source reader or permanent dormant cost.

Settings timeout independent gate: the 2026-10-19 `logs3a0d4fa1175.zip` has a failed Settings barrier with **one
`QuickDisplayVisualizerOwner` Python root**, but *no* remaining QObject/resource/thread/subscription. Run opt-in
diagnostic product to obtain failure-only `[LIFECYCLE_BARRIER][PYTHON_OWNER_REFS]` snapshots, then isolate the precise
strong reference; test repeated 3D preset change → Settings → reopen/restart transitions without weakening the barrier.
Keep fused near-DoF, camera world-space relocation, real opacity fades and micro-glass GPU performance separately open.

`tools/extruded_bubble_source_audit.py` is still a **negative** CPU diagnostic for camera, opacity, true perspective and
bead-direction faults. Its old double-Range *failure* is historical; its emission field must now report the
**single-Range source candidate** while remaining `[~]` until pixels prove it.

### Extruded Bubble: frame-trace evidence and full-dynamic pixel-value capture gate (`logs3a0d4fa1177.zip`, `[~]`)

- [~] **Decode existing trace, do not pretend it contains bubble geometry.** With the supplied
      `screensaver_frame_trace.bin` extracted to a local file, run
      `& .\.venv\Scripts\python.exe tools\frame_trace_report.py <full-path-to-extracted-screensaver_frame_trace.bin>`.
      This repo decoder reports 614,364 records, 15,012 logical publications, 12,693 Quick syncs, 12,245 draws/swaps and
      11,572 audio-analysis pairs; screen-1 lifecycle-aware steady median 11.503 ms, p99 19.202 ms, 23 gaps >25 ms, max
      124.832 ms. Its ~348.70-s monotonic span includes lifecycle and possible unrendered intervals. Frame trace v1
      tracks timestamps/event/revision/aux rather than real bass/mid/high, per-ID radii, instance attributes or pixel
      appearance. Never infer FPS from minute-bucket counts across lifecycle windows, or classify this as accepted
      reactivity.
- [~] **Prove mode config and per-feature ownership independently.** Crosscheck the archived
      `screensaver_spotify_vis.log` `[VIS_TECH_CONFIG] mode=extruded_bubble` lines with actual Settings-model/typed
      Range and capture at each logical publication. The archived 02:25–02:30 run includes Sensitivity 2.160, 0.910,
      0.770, 2.070 and Dynamic Floor-on, all without accepted visual changes. A technical-config line is not evidence
      that final `Breathing`, `Small Pulse`, stream, rays or particle uniform reached a GPU draw. Confirm per-source
      playback/generation/activation identity; do not use an extra audio-reader or timer.
- [~] **Use actual radius custody.** `extruded_bubble_traces.py` now provides required `body_bands` and uses stable
      population class rather than radius thresholds, but its default-control population mean remains illustrative only.
      `snapshot.breath` is the kick follower; signed per-object `swell` is the offset from nominal radius. Use
      `extruded_bubble_forensics` for actual input/Range/per-ID nominal and current radius, packed instances, view depth
      and first-order projected radius plus paired native pixels. The basic capture's `capture.json` has
      scalars/count/GPU/images, not this complete custody chain.
- [~] **Matched visual A/B is the actual admission gate.** On Windows with native Qt/OpenGL 4.6 and real recorded music
      in `F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings`, use
      `tools/waveform_studio_capture.py --mode extruded_bubble --clip <clip> --size 1672x941 --preset 1` as the
      offscreen image path (native core; the Python `extruded_bubble_capture.py` went with the Python renderer), and
      repeat for other clips/Presets 7, fixed camera and fixed operator-authored Settings; it is not by itself a
      per-bubble trace. Add explicit opt-in, bounded matching band/instance/pixel diagnostics and a contact/video
      artifact. Run silence→onset→sustained→release with Dynamic Floor off, then Floor-on as **failed-behavior
      comparison only**, and normal versus extreme Sensitivity. Compare the original accepted 2D Bubble's response as a
      reference, without editing it. Require large/small per-ID pixel-size/opacity series, ray ROI variation, water/bead
      movement in pixels/s, speck count/intensity and first loss-of-response stage. **Only operator approval or
      visual-agent capture evidence can resolve `[~]`**; synthetics alone are known false positives.
- [~] **Independent failures/budgets remain nonnegotiable.** Camera world-wrap/29.49-unit relocation, false perspective,
      radius-as-opacity birth/death, bead direction, fused-cluster near DoF, source-retirement wakes and micro-glass
      shimmer continue to contaminate image tests and retain their detailed target/ledger requirements. Compare
      micro-glass A/B warmed GPU pass and whole-frame median/p90 at 1672×941 and 2560×1440 and watch source-read CPU
      tick cost. Separately obtain Settings failure-only owner-referrer attribution for the retained
      `QuickDisplayVisualizerOwner`; do not relax the lifecycle barrier. When a concrete EB regression is reopened,
      acceptance evidence belongs in that focused target/investigation record rather than a chronological progress log.
      The `[~]` markers in this historical checkpoint record the state at that time; they do not reopen the accepted
      baseline by themselves.


### Extruded Bubble contracted-rest and recorded-response gates (2026-10-20 candidate)

`test_extruded_bubble_recorded_reactivity.py` runs the local real `anything_mixed2` clip through production logical
capture with test-owned settings. It protects large/small stable-ID contraction and expansion, a live Sustained
Response consumer, and slow pause settling of size/motion/emission/rays followed by class-specific resting radii.
Missing recordings explicitly skip the local gate rather than substitute synthetic music. The simulation's
normal-strength minimum-radius test covers every big/small record even when population movement would otherwise
remove big identities from a long pause. Zero reaction strength still disables size modulation.
Class metadata comes from actual successful simulation admissions, never assumed ID ranges: paced BEAM births
interleave large/small identities. Rest/crest endpoint tests, prospective-inlet rejection and quiet contact tests
cross the shared class transfer; particle Amount tests protect density-only radiance and zero-amount invisibility.
The actual-large recorded contraction/excursion assertions now pass after bounding phrase-edge support by current
body change; their original <.8 minimum/>1.8 active-span bars remain. Pause continuity compares an identical
continued frame so that musical contraction already underway is not misclassified as a pause snap.
Native idle/recovery and 2D comparison scope is recorded in Investigation §52, separately from CPU guarantees.

The old scalar-only oscillator fixtures and positive-only radius expectations are retired. Both tests and tools
must supply the same required band path used in production; live capture requires the canonical Bubble-band
getter rather than silently substituting pre-AGC or zero bands. Synthetic tests still protect activation/source
fences, onset consumption, smoothing and deterministic bounded population. They cannot approve visible fidelity.
Native evidence and the precise transfer/minimum-size comparison belong in the failure ledger §7; physical
acceptance, collision geometry, camera/perspective/fade/DoF and material parity remain separate live gates.

`test_extruded_bubble_renderer.py` also protects the actual Deep Light softness consumer in native pixels
(previous 0/1 output was identical), both light types' shaft-threshold mapping, dim nonzero ray rest and full
authored loud strength. The real-recording ray-probe grids are component interventions, not musical or physical
acceptance. A changed softness image does not alone establish the desired broad shaft profile.

`test_extruded_bubble_bead_gpu.py` runs the actual production procedural bead generator on native GL and reads
diagnostic geometry. It protects free/attached ±10% musical size bounds and strictly smaller physical/projected
beads than parents across deep contraction, expansion and low alpha. Wake tests protect independent nominal
radius retention through retirement. The resting-sway test checks velocity amplitude as well as slow phase;
recorded pause tests require sparse nonzero emission after downstream density shaping. Native appearance and
the shared scene's still-open world/projection/fade defects remain independent of these numeric bounds.

Population gates separately cover normalized driver bounds and down/up target reversals: retiring identities
retain ceiling slots until their fade completes, so a four-large setting cannot admit a fifth replacement.
The recorded hot-vocal hold clears new events/transients before comparing small held support; repeating a
recorded onset every tick is an invalid steady-body oracle. Whole real passages remain necessary to reject
dead small bubbles or overlarge transient peaks. The native coverage probe documents the independent fused
off-axis ellipse; it is a negative diagnostic, not an acceptance test blessing that shape.

Emission consumer gates exercise the production renderer's actual uniforms/draw allocation at reduced quality:
zero Particles removes snow/fizz, and two stable wake owners retain per-owner budgets. Native generator readback
includes both sources and retirement. A separate production snow-fragment/OIT draw at opacity 0/.25/1 rejects
the former dead varying; vertex-only opacity assertions cannot protect this defect. Bead Chains Range modulation
remains independent of the resolved Particles amount. These checks do not accept density, musical birth/lifetime,
depth readability or performance from a short offscreen recording.

`test_extruded_bubble_world.py` exercises physical upstream faces/area weighting, production column-source entry,
near-depth stream bases, expanded versus contracted contacts, continuous admitted-edge fusion, third-member
growth/pruning, gradual ongoing bounce (including an existing cluster) and gentle opacity-only pops. These tests
replace the invalid normalized-size/contact assumptions; nominal size cannot stand in for current physical radius.

`test_extruded_bubble_world_gpu.py` executes production ordinary/union shaders with a float OIT readback: shared
pinhole center/edge silhouettes, finite near-plane/eye-inside coverage, a bound enclosing the eye while all actual
members remain outside, forward exit normals and real reflected/transmitted material output, separate lifetime
opacity and exclusive near-layer admission with aperture. Shared optics tests protect core/wall-origin Fresnel
weights as well as pre-existing external traces. Coverage diagnostics alone cannot validate actual inside shading.
The small-shell material gate varies authored thickness at the same ~4px ordinary/union geometry; the former
1.5px minimum substituted identical walls and fails. This protects material authority, not whole-field idle visibility.

`test_extruded_bubble_camera_bounds.py` crosses joint world-eye admission, runtime configuration and capture/settlement:
pose/lens/corner/Light Type extremes retain a three-unit ray path and legal near plane; long outward holds discard
overshoot before reversal; constant-pitch cycles and production changing-pitch intervals agree with rebased motion;
mouse orbit and pan/dolly retain one flight gesture. The native lazy-bucket gate verifies all four 3D camera markers,
Aim, actual arrow events, closed hydration and normalization before synchronous saves with nonzero pan/FOV changes.
These do not establish whole-field idle readability, actual compositor drag feel or performance neutrality.

Production renderer observations require invariant shell/wake/union/proxy uploads and world stream during camera
changes. GPU generator readback independently protects chain/snow/wake positions/radii against pose/pixel changes, and
glowing specks must occupy the shared fixed volume rather than the former origin-biased radial halo. Prepared frames
still must compile/allocate nothing through yaw/tilt/zoom. These are bounded architecture/consumer gates; at this
historical checkpoint, operator glass volume, glow/debris/fog, depth hierarchy, density, cadence and physical musical
acceptance remained open.

The clean-body response gate pairs identical continuous bands with/without onset events to reject event-tail size
inflation while retaining event light/motion. It also challenges changing vocals under held bass, continuity around
the old .01 quiet threshold, gradual silence, and absolute SAME-ID span strictly inside `anything_mixed2`'s active
4–8 s phrase. The latter cannot pass merely through tiny rest at the recording's start. It does not establish
relative-excursion or minimum-size parity in the separate first-window comparison; those remain explicit failures.

Passage-role falsifiers additionally hold bass/max-level at .9 while changing only vocal/high bands with no onset
events: ordinary small size, stream, drift, emission and rays must all change. Soft large bubbles must breathe
strongly downwards without acquiring loud-passage sustain; the Sustained endpoint must support large loud bodies
without adding an inflated held-small floor. These logical/control gates do not approve material/depth appearance.

### EB-R32 Settings-entry and Shift+WASD camera smoke (2026-10-21, `[~]` unaccepted)

From the repository root on native Windows, use the short targeted command:

```powershell
py -3.14 -m pytest -q tests/test_extruded_bubble_flight_keyboard_native.py
```

The first file constructs all EB visual-control descriptors using real Qt and checks full Shift+A/D flight routing. The
second constructs the actual Settings page and expands every lazy bucket while asserting bucket registration, catching
callback exceptions that may otherwise only print to stderr. This is a narrow crash gate, **not** a lifecycle/visual
acceptance. On a repeat of `describe` line 361 compare the launched app's source/build with the actual R31/R32 Godzip:
R30 had the failing line at 361, R31 at 363. Preserve strict retirement barrier and do not rerun chunked suite for this
issue.

### EB-R33 quiet→loud Range authority audit (`[~]`, no visual acceptance)

No renderer or Qt required for the controlled calculation:

```powershell
py -3.14 tools/visualizer_replay/extruded_bubble_range_energy_audit.py
```

The focused native + logical Settings gate (only if needed):

```powershell
py -3.14 -m pytest -q tests/test_extruded_bubble_flight_keyboard_native.py tests/test_extruded_bubble_range_energy_audit.py
```

This documents all nine current EB Range consumers. A green source probe neither means the left/right handles correspond
literally to silent/full output nor means visual reactivity or lifecycle passed. No full chunked suite requested.

### Extruded Bubble SCENE throughput

SCENE geometry tests compare source-conditioned mean passage against independently sampled physical exit tracks
for floor/corner/oblique flow, plus exact vertical/horizontal distances. A low-crowding Surface flow protects
steady occupancy near the authored target with unchanged per-class admission and global caps; the former longest-axis
consumer fails this production gate. Native all-angle density and actual GPU/contact cost remain separate.

### Settings hierarchy connector rails

`test_settings_bucket_tree.py` uses native widget geometry/pixels to falsify nested last-child termination,
conditional hiding, collapse, lazy insertion, sibling-column alignment, resize, 1/1.5/2× paint scaling and
explanatory/status-caption exclusion through the actual shared status owner. Combined with bucket persistence,
real EB lazy UI and shared-style tests:29 pass. Representative native captures are in `tmp/settings_tree_native/`
(Steam, Clock, Feeds, EB;150% screen DPR/light and dark theme). These do not replace operator visual review or
physical mixed-DPI monitor movement.

### Framed 3D control hints and global glyph preferences

`test_visualizer_control_hints.py` crosses canonical defaults/model, cached scene projection, deferred General
save/flush/disk reload/reset, initial/new-display mode admission, lazy roots and actual retained QML hover/clicks.
Native tests cover expiry inside, internal motion, actual menu coverage, Ctrl suppression, re-entry, disabled/
hidden/mode observer retirement and Loader QObject lifetime. The image adds no input hitbox. RCC freshness and immutable
asset hashes protect the packaged thicker artwork; a packed-byte receipt precedes source-input cleanup. Representative
large/small90% hint and General captures in `Evidence/2026-10-23_3d_control_hint/` use production retained QML over a
frozen EB background; they cannot accept live EB scene/idle appearance or installed/mixed-DPI behavior.

Root connected validation:45 focused hint, glyph, retained hover/input, glow/settings and RCC checks pass;
resource freshness verifies182 current assets. Operator visual acceptance remains open.

### EB idle particle energy at the raster floor

`test_extruded_bubble_particle_idle_gpu.py` now exercises production vertex AND fragment stages into HDR MRTs:
subpixel colour retention/no idle glow, resolved contraction, zero radius, exact active reference and continuous
floor crossing. The contracted-energy negative control loses15/16 light and fails. Connected renderer/procedural/
shader/fade checks:47 pass; final fade counterfactual:3 pass. Source/wall/exit comparisons preserve contracted
physical fade widths after authored energy is separated. Native P1/P7 evidence and scoped P1 visual acceptance
live in `Docs/Reference/Extruded_Bubble/Investigation.md` §57; other-preset and long physical lifecycle gates remain.

### EB restored BEAM and independent SCENE lighting


Neon material tests retain celestial-body occlusion behind land/water even at zero material alpha. A body-only
control and independent painted coverage mask prevent black-only/vacuous passes. Body alpha blending is tested
in unobstructed sky, not by placing the distant Sun/Moon in front of terrain. The shared geometry tests use
`BasinView.item_point`, the actual style/density-dependent basin mesh, framed card clipping and live Sphere Edit orbit.

`test_extruded_bubble_shaft_extent_gpu.py` checks the restored Source/End axial fades, broad footprint,
rigid/camera independence, degenerate effective paths and actual source ownership. The rejected finite-cone
assertions/helpers are retired. Width is a rendered footprint control, protected by production fan/backdrop
checks; it does not claim a physical source aperture.

`test_extruded_bubble_world_shaft_gpu.py` now checks SCENE only: actual water-plane backprojection, radial
Deep Source density, camera independence, live softness/flicker/shimmer, canonical light geometry independent
of strength, beam-control invariance and finite tank support. Independent box/medium quadrature checks the
40-step integral/centroid. Production-main shadowing retains the fixed18 negative control for SCENE only;
BEAM intentionally retains its accepted selective approximation. A behind-emitter blocker cannot shadow Deep.
Pending falsifiers must cover continuous SCENE fan support and a Surface fan with zero procedural density:
its attenuation must sample actual contributing medium rather than the eye. Existing passing tests do not
close those newly identified gaps.

Lazy Settings tests protect BEAM/1x defaults for seven existing presets, reversed bucket construction,
conditions, save/hydration and independence from Emission Geometry. Backdrop tests protect side/away SCENE
scattering and meaningful Deep BEAM width without changing SCENE. Actual MC capture provenance, fixed ray
intensity limitations and remaining moving/music/physical optics gates are in Investigation §63.

### Held-left framed orbit

The23 October archived failed-selector reconciliation passes46 checks for the42 logged failures after
contract-correct selector/parameter updates. This is not a full-suite or visual acceptance claim.
Generic Settings tests hydrate actual buckets. SST tests isolate physical screen identities and retain
nonempty binding authority. Native glyph tests complete the existing hover reveal through `QEventLoop.exec()`
before pressing controls; detached geometry-only tests explicitly admit visible chrome. Oscilloscope smokes
consume current packed traces, EB lifecycle supplies explicit bands, and shader probes use real first-draw
admission with a current capture context through retirement. Temporary subprocess captures stay under pytest's
test-owned workspace path rather than a process-global environment override.

`test_visualizer_plain_orbit.py`, the existing framed-input/auxiliary gates and the narrow runtime-retirement
AST gate protect retained MouseArea/TapHandler/glyph refusal, lower/upper stacking, pose-only changes and one
save, cursor fade reuse, threshold/cancellation, exact physical clipping, failed cleanup ownership/retry and
foreign captures. Qt false/true release results are checked against real native ownership in both directions.
The broad Python window.event override is forbidden. Hidden tests do not prove native startup or physical
focus/capture/DPI behavior; Investigation §64 records the actual black-start regression and MC correction.
The lower-exclusive-MouseArea press/release case remains an open regression gap; the lower-passive stacking
exception must not strand an existing exclusive owner in its pressed state.

### EB shared direct-light gain

`test_extruded_bubble_light_gain_gpu.py` executes the production particle vertex and real scene/uniform mapping:
zero-strength ambient, linear direct delta, Surface strength1 parity, physical Deep particle direction and CPU-lit proxy
bypass. World-GPU tests additionally cover ordinary subpixel, stable bead and marine-snow glints, retaining ambient and
opacity. Renderer-upload checks protect specks1/proxies0 admission. Investigation §61 records exact prior-source P1/P7
native scope. These do not prove positional distance falloff, physical emitter size or final preset fidelity.

### Current operator-authored-state prohibition (2026-10-23)

All behavior tests must use test-owned configurations or current dynamically resolved authorities. A test asserting the
present contents of a curated preset (or current mutable Settings) as its expected artistic state is invalid. See the
[Test durability guide](Guides/Test_Durability.md).

## State that leaks between tests in one process (root-caused 20 Dec; none affects the product)

(Moved from `Current_Plan.md` item 6, 12 Dec 2026.) Traced on 20 Dec, each case by pairs and bisection. No leak found
changes what the app does: the state each one held is either test scaffolding or a process-wide owner that is
process-wide on purpose and already reset between tests.

- **(1) A recycled `tmp_path` reading an earlier test's settings: fixed.** Under `tmp_path_retention_policy = failed`
  pytest hands the same path to the next parametrized case, and the weak-valued `_STORE_REGISTRY`
  (`core/settings/json_store.py`) still held the earlier case's live store for it, so `test_3d_curated_preset_ownership`
  `[shockwave_grid]` read `[extruded_spectrum]`'s 0.7. One live store per path is the product's contract and the app
  never recreates a profile at the same path under a live store. `tests/conftest.py`
  (`_retire_settings_stores_under_the_pytest_temp_root`) drops stores under pytest's temp root after each test;
  negative control: without it the pair fails.
- **(2) Child lock after the widget-theme files: a timing flake, hardened.** The chrome's fade (`Behavior` in
  `CustomLayoutOverlay.qml`) was still at 0 after a fixed 1.3 s wait in a loaded run (3 of 9 serial runs of
  `test_widgets_tab_current.py` then the victim). The test now waits for the fade state, bounded at 15 s. Not
  reproducible on demand, so no negative control: watch it.
- **(3) and (7) Widget Theme state:** not reproduced; `_forget_active_theme` (`tests/conftest.py`) resets the
  process-wide active theme after every test, as the product intends one active theme per process.
- **(6) Context menu after the custom-layout owner:** not reproduced; `_forget_runtime_pointer_suppression` resets the
  pointer guard, which the product holds process-wide on purpose (about 700 ms across a runtime replacement).
- **(4) The 4.48 contrast pair:** not reproduced in an 87-file run; the 4.5 floor is untouched.
- **(5) Long one-process runs (2,400 to 4,500 tests) and the batch-only Linux reds:** not attempted (too long) or not
  reproduced on Windows. Reopen only with a run's log naming the test that ran before the red.
- Fixed earlier (20 Dec): five Studio click helpers left the mouse pressed for every later window.
