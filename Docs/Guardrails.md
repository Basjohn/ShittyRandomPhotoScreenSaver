# SRPSS Guardrails

This is the **short preflight**, not a second documentation authority. Use the focused owners below before changing
their code. Active tasks and acceptance states belong only in `Current_Plan.md`.

## Non-negotiable boundaries

- Work from the operator-provided tree; never reset, stash, clean or overwrite unrelated changes, authored presets,
  themes or mutable Settings.
- **Mutable authored content is never a test golden.** Test functionality, code-owned contracts, schema, SSOT,
  test-owned inputs and round-trips, never current authored values; code-owned geometry may warrant exact checks. No
  routine GUI/style tests for subjective side tools.
- Physical display owns one standalone `QQuickWindow` and retained Qt Quick scene; **Settings is Qt Widgets**. The only
  Qt Quick windows opened from Settings are the two Studios, which share one window life and always restore the same
  Settings window: the [Visualizer Studio](Reference/Visualizer_Studio.md), saving through Settings' canonical
  preset/Custom authority, and the [Theme Studio](Architecture/Settings_Theme_Architecture.md#theme-studio). No
  retired presenter fallback, duplicated scene authority or new presentation polling loop.
- **Every QObject has an owner that ends it (R-318):** one that Python made without a C++ parent is ended by Python's
  collector as soon as it hangs in a cycle, on whichever thread collects, and that corrupts the heap. Give it a parent
  that lives as long, or end it with a Python call of `deleteLater()` (never a signal connected to `obj.deleteLater`,
  which leaves it Python's). A child of the application stays until the program ends: whoever makes one closes it.
  `tests/test_qt_objects_end_on_their_thread.py` counts what is left over; `tools/qt_garbage_census.py` does so for any
  test.
- **Pictures on a worker (R-322):** give Qt's reader a file's name, never a `QBuffer`, `QFile` or other device made in
  Python: Qt asks such a device through Python while it holds the one lock of all its image formats, and the GUI thread
  that builds a QML card holds Python while it waits for that lock. Both then stand for ever. `QImage.fromData` is no way
  round: it keeps Python from every other thread for the whole decode. Bar: `tests/test_pictures_on_workers.py`.
- **PySide tree walks and delayed callbacks (R-270, AC-10):** `findChildren`/`findChild` are not read-only: they
  re-parent every wrapper they return under the walked one, so never walk a whole tree with them from a long-lived root
  or while a child awaits `deleteLater`; use `engine.runtime_destruction.qobject_descendants`. Likewise `.screen()`
  gives the one shared `QScreen` wrapper to its caller, whose deletion kills it for every other holder, so no product
  code calls it: Settings, popups and the Studio find screens with `ui.widget_screen`, and a display window's callers
  read its `bound_screen` (or `qt_screen`, the screen Qt reported, for a rebind check) (R-278). A window a live Settings
  session owns is owned through `ui.settings_owner.own_window`, which places it in its owner's real z-order band before
  its native window exists: an owner set after the native window leaves it under topmost display windows (R-279). The
  session's display band moves only through its hold/release pair in `engine/settings_session.py`, never per call site.
  A delayed runtime callback fenced by a token is also cancelled where the token changes (a Settings exit renews widgets
  inside one generation, so the generation's cancel edge never runs), and a closure over an owner is never stored on
  that owner's own child (hold it weakly). Raw `QTimer.singleShot` is for 0 ms deferrals only.
  `tests/test_lifecycle_hygiene_guards.py` enforces the scans, with reasoned allowlists.
- **`metaObject()` of a model that its C++ parent deletes:** in PySide the answer of `model.metaObject()` ends with that
  model, and the class's own `staticMetaObject` with it, for the rest of the process ("Internal C++ object (QMetaObject)
  already deleted" in a later test). Ask the class for its meta object. The same with a context's engine:
  `contextForObject(item).engine()` lets every item of that engine go for Python; `PySide6.QtQml.qmlEngine(item)` does
  not.
- <a id="shape"></a>**The shape only gets better** (operator, 28 Dec: guard rails, so that bad practice does not come
  back over time). A test holds each: no product file passes 1,500 lines, and those that already do have 100 to 200
  lines of room and no more (Python, C++ and QML); `core` asks no more of the parts that stand on it than it does today
  (`tests/test_product_shape.py`); every widget declares its settings once, a new one too
  (`tests/test_settings_one_declaration.py`); no product code of more than a few lines is there for tests alone,
  and unfinished work is named there with the open plan item it waits for, never deleted for the guard's sake
  (`tests/test_product_names.py`). When one fails, look first whether the code belongs elsewhere. If it belongs where it
  is, **no design is bent to satisfy a guard** (operator, 28 Dec: the strictness itself may bring bad architecture): the
  builder leaves it red, goes on, and says in the report what needs room and why; the lead raises the number or adds the
  name with the reason beside it.
- Qt Quick owns scheduling; preserve latest-wins state, transition admission, render-thread safety and bounded lifetime.
  No unnecessary dormant work or GUI blocking.
- Keep visualizers musically faithful and geometrically correct. Performance changes cannot reduce authored fidelity.
- <a id="accepted-looks"></a>**In a look the operator has accepted, a fault that we find is no task by itself**
  (operator, 27 Dec: accepted looks are defended harder). The lead checks it first, at
  normal size and in motion, and throws it out if it is only light, water or a reflection. If it is still there, it does
  not hang on the operator (27 Dec, afternoon: what waits for them is settled without them): the lead decides, and
  defensively. Only the fault's own pixels may change and the rest stays the same to the bit, an Auditor compares before
  the merge, and the operator is shown before and after. What cannot be mended that narrowly stays as it is. What they
  report themselves, and plain breakage (a black picture, flicker), is mended at once.
- Windows must remain independently buildable and runnable at every Linux merge/checkpoint, even on
  interruption. Follow [Linux Compatibility](Guardrails/Linux_Compatibility.md) for platform/build/WSL
  isolation and evidence limits; `Linux_Plan.md` owns live Linux work.
- <a id="hardware-we-never-have"></a>**A native Linux machine, an AMD card and an Intel card are never a test, a box or
  a gate** (operator, 8, 23 and 26 Dec: such tests are impossible and will never be done; we do our best, check that the
  code is right and use WSL2 for what it can show). Nothing is "owed", "awaiting validation" or `[~]` for want of one,
  and nothing waits for one. In its place: code written from the makers' own pages; its decisions proved on pretended
  devices and on GitHub's Windows and Linux machines; Debian under WSL2 for what it can show, where Mesa's software
  driver is the second opinion on anything a driver may decide for itself; and a gentle end with one plain log line, so
  a user's report says where to start. A page names such a limit once, as a limit.
- **The Visualizer runs in the engine worker by default (every platform; Linux runtime proof in
  `Linux_Plan.md` §1 and Phase 4, not inferred from selection):** capture, DSP and the tick live in
  `WorkerType.VISUALIZER`; in process is the bounded automatic fallback and the `--viz-in-process` diagnostic
  control. Automatic fallbacks warn/error with their reason; capacity violations never fall back.
  One owner of logical state: never keep a main-side engine or tick copy beside the worker, never block the
  GUI on a worker reply, and keep the worker importing QtCore only ([Contracts](Contracts.md) "Process path").
- **Vulkan first, OpenGL is only the fallback (operator, 17 Dec 2026: "Vulkan is the primary, OGL is only a fallback for
  everything new we skip OGL. Only keeping it alive and stable as an existing fallback. We do not let OGL hobble us and
  make full use of Vulkan and the native core for best fidelity and performance").** How the core reaches the window and
  why: [the decision](Historical_Work/Graphics_Backend_Decision_2026-11-05.md).
  - **New work the core draws is Vulkan only:** a mode, transition, primitive, effect or control is designed for Vulkan
    and everything the core can do there, with no OpenGL version, proof or cost figure. Never choose a smaller design,
    format, count or shader feature so that OpenGL could follow.
  - **OpenGL keeps what it draws today, alive and stable:** it starts, draws those modes and transitions as they are and
    is fixed when it breaks. A change to a pass both draw is checked on it once. One more value in such a pass works
    there by itself and needs no gate; OpenGL is never the reason to shape it.
  - **What this run cannot draw is declared once and skipped, never faked, degraded or silently dropped.** A mode or
    transition names its backends (Vulkan alone unless it says otherwise); a control names what it needs. A mode or
    preset that needs more than this run has is stepped over, shown greyed with its reason, and the stored choice is
    never rewritten. Owner: [What this run can draw](Contracts.md#what-this-run-can-draw).
  - **One version of everything (operator, 26 Dec 2026): stop thinking about graphics cards that do not exist, do not
    cover every possible weakness of one, make no two versions of an effect or mode, and let nothing of the kind hold
    the product back.** Mesh shaders, variable rate shading and whatever else the core uses count as present: every card
    that matters has them. No effect or mode gets a second, simpler form; no design, brief, proof or report weighs a
    card that lacks one. A missing ability is only declared, as above, so that the feature is greyed and never crashes.
    **What exists stays:** no working function or finished work is removed unless it is debt or useless; OpenGL is not
    made worse and no time goes into making it better: it is kept working and gets no new Vulkan features (operator, the
    same day).
  - A Python-driven Vulkan or D3D renderer stays forbidden. Variable rate shading, DLSS and FSR, and what counts as a
    loss, follow the [performance contract](Guardrails/Performance_Optimization_Contract.md).
- **Native core first (operator, 16 Dec 2026: "We moved to the core for a reason, we built it for a reason, to avoid
  waiting on threads or contention or gui stalls etc and to have more optimization potential").** It holds for every new
  feature, control, primitive, mode and optimisation, and is settled in its design note, before code:
  - Anything that makes, places or derives what is drawn (pixels, geometry, populations, fields, lookups over the drawn
    land or surface) is the core's: a shader pack, a compute entry, a storage image or buffer, a declared stage or a job
    on its thread ([Native Port Playbook](Guides/Native_Port_Playbook.md), E10 for compute). Python says **what** is
    wanted: the Settings, the music's logical tick, the record's few numbers and the program's declaration.
  - Work that depends only on Settings or authored data runs **once a change**, as a compute entry a record field
    triggers, never in a frame and never as a table Python builds and sends. Neon Lake's Growth sites are the example
    (`rendering/gl_programs/neon_growth_sites.py`): Python first settled them on a CPU copy of the land, 7-14 ms a
    change and a lookup every frame; the core does it on the very texture it draws, from one record number.
  - A CPU copy of something the core holds, a per-frame Python loop over drawn things, a grab or a read-back is the sign
    the work is on the wrong side. When the core lacks the ability, look for it in the existing mechanisms first, then
    extend the core generally (for Vulkan, Linux at parity, with its ABI and checks); never a mode's own workaround.
  - **Small fixed data is not geometry work:** one template mesh (a blade, a pebble, a card) that Python builds and
    sends once is data. Whatever is grown, scattered, placed, bent or moved from it is the core's.
  - An optimisation asks in this order: need it be done at all, can it run once a change, can it move off Python and the
    GUI or render thread into the core, and only then can it be made faster where it is.
  - Python keeps what suits it: Settings and files, networks and providers, authoring tools, tests, and the existing
    logical tick in the engine worker. A part that works is not ported for its own sake.
  - A new feature's design note states, before code: its Python cost a frame (its record fields, nothing else); that off
    skips it; which of the core's declared limits it takes and what its mode then has left (targets, passes, buffers,
    images, meshes: the `MAX_` figures in `rendering/native/mode.py`); and its **GPU ceiling**, in milliseconds at 4K
    for the whole mode with it on, beside what the mode costs today. Over the ceiling it is made cheaper, or the
    operator chooses with both pictures and both figures in front of them; it is never accepted in silence.
- **Settings: a change pays for what it changes, and every value has one owner.** Never normalise, rebuild or copy a
  whole section on a click, edit or save; never change a stored value in place; never migrate outside a load; never add
  a second store, cache, default or hand-wired list of keys. When one path is slow, fix the shape, not that path: fixing
  paths one at a time let the same cost come back twice (R-212, R-216, R-308). Read [Settings
  architecture](Architecture/Settings_Architecture.md) first; its guards and cost contracts are never loosened to land a
  change.
- Settings remembers only the active tab/pill editing path and necessary ancestors. Inactive buckets close; Settings
  values and presets remain freely editable.
- Use the repository's virtual environment and bounded focused tests. **No environment-variable flags or toggles**
  (feature switches, A/B, exports into the operator's shell); setting a spawned child process's own environment for
  isolation or rendering (offscreen QPA, QT_QPA_FONTDIR, PYTHONDONTWRITEBYTECODE) is allowed. **No frozen product is
  built on this machine**: GitHub only, on the operator's word
  ([handbook](Guides/Orchestrator_Handbook.md#7-hard-limits-the-lead-keeps)). Verification is the lead's: hidden runs,
  Display 1, renders; nothing is handed to the operator to check.
- **Tests earn their cost through distinct regression protection.** Extend existing behavioural coverage when its
  setup and contract match; keep independent-state and lifecycle cases separate. Follow the [test-writing feature
  checklist](Guides/Test_Durability.md#7-new-feature-checklist) for Visualizer changes, deterministic fixture reuse and
  measured test cost. Never trade meaningful coverage or isolation for a smaller test count or faster green run.
- Treat source-only validation as source evidence. Do not close an unverified functional or visual failure.
- **No load runs by agents (operator, 7 Nov 2026).** `game60` / `tools/gpu_load_generator.py` / `--load` is the rare
  end-of-chain worst-case proof, never a baseline or a routine check ("it is hard on my entire system"). Only the lead
  runs it, at most 10 minutes in total. When a take needs load and none is running, the lead uses it without asking
  (operator, 12 Dec: "if you need load when we don't have any remember we have --game60"). Agents never start it.
- **Reactivity gain is memoryless (operator, 7 Nov 2026: "Adaptivity is the enemy").** No learned mean, peak, floor or
  ratio against recent history may size a response; attack/release followers, simulation history and event-admission
  thresholds remain valid (`Guides/Visualizer_Reactivity_Authoring.md` §2B). Proof replays preserve existing pipeline
  state from input 0; a passing hash neither permits new adaptive gain nor closes a known authoring violation.
- **Proof:** [Visualizer proofs](Guides/Visualizer_Proofs.md) owns what a mode draws (a few stored sums, keyed by
  feature), how it reacts (stored numbers, recordings, frozen settings) and its timing: which proof, when, how long, and
  when a store is taken again (its cause explained to the last number, the lead only). A change of a look takes its own
  feature's keys again in the same commit; any other key that moves is damage. Never edit a preset to repair an oracle,
  pick another window until one passes, silently replace a recording or take a mismatch that nobody can explain.
- **Evidence and scratch hygiene (operator, 7 Nov 2026: "agents have littered").**
  - **PNGs are not barred.** Stills (screenshots, contact sheets, comparisons) stay PNG, and tools and compare
    steps produce and read PNG as they need. Only a sequence of single frames used to show motion is replaced, by
    one animated WebP at 24 fps, under 10 MB and reduced in size; delete the frames once it is verified (operator,
    7 Nov: "only single frames when used to show full motion instead of a webp"). Never keep raw frame folders,
    per-run profile copies or duplicated source trees in `.artifacts/evidence`.
  - **One layout, one owner (`tools/artifact_paths.py`):** animated WebPs in
    `.artifacts/webp/<area>/<topic>/<YYYYMMDD>_<label>.webp`, data and stills in
    `.artifacts/evidence/<area>/<topic>/<YYYYMMDD>_<label>/`, temporary files in `.artifacts/scratch/<owner>/`.
    Tool output arguments are refused outside it (never `logs/`, `%TEMP%` or your session scratchpad). A tool
    writes into owner scratch and its output is published unchanged when it succeeds; a failed tool keeps its
    scratch for debugging and `python tools/artifact_paths.py prune-scratch --apply` clears it later. Nothing
    deletes `logs/`. Guard: `tests/test_artifact_paths_contract.py`; details: `Docs/Reference/Harness_Index.md` §0.
  - **Never leave anything in `%TEMP%`:** tests use `tmp_path` (pytest keeps its last 3 runs); tools use owner scratch,
    never `tempfile.mkdtemp()`, `delete=False` or `gettempdir()` without guaranteed removal; agents use their worktree's
    `.artifacts/scratch/<task>/`, the lead the session scratchpad for small things. Heavy output (renders, live checks,
    worktrees, profiles) goes to `.artifacts/scratch/<owner>/`. Everyone deletes their own throwaway files before
    finishing; a step's raw frames stay until the lead approves the step.
  - Never touch the operator's recordings (`logs/visualizer_recordings`), `release/` or `.venv`.

## Focused owners (read the relevant ones)

- [Contracts](Contracts.md): service owners, network/TLS, persisted capabilities, cache retention, callback retirement,
  system audio.
- [Visualizer Presentation](Guardrails/Visualizer_Presentation.md): Quick architecture, texture lifetime, multi-display,
  geometry and preset/DSP ownership.
- [Performance Optimization Contract](Guardrails/Performance_Optimization_Contract.md): scheduling, memory, frame
  pacing, priorities and rejected optimizations.
- [Presentation Change Preflight](Guardrails/Presentation_Change_Preflight.md): blockers, accepted evidence, fallback
  discipline.
- [CUSTOM Child Geometry](Guides/Custom_Child_Geometry.md), [Widget Guidelines](Guides/10_WIDGET_GUIDELINES.md): Edit,
  reflow, containment and nested ownership.
- [Documentation Maintenance](Guides/Documentation_Maintenance.md): document roles, one owner for each rule, plans.
- [Visualizer proofs](Guides/Visualizer_Proofs.md): how a change of a Visualizer is proved.
- **Testing starts at [Test Suite](TestSuite.md):** commands, isolation, evidence and subject routing. **Before adding
  or changing tests, read [Writing and Maintaining Tests](Guides/Test_Durability.md):** coverage, oracle/input ownership,
  fixture isolation and cost. These are execution and authoring references respectively, not alternative rulebooks.
- [Logging Guide](Guides/Logging_Guide.md): diagnostic captures and evidence logging.
- [Linux Compatibility](Guardrails/Linux_Compatibility.md): platform branching, the single path-root owner, marked
  dependencies, loud unavailability and Linux evidence limits.
- [Settings Architecture](Architecture/Settings_Architecture.md): storage, slices, frozen values, migrations, cost
  contracts and how to add a setting. [Settings Bucket
  Persistence](Architecture/Settings_Bucket_Persistence_Contract.md): owner files, crash safety and the active editing
  path.
