# Test Suite Guide

**Start here for testing.** To run tests or interpret a result, use this page. **Before adding, extending or rewriting
a test, read [Writing and Maintaining Tests](Guides/Test_Durability.md)** for coverage, input ownership, fixture reuse
and cost. For a Visualizer change, also follow [Visualizer proofs](Guides/Visualizer_Proofs.md) to select the relevant
rendering and response evidence. A focused pass proves only the selected checks.

This page owns **which evidence counts, how tests are run, the standing test rules, and which test files hold which
subject**. A test's own file is the record of what it checks; this page does not retell it. Which command proves which
claim is [Harness_Index](Reference/Harness_Index.md); how a test must be written to stay true is [Writing and
Maintaining Tests](Guides/Test_Durability.md); one row per tool is [Tooling](Reference/Tooling.md); execution order is
`Current_Plan.md`. The source tree and `tests/run_chunked.py` own the inventory: never copy a count or a run's status
into this page.

**Who runs what.** Product builds, installers and releases happen only on the operator's word ([Orchestrator
Handbook](Guides/Orchestrator_Handbook.md) 7); no agent builds them on its own. <a id="whole-suite"></a>**The whole
suite** is the lead's, and runs only before a full product build that the operator asks for or that is extremely
significant (operator, 2 Jan 2027). It takes over an hour, so it runs in the background, ahead of the build, and nobody
waits for it: other work goes on, and its result is read when it is there. Everything else, a merge included, is proven
by the focused tests of the change.

Tools whose work is disposable or a matter of taste (previews, authoring aids) need no GUI, style or usability tests. A
tool that can change critical state or data is tested for schema, single source of truth, transformation and
transactional behaviour, with test-owned fixtures. Keep experimental tooling out of the product's acceptance queue.

## 1. Authority and evidence

- The maintained product profile is `destination` in `tests/run_chunked.py`. It is **target-isolated**: each target runs
  in its own pytest process, so queued Qt teardown of one cannot poison another. Its status comes from an actual run of
  it, never from adding up focused passes.
- A green focused selection establishes only those tests on that tree: not the whole suite, a live network or what the
  screen looks like. Change the code and run the affected tests again. A test run and what the operator sees are two
  claims.
- A collection failure for a missing PySide6 or GPU is ENVIRONMENT BLOCKED, neither RED nor PASS.
- **No environment mutation (operator, 13 Oct 2026).** Do not set or change process environment variables to select
  Python, graphics plugins or test storage, and product code reads no `SRPSS_*` variable
  (`test_no_srpss_environment_reads.py`; diagnostics are CLI admissions). Accepted test isolation (6 Nov 2026):
  `tests/conftest.py` points `APPDATA`, `LOCALAPPDATA`, `PROGRAMDATA` (and `XDG_*`) at test folders, so no test can
  read or write the operator's settings; a test hands `QT_QPA_PLATFORM`, or `QT_FORCE_STDERR_LOGGING=1` (to read a
  child's `qInfo` on Windows), to a child process it launches. These configure the harness's own process tree only.
  Do not remove them, and never widen them into a product switch.
- A test that owns its storage and lifetimes may load `-p tools.pytest_qt_noenv --noconftest`, which gives only
  `qt_app`, not the suite's storage, QML or cleanup fixtures. `test_neon_lake_landscape_extension.py` runs with
  `--noconftest` too (pure mesh and projection, no pixels).

### Mandatory authored-data test prohibition (pre-creation gate)

**STOP before writing a test that assumes an operator theme, preset, default or setting has any particular value or
identity.** Every authored option stays freely mutable, and so do presentation recipes written in QML (tint, opacity,
colour, material, font multiplier). Tests may prove controls, serialization, compatibility, schema and test-owned
fixtures. Behaviour tests derive expectations from the owning source or their own inputs. A failing copy of curated
content is itself the regression: remove it, do not restore the art. Source-level tests may compare consumers with the
canonical default authority, never repeat its number. Every added or rewritten expected value is classified as
operator-authored, code-owned, test-owned or protocol/safety-owned; the first kind is never pinned. Examples, the narrow
exceptions and the review: [Test Durability](Guides/Test_Durability.md), [Guardrails](Guardrails.md).

## 1.1 Writing tests that stay true

- A runtime-shaped fake keeps production's callback order: it may do the work at once, but an asynchronous completion is
  queued and drained by the test, never called re-entrantly from `submit_*`. FEEDS/NEWS fixtures keep the cadence
  contract (a success carries a timestamp, a failure a backoff floor) and never add sleeps or a second scheduler.
- Vulkan is the product's default and OpenGL its fallback, and tools, harnesses and the suite that name none get
  Vulkan. `conftest.py` names no backend: it selects the product default (or the run's `--graphics-backend`), makes the
  one `QApplication` and starts the native core once a process; the report header names the backend. A test's own Qt
  Quick window is hosted by `tests/_invisible_windows.keep_off_screen` (a window is hosted once; a process holds about
  56 at a time, and `conftest.py` deletes them, without which the process ends in an access violation). A test that
  depends on what the run can draw says so with `run_on(api, missing)` or `vulkan_run`, never with its own patch of the
  abilities; a contract for the degraded display takes `core_less_display`. A check of the OpenGL fallback starts its
  own OpenGL child process or context.
- Wait for the state, bounded, never for a wall-clock time. Never `QTest.qWait` around a threaded-render `QQuickWindow`
  (section 7).
- A test that loads the built native module takes it from `tests/_native_module.py`. A test that reads the core's C++ as
  text names a function or class, never a file (`tests/native_core_sources.py`), so a source can be cut without
  touching a test.
- The maintained blocking bar: `tools/test_durability_audit.py`, then `test_test_suite_durability.py`,
  `test_default_pin_scan.py` and `test_test_oracle_review.py`. `tools/default_pin_scan.py` and
  `tools/test_oracle_review.py` are review queues: they never change selection, skip, xfail or stop a run.

## 1.2 Qt delivery and painted geometry

A green geometry or source suite does not show which MouseArea takes a click or what is painted. Input is proved with
real press and release events in a `QQuickWindow` (a card's hand pointer: `tests/_pointer_cues.py`), geometry with the
painted rectangles after the shared presentation scale (never a QML source literal or a logical-gap assertion), QML
warnings by capturing real construction. Source-only checks cannot certify signal delivery, pointer grabs, lifetime,
rendering or drag latency. Screen pixels, DPI on real hardware, OS mouse routing and two real displays need a bounded
physical check when that seam changes.

### Shared paint/Edit parity acceptance

The selected Edit mapper projects actual QML paint through inherited item and QML Scale, Translate and Rotation,
ancestor clipping and visibility, and adds no geometry observer to normal runtime.

- Read bindable ancestor geometry. `QQuickItem.transform` is a non-bindable list and an active binding must never
  enumerate it. A QML transform owner declares the **applied** properties of its named transforms through
  `customEditMappingDependency`; a source or model input is not enough where QML applies the transform later.
- Role identity is stable while paint availability toggles (Pulse artwork, Weather location, Media's optional bands);
  Clock's mode-specific roles and transparent face carrier are intentional. Structural targets that stand for painted
  children are not dropped for opacity. Family QML owns normal reflow; the CUSTOM owner owns edit, persistence and Undo.
- In a test, drive a QML-owned function through `QQmlExpression` (PySide6 cannot hand `QQuickTranslate*` to Python
  through `property()`), unwrap the `(value, isUndefined)` tuple, and never compare a full-target bounding box where the
  visible clipped paint is the claim.
- Fixtures with injected cached data do not certify service activation. Column order is the `column_rails` payload,
  never per-row `x_offset`, with no runtime rail observer
  ([Custom child geometry](Guides/Custom_Child_Geometry.md)).
- Reddit's authored preferred height is stable while rows load: do not mend Restore by deleting saved extents, changing
  the post limit or adding a size owner.
- A change to Edit paint, drag or role lifetime needs the native Windows run of the files in section 11.


## 2. Status vocabulary

- **PASS** run against the stated tree and environment, and passed.
- **NEEDS RUN** valid coverage that still needs the intended Windows, GPU or installed environment.
- **ENVIRONMENT BLOCKED** collection cannot begin for a missing dependency; not a product failure.
- **RED** a current test, in a fit environment, failed a current contract.
- **OBSOLETE** tests a retired owner: delete it, or keep its lesson in Historical Bugs.
- **REHOME** part of an old test still has value: move that assertion, retire the shell.

A green static test never stands for a required Qt, real-GPU or installed gate.

## 3. Standard commands

**Every run goes through `tools/run_turn.py`** (owner [Agent Worktree Rules](Guardrails/Agent_Worktree_Rules.md)):

```powershell
.venv\Scripts\python.exe tools\run_turn.py -- .venv\Scripts\python.exe -m pytest <test files> -q -p no:cacheprovider
```

The commands below are what follows the `--`.

### 3.0 Where a test process runs

**On Windows, never on the user's desktop (operator, 23 Dec 2026).** pytest and `tests/run_chunked.py` start their own
command again on the shared desktop `SRPSS_Tests` and pass on output, exit status, Ctrl+C and a kill
(`tests/conftest.py`, `tools/private_desktop.py`); the report header says `desktop: SRPSS_Tests`. Everything a run opens
is there, including lists, tooltips, menus, message boxes and child processes' windows. No test needs a helper to stay
unseen, and there is no switch. `test_no_visible_test_windows.py` proves it; `tools/window_watch.py <command>` shows it
for any run. On Linux the same is the private X display (3.5.1).

On that desktop Windows composes nothing (no Mica, no cloaking, frame pacing is no evidence), nothing gets the real
pointer, keyboard or foreground, `is_interactive_user_desktop()` is False as for a secure saver, and Windows' own 0x0
`UAC Input Indicator` windows may belong to the test's process. The clipboard is the session's: a test's Python code
gets its own, never the operator's.

**Real display windows are opt-in (operator, 7 Nov 2026).** A test reaching `QuickDisplayWindow.show_on_screen` opens a
full display window, so `conftest.py` skips it before it shows unless the run passes `--display-disruptive`, which is
only for changes about on-screen presentation, never routine or milestone runs. The refusal is an ordinary
`DisplayWindowBlocked` (`RuntimeError`), so production retires what it started; never `pytest.skip` there (a
BaseException abandons the Visualizer thread and the process never exits).

**Modal popups never show (7 Nov 2026).** An unpatched `StyledPopup.exec()` is answered as dismissed and fails the test
at teardown with its title and message; a test that expects one patches `exec`. Never force
`QT_QPA_PLATFORM=offscreen` on the suite or a Studio test: it breaks the hidden host, leaves Quick runtimes retiring
(false leak reds), and a Studio that fails to open hangs in its popup.

For every test `conftest.py` makes `os.fsync` only check that the file is open (mark `@pytest.mark.real_fsync` where the
flush is the subject) and deletes the Settings dialogs a test built before the theme is reset; a module's own dialog
stays.

### 3.2 Whole suite, balanced batches (default, Foundry "Run Chunked Suite")

```powershell
python tests/run_chunked.py --chunks 32 --jobs 3 --log
```

- Three batches at a time; the GPU/Studio/Quick-heavy batch runs alone, its files chosen by name. A batch is not one
  process per file. Three jobs is the limit of this checkout only, not a lock between worktrees.
- All `tests/**/test_*.py` the platform admits, after a collection preflight. Weights come from
  `tests/chunk_duration_baseline.json`, overridden by `logs/pytest_isolated_durations.json`, else estimated.
- Each run folder `logs/pytest_chunked/<run-id>/` holds verbose `batch_NN.log`, `plan.json`, `summary.json` and
  `durations.json` and `batch_NN.timings.json`. Structured timing totals include every setup/call/teardown phase,
  including phases below the human log's 0.5 s cutoff; collection, process startup and batch wall time remain separate.
  Only complete successful unfiltered batches teach new local weights. Missing, malformed or interrupted reports
  warn and retain prior weights; duplicate file basenames cannot teach ambiguous cache entries. Nothing lands beside
  the product's logs.
- Tried and not taken: choosing that lane by what a file was seen drawing (of 32 files picked against their names 25
  drew, and the run took 381 s for 204). In a whole run the lane and three evenly filled jobs take the same, so moving
  a file saves nothing (branch `worktree-agent-a1d960c6fc33bfbec`; runs in
  `.artifacts/evidence/tests/runner_lanes/20261227_two_runs`). Five jobs instead of three: the operator said no, the
  gain is not worth more load on their PC.
- The 900 s timeout is per batch; a stall prints Python stacks (`faulthandler_timeout=60`) and, on Windows, a native
  `.dmp` of the interpreter before the tree is ended. A failed batch blocks nothing; nothing is retried by itself.
- GODZIP Foundry "Zip Run + New Logs" packs a run's logs; dumps can hold sensitive data, so review before sharing.

### 3.3 File-isolated diagnostics (Foundry "Run Isolated Suite")

```powershell
python tests/run_chunked.py --isolated --jobs 2 --timeout-seconds 300
python tests/run_chunked.py --split 4 --jobs 2 tests/test_studio_drag_coalescing.py   # one slow file, in parts
python tests/run_chunked.py --isolated --changed --base HEAD~3
```

A fresh interpreter per file, hours for all: use it for cross-test contamination, a troublesome file or a focused
change (`--changed` follows the import graph, `tools/impacted_tests.py`). Logs and dumps go to `logs/pytest_isolated/`;
a new isolated run clears old logs and dumps, retaining UUID native-report sidecars. `*.under_load.*` keeps the first
failure before the alone retry. Each submission uses an indexed name (`0001_test_name.log` and `.dmp`), including
repeated targets and identical filenames in different directories. The log names its full source path; summaries
link the exact initial/final diagnostic file. An initial log records the preserved dump's location after a retry.

Balanced, isolated, split and maintained-profile runs report the number of distinct test cases skipped by the audited
missing-native-module guards. Each execution attempt writes its own `*.native.json` (profile/isolated reports use
`native_<id>.json`); collection preflights do not contribute. Isolated retries retain earlier evidence and count only
the final attempt for each submission. Duplicate node IDs across final processes count once. The balanced
`summary.json` includes `native_coverage`; split runs also keep `native_coverage.json`.

An unavailable, malformed or interrupted process report, a collection-level skip whose test count is unknown, or an
ambiguous old platform/build guard makes the total **UNKNOWN**, with confirmed skips reported separately. A reporting
write failure warns without changing the test exit status. ABI mismatch, an older built module, GPU availability and
Qt skips are different reasons and are excluded. Zero missing-module skips does not claim complete native/GPU coverage.
The reporter imports no native or Qt implementation; explicit `--noconftest` runs still support it.

### 3.4 Defaults authority

Run `tools/check_defaults_authority.py` whenever canonical defaults, Settings normalization or keys the Defaults Foundry
shows change. Nothing is generated from the defaults.

### 3.5 Focused tests first

The smallest set that can falsify the change (`pytest <file or node id> -q --tb=short`), then the maintained profile and
physical gates only when the change needs them.

### 3.5.1 Linux

The same tests run through `tools/linux_pytest.py` (private Xvfb display and the OpenGL 4.6 floor for the child;
`--chunked` drives the runner). `tests/test_linux_*.py` run only on Linux. Windows-branch owner selection is pinned in
`test_platform_selection.py`; a test of a Windows contract takes `windows_platform` or skips off Windows with a reason
(rules: `Guardrails/Linux_Compatibility.md` section 7; triage: `Linux_Plan.md`). Use the Debian WSL2 lane
(`Guides/Linux_Guide.md` section 10), focused files first; software or WSLg results are no physical Linux acceptance. No
test runs a Linux Visualizer worker: the POSIX runtime is unverified.

### 3.6 Test-authority hygiene

`tools/test_durability_audit.py` is blocking and deliberately high-confidence; `tools/default_pin_scan.py --summary` and
`tools/test_oracle_review.py` are advisory review queues.

### 3.7 Temporary files and tool output

- pytest's temp folders stay its default (numbered, last three runs kept). `tmp_path_retention_policy = failed` was
  tried and reverted: some tests read a folder an earlier test made, and it hands one path to the next case, where a
  live store in `_STORE_REGISTRY` answered with the earlier settings (`conftest.py` retires stores under the temp root
  after each test). Never put `--basetemp` in `addopts`: pytest wipes it, under concurrent runs too.
- A test never creates a folder it does not remove: `tmp_path`, `TemporaryDirectory` or `mkstemp(dir=...)`, never
  `mkdtemp()`, `delete=False` or a bare `gettempdir()`. Tools write only into the evidence layout
  (`tools/artifact_paths.py`, Harness_Index section 0); a test of a CLI redirects it with
  `artifact_paths.use_root(tmp_path / ".artifacts")`. Guard: `test_artifact_paths_contract.py`.

## 4. Evidence levels

Use the least that can prove the claim, and never claim a higher level from a lower one:

1. Static or schema contract: ownership, imports, defaults, descriptors, manifests, forbidden paths.
2. Deterministic behaviour: equations, response, persistence, lifecycle state.
3. Qt/QML runtime-shaped: real objects, signals, bindings, layout, teardown.
4. Real GPU or platform: shaders, resources, context, driver, where fakes are not enough.
5. Installed review: visual, timing, input, multi-monitor and lifecycle acceptance on the target machine.

## 5. Stale-test and retirement rule

When a test fails because an owner is gone: establish whether it was deliberately retired, rehome a surviving contract,
delete the test if the contract retired, and keep the failure mechanism in Historical Bugs, not in a compatibility
shim. A retirement slice searches the tests for the retired symbol and fixture shape in the same change; no
intentionally red test stays. A retired CLI spelling loses its parser token, aliases and tests together.

Do not: create forwarding modules for tests; restore QWidget or compositor presenters; keep whole-file skips; weaken a
current assertion because an old test encoded old topology; change protected product behaviour to "fix" a test. A
fixture that builds a retired owner gives convincing green for a path that does not exist.

`test_every_product_module_is_loaded.py` follows every import from the product's entry points and names a module nobody
loads: delete it with its tests, move it to `tests/` or `tools/`, or list it in `KEPT` with its reason.

### 5.1 Stale-oracle discipline

A red test is evidence to classify, not permission to resurrect retired architecture or weaken a contract. Persisted
input retirement is governed item by item by `Architecture/Persisted_Input_Compatibility.md`. A test that names a
retired owner may be a negative guard, which is current. A test with no meaningful oracle, a permanently skipped shell
or a loop over a root that no longer exists is no evidence, however green.

## 6. Permanent architecture gates

### 6.1 Qt Quick presentation and lifecycle

Protect: one retained accelerated `QQuickWindow` per admitted display; no `QQuickWidget`, second accelerated surface or
fallback presenter; current family binders and retained models; generation and activation fencing; destruction on legal
owners and clean retirement of a replaced generation; QML emits semantic actions and owns no provider or business side
effects; family presentation normalized from authored size plus one resolved geometry authority; event-driven monitor,
sleep and wake reconciliation, never a poller or debounce added to ease a fixture.

### 6.2 Widget normalization and CUSTOM

Tests keep apart: authored size, resolved runtime size, uniform scale, content extent, CUSTOM working geometry,
committed geometry, serialized stale payload. Stale dimensions normalize once; reconstruction never compounds scaling;
Save commits exactly the working geometry and Cancel restores the committed one; layout-slot replay does not move the
authored baseline; dynamic content does not redefine natural size unless the product says so; fitted text is
presentation inside resolved geometry, not a second scale authority; global CUSTOM suppresses stacking authority.
Clock's face is independent of its digital and analogue geometry variants. A slot's preview picture never leaves its
folder.

### 6.3 Settings, defaults and themes

- The settings rules of `Architecture/Settings_Architecture.md` name the test that holds each; run those for a change to
  storage or a hot path.
- `core/settings/default_settings.py` is the defaults SSOT: snapshots and SST documents are projected in memory, with no
  checked-in copy and no second fallback. Lazy hydration never looks like a user edit.
- Theme changes update retained presentations without replacing their owners; a theme that cannot be drawn never
  replaces the stored choice; older themes are converted once each, only after a verified backup, never over a file its
  user edited.
- `themes/dark.qss` stays absent. Retired schema names appear only in the explicit input-compatibility owners, and an
  old incomplete theme fails whole rather than default-merging.
- Retired storage paths, startup probes, HKCU Run startup and task-name fallbacks have no tests: never reintroduce them
  to satisfy an old one.
- Read-only validation never rewrites shipped preset artifacts, and no-op manifest writes are byte-stable.
- Descriptor load/save/default keys stay mutually complete; lazy pages never discover schema identity by crashing at
  first selection.
- Solid Spectrum bar tops keep at least one pixel of cap through fractional motion, checked on rendered pixels; audio
  capture accepts a payload by its channel-divisible length, not the callback's `frame_count`.

### 6.4 Visualizers

Read first: `Guides/Visualizer_Change_Checklist.md`, which says what else is read. Shared work preserves source
freshness, authored logical cadence, latest-state delivery, mode hot-swap and viewport contracts.

**Audio analysis is not visual shaping.** Only Spectrum (`spectrum`), Extruded Spectrum (`extruded_spectrum`) and Neon
Lake (`shockwave_grid`) use the Spectrum shaper; every other mode takes bands, waveform and onset data as it needs, and
zero Spectrum bars are correct for it (Spline Curve, `devcurve`, shapes its own curves). Never force
`_spectrum_shaping_enabled=True` in such a fixture or restore a cross-mode dependency. A Spectrum DSP test configures
Spectrum's own source and shaper, never a curated preset. Guards: `test_audio_analysis_only_isolation.py`,
`test_visualizer_spectrum_shaper_ownership.py`, `test_visualizer_compute_lanes.py`. 2D and Extruded Spectrum ghosts
have separate, mode-owned settings.

**Bubble is the strongest protected canary.** Idle traces never suffice for a change to its cadence, simulation,
payload, uniforms, events, attack/settle, breathing, loud-passage expansion, tails or timing: it needs an active-music
run (proof: [Visualizer_Proofs](Guides/Visualizer_Proofs.md), with its stored references). Never retune Bubble to
satisfy a benchmark or a stale golden; reactivity is the operator's.

**False oracles, never again (Extruded Bubble).** "A bubble keeps its share of the view at any depth" asserted the
wrong product behaviour; "turning a full circle never wraps a bubble on screen" only measured on-screen seam continuity
and permitted camera-dependent relocation. Camera and opacity claims use identity-stable world coordinates and real
pixel or opacity measures.

**The recordings.** The operator-authored real-music recordings live only on this checkout, at
`F:\Programming\Apps\ShittyRandomPhotoScreenSaver\logs\visualizer_recordings`: nine takes, names and hashes in
`tools/baselines/reactivity/recordings.json`, with a protected master copy outside every checkout (Visualizer_Proofs
10). Never delete, alter, re-record or reseed them, or replace them with synthetic clips; Godzips do not contain them.
`tools.visualizer_replay.record.recorded_clips()` picks the active takes. Three short clips of them ship in
`assets/production/studio_clips` (every Studio's default; rebuild with `tools\build_studio_clips.py [--check]`).

**Replay on the recordings** (from this checkout, through `run_turn.py`): `-m tools.visualizer_replay.mode_audit`,
`-m tools.visualizer_replay.sphere_ramp`,
`-m tools.visualizer_replay.bubble_judder --px-per-unit 300 --compare-release`. Report clip names, mode, measured
quiet/usual/loud response and limits. These are logical evidence, not pixels, feel or latency. They complement the
synthetic suite (`python -m tools.visualizer_replay`, `test_visualizer_replay.py`); never recalibrate a golden from
local music.

### 6.5 Visualizer performance and trace authority

The frame-trace sidecar is the diagnostic authority for Visualizer performance and freshness. Comparison baselines:
`Guardrails/Performance_Optimization_Contract.md`. Cost of a transition: `tools/overhead_baseline.py`; of a mode:
`tools/visualizer_replay/native_stream_cost.py` ([Benchmarks](Reference/Benchmarks.md)). Startup and teardown are not
stall points (the lifecycle window).

**Not valid "fixes" without contradicting evidence** (R-87): Python display-refresh pacing,
`frameSwapped -> requestUpdate()` feedback, a lower Bubble cadence or reactivity, GIL switch-interval tuning, high-rate
render text logging, removing the inherited clip/stencil restoration fences. No broad Python `window.event` override.

### 6.6 Transitions

Protect: registry, settings and activation parity; authored shader math and exact endpoints; request and run generation
fencing; lazy implementation and resource ownership; completion and lifecycle; no transition-driven scheduler loop. Do
not restore compositor transition presenters. Real capture checks supplement source and uniform tests where the effect
cannot be proved statically. Procedure: `Guides/Transition_Change_Checklist.md`.

### 6.7 Media and runtime services

Shared service tests target the current owners (`rendering/widget_runtime_services.py`, family binders, runtime
services); old `MediaWidget` anchors are not integration authority. Keep event-driven media ownership, bounded
reconciliation and watchdogs, generation fencing and clean dormancy. The native system-audio callback check runs on
Windows without any gate (`test_core_audio_callback_native_probe.py`); only real hardware shows external events arriving
when that seam changes. No test injects input into the PC; a real hand and a real display wake need the displays on.

### 6.8 Caches, prefetch and long-lived workers

Cache tests protect useful bounded caches, ownership and reclamation, not low memory numbers. Never "fix" one by
destroying hot-cache value or turning event-driven work into polling. Memory and worker bars come from R-82, R-83, R-98
and R-99.

### 6.9 Build and package evidence

Source and resource tests prove the build's inputs and ownership (resources, `.qrc` regeneration, the process-tree
owner, the GitHub remote build without contacting GitHub, Linux declaration parsing). Frozen size and installed
rendering are evidence of a real build only.

## 7. Test infrastructure rules

### Destination profile

Every target resolves to an existing file or node id; each runs in a fresh process; no coverage is added only because it
once gated a migration; durable regressions are added; environment-specific coverage stays visible. Never wait with
`QTest.qWait` around a threaded-render `QQuickWindow`: it keeps the GIL while processing events and the first expose
deadlocks against the render thread (R-96). Use `qtbot.wait` or `QEventLoop.exec()`.

### Goldens and replays

Do not regenerate goldens because architecture changed; an approved product change states the behaviour and updates the
golden deliberately. The old physical replay host is retired and stays so. The current offline replay
(`tools/visualizer_replay/driver.py`, `floors.py`, `test_visualizer_replay.py`, in the destination profile) is
test-owned: synthetic clips in `tests/fixtures/visualizer_replay/v1/`, frozen settings in
`tests/fixtures/visualizer_frozen_settings/`, reviewed floors in
`tests/goldens/visualizer_replay/reactivity_floor.json`. It is no GPU, capture or scheduler evidence. Godzips may omit
these payloads. Saver runs use the same set on one frozen profile, `tests/fixtures/saver_frozen_profile/`
(`tools/freeze_saver_profile.py`). When a replay test is red, report mode output, floor and case and check the fixture,
frozen input, provenance and consumer before calling it stale; never silently lower a floor.

### 4x MSAA repeat-render noise (driver)

The same frame drawn again through a multisampled target can differ by 1 level (rarely 2-3). Measured at 4x (5 Nov;
Visualizers draw 2 samples at most): a pixel or two in Waveform Ribbon (more with Floor Give and mist) and about 0.7% of
pixels in Neon Lake. It is the multisampled colour (up to 3/255 per sample), not renderer state: single-sample renders
are exact. Per-sample floor shading removes it for +1.2 to +2.0 ms at 1080p and was not taken. Tests compare with
`tests/_msaa_render_noise.py`.

### Static source assertions

Fit for forbidden imports and owners, canonical defaults and paths, no new timers, pollers or threads, dormancy
boundaries and shader contract fragments. Not for QML layout, signal or lifetime order, GPU output, smoothness, focus
and input, or installed multi-monitor lifecycle.

### Qt/QML sidecar

Quick/QML runtime evidence reads both `logs/screensaver.log` and `logs/screensaver_qml.log`; without the sidecar it
cannot show "zero QML errors" ([Qt/QML observability](Guides/Qt_QML_Observability.md)).

### Traps that leaked between tests

No leak found changed what the app does: what each held was test scaffolding or a process-wide owner that `conftest.py`
resets between tests (the active Widget theme, the runtime pointer guard). A click helper must release the mouse. A fade
is waited for by state (the child-lock chrome's was still 0 after a fixed 1.3 s wait in a loaded run; watch it). A
batch-only red is reopened only with a log naming the test that ran before it.

## 8. Installed and physical acceptance

A change that can materially affect pixels, timing, reaction, focus or input, multi-monitor ownership or GPU behaviour
is proved on the real thing, not by units: the team judges it with hidden saver runs, recorded music and captures
([Visualizer_Proofs](Guides/Visualizer_Proofs.md), Harness_Index), Bubble with active music; a physical focus, input,
DWM, topology or wake fact that no run can produce is stated as unproved. A reproducible installed regression overrides
any green test.

## 9. Physical evidence routing

Closed evidence belongs in Historical Bugs or the owning Guardrail or Reference page, never as a list here. Repeat a
physical gate only when the changed seam can affect what it observes.

## 10. Maintenance and completion rule

Update this page in the same change as test authority, routing, evidence level or durability policy; no per-run entries,
no numbered checkpoints. A slice is complete when behaviour and expectation agree on the current owner, focused tests
are green, blocked coverage is described honestly, obsolete tests are deleted rather than skipped,
`tools/check_defaults_authority.py` passes if defaults changed, profile members exist, and the evidence the claim needs
exists. Keep this page small enough to answer one question quickly: **what deserves trust now?**

## 11. Test files by subject

Names are under `tests/`. A `*` stands for a family. The focused gates of child geometry and owner lifecycle supplement
the destination profile; a new contract enters this table with its source change.

| Subject | Test files |
| --- | --- |
| Test authority, durability and tooling | `test_test_suite_durability.py`, `test_default_pin_scan.py`, `test_test_oracle_review.py`, `test_every_product_module_is_loaded.py`, `test_conftest_guards.py`, `test_engine_cleanup_joins_runtime_threads.py`, `test_artifact_paths_contract.py`, `test_no_visible_test_windows.py`, `test_no_srpss_environment_reads.py`, `test_tooling_inventory.py`, `test_doc_wrap.py`, `test_plan_index.py` |
| Platform selection and Linux | `test_platform_selection.py`, `test_linux_*.py` |
| Display identity, monitors, topology, wake | `test_qt611_display_identity_migration.py`, `test_qtquick_monitor_wake_reconcile.py`, `test_widget_monitor_bindings.py`, `test_saver_physical_selection.py`, `test_display_selection_lifecycle.py`, `test_widget_display_route_prompt.py`, `test_screen_labels.py` |
| Quick runtime, windows, bootstrap, shaders | `test_qtquick_runtime.py`, `test_qtquick_window.py`, `test_qtquick_scene_controller.py`, `test_qtquick_family_binder*.py`, `test_qtquick_ordinary_widget_host.py`, `test_qtquick_bootstrap.py`, `test_qt611_shader_admission.py`, `test_qt611_presentation_messages.py` |
| Runtime replacement, first image, quit (R-96) | `test_qtquick_transition_controller.py`, `test_visualizer_owner_retirement.py`, `test_audio_event_mailbox.py`, `test_settings_dialog.py`, `test_settings_no_transient_windows.py`, `test_precise_timer_slots.py`, `test_monitor_replay_admission.py`, `test_replacement_hang_window.py`, `test_startup_reveal_stalled_display.py`, `test_quit_request_render_thread_gil.py` |
| Resources, qrc, builds, GitHub remote | `test_qt_resource_assets.py`, `test_widget_theme_link_and_asset_contract.py`, `test_qrc_regeneration.py`, `test_build_runner_cancellation.py`, `test_github_remote_build.py`, `test_earlier_build.py`, `test_build_linux_declarations.py`, `test_build_closeout_contract.py`, `test_frozen_build_audit.py`, `test_nuitka_worker_qt_plugin.py`, `test_audio_module_build.py`, `test_clock_timezone_resolution.py` |
| Edit input and painted geometry | `test_qtquick_edit_pointer_delivery.py`, `test_qtquick_reddit_presentation.py` |
| Shared paint/Edit parity | `test_qtquick_child_mapped_geometry.py`, `test_live_normalization_role_lifetime_contract.py`, `test_custom_layout_guides_contract.py`, `test_qtquick_other_family_owner_save_reopen.py`, `test_qtquick_media_presentation.py`, `test_column_rails_contract.py`, `test_qtquick_gmail_presentation.py`, `test_qtquick_custom_layout_owner.py`, `test_qtquick_normal_runtime_publication_churn.py`, `test_system_stats_reflow_contract.py`, `test_qml_reflow_loop_contract.py` |
| Child geometry and owner lifecycle | `test_qtquick_child_persist_floor_regression.py`, `test_qtquick_edit_noop_publication.py`, `test_qtquick_reddit_child_committed_reopen_scene.py`, `test_qtquick_achievement_pulse_presentation.py`, `test_qtquick_input_controller.py`, `test_media_content_extent_contract.py`, `test_qtquick_child_edit_off_dependency_contract.py`, `test_quick_child_paint_containment_contract.py`, `test_qtquick_clock_presentation.py`, `test_clock_applied_edit_transform_contract.py` |
| CUSTOM, resize normalization, slots, child lock | `test_qtquick_resize_normalization.py`, `test_widget_auto_shrink.py`, `test_qtquick_family_size_policy.py`, `test_qtquick_geometry_resolver.py`, `test_qtquick_custom_layout_overlay.py`, `test_qtquick_child_lock_scene.py`, `test_qtquick_friend_pulse_presentation.py`, `test_layout_slots.py`, `test_layout_slot_previews.py` |
| Guided Setup | `test_onboarding_flow.py` |
| Settings, defaults and migrations | `test_defaults_schema_authority.py`, `test_storage_paths.py`, `test_settings_manager.py`, `test_settings_one_declaration.py`, `test_settings_bucket_tree.py`, `test_settings_preparation.py`, `test_settings_percent_slider_round_trip.py`, `test_settings_slider_commit_contract.py`, `test_display_tab.py`, `test_window_motion_settings.py`, `test_settings_live_arrange_geometry.py`, `test_border_choice_input_compat.py` |
| Appearance, Widget and Settings themes | `test_settings_live_theme_l4.py`, `test_settings_live_theme_dialog_l4.py`, `test_appearance_selection.py`, `test_appearance_conversion.py`, `test_settings_undo_store_steps.py`, `test_settings_theme_input_compat.py`, `test_widget_theme_input_compat.py`, `test_widget_theme_no_material_contract.py`, `test_widget_theme_surface_material.py`, `test_surface_materials.py`, `test_ship_theme.py` |
| Theme Studio | `test_theme_studio_*.py` |
| Settings window motion and end of process | `test_settings_window_motion.py`, `test_window_motion_slide_path.py`, `test_window_edge_see_through_corners.py`, `test_process_end.py` |
| Visualizer audio, shaping, sources | `test_audio_analysis_only_isolation.py`, `test_visualizer_spectrum_shaper_ownership.py`, `test_visualizer_compute_lanes.py`, `test_visualizer_hears_media.py`, `test_visualizer_sound_source.py`, `test_p2_audio_capture_lane.py`, `test_affinity_lane_resource_ownership.py`, `test_music_recorder.py`, `test_visualizer_record_capture_lifetime.py` |
| Visualizer settings, specs, presets | `test_visualizer_mode_settings_spec.py`, `test_visualizer_settings_plumbing.py`, `test_visualizer_preset_starting_view.py`, `test_visualizer_profile_lender_presets.py`, `test_3d_curated_preset_ownership.py`, `test_bubble_spec_ui.py`, `test_bubble_spec_runtime.py`, `test_extruded_settings_spec.py`, `test_spectrum_settings_spec.py`, `test_sphere_settings_spec.py`, `test_sphere_authoring_contract.py` |
| Visualizer replay and goldens | `test_visualizer_replay.py`, `test_visualizer_replay_capture_history.py`, `test_studio_clip_loop.py`, `test_studio_shipped_clips.py` |
| Visualizer presentation, reveal, warm-up, cost | `test_visualizer_logical_hook_dormancy.py`, `test_qtquick_runtime_purity_source.py`, `test_frame_trace.py`, `test_lifecycle_window.py`, `test_visualizer_switch_abc_harness.py`, `test_visualizer_prepared_reveal.py`, `test_native_warm_units.py`, `test_visualizer_preparing_notice.py`, `test_shader_lists.py`, `test_shader_preparer.py`, `test_shaders_ahead.py`, `test_shader_recipes.py`, `test_native_core_pipelines.py` |
| Visualizer views, scale, Edit, glyphs | `test_visualizer_view_orbit.py`, `test_visualizer_plain_orbit.py`, `test_visualizer_edit_framed_camera.py`, `test_visualizer_geometry_profiles.py`, `test_visualizer_content_scale_floor.py`, `test_visualizer_edit_native_input.py`, `test_visualizer_held_right_pan.py`, `test_visualizer_control_hints.py`, `test_visualizer_glyph_row.py`, `test_framed_scene_input.py`, `test_r38_capture_native.py`, `test_camera_flight_crosses_to_worker.py`, `test_visual_controls.py` |
| Visualizer engine, worker process, live rig | `test_visualizer_engine_*.py`, `test_visualizer_owner_*.py`, `test_visualizer_live_check.py`, `test_visualizer_host.py`, `test_visualizer_host_binding.py`, `test_visualizer_logical_edges_parity.py`, `test_visualizer_ordered_control_delivery.py`, `test_visualizer_wake_channel.py`, `test_visualizer_worker_fallback_logging.py`, `test_usage_sampler.py`, `test_live_check_resources.py`, `test_d1_run.py`, `test_gl_error_policy.py`, `test_product_imports_no_pyopengl.py` |
| Bubble | `test_bubble_render_judder.py`, `test_bubble_fidelity_report.py`, `test_bubble_shape_invariance.py`, `test_bubble_viewport_reflow.py`, `test_visualizer_viewport_scaling_contracts.py`, `test_bubble_own_generator.py`, `test_bubble_parity_capture.py` |
| Spectrum and Rainbow Ghost | `test_spectrum_rainbow_ghost_contract.py`, `test_qtquick_visualizer_spectrum.py`, `test_qtquick_extruded_spectrum.py`, `test_spectrum_studio*.py`, `test_extruded_spectrum_studio.py`, `test_studio_shape_instrument.py` |
| Oscilloscope, Spline Curve | `test_oscilloscope_rework.py`, `test_oscilloscope_trace_calm.py`, `test_qtquick_visualizer_oscilloscope.py`, `test_oscilloscope_studio.py`, `test_devcurve_studio.py` |
| Voxel Sphere | `test_sphere_*.py` |
| Extruded Bubble | `test_extruded_bubble_*.py` |
| Neon Lake and its sky | `test_neon_*.py`, `test_heightfield.py`, `test_heightfield_volume.py`, `test_scene3d_heightfield.py`, `test_scene3d_sky.py`, `test_surface_field.py`, `test_qtquick_shockwave*.py` |
| Waveform (gates hold structure, never authored values) | `test_waveform_*.py`, `test_native_waveform_route.py`, `test_native_vrs_floor.py` |
| 3D quality, shared Scene3D, native core | `test_scene3d_*.py`, `test_native_core_*.py`, `test_native_thread_pools.py`, `test_qrhi_texture_formats.py`, `test_vulkan_shader_readiness.py` |
| Other Visualizer modes | `test_kept_street.py`, `test_concrete_rain_mode.py` |
| Studios (shared shell, pages, jobs) | `test_studio_*.py`, `test_visualizer_studio_parity.py`, `test_waveform_studio_*.py` |
| Fullscreen and Expanded Visualizer | `test_visualizer_expansion_*.py`, `test_expanded_display_style_switch.py`, `test_expanded_visualizer_covered_crossfade.py` |
| Transitions | `test_qtquick_*transition*.py`, `test_qtquick_glass_shatter.py`, `test_qtquick_tile_departure.py`, `test_qtquick_glass_layers.py`, `test_qtquick_block_spins_edge_glass.py`, `test_transition_direction_labels.py`, `test_transition_warmup.py`, `test_transition_settings_spec.py`, `test_tendril_retirement.py`, `test_qtquick_beam.py`, `test_qtquick_cube_turn.py`, `test_qtquick_liquid_lens.py`, `test_qtquick_membrane.py`, `test_qtquick_surface_tension.py`, `test_qtquick_chromatic_shear.py`, `test_qtquick_depth_cascade.py`, `test_qtquick_capillary_bloom.py`, `test_qtquick_edge_bloom.py`, `test_qtquick_vhs.py`, `test_qtquick_volumetric_dissolve.py`, `test_qtquick_jigsaw.py`, `test_qtquick_disintegrate.py`, `test_qtquick_page_curl.py`, `test_qtquick_blinds_slats.py`, `test_qtquick_crumble_volume.py`, `test_qtquick_melt_surface.py`, `test_qtquick_organic_transition_renderers.py`, `test_refraction.py`, `test_sheet_fold.py`, `test_meniscus_field.py`, `test_spectral.py`, `test_depth_cards.py`, `test_propagation_field.py`, `test_photo_colour.py`, `test_release_media_transition_loop.py` |
| Artwork (fades, frames, an offline friend without colour) | `test_qtquick_artwork_fade_contract.py`, `test_qtquick_artwork_frame_containment.py` |
| Gmail's REST client | `test_gmail_client.py` |
| System audio and Media services | `test_core_audio_callback_native_probe.py`, `test_audio_shared_source.py`, `test_audio_event_qt_bridge.py`, `test_audio_event_session.py`, `test_system_mute_runtime.py`, `test_media_generation_recreation.py` |
| SMP (player, sound) | `test_smp_*.py`, `test_admin_drops.py` |
| The player's process (music, queue, pipe, client) | `test_music_queue.py`, `test_music_playback.py`, `test_music_client.py`, `test_music_link.py`, `test_music_names.py`, `test_music_process.py`, `test_music_process_end.py`; Linux: `test_linux_music_process.py` |
| The player's settings: table, store, file | `test_player_settings.py` (the audio core's limits, asked of the core), `test_player_settings_store.py` |
| A settings section and its page, whoever owns them | `test_section_spec.py`; the widgets': `test_widget_specs.py` |
| The app's own two sounds | `test_app_sounds.py`, `test_smp_no_sound_here.py`, `test_application_kernel.py` |
| Pause, Auto-Pause, Auto-Resume, input | `test_pause_owner.py`, `test_auto_pause.py`, `test_auto_resume.py`, `test_display_power.py`, `test_waking_input.py`, `test_cursor_shapes_over_controls.py`, `test_paused_click_resume.py`, `test_accessibility_pause_section.py` |
| FEEDS (news, cards) | `test_feed_core.py`, `test_feed_terminal_outcomes.py`, `test_feed_f2_contract.py`, `test_qtquick_feed_component_load.py`, `test_feed_custom_reflow_contract.py`, `test_feed_header_parity_contract.py`, `test_click_affordance_parity.py` |
| Steam (inline news art, Games You Follow, Friend Pulse) | `test_steam_followed_inline_news_artwork.py`, `test_steam_profile_assets_events.py`, `test_steam_games_*.py` |
| Images, prefetch, caches | `test_image_prefetcher.py`, `test_image_prefetch_transport.py`, `test_image_worker_prefetch_batch.py`, `test_image_quality.py`, `test_image_pipeline.py`, `test_resample_filter_settings.py`, `test_async_image_processor_current.py`, `test_network_tls_context.py` |
